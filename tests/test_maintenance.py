"""Run both real PowerShell entries against isolated local Git and synthetic platform evidence."""

import os
import shutil
import sqlite3
import subprocess
import sys
import tomllib
from contextlib import closing
from pathlib import Path

import pytest

from zhenzhen_seedance_video.storage import SCHEMA, SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import maintenance_release as source  # noqa: E402
import maintenance_state as state  # noqa: E402
import smoke  # noqa: E402

import maintenance as m  # noqa: E402

pytestmark = pytest.mark.integration


def command(folder, *args):
    return subprocess.run(
        args,
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf8",
        errors="replace",
        timeout=120,
        check=True,
    ).stdout.strip()


def commit(folder):
    command(folder, "git", "add", "--all")
    command(
        folder,
        "git",
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-m",
        "fixture",
    )
    return command(folder, "git", "rev-parse", "HEAD")


def fixture(root):
    root.mkdir()
    command(root, "git", "init", "-b", "fixture")
    command(root, "git", "remote", "add", "origin", source.ORIGIN)
    for name in (".gitignore", "uv.lock", "pyproject.toml", "README.md", ".python-version"):
        shutil.copyfile(ROOT / name, root / name)
    shutil.copytree(ROOT / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__"))


def data(folder, output):
    folder.mkdir(parents=True)
    output.mkdir()
    (output / "clip.mp4").write_bytes(b"synthetic")
    (folder / "database.initialized").write_bytes(b"initial-schema-1\n")
    with closing(sqlite3.connect(folder / "tasks.sqlite3")) as conn:
        conn.executescript(SCHEMA + f"PRAGMA user_version={SCHEMA_VERSION};")
        conn.execute(
            "INSERT INTO tasks(task_id,request_key,api_id,model,kind,rule_version,"
            "intent_digest,effective_parameters,output_dir,connection_binding,stage,created_at) "
            "VALUES('t','key','api','model','k','v','digest','{}',?,'test','settled','now')",
            (str(output),),
        )
        conn.commit()


@pytest.mark.recovery
def test_pinned_powershell_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("UV_OFFLINE", "1")
    # Keep Windows installs independent of the shared cache and sibling fixture.
    monkeypatch.setenv("UV_LINK_MODE", "copy")
    monkeypatch.setenv("TMP", str(tmp_path))
    monkeypatch.setenv("TEMP", str(tmp_path))
    tools, app = tmp_path / "pinned tools", tmp_path / "installed app"
    output = tmp_path / "work space"
    db = Path(os.environ["LOCALAPPDATA"]) / "ZhenzhenSeedanceVideo/state"
    data(db, output)
    fixture(tools)
    fixture(app)
    scripts = tools / "scripts"
    scripts.mkdir()
    for name in (
        "upgrade.ps1",
        "rollback.ps1",
        "maintenance.py",
        "maintenance_state.py",
        "maintenance_release.py",
        "verify_upgrade.py",
        "smoke.py",
        "ci_platform.py",
        "release_control.py",
        "quality_gate.py",
        "ci_acceptance.py",
        "ci_handoff.py",
        "installer_release.py",
        "ci_package_gate.py",
        "ci_network_evidence.py",
        "ci_operations.py",
    ):
        shutil.copyfile(ROOT / "scripts" / name, scripts / name)
    bootstrap = Path("maintenance/src/seedance_maintenance/bootstrap.py")
    (tools / bootstrap).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / bootstrap, tools / bootstrap)
    # Only this isolated tool copy has a local tag transport and a fake Release.
    with (scripts / "maintenance_release.py").open("a") as f:
        f.write("""
def verify_release(tag,sha):
    require(tag=='v1.2.3','fake release')
real_run=run
def run(root,*args,**kwargs):
    try:
        return real_run(root,*args,**kwargs)
    except subprocess.CalledProcessError as exc:
        stage = "uv-sync" if args[:2] == ("uv","sync") else "other"
        print(f"fixture-failure={stage} exit={exc.returncode}",flush=True)
        raise
real_git=git
def git(root,*args):
    if args[0]=='fetch':
        return real_git(root,'fetch','--no-tags','.',args[-1])
    return real_git(root,*args)
""")
    with (tools / "src/zhenzhen_seedance_video/config.py").open("a") as f:
        f.write("\n_read_user_environment = lambda excluded: {}\n")
    pin = commit(tools)
    before = commit(app)
    old = tomllib.loads((app / "pyproject.toml").read_text())["project"]["version"]
    for name in ("pyproject.toml", "uv.lock"):
        path = app / name
        # Dependencies (e.g. mdurl) can have the same version as the application.
        project = 'name = "zhenzhen-seedancevideo-mcp"\nversion = '
        original = project + f'"{old}"'
        text = path.read_text()
        assert text.count(original) == 1
        path.write_text(text.replace(original, project + '"1.2.3"'))
    after = commit(app)
    command(app, "git", "tag", "v1.2.3")
    command(app, "git", "switch", "--detach", before)
    for repo in (tools, app):
        command(repo, "uv", "sync", "--locked", "--no-dev", "--offline")
    (app / ".env").write_text(
        "ZHENZHEN_SEEDANCE_API_KEY=synthetic-secret\n"
        f"ZHENZHEN_SEEDANCE_OUTPUT_DIR={output}\nZHENZHEN_SEEDANCE_EXECUTION_MODE=local\n"
    )
    initial = state.entries([app / ".env", db, output])

    def invoke(name, *args):
        result = subprocess.run(
            [
                "pwsh",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                scripts / (name + ".ps1"),
                "-ProjectDir",
                app,
                "-MaintenanceCommit",
                pin,
                "-StateDir",
                db,
                "-OutputDir",
                output,
                "-HostsStopped",
                *args,
            ],
            capture_output=True,
            timeout=120,
            text=True,
            errors="replace",
        )
        assert "synthetic-secret" not in result.stdout + result.stderr
        return result

    upgrade = invoke("upgrade", "-Tag", "v1.2.3", "-ExpectedCommit", after)
    assert upgrade.returncode == 0, upgrade.stdout
    assert upgrade.stdout.count(f"UPGRADE_OK v1.2.3 {after} ") == 1
    assert state.entries([app / ".env", db, output]) == initial
    manifest = state.home() / upgrade.stdout.split()[-1] / "manifest.json"
    record = state.load(manifest)
    assert record["before"] == before
    extra = output / "new"
    extra.write_text("keep")
    failed = invoke("rollback", "-Manifest", manifest)
    assert failed.returncode != 0 and "ROLLBACK_FAILED step=5" in failed.stdout, failed.stdout
    assert extra.read_text() == "keep" and source.clean(app) == after
    extra.unlink()
    rollback = invoke("rollback", "-Manifest", manifest)
    assert rollback.returncode == 0 and f"ROLLBACK_OK {before}" in rollback.stdout, rollback.stdout
    assert source.clean(app) == before and initial == state.entries([app / ".env", db, output])
    with pytest.raises(ValueError, match="schema drift"):
        source.check_schema(app, before, SCHEMA_VERSION + 1)
    with pytest.raises(subprocess.CalledProcessError):
        command(tools, sys.executable, "-B", scripts / "verify_upgrade.py", app, "1.2.3", before)
    lock = app / "uv.lock"
    lock.write_text(lock.read_text() + "\n# local change\n")
    with pytest.raises(ValueError, match="dirty"):
        m.dependencies(app, before)
    command(app, "git", "restore", "uv.lock")
    (app / ".venv/Lib/site-packages/mcp/__init__.py").unlink()
    with pytest.raises(subprocess.CalledProcessError):
        m.dependencies(app, before)
    (manifest.parent / "files/0").write_text("damaged")
    with pytest.raises(ValueError, match="corrupt"):
        state.load(manifest)


