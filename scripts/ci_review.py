"""Maintenance inputs and protected, human-reviewed offline evidence."""

import hashlib
import re
import time
from pathlib import Path

import ci_network_evidence as net
from ci_platform import require

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "download": ("bootstrap.py", "maintenance_release.py"),
    "upgrade": ("maintenance.py", "cli.py", "verify_upgrade.py"),
    "recovery": ("recovery.py", "maintenance_state.py", "smoke.py"),
    "commands": ("toolchain.py", "tools.json"),
    "dependencies": (
        "uv.lock",
        "maintenance/uv.lock",
        "pyproject.toml",
        "maintenance/pyproject.toml",
    ),
    "tools": ("matrix.json",),
    "method": (
        "scripts/ci*.py",
        "scripts/release_control.py",
        ".github/workflows/release.yml",
        ".github/workflows/release-publish.yml",
        "scripts/accept_application.py",
        "scripts/ci/application.ps1",
        "scripts/ci/prepare_member.ps1",
        "scripts/ci/guest*.py",
    ),
}


def inputs(root, environment):
    require(
        set(environment) == {"environment", "certificates", "proxy", "tools"}
        and all(
            isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) for v in environment.values()
        ),
        "Missing trusted environment",
    )
    result = dict(environment)
    package = root / "maintenance/src/seedance_maintenance"
    covered = set()
    for name, patterns in FILES.items():
        pins = {}
        for pattern in patterns:
            matches = list(
                (root if "/" in pattern or name == "dependencies" else package).glob(pattern)
            )
            require(matches, "Missing risk input")
            for file in matches:
                pins[file.relative_to(root).as_posix()] = hashlib.sha256(
                    file.read_bytes()
                ).hexdigest()
                covered.add(file)
        result[name] = net.digest([environment.get(name), pins])
    # New maintenance modules cannot be silently classified as unrelated business code.
    other = {
        f.relative_to(root).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in package.rglob("*")
        if f.is_file() and f.suffix in (".py", ".json") and f not in covered
    }
    result["commands"] = net.digest([result["commands"], other])
    require(set(result) == set(net.INPUTS), "Incomplete input coverage")
    return result


def code_pin(root=ROOT):
    # Same checkout files on Windows and in the trusted control job.
    return net.digest(
        inputs(root, dict.fromkeys(("environment", "certificates", "proxy", "tools"), "0" * 64))
    )


def accepted(proof, matrix, report, strict, root=ROOT, now=None):
    """The protected control checkout supplies the review. Never read it from candidate assets."""
    path = root / "scripts/offline-review.json"
    require(path.is_file(), "Missing approved offline review")
    record = strict(path.read_bytes())
    try:
        return assess(record, proof, matrix, report["inputs"], root, now)
    except (KeyError, TypeError, AttributeError, IndexError):
        raise ValueError("Malformed offline review") from None


def assess(record, proof, matrix, pin, root=ROOT, now=None):
    now = int(time.time()) if now is None else now
    require(pin == code_pin(root), "Candidate maintenance inputs differ")
    current = inputs(root, record["conditions"])
    first = proof["version"] == "0.1.3"
    target = proof["tag"]
    require(
        record["target"] == target
        and record["risk_resolved"] is True
        and record["code_review"] == "passed"
        and record["repository"] == proof["repository"],
        "Unreviewed release",
    )
    test = record["test"]
    require(
        type(test["issued"]) is int
        and type(test["expires"]) is int
        and test["issued"] <= now < test["expires"]
        and test["method"] == "external-network-disconnected"
        and test["inputs"] == current
        and re.fullmatch("[0-9a-f]{40}", test["commit"])
        and re.fullmatch("[0-9a-f]{64}", test["evidence_sha256"]),
        "Missing, stale or mismatched offline test",
    )
    alerts = record["alerts"]
    require(
        isinstance(alerts, list)
        and set(alerts) <= {"incident", "egress", "gap", "policy", "recovery", "changed"},
        "Invalid risk triggers",
    )
    mode = record["mode"]
    require(mode in ("fresh", "reuse") and test["tag"].startswith("v"), "Invalid offline scope")
    if mode == "reuse":
        require(
            not first and not alerts and test["tag"] != target and record["unchanged"] is True,
            "Offline retest required",
        )
    else:
        require(test["tag"] == target, "Wrong offline target")
    # The evidence reference is vetted in the release PR. These checks do not attest the VM.
    cases = test["cases"]
    require(
        isinstance(cases, list) and len(cases) == len(matrix["sources"]), "Missing offline cases"
    )
    for case, source in zip(cases, matrix["sources"], strict=True):
        require(
            case["uv"] in (matrix["uv"]["minimum"], matrix["uv"]["maximum"]), "Unknown test tool"
        )
        net.equal(
            case,
            dict(
                source=source["sha"],
                uv=case["uv"],
                normal="passed",
                interrupted="passed",
                data="preserved",
                protocol="passed",
            ),
            "Offline case missing",
        )
    if first:
        net.equal(
            record["history"],
            dict(
                samples=net.HISTORY,
                old_outcome="unresolved",
                paths=dict.fromkeys(net.PATHS, "reviewed"),
            ),
            "Missing historic risk review",
        )
    for tool in ("etw", "wfp"):
        status = record[tool]
        require(
            status in ("not_required", "passed")
            and (status == "passed" or tool not in record["required"]),
            "Incomplete diagnostic",
        )
    require(
        isinstance(record["required"], list)
        and set(record["required"]) <= {"etw", "wfp"}
        and ("policy" not in alerts or record["required"]),
        "Missing mandatory review",
    )
    for tool in record["required"]:
        require(
            re.fullmatch("[0-9a-f]{64}", record["diagnostic_sha256"][tool]),
            "Missing diagnostic evidence",
        )
    # Bind the reviewed, sanitized source record itself, not a supplied success flag.
    net.equal(record["test_sha256"], net.digest(test), "Offline record drift")
    return net.digest(record)
