"""Read-only platform evidence. A successful job name by itself is insufficient."""

import json
import re
import subprocess
from datetime import datetime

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


def pages(path, field=None, *, max_pages=100):
    result = []
    sep = "&" if "?" in path else "?"
    for page in range(1, max_pages + 1):
        data = api(f"{path}{sep}per_page=100&page={page}")
        batch = data[field] if field else data
        require(isinstance(batch, list) and len(batch) <= 100, "Unexpected collection")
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


OFFICIAL = "tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp"
GATES = {"dev": "dev-unit-component", "main": "main-contract-integration"}
INPUTS = (
    "uv.lock",
    "pyproject.toml",
    ".python-version",
    "scripts",
    ".github",
    "src",
    "maintenance",
    "tests",
)


def parents(commit):
    return subprocess.check_output(
        ["git", "show", "-s", "--format=%P", sha(commit)], text=True
    ).split()


def chain(revision, base):
    result = []
    while revision != base:
        pair = parents(revision)
        require(len(pair) == 2 and len(result) < 100, "Unproven queue order")
        result.append((revision, *pair))
        revision = pair[0]
    return result[::-1]


def member(repo, target, pr):
    head, base = pr["head"], pr["base"]
    ref = head["ref"]
    allowed = (
        ref == "dev" if target == "main" else ref == "main" or ref.startswith(("feature/", "sync/"))
    )
    require(
        allowed
        and base["ref"] == target
        and head["repo"]["full_name"] == base["repo"]["full_name"] == repo,
        "Unexpected PR source",
    )
    return dict(number=natural(pr["number"]), sha=sha(head["sha"]), ref=ref)


def local_inputs(commit):
    return {
        name: subprocess.check_output(
            ["git", "rev-parse", "--verify", f"{sha(commit)}:{name}"], text=True
        ).strip()
        for name in INPUTS
    }


