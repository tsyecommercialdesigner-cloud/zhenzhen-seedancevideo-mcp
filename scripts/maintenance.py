"""Stop on the first failed maintenance gate. Never log command output or private paths."""

import os
import shutil
import sys
import time
from contextlib import ExitStack
from importlib.metadata import version as installed
from pathlib import Path

import ci_platform as ci
import maintenance_release as source
import maintenance_state as state
from ci_platform import require
from maintenance_release import git, run

from zhenzhen_seedance_video.windows_security import protect_directory, reject_reparse_path

TOOLS = Path(__file__).resolve().parents[1]
ACTIONS = (
    "check-maintenance-pin-permissions-space-and-lock",
    "stop-hosts-backend-and-file-writers",
    "check-origin-clean-tree-tag-release-or-manifest",
    "check-paths-tasks-database-and-space",
    "check-private-backup-and-preserve-data",
    "inspect-HEAD-before-recovery",
    "inspect-lock-and-runtime",
    "inspect-installed-entry",
    "inspect-isolated-discovery",
    "compare-private-state",
)


def preflight(stack, root, pin):
    require(
        sys.platform == "win32"
        and sys.version_info[:3] == (3, 12, 14)
        and Path(sys.prefix) == TOOLS / ".venv"
        and installed("mcp") == "2.3.0",
        "tools",
    )
    require(
        source.clean(TOOLS) == ci.sha(pin)
        and not state.overlap(root, TOOLS)
        and not state.overlap(root, state.home())
        and (root / ".git").is_dir(),
        "installation",
    )
    for private in (".git", ".venv", ".venv/Scripts/python.exe", ".env", "src"):
        reject_reparse_path(root / private)
    require(
        run(root, "uv", "--version").startswith("uv 0.12.9 ")
        and shutil.disk_usage(root).free > 512 * 1024**2
        and os.access(root, os.W_OK),
        "prerequisites",
    )
    require(run(root, "git", "--version").startswith("git version "), "git")
    run(TOOLS, "uv", "sync", "--locked", "--no-dev", "--check")
    run(TOOLS, "uv", "pip", "check", "--python", sys.executable)
    require(run(TOOLS, sys.executable, "-I", "-B", "-c", VERIFY_FILES) == "FILES_OK", "tool files")
    require(
        not git(TOOLS, "ls-files", "--others", "--exclude-standard", "--", "src", "scripts"),
        "unexpected tool paths",
    )
    protect_directory(state.home())
    state.exclusive(stack, root / ".git" / "seedance-maintenance.lock", create=True)


def install(root, sha, branch):
    source.check_collision(root, sha)
    if branch:
        require(
            branch.startswith("refs/heads/") and git(root, "rev-parse", branch) == sha,
            "changed original branch",
        )
        git(root, "switch", "--no-overwrite-ignore", "--", branch.removeprefix("refs/heads/"))
    else:
        git(root, "switch", "--detach", "--no-overwrite-ignore", sha)
    require(source.clean(root) == sha, "switch")
    run(root, "uv", "sync", "--locked", "--no-dev", timeout=600)


VERIFY_FILES = r"""
import base64, csv, hashlib, importlib.metadata as md, io, sys
from pathlib import Path
prefix=Path(sys.prefix).resolve()
for distribution in md.distributions():
    # Distribution.files may filter out missing files. Read the installed RECORD itself.
    record=distribution.read_text("RECORD")
    if not record:
        sys.exit(1)
    for name,checksum,size in csv.reader(io.StringIO(record)):
        path=Path(distribution.locate_file(name)).resolve()
        if not path.is_relative_to(prefix) or not path.is_file():
            sys.exit(2)
        if size and int(size)!=path.stat().st_size:
            sys.exit(3)
        if checksum:
            algorithm,expected=checksum.split("=",1)
            with path.open("rb") as stream:
                value=hashlib.file_digest(stream,algorithm).digest()
            if base64.urlsafe_b64encode(value).decode().rstrip("=")!=expected:
                sys.exit(4)
print("FILES_OK")
"""


def dependencies(root, sha):
    require(source.clean(root) == sha, "lock drift")
    run(root, "uv", "sync", "--locked", "--no-dev", "--check")
    python = root / ".venv/Scripts/python.exe"
    run(root, "uv", "pip", "check", "--python", python)
    require(run(root, python, "-I", "-B", "-c", VERIFY_FILES) == "FILES_OK", "installed files")


def independent(script, root, *args):
    return run(
        TOOLS,
        sys.executable,
        "-E",
        "-s",
        "-B",
        TOOLS / "scripts" / script,
        root,
        *args,
        timeout=100,
    )


def branch_ref(root):
    name = git(root, "branch", "--show-current")
    return "refs/heads/" + name if name else ""


