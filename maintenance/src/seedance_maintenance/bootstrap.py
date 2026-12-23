"""Pinned, standard-library-only Windows bootstrap shared by the installed CLI."""

import argparse
import hashlib
import http.client
import io
import json
import re
import stat
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import getproxies_environment, proxy_bypass

REPO = "tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp"

PROOF = "qualification.json"
SUMS = "SHA256SUMS.txt"


class EvidenceError(ValueError):
    """Only emit constant diagnostics, never remote strings or signed locations."""


def check(ok, code="EVIDENCE_MISMATCH"):
    if not ok:
        raise EvidenceError(code)


def connection(host):
    proxies = getproxies_environment()
    proxy = proxies.get("https") or proxies.get("all")
    if not proxy or proxy_bypass(host):
        return http.client.HTTPSConnection(host, timeout=35)
    # Only a plain HTTP CONNECT tunnel. TLS remains end to end to the approved target.
    try:
        parsed = urlsplit(proxy if "://" in proxy else "http://" + proxy)
        if (
            parsed.scheme != "http"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or parsed.port == 0
        ):
            raise ValueError
        client = http.client.HTTPSConnection(parsed.hostname, parsed.port or 80, timeout=35)
        client.set_tunnel(host, 443)
        return client
    except ValueError:
        raise EvidenceError("RELEASE_PROXY_UNSUPPORTED check-session-proxy") from None


def fetch(url, limit=4_000_000):
    original = url
    for i in range(4):
        part = urlsplit(url)
        check(
            part.scheme == "https"
            and part.netloc
            in (
                "github.com",
                "raw.githubusercontent.com",
                "release-assets.githubusercontent.com",
                "objects.githubusercontent.com",
            ),
            "UNSAFE_REDIRECT",
        )
        check(
            part.netloc != "github.com"
            or (
                url == original
                and part.path.startswith(f"/{REPO}/releases/download/")
                and not part.query
            ),
            "UNSAFE_REDIRECT",
        )
        if part.netloc == "raw.githubusercontent.com":
            check(
                url == original
                and not part.query
                and re.fullmatch(
                    f"/{REPO}/[0-9a-f]{{40}}/maintenance/src/seedance_maintenance/bootstrap[.]py",
                    part.path,
                ),
                "UNSAFE_REDIRECT",
            )
        conn = connection(part.netloc)
        try:
            conn.request(
                "GET",
                part.path + ("?" + part.query if part.query else ""),
                headers={"User-Agent": "seedance-maintenance"},
            )
            with conn.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308):
                    url = response.getheader("Location") or ""
                    continue
                if response.status in (403, 429):
                    retry = response.getheader("Retry-After")
                    reset = response.getheader("X-RateLimit-Reset")
                    hint = "ACCESS_DENIED check-public-access"
                    if (
                        response.status == 429
                        or response.getheader("X-RateLimit-Remaining") == "0"
                        or retry
                    ):
                        hint = "RATE_LIMIT retry-later"
                        if retry and retry.isdecimal():
                            hint += f" seconds={int(retry)}"
                        elif reset and reset.isdecimal():
                            hint += f" epoch={int(reset)}"
                    raise EvidenceError(hint)
                check(response.status == 200, "PUBLIC_REQUEST_FAILED check-release")
                size = response.getheader("Content-Length")
                check(size is None or int(size) <= limit, "SIZE_LIMIT")
                raw = response.read(limit + 1)
                check(
                    len(raw) <= limit and (size is None or len(raw) == int(size)),
                    "INCOMPLETE_RESPONSE",
                )
                return raw
        except (OSError, http.client.HTTPException):
            if i:
                raise EvidenceError("NETWORK_FAILURE retry-later") from None
        finally:
            conn.close()
    raise EvidenceError("REDIRECT_LIMIT")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def one(rows):
    check(len(rows) == 1, "MISSING_OR_DUPLICATE")
    return rows[0]


def artifact(tag, name, pin):
    check(
        re.fullmatch(r"v\d+\.\d+\.\d+", tag)
        and re.fullmatch(r"[\w.-]+", name)
        and 0 < pin["size"] <= 100_000_000
    )
    raw = fetch(f"https://github.com/{REPO}/releases/download/{tag}/{name}", pin["size"])
    check(len(raw) == pin["size"] and digest(raw) == pin["sha256"], "BAD_DOWNLOAD")
    return raw


