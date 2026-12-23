"""Read-only checks for a published, qualified release on the canonical origin."""

import ast
import hashlib
import os
import re
import subprocess
import tempfile
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from . import bootstrap

if TYPE_CHECKING:
    from scripts import ci_platform as ci
    from scripts.ci_platform import require
else:
    from . import ci_platform as ci
    from .ci_platform import require

from . import release_control as release
from .toolchain import MATRIX

ORIGIN = f"https://github.com/{release.REPOSITORY}.git"


def git_proxy(env):
    if env.get("HTTPS_PROXY") or env.get("ALL_PROXY"):
        return
    try:
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                ["git", "config", "--get-urlmatch", "http.proxy", ORIGIN],
                cwd=folder,
                env=dict(env, GIT_CEILING_DIRECTORIES=str(Path(folder).parent)),
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
        if result.returncode == 1 and not result.stdout:
            return
        proxy = result.stdout.decode().rstrip("\r\n")
        if result.returncode or any(ord(char) < 33 for char in proxy):
            raise ValueError
        if proxy:
            parsed = urlsplit(proxy if "://" in proxy else "http://" + proxy)
            if (
                parsed.scheme not in ("http", "https", "socks4", "socks4a", "socks5", "socks5h")
                or not parsed.hostname
                or parsed.path not in ("", "/")
                or parsed.query
                or parsed.fragment
                or parsed.port == 0
            ):
                raise ValueError
            env["HTTPS_PROXY"] = proxy
    except (ValueError, OSError, subprocess.SubprocessError):
        raise bootstrap.EvidenceError("GIT_PROXY_INVALID check-proxy") from None


def run(root: Path, *args, timeout=60):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(
            ("GIT_", "GH_", "GITHUB_", "PYTHON", "UV_", "PIP_", "ZHENZHEN_")
        )
        and k.upper() not in {"VIRTUAL_ENV", "UV_CONFIG_FILE", "UV_ENV_FILE"}
    }
    env.update(
        GIT_NO_LAZY_FETCH="1",
        GCM_INTERACTIVE="never",
        UV_PYTHON_DOWNLOADS="never",
        GIT_TERMINAL_PROMPT="0",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
    )
    # Local status and checkout must use the installation's original CRLF policy.
    remote = args[0] == "git" and ORIGIN in args and ("fetch" in args or "ls-remote" in args)
    if remote:
        git_proxy(env)
    if args[0] == "git" and ("fetch" in args or "init" in args or "ls-remote" in args):
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    try:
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
    except (OSError, subprocess.SubprocessError):
        if remote:
            code = "GIT_TAG_QUERY_FAILED" if "ls-remote" in args else "GIT_FETCH_FAILED"
            raise bootstrap.EvidenceError(code + " check-network-and-proxy") from None
        raise


def git(root, *args):
    return run(
        root,
        "git",
        "--no-replace-objects",
        "-c",
        "core.hooksPath=NUL",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "credential.helper=",
        "-c",
        "http.followRedirects=false",
        "-c",
        "protocol.allow=never",
        "-c",
        "protocol.file.allow=always",
        "-c",
        "protocol.https.allow=always",
        *args,
    )


