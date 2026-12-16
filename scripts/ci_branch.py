"""Resolve the event from GitHub, run the selected layer and then enforce promotion."""

import io
import json
import os
import subprocess
import time
import zipfile
from pathlib import Path

import ci_platform as ci
from ci_check import branch_check
from ci_evidence import Record, command


def plan(event, payload, revision, checked_out):
    ci.require(ci.sha(revision) == checked_out and revision != "0" * 40, "Checkout mismatch")
    if event == "push":
        target = {"refs/heads/main": "main", "refs/heads/dev": "dev"}[payload["ref"]]
        ci.require(payload["after"] == revision and not payload.get("deleted"), "Invalid push")
        base, source = payload.get("before"), revision
    elif event == "pull_request":
        pr = payload["pull_request"]
        ci.require(pr["base"]["ref"] == "main", "Unexpected PR base")
        target, base, source = "main", pr["base"].get("sha"), ci.sha(pr["head"]["sha"])
    elif event == "merge_group":
        group = payload["merge_group"]
        ci.require(
            group["base_ref"] == "refs/heads/main" and group["head_sha"] == revision,
            "Unexpected queue",
        )
        target, base, source = "main", group.get("base_sha"), revision
    else:
        raise ValueError("Unexpected event")
    try:
        ci.sha(base)
    except ValueError:
        base = "0" * 40
    return Record(target, event, target, base, source)


def candidates(repo, event, payload, revision):
    if event == "pull_request":
        ids = [ci.natural(payload["number"])]
    else:
        ref = payload["merge_group"]["head_ref"]
        ci.require(ref.startswith("refs/heads/gh-readonly-queue/main/"), "Unexpected queue ref")
        ci.require(
            ci.api(f"repos/{repo}/git/ref/{ref[5:]}")["object"]["sha"] == revision, "Queue replaced"
        )
        rows = ci.pages(f"repos/{repo}/commits/{revision}/pulls")
        ids = [ci.natural(row["number"]) for row in rows]
        ci.require(ids, "Unknown queue membership")
    members = {}
    for number in ids:
        pr = ci.api(f"repos/{repo}/pulls/{number}")
        head, base = pr["head"], pr["base"]
        ci.require(
            pr["state"] == "open"
            and not pr["draft"]
            and base["ref"] == "main"
            and head["ref"] == "dev"
            and head["repo"]["full_name"] == base["repo"]["full_name"] == repo,
            "Only same-repository dev PRs may advance",
        )
        if event == "pull_request":
            original = payload["pull_request"]
            ci.require(
                pr["merge_commit_sha"] == revision
                and head["sha"] == original["head"]["sha"]
                and original["head"]["repo"]["full_name"] == repo
                and original["head"]["ref"] == "dev"
                and base["sha"] == original["base"]["sha"],
                "Superseded PR",
            )
        else:
            subprocess.run(
                ["git", "merge-base", "--is-ancestor", ci.sha(head["sha"]), revision], check=True
            )
        members[number] = ci.sha(head["sha"])
    return members


def integration(repo, source, deadline):
    path = f"repos/{repo}/actions/workflows/pr-checks.yml/runs"
    path += f"?branch=dev&event=push&head_sha={ci.sha(source)}"
    while True:
        runs = ci.pages(path, "workflow_runs")
        if runs:
            run = ci.one(runs)
            if run["status"] == "completed":
                return ci.verified_push(repo, run["id"], "dev", source)
        if time.monotonic() >= deadline:
            raise TimeoutError("Integration pending")
        time.sleep(10)


def promote(repo, event, payload, revision):
    current = candidates(repo, event, payload, revision)
    deadline = time.monotonic() + 300
    proof = [integration(repo, source, deadline) for source in current.values()]
    ci.require(current == candidates(repo, event, payload, revision), "Candidate changed")
    return proof


def inputs():
    names = ("uv.lock", "pyproject.toml", ".python-version", "scripts", ".github", "src")
    return {n: command("git", "rev-parse", "--verify", f"HEAD:{n}") for n in names}


def comparison(repo, revision, data):
    """Compare with a PR report only for scope selection. Always run quality anew."""
    source = ci.merged_source(repo, revision)
    prefix = f"repos/{repo}/actions"
    runs = ci.pages(
        f"{prefix}/workflows/pr-checks.yml/runs?event=pull_request&head_sha={source}",
        "workflow_runs",
    )
    run = ci.one(
        [
            r
            for r in runs
            if r["head_sha"] == source
            and r["conclusion"] == "success"
            and r["path"] == ci.BRANCH_WORKFLOW
            and r["head_repository"]["full_name"] == repo
        ]
    )
    rid, attempt = ci.natural(run["id"]), ci.natural(run["run_attempt"])
    job = ci.job_for(repo, rid, attempt, "quality")
    ci.require(job["conclusion"] == "success", "Unsuccessful candidate")
    assets = ci.pages(f"{prefix}/runs/{rid}/artifacts", "artifacts")
    asset = ci.one(
        [a for a in assets if a["name"] == f"checks-{rid}-{attempt}" and not a["expired"]]
    )
    ci.require(asset["size_in_bytes"] <= 1024 * 1024, "Oversized record")
    raw = subprocess.check_output(
        ["gh", "api", f"{prefix}/artifacts/{ci.natural(asset['id'])}/zip"], timeout=30
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        info = ci.one(archive.infolist())
        ci.require(
            info.filename == "evidence.json" and info.file_size <= 1024 * 1024, "Invalid evidence"
        )
        record = json.loads(archive.read(info))
    ci.require(
        record["schema"] == 2
        and record["repository"] == repo
        and record["event"] == "pull_request"
        and record["source"] == source
        and record["exit_code"] == 0
        and record["job_id"] == job["id"]
        and record["target"] == "main"
        and int(record["attempt"]) == attempt
        and int(record["run_id"]) == rid,
        "Unrelated candidate",
    )
    changed = [k for k, v in data["inputs"].items() if record["inputs"][k] != v]
    changed.extend(k for k in ("tree", "python", "uv", "image_version") if record[k] != data[k])
    return {"candidate": ci.sha(record["sha"]), "changed": changed, "run_id": rid}


def execute(record, payload):
    data = record.data
    repo, event, target, revision = (data[k] for k in ("repository", "event", "target", "sha"))
    data["inputs"] = inputs()
    associated = True
    if event == "push" and target == "main":
        try:
            data["comparison"] = comparison(repo, revision, data)
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            TypeError,
            KeyError,
            zipfile.BadZipFile,
        ) as exc:
            data["comparison"] = {"unavailable": type(exc).__name__}
            associated = False
    with record.step("layer"):
        code = branch_check(
            target,
            data["baseline"],
            revision,
            lookup_dev=lambda tag: ci.merged_source(repo, tag),
            record=record,
            associated=associated,
        )
        if code:
            raise subprocess.CalledProcessError(code, "tier checks")
    if event != "push":
        with record.step("promotion"):
            data["integration"] = promote(repo, event, payload, revision)


def main():
    env = os.environ
    payload = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf8"))
    record = plan(
        env["GITHUB_EVENT_NAME"], payload, env["GITHUB_SHA"], command("git", "rev-parse", "HEAD")
    )
    with record.persist(Path(env["RUNNER_TEMP"]) / "evidence.json"):
        name = "integration-dev" if record.data["target"] == "dev" else "quality"
        job = ci.job_for(
            env["GITHUB_REPOSITORY"], env["GITHUB_RUN_ID"], env["GITHUB_RUN_ATTEMPT"], name
        )
        record.identify(job["id"])
        execute(record, payload)


if __name__ == "__main__":
    main()