def report_for(repo, rid, attempt, *, quality=False):
    import hashlib
    import io
    import zipfile

    prefix = f"repos/{repo}/actions"
    assets = pages(f"{prefix}/runs/{rid}/artifacts", "artifacts")
    matches = [a for a in assets if a["name"] == f"candidate-checks-{rid}-{attempt}"]
    require(len(matches) == 1, "Missing or ambiguous candidate evidence; obtain a new PR check")
    asset = matches[0]
    require(
        not asset["expired"]
        and asset["workflow_run"]["id"] == rid
        and 0 < asset["size_in_bytes"] <= 1048576,
        "Invalid candidate artifact",
    )
    raw = subprocess.check_output(
        ["gh", "api", f"{prefix}/artifacts/{natural(asset['id'])}/zip"], timeout=30
    )
    require(
        len(raw) == asset["size_in_bytes"]
        and asset["digest"] == "sha256:" + hashlib.sha256(raw).hexdigest(),
        "Candidate archive mismatch",
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        item = one(archive.infolist())
        require(item.filename == "evidence.json" and item.file_size <= 1048576, "Invalid evidence")
        body = archive.read(item)
    if quality:
        from quality_gate import parse

        return parse(body), dict(
            id=natural(asset["id"]),
            archive=asset["digest"],
            sha256=hashlib.sha256(body).hexdigest(),
        )
    return json.loads(body), hashlib.sha256(body).hexdigest()


def validate_report(data, target, run, job):
    require(
        data["schema"] == 3
        and data["tier"] == data["target"] == target
        and data["repository"] == OFFICIAL
        and data["event"] == run["event"]
        and natural(data["run_id"]) == run["id"]
        and natural(data["attempt"]) == run["run_attempt"]
        and data["job_id"] == job["id"]
        and data["source"] == run["head_sha"]
        and data["workflow_sha"] == sha(data["sha"])
        and data["workflow"].startswith(f"{OFFICIAL}/{BRANCH_WORKFLOW}@")
        and data["toolchain"].get("project_env") is True
        and data["toolchain"].get("managed_base") is True
        and data.get("reason")
        and isinstance(data.get("omitted"), list)
        and data["toolchain"]["python"] == data["python"] == "3.12.14"
        and data["toolchain"]["uv"] == data["uv"].split()[1] == "0.12.9"
        and data["scope"] in ("documentation", "regular")
        and data["exit_code"] == data["tests_exit"] == 0
        and (not data["manual_required"] or data["manual_exit"] == 0)
        and [(s["name"], s["exit"]) for s in data["steps"]]
        == [("identity", 0), ("layer", 0), ("promotion", 0)],
        "Candidate report mismatch",
    )
    groups = {"unit", "component"} if target == "dev" else {"contract", "integration"}
    require(groups.issubset(data["counts"]), "Missing category")
    for name, c in data["counts"].items():
        if name in groups:
            require(
                all(
                    type(c[k]) is int
                    for k in ("discovered", "selected", "executed", "passed", "failed", "skipped")
                )
                and (data["scope"] == "documentation" or c["discovered"] == c["selected"])
                and c["discovered"] >= c["selected"] == c["executed"] == c["passed"] > 0
                and c["failed"] == c["skipped"] == 0,
                "Incomplete suite",
            )
        else:
            require(
                name in {"unit", "component", "contract", "integration", "release_only"}
                and all(
                    type(c.get(k)) is int and c[k] == 0
                    for k in ("selected", "executed", "passed", "failed", "skipped")
                ),
                "Cross-tier suite",
            )


def _instant(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise ValueError("Invalid platform timestamp")
    return datetime.fromisoformat(value)


def _in_window(row, pr):
    return (
        row["head_sha"] == pr["head"]["sha"]
        and row["head_branch"] == pr["head"]["ref"]
        and _instant(pr["created_at"]) <= _instant(row["created_at"]) <= _instant(pr["merged_at"])
    )


def _source_rows(repo, pr, run, read, listing):
    """A dev merge may be indexed only by its producing PR (#51), not its consumer (#47)."""
    source = pr["head"]["sha"]
    rows = listing(f"commits/{source}/pulls")
    if len(rows) != 1 or rows[0]["head"]["sha"] == source or pr["base"]["ref"] != "main":
        return rows

    producer = rows[0]
    head, base = producer["head"], producer["base"]
    if not (
        pr["head"]["ref"] == "dev"
        and pr["head"]["repo"]["full_name"] == pr["base"]["repo"]["full_name"] == repo
        and producer["state"] == "closed"
        and type(producer["number"]) is int
        and producer["number"] > 0
        and producer["number"] != pr["number"]
        and producer["id"] != pr["id"]
        and producer["merge_commit_sha"] == source
        and base["ref"] == "dev"
        and (head["ref"] == "main" or head["ref"].startswith(("feature/", "sync/")))
        and head["repo"]["full_name"] == base["repo"]["full_name"] == repo
        and _instant(producer["created_at"])
        <= _instant(producer["merged_at"])
        <= _instant(run["created_at"])
    ):
        return []
    dev = read(f"git/commits/{source}")
    if dev["sha"] != source or [p["sha"] for p in dev["parents"]] != [base["sha"], head["sha"]]:
        return []

    landing = pr["merge_commit_sha"]
    landed = [p for p in listing(f"commits/{landing}/pulls") if p["merge_commit_sha"] == landing]
    if len(landed) != 1:
        return []
    owner = repo.split("/")[0]
    candidates = listing(f"pulls?state=all&base=main&head={owner}:dev")
    matches = [p for p in candidates if p["head"]["sha"] == source]
    if len(matches) != 1:
        return []
    for row in (landed[0], matches[0]):
        if not (
            row["state"] == "closed"
            and all(
                row[k] == pr[k]
                for k in ("id", "number", "created_at", "merged_at", "merge_commit_sha")
            )
            and all(
                row[side]["repo"]["full_name"] == repo
                and row[side]["ref"] == pr[side]["ref"]
                and row[side]["sha"] == pr[side]["sha"]
                for side in ("head", "base")
            )
        ):
            return []
    return matches


def _historical_pr(run, pr, baseline, sources, lookup):
    """Live PR links can disappear or point to a later PR on the same branch."""
    links = run.get("pull_requests")
    if not isinstance(links, list) or len(links) > 1 or not _in_window(run, pr):
        return False
    if (
        not _instant(run["created_at"])
        <= _instant(run["run_started_at"])
        <= _instant(pr["merged_at"])
    ):
        return False
    head = pr["head"]
    matches = [
        p
        for p in sources
        if p["head"]["sha"] == head["sha"]
        and p["head"]["repo"]["full_name"] == head["repo"]["full_name"]
    ]
    if len(matches) != 1:
        return False
    original = matches[0]
    if not (
        original["number"] == pr["number"]
        and original["head"]["ref"] == head["ref"]
        and original["base"]["repo"]["full_name"] == pr["base"]["repo"]["full_name"]
        and original["base"]["ref"] == pr["base"]["ref"]
        and original["base"]["sha"] == pr["base"]["sha"] == baseline
        and original["merge_commit_sha"] == pr["merge_commit_sha"]
        and original["merged_at"] == pr["merged_at"]
    ):
        return False
    if not links:
        return True
    link = links[0]
    if link["number"] == pr["number"]:
        return link["head"]["sha"] == head["sha"] and link["base"]["sha"] == baseline
    if type(link["number"]) is not int or link["number"] <= pr["number"]:
        return False
    later = lookup(link["number"])
    return (
        later["number"] == link["number"]
        and _instant(later["created_at"]) > _instant(pr["merged_at"])
        and later["head"]["repo"]["full_name"] == head["repo"]["full_name"]
        and later["head"]["ref"] == head["ref"]
        and re.fullmatch("[0-9a-f]{40}", later["head"]["sha"]) is not None
        and later["head"]["sha"] == link["head"]["sha"] != head["sha"]
        and later["base"]["repo"]["full_name"] == pr["base"]["repo"]["full_name"]
        and later["base"]["ref"] == pr["base"]["ref"]
        and later["base"]["sha"] == link["base"]["sha"]
    )


def find_run(repo, target, pr, *, expected=None):
    import os

    # The queue setting is controlled by the protected workflow, never a PR input.
    settings = os.environ.get("CI_QUEUE_TARGETS", "")
    branches = settings.split(",") if settings else []
    require(set(branches) <= GATES.keys(), "Invalid queue policy")
    queued = target in branches
    event = "merge_group" if queued else "pull_request"
    path = f"repos/{repo}/actions/workflows/pr-checks.yml/runs?event={event}"
    if not queued:
        path += f"&head_sha={sha(pr['head']['sha'])}"
    rows = pages(path, "workflow_runs")
    if queued:
        matches = [r for r in rows if any(p["number"] == pr["number"] for p in r["pull_requests"])]
    else:
        matches = [r for r in rows if _in_window(r, pr)]
    # Ignore only the explicit title-only job. Never skip a broken candidate.
    for item in sorted(matches, key=lambda r: natural(r["run_number"]), reverse=True):
        rid = natural(item["id"])
        if not queued and item.get("conclusion") in ("success", "skipped"):
            jobs = pages(
                f"repos/{repo}/actions/runs/{rid}/attempts/{natural(item['run_attempt'])}/jobs",
                "jobs",
            )
            if any(
                j["name"] == "metadata-only" and j["conclusion"] == "skipped" for j in jobs
            ) and not any(j["name"] in GATES.values() for j in jobs):
                continue
        if expected is not None and not queued:
            require(
                all(
                    item[k] == expected[k]
                    for k in (
                        "id",
                        "run_number",
                        "run_attempt",
                        "created_at",
                        "head_sha",
                        "head_branch",
                        "conclusion",
                    )
                ),
                "Run listing changed",
            )
        return rid, event
    raise ValueError("Missing correlated run")


def landed(repo, target, commit, data):
    members = data["members"]
    require(len({m["number"] for m in members}) == len(members) > 0, "Empty or duplicate PR")
    if data["event"] == "pull_request":
        require(len(members) == 1 and members[0]["sha"] == data["source"], "Source mismatch")
    else:
        require(data["source"] == data["sha"], "Queue revision mismatch")
    cursor = commit
    landings = []
    for m in reversed(members):
        pr = api(f"repos/{repo}/pulls/{natural(m['number'])}")
        require(
            member(repo, target, pr) == m and pr["merged_at"] and pr["merge_commit_sha"] == cursor,
            "Unrelated merge",
        )
        obj = api(f"repos/{repo}/git/commits/{sha(cursor)}")
        require(
            obj["sha"] == cursor
            and len(obj["parents"]) == 2
            and obj["parents"][1]["sha"] == m["sha"],
            "Unproven merge parents",
        )
        if cursor == commit:
            require(obj["tree"]["sha"] == sha(data["tree"]), "Merged tree changed")
        landings.append(cursor)
        cursor = obj["parents"][0]["sha"]
    require(cursor == sha(data["baseline"]), "Base changed")
    root = api(f"repos/{repo}/git/trees/{data['tree']}")
    require(not root["truncated"] and root["sha"] == data["tree"], "Invalid root")
    actual = {x["path"]: sha(x["sha"]) for x in root["tree"] if x["path"] in INPUTS}
    require(len(actual) == len(INPUTS) and actual == data["inputs"], "Build inputs changed")
    return landings[::-1]


def remote_range(base, source):
    """Reconstruct git rev-list --first-parent --reverse base..source without a checkout."""
    path = f"repos/{OFFICIAL}/compare/{sha(base)}...{sha(source)}"
    parents = {}
    total = None
    for page in range(1, 101):
        result = api(f"{path}?per_page=100&page={page}")
        if total is None:
            total = natural(result["total_commits"])
        require(
            result["base_commit"]["sha"] == base
            and result["total_commits"] == result["ahead_by"] == total,
            "Dev comparison changed",
        )
        batch = result["commits"]
        for obj in batch:
            key = sha(obj["sha"])
            require(key not in parents and obj["parents"], "Invalid dev comparison")
            parents[key] = sha(obj["parents"][0]["sha"])
        if len(parents) == total:
            break
        require(len(batch) == 100 and len(parents) < total, "Incomplete dev comparison")
    require(len(parents) == total and source in parents, "Missing dev range")
    ordered = []
    while source in parents:
        ordered.append(source)
        source = parents.pop(source)
    require(source not in ordered, "Cyclic dev range")
    return ordered[::-1]


def dev_evidence(data, commit_range):
    """Bind each newly landed dev batch to its current, independently verified report."""
    results = []
    seen = set()
    for member in data["members"]:
        commits = [c for c in commit_range(data["baseline"], member["sha"]) if c not in seen]
        seen.update(commits)
        batches = []
        while commits:
            proof = verified_merge(data["repository"], "dev", commits[-1])
            covered = proof["landings"]
            require(covered and commits[-len(covered) :] == covered, "Dev range mismatch")
            del commits[-len(covered) :]
            batches.append(proof["report_sha256"])
        results.extend(reversed(batches))
    require(results and len(set(results)) == len(results), "Empty or repeated dev evidence")
    return results


def verified_merge(repo, target, commit):
    require(repo == OFFICIAL and target in GATES, "Wrong repository")
    prefix = f"repos/{repo}"
    rows = pages(f"{prefix}/commits/{sha(commit)}/pulls")
    pr = one(
        [
            p
            for p in rows
            if p["merged_at"] and p["merge_commit_sha"] == commit and p["base"]["ref"] == target
        ]
    )
    source = member(repo, target, pr)
    rid, event = find_run(repo, target, pr)
    endpoint = f"{prefix}/actions/runs/{rid}"
    run = api(endpoint)
    wf = api(f"{prefix}/actions/workflows/pr-checks.yml")
    require(
        run["id"] == rid
        and run["event"] == event
        and run["repository"]["full_name"] == run["head_repository"]["full_name"] == repo
        and run["path"] == wf["path"] == BRANCH_WORKFLOW
        and run["workflow_id"] == wf["id"]
        and run["status"] == "completed"
        and run["conclusion"] == "success",
        "Untrusted candidate",
    )
    attempt = natural(run["run_attempt"])
    job = job_for(repo, rid, attempt, GATES[target])
    require(
        job["head_sha"] == run["head_sha"]
        and job["status"] == "completed"
        and job["conclusion"] == "success",
        "Invalid gate",
    )
    for title in ("Run tier checks", "Record scope", "Upload evidence"):
        require(
            one([s for s in job["steps"] if s["name"] == title])["conclusion"] == "success",
            "Missing candidate step",
        )
    data, digest = report_for(repo, rid, attempt)
    validate_report(data, target, run, job)
    if event == "merge_group":
        require(
            sorted((p["number"], p["head"]["sha"], p["base"]["sha"]) for p in run["pull_requests"])
            == sorted((m["number"], m["sha"], data["baseline"]) for m in data["members"]),
            "Unrelated run",
        )
    require(data["members"][-1] == source, "Wrong landing")
    if event == "pull_request":
        require(
            run["head_branch"] == source["ref"]
            and data["workflow"] == f"{repo}/{BRANCH_WORKFLOW}@refs/pull/{source['number']}/merge"
            and _historical_pr(
                run,
                pr,
                data["baseline"],
                _source_rows(
                    repo,
                    pr,
                    run,
                    lambda path: api(f"{prefix}/{path}"),
                    lambda path: pages(f"{prefix}/{path}", max_pages=10),
                ),
                lambda n: api(f"{prefix}/pulls/{n}"),
            ),
            "Wrong PR",
        )
    else:
        require(
            run["head_branch"].startswith(f"gh-readonly-queue/{target}/")
            and data["workflow"].endswith("@refs/heads/" + run["head_branch"]),
            "Wrong queue",
        )
    # Freeze only a platform-verifiable candidate. Consumers need no temporary ref.
    cursor = data["sha"]
    for m in reversed(data["members"]):
        obj = api(f"{prefix}/git/commits/{sha(cursor)}")
        require(
            obj["sha"] == cursor
            and len(obj["parents"]) == 2
            and obj["parents"][1]["sha"] == m["sha"]
            and (cursor != data["sha"] or obj["tree"]["sha"] == data["tree"]),
            "Candidate input mismatch",
        )
        cursor = obj["parents"][0]["sha"]
    require(cursor == data["baseline"], "Candidate baseline drift")
    landings = landed(repo, target, commit, data)
    if target == "main":
        require(
            data.get("integration") == dev_evidence(data, remote_range), "Dev evidence mismatch"
        )
    final = api(endpoint)
    require(
        all(final[k] == run[k] for k in ("run_attempt", "status", "conclusion", "head_sha"))
        and find_run(repo, target, pr, expected=run) == (rid, event),
        "Run changed",
    )
    return dict(
        branch=target,
        head_branch=run["head_branch"],
        sha=commit,
        landings=landings,
        workflow_id=wf["id"],
        run_id=rid,
        attempt=attempt,
        job_id=job["id"],
        report_sha256=digest,
        **{
            k: data[k]
            for k in (
                "members",
                "event",
                "source",
                "baseline",
                "tree",
                "inputs",
                "workflow_sha",
                "workflow",
                "counts",
                "scope",
                "toolchain",
            )
        },
        integration=data.get("integration", []),
        candidate=data["sha"],
    )


if __name__ == "__main__":
    import sys

    branch, revision = sys.argv[1:]
    head = (
        api(f"repos/{OFFICIAL}/git/ref/heads/{branch}")["object"]["sha"]
        if branch in GATES
        else None
    )
    require(head == sha(revision), "Not the current branch head")
    print(json.dumps(verified_merge(OFFICIAL, branch, revision), indent=2))
