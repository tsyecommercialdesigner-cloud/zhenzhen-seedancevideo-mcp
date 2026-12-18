"""Build once, then exercise copies of the frozen files without publishing evidence."""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import ci_candidate
import ci_release
from ci_platform import require
from ci_simulation import simulated_proof
from release_control import PROOF, REPOSITORY, describe, version_at


def candidate():
    version = version_at(".")
    require(
        version == version_at("maintenance") and os.environ["RELEASE_TAG"] == "v" + version,
        "Service, maintenance and tag versions must match",
    )
    return Path(os.environ["RELEASE_DIR"]), version


def build(folder, version):
    require(not any(folder.iterdir()), "Output directory must be empty")
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        packages = Path(temp) / "packages"
        ci_release.build(packages, version)
        for package in packages.iterdir():
            package.rename(folder / package.name)
    describe(folder, version)


def test_frozen_upgrade_and_offline_rollback():
    folder, version = candidate()
    sha = os.environ["TARGET_SHA"]
    tag = os.environ["RELEASE_TAG"]
    require(ci_candidate.git(".", "rev-parse", "HEAD") == sha, "Checkout changed")
    with tempfile.TemporaryDirectory() as temp:
        root = ci_candidate.candidate_root(temp)
        mirror = root / "mirror"
        ci_candidate.git(root, "clone", "--no-local", "--no-tags", str(Path.cwd()), str(mirror))
        for row in ci_candidate.SOURCES:
            ci_candidate.git(mirror, "tag", row["tag"], row["sha"])
        ci_candidate.git(mirror, "tag", tag, sha)
        # The historical anonymous verifier expects a published release. Simulate only
        # inside this temporary test tree. No simulated receipt goes into RELEASE_DIR.
        copy = shutil.copytree(folder, root / "packages")
        files = describe(folder, version)
        require(describe(copy, version) == files, "Package copy changed")
        with zipfile.ZipFile(copy / f"seedance-maintenance-{version}-win_amd64.zip") as archive:
            matrix = hashlib.sha256(archive.read("matrix.json")).hexdigest()
        receipt = simulated_proof(REPOSITORY, tag, sha, files, matrix)
        (copy / PROOF).write_text(json.dumps(receipt), encoding="utf-8")
        ci_candidate.check_installations(copy, receipt, root)
        ci_candidate.run_matrix(mirror, copy, root)
        require(describe(copy, version) == files, "Packages changed during rehearsal")


if __name__ == "__main__":
    folder, version = candidate()
    if sys.argv[1:] == ["preflight"]:
        ci_release.documents(Path.cwd())
        ci_release.audit()
    elif sys.argv[1:] == ["build"]:
        build(folder, version)
    else:
        raise SystemExit("Expected preflight or build")
