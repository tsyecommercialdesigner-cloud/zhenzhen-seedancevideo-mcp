"""Stopped-service snapshot. Never restore stale data over live business state."""

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
from contextlib import ExitStack, closing
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pywintypes
import win32con
import win32crypt
import win32file
import win32security

if TYPE_CHECKING:
    from scripts.ci_platform import require as check
    from zhenzhen_seedance_video import config
    from zhenzhen_seedance_video.ownership import OwnershipError, StableLock
    from zhenzhen_seedance_video.windows_security import protect_directory, reject_reparse_path
else:
    from . import config
    from .ci_platform import require as check
    from .ownership import OwnershipError, StableLock
    from .windows_security import protect_directory, reject_reparse_path

from . import SCHEMA_VERSION
from .maintenance_release import run


class GateError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(ok, message):
    if not ok:
        code = {
            "process active": "PROCESS_ACTIVE",
            "database integrity": "DATABASE_INTEGRITY",
            "pending work": "PENDING_ADMISSION",
            "ambiguous empty state": "DATABASE_MARKER",
            "configuration mismatch": "CONFIGURATION_MISMATCH",
            "backup space": "BACKUP_SPACE",
            "space": "INSTALL_SPACE",
            "artifact unavailable": "ARTIFACT_UNAVAILABLE",
        }.get(message)
        if message in (
            "ambiguous path",
            "alias",
            "overlap",
            "path type",
            "unexpected artifact",
            "state directory",
        ):
            code = "PATH_INVALID"
        if code:
            raise GateError(code, message)
        check(ok, message)


def reason(error):
    if type(error) is GateError:
        return error.code
    if isinstance(error, sqlite3.DatabaseError):
        return "DATABASE_UNREADABLE"
    if isinstance(error, (OwnershipError, pywintypes.error, PermissionError)):
        return "LOCK_OR_ACCESS_FAILED"
    return "CHECK_FAILED"


def history(directory=None, *, publish=False, rollback=False):
    """Inspect a private WAL snapshot. Only the locked switch publishes a handoff."""
    if directory is None:
        directory = absolute(os.environ["LOCALAPPDATA"]) / "ZhenzhenSeedanceVideo/state"
    db = directory / "tasks.sqlite3"
    marker = directory.parent / "runtime/upgrade-history.json"
    reject_reparse_path(db)
    if not db.exists():
        if directory.exists() and any(directory.iterdir()):
            return dict(status="unknown", reason="DATABASE_MARKER", action="check-stopped-state")
        return {"status": "no_database"}
    if not (directory / "database.initialized").exists():
        raise GateError("DATABASE_MARKER", "missing database marker")
    with tempfile.TemporaryDirectory() as scratch:
        for source in (db, Path(str(db) + "-wal")):
            reject_reparse_path(source)
            if source.exists():
                shutil.copyfile(source, Path(scratch) / source.name)
        uri = (Path(scratch) / db.name).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as c:
            require(
                c.execute("pragma quick_check").fetchall() == [("ok",)]
                and c.execute("pragma user_version").fetchone() == (SCHEMA_VERSION,),
                "database integrity",
            )
            tasks = dict(
                c.execute(
                    "SELECT task_id,version FROM tasks WHERE generation_slot_held OR "
                    "stage IN ('submitting','tracking') OR "
                    "remote_state IN ('unknown','queued','running') "
                    "OR task_id IN (SELECT task_id FROM attempts WHERE state='intent')"
                )
            )
            intents = dict(
                c.execute("SELECT attempt_id,task_id FROM attempts WHERE state='intent'")
            )
            held, abandoned, unverified = c.execute(
                "SELECT total(generation_slot_held),total(auto_mode='abandoned'),"
                "total(remote_state='succeeded' AND delivery!='ready') FROM tasks"
            ).fetchone()
            pending = c.execute("SELECT count(*) FROM admissions").fetchone()[0]
    if publish:
        require(not pending, "pending work")
        reject_reparse_path(marker)
        if rollback or not (tasks or intents):
            marker.unlink(missing_ok=True)
        else:
            protect_directory(marker.parent)
            temp = marker.with_suffix(f".{uuid.uuid4().hex}.tmp")
            try:
                with temp.open("x", encoding="utf-8") as file:
                    json.dump(dict(database=db.stat().st_ino, tasks=tasks, intents=intents), file)
                    file.flush()
                    os.fsync(file.fileno())
                os.replace(temp, marker)
            finally:
                temp.unlink(missing_ok=True)
    return dict(
        status="pending_admission" if pending else "observed",
        held=int(held),
        abandoned=int(abandoned),
        delivery_unconfirmed=int(unverified),
        affected=len(tasks),
        intents=len(intents),
        remote_may_charge=bool(tasks or intents),
        action="finish-admission"
        if pending
        else "keep-history-do-not-resubmit"
        if tasks or intents
        else "none",
    )


