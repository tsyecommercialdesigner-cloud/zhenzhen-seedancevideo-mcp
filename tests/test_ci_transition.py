"""Migration rehearsals using fictitious rules, never a project token."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ci_transition import GateSnapshot, next_step  # noqa: E402

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("target", ["dev", "main"])
@pytest.mark.parametrize("rollback", [False, True])
def test_no_gap_or_untrusted_transition(rollback, target):
    old, new = (
        ("quality", "main-contract-integration")
        if target == "main"
        else ("integration-dev", "dev-unit-component")
    )
    if rollback:
        old, new = new, old
    state = GateSnapshot(
        frozenset([old]), frozenset([old]), frozenset([old]), True, True, True, True, target
    )

    def step(snapshot):
        return next_step(snapshot, rollback=rollback)

    assert step(state) == "verify-" + new
    assert step(replace(state, bound=frozenset())) == "stop"
    state = replace(state, proven=frozenset([old, new]))
    for flag in (
        "paused",
        "authorized",
        "reviews_preserved",
        "source_verified",
        "dependency_ready",
        "blocked",
    ):
        assert step(replace(state, **{flag: False})) == "stop"
    assert step(state) == "bind-" + new
    state = replace(state, bound=state.proven)
    assert step(state) == "retain-transition"
    for pending in ({new}, {old, new}):
        assert step(replace(state, waiting=frozenset(pending))) == "retain-transition"
    assert (
        step(replace(state, bound=frozenset({"other"}), proven=frozenset({"other", new}))) == "stop"
    )
    state = replace(state, waiting=frozenset())
    assert step(state) == "retire-" + old
    assert step(replace(state, bound=frozenset([new]))) == "recheck-with-release-disabled"


@pytest.mark.parametrize("stage", ["legacy", "transition", "final"])
def test_windows(stage):
    import yaml
    from ci_transition import transition

    root = Path(__file__).resolve().parents[1]
    final = (root / ".github/workflows/pr-checks.yml").read_text()
    if stage == "final" and "legacy:" in final:
        # While the transitional file is active, the final file is preserved separately.
        final = (root / "scripts/ci_final.yml").read_text()
    raw = {
        "legacy": (root / "scripts/ci_legacy.yml").read_text(),
        "transition": transition(),
        "final": final,
    }[stage]
    spec = yaml.load(raw, Loader=yaml.BaseLoader)
    assert ("push" in spec["on"]) == (stage != "final")
    if stage != "final":
        assert spec["on"]["push"] == {"branches": ["dev", "main"]}
        assert "integration-dev" in raw and "quality" in raw
    if stage != "legacy":
        for e in ("pull_request", "merge_group"):
            assert spec["on"][e]["branches"] == ["dev", "main"]
            assert "paths" not in spec["on"][e]
        assert "dev-unit-component" in raw and "main-contract-integration" in raw
        assert set(spec["permissions"].values()) == {"read"}
        assert "pull_request" in spec["concurrency"]["cancel-in-progress"]
    if stage == "transition":
        assert len(spec["jobs"]) == 2 and "transition-only" in raw
        assert "ci_legacy.py" in raw


def test_missing_proof():
    state = GateSnapshot(
        frozenset({"quality"}),
        frozenset({"quality"}),
        frozenset(),
        True,
        True,
        True,
        True,
        evidence_ready=False,
    )
    assert next_step(state) == "stop"


def test_dev_first_binding():
    state = GateSnapshot(
        frozenset(),
        frozenset({"dev-unit-component"}),
        frozenset(),
        True,
        True,
        True,
        True,
        target="dev",
        confirmed_no_old_binding=True,
    )
    assert next_step(state) == "bind-dev-unit-component"
    assert next_step(replace(state, paused=False)) == "stop"
    assert next_step(state, rollback=True) == "stop"
