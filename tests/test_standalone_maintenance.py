"""Exercise the standalone namespace without adding it to the application's environment."""

import importlib
import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(name="package")
def package(tmp_path, monkeypatch):
    # Match Hatch force-includes while measuring the actual maintenance sources.
    monkeypatch.syspath_prepend(str(ROOT / "maintenance/src"))
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    for name in ("config", "windows_security", "ownership"):
        src = ROOT / "src/zhenzhen_seedance_video"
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
def test_historical_requires_old_proof_only_for_source(package):
    source = package("maintenance_release")
    sha = source.MATRIX["sources"][0]["sha"]
    assert len(source.historical("0.1.0", sha)["files"]) == 4
    for version, revision in (("0.1.1", sha), ("0.1.0", "0" * 40)):
        with pytest.raises(ValueError):
            source.historical(version, revision)
    source.MATRIX["sources"][0]["files"].pop("qualification.json")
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
        return cli.MATRIX["sources"][0]["sha"]

    monkeypatch.setattr(cli.source, "origin", lambda *_: True)
    monkeypatch.setattr(cli.source, "local_tag_matches", lambda *_: True)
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
            "v" + cli.MATRIX["target"],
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
@pytest.mark.parametrize("version", ["0.1.0", "0.1.1", "0.1.2"])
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
        "old-proof",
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
    before = m.MATRIX["sources"][0]["sha"]
    after = "e" * 40
    current = before if kind in ("after-intent", "already-restored") else after
    record: dict = dict(
        root=str(root),
        id="record",
        state=str(tmp_path / "local/state"),
        output=str(data),
        before=before,
        after=after,
        branch="",
        qualification={"sha": after, "schema": 5, "maintenance_version": m.MATRIX["target"]},
        tag="v" + m.MATRIX["target"],
        history=m.MATRIX["sources"][0],
        schema=m.state.SCHEMA_VERSION,
        format=2,
        pin="digest",
        paths=[str(data)],
        items=snapshot,
        instance=(root / ".git").stat().st_ino,
        version=m.MATRIX["sources"][0]["version"],
    )
    monkeypatch.setattr(m.recovery, "batch", lambda *_: None)
    if kind == "wrong-root":
        record["root"] = "other"
    if kind == "old-proof":
        record["qualification"]["schema"] = 4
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
    monkeypatch.setattr(m.source, "version", lambda *_: m.MATRIX["sources"][0]["version"])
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
        "old-proof": "USE_ORIGINAL_MAINTENANCE_TOOL",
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
    record: dict = dict(
        root=str(root),
        instance=(root / ".git").stat().st_ino,
        before="a",
        after="b",
        tag="v" + recovery.MATRIX["target"],
        qualification=dict(schema=5, maintenance_version=recovery.MATRIX["target"]),
        format=2,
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
    record: dict = dict(
        root=str(root),
        instance=(root / ".git").stat().st_ino,
        before="a",
        after="b",
        tag="v" + recovery.MATRIX["target"],
        qualification=dict(schema=5, maintenance_version=recovery.MATRIX["target"]),
        items={},
        format=2,
    )
    first, last = [home / state.save([], record.copy()) for _ in range(2)]
    recovery.journal(first, "installed")
    recovery.journal(last, "restored")
    if issue == "legacy":
        record["qualification"] = dict(schema=4, maintenance_version="0.1.2")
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


@pytest.mark.contract
@pytest.mark.parametrize(
    "issue",
    [
        "valid",
        "missing",
        "duplicate",
        "migration",
        "protocol",
        "lock",
        "revision",
        "assets",
        "schema",
        "swapped",
    ],
)
def test_exact_matrix(package, issue):
    m = package("maintenance_release")
    rows = m.MATRIX["sources"]
    assert [len(m.historical(row["version"], row["sha"])["files"]) for row in rows] == [4, 5, 5]
    row = rows[1]
    if issue == "valid":
        return
    if issue == "missing":
        rows.pop(1)
    elif issue == "duplicate":
        rows.append(row.copy())
    elif issue == "swapped":
        row["files"] = rows[0]["files"]
    elif issue == "schema":
        row["schema"] = 2
    elif issue == "assets":
        row["files"].pop("seedance-maintenance-0.1.1-win_amd64.zip")
    elif issue == "revision":
        row["sha"] = "f" * 40
    else:
        row[issue] = "unknown"
    with pytest.raises(ValueError):
        m.historical("0.1.1", "bcf986a5bccbaec911de29421358c7f9abbe1086")


@pytest.mark.component
def test_reject_stale_batch(package):
    r = package("recovery")
    r.state.home().mkdir()
    record = dict(instance=42, root="sample", id="first")
    r.batch(record, publish=True)
    second = dict(record, id="second")
    r.batch(second, publish=True)
    with pytest.raises(ValueError, match="stale"):
        r.batch(record)
    r.batch(second)


@pytest.mark.contract
@pytest.mark.parametrize(
    "issue",
    [
        "clean",
        "bad-tag",
        "unpublished",
        "fork",
        "mixed",
        "missing",
        "wrong-job",
        "wrong-sha",
        "extra",
        "tampered",
        "old",
        "signature",
        "wrong-sums",
        "legacy",
        "old-push",
        "pr-drift",
        "parent-drift",
        "empty-check",
        "gate-mixed",
        "missing-batch",
        "missing-matrix",
        "wrong-uv",
        "missing-dev",
        "repeat-dev",
        "bad-dev",
        "no-link",
        "partial",
        "main",
    ],
)
def test_anonymous_evidence(package, tmp_path, monkeypatch, issue):
    import json

    import ci_candidate as candidate

    tmp_path = tmp_path / "assets"
    tmp_path.mkdir()

    monkeypatch.syspath_prepend(str(ROOT / "tests/fixtures"))
    b = importlib.import_module("v4_bootstrap")
    sha = "a" * 40
    tag = "v0.1.2"

    def write(name, raw) -> dict:
        (tmp_path / name).write_bytes(raw)
        return dict(size=len(raw), sha256=b.digest(raw))

    bundle = "seedance-maintenance-0.1.2-win_amd64.zip"
    files = {
        name: write(name, name.encode())
        for name in [
            bundle,
            "zhenzhen_seedancevideo_mcp-0.1.2.tar.gz",
            "zhenzhen_seedancevideo_mcp-0.1.2-py3-none-any.whl",
        ]
    }
    sums = "\n".join(pin["sha256"] + "  " + n for n, pin in files.items())
    files[b.SUMS] = write(b.SUMS, (sums if issue != "wrong-sums" else sums[:-1]).encode())
    from ci_simulation import historical_proof as simulated_proof

    proof = simulated_proof(b.REPO, tag, sha, files, "a" * 64)
    if issue in ("old", "legacy"):
        proof["schema"] = 2 if issue == "old" else 3
    if issue == "missing-dev":
        proof["main"].pop("integration")
    if issue == "repeat-dev":
        proof["main"]["integration"] *= 2
    if issue == "bad-dev":
        proof["main"]["integration"] = ["invalid"]
    if issue == "missing-batch":
        proof.pop("artifact_id")
    if issue == "missing-matrix":
        proof.pop("matrix_sha256")
    if issue == "wrong-uv":
        proof["main"]["toolchain"]["uv"] = "0.12.8"
    if issue == "old-push":
        proof["main_run_id"] = 10
    if issue == "partial":
        proof["main"]["counts"]["contract"]["discovered"] = 2
    if issue == "empty-check":
        proof["main"]["counts"]["integration"]["passed"] = 0
    pin = write(b.PROOF, json.dumps(proof).encode())
    monkeypatch.setattr(candidate.subprocess, "check_output", lambda *a, **kw: b"fixture")
    store: dict = candidate.routes(tmp_path, sha, tmp_path, proof)
    jobs = store["actions/runs/20/attempts/1/jobs"]["jobs"]
    if issue == "bad-tag":
        store["git/ref/tags/" + tag] = dict(object=dict(type="commit", sha="f" * 40))
    elif issue == "unpublished":
        store["releases/1"]["draft"] = True
    elif issue == "fork":
        store["actions/runs/20"]["head_repository"] = dict(full_name="fork")
    elif issue == "mixed":
        store["actions/runs/20"]["run_attempt"] = 2
    elif issue == "missing":
        jobs.pop()
    elif issue == "wrong-job":
        jobs[1]["conclusion"] = "skipped"
    elif issue == "wrong-sha":
        jobs[0]["head_sha"] = sha
    elif issue == "extra":
        store["releases/1/assets"].append(dict(id=99, name="extra"))
    elif issue == "tampered":
        store["releases/1/assets"][0]["digest"] = "sha256:" + "f" * 64
    elif issue == "signature":
        pin["sha256"] = "d" * 64
    elif issue == "main":
        store["actions/runs/10"]["event"] = "push"
    elif issue == "pr-drift":
        store["pulls/7"]["merge_commit_sha"] = "b" * 40
    elif issue == "parent-drift":
        store["git/commits/" + sha]["parents"].reverse()
    elif issue == "no-link":
        store["actions/runs/10"]["pull_requests"] = []
    elif issue == "gate-mixed":
        store["actions/runs/10"]["run_attempt"] = 2

    def fetch(url, *args):
        if url.startswith(b.API):
            return json.dumps(store[url[len(b.API) :].split("?")[0]]).encode()
        return (tmp_path / url.split("/")[-1]).read_bytes()

    monkeypatch.setattr(b, "fetch", fetch)
    if issue in ("clean", "no-link"):
        assert b.audit(tag, sha, pin, files[bundle]) == proof
    else:
        with pytest.raises(b.EvidenceError):
            b.audit(tag, sha, pin, files[bundle])


@pytest.mark.component
@pytest.mark.parametrize("status", [200, 302, 403, 429, 500, 0])
def test_public_transport(package, monkeypatch, status):
    import io

    b = package("bootstrap")
    calls = []

    class Reply(io.BytesIO):
        status: int

        def getheader(self, key):
            return {
                "Location": "https://bad.invalid/private?signature=hidden",
                "Retry-After": "15" if status == 429 else None,
            }.get(key)

    class Client:
        def __init__(self, host, timeout):
            assert host == "github.com" and timeout > 0

        def request(self, method, path, headers):
            assert method == "GET" and set(headers) == {"User-Agent"}
            calls.append(path)

        def getresponse(self):
            if not status:
                raise TimeoutError("secret")
            response = Reply(b"public")
            response.status = status
            return response

        def close(self):
            pass

    monkeypatch.setattr(b.http.client, "HTTPSConnection", Client)
    monkeypatch.setenv("GH_TOKEN", "sentinel")
    monkeypatch.setenv("GITHUB_TOKEN", "sentinel")
    if status == 200:
        assert b.fetch(f"https://github.com/{b.REPO}/releases/download/v1.2.3/test") == b"public"
    else:
        with pytest.raises(b.EvidenceError) as err:
            b.fetch(f"https://github.com/{b.REPO}/releases/download/v1.2.3/test")
        assert "secret" not in str(err.value) and "hidden" not in str(err.value)
        if status == 429:
            assert "seconds=15" in str(err.value)
    assert len(calls) == (1 if status else 2)


@pytest.mark.component
@pytest.mark.parametrize(
    "name", ["../escape", "wheels/sub/unsafe.whl", "file:stream", "C:/root", "wheels/a.whl"]
)
def test_bootstrap_rejects_unsafe_before_extract(package, tmp_path, name):
    import io

    b = package("bootstrap")
    tmp_path = tmp_path / "extract"
    tmp_path.mkdir()
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as z:
        z.writestr(name, b"")
        z.writestr("wheels/A.whl", b"")
    with pytest.raises(b.EvidenceError):
        b.unpack(blob.getvalue(), {}, tmp_path / "output")
    assert not list(tmp_path.iterdir())


@pytest.mark.contract
@pytest.mark.parametrize("public", [False, True])
def test_evidence_must_cover_every_origin_and_batch(package, tmp_path, public):
    import json

    import ci_candidate as gate

    folder = tmp_path / "frozen"
    folder.mkdir()
    proof = dict(version="0.1.2", attempt=1, run_id=3, regression_job=9, sha="f" * 40)
    (folder / gate.PROOF).write_text(json.dumps(proof))
    bundle = folder / "seedance-maintenance-0.1.2-win_amd64.zip"
    bundle.write_bytes(b"test")
    results = [
        dict(
            **({} if public else dict(rest=0, graphql=0, offline=0)),
            interruption=tool == "0.12.8",
            case="public" if public else "candidate",
            source=row["sha"],
            target=proof["sha"],
            bundle=gate.digest(bundle),
            tool=tool,
            run=3,
            attempt=1,
            job=9,
        )
        for tool in (["0.12.9"] if public else ["0.12.9", "0.12.8"])
        for row in gate.SOURCES
    ]
    gate.verify_results(results, folder, public=public)
    for incomplete in [results[:-1], results + [results[0]], results[1:] + results[:1]]:
        with pytest.raises(ValueError):
            gate.verify_results(incomplete, folder, public=public)
    for field in ("case", "source", "target", "bundle", "run", "job", "attempt", "tool"):
        with pytest.raises(ValueError):
            gate.verify_results(
                [{**results[0], field: "wrong"}, *results[1:]], folder, public=public
            )


@pytest.mark.component
def test_origin_and_local_tag_are_not_guessed(package, tmp_path, monkeypatch):
    m = package("maintenance_release")
    row = m.MATRIX["sources"][0]
    monkeypatch.setattr(m, "git", lambda root, *a: m.ORIGIN if a[0] == "config" else "other")
    assert not m.origin(tmp_path)
    assert not m.local_tag_matches(tmp_path, row)
    with pytest.raises(ValueError, match="source tag"):
        m.check_source(tmp_path, row)


@pytest.mark.component
def test_sentinel_env_never_sent_to_git(package, tmp_path, monkeypatch):
    m = package("maintenance_release")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:8080")
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "GIT_ASKPASS", "GIT_CONFIG_PARAMETERS"):
        monkeypatch.setenv(key, "sentinel")

    def run(args, **kw):
        assert "sentinel" not in kw["env"].values()
        assert kw["env"]["GIT_TERMINAL_PROMPT"] == "0"
        assert kw["env"]["GIT_CONFIG_NOSYSTEM"] == "1"
        assert "credential.helper=" in args
        return m.subprocess.CompletedProcess(args, 0, b"test")

    monkeypatch.setattr(m.subprocess, "run", run)
    assert m.git(tmp_path, "fetch", m.ORIGIN) == "test"


