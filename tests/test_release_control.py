"""Isolated qualification, staged writes and recovery using only synthetic records."""

import base64
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.component
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ci_release as checks  # noqa: E402
import release_control as release  # noqa: E402

LOCAL_RUN = subprocess.run
SHA = "a" * 40
CONTROL = SHA
VERSION = "1.2.3"
TAG = "v" + VERSION
REPO = release.REPOSITORY


def test_candidate_root_resolves_temporary_alias_before_deriving_paths(tmp_path):
    import ci_candidate

    nested = tmp_path / "runner temporary directory"
    nested.mkdir()
    alias = nested / ".."
    assert ci_candidate.candidate_root(str(alias)) == tmp_path.resolve()
    with pytest.raises(FileNotFoundError):
        ci_candidate.candidate_root(nested / "missing")


def test_release_assets_are_exact_and_verified(tmp_path):
    names = [
        "seedance-maintenance-0.1.0.dev1-win_amd64.zip",
        "zhenzhen_seedancevideo_mcp-0.1.0.dev1.tar.gz",
        "zhenzhen_seedancevideo_mcp-0.1.0.dev1-py3-none-any.whl",
    ]
    lines = []
    for name in names:
        data = name.encode()
        (tmp_path / name).write_bytes(data)
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
    manifest = tmp_path / "SHA256SUMS.txt"
    manifest.write_text("\n".join(lines) + "\n", encoding="ascii")
    assert set(release.verify_assets(tmp_path, "0.1.0.dev1")) == set(names)
    (tmp_path / names[0]).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="digest"):
        release.verify_assets(tmp_path, "0.1.0.dev1")
    manifest.write_text("\n".join(lines + lines[:1]), encoding="ascii")
    with pytest.raises(ValueError, match="Malformed"):
        release.verify_assets(tmp_path, "0.1.0.dev1")


def test_legacy_workflow_authority():
    raw = (ROOT / "tests/fixtures/legacy-release-v4.yml").read_text()
    spec = yaml.load(raw, Loader=yaml.BaseLoader)
    assert list(spec["on"]) == ["workflow_dispatch"]
    assert set(spec["on"]["workflow_dispatch"]["inputs"]) == {
        "main_sha",
        "notes",
        "acceptance_reviewed",
    }
    assert spec["permissions"] == {} and spec["concurrency"]["cancel-in-progress"] == "false"
    assert "github.repository" in spec["concurrency"]["group"]
    assert "candidate_run" not in raw and "ci_reuse" not in raw
    assert spec["jobs"]["regression"]["needs"] == "qualify"
    for name, job in spec["jobs"].items():
        writer = name in {"draft", "publish"}
        assert job["permissions"] == {
            "contents": "write" if writer else "read",
            "actions": "read",
            "pull-requests": "read",
        }
        if writer:
            assert job["environment"] == "release-" + name
            assert "regression" in job["needs"]
            assert "actions/download-artifact" in str(job)
            for step in job["steps"]:
                if step.get("uses", "").startswith("actions/checkout"):
                    assert step["with"]["ref"] == "${{ github.workflow_sha }}"
                if "run" in step:
                    assert step["run"] == "python -E -s control/scripts/release_control.py " + name
    assert "draft" in spec["jobs"]["publish"]["needs"]


@pytest.fixture
def env(tmp_path):
    event = tmp_path / "dispatch"
    event.write_text(
        json.dumps(
            dict(
                inputs=dict(
                    target_sha=SHA,
                    tag=TAG,
                    quality_run_id="12",
                    notes="reviewed",
                    acceptance_reviewed="true",
                )
            )
        )
    )
    return dict(
        GITHUB_EVENT_NAME="workflow_dispatch",
        GITHUB_REF="refs/heads/main",
        GITHUB_REF_PROTECTED="true",
        GITHUB_REPOSITORY=REPO,
        GITHUB_WORKFLOW_SHA=CONTROL,
        GITHUB_SHA=CONTROL,
        GITHUB_WORKFLOW_REF=f"{REPO}/.github/workflows/release.yml@refs/heads/main",
        RELEASE_ENABLED="true",
        GITHUB_RUN_ID="91",
        GITHUB_RUN_ATTEMPT="1",
        ACCEPTANCE="d" * 64,
        RUNNER_TEMP=str(tmp_path),
        GITHUB_EVENT_PATH=str(event),
        DRAFT_ID="10",
        PACKAGES_ID="93",
        QUALIFICATION_ID="94",
    )