def strict(raw):
    def unique(pairs):
        check(len(pairs) == len({key.casefold() for key, _ in pairs}), "DUPLICATE_KEY")
        return dict(pairs)

    return json.loads(raw, object_pairs_hook=unique)


def positive(value):
    return type(value) is int and 0 < value <= 2**63 - 1


def hexid(value, length=40):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{" + str(length) + "}", value)


def pin_ok(pin):
    return set(pin) == {"size", "sha256"} and positive(pin["size"]) and hexid(pin["sha256"], 64)


def validate_proof(p, tag, sha):
    v = tag[1:]
    check(
        re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+", tag)
        and tag not in ("v0.1.0", "v0.1.1", "v0.1.2")
    )
    check(
        set(p)
        == set(
            (
                "schema repository tag version maintenance_version sha "
                "workflow_sha run_id attempt notes_sha256 quality_run_id main "
                "matrix_sha256 regression_job artifact_id files"
            ).split()
        )
    )
    check(
        p["schema"] == 5
        and type(p["schema"]) is int
        and p["repository"] == REPO
        and p["version"] == p["maintenance_version"] == v
        and p["tag"] == tag
        and p["sha"] == sha
        and hexid(sha)
        and hexid(p["workflow_sha"])
    )
    check(
        all(
            positive(p[k])
            for k in ("run_id", "attempt", "artifact_id", "regression_job", "quality_run_id")
        )
    )
    check(hexid(p["matrix_sha256"], 64) and hexid(p["notes_sha256"], 64))
    stem = "zhenzhen_seedancevideo_mcp-" + v
    check(
        set(p["files"])
        == {
            stem + ".tar.gz",
            stem + "-py3-none-any.whl",
            f"seedance-maintenance-{v}-win_amd64.zip",
            SUMS,
        }
        and all(pin_ok(x) for x in p["files"].values())
    )
    r = p["main"]
    check(
        set(r)
        == set(
            (
                "schema repository repository_id event pr workflow workflow_sha "
                "run_id attempt job candidate tree tools inputs scope reason "
                "counts base head artifact job_id workflow_id app_id conclusion "
                "merged"
            ).split()
        )
    )
    check(
        r["repository"] == REPO
        and r["workflow"] == ".github/workflows/ci.yml"
        and r["event"] in ("pull_request", "merge_group")
        and r["workflow_sha"] == r["candidate"]
        and r["schema"] == 1
        and type(r["schema"]) is int
    )
    check(
        r["job"] == "gate"
        and r["app_id"] == 15368
        and r["conclusion"] == "success"
        and r["merged"] == sha
        and r["run_id"] == p["quality_run_id"]
        and r["run_id"] != p["run_id"]
    )
    check(
        all(
            positive(r[k])
            for k in ("repository_id", "run_id", "attempt", "job_id", "workflow_id", "pr")
        )
    )
    check(
        hexid(r["tree"])
        and hexid(r["candidate"])
        and r["tools"] == {"python": "3.12.14", "uv": "0.12.9"}
    )
    check(
        set(r["inputs"])
        == set(
            "uv.lock pyproject.toml .python-version scripts .github src maintenance tests".split()
        )
        and all(hexid(x) for x in r["inputs"].values())
    )
    for key, ref in (("head", "dev"), ("base", "main")):
        check(r[key] == dict(ref=ref, repo=REPO, sha=r[key]["sha"]) and hexid(r[key]["sha"]))
    a = r["artifact"]
    check(
        set(a) == {"id", "sha256", "archive"}
        and positive(a["id"])
        and hexid(a["sha256"], 64)
        and re.fullmatch("sha256:[0-9a-f]{64}", a["archive"])
    )
    check(
        r["scope"] in ("regular", "documentation")
        and isinstance(r["reason"], str)
        and r["reason"].strip()
        and set(r["counts"]) == {"contract", "integration"}
    )
    for group in r["counts"].values():
        check(
            set(group)
            == set("selected executed passed discovered skipped failed conclusion".split())
            and group["conclusion"] == "success"
        )
        check(
            all(type(x) is int for k, x in group.items() if k != "conclusion")
            and group["discovered"] >= group["selected"] == group["executed"] == group["passed"] > 0
            and group["failed"] == group["skipped"] == 0
        )
        check(r["scope"] == "documentation" or group["discovered"] == group["selected"])


SCOPE = dict(
    regression="full",
    installs=["sdist", "wheel"],
    sources=["v0.1.0", "v0.1.1", "v0.1.2"],
    uv=["0.12.9", "0.12.8"],
    rollback="offline",
    github_api="zero",
)


