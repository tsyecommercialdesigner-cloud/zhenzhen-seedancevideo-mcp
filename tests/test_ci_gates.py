"""Exercise both PR layers and the read-only landing verifier without network."""

import base64
import hashlib
import io
import json
import sys
import zipfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_branch as gate
import ci_platform as ci

pytestmark = pytest.mark.component
A, B, C, D, E = (x * 40 for x in "abcde")
R = ci.OFFICIAL
repo = {"full_name": R}


def pull(target="main", ref="dev", number=7, source=B) -> dict:
    return dict(
        id=number + 10,
        number=number,
        created_at="2026-12-17T10:38:30Z",
        state="open",
        draft=False,
        merge_commit_sha=C,
        head=dict(ref=ref, sha=source, repo=repo),
        base=dict(ref=target, sha=A, repo=repo),
    )


@pytest.mark.parametrize("target,ref", [("main", "dev"), ("dev", "feature/a"), ("dev", "main")])
@pytest.mark.parametrize(
    "action", ["opened", "reopened", "synchronize", "edited", "ready_for_review"]
)
def test_route(monkeypatch, target, ref, action):
    pr = pull(target, ref)
    p = dict(number=7, pull_request=pr, repository=repo, action=action, changes={"base": {}})
    rec = gate.plan("pull_request", p, C, C)
    assert rec.data["target"] == target
    rec.data.update(repository=R, sha=C)
    monkeypatch.setattr(ci, "parents", lambda _: [A, B])
    monkeypatch.setattr(ci, "api", lambda path: pr if "/pulls/" in path else {"object": {"sha": A}})
    assert gate.current(rec.data, p)[0]["sha"] == B
    pr["merge_commit_sha"] = D
    with pytest.raises(ValueError):
        gate.current(rec.data, p)
    with pytest.raises(ValueError):
        gate.plan("pull_request", p, C, B)
    with pytest.raises(ValueError):
        gate.plan("push", p, C, C)
    with pytest.raises(ValueError):
        gate.plan("pull_request", dict(p, action="edited", changes={"title": {}}), C, C)


@pytest.mark.parametrize("fault", ["fork", "wrong", "base", "draft", "change", "ok"])
def test_double_check(monkeypatch, fault):
    pr = pull()
    if fault == "fork":
        pr["head"]["repo"] = dict(full_name="fork")
    if fault == "wrong":
        pr["head"]["ref"] = "feature/a"
    p = dict(number=7, pull_request=pr, repository=repo, action="opened")
    rec = gate.plan("pull_request", p, C, C)
    rec.data.update(
        repository=R, sha=C, workflow_sha=C, workflow=f"{R}/{ci.BRANCH_WORKFLOW}@refs/pull/7/merge"
    )
    monkeypatch.setattr(ci, "parents", lambda _: [A, B])
    monkeypatch.setattr(
        ci,
        "api",
        lambda path: pr if "/pulls/" in path else {"object": {"sha": D if fault == "base" else A}},
    )
    monkeypatch.setattr(ci, "local_inputs", lambda _: {})
    monkeypatch.setattr(gate, "toolchain", lambda: {})
    monkeypatch.setattr(gate, "command", lambda *a: C)
    monkeypatch.setattr(gate, "promotion", lambda *_: [])
    if fault == "draft":
        pr["draft"] = True

    def run(*args, **kwargs):
        if fault == "change":
            pr["merge_commit_sha"] = D
        return 0

    monkeypatch.setattr(gate, "branch_check", run)
    if fault == "ok":
        gate.execute(rec, p)
    else:
        with pytest.raises(ValueError):
            gate.execute(rec, p)


def test_queue(monkeypatch):
    group = dict(
        base_ref="refs/heads/dev",
        head_ref="refs/heads/gh-readonly-queue/dev/a",
        head_sha=D,
        base_sha=A,
    )
    payload = dict(merge_group=group, repository=repo)
    data = gate.plan("merge_group", payload, D, D).data
    data.update(sha=D, repository=R)
    pulls = [pull("dev", "feature/1"), pull("dev", "feature/2", 8, E)]
    monkeypatch.setattr(ci, "parents", lambda s: {D: [C, E], C: [A, B]}[s])
    monkeypatch.setattr(ci, "pages", lambda *_: pulls[::-1])

    def api(path):
        if "/pulls/" in path:
            return pulls[int(path[-1]) - 7]
        return {"object": {"sha": D if "queue" in path else A}}

    monkeypatch.setattr(ci, "api", api)
    assert [x["number"] for x in gate.current(data, payload)] == [7, 8]
    pulls[0]["draft"] = True
    with pytest.raises(ValueError):
        gate.current(data, payload)


