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

PACKAGE = Path(__file__).resolve().parents[1] / "maintenance/src/seedance_maintenance"
SOURCES = json.loads((PACKAGE / "matrix.json").read_bytes())["sources"]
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
    main = proof["main"]
    cursor = main["baseline"]
    for member, commit in zip(main["members"], main["landings"], strict=True):
        number = member["number"]
        store[f"pulls/{number}"] = dict(
            number=number,
            id=number,
            created_at="2026-12-17T10:38:30Z",
            merged_at="2026-12-17T10:40:12Z",
            merge_commit_sha=commit,
            head=dict(repo=repo, sha=member["sha"], ref=member["ref"]),
            base=dict(repo=repo, ref="main", sha=cursor),
        )
        store[f"commits/{member['sha']}/pulls"] = [store[f"pulls/{number}"]]
        store["git/commits/" + commit] = dict(
            sha=commit,
            tree=dict(sha=main["tree"]),
            parents=[dict(sha=cursor), dict(sha=member["sha"])],
        )
        cursor = commit
    for gate in (True, False):
        event = main["event"] if gate else "workflow_dispatch"
        rid = main["run_id"] if gate else proof["run_id"]
        attempt = proof["main"]["attempt"] if gate else proof["attempt"]
        wf = "pr-checks.yml" if gate else "release.yml"
        key = "actions/runs/" + str(rid)
        wid = proof["main"]["workflow_id"] if gate else 200
        path = ".github/workflows/" + wf
        head = main["source"] if gate else proof["workflow_sha"]
        store["actions/workflows/" + wf] = dict(id=wid, path=path)
        store[key] = dict(
            id=rid,
            path=path,
            workflow_id=wid,
            pull_requests=[
                dict(number=m["number"], head=dict(sha=m["sha"]), base=dict(sha=main["baseline"]))
                for m in main["members"]
            ]
            if gate
            else [],
            repository=repo,
            head_repository=repo,
            head_branch=main["head_branch"] if gate else "main",
            head_sha=head,
            event=event,
            run_attempt=attempt,
            status="completed",
            conclusion="success",
        )
        if gate:
            store[key].update(
                run_number=17,
                created_at="2026-12-17T10:38:38Z",
                run_started_at="2026-12-17T10:38:41Z",
            )
            store["actions/workflows/pr-checks.yml/runs"] = dict(
                total_count=1, workflow_runs=[store[key]]
            )
        jobs = []
        for job in (
            ["main-contract-integration"]
            if gate
            else ["regression", "candidate", "draft", "publish"]
        ):
            steps = (
                ["Run tier checks", "Record scope", "Upload evidence"]
                if gate
                else [
                    "Validate and build",
                    "Upload packages",
                    "Freeze qualification",
                    "Upload qualification",
                ]
            )
            jobs.append(
                dict(
                    id=proof["main"]["job_id"] if gate else proof["regression_job"] + len(jobs),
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


def adapters(home, source, sha, folder, proof, row):
    # Use isolated Windows entry launchers. The wheel has no test mode or endpoint override.
    from pip._vendor.distlib.scripts import ScriptMaker

    maker = ScriptMaker(None, str(home))
    maker.variants.discard("X.Y")
    store = routes(source, sha, folder, proof)
    store["git/ref/tags/" + row["tag"]] = dict(object=dict(type="commit", sha=row["sha"]))
    store["releases/tags/" + row["tag"]] = dict(
        store["releases/1"], id=2, tag_name=row["tag"], name=row["tag"], target_commitish=row["sha"]
    )
    store["releases/2/assets"] = [
        dict(name=k, id=i, state="uploaded", size=v["size"], digest="sha256:" + v["sha256"])
        for i, (k, v) in enumerate(row["files"].items(), 1)
    ]
    (home / "routes.json").write_text(json.dumps(store))
    # Inject transport only into this child interpreter. Never ship a test endpoint.
    (home / "sitecustomize.py").write_text(f"""
from pathlib import Path
import http.client,io,json
base=Path(__file__).parent
class Reply(io.BytesIO):
    status=200
    def getheader(self,name):
        return None
class Fixture:
    def __init__(self,host,**kw):
        self.host=host
    def request(self,method,path,headers):
        assert method=='GET' and set(headers)=={{'User-Agent'}}
        assert not (base/'offline').exists()
        self.path=path.split('?')[0]
        with (base/'requests').open('a') as f:
            print(self.path,file=f)
    def getresponse(self):
        if self.host=='github.com':
            assert self.path.startswith('/{REPOSITORY}/releases/download/{proof["tag"]}/')
            return Reply((Path({str(folder)!r})/self.path.split('/')[-1]).read_bytes())
        assert self.host=='api.github.com'
        routes=json.loads((base/'routes.json').read_text())
        return Reply(json.dumps(routes[self.path.removeprefix('/repos/{REPOSITORY}/')]).encode())
    def close(self): pass
http.client.HTTPSConnection=Fixture
""")
    for name, body in {
        "git": f"""
import subprocess,sys
args=sys.argv[1:]
if 'fetch' in args and {ORIGIN!r} in args:
    args[args.index({ORIGIN!r})]={str(source)!r}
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
    cred = parent / "credentials/binding.bin"
    cred.parent.mkdir()
    cred.write_bytes(b"synthetic credential binding")
    current = output / "kept.mp4"
    current.write_bytes(b"current")
    return db, output, [app / ".env", marker, db / "tasks.sqlite3", video, material, cred, current]


def exercise(source, folder, home, uv, row, *, public=False, python=None):
    python = python or getattr(sys, "_base_executable", sys.executable)
    old = row["sha"]
    proof = json.loads((folder / PROOF).read_bytes())
    sha = proof["sha"]
    require(
        proof["schema"] == 4 and describe(folder, proof["version"]) == proof["files"],
        "frozen assets",
    )
    bundle = folder / f"seedance-maintenance-{proof['version']}-win_amd64.zip"
    # Use a fresh clone of the isolated mirror for each real source revision.
    require(git(source, "rev-parse", proof["tag"] + "^{commit}") == sha, "candidate sha")
    app = home / "app"
    git(home, "clone", "--quiet", "--no-local", "--no-tags", str(source), str(app))
    git(app, "switch", "--detach", old)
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
            python,
            "--locked",
            "--no-dev",
            "--directory",
            app,
        ],
        check=True,
        env=env,
    )
    if not public:
        adapters(home, source, sha, folder, proof, row)
    env["PATH"] = os.pathsep.join(
        [str(home)]
        + [x for x in env["PATH"].split(os.pathsep) if x and not (Path(x) / "gh.exe").exists()]
    )
    if not public:
        env["PYTHONPATH"] = str(home)
    require(not shutil.which("gh", path=env["PATH"]), "gh visible")
    verifier = home / "bootstrap.py"
    path = "maintenance/src/seedance_maintenance/bootstrap.py"
    if public:
        from http.client import HTTPSConnection

        client = HTTPSConnection("raw.githubusercontent.com", timeout=35)
        try:
            client.request("GET", f"/{REPOSITORY}/{sha}/{path}")
            with client.getresponse() as response:
                require(response.status == 200, "public bootstrap")
                verifier.write_bytes(response.read(100000))
        finally:
            client.close()
    else:
        verifier.write_bytes((PACKAGE / "bootstrap.py").read_bytes())
    expected = subprocess.check_output(
        ["git", "-C", source, "show", sha + ":maintenance/src/seedance_maintenance/bootstrap.py"]
    )
    require(verifier.read_bytes() == expected, "bootstrap changed")
    receipt = folder / PROOF
    extracted = Path(
        subprocess.check_output(
            [
                python,
                "-B",
                verifier,
                proof["tag"],
                sha,
                str(receipt.stat().st_size),
                digest(receipt),
                str(bundle.stat().st_size),
                digest(bundle),
                home / "tool",
            ],
            env=env,
            cwd=home,
            text=True,
        ).strip()
    )
    bundle = extracted / bundle.name
    wheels = extracted / "wheels"
    (wheel,) = wheels.glob("zhenzhen_seedance_maintenance*.whl")
    launcher = uv.with_name("uvx.exe")
    prefix = [
        launcher,
        "--no-config",
        "--offline",
        "--python",
        python,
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
            [
                *prefix,
                cmd,
                *common,
                *extra,
                *(
                    ["--proof-size", str(receipt.stat().st_size), "--proof-sha256", digest(receipt)]
                    if cmd == "upgrade"
                    else []
                ),
            ],
            env=env,
            cwd=home,
            timeout=900,
            text=True,
            capture_output=True,
        )
        print(result.stdout, flush=True)
        if (result.returncode == 0) != ok:
            print(result.stderr[-500:], flush=True)
        require((result.returncode == 0) == ok, "candidate " + cmd)
        return result.stdout

    result = json.loads(invoke("doctor", *target))
    require(
        result["supported_source"]
        and result["current"] == old
        and result["restore_version"] == row["version"],
        "wrong recovery target",
    )
    if not public and "0.12.8" in subprocess.check_output([uv, "--version"], text=True):
        (home / "interrupt").touch()
        failed = invoke("upgrade", *flags, *target, ok=False)
        require(
            "UPGRADE_FAILED restart=no step=6 " in failed and git(app, "rev-parse", "HEAD") == sha,
            "interruption",
        )
        ident = failed.split("backup=")[1].split()[0]
        manifest = local / "ZhenzhenMaintenance" / ident / "manifest.json"
        (home / "offline").touch()
        (app / ".venv/Scripts/zhenzhen-seedance-video.exe").unlink()
        env["UV_CACHE_DIR"] = str(home / "empty-cache")
        require(
            f"ROLLBACK_OK {old} {ident}" in invoke("rollback", *flags, "--manifest", manifest),
            "interrupted rollback",
        )
        require(before == list(map(digest, files)), "interrupted data")
        (home / "offline").unlink()
    upgrade = invoke("upgrade", *flags, *target)
    require(
        upgrade.count(f"UPGRADE_OK {proof['tag']} {sha} ") == 1
        and git(app, "rev-parse", "HEAD") == sha,
        "upgrade",
    )
    ident = upgrade.split()[-1]
    manifest = local / "ZhenzhenMaintenance" / ident / "manifest.json"
    require(before == list(map(digest, files)), "changed data")
    (home / "offline").touch()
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
        rollback.count(f"ROLLBACK_OK {old} {ident}") == 1 and git(app, "rev-parse", "HEAD") == old,
        "rollback",
    )
    repeated = invoke("rollback", *restore, ok=False)
    require("reason=ALREADY_RESTORED " in repeated and "ROLLBACK_OK" not in repeated, "duplicate")
    require(before == list(map(digest, files)), "rollback changed data")
    if not public and row["tag"] == "v0.1.0":
        require("v0.1.1" not in (home / "requests").read_text(), "intermediate request")
    case = "public" if public else "candidate"
    tool = subprocess.check_output([uv, "--version"], text=True).split()[1]
    print(case.upper() + "_ROUNDTRIP_OK", old, sha, digest(bundle), tool, flush=True)
    return dict(
        case=case,
        source=old,
        target=sha,
        bundle=digest(bundle),
        tool=tool,
        run=proof["run_id"],
        attempt=proof["attempt"],
        job=proof["regression_job"],
    )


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


def verify_results(results, folder, *, public=False):
    proof = json.loads((folder / PROOF).read_bytes())
    tools = ["0.12.9"] if public else ["0.12.9", "0.12.8"]
    expected = [
        dict(
            case="public" if public else "candidate",
            source=row["sha"],
            target=proof["sha"],
            bundle=digest(folder / f"seedance-maintenance-{proof['version']}-win_amd64.zip"),
            tool=tool,
            run=proof["run_id"],
            attempt=proof["attempt"],
            job=proof["regression_job"],
        )
        for tool in tools
        for row in SOURCES
    ]
    require(
        [row["tag"] for row in SOURCES] == ["v0.1.0", "v0.1.1"] and results == expected,
        "missing or mixed maintenance evidence",
    )
    print(json.dumps(results, sort_keys=True), flush=True)


def run_matrix(mirror, folder, root, *, public=False):
    results = []
    before = global_snapshot()
    try:
        for row in SOURCES:
            with tempfile.TemporaryDirectory(dir=root) as case:
                results.append(
                    exercise(
                        mirror,
                        folder,
                        Path(case),
                        Path(shutil.which("uv") or "").resolve(strict=True),
                        row,
                        public=public,
                    )
                )
        if not public:
            results.extend(portable_case(mirror, folder, root))
        verify_results(results, folder, public=public)
    finally:
        require(global_snapshot() == before, "global environment drift")


def portable_case(mirror, folder, root):
    results = []
    names = ("uv.exe", "uvx.exe", "python.exe", "gh.exe")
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
        runtime = root / "managed-python"
        subprocess.run(
            [
                root / "uv.exe",
                "--no-config",
                "python",
                "install",
                "3.12.14",
                "--install-dir",
                runtime,
                "--no-bin",
                "--no-registry",
            ],
            check=True,
            env=dict(os.environ, UV_CACHE_DIR=str(root / "runtime-cache")),
            timeout=240,
        )
        python = runtime / "cpython-3.12.14-windows-x86_64-none/python.exe"
        require(python.is_file(), "portable interpreter")
        for row in SOURCES:
            with tempfile.TemporaryDirectory(dir=root) as case:
                results.append(
                    exercise(mirror, folder, Path(case), root / "uv.exe", row, python=python)
                )
        require(all(shutil.which(name) is None for name in names), "global tool added")
    return results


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
        if sys.argv[2:] == ["--public"]:
            for row in [*SOURCES, proof]:
                require(git(Path.cwd(), "rev-parse", row["tag"] + "^{commit}") == row["sha"], "tag")
                git(mirror, "tag", row["tag"], row["sha"])
            run_matrix(mirror, folder, root, public=True)
        else:
            require(len(sys.argv) == 2, "usage")
            git(mirror, "tag", proof["tag"], proof["sha"])
            run_matrix(mirror, folder, root)
