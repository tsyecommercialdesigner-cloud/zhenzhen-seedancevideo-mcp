"""Sealed operation state outside both application and uvx environments."""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

import win32crypt

if TYPE_CHECKING:
    from scripts.ci_platform import require
    from zhenzhen_seedance_video.windows_security import protect_directory, reject_reparse_path
else:
    from .ci_platform import require
    from .windows_security import protect_directory, reject_reparse_path

from . import maintenance_state as state
from .maintenance_release import git, run
from .toolchain import MATRIX, fingerprint, inspect_tool


def current_manifest(record):
    proof = record.get("qualification")
    return (
        record.get("format") == 2
        and isinstance(proof, dict)
        and proof.get("schema") == 5
        and proof.get("maintenance_version") == MATRIX["target"]
        and record.get("tag") == "v" + MATRIX["target"]
    )


def distribution_inventory(root):
    site = state.absolute(root / ".venv/Lib/site-packages")
    return sorted(p.name for p in site.iterdir() if p.name.endswith(".dist-info"))


def batch(record, *, publish=False):
    key = hashlib.sha256(record["root"].casefold().encode()).hexdigest()
    path = state.absolute(state.home() / (key + ".current"))
    data = json.dumps([key, record["instance"], record["id"]]).encode()
    if publish:
        tmp = path.with_suffix("." + uuid.uuid4().hex)
        tmp.write_bytes(win32crypt.CryptProtectData(data, None, None, None, None, 1))
        os.replace(tmp, path)
    require(
        win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1] == data,
        "stale batch",
    )


def journal(folder, phase):
    require(folder.parent == state.home(), "wrong operation")
    data = json.dumps({"id": folder.name, "phase": phase}).encode()
    tmp = folder / (uuid.uuid4().hex + ".tmp")
    with tmp.open("xb") as f:
        f.write(win32crypt.CryptProtectData(data, None, None, None, None, 1))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, folder / "progress")


def phase(folder):
    path = state.absolute(folder / "progress")
    obj = json.loads(win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1])
    require(obj["id"] == folder.name, "wrong operation")
    return obj["phase"]


def verify_bundle(path, expected):
    import io

    state.absolute(path)
    require(fingerprint(path) == expected, "bundle digest")
    with zipfile.ZipFile(path) as archive:
        entries = archive.namelist()
        manifest = json.loads(archive.read("manifest.json"))
        require(
            set(entries) == set(manifest) | {"manifest.json"}
            and len(entries) == len(set(x.casefold() for x in entries)),
            "manifest",
        )
        require(sum(i.file_size for i in archive.infolist()) < 512 * 1024**2, "size")
        for name, entry in manifest.items():
            require(
                name in {"matrix.json", "LICENSES.txt"}
                or (
                    name.startswith("wheels/")
                    and name.endswith(".whl")
                    and name.count("/") == 1
                    and "\\" not in name
                    and ":" not in name
                ),
                "paths",
            )
            raw = archive.read(name)
            require(
                len(raw) == entry["size"] and hashlib.sha256(raw).hexdigest() == entry["sha256"],
                "file digest",
            )
        require(json.loads(archive.read("matrix.json")) == MATRIX, "matrix")
        wheel = "wheels/zhenzhen_seedance_maintenance-" + MATRIX["target"] + "-py3-none-any.whl"
        with zipfile.ZipFile(io.BytesIO(archive.read(wheel))) as tool:
            for member in tool.namelist():
                if member.startswith("seedance_maintenance/"):
                    require(
                        (Path(__file__).parent.parent / member).read_bytes() == tool.read(member),
                        "installed tool",
                    )


def isolate_environment(root):
    """Keep the old venv on the same volume until all recovery checks succeed."""
    env = state.absolute(root / ".venv")
    if not env.exists():
        return None
    require(state.absolute(env / "pyvenv.cfg").is_file(), "unrecognized environment")
    for path in env.rglob("*"):
        reject_reparse_path(path)
    saved = state.absolute(root / ".git" / ("seedance-venv-" + uuid.uuid4().hex))
    env.rename(saved)
    return saved