@pytest.fixture
def maintenance_instance(package, tmp_path, monkeypatch):
    """Real local Git refs and sealed Windows records, synthetic release and installer."""
    from types import SimpleNamespace

    m = package("maintenance")
    root = tmp_path / "app"
    root.mkdir()
    home = tmp_path / "private"
    home.mkdir()
    data = tmp_path / "outputs"
    data.mkdir()
    (data / "video").write_bytes(b"original")
    snapshot = m.state.entries([data])

    def git(*args):
        return m.git(root, *args)

    git("init", "--template=", "-b", "original")
    git("remote", "add", "origin", m.source.ORIGIN)
    tree = git("write-tree")

    def revision(*parents):
        return git(
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit-tree",
            tree,
            *parents,
            "-m",
            "fixture",
        )

    old = revision()
    new = revision("-p", old)
    git("update-ref", "HEAD", old)
    target = "v9.9.9"
    monkeypatch.setitem(m.MATRIX, "target", target[1:])
    git("update-ref", "refs/tags/" + target, new)
    controls = SimpleNamespace(
        root=root,
        home=home,
        git=git,
        old=old,
        new=new,
        target=target,
        data=data,
        changes=[],
        checks=[],
        snapshot=snapshot,
        fault="",
        m=m,
    )

    def retained(*_):
        cache = home / "scratch"
        cache.mkdir()
        return "uv", cache

    def dependencies(*_):
        if controls.fault == "broken":
            raise m.EnvironmentDamage

    def install(*_):
        controls.changes.append(git("rev-parse", "HEAD"))
        if controls.fault == "broken":
            controls.fault = ""
        elif controls.fault == "sync":
            controls.fault = "broken"
            raise OSError("interrupted sync")

    def independent(name, *_):
        controls.checks.append(name)
        if name == "smoke.py":
            if controls.fault == "probe":
                raise TimeoutError
            return "DISCOVERY_OK"
        return "VERSION_OK"

    journal = m.recovery.journal

    def write_phase(folder, phase):
        if phase == "restored" and controls.fault == "journal":
            raise OSError("interrupted journal")
        journal(folder, phase)

    (tmp_path / "bundle").write_bytes(b"fixture")

    def configure(version):
        row = next(r for r in m.MATRIX["sources"] if r["version"] == version)
        monkeypatch.setitem(row, "sha", old)
        git("update-ref", "refs/tags/" + row["tag"], old)
        monkeypatch.setattr(
            m.source, "version", lambda _, sha: version if sha == old else target[1:]
        )
        return row["tag"]

    reports = [dict(role=r, path="uv") for r in ("launcher", "target", "restore")]
    monkeypatch.setattr(m, "inspect_tool", lambda role, path: dict(role=role, path=path))

    def run(*args):
        return m.Maintenance(
            "rollback" if args else "upgrade",
            root,
            "pin",
            tmp_path / "bundle",
            reports,
            tmp_path / "local/state",
            data,
            *(args or (target, new, {})),
        ).main()

    controls.configure = configure
    controls.run = run
    monkeypatch.setattr(m, "preflight", lambda *_: None)
    monkeypatch.setattr(m, "dependencies", dependencies)
    monkeypatch.setattr(m, "independent", independent)
    monkeypatch.setattr(m.source, "remote_tags", lambda *_: None)
    monkeypatch.setattr(m.source, "check_source", lambda *_: None)
    monkeypatch.setattr(m.source, "check_schema", lambda *_: None)
    monkeypatch.setattr(
        m.source,
        "destination",
        lambda *_: {"sha": new, "schema": 5, "maintenance_version": target[1:]},
    )
    monkeypatch.setattr(
        m.source,
        "verify_release",
        lambda *_: {"sha": new, "schema": 5, "maintenance_version": target[1:]},
    )
    monkeypatch.setattr(m.state, "home", lambda: home)
    monkeypatch.setattr(m.state, "stopped", lambda *_: None)
    monkeypatch.setattr(m.state, "layout", lambda *_: [data])
    monkeypatch.setattr(m.recovery, "prepare", lambda *_: None)
    monkeypatch.setattr(m.recovery, "retained", retained)
    monkeypatch.setattr(m.recovery, "install_env", install)
    monkeypatch.setattr(m.recovery, "journal", write_phase)
    return controls


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["source", "target", "delete", "branch", "ancestry"])
def test_late_git_drift_stops_before_switch(maintenance_instance, monkeypatch, capsys, fault):
    c = maintenance_instance
    tag = c.configure("0.1.0")

    def verify(*_):
        if fault == "source":
            c.git("update-ref", "refs/tags/" + tag, c.new)
        elif fault == "target":
            c.git("update-ref", "refs/tags/" + c.target, c.old)
        elif fault == "delete":
            c.git("update-ref", "-d", "refs/tags/" + tag)
        elif fault == "branch":
            c.git("switch", "-c", "other")
        else:
            (c.root / ".git/shallow").write_bytes((c.new + chr(10)).encode())
        return {"sha": c.new, "schema": 5, "maintenance_version": c.target[1:]}

    monkeypatch.setattr(c.m.source, "verify_release", verify)
    assert c.run() == 1
    output = capsys.readouterr().out
    assert "UPGRADE_FAILED restart=no step=6" in output and "UPGRADE_OK" not in output
    assert c.git("rev-parse", "HEAD") == c.old and not c.changes
    assert not list(c.home.glob("*/progress")) and not list(c.home.glob("*.current"))
    assert not (c.home / "scratch").exists()
    assert c.m.state.entries([c.data]) == c.snapshot