def test_reject_prerelease_and_local_tag_conflict(monkeypatch, tmp_path):
    monkeypatch.setattr(source.ci, "api", lambda path: {"draft": False, "prerelease": True})
    with pytest.raises(ValueError, match="not public"):
        source.verify_release("v1.2.3", "a" * 40)
    monkeypatch.setattr(
        source, "git", lambda _, op, *a: "refs/tags/v1.2.3" if op == "tag" else "b" * 40
    )
    with pytest.raises(ValueError, match="conflicting"):
        source.destination(tmp_path, "v1.2.3", "a" * 40)


@pytest.mark.parametrize("failed", range(1, 11))
def test_each_failure_stops_at_boundary(tmp_path, monkeypatch, capsys, failed):
    # Exercise the real state machine. No calls after the failing gate are allowed.
    from unittest.mock import Mock

    monkeypatch.setattr(m, "TOOLS", tmp_path / "tools")

    root = tmp_path / "app"
    stages = []

    def gate(number, value=None):
        def call(*args, **kwargs):
            stages.append(number)
            if number == failed:
                if number == 9:
                    raise TimeoutError("private-sentinel-938")
                raise ValueError("private-sentinel-938")
            return value

        return call

    before, after = "a" * 40, "b" * 40
    monkeypatch.setattr(m, "preflight", gate(1))
    monkeypatch.setattr(m, "git", lambda *a: before)
    monkeypatch.setattr(m, "branch_ref", lambda *a: "")
    monkeypatch.setattr(source, "clean", lambda _: after if 9 in stages else before)
    monkeypatch.setattr(source, "version", lambda *a: "1.0.0")
    monkeypatch.setattr(state, "stopped", gate(2))
    monkeypatch.setattr(source, "destination", gate(3))
    monkeypatch.setattr(source, "check_collision", Mock())
    monkeypatch.setattr(source, "check_schema", Mock())
    monkeypatch.setattr(state, "layout", gate(4, []))
    monkeypatch.setattr(
        state, "entries", lambda p: {"change": 1} if 9 in stages and failed == 10 else {}
    )
    monkeypatch.setattr(state, "hold_files", Mock())
    state.home().mkdir(parents=True)
    saved = {}

    def save(paths, record):
        gate(5)()
        saved.update(record)
        return "x"

    monkeypatch.setattr(state, "save", save)
    monkeypatch.setattr(state, "load", lambda *a: saved)
    monkeypatch.setattr(m, "install", gate(6))
    monkeypatch.setattr(m, "dependencies", lambda root, s: gate(7)() if s == after else None)

    def independent(name, path, version, *args):
        if version == "1.0.0":
            return "VERSION_OK"
        return gate(8, "VERSION_OK")() if name == "verify_upgrade.py" else gate(9, "DISCOVERY_OK")()

    monkeypatch.setattr(m, "independent", independent)
    (root / ".git").mkdir(parents=True)
    task = m.Maintenance(
        "upgrade", root, "c" * 40, tmp_path / "data/state", tmp_path / "out", "v1.2.3", after
    )
    assert task.main() != 0
    message = capsys.readouterr().out
    assert f"UPGRADE_FAILED step={failed} " in message, message
    assert "UPGRADE_OK" not in message and "private-sentinel-938" not in message
    assert max(stages) == min(failed, 9)
    assert ("rollback.ps1" in message) == (failed >= 6)


