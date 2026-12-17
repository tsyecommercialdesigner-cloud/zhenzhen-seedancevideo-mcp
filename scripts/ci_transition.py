"""Read-only rehearsal for the protection checklist. No platform configuration writes."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GateSnapshot:
    bound: frozenset[str]
    proven: frozenset[str]
    waiting: frozenset[str]
    paused: bool
    authorized: bool
    reviews_preserved: bool
    source_verified: bool
    target: str = "main"
    evidence_ready: bool = True
    blocked: bool = True
    dependency_ready: bool = True
    confirmed_no_old_binding: bool = False


def next_step(state: GateSnapshot, *, rollback: bool = False) -> str:
    """Only recommend removal after a fresh snapshot proves both bindings work."""
    from ci_platform import GATES

    if state.target not in GATES or not state.dependency_ready:
        return "stop"
    old, new = ("integration-dev" if state.target == "dev" else "quality"), GATES[state.target]
    if rollback:
        old, new = new, old
    if not state.blocked or (not rollback and not state.evidence_ready):
        return "stop"
    initial = (
        state.confirmed_no_old_binding
        and state.target == "dev"
        and not state.bound
        and not rollback
    )
    if (
        not state.reviews_preserved
        or not state.source_verified
        or (not initial and not state.bound & state.proven & {old, new})
    ):
        return "stop"
    if new not in state.proven:
        return "verify-" + new
    if not state.paused or not state.authorized:
        return "stop"
    if new not in state.bound:
        return "bind-" + new
    if state.waiting & {old, new}:
        return "retain-transition"
    if old in state.bound:
        return "retire-" + old
    return "recheck-with-release-disabled"


def transition():
    """Render only. Never edit branches, rules or the checkout."""
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parents[1]
    path = root / ".github/workflows/pr-checks.yml"
    current = yaml.safe_load(path.read_text("utf8"))
    legacy = yaml.safe_load((root / "scripts/ci_legacy.yml").read_text("utf8"))
    # PyYAML resolves unquoted on to True.
    key = True if True in current else "on"
    if "legacy" in current["jobs"]:
        return path.read_text("utf8")
    current[key]["push"] = legacy[True]["push"]
    job = legacy["jobs"]["checks"]
    job["if"] = (
        "github.event_name == 'push' || github.base_ref == 'main' || "
        "github.event.merge_group.base_ref == 'refs/heads/main'"
    )
    job["name"] = job["name"].replace(
        "|| 'quality'",
        "|| (github.event_name == 'push' || "
        "github.base_ref == 'main' || github.event.merge_group.base_ref == 'refs/heads/main')"
        " && 'quality' || 'legacy-unused'",
    )
    current["jobs"]["legacy"] = job
    checks = current["jobs"]["checks"]
    checks["if"] = "github.event_name != 'push' && (" + checks["if"] + ")"
    checks["name"] = checks["name"].replace(
        "github.event.action == 'edited'",
        "github.event_name == 'push' && 'transition-only' || github.event.action == 'edited'",
    )
    current["on"] = current.pop(key)
    return yaml.safe_dump(current, sort_keys=False, width=1000)


if __name__ == "__main__":
    print(transition())
