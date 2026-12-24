"""Synthetic reports are only fixtures. They must never become publisher inputs."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_package_gate as gate  # noqa: E402
from ci_network_evidence import binding  # noqa: E402


def metadata(version, sha) -> dict[str, Any]:
    source = dict(kind="git", version="0.1.3", sha="b" * 40)
    return dict(
        format="application-v2",
        bootstrap={"sha256": "a" * 64},
        inputs={"runtime": {"url": "https://www.python.org/fixture.zip"}},
        tag="v" + version,
        version=version,
        commit=sha,
        paths=[
            dict(
                source=source, restore=source, target=dict(kind="package", version=version, sha=sha)
            )
        ],
    )


def sample(proof, files) -> dict[str, Any]:
    rows = []
    transfer = ["c" * 64, "d" * 64]
    meta = metadata(proof["version"], proof["sha"])
    for number, (key, names) in enumerate(gate.matrix(meta).items()):
        steps = []
        instance = str(number)
        for stage in names:
            counts = dict(rest=0, graphql=0, offline=0)
            steps.append(
                dict(
                    stage=stage,
                    command="python.exe " + stage,
                    processes=4,
                    native=1,
                    instance=instance,
                    isolated=True,
                    exit=int(stage in (*gate.NEGATIVES, "repeat")),
                    member=counts,
                    children=counts,
                    denied=counts,
                )
            )
        case = "git" if key == "git/0.1.3" else key
        rows.append(
            dict(
                files=files,
                case=case,
                kit=transfer[0],
                entry="a" * 64,
                invalidated=True,
                inputs=[*transfer, proof["tag"], proof["sha"], case],
                steps=steps,
                system="fixture",
                limits=gate.LIMITS,
                key=key,
                instance=instance,
                control=[True, False, True],
                ok=True,
                source="b" * 40,
                restored="b" * 40,
                backup=f"{number:032x}",
                data="protected" if key == "new-data" else "preserved",
                binding=binding(proof),
            )
        )
    return dict(
        assembly=dict(
            mode="candidate-frozen",
            exit=0,
            system="fixture",
            instance="online",
            transport=[
                gate.verifier.PROOF,
                gate.verifier.SUMS,
                f"seedance-maintenance-{proof['version']}-win_amd64.zip",
                "fixture.zip",
            ],
            runtime=meta["inputs"]["runtime"],
            binding=binding(proof),
            files=files,
            kit=transfer[0],
            notice=transfer[1],
            entry="a" * 64,
            size=100,
        ),
        transfer=transfer,
        rows=rows,
        before=files,
        after=files,
        previous="no previous application release",
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    "case",
    (
        "missing duplicate attempt guest drift row exit count scope isolation rollback "
        "binding transport sameguest entry kit invalidated onlineexit runtime rest offline"
    ).split(),
)
def test_application_matrix_rejects_partial_evidence(case):
    from ci_simulation import simulated_proof

    proof = simulated_proof(gate.verifier.REPO, "v9.9.9", "a" * 40, {}, "c" * 64)
    files = {"example": "digest"}
    meta = metadata("9.9.9", proof["sha"])
    report = json.loads(json.dumps(sample(proof, files)))
    assert gate.validate(proof, meta, files, report)
    rows = report["rows"]
    row = rows[1]
    step = row["steps"][0]
    match case:
        case "binding":
            report["assembly"]["binding"]["attempt"] += 1
        case "transport":
            report["assembly"]["transport"].append("api.github.com")
        case "sameguest":
            report["assembly"]["instance"] = row["instance"]
        case "entry":
            row["entry"] = "0" * 64
        case "kit":
            row["kit"] = "0" * 64
        case "invalidated":
            row["invalidated"] = False
        case "onlineexit":
            report["assembly"]["exit"] = 1
        case "runtime":
            report["assembly"]["runtime"]["url"] = "https://other.invalid/runtime"
        case "rest":
            step["denied"]["rest"] = 1
        case "offline":
            step["children"]["offline"] = 1
        case "missing":
            rows.pop()
        case "duplicate":
            rows[-1] = rows[0]
        case "attempt":
            row["binding"]["attempt"] += 1
        case "guest":
            step["instance"] = rows[0]["instance"]
        case "drift":
            report["after"].clear()
        case "row":
            row["files"].clear()
        case "exit":
            rows[-1]["steps"][-1]["exit"] = 0
        case "count":
            step["denied"]["graphql"] = 1
        case "scope":
            step["children"].pop("rest")
        case "isolation":
            step["isolated"] = False
        case "rollback":
            row["restored"] = "x"
    with pytest.raises(ValueError):
        gate.validate(proof, meta, files, report)


@pytest.mark.component
def test_release_review_fails_before_download(tmp_path, monkeypatch):
    import build_application

    monkeypatch.chdir(tmp_path)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/application-review.json").write_text("{}")
    with pytest.raises(ValueError, match="redistribution"):
        build_application.release_inputs(tmp_path / "inputs", None, None)
    assert not (tmp_path / "inputs").exists()


@pytest.mark.contract
def test_fourth_tier_keeps_existing_boundaries():
    text = (Path(__file__).resolve().parents[1] / ".github/workflows/release.yml").read_text()
    assert "workflow_dispatch:" in text and "push:" not in text
    assert "ci_application.py" not in text and "applications.json" not in text
    assert "Exercise frozen maintenance candidate" in text and "handoff.json" in text
    assert "contents: write" not in text and "release-quality:" not in text


@pytest.mark.component
@pytest.mark.parametrize("broken", [True, False])
def test_disposable_guest_scope(tmp_path, monkeypatch, broken):
    from uuid import uuid4

    import ci_application as controller

    identifier = str(uuid4())
    kit = tmp_path / "kit.zip"
    kit.write_bytes(b"test")
    calls = []
    shares = []

    def fake(operation, *args):
        calls.append(operation)
        if operation == "start":
            return json.dumps({"Id": identifier})
        if operation == "list":
            return json.dumps({"WindowsSandboxEnvironments": []})
        assert args[:2] == ("--id", identifier)
        if operation == "share":
            folder = Path(args[3])
            if not shares:
                assert "-w" not in args and {f.name for f in folder.iterdir()} == {
                    "kit.zip",
                    "trusted.txt",
                    "guest_cases.py",
                    "guest_observer.py",
                }
            else:
                assert "-w" in args and not list(folder.iterdir())
            shares.append(folder)
        if operation == "exec":
            if broken:
                raise TimeoutError
            for stage in gate.CLEAN:
                (shares[1] / stage).mkdir()
                (shares[1] / stage / "root.log").write_text("started\n")
            (shares[1] / "result.json").write_text(
                json.dumps(
                    dict(
                        case="clean",
                        ok=True,
                        control=[True, False, True],
                        steps=[
                            dict(stage=s, exit=int(s == "repeat"), isolated=True, command=s)
                            for s in gate.CLEAN
                        ],
                    )
                )
            )
            return json.dumps({"ExitCode": 0})
        return ""

    monkeypatch.setattr(controller, "wsb", fake)
    if broken:
        with pytest.raises(TimeoutError):
            controller.exercise(kit, "a" * 64, "v9.9.9", "b" * 40)
    else:
        row = controller.exercise(kit, "a" * 64, "v9.9.9", "b" * 40)
        assert row["instance"] == identifier and row["steps"][0]["children"]["rest"] == 0
    assert calls == ["start", "share", "share", "exec", "stop", "list"]
    assert all(not path.exists() for path in shares)


@pytest.mark.unit
@pytest.mark.parametrize(
    "event,args,expected",
    [
        ("urllib.Request", ("https://api.github.com/repos/example",), "rest"),
        ("urllib.Request", ("https://api.github.com/graphql",), "graphql"),
        ("socket.connect", (None, ("192.0.2.1", 443)), "offline"),
        ("socket.getaddrinfo", ("outside.invalid",), "offline"),
        ("socket.sendto", (None, ("::1", 123)), None),
        ("socket.connect", (None, ("127.0.0.1", 567)), None),
        ("os.system", ("unknown",), "unknown"),
    ],
)
def test_scoped_event_classification(event, args, expected):
    from ci.guest_observer import inspect_event

    assert inspect_event(event, args) == expected


@pytest.mark.component
def test_observer_detects_missing_denied_and_native(tmp_path):
    from ci.guest_observer import native
    from ci_application import observations

    child = "a" * 32
    step = tmp_path / "probe"
    step.mkdir()
    (step / "root.log").write_text("started\nchild " + child + "\n")
    with pytest.raises(ValueError, match="Missing process"):
        observations(tmp_path, "probe")
    leaf = step / (child + ".log")
    leaf.write_text("started\nrest\ngraphql\n")
    data = observations(tmp_path, "probe")
    assert data["children"] == data["denied"] == dict(rest=1, graphql=1, offline=2)
    assert data["member"] == dict(rest=0, graphql=0, offline=0)
    leaf.write_text("started\nunknown\n")
    with pytest.raises(ValueError, match="Unexpected"):
        observations(tmp_path, "probe")
    assert native(["git", "fetch"]) == "unknown"
    assert native(["powershell.exe", "-Command", "other"]) == "unknown"


@pytest.mark.unit
@pytest.mark.parametrize(
    "fault", ["partial", "child", "native", "backup", "duplicate", "isolation", "denied"]
)
def test_matrix_requires_per_stage_observation(fault):
    from ci_simulation import simulated_proof

    proof = simulated_proof(gate.verifier.REPO, "v9.9.9", "a" * 40, {}, "c" * 64)
    files = {"test": "pin"}
    report = sample(proof, files)
    rows = {r["key"]: r for r in report["rows"]}
    step = rows["git/0.1.3"]["steps"][2]
    if fault == "partial":
        rows["resume"]["steps"].pop()
    elif fault == "child":
        step["processes"] = 1
    elif fault == "native":
        step["native"] = 0
    elif fault == "backup":
        rows["new-data"]["backup"] = ""
    elif fault == "duplicate":
        rows["resume"]["instance"] = rows["clean"]["instance"]
    elif fault == "isolation":
        rows["synthetic"]["control"] = [True, True]
    else:
        step["denied"]["offline"] = 1
    with pytest.raises(ValueError):
        gate.validate(proof, metadata("9.9.9", proof["sha"]), files, report)


@pytest.mark.component
def test_app_attempt_denied_without_network(tmp_path):
    """Use actual Python hooks, raising audit events without opening any socket."""
    import subprocess

    import ci_application
    from ci import guest_observer

    folder = tmp_path / "operation"
    folder.mkdir()
    code = """