@pytest.mark.integration
@pytest.mark.parametrize("version", ["0.1.0", "0.1.1", "0.1.2"])
@pytest.mark.parametrize("fault", ["sync", "probe", "journal"])
def test_resume_same_rollback(maintenance_instance, version, fault, capsys):
    c = maintenance_instance
    c.configure(version)
    if version == "0.1.1":
        c.git("switch", "--detach", c.old)
    assert c.run() == 0
    capsys.readouterr()
    (manifest,) = c.home.glob("*/manifest.json")
    seal = manifest.read_bytes()
    c.fault = fault
    assert c.run(manifest) == 1
    failed = capsys.readouterr().out
    assert "ROLLBACK_FAILED restart=no" in failed and "ROLLBACK_OK" not in failed
    expected_step = {"sync": 6, "probe": 9, "journal": 10}[fault]
    assert f"step={expected_step} " in failed
    assert c.m.recovery.phase(manifest.parent) == "restoring"
    assert c.git("rev-parse", "HEAD") == c.old
    assert c.changes == [c.new, c.old]
    extra = c.data / "added"
    extra.write_bytes(b"keep")
    assert c.run(manifest) == 1 and "BUSINESS_STATE_CHANGED" in capsys.readouterr().out
    assert extra.read_bytes() == b"keep" and c.changes == [c.new, c.old]
    extra.unlink()
    if fault != "sync":
        c.fault = ""

        def no_switch(*args):
            pytest.fail("intact environment must not be switched or replaced")

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(c.m, "install", no_switch)
            patch.setattr(c.m.recovery, "isolate_environment", no_switch)
            c.checks.clear()
            result = c.run(manifest)
    else:
        c.checks.clear()
        result = c.run(manifest)
    assert result == 0
    assert f"ROLLBACK_OK {c.old} {manifest.parent.name}" in capsys.readouterr().out
    assert c.checks[-2:] == ["verify_upgrade.py", "smoke.py"]
    assert c.m.recovery.phase(manifest.parent) == "restored"
    assert c.changes == [c.new, c.old] + ([c.old] if fault == "sync" else [])
    assert manifest.read_bytes() == seal and c.m.state.entries([c.data]) == c.snapshot
    progress = (manifest.parent / "progress").read_bytes()
    assert c.run(manifest) == 1 and "ALREADY_RESTORED" in capsys.readouterr().out
    assert (manifest.parent / "progress").read_bytes() == progress
    assert c.changes == [c.new, c.old] + ([c.old] if fault == "sync" else [])


