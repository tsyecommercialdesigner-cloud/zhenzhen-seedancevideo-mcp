"""Exercise the unmodified frozen CLI. Git transport and GitHub responses are test-only."""

import base64
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from ci_platform import require
from release_control import PROOF, REPOSITORY, describe, digest

OLD = "7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16"
ORIGIN = f"https://github.com/{REPOSITORY}.git"


def git(path, *args):
    return subprocess.check_output(["git", "-C", path, *args], text=True).strip()


def routes(source, sha, folder, proof):
    tag = proof["tag"]
    ref = dict(object=dict(type="commit", sha=sha))
    assets = [
        dict(
            name=p.name, id=i, size=p.stat().st_size, digest="sha256:" + digest(p), state="uploaded"
        )
        for i, p in enumerate(folder.iterdir(), 1)
    ]
    info = dict(
        id=1,
        target_commitish=sha,
        tag_name=tag,
        name=tag,
        body="candidate",
        assets=assets,
        draft=False,
        prerelease=False,
        published_at="simulation",
    )
    store = {
        "git/ref/heads/main": ref,
        "git/ref/tags/" + tag: ref,
        "releases/tags/" + tag: info,
        "releases/1": info,
        "releases/1/assets": assets,
    }
    for name in ("pyproject.toml", "uv.lock"):
        content = subprocess.check_output(["git", "-C", source, "show", sha + ":" + name])
        store["contents/" + name] = dict(
            type="file", encoding="base64", content=base64.b64encode(content).decode()
        )
    repo = dict(full_name=REPOSITORY)
    for event in ("push", "workflow_dispatch"):
        push = event == "push"
        rid = proof["main_run_id" if push else "run_id"]
        attempt = proof["main"]["attempt"] if push else proof["attempt"]
        wf = "pr-checks.yml" if push else "release.yml"
        key = "actions/runs/" + str(rid)
        wid = proof["main"]["workflow_id"] if push else 200
        path = ".github/workflows/" + wf
        head = sha if push else proof["workflow_sha"]
        store["actions/workflows/" + wf] = dict(id=wid, path=path)
        store[key] = dict(
            id=rid,
            path=path,
            workflow_id=wid,
            repository=repo,
            head_repository=repo,
            head_branch="main",
            head_sha=head,
            event=event,
            run_attempt=attempt,
            status="completed",
            conclusion="success",
            html_url=proof["main"]["url"],
        )
        jobs = []
        for job in ["quality"] if push else ["regression", "candidate"]:
            steps = (
                ["Run tier checks", "Record scope", "Upload evidence"]
                if push
                else [
                    "Validate and build",
                    "Upload packages",
                    "Freeze qualification",
                    "Upload qualification",
                ]
            )
            jobs.append(
                dict(
                    id=proof["main"]["job_id"] if push else proof["regression_job"] + len(jobs),
                    run_id=rid,
                    name=job,
                    head_sha=head,
                    status="completed",
                    conclusion="success",
                    steps=[dict(name=n, conclusion="success") for n in steps],
                )
            )
        store[f"{key}/attempts/{attempt}/jobs"] = dict(total_count=len(jobs), jobs=jobs)
    return store


def adapters(home, source, sha, folder, proof):
    # Use isolated Windows entry launchers. The wheel has no test mode or endpoint override.
    from pip._vendor.distlib.scripts import ScriptMaker

    maker = ScriptMaker(None, str(home))
    maker.variants.discard("X.Y")
    (home / "routes.json").write_text(json.dumps(routes(source, sha, folder, proof)))
    for name, body in {
        "gh": f"""
import json,sys
path=sys.argv[-1].split('?')[0].removeprefix('repos/{REPOSITORY}/')
if path.startswith('releases/assets/'):
    sys.stdout.buffer.write(open({str(folder / PROOF)!r},'rb').read())
else:
    print(json.dumps(json.load(open({str(home / "routes.json")!r}))[path]))
""",
        "git": f"""
import subprocess,sys
args=sys.argv[1:]
if 'fetch' in args:
    args[args.index('origin')]={str(source)!r}
code=subprocess.call([{shutil.which("git")!r},*args])
from pathlib import Path
flag=Path({str(home / "interrupt")!r})
if not code and "switch" in args and flag.exists():
    flag.unlink()
    sys.exit(77)
sys.exit(code)
""",
    }.items():
        maker._write_script([name], maker._get_shebang("utf-8"), body.encode(), [], "py")
        require((home / (name + ".exe")).is_file(), "test adapter")


