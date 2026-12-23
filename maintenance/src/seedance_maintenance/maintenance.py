"""Stop on the first failed maintenance gate. Never log command output or private paths."""

import os
import shutil
import stat
import sys
import time
from contextlib import ExitStack
from enum import Enum, auto
from importlib.metadata import version as installed
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts import ci_platform as ci
    from scripts.ci_platform import require
    from zhenzhen_seedance_video.windows_security import protect_directory, reject_reparse_path
else:
    from . import ci_platform as ci
    from .ci_platform import require
    from .windows_security import protect_directory, reject_reparse_path

from . import maintenance_release as source
from . import maintenance_state as state
from . import recovery
from .maintenance_release import git, run
from .toolchain import MATRIX, inspect_tool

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


def preflight(stack, root, bundle, pin):
    require(
        sys.platform == "win32"
        and sys.version_info[:3] == (3, 12, 14)
        and installed("mcp") == "2.3.0"
        and installed("zhenzhen-seedance-maintenance") == MATRIX["target"]
        and not state.overlap(root, TOOLS)
        and not state.overlap(root, bundle)
        and not state.overlap(root, state.home())
        and (root / ".git").is_dir(),
        "installation",
    )
    for private in (".git", ".venv", ".venv/Scripts/python.exe", ".env", "src"):
        reject_reparse_path(root / private)
    recovery.verify_bundle(bundle, pin)
    state.require(
        shutil.disk_usage(root).free > 512 * 1024**2 and os.access(root, os.W_OK), "space"
    )
    require(run(root, "git", "--version").startswith("git version "), "git")
    protect_directory(state.home())
    state.exclusive(stack, state.home() / f"{(root / '.git').stat().st_ino}.lock", create=True)
    state.exclusive(stack, root / ".git" / "seedance-maintenance.lock", create=True)


def install(root, sha, branch, uv, cache):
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
    recovery.install_env(root, uv, cache, True)


VERIFY_FILES = r"""
import base64, csv, hashlib, importlib.metadata as md, io, stat, sys
from pathlib import Path
def damaged():
    print("FILES_DAMAGED")
    sys.exit(0)

prefix=Path(sys.prefix).resolve()
for distribution in md.distributions():
    # Distribution.files may filter out missing files. Read the installed RECORD itself.
    record=distribution.read_text("RECORD")
    if not record:
        sys.exit(1)
    for name,checksum,size in csv.reader(io.StringIO(record)):
        path=Path(distribution.locate_file(name)).resolve()
        if not path.is_relative_to(prefix):
            sys.exit(2)
        try:
            info=path.stat()
        except FileNotFoundError:
            damaged()
        if not stat.S_ISREG(info.st_mode):
            sys.exit(2)
        if size and int(size)!=info.st_size:
            damaged()
        if checksum:
            algorithm,expected=checksum.split("=",1)
            with path.open("rb") as stream:
                value=hashlib.file_digest(stream,algorithm).digest()
            if base64.urlsafe_b64encode(value).decode().rstrip("=")!=expected:
                damaged()
print("FILES_OK")
"""


class EnvironmentDamage(Exception):
    """Only positive file evidence authorizes replacement of an existing environment."""


class EnvironmentState(Enum):
    INTACT = auto()
    DAMAGED = auto()
    UNVERIFIED = auto()


def dependencies(root, sha, uv):
    require(source.clean(root) == sha, "lock drift")
    scripts = root / ".venv/Scripts"
    python = scripts / "python.exe"
    for path in (python, scripts / "zhenzhen-seedance-video.exe"):
        try:
            info = path.stat()
        except FileNotFoundError as exc:
            raise EnvironmentDamage from exc
        require(stat.S_ISREG(info.st_mode), "unexpected entry type")
    run(root, uv, "sync", "--no-config", "--offline", "--locked", "--no-dev", "--check")
    run(root, uv, "pip", "check", "--python", python)
    result = run(root, python, "-I", "-B", "-c", VERIFY_FILES)
    if result == "FILES_DAMAGED":
        raise EnvironmentDamage
    require(result == "FILES_OK", "installed files")


def independent(script, root, *args):
    return run(
        TOOLS,
        sys.executable,
        "-I",
        "-B",
        "-m",
        "seedance_maintenance." + script.removesuffix(".py"),
        root,
        *args,
        timeout=100,
    )


