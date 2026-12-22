"""Data-only validation and exclusive extraction of versioned application payloads."""

import io
import json
import re
import stat
from pathlib import Path, PureWindowsPath
from zipfile import ZipFile

from .bootstrap import check, digest, layout, strict

PARTS = ("runtime", "service", "tool")
EXTRAS = {"application.json", *(p + ".zip" for p in PARTS)}
LIMIT = 100_000_000
MAX_FILE = 24_000_000
MAX_FILES = 3000


def valid_name(name: str) -> bool:
    parts = name.split("/")
    return (
        all(
            part not in ("", ".", "..")
            and not part.endswith((".", " "))
            and not PureWindowsPath(part).is_reserved()
            and not re.search(r'[<>:"\\|?*~\x00-\x1f]', part)
            for part in parts
        )
        and not name.lower().endswith(
            (
                ".zip",
                ".whl",
                ".tar",
                ".gz",
                ".7z",
                ".rar",
                ".pfx",
                ".key",
                ".pem",
                ".sqlite3",
                ".sqlite3-wal",
                ".sqlite3-shm",
                ".mp4",
                ".mov",
                ".db",
                ".pyc",
            )
        )
        and not {p.casefold() for p in parts}.intersection(
            {".git", ".venv", "__pycache__", ".pytest_cache", ".cache"}
        )
        and parts[-1].lower() not in {".env", "credentials.json", "manual.local.md"}
    )


def pin(data: bytes) -> dict:
    return {"size": len(data), "sha256": digest(data)}


def safe_entries(z: ZipFile, *, embedded=False):
    items = z.infolist()
    check(0 < len(items) <= MAX_FILES and sum(i.file_size for i in items) <= LIMIT, "PAYLOAD_LIMIT")
    seen = set()
    dirs = set()
    for i in items:
        key = i.filename.casefold()
        components = key.split("/")
        parents = {"/".join(components[:j]) for j in range(1, len(components))}
        check(
            i.orig_filename == i.filename
            and (valid_name(i.filename) or (embedded and i.filename == "python314.zip"))
            and not stat.S_ISLNK(i.external_attr >> 16)
            and not i.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and not i.flag_bits & 1
            and key not in seen | dirs
            and not parents.intersection(seen),
            "PAYLOAD_PATH",
        )
        check(i.file_size <= MAX_FILE, "PAYLOAD_LIMIT")
        seen.add(key)
        dirs.update(parents)
    return items


V2 = "application-v2"
RUNTIME = "python-3.14.11-embed-amd64.zip"
OFFICIAL = {
    "url": "https://www.python.org/ftp/python/3.14.11/" + RUNTIME,
    "size": 12663205,
    "sha256": "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964",
    "version": "3.14.11",
    "abi": "cp314",
    "platform": "win_amd64",
}
PTH = b"python314.zip\n.\nLib/site-packages\nLib/site-packages/win32\nLib/site-packages/win32/lib\n"
NEW = (EXTRAS - {"runtime.zip"}) | {"member.ps1"}


def embedded_files(raw: bytes, root: Path | None = None):
    check(pin(raw) == {k: OFFICIAL[k] for k in ("size", "sha256")}, "OFFICIAL_RUNTIME")
    with ZipFile(io.BytesIO(raw)) as archive:
        items = safe_entries(archive, embedded=True)
        check(
            {
                "LICENSE.txt",
                "python314.zip",
                "python.exe",
                "python314.dll",
                "python314._pth",
                "vcruntime140.dll",
                "vcruntime140_1.dll",
            }
            <= set(archive.namelist()),
            "RUNTIME_INCOMPLETE",
        )
        original = {}
        installed = {}
        for i in items:
            name = i.filename
            check("/" not in name, "RUNTIME_PATH")
            data = archive.read(i)
            original[name] = pin(data)
            if name == "python314.zip":
                with ZipFile(io.BytesIO(data)) as std:
                    check(
                        len(std.infolist()) == 563
                        and sum(t.file_size for t in std.infolist()) <= MAX_FILE
                        and std.testzip() is None,
                        "STDLIB",
                    )
            if name == "python314._pth":
                data = PTH
            installed[name] = pin(data)
            if root is not None:
                with (root / name).open("xb") as out:
                    out.write(data)
    return original, installed


