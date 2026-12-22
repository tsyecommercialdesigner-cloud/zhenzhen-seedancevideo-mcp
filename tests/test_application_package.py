"""Offline contract checks for application-v1."""

import io
import json
import stat
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "maintenance/src"))
from seedance_maintenance import application as pkg  # noqa: E402

pytestmark = pytest.mark.component


def archive(members):
    out = io.BytesIO()
    with ZipFile(out, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return out.getvalue()


@pytest.mark.parametrize(
    "name",
    [
        "../x",
        "AUX.txt",
        "x.",
        "x:stream",
        "C:/tmp",
        "/foo",
        "a//b",
        "file.zip",
        "x\\y",
        "data/.env",
        "other.sqlite3",
        "file.key",
        "x~1",
        "test.pyc",
    ],
)
def test_unsafe_payload_name(name):
    with pytest.raises(ValueError, match="PAYLOAD_PATH"):
        # Windows zipfile normalizes backslashes on write. Exercise the actual wire name.
        raw = archive({name: b"bad"})
        pkg.scan(raw.replace(b"x/y", b"x\\y") if name == "x\\y" else raw)


@pytest.mark.parametrize(
    "case", ["link", "junction", "alias", "overlap", "budget", "count", "single"]
)
def test_payload_budget_and_aliases(case, monkeypatch):
    item = ZipInfo("entry")
    if case == "link":
        item.external_attr = stat.S_IFLNK << 16
    if case == "junction":
        item.external_attr = stat.FILE_ATTRIBUTE_REPARSE_POINT
    other = {"alias": "ENTRY", "overlap": "entry/file"}.get(case, "next")
    if case in {"budget", "count", "single"}:
        monkeypatch.setattr(
            pkg, dict(budget="LIMIT", count="MAX_FILES", single="MAX_FILE")[case], 1
        )
    with pytest.raises(ValueError):
        pkg.scan(archive({item: b"ab", other: b"c"}))


@pytest.mark.parametrize(
    "case", ["valid", "changed", "unexpected", "wrong_pin", "wrong_commit", "missing"]
)
def test_private_environments(tmp_path, case):
    sha = "1" * 40
    parts = {
        "runtime": archive({"python.exe": b"demo", "python312.dll": b"x", "python312._pth": b"x"}),
        **{
            k: archive({"pywintypes312.dll": b"x", "role": k.encode()}) for k in ("service", "tool")
        },
    }
    meta: dict = dict(
        format="application-v1",
        version="1",
        tag="v1",
        commit=sha,
        platform="win_amd64",
        files={k: pkg.scan(v) for k, v in parts.items()},
        parts={k: pkg.pin(v) for k, v in parts.items()},
    )
    if case == "changed":
        meta["files"]["service"]["role"]["sha256"] = "0" * 64
    files = {k + ".zip": v for k, v in parts.items()}
    files["application.json"] = json.dumps(meta).encode()
    if case == "missing":
        del files["service.zip"]
    if case == "unexpected":
        files["rogue.exe"] = b"bad"
    files["manifest.json"] = json.dumps({k: pkg.pin(v) for k, v in files.items()}).encode()
    raw = archive(files)
    pin = pkg.pin(raw if case != "wrong_pin" else b"other")
    target = tmp_path / "private"
    if case != "valid":
        with pytest.raises(ValueError):
            pkg.expand(raw, pin, target, "tool", "2" * 40 if case == "wrong_commit" else sha)
        assert not target.exists()
        return
    pkg.expand(raw, pin, tmp_path / "app", "service", sha)
    pkg.expand(raw, pin, target, "tool", sha)
    (tmp_path / "app" / "role").unlink()
    assert (target / "role").read_bytes() == b"tool"
    with pytest.raises(ValueError):
        pkg.verify_files(tmp_path / "app", meta["files"]["runtime"] | meta["files"]["service"])