import runpy,sys
from pathlib import Path
observer=runpy.run_path(sys.argv[1])
observer['observe'](Path(sys.argv[2]),'root')
for event,value in [('urllib.Request','https://api.github.com/repos/x'),
                    ('urllib.Request','https://api.github.com/graphql'),
                    ('socket.getaddrinfo','outside.invalid')]:
    try:
        sys.audit(event,value)
    except PermissionError:
        continue
    raise AssertionError(event)
"""
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, guest_observer.__file__, folder],
        check=True,
        timeout=30,
    )
    data = ci_application.observations(tmp_path, "operation")
    assert data["member"] == data["denied"] == dict(rest=1, graphql=1, offline=3)
    assert data["children"] == dict(rest=0, graphql=0, offline=0)


@pytest.mark.component
def test_unknown_guests_and_pin_changes_block():
    from ci_simulation import simulated_proof

    proof = simulated_proof(gate.verifier.REPO, "v9.9.9", "a" * 40, {}, "c" * 64)
    meta = metadata(proof["version"], proof["sha"])
    files = {"test": "pin"}
    for field, val in (("case", "git"), ("inputs", ["wrong"]), ("limits", "other")):
        report = sample(proof, files)
        report["rows"][0][field] = val
        with pytest.raises(ValueError):
            gate.validate(proof, meta, files, report)


@pytest.mark.component
@pytest.mark.parametrize(
    "field", ["owner", "dependencies_basis", "official", "runtime_basis", "reviewed_inputs"]
)
def test_release_input_review_is_bound(field, monkeypatch):
    import build_application as build

    monkeypatch.chdir(Path(__file__).resolve().parents[1])
    review = json.loads(Path("scripts/application-review.json").read_bytes())
    build.check_review(review)
    review[field] = "0" * 64 if field == "reviewed_inputs" else ""
    with pytest.raises(ValueError, match="redistribution"):
        build.check_review(review)


@pytest.mark.component
def test_aggregate_without_build_dependencies(tmp_path):
    import subprocess

    # release-quality checks out the controller in a subdirectory and runs plain Python.
    scripts = Path(gate.__file__).resolve().parent
    subprocess.run(
        [
            sys.executable,
            "-E",
            "-s",
            "-S",
            "-B",
            "-c",
            """import sys
