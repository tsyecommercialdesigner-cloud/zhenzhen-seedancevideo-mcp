"""A private, rehearsed copy of the original environment, independent of the target."""

import hashlib
import os
import shutil
import stat
import subprocess
import tempfile
import tomllib
from importlib.metadata import distributions
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from . import maintenance_state as state
from .bootstrap import check


def fingerprint(directory: Path):
    state.absolute(directory)
    try:
        directory.stat()
    except FileNotFoundError:
        return None
    check(stat.S_ISDIR(directory.stat().st_mode), "ENV_LAYOUT")
    digest = hashlib.sha256()

    def fail(error):
        raise error

    for base, dirs, files in os.walk(directory, onerror=fail):
        dirs.sort()
        for name in dirs + sorted(files):
            path = Path(base) / name
            check(
                not path.stat(follow_symlinks=False).st_file_attributes
                & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "ENV_LINK",
            )
            if name in dirs:
                continue
            check(name.lower() != ".env", "ENV_PRIVATE")
            digest.update(path.relative_to(directory).as_posix().encode() + b"\0")
            digest.update(state.digest(path).encode())
    return digest.hexdigest()


def git_base(root: Path):
    env = root / ".venv"
    check((env / "Scripts/zhenzhen-seedance-video.exe").is_file(), "ORIGINAL_ENTRY_MISSING")
    locked = tomllib.loads((root / "uv.lock").read_text("utf8"))
    allowed = {(canonicalize_name(row["name"]), row["version"]) for row in locked["package"]}
    installed = {
        canonicalize_name(d.name): d for d in distributions(path=[str(env / "Lib/site-packages")])
    }
    version = (root / ".python-version").read_text().strip()
    markers = {
        "python_version": ".".join(version.split(".")[:2]),
        "python_full_version": version,
        "implementation_version": version,
    }
    todo = [canonicalize_name("zhenzhen-seedancevideo-mcp")]
    seen = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        check(name in installed and (name, installed[name].version) in allowed, "LOCKED_DEPENDENCY")
        for spec in installed[name].requires or ():
            dep = Requirement(spec)
            if not dep.marker or dep.marker.evaluate(environment=markers):
                todo.append(canonicalize_name(dep.name))
    info = subprocess.check_output(
        [
            env / "Scripts/python.exe",
            "-I",
            "-B",
            "-c",
            "import sys,platform;print(platform.python_version());print(sys._base_executable)",
        ],
        cwd=root.parent,
        timeout=20,
        text=True,
        stderr=subprocess.DEVNULL,
    ).splitlines()
    check(info[0] == version, "BASE_VERSION")
    exe = state.absolute(Path(info[1]).resolve(strict=True))
    check(not exe.is_relative_to(root), "BASE_PATH")
    return dict(
        alias=info[1],
        resolved=str(exe),
        pins={str(path): state.digest(path) for path in (exe, exe.with_name("python312.dll"))},
    )


def prepare(root, record, probe):
    image = Path(record["work"]) / "restore"
    image.mkdir()
    state.protect_directory(image)
    git = record["route"]["source"]["kind"] == "git"
    name = ".venv" if git else "app"
    pin = fingerprint(root / name)
    check(pin is not None, "ENV_MISSING")
    base = git_base(root) if git else {}
    if not git:
        shutil.copyfile(root / "application.json", image / "application.json")
    shutil.copytree(root / name, image / name, symlinks=True)
    record["environment"] = dict(name=name, digest=pin, base=base)
    verify(record)
    probe(image, record["route"]["source"])
    verify(record)


def verify(record):
    saved = record["environment"]
    image = state.absolute(Path(record["work"]) / "restore")
    base = saved["base"]
    if base:
        check(Path(base["alias"]).resolve(strict=True) == Path(base["resolved"]), "BASE_REDIRECT")
    for path, expected in base.get("pins", {}).items():
        check(state.digest(state.absolute(path)) == expected, "BASE_CHANGED")
    if saved["name"] == "app":
        check(
            state.digest(state.absolute(image / "application.json"))
            == record["route"]["source"]["digest"],
            "RECEIPT_CHANGED",
        )
    check(fingerprint(image / saved["name"]) == saved["digest"], "RESTORE_CORRUPT")
    return image / saved["name"]


def ensure(record, at, repair):
    source = verify(record)
    work = Path(record["work"])
    live = at / source.name
    pin = record["environment"]["digest"]
    current = fingerprint(live)
    if current == pin:
        return
    check(repair, "SOURCE_ENVIRONMENT")
    # A failed second rename leaves the original in quarantine and the image reusable.
    temp = Path(tempfile.mkdtemp(dir=work, prefix="rebuild-")) / source.name
    shutil.copytree(source, temp, symlinks=True)
    check(fingerprint(temp) == pin and fingerprint(live) == current, "ENV_DRIFT")
    if current is not None:
        live.rename(temp.parent / "damaged")
    temp.rename(live)