class Maintenance:
    def __init__(self, mode, project, pin, state_dir, output, *target):
        self.rollback = mode == "rollback"
        self.operation = mode.upper()
        self.root = Path(project)
        self.pin = pin
        self.state = Path(state_dir)
        self.output = Path(output)
        self.target = target
        self.original = "unknown"
        self.backup = "none"
        self.step = 0
        self.timing = time.monotonic()
        self.stack = ExitStack()

    def advance(self):
        now = time.monotonic()
        if self.step:
            print(f"step={self.step} ok elapsed={now - self.timing:.3f}s")
        self.step += 1
        self.timing = now

    def execute(self):
        root = self.root
        self.advance()
        state.absolute(root)
        preflight(self.stack, root, self.pin)
        self.original = ci.sha(git(root, "rev-parse", "HEAD"))
        self.advance()
        state.absolute(self.state)
        require(
            not state.overlap(root, self.state.parent)
            and not state.overlap(TOOLS, self.state.parent),
            "state overlaps installation",
        )
        state.stopped(self.stack, root, self.state)
        self.advance()
        require(source.clean(root) == self.original, "dirty")
        current = source.version(root, self.original)
        if not self.rollback:
            require(
                independent("verify_upgrade.py", root, current, self.original) == "VERSION_OK",
                "original identity",
            )
            dependencies(root, self.original)
        record: dict
        if self.rollback:
            record = state.load(self.target[0])
            require(
                record["root"] == str(root)
                and record["instance"] == (root / ".git").stat().st_ino
                and record["pin"] == self.pin
                and record["state"] == str(self.state)
                and record["output"] == str(self.output)
                and self.original in (record["before"], record["after"]),
                "wrong instance",
            )
            expected, sha, branch = record["version"], record["before"], record["branch"]
            require(source.version(root, sha) == expected, "wrong previous version")
        else:
            tag, sha = self.target
            expected, branch = tag[1:], ""
            require(self.original != sha and current != expected, "already installed")
            source.destination(root, tag, sha)
            git(root, "merge-base", "--is-ancestor", self.original, sha)

            record = dict(
                root=str(root),
                instance=(root / ".git").stat().st_ino,
                pin=self.pin,
                state=str(self.state),
                output=str(self.output),
                before=self.original,
                after=sha,
                version=current,
                branch=branch_ref(root),
                tag=tag,
            )
        for revision in (self.original, sha):
            source.check_schema(root, revision, state.SCHEMA_VERSION)
        source.check_collision(root, sha)
        self.advance()
        paths = state.layout(root, self.state, state.absolute(self.output), TOOLS)
        items = state.entries(paths)
        state.hold_files(self.stack, paths, items)
        require(
            paths == state.layout(root, self.state, self.output, TOOLS)
            and items == state.entries(paths),
            "state changed while acquiring locks",
        )
        require(
            shutil.disk_usage(state.home()).free
            > 2 * sum(i.get("size", 0) for i in items.values()) + 64 * 1024**2,
            "backup space",
        )
        self.advance()
        if self.rollback:
            require(
                record["paths"] == list(map(str, paths)) and record["items"] == items,
                "state diverged",
            )
            self.backup = record["id"]
        else:
            record["items"] = items
            self.backup = state.save(paths, record)
            print(f"backup={self.backup} recovery=rollback.ps1 manifest=manifest.json", flush=True)
        self.advance()
        require(
            source.clean(root) == self.original
            and state.entries(paths) == items
            and state.load(state.home() / self.backup / "manifest.json") == record,
            "drift",
        )
        install(root, sha, branch)
        self.advance()
        dependencies(root, sha)
        self.advance()
        require(independent("verify_upgrade.py", root, expected, sha) == "VERSION_OK", "identity")
        self.advance()
        require(independent("smoke.py", root, expected) == "DISCOVERY_OK", "discovery")
        self.advance()
        require(
            source.clean(root) == sha
            and branch_ref(root) == branch
            and state.entries(paths) == items,
            "final drift",
        )
        return f"{sha} {self.backup}" if self.rollback else f"v{expected} {sha} {self.backup}"

    def main(self):
        try:
            with self.stack:
                result = self.execute()
        except Exception as exc:
            head = "unknown"
            try:
                if self.original != "unknown":
                    head = ci.sha(git(self.root, "rev-parse", "HEAD"))
            except Exception:
                pass
            step = self.step
            action = ACTIONS[step - 1]
            if self.rollback:
                action += "-keep-both-for-manual-recovery"
            elif step >= 6 and self.backup != "none":
                action += "-keep-stopped-use-rollback.ps1-if-changed"
            print(
                f"{self.operation}_FAILED step={step} reason={type(exc).__name__} "
                f"original={self.original} current={head} backup={self.backup} action={action} "
                f"elapsed={time.monotonic() - self.timing:.3f}s skipped={list(range(step + 1, 11))}"
            )
            return 1
        self.advance()
        print("Host=unverified provider=unverified")
        print(f"{self.operation}_OK {result}")
        return 0


if __name__ == "__main__":
    sys.exit(Maintenance(*sys.argv[1:]).main())