def data(app, local):
    from zhenzhen_seedance_video.storage import SCHEMA, SCHEMA_VERSION

    parent = local / "ZhenzhenSeedanceVideo"
    db = parent / "state"
    db.mkdir(parents=True)
    output = local / "custom output"
    material = parent / "materials/input.bin"
    material.parent.mkdir()
    material.write_bytes(b"synthetic input")
    output.mkdir()
    history = local / "historical"
    history.mkdir()
    video = history / "clip.mp4"
    video.write_bytes(b"synthetic video")
    marker = db / "database.initialized"
    marker.write_bytes(b"initial-schema-1\n")
    with closing(sqlite3.connect(db / "tasks.sqlite3")) as conn:
        conn.executescript(SCHEMA + f"PRAGMA user_version={SCHEMA_VERSION};")
        conn.execute(
            "INSERT INTO tasks(task_id,request_key,api_id,model,kind,rule_version,"
            "intent_digest,effective_parameters,output_dir,connection_binding,stage,created_at) "
            "VALUES('t','key','api','model','k','v','digest','{}',?,'test','settled','now')",
            (str(history),),
        )
        conn.commit()
    (app / ".env").write_text(
        "ZHENZHEN_SEEDANCE_API_KEY=fixture\nZHENZHEN_SEEDANCE_EXECUTION_MODE=local\n"
        f"ZHENZHEN_SEEDANCE_OUTPUT_DIR={output}\n"
    )
    return db, output, [app / ".env", marker, db / "tasks.sqlite3", video, material]


def exercise(source, folder, home, uv):
    proof = json.loads((folder / PROOF).read_bytes())
    sha = proof["sha"]
    require(
        proof["schema"] == 3 and describe(folder, proof["version"]) == proof["files"],
        "frozen assets",
    )
    bundle = folder / f"seedance-maintenance-{proof['version']}-win_amd64.zip"
    # Source is an isolated mirror with the simulated tag. No mutation of the working repository.
    require(git(source, "rev-parse", proof["tag"] + "^{commit}") == sha, "candidate sha")
    app = home / "app"
    git(home, "clone", "--quiet", "--no-local", "--no-tags", str(source), str(app))
    git(app, "switch", "--detach", OLD)
    git(app, "remote", "set-url", "origin", ORIGIN)
    local = home / "local"
    db, out, files = data(app, local)
    before = list(map(digest, files))
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("UV_", "PYTHON", "GIT_", "GH_", "GITHUB_", "ZHENZHEN_"))
        and k.upper() != "VIRTUAL_ENV"
    }
    env.update(
        LOCALAPPDATA=str(local),
        UV_CACHE_DIR=str(home / "cache"),
        TMP=str(home),
        TEMP=str(home),
        ZHENZHEN_SEEDANCE_API_KEY="fixture",
        ZHENZHEN_SEEDANCE_EXECUTION_MODE="local",
    )
    subprocess.run(
        [
            uv,
            "sync",
            "--no-config",
            "--no-python-downloads",
            "--python",
            getattr(sys, "_base_executable", sys.executable),
            "--locked",
            "--no-dev",
            "--directory",
            app,
        ],
        check=True,
        env=env,
    )
    adapters(home, source, sha, folder, proof)
    env["PATH"] = str(home) + os.pathsep + env["PATH"]
    extracted = home / "tool"
    with zipfile.ZipFile(bundle) as z:
        require(
            all(
                len(p.parts) <= 2 and not p.drive and not p.root and ".." not in p.parts
                for p in map(Path, z.namelist())
            ),
            "paths",
        )
        z.extractall(extracted)
    wheels = extracted / "wheels"
    (wheel,) = wheels.glob("zhenzhen_seedance_maintenance*.whl")
    launcher = uv.with_name("uvx.exe")
    prefix = [
        launcher,
        "--no-config",
        "--offline",
        "--python",
        getattr(sys, "_base_executable", sys.executable),
        "--no-index",
        "--find-links",
        wheels,
        "--from",
        wheel,
        "seedance-maintenance",
    ]
    common = ["--project-dir", app, "--uvx", launcher, "--target-uv", uv, "--restore-uv", uv]
    flags = [
        "--state-dir",
        db,
        "--output-dir",
        out,
        "--bundle",
        bundle,
        "--bundle-sha256",
        digest(bundle),
        "--hosts-stopped",
    ]
    target = ["--tag", proof["tag"], "--expected-commit", sha]

    def invoke(cmd, *extra, ok=True):
        result = subprocess.run(
            [*prefix, cmd, *common, *extra],
            env=env,
            cwd=home,
            timeout=900,
            text=True,
            capture_output=True,
        )
        print(result.stdout, flush=True)
        require((result.returncode == 0) == ok, "candidate " + cmd)
        return result.stdout

    invoke("doctor", *target)
    if "0.12.8" in subprocess.check_output([uv, "--version"], text=True):
        (home / "interrupt").touch()
        failed = invoke("upgrade", *flags, *target, ok=False)
        require(
            "UPGRADE_FAILED restart=no step=6 " in failed and git(app, "rev-parse", "HEAD") == sha,
            "interruption",
        )
        ident = failed.split("backup=")[1].split()[0]
        manifest = local / "ZhenzhenMaintenance" / ident / "manifest.json"
        require(
            f"ROLLBACK_OK {OLD} {ident}" in invoke("rollback", *flags, "--manifest", manifest),
            "interrupted rollback",
        )
        require(before == list(map(digest, files)), "interrupted data")
    upgrade = invoke("upgrade", *flags, *target)
    require(
        upgrade.count(f"UPGRADE_OK {proof['tag']} {sha} ") == 1
        and git(app, "rev-parse", "HEAD") == sha,
        "upgrade",
    )
    ident = upgrade.split()[-1]
    manifest = local / "ZhenzhenMaintenance" / ident / "manifest.json"
    require(before == list(map(digest, files)), "changed data")
    extra = out / "new.mp4"
    extra.write_bytes(b"new")
    restore = [*flags, "--manifest", manifest]
    invoke("rollback", *restore, ok=False)
    require(extra.read_bytes() == b"new" and git(app, "rev-parse", "HEAD") == sha, "overwrite")
    extra.unlink()
    env["UV_CACHE_DIR"] = str(home / "new-cache")
    (app / ".venv/Scripts/zhenzhen-seedance-video.exe").unlink()
    # Damage unchanged dependencies too. Metadata-only sync would overlook both.
    site = app / ".venv/Lib/site-packages/idna"
    missing, changed = site / "core.py", site / "intranges.py"
    expected = [digest(missing), digest(changed)]
    missing.unlink()
    changed.unlink()  # Never write through a cache hardlink.
    changed.write_bytes(b"damaged")
    rollback = invoke("rollback", *restore)
    require(expected == [digest(missing), digest(changed)], "damaged dependencies")
    require(
        rollback.count(f"ROLLBACK_OK {OLD} {ident}") == 1 and git(app, "rev-parse", "HEAD") == OLD,
        "rollback",
    )
    repeated = invoke("rollback", *restore, ok=False)
    require("reason=ALREADY_RESTORED " in repeated and "ROLLBACK_OK" not in repeated, "duplicate")
    require(before == list(map(digest, files)), "rollback changed data")
    print("SIMULATED_CANDIDATE_OK", sha)


