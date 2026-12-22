"""Inspect exact Windows runtime and wheel inputs before building a private application."""

import email
import hashlib
import json
import re
import subprocess
import tarfile
import tomllib
from pathlib import Path
from zipfile import ZipFile

RUNTIME = "cpython-3.12.14+20260929-x86_64-pc-windows-msvc-"
SOURCE = "https://github.com/astral-sh/python-build-standalone/releases/download/20260929/"
STRIPPED = "install_only_stripped.tar.gz"
PINS = {
    STRIPPED: "f38e68f4d612ade6dd50c894fc80b14c0be0c3b5201145d6fff5f20b9323204d",
    "pgo-full.tar.zst": "129535755f80aca967bda7cdac177cacccad9328cf4570af2a2af42a8b761d0c",
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def runtime_inventory(runtime: Path, full: Path) -> dict:
    for name, file in ((STRIPPED, runtime), ("pgo-full.tar.zst", full)):
        if digest(file) != PINS[name]:
            raise ValueError(f"Runtime digest mismatch: {name}")
    metadata = json.loads(subprocess.check_output(["tar.exe", "-xOf", full, "python/PYTHON.json"]))
    notices = subprocess.check_output(["tar.exe", "-tf", full, "python/licenses"], text=True)
    notices = sorted(p for p in notices.splitlines() if p.endswith(".txt"))
    if (
        metadata["python_version"] != "3.12.14"
        or "python/" + metadata["license_path"] not in notices
    ):
        raise ValueError("Runtime metadata mismatch")
    native = {}
    with tarfile.open(runtime) as archive:
        for entry in archive:
            if entry.name.lower().endswith((".exe", ".pyd", ".dll")):
                stream = archive.extractfile(entry)
                if stream is None or not entry.isfile():
                    raise ValueError("Unexpected native member")
                native[entry.name] = hashlib.sha256(stream.read()).hexdigest()
    return {
        "sources": {SOURCE + RUNTIME + k: v for k, v in PINS.items()},
        "license": metadata["licenses"],
        "notices": notices,
        "crt": metadata["crt_features"],
        "native": native,
    }


def locked_wheels(project: Path) -> dict[str, dict]:
    """Select the most specific compatible wheel for each active locked dependency."""
    from packaging.requirements import Requirement
    from packaging.tags import sys_tags
    from packaging.utils import parse_wheel_filename

    lock = tomllib.loads((project / "uv.lock").read_text("utf8"))
    packages = {p["name"]: p for p in lock["package"]}
    export = subprocess.check_output(
        [
            "uv",
            "export",
            "--offline",
            "--project",
            project,
            "--frozen",
            "--no-dev",
            "--no-emit-project",
            "--no-hashes",
            "--no-annotate",
            "--no-header",
        ],
        text=True,
    )
    ranks = {t: i for i, t in enumerate(sys_tags())}
    result = {}
    for line in export.splitlines():
        req = Requirement(line)
        if req.marker and not req.marker.evaluate():
            continue
        pkg = packages[req.name]
        choices = []
        for item in pkg["wheels"]:
            filename = item["url"].rsplit("/", 1)[-1]
            name, version, _, tags = parse_wheel_filename(filename)
            if name != req.name or str(version) != pkg["version"] or version not in req.specifier:
                raise ValueError("Inconsistent lock")
            if compatible := tags & ranks.keys():
                choices.append((min(ranks[tag] for tag in compatible), filename, item))
        if not choices:
            raise ValueError(f"No compatible wheel: {req.name}")
        _, filename, item = min(choices, key=lambda choice: choice[:2])
        result[filename] = item
    return result


def inspect_wheel(path: Path, item: dict) -> dict:
    if (
        path.is_symlink()
        or item["hash"] != "sha256:" + digest(path)
        or not item["url"].endswith("/" + path.name)
    ):
        raise ValueError("Wheel identity mismatch")
    with ZipFile(path) as wheel:
        (meta,) = [key for key in wheel.namelist() if key.endswith(".dist-info/METADATA")]
        msg = email.message_from_bytes(wheel.read(meta))
        notices = {
            name: hashlib.sha256(wheel.read(name)).hexdigest()
            for name in wheel.namelist()
            if ".dist-info/" in name
            and re.search(r"(?i)/(license|copying|notice)[^/]*$", name)
            and wheel.getinfo(name).file_size
        }
        if not notices:
            raise ValueError(f"Missing license material: {path.name}")
        return {
            "url": item["url"],
            "hash": item["hash"],
            "license": msg.get("License-Expression") or msg.get("License"),
            "notices": notices,
        }


def inventory(folder: Path) -> dict:
    """Record observed inputs, never infer redistribution rights from a checksum."""
    report = {
        "purpose": "local feasibility only; not release authorization",
        "runtime": runtime_inventory(folder / "runtime.tar.gz", folder / "full.tar.zst"),
    }
    for name, project in (("service", Path(".")), ("tool", Path("maintenance"))):
        report[name] = {
            filename: inspect_wheel(folder / filename, item)
            for filename, item in locked_wheels(project).items()
        }
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.folder), sort_keys=True, indent=2))
