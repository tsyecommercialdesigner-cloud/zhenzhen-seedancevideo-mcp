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


def next_step(state: GateSnapshot, *, rollback: bool = False) -> str:
    """Only recommend removal after a fresh snapshot proves both bindings work."""
    old, new = ("quality", "windows") if rollback else ("windows", "quality")
    if not state.reviews_preserved or not state.source_verified or not state.bound & state.proven:
        return "stop"
    if new not in state.proven:
        return "verify-" + new
    if not state.paused or not state.authorized:
        return "stop"
    if new not in state.bound:
        return "bind-" + new
    if old in state.waiting:
        return "retain-transition"
    if old in state.bound:
        return "retire-" + old
    return "recheck-with-release-disabled"
