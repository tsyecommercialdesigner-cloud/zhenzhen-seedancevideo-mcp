"""Third-layer receipt. Only the release controller can audit platform identity."""

import json
import os
import platform
import subprocess
from pathlib import Path

import ci_platform as ci
from ci_platform import one, require

PATH = ".github/workflows/ci.yml"
TOOLS = {"python": "3.12.14", "uv": "0.12.9"}
STEPS = (
    "Check out PR merge candidate",
    "Verify candidate and select test layer",
    "Set up pinned uv",
    "Run selected PR tests",
    "Upload candidate evidence",
)


def parse(raw):
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "Duplicate evidence field")
        return dict(pairs)

    return json.loads(raw, object_pairs_hook=unique)


def results(data):
    require(data["scope"] in ("documentation", "regular") and data["reason"], "Unknown scope")
    groups = {}
    for group in ("contract", "integration"):
        row = data["counts"][group]
        require(
            all(
                type(row[k]) is int
                for k in ("discovered", "selected", "executed", "passed", "failed", "skipped")
            )
            and row["discovered"] >= row["selected"] == row["executed"] == row["passed"] > 0
            and row["failed"] == row["skipped"] == 0
            and (data["scope"] == "documentation" or row["selected"] == row["discovered"]),
            "Incomplete " + group,
        )
        groups[group] = dict(row, conclusion="success")
    return groups


def capture(data, target):
    e = os.environ
    pr = parse(Path(e["GITHUB_EVENT_PATH"]).read_bytes())["pull_request"]
    inputs = ci.local_inputs(target)
    tools = dict(
        python=platform.python_version(),
        uv=subprocess.check_output(["uv", "--version"], text=True).split()[1],
    )
    require(tools == TOOLS and target == e["GITHUB_SHA"], "CI input drift")
    report = dict(
        schema=1,
        repository=e["GITHUB_REPOSITORY"],
        repository_id=int(e["GITHUB_REPOSITORY_ID"]),
        event=e["GITHUB_EVENT_NAME"],
        pr=pr["number"],
        workflow=PATH,
        workflow_sha=e["GITHUB_WORKFLOW_SHA"],
        run_id=int(e["GITHUB_RUN_ID"]),
        attempt=int(e["GITHUB_RUN_ATTEMPT"]),
        job=e["GITHUB_JOB"],
        candidate=target,
        tree=subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip(),
        tools=tools,
        inputs=inputs,
        scope=data["scope"],
        reason=data["reason"],
        counts=results(data),
    )
    for side in ("base", "head"):
        row = pr[side]
        report[side] = dict(ref=row["ref"], sha=row["sha"], repo=row["repo"]["full_name"])
    Path(e["RUNNER_TEMP"], "evidence.json").write_text(
        json.dumps(report, sort_keys=True), encoding="utf8"
    )


def verify_graph(report, commit, objects):
    source = ci.sha(report["head"]["sha"])
    parents = [ci.sha(report["base"]["sha"]), source]
    tree = ci.sha(report["tree"])
    for ref in (commit, report["candidate"], source):
        obj = objects(ci.sha(ref))
        require(obj["sha"] == ref and obj["tree"]["sha"] == tree, "Candidate tree drift")
        if ref != source:
            require([p["sha"] for p in obj["parents"]] == parents, "Candidate parents changed")


