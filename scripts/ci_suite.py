"""Strict pytest collection and execution accounting for the shared CI entry point."""

from collections import Counter
from dataclasses import dataclass, field

import pytest

LAYERS = {"dev": {"unit", "component"}, "main": {"contract", "integration"}}
LAYERS["release"] = LAYERS["dev"] | LAYERS["main"] | {"release_only"}
SCENARIOS = {"stress", "concurrency", "recovery", "large_file", "compatibility"}


@dataclass
class Suite:
    tier: str
    docs: bool = False
    counts: dict[str, Counter] = field(default_factory=dict)
    selected: dict[str, tuple[str, set[str]]] = field(default_factory=dict)
    executed: set[str] = field(default_factory=set)
    covered: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    failed: set[str] = field(default_factory=set)

    @pytest.hookimpl(tryfirst=True)
    def pytest_collection_modifyitems(self, config, items):
        keep, drop = [], []
        for item in items:
            marks = [m.name for m in item.iter_markers()]
            groups = [name for name in marks if name in LAYERS["release"]]
            if len(groups) != 1:
                raise pytest.UsageError(f"Expected one CI group: {item.nodeid} ({groups})")
            group = groups[0]
            stats = self.counts.setdefault(group, Counter())
            stats["discovered"] += 1
            if group not in LAYERS[self.tier] or (
                self.docs and self.tier != "release" and "documentation" not in marks
            ):
                drop.append(item)
                continue
            if item.nodeid in self.selected:
                raise pytest.UsageError("Duplicate selection")
            stats["selected"] += 1
            self.selected[item.nodeid] = group, SCENARIOS.intersection(marks)
            keep.append(item)
        if self.docs and not LAYERS[self.tier].issubset({x[0] for x in self.selected.values()}):
            self.docs = False
            self.selected.clear()
            self.counts.clear()
            return self.pytest_collection_modifyitems(config, items)
        items[:] = keep
        config.hook.pytest_deselected(items=drop)

    def pytest_runtest_logreport(self, report):
        node = report.nodeid
        group, scenarios = self.selected[node]
        if report.when == "call":
            if node in self.executed:
                self.errors.append("Duplicate execution: " + node)
            self.counts[group]["executed"] += 1
            self.executed.add(node)
            if report.passed:
                self.counts[group]["passed"] += 1
                self.covered.update(scenarios)
        if report.skipped:
            self.counts[group]["skipped"] += 1
            self.errors.append(f"Required test skipped: {node}")
        if report.failed and node not in self.failed:
            self.failed.add(node)
            self.counts[group]["failed"] += 1

    def pytest_sessionfinish(self, session, exitstatus):
        for group in sorted(LAYERS[self.tier]):
            if not self.counts.get(group, {}).get("executed"):
                self.errors.append(f"No executed tests for {group}")
        missing = self.selected.keys() - self.executed
        if missing:
            self.errors.append(f"Missing {len(missing)} selected tests")
        if self.tier == "release" and SCENARIOS - self.covered:
            self.errors.append(f"Missing release coverage: {sorted(SCENARIOS - self.covered)}")
        for group in LAYERS[self.tier]:
            counts = self.counts.get(group, {})
            if counts.get("passed", 0) != counts.get("selected", 0):
                self.errors.append(f"Incomplete category: {group}")
        if (self.errors or self.failed) and not exitstatus:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED

    def summary(self):
        keys = ("discovered", "selected", "executed", "passed", "skipped", "failed")
        return {k: {name: v[name] for name in keys} for k, v in self.counts.items()}
