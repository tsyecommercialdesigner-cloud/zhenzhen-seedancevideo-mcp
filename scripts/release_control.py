"""Release control from the dispatch commit. No build or package imports in write jobs."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import ci_acceptance as acceptance
import ci_handoff as handoff
import ci_package_gate as gate
import ci_platform as ci
import installer_release as setup
import quality_gate
from ci_platform import require

REPOSITORY = "tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp"
SUMS = "SHA256SUMS.txt"
PROOF = "qualification.json"


def verify_assets(folder, version):
    """Reject missing, extra, mismatched or path-bearing checksum entries."""
    folder = Path(folder)
    expected = {
        f"zhenzhen_seedancevideo_mcp-{version}.tar.gz",
        f"zhenzhen_seedancevideo_mcp-{version}-py3-none-any.whl",
    }
    expected.add(f"seedance-maintenance-{version}-win_amd64.zip")
    entries = {}
    for line in (folder / "SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?([^/\\]+)", line.strip())
        if not match or match[2] in entries:
            raise ValueError("Malformed checksum manifest")
        entries[match[2]] = match[1].lower()
    if set(entries) != expected:
        raise ValueError("Unexpected release asset set")
    for name, expected_hash in entries.items():
        file = folder / name
        if (
            file.is_symlink()
            or not file.is_file()
            or hashlib.sha256(file.read_bytes()).hexdigest() != expected_hash
        ):
            raise ValueError("Candidate asset digest mismatch")
    return entries


def version_at(root):
    with (Path(root) / "pyproject.toml").open("rb") as file:
        version = tomllib.load(file)["project"]["version"]
    if not re.fullmatch(r"[0-9A-Za-z.]+", version):
        raise ValueError("Invalid project version")
    return version


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe(folder, version):
    hashes = verify_assets(folder, version)
    hashes[SUMS] = digest(folder / SUMS)
    return {name: dict(sha256=h, size=(folder / name).stat().st_size) for name, h in hashes.items()}


def inputs(env, workflow):
    require(
        env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
        and env["GITHUB_REF"] == "refs/heads/main"
        and env["GITHUB_REF_PROTECTED"] == "true"
        and env["GITHUB_REPOSITORY"] == REPOSITORY
        and env["GITHUB_WORKFLOW_REF"] == f"{REPOSITORY}/{workflow}@refs/heads/main"
        and env["GITHUB_SHA"] == ci.sha(env["GITHUB_WORKFLOW_SHA"])
        and env["RELEASE_ENABLED"] == "true"
        and env["GITHUB_RUN_ATTEMPT"] == "1",
        "Unapproved dispatcher",
    )
    return quality_gate.parse(Path(env["GITHUB_EVENT_PATH"]).read_bytes())["inputs"]


def dispatch(env) -> tuple[dict, str]:
    params = inputs(env, ci.RELEASE_WORKFLOW)
    require(
        set(params) == {"target_sha", "tag", "quality_run_id", "notes", "acceptance_reviewed"}
        and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", params["tag"])
        and params["acceptance_reviewed"] == "true"
        and params["notes"].strip(),
        "Invalid release request",
    )
    return dict(
        repository=REPOSITORY,
        sha=ci.sha(params["target_sha"]),
        tag=params["tag"],
        quality_run_id=ci.natural(params["quality_run_id"]),
        workflow_sha=env["GITHUB_WORKFLOW_SHA"],
        run_id=ci.natural(env["GITHUB_RUN_ID"]),
        attempt=ci.natural(env["GITHUB_RUN_ATTEMPT"]),
        notes_sha256=hashlib.sha256(params["notes"].encode()).hexdigest(),
    ), params["notes"]


def metadata(project, lock):
    version = project["project"]["version"]
    require(
        project["project"]["name"] == "zhenzhen-seedancevideo-mcp"
        and re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}(?:\.dev[0-9]+)?", version),
        "Invalid version",
    )
    entry = ci.one([p for p in lock["package"] if p["name"] == project["project"]["name"]])
    require(entry["version"] == version and entry["source"] == {"editable": "."}, "Unexpected lock")
    return version


def qualify(identity, *, current=False):
    repo = identity["repository"]
    sha = identity["sha"]
    head = ci.sha(ci.api(f"repos/{repo}/git/ref/heads/main")["object"]["sha"])
    if current:
        require(head == sha == identity["workflow_sha"], "Release target changed")
    if head != sha:
        comparison = ci.api(f"repos/{repo}/compare/{sha}...{head}")
        require(
            comparison["merge_base_commit"]["sha"] == sha and comparison["status"] == "ahead",
            "Target outside main",
        )
    candidate = quality_gate.verify(repo, sha, identity["quality_run_id"], identity["workflow_sha"])

    def read(name):
        blob = ci.api(f"repos/{repo}/contents/{name}?ref={sha}")
        require(blob["type"] == "file" and blob["encoding"] == "base64", "Unexpected metadata")
        return tomllib.loads(base64.b64decode(blob["content"]).decode())

    version = metadata(read("pyproject.toml"), read("uv.lock"))
    require(
        identity["tag"] == "v" + version and version not in ("0.1.0", "0.1.1", "0.1.2"),
        "Tag conflict",
    )
    tool = read("maintenance/pyproject.toml")["project"]
    lock = ci.one(
        [
            x
            for x in read("maintenance/uv.lock")["package"]
            if x["name"] == "zhenzhen-seedance-maintenance"
        ]
    )
    require(
        tool["name"] == lock["name"]
        and tool["version"] == lock["version"] == version
        and lock["source"] == {"editable": "."},
        "Maintenance lock",
    )
    return dict(identity, version=version, main=candidate)


def output(**values):
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf8") as stream:
        for key, value in values.items():
            require(re.fullmatch(r"[a-zA-Z0-9.]+", str(value)), "Invalid output")
            print(f"{key}={value}", file=stream)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def proof_for(data, folder, artifact_id) -> dict:
    repo, rid, attempt = data["repository"], data["run_id"], data["attempt"]
    job = ci.job_for(repo, rid, attempt, "regression")
    version = data["version"]
    with zipfile.ZipFile(folder / f"seedance-maintenance-{version}-win_amd64.zip") as z:
        info = z.getinfo("matrix.json")
        require(info.file_size < 65536, "matrix size")
        matrix = z.read(info)
        require(json.loads(matrix)["target"] == version, "matrix target")
    return dict(
        data,
        schema=5,
        maintenance_version=version,
        matrix_sha256=hashlib.sha256(matrix).hexdigest(),
        regression_job=job["id"],
        artifact_id=ci.natural(artifact_id),
        files=describe(folder, data["version"]),
    )


def approved(data, stage):
    repo, rid = data["repository"], data["run_id"]
    reviews = ci.api(f"repos/{repo}/actions/runs/{rid}/approvals")
    entries = [
        r for r in reviews if any(e["name"] == "release-" + stage for e in r["environments"])
    ]
    require(
        len(entries) == 1
        and len(entries[0]["environments"]) == 1
        and entries[0]["state"] == "approved"
        and entries[0]["user"]["id"],
        "Missing release approval",
    )


def verify_frozen(data, folder, env):
    repo, rid, attempt = data["repository"], data["run_id"], data["attempt"]
    prefix = f"repos/{repo}/actions"
    handoff.successful(repo, rid, data["workflow_sha"], ci.RELEASE_WORKFLOW)
    job = ci.job_for(repo, rid, attempt, "regression")
    require(
        job["status"] == "completed"
        and job["conclusion"] == "success"
        and job["head_sha"] == data["workflow_sha"],
        "Full validation failed",
    )
    candidate = ci.job_for(repo, rid, attempt, "candidate")
    require(
        candidate["head_sha"] == data["workflow_sha"]
        and candidate["status"] == "completed"
        and candidate["conclusion"] == "success"
        and candidate["id"] != job["id"],
        "candidate verification failed",
    )
    for name in (
        "Validate and build",
        "Upload regression evidence",
        "Upload packages",
        "Freeze qualification",
        "Upload qualification",
    ):
        step = ci.one([s for s in job["steps"] if s["name"] == name])
        require(step["conclusion"] == "success", "Required validation step missing")
    assets = ci.pages(f"{prefix}/runs/{rid}/artifacts", "artifacts")
    for key in ("packages", "qualification"):
        entry = ci.one([a for a in assets if a["name"] == f"{key}-{rid}-{attempt}"])
        require(
            entry["id"] == ci.natural(env[key.upper() + "_ID"])
            and not entry["expired"]
            and entry["workflow_run"]["id"] == rid,
            "Expired or unrelated artifact",
        )
    proof = folder / PROOF
    require(digest(proof) == env["PROOF_SHA"], "Qualification digest mismatch")
    expected = proof_for(data, folder, env["PACKAGES_ID"])
    require(
        expected["regression_job"] == job["id"] and json.loads(proof.read_bytes()) == expected,
        "Invalid frozen evidence",
    )
    files = dict(expected["files"])
    files[PROOF] = dict(sha256=digest(proof), size=proof.stat().st_size)
    files = setup.outer(folder, expected, files)
    require(
        {p.name for p in folder.iterdir()} == set(files)
        and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),
        "Unexpected files",
    )
    return files


def mutate(path, method, payload):
    raw = subprocess.check_output(
        ["gh", "api", "--method", method, path, "--input", "-"],
        input=json.dumps(payload).encode(),
        timeout=60,
    )
    return json.loads(raw)


def verify_tag(data):
    tag = ci.api(f"repos/{data['repository']}/git/ref/tags/{data['tag']}")
    require(tag["object"]["type"] == "commit" and tag["object"]["sha"] == data["sha"], "Wrong tag")


def downloaded(repo, asset_id):
    return subprocess.check_output(
        [
            "gh",
            "api",
            f"repos/{repo}/releases/assets/{ci.natural(asset_id)}",
            "-H",
            "Accept: application/octet-stream",
        ],
        timeout=180,
    )


def verify_remote(data, notes, files, release_id, draft):
    verify_tag(data)
    prefix = f"repos/{data['repository']}/releases/{ci.natural(release_id)}"
    release = ci.api(prefix)
    require(
        release["id"] == release_id
        and release["draft"] is draft
        and release["prerelease"] is False
        and release["tag_name"] == release["name"] == data["tag"]
        and release["body"] == notes,
        "Unexpected Release",
    )
    assets = ci.pages(prefix + "/assets")
    require(
        len(assets) == len(files) and {a["name"] for a in assets} == set(files), "Wrong attachments"
    )
    for asset in assets:
        file = files[asset["name"]]
        require(
            asset["state"] == "uploaded"
            and asset["size"] == file["size"]
            and asset["digest"] == "sha256:" + file["sha256"],
            "Wrong asset digest",
        )
        body = downloaded(data["repository"], asset["id"])
        require(
            len(body) == file["size"] and hashlib.sha256(body).hexdigest() == file["sha256"],
            "Downloaded asset changed",
        )
    release["assets_fingerprint"] = fingerprint({a["name"]: ci.natural(a["id"]) for a in assets})
    return release


def draft(data, notes, files, folder):
    prefix = f"repos/{data['repository']}"
    tag = data["tag"]
    refs = ci.api(f"{prefix}/git/matching-refs/tags/{tag}")
    require(
        isinstance(refs, list) and all(r["ref"] != "refs/tags/" + tag for r in refs), "Tag occupied"
    )
    require(
        not any(tag in (r["name"], r["tag_name"]) for r in ci.pages(prefix + "/releases")),
        "Release occupied",
    )
    mutate(prefix + "/git/refs", "POST", dict(ref="refs/tags/" + tag, sha=data["sha"]))
    verify_tag(data)
    release = mutate(
        prefix + "/releases",
        "POST",
        dict(
            name=tag,
            tag_name=tag,
            target_commitish=data["sha"],
            body=notes,
            draft=True,
            prerelease=False,
        ),
    )
    rid = ci.natural(release["id"])
    require(release["draft"] is True and release["tag_name"] == tag, "Unexpected draft")
    print("Draft ID", rid, flush=True)
    for name in files:
        endpoint = f"https://uploads.github.com/{prefix}/releases/{rid}/assets?name={name}"
        subprocess.run(
            [
                "gh",
                "api",
                "--method",
                "POST",
                endpoint,
                "-H",
                "Content-Type: application/octet-stream",
                "--input",
                str(folder / name),
            ],
            check=True,
            timeout=180,
            stdout=subprocess.DEVNULL,
        )
    result = verify_remote(data, notes, files, rid, True)
    output(draft_id=rid, assets=result["assets_fingerprint"])
    summary(data, "release-publish", rid)


def summary(data, stage, draft_id=None):
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf8") as stream:
        print(
            stage,
            data["tag"],
            data["sha"],
            data["run_id"],
            data["attempt"],
            fingerprint(data),
            draft_id,
            file=stream,
        )


def publish(data, notes, files, rid, assets):
    require(
        verify_remote(data, notes, files, rid, True)["assets_fingerprint"] == assets,
        "Draft changed",
    )
    mutate(
        f"repos/{data['repository']}/releases/{rid}", "PATCH", dict(draft=False, prerelease=False)
    )
    result = verify_remote(data, notes, files, rid, False)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf8") as stream:
        print(
            "Verified public release",
            rid,
            data["tag"],
            data["sha"],
            result["published_at"],
            file=stream,
        )


def receive(root, rid, sha):
    hand = handoff.fetch(REPOSITORY, rid, sha, root)
    folder = root / "frozen"
    require(digest(folder / PROOF) == hand["proof_sha"], "Qualification digest mismatch")
    proof = quality_gate.parse((folder / PROOF).read_bytes())
    notes = hand["notes"]
    identity = dict(
        repository=REPOSITORY,
        sha=sha,
        workflow_sha=sha,
        run_id=rid,
        attempt=1,
        quality_run_id=ci.natural(proof["quality_run_id"]),
        tag=proof["tag"],
        notes_sha256=hashlib.sha256(notes.encode()).hexdigest(),
    )
    data = qualify(identity, current=True)
    files = verify_frozen(
        data,
        folder,
        dict(
            PROOF_SHA=hand["proof_sha"],
            PACKAGES_ID=hand["packages_id"],
            QUALIFICATION_ID=hand["qualification_id"],
        ),
    )
    acceptance.complete(data, "qualify", None)
    job = acceptance.complete(data, "candidate", "Exercise frozen maintenance candidate")
    for step in ("Record frozen batch", "Upload roundtrips"):
        require(acceptance.complete(data, "candidate", step) == job, "Candidate job changed")
    return data, notes, files, proof, job


def aggregate(folder, proof, job):
    def read(name):
        return quality_gate.parse((folder.parent / "reports" / name).read_bytes())

    require(
        read("installations.json")
        == {n: v["sha256"] for n, v in proof["files"].items() if n.endswith((".whl", ".tar.gz"))},
        "Missing clean installation evidence",
    )
    return acceptance.aggregate(
        folder, proof, read("regression.json"), read("roundtrips.json"), candidate_job=job
    )


def resume(stage, env):
    params = inputs(env, handoff.PUBLISH)
    require(set(params) == {"receipt"}, "Unexpected publish inputs")
    local = handoff.decode(params["receipt"])
    bid = ci.natural(env["GITHUB_RUN_ID"])
    require(local["sha"] == env["GITHUB_SHA"] and bid != local["run_id"], "Wrong publish target")
    root = Path(env["RUNNER_TEMP"])
    folder = root / "frozen"
    data, notes, files, proof, job = receive(root, local["run_id"], local["sha"])
    handoff.validate(local, proof, gate.metadata(folder, proof), files)
    b = dict(data, run_id=bid, attempt=ci.natural(env["GITHUB_RUN_ATTEMPT"]))
    link = dict(run_id=bid, attempt=b["attempt"], application=local)
    if stage == "aggregate":
        receipt = aggregate(folder, proof, job)
        (root / "acceptance.json").write_text(json.dumps(link, ensure_ascii=False), encoding="utf8")
        output(acceptance=fingerprint([data, link, receipt]), receipt=receipt)
        summary(data, "release-draft")
        return
    acceptance.complete(b, "release-quality", "Verify acceptance")
    acceptance.complete(b, "release-quality", "Save batch reference")
    require(
        re.fullmatch("[a-f0-9]{64}", env["RECEIPT"])
        and env["ACCEPTANCE"] == fingerprint([data, link, env["RECEIPT"]]),
        "Missing acceptance",
    )
    approved(b, stage)
    if stage == "draft":
        draft(data, notes, files, folder)
    else:
        acceptance.complete(b, "draft", "Verify and draft")
        approved(b, "draft")
        publish(data, notes, files, ci.natural(env["DRAFT_ID"]), env["ASSETS"])


def main(stage, env):
    if stage in ("aggregate", "draft", "publish"):
        return resume(stage, env)
    identity, notes = dispatch(env)
    require(identity["sha"] == identity["workflow_sha"], "Wrong build target")
    folder = Path(env["RUNNER_TEMP"]) / "frozen"
    if stage == "handoff":
        files = describe(folder, identity["tag"][1:])
        require(digest(folder / PROOF) == env["PROOF_SHA"], "Proof changed")
        record = dict(
            run_id=identity["run_id"],
            attempt=identity["attempt"],
            sha=identity["sha"],
            notes=notes,
            proof_sha=env["PROOF_SHA"],
            packages=list(files),
            version=identity["tag"][1:],
            packages_id=ci.natural(env["PACKAGES_ID"]),
            qualification_id=ci.natural(env["QUALIFICATION_ID"]),
            regression_id=ci.natural(env["REGRESSION_ID"]),
        )
        (folder.parent / "handoff.json").write_text(json.dumps(record), encoding="utf8")
        summary(identity, "Local Sandbox batch")
        return
    data = qualify(identity, current=True)
    if stage == "qualify":
        output(version=data["version"], identity_sha=fingerprint(data))
        return
    require(env["IDENTITY_SHA"] == fingerprint(data), "Qualification changed")
    folder = Path(env["RUNNER_TEMP"]) / "frozen"
    if stage == "freeze":
        proof = proof_for(data, folder, env["PACKAGES_ID"])
        path = folder / PROOF
        path.write_text(
            json.dumps(proof, sort_keys=True, indent=2) + "\n", encoding="utf8", newline="\n"
        )
        if setup.enabled(data["version"]):
            setup.build(folder, proof)
        output(proof_sha=digest(path))
        return
    raise ValueError("Unexpected stage")


if __name__ == "__main__":
    main(sys.argv[1], os.environ)
