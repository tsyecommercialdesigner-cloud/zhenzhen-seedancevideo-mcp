"""Outer Windows launcher contract. Keep the Schema 5 input byte-for-byte intact."""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from ci_platform import require

GO = "1.27.5"
GO_SHA = "d32fac0b088b92c35df5c230fd5e8a71f3b68c5196c5c53dd349cbcb989e1847"
ROOT = Path(__file__).resolve().parents[1]
REPO = "tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp"
PROOF = "qualification.json"


def enabled(version):
    # Activation belongs to the reviewed version change, never the downloaded set.
    return version in json.loads((ROOT / "installer/targets.json").read_bytes())["versions"]


def name(version):
    require(
        re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version), "Invalid setup version"
    )
    return f"Seedance-Setup-{version}-win_amd64.exe"


def pin(raw):
    return {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}


def build(folder, proof):
    version = proof["version"]
    dest = folder / name(version)
    require(
        not dest.exists()
        and proof["repository"] == REPO
        and proof["tag"] == "v" + version
        and re.fullmatch("[0-9a-f]{40}", proof["sha"])
        and type(proof["run_id"]) is int
        and proof["run_id"] > 0
        and proof["attempt"] == 1,
        "Wrong build identity",
    )
    ref = pin((folder / PROOF).read_bytes())
    env = dict(
        os.environ,
        GOENV="off",
        GOTOOLCHAIN="local",
        CGO_ENABLED="0",
        GOOS="windows",
        GOARCH="amd64",
        GOPROXY="off",
        GOWORK="off",
        GOFLAGS="",
    )
    require(
        subprocess.check_output(["go", "version"], env=env, text=True).strip()
        == f"go version go{GO} windows/amd64",
        "Unpinned Go",
    )
    values = dict(
        version=version,
        commit=proof["sha"],
        run=proof["run_id"],
        attempt=1,
        proofHash=ref["sha256"],
        proofSize=ref["size"],
    )
    flags = " ".join(f"-X main.{k}={v}" for k, v in values.items())
    subprocess.run(
        [
            "go",
            "build",
            "-trimpath",
            "-buildvcs=false",
            "-ldflags",
            flags,
            "-o",
            str(dest.resolve()),
            ".",
        ],
        cwd=ROOT / "installer",
        env=env,
        check=True,
    )
    require(
        subprocess.check_output([str(dest.resolve()), "--version"], text=True).strip() == version,
        "Setup version",
    )
    return dest


def outer(folder, proof, inner):
    version = proof["version"]
    files = dict(inner)
    if enabled(version):
        path = folder / name(version)
        require(path.is_file() and not path.is_symlink(), "Missing setup")
        raw = path.read_bytes()
        offset = int.from_bytes(raw[60:64], "little")
        require(
            raw[:2] == b"MZ" and raw[offset : offset + 6] == b"PE\0\0d\x86", "Expected Windows x64"
        )
        files[path.name] = pin(raw)
    require(
        set(files) == {p.name for p in folder.iterdir()}
        and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),
        "Unexpected files",
    )
    return files


def public_index(block, raw, files, publish_run):
    tag = block["tag"]
    entry = name(tag[1:])
    require(
        block["repository"] == REPO
        and block["status"] == "published"
        and block["attempt"] == 1
        and block["approvals"] == ["release-draft", "release-publish"]
        and type(publish_run) is int
        and publish_run > 0
        and publish_run != block["run_id"],
        "Public acceptance incomplete",
    )
    require(
        len(files) == 6
        and files == {**block["assets"], entry: files[entry]}
        and len(block["assets"]) == 5
        and json.loads(raw) == block,
        "Public assets mismatch",
    )
    return dict(
        repository=REPO,
        tag=tag,
        sha=block["sha"],
        status="published",
        platform="win_amd64",
        entry=entry,
        run_id=block["run_id"],
        attempt=1,
        publish_run=publish_run,
        publish_attempt=1,
        release_id=block["release_id"],
        launcher=files[entry],
        notice=pin(raw),
        proof=files[PROOF],
    )


def check_record(folder):
    from ci_acceptance import JOBS, verifier

    raw = (folder / "notice.json").read_bytes()
    block = verifier.strict(raw)
    idx = verifier.strict((folder / "index.json").read_bytes())
    version = folder.name[1:]
    require(
        set(block["assets"])
        == {
            PROOF,
            "SHA256SUMS.txt",
            f"seedance-maintenance-{version}-win_amd64.zip",
            f"zhenzhen_seedancevideo_mcp-{version}.tar.gz",
            f"zhenzhen_seedancevideo_mcp-{version}-py3-none-any.whl",
        }
        and all(type(block[k]) is int and block[k] > 0 for k in ("run_id", "release_id", "attempt"))
        and verifier.hexid(block["sha"])
        and block["jobs"] == dict.fromkeys(JOBS, "success")
        and not folder.is_symlink()
        and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),
        "Invalid public evidence",
    )
    require(
        folder.name == block["tag"]
        and enabled(folder.name[1:])
        and {p.name for p in folder.iterdir()} == {"index.json", "notice.json"},
        "Wrong verification directory",
    )
    require(
        all(verifier.pin_ok(v) for v in [*block["assets"].values(), idx["launcher"]]),
        "Invalid asset pins",
    )
    require(
        idx
        == public_index(
            block,
            raw,
            {**block["assets"], name(folder.name[1:]): idx["launcher"]},
            idx["publish_run"],
        ),
        "Conflicting public index",
    )


def check_changes(diff):
    changes = [line.split("\t", 1) for line in diff.splitlines()]
    records = [(s, n) for s, n in changes if n.startswith("releases/verification/")]
    if not records:
        return
    require(all(n != "MANUAL.md" for _, n in changes), "Review records separately")
    groups = {}
    for status, path in records:
        match = re.fullmatch(
            r"releases/verification/(v[0-9]+[.][0-9]+[.][0-9]+)/(notice|index)[.]json", path
        )
        require(status in ("A", "D") and match, "Never replace a published record")
        assert match
        groups.setdefault((status, match[1]), set()).add(match[2])
    require(
        all(pair == {"notice", "index"} for pair in groups.values()), "Incomplete verification pair"
    )


def prepare():
    """Only the regression runner acquires the build-only SDK."""
    import tomllib

    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"]["version"]
    if not enabled(version):
        require(
            tuple(map(int, version.split("."))) <= (0, 1, 5),
            "Review installer targets before release",
        )
        return
    folder = Path(os.environ["RUNNER_TEMP"]) / "setup-sdk"
    folder.mkdir()
    filename = f"go{GO}.windows-amd64.zip"
    archive = folder / filename
    subprocess.run(
        [
            "curl.exe",
            "-q",
            "-fsSL",
            "--proto",
            "=https",
            "--max-time",
            "240",
            "-o",
            archive,
            "https://go.dev/dl/" + filename,
        ],
        check=True,
    )
    require(pin(archive.read_bytes())["sha256"] == GO_SHA, "Go download mismatch")
    subprocess.run(["tar", "-xf", archive, "-C", folder], check=True)
    env = dict(
        os.environ, GOTOOLCHAIN="local", GOENV="off", CGO_ENABLED="0", GOWORK="off", GOPROXY="off"
    )
    for command in ("test", "vet"):
        subprocess.run(
            [folder / "go/bin/go.exe", command, "./..."],
            cwd=ROOT / "installer",
            env=env,
            check=True,
        )


if __name__ == "__main__":
    import sys

    require(sys.argv[1:] == ["prepare"], "Installer toolchain command")
    prepare()