def test_multiple_dev_landings(monkeypatch):
    called = []
    monkeypatch.setattr(gate.subprocess, "check_output", lambda *a, **k: B + "\n" + C)

    def verify(repo, target, commit):
        called.append((target, commit))
        if commit == B:
            raise ValueError("missing proof")
        return {"report_sha256": "digest", "landings": [commit]}

    monkeypatch.setattr(ci, "verified_merge", verify)
    with pytest.raises(ValueError, match="missing proof"):
        gate.promotion(dict(target="main", repository=R, baseline=A, members=[{"sha": C}]))
    assert called == [("dev", C), ("dev", B)]


def test_toolchain_drift(monkeypatch):
    monkeypatch.setattr(
        gate,
        "command",
        lambda *a: str(Path(sys.base_prefix) / "python.exe") if "find" in a else "uv 0.12.8",
    )
    with pytest.raises(ValueError):
        gate.toolchain()


def report_bytes(data):
    return (json.dumps(data, indent=2) + "\n").encode()


@pytest.fixture
def landing(monkeypatch, tmp_path):
    monkeypatch.delenv("CI_QUEUE_TARGETS", raising=False)
    pr = dict(pull(), merged_at="2026-12-17T10:40:12Z", state="closed", merge_commit_sha=D)
    wf = dict(path=ci.BRANCH_WORKFLOW, id=9)
    run = dict(
        id=11,
        run_attempt=2,
        run_number=17,
        created_at="2026-12-17T10:38:38Z",
        run_started_at="2026-12-17T10:38:41Z",
        head_branch="dev",
        head_sha=B,
        repository=repo,
        head_repository=repo,
        event="pull_request",
        workflow_id=9,
        path=wf["path"],
        pull_requests=[{"number": 7, "head": {"sha": B}, "base": {"sha": A}}],
        status="completed",
        conclusion="success",
    )
    job = dict(
        id=31,
        run_id=11,
        run_attempt=2,
        head_sha=B,
        name=ci.GATES["main"],
        status="completed",
        conclusion="success",
        steps=[
            dict(name=n, conclusion="success")
            for n in ("Run tier checks", "Record scope", "Upload evidence")
        ],
    )
    record = dict(
        schema=3,
        repository=R,
        workflow_sha=C,
        sha=C,
        baseline=A,
        source=B,
        tree=E,
        workflow=f"{R}/{ci.BRANCH_WORKFLOW}@refs/pull/7/merge",
        members=[ci.member(R, "main", pr)],
        event="pull_request",
        target="main",
        tier="main",
        run_id=11,
        attempt=2,
        job_id=31,
        uv="uv 0.12.9",
        python="3.12.14",
        toolchain=dict(uv="0.12.9", python="3.12.14", project_env=True, managed_base=True),
        reason="fixture",
        omitted=["unit", "component", "release_only"],
        scope="regular",
        exit_code=0,
        manual_required=False,
        tests_exit=0,
        inputs=dict.fromkeys(ci.INPUTS, B),
        steps=[dict(name=n, exit=0) for n in ("identity", "layer", "promotion")],
        counts={
            n: dict(discovered=1, selected=1, executed=1, passed=1, failed=0, skipped=0)
            for n in ("contract", "integration")
        },
    )
    obj = dict(sha=D, parents=[{"sha": A}, {"sha": B}], tree={"sha": E})
    tree = dict(sha=E, truncated=False, tree=[dict(path=n, sha=B) for n in ci.INPUTS])
    asset = dict(name="candidate-checks-11-2", id=17, expired=False, workflow_run={"id": 11})

    dev_source, dev_candidate = "1" * 40, "2" * 40
    dev_pr = dict(
        pull("dev", "feature/facts", 8, dev_source),
        merged_at="2026-12-17T10:40:12Z",
        state="closed",
        merge_commit_sha=B,
    )
    dev_run = dict(
        run,
        id=12,
        head_branch="feature/facts",
        head_sha=dev_source,
        pull_requests=[dict(number=8, head=dict(sha=dev_source), base=dict(sha=A))],
    )
    dev_job = dict(job, id=32, run_id=12, head_sha=dev_source, name=ci.GATES["dev"])
    dev_record: dict = deepcopy(record)
    dev_record.update(
        target="dev",
        tier="dev",
        run_id=12,
        job_id=32,
        workflow_sha=dev_candidate,
        sha=dev_candidate,
        workflow=f"{R}/{ci.BRANCH_WORKFLOW}@refs/pull/8/merge",
        source=dev_source,
        omitted=["contract", "integration", "release_only"],
        integration=[],
        members=[ci.member(R, "dev", dev_pr)],
        counts=dict(zip(("unit", "component"), dev_record["counts"].values(), strict=True)),
    )
    record["integration"] = [hashlib.sha256(report_bytes(dev_record)).hexdigest()]
    dev_obj = dict(sha=B, parents=[{"sha": A}, {"sha": dev_source}], tree={"sha": E})
    dev_asset = dict(asset, name="candidate-checks-12-2", id=18, workflow_run={"id": 12})

    def blob(name):
        # Schema 4 belongs to v0.1.2 regardless of the current release candidate.
        package = b'name = "zhenzhen-seedancevideo-mcp"\nversion = "0.1.2"\n'
        content = (
            b"[project]\n" + package
            if name == "pyproject.toml"
            else b"[[package]]\n" + package + b'source = { editable = "." }\n'
        )
        return dict(type="file", encoding="base64", content=base64.b64encode(content).decode())

    meta = {name: blob(name) for name in ("pyproject.toml", "uv.lock")}
    archives = {}

    def command(args, **kw):
        if args[0] == "gh":
            return archives[int(args[-1].split("/")[-2])]
        if args[1] == "rev-list":
            assert args[-1] == f"{A}..{B}"
            return B + "\n"
        if args[0] == "git" and "show" in args:
            return b"fixture"
        raise AssertionError(args)

    monkeypatch.setattr(ci.subprocess, "check_output", command)

    def api(path):
        part = path.split("?")[0].removeprefix(f"repos/{R}/")
        if part.endswith("/artifacts"):
            is_dev = "/runs/12/" in part
            item = dev_asset if is_dev else asset
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                report = tmp_path / ("dev.json" if is_dev else "main.json")
                z.writestr(
                    "evidence.json",
                    report.read_bytes()
                    if report.exists()
                    else report_bytes(dev_record if is_dev else record),
                )
            raw = buf.getvalue()
            archives[item["id"]] = raw
            item.update(size_in_bytes=len(raw), digest="sha256:" + hashlib.sha256(raw).hexdigest())
            return dict(artifacts=[item], total_count=1)
        return {
            f"commits/{B}/pulls": [dev_pr, pr],
            f"commits/{dev_source}/pulls": [dev_pr],
            "pulls/8": dev_pr,
            "actions/runs/12": dev_run,
            "actions/runs/12/attempts/2/jobs": dict(jobs=[dev_job], total_count=1),
            f"compare/{A}...{B}": dict(
                base_commit=dict(sha=A), total_commits=1, ahead_by=1, commits=[dev_obj]
            ),
            "git/commits/" + B: dev_obj,
            "git/commits/" + dev_candidate: dict(dev_obj, sha=dev_candidate),
            "git/ref/heads/main": dict(object=dict(sha=D)),
            "contents/pyproject.toml": meta["pyproject.toml"],
            "contents/uv.lock": meta["uv.lock"],
            f"commits/{D}/pulls": [pr],
            "pulls/7": pr,
            "actions/workflows/pr-checks.yml": wf,
            "actions/workflows/pr-checks.yml/runs": dict(
                workflow_runs=[dev_run if dev_source in path else run], total_count=1
            ),
            "actions/runs/11": run,
            "actions/runs/11/attempts/2/jobs": dict(jobs=[job], total_count=1),
            "git/commits/" + C: dict(sha=C, parents=[{"sha": A}, {"sha": B}], tree={"sha": E}),
            "git/commits/" + D: obj,
            "git/trees/" + E: tree,
        }[part]

    monkeypatch.setattr(ci, "api", api)
    return SimpleNamespace(
        pr=pr,
        run=run,
        record=record,
        job=job,
        asset=asset,
        obj=obj,
        tree=tree,
        dev=dev_record,
        dev_run=dev_run,
        dev_asset=dev_asset,
    )


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "tree",
        "base",
        "queue",
        "expired",
        "step",
        "id",
        "drift",
        "workflow",
        "failed",
        "old",
        "mixed",
        "zero",
        "manual",
        "tool",
        "wrong-pr",
        "wrong-tree",
        "wrong-run-member",
        "partial-count",
        "upload",
        "no-report",
        "absent-scope",
        "unmanaged",
        "origin",
    ],
)
def test_merges(landing, fault, monkeypatch):
    x = landing
    if fault == "ok":
        proof = ci.verified_merge(R, "main", D)
        assert proof["candidate"] == C and proof["sha"] == D and proof["landings"] == [D]
        return
    if fault == "unmanaged":
        x.record["toolchain"]["managed_base"] = False
    if fault == "upload":
        x.job["steps"][-1]["conclusion"] = "failure"
    if fault == "no-report":
        x.asset["name"] = "checks-11-2"
    if fault == "absent-scope":
        x.record.pop("reason")
    if fault == "wrong-tree":
        x.obj["tree"]["sha"] = x.record["tree"] = B
    if fault == "wrong-run-member":
        x.run["pull_requests"][0]["head"]["sha"] = C
    if fault == "partial-count":
        x.record["counts"]["integration"]["discovered"] = 2
    if fault == "tree":
        x.obj["tree"]["sha"] = A
    if fault == "base":
        x.obj["parents"][0]["sha"] = B
    if fault == "queue":
        monkeypatch.setenv("CI_QUEUE_TARGETS", "main")
    if fault == "expired":
        x.asset["expired"] = True
    if fault == "step":
        x.job["steps"].pop()
    if fault == "id":
        x.record["job_id"] = 13
    if fault == "drift":
        x.tree["tree"][0]["sha"] = C
    if fault == "workflow":
        x.run["path"] = "fake.yml"
    if fault == "failed":
        x.run["conclusion"] = "cancelled"
    if fault == "old":
        x.record["attempt"] = 1
    if fault == "mixed":
        x.job["run_attempt"] = 1
    if fault == "zero":
        x.record["counts"]["contract"]["passed"] = 0
    if fault == "manual":
        x.record.update(manual_required=True, manual_exit=1)
    if fault == "tool":
        x.record["uv"] = "uv 0.12.8"
    if fault == "wrong-pr":
        x.record["members"][0]["number"] = 3
    if fault == "origin":
        x.pr["head"]["repo"] = {"full_name": "another"}
    with pytest.raises(ValueError):
        ci.verified_merge(R, "main", D)


