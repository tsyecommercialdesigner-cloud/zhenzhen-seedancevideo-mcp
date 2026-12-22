"""Build application payloads. Legacy v1 is for fixtures only."""

import base64
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import application_inputs as inputs
from ci_platform import require

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "maintenance/src"))
from seedance_maintenance.application import pin, scan  # noqa: E402
from seedance_maintenance.application_routes import route  # noqa: E402

PTH = b"Lib\nDLLs\n.\nLib/site-packages\nLib/site-packages/win32\nLib/site-packages/win32/lib\n"
RUNTIME_DIRS = ("Lib/", "DLLs/")
EXCLUDE = (
    "Lib/site-packages/",
    "Lib/ensurepip/",
    "Lib/tkinter/",
    "Lib/idlelib/",
    "DLLs/tcl",
    "DLLs/tk",
    "DLLs/_tkinter",
)
BASE = {
    "python.exe",
    "python312.dll",
    "python3.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "LICENSE.txt",
}


def runtime_bytes(folder: Path, report: dict):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as out:
        with tarfile.open(folder / "runtime.tar.gz") as archive:
            for item in archive:
                name = item.name.removeprefix("python/")
                if (
                    not item.isfile()
                    or name.startswith(EXCLUDE)
                    or "__pycache__" in name
                    or (not name.startswith(RUNTIME_DIRS) and name not in BASE)
                ):
                    continue
                file = archive.extractfile(item)
                if file is None:
                    raise ValueError("missing runtime member")
                out.writestr(name, file.read())
        out.writestr("python312._pth", PTH)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                ["tar.exe", "-xf", folder / "full.tar.zst", "-C", tmp, "python/licenses"],
                check=True,
            )
            for path in report["notices"]:
                out.write(Path(tmp) / path, path.removeprefix("python/"))
    return buffer.getvalue()


def component_bytes(files: list[Path], role: str, version: str, commit: str, abi="312"):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as out:
        for file in files:
            with ZipFile(file) as wheel:
                for i in wheel.infolist():
                    name = i.filename
                    if i.is_dir() or ".data/scripts/" in name:
                        continue
                    require(".data/" not in name, "unsupported wheel scheme")
                    if file == files[0]:
                        package = (
                            "seedance_maintenance" if role == "tool" else "zhenzhen_seedance_video"
                        )
                        require(
                            (name.startswith(package + "/") or ".dist-info/" in name)
                            and not name.lower().endswith(
                                (
                                    ".exe",
                                    ".dll",
                                    ".pyd",
                                    ".bat",
                                    ".cmd",
                                    ".ps1",
                                    ".mp4",
                                    ".mov",
                                    ".db",
                                )
                            ),
                            "unexpected project wheel member",
                        )
                        body = wheel.read(i)
                        require(
                            all(
                                str(base).encode().lower() not in body.lower()
                                for base in (Path.cwd(), file.parent.resolve())
                            ),
                            "build path in wheel",
                        )
                    if name == "pywin32.pth":
                        continue
                    if name in {
                        f"pywin32_system32/pywintypes{abi}.dll",
                        f"pywin32_system32/pythoncom{abi}.dll",
                    }:
                        target = Path(name).name
                    else:
                        target = "Lib/site-packages/" + name
                    out.writestr(target, wheel.read(i))
        if role == "service":
            out.write(Path(__file__).resolve().parents[1] / ".env.example", ".env.example")
        out.writestr(
            "application.id", f"application-v{2 if abi == '314' else 1} {role} {version} {commit}\n"
        )
    return buffer.getvalue()