def original_environment(root, sha, uv, expected, inventory=None) -> EnvironmentState:
    try:
        if inventory:
            require(source.clean(root) == sha, "revision drift")
            try:
                actual = recovery.distribution_inventory(root)
            except FileNotFoundError:
                return EnvironmentState.DAMAGED
            if set(inventory).difference(actual):
                return EnvironmentState.DAMAGED
        dependencies(root, sha, uv)
    except EnvironmentDamage:
        return EnvironmentState.DAMAGED
    except Exception:
        return EnvironmentState.UNVERIFIED
    try:
        if independent("verify_upgrade.py", root, expected, sha) == "VERSION_OK":
            return EnvironmentState.INTACT
    except Exception:
        return EnvironmentState.UNVERIFIED
    return EnvironmentState.UNVERIFIED


def branch_ref(root):
    name = git(root, "branch", "--show-current")
    return "refs/heads/" + name if name else ""


class OperationBlocked(Exception):
    """Only static diagnostic codes from explicit gates may be shown."""


def check(condition, code):
    if not condition:
        raise OperationBlocked(code)


class Maintenance:
    def __init__(self, mode, project, pin, bundle, reports, state_dir, output, *target):
        self.rollback = mode == "rollback"
        self.operation = mode.upper()
        self.root = Path(project)
        self.pin = pin
        self.bundle = bundle
        self.reports = reports
        self.state = Path(state_dir)
        self.output = Path(output)
        self.target = target
        self.original = "unknown"
        self.backup = "none"
        self.unchanged = False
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
        preflight(self.stack, root, self.bundle, self.pin)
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
        phase = None
        resume_checks = False
        tags = ""
        if not self.rollback:
            require(
                independent("verify_upgrade.py", root, current, self.original) == "VERSION_OK",
                "original identity",
            )
            dependencies(root, self.original, self.reports[2]["path"])
        record: dict
        if self.rollback:
            record = state.load(self.target[0])
            check(recovery.current_manifest(record), "USE_ORIGINAL_MAINTENANCE_TOOL")
            phase = recovery.phase(self.target[0].parent)
            check(
                phase in ("switching", "installed", "verified", "restoring", "restored"),
                "INVALID_PHASE",
            )
            check(
                record["history"] == source.historical(record["version"], record["before"])
                and record["schema"] == state.SCHEMA_VERSION
                and record["qualification"]["sha"] == record["after"]
                and record["tag"] == "v" + MATRIX["target"]
                and record["id"] == self.target[0].parent.name
                and record["root"] == str(root)
                and record["instance"] == (root / ".git").stat().st_ino
                and record["pin"] == self.pin
                and record["state"] == str(self.state)
                and record["output"] == str(self.output)
                and self.original in (record["before"], record["after"]),
                "INSTANCE_OR_REVISION_MISMATCH",
            )
            recovery.batch(record)
            expected, sha, branch = record["version"], record["before"], record["branch"]
            require(source.version(root, sha) == expected, "wrong previous version")
        else:
            tag, sha, proof_pin = self.target
            expected, branch = tag[1:], ""
            check(self.original != sha and current != expected, "ALREADY_INSTALLED")
            check(
                any(
                    r["version"] == current and r["sha"] == self.original for r in MATRIX["sources"]
                ),
                "UNSUPPORTED_SOURCE",
            )
            history = source.historical(current, self.original)
            original_branch = branch_ref(root)
            tags = source.tag_snapshot(root, history["tag"], tag)
            source.check_source(root, history)
            qualification = source.destination(
                root, tag, sha, self.pin, proof_pin, self.bundle.stat().st_size
            )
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
                branch=original_branch,
                tag=tag,
                qualification=qualification,
                history=history,
                schema=state.SCHEMA_VERSION,
            )
        for revision in (self.original, sha):
            source.check_schema(root, revision, state.SCHEMA_VERSION)
        source.check_collision(root, sha)
        self.advance()
        paths = state.layout(root, self.state, state.absolute(self.output), TOOLS)
        require(
            all(not state.overlap(p, self.bundle) for p in paths), "bundle overlaps business data"
        )
        items = state.entries(paths)
        state.hold_files(self.stack, paths, items)
        require(
            paths == state.layout(root, self.state, self.output, TOOLS)
            and items == state.entries(paths),
            "state changed while acquiring locks",
        )
        state.require(
            shutil.disk_usage(state.home()).free
            > 2 * sum(i.get("size", 0) for i in items.values()) + 64 * 1024**2,
            "backup space",
        )
        self.advance()
        if self.rollback:
            self.backup = record["id"]
            check(
                record["paths"] == list(map(str, paths)) and record["items"] == items,
                "BUSINESS_STATE_CHANGED",
            )
            if phase == "restored":
                check(self.original == sha and branch_ref(root) == branch, "RESTORED_HEAD_CHANGED")
                dependencies(root, sha, self.reports[2]["path"])
                check(
                    independent("verify_upgrade.py", root, expected, sha) == "VERSION_OK"
                    and state.entries(paths) == items,
                    "RESTORED_STATE_CHANGED",
                )
                self.unchanged = True
                raise OperationBlocked("ALREADY_RESTORED")
            on_original = self.original == sha and branch_ref(root) == branch
            if phase == "restoring" and self.original == sha:
                check(on_original, "RESTORED_HEAD_CHANGED")
            if on_original:
                status = original_environment(
                    root, sha, self.reports[2]["path"], expected, record.get("restore_inventory")
                )
                check(status != EnvironmentState.UNVERIFIED, "ENVIRONMENT_UNVERIFIED")
                if status == EnvironmentState.INTACT and phase == "restoring":
                    resume_checks = True
                elif status == EnvironmentState.INTACT:
                    self.unchanged = True
                    raise OperationBlocked("ORIGINAL_INTACT")
        else:
            record["items"] = items
            record["format"] = 2
            recovery.prepare(root, record, self.reports, self.bundle, self.pin)
            self.backup = state.save(paths, record)
            manifest_path = state.home() / self.backup / "manifest.json"
            print(
                f"backup={self.backup} recovery=rollback manifest={manifest_path}",
                flush=True,
            )
        self.advance()
        require(
            source.clean(root) == self.original
            and state.entries(paths) == items
            and state.load(state.home() / self.backup / "manifest.json") == record,
            "drift",
        )
        folder = state.home() / self.backup
        uv, cache = recovery.retained(record, "restore" if self.rollback else "target")
        saved = None
        try:
            if not self.rollback:
                check(
                    source.verify_release(
                        record["tag"], sha, self.pin, self.target[2], self.bundle.stat().st_size
                    )
                    == record["qualification"],
                    "RELEASE_CHANGED",
                )
            for report in self.reports:
                require(inspect_tool(report["role"], report["path"]) == report, "tool drift")
            require(
                state.entries(paths) == items and source.clean(root) == self.original, "late drift"
            )
            if not self.rollback:
                check(
                    source.tag_snapshot(root, record["history"]["tag"], record["tag"]) == tags,
                    "LOCAL_TAG_CHANGED",
                )
                git(root, "merge-base", "--is-ancestor", self.original, sha)
                check(branch_ref(root) == record["branch"], "SOURCE_BRANCH_CHANGED")
                source.remote_tags(
                    [(record["history"]["tag"], self.original), (record["tag"], sha)]
                )
                recovery.batch(record, publish=True)
            # A failed probe or final journal write leaves an intact installation in
            # restoring. Re-run gates 7–10 without switching or replacing it again.
            if not resume_checks:
                recovery.journal(folder, "restoring" if self.rollback else "switching")
                saved = recovery.isolate_environment(root) if self.rollback else None
                install(root, sha, branch, uv, cache)
        finally:
            shutil.rmtree(cache)
        if not self.rollback:
            recovery.journal(folder, "installed")
        self.advance()
        dependencies(root, sha, uv)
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
        if saved is not None:
            reject_reparse_path(saved)
            shutil.rmtree(saved)
        print("history=", state.history(self.state, publish=True, rollback=self.rollback))
        recovery.journal(folder, "restored" if self.rollback else "verified")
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
            reason = (
                exc.args[0]
                if type(exc) in (OperationBlocked, source.bootstrap.EvidenceError)
                else state.reason(exc)
            )
            step = self.step
            action = ACTIONS[step - 1]
            if self.rollback:
                action += "-keep-both-for-manual-recovery"
            elif step >= 6 and self.backup != "none":
                action += "-keep-stopped-use-rollback-if-changed"
            if self.unchanged:
                action = "original-intact-no-write-verify-before-restart"
            print(
                f"{self.operation}_FAILED restart=no step={step} reason={reason} "
                f"original={self.original} current={head} backup={self.backup} action={action} "
                f"elapsed={time.monotonic() - self.timing:.3f}s skipped={list(range(step + 1, 11))}"
            )
            return 1
        self.advance()
        print("Host=unverified provider=unverified")
        print(f"{self.operation}_OK {result}")
        return 0


def execute_cli(args, reports):
    target = (
        [args.manifest]
        if args.mode == "rollback"
        else [
            args.tag,
            args.expected_commit,
            dict(
                size=args.proof_size,
                sha256=args.proof_sha256,
                notice=str(args.notice.resolve()),
                trusted_sha256=args.trusted_sha256,
            ),
        ]
    )
    return Maintenance(
        args.mode,
        args.project_dir,
        args.bundle_sha256,
        args.bundle,
        reports,
        args.state_dir,
        args.output_dir,
        *target,
    ).main()