@pytest.mark.parametrize("invalid", [True, False])
def test_dev_queue_batch(monkeypatch, invalid):
    monkeypatch.setattr(gate.subprocess, "check_output", lambda *a, **kw: B + "\n" + C)

    def verify(repo, target, commit):
        assert commit == C
        return dict(landings=[A if invalid else B, C], report_sha256=E)

    monkeypatch.setattr(ci, "verified_merge", verify)
    data = dict(target="main", repository=R, baseline=A, members=[dict(sha=C)])
    if invalid:
        with pytest.raises(ValueError, match="range"):
            gate.promotion(data)
    else:
        assert gate.promotion(data) == [E]


def emit_candidate(output, monkeypatch, folder):
    """Run both gate producers. Stand in for hosted refs, checkout and tier test results."""
    from ci_evidence import Record

    tier = output["tier"]
    record = Record(tier, output["event"], tier, output["baseline"], output["source"], schema=3)
    for key in (
        "sha",
        "workflow",
        "workflow_sha",
        "repository",
        "job_id",
        "run_id",
        "attempt",
        "tree",
        "uv",
        "python",
    ):
        record.data[key] = output[key]

    def layer(*args, record, **kw):
        for k in ("counts", "reason", "omitted", "manual_required", "tests_exit", "scope"):
            record.data[k] = output[k]
        return 0

    path = folder / (tier + ".json")
    member = output["members"][0]
    pr = pull(tier, member["ref"], member["number"], member["sha"])
    pr["merged_at"] = None
    pr["merge_commit_sha"] = output["sha"]
    ref = "refs/heads/gh-readonly-queue/main/pr-7"
    payload = dict(
        repository=repo, number=member["number"], pull_request=pr, merge_group=dict(head_ref=ref)
    )
    api = ci.api

    def active(name):
        part = name.removeprefix(f"repos/{R}/").split("?")[0]
        if part == "git/ref/heads/" + tier:
            return {"object": {"sha": A}}
        if part == "git/ref/" + ref[5:]:
            return {"object": {"sha": output["sha"]}}
        if part == "pulls/" + str(member["number"]):
            return pr
        if part == f"commits/{member['sha']}/pulls":
            return (
                [pr, *[row for row in api(name) if row["number"] != pr["number"]]]
                if tier == "main"
                else [pr]
            )
        return api(name)

    with monkeypatch.context() as patch:
        patch.delenv("GITHUB_STEP_SUMMARY", raising=False)
        patch.setattr(ci, "api", active)
        patch.setattr(ci, "parents", lambda rev: [A, member["sha"]])
        patch.setattr(gate, "command", lambda *a: output["sha"])
        patch.setattr(gate, "toolchain", lambda: output["toolchain"])
        patch.setattr(ci, "local_inputs", lambda *a: output["inputs"])
        patch.setattr(gate, "branch_check", layer)
        with record.persist(path):
            gate.execute(record, payload)
    output.clear()
    output.update(json.loads(path.read_bytes()))