def verified_paths(paths: list, version: str, commit: str) -> list:
    """Only explicit source rows from the trusted build, never infer a version range."""
    rows = []
    for source in paths:
        before = source["sha"]
        require(re.fullmatch("[a-f0-9]{40}", before), "source commit")

        def git(*args):
            return subprocess.check_output(
                ["git", "--no-replace-objects", *args],
                env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
            )

        history = (
            git("rev-list", "--parents", "--ancestry-path", before + ".." + commit)
            .decode()
            .splitlines()
        )
        graph = {k: v for k, *v in (line.split() for line in history)}
        current = commit
        chain = []
        while current != before:
            require(current in graph and len(chain) < 4096, "source not ancestor")
            chain.append(base64.b64encode(git("cat-file", "commit", current)).decode())
            current = next((x for x in graph[current] if x == before or x in graph), "")
        rows.append(
            dict(
                source=source,
                target=dict(kind="package", version=version, sha=commit),
                restore=source,
                data="unchanged",
                chain=chain,
            )
        )
        route(dict(paths=rows, version=version, commit=commit), source)
    return rows


def payloads(
    folder: Path,
    service: Path,
    tool: Path,
    version: str,
    commit: str,
    paths: list,
    runtime: Path | None = None,
):
    if runtime is not None:
        from embedded_build import assemble

        return assemble(folder, service, tool, version, commit, paths, runtime)
    require(bool(re.fullmatch("[0-9a-f]{40}", commit)), "commit")
    report = inputs.inventory(folder)
    parts = {"runtime": runtime_bytes(folder, report["runtime"])}
    identities = {}
    for role, wheel, dist, lock in (
        ("service", service, "zhenzhen_seedancevideo_mcp", Path("uv.lock")),
        ("tool", tool, "zhenzhen_seedance_maintenance", Path("maintenance/uv.lock")),
    ):
        require(wheel.name == f"{dist}-{version}-py3-none-any.whl", "wheel identity")
        with ZipFile(wheel) as archive:
            metadata = archive.read(f"{dist}-{version}.dist-info/METADATA")
            require(f"Version: {version}".encode() in metadata.splitlines(), "wheel version")
        identities[role] = {"wheel": inputs.digest(wheel), "lock": inputs.digest(lock)}
        parts[role] = component_bytes(
            [wheel, *[folder / f for f in report[role]]], role, version, commit
        )
    meta = dict(
        format="application-v1",
        platform="win_amd64",
        tag="v" + version,
        version=version,
        commit=commit,
        inputs=report,
        identities=identities,
        paths=verified_paths(paths, version, commit),
        entries={"service": "zhenzhen_seedance_video", "tool": "seedance_maintenance.cli"},
        parts={k: pin(v) for k, v in parts.items()},
        files={k: scan(v) for k, v in parts.items()},
    )
    return {
        "application.json": json.dumps(meta, sort_keys=True).encode(),
        **{k + ".zip": v for k, v in parts.items()},
    }


def verify_build(z: ZipFile, service: Path, version: str, commit: str, project: Path):
    """Compare the packed identities with independent, still-frozen build inputs."""
    from seedance_maintenance import application as app

    meta = app.strict(z.read("application.json"))
    app.check_bundle(z, meta)
    require(meta["version"] == version and meta["commit"] == commit, "wrong batch")
    require(
        meta["entries"]
        == {"service": "zhenzhen_seedance_video", "tool": "seedance_maintenance.cli"},
        "wrong entry",
    )
    require(meta["identities"]["service"]["wheel"] == inputs.digest(service), "wrong service")
    if meta["format"] == "application-v2":
        from embedded_build import check_public, inspect_zip

        check_public(z, meta)
        with ZipFile(service) as public:
            inspect_zip(public)
        return
    for role, lock in (("service", "uv.lock"), ("tool", "maintenance/uv.lock")):
        require(meta["identities"][role]["lock"] == inputs.digest(project / lock), "wrong lock")