def verify(repo, commit, rid, control):
    require(repo == ci.OFFICIAL, "Foreign release")
    root = f"repos/{repo}"
    actions = root + "/actions"
    pr = one(
        [
            p
            for p in ci.pages(f"{root}/commits/{ci.sha(commit)}/pulls")
            if p["merged_at"] and p["merge_commit_sha"] == commit
        ]
    )
    run = ci.api(f"{actions}/runs/{ci.natural(rid)}")
    workflow = ci.api(actions + "/workflows/ci.yml")
    attempt = ci.natural(run["run_attempt"])
    r, artifact = ci.report_for(repo, rid, attempt, quality=True)
    source = ci.sha(pr["head"]["sha"])
    baseline = ci.sha(r["base"]["sha"])
    number = ci.natural(pr["number"])
    event = run["event"]
    queue = event == "merge_group"
    require(
        event in ("pull_request", "merge_group")
        and r["event"] == event
        and run["repository"]["full_name"] == run["head_repository"]["full_name"] == repo
        and r["repository_id"] == run["repository"]["id"]
        and r["repository"] == repo
        and r["schema"] == 1
        and r["pr"] == number
        and r["job"] == "gate"
        and pr["base"]["repo"]["full_name"] == pr["head"]["repo"]["full_name"] == repo
        and pr["head"]["ref"] == "dev"
        and pr["base"]["ref"] == "main"
        and r["head"] == dict(repo=repo, ref="dev", sha=source)
        and r["base"] == dict(repo=repo, ref="main", sha=baseline)
        and r["workflow"] == run["path"] == workflow["path"] == PATH
        and workflow["id"] == run["workflow_id"]
        and r["workflow_sha"] == r["candidate"]
        and r["run_id"] == run["id"] == rid
        and r["attempt"] == attempt
        and run["status"] == "completed"
        and run["conclusion"] == "success",
        "Untrusted candidate",
    )
    if not queue and run["pull_requests"] == []:
        # GitHub removes live links after merge. Require independent historical joins.
        require(
            pr.get("state") == "closed"
            and pr["base"]["sha"] == baseline
            and bool(run.get("run_started_at")),
            "Incomplete historical PR",
        )
        rows = ci._source_rows(
            repo,
            pr,
            run,
            lambda path: ci.api(f"{root}/{path}"),
            lambda path: ci.pages(f"{root}/{path}"),
        )
        link = one([row for row in rows if row["head"]["sha"] == source])
        require(
            link["id"] == pr["id"]
            and link["state"] == "closed"
            and link["created_at"] == pr["created_at"]
            and ci._historical_pr(run, pr, baseline, rows, lambda n: ci.api(f"{root}/pulls/{n}")),
            "Historical PR association mismatch",
        )
    else:
        link = one(run["pull_requests"])
    require(link["number"] == number, "Ambiguous PR")
    for side, ref, revision in (("head", "dev", source), ("base", "main", baseline)):
        linked = link[side]
        require(
            linked["ref"] == ref
            and linked["sha"] == revision
            and linked["repo"]["id"] == pr[side]["repo"]["id"] == run["repository"]["id"]
            and linked["repo"].get("full_name", repo) == repo,
            "PR association mismatch",
        )
    if queue:
        require(run["head_sha"] == r["candidate"], "Queue mismatch")
    else:
        require(
            run["head_sha"] == source
            and run["head_branch"] == "dev"
            and run["display_title"] == f"PR #{number} / main / {baseline}",
            "Run mismatch",
        )
    listing = ci.pages(
        f"{actions}/workflows/ci.yml/runs?event={event}&head_sha={ci.sha(run['head_sha'])}",
        "workflow_runs",
    )
    rows = [
        x
        for x in listing
        if x["head_sha"] == run["head_sha"]
        and ci._instant(pr["created_at"])
        <= ci._instant(x["created_at"])
        <= ci._instant(pr["merged_at"])
    ]
    latest = max(rows, key=lambda x: x["run_number"])
    require(latest["id"] == rid and latest["run_attempt"] == attempt, "Superseded candidate")
    job = ci.job_for(repo, rid, attempt, "quality")
    check = ci.api(f"{root}/check-runs/{ci.natural(job['id'])}")
    require(
        check["app"]["id"] == 15368
        and check["name"] == "quality"
        and check["conclusion"] == "success"
        and check["id"] == job["id"]
        and check["check_suite"]["id"] == run["check_suite_id"]
        and check["head_sha"] == job["head_sha"] == run["head_sha"]
        and job["status"] == "completed"
        and job["conclusion"] == "success"
        and ci._instant(job["completed_at"])
        <= ci._instant(run["updated_at"])
        <= ci._instant(pr["merged_at"]),
        "Quality identity or time",
    )
    for name in STEPS:
        require(
            one([s for s in job["steps"] if s["name"] == name])["conclusion"] == "success",
            "Missing quality step",
        )
    verify_graph(r, commit, lambda ref: ci.api(f"{root}/git/commits/{ref}"))
    tree = ci.api(f"{root}/git/trees/{r['tree']}")
    require(
        not tree["truncated"]
        and tree["sha"] == r["tree"]
        and r["inputs"] == {x["path"]: x["sha"] for x in tree["tree"] if x["path"] in ci.INPUTS}
        and set(r["inputs"]) == set(ci.INPUTS)
        and r["tools"] == TOOLS,
        "Build inputs changed",
    )
    if control != commit:
        controller = ci.api(f"{root}/git/commits/{ci.sha(control)}")
        definition = ci.api(f"{root}/git/trees/{ci.sha(controller['tree']['sha'])}")
        require(not definition["truncated"], "Incomplete definition")
        for name in (".github", "scripts", "maintenance"):
            require(
                one([x for x in definition["tree"] if x["path"] == name])["sha"]
                == r["inputs"][name],
                "Controller drift",
            )
    require(r["counts"] == results(r), "Results changed")
    return dict(
        r,
        artifact=artifact,
        job_id=job["id"],
        workflow_id=workflow["id"],
        app_id=15368,
        conclusion="success",
        merged=commit,
    )
