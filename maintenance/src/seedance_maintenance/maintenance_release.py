"""Read-only checks for a published, qualified release on the canonical origin."""

import ast
import hashlib
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts import ci_platform as ci
    from scripts.ci_platform import require
else:
    from . import ci_platform as ci
    from .ci_platform import require

from . import release_control as release
from .toolchain import MATRIX

ORIGIN = f"https://github.com/{release.REPOSITORY}.git"


def run(root: Path, *args, timeout=60):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("GIT_", "PYTHON", "UV_", "PIP_", "ZHENZHEN_"))
        and k.upper() not in {"VIRTUAL_ENV", "UV_CONFIG_FILE", "UV_ENV_FILE"}
    }
    env.update(GIT_TERMINAL_PROMPT="0", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    return (
        subprocess.run(
            args,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=True,
            timeout=timeout,
        )
        .stdout.decode()
        .rstrip("\r\n")
    )


def git(root, *args):
    return run(root, "git", "--no-replace-objects", "-c", "core.hooksPath=NUL", *args)


def clean(root):
    require(
        Path(git(root, "rev-parse", "--show-toplevel")) == root
        and git(root, "remote", "get-url", "origin").removesuffix(".git") == ORIGIN[:-4],
        "unexpected repository",
    )
    require(
        not git(root, "status", "--porcelain", "--untracked-files=no")
        and not git(root, "ls-files", "-u")
        and not git(root, "ls-files", "--", ".env", ".venv")
        and not any(
            (root / ".git" / name).exists()
            for name in (
                "MERGE_HEAD",
                "CHERRY_PICK_HEAD",
                "rebase-merge",
                "rebase-apply",
                "REVERT_HEAD",
            )
        )
        and not git(root, "ls-files", "--others", "--exclude-standard", "--", "src", "scripts")
        and all(line.startswith("H ") for line in git(root, "ls-files", "-v").splitlines()),
        "dirty or hidden changes",
    )
    return ci.sha(git(root, "rev-parse", "HEAD"))


def version(root, sha):
    return release.metadata(
        *(
            tomllib.loads(git(root, "show", f"{ci.sha(sha)}:{f}"))
            for f in ("pyproject.toml", "uv.lock")
        )
    )


def check_schema(root, sha, expected):
    tree = ast.parse(git(root, "show", f"{ci.sha(sha)}:src/zhenzhen_seedance_video/storage.py"))
    versions = [
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "SCHEMA_VERSION"
            for target in node.targets
        )
    ]
    value = ci.one(versions)
    require(isinstance(value, ast.Constant) and value.value == expected, "schema drift")


def historical(version, sha):
    evidence = MATRIX["source_evidence"]
    stem = "zhenzhen_seedancevideo_mcp-" + version
    require(
        evidence["schema"] == 2
        and evidence["tag"] == "v" + version
        and sha == MATRIX["source_sha"]
        and version == MATRIX["source"]
        and set(evidence["files"])
        == {stem + ".tar.gz", stem + "-py3-none-any.whl", release.SUMS, release.PROOF}
        and all(
            f["size"] > 0 and re.fullmatch("[a-f0-9]{64}", f["sha256"])
            for f in evidence["files"].values()
        ),
        "unsupported historical installation",
    )
    return evidence


