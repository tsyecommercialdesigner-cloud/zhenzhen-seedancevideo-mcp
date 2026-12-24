"""Personal workstation installation, migration and rollback using isolated fixtures."""

import sys
import zipfile
from pathlib import Path

import pytest
import test_standalone_maintenance as standalone

ROOT = Path(__file__).resolve().parents[1]
package_fixture = standalone.package


@pytest.mark.component
@pytest.mark.parametrize("required", [True, False])
def test_git_rehearsal_uses_source_dependency_markers(package, tmp_path, monkeypatch, required):
    from types import SimpleNamespace

    import packaging.markers as markers

    old = package("offline_source")
    scripts = tmp_path / "source/.venv/Scripts"
    scripts.mkdir(parents=True)
    root = scripts.parents[1]
    (scripts / "zhenzhen-seedance-video.exe").touch()
    (root / ".python-version").write_text("3.12.14")
    (root / "uv.lock").write_text(
        '[[package]]\nname = "zhenzhen-seedancevideo-mcp"\nversion = "0.1.3"\n'
    )
    for name in ("python.exe", "python312.dll"):
        (tmp_path / name).touch()
    condition = "python_version < '3.13'" if required else "python_full_version >= '3.14.0'"
    project = SimpleNamespace(
        name="zhenzhen-seedancevideo-mcp", version="0.1.3", requires=["absent; " + condition]
    )
    monkeypatch.setattr(old, "distributions", lambda **kwargs: [project])
    environment = markers.default_environment()
    environment.update(python_version="3.14", python_full_version="3.14.11")
    monkeypatch.setattr(markers, "default_environment", lambda: environment.copy())
    monkeypatch.setattr(
        old.subprocess, "check_output", lambda *a, **kw: "3.12.14\n" + str(tmp_path / "python.exe")
    )
    if required:
        with pytest.raises(ValueError, match="LOCKED_DEPENDENCY"):
            old.git_base(root)
    else:
        assert old.git_base(root)["alias"] == str(tmp_path / "python.exe")


@pytest.mark.component
@pytest.mark.parametrize(
    "phase",
    [
        "history",
        "moving",
        "publishing",
        "installed",
        "restoring",
        "new-data",
        "isolated",
        "recheck",
        "late",
        "unreadable",
    ],
)
def test_package_recovery(package, tmp_path, monkeypatch, phase):
    transfer = package("package_transfer")
    folder = transfer.state.home() / ("a" * 32)
    folder.mkdir(parents=True)
    (transfer.shared_root() / "runtime").mkdir(parents=True)
    root = tmp_path / "app"
    work = tmp_path / ".seedance-test"
    stage = work / "new"
    root.mkdir()
    stage.mkdir(parents=True)
    for place in [root, stage]:
        (place / ".env").write_bytes(b"placeholder")
    record = dict(
        root=str(root),
        work=str(work),
        id=folder.name,
        instance=root.stat().st_ino,
        next_identity=stage.stat().st_ino,
        route={},
        meta={},
        paths=[str(root / ".env")],
        items=transfer.state.entries([root / ".env"]),
    )
    monkeypatch.setattr(transfer, "writers", lambda root: [])
    monkeypatch.setattr(transfer, "paths_for", lambda path: [path / ".env"])
    monkeypatch.setattr(transfer, "preflight", lambda root, meta: {"route": {}})
    monkeypatch.setattr(transfer.installer, "probe", lambda *a: None)
    monkeypatch.setattr(transfer.installer, "verify_installation", lambda *a: None)
    monkeypatch.setattr(transfer.offline_source, "ensure", lambda *a: None)
    monkeypatch.setattr(transfer, "validate_origin", lambda *a: None)
    monkeypatch.setattr(transfer, "retained_source", lambda *a: None)
    monkeypatch.setattr(transfer, "probe_source", lambda *a: None)
    history_file = transfer.shared_root() / "runtime/upgrade-history.json"
    if phase == "history":
        from test_upgrade_compatibility import mixed

        db = transfer.shared_root() / "state"
        output = tmp_path / "historical"
        mixed(db, output)
        paths = [root / ".env", db, output]
        record.update(paths=list(map(str, paths)), items=transfer.state.entries(paths))
        monkeypatch.setattr(transfer, "paths_for", lambda path: [path / ".env", db, output])
    journal = transfer.recovery.journal
    journal(folder, "prepared")

    def interrupt(path, name):
        journal(path, name)
        if name == phase:
            raise InterruptedError

    if phase == "late":
        monkeypatch.setattr(transfer, "preflight", lambda *a: {"route": {"drift": True}})
        with pytest.raises(ValueError, match="LATE_CHANGE"):
            transfer.advance(record, folder, False)
        assert root.stat().st_ino == record["instance"] and stage.is_dir()
        assert not (transfer.shared_root() / "runtime/package.pending").exists()
        return
    if phase in ("moving", "publishing", "installed"):
        monkeypatch.setattr(transfer.recovery, "journal", interrupt)
        with pytest.raises(InterruptedError):
            transfer.advance(record, folder, False)
        monkeypatch.setattr(transfer.recovery, "journal", journal)
    for _ in range(2):
        assert transfer.advance(record, folder, False) == "verified"
        assert history_file.exists() == (phase == "history")
        assert root.stat().st_ino == record["next_identity"]
    if phase == "restoring":
        monkeypatch.setattr(transfer.recovery, "journal", interrupt)
        with pytest.raises(InterruptedError):
            transfer.advance(record, folder, True)
        monkeypatch.setattr(transfer.recovery, "journal", journal)
    if phase in ("isolated", "recheck", "unreadable"):
        with monkeypatch.context() as mp:

            def interrupt_restore(*a):
                raise PermissionError

            if phase == "isolated":
                rename = Path.rename

                def fail_between(path, target):
                    if path == work / "old":
                        raise PermissionError
                    return rename(path, target)

                mp.setattr(Path, "rename", fail_between)
            elif phase == "unreadable":
                mp.setattr(transfer, "retained_source", interrupt_restore)
            else:
                mp.setattr(transfer, "probe_source", interrupt_restore)
            with pytest.raises(PermissionError):
                transfer.advance(record, folder, True)
            assert (work / "old").exists() or root.stat().st_ino == record["instance"]
            if phase == "unreadable":
                assert root.stat().st_ino == record["next_identity"]
            else:
                assert (transfer.shared_root() / "runtime/package.pending").exists()
    if phase == "new-data":
        (root / ".env").write_bytes(b"changed")
        with pytest.raises(ValueError, match="NEW_OR_CHANGED_DATA"):
            transfer.advance(record, folder, True)
        assert (root / ".env").read_bytes() == b"changed"
        assert (work / "old/.env").read_bytes() == b"placeholder"
        return
    for _ in range(2):
        assert transfer.advance(record, folder, True) == "restored"
        assert not history_file.exists()
        if phase == "history":
            assert transfer.state.entries(list(map(Path, record["paths"]))) == record["items"]
        assert root.stat().st_ino == record["instance"]
        assert (root / ".env").read_bytes() == b"placeholder"


