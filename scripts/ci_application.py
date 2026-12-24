"""Host-side control of a disposable Windows Sandbox. Never execute guest PS locally."""

import base64
import json
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from ci_acceptance import pin, verifier
from ci_network_evidence import binding
from ci_platform import require


class GuestControlError(ValueError):
    pass


def wsb(*args):
    p = subprocess.run(["wsb", "--raw", *args], capture_output=True, timeout=1000, check=True)
    return p.stdout.decode("utf-8-sig").strip()


def observations(root, stage, *, menu=False):
    import re

    require(re.fullmatch("[a-z-]+", stage), "Invalid step")
    folder = root / stage
    require(
        folder.is_dir() and not folder.is_symlink() and not folder.is_junction(),
        "Missing observations",
    )
    expected = {"root", "preflight"} if menu and stage == "upgrade" else {"root"}
    logs = {}
    native = 0
    counts = {k: dict(rest=0, graphql=0, offline=0) for k in ("member", "children", "denied")}
    for file in folder.iterdir():
        require(
            re.fullmatch(r"(root|preflight|[a-f0-9]{32})[.]log", file.name)
            and not file.is_symlink()
            and file.stat().st_size < 65536,
            "Observation format",
        )
        lines = file.read_text("ascii").splitlines()
        require(lines and lines[0] == "started", "Missing start")
        logs[file.stem] = lines[1:]
        for item in lines[1:]:
            if item.startswith("child "):
                require(item[6:] not in expected, "Reused observation")
                expected.add(item[6:])
            elif item in ("rest", "graphql", "offline"):
                counts["member" if file.stem in ("root", "preflight") else "children"][item] += 1
                counts["denied"][item] += 1
                if item != "offline":
                    counts["member" if file.stem == "root" else "children"]["offline"] += 1
                    counts["denied"]["offline"] += 1
            elif item in ("writers", "git", "base"):
                native += 1
            else:
                raise ValueError("Unexpected network or command attempt: " + stage)
    require(set(logs) == expected, "Missing process observation")
    return dict(processes=len(logs), native=native, **counts)


def start_guest(config):
    import time

    for attempt in range(6):
        try:
            return str(uuid.UUID(json.loads(wsb("start", "--config", config))["Id"]))
        except subprocess.CalledProcessError as exc:
            if (
                exc.returncode != 2147746294
                or attempt == 5
                or json.loads(wsb("list"))["WindowsSandboxEnvironments"]
            ):
                raise
            time.sleep(2)
    raise RuntimeError("Sandbox busy")


ENTRY = Path(__file__).with_name("application_bootstrap.ps1")


def prepare(root, files, proof, notice_hash):
    """Run the real member bootstrap against read-only candidate inputs."""
    import installer_release as setup
    from embedded_build import app

    results = root / "online"
    results.mkdir()
    inputs = root / "frozen"
    inputs.mkdir()
    for name in files:
        shutil.copyfile(root / name, inputs / name)
    shutil.copyfile(root / "notice.json", inputs / "notice.json")
    shutil.copyfile(ENTRY, inputs / "trusted.txt")
    entry = pin(ENTRY)["sha256"]
    if setup.enabled(proof["version"]):
        name = setup.name(proof["version"])
        entry = files[name]["sha256"]
        candidate = dict(
            repository=proof["repository"],
            tag=proof["tag"],
            sha=proof["sha"],
            platform="win_amd64",
            status="candidate",
            entry=name,
            run_id=proof["run_id"],
            attempt=1,
            release_id=1,
            publish_run=0,
            publish_attempt=0,
            launcher=files[name],
            notice=pin(inputs / "notice.json"),
            proof=files[verifier.PROOF],
        )
        (inputs / "index.json").write_text(json.dumps(candidate), encoding="utf8")
    args = [entry, notice_hash, proof["tag"], proof["sha"]]
    script = ENTRY.with_name("ci").joinpath("prepare_member.ps1").read_text("utf8")
    command = "& {\n" + script + "\n} " + " ".join("'" + s.replace("'", "''") + "'" for s in args)
    identity = start_guest(
        "<Configuration><ClipboardRedirection>Disable</ClipboardRedirection><AudioInput>Disable</AudioInput></Configuration>"
    )
    try:
        wsb("share", "--id", identity, "-f", str(inputs), "-s", r"C:\Input")
        wsb("share", "--id", identity, "-f", str(results), "-s", r"C:\Results", "-w")
        exe = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
        encoded = base64.b64encode(command.encode("utf-16le")).decode()
        status = json.loads(
            wsb(
                "exec",
                "--id",
                identity,
                "-r",
                "System",
                "-c",
                exe + " -NoProfile -NonInteractive -EncodedCommand " + encoded,
            )
        )
        require(status["ExitCode"] == 0, "Online member preparation failed")
    finally:
        stop_guest(identity)
    kit = results / "kit.zip"
    report = results / "assembly.json"
    require(
        not kit.is_symlink()
        and not report.is_symlink()
        and report.stat().st_size < 4096
        and 0 < kit.stat().st_size <= 125_000_000,
        "Invalid assembly result",
    )
    row = verifier.strict(report.read_bytes().removeprefix(b"\xef\xbb\xbf"))
    require(
        pin(kit)["sha256"] == row["kit"]
        and row["entry"] == entry
        and row["notice"] == notice_hash
        and all(pin(inputs / n) == v for n, v in files.items()),
        "Assembly drift",
    )
    row.update(
        instance=identity,
        exit=status["ExitCode"],
        runtime=app.OFFICIAL,
        binding=binding(proof),
        files=files,
        mode="candidate-frozen",
        size=kit.stat().st_size,
    )
    return kit, row


