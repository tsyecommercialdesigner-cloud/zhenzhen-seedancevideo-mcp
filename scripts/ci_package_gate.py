"""Trusted controller checks. No imports from the tested wheel."""

import re
from zipfile import ZipFile

import installer_release as setup
from ci_acceptance import pin, verifier
from ci_network_evidence import binding, check_counts, digest, equal
from ci_platform import require

NEGATIVES = ("batch", "corrupt", "unsafe", "legacy", "lock", "space", "resume", "new-data")
LIMITS = (
    "Guest Python audit events and reviewed native command arguments only; "
    "control TCP excluded; no OS packet trace"
)
CLEAN = ("install", "repeat", "version", "probe")
MIGRATE = ("before", "doctor", "upgrade", "version", "probe", "rollback", "restored")


def snapshot(folder, proof):
    verifier.validate_proof(proof, proof["tag"], proof["sha"])
    require(verifier.strict((folder / verifier.PROOF).read_bytes()) == proof, "Proof changed")
    actual = {p.name: pin(p) for p in folder.iterdir() if p.is_file() and not p.is_symlink()}
    expected = {**proof["files"], verifier.PROOF: pin(folder / verifier.PROOF)}
    require(
        len(expected) == 5 and actual == setup.outer(folder, proof, expected),
        "Frozen files changed",
    )
    sums = (folder / verifier.SUMS).read_text("ascii").splitlines()
    require(
        len(sums) == 3
        and set(sums)
        == {v["sha256"] + "  " + n for n, v in proof["files"].items() if n != verifier.SUMS},
        "Batch checksums",
    )
    return actual


def metadata(folder, proof):
    from embedded_build import HERE, check_public, inspect_source, inspect_zip

    snapshot(folder, proof)
    version = proof["version"]
    inspect_source(folder / f"zhenzhen_seedancevideo_mcp-{version}.tar.gz")
    wheel = folder / f"zhenzhen_seedancevideo_mcp-{version}-py3-none-any.whl"
    with ZipFile(wheel) as public:
        inspect_zip(public)
    with ZipFile(folder / f"seedance-maintenance-{proof['version']}-win_amd64.zip") as z:
        require(len(set(z.namelist())) == len(z.namelist()), "Duplicate maintenance member")
        verifier.layout(z)
        meta = verifier.strict(z.read("application.json"))
        require(meta["format"] == "application-v2", "Experimental layout")
        check_public(z, meta, root=HERE.parent)
        require(
            meta["identities"]["service"]["wheel"] == proof["files"][wheel.name]["sha256"],
            "Mixed service",
        )
        require(verifier.digest(z.read("matrix.json")) == proof["matrix_sha256"], "Matrix drift")
    require(
        meta["format"] == "application-v2"
        and meta["commit"] == proof["sha"]
        and meta["tag"] == proof["tag"]
        and meta["version"] == proof["version"],
        "Wrong application",
    )
    return meta


def matrix(meta):
    result: dict[str, tuple[str, ...]] = {"clean": CLEAN}
    for route in meta["paths"]:
        src = route["source"]
        key = src["kind"] + "/" + src["version"]
        require(
            key not in result
            and src == route["restore"]
            and route["target"]
            == dict(kind="package", version=meta["version"], sha=meta["commit"]),
            "Ambiguous route",
        )
        result[key] = MIGRATE
    require("git/0.1.3" in result, "Missing Git migration")
    if not any(k.startswith("package/") for k in result):
        result["synthetic"] = ("seed", *MIGRATE)
    for case in NEGATIVES:
        result[case] = (case,)
    result["resume"] = ("seed", "before", "doctor", "resume", "continued", *MIGRATE[3:])
    result["new-data"] = ("seed", *MIGRATE[:5], "new-data")
    return result


