"""Synthetic stopped workstation; no remote services or real user data."""

import hashlib
import sqlite3
from contextlib import ExitStack, closing

import pytest
import test_lifecycle
import test_standalone_maintenance as standalone
from test_artifacts import video
from test_maintenance import data
from test_scheduler import submit

package_fixture = standalone.package
factory = test_lifecycle.factory
maintenance_instance = standalone.maintenance_instance


def mixed(directory, output):
    data(directory, output)
    digest = hashlib.sha256(b"synthetic").hexdigest()
    with closing(sqlite3.connect(directory / "tasks.sqlite3")) as c:
        for n in range(804):
            key = str(n)
            abandoned = 729 <= n < 777
            lost = n >= 729
            unknown = n in (775, 776, 800, 801, 802, 803)
            stage = "submitting" if unknown else "tracking" if lost else "downloading"
            remote = (
                "unknown"
                if unknown
                else "queued"
                if n in (774, 799)
                else "running"
                if lost
                else "succeeded"
            )
            mode = "abandoned" if abandoned else "needs_attention" if lost else "active"
            c.execute(
                "INSERT INTO tasks(task_id,request_key,api_id,model,kind,rule_version,"
                "intent_digest,"
                "effective_parameters,output_dir,connection_binding,stage,created_at,auto_mode,remote_state,"
                "generation_slot_held,cleanup_state,actual_amount,remote_id) "
                "VALUES(?,?,'api','model','k','v','digest',"
                "'{}',?,'binding',?,'now',?,?,?,?, '1.25',?)",
                (
                    key,
                    key,
                    str(output),
                    stage,
                    mode,
                    remote,
                    n >= 777,
                    "done" if abandoned else "none",
                    None if unknown else "remote-" + key,
                ),
            )
            if not lost:
                target = output / (key + ".mp4")
                target.write_bytes(b"synthetic")
                c.execute(
                    "INSERT INTO artifacts(artifact_id,task_id,required,target_path,"
                    "state,sha256,size_bytes) "
                    "VALUES(?,?,1,?,'ready',?,9)",
                    (key, key, str(target), digest),
                )
        for index, owner in enumerate(("775", "776", "800", "800", "803", "missing")):
            c.execute(
                "INSERT INTO attempts(attempt_id,task_id,phase,round,epoch,state,"
                "started_at,remaining_budget)"
                " VALUES(?,?,'submit',1,0,'intent','now',0)",
                (str(index), owner),
            )
        c.commit()