@pytest.mark.parametrize(
    "key",
    [
        "GITHUB_EVENT_NAME",
        "GITHUB_REF",
        "GITHUB_REF_PROTECTED",
        "GITHUB_REPOSITORY",
        "GITHUB_WORKFLOW_SHA",
        "RELEASE_ENABLED",
        "candidate_run",
        "main_run_id",
        "acceptance_reviewed",
    ],
)
def test_no_implicit_dispatch(key, env):
    event = Path(env["GITHUB_EVENT_PATH"])
    if key in env:
        env[key] = "false"
    else:
        raw = json.loads(event.read_text())
        raw["inputs"][key] = "false"
        event.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        release.dispatch(env)


@pytest.fixture
def platform(tmp_path, monkeypatch, env):
    identity, _ = release.dispatch(env)
    import ci_candidate
    from ci_simulation import simulated_proof

    raw: dict = simulated_proof(REPO, TAG, SHA, {}, "0" * 64)
    evidence = raw["main"]
    evidence["run_id"] = 12
    data = dict(identity, version=VERSION, tag=TAG, main=evidence)
    folder = tmp_path / "frozen"
    folder.mkdir()
    names = [
        f"zhenzhen_seedancevideo_mcp-{VERSION}" + ext for ext in (".tar.gz", "-py3-none-any.whl")
    ]
    for name in names:
        (folder / name).write_bytes(name.encode())
    names.append(f"seedance-maintenance-{VERSION}-win_amd64.zip")
    with zipfile.ZipFile(folder / names[-1], "w") as archive:
        from test_ci_package_gate import metadata

        archive.writestr("application.json", json.dumps(metadata(VERSION, SHA)))
        archive.writestr(
            "matrix.json",
            json.dumps(
                dict(
                    json.loads((ci_candidate.PACKAGE / "matrix.json").read_bytes()), target=VERSION
                )
            ),
        )
    (folder / release.SUMS).write_text(
        "".join(f"{release.digest(folder / n)}  {n}\n" for n in names)
    )
    state: dict = dict(
        writes=[],
        members=[],
        public=False,
        approval="draft",
        head=CONTROL,
        tag=None,
        history=SHA,
        uploads=[],
        attempt=1,
        bad_lock=False,
        wrong_tag=False,
    )
    job = dict(
        id=123,
        conclusion="success",
        head_sha=CONTROL,
        status="completed",
        steps=[
            {"name": name, "conclusion": "success"}
            for name in (
                "Verify acceptance",
                "Exercise frozen maintenance candidate",
                "Record frozen batch",
                "Save batch reference",
                "Upload roundtrips",
                "Verify and publish",
                "Verify and draft",
                "Validate and build",
                "Upload regression evidence",
                "Upload packages",
                "Freeze qualification",
                "Upload qualification",
            )
        ],
    )
    state["job"] = job
    assets = [
        dict(id=93 + i, expired=False, name=f"{name}-91-1", workflow_run={"id": 91})
        for i, name in enumerate(("packages", "qualification"))
    ]
    state["assets"] = assets

    def api(path):
        if path.endswith("/git/ref/heads/main"):
            return {"object": {"sha": state["head"]}}
        if "/compare/" in path:
            return dict(status="ahead", merge_base_commit=dict(sha=state["history"]))
        if "/contents/" in path:
            ver = "1.2.4" if "uv.lock" in path and state["bad_lock"] else VERSION
            heading = "[[package]]\nsource={editable='.'}" if "uv.lock" in path else "[project]"
            raw = f"{heading}\nname='zhenzhen-seedancevideo-mcp'\nversion='{ver}'"
            if "/maintenance/" in path:
                raw = raw.replace("zhenzhen-seedancevideo-mcp", "zhenzhen-seedance-maintenance")
            return dict(
                type="file", encoding="base64", content=base64.b64encode(raw.encode()).decode()
            )
        if path.endswith("/approvals"):
            return [
                dict(
                    user=dict(id=2),
                    state="approved",
                    environments=[dict(name="release-" + stage)],
                )
                for stage in (
                    ["draft", "publish"] if state["approval"] == "both" else [state["approval"]]
                )
            ]
        if path.endswith("/actions/runs/92"):
            return dict(
                api("actions/actions/runs/91"), id=92, path=release.handoff.PUBLISH, workflow_id=21
            )
        if path.endswith("/release-publish.yml"):
            return dict(id=21, path=release.handoff.PUBLISH)
        if path.endswith("/actions/runs/91"):
            return dict(
                id=91,
                workflow_id=20,
                run_attempt=state["attempt"],
                head_sha=CONTROL,
                event="workflow_dispatch",
                head_branch="main",
                status="completed" if state.get("completed") else "in_progress",
                conclusion="success",
                path=release.ci.RELEASE_WORKFLOW,
                repository=dict(full_name=REPO),
            )
        if path.endswith("/release.yml"):
            return dict(id=20, path=release.ci.RELEASE_WORKFLOW)
        if "matching-refs" in path:
            return [{"ref": "refs/tags/" + TAG}] if state["tag"] else []
        if "/git/ref/tags/" in path:
            return dict(object=dict(type="commit", sha=state["tag"]))
        if path.endswith("/releases/10"):
            return dict(
                id=10,
                draft=not state["public"],
                prerelease=False,
                tag_name=TAG,
                name=TAG,
                body=state.get("notes", "reviewed"),
                published_at="sample",
            )
        raise AssertionError(path)

    def pages(path, *args):
        if path.endswith("/artifacts"):
            return assets
        if path.endswith("/releases"):
            return state["members"]
        if path.endswith("/assets"):
            return [
                dict(
                    state="uploaded",
                    name=n,
                    id=state["uploads"].index(n) + 1,
                    size=(folder / n).stat().st_size,
                    digest="sha256:" + release.digest(folder / n),
                )
                for n in state["uploads"]
            ]
        raise AssertionError(path)

    def mutate(path, method, payload):
        state["writes"].append(method)
        if path.endswith("/git/refs"):
            assert payload["sha"] == SHA
            state["tag"] = "b" * 40 if state["wrong_tag"] else SHA
        if method == "PATCH":
            state["public"] = True
        return {"id": 10, "draft": True, "tag_name": TAG}

    def upload(args, **kw):
        state["writes"].append("upload")
        if state.get("fail_upload"):
            raise TimeoutError
        state["uploads"].append(Path(args[-1]).name)

    monkeypatch.setattr(release.ci, "api", api)
    monkeypatch.setattr(release.quality_gate, "verify", lambda *a: data["main"])
    monkeypatch.setattr(release.ci, "pages", pages)
    monkeypatch.setattr(
        release.ci, "job_for", lambda *a: dict(job, id=124) if a[-1] == "candidate" else job
    )
    monkeypatch.setattr(
        release, "downloaded", lambda repo, idx: (folder / state["uploads"][idx - 1]).read_bytes()
    )
    monkeypatch.setattr(release, "mutate", mutate)
    monkeypatch.setattr(release.subprocess, "run", upload)
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    env["IDENTITY_SHA"] = release.fingerprint(data)
    release.main("freeze", env)
    env["PROOF_SHA"] = release.digest(folder / release.PROOF)
    from test_ci_package_gate import metadata, sample

    gate = release.gate
    monkeypatch.setattr(gate, "metadata", lambda folder, p: metadata(p["version"], p["sha"]))
    env["REGRESSION_ID"] = "95"
    release.main("handoff", env)
    state["hand"] = json.loads((tmp_path / "handoff.json").read_bytes())
    state["completed"] = True
    state["fetch"] = release.handoff.fetch
    monkeypatch.setattr(release.handoff, "fetch", lambda *a: state["hand"])
    proof = json.loads((folder / release.PROOF).read_bytes())
    files = gate.snapshot(folder, proof)
    app = release.handoff.project(proof, metadata(VERSION, SHA), files, sample(proof, files))
    state["link"] = dict(run_id=92, attempt=1, application=app)
    env.update(
        GITHUB_RUN_ID="92", GITHUB_WORKFLOW_REF=f"{REPO}/{release.handoff.PUBLISH}@refs/heads/main"
    )
    Path(env["GITHUB_EVENT_PATH"]).write_text(
        json.dumps(dict(inputs=dict(receipt=release.handoff.encode(app))))
    )
    env["RECEIPT"] = "b" * 64
    env["ACCEPTANCE"] = release.fingerprint([data, state["link"], env["RECEIPT"]])
    return state, folder


