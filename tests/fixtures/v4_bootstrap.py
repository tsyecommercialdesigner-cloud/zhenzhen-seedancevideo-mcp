"""Pinned, standard-library-only Windows bootstrap shared by the installed CLI."""

import argparse
import hashlib
import http.client
import io
import json
import re
import stat
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

REPO = "tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp"
API = f"https://api.github.com/repos/{REPO}/"
PROOF = "qualification.json"
SUMS = "SHA256SUMS.txt"


class EvidenceError(ValueError):
    """Only emit constant diagnostics, never remote strings or signed locations."""


def check(ok, code="EVIDENCE_MISMATCH"):
    if not ok:
        raise EvidenceError(code)


def fetch(url, limit=4_000_000):
    for i in range(4):
        part = urlsplit(url)
        check(
            part.scheme == "https"
            and part.netloc
            in (
                "api.github.com",
                "github.com",
                "release-assets.githubusercontent.com",
                "objects.githubusercontent.com",
            ),
            "UNSAFE_REDIRECT",
        )
        conn = http.client.HTTPSConnection(part.netloc, timeout=35)
        try:
            conn.request(
                "GET",
                part.path + ("?" + part.query if part.query else ""),
                headers={"User-Agent": "seedance-maintenance"},
            )
            with conn.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308):
                    url = response.getheader("Location") or ""
                    continue
                if response.status in (403, 429):
                    retry = response.getheader("Retry-After")
                    reset = response.getheader("X-RateLimit-Reset")
                    hint = "ACCESS_DENIED check-public-access"
                    if (
                        response.status == 429
                        or response.getheader("X-RateLimit-Remaining") == "0"
                        or retry
                    ):
                        hint = "RATE_LIMIT retry-later"
                        if retry and retry.isdecimal():
                            hint += f" seconds={int(retry)}"
                        elif reset and reset.isdecimal():
                            hint += f" epoch={int(reset)}"
                    raise EvidenceError(hint)
                check(response.status == 200, "PUBLIC_REQUEST_FAILED check-release")
                size = response.getheader("Content-Length")
                check(size is None or int(size) <= limit, "SIZE_LIMIT")
                raw = response.read(limit + 1)
                check(
                    len(raw) <= limit and (size is None or len(raw) == int(size)),
                    "INCOMPLETE_RESPONSE",
                )
                return raw
        except (OSError, http.client.HTTPException):
            if i:
                raise EvidenceError("NETWORK_FAILURE retry-later") from None
        finally:
            conn.close()
    raise EvidenceError("REDIRECT_LIMIT")


def api(path):
    return json.loads(fetch(API + path))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def one(rows):
    check(len(rows) == 1, "MISSING_OR_DUPLICATE")
    return rows[0]


def pages(path, field=None):
    result = []
    for page in range(1, 11):
        sep = "&" if "?" in path else "?"
        value = api(f"{path}{sep}per_page=100&page={page}")
        rows = value[field] if field else value
        check(isinstance(rows, list) and len(rows) <= 100)
        result.extend(rows)
        if len(rows) < 100:
            check(
                len({v["id"] for v in result}) == len(result)
                and (not field or value["total_count"] == len(result))
            )
            return result
    raise EvidenceError("INCOMPLETE_PAGES")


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