sys.path.insert(0, sys.argv[1])
import embedded_build as build
meta = {"inputs": {}, "identities": {}}
for role in ("tool", "service"):
    wheels, pin = build.role_lock(role)
    meta["inputs"][role] = wheels
    path = build.HERE.parent / ("maintenance/uv.lock" if role == "tool" else "uv.lock")
    meta["identities"][role] = dict(lock=build.inputs.digest(path), embedded_lock=pin)
build.check_locks(meta, build.HERE.parent)
""",
            str(scripts),
        ],
        cwd=tmp_path,
        check=True,
        timeout=30,
    )


@pytest.mark.contract
def test_one_receipt_roundtrip_and_fail_closed():
    import ci_handoff as h
    from ci_simulation import simulated_proof

    proof = simulated_proof(gate.verifier.REPO, "v9.9.9", "a" * 40, {}, "c" * 64)
    files = {str(i): dict(sha256=str(i) * 64, size=i) for i in range(5)}
    meta = metadata("9.9.9", proof["sha"])
    report = sample(proof, files)
    report["retries"] = {"clean": h.REASONS[0]}
    result = h.project(proof, meta, files, report)
    raw = h.encode(result)
    assert "来宾" in raw or "控制台" in raw
    assert len(result["cases"]) == len(gate.matrix(meta))
    assert not any(k in raw for k in ("instance", "backup", "steps", "kit.zip"))
    h.validate(h.decode(raw), proof, meta, files)
    for bad in (raw[:-1], '{"rest":0,' + raw[1:], raw + " " * 65536):
        with pytest.raises(ValueError):
            h.decode(bad)
    with pytest.raises(ValueError):
        h.encode(dict(result, limits="测" * 30000))
    cases = result["cases"]
    for invalid in (
        dict(rest=False),
        dict(graphql=None),
        dict(offline=1),
        dict(attempt=True),
        dict(run_id=33),
        dict(url="external"),
        dict(files={}),
        dict(cases=cases[:-1]),
        dict(cases=cases + [cases[0]]),
        dict(cases=[*cases[:-1], dict(cases[-1], result="passed")]),
        dict(cases=[dict(cases[0], offline=False), *cases[1:]]),
        dict(cases="passed"),
        dict(limits=dict(scope=h.LIMITS, retries={"git/0.1.3": "product error"})),
    ):
        with pytest.raises(ValueError):
            h.validate(result | invalid, proof, meta, files)
    report["rows"][0]["control"] = [True, False]
    with pytest.raises(ValueError):
        h.project(proof, meta, files, report)


@pytest.mark.component
def test_console_preflight_cleanup(monkeypatch):
    import accept_application as local

    monkeypatch.setattr(local.shutil, "which", lambda name: None)
    with pytest.raises(ValueError):
        local.check_guest()
    monkeypatch.setattr(local.shutil, "which", lambda name: name)
    monkeypatch.setattr(local.app, "start_guest", lambda cfg: "owned")
    calls = []

    def fake(action, *args):
        calls.append((action, args))
        if action == "exec":
            raise KeyboardInterrupt
        return '{"WindowsSandboxEnvironments":[{"Id":"other"}]}'

    monkeypatch.setattr(local.app, "wsb", fake)
    with pytest.raises(KeyboardInterrupt):
        local.check_guest()
    assert calls[1:] == [("stop", ("--id", "owned")), ("list", ())]


@pytest.mark.component
def test_failed_batch_and_replaced_download(monkeypatch, tmp_path):
    import ci_handoff as h

    tmp_path = tmp_path / "incoming"
    rid = 50999949464
    path = h.ci.RELEASE_WORKFLOW
    repo = gate.verifier.REPO
    run = dict(
        id=rid,
        repository=dict(full_name=repo),
        workflow_id=3,
        path=path,
        event="workflow_dispatch",
        head_branch="main",
        head_sha="a" * 40,
        run_attempt=1,
        status="completed",
        conclusion="failure",
    )
    monkeypatch.setattr(h.ci, "api", lambda url: run if "/runs/" in url else dict(id=3, path=path))
    with pytest.raises(ValueError, match="Unsuccessful"):
        h.fetch(repo, rid, "a" * 40, tmp_path)
    entry = dict(
        id=1,
        expired=False,
        name=f"packages-{rid}-1",
        workflow_run=dict(id=rid),
        digest="sha256:" + "0" * 64,
    )
    monkeypatch.setattr(h.subprocess, "check_output", lambda *a, **kw: b"replaced")
    for entries in (
        [entry],
        [entry, entry],
        [dict(entry, expired=True)],
        [dict(entry, workflow_run=dict(id=2))],
    ):
        with pytest.raises(ValueError):
            h.download(repo, rid, entries, "packages", tmp_path, ["single"])
    assert not tmp_path.exists()


@pytest.mark.component
def test_local_cli_and_environment_retry(tmp_path, monkeypatch):
    import accept_application as local
    import ci_application as app
    from ci_simulation import simulated_proof

    sha = "a" * 40
    proof = simulated_proof(gate.verifier.REPO, "v9.9.9", sha, {}, "c" * 64)
    meta = metadata(proof["version"], sha)
    files = {str(i): dict(sha256="0" * 64, size=1) for i in range(4)}
    raw = json.dumps(proof)
    files["qualification.json"] = dict(sha256=gate.verifier.digest(raw.encode()), size=len(raw))
    sample_report = sample(proof, files)
    calls = []
    dirs = []

    def receive(root, rid, commit):
        assert rid == proof["run_id"] and commit == sha
        dirs.append(root)
        folder = root / "frozen"
        folder.mkdir()
        for name in files:
            (folder / name).write_text(raw, encoding="utf8")
        return {}, "", files, proof, 123

    def prep(root, *args):
        kit = root / "kit"
        kit.write_bytes(b"kit")
        return kit, dict(sample_report["assembly"], kit=gate.pin(kit)["sha256"], notice=args[-1])

    def exercise(kit, notice, tag, commit, legacy, group):
        calls.append(group)
        if len(calls) == 2:
            raise app.GuestControlError("lost")
        key = "git/0.1.3" if group == "git" else group
        row = next(r for r in sample_report["rows"] if r["key"] == key)
        row["kit"] = gate.pin(kit)["sha256"]
        row["inputs"][:2] = [row["kit"], notice]
        return row

    def mock_git(args):
        return {"rev-parse": b"HEAD" if "--abbrev-ref" in args else sha.encode(), "status": b""}[
            args[1]
        ]

    monkeypatch.chdir(Path(local.__file__).resolve().parents[1])
    monkeypatch.setattr(local.subprocess, "check_output", mock_git)
    monkeypatch.setattr(local, "check_guest", lambda: None)
    monkeypatch.setattr(local.release, "receive", receive)
    monkeypatch.setattr(gate, "metadata", lambda *args: meta)
    monkeypatch.setattr(gate, "snapshot", lambda *args: files)
    monkeypatch.setattr(gate.verifier, "validate_proof", lambda *args: None)
    monkeypatch.setattr(app, "prepare", prep)
    monkeypatch.setattr(app, "fixture", lambda *args: True)
    monkeypatch.setattr(app, "exercise", exercise)
    monkeypatch.setattr(local, "retry", lambda *args: local.handoff.REASONS[0])
    path = tmp_path / "receipt"
    args: dict = dict(run_id=proof["run_id"], attempt=1, sha=sha, output=path, interactive=True)
    local.run(**args)
    assert calls[:4] == ["clean", "git", "git", "synthetic"]
    assert len(calls) == len(gate.matrix(meta)) + 1
    assert not dirs[0].exists()
    assert local.handoff.decode(path.read_text("utf8"))["limits"]["retries"] == {
        "git/0.1.3": local.handoff.REASONS[0]
    }

    def fail(*args, **kwargs):
        raise ValueError("product")

    monkeypatch.setattr(app, "exercise", fail)
    path.unlink()
    with pytest.raises(ValueError, match="product"):
        local.run(**args)
    assert not path.exists() and not dirs[1].exists()


@pytest.mark.component
def test_windows_powershell_preserves_installer_request_array():
    import subprocess

    script = Path(__file__).resolve().parents[1] / "scripts/ci/prepare_member.ps1"
    line = next(row.strip() for row in script.read_text("utf8").splitlines() if "kit=$kit;" in row)
    assert line.endswith("|")
    names = ["qualification.json", "SHA256SUMS.txt", "maintenance.zip", "python.zip"]
    command = f"$requests='{json.dumps(names)}' | ConvertFrom-Json; {line} ConvertTo-Json"
    result = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command], timeout=30
    )
    assert json.loads(result)["transport"] == names
