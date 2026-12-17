"""Read-only PR and queue checks. No push grants promotion."""

import json
import os
import subprocess
import sys
from pathlib import Path

import ci_platform as ci
from ci_check import branch_check
from ci_evidence import Record, command


def plan(event, payload, revision, checked_out):
    ci.require(ci.sha(revision) == checked_out and int(revision, 16), "Checkout mismatch")
    if event == "pull_request":
        action = payload["action"]
        ci.require(
            action in ("opened", "synchronize", "reopened", "ready_for_review")
            or (action == "edited" and "base" in payload["changes"]),
            "No candidate update",
        )
        pr = payload["pull_request"]
        target = pr["base"]["ref"]
        base = pr["base"]["sha"]
        source = ci.sha(pr["head"]["sha"])
    elif event == "merge_group":
        group = payload["merge_group"]
        target = group["base_ref"].removeprefix("refs/heads/")
        ci.require(
            group["head_sha"] == revision
            and group["base_ref"] == f"refs/heads/{target}"
            and group["head_ref"].startswith(f"refs/heads/gh-readonly-queue/{target}/"),
            "Queue identity",
        )
        base = group["base_sha"]
        source = revision
    else:
        raise ValueError("Unsupported event")
    ci.require(target in ci.GATES and int(ci.sha(base), 16) > 0, "Invalid target")
    record = Record(target, event, target, base, source, schema=3)
    return record


def current(data, payload):
    repo, target, revision, base = (data[k] for k in ("repository", "target", "sha", "baseline"))
    ci.require(
        repo == ci.OFFICIAL and payload["repository"]["full_name"] == repo, "Wrong repository"
    )
    prefix = f"repos/{repo}"
    ci.require(
        ci.api(f"{prefix}/git/ref/heads/{target}")["object"]["sha"] == base, "Baseline moved"
    )
    queue = data["event"] == "merge_group"
    if queue:
        ref = payload["merge_group"]["head_ref"]
        ci.require(
            ci.api(f"{prefix}/git/ref/{ref[5:]}")["object"]["sha"] == revision, "Queue moved"
        )
        # Follow the actual first-parent order, not the order of paginated API results.
        parents = ci.chain(revision, base)
    else:
        parents = [(revision, base, data["source"])]
        ci.require(ci.parents(revision) == [base, data["source"]], "PR merge parents")
    members = []
    for commit, _, source in parents:
        if queue:
            rows = ci.pages(f"{prefix}/commits/{source}/pulls")
            number = ci.one(
                [
                    p
                    for p in rows
                    if p["state"] == "open"
                    and p["base"]["ref"] == target
                    and p["head"]["sha"] == source
                ]
            )["number"]
        else:
            number = payload["number"]
        pr = ci.api(f"{prefix}/pulls/{ci.natural(number)}")
        ci.require(
            pr["state"] == "open"
            and not pr["draft"]
            and pr["number"] == number
            and pr["base"]["sha"] == base
            and pr["head"]["sha"] == source,
            "Stale PR",
        )
        member = ci.member(repo, target, pr)
        if not queue:
            ci.require(
                pr["merge_commit_sha"] == commit
                and member == ci.member(repo, target, payload["pull_request"]),
                "Replaced PR",
            )
        members.append(member)
    ci.require(len({m["number"] for m in members}) == len(members) > 0, "Duplicate member")
    return members


def promotion(data):
    if data["target"] != "main":
        return []

    def local_range(base, source):
        return subprocess.check_output(
            ["git", "rev-list", "--first-parent", "--reverse", f"{base}..{source}"],
            text=True,
        ).splitlines()

    return ci.dev_evidence(data, local_range)


def toolchain():
    executable = Path(sys.executable)
    expected = Path(command("uv", "python", "find", "--managed-python", "--system", "3.12.14"))
    actual = {
        "python": sys.version.split()[0],
        "uv": command("uv", "--version").split()[1],
        "project_env": executable.is_relative_to(Path.cwd() / ".venv"),
        "managed_base": Path(sys.base_prefix).samefile(expected.parent),
    }
    print("Toolchain", json.dumps(actual))
    ci.require(
        sys.version_info[:3] == (3, 12, 14)
        and sys.prefix != sys.base_prefix
        and actual["project_env"]
        and actual["managed_base"]
        and actual["uv"] == "0.12.9",
        "Unexpected environment",
    )
    return actual


def execute(record, payload):
    data = record.data
    repo, revision = data["repository"], data["sha"]
    with record.step("identity"):
        data["members"] = current(data, payload)
        data["inputs"] = ci.local_inputs(revision)
        data["toolchain"] = toolchain()
        ci.require(
            data["workflow_sha"] == revision
            and data["workflow"].startswith(f"{repo}/{ci.BRANCH_WORKFLOW}@"),
            "Workflow drift",
        )
    with record.step("layer"):
        code = branch_check(
            data["target"],
            data["baseline"],
            revision,
            lookup_dev=lambda tag: ci.merged_source(repo, tag),
            record=record,
        )
        if code:
            raise subprocess.CalledProcessError(code, "tier checks")
    with record.step("promotion"):
        data["integration"] = promotion(data)
        ci.require(
            data["members"] == current(data, payload)
            and command("git", "rev-parse", "HEAD") == revision,
            "Candidate changed",
        )


def main():
    env = os.environ
    payload = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf8"))
    record = plan(
        env["GITHUB_EVENT_NAME"], payload, env["GITHUB_SHA"], command("git", "rev-parse", "HEAD")
    )
    with record.persist(Path(env["RUNNER_TEMP"]) / "evidence.json"):
        job = ci.job_for(
            env["GITHUB_REPOSITORY"],
            env["GITHUB_RUN_ID"],
            env["GITHUB_RUN_ATTEMPT"],
            ci.GATES[record.data["target"]],
        )
        record.identify(job["id"])
        execute(record, payload)


if __name__ == "__main__":
    main()