def exercise(kit, notice, tag, commit, legacy=None, *, group=None):
    case = group or ("git" if legacy else "clean")
    script = Path(__file__).with_name("ci").joinpath("application.ps1").read_text(encoding="utf8")
    # Keep the encoded command below the Windows limit. Preserve the Python here-string.
    head, seed = script.split('$seed=@"', 1)
    body, tail = seed.split('\n"@', 1)
    script = (
        "\n".join(line.lstrip() for line in head.split("\n"))
        + '$seed=@"'
        + body
        + '\n"@'
        + "\n".join(line.lstrip() for line in tail.split("\n"))
    )
    values = [pin(kit)["sha256"], notice, tag, commit, case]
    import installer_release as setup

    entry = ENTRY
    if setup.enabled(tag[1:]):
        # The online guest can write its results directory, never the frozen entry.
        entry = kit.parent.parent / "frozen" / setup.name(tag[1:])
        require(entry.is_file() and not entry.is_symlink(), "Missing frozen launcher")
    command = (
        "& {\n"
        + script
        + "\n} "
        + " ".join("'" + s.replace("'", "''") + "'" for s in [*values, pin(entry)["sha256"]])
    )
    encoded = base64.b64encode(command.encode("utf-16le")).decode()
    require(len(encoded) < 32000, "Guest command too long")
    with tempfile.TemporaryDirectory() as tmp:
        inputs = Path(tmp) / "input"
        results = Path(tmp) / "result"
        inputs.mkdir()
        results.mkdir()
        shutil.copyfile(kit, inputs / "kit.zip")
        shutil.copyfile(entry, inputs / ("trusted.txt" if entry == ENTRY else "setup.exe"))
        for filename in ("guest_observer.py", "guest_cases.py"):
            shutil.copyfile(Path(__file__).with_name("ci") / filename, inputs / filename)
        if case == "legacy":
            (inputs / "original.py").write_bytes(
                subprocess.check_output(
                    [
                        "git",
                        "show",
                        "fe4815c3bebcdc9b28a65788905b97d49b9bada1:maintenance/src/seedance_maintenance/bootstrap.py",
                    ]
                )
            )
        if legacy:
            shutil.copyfile(legacy, inputs / "legacy.zip")
        config = (
            "<Configuration><ClipboardRedirection>Disable</ClipboardRedirection>"
            "<AudioInput>Disable</AudioInput></Configuration>"
        )
        identity = start_guest(config)
        try:
            wsb("share", "--id", identity, "-f", str(inputs), "-s", r"C:\Input")
            wsb("share", "--id", identity, "-f", str(results), "-s", r"C:\Results", "-w")
            exe = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
            status = wsb(
                "exec",
                "--id",
                identity,
                "-r",
                "System",
                "-c",
                exe + " -NoProfile -NonInteractive -EncodedCommand " + encoded,
            )

            report = results / "result.json"
            require(
                report.is_file() and not report.is_symlink() and report.stat().st_size < 16384,
                "Missing guest report: " + status[:80],
            )
            row = verifier.strict(report.read_bytes().removeprefix(b"\xef\xbb\xbf"))
            if row.get("controlFailed") is True:
                raise GuestControlError("Invalid guest network control")
            require(
                json.loads(status)["ExitCode"] == 0 and row.get("ok") is True,
                "Sandbox failed "
                + str({k: row.get(k) for k in ("failed", "line", "error", "codes")}),
            )
            require(row["case"] == case, "Guest mismatch")
            if row["control"] != [True, False, True]:
                raise GuestControlError("Network control missing")
            for step in row["steps"]:
                step.update(instance=identity)
                step.update(observations(results, step["stage"], menu=entry != ENTRY))
            if case in ("git", "synthetic", "resume", "new-data"):
                row.update(source="fe4815c3bebcdc9b28a65788905b97d49b9bada1")
                require(
                    row["backup"]
                    and (
                        (case == "new-data" and row["data"] == "protected")
                        or (
                            case != "new-data"
                            and row["restored"] == row["source"]
                            and row["data"] == "preserved"
                        )
                    ),
                    "Wrong restoration",
                )
            row.update(instance=identity, inputs=values)
            return row
        finally:
            stop_guest(identity)


def stop_guest(identity):
    wsb("stop", "--id", identity)
    require(
        all(
            g["Id"].lower() != identity
            for g in json.loads(wsb("list"))["WindowsSandboxEnvironments"]
        ),
        "Guest still running",
    )