def validate(proof, meta, files, report):
    expected = matrix(meta)
    rows = report["rows"]
    equal(report["before"], files, "Wrong batch")
    equal(report["after"], files, "Frozen drift")
    require(
        len(rows) == len(expected) and {r["key"] for r in rows} == set(expected),
        "Incomplete application matrix",
    )
    require(
        report["previous"]
        == ("no previous application release" if "synthetic" in expected else "declared"),
        "Package scope",
    )
    source = next(
        r["source"]["sha"]
        for r in meta["paths"]
        if r["source"]["kind"] == "git" and r["source"]["version"] == "0.1.3"
    )
    pins = report["transfer"]
    require(
        len(pins) == 2 and all(re.fullmatch("[a-f0-9]{64}", v) for v in pins),
        "Missing transfer pins",
    )
    assembly = report["assembly"]
    require(
        meta["format"] == "application-v2" and assembly["mode"] == "candidate-frozen",
        "Wrong assembly mode",
    )
    equal(assembly["files"], files, "Changed assembly inputs")
    equal(assembly["binding"], binding(proof), "Assembly attempt")
    equal(assembly["exit"], 0, "Assembly failed")
    equal(assembly["runtime"], meta["inputs"]["runtime"], "Official runtime")
    equal(
        assembly["transport"],
        [
            verifier.PROOF,
            verifier.SUMS,
            f"seedance-maintenance-{proof['version']}-win_amd64.zip",
            meta["inputs"]["runtime"]["url"].rsplit("/", 1)[-1],
        ],
        "Preparation requests",
    )
    equal([assembly["kit"], assembly["notice"]], pins, "Assembly output")
    require(
        assembly["system"]
        and assembly["instance"]
        and type(assembly["size"]) is int
        and 0 < assembly["size"] <= 125_000_000
        and assembly["entry"]
        == (
            files[setup.name(proof["version"])]["sha256"]
            if setup.enabled(proof["version"])
            else meta["bootstrap"]["sha256"]
        ),
        "Assembly identity",
    )
    menu_stages: set[str] = (
        {"install", "upgrade", "continued", "rollback"}
        if setup.enabled(proof["version"])
        else set()
    )
    instances = {assembly["instance"]}
    backups = set()
    for row in rows:
        key = row["key"]
        case = "git" if key == "git/0.1.3" else key
        equal(row["inputs"], [*pins, proof["tag"], proof["sha"], case], "Wrong transfer")
        require(row["case"] == case, "Wrong guest case")
        equal(row["kit"], assembly["kit"], "Wrong offline input")
        equal(row["entry"], assembly["entry"], "Wrong trusted entry")
        instance = row["instance"]
        require(
            isinstance(instance, str) and instance and instance not in instances, "Reused guest"
        )
        instances.add(instance)
        equal(row["files"], files, "Mixed row files")
        equal(row["binding"], binding(proof), "Wrong attempt")
        equal(row["control"], [True, False, True], "Missing network control")
        require(row["system"] and row["limits"] and row["ok"] is True, "Incomplete observation")
        require(row["limits"] == LIMITS, "Wrong observation scope")
        if key in ("synthetic", "resume", "new-data") or "restored" in expected[key]:
            require(
                re.fullmatch("[0-9a-f]{32}", row["backup"]) and row["backup"] not in backups,
                "Backup identity",
            )
            backups.add(row["backup"])
            if key in ("synthetic", "resume", "new-data"):
                require(row["source"] == source, "Wrong synthetic predecessor")
        if key == "new-data":
            require(row["backup"] and row["data"] == "protected", "New data protection")
        if "restored" in expected[key]:
            require(row["invalidated"] is True, "Missing recovery isolation")
            require(
                row["backup"] and row["data"] == "preserved" and row["restored"] == row["source"],
                "Missing restoration",
            )
            if key not in {"synthetic", "resume"}:
                require(
                    any(
                        key == r["source"]["kind"] + "/" + r["source"]["version"]
                        and row["source"] == r["source"]["sha"]
                        for r in meta["paths"]
                    ),
                    "Wrong source",
                )
        equal([s["stage"] for s in row["steps"]], list(expected[key]), "Missing stage")
        for item in row["steps"]:
            stage = item["stage"]
            require(
                item["instance"] == instance
                and item["command"]
                == ("setup.exe " if stage in menu_stages else "python.exe ") + stage
                and item["isolated"] is True,
                "Mixed guest",
            )
            equal(item["exit"], 1 if stage in (*NEGATIVES, "repeat") else 0, "Unexpected exit")
            require(
                type(item["processes"]) is int
                and item["processes"] >= 1
                and type(item["native"]) is int
                and item["native"] >= 0,
                "Missing observation",
            )
            if stage in {"probe", "restored", "install", "upgrade", "continued"}:
                require(item["processes"] >= 3, "Missing child coverage")
            if key.startswith("git/") and stage in {"doctor", "upgrade", "rollback"}:
                require(item["native"] > 0, "Missing native coverage")
            for scope in ("member", "children", "denied"):
                check_counts(item[scope], stage)
    return digest(report)
