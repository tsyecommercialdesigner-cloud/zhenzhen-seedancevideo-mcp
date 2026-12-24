"""Exercise a real Git backfill against isolated checks; no hosted Actions or API access."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_manual_gate import example

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[1]


def test_manual_backfill_through_two_pr_checks(tmp_path):
    text = example(tmp_path)
    for name in (
        "ci_backfill",
        "ci_evidence",
        "ci_check",
        "ci_docs",
        "ci_suite",
        "check_manual",
        "ci_branch",
        "ci_platform",
        "installer_release",
    ):
        shutil.copy(ROOT / "scripts" / f"{name}.py", tmp_path / "scripts")
    config = (
        (ROOT / "pyproject.toml").read_text(encoding="utf8").split("[tool.pytest.ini_options]")[1]
    )
    with (tmp_path / "pyproject.toml").open("a") as stream:
        stream.write("\n[tool.pytest.ini_options]" + config.split("[tool.ruff]")[0])
    tests = tmp_path / "tests"
    tests.mkdir()
    cases = ["import pytest"]
    for group in ("unit", "component", "contract", "integration"):
        cases.append(f"@pytest.mark.{group}\n@pytest.mark.documentation\ndef test_{group}(): pass")
    cases.append("@pytest.mark.release_only\ndef test_do_not_publish(): assert False")
    (tests / "test_sample.py").write_text("\n".join(cases))
    (tmp_path / ".gitignore").write_text(".cache/\n__pycache__/\n")
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("GH_", "GITHUB_", "GIT_", "PYTEST_"))
    }
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, env=env, text=True).strip()

    git("init", "-b", "main")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "test@example.invalid")
    git("add", ".")
    git("commit", "-m", "source")
    base = git("rev-parse", "HEAD")
    git("tag", "v1.2.3")
    git("update-ref", "refs/remotes/origin/main", base)
    git("switch", "-c", "dev")
    script = """
import json,sys
sys.path.insert(0,'scripts')
import ci_branch as branch
from ci_evidence import Record
tier,event,base,head,source=sys.argv[1:]
r=Record(tier,event,tier,base,source,schema=3)
r.data.update(sha=head,repository="example/test")
branch.ci.local_inputs=lambda *_: {}
branch.promotion=lambda *_: []
branch.current=lambda *_: []
branch.toolchain=lambda: {}
r.data.update(workflow_sha=head,workflow="example/test/.github/workflows/pr-checks.yml@refs/pull/1/merge")
with r.persist(".cache/report.json"):
    branch.execute(r,{})
"""
    (tmp_path / ".cache").mkdir()

    def check(tier, event, source, ok=True):
        head = git("rev-parse", "HEAD")
        proc = subprocess.run(
            [sys.executable, "-c", script, tier, event, base, head, source],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf8",
            timeout=60,
        )
        assert (proc.returncode == 0) == ok, proc.stderr
        result = json.loads((tmp_path / ".cache/report.json").read_text())
        assert result["schema"] == 3
        assert result["scope"] == ("documentation" if ok else "regular") and result["sha"] == head
        assert result["counts"]["release_only"]["executed"] == 0
        assert result["manual_exit"] == int(not ok)
        return result

    def change(content):
        (tmp_path / "MANUAL.md").write_text(content, encoding="utf8")
        git("commit", "-am", "backfill")
        return git("rev-parse", "HEAD")

    bad = check("dev", "pull_request", change(text.replace("no_proxy", "wrong")), False)
    source = change(text + "\n已发布 v1.2.3\n")
    assert bad["exit_code"] != 0
    dev = check("dev", "pull_request", source)
    git("switch", "main")
    git("merge", "--no-ff", "dev", "-m", "candidate")
    pr = check("main", "pull_request", source)
    assert [dev["tier"], pr["tier"]] == ["dev", "main"]
    assert not (tmp_path / "NEVER_EXECUTE").exists()
