"""Exercise the real workflow precheck against isolated Git histories."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def release_repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.check_output(["git", *args], text=True, encoding="utf-8").strip()

    git("init", "-b", "main")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "Synthetic Test")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.1.0.dev1"\n')
    (tmp_path / "MANUAL.md").write_text(
        "本手册对应 **0.1.0.dev1**，发布待确认。\n\n## 验收记录\n待确认。\n", encoding="utf-8"
    )
    (tmp_path / "runtime.py").write_text("runtime\n")
    git("add", ".")
    git("commit", "-m", "base")
    git("switch", "-c", "dev")
    (tmp_path / "runtime.py").write_text("released runtime\n")
    git("add", ".")
    git("commit", "-m", "release source")
    source = git("rev-parse", "HEAD")
    git("switch", "main")
    git("merge", "--no-ff", "dev", "-m", "release")
    release = git("rev-parse", "HEAD")
    git("tag", "v0.1.0.dev1")
    git("update-ref", "refs/remotes/origin/main", release)
    git("switch", "dev")
    git("switch", "-c", "manual-backfill")
    (tmp_path / "MANUAL.md").write_text(
        "本手册对应 **0.1.0.dev1**，发布事实由人工核对。\n\n## 验收记录\n已验收。\n",
        encoding="utf-8",
    )
    git("add", ".")
    git("commit", "-m", "manual")
    return git, source, release


@pytest.fixture
def precheck(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import ci_check

    monkeypatch.setattr(ci_check, "ROOT", tmp_path)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "check_manual.py").write_text("raise SystemExit(0)")
    calls = []
    monkeypatch.setattr(ci_check, "run_suite", lambda tier, docs: calls.append(docs) or 0)

    def check(base, head, tier="main"):
        assert ci_check.branch_check(tier, base, head, lookup_dev=lambda commit: base) == 0
        return calls[-1]

    return check


@pytest.mark.parametrize("name", ["MANUAL.md", "README.md"])
@pytest.mark.parametrize(
    "command", ["Install: winget install Python.Python.3.12", "安装时运行 **uv** sync"]
)
def test_install_prose_scope(release_repo, precheck, name, command):
    git, _, _ = release_repo
    doc = Path(name)
    if not doc.exists():
        doc.write_text("# README\n", encoding="utf8")
        git("add", name)
        git("commit", "-m", "baseline")
    base = git("rev-parse", "HEAD")
    with doc.open("a", encoding="utf8") as stream:
        stream.write(f"\n{command}\n")
    git("commit", "-am", "installation instructions")
    head = git("rev-parse", "HEAD")
    assert [precheck(base, head, tier) for tier in ("dev", "main")] == [False, False]


@pytest.mark.parametrize(
    "name,addition,light,required",
    [
        ("README.md", "See the manual.", True, True),
        ("README.md", "winget install Python.Python.3.12", False, True),
        ("scripts/hooks/guard_manual_write.py", "# updated guard", False, True),
        (".local/manuals/example/MANUAL.md", "Local copy", False, True),
        ("runtime.py", "# unrelated", False, False),
    ],
)
def test_manual_validator_triggers(
    release_repo, tmp_path, monkeypatch, name, addition, light, required
):
    git, _, _ = release_repo
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import ci_check

    monkeypatch.setattr(ci_check, "ROOT", tmp_path)
    monkeypatch.setattr(ci_check, "run_suite", lambda *args, **kwargs: 0)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/check_manual.py").write_text("raise SystemExit(7)")
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if name == "README.md":
        path.write_text("# README\n")
        git("add", name)
    base = git("write-tree")
    with path.open("a", encoding="utf8") as stream:
        stream.write(addition + "\n")
    git("add", "-f", name)
    target = git("write-tree")
    for tier in ("dev", "main"):
        record = SimpleNamespace(data={})
        code = ci_check.branch_check(tier, base, target, record=record)
        assert record.data["scope"] == ("documentation" if light else "regular")
        assert record.data["manual_required"] is required
        assert record.data.get("manual_exit") == (7 if required else None)
        assert code == (7 if required else 0)


def test_published_merge_source_manual_only_is_lightweight(release_repo, precheck):
    git, base, release = release_repo
    assert subprocess.run(["git", "merge-base", "--is-ancestor", release, "HEAD"]).returncode == 1
    assert precheck(base, git("rev-parse", "HEAD"))
    git("tag", "-d", "v0.1.0.dev1")
    assert not precheck(base, git("rev-parse", "HEAD"))


def test_mixed_and_ordinary(release_repo, tmp_path, precheck):
    git, base, _ = release_repo
    before = git("rev-parse", "HEAD")
    with (tmp_path / "MANUAL.md").open("a", encoding="utf8") as stream:
        stream.write("\n## Commands\n")
    git("add", "MANUAL.md")
    git("commit", "-m", "ordinary")
    assert precheck(before, git("rev-parse", "HEAD"))
    (tmp_path / "runtime.py").write_text("changed")
    git("add", "runtime.py")
    git("commit", "-m", "mixed")
    assert not precheck(base, git("rev-parse", "HEAD"))


@pytest.mark.parametrize(
    ("suffix", "message"),
    [
        (" [missing](missing.md)", "Invalid local link"),
        (" [outside](../outside.md)", "Invalid local link"),
        (" sk-" + "x" * 28, "Secret pattern"),
        ("   ", "Manual diff formatting"),
    ],
)
def test_manual_rejects_bad_links_secrets_and_whitespace(
    release_repo, tmp_path, suffix, message, precheck
):
    git, base, _ = release_repo
    (tmp_path / "MANUAL.md").write_text(
        "本手册对应 **0.1.0.dev1**，已发布。" + suffix + "\n\n## 验收记录\n已验收。\n",
        encoding="utf-8",
    )
    git("add", "MANUAL.md")
    git("commit", "-m", "backfill")
    if message == "Manual diff formatting":
        with pytest.raises(subprocess.CalledProcessError):
            precheck(base, git("rev-parse", "HEAD"))
    else:
        with pytest.raises(ValueError, match=message):
            precheck(base, git("rev-parse", "HEAD"))


def test_release_relation_accepts_source_and_rejects_unrelated(release_repo, tmp_path):
    import importlib.util
    import sys

    scripts = str(ROOT / "scripts")
    sys.path.insert(0, scripts)
    spec = importlib.util.spec_from_file_location(
        "ci_backfill_relation", Path(scripts) / "ci_backfill.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    git, source, release = release_repo
    assert module.release_source_reachable(release, release)
    assert not module.release_source_reachable(release)
    assert module.release_source_reachable(release, verified_dev=source)
    assert module.release_identity(source, "HEAD", lookup_dev=lambda sha: source)
    assert not module.release_identity(source, "HEAD", lookup_dev=lambda sha: "f" * 40)
    git("tag", "-d", "v0.1.0.dev1")
    assert not module.release_identity(source, "HEAD", lookup_dev=lambda sha: source)
    git("switch", "--orphan", "unrelated")
    (tmp_path / "orphan.txt").write_text("unrelated")
    git("add", "orphan.txt")
    git("commit", "-m", "unrelated")
    assert not module.release_source_reachable(release)


@pytest.mark.parametrize("name", ["MANUAL.md", "README.md"])
@pytest.mark.parametrize(
    "before,after",
    [
        ("", "Install: uv sync --upgrade"),
        ("", "安装：WinGet install Python.Python.3.12"),
        ("", "运行 **uv** *sync*"),
        ("", "使用 *winget* install Python"),
        ("", "运行 **uv**\nsync"),
        ("**uv** sync", "**uv** build"),
        ("**winget** install A", "**winget** install B"),
        ("使用 uv sync --locked", "使用 uv sync --offline"),
        ("", "[Download](https://example.invalid/setup.exe)"),
        ("[go][d]\n\n[d]: old.zip", "[go][d]\n\n[d]: new.zip"),
        ("", "<a href='new.zip'>download</a>"),
        ("", "https://example.invalid/download"),
    ],
)
def test_prose_requires_regular(monkeypatch, name, before, after):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import ci_docs

    monkeypatch.setattr(
        ci_docs.subprocess,
        "check_output",
        lambda cmd: (before if cmd[-1].startswith("base:") else after).encode(),
    )
    assert not ci_docs.safe_text_diff("base", "target", [name])
