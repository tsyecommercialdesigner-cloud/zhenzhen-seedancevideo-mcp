"""Exercise the standalone namespace without adding it to the application's environment."""

import importlib
import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def package(tmp_path, monkeypatch):
    # Match Hatch force-includes while measuring the actual maintenance sources.
    monkeypatch.syspath_prepend(str(ROOT / "maintenance/src"))
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    for name in ("config", "windows_security", "ownership", "ci_platform"):
        src = ROOT / "scripts" if name == "ci_platform" else ROOT / "src/zhenzhen_seedance_video"
        fullname = "seedance_maintenance." + name
        spec = importlib.util.spec_from_file_location(fullname, src / (name + ".py"))
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, fullname, module)
        spec.loader.exec_module(module)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    try:
        yield lambda name: importlib.import_module("seedance_maintenance." + name)
    finally:
        for key in list(sys.modules):
            if key == "seedance_maintenance" or key.startswith("seedance_maintenance."):
                del sys.modules[key]


@pytest.mark.unit
@pytest.mark.parametrize(
    "v,ok",
    [
        ("0.12.7", False),
        ("0.12.8", True),
        ("0.12.9", True),
        ("0.12.10", False),
        ("0.12.9rc1", False),
        ("0.12.09", False),
        ("unknown", False),
    ],
)
def test_supported(package, v, ok):
    assert package("toolchain").supported(v) is ok


@pytest.mark.unit
@pytest.mark.parametrize("mode", ["doctor", "upgrade", "rollback"])
def test_command(package, mode, capsys):
    parser = package("cli").parser()
    with pytest.raises(SystemExit) as info:
        parser.parse_args([mode, "--help"])
    assert info.value.code == 0
    with pytest.raises(SystemExit) as info:
        parser.parse_args([mode, "--private", "secret-value"])
    assert info.value.code == 2
    assert "secret-value" not in capsys.readouterr().err


@pytest.mark.component
@pytest.mark.parametrize("role", ["launcher", "target", "restore"])
def test_capabilities(package, tmp_path, monkeypatch, role):
    mod = package("toolchain")
    name = "uvx" if role == "launcher" else "uv"
    path = tmp_path / (name + ".exe")
    assert mod.inspect_tool(role, path)["status"] != "pass"
    path.write_bytes(b"fixture")
    monkeypatch.setattr(mod, "invoke", lambda p, *a: name + " 0.12.9" if "--version" in a else "")
    assert mod.inspect_tool(role, path)["status"] == "reject"

    def change(p, *a):
        if "--version" in a:
            return name + " 0.12.8"
        path.write_bytes(b"changed")
        return " ".join(
            flag for rows in mod.CAPABILITIES.values() for _, flags in rows for flag in flags
        )

    monkeypatch.setattr(mod, "invoke", change)
    assert mod.inspect_tool(role, path)["status"] != "pass"


@pytest.mark.component
def test_journal_seal(package, tmp_path):
    r = package("recovery")
    folder = r.state.home() / "a"
    folder.mkdir(parents=True)
    for value in ["switching", "installed", "verified", "restoring", "restored"]:
        r.journal(folder, value)
        assert r.phase(folder) == value
    folder.rename(folder.with_name("b"))
    with pytest.raises(ValueError):
        r.phase(folder.with_name("b"))


@pytest.mark.component
@pytest.mark.parametrize(
    "name", ["../outside", "wheels/../payload.whl", "extra", "wheels/a:stream.whl"]
)
def test_invalid_archive(package, tmp_path, name):
    r = package("recovery")
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as f:
        f.writestr(name, b"")
        f.writestr("manifest.json", '{"' + name + '":{}}')
    for digest in ("0" * 64, r.fingerprint(archive)):
        with pytest.raises(ValueError):
            r.verify_bundle(archive, digest)


@pytest.mark.contract
def test_old_qualification_rejected_as_target(package, monkeypatch):
    source = package("maintenance_release")
    monkeypatch.setattr(
        source.ci,
        "api",
        lambda path: dict(
            tag_name="v0.1.1",
            target_commitish="a" * 40,
            draft=False,
            prerelease=False,
            published_at="fixture",
            assets=[dict(name="qualification.json", id=1)],
        ),
    )
    from subprocess import CompletedProcess

    monkeypatch.setattr(
        source.subprocess, "run", lambda *a, **k: CompletedProcess([], 0, b'{"schema":2}')
    )
    with pytest.raises(ValueError):
        source.verify_release("v0.1.1", "a" * 40, "b" * 64)