@pytest.mark.parametrize("queue", [True, False])
def test_public_chain(landing, monkeypatch, tmp_path, queue):
    import ci_candidate as candidate

    monkeypatch.syspath_prepend(str(Path(__file__).parent / "fixtures"))
    release = __import__("v4_control")

    monkeypatch.syspath_prepend(str(candidate.PACKAGE))
    import importlib

    monkeypatch.syspath_prepend(str(Path(__file__).parent / "fixtures"))
    b = importlib.import_module("v4_bootstrap")

    if queue:
        ref = "gh-readonly-queue/main/pr-7"
        monkeypatch.setenv("CI_QUEUE_TARGETS", "main")
        landing.run.update(event="merge_group", head_branch=ref, head_sha=C)
        landing.job.update(head_sha=C)
        landing.record.update(
            event="merge_group", source=C, workflow=f"{R}/{ci.BRANCH_WORKFLOW}@refs/heads/{ref}"
        )
    tmp_path = tmp_path / "frozen"
    tmp_path.mkdir()
    for output in (landing.dev, landing.record):
        emit_candidate(output, monkeypatch, tmp_path.parent)
    assert landing.record["integration"] == [
        hashlib.sha256((tmp_path.parent / "dev.json").read_bytes()).hexdigest()
    ]
    identity = dict(repository=R, sha=D, run_id=20, attempt=1, workflow_sha=E)
    landing.dev_asset["expired"] = True
    with pytest.raises(ValueError, match="Invalid candidate artifact"):
        release.qualify(identity)
    landing.dev_asset["expired"] = False
    dev_file = tmp_path.parent / "dev.json"
    raw_dev = dev_file.read_bytes()
    # Even equivalent JSON re-encoded by another attempt is not the reviewed artifact.
    dev_file.write_bytes(raw_dev + b" ")
    with pytest.raises(ValueError, match="Dev evidence mismatch"):
        release.qualify(identity)
    dev_file.write_bytes(raw_dev)
    data = release.qualify(identity)
    assert data["main"]["integration"] == landing.record["integration"]
    assert data["main"]["report_sha256"] == release.digest(tmp_path.parent / "main.json")
    monkeypatch.setattr(ci, "job_for", lambda *a: dict(id=42))
    bundle = "seedance-maintenance-0.1.2-win_amd64.zip"
    matrix = Path(__file__).parent / "fixtures/v4_matrix.json"
    with zipfile.ZipFile(tmp_path / bundle, "w") as z:
        z.write(matrix, "matrix.json")
    for ext in (".tar.gz", "-py3-none-any.whl"):
        (tmp_path / ("zhenzhen_seedancevideo_mcp-0.1.2" + ext)).write_bytes(ext.encode())
    sums = "".join(f"{release.digest(p)}  {p.name}\n" for p in tmp_path.iterdir())
    (tmp_path / release.SUMS).write_text(sums)
    proof = release.proof_for(data, tmp_path, 93)
    raw = json.dumps(proof).encode()
    (tmp_path / b.PROOF).write_bytes(raw)
    pin = dict(size=len(raw), sha256=b.digest(raw))
    store = candidate.routes(tmp_path, D, tmp_path, proof)

    def fetch(url, *args):
        if url.startswith(b.API):
            return json.dumps(store[url[len(b.API) :].split("?")[0]]).encode()
        return (tmp_path / url.split("/")[-1]).read_bytes()

    monkeypatch.setattr(b, "fetch", fetch)
    assert b.audit("v0.1.2", D, pin, proof["files"][bundle]) == proof
    assert proof["artifact_id"] == 93 and proof["matrix_sha256"] == release.digest(matrix)
    store["actions/runs/11"]["pull_requests"].clear()
    if queue:
        with pytest.raises(b.EvidenceError):
            b.audit("v0.1.2", D, pin, proof["files"][bundle])
    else:
        assert b.audit("v0.1.2", D, pin, proof["files"][bundle]) == proof


