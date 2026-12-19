"""Read-only aggregate checks. Control checkout only, never load candidate code."""

import base64
import hashlib
import importlib.util
import json
from pathlib import Path

import ci_network_evidence as network
import ci_platform as ci
from ci_platform import require

SPEC = importlib.util.spec_from_file_location(
    "trusted_verifier",
    Path(__file__).resolve().parents[1] / "maintenance/src/seedance_maintenance/bootstrap.py",
)
if SPEC is None or SPEC.loader is None:
    raise ImportError("Missing trusted verifier")
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)

JOBS = ("qualify", "regression", "candidate", "release-quality", "draft", "publish")


def pin(path):
    return dict(size=path.stat().st_size, sha256=verifier.digest(path.read_bytes()))


def notice(proof, proof_pin, release_id, bootstrap_hash):
    repo = proof["repository"]
    return dict(
        publisher=repo.split("/")[0],
        repository=repo,
        tag=proof["tag"],
        sha=proof["sha"],
        run_id=proof["run_id"],
        attempt=proof["attempt"],
        workflow_sha=proof["workflow_sha"],
        release_id=release_id,
        assets={**proof["files"], verifier.PROOF: proof_pin},
        bootstrap=f"https://raw.githubusercontent.com/{repo}/{proof['sha']}/maintenance/src/seedance_maintenance/bootstrap.py",
        bootstrap_sha256=bootstrap_hash,
        status="published",
        scope=verifier.SCOPE.copy(),
        approvals=["release-draft", "release-publish"],
        jobs=dict.fromkeys(JOBS, "success"),
    )


def complete(data, name, step):
    job = ci.job_for(data["repository"], data["run_id"], data["attempt"], name)
    require(
        job["status"] == "completed"
        and job["conclusion"] == "success"
        and job["head_sha"] == data["workflow_sha"],
        "Incomplete " + name,
    )
    if step:
        require(
            ci.one([s for s in job["steps"] if s["name"] == step])["conclusion"] == "success",
            "Missing " + step,
        )
    return job["id"]


REGRESSION_STEPS = (
    "uv lock --check",
    "uv lock --check --directory maintenance",
    "uv run --frozen ruff check .",
    "uv run --frozen ruff format --check .",
    "uv run --frozen pyright",
    "documentation and secrets",
    "dependency audit",
    "full regression",
    "build distributions",
)


def lock_digest(proof, path):
    blob = ci.api(f"repos/{proof['repository']}/contents/{path}?ref={proof['sha']}")
    require(blob["type"] == "file" and blob["encoding"] == "base64", "Missing target lock")
    data = base64.b64decode("".join(blob["content"].split()), validate=True)
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def aggregate(folder, proof, reg, rows, *, candidate_job=None):
    verifier.validate_proof(proof, proof["tag"], proof["sha"])
    require(
        reg.get("schema") == 2
        and reg.get("workflow") == f"{proof['repository']}/{ci.RELEASE_WORKFLOW}@refs/heads/main"
        and reg.get("event") == "workflow_dispatch"
        and reg.get("target") == "main"
        and reg.get("source") == proof["sha"]
        and reg.get("python") == proof["main"]["tools"]["python"]
        and reg.get("uv", "").split()[:2] == ["uv", proof["main"]["tools"]["uv"]]
        and reg["tier"] == "release"
        and type(reg["exit_code"]) is int
        and reg["scope"] == "full"
        and reg["exit_code"] == 0
        and reg["sha"] == proof["sha"]
        and reg["tree"] == proof["main"]["tree"]
        and reg["workflow_sha"] == proof["workflow_sha"]
        and reg["repository"] == proof["repository"]
        and reg["run_id"] == str(proof["run_id"])
        and reg["attempt"] == str(proof["attempt"])
        and reg["job_id"] == proof["regression_job"],
        "Regression batch",
    )
    require(
        tuple(s["name"] for s in reg["steps"]) == REGRESSION_STEPS
        and all(type(s["exit"]) is int and s["exit"] == 0 for s in reg["steps"])
        and reg.get("omitted") == [],
        "Incomplete regression",
    )
    require(
        set(reg["counts"]) == {"unit", "component", "integration", "contract", "release_only"},
        "Missing suite",
    )
    for row in reg["counts"].values():
        require(
            all(
                type(row[k]) is int
                for k in ("discovered", "selected", "passed", "executed", "failed", "skipped")
            )
            and row["discovered"] == row["selected"] == row["passed"] == row["executed"] > 0
            and row["failed"] == row["skipped"] == 0,
            "Incomplete tests",
        )
    for package, path in (("service", "uv.lock"), ("maintenance", "maintenance/uv.lock")):
        require(
            reg.get(package)
            == dict(
                version=proof["version"],
                builder=["hatchling==1.33.0"],
                lock=lock_digest(proof, path),
            ),
            "Regression package mismatch",
        )
    import zipfile

    bundle = folder / f"seedance-maintenance-{proof['version']}-win_amd64.zip"
    with zipfile.ZipFile(bundle) as z:
        raw = z.read("matrix.json")
        require(verifier.digest(raw) == proof["matrix_sha256"], "Matrix drift")
        matrix = verifier.strict(raw)
        sources = matrix["sources"]
        trusted = verifier.strict(
            (
                Path(__file__).resolve().parents[1]
                / "maintenance/src/seedance_maintenance/matrix.json"
            ).read_bytes()
        )
        for field in ("sources", "uv", "python", "portable"):
            network.equal(matrix[field], trusted[field], "Wrong maintenance matrix")
    require([s["tag"] for s in sources] == ["v0.1.0", "v0.1.1", "v0.1.2"], "Missing source")
    expected = [
        dict(
            case="candidate",
            source=s["sha"],
            target=proof["sha"],
            bundle=pin(bundle)["sha256"],
            tool=t,
            run=proof["run_id"],
            attempt=proof["attempt"],
            job=proof["regression_job"],
            rest=0,
            graphql=0,
            offline=0,
            interruption=t == "0.12.8",
        )
        for t in ("0.12.9", "0.12.8")
        for s in sources
    ]
    import ci_review

    require(
        type(candidate_job) is int
        and candidate_job > 0
        and candidate_job != proof["regression_job"],
        "Missing candidate job",
    )
    network.validate(rows, proof, expected)
    decision = ci_review.accepted(proof, matrix, rows, verifier.strict)
    return hashlib.sha256(
        json.dumps(
            [proof, reg, rows, candidate_job, decision, pin(folder / verifier.PROOF)],
            sort_keys=True,
        ).encode()
    ).hexdigest()