def scan(raw: bytes, expected=None, root: Path | None = None) -> dict:
    result = {}
    total = 0
    with ZipFile(io.BytesIO(raw)) as z:
        items = safe_entries(z)
        if expected is not None:
            check({i.filename for i in items} == set(expected), "PAYLOAD_SET")
        for i in items:
            with z.open(i) as stream:
                data = stream.read(MAX_FILE + 1)
            total += len(data)
            check(len(data) == i.file_size and total <= LIMIT, "PAYLOAD_LIMIT")
            info = pin(data)
            if expected is not None:
                check(
                    info == expected[i.filename] and type(expected[i.filename]["size"]) is int,
                    "PAYLOAD_DIGEST",
                )
            result[i.filename] = info
            if root is not None:
                parent = root
                for part in i.filename.split("/")[:-1]:
                    parent /= part
                    parent.mkdir(exist_ok=True)
                    check(not parent.is_junction() and not parent.is_symlink(), "PAYLOAD_LINK")
                with (root / i.filename).open("xb") as output:
                    output.write(data)
    return result


def verify_files(root: Path, files: dict):
    check(root.is_dir() and not root.is_symlink() and not root.is_junction(), "PAYLOAD_ROOT")
    actual = set()
    for p in root.rglob("*"):
        check(not p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT, "PAYLOAD_LINK")
        if not p.is_dir():
            key = p.relative_to(root).as_posix()
            check(
                key in files
                and p.stat().st_nlink == 1
                and p.stat().st_size == files[key]["size"]
                and pin(p.read_bytes()) == files[key],
                "INSTALLED_FILE",
            )
            actual.add(key)
    check(actual == set(files), "INSTALLED_SET")


def lock_hash(role, wheels):
    data = dict(
        python=OFFICIAL["version"],
        abi=OFFICIAL["abi"],
        platform=OFFICIAL["platform"],
        role=role,
        wheels=wheels,
    )
    return digest(json.dumps(data, sort_keys=True).encode())


def check_role(meta, role):
    identity = meta["identities"][role]
    wheels = meta["inputs"][role]
    check(
        identity["abi"] == "cp314" and identity["embedded_lock"] == lock_hash(role, wheels),
        "ROLE_LOCK",
    )
    for filename in wheels:
        check(
            filename.endswith(
                ("-py3-none-any.whl", "-py2.py3-none-any.whl", "-cp314-cp314-win_amd64.whl")
            )
            or re.search(r"-cp3(?:[2-9]|1[0-4])-abi3-win_amd64\.whl$", filename),
            "ROLE_ABI",
        )


def check_bundle(z: ZipFile, meta: dict):
    """Bind the frozen wheels and each inner stream before trusting the tool on disk."""
    wheel = f"wheels/zhenzhen_seedance_maintenance-{meta['version']}-py3-none-any.whl"
    names, _ = layout(z)
    check(
        (NEW if meta["format"] == V2 else EXTRAS) <= set(names)
        and meta == strict(z.read("application.json"))
        and meta["platform"] == "win_amd64"
        and meta["tag"] == "v" + meta["version"],
        "APPLICATION_ID",
    )
    for role in PARTS:
        if meta["format"] == V2 and role == "runtime":
            check(
                meta["inputs"]["runtime"] == OFFICIAL
                and pin(z.read("member.ps1")) == meta["bootstrap"],
                "RUNTIME_DESCRIPTOR",
            )
            continue
        if meta["format"] == V2:
            check_role(meta, role)
            check(
                meta["entries"]
                == dict(tool="seedance_maintenance.cli", service="zhenzhen_seedance_video"),
                "APPLICATION_ENTRY",
            )
            check(
                meta["parts"]["runtime"] == {k: OFFICIAL[k] for k in ("size", "sha256")},
                "RUNTIME_PIN",
            )
            check(
                meta["files"]["runtime"] == meta["original"] | {"python314._pth": pin(PTH)},
                "DERIVED_RUNTIME",
            )
            check(
                meta["files"][role]["application.id"]
                == pin(f"{V2} {role} {meta['version']} {meta['commit']}\n".encode()),
                "APPLICATION_MARKER",
            )
        scan(z.read(role + ".zip"), meta["files"][role])
        if role != "runtime":
            for filename in meta["inputs"][role]:
                dist, version, *_ = filename.split("-")
                check(
                    f"Lib/site-packages/{dist}-{version}.dist-info/METADATA".lower()
                    in {key.lower() for key in meta["files"][role]},
                    "DEPENDENCY_MISSING",
                )
    with ZipFile(io.BytesIO(z.read(wheel))) as inner:
        check(
            inner.read("seedance_maintenance/matrix.json") == z.read("matrix.json"), "WHEEL_MATRIX"
        )