@pytest.mark.parametrize(
    "case",
    [
        "empty",
        "later",
        "same-source",
        "unproven",
        "older",
        "multiple",
        "baseline",
        "wrong-ref",
        "missing",
        "before",
        "late-attempt",
        "new-failure",
        "metadata",
        "wrong-list-attempt",
        "missing-source",
        "ambiguous",
        "wrong-parent",
        "bad-attempt",
        "wrong-branch",
        "failed-job",
    ],
)
def test_historical_link_parity(landing, monkeypatch, case):
    """Replay #46 disappearing and #47 replacing the link, including conflicting evidence."""
    import importlib

    import ci_candidate

    monkeypatch.syspath_prepend(str(ci_candidate.PACKAGE))
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "fixtures"))
    b = importlib.import_module("v4_bootstrap")
    landing.dev_run["pull_requests"] = []
    proof = ci.verified_merge(R, "main", D)
    run = landing.run
    later = pull("main", "dev", 47, E)
    later["created_at"] = "2026-12-17T10:42:00Z"
    run["pull_requests"] = []
    if case in {"later", "same-source", "unproven", "older", "wrong-branch"}:
        if case == "same-source":
            later["head"]["sha"] = B
        if case == "older":
            later["created_at"] = "2026-12-17T04:29:08Z"
        if case == "wrong-branch":
            later["head"]["ref"] = "another-dev"
        run["pull_requests"] = [
            dict(number=47, head=dict(sha=later["head"]["sha"]), base=dict(sha=A))
        ]
        if case == "unproven":
            later["head"]["sha"] = C
    if case == "multiple":
        run["pull_requests"] = [dict(number=7), dict(number=47)]
    if case == "baseline":
        landing.pr["base"]["sha"] = E
    if case == "wrong-ref":
        proof["workflow"] = landing.record["workflow"] = (
            f"{R}/{ci.BRANCH_WORKFLOW}@refs/pull/47/merge"
        )
    if case == "missing":
        del run["pull_requests"]
    if case == "before":
        run["created_at"] = "2026-12-17T04:29:08Z"
    if case == "late-attempt":
        run["run_started_at"] = "2026-12-17T10:42:00Z"
    if case == "wrong-parent":
        landing.obj["parents"].reverse()
    if case == "bad-attempt":
        run["run_attempt"] = 3
    if case == "failed-job":
        landing.job["conclusion"] = "failure"

    original = ci.api

    def api(path):
        suffix = path.split("?")[0]
        if suffix.endswith("/pulls/47"):
            return later
        if case == "new-failure" and suffix.endswith("/runs/99"):
            return dict(run, id=99, run_number=18, conclusion="failure")
        if case == "metadata" and suffix.endswith("/runs/99/attempts/2/jobs"):
            return dict(
                jobs=[dict(id=101, name="metadata-only", conclusion="skipped")], total_count=1
            )
        if case == "metadata" and "head_sha=" + B in path:
            return dict(workflow_runs=[run, dict(run, id=99, run_number=18)], total_count=2)
        if case == "wrong-list-attempt" and "head_sha=" + B in path:
            return dict(workflow_runs=[dict(run, run_attempt=1)], total_count=1)
        if case == "wrong-list-attempt" and suffix.endswith("/runs/11/attempts/1/jobs"):
            return dict(jobs=[dict(landing.job, run_attempt=1)], total_count=1)
        if case == "bad-attempt" and "/runs/11/attempts/3/jobs" in path:
            return dict(jobs=[dict(landing.job, run_attempt=3)], total_count=1)
        if case == "new-failure" and "head_sha=" + B in path:
            return dict(
                workflow_runs=[run, dict(run, id=99, run_number=18, conclusion="failure")],
                total_count=2,
            )
        if suffix.endswith(f"/commits/{B}/pulls"):
            if case == "missing-source":
                return []
            if case == "ambiguous":
                return [*original(path), dict(landing.pr, id=101, number=47)]
        return original(path)

    monkeypatch.setattr(ci, "api", api)
    monkeypatch.setattr(b, "api", lambda path: api(f"repos/{R}/" + path))
    if case in {"empty", "later", "metadata"}:
        assert ci.verified_merge(R, "main", D) == proof
        b.check_candidate(proof, D)
    else:
        with pytest.raises(ValueError):
            ci.verified_merge(R, "main", D)
        with pytest.raises(ValueError):
            b.check_candidate(proof, D)