@pytest.mark.contract
def test_historical_requires_old_proof_only_for_source(package):
    source = package("maintenance_release")
    sha = source.MATRIX["source_sha"]
    assert len(source.historical("0.1.0", sha)["files"]) == 4
    for version, revision in (("0.1.1", sha), ("0.1.0", "0" * 40)):
        with pytest.raises(ValueError):
            source.historical(version, revision)
    source.MATRIX["source_evidence"]["files"].pop("qualification.json")
    with pytest.raises(ValueError):
        source.historical("0.1.0", sha)


@pytest.mark.component
def test_cache_digest_and_snapshot(package, tmp_path):
    r = package("recovery")
    state = r.state
    data = tmp_path / "historical"
    data.mkdir()
    file = data / "old.mp4"
    file.write_bytes(b"old")
    state.home().mkdir()
    record = dict(items=state.entries([data]))
    ident = state.save([data], record)
    manifest = state.home() / ident / "manifest.json"
    assert state.load(manifest) == record
    copy = manifest.parent / "files/0/old.mp4"
    digest = r.cache_digest(copy.parent)
    copy.write_bytes(b"new")
    assert r.cache_digest(copy.parent) != digest
    with pytest.raises(ValueError):
        state.load(manifest)
    assert file.read_bytes() == b"old"


@pytest.mark.component
@pytest.mark.parametrize("drift", ["missing", "changed", "extra"])
def test_diagnostic_no_install_or_business_calls(package, tmp_path, monkeypatch, capsys, drift):
    import json

    cli = package("cli")
    root = tmp_path / "app"
    (root / ".git").mkdir(parents=True)
    lock = root / "uv.lock"
    lock.write_bytes(b"fixed")
    calls = []

    def read(root, *args):
        calls.append(args)
        return cli.MATRIX["source_sha"]

    monkeypatch.setattr(cli.source, "git", read)
    monkeypatch.setattr(cli.source, "version", lambda *_: "0.1.0")
    status = {"missing": "unknown", "changed": "reject", "extra": "pass"}[drift]
    monkeypatch.setattr(cli, "inspect_tool", lambda role, _: dict(role=role, status=status))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "entry",
            "doctor",
            "--project-dir",
            str(root),
            "--tag",
            "v0.1.1",
            "--expected-commit",
            "a" * 40,
        ],
    )
    assert cli.main() == (0 if status == "pass" else 1)
    result = json.loads(capsys.readouterr().out)
    assert result["lock_check"] == "unknown" and result["provider"] == "unverified"
    assert result["recovery"]["records"] == []
    assert result["next_step"] and len(result["tools"]) == 3
    assert calls == [("rev-parse", "HEAD")]
    assert lock.read_bytes() == b"fixed" and len(list(root.iterdir())) == 2


@pytest.mark.integration
@pytest.mark.parametrize("step", range(1, 11))
def test_first_failure_stops_and_redacts(package, tmp_path, monkeypatch, capsys, step):
    m = package("maintenance")
    operation = m.Maintenance(
        "upgrade", tmp_path, "b" * 64, tmp_path / "bundle", [], tmp_path, tmp_path
    )

    def execute():
        for _ in range(step):
            operation.advance()
        raise RuntimeError("sensitive-value")

    monkeypatch.setattr(operation, "execute", execute)
    monkeypatch.setattr(m, "git", lambda *_: "a" * 40)
    assert operation.main() == 1
    text = capsys.readouterr().out
    assert f"UPGRADE_FAILED restart=no step={step} " in text
    assert "action=" in text and "elapsed=" in text and "backup=none" in text
    assert "sensitive-value" not in text and "UPGRADE_OK" not in text


@pytest.mark.contract
@pytest.mark.parametrize("version", ["0.1.0", "0.1.1"])
async def test_probe_rejects_missing_tool(package, version):
    from types import SimpleNamespace as Obj
    from unittest.mock import AsyncMock

    session = AsyncMock()
    session.initialize.return_value = Obj(
        server_info=Obj(name="zhenzhen-seedancevideo-mcp"),
        protocol_version="2025-11-25",
        capabilities=Obj(tools=True),
    )
    session.list_tools.return_value = Obj(tools=[], next_cursor=None)
    with pytest.raises(ValueError, match="schema"):
        await package("smoke").discover(session, version)
    session.call_tool.assert_not_called()


