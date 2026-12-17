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

SHA = "a" * 40
CONTROL = "b" * 40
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


def test_workflow_authority():
    raw = (ROOT / ".github/workflows/release.yml").read_text()
    spec = yaml.load(raw, Loader=yaml.BaseLoader)
    assert list(spec["on"]) == ["workflow_dispatch"]
    assert set(spec["on"]["workflow_dispatch"]["inputs"]) == {
        "main_sha",
        "main_run_id",
        "notes",
        "acceptance_reviewed",
    }
    assert spec["permissions"] == {} and spec["concurrency"]["cancel-in-progress"] == "false"
    assert "github.repository" in spec["concurrency"]["group"]
    assert "candidate_run" not in raw and "ci_reuse" not in raw
    assert spec["jobs"]["regression"]["needs"] == "qualify"
    for name, job in spec["jobs"].items():
        writer = name in {"draft", "publish"}
        assert job["permissions"] == {"contents": "write" if writer else "read", "actions": "read"}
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
                    main_sha=SHA, main_run_id="12", notes="reviewed", acceptance_reviewed="true"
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
        GITHUB_RUN_ATTEMPT="2",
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
    data = dict(identity, version=VERSION, tag=TAG, main={"run_id": 12, "attempt": 1})
    folder = tmp_path / "frozen"
    folder.mkdir()
    names = [
        f"zhenzhen_seedancevideo_mcp-{VERSION}" + ext for ext in (".tar.gz", "-py3-none-any.whl")
    ]
    for name in names:
        (folder / name).write_bytes(name.encode())
    names.append(f"seedance-maintenance-{VERSION}-win_amd64.zip")
    with zipfile.ZipFile(folder / names[-1], "w") as archive:
        archive.writestr("matrix.json", json.dumps(dict(target=VERSION)))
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
        attempt=2,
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
                "Validate and build",
                "Upload packages",
                "Freeze qualification",
                "Upload qualification",
            )
        ],
    )
    state["job"] = job
    assets = [
        dict(id=93 + i, expired=False, name=f"{name}-91-2", workflow_run={"id": 91})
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
            return dict(
                type="file", encoding="base64", content=base64.b64encode(raw.encode()).decode()
            )
        if path.endswith("/approvals"):
            return [
                dict(
                    user=dict(id=2),
                    state="approved",
                    environments=[dict(name="release-" + state["approval"])],
                )
            ]
        if path.endswith("/actions/runs/91"):
            return dict(
                id=91,
                workflow_id=20,
                run_attempt=state["attempt"],
                head_sha=CONTROL,
                event="workflow_dispatch",
                head_branch="main",
                status="in_progress",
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
            state["tag"] = CONTROL if state["wrong_tag"] else SHA
        if method == "PATCH":
            state["public"] = True
        return {"id": 10, "draft": True, "tag_name": TAG}

    def upload(args, **kw):
        state["writes"].append("upload")
        if state.get("fail_upload"):
            raise TimeoutError
        state["uploads"].append(Path(args[-1]).name)

    monkeypatch.setattr(release.ci, "api", api)
    monkeypatch.setattr(release.ci, "verified_push", lambda *a: data["main"])
    monkeypatch.setattr(release.ci, "pages", pages)
    monkeypatch.setattr(
        release.ci, "job_for", lambda *a: dict(job, id=124) if a[-1] == "candidate" else job
    )
    monkeypatch.setattr(release, "mutate", mutate)
    monkeypatch.setattr(release.subprocess, "run", upload)
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    env["IDENTITY_SHA"] = release.fingerprint(data)
    release.main("freeze", env)
    env["PROOF_SHA"] = release.digest(folder / release.PROOF)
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
        state["history"] = CONTROL
    if case == "lock":
        state["bad_lock"] = True
    if case == "unverified":

        def reject(*args):
            raise ValueError("Only a PR succeeded")

        monkeypatch.setattr(release.ci, "verified_push", reject)
    if case in ("candidate_failed", "candidate_skipped"):
        lookup = release.ci.job_for

        def changed(*args):
            job = lookup(*args)
            if args[-1] == "candidate":
                return dict(job, conclusion=case.split("_")[1])
            return job

        monkeypatch.setattr(release.ci, "job_for", changed)
    if case == "stale":
        env["IDENTITY_SHA"] = "f" * 64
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
        env["PACKAGES_ID"] = "95"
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
    release.main("qualify", env)
    release.main("draft", env)
    assert state["writes"] == ["POST", "POST"] + ["upload"] * 5
    if case != "no_public":
        state["approval"] = "publish"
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


def test_install_failure_never_freezes(monkeypatch, tmp_path):
    monkeypatch.setattr(checks, "run", lambda *a: None)

    def fail(*a):
        raise subprocess.CalledProcessError(1, "install")

    monkeypatch.setattr(checks, "verify_install", fail)
    with pytest.raises(subprocess.CalledProcessError):
        checks.build(tmp_path / "output", VERSION)
    assert not (tmp_path / "output" / release.SUMS).exists()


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
