"""Validate the Windows member manual without running any embedded command."""

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path, PureWindowsPath

import yaml
from ci_backfill import SECRET
from ci_docs import check_document
from markdown_it import MarkdownIt

SERVICE = "zhenzhen-seedancevideo-mcp"
CLI = "zhenzhen-seedance-video"
SECTIONS = ("环境", "安装", "可用性", "客户端", "排障", "文件", "资源", "功能", "注意", "FAQ")
PARSER = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.Encoding]::UTF8
$blocks = [Console]::In.ReadToEnd() | ConvertFrom-Json
foreach ($block in $blocks) {
    $errors = $null
    $tokens = $null
    $null = [Management.Automation.Language.Parser]::ParseInput(
        $block.text, [ref]$tokens, [ref]$errors)
    foreach ($item in $errors) {
        Write-Output ($block.line + $item.Extent.StartLineNumber)
    }
}
"""


def config_example(language, body):
    if language == "json":
        config = json.loads(body)["mcpServers"][SERVICE]
    elif language == "toml":
        config = tomllib.loads(body)["mcp_servers"][SERVICE]
    else:
        plugin = yaml.safe_load(body)[0]["insert"][0]
        config = plugin["config"]
        if (plugin["id"], plugin["name"], config["serverName"], config["transport"]) != (
            SERVICE,
            "@deepseek-ai/dsh-mcp-client",
            SERVICE,
            "stdio",
        ):
            raise ValueError
        upper = config["env"]["NO_PROXY"]
        if not upper or upper != config["env"]["no_proxy"]:
            raise ValueError
        bypass = {entry.strip() for entry in upper.split(",")}
        if not {"localhost", "127.0.0.1", "::1"} <= bypass or "[::1]" in bypass:
            raise ValueError
    args = config["args"]
    if not isinstance(args, list) or len(args) != 6 or config["command"] != "uv":
        raise ValueError
    directory = PureWindowsPath(args[1])
    if not directory.is_absolute() or ".." in directory.parts:
        raise ValueError
    if args != ["--directory", args[1], "run", "--no-sync", CLI, "stdio"]:
        raise ValueError
    return directory


def powershell_errors(blocks):
    if not blocks:
        return []
    result = subprocess.run(
        ["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", PARSER],
        input=json.dumps(blocks),
        text=True,
        encoding="utf8",
        capture_output=True,
        timeout=20,
        check=True,
    )
    return [int(n) for n in result.stdout.splitlines()]


def validate(root: Path):
    manual = root / "MANUAL.md"
    text = manual.read_text(encoding="utf8")
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf8"))["project"]
    tag = "v" + project["version"]
    errors = []

    def report(rule, line=1):
        errors.append(f"MANUAL.md:{line}: {rule}")

    try:
        check_document(root, "MANUAL.md")
    except (ValueError, OSError):
        report("repair Markdown fences or local links")
    for number, line in enumerate(text.splitlines(), 1):
        if SECRET.search(line) or re.search(
            r'(?i)\b(?:ZHENZHEN_SEEDANCE_API_KEY|API_KEY)\b["\x27]?\s*[:=]\s*["\x27]?[A-Za-z0-9_-]{4,}',
            line,
        ):
            report("remove embedded credentials or signed URLs", number)
    heads = list(re.finditer(r"^## (.+)$", text, re.M))
    for i, name in enumerate(SECTIONS, 1):
        matches = [
            (j, h) for j, h in enumerate(heads) if h[1].startswith(f"{i}. ") and name in h[1]
        ]
        if len(matches) != 1:
            report(f"restore section {i} ({name})")
            continue
        j, h = matches[0]
        end = heads[j + 1].start() if j + 1 < len(heads) else len(text)
        if not text[h.end() : end].strip():
            report(f"fill section {i}", text.count("\n", 0, h.start()) + 1)
    seen = set()
    directories = set()
    blocks = []
    for token in MarkdownIt("commonmark").parse(text):
        if token.type != "fence":
            continue
        language = token.info.strip().lower()
        if token.map is None:
            raise ValueError("Missing example location")
        line = token.map[0] + 1
        if language in {"powershell", "pwsh"}:
            blocks.append({"line": line, "text": token.content})
        elif language in {"toml", "json", "yaml", "yml"}:
            language = "yaml" if language == "yml" else language
            try:
                directories.add(config_example(language, token.content))
                seen.add(language)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, yaml.YAMLError):
                report(f"repair {language} stdio configuration", line)
        elif language not in {"text", "plaintext"}:
            report("use a supported example language", line)
    if seen != {"toml", "json", "yaml"} or len(directories) != 1:
        report("provide matching Codex, Claude and DSH installation paths")
    for number in powershell_errors(blocks):
        report("repair PowerShell syntax", number)
    commands = "\n".join(block["text"] for block in blocks)
    tags = re.findall(r"(?m)^\s*git clone .*?--branch\s+['\"]?([\w.-]+)", commands)
    if tags != [tag] or f"/releases/tag/{tag}" not in text and "待发布" not in text:
        report(f"align installation and release tag with {tag}")
    if CLI not in project["scripts"] or not all(
        x in commands
        for x in (
            "sync --frozen --no-dev",
            CLI + " --version",
            "zhenzhen_seedance_video.protocol_probe",
            "rev-parse HEAD",
            "ExpectedCommit",
        )
    ):
        report("restore locked installation, SHA, version and protocol checks")
    for tool in (
        "pyproject.toml",
        "uv.lock",
        "src/seedance_maintenance/cli.py",
        "src/seedance_maintenance/matrix.json",
    ):
        file = root / "maintenance" / tool
        if not file.is_file() or file.is_symlink() or not file.stat().st_size:
            report(f"missing required maintenance entry maintenance/{tool}")
    if f"seedance-maintenance-{tag[1:]}-win_amd64.zip" not in commands or not all(
        item in commands
        for item in (
            "Get-FileHash",
            "--offline",
            "--no-index",
            "--find-links",
            "--bundle-sha256",
            "--restore-uv",
        )
    ):
        report("pin and verify the standalone maintenance package and offline launcher")
    if re.search(r"(?im)^[^#\n]*(?:upgrade|rollback)\.ps1", commands):
        report("remove legacy script calls from current commands")

    def ordered_block(*needles):
        for i, block in enumerate(blocks):
            content = block["text"]
            pos = 0
            for needle in needles:
                index = content.find(needle, pos)
                if index < 0:
                    break
                pos = index + len(needle)
            else:
                return i
        return -1

    portable = ordered_block(
        "Invoke-WebRequest 'https://files.pythonhosted.org/",
        "Get-FileHash",
        "throw",
        "Expand-Archive",
        "uv.exe",
        "uvx.exe",
    )
    qualification = ordered_block(
        "https://raw.githubusercontent.com/",
        "$ExpectedCommit/",
        "bootstrap.py",
        "$BootstrapSize",
        "HashData",
        "$BootstrapHash",
        "throw",
        "Get-FileHash",
        "& $Python -I -B $Entry "
        + tag
        + " $ExpectedCommit $ProofSize $ProofHash $BundleSize $Digest",
    )
    if "CI 固定 uv 0.12.9" not in text or min(portable, qualification) < 0:
        report("restore CI pin, portable bootstrap and Release verification before use")
    if re.search(
        r"(?im)\bgh(?:\.exe)?\s+|\b(?:GH|GITHUB)_TOKEN\b|api\.github\.com|git pull", commands
    ):
        report("remove member authentication and manual API requests")
    if "Schema 5" in text:
        for key in ("--notice", "--trusted-sha256", "独立渠道", "GraphQL", "离线回滚", "v0.1.2"):
            if key not in text:
                report("missing offline verification guidance " + key)
    for version in ("v0.1.0", "v0.1.1"):
        if not re.search(
            r"(?m)^\| "
            + re.escape(version)
            + r" \| [^|]*"
            + re.escape(tag)
            + r"[^|]*\| "
            + re.escape(version)
            + r" \|",
            text,
        ):
            report("restore upgrade and rollback mapping for " + version)
    if not all(
        word in text
        for word in (
            "UPGRADE_OK",
            "ROLLBACK_OK",
            "备份 ID",
            "停机",
            "离线",
            "历史",
            "实际 Host",
            "公开下载",
            "待确认" if "待发布" in text else "SHA-256",
        )
    ):
        report("explain success, risks and verification scope")
    if not all(
        opt in commands
        for opt in ("--proof-sha256", "--proof-size", "--no-registry", "--no-bin", "--no-config")
    ):
        report("restore independent portable bootstrap and qualification pins")
    if "待发布" in text:
        placeholders = (
            "$ExpectedCommit = '待确认'",
            "$BootstrapHash = '待确认'",
            "$ProofHash = '待确认'",
            "$Digest = '待确认'",
            "$BootstrapSize = 0",
            "$ProofSize = 0",
            "$BundleSize = 0",
        )
        if not all(line in commands.splitlines() for line in placeholders):
            report("restore portable bootstrap and pending release pins")
    else:
        pins = dict(
            re.findall(
                r"(?m)^\$(ExpectedCommit|BootstrapHash|BootstrapSize|ProofHash|"
                r"ProofSize|Digest|BundleSize) = '?([0-9a-f]+)'?$",
                commands,
            )
        )
        for name, field in (
            ("bootstrap.py", "Bootstrap"),
            ("qualification.json", "Proof"),
            (f"seedance-maintenance-{tag[1:]}-win_amd64.zip", "Bundle"),
        ):
            size = pins.get(field + "Size", "")
            sha = pins.get("Digest" if field == "Bundle" else field + "Hash", "")
            if (
                not size.isdecimal()
                or not int(size)
                or len(sha) != 64
                or f"| {name} | {size} | {sha} |" not in text
            ):
                report("align release appendix and command pins")
        if (
            len(pins.get("ExpectedCommit", "")) != 40
            or len(set(re.findall(r"(?m)^\$ExpectedCommit = (.*)$", commands))) != 1
        ):
            report("align installation and maintenance SHA")
    used = set()
    for mode in ("doctor", "upgrade", "rollback"):
        found = [
            (i, line)
            for i, block in enumerate(blocks)
            for line in block["text"].splitlines()
            if re.match(r"^\s*& \$Uvx @Launch seedance-maintenance " + mode + r"\s+", line)
        ]
        if len(found) != 1 or found[0][0] in used or "@Common" not in found[0][1]:
            report(f"document one separate seedance-maintenance {mode} invocation")
            continue
        i, line = found[0]
        if i <= max(used, default=qualification):
            report("verify the release before doctor, upgrade and explicit rollback")
        used.add(i)
        if mode != "doctor" and "@Flags" not in line:
            report("supply state and bundle")
        if mode == "rollback":
            if "--manifest " not in line:
                report("provide recovery manifest")
        elif f"--tag {tag} " not in line or "--expected-commit " not in line:
            report(f"align {mode} target with {tag}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manual", type=Path)
    file = parser.parse_args().manual
    if file.name != "MANUAL.md" or file.is_symlink():
        parser.error("expected MANUAL.md")
    try:
        errors = validate(file.resolve().parent)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        errors = ["MANUAL.md:1: check project metadata, files and PowerShell parser availability"]
    for error in errors[:25]:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
