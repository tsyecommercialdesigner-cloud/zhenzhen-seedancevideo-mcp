"""Check the workflow contract and actual promotion order with synthetic events."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ci_legacy as branch  # noqa: E402

pytestmark = pytest.mark.unit
SHA = "a" * 40
BASE = "b" * 40
SOURCE = "c" * 40
REPO = "test/project"


def test_branch_routes():
    workflow = (ROOT / "scripts/ci_legacy.yml").read_text()
    spec = yaml.load(workflow, Loader=yaml.BaseLoader)
    assert set(spec["on"]) == {"push", "pull_request", "merge_group"}
    for event, rule in spec["on"].items():
        assert rule["branches"] == (["dev", "main"] if event == "push" else ["main"])
        assert not set(rule) - {"branches", "types"}
    assert spec["permissions"] == {"contents": "read", "actions": "read", "pull-requests": "read"}
    (job,) = spec["jobs"].values()
    assert "refs/heads/dev" in job["name"] and "'integration-dev' || 'quality'" in job["name"]
    assert job["runs-on"].startswith("windows")
    assert all(re.search("@[a-f0-9]{40}$", s["uses"]) for s in job["steps"] if "uses" in s)
    for old in (
        "candidate_run",
        "ci_reuse",
        "windows-candidate",
        "ci_backfill",
        "workflow_dispatch",
    ):
        assert old not in workflow
    assert "github.event.pull_request.number || github.run_id" in spec["concurrency"]["group"]
    assert "github.event_name == 'pull_request'" in spec["concurrency"]["cancel-in-progress"]


def pr() -> dict:
    return dict(
        number=1,
        state="open",
        draft=False,
        merge_commit_sha=SHA,
        base=dict(ref="main", sha=BASE, repo=dict(full_name=REPO)),
        head=dict(ref="dev", sha=SOURCE, repo=dict(full_name=REPO)),
    )


@pytest.mark.parametrize("event", ["dev", "main", "pull_request", "merge_group"])
def test_binding(event):
    if event in ("dev", "main"):
        payload = dict(ref=f"refs/heads/{event}", before=BASE, after=SHA)
        event = "push"
    elif event == "pull_request":
        payload = dict(pull_request=pr(), body="release")
    else:
        payload = dict(merge_group=dict(head_sha=SHA, base_sha=BASE, base_ref="refs/heads/main"))
    r = branch.plan(event, payload, SHA, SHA)
    assert r.data["baseline"] == BASE and r.data["tier"] in ("dev", "main")
    with pytest.raises(ValueError):
        branch.plan(event, payload, SHA, BASE)


@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "timeout",
        "missing",
        "mixed",
        "stale",
        "replaced",
        "foreign",
        "failure",
        "queue",
        "unknown_queue",
        "wrong_member",
    ],
)
def test_candidacy(monkeypatch, case):
    event = "merge_group" if case in ("queue", "unknown_queue", "wrong_member") else "pull_request"
    payload = dict(
        number=1,
        pull_request=pr(),
        merge_group=dict(
            head_ref="refs/heads/gh-readonly-queue/main/pr-1",
            base_ref="refs/heads/main",
            base_sha=BASE,
            head_sha=SHA,
        ),
    )
    rec = branch.plan(event, payload, SHA, SHA)
    rec.data.update(repository=REPO, sha=SHA)
    calls = []
    monkeypatch.setattr(branch, "inputs", lambda: {})

    def check(*a, **kw):
        calls.append("layer")
        return int(case == "failure")

    monkeypatch.setattr(branch, "branch_check", check)

    def api(path):
        if "git/ref" in path:
            return {"object": {"sha": SHA}}
        fresh = pr()
        if case == "foreign" or (case == "wrong_member" and path.endswith("/2")):
            fresh["head"]["repo"]["full_name"] = "foreign/project"
        if case == "replaced" and "verified" in calls:
            fresh["merge_commit_sha"] = BASE
        return fresh

    def listing(path, *a):
        if path.endswith("/pulls"):
            return [] if case == "unknown_queue" else [{"number": 1}, {"number": 2}]
        pytest.fail("unexpected push lookup")

    def history(args, **kwargs):
        assert args == ["git", "rev-list", "--first-parent", "--reverse", f"{BASE}..{SOURCE}"]
        return "" if case == "missing" else SOURCE

    def verified(repo, target, commit):
        assert (repo, target, commit) == (REPO, "dev", SOURCE)
        calls.append("verified")
        if case == "timeout":
            raise TimeoutError()
        if case == "stale":
            raise ValueError("Run changed")
        return dict(landings=[BASE if case == "mixed" else SOURCE], report_sha256="d" * 64)

    monkeypatch.setattr(branch.subprocess, "check_output", history)
    monkeypatch.setattr(branch.ci, "verified_merge", verified)
    monkeypatch.setattr(branch.ci, "api", api)
    monkeypatch.setattr(branch.ci, "pages", listing)
    monkeypatch.setattr(branch.ci, "verified_push", lambda *a: pytest.fail("push dependency"))
    monkeypatch.setattr(branch.subprocess, "run", lambda *a, **kw: None)
    if case in ("ok", "queue"):
        branch.execute(rec, payload)
        assert calls == ["layer", "verified"]
        assert rec.data["integration"] == ["d" * 64]
    else:
        with pytest.raises((ValueError, TimeoutError, subprocess.CalledProcessError)):
            branch.execute(rec, payload)
        assert calls[0] == "layer" and rec.data["steps"][-1]["exit"] != 0


@pytest.mark.parametrize("association", [True, False])
def test_independent_actual_push(monkeypatch, association):
    calls = []
    monkeypatch.setattr(branch, "inputs", lambda: {})
    monkeypatch.setattr(
        branch, "branch_check", lambda *a, **kw: calls.append(kw["associated"]) or 0
    )

    def compare(*args):
        if not association:
            raise ValueError()
        return {"changed": []}

    monkeypatch.setattr(branch, "comparison", compare)
    for _ in range(2):
        rec = branch.plan("push", dict(ref="refs/heads/main", after=SHA), SHA, SHA)
        rec.data.update(repository=REPO, sha=SHA, cache_hit=True)
        branch.execute(rec, {})
    assert calls == [association, association]


def test_record_error_never_replaces_failure(monkeypatch, tmp_path):
    r = branch.Record("main", "push", "main", BASE, SHA)
    with pytest.raises(KeyboardInterrupt), r.persist(tmp_path):
        raise KeyboardInterrupt
    with pytest.raises(OSError), r.persist(tmp_path):
        pass
    with r.persist(tmp_path / "ok"):
        pass
    assert json.loads((tmp_path / "ok").read_text())["exit_code"] == 0


@pytest.mark.parametrize("altered", [True, False])
def test_compare_actual_push_inputs(monkeypatch, altered):
    import io
    import zipfile

    data = dict(
        inputs={"uv.lock": BASE, "pyproject.toml": SHA, "scripts": BASE},
        tree=SHA,
        python="3.12.14",
        uv="uv 0.12.9",
        image_version="Windows",
    )
    prior = dict(
        data,
        schema=2,
        source=SOURCE,
        repository=REPO,
        job_id=8,
        event="pull_request",
        target="main",
        exit_code=0,
        attempt=1,
        run_id=71,
        sha=BASE,
    )
    if altered:
        prior.update(tree=BASE, uv="other", inputs={name: SOURCE for name in data["inputs"]})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("evidence.json", json.dumps(prior))

    def pages(path, *args):
        if path.endswith("/artifacts"):
            return [
                dict(id=92, name="checks-71-1", expired=False, size_in_bytes=len(buffer.getvalue()))
            ]
        return [
            dict(
                id=71,
                head_sha=SOURCE,
                run_attempt=1,
                conclusion="success",
                path=branch.ci.BRANCH_WORKFLOW,
                head_repository=dict(full_name=REPO),
            )
        ]

    monkeypatch.setattr(branch.ci, "pages", pages)
    monkeypatch.setattr(branch.ci, "merged_source", lambda *a: SOURCE)
    monkeypatch.setattr(branch.ci, "job_for", lambda *a: dict(id=8, conclusion="success"))
    monkeypatch.setattr(branch.subprocess, "check_output", lambda *a, **kw: buffer.getvalue())
    report = branch.comparison(REPO, SHA, data)
    assert report["candidate"] == BASE
    assert report["changed"] == (
        ["uv.lock", "pyproject.toml", "scripts", "tree", "uv"] if altered else []
    )


def test_contract_failure_fix_and_merge(monkeypatch):
    rows = []
    monkeypatch.setattr(branch, "inputs", lambda: {})
    monkeypatch.setattr(branch, "comparison", lambda *a: {"changed": []})
    monkeypatch.setattr(branch, "promote", lambda *a: ["dev integration"])

    def check(tier, base, sha, **kw):
        rows.append((tier, sha))
        return int(sha == BASE)

    monkeypatch.setattr(branch, "branch_check", check)
    for revision in (BASE, SHA):
        payload = dict(number=1, pull_request=pr())
        rec = branch.plan("pull_request", payload, revision, revision)
        rec.data.update(repository=REPO, sha=revision)
        if revision == BASE:
            with pytest.raises(subprocess.CalledProcessError):
                branch.execute(rec, payload)
            assert "integration" not in rec.data
        else:
            branch.execute(rec, payload)
            assert rec.data["integration"]
    actual = "d" * 40
    rec = branch.plan(
        "push", dict(ref="refs/heads/main", before=BASE, after=actual), actual, actual
    )
    rec.data.update(repository=REPO, sha=actual)
    branch.execute(rec, {})
    assert rows == [("main", BASE), ("main", SHA), ("main", actual)]
