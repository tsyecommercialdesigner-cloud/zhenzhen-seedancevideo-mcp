"""Release control from the dispatch commit. No build or package imports in write jobs."""

import re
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
