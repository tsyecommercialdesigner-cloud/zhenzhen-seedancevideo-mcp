"""Publisher only. Audit the completed run against retained frozen files without writes."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

import ci_acceptance as acceptance
import ci_handoff as handoff
import ci_package_gate as gate
import ci_platform as ci
import installer_release as setup
import release_control as release
from ci_platform import require


def audit(folder, rid, notes, publish_run=None):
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
    handoff.successful(repo, p["run_id"], p["workflow_sha"], ci.RELEASE_WORKFLOW)
    b = p
    with ZipFile(folder / f"seedance-maintenance-{p['version']}-win_amd64.zip") as archive:
        split = "application.json" in archive.namelist()
    if split:
        require(
            publish_run and publish_run != p["run_id"] and p["workflow_sha"] == p["sha"],
            "Publish run required",
        )
        handoff.successful(repo, publish_run, p["sha"], handoff.PUBLISH)
        b = dict(p, run_id=publish_run)
        entries = ci.pages(f"{prefix}/runs/{publish_run}/artifacts", "artifacts")
        with tempfile.TemporaryDirectory() as tmp:
            handoff.download(
                repo, publish_run, entries, "acceptance", Path(tmp), ["acceptance.json"]
            )
            link = verifier.strict((Path(tmp) / "acceptance.json").read_bytes())
        require(
            link["run_id"] == publish_run and type(link["attempt"]) is int and link["attempt"] == 1,
            "Wrong B reference",
        )
        handoff.validate(link["application"], p, gate.metadata(folder, p), gate.snapshot(folder, p))
        acceptance.complete(b, "release-quality", "Save batch reference")
    else:
        require(publish_run is None, "Unexpected publish run")
    jobs = {
        name: acceptance.complete(p if name in acceptance.JOBS[:3] else b, name, step)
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
        release.approved(b, stage)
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
    files = setup.outer(folder, p, files)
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
    return block


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen", type=Path)
    parser.add_argument("release_id", type=int)
    parser.add_argument("notes", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--publish-run", type=int)
    a = parser.parse_args()
    raw = json.dumps(
        audit(a.frozen, a.release_id, a.notes.read_text(encoding="utf8"), a.publish_run),
        sort_keys=True,
    ).encode()
    block = acceptance.verifier.strict(raw)
    version = block["tag"][1:]
    if setup.enabled(version):
        require(
            a.output.name == "notice.json"
            and a.output.parent.name == block["tag"]
            and not any(a.output.parent.iterdir()),
            "Use an empty target version directory",
        )
        files = setup.outer(a.frozen, {"version": version}, block["assets"])
        result = setup.public_index(block, raw, files, a.publish_run)
        with (a.output.parent / "index.json").open("xb") as stream:
            stream.write(json.dumps(result, sort_keys=True).encode())
    with a.output.open("xb") as stream:
        stream.write(raw)
    print("Verified notice SHA256", hashlib.sha256(raw).hexdigest())
