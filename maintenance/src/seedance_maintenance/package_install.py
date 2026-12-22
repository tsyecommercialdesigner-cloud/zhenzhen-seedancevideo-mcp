"""Install a verified Windows application without using Git, uv or a package index."""

import io
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING
from zipfile import ZipFile

from . import application as app
from . import bootstrap as trust
from . import maintenance_state as state

if TYPE_CHECKING:
    from zhenzhen_seedance_video.ownership import StableLock
    from zhenzhen_seedance_video.windows_security import protect_directory
else:
    from .ownership import StableLock
    from .windows_security import protect_directory


def official(folder: Path, tag: str, commit: str, expected: str):
    """Recheck the public evidence locally even after system bootstrap."""
    state.absolute(folder)

    def read(name, limit=4000000):
        path = state.absolute(folder / name)
        trust.check(path.is_file() and 0 < path.stat().st_size <= limit, "MATERIAL_SIZE")
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
        trust.check(len(data) <= limit, "MATERIAL_SIZE")
        return data

    expected = expected.lower()
    raw = read("notice.json")
    trust.check(trust.hexid(expected, 64) and trust.digest(raw) == expected, "UNTRUSTED_NOTICE")
    notice = trust.strict(raw)
    evidence = read(trust.PROOF)
    proof = trust.strict(evidence)
    trust.validate_proof(proof, tag, commit)
    name = f"seedance-maintenance-{proof['version']}-win_amd64.zip"
    data = read(name, app.LIMIT)
    trust.validate_public(
        proof,
        notice,
        app.pin(evidence),
        app.pin(data),
        read(trust.SUMS),
        trust.digest(Path(trust.__file__).read_bytes()),
    )
    with ZipFile(io.BytesIO(data)) as z:
        trust.layout(z)
        meta = trust.strict(z.read("application.json"))
        trust.check(
            meta["version"] == proof["version"]
            and meta["commit"] == commit
            and meta["identities"]["service"]["wheel"]
            == proof["files"][f"zhenzhen_seedancevideo_mcp-{proof['version']}-py3-none-any.whl"][
                "sha256"
            ]
            and trust.digest(z.read("matrix.json")) == proof["matrix_sha256"],
            "MIXED_APPLICATION",
        )
        app.check_bundle(z, meta)
        app.verify_files(Path(sys.prefix), meta["files"]["runtime"] | meta["files"]["tool"])
    if meta["format"] == app.V2:
        runtime = read(app.RUNTIME, app.OFFICIAL["size"])
        original, installed = app.embedded_files(runtime)
        trust.check(
            original == meta["original"]
            and installed == meta["files"]["runtime"]
            and sys.version_info[:3] == (3, 14, 11),
            "RUNTIME_FILES",
        )
        return data, proof["files"][name], meta, runtime
    return data, proof["files"][name], meta


def verify_installation(root: Path, meta: dict, receipt_required=True):
    receipt = state.absolute(root / "application.json")
    if receipt_required:
        trust.check(
            receipt.is_file() and trust.strict(receipt.read_bytes()) == meta, "RECEIPT_CHANGED"
        )
    else:
        trust.check(not receipt.exists(), "EXISTING_RECEIPT")
    executable = root / "app" / "python.exe"
    app.verify_files(executable.parent, meta["files"]["runtime"] | meta["files"]["service"])


def probe(root: Path, meta: dict, receipt_required=True):
    verify_installation(root, meta, receipt_required)
    executable = root / "app/python.exe"

    def call(module, *args):
        result = subprocess.run(
            [executable, "-I", "-B", "-m", module, *args],
            cwd=root.parent,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=160,
            text=True,
        )
        trust.check(result.returncode == 0, "APPLICATION_CHECK")
        return result.stdout.strip()

    trust.check(call("zhenzhen_seedance_video", "--version") == meta["version"], "WRONG_VERSION")
    trust.check(call("zhenzhen_seedance_video.protocol_probe").endswith(" local=ok"), "PROTOCOL")


def empty_target(target: Path, shared: Path):
    state.absolute(target)
    state.absolute(shared)
    trust.check(
        not state.overlap(target, shared)
        and not state.overlap(target, state.home())
        and not state.overlap(target, Path(sys.prefix)),
        "OVERLAP",
    )
    trust.check(
        not target.exists() or (target.is_dir() and not any(target.iterdir())),
        "EXISTING_INSTALLATION",
    )
    trust.check(
        not shared.exists()
        or all(
            p.name == "runtime"
            and p.is_dir()
            and all(x.name in {"owner.lock", "startup.lock"} for x in state.absolute(p).iterdir())
            for p in shared.iterdir()
        ),
        "EXISTING_SHARED_STATE",
    )


def install(data: bytes, trusted: dict, meta: dict, target: Path, runtime=None):
    trust.check(
        sys.platform == "win32" and platform.machine().lower() == "amd64" and sys.maxsize > 2**32,
        "PLATFORM",
    )
    shared = state.absolute(os.environ["LOCALAPPDATA"]) / "ZhenzhenSeedanceVideo"
    empty_target(target, shared)
    target.parent.mkdir(parents=True, exist_ok=True)
    required = sum(f["size"] for k in ("runtime", "service") for f in meta["files"][k].values())
    trust.check(
        shutil.disk_usage(target.parent).free >= 2 * required
        and shutil.disk_usage(tempfile.gettempdir()).free >= required,
        "SPACE",
    )
    with ExitStack() as stack:
        # A new install may not take ownership of a pre-existing business instance.
        stack.enter_context(StableLock(shared / "runtime", "startup.lock"))
        stack.enter_context(StableLock(shared / "runtime", "owner.lock"))
        stage = Path(tempfile.mkdtemp(dir=target.parent, prefix=".application-"))
        try:
            protect_directory(stage)
            actual = app.expand(data, trusted, stage / "app", "service", meta["commit"], runtime)
            trust.check(actual == meta, "MIXED_APPLICATION")
            with ZipFile(io.BytesIO(data)) as bundle:
                receipt = bundle.read("application.json")
            trust.check(trust.strict(receipt) == meta, "MIXED_APPLICATION")
            probe(stage, meta, False)
            trust.check(
                not any(p.name != "runtime" for p in shared.iterdir()), "EXISTING_SHARED_STATE"
            )
            state.absolute(target)
            if target.exists():
                trust.check(not any(target.iterdir()), "EXISTING_INSTALLATION")
            else:
                target.mkdir()
            image = stage / "app"
            installed = target / "app"
            identity = image.stat().st_ino
            image.rename(installed)
            try:
                probe(target, meta, False)
                verify_installation(target, meta, False)
                pending = stage / "receipt.tmp"
                with pending.open("xb") as stream:
                    stream.write(receipt)
                pending.rename(target / "application.json")
            except BaseException:
                # Only retract the unchanged directory we moved. Never remove a replacement.
                if installed.exists() and installed.lstat().st_ino == identity:
                    app.verify_files(installed, meta["files"]["runtime"] | meta["files"]["service"])
                    installed.rename(image)
                raise
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    return dict(
        root=str(target),
        version=meta["version"],
        commit=meta["commit"],
        config=str(target / ".env"),
        host="unverified",
        provider="unverified",
    )