@pytest.mark.integration
async def test_mixed_upgrade(package, factory, tmp_path):
    open_services, adapter, http, _ = factory
    t = package("package_transfer")
    state = t.state
    directory = t.shared_root() / "state"
    root = tmp_path / "app"
    root.mkdir()
    output = tmp_path / "old"
    mixed(directory, output)
    material = directory.parent / "materials" / "old.png"
    material.parent.mkdir()
    material.write_bytes(b"old")
    with closing(sqlite3.connect(directory / "tasks.sqlite3")) as c:
        c.execute(
            "INSERT INTO material_copies VALUES('m','729',?,?,3,'ready',0)",
            (str(material), hashlib.sha256(b"old").hexdigest()),
        )
        c.execute(
            "INSERT INTO cleanup_jobs VALUES('j','m','explicit_abandon',1,'pending',NULL,NULL)"
        )
        c.commit()
    (root / ".env").write_text(
        "ZHENZHEN_SEEDANCE_API_KEY=placeholder\nZHENZHEN_SEEDANCE_OUTPUT_DIR=" + str(output) + "\n"
    )
    state.protect_directory(state.home())
    paths = t.paths_for(root)
    before = state.entries(paths)
    report = state.inspect_history()
    assert report["held"] == 27 and report["affected"] == 75 and report["intents"] == 6
    assert report["abandoned"] == 48 and report["delivery_unconfirmed"] == 729
    assert report["remote_may_charge"]
    with ExitStack() as stack:
        state.hold_files(stack, paths, before)
        assert state.layout(root, directory, output, tmp_path / "tools")
        record = dict(root=str(root), items=before)
        ident = state.save(paths, record)
        assert state.load(state.home() / ident / "manifest.json") == record
        state.history(directory, publish=True)
        marker = directory.parent / "runtime/upgrade-history.json"
        saved = marker.read_bytes()
        state.history(directory, publish=True, rollback=True)
        assert not marker.exists() and state.entries(paths) == before
        state.history(directory, publish=True)
    async with open_services() as service:
        assert service.db.path.parent == directory
        await service.recover()
        assert not marker.exists()
        await service.cleanup.due()
        assert material.read_bytes() == b"old"
        assert (
            await service.db.execute(
                lambda c: c.execute(
                    "SELECT state FROM cleanup_jobs WHERE cleanup_id='j'"
                ).fetchone()[0],
                write=False,
            )
            == "pending"
        )
        assert not await service.db.pending_intents()
        assert (
            await service.db.execute(
                lambda c: c.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], write=False
            )
            == 805
        )
        assert (await service.scheduler._row("777"))["remote_id"] == "remote-777"
        assert (await service.scheduler._row("777"))["actual_amount"] == "1.25"
        assert (await service.scheduler._row("729"))["auto_mode"] == "abandoned"
        assert (await service.scheduler._row("800"))["remote_state"] == "unknown"
        assert (
            await service.db.execute(
                lambda c: c.execute(
                    "SELECT COUNT(*) FROM attempts WHERE state='reconciled'"
                ).fetchone()[0],
                write=False,
            )
            == 6
        )
        new = await submit(service.admission, "new")
        identifier = new["task_id"]
        await service.scheduler.dispatch()
        adapter.status = "completed"
        await service.scheduler.refresh(identifier)
        http.responses.append((200, {}, video()))
        await service.scheduler.deliver_due()
        item = (await service.artifacts.list(identifier))["items"][0]
        copy = tmp_path / "delivered.mp4"
        await service.artifacts.copy(item["artifact_id"], str(copy))
        assert copy.read_bytes() == video()
        assert adapter.posts == [identifier]
        adapter.submit_failure = True
        unknown = await submit(service.admission, "new-unknown")
        await service.scheduler.dispatch()
        queued = await submit(service.admission, "queued")
    marker.write_bytes(saved)
    async with open_services() as other:
        await other.recover()
        assert (await other.scheduler._row("777"))["generation_slot_held"] == 0
        assert (await other.scheduler._row(unknown["task_id"]))["generation_slot_held"] == 1
        assert (await submit(other.admission, "new"))["task_id"] == identifier
        await other.scheduler.dispatch()
        assert adapter.posts == [identifier, unknown["task_id"], queued["task_id"]]
        assert (
            await other.db.execute(
                lambda c: c.execute(
                    "SELECT COUNT(*) FROM task_events WHERE kind='upgrade_history_paused'"
                ).fetchone()[0],
                write=False,
            )
            == 75
        )


@pytest.mark.component
@pytest.mark.parametrize("phase", ["ls-remote", "fetch"])
@pytest.mark.parametrize("session", [True, False])
def test_git_proxy(package, monkeypatch, tmp_path, phase, session):
    m = package("maintenance_release")
    monkeypatch.setenv("NO_PROXY", "localhost,github.com")
    if session:
        monkeypatch.setenv("HTTPS_PROXY", "http://session:8080")
    calls = []

    def command(args, **kw):
        calls.append(args)
        if "config" in args:
            assert not session and args[-2:] == ["http.proxy", m.ORIGIN]
            return m.subprocess.CompletedProcess(args, 0, b"http://hidden:secret@proxy:1234\n")
        env = kw["env"]
        assert env["HTTPS_PROXY"] == (
            "http://session:8080" if session else "http://hidden:secret@proxy:1234"
        )
        assert env["NO_PROXY"] == "localhost,github.com" and "GIT_SSL_NO_VERIFY" not in env
        assert "secret" not in str(args) and "credential.helper=" in args
        assert "http.followRedirects=false" in args and env["GIT_CONFIG_NOSYSTEM"] == "1"
        raise m.subprocess.TimeoutExpired("secret", 3)

    monkeypatch.setattr(m.subprocess, "run", command)
    with pytest.raises(m.bootstrap.EvidenceError) as info:
        m.git(tmp_path, phase, m.ORIGIN)
    assert len(calls) == (1 if session else 2)
    assert str(info.value).split()[0] == (
        "GIT_FETCH_FAILED" if phase == "fetch" else "GIT_TAG_QUERY_FAILED"
    )
    assert "secret" not in str(info.value)