def install_env(root, uv, cache, offline):
    lock = fingerprint(root / "uv.lock")
    flags = [
        "--no-config",
        "--no-python-downloads",
        "--cache-dir",
        cache,
        "--link-mode",
        "copy",
        "--python",
        getattr(sys, "_base_executable", sys.executable),
        "--locked",
        "--no-dev",
    ]
    run(root, uv, "sync", *flags, *(["--offline"] if offline else []), timeout=600)
    require(fingerprint(root / "uv.lock") == lock, "lock drift")
    run(root, uv, "sync", *flags, "--offline", "--check")
    run(root, uv, "pip", "check", "--python", root / ".venv/Scripts/python.exe")


def rehearse(root, revision, report, cache):
    with tempfile.TemporaryDirectory(dir=cache.parent) as work:
        target = Path(work)
        # Export only tracked inputs, without a local checkout's private configuration.
        archive = target / "input.zip"
        git(root, "archive", "--format=zip", "--output", str(archive), revision)
        with zipfile.ZipFile(archive) as z:
            for f in z.namelist():
                require(
                    not Path(f).is_absolute() and ".." not in Path(f).parts and ":" not in f,
                    "paths",
                )
            z.extractall(target)
        install_env(target, report["path"], cache, False)
        reject_reparse_path(target / ".venv")
        shutil.rmtree(target / ".venv")
        install_env(target, report["path"], cache, True)
        inventory = distribution_inventory(target)
        require(inventory, "empty rehearsal")
        return inventory


def prepare(root, record, reports, bundle, digest):
    private = state.home() / uuid.uuid4().hex
    private.mkdir()
    protect_directory(private)
    record.update(
        materials=private.name,
        tools=reports,
        bundle_sha=digest,
        python=fingerprint(Path(getattr(sys, "_base_executable", sys.executable))),
    )
    shutil.copyfile(bundle, private / "maintenance.zip")
    verify_bundle(private / "maintenance.zip", digest)
    git(root, "bundle", "create", str(private / "original.bundle"), "HEAD")
    git(root, "bundle", "verify", str(private / "original.bundle"))
    record["git_bundle"] = fingerprint(private / "original.bundle")
    record["cache_digest"] = {}
    for role, revision, report in zip(
        ("restore", "target"), ("before", "after"), (reports[2], reports[1]), strict=True
    ):
        uv = private / role / "uv.exe"
        uv.parent.mkdir()
        shutil.copyfile(report["path"], uv)
        require(inspect_tool(role, uv)["sha256"] == report["sha256"], "changed tool")
        inventory = rehearse(
            root, record[revision], dict(report, path=str(uv)), uv.parent / "cache"
        )
        if role == "restore":
            record["restore_inventory"] = inventory
        record["cache_digest"][role] = cache_digest(uv.parent / "cache")
    return private


def cache_digest(cache):
    result = hashlib.sha256()
    for p in sorted(cache.rglob("*")):
        reject_reparse_path(p)
        if p.is_file():
            result.update(p.relative_to(cache).as_posix().encode() + b"\0")
            result.update(bytes.fromhex(fingerprint(p)))
    return result.hexdigest()


def retained(record, role):
    base = state.absolute(state.home() / record["materials"])
    require(base.parent == state.home(), "invalid backup")
    require(
        fingerprint(state.absolute(base / "original.bundle")) == record["git_bundle"],
        "original commit",
    )
    verify_bundle(base / "maintenance.zip", record["bundle_sha"])
    require(
        fingerprint(Path(getattr(sys, "_base_executable", sys.executable))) == record["python"],
        "runtime",
    )
    uv = state.absolute(base / role / "uv.exe")
    require(fingerprint(uv) == record["tools"][2 if role == "restore" else 1]["sha256"], "uv drift")
    retained_cache = state.absolute(uv.parent / "cache")
    bound = record["cache_digest"][role]
    require(cache_digest(retained_cache) == bound, "cache drift")
    # Let uv write only to a disposable copy, including on interrupted restores.
    working = uv.parent / uuid.uuid4().hex
    shutil.copytree(retained_cache, working)
    require(cache_digest(working) == bound, "cache copy")
    return uv, working
