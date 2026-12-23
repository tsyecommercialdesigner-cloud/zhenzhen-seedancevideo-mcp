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
    project = tmp_path / "maintenance"
    (project / "src/seedance_maintenance").mkdir(parents=True)
    for name in (
        "pyproject.toml",
        "uv.lock",
        "src/seedance_maintenance/cli.py",
        "src/seedance_maintenance/matrix.json",
    ):
        (project / name).write_text("# test fixture only")
    probe = tmp_path / "src/zhenzhen_seedance_video/protocol_probe.py"
    probe.parent.mkdir(parents=True)
    probe.write_text("# fixture")
    for folder in (tmp_path, project):
        meta = folder / "pyproject.toml"
        if folder == project:
            meta.write_text('[project]\nversion="1.2.3"\n')
        meta.write_text(meta.read_text().replace("[project]", '[project]\nname="fixture"'))
        (folder / "uv.lock").write_text('[[package]]\nname="fixture"\nversion="1.2.3"')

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
    (project / "src/seedance_maintenance/matrix.json").write_text(
        json.dumps(dict(target="1.2.3", sources=[dict(tag=f"v0.1.{i}") for i in range(3)]))
    )
    sample = "".join(f"## {i}. {s}\n\nbody\n\n" for i, s in enumerate(manual.SECTIONS, 1))
    prep = next(
        block.split("```", 1)[0]
        for block in (ROOT / "MANUAL.md").read_text("utf8").split("```powershell")[1:]
        if "$TrustedHash" in block.split("```", 1)[0]
    )
    (tmp_path / manual.BOOT).write_bytes((ROOT / manual.BOOT).read_bytes())
    size = len((ROOT / manual.BOOT).read_bytes().replace(b"\r\n", b"\n"))
    prep = prep.replace(
        "$BootstrapSize = 17942",
        f"$BootstrapSize = {size}",
    )
    sample += "```powershell" + prep.replace("0.1.4", "1.2.3") + "```\n"

    def command(prefix):
        return next(
            line
            for line in (ROOT / "MANUAL.md").read_text("utf8").splitlines()
            if line.startswith(prefix)
        ).replace("0.1.4", "1.2.3")

    sample += rf"""待发布 CI 固定 uv 0.12.9 Schema 5 GraphQL 离线回滚 v0.1.2
通过独立渠道确认预填的核验块摘要。
```powershell
{command("git clone ")}
git rev-parse HEAD
if ($ActualCommit -ne $ExpectedCommit) {{ throw }}
uv sync --frozen --no-dev
uv run --no-sync zhenzhen-seedance-video --version
python -m zhenzhen_seedance_video.protocol_probe
New-Item -Path 'NEVER_EXECUTE' -ItemType File
```
```powershell
Invoke-WebRequest 'https://files.pythonhosted.org/example'
if ((Get-FileHash 'uv.zip').Hash -ne $Hash) {{throw 'invalid'}}
Expand-Archive uv.zip
$Tools = 'uv.exe','uvx.exe'
& $Uv --no-config python install --no-bin --no-registry
```
```powershell
$Entry = Join-Path $Base 'bootstrap.py'
$Bundle = 'fixture'
{command("$Url = ")}
if ($BootstrapSize -ne 1 -or (HashData) -ne $BootstrapHash) {{throw}}
Get-FileHash $Entry
{command("& $Python -I -B $Entry ")}
$Handler = @{{AllowAutoRedirect=$false}}
```
| v0.1.0 | 直接升级至 v1.2.3 | v0.1.0 |
| v0.1.1 | 直接升级至 v1.2.3 | v0.1.1 |
| v0.1.2 | 直接升级至 v1.2.3 | v0.1.2 |
UPGRADE_OK ROLLBACK_OK 备份 ID 停机 离线 历史 实际 Host 公开下载 待确认
```powershell
Get-FileHash seedance-maintenance-1.2.3-win_amd64.zip
{command("$Launch = ")}
{command("$Common = ")}
{command("$Flags = ")}
$ProofArgs = @('--proof-size',1,'--proof-sha256',$ProofHash)
{command("& $Uvx @Launch seedance-maintenance doctor")}
```
```powershell
{command("& $Uvx @Launch seedance-maintenance upgrade")}
```
```powershell
{command("& $Uvx @Launch seedance-maintenance rollback")}
```
"""
    sample += "## 验收记录\n" + "待确认\n"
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
    (tmp_path / "maintenance/uv.lock").unlink()
    errors = "\n".join(manual.validate(tmp_path))
    for field in (
        "section 2",
        "PowerShell",
        "tag",
        "json",
        "toml",
        "yaml",
        "credentials",
        "maintenance/uv.lock",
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
    (tmp_path / "maintenance/src/seedance_maintenance/cli.py").unlink()
    failure = run()
    assert failure.returncode == 1 and b"cli.py" in failure.stderr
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
            stdout = b"MANUAL.md\0" if "--name-only" in cmd else b"unchanged"
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout)
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    assert ci_check.branch_check("dev", "0" * 40, "1" * 40) != 0
    assert calls == [("dev", ready)]


@pytest.mark.component
@pytest.mark.parametrize(
    "before,after",
    [
        ("--tag v1.2.3", "--tag v1.2.2"),
        ("$Tools =", "gh auth login\n$Tools ="),
        ("$Tools =", "gh api repos/example\n$Tools ="),
        ("| v0.1.0 |", "| unknown |"),
        ("| v0.1.1 |", "| unknown |"),
        ("--proof-size", "--size"),
        ("Get-FileHash", "Write-Output"),
        ("seedance-maintenance upgrade", "scripts/upgrade.ps1"),
        ("@Common @Flags --manifest", "@Common --manifest"),
        (
            "--hosts-stopped\n```\n```powershell\n& $Uvx @Launch seedance-maintenance rollback",
            "--hosts-stopped\n& $Uvx @Launch seedance-maintenance rollback",
        ),
    ],
)
def test_reject_unverified_or_chained_maintenance(tmp_path, before, after):
    text = example(tmp_path)
    assert before in text
    (tmp_path / "MANUAL.md").write_text(text.replace(before, after), encoding="utf8")
    assert manual.validate(tmp_path)


@pytest.mark.component
@pytest.mark.parametrize("heading", ["可选隔离方案", "首次获取和资格核验"])
def test_missing_bootstrap_section_is_rejected(monkeypatch, heading):
    read = Path.read_text
    path = ROOT / "MANUAL.md"
    original = read(path, encoding="utf8")
    start = original.index("**" + heading + "**")
    end = original.index("\n**", start)
    changed = original[:start] + original[end:]
    monkeypatch.setattr(
        Path, "read_text", lambda self, *a, **kw: changed if self == path else read(self, *a, **kw)
    )
    assert any("portable bootstrap" in error for error in manual.validate(ROOT))
