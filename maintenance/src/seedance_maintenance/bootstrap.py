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
        value = api(f"{path}?per_page=100&page={page}")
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
    if candidate:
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