@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "head",
        "history",
        "lock",
        "unverified",
        "stale",
        "job",
        "skipped",
        "expired",
        "missing",
        "candidate_failed",
        "candidate_skipped",
        "wrong_id",
        "mixed",
        "tampered",
        "extra",
        "proof",
        "no_approval",
        "tag",
        "occupied",
        "wrong_tag",
        "partial",
        "no_public",
        "changed_notes",
        "changed_assets",
    ],
)
def test_release_pipeline(platform, env, monkeypatch, case):
    state, folder = platform
    if case == "head":
        state["head"] = SHA
    if case == "history":
        state["head"] = "b" * 40
    if case == "lock":
        state["bad_lock"] = True
    if case == "unverified":

        def reject(*args):
            raise ValueError("Only a PR succeeded")

        monkeypatch.setattr(release.quality_gate, "verify", reject)
    if case in ("candidate_failed", "candidate_skipped"):
        lookup = release.ci.job_for

        def changed(*args):
            job = lookup(*args)
            if args[-1] == "candidate":
                return dict(job, conclusion=case.split("_")[1])
            return job

        monkeypatch.setattr(release.ci, "job_for", changed)
    if case == "stale":
        state["hand"]["notes"] = "different"
    if case == "job":
        state["job"]["conclusion"] = "failure"
    if case == "skipped":
        state["job"]["steps"][0]["conclusion"] = "skipped"
    if case == "expired":
        state["assets"][0]["expired"] = True
    if case == "missing":
        state["assets"].pop()
    if case == "mixed":
        state["attempt"] = 3
    if case == "wrong_id":
        state["hand"]["packages_id"] = 95
    if case == "tampered":
        next(folder.glob("*.whl")).write_bytes(b"corrupted")
    if case == "extra":
        (folder / "extra").touch()
    if case == "proof":
        (folder / release.PROOF).write_bytes(b"{}")
    if case == "no_approval":
        state["approval"] = "publish"
    if case == "tag":
        state["tag"] = SHA
    if case == "occupied":
        state["members"].append(dict(name=TAG, tag_name=TAG))
    if case == "wrong_tag":
        state["wrong_tag"] = True
    if case == "partial":
        state["fail_upload"] = True
    if case not in ("ok", "head", "no_public", "changed_notes", "changed_assets"):
        with pytest.raises((ValueError, TimeoutError)):
            release.main("draft", env)
        expected = {"partial": ["POST", "POST", "upload"], "wrong_tag": ["POST"]}
        assert state["writes"] == expected.get(case, [])
        return
    release.main("draft", env)
    assert state["writes"] == ["POST", "POST"] + ["upload"] * 5
    if case != "no_public":
        state["approval"] = "both"
    env["ASSETS"] = release.fingerprint({n: i for i, n in enumerate(state["uploads"], 1)})
    if case == "changed_notes":
        state["notes"] = "changed"
    if case == "changed_assets":
        state["uploads"].pop()
    if case in ("ok", "head"):
        release.main("publish", env)
        assert state["public"] and state["writes"].count("PATCH") == 1
    else:
        with pytest.raises(ValueError):
            release.main("publish", env)
        assert not state["public"] and "PATCH" not in state["writes"]


