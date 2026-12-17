"""Release control from the dispatch commit. No build or package imports in write jobs."""

import base64
import re
import tomllib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts import ci_platform as ci
    from scripts.ci_platform import require
else:
    from . import ci_platform as ci
    from .ci_platform import require


REPOSITORY = "tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp"
SUMS = "SHA256SUMS.txt"
PROOF = "qualification.json"


def metadata(project, lock):
    version = project["project"]["version"]
    require(
        project["project"]["name"] == "zhenzhen-seedancevideo-mcp"
        and re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}(?:\.dev[0-9]+)?", version),
        "Invalid version",
    )
    entry = ci.one([p for p in lock["package"] if p["name"] == project["project"]["name"]])
    require(entry["version"] == version and entry["source"] == {"editable": "."}, "Unexpected lock")
    return version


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
    push = ci.verified_push(repo, identity["main_run_id"], "main", sha)

    def read(name):
        blob = ci.api(f"repos/{repo}/contents/{name}?ref={sha}")
        require(blob["type"] == "file" and blob["encoding"] == "base64", "Unexpected metadata")
        return tomllib.loads(base64.b64decode(blob["content"]).decode())

    version = metadata(read("pyproject.toml"), read("uv.lock"))
    return dict(identity, version=version, tag="v" + version, main=push)


def verify_tag(data):
    tag = ci.api(f"repos/{data['repository']}/git/ref/tags/{data['tag']}")
    require(tag["object"]["type"] == "commit" and tag["object"]["sha"] == data["sha"], "Wrong tag")


def verify_remote(data, notes, files, release_id, draft):
    verify_tag(data)
    prefix = f"repos/{data['repository']}/releases/{ci.natural(release_id)}"
    release = ci.api(prefix)
    require(
        release["id"] == release_id
        and release["draft"] is draft
        and release["prerelease"] is False
        and release["tag_name"] == release["name"] == data["tag"]
        and release["body"] == notes,
        "Unexpected Release",
    )
    assets = ci.pages(prefix + "/assets")
    require(
        len(assets) == len(files) and {a["name"] for a in assets} == set(files), "Wrong attachments"
    )
    for asset in assets:
        file = files[asset["name"]]
        require(
            asset["state"] == "uploaded"
            and asset["size"] == file["size"]
            and asset["digest"] == "sha256:" + file["sha256"],
            "Wrong asset digest",
        )
    return release
