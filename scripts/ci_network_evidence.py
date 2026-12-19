"""Trusted control-side evaluation of scoped observations; no candidate imports."""

import hashlib
import json

from ci_operations import sequence
from ci_platform import require

INPUTS = (
    "download",
    "upgrade",
    "recovery",
    "commands",
    "dependencies",
    "tools",
    "proxy",
    "certificates",
    "environment",
    "method",
)
HISTORY = {
    "50274373868": "unattributed",
    "50417337564": "uv-sendmsg",
    "50445194369": "python-sendmsg-unmatched",
}
PATHS = ("uv-sync", "uv-rebuild", "python-bootstrap", "python-verify", "python-probe")
NEGATIVE = (
    "rest-denied",
    "graphql-denied",
    "retry",
    "redirect",
    "quota",
    "credentials",
    "missing-asset",
    "bad-digest",
    "cross-origin",
)
DATA = (
    "source",
    "dependencies",
    "entry",
    "protocol",
    "tools",
    "env",
    "permissions",
    "binding",
    "database",
    "materials",
    "artifacts",
    "duplicate",
    "new-data",
)


def equal(actual, expected, error):
    # Equality in Python alone would silently accept False and 0.0 for zero.
    require(
        json.dumps(actual, sort_keys=True, allow_nan=False)
        == json.dumps(expected, sort_keys=True, allow_nan=False),
        error,
    )


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def binding(proof):
    return dict(
        repository=proof["repository"],
        revision=proof["sha"],
        controller=proof["workflow_sha"],
        run=proof["run_id"],
        attempt=proof["attempt"],
        build=proof["regression_job"],
        candidate="candidate",
        packages=proof["artifact_id"],
        matrix=proof["matrix_sha256"],
        proof=digest(proof),
    )


class ObservationFailure(ValueError):
    def __init__(self, stage, reason, counts, index=None):
        self.stage = stage
        self.reason = reason
        self.counts = counts
        self.index = index
        super().__init__(
            "Prohibited observation" if reason == "failed" else "Incomplete observation"
        )


def check_counts(record, stage, index=None):
    values = {}
    for k in ("rest", "graphql", "offline"):
        v = record.get(k)
        values[k] = v if type(v) is int and v >= 0 else None
    if any(values.values()) or None in values.values():
        raise ObservationFailure(
            stage, "failed" if any(values.values()) else "unknown", values, index
        )


def diagnostic(group, stage, reason) -> dict:
    """Only control-derived ordinals and static categories may leave the observer."""
    require(
        type(group) is int
        and 1 <= group <= 6
        and stage
        in ("tools", "launch", "isolation", "preservation", "history", "review", "observer")
        and reason in ("unknown", "failed", "missing", "not_run", "conflict"),
        "Unknown diagnostic",
    )
    return dict(
        group=group,
        stage=stage,
        reason=reason,
        rest=None,
        graphql=None,
        offline=None,
        next_check="repeat_control" if stage == "isolation" else "inspect_scoped_observations",
    )


def mode(tool):
    return "rate_limited" if tool == "0.12.8" else "unavailable"


def verify_group(group, row):
    tool = row["tool"]
    expected = sequence(tool)
    operations = group["operations"]
    require(
        isinstance(operations, list) and len(operations) == len(expected), "Incomplete operations"
    )
    intervals = []
    for i, (op, label) in enumerate(zip(operations, expected, strict=True)):
        role, _, outcome = label.partition(":")
        check_counts(op, "launch", i)
        links = op["connections"]
        assets = op["assets"]
        require(
            type(links) is int
            and links >= 0
            and (links > 0 if role == "setup" else role == "upgrade" or not links),
            "Unapproved forwarding",
        )
        require(
            type(assets) is int
            and (
                assets >= 3
                if role == "bootstrap"
                else assets >= 2
                if role == "upgrade"
                else assets == 0
            ),
            "Unobserved fixed assets",
        )
        equal(
            op,
            dict(
                index=i,
                role=role,
                started=True,
                outcome=outcome or "ok",
                connections=links,
                assets=assets,
                phase="offline" if role == "rollback" else "online",
                rest=0,
                graphql=0,
                offline=0,
            ),
            "Missing or mixed operation",
        )
        if role == "rollback" and not outcome:
            intervals.append(
                dict(
                    start=4 if i == 4 else i - 1,
                    end=i if i == 4 else i + 1,
                    forwarding=False,
                    restored=row["source"],
                    kind="functional",
                )
            )
    check_counts(group["resources"], "launch")
    equal(
        group,
        dict(
            case=digest(row),
            resources=dict(
                rest=0,
                graphql=0,
                offline=0,
                uv=tool,
                python="3.12.14",
                origin="portable" if tool == "0.12.8" else "runner",
            ),
            fault=dict(rest=mode(tool), graphql=mode(tool)),
            operations=operations,
            intervals=intervals,
            checks=dict.fromkeys(DATA, True),
        ),
        "Missing or mixed group",
    )


def validate(report, proof, expected):
    try:
        require(isinstance(report, dict), "Versioned evidence required")
        equal(
            sorted(report),
            sorted(["schema", "binding", "rows", "groups", "controls", "coverage", "inputs"]),
            "Report fields",
        )
        equal(report["schema"], 3, "Unknown schema")
        equal(report["coverage"], "functional_application_and_commands", "Wrong coverage")
        equal(report["binding"], binding(proof), "Mixed batch")
        equal(report["rows"], expected, "Incomplete roundtrips")
        equal(report["controls"], dict.fromkeys(NEGATIVE, "verified"), "Missing controls")
        groups = report["groups"]
        require(
            isinstance(groups, list)
            and len(groups) == len(expected) == 6
            and len({(r["source"], r["tool"]) for r in expected}) == 6,
            "Missing groups",
        )
        for group, row in zip(groups, expected, strict=True):
            verify_group(group, row)
    except (KeyError, TypeError, IndexError, AttributeError):
        raise ValueError("Malformed functional evidence") from None
