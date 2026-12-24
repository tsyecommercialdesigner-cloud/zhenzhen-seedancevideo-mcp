"""One immutable Actions batch and one compact, data-only application receipt."""

import hashlib
import io
import json
import subprocess
import zipfile

import ci_package_gate as gate
import ci_platform as ci
import installer_release as setup
import quality_gate
from ci_network_evidence import equal
from ci_platform import require

PUBLISH = ".github/workflows/release-publish.yml"
LIMITS = "应用请求、子进程参数及断网对照，平台取件与对照流量另计，非整机审计"
REASONS = ("控制台中断", "来宾启动失败", "网络对照失效")
MAX_INPUT = 65000


def decode(raw):
    require(isinstance(raw, str) and len(raw.encode()) <= MAX_INPUT, "Receipt size")
    data = quality_gate.parse(raw)
    require(
        isinstance(data, dict)
        and type(data.get("run_id")) is int
        and type(data.get("attempt")) is int
        and data["attempt"] == 1,
        "Invalid batch",
    )
    ci.natural(data["run_id"])
    require(
        set(data)
        == {
            "version",
            "sha",
            "run_id",
            "attempt",
            "files",
            "cases",
            "rest",
            "graphql",
            "offline",
            "limits",
        },
        "Unexpected receipt fields",
    )
    ci.sha(data["sha"])
    return data


def encode(data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    decode(raw)
    require(
        len(json.dumps({"ref": "main", "inputs": {"receipt": raw}}, ensure_ascii=False).encode())
        <= MAX_INPUT,
        "Dispatch size",
    )
    return raw


def expected(proof, meta, files, retries) -> dict:
    require(
        len(files) == 5 + int(setup.enabled(proof["version"]))
        and (not setup.enabled(proof["version"]) or setup.name(proof["version"]) in files)
        and all(isinstance(f["sha256"], str) and len(f["sha256"]) == 64 for f in files.values()),
        "Missing frozen files",
    )
    matrix = gate.matrix(meta)
    require(
        isinstance(retries, dict) and all(k in matrix and v in REASONS for k, v in retries.items()),
        "Unknown retry",
    )
    cases = []
    for key, steps in matrix.items():
        cases.append(
            dict(
                source=key,
                mode="synthetic" if "seed" in steps else "actual",
                result="resumed"
                if key == "resume"
                else "rejected"
                if key in gate.NEGATIVES
                else "passed",
                offline=True,
                protocol="restored"
                if "restored" in steps
                else "probe"
                if "probe" in steps
                else None,
                data="protected"
                if key == "new-data"
                else "preserved"
                if "restored" in steps
                else None,
                refused=[s for s in steps if s in (*gate.NEGATIVES, "repeat")],
            )
        )
    return dict(
        version=proof["version"],
        sha=proof["sha"],
        run_id=proof["run_id"],
        attempt=proof["attempt"],
        files={n: f["sha256"] for n, f in files.items()},
        cases=cases,
        rest=0,
        graphql=0,
        offline=0,
        limits=dict(scope=LIMITS, retries=retries),
    )


def validate(data, proof, meta, files):
    equal(
        data,
        expected(proof, meta, files, data["limits"]["retries"]),
        "Application receipt mismatch",
    )


def project(proof, meta, files, report):
    gate.validate(proof, meta, files, report)
    data = expected(proof, meta, files, report.get("retries", {}))
    for kind in ("rest", "graphql", "offline"):
        data[kind] = sum(
            step[group][kind]
            for row in report["rows"]
            for step in row["steps"]
            for group in ("member", "children", "denied")
        )
    validate(data, proof, meta, files)
    return data


def successful(repo, rid, sha, workflow):
    prefix = f"repos/{repo}/actions"
    run = ci.api(f"{prefix}/runs/{ci.natural(rid)}")
    spec = ci.api(f"{prefix}/workflows/{workflow.split('/')[-1]}")
    require(
        run["id"] == rid
        and run["repository"]["full_name"] == repo
        and run["workflow_id"] == spec["id"]
        and run["path"] == spec["path"] == workflow
        and run["event"] == "workflow_dispatch"
        and run["head_branch"] == "main"
        and run["head_sha"] == sha
        and run["run_attempt"] == 1
        and run["status"] == "completed"
        and run["conclusion"] == "success",
        "Unsuccessful or unrelated batch",
    )


def download(repo, rid, entries, key, dest, names):
    item = ci.one([e for e in entries if e["name"] == f"{key}-{rid}-1"])
    aid = ci.natural(item["id"])
    require(
        item["expired"] is False and item["workflow_run"]["id"] == rid, "Expired or mixed batch"
    )
    raw = subprocess.check_output(
        ["gh", "api", f"repos/{repo}/actions/artifacts/{aid}/zip"], timeout=240
    )
    require(item["digest"] == "sha256:" + hashlib.sha256(raw).hexdigest(), "Changed artifact")
    dest.mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(sorted(z.namelist()) == sorted(names), "Unexpected artifact members")
        for name in names:
            require("/" not in name and "\\" not in name and ":" not in name, "Unsafe member")
            with (dest / name).open("xb") as f:
                f.write(z.read(name))
    return aid


def fetch(repo, rid, sha, root):
    successful(repo, rid, sha, ci.RELEASE_WORKFLOW)
    items = ci.pages(f"repos/{repo}/actions/runs/{rid}/artifacts", "artifacts")
    reports = root / "reports"
    folder = root / "frozen"
    download(
        repo,
        rid,
        items,
        "roundtrips",
        reports,
        ["roundtrips.json", "installations.json", "handoff.json"],
    )
    hand = quality_gate.parse((reports / "handoff.json").read_bytes())
    require(type(hand["attempt"]) is int and type(hand["run_id"]) is int, "Malformed handoff")
    require(
        hand["run_id"] == rid and hand["attempt"] == 1 and hand["sha"] == sha, "Handoff mismatch"
    )
    require(len(hand["packages"]) == 4 and len(set(hand["packages"])) == 4, "Wrong package set")
    for key, dest, names in (
        ("regression", reports, ["regression.json"]),
        (
            "qualification",
            folder,
            ["qualification.json"]
            + ([setup.name(hand["version"])] if setup.enabled(hand.get("version", "")) else []),
        ),
        ("packages", folder, hand["packages"]),
    ):
        require(
            download(repo, rid, items, key, dest, names) == hand[key + "_id"], "Wrong artifact ID"
        )
    return hand
