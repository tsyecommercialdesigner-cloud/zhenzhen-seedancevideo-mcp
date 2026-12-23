"""Stopped-instance package migration. No provider commands or online fallbacks."""

import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch
from zipfile import ZipFile

import win32security

from . import application as app
from . import maintenance_state as state
from . import offline_source, recovery
from . import package_install as installer
from .application_source import identify
from .bootstrap import EvidenceError, check, strict

if TYPE_CHECKING:
    from zhenzhen_seedance_video.ownership import ProcessIdentity, confirm_exited
else:
    from .ownership import ProcessIdentity, confirm_exited


def shared_root():
    return state.absolute(os.environ["LOCALAPPDATA"]) / "ZhenzhenSeedanceVideo"


def writers(root):
    # Query paths only; never copy command lines or process environments to reports.
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    output = subprocess.check_output(
        [
            shell,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
            "Get-CimInstance Win32_Process | Where-Object { $_.Name -match "
            "'^(pythonw?|zhenzhen-seedance-video|codex|claude|deepseek.*|dsh)\\.exe$' } | "
            "ForEach-Object { if (!$_.ExecutablePath) {throw 'unknown'}; $_.ExecutablePath }",
        ],
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    return sorted(
        {
            p.name
            for line in output.decode("utf8").splitlines()
            if (p := Path(line)).is_relative_to(root)
            or p.stem.lower() in {"codex", "claude", "dsh"}
            or p.stem.lower().startswith("deepseek")
        }
    )


def paths_for(root: Path):
    shared = shared_root()
    with patch.object(state.config, "installation_root", return_value=root):
        cfg = state.config.load_configuration()
    db = shared / "state/tasks.sqlite3"
    state.absolute(db)
    check(db.exists() == (shared / "state/database.initialized").exists(), "DATABASE_MARKER")
    outputs = {state.absolute(cfg.output_dir)}
    if db.exists():
        state.absolute(db.parent / "database.initialized")
        check(
            (db.parent / "database.initialized").read_bytes() == b"initial-schema-1\n",
            "DATABASE_MARKER",
        )
        with tempfile.TemporaryDirectory() as scratch:
            for source in (db, Path(str(db) + "-wal")):
                if state.absolute(source).exists():
                    shutil.copyfile(source, Path(scratch) / source.name)
            outputs.update(state.database(Path(scratch) / db.name, check_artifacts=True))
    else:
        check(not db.parent.exists() or not any(db.parent.iterdir()), "UNKNOWN_STATE")
    paths = [
        root / ".env",
        db.parent,
        shared / "credentials",
        shared / "materials",
        shared / "diagnostics",
        *sorted(outputs),
    ]
    if cfg.ca_file and not any(cfg.ca_file.is_relative_to(p) for p in paths):
        paths.append(cfg.ca_file)
    # Resolve redundant nested output roots once. Never fold program or state paths into output.
    paths = paths[:5] + [
        p for p in paths[5:] if not any(p != other and p.is_relative_to(other) for other in outputs)
    ]
    for i, path in enumerate(paths):
        state.absolute(path)
        if path.exists():
            check(
                path.is_file() if path in (root / ".env", cfg.ca_file) else path.is_dir(),
                "DATA_TYPE",
            )
        check(
            not path.is_relative_to(shared / "runtime")
            and not root.is_relative_to(path)
            and not any(state.overlap(path, p) for p in paths[:i])
            and not any(state.overlap(path, p) for p in [state.home(), Path(sys.prefix)])
            and not any(
                path.is_relative_to(root / p)
                for p in ("app", "application.json", ".git", ".venv", "src", "scripts")
            ),
            "UNSAFE_DATA_PATH",
        )
    return paths


def preserve(root, stage, paths):
    for path in paths:
        if path.exists() and path.is_relative_to(root):
            target = stage / path.relative_to(root)
            check(not target.exists(), "DATA_COLLISION")
            target.parent.mkdir(exist_ok=True, parents=True)
            if path.is_dir():
                shutil.copytree(path, target, symlinks=True)
            else:
                shutil.copy2(path, target)
            for source in [path, *path.rglob("*")]:
                state.absolute(source)
                attrs = win32security.GetFileSecurity(
                    str(source), win32security.DACL_SECURITY_INFORMATION
                )
                destination = stage / source.relative_to(root)
                flags = win32security.DACL_SECURITY_INFORMATION
                current = win32security.GetFileSecurity(str(destination), flags)
                sddl = win32security.ConvertSecurityDescriptorToStringSecurityDescriptor
                if sddl(current, 1, flags) == sddl(attrs, 1, flags):
                    continue
                win32security.SetFileSecurity(
                    str(stage / source.relative_to(root)),
                    win32security.DACL_SECURITY_INFORMATION
                    | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
                    attrs,
                )


def stop(stack, root):
    shared = shared_root()
    check(
        not state.overlap(root, shared)
        and not state.overlap(root, state.home())
        and not state.overlap(root, Path(sys.prefix)),
        "ROOT_CONFLICT",
    )
    state.protect_directory(state.home())
    key = hashlib.sha256(str(root).casefold().encode()).hexdigest()
    state.exclusive(stack, state.home() / (key + ".lock"), create=True)
    if (root / ".git").is_dir():
        state.exclusive(stack, state.home() / f"{(root / '.git').stat().st_ino}.lock", create=True)
    for name in ("startup.lock", "owner.lock"):
        stack.enter_context(state.StableLock(shared / "runtime", name))
    discovery = state.absolute(shared / "runtime/discovery.json")
    if discovery.exists():
        check(discovery.stat().st_size <= 4096, "DISCOVERY")
        previous = strict(discovery.read_bytes())
        check(
            type(previous["pid"]) is int
            and previous["pid"] > 0
            and isinstance(previous["created_at"], str)
            and previous["created_at"],
            "DISCOVERY",
        )
        confirm_exited(ProcessIdentity(previous["pid"], previous["created_at"]))
    check(not writers(root), "WRITERS_ACTIVE")


def probe_source(root, record):
    source = record["route"]["source"]
    check(
        identify(root, record["meta"], tuple(map(Path, record["paths"]))) == record["route"],
        "SOURCE_CHANGED",
    )
    probe_environment(root, source)


def probe_environment(root, source):
    if source["kind"] == "git":
        exe = state.absolute(root / ".venv/Scripts/python.exe")
        for module, args, expected in [
            ("zhenzhen_seedance_video", ["--version"], source["version"]),
            ("zhenzhen_seedance_video.protocol_probe", [], " local=ok"),
        ]:
            result = subprocess.run(
                [exe, "-I", "-B", "-m", module, *args],
                cwd=root.parent,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=150,
                env=dict(os.environ, UV_OFFLINE="1", PIP_NO_INDEX="1"),
            )
            check(
                result.returncode == 0 and result.stdout.strip().endswith(expected), "SOURCE_PROBE"
            )
    else:
        installer.probe(root, strict((root / "application.json").read_bytes()))


def entry(root, kind):
    return str(
        root / (".venv/Scripts/zhenzhen-seedance-video.exe" if kind == "git" else "app/python.exe")
    )


def preflight(root, meta) -> dict:
    paths = paths_for(root)
    row = identify(root, meta, tuple(paths))
    return dict(
        root=str(root),
        route=row,
        paths=list(map(str, paths)),
        before=row["source"]["sha"],
        after=meta["commit"],
        original=entry(root, row["source"]["kind"]),
        target=entry(root, "package"),
        writers=writers(root),
    )


def doctor(root, meta):
    """Inspect local identity without acquiring locks or launching a service."""
    state.absolute(root)
    result: dict = dict(
        root=str(root),
        target=meta["tag"],
        commit=meta["commit"],
        host="unverified",
        provider="unverified",
        history=state.inspect_history(),
        lock="unchecked",
        tool=str(Path(sys.prefix)),
        action="stop",
        blockers=[],
    )
    if result["history"]["status"] in ("unknown", "pending_admission"):
        return dict(result, blockers=[result["history"].get("reason", "PENDING_ADMISSION")])
    pending = state.absolute(shared_root() / "runtime/package.pending")
    if pending.exists():
        return dict(result, action="inspect-original-manifest", blockers=["RESUME_REQUIRED"])
    if not root.exists() or (root.is_dir() and not any(root.iterdir())):
        installer.empty_target(root, shared_root())
        return dict(result, action="install", kind="empty")
    check(root.is_dir(), "INVALID_ROOT")
    git, package = (root / ".git").exists(), (root / "app").exists()
    if git == package:
        return dict(result, blockers=["MIXED_INSTALLATION" if git else "UNKNOWN_INSTALLATION"])
    if package:
        receipt = state.absolute(root / "application.json")
        if receipt.is_file() and strict(receipt.read_bytes()) == meta:
            app.verify_files(root / "app", meta["files"]["runtime"] | meta["files"]["service"])
            return dict(result, kind="package", action="already-current", version=meta["version"])
    elif not shutil.which("git"):
        return dict(result, kind="git", blockers=["GIT_REQUIRED"])
    row = preflight(root, meta)
    src = row["route"]["source"]
    blocked = []
    if row["writers"]:
        blocked.append("WRITERS_ACTIVE")
    if not Path(row["original"]).is_file() or (
        git and not (root / ".venv/Scripts/python.exe").is_file()
    ):
        blocked.append("ORIGINAL_ENTRY_MISSING")
    return dict(
        result,
        kind=src["kind"],
        version=src["version"],
        before=row["before"],
        paths=row["paths"],
        writers=row["writers"],
        original=row["original"],
        restore=row["route"]["restore"],
        blockers=blocked,
        action="stop" if blocked else "package-upgrade",
    )


def handoff(record, rollback):
    current = "original" if rollback else "target"
    prior = "target" if rollback else "original"

    def command(entry):
        return dict(
            command=entry,
            args=["-I", "-B", "-m", "zhenzhen_seedance_video"]
            if Path(entry).name.lower() == "python.exe"
            else [],
        )

    return dict(
        hosts=["Codex", "Claude", "DSH"],
        previous=command(record[prior]),
        proposed=command(record[current]),
        modified=False,
        action="keep-disabled-until-reviewed",
        undo="restore-previous-after-rollback",
    )


def verify_tool(record):
    """A resumed operation must use the sealed, installation-external tool."""
    if record["format"] == app.V2:
        meta = record["meta"]
        check(
            meta["format"] == app.V2
            and not state.overlap(Path(record["tool"]), Path(record["root"])),
            "TOOL_IDENTITY",
        )
        app.verify_files(Path(record["tool"]), meta["files"]["runtime"] | meta["files"]["tool"])


def retain(root, data, trusted, meta, runtime=None):
    check(not (shared_root() / "runtime/package.pending").exists(), "RESUME_REQUIRED")
    record = preflight(root, meta)
    check(not record["writers"], "WRITERS_ACTIVE")
    paths = list(map(Path, record["paths"]))
    baseline = state.entries(paths)
    with ExitStack() as handles:
        state.hold_files(handles, paths, baseline)
    n = sum(i.get("size", 0) for i in baseline.values())
    check(
        shutil.disk_usage(root).free > n + 250_000_000
        and shutil.disk_usage(state.home()).free > n + 250_000_000,
        "SPACE",
    )
    record.update(
        format=meta.get("format", "application-v1"),
        instance=root.stat().st_ino,
        meta=meta,
        items=baseline,
        tool=str(Path(sys.prefix)),
        bundle=trusted,
    )
    verify_tool(record)
    probe_source(root, record)
    work = Path(tempfile.mkdtemp(prefix=".seedance-", dir=root.parent))
    state.protect_directory(work)
    stage = work / "new"
    stage.mkdir()
    state.protect_directory(stage)
    record["work"] = str(work)
    offline_source.prepare(root, record, probe_environment)
    check(
        app.expand(data, trusted, stage / "app", "service", meta["commit"], runtime) == meta,
        "APPLICATION_ID",
    )
    with ZipFile(io.BytesIO(data)) as z:
        (stage / "application.json").write_bytes(z.read("application.json"))
    preserve(root, stage, paths)
    installer.probe(stage, meta)
    record["next_identity"] = stage.stat().st_ino
    check(
        preflight(root, meta)["route"] == record["route"] and baseline == state.entries(paths),
        "LATE_CHANGE",
    )
    with ExitStack() as handles:
        state.hold_files(handles, paths, baseline)
        ident = state.save(paths, record)
    folder = state.home() / ident
    recovery.journal(folder, "prepared")
    recovery.batch(record, publish=True)
    return folder / "manifest.json"


def data_matches(record, at):
    root = Path(record["root"])
    paths = [
        at / p.relative_to(root) if p.is_relative_to(root) else p
        for p in map(Path, record["paths"])
    ]
    check(state.entries(paths) == record["items"], "NEW_OR_CHANGED_DATA")


def retained_source(record, at):
    root = Path(record["root"])
    paths = tuple(
        at / p.relative_to(root) if p.is_relative_to(root) else p
        for p in map(Path, record["paths"])
    )
    check(identify(at, record["meta"], paths) == record["route"], "SOURCE_CHANGED")


def validate_origin(record, at):
    if record["route"]["source"]["kind"] == "git":
        retained_source(record, at)
    else:
        check(
            not (at / ".git").exists()
            and state.digest(state.absolute(at / "application.json"))
            == record["route"]["source"]["digest"],
            "SOURCE_CHANGED",
        )


def advance(record, folder, rollback):
    root = Path(record["root"])
    work = state.absolute(record["work"])
    check(work.parent == root.parent and work.name.startswith(".seedance-"), "WORKSPACE")
    original, stage, failed = work / "old", work / "new", work / "isolated"
    pending = shared_root() / "runtime/package.pending"

    def shape():
        return tuple(
            state.absolute(p).stat().st_ino if p.exists() else None
            for p in (root, original, stage, failed)
        )

    a, b = record["instance"], record["next_identity"]
    before = (a, None, b, None)
    middle = (None, a, b, None)
    after = (b, a, None, None)
    reverse = (None, a, None, b)
    restored = (a, None, None, b)
    phase = recovery.phase(folder)
    actual = shape()
    check(not pending.exists() or pending.read_text("ascii") == record["id"], "OTHER_OPERATION")
    if phase in ("verified", "restored") and ((phase == "restored") == rollback):
        check(actual == (restored if rollback else after), "LAYOUT_CHANGED")
        if record.get("format") == app.V2:
            data_matches(record, root)
            if rollback:
                retained_source(record, root)
                offline_source.ensure(record, root, False)
            else:
                installer.verify_installation(root, record["meta"])
        if pending.exists():
            pending.unlink()
        return phase
    if rollback:
        check(
            (phase in {"installed", "verified", "restoring", "publishing"} and actual == after)
            or (phase == "restoring" and actual in (reverse, restored)),
            "ROLLBACK_PHASE",
        )
        data_matches(record, root if actual == after else failed)
        data_matches(record, root if actual == restored else original)
        previous = root if actual == restored else original
        validate_origin(record, previous)
    else:
        check(
            (phase in {"prepared", "moving"} and actual == before)
            or (phase in {"moving", "publishing"} and actual == middle)
            or (phase in {"publishing", "installed"} and actual == after),
            "UPGRADE_PHASE",
        )
        data_matches(record, root if actual == before else original)
        data_matches(record, root if actual == after else stage)
        installer.verify_installation(root if actual == after else stage, record["meta"])
        offline_source.ensure(record, root if actual == before else original, False)
        if actual != before:
            retained_source(record, original)
        if actual == before:
            check(preflight(root, record["meta"])["route"] == record["route"], "LATE_CHANGE")
    check(not writers(root), "WRITERS_ACTIVE")
    with ExitStack() as handles:
        at = (
            (root if actual == after else failed)
            if rollback
            else (root if actual == before else original)
        )
        live = [
            at / p.relative_to(root) if p.is_relative_to(root) else p
            for p in map(Path, record["paths"])
        ]
        state.hold_files(handles, live, record["items"])
        data_matches(record, at)
    if not pending.exists():
        with pending.open("x", encoding="ascii") as file:
            file.write(record["id"])
            file.flush()
            os.fsync(file.fileno())
    if rollback:
        recovery.journal(folder, "restoring")
        previous = root if actual == restored else original
        offline_source.ensure(record, previous, True)
        retained_source(record, previous)
        data_matches(record, previous)
        data_matches(record, at)
        check(not writers(root), "WRITERS_ACTIVE")
        if actual == after:
            root.rename(failed)
        if shape() == reverse:
            original.rename(root)
        check(shape() == restored, "RESTORE_ID")
        probe_source(root, record)
        offline_source.ensure(record, root, False)
        result = "restored"
    else:
        if actual == before:
            recovery.journal(folder, "moving")
            root.rename(original)
        if shape() == middle:
            recovery.journal(folder, "publishing")
            stage.rename(root)
        check(shape() == after, "INSTALL_ID")
        recovery.journal(folder, "installed")
        installer.probe(root, record["meta"])
        if record.get("format") == app.V2:
            installer.verify_installation(root, record["meta"])
        result = "verified"
    data_matches(record, root)
    check(list(map(str, paths_for(root))) == record["paths"], "CONFIGURATION_DRIFT")
    state.history(shared_root() / "state", publish=True, rollback=rollback)
    recovery.journal(folder, result)
    pending.unlink()
    return result


def execute(root, *, rollback=False, manifest=None, verified=None):
    state.absolute(root)
    with ExitStack() as stack:
        stop(stack, root)
        if manifest is None:
            if rollback or verified is None:
                raise EvidenceError("MISSING_MANIFEST")
            manifest = retain(root, *verified)
        record = state.load(manifest)
        check(
            record["format"] in ("application-v1", app.V2)
            and record["root"] == str(root)
            and record["tool"] == str(Path(sys.prefix)),
            "INSTANCE",
        )
        recovery.batch(record)
        verify_tool(record)
        try:
            paths = list(map(Path, record["paths"]))
            # Hold shared state against concurrent writes across both renames.
            external = {
                key: item
                for key, item in record["items"].items()
                if not paths[int(Path(key).parts[0])].is_relative_to(root)
            }
            state.hold_files(stack, paths, external)
            result = advance(record, manifest.parent, rollback)
        except Exception as cause:
            raise EvidenceError("RECOVERY_REQUIRED backup=" + record["id"]) from cause
        return dict(
            result="ROLLBACK_OK" if result == "restored" else "UPGRADE_OK",
            commit=record["before" if rollback else "after"],
            backup=record["id"],
            original=record["original"],
            target=record["target"],
            host="unverified",
            history=state.inspect_history(),
            handoff=handoff(record, rollback),
        )