def validate_public(p, notice, proof_pin, zip_pin, sums, bootstrap_hash):
    validate_proof(p, p["tag"], p["sha"])
    check(
        set(notice)
        == set(
            (
                "publisher repository tag sha run_id attempt workflow_sha "
                "release_id jobs approvals bootstrap bootstrap_sha256 assets "
                "status scope"
            ).split()
        )
    )
    check(
        all(
            notice[k] == p[k]
            for k in ("repository", "tag", "sha", "workflow_sha", "run_id", "attempt")
        )
    )
    check(
        notice["publisher"] == REPO.split("/")[0]
        and notice["status"] == "published"
        and positive(notice["release_id"])
    )
    check(
        notice["scope"] == SCOPE
        and positive(notice["run_id"])
        and positive(notice["attempt"])
        and notice["approvals"] == ["release-draft", "release-publish"]
        and notice["jobs"]
        == dict.fromkeys(
            ("qualify", "regression", "candidate", "release-quality", "draft", "publish"), "success"
        )
    )
    check(
        notice["bootstrap"]
        == f"https://raw.githubusercontent.com/{REPO}/{p['sha']}/maintenance/src/seedance_maintenance/bootstrap.py"
        and notice["bootstrap_sha256"] == bootstrap_hash
    )
    check(
        pin_ok(proof_pin)
        and notice["assets"] == {**p["files"], PROOF: proof_pin}
        and all(pin_ok(x) for x in notice["assets"].values())
    )
    check(p["files"][f"seedance-maintenance-{p['version']}-win_amd64.zip"] == zip_pin)
    check(p["files"][SUMS] == dict(size=len(sums), sha256=digest(sums)))
    lines = sums.decode("ascii").splitlines()
    check(
        len(lines) == 3
        and set(lines) == {v["sha256"] + "  " + k for k, v in p["files"].items() if k != SUMS}
    )


def audit(tag, sha, proof_pin, zip_pin):
    raw = Path(proof_pin["notice"]).read_bytes()
    check(digest(raw) == proof_pin["trusted_sha256"], "UNTRUSTED_NOTICE")
    notice = strict(raw)
    pin = {k: proof_pin[k] for k in ("size", "sha256")}
    check(pin_ok(pin) and notice["assets"][PROOF] == pin)
    p = strict(artifact(tag, PROOF, pin))
    validate_proof(p, tag, sha)
    sums = artifact(tag, SUMS, p["files"][SUMS])
    validate_public(p, notice, pin, zip_pin, sums, digest(Path(__file__).read_bytes()))
    return p


def check_archive_budget(count, expanded, download):
    check(
        0 < count < 200 and 0 < expanded <= 150_000_000 and 0 < download <= 100_000_000,
        "ARCHIVE_LIMIT",
    )