@pytest.mark.parametrize(
    "case",
    [
        "valid",
        "second-page",
        "incomplete-history",
        "producer-id",
        "no-source",
        "two-producers",
        "wrong-source",
        "wrong-repo",
        "wrong-dev-parent",
        "too-late",
        "no-landing",
        "two-landings",
        "no-consumer",
        "same-head",
        "wrong-id",
        "wrong-base",
        "wrong-merge",
        "mixed-attempt",
        "wrong-workflow",
        "wrong-main-parent",
    ],
)
def test_dev_merge_as_main_source(landing, monkeypatch, case):
    """#51 consumes the feature head; only #47 consumes #51's dev merge."""
    import importlib

    import ci_candidate

    monkeypatch.syspath_prepend(str(ci_candidate.PACKAGE))
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "fixtures"))
    b = importlib.import_module("v4_bootstrap")
    origin = ci.api
    landing.run.update(
        created_at="2026-12-17T11:47:42Z", run_started_at="2026-12-17T11:47:42Z", pull_requests=[]
    )
    landing.pr.update(created_at="2026-12-17T10:42:00Z", merged_at="2026-12-17T11:58:02Z")
    origin(f"repos/{R}/pulls/8")["merged_at"] = "2026-12-17T11:47:37Z"
    proof = ci.verified_merge(R, "main", D)
    producer = deepcopy(origin(f"repos/{R}/commits/{B}/pulls")[0])
    consumer = deepcopy(landing.pr)
    if case == "producer-id":
        producer["id"] = landing.pr["id"]
    if case == "wrong-source":
        producer["merge_commit_sha"] = C
    if case == "wrong-repo":
        producer["head"]["repo"] = dict(full_name="other/project")
    if case == "too-late":
        producer["merged_at"] = "2026-12-17T11:47:43Z"
    if case == "wrong-id":
        consumer["id"] = 999
    if case == "wrong-base":
        consumer["base"]["sha"] = C
    if case == "wrong-merge":
        consumer["merge_commit_sha"] = C
    if case == "mixed-attempt":
        landing.job["run_attempt"] = 1
    if case == "wrong-workflow":
        proof["workflow"] = landing.record["workflow"] = (
            f"{R}/{ci.BRANCH_WORKFLOW}@refs/pull/8/merge"
        )
    if case == "wrong-main-parent":
        landing.obj["parents"].reverse()

    def api(path):
        part = path.removeprefix(f"repos/{R}/")
        route = part.split("?")[0]
        if route == f"commits/{B}/pulls":
            if case == "no-source":
                return []
            if case == "two-producers":
                return [producer, dict(producer, id=901, number=33)]
            return [producer]
        if route == f"git/commits/{B}" and case == "wrong-dev-parent":
            return dict(origin(path), parents=[dict(sha=A), dict(sha=C)])
        if route == f"commits/{D}/pulls":
            if case == "no-landing":
                return []
            if case == "two-landings":
                return [landing.pr, dict(landing.pr, id=902, number=34)]
        if route == "pulls":
            assert part.startswith(f"pulls?state=all&base=main&head={R.split('/')[0]}:dev&")
            if case == "no-consumer":
                return []
            if case == "same-head":
                return [consumer, dict(consumer, id=903, number=35)]
            if case == "incomplete-history":
                page = int(part.rsplit("=", 1)[-1])
                assert page <= 10
                return [dict(consumer, id=page * 100 + i) for i in range(100)]
            if case == "second-page" and part.endswith("&page=1"):
                return [pull(number=n, source=E) for n in range(100, 200)]
            return [consumer]
        return origin(path)

    monkeypatch.setattr(ci, "api", api)
    monkeypatch.setattr(b, "api", lambda path: api(f"repos/{R}/" + path))
    if case in {"valid", "second-page"}:
        assert ci.verified_merge(R, "main", D) == proof
        b.check_candidate(proof, D)
    else:
        with pytest.raises(ValueError):
            ci.verified_merge(R, "main", D)
        with pytest.raises(ValueError):
            b.check_candidate(proof, D)