def test_wrong_instance_stops_before_install(tmp_path, monkeypatch, capsys):
    from unittest.mock import Mock

    monkeypatch.setattr(m, "TOOLS", tmp_path / "tools")

    monkeypatch.setattr(m, "preflight", Mock())
    monkeypatch.setattr(m, "git", lambda *a: "a" * 40)
    monkeypatch.setattr(source, "clean", lambda _: "a" * 40)
    monkeypatch.setattr(source, "version", lambda *a: "1.0.0")
    monkeypatch.setattr(state, "stopped", Mock())
    monkeypatch.setattr(state, "load", lambda *a: {"root": "other"})
    install = Mock()
    monkeypatch.setattr(m, "install", install)
    task = m.Maintenance(
        "rollback",
        tmp_path / "app",
        "c" * 40,
        tmp_path / "data/state",
        tmp_path / "out",
        tmp_path / "manifest",
    )
    assert task.main() != 0
    assert "ROLLBACK_FAILED step=3 " in capsys.readouterr().out
    install.assert_not_called()


def test_locks_unsent_work_and_ignored_collision(tmp_path):
    from contextlib import ExitStack

    import pywintypes

    with ExitStack() as stack:
        state.exclusive(stack, tmp_path / "lock", True)
        with pytest.raises(pywintypes.error):
            state.exclusive(stack, tmp_path / "lock", True)
    db = tmp_path / "state"
    data(db, tmp_path / "outside")
    with closing(sqlite3.connect(db / "tasks.sqlite3")) as c:
        c.execute("update tasks set stage='tracking'")
        c.commit()
    with pytest.raises(ValueError, match="unsettled"):
        state.database(db / "tasks.sqlite3")
    repo = tmp_path / "instance"
    fixture(repo)
    sha = commit(repo)
    (repo / "notes.local.json").write_text("tracked target")
    command(repo, "git", "add", "-f", "notes.local.json")
    target = commit(repo)
    command(repo, "git", "switch", "--detach", sha)
    (repo / "notes.local.json").write_text("my notes")
    with pytest.raises(ValueError, match="collision"):
        source.check_collision(repo, target)
    assert (repo / "notes.local.json").read_text() == "my notes"