def clean(root):
    require(
        Path(git(root, "rev-parse", "--show-toplevel")) == root and origin(root),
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
    row = ci.one([r for r in MATRIX["sources"] if r["version"] == version])
    require(
        row["sha"] == ci.sha(sha)
        and row["tag"] == "v" + version
        and row["schema"] == {"0.1.0": 2, "0.1.1": 3, "0.1.2": 4}.get(version)
        and row["migration"] == "preserve-schema-1"
        and row["restore"] == "restore"
        and row["protocol"] == "tools.json"
        and re.fullmatch("[a-f0-9]{64}", row["lock"]),
        "unsupported source",
    )
    stem = "zhenzhen_seedancevideo_mcp-" + version
    names = {stem + ".tar.gz", stem + "-py3-none-any.whl", release.SUMS, release.PROOF}
    if row["schema"] in (3, 4):
        names.add(f"seedance-maintenance-{version}-win_amd64.zip")
    require(
        set(row["files"]) == names
        and all(
            f["size"] > 0 and re.fullmatch("[a-f0-9]{64}", f["sha256"])
            for f in row["files"].values()
        ),
        "historical assets",
    )
    return row


def origin(root):
    return (
        git(root, "config", "--local", "--get-all", "remote.origin.url").removesuffix(".git")
        == ORIGIN[:-4]
        and git(root, "remote", "get-url", "origin").removesuffix(".git") == ORIGIN[:-4]
    )


def tag_snapshot(root, source_tag, target_tag):
    """Include raw tag identities so deletion and annotated-tag changes are visible."""
    return git(
        root,
        "tag",
        "--list",
        "--sort=refname",
        "--format=%(refname) %(objectname)",
        source_tag,
        target_tag,
    )


def local_tag_matches(root, row):
    tag = row["tag"]
    return (
        not git(root, "tag", "--list", tag)
        or git(root, "rev-parse", "refs/tags/" + tag + "^{commit}") == row["sha"]
    )


def check_source(root, row):
    tag = row["tag"]
    if git(root, "tag", "--list", tag):
        require(
            git(root, "rev-parse", "refs/tags/" + tag + "^{commit}") == row["sha"], "source tag"
        )
    lock = git(root, "show", row["sha"] + ":uv.lock").replace("\r\n", "\n")
    require(hashlib.sha256((lock + "\n").encode()).hexdigest() == row["lock"], "source lock")
    remote_tags([(tag, row["sha"])])


def remote_tags(rows):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        git(root, "init", "--bare", "--template=")
        refs = ["refs/tags/" + tag for tag, _ in rows]
        output = git(root, "ls-remote", "--tags", ORIGIN, *refs, *(r + "^{}" for r in refs))
        values = {ref: ci.sha(oid) for oid, ref in (line.split() for line in output.splitlines())}
        for ref, (_, sha) in zip(refs, rows, strict=True):
            require(
                ref in values and values.get(ref + "^{}", values[ref]) == sha, "remote tag drift"
            )


def verify_release(tag, sha, digest, proof_pin=None, size=None):
    require(tag == "v" + MATRIX["target"] and proof_pin and size, "missing release pins")
    try:
        proof = bootstrap.audit(tag, sha, proof_pin, dict(size=size, sha256=digest))
    except bootstrap.EvidenceError as error:
        if error.args == ("NETWORK_FAILURE retry-later",):
            raise bootstrap.EvidenceError("RELEASE_DOWNLOAD_FAILED check-session-proxy") from None
        raise
    require(
        proof["matrix_sha256"]
        == hashlib.sha256(Path(__file__).with_name("matrix.json").read_bytes()).hexdigest(),
        "matrix drift",
    )
    return proof


def destination(root, tag, sha, digest, proof_pin=None, size=None):
    ci.sha(sha)
    require(re.fullmatch(r"v\d+\.\d+\.\d+(?:\.dev\d+)?", tag), "tag")
    ref = "refs/tags/" + tag
    if ref in git(root, "tag", "--list", tag, "--format=%(refname)").splitlines():
        require(git(root, "rev-parse", ref + "^{commit}") == sha, "conflicting tag")
    qualification = verify_release(tag, sha, digest, proof_pin, size)
    with tempfile.TemporaryDirectory() as temp:
        isolated = Path(temp)
        git(isolated, "init", "--bare", "--template=")
        git(
            isolated,
            "fetch",
            "--no-tags",
            "--no-recurse-submodules",
            ORIGIN,
            ref + ":refs/tags/verified",
        )
        require(git(isolated, "rev-parse", "refs/tags/verified^{commit}") == sha, "tag drift")
        git(
            root,
            "fetch",
            "--no-tags",
            "--no-recurse-submodules",
            str(isolated),
            "refs/tags/verified",
        )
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