def test_observed_pr_46_and_47(monkeypatch):
    """Reduced field replay. PR opening bound and attempt start are fixture values."""
    import importlib

    import ci_candidate

    monkeypatch.syspath_prepend(str(ci_candidate.PACKAGE))
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "fixtures"))
    b = importlib.import_module("v4_bootstrap")
    source = "28e1f2f700464a0a545d9b522b9f60ca3674c45c"
    baseline = "97da608745695ff1598c97e43ca65d545a123f80"
    landed = "4d0a9072fadae8ca064a1508cf32fffe23ae0442"
    original = pull("dev", "feature/enable-account-free-upgrades", 46, source)
    original["base"]["sha"] = baseline
    original.update(state="closed", merged_at="2026-12-17T10:40:12Z", merge_commit_sha=landed)
    historical = dict(
        id=50033498032,
        head_branch=original["head"]["ref"],
        head_sha=source,
        created_at="2026-12-17T10:38:38Z",
        run_started_at="2026-12-17T10:38:39Z",
        pull_requests=[],
    )
    current = pull("main", "dev", 47, landed)
    current["created_at"] = "2026-12-17T10:42:00Z"
    current["base"]["sha"] = "3abe8f0433e16db9ea16d6fd836b563ecf0b4185"
    stale = dict(
        id=49976024885,
        head_branch="dev",
        head_sha=baseline,
        created_at="2026-12-17T04:29:08Z",
        pull_requests=[current],
    )
    for verifier in (ci, b):
        assert verifier._historical_pr(historical, original, baseline, [original], pytest.fail)
        # The mutable link cannot assign an older run to open PR #47.
        assert not verifier._in_window(stale, current)