async def test_changed_schema_stops_discovery():
    from types import SimpleNamespace as Obj
    from unittest.mock import AsyncMock

    tools = await smoke.create_server().list_tools()
    tools[0].input_schema = {"type": "null"}
    session = AsyncMock()
    session.initialize.return_value = Obj(
        server_info=Obj(name="zhenzhen-seedancevideo-mcp"),
        protocol_version="2025-11-25",
        capabilities=Obj(tools=True),
    )
    session.list_tools.side_effect = [
        Obj(tools=tools[:1], next_cursor="2"),
        Obj(tools=tools[1:], next_cursor=None),
    ]
    with pytest.raises(ValueError, match="schema"):
        await smoke.discover(session, "1.2.3")
    session.call_tool.assert_not_called()


@pytest.mark.parametrize("fault", ["", "attempt", "workflow", "proof", "asset", "step", "bytes"])
def test_public_release_check(monkeypatch, fault):
    import hashlib
    import json
    from types import SimpleNamespace

    tag = "v1.2.3"
    rev = "a" * 40
    repo = source.release.REPOSITORY
    files = {
        filename: dict(sha256=hashlib.sha256(filename.encode()).hexdigest(), size=len(filename))
        for filename in (
            source.release.SUMS,
            "zhenzhen_seedancevideo_mcp-1.2.3.tar.gz",
            "zhenzhen_seedancevideo_mcp-1.2.3-py3-none-any.whl",
        )
    }
    qualification = dict(
        schema=2,
        repository=repo,
        sha=rev,
        tag=tag,
        version="1.2.3",
        run_id=5,
        attempt=1,
        regression_job=9,
        workflow_sha=rev,
        files=files,
        main_run_id=3,
        main={"sha": rev},
    )
    payload = json.dumps(qualification).encode()
    assets = [
        dict(
            name=n, id=i + 2, state="uploaded", size=f["size"], digest="sha256:" + str(f["sha256"])
        )
        for i, (n, f) in enumerate(files.items())
    ]
    assets.append(
        dict(
            name=source.release.PROOF,
            id=1,
            state="uploaded",
            size=len(payload),
            digest="sha256:" + hashlib.sha256(payload).hexdigest(),
        )
    )
    info = dict(
        tag_name=tag,
        name=tag,
        target_commitish=rev,
        id=1,
        draft=False,
        prerelease=False,
        published_at="now",
        body="notes",
        assets=assets,
    )
    workflow = dict(id=8, path=source.ci.RELEASE_WORKFLOW)
    record = dict(
        id=5,
        run_attempt=1,
        workflow_id=8,
        path=workflow["path"],
        head_sha=rev,
        repository=dict(full_name=repo),
        head_repository=dict(full_name=repo),
        event="workflow_dispatch",
        head_branch="main",
        conclusion="success",
        status="completed",
    )
    job: dict = dict(
        id=9,
        head_sha=rev,
        conclusion="success",
        status="completed",
        steps=[
            dict(name=n, conclusion="success")
            for n in (
                "Validate and build",
                "Upload packages",
                "Freeze qualification",
                "Upload qualification",
            )
        ],
    )
    if fault == "step":
        job["steps"].pop()
    if fault == "workflow":
        record["event"] = "push"
    if fault == "attempt":
        record["run_attempt"] = 2
    if fault == "asset":
        assets[0]["size"] = 2
    if fault == "proof":
        assets[-1]["digest"] = "sha256:" + "0" * 64
    routes = {
        f"repos/{repo}/" + k: v
        for k, v in {
            "releases/tags/" + tag: info,
            "releases/1": info,
            "actions/workflows/release.yml": workflow,
            "actions/runs/5": record,
            "git/ref/tags/" + tag: dict(object=dict(type="commit", sha=rev)),
        }.items()
    }
    monkeypatch.setattr(source.ci, "api", routes.__getitem__)
    monkeypatch.setattr(source.ci, "job_for", lambda *args: job)
    monkeypatch.setattr(source.ci, "pages", lambda path: assets)
    monkeypatch.setattr(source.release, "qualify", lambda proof: qualification)
    monkeypatch.setattr(source.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=payload))
    downloads = {i: name.encode() for i, name in enumerate(files, start=2)}
    downloads[1] = payload
    if fault == "bytes":
        downloads[2] = b"!" + downloads[2][1:]
    monkeypatch.setattr(source.release, "downloaded", lambda repo, asset_id: downloads[asset_id])
    if fault:
        with pytest.raises(
            ValueError, match="Downloaded asset changed" if fault == "bytes" else None
        ):
            source.verify_release(tag, rev)
    else:
        source.verify_release(tag, rev)