@pytest.mark.integration
@pytest.mark.parametrize("version", ["0.1.0", "0.1.1", "0.1.2"])
@pytest.mark.parametrize("gate", ["dependencies", "independent"])
def test_resume_unknown_environment(maintenance_instance, version, gate, monkeypatch, capsys):
    import subprocess

    c = maintenance_instance
    c.configure(version)
    if version == "0.1.1":
        c.git("switch", "--detach", c.old)
    assert c.run() == 0
    (manifest,) = c.home.glob("*/manifest.json")
    c.fault = "journal"
    assert c.run(manifest) == 1
    assert "ROLLBACK_FAILED restart=no step=10" in capsys.readouterr().out
    c.fault = ""
    progress = manifest.parent / "progress"
    assert c.m.recovery.phase(manifest.parent) == "restoring"
    files = [manifest, manifest.parent / "seal", progress, *c.home.glob("*.current")]
    before = [file.read_bytes() for file in files]

    def forbidden(*_):
        pytest.fail("uncertain check must not replace the original environment")

    monkeypatch.setattr(c.m, "install", forbidden)
    monkeypatch.setattr(c.m.recovery, "isolate_environment", forbidden)
    for fault in (
        subprocess.TimeoutExpired("private-marker", 60),
        PermissionError("private-marker"),
    ):
        with monkeypatch.context() as attempt:

            def unavailable(*args, error=fault):
                raise error

            attempt.setattr(c.m, gate, unavailable)
            attempt.setattr(c.m.recovery, "retained", forbidden)
            attempt.setattr(c.m.recovery, "journal", forbidden)
            assert c.run(manifest) == 1
        msg = capsys.readouterr().out
        assert "ROLLBACK_FAILED restart=no step=5 reason=ENVIRONMENT_UNVERIFIED" in msg
        assert f"backup={manifest.parent.name}" in msg
        assert "private-marker" not in msg and "ROLLBACK_OK" not in msg
        assert [file.read_bytes() for file in files] == before
        assert c.git("rev-parse", "HEAD") == c.old and c.changes == [c.new, c.old]
        assert c.m.state.entries([c.data]) == c.snapshot

    c.checks.clear()
    assert c.run(manifest) == 0
    assert f"ROLLBACK_OK {c.old} {manifest.parent.name}" in capsys.readouterr().out
    assert c.checks[-2:] == ["verify_upgrade.py", "smoke.py"]
    assert c.m.recovery.phase(manifest.parent) == "restored"
    assert c.run(manifest) == 1 and "ALREADY_RESTORED" in capsys.readouterr().out
    assert c.changes == [c.new, c.old] and c.m.state.entries([c.data]) == c.snapshot