def test_missing_docs_category(monkeypatch):
    from ci_suite import Suite

    suite = Suite("dev", docs=True)

    def item(name, *tags):
        return SimpleNamespace(
            nodeid=name, iter_markers=lambda: [SimpleNamespace(name=t) for t in (name, *tags)]
        )

    items = [item("unit", "documentation"), item("component"), item("release_only")]
    cfg = SimpleNamespace(hook=SimpleNamespace(pytest_deselected=lambda **k: None))
    suite.pytest_collection_modifyitems(cfg, items)
    assert not suite.docs and set(suite.selected) == {"component", "unit"}
    assert suite.summary()["unit"]["discovered"] == 1


def test_pin_vs_command(monkeypatch):
    import ci_docs

    def example(value):
        return ("~~~powershell\n$ExpectedCommit = '" + value + "'\nuv sync --locked\n~~~").encode()

    for changed, ok in [(example(B), True), (example(B).replace(b"--locked", b"--offline"), False)]:
        monkeypatch.setattr(
            ci_docs.subprocess,
            "check_output",
            lambda args, changed=changed: example("待确认") if args[-1].startswith(A) else changed,
        )
        assert ci_docs.safe_text_diff(A, B, ["MANUAL.md"]) is ok


def test_metadata_run_cannot_replace_candidate(monkeypatch, landing):
    rows = [landing.run, dict(landing.run, id=12, run_number=18)]
    jobs = [dict(name="metadata-only", conclusion="skipped")]

    def pages(path, field):
        if field == "workflow_runs":
            return rows
        return jobs if "/12/" in path else [landing.job]

    monkeypatch.setattr(ci, "pages", pages)
    assert ci.find_run(R, "main", landing.pr) == (11, "pull_request")
    rows[-1]["conclusion"] = "failure"
    assert ci.find_run(R, "main", landing.pr) == (12, "pull_request")


@pytest.mark.parametrize("bad", [None, [], ["garbage"], ["f" * 64], ["f" * 64, "a" * 64]])
def test_no_promotion_with_bad_dev_report(landing, bad, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "fixtures"))
    release_control = __import__("v4_control")

    if bad is None:
        landing.record.pop("integration")
    else:
        landing.record["integration"] = bad
    with pytest.raises(ValueError, match="Dev evidence"):
        release_control.qualify(dict(repository=R, sha=D))


@pytest.mark.parametrize(
    "fault", ["ok", "managed_base", "project_env", "extra", "skip", "count", "empty"]
)
def test_same_candidate_decision(landing, monkeypatch, fault):
    import importlib

    import ci_candidate

    monkeypatch.syspath_prepend(str(ci_candidate.PACKAGE))
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "fixtures"))
    b = importlib.import_module("v4_bootstrap")
    proof = ci.verified_merge(R, "main", D)
    if fault in ("managed_base", "project_env"):
        landing.record["toolchain"][fault] = False
    if fault == "extra":
        landing.record["counts"]["unit"] = dict(landing.record["counts"]["contract"])
    if fault == "skip":
        landing.record["counts"]["integration"]["skipped"] = 1
    if fault == "count":
        landing.record["counts"]["contract"]["selected"] = True
    if fault == "empty":
        landing.record["counts"].pop("integration")
    for key in ("toolchain", "counts"):
        proof[key] = landing.record[key]
    monkeypatch.setattr(b, "api", lambda path: ci.api(f"repos/{R}/" + path))

    def publisher():
        ci.validate_report(landing.record, "main", landing.run, landing.job)

    if fault == "ok":
        publisher()
        b.check_candidate(proof, D)
    else:
        with pytest.raises(ValueError):
            publisher()
        with pytest.raises(b.EvidenceError):
            b.check_candidate(proof, D)


def test_dev_graph_order_and_incomplete(monkeypatch):
    graph: dict = dict(
        base_commit=dict(sha=A),
        total_commits=3,
        ahead_by=3,
        commits=[
            dict(sha=B, parents=[dict(sha=A)]),
            dict(sha=E, parents=[dict(sha=A)]),
            dict(sha=C, parents=[dict(sha=B), dict(sha=E)]),
        ],
    )
    monkeypatch.setattr(ci, "api", lambda path: graph)
    assert ci.remote_range(A, C) == [B, C]
    monkeypatch.setattr(
        ci, "verified_merge", lambda repo, t, c: dict(landings=[c], report_sha256=c[0] * 64)
    )
    assert ci.dev_evidence(
        dict(repository=R, baseline=A, members=[dict(sha=C)]), ci.remote_range
    ) == ["b" * 64, "c" * 64]
    graph["commits"].pop()
    with pytest.raises(ValueError, match="Incomplete"):
        ci.remote_range(A, C)