def layout(z):
    names = z.namelist()
    check(len(names) == len(set(n.casefold() for n in names)), "ARCHIVE_LIMIT")
    check_archive_budget(len(names), sum(i.file_size for i in z.infolist()), z.fp.seek(0, 2))
    for info in z.infolist():
        if info.filename in {"application.json", "manifest.json", "matrix.json", "member.ps1"}:
            check(info.file_size <= 4_000_000, "METADATA_LIMIT")
    extras = {"application.json", "runtime.zip", "service.zip", "tool.zip"}
    v2 = (extras - {"runtime.zip"}) | {"member.ps1"}
    if "member.ps1" in names:
        check(
            v2 <= set(names)
            and "runtime.zip" not in names
            and strict(z.read("application.json")).get("format") == "application-v2",
            "partial v2 application",
        )
        extras = v2
    elif extras.intersection(names):
        check(extras.issubset(names), "partial application")
        check(
            strict(z.read("application.json")).get("format") == "application-v1",
            "application layout",
        )
    for item in z.infolist():
        check(
            item.orig_filename == item.filename
            and not item.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and not item.flag_bits & 1
            and not stat.S_ISLNK(item.external_attr >> 16)
            and (
                item.filename in extras
                or item.filename in ("manifest.json", "matrix.json", "LICENSES.txt")
                or re.fullmatch(r"wheels/[a-zA-Z0-9_.+-]+\.whl", item.filename)
            ),
            "ARCHIVE_PATH",
        )
    manifest = strict(z.read("manifest.json"))
    check(set(manifest) == set(names) - {"manifest.json"})
    for name, pin in manifest.items():
        check(
            pin == dict(size=z.getinfo(name).file_size, sha256=digest(z.read(name))),
            "MEMBER_DIGEST",
        )
    check({"matrix.json", "LICENSES.txt"} <= set(names), "ARCHIVE_REQUIRED")
    if extras.intersection(names):
        meta = strict(z.read("application.json"))
        embedded = "member.ps1" in names
        parts = {"runtime", "service", "tool"}
        check(
            set(meta["parts"]) == set(meta["files"]) == parts
            and all(
                meta["parts"][p] == manifest[p + ".zip"]
                for p in parts
                if not embedded or p != "runtime"
            ),
            "PART_CHANGED",
        )
        wheel = f"wheels/zhenzhen_seedance_maintenance-{meta['version']}-py3-none-any.whl"
        if embedded:
            check(meta["bootstrap"] == manifest["member.ps1"], "ENTRY_CHANGED")
            deps = meta["git_wheels"]
        else:
            deps = {
                n: row.get("hash", "").removeprefix("sha256:")
                for n, row in meta["inputs"]["tool"].items()
            }
            check(
                all(
                    row.get("hash", "").startswith("sha256:")
                    for row in meta["inputs"]["tool"].values()
                ),
                "WHEEL_SET",
            )
        check(
            {n for n in names if n.startswith("wheels/")} == {wheel} | {"wheels/" + n for n in deps}
            and manifest[wheel]["sha256"] == meta["identities"]["tool"]["wheel"]
            and all(manifest["wheels/" + n]["sha256"] == value for n, value in deps.items()),
            "WHEEL_SET",
        )
    return names, extras


def unpack(raw, proof, folder):
    check(len(raw) <= 100_000_000, "ARCHIVE_LIMIT")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names, extras = layout(z)
        if "application.json" in names:
            application = strict(z.read("application.json"))
            check(
                application["version"] == proof["version"]
                and application["commit"] == proof["sha"],
                "APPLICATION_BATCH",
            )
        matrix = z.read("matrix.json")
        meta = strict(matrix)
        check(
            digest(matrix) == proof["matrix_sha256"]
            and meta["platform"] == "win_amd64"
            and meta["maintenance"] == meta["target"] == proof["version"]
        )
        wheel = one([n for n in names if n.startswith("wheels/zhenzhen_seedance_maintenance-")])
        check(wheel == f"wheels/zhenzhen_seedance_maintenance-{proof['version']}-py3-none-any.whl")
        with zipfile.ZipFile(io.BytesIO(z.read(wheel))) as inner:
            check(
                inner.read("seedance_maintenance/matrix.json") == matrix
                and inner.read("seedance_maintenance/bootstrap.py") == Path(__file__).read_bytes(),
                "TOOL_IDENTITY",
            )
        for member in names:
            if member not in extras:
                z.extract(member, folder)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("sha")
    parser.add_argument("proof_size", type=int)
    parser.add_argument("proof_hash")
    parser.add_argument("zip_size", type=int)
    parser.add_argument("zip_hash")
    parser.add_argument("home", type=Path)
    parser.add_argument("--notice", type=Path, required=True)
    parser.add_argument("--trusted-sha256", required=True)
    a = parser.parse_args()
    pin = dict(size=a.zip_size, sha256=a.zip_hash)
    proof = audit(
        a.tag,
        a.sha,
        dict(
            size=a.proof_size,
            sha256=a.proof_hash,
            notice=str(a.notice),
            trusted_sha256=a.trusted_sha256,
        ),
        pin,
    )
    name = f"seedance-maintenance-{a.tag[1:]}-win_amd64.zip"
    raw = artifact(a.tag, name, pin)
    dest = a.home / a.tag / a.zip_hash
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / "verified"
        unpack(raw, proof, staged)
        (staged / name).write_bytes(raw)
        if dest.exists():
            for path in [dest, *dest.rglob("*")]:
                check(not path.is_symlink() and not path.is_junction(), "CACHE_LINK")

            def contents(root):
                return {
                    p.relative_to(root): digest(p.read_bytes())
                    for p in root.rglob("*")
                    if p.is_file()
                }

            check(contents(dest) == contents(staged), "CACHE_CHANGED")
        else:
            staged.rename(dest)
    print(dest)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            "BOOTSTRAP_FAILED",
            str(error) if type(error) is EvidenceError else "check-release-and-storage",
            file=sys.stderr,
        )
        sys.exit(1)
