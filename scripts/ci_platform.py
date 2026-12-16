"""Read-only platform evidence. A successful job name by itself is insufficient."""

import json
import re
import subprocess

BRANCH_WORKFLOW = ".github/workflows/pr-checks.yml"
RELEASE_WORKFLOW = ".github/workflows/release.yml"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value), "Expected full commit")
    return value


def natural(value):
    require(re.fullmatch("[1-9][0-9]*", str(value)), "Expected numeric identity")
    return int(value)


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path], timeout=25))


def pages(path, field=None):
    result = []
    sep = "&" if "?" in path else "?"
    for page in range(1, 101):
        data = api(f"{path}{sep}per_page=100&page={page}")
        batch = data[field] if field else data
        require(isinstance(batch, list), "Unexpected collection")
        result.extend(batch)
        if len(batch) < 100:
            if field:
                require(data["total_count"] == len(result), "Incomplete pagination")
            require(len({x["id"] for x in result}) == len(result), "Duplicate records")
            return result
    raise ValueError("Unbounded pagination")


def one(rows):
    require(len(rows) == 1, "Expected one matching record")
    return rows[0]


def job_for(repo, run, attempt, name):
    jobs = pages(
        f"repos/{repo}/actions/runs/{natural(run)}/attempts/{natural(attempt)}/jobs", "jobs"
    )
    job = one([j for j in jobs if j["name"] == name])
    require(
        job["run_id"] == int(run) and job.get("run_attempt", int(attempt)) == int(attempt),
        "Mixed attempts",
    )
    natural(job["id"])
    return job


def verified_push(repo, run_id, branch, revision):
    """Verify an exact push against the canonical workflow and its latest attempt."""
    name = {"dev": "integration-dev", "main": "quality"}[branch]
    workflow = api(f"repos/{repo}/actions/workflows/pr-checks.yml")
    endpoint = f"repos/{repo}/actions/runs/{natural(run_id)}"
    run = api(endpoint)
    require(
        run["id"] == int(run_id)
        and workflow["path"] == run["path"] == BRANCH_WORKFLOW
        and run["workflow_id"] == workflow["id"]
        and run["repository"]["full_name"] == run["head_repository"]["full_name"] == repo
        and run["event"] == "push"
        and run["head_branch"] == branch
        and run["head_sha"] == sha(revision)
        and run["status"] == "completed"
        and run["conclusion"] == "success",
        "Untrusted push",
    )
    job = job_for(repo, run_id, run["run_attempt"], name)
    require(
        job["head_sha"] == revision
        and job["status"] == "completed"
        and job["conclusion"] == "success",
        "Required job unsuccessful",
    )
    for title in ("Run tier checks", "Record scope", "Upload evidence"):
        step = one([step for step in job["steps"] if step["name"] == title])
        require(step["conclusion"] == "success", "Required step missing or failed")
    final = api(endpoint)
    require(
        all(final[k] == run[k] for k in ("run_attempt", "status", "conclusion", "head_sha")),
        "Run changed while verifying",
    )
    return {
        "workflow_id": run["workflow_id"],
        "run_id": run["id"],
        "attempt": run["run_attempt"],
        "job_id": job["id"],
        "sha": revision,
        "branch": branch,
        "url": run["html_url"],
    }


def merged_source(repo, commit):
    pulls = pages(f"repos/{repo}/commits/{sha(commit)}/pulls")
    pr = one(
        [
            p
            for p in pulls
            if p["merged_at"]
            and p["merge_commit_sha"] == commit
            and p["base"]["ref"] == "main"
            and p["head"]["ref"] == "dev"
            and p["head"]["repo"]["full_name"] == p["base"]["repo"]["full_name"] == repo
        ]
    )
    return sha(pr["head"]["sha"])