@pytest.mark.component
def test_stop_locks_and_state_identity(package, tmp_path, monkeypatch):
    from contextlib import ExitStack

    import pywintypes

    state = package("maintenance_state")
    app = tmp_path / "app"
    app.mkdir()
    db = tmp_path / "ZhenzhenSeedanceVideo/state"
    db.parent.mkdir()
    monkeypatch.setattr(state, "run", lambda *_: str(app / "python.exe"))
    with ExitStack() as stack:
        with pytest.raises(ValueError, match="process active"):
            state.stopped(stack, app, db)
        with pytest.raises(pywintypes.error):
            state.exclusive(stack, db.parent / "runtime/startup.lock", create=True)
    with ExitStack() as stack:
        lock = app / "maintenance.lock"
        state.exclusive(stack, lock, create=True)
        with pytest.raises(pywintypes.error):
            state.exclusive(stack, lock, create=True)


@pytest.mark.component
def test_private_install_rehearsal_requires_immutable_lock(package, tmp_path, monkeypatch):
    recovery = package("recovery")
    lock = tmp_path / "uv.lock"
    lock.write_bytes(b"approved")
    calls = []

    def run(*args, **kwargs):
        calls.append(args)
        lock.write_bytes(b"rewritten")

    monkeypatch.setattr(recovery, "run", run)
    with pytest.raises(ValueError, match="lock drift"):
        recovery.install_env(tmp_path, "uv", tmp_path / "cache", True)
    assert len(calls) == 1 and "--offline" in calls[0] and "--locked" in calls[0]


@pytest.mark.component
@pytest.mark.parametrize("payload", ["old", "wrong-entry", "global"])
def test_independent_identity_refuses_wrong_entry(package, monkeypatch, tmp_path, payload):
    v = package("verify_upgrade")
    monkeypatch.setattr(v, "clean", lambda root: "c" * 40)
    monkeypatch.setattr(v, "version", lambda *args: "0.1.0" if payload == "old" else "0.1.1")
    monkeypatch.setattr(v, "run", lambda *args: "GLOBAL" if payload == "global" else "IDENTITY_OK")
    exe = tmp_path / ".venv/Scripts/zhenzhen-seedance-video.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"wrong Python")
    with pytest.raises(ValueError):
        v.verify(tmp_path, "0.1.1", "c" * 40)


@pytest.mark.component
def test_missing_and_tampered_qualification(package, monkeypatch):
    m = package("maintenance_release")
    m.ci.api = lambda *_: dict(draft=True, tag_name="v0.1.1")
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **kw: pytest.fail("must not download"))
    with pytest.raises(ValueError):
        m.verify_release("v0.1.1", "a" * 40, "f" * 64)


@pytest.mark.component
def test_unknown_installation_and_reparse_alias(package, tmp_path):
    state = package("maintenance_state")
    with pytest.raises(ValueError):
        state.absolute(tmp_path / "x" / ".." / "output")
    assert state.overlap(tmp_path / "work", tmp_path / "work" / "output")
    assert not state.overlap(tmp_path / "work", tmp_path / "work-copy")


@pytest.mark.contract
def test_no_package_authority_from_local_tag(package, tmp_path, monkeypatch):
    source = package("maintenance_release")
    monkeypatch.setattr(
        source, "git", lambda _, cmd, *args: "refs/tags/v0.1.1" if cmd == "tag" else "a" * 40
    )
    monkeypatch.setattr(source, "verify_release", lambda *_: pytest.fail("untrusted tag"))
    with pytest.raises(ValueError, match="conflicting"):
        source.destination(tmp_path, "v0.1.1", "b" * 40, "c" * 64)


@pytest.mark.component
def test_no_manifest_without_backup_readback(package, tmp_path, monkeypatch):
    state = package("maintenance_state")
    data = tmp_path / "clip"
    data.write_bytes(b"evidence")
    state.home().mkdir()
    monkeypatch.setattr(state, "load", lambda *_: None)
    with pytest.raises(ValueError, match="backup mismatch"):
        state.save([data], dict(items=state.entries([data])))
    assert data.read_bytes() == b"evidence"