def check_candidate(main, sha):
    check(
        main["branch"] == "main"
        and main["sha"] == sha
        and main["event"] in ("pull_request", "merge_group")
        and re.fullmatch("[0-9a-f]{64}", main["report_sha256"])
        and main["candidate"] == main["workflow_sha"]
        and main.get("toolchain", {}).get("uv") == "0.12.9"
        and main["toolchain"].get("python") == "3.12.14"
        and main["toolchain"].get("project_env") is True
        and main["toolchain"].get("managed_base") is True
        and main["scope"] in ("regular", "documentation"),
        "INVALID_CANDIDATE",
    )
    for value in (main["tree"], main["baseline"], main["candidate"], *main["inputs"].values()):
        check(re.fullmatch("[0-9a-f]{40}", value))
    check(
        set(main["inputs"])
        == {
            "uv.lock",
            "pyproject.toml",
            ".python-version",
            "scripts",
            ".github",
            "src",
            "maintenance",
            "tests",
        }
    )
    reports = main.get("integration")
    check(
        isinstance(reports, list)
        and reports
        and all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in reports)
        and len(set(reports)) == len(reports),
        "INVALID_DEV_EVIDENCE",
    )
    groups = {"contract", "integration"}
    check(groups.issubset(main["counts"]), "INCOMPLETE_GATE")
    for name, row in main["counts"].items():
        if name not in groups:
            check(
                name in {"unit", "component", "release_only"}
                and all(
                    type(row.get(k)) is int and row[k] == 0
                    for k in ("selected", "executed", "passed", "failed", "skipped")
                ),
                "CROSS_TIER",
            )
            continue
        check(
            all(
                type(row[k]) is int
                for k in ("discovered", "selected", "executed", "passed", "failed", "skipped")
            )
            and (main["scope"] == "documentation" or row["discovered"] == row["selected"])
            and row["discovered"] >= row["selected"] == row["executed"] == row["passed"] > 0
            and row["failed"] == row["skipped"] == 0,
            "INCOMPLETE_GATE",
        )
    members = main["members"]
    check(len({m["number"] for m in members}) == len(members) == len(main["landings"]) > 0)
    if main["event"] == "pull_request":
        check(
            len(members) == 1
            and main["source"] == members[0]["sha"]
            and main["head_branch"] == "dev"
        )
    else:
        check(
            main["source"] == main["candidate"]
            and main["head_branch"].startswith("gh-readonly-queue/main/")
        )
    cursor = main["baseline"]
    for member, commit in zip(members, main["landings"], strict=True):
        number = member["number"]
        check(type(number) is int and number > 0 and re.fullmatch("[0-9a-f]{40}", commit))
        pr = api(f"pulls/{number}")
        check(
            pr["number"] == number
            and pr["merged_at"]
            and pr["merge_commit_sha"] == commit
            and pr["head"]["repo"]["full_name"] == pr["base"]["repo"]["full_name"] == REPO
            and pr["base"]["ref"] == "main"
            and pr["head"]["ref"] == member["ref"] == "dev"
            and pr["head"]["sha"] == member["sha"],
            "PR_CONFLICT",
        )
        obj = api("git/commits/" + commit)
        check(
            obj["sha"] == commit
            and [x["sha"] for x in obj["parents"]] == [cursor, member["sha"]]
            and (commit != sha or obj["tree"]["sha"] == main["tree"]),
            "MERGE_CONFLICT",
        )
        cursor = commit
    check(
        cursor == sha
        and workflow(main["run_id"], main["attempt"], main["source"], main)
        == (main["job_id"], main["workflow_id"]),
        "GATE_CONFLICT",
    )


