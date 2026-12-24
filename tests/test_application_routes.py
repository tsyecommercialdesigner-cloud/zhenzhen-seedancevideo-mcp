"""Offline routing, including a non-first-parent edge and malformed histories."""

import base64
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "maintenance/src"))
from seedance_maintenance import application_routes as routes  # noqa: E402


def commit(parent):
    raw = f"tree {'1' * 40}\nparent {'a' * 40}\nparent {parent}\n\nlocal fixture\n".encode()
    oid = hashlib.sha1(b"commit %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()
    return oid, base64.b64encode(raw).decode()


@pytest.mark.parametrize("kind", ["git", "package"])
@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "order",
        "missing",
        "hash",
        "format",
        "same",
        "downgrade",
        "dup",
        "rollback",
        "data",
        "shape",
        "wrong",
    ],
)
@pytest.mark.unit
def test_local_chain(kind, fault):
    start = routes.HISTORY["0.1.3"][2]
    middle, first = commit(start)
    end, second = commit(middle)
    source: dict = dict(kind=kind, sha=start, version="0.1.3", schema=5, assets=5, digest="c" * 64)
    row: dict = dict(
        source=source,
        restore=source,
        target=dict(kind="package", version="1.0.0", sha=end),
        chain=[second, first],
        data="unchanged",
    )
    meta: dict = dict(format="application-v2", paths=[row], version="1.0.0", commit=end)
    if fault == "downgrade":
        row["target"]["version"] = meta["version"] = "0.1.2"
        with pytest.raises(ValueError, match="NOT_AN_UPGRADE"):
            routes.route(meta, source)
        return
    if fault == "ok":
        assert routes.route(meta, source) == row
        return
    if fault == "order":
        row["chain"].reverse()
    elif fault == "missing":
        row["chain"].pop()
    elif fault == "hash":
        row["chain"][0] = base64.b64encode(b"bad").decode()
    elif fault == "format":
        meta["commit"] = "0" * 64
    elif fault == "same":
        meta["version"] = source["version"]
    elif fault == "dup":
        meta["paths"].append(row)
    elif fault == "rollback":
        row["restore"] = {}
    elif fault == "data":
        row["data"] = "irreversible"
    elif fault == "shape":
        source = dict(source, kind="git" if kind == "package" else "package")
    else:
        source = dict(source, sha="d" * 40)
    with pytest.raises(ValueError):
        routes.route(meta, source)


@pytest.mark.component
def test_old_git_crlf_and_local_changes(tmp_path, monkeypatch):
    import subprocess

    from seedance_maintenance import application_source as src
    from seedance_maintenance.bootstrap import REPO

    tmp_path = tmp_path / "legacy"
    tmp_path.mkdir()

    def git(*args):
        return (
            subprocess.check_output(
                ["git", "-c", "core.hooksPath=NUL", "-c", "core.autocrlf=true", *args], cwd=tmp_path
            )
            .decode()
            .strip()
        )

    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "NUL" if sys.platform == "win32" else "/dev/null")
    git("init")
    git("remote", "add", "origin", "https://github.com/" + REPO)
    (tmp_path / "uv.lock").write_bytes(b"version = 1\r\n")
    project = tmp_path / "pyproject.toml"
    project.write_bytes(b'[project]\r\nversion = "0.1.3"\r\n')
    source = tmp_path / "src/package/__init__.py"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"")
    git("add", "uv.lock", "pyproject.toml", "src")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-m",
        "fixture",
    )
    git("tag", "v0.1.3")
    sha = git("rev-parse", "HEAD")
    monkeypatch.setitem(src.HISTORY, "0.1.3", (5, 5, sha))
    assert src.git_identity(tmp_path, ())["sha"] == sha
    cache = source.parent / "__pycache__"
    cache.mkdir()
    pyc = cache / "__init__.cpython-312.pyc"
    pyc.write_bytes(b"generated")
    assert src.git_identity(tmp_path, ())["sha"] == sha
    assert pyc.read_bytes() == b"generated"
    for name in ("other.cpython-312.pyc", "__init__.cpython-311.pyc", "__init__.pyc"):
        extra = cache / name
        extra.touch()
        with pytest.raises(ValueError, match="UNKNOWN_FILE"):
            src.git_identity(tmp_path, ())
        extra.unlink()
    with monkeypatch.context() as mock:
        mock.setattr(Path, "is_symlink", lambda self: self == pyc)
        with pytest.raises(ValueError, match="UNKNOWN_FILE"):
            src.git_identity(tmp_path, ())
    unknown = tmp_path / "other.txt"
    unknown.write_bytes(b"keep")
    with pytest.raises(ValueError, match="UNKNOWN_FILE"):
        src.git_identity(tmp_path, ())
    assert unknown.read_bytes() == b"keep"
    unknown.unlink()
    alt = tmp_path / ".git/objects/info/alternates"
    alt.write_bytes(b"somewhere")
    with pytest.raises(ValueError, match="GIT_LAYOUT"):
        src.git_identity(tmp_path, ())
    alt.unlink()
    git("remote", "set-url", "origin", "https://example.invalid/untrusted")
    with pytest.raises(ValueError, match="GIT_ORIGIN"):
        src.git_identity(tmp_path, ())
    git("remote", "set-url", "origin", "https://github.com/" + REPO)
    git("tag", "-d", "v0.1.3")
    with pytest.raises(subprocess.CalledProcessError):
        src.git_identity(tmp_path, ())
    git("tag", "v0.1.3")
    project.write_bytes(project.read_bytes() + b"# changed\r\n")
    with pytest.raises(ValueError, match="GIT_MODIFIED"):
        src.git_identity(tmp_path, ())


@pytest.mark.unit
@pytest.mark.parametrize("version,count", [("0.1.5", 5), ("1.2.3", 6)])
def test_reviewed_package_count(version, count):
    start = "c" * 40
    end, edge = commit(start)
    for assets in (5, 6):
        source = dict(
            kind="package", version=version, sha=start, schema=5, assets=assets, digest="e" * 64
        )
        row = dict(
            source=source,
            restore=source,
            target=dict(kind="package", version="2.0.0", sha=end),
            chain=[edge],
            data="unchanged",
        )
        meta = dict(format="application-v2", paths=[row], version="2.0.0", commit=end)
        if assets == count:
            assert routes.route(meta, source) == row
        else:
            with pytest.raises(ValueError):
                routes.route(meta, source)