def test_install_failure_never_qualifies(monkeypatch, tmp_path, platform):
    import ci_candidate

    _, folder = platform
    proof = json.loads((folder / release.PROOF).read_bytes())

    def fail(*a):
        raise subprocess.CalledProcessError(1, "install")

    monkeypatch.setattr(checks, "verify_install", fail)
    with pytest.raises(subprocess.CalledProcessError):
        ci_candidate.check_installations(folder, proof, tmp_path)
    assert not (tmp_path / "installations.json").exists()


@pytest.mark.parametrize("mode", ["first", "later", "failure"])
def test_explicit_regression_no_prior_checks(monkeypatch, tmp_path, mode):
    import ci_check
    import coverage
    from ci_evidence import Record

    calls = []
    rec = Record("release", "workflow_dispatch", "main", None, SHA)
    monkeypatch.setattr(checks, "run", lambda *a: calls.append(a[-1]))
    monkeypatch.setattr(checks, "documents", lambda *a: calls.append("docs"))
    monkeypatch.setattr(checks, "audit", lambda: calls.append("audit"))
    monkeypatch.setattr(checks, "build", lambda *a: calls.append("build"))
    from unittest.mock import MagicMock

    fake_coverage = MagicMock()
    fake_coverage.return_value.report.return_value = 42
    monkeypatch.setattr(coverage, "Coverage", fake_coverage)
    monkeypatch.setattr(ci_check, "ROOT", ci_check.ROOT)

    def regression(tier, record):
        calls.append(tier)
        return int(mode == "failure")

    monkeypatch.setattr(ci_check, "run_suite", regression)
    if mode == "failure":
        with pytest.raises(subprocess.CalledProcessError):
            checks.full(rec, tmp_path / "bundle", VERSION)
        assert "build" not in calls
    else:
        checks.full(rec, tmp_path / "bundle", VERSION)
        assert calls[-1] == "build"
    assert calls.count("release") == 1
    assert calls.index("audit") < calls.index("release")