def workflow(rid, attempt, head, candidate=None):
    name = "pr-checks.yml" if candidate else "release.yml"
    wf = api("actions/workflows/" + name)
    check(type(rid) is int and rid > 0 and type(attempt) is int and attempt > 0)
    endpoint = f"actions/runs/{rid}"
    run = api(endpoint)
    check(
        run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPO
        and run["id"] == rid
        and run["run_attempt"] == attempt
        and run["event"] == (candidate["event"] if candidate else "workflow_dispatch")
        and run["head_branch"] == (candidate["head_branch"] if candidate else "main")
        and run["head_sha"] == head
        and re.fullmatch("[a-f0-9]{40}", head)
        and run["workflow_id"] == wf["id"]
        and wf["path"] == run["path"] == ".github/workflows/" + name
        and run["status"] == "completed"
        and run["conclusion"] == "success",
        "UNQUALIFIED_RUN",
    )
    if candidate and candidate["event"] == "pull_request":
        number = candidate["members"][0]["number"]
        pr = api(f"pulls/{number}")
        check(
            candidate.get("workflow") == f"{REPO}/{wf['path']}@refs/pull/{number}/merge"
            and pr["number"] == number
            and pr["merge_commit_sha"] == candidate["sha"]
            and _historical_pr(
                run,
                pr,
                candidate["baseline"],
                _source_rows(REPO, pr, run, api, pages),
                lambda n: api(f"pulls/{n}"),
            ),
            "UNRELATED_RUN",
        )
        rows = pages(
            f"actions/workflows/{name}/runs?event=pull_request&head_sha={head}", "workflow_runs"
        )
        for row in sorted(
            (r for r in rows if _in_window(r, pr)), key=lambda r: r["run_number"], reverse=True
        ):
            if row["id"] == rid:
                check(
                    all(
                        row[k] == run[k]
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
                    "RUN_LIST_MISMATCH",
                )
                break
            check(row["conclusion"] in ("success", "skipped"), "NEWER_RUN")
            other = pages(f"actions/runs/{row['id']}/attempts/{row['run_attempt']}/jobs", "jobs")
            check(
                any(j["name"] == "metadata-only" and j["conclusion"] == "skipped" for j in other)
                and not any(
                    j["name"] in ("dev-unit-component", "main-contract-integration") for j in other
                ),
                "NEWER_RUN",
            )
        else:
            raise EvidenceError("MISSING_RUN")
    elif candidate:
        check(
            sorted(
                (p["number"], p["head"]["sha"], p["base"]["sha"])
                for p in run.get("pull_requests", [])
            )
            == sorted((m["number"], m["sha"], candidate["baseline"]) for m in candidate["members"]),
            "UNRELATED_RUN",
        )
    jobs = pages(f"{endpoint}/attempts/{attempt}/jobs", "jobs")
    required = (
        ["main-contract-integration"]
        if candidate
        else ["regression", "candidate", "draft", "publish"]
    )
    for key in required:
        job = one([j for j in jobs if j["name"] == key])
        check(
            job["run_id"] == rid
            and job.get("run_attempt", attempt) == attempt
            and job["head_sha"] == head
            and job["status"] == "completed"
            and job["conclusion"] == "success",
            "UNQUALIFIED_JOB",
        )
    first = one([j for j in jobs if j["name"] == required[0]])
    for step in (
        ["Run tier checks", "Record scope", "Upload evidence"]
        if candidate
        else [
            "Validate and build",
            "Upload packages",
            "Freeze qualification",
            "Upload qualification",
        ]
    ):
        check(
            one([s for s in first["steps"] if s["name"] == step])["conclusion"] == "success",
            "MISSING_STEP",
        )
    return first["id"], wf["id"]


def artifact(tag, name, pin):
    check(
        re.fullmatch(r"v\d+\.\d+\.\d+", tag)
        and re.fullmatch(r"[\w.-]+", name)
        and 0 < pin["size"] <= 100_000_000
    )
    raw = fetch(f"https://github.com/{REPO}/releases/download/{tag}/{name}", pin["size"])
    check(len(raw) == pin["size"] and digest(raw) == pin["sha256"], "BAD_DOWNLOAD")
    return raw


def release_info(tag, sha):
    check(re.fullmatch(r"v\d+\.\d+\.\d+", tag) and re.fullmatch("[a-f0-9]{40}", sha))
    ref = api("git/ref/tags/" + tag)["object"]
    for _ in range(4):
        if ref["type"] == "commit":
            break
        check(ref["type"] == "tag" and re.fullmatch("[a-f0-9]{40}", ref["sha"]))
        ref = api("git/tags/" + ref["sha"])["object"]
    info = api("releases/tags/" + tag)
    check(
        ref["type"] == "commit"
        and ref["sha"] == sha
        and info["tag_name"] == info["name"] == tag
        and info["draft"] is False
        and info["prerelease"] is False
        and info["published_at"]
        and info["target_commitish"] == sha,
        "RELEASE_IDENTITY",
    )
    return {a["name"]: a for a in unique_assets(info)}


def unique_assets(info):
    check(type(info["id"]) is int and info["id"] > 0)
    rows = pages(f"releases/{info['id']}/assets")
    check(len({a["name"] for a in rows}) == len(rows))
    return rows


def match_assets(assets, files):
    check(set(assets) == set(files), "ASSET_SET")
    for name, pin in files.items():
        a = assets[name]
        check(
            a["state"] == "uploaded"
            and a["size"] == pin["size"] > 0
            and re.fullmatch("[a-f0-9]{64}", pin["sha256"])
            and a["digest"] == "sha256:" + pin["sha256"],
            "ASSET_CONFLICT",
        )


def audit(tag, sha, proof_pin, zip_pin):
    assets = release_info(tag, sha)
    proof = json.loads(artifact(tag, PROOF, proof_pin))
    version = tag[1:]
    bundle = f"seedance-maintenance-{version}-win_amd64.zip"
    stem = "zhenzhen_seedancevideo_mcp-" + version
    files = proof["files"]
    check(
        proof["schema"] == 4
        and type(proof.get("artifact_id")) is int
        and proof["artifact_id"] > 0
        and re.fullmatch("[a-f0-9]{64}", proof.get("matrix_sha256", ""))
        and "main_run_id" not in proof
        and proof["repository"] == REPO
        and proof["tag"] == tag
        and proof["sha"] == sha
        and proof["maintenance_version"] == proof["version"] == version
        and set(files) == {bundle, SUMS, stem + ".tar.gz", stem + "-py3-none-any.whl"}
        and files[bundle] == zip_pin,
        "PROOF_CONFLICT",
    )
    match_assets(assets, {**files, PROOF: proof_pin})
    head = api("git/ref/heads/main")["object"]["sha"]
    if head != sha:
        check(re.fullmatch("[a-f0-9]{40}", head))
        comparison = api(f"compare/{sha}...{head}")
        check(comparison["status"] == "ahead" and comparison["merge_base_commit"]["sha"] == sha)
    check_candidate(proof["main"], sha)
    check(
        workflow(proof["run_id"], proof["attempt"], proof["workflow_sha"])[0]
        == proof["regression_job"]
    )
    sums = artifact(tag, SUMS, files[SUMS]).decode("utf-8-sig").splitlines()
    check(
        sorted([h.lower(), n.removeprefix("*")] for h, n in (line.split() for line in sums))
        == sorted([v["sha256"], k] for k, v in files.items() if k != SUMS),
        "CHECKSUMS",
    )
    return proof


def unpack(raw, proof, folder):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        check(
            len(names) == len(set(n.casefold() for n in names))
            and len(names) < 200
            and sum(i.file_size for i in z.infolist()) <= 150_000_000,
            "ARCHIVE_LIMIT",
        )
        for item in z.infolist():
            check(
                not stat.S_ISLNK(item.external_attr >> 16)
                and (
                    item.filename in ("manifest.json", "matrix.json", "LICENSES.txt")
                    or re.fullmatch(r"wheels/[a-zA-Z0-9_.+-]+\.whl", item.filename)
                ),
                "ARCHIVE_PATH",
            )
        manifest = json.loads(z.read("manifest.json"))
        check(set(manifest) == set(names) - {"manifest.json"})
        for name, pin in manifest.items():
            check(
                pin == dict(size=z.getinfo(name).file_size, sha256=digest(z.read(name))),
                "MEMBER_DIGEST",
            )
        matrix = z.read("matrix.json")
        meta = json.loads(matrix)
        check(
            digest(matrix) == proof["matrix_sha256"]
            and meta["platform"] == "win_amd64"
            and meta["maintenance"] == meta["target"] == proof["version"]
        )
        wheel = one([n for n in names if n.startswith("wheels/zhenzhen_seedance_maintenance-")])
        check(wheel == f"wheels/zhenzhen_seedance_maintenance-{proof['version']}-py3-none-any.whl")
        with zipfile.ZipFile(io.BytesIO(z.read(wheel))) as inner:
            check(
                inner.read("seedance_maintenance/matrix.json") == matrix
                and inner.read("seedance_maintenance/bootstrap.py") == Path(__file__).read_bytes(),
                "TOOL_IDENTITY",
            )
        z.extractall(folder)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("sha")
    parser.add_argument("proof_size", type=int)
    parser.add_argument("proof_hash")
    parser.add_argument("zip_size", type=int)
    parser.add_argument("zip_hash")
    parser.add_argument("home", type=Path)
    a = parser.parse_args()
    pin = dict(size=a.zip_size, sha256=a.zip_hash)
    proof = audit(a.tag, a.sha, dict(size=a.proof_size, sha256=a.proof_hash), pin)
    name = f"seedance-maintenance-{a.tag[1:]}-win_amd64.zip"
    raw = artifact(a.tag, name, pin)
    dest = a.home / a.tag / a.zip_hash
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / "verified"
        unpack(raw, proof, staged)
        (staged / name).write_bytes(raw)
        if dest.exists():
            for path in [dest, *dest.rglob("*")]:
                check(not path.is_symlink() and not path.is_junction(), "CACHE_LINK")

            def contents(root):
                return {
                    p.relative_to(root): digest(p.read_bytes())
                    for p in root.rglob("*")
                    if p.is_file()
                }

            check(contents(dest) == contents(staged), "CACHE_CHANGED")
        else:
            staged.rename(dest)
    print(dest)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            "BOOTSTRAP_FAILED",
            str(error) if type(error) is EvidenceError else "check-release-and-storage",
            file=sys.stderr,
        )
        sys.exit(1)