def expand(
    raw: bytes,
    trusted: dict,
    destination: Path,
    role: str,
    commit: str,
    runtime: bytes | None = None,
):
    """Only call with an independently verified pin and a private staging parent."""
    check(role in ("service", "tool") and len(raw) <= LIMIT and pin(raw) == trusted, "BUNDLE_ID")
    with ZipFile(io.BytesIO(raw)) as z:
        if runtime is not None:
            layout(z)
        items = z.infolist()
        names = set(z.namelist())
        check(
            len(names) == len(items) < 200
            and sum(i.file_size for i in items) <= 150_000_000
            and (NEW if runtime is not None else EXTRAS) <= names,
            "BUNDLE_LAYOUT",
        )
        check(len({i.casefold() for i in names}) == len(items), "BUNDLE_NAMES")
        manifest = strict(z.read("manifest.json"))
        check(
            set(manifest) == names - {"manifest.json"}
            and all(
                (
                    k in (NEW if runtime is not None else EXTRAS) | {"matrix.json", "LICENSES.txt"}
                    or re.fullmatch(r"wheels/[\w.+-]+\.whl", k)
                )
                and pin(z.read(k)) == v
                for k, v in manifest.items()
            ),
            "BUNDLE_MANIFEST",
        )
        meta = strict(z.read("application.json"))
        check(
            meta["format"] == (V2 if runtime is not None else "application-v1")
            and meta["platform"] == "win_amd64"
            and meta["commit"] == commit
            and re.fullmatch("[a-f0-9]{40}", commit)
            and meta["tag"] == "v" + meta["version"]
            and set(meta["files"]) == set(PARTS),
            "APPLICATION_ID",
        )
        files = {}
        if runtime is not None:
            check_bundle(z, meta)
            original, files = embedded_files(runtime)
            check(
                original == meta["original"]
                and files == meta["files"]["runtime"]
                and pin(runtime) == meta["parts"]["runtime"],
                "RUNTIME_FILES",
            )
        for kind in PARTS:
            if runtime is not None and kind == "runtime":
                continue
            payload = z.read(kind + ".zip")
            check(pin(payload) == meta["parts"][kind], "PAYLOAD_ID")
            mapped = scan(payload, meta["files"][kind])
            if kind in ("runtime", role):
                check(
                    not set(k.casefold() for k in mapped).intersection(k.casefold() for k in files),
                    "PAYLOAD_COLLISION",
                )
                files.update(mapped)
        check(
            (
                {"python.exe", "python314.dll", "python314._pth", "pywintypes314.dll"}
                if runtime is not None
                else {"python.exe", "python312.dll", "python312._pth", "pywintypes312.dll"}
            )
            <= set(files),
            "MISSING_RUNTIME",
        )
        destination.mkdir()
        for kind in ("runtime", role):
            if kind == "runtime" and runtime is not None:
                embedded_files(runtime, destination)
            else:
                scan(z.read(kind + ".zip"), meta["files"][kind], destination)
        verify_files(destination, files)
    return meta