def test_secret_review_scoped_to_exact_synthetic_literals():
    name = "tests/test_diagnostics.py"
    fake = '"https://example.com/video?X-Tos-' + 'Signature=private"'
    assert not checks.secret_found(name, fake)
    assert checks.secret_found("other.py", fake)
    assert checks.secret_found(name, fake.replace("private", "another"))
    assert checks.secret_found(name, fake + " sk-" + "x" * 32)


def test_invalid_distribution(tmp_path):
    (tmp_path / "wrong.whl").touch()
    with pytest.raises(ValueError):
        checks.inspect_packages(tmp_path, VERSION)


def test_quality_workflow_and_rulesets():
    directory = ROOT / ".github"
    ci = yaml.safe_load((directory / "workflows/ci.yml").read_text(encoding="utf8"))
    release_gate = yaml.safe_load((directory / "workflows/release.yml").read_text(encoding="utf8"))
    assert set(ci[True]) == {"pull_request"}
    assert ci[True]["pull_request"]["branches"] == ["dev", "main"]
    assert list(ci["jobs"]) == ["gate"]
    assert ci["jobs"]["gate"]["name"] == "quality"
    assert set(release_gate[True]) == {"workflow_dispatch"}
    assert set(release_gate[True]["workflow_dispatch"]["inputs"]) == {
        "target_sha",
        "quality_run_id",
        "tag",
        "notes",
        "acceptance_reviewed",
    }
    publish = yaml.safe_load((directory / "workflows/release-publish.yml").read_text())
    assert set(publish[True]) == {"workflow_dispatch"}
    assert list(publish[True]["workflow_dispatch"]["inputs"]) == ["receipt"]
    assert publish["concurrency"] == release_gate["concurrency"]
    assert list(release_gate["jobs"]) == ["qualify", "regression", "candidate"]
    jobs = release_gate["jobs"] | publish["jobs"]
    assert list(jobs) == [
        "qualify",
        "regression",
        "candidate",
        "release-quality",
        "draft",
        "publish",
    ]
    control = next(
        step["with"]
        for step in jobs["regression"]["steps"]
        if step.get("with", {}).get("path") == "control"
    )
    assert "installer" in control["sparse-checkout"].splitlines()
    assert release_gate["permissions"] == {}
    assert [k for k, v in jobs.items() if v["permissions"]["contents"] == "write"] == [
        "draft",
        "publish",
    ]
    for stage in ("draft", "publish"):
        assert jobs[stage]["environment"] == "release-" + stage
        assert "release-quality" in jobs[stage]["needs"]
    assert "draft" in jobs["publish"]["needs"]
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
    for layer in ("dev", "main", "release"):
        entry = (ROOT / f"scripts/ci/{layer}.ps1").read_text(encoding="utf8")
        assert "_NOT_CONFIGURED" not in entry
        if layer == "release":
            assert "ci_release.py" in entry and "regression" in entry
        else:
            assert f"scripts/ci_check.py {layer} --junit" in entry


