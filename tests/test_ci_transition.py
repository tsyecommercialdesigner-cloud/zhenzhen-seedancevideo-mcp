"""Migration rehearsals using fictitious rules, never a project token."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ci_transition import GateSnapshot, next_step  # noqa: E402

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("rollback", [False, True])
def test_no_gap_or_untrusted_transition(rollback):
    old, new = ("quality", "windows") if rollback else ("windows", "quality")
    state = GateSnapshot(
        frozenset([old]), frozenset([old]), frozenset([old]), True, True, True, True
    )

    def step(snapshot):
        return next_step(snapshot, rollback=rollback)

    assert step(state) == "verify-" + new
    assert step(replace(state, bound=frozenset())) == "stop"
    state = replace(state, proven=frozenset([old, new]))
    for flag in ("paused", "authorized", "reviews_preserved", "source_verified"):
        assert step(replace(state, **{flag: False})) == "stop"
    assert step(state) == "bind-" + new
    state = replace(state, bound=state.proven)
    assert step(state) == "retain-transition"
    state = replace(state, waiting=frozenset())
    assert step(state) == "retire-" + old
    assert step(replace(state, bound=frozenset([new]))) == "recheck-with-release-disabled"
