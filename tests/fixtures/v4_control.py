"""Frozen Schema 4 read-only fixtures for historical parity tests."""

import base64
import hashlib
import json
import tomllib
import zipfile

import ci_platform as ci
from ci_platform import require
from release_control import SUMS as SUMS
from release_control import describe, metadata
from release_control import digest as digest


def qualify(identity):
    repo = identity["repository"]
    sha = identity["sha"]
    head = ci.sha(ci.api(f"repos/{repo}/git/ref/heads/main")["object"]["sha"])
    if head != sha:
        comparison = ci.api(f"repos/{repo}/compare/{sha}...{head}")
        require(
            comparison["merge_base_commit"]["sha"] == sha and comparison["status"] == "ahead",
            "Target outside main",
        )
    candidate = ci.verified_merge(repo, "main", sha)

    def read(name):
        blob = ci.api(f"repos/{repo}/contents/{name}?ref={sha}")
        require(blob["type"] == "file" and blob["encoding"] == "base64", "Unexpected metadata")
        return tomllib.loads(base64.b64decode(blob["content"]).decode())

    version = metadata(read("pyproject.toml"), read("uv.lock"))
    return dict(identity, version=version, tag="v" + version, main=candidate)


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
        schema=4,
        maintenance_version=version,
        matrix_sha256=hashlib.sha256(matrix).hexdigest(),
        regression_job=job["id"],
        artifact_id=ci.natural(artifact_id),
        files=describe(folder, data["version"]),
    )