@pytest.mark.component
def test_download_proxy(package, monkeypatch):
    m = package("maintenance_release")
    b = m.bootstrap
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy:8888")
    monkeypatch.setenv("NO_PROXY", "github.com")
    assert b.connection("github.com").host == "github.com"
    monkeypatch.setenv("NO_PROXY", "localhost")
    assert b.connection("github.com").host == "proxy"
    monkeypatch.setenv("HTTPS_PROXY", "http://hidden:secret@proxy:8888")
    with pytest.raises(b.EvidenceError, match="^RELEASE_PROXY_UNSUPPORTED check-session-proxy$"):
        b.connection("github.com")

    def fail(*args):
        raise b.EvidenceError("NETWORK_FAILURE retry-later")

    monkeypatch.setattr(b, "audit", fail)
    with pytest.raises(b.EvidenceError, match="RELEASE_DOWNLOAD_FAILED"):
        m.verify_release("v" + m.MATRIX["target"], "a" * 40, "b" * 64, {"size": 1}, 1)


@pytest.mark.component
def test_admission_and_errors(package, tmp_path):
    t = package("package_transfer")
    state = t.state
    directory = t.shared_root() / "state"
    data(directory, tmp_path / "out")
    db = directory / "tasks.sqlite3"
    with closing(sqlite3.connect(db)) as c:
        c.execute("INSERT INTO admissions VALUES('key','o','digest',0,'[]','now')")
        c.commit()
    assert state.inspect_history()["status"] == "pending_admission"
    with pytest.raises(state.GateError) as info:
        state.database(db)
    assert state.reason(info.value) == "PENDING_ADMISSION"
    db.write_bytes(b"invalid")
    assert state.inspect_history()["reason"] == "DATABASE_UNREADABLE"
    for msg, code in [
        ("backup space", "BACKUP_SPACE"),
        ("ambiguous path", "PATH_INVALID"),
        ("process active", "PROCESS_ACTIVE"),
        ("database integrity", "DATABASE_INTEGRITY"),
    ]:
        with pytest.raises(state.GateError) as info:
            state.require(False, msg)
        assert state.reason(info.value) == code
    assert state.reason(ValueError("process active")) == "CHECK_FAILED"


@pytest.mark.integration
def test_mixed_git_rollback(maintenance_instance, monkeypatch, tmp_path, capsys):
    c = maintenance_instance
    c.configure("0.1.0")
    directory = tmp_path / "local/state"
    output = tmp_path / "historical"
    mixed(directory, output)
    env = c.root / ".env"
    env.write_bytes(b"placeholder")
    paths = [env, directory, output, c.data]
    state = c.m.state
    monkeypatch.setattr(state, "layout", lambda *_: paths)
    original = state.entries(paths)
    assert c.run() == 0
    assert "UPGRADE_OK" in capsys.readouterr().out
    marker = directory.parent / "runtime/upgrade-history.json"
    assert marker.exists() and c.git("rev-parse", "HEAD") == c.new
    (manifest,) = c.home.glob("*/manifest.json")
    assert state.load(manifest)["items"] == original
    assert c.run(manifest) == 0
    assert "ROLLBACK_OK" in capsys.readouterr().out
    assert c.git("rev-parse", "HEAD") == c.old and not marker.exists()
    assert state.entries(paths) == original
