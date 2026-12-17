"""Read-only capability detection. Never infer support from a version prefix."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from packaging.version import Version

if TYPE_CHECKING:
    from scripts.ci_platform import require
else:
    from .ci_platform import require


MATRIX = json.loads(Path(__file__).with_name("matrix.json").read_bytes())
RULE = MATRIX["uv"]
CAPABILITIES = {
    "launcher": [
        ((), ("--from", "--no-index", "--find-links", "--offline", "--no-config", "--python"))
    ],
    "install": [
        (("sync",), ("--locked", "--no-dev", "--check", "--offline")),
        (("pip", "check"), ("--python",)),
    ],
}


def fingerprint(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def supported(version):
    return bool(
        re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", version)
        and Version(RULE["minimum"]) <= Version(version) <= Version(RULE["maximum"])
        and version not in RULE["exclude"]
    )


def invoke(path, *args):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("UV_", "PYTHON", "ZHENZHEN_", "GH_", "GITHUB_", "GIT_"))
    }
    return subprocess.check_output(
        [str(path), *args],
        cwd=path.parent,
        env=env,
        timeout=12,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
    ).decode("utf-8")


def inspect_tool(role, explicit=None):
    name = "uvx" if role == "launcher" else "uv"
    result = dict(
        role=role,
        required=MATRIX["roles"][role],
        status="unknown",
        minimum=RULE["minimum"],
        maximum=RULE["maximum"],
        action="use verified portable tools and retry",
        reason="missing or not executable",
    )
    try:
        raw = explicit or shutil.which(name + ".exe")
        if not raw or not Path(raw).is_absolute():
            return result
        path = Path(raw).resolve(strict=True)
        result["path"] = str(path)
        require(path.name.lower() == name + ".exe", "wrong executable")
        digest = fingerprint(path)
        match = re.fullmatch(
            name + r" ([0-9A-Za-z.+-]{1,40})(?: \([^\r\n]*\))?", invoke(path, "--version").strip()
        )
        if not match:
            return dict(result, reason="unrecognized version")
        result["version"] = match[1]
        if not supported(match[1]):
            return dict(result, status="reject", reason="outside validated range")
        for cmd, flags in CAPABILITIES["launcher" if name == "uvx" else "install"]:
            tokens = set(re.findall(r"--[\w-]+", invoke(path, *cmd, "--help")))
            missing = set(flags) - tokens
            if missing:
                return dict(result, status="reject", reason="missing " + ",".join(sorted(missing)))
        require(fingerprint(path) == digest, "executable drift")
        return dict(
            result,
            status="pass",
            reason="capabilities present",
            sha256=digest,
            action="verify offline environment" if name == "uvx" else "lock rehearsal pending",
        )
    except (ValueError, OSError, subprocess.SubprocessError):
        return result