@pytest.mark.component
@pytest.mark.parametrize(
    "kind",
    [
        "low-space",
        "bad-seal",
        "wrong-root",
        "new-files",
        "changed-sha",
        "old-format",
        "already-restored",
        "stale-restored",
        "before-intent",
        "after-intent",
        "partial",
        "missing-entry",
        "concurrent-write",
        "installation-failed",
        "timeout",
    ],
)
def test_recovery_boundaries(package, tmp_path, monkeypatch, kind, capsys):
    import subprocess
    from types import SimpleNamespace as Obj

    m = package("maintenance")
    root = tmp_path / "app"
    root.mkdir()
    (root / ".git").mkdir()
    home = tmp_path / "private"
    home.mkdir()
    data = tmp_path / "files"
    data.mkdir()
    snapshot = m.state.entries([data])
    manifest = home / "record" / "manifest.json"
    before = m.MATRIX["source_sha"]
    after = "e" * 40
    current = before if kind in ("after-intent", "already-restored") else after
    record = dict(
        root=str(root),
        id="record",
        state=str(tmp_path / "local/state"),
        output=str(data),
        before=before,
        after=after,
        branch="",
        qualification={"sha": after},
        history=m.MATRIX["source_evidence"],
        schema=m.state.SCHEMA_VERSION,
        format=1,
        pin="digest",
        paths=[str(data)],
        items=snapshot,
        instance=(root / ".git").stat().st_ino,
        version=m.MATRIX["source"],
    )
    if kind == "wrong-root":
        record["root"] = "other"
    if kind == "old-format":
        record["format"] = 0
    if kind == "changed-sha":
        current = "f" * 40
    if kind == "new-files":
        (data / "extra").write_bytes(b"new")
    calls = []

    def load(*_):
        if kind == "bad-seal":
            raise ValueError("invalid seal")
        return record

    def phase(*_):
        if kind == "before-intent":
            raise FileNotFoundError
        if kind in ("already-restored", "stale-restored"):
            return "restored"
        return "switching"

    def retained(*_):
        cache = home / "cache"
        cache.mkdir()
        if kind == "concurrent-write":
            (data / "extra").write_bytes(b"new")
        return "uv", cache

    def install(*_):
        calls.append("install")
        if kind == "installation-failed":
            raise OSError

    def independent(name, *_):
        if name == "smoke.py":
            if kind == "timeout":
                raise subprocess.TimeoutExpired("probe", 60)
            return "DISCOVERY_OK"
        return "VERSION_OK"

    monkeypatch.setattr(m, "preflight", lambda *_: None)
    monkeypatch.setattr(m, "git", lambda *_: current)
    monkeypatch.setattr(m, "branch_ref", lambda *_: "")
    monkeypatch.setattr(m, "dependencies", lambda *_: None)
    monkeypatch.setattr(m, "independent", independent)
    monkeypatch.setattr(m, "install", install)
    monkeypatch.setattr(m, "inspect_tool", lambda role, path: dict(path=path, role=role))
    monkeypatch.setattr(m.source, "clean", lambda *_: before if calls else current)
    monkeypatch.setattr(m.source, "version", lambda *_: m.MATRIX["source"])
    monkeypatch.setattr(m.source, "check_schema", lambda *_: None)
    monkeypatch.setattr(m.source, "check_collision", lambda *_: None)
    monkeypatch.setattr(m.state, "home", lambda: home)
    monkeypatch.setattr(m.state, "stopped", lambda *_: None)
    monkeypatch.setattr(m.state, "layout", lambda *_: [data])
    monkeypatch.setattr(m.state, "load", load)
    monkeypatch.setattr(m.recovery, "phase", phase)
    monkeypatch.setattr(m.recovery, "retained", retained)
    monkeypatch.setattr(m.recovery, "journal", lambda folder, phase: calls.append(phase))
    if kind == "low-space":
        monkeypatch.setattr(m.shutil, "disk_usage", lambda *_: Obj(free=0))
    tools = [dict(path="test", role=role) for role in ("launcher", "target", "restore")]
    op = m.Maintenance(
        "rollback",
        root,
        "digest",
        tmp_path / "tool.zip",
        tools,
        tmp_path / "local/state",
        data,
        manifest,
    )
    result = op.main()
    message = capsys.readouterr().out
    if kind in {"partial", "missing-entry"}:
        assert result == 0 and calls == ["restoring", "install", "restored"]
        assert message.count(f"ROLLBACK_OK {before} record") == 1
    else:
        assert result == 1 and "ROLLBACK_OK" not in message
        assert calls == (
            ["restoring", "install"] if kind in {"installation-failed", "timeout"} else []
        )
    reasons = {
        "already-restored": "ALREADY_RESTORED",
        "stale-restored": "RESTORED_HEAD_CHANGED",
        "wrong-root": "INSTANCE_OR_REVISION_MISMATCH",
        "old-format": "USE_ORIGINAL_MAINTENANCE_TOOL",
        "new-files": "BUSINESS_STATE_CHANGED",
    }
    if kind in reasons:
        assert "reason=" + reasons[kind] in message
    if kind == "after-intent":
        assert "original-intact" in message
    if kind in {"new-files", "concurrent-write"}:
        assert (data / "extra").read_bytes() == b"new"