@pytest.mark.unit
@pytest.mark.parametrize(
    "case,expected",
    [
        ("complete", "INTACT"),
        ("missing-python", "DAMAGED"),
        ("missing-entry", "DAMAGED"),
        ("record-damage", "DAMAGED"),
        ("invalid-output", "UNVERIFIED"),
        ("tool-missing", "UNVERIFIED"),
        ("check-exit", "UNVERIFIED"),
        ("entry-exit", "UNVERIFIED"),
        ("unexpected-identity", "UNVERIFIED"),
        ("permission", "UNVERIFIED"),
    ],
)
def test_environment_evidence(package, tmp_path, monkeypatch, case, expected):
    import subprocess

    m = package("maintenance")
    scripts = tmp_path / ".venv/Scripts"
    scripts.mkdir(parents=True)
    if case != "missing-python":
        (scripts / "python.exe").touch()
    if case != "missing-entry":
        (scripts / "zhenzhen-seedance-video.exe").touch()
    monkeypatch.setattr(m.source, "clean", lambda *_: "sha")

    def run(*args, **kw):
        if case == "tool-missing":
            raise FileNotFoundError
        if case == "check-exit":
            raise subprocess.CalledProcessError(1, "uv")
        if case == "entry-exit" and "seedance_maintenance.verify_upgrade" in args:
            raise subprocess.CalledProcessError(1, "verify")
        if m.VERIFY_FILES in args:
            return {"record-damage": "FILES_DAMAGED", "invalid-output": "unknown"}.get(
                case, "FILES_OK"
            )
        return "unknown" if case == "unexpected-identity" else "VERSION_OK"

    monkeypatch.setattr(m, "run", run)
    if case == "permission":

        def denied(*args, **kw):
            raise PermissionError

        with monkeypatch.context() as patch:
            patch.setattr(Path, "stat", denied)
            status = m.original_environment(tmp_path, "sha", "uv", "0.1.1")
    else:
        status = m.original_environment(tmp_path, "sha", "uv", "0.1.1")
    assert status.name == expected


