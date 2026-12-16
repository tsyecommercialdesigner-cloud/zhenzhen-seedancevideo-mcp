"""Manual contract checks use disposable text only, never the user's installed hosts."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_manual as manual  # noqa: E402

pytestmark = pytest.mark.documentation


def example(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion="1.2.3"\n[project.scripts]\nzhenzhen-seedance-video="app:main"\n'
    )
    tools = tmp_path / "scripts"
    tools.mkdir()
    for name in ("upgrade.ps1", "rollback.ps1", "smoke.py", "verify_upgrade.py"):
        (tools / name).write_text("# test fixture only")
    args = ["--directory", r"D:\MCP\demo", "run", "--no-sync", manual.CLI, "stdio"]
    env = {"NO_PROXY": "localhost,127.0.0.1,::1", "no_proxy": "localhost,127.0.0.1,::1"}
    cfg = {"command": "uv", "args": args}
    dsh = [
        {
            "insert": [
                {
                    "id": manual.SERVICE,
                    "name": "@deepseek-ai/dsh-mcp-client",
                    "config": dict(cfg, env=env, transport="stdio", serverName=manual.SERVICE),
                }
            ]
        }
    ]
    sample = "".join(f"## {i}. {s}\n\nbody\n\n" for i, s in enumerate(manual.SECTIONS, 1))
    sample += """待发布
```powershell
$ExpectedCommit = Read-Host 'SHA'
git clone --branch v1.2.3 --single-branch https://example.invalid/project
git rev-parse HEAD
uv sync --frozen --no-dev
uv run --no-sync zhenzhen-seedance-video --version
python -m zhenzhen_seedance_video.protocol_probe
New-Item -Path 'NEVER_EXECUTE' -ItemType File
```
```powershell
pwsh -NoProfile -File scripts/upgrade.ps1 -ProjectDir d -Tag v1.2.3 -ExpectedCommit $ExpectedCommit
```
```powershell
pwsh -NoProfile -File 'scripts/rollback.ps1' -ProjectDir d -Manifest backup
```
"""
    for kind, body in [
        ("toml", f'[mcp_servers.{manual.SERVICE}]\ncommand="uv"\nargs={json.dumps(args)}'),
        ("json", json.dumps({"mcpServers": {manual.SERVICE: cfg}})),
        ("yaml", json.dumps(dsh)),
    ]:
        sample += f"```{kind}\n{body}\n```\n"
    (tmp_path / "MANUAL.md").write_text(sample, encoding="utf8")
    return sample


@pytest.mark.unit
@pytest.mark.parametrize("language", ["toml", "json", "yaml"])
def test_reject_bad_host(language):
    with pytest.raises((ValueError, manual.yaml.YAMLError)):
        manual.config_example(language, "[invalid")


@pytest.mark.component
def test_parse_without_execution(tmp_path):
    sample = example(tmp_path)
    assert not manual.validate(tmp_path)
    assert not Path("NEVER_EXECUTE").exists()
    bad = sample.replace("git clone", "if (").replace("## 2.", "## 12.")
    bad = bad.replace("no_proxy", "wrong").replace("--no-sync", "--invalid")
    (tmp_path / "MANUAL.md").write_text(bad + "\nAPI_KEY=PRIVATE_TEST_VALUE", encoding="utf8")
    (tmp_path / "scripts/rollback.ps1").unlink()
    errors = "\n".join(manual.validate(tmp_path))
    for field in (
        "section 2",
        "PowerShell",
        "tag",
        "json",
        "toml",
        "yaml",
        "credentials",
        "rollback.ps1",
    ):
        assert field in errors
    assert "PRIVATE_TEST_VALUE" not in errors
    assert not Path("NEVER_EXECUTE").exists()


@pytest.mark.contract
def test_host_contract(tmp_path):
    sample = example(tmp_path)
    assert manual.CLI in (ROOT / "pyproject.toml").read_text(encoding="utf8")
    for before, after in (("stdio", "http"), ("::1", "[::1]"), ("v1.2.3", "v1.2.4")):
        (tmp_path / "MANUAL.md").write_text(sample.replace(before, after), encoding="utf8")
        assert manual.validate(tmp_path)


@pytest.mark.integration
def test_validator_cli(tmp_path):
    example(tmp_path)

    def run():
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/check_manual.py"), "MANUAL.md"],
            capture_output=True,
            timeout=30,
        )

    assert run().returncode == 0
    (tmp_path / "scripts/upgrade.ps1").unlink()
    failure = run()
    assert failure.returncode == 1 and b"upgrade.ps1" in failure.stderr
    assert not Path("NEVER_EXECUTE").exists()


@pytest.mark.component
@pytest.mark.parametrize("ready", [True, False])
def test_gate_keeps_required_validator(tmp_path, monkeypatch, ready):
    import ci_check

    example(tmp_path)
    if ready:
        (tmp_path / "scripts/check_manual.py").write_text("raise SystemExit(1)")
    monkeypatch.setattr(ci_check, "ROOT", tmp_path)
    monkeypatch.setattr(
        ci_check, "scope", lambda *a, **kw: (["MANUAL.md"] if ready else [], "fixture")
    )
    monkeypatch.setattr(ci_check, "release_identity", lambda *a, **kw: True)
    calls = []
    monkeypatch.setattr(
        ci_check, "run_suite", lambda tier, docs, **kw: calls.append((tier, docs)) or 0
    )
    real_run = subprocess.run

    def run(cmd, **kwargs):
        if cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0)
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    assert ci_check.branch_check("dev", "0" * 40, "1" * 40) != 0
    assert calls == [("dev", ready)]
