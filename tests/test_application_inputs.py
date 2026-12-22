"""Offline checks for the application feasibility inventory."""

import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import application_inputs as inputs  # noqa: E402

pytestmark = pytest.mark.component


def test_unverified_runtime_never_parsed(tmp_path):
    path = tmp_path / "runtime.tar.gz"
    path.write_bytes(b"invalid")
    with pytest.raises(ValueError, match="Runtime digest"):
        inputs.runtime_inventory(path, tmp_path / "absent")


@pytest.mark.parametrize("notice", [None, b"", b"example license"])
def test_wheel_inventory_requires_license_and_exact_identity(tmp_path, notice):
    path = tmp_path / "sample-1-py3-none-any.whl"
    with ZipFile(path, "w") as wheel:
        wheel.writestr("sample.dist-info/METADATA", "License-Expression: MIT\n")
        if notice is not None:
            wheel.writestr("sample.dist-info/licenses/LICENSE", notice)
    item = {"hash": "sha256:" + inputs.digest(path), "url": "https://example.invalid/" + path.name}
    if notice:
        result = inputs.inspect_wheel(path, item)
        assert result["license"] == "MIT" and len(result["notices"]) == 1
    else:
        with pytest.raises(ValueError, match="Missing license"):
            inputs.inspect_wheel(path, item)
    with pytest.raises(ValueError, match="identity"):
        inputs.inspect_wheel(path, dict(item, url=item["url"] + ".changed"))
    path.write_bytes(b"invalid")
    with pytest.raises(ValueError, match="identity"):
        inputs.inspect_wheel(path, item)