@pytest.mark.component
@pytest.mark.parametrize("contents", [b"good", b"bad", b"fake", None])
def test_record_checker_in_child_interpreter(package, tmp_path, contents):
    import base64
    import hashlib
    import subprocess

    metadata = tmp_path / "example-1.dist-info"
    metadata.mkdir()
    digest = base64.urlsafe_b64encode(hashlib.sha256(b"good").digest()).decode().rstrip("=")
    (metadata / "RECORD").write_text(f"example.py,sha256={digest},4" + chr(10), encoding="utf8")
    if contents is not None:
        (tmp_path / "example.py").write_bytes(contents)
    setup = """import functools, importlib.metadata as md, sys
sys.prefix=sys.argv[1]
md.distributions=functools.partial(md.distributions,path=[sys.prefix])
"""
    output = subprocess.check_output(
        [sys.executable, "-I", "-B", "-c", setup + package("maintenance").VERIFY_FILES, tmp_path],
        text=True,
        timeout=20,
    )
    assert output.strip() == ("FILES_OK" if contents == b"good" else "FILES_DAMAGED")


@pytest.mark.integration
def test_resume_partial_distribution_set(maintenance_instance, monkeypatch, capsys):
    c = maintenance_instance
    c.configure("0.1.2")
    names = [f"fixture{i}-1.dist-info" for i in range(31)]

    def prepare(root, record, *args):
        record["restore_inventory"] = names

    monkeypatch.setattr(c.m.recovery, "prepare", prepare)
    assert c.run() == 0
    (manifest,) = c.home.glob("*/manifest.json")
    seal = manifest.read_bytes()
    c.fault = "sync"
    assert c.run(manifest) == 1
    assert "ROLLBACK_FAILED restart=no step=6" in capsys.readouterr().out
    venv = c.root / ".venv"
    site = venv / "Lib/site-packages"
    site.mkdir(parents=True)
    (venv / "pyvenv.cfg").touch()
    scripts = venv / "Scripts"
    scripts.mkdir()
    for exe in ("python.exe", "zhenzhen-seedance-video.exe"):
        (scripts / exe).touch()
    for name in names[:21]:
        (site / name).mkdir()
    c.fault = ""
    with monkeypatch.context() as patch:

        def denied(*_):
            raise PermissionError

        patch.setattr(c.m.recovery, "distribution_inventory", denied)
        assert c.run(manifest) == 1
        assert "ENVIRONMENT_UNVERIFIED" in capsys.readouterr().out
        assert len(list(site.iterdir())) == 21
    original = c.m.recovery.install_env

    def rebuild(*args):
        assert args[-1] is True and not venv.exists()
        original(*args)
        for name in names:
            (site / name).mkdir(parents=True)

    monkeypatch.setattr(c.m.recovery, "install_env", rebuild)
    assert c.run(manifest) == 0
    assert f"ROLLBACK_OK {c.old} {manifest.parent.name}" in capsys.readouterr().out
    assert c.m.recovery.distribution_inventory(c.root) == sorted(names)
    assert manifest.read_bytes() == seal and c.m.state.entries([c.data]) == c.snapshot