def fixture(folder, proof, root):
    """Build an isolated historical installation without exporting the developer checkout."""
    import os
    from zipfile import ZipFile

    import application_inputs as inputs

    old = root / "legacy"
    subprocess.run(
        [
            "git",
            "-c",
            "core.longpaths=true",
            "clone",
            "--no-local",
            "--depth",
            "1",
            "--single-branch",
            "--branch",
            "v0.1.3",
            ".",
            old,
        ],
        check=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            old,
            "remote",
            "set-url",
            "origin",
            f"https://github.com/{proof['repository']}.git",
        ],
        check=True,
    )
    from seedance_maintenance.application_source import git_identity

    require(git_identity(old, ()) in [r["source"] for r in folder["paths"]], "Historical identity")
    subprocess.run(
        [
            "uv",
            "sync",
            "--directory",
            old,
            "--frozen",
            "--no-dev",
            "--python",
            "3.12.14",
            "--link-mode",
            "copy",
        ],
        env=dict(os.environ, UV_PROJECT_ENVIRONMENT=str(old / ".venv")),
        check=True,
    )
    base = root / "base.tar.gz"
    subprocess.run(
        [
            "curl.exe",
            "-q",
            "--proto",
            "=https",
            "-fsSL",
            "--max-time",
            "180",
            "-o",
            base,
            inputs.SOURCE + inputs.RUNTIME + inputs.STRIPPED,
        ],
        check=True,
    )
    require(inputs.digest(base) == inputs.PINS[inputs.STRIPPED], "Historical base")
    git = Path(shutil.which("git") or "").resolve().parents[1] / "mingw64/bin"
    archive = root / "legacy.zip"
    with ZipFile(archive, "x") as w:
        for path in old.rglob("*"):
            require(not path.is_symlink() and not path.is_junction(), "Fixture link")
            name = path.relative_to(old).as_posix()
            if not path.is_file() or name.startswith((".git/logs/", ".git/hooks/")):
                continue
            data = path.read_bytes()
            if name == ".venv/pyvenv.cfg":
                data = b"home = C:\\Fixture\\python\n" + data.split(b"\n", 1)[1]
            if name.endswith(".pth") and "seedance" in name:
                data = b"C:\\MCP\\src\n"
            w.writestr("MCP/" + name, data)
        for dep in [git / "git.exe", *git.glob("*.dll")]:
            w.write(dep, "Fixture/git/" + dep.name)
        w.write(base, "Fixture/base.tar.gz")
        w.writestr(
            "MCP/.env",
            b"ZHENZHEN_SEEDANCE_API_KEY=test-placeholder\nZHENZHEN_SEEDANCE_EXECUTION_MODE=local\nZHENZHEN_SEEDANCE_OUTPUT_DIR=C:\\Output\n",
        )
        w.writestr("Output/test.mp4", b"fixture")
    return archive


def candidate(folder, expected, sha, *, retry=None):
    import ci_acceptance
    import ci_package_gate as gate

    proof_file = folder / verifier.PROOF
    require(pin(proof_file)["sha256"] == expected, "Wrong proof")
    proof = verifier.strict(proof_file.read_bytes())
    verifier.validate_proof(proof, proof["tag"], sha)
    meta = gate.metadata(folder, proof)
    before = gate.snapshot(folder, proof)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in before:
            shutil.copyfile(folder / name, root / name)
        notice = ci_acceptance.notice(
            proof, before[verifier.PROOF], 1, pin(Path(str(verifier.__file__)))["sha256"]
        )
        block = root / "notice.json"
        block.write_text(json.dumps(notice), encoding="utf8")
        notice_hash = pin(block)["sha256"]
        kit, assembly = prepare(root, before, proof, notice_hash)
        kit_hash = assembly["kit"]
        rows = []
        retries = {}
        for source in gate.matrix(meta):
            require(
                source in {"clean", "git/0.1.3", "synthetic", *gate.NEGATIVES},
                "Undeclared fixture for release source",
            )
            old = fixture(meta, proof, root) if source == "git/0.1.3" else None
            try:
                row = exercise(
                    kit, notice_hash, proof["tag"], sha, old, group="git" if old else source
                )
            except (
                subprocess.TimeoutExpired,
                subprocess.CalledProcessError,
                GuestControlError,
            ) as error:
                if not retry:
                    raise
                retries[source] = retry(source, error)
                require(pin(kit)["sha256"] == kit_hash, "Restart all cases with changed kit")
                row = exercise(
                    kit, notice_hash, proof["tag"], sha, old, group="git" if old else source
                )
            row.update(
                files=before,
                key=source,
                binding=gate.binding(proof),
                limits=gate.LIMITS,
            )
            rows.append(row)
        report = dict(
            retries=retries,
            transfer=[kit_hash, notice_hash],
            assembly=assembly,
            before=before,
            after=gate.snapshot(folder, proof),
            rows=rows,
            previous="no previous application release",
        )
        (folder.parent / "applications.json").write_text(json.dumps(report), encoding="utf8")
        gate.validate(proof, meta, before, report)
        return report


if __name__ == "__main__":
    import os
    import sys

    candidate(Path(sys.argv[1]), os.environ["PROOF_SHA"], os.environ["MAIN_SHA"])