def verify_release(tag, sha, digest):
    require(os.environ.get("GH_HOST", "github.com").lower() == "github.com", "host")
    repo = release.REPOSITORY
    prefix = f"repos/{repo}"
    info = ci.api(f"{prefix}/releases/tags/{tag}")
    require(
        info["draft"] is False
        and info["prerelease"] is False
        and info["target_commitish"] == sha
        and info["tag_name"] == tag
        and info["published_at"],
        "not public and final",
    )
    asset = ci.one([a for a in info["assets"] if a["name"] == release.PROOF])
    raw = subprocess.run(
        [
            "gh",
            "api",
            "-H",
            "Accept: application/octet-stream",
            f"{prefix}/releases/assets/{ci.natural(asset['id'])}",
        ],
        capture_output=True,
        check=True,
        timeout=45,
    ).stdout
    proof = json.loads(raw)
    require(
        proof["schema"] == 3
        and proof["repository"] == repo
        and proof["sha"] == sha
        and proof["tag"] == tag == "v" + proof["version"]
        and release.qualify(proof) == proof,
        "wrong qualification",
    )
    rid, attempt = ci.natural(proof["run_id"]), ci.natural(proof["attempt"])
    workflow = ci.api(f"{prefix}/actions/workflows/release.yml")
    record = ci.api(f"{prefix}/actions/runs/{rid}")
    job = ci.job_for(repo, rid, attempt, "regression")
    require(
        record["id"] == rid
        and record["workflow_id"] == workflow["id"]
        and record["path"] == workflow["path"] == ci.RELEASE_WORKFLOW
        and record["repository"]["full_name"] == record["head_repository"]["full_name"] == repo
        and record["event"] == "workflow_dispatch"
        and record["head_branch"] == "main"
        and record["run_attempt"] == attempt
        and job["id"] == proof["regression_job"]
        and record["head_sha"] == job["head_sha"] == ci.sha(proof["workflow_sha"])
        and job["status"] == record["status"] == "completed"
        and job["conclusion"] == record["conclusion"] == "success",
        "unverified run",
    )
    for name in (
        "Validate and build",
        "Upload packages",
        "Freeze qualification",
        "Upload qualification",
    ):
        require(
            ci.one([s for s in job["steps"] if s["name"] == name])["conclusion"] == "success",
            "incomplete checks",
        )
    stem = "zhenzhen_seedancevideo_mcp-" + tag[1:]
    files = proof["files"]
    candidate = ci.job_for(repo, rid, attempt, "candidate")
    require(
        candidate["head_sha"] == record["head_sha"]
        and candidate["status"] == "completed"
        and candidate["conclusion"] == "success",
        "candidate",
    )
    name = f"seedance-maintenance-{tag[1:]}-win_amd64.zip"
    require(
        files[name]["sha256"] == digest
        and proof["maintenance_version"] == MATRIX["target"]
        and proof["matrix_sha256"]
        == hashlib.sha256(Path(__file__).with_name("matrix.json").read_bytes()).hexdigest(),
        "unbound tool",
    )
    require(
        set(files) == {name, release.SUMS, stem + ".tar.gz", stem + "-py3-none-any.whl"}
        and all(
            re.fullmatch("[a-f0-9]{64}", f["sha256"]) and f["size"] > 0 for f in files.values()
        ),
        "assets",
    )
    files[release.PROOF] = dict(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    release.verify_remote(proof, info["body"], files, info["id"], False)
    return json.loads(raw)


def destination(root, tag, sha, digest):
    ci.sha(sha)
    require(re.fullmatch(r"v\d+\.\d+\.\d+(?:\.dev\d+)?", tag), "tag")
    ref = "refs/tags/" + tag
    if ref in git(root, "tag", "--list", tag, "--format=%(refname)").splitlines():
        require(git(root, "rev-parse", ref + "^{commit}") == sha, "conflicting tag")
    qualification = verify_release(tag, sha, digest)
    git(root, "fetch", "--no-tags", "--no-recurse-submodules", "origin", ref)
    require(
        git(root, "rev-parse", "FETCH_HEAD^{commit}") == sha and version(root, sha) == tag[1:],
        "fetched tag mismatch",
    )
    return qualification


def check_collision(root, sha):
    tracked = {
        s.casefold() for s in git(root, "ls-tree", "-r", "-z", "--name-only", sha).split("\0") if s
    }
    require(not any(s == ".env" or s.startswith(".venv/") for s in tracked), "private paths")
    ancestors = {str(p).replace("\\", "/") for f in tracked for p in Path(f).parents}
    tracked_paths = tracked | ancestors
    for name in git(root, "ls-files", "--others", "-z").split("\0"):
        name = name.casefold()
        if name and not name.startswith(".venv/"):
            require(
                not (name.startswith(("src/", "scripts/")) and "__pycache__/" not in name),
                "unexpected source",
            )
            require(
                name not in tracked_paths
                and not any(p.as_posix() in tracked for p in Path(name).parents),
                "collision",
            )