def global_snapshot():
    # Never print workstation paths or environment values.
    return subprocess.check_output(
        [
            "pwsh",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop'; foreach($name in 'uv.exe','uvx.exe','python.exe'){"
            "$cmd=Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | "
            "Select-Object -First 1;"
            "if($cmd){$cmd.Source; if($cmd.Source -notmatch 'WindowsApps'){"
            "& $cmd.Source --version}}};"
            "[Environment]::GetEnvironmentVariable('Path','User');"
            "[Environment]::GetEnvironmentVariable('Path','Machine');"
            "Get-ExecutionPolicy -List | ConvertTo-Json",
        ],
        timeout=30,
    )


def run_matrix(mirror, folder, root):
    before = global_snapshot()
    try:
        with tempfile.TemporaryDirectory(dir=root) as case:
            exercise(
                mirror, folder, Path(case), Path(shutil.which("uv") or "").resolve(strict=True)
            )
        portable_case(mirror, folder, root)
    finally:
        require(global_snapshot() == before, "global environment drift")


def portable_case(mirror, folder, root):
    names = ("uv.exe", "uvx.exe")
    path = os.pathsep.join(
        entry
        for entry in os.get_exec_path()
        if entry and not any((Path(entry.strip('"')) / name).exists() for name in names)
    )
    with patch.dict(os.environ, PATH=path):
        require(all(shutil.which(name) is None for name in names), "global tool visible")
        portable = json.loads(
            Path("maintenance/src/seedance_maintenance/matrix.json").read_bytes()
        )["portable"]
        with urllib.request.urlopen(portable["url"], timeout=60) as response:
            archive = root / "portable.whl"
            archive.write_bytes(response.read())
        require(digest(archive) == portable["sha256"], "portable digest")
        with zipfile.ZipFile(archive) as z:
            for name in ("uv.exe", "uvx.exe"):
                (member,) = [m for m in z.namelist() if m.endswith("/scripts/" + name)]
                (root / name).write_bytes(z.read(member))
        with tempfile.TemporaryDirectory(dir=root) as case:
            exercise(mirror, folder, Path(case), root / "uv.exe")
        require(all(shutil.which(name) is None for name in names), "global tool added")


def candidate_root(temp):
    # Hosted Windows TEMP can contain an 8.3 alias (RUNNER~1). Only normalize
    # our own fixture, before deriving the mirror, installations and state.
    return Path(temp).resolve(strict=True)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    require(digest(folder / PROOF) == os.environ["PROOF_SHA"], "proof digest")
    proof = json.loads((folder / PROOF).read_bytes())
    require(
        proof["sha"] == os.environ["MAIN_SHA"]
        and proof["artifact_id"] == int(os.environ["PACKAGES_ID"]),
        "binding",
    )
    with tempfile.TemporaryDirectory() as temp:
        root = candidate_root(temp)
        mirror = root / "mirror"
        git(root, "clone", "--no-local", "--no-tags", str(Path.cwd()), str(mirror))
        git(mirror, "tag", proof["tag"], proof["sha"])
        run_matrix(mirror, folder, root)
