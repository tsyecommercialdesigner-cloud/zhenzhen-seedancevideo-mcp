"""Publisher only. Audit the completed run against retained frozen files without writes."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import ci_acceptance as acceptance
import ci_platform as ci
import release_control as release
from ci_platform import require


def audit(folder, rid, notes):
    verifier = acceptance.verifier
    proof_path = folder / verifier.PROOF
    p = verifier.strict(proof_path.read_bytes())
    verifier.validate_proof(p, p["tag"], p["sha"])
    require(
        p["attempt"] == 1
        and release.describe(folder, p["version"]) == p["files"]
        and p["notes_sha256"] == hashlib.sha256(notes.encode()).hexdigest(),
        "Frozen batch changed",
    )
    repo = p["repository"]
    prefix = f"repos/{repo}/actions"
    run = ci.api(f"{prefix}/runs/{p['run_id']}")
    workflow = ci.api(f"{prefix}/workflows/release.yml")
    require(
        run["id"] == p["run_id"]
        and run["run_attempt"] == p["attempt"]
        and run["head_sha"] == p["workflow_sha"]
        and run["workflow_id"] == workflow["id"]
        and run["path"] == workflow["path"] == ci.RELEASE_WORKFLOW
        and run["event"] == "workflow_dispatch"
        and run["head_branch"] == "main"
        and run["repository"]["full_name"] == repo
        and run["status"] == "completed"
        and run["conclusion"] == "success",
        "Release failed",
    )
    jobs = {
        name: acceptance.complete(p, name, step)
        for name, step in zip(
            acceptance.JOBS,
            (
                None,
                "Freeze qualification",
                "Exercise frozen maintenance candidate",
                "Verify acceptance",
                "Verify and draft",
                "Verify and publish",
            ),
            strict=True,
        )
    }
    require(
        len(set(jobs.values())) == 6 and jobs["regression"] == p["regression_job"], "Job mismatch"
    )
    for stage in ("draft", "publish"):
        release.approved(p, stage)
    identity = {
        k: p[k]
        for k in (
            "repository",
            "tag",
            "sha",
            "quality_run_id",
            "workflow_sha",
            "run_id",
            "attempt",
            "notes_sha256",
        )
    }
    data = release.qualify(identity)
    require(release.proof_for(data, folder, p["artifact_id"]) == p, "Candidate changed")
    pin = acceptance.pin(proof_path)
    files = {**p["files"], verifier.PROOF: pin}
    require(set(files) == {f.name for f in folder.iterdir()}, "Extra attachment")
    remote = release.verify_remote(p, notes, files, rid, False)
    require(remote["published_at"], "Unpublished")
    for name, expected in files.items():
        verifier.artifact(p["tag"], name, expected)
    path = "maintenance/src/seedance_maintenance/bootstrap.py"
    expected = subprocess.check_output(["git", "show", p["sha"] + ":" + path])
    block = acceptance.notice(p, pin, rid, verifier.digest(expected))
    require(verifier.fetch(block["bootstrap"]) == expected, "Unexpected bootstrap")
    verifier.validate_public(
        p,
        block,
        pin,
        files[f"seedance-maintenance-{p['version']}-win_amd64.zip"],
        (folder / verifier.SUMS).read_bytes(),
        verifier.digest(expected),
    )
    from zipfile import ZipFile

    with ZipFile(folder / f"seedance-maintenance-{p['version']}-win_amd64.zip") as archive:
        if "application.json" in archive.namelist():
            import ci_package_gate as gate

            require(
                acceptance.complete(p, "candidate", "Exercise frozen application")
                == jobs["candidate"],
                "Wrong candidate",
            )
            gate.matrix(gate.metadata(folder, p))
            gate.snapshot(folder, p)
    return block


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen", type=Path)
    parser.add_argument("release_id", type=int)
    parser.add_argument("notes", type=Path)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    raw = json.dumps(
        audit(a.frozen, a.release_id, a.notes.read_text(encoding="utf8")), sort_keys=True
    ).encode()
    with a.output.open("xb") as stream:
        stream.write(raw)
    print("Verified notice SHA256", hashlib.sha256(raw).hexdigest())