def inspect_history():
    try:
        return history()
    except Exception as error:
        return dict(status="unknown", reason=reason(error), action="check-stopped-state")


def absolute(raw):
    path = Path(raw)
    require(
        path.is_absolute()
        and len(path.drive) == 2
        and ".." not in path.parts
        and path.parent != path,
        "ambiguous path",
    )
    reject_reparse_path(path)
    require(path.resolve() == path, "alias")
    return path


def home():
    return absolute(os.environ["LOCALAPPDATA"]) / "ZhenzhenMaintenance"


def overlap(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


def exclusive(stack: ExitStack, path, create=False):
    reject_reparse_path(path)
    handle = win32file.CreateFile(
        str(path),
        win32con.GENERIC_READ,
        0 if create else win32con.FILE_SHARE_READ,
        None,
        win32con.OPEN_ALWAYS if create else win32con.OPEN_EXISTING,
        win32con.FILE_ATTRIBUTE_NORMAL,
        None,
    )
    stack.callback(handle.Close)


def stopped(stack, root, state):
    require(
        state == absolute(os.environ["LOCALAPPDATA"]) / "ZhenzhenSeedanceVideo" / "state",
        "state directory",
    )
    for name in ("startup.lock", "owner.lock"):
        stack.enter_context(StableLock(state.parent / "runtime", name))
    processes = run(
        root,
        "pwsh",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "Get-CimInstance Win32_Process | Select-Object -ExpandProperty ExecutablePath",
    )
    require(not any(Path(p).is_relative_to(root) for p in processes.splitlines()), "process active")


def database(path, *, check_artifacts=False):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as c:
        require(
            c.execute("pragma integrity_check").fetchall() == [("ok",)]
            and c.execute("pragma user_version").fetchone() == (SCHEMA_VERSION,),
            "database integrity",
        )
        require(not c.execute("SELECT 1 FROM admissions LIMIT 1").fetchone(), "pending work")
        outputs = {absolute(row[0]) for row in c.execute("SELECT DISTINCT output_dir FROM tasks")}
        for file, status, size, sha in c.execute(
            "SELECT target_path,state,size_bytes,sha256 FROM artifacts"
        ):
            target = absolute(file)
            require(target.parent in outputs, "unexpected artifact")
            if check_artifacts and status == "ready":
                require(
                    target.is_file() and target.stat().st_size == size and digest(target) == sha,
                    "artifact unavailable",
                )
        return outputs


def layout(root, state, output, tools):
    with patch.object(config, "installation_root", return_value=root):
        current = config.load_configuration()
    require(
        current.root / "state" == state and current.output_dir == output, "configuration mismatch"
    )
    db = state / "tasks.sqlite3"
    marker = state / "database.initialized"
    require(
        db.exists() == marker.exists()
        and (db.exists() or not state.exists() or not any(state.iterdir())),
        "ambiguous empty state",
    )
    outputs = {output}
    if db.exists():
        # Validate a private copy, including WAL. SQLite must not checkpoint the real files.
        with tempfile.TemporaryDirectory(dir=home()) as scratch:
            for source in (db, Path(str(db) + "-wal")):
                reject_reparse_path(source)
                if source.exists():
                    shutil.copyfile(source, Path(scratch) / source.name)
            outputs.update(database(Path(scratch) / db.name))
    paths = [
        root / ".env",
        state,
        *sorted(outputs),
        *(state.parent / n for n in ("credentials", "materials", "diagnostics")),
    ]
    if current.ca_file and not any(current.ca_file.is_relative_to(p) for p in paths):
        paths.append(absolute(current.ca_file))
    for i, path in enumerate(paths):
        absolute(path)
        require(
            not any(overlap(path, p) for p in [tools, home(), *paths[:i]])
            and (i == 0 or not overlap(root, path))
            and (i < 2 or not overlap(state.parent / "runtime", path)),
            "overlap",
        )
        if path.exists():
            require(
                path.is_file()
                if path == root / ".env" or path == current.ca_file
                else path.is_dir(),
                "path type",
            )
    return paths


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def entries(paths):
    result = {}
    for i, root in enumerate(paths):
        absolute(root)
        if not root.exists():
            result[str(i)] = {"missing": True}
            continue

        def walk(path, i=i, root=root):
            reject_reparse_path(path)
            acl = win32security.GetFileSecurity(
                str(path),
                win32security.OWNER_SECURITY_INFORMATION | win32security.DACL_SECURITY_INFORMATION,
            )
            key = (Path(str(i)) / path.relative_to(root)).as_posix()
            item = result[key] = {
                "acl": win32security.ConvertSecurityDescriptorToStringSecurityDescriptor(
                    acl,
                    1,
                    win32security.OWNER_SECURITY_INFORMATION
                    | win32security.DACL_SECURITY_INFORMATION,
                )
            }
            if path.is_dir():
                for child in path.iterdir():
                    walk(child)
            else:
                require(path.is_file() and path.stat().st_nlink == 1, "unowned file")
                item.update(size=path.stat().st_size, sha256=digest(path))

        walk(root)
    return result


def hold_files(stack, paths, items):
    for key, item in items.items():
        if "size" in item:
            index, *rest = Path(key).parts
            exclusive(stack, paths[int(index)].joinpath(*rest))


def verify(folder, record):
    for key, item in record["items"].items():
        path = folder / "files" / key
        reject_reparse_path(path)
        if "size" in item:
            require(
                path.stat().st_size == item["size"] and digest(path) == item["sha256"],
                "corrupt backup",
            )
        elif "missing" in item:
            require(not path.exists(), "unexpected backup")
        else:
            require(path.is_dir(), "missing backup")
    db = folder / "files" / "1" / "tasks.sqlite3"
    if db.is_file():
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            for source in (db, Path(str(db) + "-wal")):
                if source.exists():
                    shutil.copyfile(source, Path(temp) / source.name)
            database(Path(temp) / db.name)


def save(paths, record):
    ident = uuid.uuid4().hex
    folder = home() / ident
    folder.mkdir()
    protect_directory(folder)
    record.update(id=ident, paths=list(map(str, paths)))
    for key, item in record["items"].items():
        index, *rest = Path(key).parts
        dest = folder / "files" / key
        if "size" in item:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(paths[int(index)].joinpath(*rest), dest)
        elif "missing" not in item:
            dest.mkdir(parents=True, exist_ok=True)
    manifest = folder / "manifest.json"
    data = json.dumps(record, sort_keys=True).encode()
    seal = win32crypt.CryptProtectData(hashlib.sha256(data).digest(), None, None, None, None, 1)
    manifest.write_bytes(data)
    (folder / "seal").write_bytes(seal)
    require(load(manifest) == record, "backup mismatch")
    return ident


def read_sealed(manifest):
    path = absolute(manifest)
    require(path.parent.parent == home() and path.name == "manifest.json", "invalid manifest")
    seal = path.parent / "seal"
    reject_reparse_path(seal)
    data = path.read_bytes()
    require(
        win32crypt.CryptUnprotectData(seal.read_bytes(), None, None, None, 1)[1]
        == hashlib.sha256(data).digest(),
        "invalid seal",
    )
    record = json.loads(data)
    require(path.parent.name == record["id"], "wrong backup")
    return record


def load(manifest):
    record = read_sealed(manifest)
    verify(manifest.parent, record)
    return record