@pytest.mark.parametrize("qualified", [False, True])
def test_same_batch_public_audit(platform, env, monkeypatch, tmp_path, qualified, network_guard):
    import audit_public_release as publisher
    import ci_candidate
    from ci_simulation import regression_fields

    state, folder = platform
    proof = json.loads((folder / release.PROOF).read_bytes())
    reports = tmp_path / "reports"
    reports.mkdir()
    import ci_package_gate as gate
    from test_ci_package_gate import metadata, sample

    # Platform fixture uses filename bytes instead of built wheels and tarballs.
    # Retain real batch checks. Binary layout is covered by the embedded package tests.
    def platform_metadata(folder, proof):
        gate.snapshot(folder, proof)
        return metadata(proof["version"], proof["sha"])

    monkeypatch.setattr(gate, "metadata", platform_metadata)

    (reports / "applications.json").write_text(
        json.dumps(sample(proof, gate.snapshot(folder, proof)))
    )
    rows = [
        dict(
            case="candidate",
            source=row["sha"],
            target=SHA,
            bundle=proof["files"][f"seedance-maintenance-{VERSION}-win_amd64.zip"]["sha256"],
            tool=tool,
            run=91,
            attempt=1,
            job=123,
            rest=0,
            graphql=0,
            offline=0,
            interruption=tool == "0.12.8",
        )
        for tool in ["0.12.9", "0.12.8"]
        for row in ci_candidate.SOURCES
    ]
    (reports / "roundtrips.json").write_text(json.dumps(rows))
    reg = dict(
        tier="release",
        scope="full",
        exit_code=0,
        sha=SHA,
        tree=proof["main"]["tree"],
        workflow_sha=CONTROL,
        repository=REPO,
        run_id="91",
        attempt="1",
        job_id=123,
        **regression_fields(proof),
        counts=dict.fromkeys(
            ["contract", "unit", "component", "integration", "release_only"],
            proof["main"]["counts"]["contract"],
        ),
    )
    (reports / "regression.json").write_text(json.dumps(reg))
    jobs = dict(zip(release.acceptance.JOBS, range(122, 128), strict=True))
    monkeypatch.setattr(release.ci, "job_for", lambda *a: dict(state["job"], id=jobs[a[-1]]))
    monkeypatch.setattr(
        release, "output", lambda **kw: env.update({k.upper(): str(v) for k, v in kw.items()})
    )
    with pytest.raises(FileNotFoundError):
        release.main("aggregate", env)
    (reports / "installations.json").write_text(
        json.dumps(
            {n: v["sha256"] for n, v in proof["files"].items() if n.endswith((".whl", ".tar.gz"))}
        )
    )
    import ci_review
    from scoped_platform import Platform

    path = reports / "roundtrips.json"
    if not qualified:
        with pytest.raises(ValueError):
            release.main("aggregate", env)
        assert not state["writes"]
        return
    with monkeypatch.context() as isolated:
        isolated.setattr(subprocess, "run", LOCAL_RUN)
        Platform(isolated, proof, network_guard)
        from scoped_platform import Member

        spawn = Member.spawn_member

        def wrong_mode(self, args, **kwargs):
            kwargs["env"]["SEEDANCE_API_FAULT"] = "rate_limited"
            return spawn(self, args, **kwargs)

        with monkeypatch.context() as fault:
            fault.setattr(Member, "spawn_member", wrong_mode)
            with pytest.raises(ValueError, match="Candidate network acceptance failed"):
                ci_candidate.run_matrix(tmp_path, folder, tmp_path)
            blocked = json.loads((tmp_path / "roundtrips.json").read_bytes())
            net = ci_candidate.network
            assert blocked["batch"] == net.digest(net.binding(proof))
            assert blocked["failure"]["stage"] == "launch"
            assert blocked["failure"]["operation"] == 0
            path.write_text(json.dumps(blocked))
            with pytest.raises(ValueError):
                release.main("aggregate", env)
            assert not state["writes"]
        ci_candidate.run_matrix(tmp_path, folder, tmp_path)
        report = json.loads((tmp_path / "roundtrips.json").read_bytes())
        assert report["rows"] == rows
    path.write_text(json.dumps(report))
    with monkeypatch.context() as absent:
        original = ci_review.accepted
        absent.setattr(ci_review, "accepted", lambda *a: original(*a, root=tmp_path))
        with pytest.raises(ValueError, match="Missing approved"):
            release.main("aggregate", env)
        assert not state["writes"]
    from scoped_platform import reviewed

    monkeypatch.setattr(ci_review, "accepted", reviewed)
    drift = json.loads(json.dumps(report))
    drift["groups"][3]["intervals"][1] = drift["groups"][3]["intervals"][0]
    wrong = json.loads(json.dumps(report))
    wrong["groups"][4]["fault"]["rest"] = "unavailable"
    for bad in (
        rows,
        dict(report, history={}),
        dict(report, groups=report["groups"][:-1]),
        drift,
        wrong,
    ):
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            release.main("aggregate", env)
        assert not state["writes"]
    path.write_text(json.dumps(report))
    import io

    # Emulate four immutable Actions uploads, then a fresh workspace per B job.
    (reports / "handoff.json").write_text(json.dumps(state["hand"]))
    batches = [
        ("packages", [folder / name for name in proof["files"]]),
        ("qualification", [folder / release.PROOF]),
        ("regression", [reports / "regression.json"]),
        ("roundtrips", [path, reports / "installations.json", reports / "handoff.json"]),
    ]
    payloads = {}
    state["assets"].clear()
    for aid, (key, paths) in enumerate(batches, 93):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for part in paths:
                archive.write(part, part.name)
        payloads[str(aid)] = buffer.getvalue()
        state["assets"].append(
            dict(
                name=key + "-91-1",
                id=aid,
                expired=False,
                workflow_run=dict(id=91),
                digest="sha256:" + hashlib.sha256(buffer.getvalue()).hexdigest(),
            )
        )

    def pull(args, **kwargs):
        assert args[:2] == ["gh", "api"]
        return payloads[args[2].split("/")[-2]]

    monkeypatch.setattr(subprocess, "check_output", pull)
    monkeypatch.setattr(release.handoff, "fetch", state["fetch"])

    def workspace(name):
        target = tmp_path / name
        target.mkdir()
        env["RUNNER_TEMP"] = str(target)

    workspace("aggregate")
    release.main("aggregate", env)
    assert not state["writes"]
    workspace("missing")
    saved = env["RECEIPT"]
    env["RECEIPT"] = "0" * 64
    with pytest.raises(ValueError, match="Missing acceptance"):
        release.main("draft", env)
    assert not state["writes"]
    workspace("draft")
    env["RECEIPT"] = saved
    release.main("draft", env)
    assert not state["public"]
    state["approval"] = "both"
    workspace("publish")
    release.main("publish", env)
    state["completed"] = True
    verifier = release.acceptance.verifier
    monkeypatch.setattr(publisher.subprocess, "check_output", lambda *a: b"bootstrap")
    monkeypatch.setattr(
        verifier,
        "fetch",
        lambda url, *a: (
            (folder / url.split("/")[-1]).read_bytes()
            if url.startswith("https://github.com/")
            else b"bootstrap"
        ),
    )
    writes = list(state["writes"])

    def download(repo, rid, entries, key, dest, names):
        assert rid == 92 and key == "acceptance"
        (dest / "acceptance.json").write_bytes(
            (tmp_path / "aggregate" / "acceptance.json").read_bytes()
        )

    monkeypatch.setattr(release.handoff, "download", download)
    with pytest.raises(ValueError, match="Publish run required"):
        publisher.audit(folder, 10, "reviewed")
    block = publisher.audit(folder, 10, "reviewed", 92)
    assert block["assets"][release.PROOF]["sha256"] == env["PROOF_SHA"]
    assert state["writes"] == writes


@pytest.mark.parametrize(
    "key,value",
    [
        ("RELEASE_ENABLED", "false"),
        ("GITHUB_REF_PROTECTED", "false"),
        ("GITHUB_RUN_ATTEMPT", "2"),
        ("GITHUB_RUN_ID", "91"),
        ("GITHUB_RUN_ID", "93"),
        ("GITHUB_REF", "refs/heads/dev"),
        ("GITHUB_WORKFLOW_REF", "foreign"),
    ],
)
def test_approval_cannot_move_between_runs(platform, env, key, value):
    state, _ = platform
    env[key] = value
    with pytest.raises(ValueError):
        release.main("draft", env)
    assert not state["writes"]


def test_no_second_write_or_republish(platform, env):
    state, _ = platform
    release.main("draft", env)
    writes = list(state["writes"])
    with pytest.raises(ValueError, match="Tag occupied"):
        release.main("draft", env)
    assert state["writes"] == writes
    state["approval"] = "both"
    state["public"] = True
    env["ASSETS"] = "a" * 64
    with pytest.raises(ValueError, match="Unexpected Release"):
        release.main("publish", env)
    assert state["writes"] == writes
