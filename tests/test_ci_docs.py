"""Check conservative documentation classification and its actual checks."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("ci_docs", SCRIPTS / "ci_docs.py")
assert spec is not None and spec.loader is not None
docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs)


@pytest.fixture
def history(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    git("init", "-b", "dev")
    git("config", "user.email", "local@example.invalid")
    git("config", "user.name", "Fixture")
    for name in ("README.md", "MANUAL.md", "code.py"):
        (tmp_path / name).write_text("a")
    git("add", ".")
    git("commit", "-m", "baseline")
    return git, git("rev-parse", "HEAD")


def test_full_diff_and_tier_selection(tmp_path, history):
    git, base = history
    for path in ("README.md", "MANUAL.md"):
        (tmp_path / path).write_text("b")
        git("commit", "-am", "edit")
    head = git("rev-parse", "HEAD")
    for tier in ("dev", "main"):
        assert docs.scope(tier, base, head, validator_ready=True)[0] == ["MANUAL.md", "README.md"]
        assert not docs.scope(tier, base, head, validator_ready=False)[0]
        assert not docs.scope(tier, base, head, validator_ready=True, source_verified=False)[0]
    assert not docs.scope("release", base, head, validator_ready=True)[0]
    for missing in (head, "", "0" * 40, "f" * 40):
        assert not docs.eligible(missing, head)


@pytest.mark.parametrize(
    "change",
    [
        "rename",
        "mode",
        "link",
        "delete",
        "mixed",
        "docs/x.json",
        "docs/x.md",
        "scripts/check_manual.py",
        "uv.lock",
        ".github/workflows/ci.yml",
        "template.txt",
    ],
)
def test_fallback(tmp_path, history, change):
    git, base = history
    if change == "rename":
        git("mv", "code.py", "code.md")
    elif change == "mode":
        git("update-index", "--chmod=+x", "MANUAL.md")
    elif change == "link":
        blob = git("rev-parse", "HEAD:code.py")
        git("update-index", "--cacheinfo", f"120000,{blob},MANUAL.md")
    elif change == "delete":
        git("rm", "MANUAL.md")
    else:
        path = tmp_path / ("code.py" if change == "mixed" else change)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text("changed")
        git("add", ".")
    git("commit", "-m", "non-doc")
    (tmp_path / "README.md").write_text("last")
    # Do not re-stage the regular worktree file over the synthetic index mode.
    git("add", "--", "README.md")
    git("commit", "-m", "docs only at tip")
    if change in {"link", "mode"}:
        expected = "120000" if change == "link" else "100755"
        assert git("ls-tree", "HEAD", "MANUAL.md").split()[0] == expected
    assert not docs.eligible(base, git("rev-parse", "HEAD"))


@pytest.mark.parametrize("data", [b"incomplete", b"truncated\0", b"\xff\0README.md\0"])
def test_corrupt_diff(monkeypatch, data):
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: data)
    assert not docs.eligible("a" * 40, "b" * 40)


def test_links_and_fences(tmp_path):
    guide = tmp_path / "guide.md"
    (tmp_path / "target.md").write_text("target", encoding="utf-8")
    guide.write_text("[link](target.md)\n\n```python\npass\n```\n", encoding="utf-8")
    docs.check_document(tmp_path, "guide.md")
    guide.write_text("[link](missing.md)\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid local link"):
        docs.check_document(tmp_path, "guide.md")
    guide.write_text("```python\npass\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unclosed"):
        docs.check_document(tmp_path, "guide.md")


def test_dev_document_change_rejects_secret(tmp_path):
    (tmp_path / "README.md").write_text("sk-" + "x" * 28)
    with pytest.raises(ValueError, match="Secret"):
        docs.check_document(tmp_path, "README.md")


def test_release_never_uses_branch_document_scope(monkeypatch):
    monkeypatch.setattr(docs, "eligible", lambda *a: ["README.md"])
    assert not docs.scope("release", "a" * 40, "b" * 40, validator_ready=True)[0]
