"""Exact package path selection. Never ask Git or a remote to resolve a floating ref."""

import base64
import hashlib
import re

from .bootstrap import check, hexid

HISTORY = {
    "0.1.0": (2, 4, "7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16"),
    "0.1.1": (3, 5, "bcf986a5bccbaec911de29421358c7f9abbe1086"),
    "0.1.2": (4, 5, "fdcedaf7bcb8658d5b64b8e0d1b1b4cd48ffaeeb"),
    "0.1.3": (5, 5, "fe4815c3bebcdc9b28a65788905b97d49b9bada1"),
}


def ancestry(before: str, after: str, chain: list[str]):
    check(
        hexid(before) and hexid(after) and before != after and 0 < len(chain) <= 4096,
        "ANCESTRY_MISSING",
    )
    parents = {after}
    for encoded in chain:
        data = base64.b64decode(encoded, validate=True)
        oid = hashlib.sha1(b"commit %d\0" % len(data) + data, usedforsecurity=False).hexdigest()
        check(oid in parents and oid != before, "ANCESTRY_CONFLICT")
        header, separator, _ = data.partition(b"\n\n")
        check(separator and re.match(rb"tree [0-9a-f]{40}\n", header), "COMMIT_FORMAT")
        parents = {
            row[7:].decode("ascii")
            for row in header.splitlines()
            if re.fullmatch(rb"parent [0-9a-f]{40}", row)
        }
    check(before in parents, "ANCESTRY_INCOMPLETE")


def package_assets(version: str) -> int:
    # Count alone never admits a route. The reviewed row also pins SHA and receipt.
    return 5 if tuple(map(int, version.split("."))) <= (0, 1, 5) else 6


def route(meta: dict, source: dict):
    kind = source["kind"]
    check(
        kind in {"git", "package"}
        and hexid(source["sha"])
        and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", source["version"])
        and source["version"] != meta["version"],
        "UNSUPPORTED_SOURCE",
    )
    if meta.get("format") == "application-v2":
        check(
            tuple(map(int, source["version"].split(".")))
            < tuple(map(int, meta["version"].split("."))),
            "NOT_AN_UPGRADE",
        )
    if kind == "git":
        check(
            HISTORY.get(source["version"]) == (source["schema"], source["assets"], source["sha"]),
            "HISTORICAL_IDENTITY",
        )
    else:
        check(
            source["schema"] == 5 and source["assets"] == package_assets(source["version"]),
            "PACKAGE_IDENTITY",
        )
    check(hexid(source["digest"], 64), "SOURCE_DIGEST")
    target = dict(kind="package", version=meta["version"], sha=meta["commit"])
    rows = [row for row in meta["paths"] if row["source"] == source and row["target"] == target]
    check(len(rows) == 1, "UNSUPPORTED_OR_AMBIGUOUS")
    row = rows[0]
    check(row["data"] == "unchanged" and row["restore"] == source, "ROLLBACK_UNAVAILABLE")
    ancestry(source["sha"], meta["commit"], row["chain"])
    return row
