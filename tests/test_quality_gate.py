"""Project-specific PR gate contract, independent of the publication workflow."""

import json
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.component
ROOT = Path(__file__).resolve().parents[1]


def test_quality_workflow_and_rulesets():
    directory = ROOT / ".github"
    ci = yaml.safe_load((directory / "workflows/ci.yml").read_text(encoding="utf8"))
    pr_workflows = {
        path.name
        for path in (directory / "workflows").glob("*.y*ml")
        if "pull_request" in yaml.load(path.read_bytes(), Loader=yaml.BaseLoader)["on"]
    }
    assert pr_workflows == {"ci.yml"}
    assert set(ci[True]) == {"pull_request"}
    assert ci[True]["pull_request"]["branches"] == ["dev", "main"]
    assert list(ci["jobs"]) == ["gate"]
    assert ci["jobs"]["gate"]["name"] == "quality"
    assert "Run selected PR tests" in [s.get("name") for s in ci["jobs"]["gate"]["steps"]]
    for branch in ("dev", "main"):
        rule = json.loads((directory / f"rulesets/{branch}.json").read_bytes())
        assert rule["conditions"]["ref_name"] == {
            "include": [f"refs/heads/{branch}"],
            "exclude": [],
        }
        assert rule["bypass_actors"] == [] and rule["enforcement"] == "active"
        rules = {r["type"]: r.get("parameters") for r in rule["rules"]}
        assert {"deletion", "non_fast_forward"} <= rules.keys()
        assert rules["required_status_checks"]["strict_required_status_checks_policy"]
        assert rules["required_status_checks"]["required_status_checks"] == [
            {"context": "quality", "integration_id": 15368}
        ]
        if branch == "main":
            assert rules["pull_request"]["allowed_merge_methods"] == ["merge"]
    for layer in ("dev", "main"):
        entry = (ROOT / f"scripts/ci/{layer}.ps1").read_text(encoding="utf8")
        assert "_NOT_CONFIGURED" not in entry
        assert f"scripts/ci_check.py {layer} --junit" in entry