def transfer_kit(materials: Path, destination: Path, tag: str, commit: str, notice_sha256: str):
    """Repack pinned public bytes for transfer; never create or change a Release asset."""
    from seedance_maintenance import bootstrap as trust

    require(bool(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag)), "tag")

    def read(name, limit=4_000_000):
        path = materials / name
        require(
            path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= limit,
            "material",
        )
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
        require(0 < len(data) <= limit, "length")
        return data

    raw = read("notice.json")
    require(trust.digest(raw) == notice_sha256.lower(), "notice digest")
    notice = trust.strict(raw)
    proof_raw = read(trust.PROOF)
    proof = trust.strict(proof_raw)
    trust.validate_proof(proof, tag, commit)
    name = f"seedance-maintenance-{tag[1:]}-win_amd64.zip"
    bundle = read(name, 100_000_000)
    sums = read(trust.SUMS)
    trust.validate_public(
        proof,
        notice,
        pin(proof_raw),
        pin(bundle),
        sums,
        trust.digest(Path(trust.__file__).read_bytes()),
    )
    with ZipFile(io.BytesIO(bundle)) as z:
        from seedance_maintenance import application as app

        require("application.json" in z.namelist(), "legacy Git bundle")
        meta = trust.strict(z.read("application.json"))
        require(meta["format"] != "application-v2", "Use member preparation for application-v2")
        app.check_bundle(z, meta)
        require(
            meta["commit"] == commit
            and meta["tag"] == tag
            and trust.digest(z.read("matrix.json")) == proof["matrix_sha256"]
            and meta["identities"]["service"]["wheel"]
            == proof["files"][f"zhenzhen_seedancevideo_mcp-{tag[1:]}-py3-none-any.whl"]["sha256"],
            "mixed transfer",
        )
    with ZipFile(destination, "x") as kit:
        for filename, content in (
            ("notice.json", raw),
            (trust.PROOF, proof_raw),
            (trust.SUMS, sums),
            (name, bundle),
        ):
            kit.writestr(filename, content)
        kit.write(Path(__file__).with_name("application_bootstrap.ps1"), "bootstrap.txt")
    return inputs.digest(destination)


def reviewed_inputs():
    locks = {
        str(path): pin(path.read_bytes().replace(b"\r\n", b"\n"))
        for path in (Path("uv.lock"), Path("maintenance/uv.lock"))
    }
    from embedded_build import app, role_lock

    return pin(
        json.dumps(
            [app.OFFICIAL, locks, role_lock("service")[1], role_lock("tool")[1]], sort_keys=True
        ).encode()
    )["sha256"]


def check_review(review):
    from embedded_build import app

    require(
        review.get("runtime_basis") == "member-only-python.org"
        and review.get("official") == app.OFFICIAL
        and all(
            isinstance(review.get(k), str) and review[k].strip()
            for k in ("owner", "dependencies_basis")
        )
        and review.get("reviewed_inputs") == reviewed_inputs(),
        "Missing redistribution basis, maintenance owner or current input review",
    )


def release_inputs(folder, service, commit):
    """Publisher only. Admission is explicit, never inferred from a successful download."""
    from seedance_maintenance.application_routes import HISTORY

    review = json.loads(Path("scripts/application-review.json").read_bytes())
    check_review(review)
    schema, assets, sha = HISTORY["0.1.3"]
    lock = subprocess.check_output(["git", "show", sha + ":uv.lock"]).replace(b"\r\n", b"\n")
    source = dict(
        kind="git",
        version="0.1.3",
        schema=schema,
        assets=assets,
        sha=sha,
        digest=pin(lock)["sha256"],
    )
    folder.mkdir()
    from embedded_build import app, role_lock

    wheels = role_lock("service")[0] | role_lock("tool")[0]
    downloads = {k: (v["url"], v["hash"][7:]) for k, v in wheels.items()}
    downloads[app.RUNTIME] = (app.OFFICIAL["url"], app.OFFICIAL["sha256"])
    for name, (url, expected) in downloads.items():
        require(
            Path(name).name == name
            and (url == app.OFFICIAL["url"] or url.startswith("https://files.pythonhosted.org/")),
            "download origin",
        )
        path = folder / name
        subprocess.run(
            [
                "curl.exe",
                "-q",
                "--proto",
                "=https",
                "-fsS",
                "--retry",
                "2",
                "--max-time",
                "180",
                "-o",
                path,
                url,
            ],
            check=True,
        )
        require(inputs.digest(path) == expected, "Invalid application input")
    return dict(
        folder=folder, service=service, commit=commit, paths=[source], runtime=folder / app.RUNTIME
    )