@pytest.mark.component
def test_doctor_reads_only_matching_sealed_metadata(package, tmp_path, monkeypatch):
    cli = package("cli")
    state = package("maintenance_state")
    recovery = package("recovery")
    root = tmp_path / "app"
    (root / ".git").mkdir(parents=True)
    other = tmp_path / "other"
    (other / ".git").mkdir(parents=True)
    state.home().mkdir()
    record = dict(
        root=str(root),
        instance=(root / ".git").stat().st_ino,
        before="a",
        after="b",
        format=1,
        items={},
    )
    folder = state.home() / state.save([], record)
    recovery.journal(folder, "installed")

    def forbidden(*args):
        pytest.fail("doctor must not rehearse recovery")

    monkeypatch.setattr(state, "verify", forbidden)
    before = state.entries([folder])
    assert cli.recovery_info(root, "a")["records"][0]["id"] == folder.name
    assert not cli.recovery_info(other, "a")["records"]
    assert cli.recovery_info(root, "c")["records"][0]["action"] == "revision mismatch"
    assert state.entries([folder]) == before
    (folder / "seal").write_bytes(b"invalid")
    assert cli.recovery_info(root, "a")["status"] == "unknown"


@pytest.mark.component
@pytest.mark.parametrize("issue", ["legacy", "seal", "manifest", "progress", "missing", "unknown"])
def test_doctor_mixed_records_are_order_independent_and_read_only(
    package, tmp_path, monkeypatch, issue
):
    import itertools
    import json
    import subprocess

    cli = package("cli")
    state = package("maintenance_state")
    recovery = package("recovery")
    root = tmp_path / "app"
    (root / ".git").mkdir(parents=True)
    (root / ".env").write_bytes(b"synthetic-secret")
    (root / "uv.lock").write_bytes(b"locked")
    db = tmp_path / "tasks.sqlite3"
    db.write_bytes(b"business sentinel")
    home = state.home()
    home.mkdir()
    record = dict(
        root=str(root),
        instance=(root / ".git").stat().st_ino,
        before="a",
        after="b",
        items={},
        format=1,
    )
    first, last = [home / state.save([], record.copy()) for _ in range(2)]
    recovery.journal(first, "installed")
    recovery.journal(last, "restored")
    if issue == "legacy":
        del record["format"]
    special = home / state.save([], record)
    if issue == "seal":
        (special / "seal").write_bytes(b"bad seal")
    elif issue == "manifest":
        (special / "manifest.json").unlink()
    elif issue == "progress":
        (special / "progress").write_bytes(b"bad progress")
    elif issue == "unknown":
        recovery.journal(special, "synthetic-secret")
    # Missing progress is normal for legacy manifests only.
    tools = home / ("f" * 32)
    tools.mkdir()
    (tools / "maintenance.zip").touch()

    def forbidden(*args, **kwargs):
        pytest.fail("read-only diagnostic attempted a subprocess or backup verification")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(state, "verify", forbidden)
    snapshot = state.entries([root, db, home])
    iterdir = Path.iterdir
    reference = None
    for order in itertools.permutations((first, special, last)):
        with monkeypatch.context() as scoped:
            scoped.setattr(
                Path,
                "iterdir",
                lambda path, order=order: iter((*order, tools)) if path == home else iterdir(path),
            )
            report = cli.recovery_info(root, "b")
        assert state.entries([root, db, home]) == snapshot
        assert "synthetic-secret" not in json.dumps(report)
        assert report["status"] == ("metadata only" if issue == "legacy" else "unknown")
        rows = {row["id"]: row for row in report["records"]}
        assert rows[first.name]["phase"] == "installed"
        assert rows[last.name]["phase"] == "restored"
        assert tools.name not in rows
        if issue in ("seal", "manifest"):
            assert special.name not in rows
        else:
            assert rows[special.name]["phase"] == "unknown"
            assert rows[special.name]["action"] == (
                "use original tool" if issue == "legacy" else "inspect incomplete record"
            )
        if reference is None:
            reference = report
        assert report == reference


@pytest.mark.component
def test_isolate_only_recognized_environment(package, tmp_path):
    recovery = package("recovery")
    (tmp_path / ".git").mkdir()
    assert recovery.isolate_environment(tmp_path) is None
    env = tmp_path / ".venv"
    env.mkdir()
    (env / "marker").write_bytes(b"preserved")
    with pytest.raises(ValueError, match="unrecognized"):
        recovery.isolate_environment(tmp_path)
    (env / "pyvenv.cfg").touch()
    saved = recovery.isolate_environment(tmp_path)
    assert not env.exists() and (saved / "marker").read_bytes() == b"preserved"
