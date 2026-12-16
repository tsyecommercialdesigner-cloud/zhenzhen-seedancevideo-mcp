import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_platform as ci  # noqa: E402
from ci_evidence import Record  # noqa: E402

pytestmark = pytest.mark.unit
SHA = "a" * 40
REPO = "test/project"


def fixtures() -> tuple[dict, dict]:
    run = dict(
        id=7,
        run_attempt=2,
        workflow_id=20,
        event="push",
        head_branch="main",
        head_sha=SHA,
        status="completed",
        conclusion="success",
        html_url="https://example.invalid",
        path=ci.BRANCH_WORKFLOW,
        repository=dict(full_name=REPO),
        head_repository=dict(full_name=REPO),
    )
    job = dict(
        id=9,
        name="quality",
        run_id=7,
        run_attempt=2,
        head_sha=SHA,
        status="completed",
        conclusion="success",
        steps=[
            dict(name=name, conclusion="success")
            for name in ("Run tier checks", "Record scope", "Upload evidence")
        ],
    )
    return run, job


@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "skipped",
        "ambiguous",
        "missing",
        "cancelled",
        "stale",
        "wrong_workflow",
        "foreign",
        "sha",
        "branch",
        "pr",
        "missing_step",
        "changed",
        "job_id",
        "no_page",
        "failed",
        "identity",
    ],
)
def test_exact_push(monkeypatch, case):
    run, job = fixtures()
    jobs = [job]
    if case == "skipped":
        job["steps"][0]["conclusion"] = "skipped"
    if case == "failed":
        job["conclusion"] = "failure"
    if case == "missing_step":
        job["steps"].pop()
    if case == "ambiguous":
        jobs.append(dict(job, id=12))
    if case == "missing":
        jobs.clear()
    if case == "stale":
        job["run_attempt"] = 1
    if case == "cancelled":
        run["conclusion"] = "cancelled"
    if case == "wrong_workflow":
        run["workflow_id"] = 98
    if case == "identity":
        run["path"] = "other.yml"
    if case == "foreign":
        run["head_repository"]["full_name"] = "another/repo"
    if case == "sha":
        run["head_sha"] = "c" * 40
    if case == "branch":
        run["head_branch"] = "dev"
    if case == "pr":
        run["event"] = "pull_request"
    if case == "job_id":
        job["run_id"] = 8
    calls = []

    def fake(path):
        calls.append(path)
        if "/workflows/" in path:
            return dict(id=20, path=ci.BRANCH_WORKFLOW)
        if "/jobs?" in path:
            assert "/7/attempts/2/" in path
            return dict(total_count=999 if case == "no_page" else len(jobs), jobs=jobs)
        if case == "changed" and len(calls) > 3:
            return dict(run, run_attempt=3)
        return run

    monkeypatch.setattr(ci, "api", fake)
    if case == "ok":
        assert ci.verified_push(REPO, 7, "main", SHA)["job_id"] == 9
    else:
        with pytest.raises(ValueError):
            ci.verified_push(REPO, 7, "main", SHA)


def test_paged_results(monkeypatch):
    first = [{"id": i} for i in range(100)]
    monkeypatch.setattr(ci, "api", lambda path: first if path.endswith("page=1") else [{"id": 101}])
    assert len(ci.pages("path?query=push")) == 101


@pytest.mark.parametrize("error", [None, RuntimeError, KeyboardInterrupt])
def test_safe_evidence(tmp_path, monkeypatch, error):
    for name in (
        "GITHUB_REPOSITORY",
        "GITHUB_WORKFLOW_REF",
        "GITHUB_WORKFLOW_SHA",
        "GITHUB_RUN_ID",
        "GITHUB_RUN_ATTEMPT",
        "RUNNER_OS",
        "RUNNER_ARCH",
        "ImageOS",
        "ImageVersion",
    ):
        monkeypatch.setenv(name, "sample")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setattr("ci_evidence.command", lambda *args: SHA)
    rec = Record("main", "push", "main", SHA, SHA)
    rec.identify(42)
    rec.data.update(scope="regular", reason="fixture", counts={"contract": {"executed": 1}})
    path = tmp_path / "record"

    def action():
        with rec.step("tests"):
            if error:
                raise error("PRIVATE_TEST_VALUE")

    if error:
        with pytest.raises(error):
            action()
    else:
        action()
    rec.save(path, int(bool(error)))
    doc = json.loads(path.read_text())
    assert doc["schema"] == 2 and doc["sha"] == doc["tree"] == SHA
    assert doc["job_id"] == 42 and doc["link"].endswith("/job/42")
    assert doc["exit_code"] == doc["steps"][0]["exit"] == int(bool(error))
    assert "PRIVATE_TEST_VALUE" not in (tmp_path / "summary").read_text()