@pytest.mark.component
def test_package_preserves_inherited_permissions(package, tmp_path):
    transfer = package("package_transfer")
    root = tmp_path / "original"
    stage = tmp_path / "stage"
    for folder in (root, stage):
        folder.mkdir()
        transfer.state.protect_directory(folder)
    (root / ".env").write_bytes(b"placeholder")
    (root / "output").mkdir()
    (root / "output/clip.mp4").write_bytes(b"example")
    paths = [root / ".env", root / "output"]
    before = transfer.state.entries(paths)
    transfer.preserve(root, stage, paths)
    assert transfer.state.entries([stage / p.name for p in paths]) == before
    assert transfer.state.entries(paths) == before


@pytest.mark.component
@pytest.mark.parametrize(
    "case", ["empty", "mixed", "unknown", "current", "pending", "ready", "writers", "missing"]
)
def test_package_doctor_readonly(package, tmp_path, monkeypatch, case):
    import json

    t = package("package_transfer")
    root = tmp_path / "source"
    root.mkdir()
    meta = dict(tag="v1.0.0", version="1.0.0", commit="a" * 40, files=dict(runtime={}, service={}))
    if case not in ("empty", "pending"):
        (root / ".env").write_bytes(b"never-print")
        if case != "unknown":
            (root / "app").mkdir()
    if case == "mixed":
        (root / ".git").mkdir()
    if case == "current":
        (root / "application.json").write_text(json.dumps(meta))
    if case == "pending":
        runtime = t.shared_root() / "runtime"
        runtime.mkdir(parents=True)
        (runtime / "package.pending").write_bytes(b"pending")
    if case == "writers" or case == "ready":
        (root / "app/python.exe").write_bytes(b"sentinel")

    def forbidden(*args, **kwargs):
        pytest.fail("not read-only")

    for obj, attr in [
        (t, "stop"),
        (t.installer, "probe"),
        (t.state, "exclusive"),
        (t.state, "save"),
    ]:
        monkeypatch.setattr(obj, attr, forbidden)
    monkeypatch.setattr(
        t,
        "preflight",
        lambda root, meta: dict(
            writers=["codex.exe"] if case == "writers" else [],
            original=str(root / "app/python.exe"),
            paths=[str(root / ".env")],
            before="b" * 40,
            route=dict(source=dict(kind="package", version="0.1.3"), restore={}),
        ),
    )

    def snapshot():
        return [
            (p, p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in tmp_path.rglob("*")
        ]

    before = snapshot()
    result = t.doctor(root, meta)
    assert result["action"] == dict(
        empty="install",
        pending="inspect-original-manifest",
        current="already-current",
        ready="package-upgrade",
    ).get(case, "stop")
    assert "never-print" not in json.dumps(result)
    assert bool(result["blockers"]) == (case not in ("empty", "ready", "current"))
    assert snapshot() == before


@pytest.mark.component
@pytest.mark.parametrize("rollback", [False, True])
def test_package_host_handoff(package, tmp_path, rollback):
    t = package("package_transfer")
    record = dict(original=t.entry(tmp_path, "git"), target=t.entry(tmp_path, "package"))
    fixture = {
        host: {"command": record["original"], "other": "keep"}
        for host in ["Codex", "Claude", "DSH"]
    }
    result = t.handoff(record, rollback)
    assert result["hosts"] == list(fixture)
    assert not result["modified"] and result["action"] == "keep-disabled-until-reviewed"
    assert result["previous"]["command"] == record["target" if rollback else "original"]
    assert result["proposed"]["args"] == (
        [] if rollback else ["-I", "-B", "-m", "zhenzhen_seedance_video"]
    )
    assert all(row == {"command": record["original"], "other": "keep"} for row in fixture.values())


@pytest.mark.component
@pytest.mark.parametrize(
    "case",
    [
        "space",
        "busy",
        "shared",
        "wrong-platform",
        "existing",
        "denied",
        "interrupted",
        "final-probe",
        "ok",
    ],
)
def test_package_install_guard(package, tmp_path, monkeypatch, case):
    import io
    import json
    from types import SimpleNamespace

    i = package("package_install")
    root = tmp_path / "install"
    shared = tmp_path / "ZhenzhenSeedanceVideo"
    meta = dict(
        version="1.0.0",
        commit="a" * 40,
        files=dict(runtime={"python.exe": i.app.pin(b"demo")}, service={}),
    )
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("application.json", json.dumps(meta))

    def expand(data, trusted, target, *args):
        target.mkdir()
        (target / "python.exe").write_bytes(b"demo")
        if case == "interrupted":
            raise InterruptedError
        return meta

    monkeypatch.setattr(i.app, "expand", expand)

    def probe(location, meta, receipt):
        assert not receipt and not (location / "application.json").exists()
        if case == "final-probe" and location == root:
            raise InterruptedError

    monkeypatch.setattr(i, "probe", probe)
    if case == "space":
        monkeypatch.setattr(i.shutil, "disk_usage", lambda target: SimpleNamespace(free=0))
    if case == "wrong-platform":
        monkeypatch.setattr(i.platform, "machine", lambda: "arm64")
    if case == "denied":
        monkeypatch.setattr(
            i, "protect_directory", lambda d: (_ for _ in ()).throw(PermissionError())
        )
    if case in ("existing", "shared"):
        path = root if case == "existing" else shared
        path.mkdir()
        (path / "sentinel").write_bytes(b"keep")

    def attempt():
        return i.install(raw.getvalue(), {}, meta, root)

    if case == "ok":
        result = attempt()
        assert result["config"] == str(root / ".env") and result["commit"] == meta["commit"]
        with pytest.raises(ValueError):
            attempt()
        assert (root / "app/python.exe").read_bytes() == b"demo"
    elif case == "busy":
        with i.StableLock(shared / "runtime", "owner.lock"):
            with pytest.raises((OSError, RuntimeError)):
                attempt()
    else:
        with pytest.raises((ValueError, OSError)):
            attempt()
        if case in ("existing", "shared"):
            assert ((root if case == "existing" else shared) / "sentinel").read_bytes() == b"keep"
        assert not (root / "app").exists()
        assert not (root / "application.json").exists()
    assert not list(tmp_path.glob(".application-*"))


@pytest.mark.contract
@pytest.mark.parametrize(
    "fault",
    (
        "ok duplicate case overflow boolean approval extra revoked mixed change tool missing matrix"
    ).split(),
)
def test_package_system_bootstrap(package, tmp_path, monkeypatch, fault):
    import io
    import json
    import os
    import subprocess

    import ci_acceptance
    from ci_simulation import simulated_proof

    install = package("package_install")
    app = install.app
    trust = install.trust

    def archive(items):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, data in items.items():
                z.writestr(name, data)
        return buf.getvalue()

    sha = "a" * 40
    folder = tmp_path / "material"
    folder.mkdir()
    matrix = b"{}"
    mw = "wheels/zhenzhen_seedance_maintenance-9.9.9-py3-none-any.whl"
    tool = archive({"seedance_maintenance/matrix.json": b"wrong" if fault == "matrix" else matrix})
    parts = {role: archive({role: b"inert"}) for role in app.PARTS}
    meta: dict = dict(
        tag="v9.9.9",
        version="9.9.9",
        platform="win_amd64",
        format="application-v1",
        commit=sha,
        inputs=dict(service={}, tool={}),
        identities=dict(
            service=dict(wheel=trust.digest(b"wheel")), tool=dict(wheel=trust.digest(tool))
        ),
        parts={k: app.pin(v) for k, v in parts.items()},
        files={k: app.scan(v) for k, v in parts.items()},
    )
    meta.update(entries=dict(service="zhenzhen_seedance_video", tool="seedance_maintenance.cli"))
    for role in ("service", "tool"):
        meta["identities"][role]["lock"] = trust.digest(b"lock")
    items = {k + ".zip": v for k, v in parts.items()}
    items.update(
        {
            mw: tool,
            "application.json": json.dumps(meta).encode(),
            "matrix.json": matrix,
            "LICENSES.txt": b"test",
        }
    )
    if fault == "missing":
        del items["service.zip"]
    items["manifest.json"] = json.dumps({k: app.pin(v) for k, v in items.items()}).encode()
    name = "seedance-maintenance-9.9.9-win_amd64.zip"
    raw = archive(items)
    files = {
        name: app.pin(raw),
        "zhenzhen_seedancevideo_mcp-9.9.9.tar.gz": app.pin(b"source"),
        "zhenzhen_seedancevideo_mcp-9.9.9-py3-none-any.whl": app.pin(b"wheel"),
    }
    sums = "".join(v["sha256"] + "  " + k + "\n" for k, v in files.items()).encode()
    files[trust.SUMS] = app.pin(sums)
    proof = simulated_proof(trust.REPO, "v9.9.9", sha, files, trust.digest(matrix))
    blob = json.dumps(proof).encode()
    notice = ci_acceptance.notice(
        proof, app.pin(blob), 42, trust.digest(Path(trust.__file__).read_bytes())
    )
    if fault == "overflow":
        notice["release_id"] = 2**65
    if fault == "boolean":
        notice["release_id"] = True
    if fault == "approval":
        notice["approvals"].pop()
    if fault == "extra":
        notice["assets"]["other"] = app.pin(b"x")
    if fault == "revoked":
        notice["status"] = "withdrawn"
    if fault == "mixed":
        notice["attempt"] += 1
    msg = json.dumps(notice).encode()
    if fault in ("duplicate", "case"):
        msg = (b'{"tag":"v9.9.9",' if fault == "duplicate" else b'{"TAG":"v9.9.9",') + msg[1:]
    for k, v in {"notice.json": msg, name: raw, trust.PROOF: blob, trust.SUMS: sums}.items():
        (folder / k).write_bytes(v)
    if fault == "change":
        (folder / name).write_bytes(b"swap")
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = ROOT / "scripts/application_bootstrap.ps1"
    target = tmp_path / "private"
    from ci_operations import member_env

    env = member_env(
        tmp_path / "member", dict(os.environ, GH_TOKEN="fixture", GITHUB_TOKEN="fixture")
    )
    env.update(
        MAT=str(folder),
        TOOL=str(target),
        SCRIPT=str(script),
        PIN=trust.digest(msg),
        TMP=str(tmp_path),
        TEMP=str(tmp_path),
        LOCALAPPDATA=str(tmp_path / "member"),
    )
    assert "GH_TOKEN" not in env and "GITHUB_TOKEN" not in env
    assert not env["GIT_CONFIG_VALUE_0"]
    monkeypatch.setattr(trust, "fetch", lambda *a: pytest.fail("offline fetch"))

    result = subprocess.run(
        [
            shell,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop'; & ([scriptblock]::Create("
            "[IO.File]::ReadAllText($env:SCRIPT))) $env:MAT $env:PIN v9.9.9 ('a'*40) $env:TOOL",
        ],
        env=env,
        capture_output=True,
        # Includes Windows PowerShell startup with a fresh member profile on hosted CI.
        timeout=90,
    )
    monkeypatch.setattr(sys, "prefix", str(target))

    def verify():
        return install.official(folder, "v9.9.9", sha, trust.digest(msg))

    if fault == "matrix":
        assert result.returncode != 0 and not target.exists()
        with pytest.raises(ValueError, match="WHEEL_MATRIX"):
            verify()
    elif fault in ("ok", "tool"):
        assert result.returncode == 0, result.stderr
        assert verify()[0] == raw
        if fault == "ok":
            import build_application as build

            kit = tmp_path / "kit.zip"
            assert build.transfer_kit(
                folder, kit, "v9.9.9", sha, trust.digest(msg)
            ) == trust.digest(kit.read_bytes())
            with zipfile.ZipFile(kit) as outer:
                assert len(outer.namelist()) == 5 and outer.read(name) == raw
            project = tmp_path / "project"
            (project / "maintenance").mkdir(parents=True)
            service = project / "app.whl"
            service.write_bytes(b"wheel")
            locks = [project / "uv.lock", project / "maintenance/uv.lock"]
            for lock in locks:
                lock.write_bytes(b"lock")
            with zipfile.ZipFile(folder / name) as frozen:
                build.verify_build(frozen, service, "9.9.9", sha, project)
                for lock in locks:
                    lock.write_bytes(b"broken")
                    with pytest.raises(ValueError, match="wrong lock"):
                        build.verify_build(frozen, service, "9.9.9", sha, project)
                    lock.write_bytes(b"lock")
                service.write_bytes(b"wrong wheel")
                with pytest.raises(ValueError, match="wrong service"):
                    build.verify_build(frozen, service, "9.9.9", sha, project)
        if fault == "tool":
            (target / "tool").write_bytes(b"other")
            with pytest.raises(ValueError):
                verify()
    else:
        assert result.returncode != 0 and not target.exists()
        with pytest.raises(ValueError):
            verify()


@pytest.mark.component
@pytest.mark.parametrize(
    "case",
    "normal occupied unknown running marker duplicate overlap damaged updated new_output".split(),
)
def test_package_data_guard(package, tmp_path, monkeypatch, case):
    import sqlite3
    from contextlib import ExitStack, closing

    from test_maintenance import data

    t = package("package_transfer")
    root = tmp_path / "legacy"
    root.mkdir()
    state = t.shared_root() / "state"
    db = state / "tasks.sqlite3"
    output = root / "out"
    history = tmp_path / "external"
    data(state, history)
    output.mkdir()
    (output / "clip.mp4").write_bytes(b"demo")
    current = {"duplicate": history, "overlap": root / "app"}.get(case, output)
    (root / ".env").write_text(
        "ZHENZHEN_SEEDANCE_API_KEY=placeholder\nZHENZHEN_SEEDANCE_EXECUTION_MODE=local\nZHENZHEN_SEEDANCE_OUTPUT_DIR="
        + str(current)
        + "\n",
        encoding="utf8",
    )
    monkeypatch.setattr(t.state.config, "_read_user_environment", lambda *a, **k: {})
    if case == "marker":
        (state / "database.initialized").write_bytes(b"invalid")
    if case in ("unknown", "running"):
        with closing(sqlite3.connect(db)) as con:
            con.execute("UPDATE tasks SET remote_state=?", (case,))
            con.commit()
    before = db.read_bytes()
    if case in ("marker", "overlap"):
        with pytest.raises(ValueError):
            t.paths_for(root)
        assert db.read_bytes() == before
        return
    paths = t.paths_for(root)
    assert paths.count(history) == 1
    baseline = t.state.entries(paths)
    t.state.protect_directory(t.state.home())
    record = dict(root=str(root), items=baseline)
    ident = t.state.save(paths, record)
    manifest = t.state.home() / ident / "manifest.json"
    assert t.state.load(manifest) == record
    if case == "damaged":
        (manifest.parent / "files/0").write_bytes(b"broken")
        with pytest.raises(ValueError):
            t.state.load(manifest)
    elif case == "occupied":
        import pywintypes

        with db.open("r+b"), ExitStack() as stack, pytest.raises(pywintypes.error):
            t.state.hold_files(stack, paths, baseline)
    elif case in ("updated", "new_output"):
        if case == "updated":
            with closing(sqlite3.connect(db)) as con:
                con.execute("UPDATE tasks SET remote_id='after'")
                con.commit()
        else:
            (history / "additional.mp4").write_bytes(b"new")
        with pytest.raises(ValueError, match="NEW_OR_CHANGED_DATA"):
            t.data_matches(record, root)
    else:
        with ExitStack() as stack:
            t.state.hold_files(stack, paths, baseline)
            t.data_matches(record, root)
    if case != "updated":
        assert db.read_bytes() == before


@pytest.mark.component
@pytest.mark.parametrize("case", ["active", "permissions", "concurrent"])
def test_package_writer_lock(package, tmp_path, monkeypatch, case):
    from contextlib import ExitStack

    import pywintypes

    t = package("package_transfer")
    root = tmp_path / "legacy"
    root.mkdir()

    def writers(root):
        if case == "permissions":
            raise PermissionError
        return ["Claude.exe"] if case == "active" else []

    monkeypatch.setattr(t, "writers", writers)
    with ExitStack() as first, ExitStack() as second:
        if case == "concurrent":
            t.stop(first, root)
            with pytest.raises(pywintypes.error):
                t.stop(second, root)
        else:
            with pytest.raises((ValueError, PermissionError)):
                t.stop(first, root)
    assert not list(root.iterdir())


@pytest.mark.component
@pytest.mark.asyncio
async def test_package_pending_prevents_start(package, monkeypatch):
    from zhenzhen_seedance_video import runtime

    t = package("package_transfer")
    home = t.shared_root()
    (home / "runtime").mkdir(parents=True)
    pending = home / "runtime/package.pending"
    pending.write_text("busy")
    monkeypatch.setattr(runtime, "_read_configuration_sources", lambda: (home, {}, {}))
    monkeypatch.setattr(runtime, "read_record", lambda *args: pytest.fail("attempt to use backend"))
    with pytest.raises(runtime.RuntimeErrorCode, match="MAINTENANCE_INCOMPLETE"):
        await runtime.connect_or_start()
    assert pending.read_text() == "busy" and not (home / "state").exists()


@pytest.mark.component
def test_package_wrong_instance(package, tmp_path, monkeypatch):
    t = package("package_transfer")
    root = tmp_path / "first"
    root.mkdir()
    other = tmp_path / "second"
    other.mkdir()
    monkeypatch.setattr(t, "writers", lambda root: [])
    t.state.protect_directory(t.state.home())
    record = dict(
        root=str(root),
        instance=root.stat().st_ino,
        items={},
        format="application-v1",
        tool=str(Path(sys.prefix)),
    )
    ident = t.state.save([], record)
    t.recovery.batch(record, publish=True)
    manifest = t.state.home() / ident / "manifest.json"
    with pytest.raises(ValueError, match="INSTANCE"):
        t.execute(other, rollback=True, manifest=manifest)
    t.recovery.batch(dict(record, id="f" * 32), publish=True)
    with pytest.raises(ValueError, match="stale batch"):
        t.execute(root, rollback=True, manifest=manifest)
    assert root.is_dir() and other.is_dir()


@pytest.mark.component
def test_package_live_lease(package, tmp_path, monkeypatch):
    import json
    import os
    from contextlib import ExitStack

    t = package("package_transfer")
    owner = package("ownership")
    live = owner.process_identity(os.getpid())
    directory = t.shared_root() / "runtime"
    directory.mkdir(parents=True)
    (directory / "discovery.json").write_text(json.dumps(vars(live)))
    monkeypatch.setattr(t, "writers", lambda path: [])
    with ExitStack() as stack, pytest.raises(owner.OwnershipError, match="OLD_PROCESS_STILL_ALIVE"):
        t.stop(stack, tmp_path / "legacy")


@pytest.mark.component
@pytest.mark.parametrize(
    "version,schema,count", [("0.1.0", 2, 4), ("0.1.1", 3, 5), ("0.1.2", 4, 5)]
)
def test_package_no_implicit_git_route(package, version, schema, count):
    routes = package("application_routes")
    release = package("maintenance_release")
    sha = routes.HISTORY[version][2]
    row = release.historical(version, sha)
    assert row["schema"] == schema and len(row["files"]) == count
    assert row["restore"] == "restore"
    with pytest.raises(ValueError, match="UNSUPPORTED_OR_AMBIGUOUS"):
        routes.route(
            dict(paths=[], version="9.9.9", commit="a" * 40),
            dict(
                version=version,
                kind="git",
                sha=sha,
                schema=schema,
                assets=count,
                digest=row["lock"],
            ),
        )


@pytest.mark.component
@pytest.mark.parametrize("case", ["ok", "tamper", "missing", "receipt", "extra", "alias"])
def test_package_disk_before_launch(package, tmp_path, case):
    import json

    installer = package("package_install")
    root = tmp_path / "standalone"
    app = root / "app"
    app.mkdir(parents=True)
    payload = app / "python.exe"
    payload.write_bytes(b"sample")
    meta = {"files": {"runtime": {"python.exe": installer.app.pin(b"sample")}, "service": {}}}
    (root / "application.json").write_text(json.dumps(meta if case != "receipt" else {}))
    if case == "ok":
        installer.verify_installation(root, meta)
        return
    if case == "tamper":
        payload.write_bytes(b"change")
    if case == "missing":
        payload.unlink()
    if case == "extra":
        (app / "payload.exe").write_bytes(b"x")
    if case == "alias":
        (root / "link").hardlink_to(payload)
    with pytest.raises(ValueError):
        installer.verify_installation(root, meta)


@pytest.mark.component
@pytest.mark.parametrize(
    "case",
    [
        "extra.exe",
        "private.mp4",
        "manual.local.md",
        ".env",
        "__pycache__/x.pyc",
        "build",
        "ordinary",
    ],
)
def test_package_build_scan(package, tmp_path, case):
    import build_application as b

    wheel = tmp_path / "fake.whl"
    with zipfile.ZipFile(wheel, "w") as z:
        z.writestr(
            "zhenzhen_seedance_video/" + case, str(tmp_path) if case == "build" else "fixture"
        )

    def build():
        return b.scan(b.component_bytes([wheel], "tool", "1.0.0", "a" * 40))

    if case == "ordinary":
        with pytest.raises(ValueError):
            build()
        assert b.scan(b.component_bytes([wheel], "service", "1.0.0", "a" * 40))
    else:
        with pytest.raises(ValueError):
            b.scan(b.component_bytes([wheel], "service", "1.0.0", "a" * 40))


@pytest.mark.component
@pytest.mark.parametrize("case", ["ok", "lost", "tampered"])
def test_package_ready_artifact(package, tmp_path, case):
    import sqlite3
    from contextlib import closing

    from test_maintenance import data

    t = package("package_transfer")
    directory = tmp_path / "db"
    output = tmp_path / "artifacts"
    data(directory, output)
    file = output / "clip.mp4"
    db = directory / "tasks.sqlite3"
    with closing(sqlite3.connect(db)) as con:
        con.execute(
            "INSERT INTO artifacts (artifact_id,task_id,required,target_path,"
            "sha256,size_bytes,state) VALUES ('a','t',1,?,?,?,'ready')",
            (str(file), t.state.digest(file), file.stat().st_size),
        )
        con.commit()
    if case == "ok":
        assert t.state.database(db, check_artifacts=True) == {output}
    else:
        if case == "lost":
            file.unlink()
        else:
            file.write_bytes(b"corrupted")
        with pytest.raises(ValueError, match="artifact unavailable"):
            t.state.database(db, check_artifacts=True)


@pytest.mark.component
def test_package_config_private_layout(package, tmp_path, monkeypatch):
    from types import SimpleNamespace

    config = package("config")
    install = tmp_path / "installation"
    prefix = install / "app"
    prefix.mkdir(exist_ok=True, parents=True)
    (prefix / "application.id").write_text(
        "application-v1 service 0.1.3 " + "a" * 40 + "\n", encoding="ascii"
    )
    (install / ".probe-local").touch()
    (install / ".env").write_text(
        "ZHENZHEN_SEEDANCE_EXECUTION_MODE=local\nZHENZHEN_SEEDANCE_API_KEY=probe-placeholder\n"
    )
    monkeypatch.setattr(
        config, "__file__", str(prefix / "Lib/site-packages/zhenzhen_seedance_video/config.py")
    )
    fake = SimpleNamespace(
        prefix=str(prefix),
        executable=str(prefix / "python.exe"),
        flags=SimpleNamespace(isolated=True),
    )
    monkeypatch.setattr(config, "sys", fake)
    monkeypatch.setattr(
        config, "_read_user_environment", lambda *a: pytest.fail("real user environment")
    )
    monkeypatch.chdir(tmp_path)
    assert config.installation_root() == install
    _, values, sources = config._read_configuration_sources(
        {"LOCALAPPDATA": str(tmp_path), "ZHENZHEN_SEEDANCE_EXECUTION_MODE": "provider"}
    )
    assert values["EXECUTION_MODE"] == "local" and sources["API_KEY"] == "dotenv"
    fake.flags.isolated = False
    with pytest.raises(config.ConfigurationError):
        config.installation_root()


@pytest.mark.component
@pytest.mark.asyncio
async def test_package_private_probe_environment(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from zhenzhen_seedance_video import config
    from zhenzhen_seedance_video import protocol_probe as probe

    source = tmp_path / "source"
    app = source / "app"
    app.mkdir(parents=True)
    for name in ("python.exe", "application.id"):
        (app / name).write_bytes(b"fixture")
    (source / ".env").write_bytes(b"never-use")
    sandbox = tmp_path / "local"
    sandbox.mkdir()
    monkeypatch.setattr(
        probe, "sys", SimpleNamespace(prefix=str(app), executable=str(app / "python.exe"))
    )
    monkeypatch.setattr(config, "installation_root", lambda: source)
    for name in ("ZHENZHEN_SEEDANCE_API_KEY", "PYTHONPATH", "PYTHONHOME", "API_KEY"):
        monkeypatch.setenv(name, "untrusted")
    monkeypatch.chdir(tmp_path)

    class Observed(Exception):
        pass

    def inspect(params, **kwargs):
        install = sandbox / "installation"
        assert Path(params.command) == install / "app/python.exe"
        assert params.args == ["-I", "-B", "-m", "zhenzhen_seedance_video", "stdio"]
        assert params.env["LOCALAPPDATA"] == str(sandbox)
        assert "untrusted" not in params.env.values()
        assert not (install / "sitecustomize.py").exists()
        assert "EXECUTION_MODE=local" in (install / ".env").read_text()
        assert (install / "app/application.id").read_bytes() == b"fixture"
        raise Observed

    monkeypatch.setattr(probe, "stdio_client", inspect)
    with pytest.raises(Observed):
        await probe._probe(sandbox)
    assert (source / ".env").read_bytes() == b"never-use"


@pytest.mark.component
@pytest.mark.parametrize("kind", ["git", "package"])
@pytest.mark.parametrize(
    "fault", ["corrupt", "lost", "unreadable", "interrupted", "backup", "base"]
)
def test_rehearsed_environment(package, tmp_path, monkeypatch, kind, fault):
    offline = package("offline_source")
    old = tmp_path / "before"
    work = tmp_path / "private"
    work.mkdir()
    name = ".venv" if kind == "git" else "app"
    env = old / name
    env.mkdir(parents=True)
    exe = env / "python.exe"
    exe.write_bytes(b"old")
    (old / ".env").write_bytes(b"private")
    receipt = old / "application.json"
    receipt.write_bytes(b"{}")
    source = dict(kind=kind, digest=offline.state.digest(receipt))
    record = dict(work=str(work), route=dict(source=source))
    base = tmp_path / "base.exe"
    base.write_bytes(b"original")
    monkeypatch.setattr(
        offline,
        "git_base",
        lambda r: dict(
            alias=str(base), resolved=str(base), pins={str(base): offline.state.digest(base)}
        ),
    )
    probes = []

    def probe(place, identity):
        assert identity == source and place != old and not (place / ".env").exists()
        assert (place / name / "python.exe").read_bytes() == b"old"
        probes.append(place)

    offline.prepare(old, record, probe)
    assert probes == [work / "restore"]
    offline.ensure(record, old, False)
    if fault == "base":
        base.write_bytes(b"changed")
        if kind == "git":
            with pytest.raises(ValueError, match="BASE_CHANGED"):
                offline.ensure(record, old, True)
        else:
            offline.ensure(record, old, True)
        return
    if fault == "lost":
        env.rename(work / "lost")
    else:
        exe.write_bytes(b"broken")
    with pytest.raises(ValueError, match="SOURCE_ENVIRONMENT"):
        offline.ensure(record, old, False)
    if fault == "backup":
        (work / "restore" / name / "python.exe").write_bytes(b"wrong")
        with pytest.raises(ValueError, match="RESTORE_CORRUPT"):
            offline.ensure(record, old, True)
        assert exe.read_bytes() == b"broken"
        return
    if fault in ("interrupted", "unreadable"):
        with monkeypatch.context() as mp:
            original_rename = Path.rename
            original_digest = offline.state.digest

            def rename(src, dest):
                if dest == env:
                    raise PermissionError
                return original_rename(src, dest)

            def digest(path):
                if path == exe:
                    raise PermissionError
                return original_digest(path)

            if fault == "interrupted":
                mp.setattr(Path, "rename", rename)
            else:
                mp.setattr(offline.state, "digest", digest)
            with pytest.raises(PermissionError):
                offline.ensure(record, old, True)
            assert exe.exists() == (fault == "unreadable")
    offline.ensure(record, old, True)
    assert exe.read_bytes() == b"old" and (old / ".env").read_bytes() == b"private"
    if fault != "lost":
        assert [p.read_bytes() for p in work.glob("rebuild-*/damaged/python.exe")] == [b"broken"]


@pytest.mark.component
@pytest.mark.parametrize(
    "case",
    ["legacy", "complete", "missing", "partial", "unknown", "extra", "dependency", "bad_content"],
)
def test_maintenance_layout_pair(package, tmp_path, case):
    import io
    import json

    app = package("application")
    b = package("bootstrap")
    recovery = package("recovery")

    def archive(files):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name, content in files.items():
                z.writestr(name, content)
        return out.getvalue()

    matrix = Path(b.__file__).with_name("matrix.json").read_bytes()
    version = recovery.MATRIX["target"]
    proof = dict(matrix_sha256=b.digest(matrix), version=version, sha="a" * 40)
    wheel = archive(
        {
            "seedance_maintenance/matrix.json": matrix,
            "seedance_maintenance/bootstrap.py": Path(b.__file__).read_bytes(),
        }
    )
    files = {
        "matrix.json": matrix,
        "LICENSES.txt": b"test",
        f"wheels/zhenzhen_seedance_maintenance-{version}-py3-none-any.whl": wheel,
    }
    if case != "legacy":
        parts = {role: archive({role: b"test"}) for role in app.PARTS}
        meta: dict = dict(
            format="application-v1",
            version=version,
            commit=proof["sha"],
            platform="win_amd64",
            tag="v" + version,
            parts={k: app.pin(v) for k, v in parts.items()},
            files={k: app.scan(v) for k, v in parts.items()},
            identities=dict(tool=dict(wheel=b.digest(wheel))),
            inputs=dict(tool={}, service={}),
        )
        if case == "unknown":
            meta["format"] = "application-v2"
        if case == "dependency":
            meta["inputs"]["service"]["absent-1-py3-none-any.whl"] = {}
        if case == "missing":
            meta["inputs"]["tool"]["absent-1-py3-none-any.whl"] = {}
        if case == "bad_content":
            meta["files"]["service"] = {}
        files.update({k + ".zip": v for k, v in parts.items()})
        files["application.json"] = json.dumps(meta).encode()
        if case == "partial":
            del files["runtime.zip"]
        if case == "extra":
            files["wheels/extra.whl"] = b"x"
    files["manifest.json"] = json.dumps({k: app.pin(v) for k, v in files.items()}).encode()
    raw = archive(files)
    path = tmp_path / "test.zip"
    path.write_bytes(raw)

    def verify():
        recovery.verify_bundle(path, recovery.fingerprint(path))

    dest = tmp_path / "out"
    if case in ("legacy", "complete"):
        verify()
        b.unpack(raw, proof, dest)
        assert (dest / "matrix.json").read_bytes() == matrix and not (dest / "service.zip").exists()
    else:
        with pytest.raises(ValueError):
            verify()
        if case not in ("dependency", "bad_content"):
            with pytest.raises(ValueError):
                b.unpack(raw, proof, dest)
            assert not dest.exists()


@pytest.mark.integration
@pytest.mark.parametrize(
    "fault",
    [
        "damaged",
        "bad_backup",
        "bad_image",
        "tool_drift",
        "rollback_timeout",
        "rollback_denied",
        "rollback_interrupted",
        "late_config",
        "late_lock",
        "failed_rehearsal",
    ],
)
def test_package_roundtrip_private_source(package, tmp_path, monkeypatch, fault):
    import io
    import json

    from test_application_routes import commit
    from test_maintenance import data

    t = package("package_transfer")
    root = tmp_path / "instance"
    (root / "app").mkdir(parents=True)
    old_exe = root / "app/python.exe"
    old_exe.write_bytes(b"old")
    start = "b" * 40
    end, link = commit(start)
    from types import SimpleNamespace

    tool = tmp_path / "private-tool"
    tool.mkdir()
    (tool / "python.exe").write_bytes(b"new")
    (tool / "cli.py").write_bytes(b"tool")
    monkeypatch.setattr(t, "sys", SimpleNamespace(prefix=str(tool)))
    previous = dict(
        format=t.app.V2,
        version="9.9.8",
        commit=start,
        files=dict(runtime={"python.exe": t.app.pin(b"old")}, service={}),
    )
    receipt = root / "application.json"
    receipt.write_bytes(json.dumps(previous).encode())
    source = dict(
        kind="package",
        version="9.9.8",
        sha=start,
        schema=5,
        assets=6,  # Synthetic 9.9.8 package after the standalone entry transition.
        digest=t.state.digest(receipt),
    )
    route = dict(
        source=source,
        restore=source,
        target=dict(kind="package", version="9.9.9", sha=end),
        data="unchanged",
        chain=[link],
    )
    meta = dict(
        version="9.9.9",
        commit=end,
        paths=[route],
        format=t.app.V2,
        files=dict(
            runtime={"python.exe": t.app.pin(b"new")},
            service={},
            tool={"cli.py": t.app.pin(b"tool")},
        ),
    )
    output = root / "outputs"
    import sqlite3
    from contextlib import closing

    data(t.shared_root() / "state", output)
    db = t.shared_root() / "state/tasks.sqlite3"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("UPDATE tasks SET remote_id='r1',remote_state='succeeded'")
        conn.execute(
            "INSERT INTO tasks(task_id,request_key,api_id,model,kind,rule_version,intent_digest,"
            "effective_parameters,output_dir,connection_binding,stage,created_at,remote_id) "
            "SELECT 'two','request-two',api_id,model,kind,rule_version,intent_digest,"
            "effective_parameters,output_dir,connection_binding,stage,created_at,'r2' FROM tasks"
        )
        conn.execute("INSERT INTO preferences VALUES('dispatch:all','true',2,'test','now',NULL)")
        conn.commit()

    def assert_business_state():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            assert conn.execute(
                "SELECT request_key,remote_id,generation_slot_held FROM tasks ORDER BY sequence"
            ).fetchall() == [("key", "r1", 0), ("request-two", "r2", 0)]
            assert conn.execute(
                "SELECT value,version FROM preferences WHERE name='dispatch:all'"
            ).fetchall() == [("true", 2)]
        assert (output / "clip.mp4").read_bytes() == b"synthetic"

    for name in ("credentials/bindings.json", "materials/source", "diagnostics/log"):
        path = t.shared_root() / name
        path.parent.mkdir()
        path.write_bytes(b"synthetic")
    (root / ".env").write_text(
        "ZHENZHEN_SEEDANCE_EXECUTION_MODE=local\nZHENZHEN_SEEDANCE_API_KEY=placeholder\nZHENZHEN_SEEDANCE_OUTPUT_DIR="
        + str(output)
        + "\n"
    )
    monkeypatch.setattr(t.state.config, "_read_user_environment", lambda *a, **kw: {})
    monkeypatch.setattr(t, "writers", lambda r: [])
    expected = t.state.entries(t.paths_for(root))
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("application.json", json.dumps(meta))

    def expand(raw, trusted, dest, *args):
        dest.mkdir()
        (dest / "python.exe").write_bytes(b"new")
        return meta

    observed = []

    def probe(at, identity):
        t.installer.verify_installation(at, identity)
        observed.append(at.name)
        if fault == "failed_rehearsal" and at.name == "restore":
            raise TimeoutError

    monkeypatch.setattr(t.app, "expand", expand)
    monkeypatch.setattr(t.installer, "probe", probe)
    with t.ExitStack() as stack:
        t.stop(stack, root)
        if fault == "failed_rehearsal":
            with pytest.raises(TimeoutError):
                t.retain(root, stream.getvalue(), {}, meta)
            assert (
                old_exe.read_bytes() == b"old"
                and not (t.shared_root() / "runtime/package.pending").exists()
            )
            return
        manifest = t.retain(root, stream.getvalue(), {}, meta)
    saved = t.state.load(manifest)
    work = Path(saved["work"])
    assert saved["format"] == t.app.V2
    assert observed == ["instance", "restore", "new"]
    if fault != "damaged" and not fault.startswith("rollback_"):
        if fault == "bad_backup":
            (manifest.parent / "files/0").write_bytes(b"bad")
        elif fault == "bad_image":
            (work / "restore/app/python.exe").write_bytes(b"bad")
        elif fault == "tool_drift":
            (tool / "cli.py").write_bytes(b"changed")
        elif fault == "late_config":
            (root / ".env").write_bytes(b"changed")
        else:
            monkeypatch.setattr(t, "writers", lambda r: ["busy"])
        with pytest.raises(ValueError):
            t.execute(root, manifest=manifest)
        assert old_exe.read_bytes() == b"old" and not (work / "old").exists()
        return
    assert t.execute(root, manifest=manifest)["result"] == "UPGRADE_OK"
    assert_business_state()
    (work / "old/app/python.exe").write_bytes(b"damaged")
    old_exe.write_bytes(b"broken target")
    observed.clear()
    if fault.startswith("rollback_"):
        original = work / "old/app/python.exe"
        with monkeypatch.context() as mp:
            if fault == "rollback_interrupted":
                rename = Path.rename

                def interrupt(src, dst):
                    if dst == original.parent:
                        raise InterruptedError
                    return rename(src, dst)

                mp.setattr(Path, "rename", interrupt)
            else:
                digest = t.state.digest

                def unreadable(path):
                    if path == original:
                        raise TimeoutError if fault == "rollback_timeout" else PermissionError
                    return digest(path)

                mp.setattr(t.state, "digest", unreadable)
            with pytest.raises(ValueError, match="RECOVERY_REQUIRED") as error:
                t.execute(root, manifest=manifest, rollback=True)
            assert isinstance(error.value.__cause__, OSError)
        assert old_exe.read_bytes() == b"broken target"
        if fault != "rollback_interrupted":
            assert original.read_bytes() == b"damaged"
            assert not list(work.glob("rebuild-*"))
        assert (t.shared_root() / "runtime/package.pending").read_text() == saved["id"]
    for _ in range(2):
        result = t.execute(root, manifest=manifest, rollback=True)
        assert result["result"] == "ROLLBACK_OK" and result["commit"] == start
    assert observed == ["instance"] and old_exe.read_bytes() == b"old"
    assert (work / "isolated/app/python.exe").read_bytes() == b"broken target"
    assert expected == t.state.entries(t.paths_for(root))
    assert_business_state()


@pytest.mark.component
def test_installer_reads_only_sealed_matching_progress(package, tmp_path, monkeypatch, capsys):
    import json

    state = package("maintenance_state")
    recovery = package("recovery")
    state.home().mkdir()
    project = tmp_path / "应用"
    sha = "b" * 40
    ident = ""
    for n in range(4):
        ident = state.save(
            [],
            dict(
                root=str(project if n != 1 else tmp_path / "other"),
                after=sha if n != 2 else "c" * 40,
                items={},
                route={"source": {"version": "0.1.3"}},
            ),
        )
        folder = state.home() / ident
        recovery.journal(folder, "publishing")
        if n == 0:
            (folder / "seal").write_bytes(b"invalid")
    script = (
        (ROOT / "installer/operations.go")
        .read_text(encoding="utf8")
        .split("const scanOperations = " + chr(96))[1]
        .split(chr(96))[0]
    )
    monkeypatch.setattr(sys, "argv", ["scan", str(project), sha])
    exec(script, {})
    rows = json.loads(capsys.readouterr().out)
    assert [(r["id"], r["phase"]) for r in rows] == [(ident, "publishing")]
