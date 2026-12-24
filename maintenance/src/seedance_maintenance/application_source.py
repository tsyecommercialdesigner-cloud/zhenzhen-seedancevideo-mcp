"""Read-only, non-network source checks for explicitly selected package routes."""

import hashlib
import os
import subprocess
import tomllib
from pathlib import Path

from .application import verify_files
from .application_routes import HISTORY, package_assets, route
from .bootstrap import check, strict


def local(root: Path, *args: str):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("GIT_", "GH_", "GITHUB_", "ZHENZHEN_", "GCM_"))
    }
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_NO_LAZY_FETCH="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_OPTIONAL_LOCKS="0",
        GIT_ALLOW_PROTOCOL="",
    )
    return (
        subprocess.check_output(
            [
                "git",
                "--no-replace-objects",
                "-c",
                "core.hooksPath=NUL",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.autocrlf=true",
                "-c",
                "credential.helper=",
                "-c",
                "core.quotePath=false",
                "-c",
                "protocol.allow=never",
                *args,
            ],
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        .decode("utf8")
        .rstrip("\r\n")
    )


def _source_cache(root: Path, path: Path, tracked: set[str]) -> bool:
    suffix = ".cpython-312.pyc"
    if path.parent.name != "__pycache__" or not path.name.endswith(suffix):
        return False
    source = path.parent.parent / (path.name.removesuffix(suffix) + ".py")
    if source.relative_to(root).as_posix() not in tracked or not path.is_file():
        return False
    while path != root:
        if path.is_symlink() or path.is_junction():
            return False
        path = path.parent
    return True


def git_identity(root: Path, protected: tuple[Path, ...]):
    from .bootstrap import REPO

    control = root / ".git"
    check(
        control.is_dir()
        and not control.is_junction()
        and not control.is_symlink()
        and not any(
            (control / p).exists()
            for p in (
                "commondir",
                "objects/info/alternates",
                "MERGE_HEAD",
                "CHERRY_PICK_HEAD",
                "rebase-merge",
                "rebase-apply",
                "REVERT_HEAD",
            )
        ),
        "GIT_LAYOUT",
    )
    # No local clean/smudge filters, redirects, configured helpers or external work trees.
    settings = local(root, "config", "--local", "--no-includes", "--list", "--name-only").lower()
    check(
        not any(
            key.startswith(
                (
                    "filter.",
                    "include.",
                    "includeif.",
                    "url.",
                    "core.worktree",
                    "core.fsmonitor",
                    "extensions.worktreeconfig",
                )
            )
            for key in settings.splitlines()
        ),
        "GIT_CONFIG",
    )
    check(
        Path(local(root, "rev-parse", "--show-toplevel")) == root
        and local(root, "config", "--local", "--get-all", "remote.origin.url").removesuffix(".git")
        == "https://github.com/" + REPO,
        "GIT_ORIGIN",
    )
    sha = local(root, "rev-parse", "HEAD")
    ver = tomllib.loads(local(root, "show", sha + ":pyproject.toml"))["project"]["version"]
    check(
        ver in HISTORY
        and HISTORY[ver][2] == sha
        and local(root, "rev-parse", "refs/tags/v" + ver + "^{commit}") == sha,
        "GIT_REVISION",
    )
    entries = local(root, "ls-files", "-v").splitlines()
    check(
        not local(root, "status", "--porcelain", "--untracked-files=no")
        and not local(root, "ls-files", "--", ".env", ".venv")
        and all(line.startswith("H ") for line in entries),
        "GIT_MODIFIED",
    )
    tracked = {line[2:] for line in entries}
    for item in local(root, "ls-files", "--others", "-z").split("\0"):
        if not item:
            continue
        path = root / item
        check(
            path.is_relative_to(root / ".venv")
            or path == root / ".env"
            or (ver == "0.1.3" and _source_cache(root, path, tracked))
            or any(path.is_relative_to(p) for p in protected),
            "UNKNOWN_FILE",
        )
    normalized = (local(root, "show", sha + ":uv.lock").replace("\r\n", "\n") + "\n").encode()
    check((root / "uv.lock").read_bytes().replace(b"\r\n", b"\n") == normalized, "GIT_LOCK")
    schema, assets, _ = HISTORY[ver]
    return dict(
        kind="git",
        version=ver,
        sha=sha,
        schema=schema,
        assets=assets,
        digest=hashlib.sha256(normalized).hexdigest(),
    )


def identify(root: Path, meta: dict, protected: tuple[Path, ...] = ()):
    check(root.is_absolute() and root.is_dir() and root.resolve() == root, "ROOT")
    git = (root / ".git").exists()
    package = (root / "app").exists()
    check(git != package, "UNKNOWN_OR_MIXED")
    old = {}
    if git:
        source = git_identity(root, protected)
    else:
        receipt = root / "application.json"
        check(receipt.is_file() and not receipt.is_symlink(), "MISSING_RECEIPT")
        raw = receipt.read_bytes()
        old = strict(raw)
        if meta.get("format") == "application-v2":
            check(old.get("format") == "application-v2", "UNSUPPORTED_PACKAGE_LAYOUT")
        source = dict(
            kind="package",
            version=old["version"],
            sha=old["commit"],
            schema=5,
            assets=package_assets(old["version"]),
            digest=hashlib.sha256(raw).hexdigest(),
        )
    # Do not trust the receipt's file list before matching its hash to the target.
    selected = route(meta, source)
    if not git:
        verify_files(root / "app", old["files"]["runtime"] | old["files"]["service"])
    return selected
