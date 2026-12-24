"""Validate the Windows member manual without running any embedded command."""

import argparse
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote, urlsplit

import yaml
from ci_backfill import SECRET
from ci_docs import check_document
from markdown_it import MarkdownIt

SERVICE = "zhenzhen-seedancevideo-mcp"
CLI = "zhenzhen-seedance-video"
SECTIONS = ("下载", "安装", "配置", "升级", "维护", "使用")
REPO = "tsyecommercialdesigner-cloud/" + SERVICE
DOCS = f"https://github.com/{REPO}/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/"
BOOT = "maintenance/src/seedance_maintenance/bootstrap.py"
LOCAL = Path(".local/manuals")
RECORD = "<!-- local-" + "deployment-record -->"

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
    if config["command"] != "uv":
        exe = PureWindowsPath(config["command"])
        require(
            exe.is_absolute()
            and ".." not in exe.parts
            and exe.parts[-2:] == ("app", "python.exe")
            and args == ["-I", "-B", "-m", "zhenzhen_seedance_video", "stdio"],
            "private stdio",
        )
        return "package", exe.parent.parent
    if not isinstance(args, list) or len(args) != 6:
        raise ValueError
    directory = PureWindowsPath(args[1])
    if not directory.is_absolute() or ".." in directory.parts:
        raise ValueError
    if args != ["--directory", args[1], "run", "--no-sync", CLI, "stdio"]:
        raise ValueError
    return "git", directory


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


def anchors(text):
    return {
        re.sub(r"[^\w\u4e00-\u9fff -]", "", x.lower()).replace(" ", "-")
        for x in re.findall(r"^#+ (.+)$", text, re.M)
    }


class ManualError(ValueError):
    """Safe, fixed rule messages."""


def require(ok, reason):
    if not ok:
        raise ManualError(reason)


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", root, *args], stderr=subprocess.DEVNULL, timeout=20
    )


def clean_path(root, path, *, directory=False):
    require(path.is_relative_to(root) and ".." not in path.parts, "outside project")
    for node in [
        root,
        *(root / part for part in reversed(path.relative_to(root).parents) if part != Path(".")),
        path,
    ]:
        info = node.lstat()
        require(
            not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "redirected path",
        )
        if node == path and not directory:
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "aliased or nonregular file")
        else:
            require(stat.S_ISDIR(info.st_mode), "invalid directory")
    require(path.resolve(strict=True) == path, "unexpected destination")


def linked(text, load, commit=None):
    def replace(m):
        ref = m[1]
        url = urlsplit(ref)
        if url.scheme:
            require(url.scheme == "https", "unsupported reference")
            return m[0]
        name = unquote(url.path)
        require(
            not url.netloc
            and not url.query
            and (
                not name
                or re.fullmatch(r"[\w./-]+", name)
                and Path(name).as_posix() == name
                and ".." not in name
                and not name.startswith("/")
            ),
            "unsafe local reference",
        )
        source = load(name).decode() if name else text
        require(not url.fragment or unquote(url.fragment) in anchors(source), "missing anchor")
        return f"](https://github.com/{REPO}/blob/{commit}/{ref})" if commit and name else m[0]

    return re.sub(r"\]\(([^)]+)\)", replace, text)


def public_file(name, raw):
    path = "/" + name.lower().replace("\\", "/")
    require(
        "/.local/manuals/" not in path
        and not path.endswith("/owner.json")
        and RECORD.encode() not in raw,
        "local deployment data in public files",
    )


def asset_names(version):
    return {
        f"seedance-maintenance-{version}-win_amd64.zip",
        f"zhenzhen_seedancevideo_mcp-{version}-py3-none-any.whl",
        f"zhenzhen_seedancevideo_mcp-{version}.tar.gz",
        "qualification.json",
        "SHA256SUMS.txt",
    }


def check_delivery(folder, version):
    """Check the five proof inputs and the additional EXE for enabled versions."""
    from installer_release import enabled
    from installer_release import name as setup_name

    names = asset_names(version)
    if enabled(version):
        names.add(setup_name(version))
    require({f.name for f in folder.iterdir()} == names, "missing or unexpected assets")

    def inspect_zip(raw, nested=False):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            require(archive.namelist(), "empty archive")
            for item in archive.infolist():
                data = archive.read(item)
                public_file(item.filename, data)
                if not nested and item.filename.endswith(".whl"):
                    inspect_zip(data, True)

    for name in names:
        file = folder / name
        clean_path(folder, file)
        raw = file.read_bytes()
        require(raw, "empty asset")
        public_file(name, raw)
        if name.endswith((".zip", ".whl")):
            inspect_zip(raw)
        elif name.endswith(".tar.gz"):
            with tarfile.open(file, "r:gz") as archive:
                require(archive.getmembers(), "empty source archive")
                for member in archive:
                    require(member.isfile() or member.isdir(), "unexpected archive link")
                    stream = archive.extractfile(member) if member.isfile() else None
                    public_file(member.name, stream.read() if stream else b"")


def check_index(root):
    paths = git(root, "ls-files", "-z").lower().split(b"\0")
    require(not any(p.startswith(b".local/manuals/") for p in paths), "private manual tracked")
    hit = subprocess.run(
        ["git", "-C", root, "grep", "--cached", "-q", "-F", "-e", RECORD, "--"],
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    require(hit.returncode == 1, "private marker in index or unreadable index")


def release_record(load, tag, commit, notice, trusted):
    """Rebuild only public fields from the pinned local notice. Never execute tagged code."""
    import ci_acceptance as ca

    raw = notice.read_bytes()
    verifier = ca.verifier
    require(verifier.digest(raw) == trusted, "independent notice digest mismatch")
    n = verifier.strict(raw)
    require(
        isinstance(n, dict)
        and all(verifier.positive(n[k]) for k in ("release_id", "run_id", "attempt"))
        and verifier.hexid(n["workflow_sha"])
        and n["workflow_sha"] != "0" * 40,
        "invalid release identity",
    )
    assets = n["assets"]
    require(
        isinstance(assets, dict)
        and set(assets) == asset_names(tag[1:])
        and all(
            isinstance(pin, dict) and verifier.pin_ok(pin) and pin["sha256"] != "0" * 64
            for pin in assets.values()
        ),
        "invalid release assets",
    )
    boot = load(BOOT)
    proof = dict(
        repository=REPO,
        tag=tag,
        sha=commit,
        workflow_sha=n["workflow_sha"],
        run_id=n["run_id"],
        attempt=n["attempt"],
        files={k: v for k, v in assets.items() if k != verifier.PROOF},
    )
    expected = ca.notice(proof, assets[verifier.PROOF], n["release_id"], verifier.digest(boot))
    scope = expected["scope"]
    require(
        n == expected and source_tags(load, tag) == scope["sources"], "release or scope mismatch"
    )
    rows = [
        "### 正式发行核验",
        f"- Release {n['release_id']} https://github.com/{REPO}/releases/tag/{tag}",
        f"- 安装及升级来源 {commit}",
        f"- 发布运行 {n['run_id']} 第 {n['attempt']} 次，"
        f"工作流 {n['workflow_sha']}，草稿及公开审批通过",
        f"- 核验块 SHA-256 {trusted}",
        f"- 引导文件 {len(boot)} 字节 SHA-256 {n['bootstrap_sha256']}",
        *(
            f"- {name} {pin['size']} 字节 SHA-256 {pin['sha256']}"
            for name, pin in sorted(assets.items())
        ),
        "- 发行声明范围 " + json.dumps(scope, sort_keys=True),
        "- 本记录仅核对发行声明，实际下载、Host、供应商及正式 A、B 另验，未据此判通过。",
    ]
    return "\n".join(rows) + "\n"


def check_copy(
    root,
    file,
    tag,
    commit,
    prepare=False,
    authorized=False,
    *,
    notice=None,
    trusted=None,
    backfill=False,
):
    require(
        (notice is None) == (trusted is None)
        and not (prepare and notice is not None)
        and (not backfill or notice is not None),
        "prepare separately; backfill requires notice and independent digest",
    )
    require(
        authorized
        and re.fullmatch(r"v\d+\.\d+\.\d+", tag, re.ASCII)
        and re.fullmatch("[a-f0-9]{40}", commit),
        "authorization and verified tag/SHA required",
    )
    dest = root / LOCAL / tag
    require(file == dest / "MANUAL.md" and file.name == "MANUAL.md", "wrong destination")
    clean_path(root, root, directory=True)
    require(
        Path(git(root, "rev-parse", "--show-toplevel").decode().strip()) == root,
        "wrong project root",
    )
    check_index(root)

    def identity():
        require(
            git(root, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}").decode().strip()
            == commit,
            "tag drift",
        )

    identity()

    def load(name):
        require(
            git(root, "ls-tree", commit, "--", name).startswith((b"100644 blob ", b"100755 blob ")),
            "missing or redirected Git file",
        )
        return git(root, "cat-file", "blob", f"{commit}:{name}")

    raw = load("MANUAL.md")
    owner = dest / "owner.json"
    metadata = json.dumps(
        dict(marker=RECORD, tag=tag, commit=commit, source_sha256=hashlib.sha256(raw).hexdigest()),
        sort_keys=True,
    ).encode()
    body = linked(raw.decode(), load, commit).rstrip() + "\n\n" + RECORD + "\n"
    for folder in (root / ".local", root / LOCAL, dest):
        if prepare and not os.path.lexists(folder):
            clean_path(root, folder.parent, directory=True)
            identity()
            folder.mkdir()
            if folder == dest:
                for path, data in ((owner, metadata), (file, body.encode())):
                    clean_path(root, dest, directory=True)
                    if path == file:
                        clean_path(root, owner)
                        require(owner.read_bytes() == metadata, "owner changed")
                    with path.open("xb") as stream:
                        stream.write(data)
        clean_path(root, folder, directory=True)

    def snapshot():
        identity()
        for path in (owner, file):
            clean_path(root, path)
        require(owner.read_bytes() == metadata, "owner changed")
        return file.read_bytes()

    before = snapshot()
    text = before.decode()
    require(text.startswith(body), "changed instructions or reference")
    record = release_record(load, tag, commit, notice, trusted) if notice is not None else ""
    tail = text[len(body) :]
    append = False
    if record:
        if tail.startswith(record) or "\n" + record in tail:
            tail = tail.replace(record, "", 1)
        else:
            require(backfill and text.endswith("\n"), "missing or changed release record")
            append = True
    for line in tail.splitlines():
        require(
            re.fullmatch(
                r"- (安装|升级|协议|回滚|交付隔离|发布核对) (通过|失败|未验证) \d{4}-\d\d-\d\d",
                line,
            ),
            "use sanitized result rows only",
        )
    errors = validate(root, file, load, tag)
    require(before == snapshot(), "concurrent change")
    if append and not errors:
        with file.open("a+b") as stream:
            require(
                os.path.samestat(os.fstat(stream.fileno()), file.lstat()) and snapshot() == before,
                "concurrent change",
            )
            stream.write(record.encode())
        after = before + record.encode()
        require(snapshot() == after, "concurrent change")
        errors = validate(root, file, load, tag)
        require(snapshot() == after, "concurrent change")
    return errors


def source_tags(data, tag):
    matrix = json.loads(data("maintenance/src/seedance_maintenance/matrix.json"))
    sources = [row["tag"] for row in matrix["sources"]]
    require(
        matrix["target"] == tag[1:]
        and sources
        and len(set(sources)) == len(sources)
        and tag not in sources
        and all(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", item) for item in sources),
        "invalid matrix",
    )
    return sources


def check_standalone(text, report, load):
    # Validate pinned external references against the repository without network access.
    for ref in re.findall(r"\]\(([^)]+)\)", text):
        if ref.startswith("#"):
            continue
        if not ref.startswith("https://"):
            report("use absolute HTTPS links in the standalone manual")
        elif "/docs/" in ref:
            if not ref.startswith(DOCS):
                report("pin documentation links to the reviewed revision")
            else:
                linked("[doc](docs/" + ref.removeprefix(DOCS) + ")", load)
    download = text.partition("### 校验包外指令")[2].partition("### B ")[0]
    commit = re.search(r"(?m)^\$PackageCommit = '([0-9a-f]{40})'$", download)
    ref = "v0.1.5" if "v0.1.5 待发布" in text else commit[1] if commit else ""
    if (
        not ref
        or f"https://raw.githubusercontent.com/{REPO}/{ref}/scripts/application_bootstrap.ps1)"
        not in download
        or "/releases/tag/" in download
        or "不在 GitHub Release" not in download
        or "维护者索取" not in download
    ):
        report("explain notice delivery and pin the external script")
    flow = text.partition("### Git 原目录升级")[2].partition("#### 备用环境")[0]
    cursor = 0
    for marker in (
        "$McpHome =",
        "$KitDir =",
        "git -C $ProjectDir describe",
        "#### 共用参数准备",
        "不在 GitHub Release",
        "维护者索取",
        "Test-Path -LiteralPath $Notice -PathType Leaf",
        "hashlib.sha256(raw)",
        "$Base = Join-Path",
        "& $Python -I -B $Entry",
        "$PrepareGit = {",
        ". $PrepareGit",
        "seedance-maintenance doctor ",
        "Get-CimInstance Win32_Process -ErrorAction Stop",
        "zhenzhen_seedance_video",
        "if ($SeedanceProcesses.Count)",
        "throw '仍有前端",
        "if ($null -eq $SeedanceProcesses -or $SeedanceProcesses.Count)",
        ". $PrepareGit",
        "seedance-maintenance upgrade ",
        "zhenzhen_seedance_video.protocol_probe",
    ):
        index = flow.find(marker, cursor)
        if index < 0:
            report("restore continuous Git upgrade and shutdown checks at " + marker)
            break
        cursor = index + len(marker)


def check_package_examples(text, blocks, report, tag, standalone):
    cli = "& $ToolExe -I -B -m seedance_maintenance.cli "
    resume = " --project-dir $RootDir --manifest $Manifest --hosts-stopped"
    expected = [
        cli + "install @TargetArgs",
        cli + "package-doctor @TargetArgs",
        cli + "package-upgrade @TargetArgs --hosts-stopped",
        cli + "package-resume" + resume,
        cli + "package-rollback" + resume,
    ]
    lines = [line.strip() for block in blocks for line in block["text"].splitlines()]
    actual = [
        line
        for line in lines
        if "seedance_maintenance.cli" in line or line.startswith("& $ToolExe")
    ]
    if actual != expected or any(
        sum(line in block["text"].splitlines() for line in expected) > 1 for block in blocks
    ):
        report("restore separate package maintenance commands and arguments")
    command = (
        "& $TrustedEntry -Materials $Materials -TrustedSha256 $NoticeHash "
        "-Tag $PackageTag -Commit $PackageCommit -Kit $Kit"
    )
    modes = [command + suffix for suffix in (" -Prepare", " -VerifyOnly", " -Tool $ToolDir")]
    # Both routes use the same verified bytes. An offline restart skips only -Prepare.
    prepare = "$result = " + modes[0]
    if (
        [line for line in lines if "& $TrustedEntry" in line] != [prepare, *modes[1:]]
        or prepare not in text.partition("## 2. 安装")[0]
        or modes[2] not in text.partition("## 2. 安装")[2].partition("## 3. 配置")[0]
        or any(
            "Read-Host" in line
            for line in lines
            if line.startswith(("$Kit ", "$RootDir ", "$BaseDir ", "$EntryPath ", "$Notice "))
        )
        or re.search(
            r"bootstrap[.]txt|ExtractToDirectory\(\$Kit|向发布者索取.*ZIP|自用包可(以)?(转发|分发|上传)",
            text,
        )
    ):
        report("verify external entry independently before online assembly and offline reuse")
    required = [
        r"$McpHome = 'D:\MCP'",
        "$ProjectName = 'zhenzhen-seedancevideo-mcp'",
        f"$PackageTag = '{tag}'",
        "$RootDir = Join-Path $McpHome $ProjectName",
        "$ProjectDir = $RootDir",
        r'$KitDir = Join-Path $McpHome ".maintenance\$ProjectName\$PackageTag"',
        "$KitHash = $TrustedEntry = $null",
        f"$Kit = Join-Path $KitDir 'Seedance-{tag}-win_amd64.zip'",
        "$EntryPath = Join-Path $KitDir 'application_bootstrap.ps1'",
        "$BaseDir = Join-Path $KitDir 'recovery'",
        "$ToolDir = Join-Path $BaseDir 'tool'",
        "$ToolExe = Join-Path $ToolDir 'python.exe'",
        "$bytes = [IO.File]::ReadAllBytes($EntryPath)",
        "try { $actual = [BitConverter]::ToString($sha.ComputeHash($bytes))"
        ".Replace('-', '').ToLowerInvariant() }",
        "if ($EntryHash -cne $actual) { throw 'ENTRY_DIGEST' }",
        "$TrustedEntry = [scriptblock]::Create("
        "[Text.UTF8Encoding]::new($false,$true).GetString($bytes))",
        "$Materials = $KitDir",
        prepare,
        "$KitHash = $result.SHA256",
        "$result.Verify",
        "if ($KitHash -notmatch '^[0-9a-f]{64}$' -or "
        "(Get-FileHash -LiteralPath $Kit -Algorithm SHA256).Hash -ne $KitHash) "
        "{ throw '自用包摘要不符' }",
        *modes[1:],
        r"$AppExe = Join-Path $RootDir 'app\python.exe'",
        "$TargetArgs = @('--project-dir',$RootDir,"
        "'--materials',$Materials,'--tag',$PackageTag,'--expected-commit',$PackageCommit,"
        "'--trusted-sha256',$NoticeHash)",
        expected[0],
        "& $AppExe -I -B -m zhenzhen_seedance_video --version",
        "& $AppExe -I -B -m zhenzhen_seedance_video.protocol_probe",
        r"[IO.File]::Copy((Join-Path $RootDir 'app\.env.example'), $Config, $false)",
        expected[1],
        expected[2],
        "$Base = Join-Path $KitDir 'git'",
        r'$Manifest = Join-Path $env:LOCALAPPDATA "ZhenzhenMaintenance\$BackupId\manifest.json"',
        expected[3],
        expected[4],
    ]
    if standalone:
        # The independent Git entry must repeat exactly the shared directory settings.
        start = next(
            (i for i, b in enumerate(blocks) if "git -C $ProjectDir describe" in b["text"]), None
        )
        shared = blocks[0]["text"].partition("$KitHash =")[0] if blocks else ""
        if not start or not shared or not blocks[start]["text"].startswith(shared):
            report("restore shared Git directory template")
        else:
            lines = [
                line.strip()
                for i, b in enumerate(blocks)
                for line in (
                    b["text"].removeprefix(shared) if i == start else b["text"]
                ).splitlines()
            ]
    if lines.count("$Notice = Join-Path $KitDir 'notice.json'") != 1:
        report("resolve the notice inside the maintenance directory")
    if (
        any(lines.count(item) != 1 for item in required)
        or sorted(required, key=lines.index) != required
    ):
        report("restore package verification, installation and recovery sequence")
    # A later assignment can silently undo the shared path template.
    for name in (
        "McpHome",
        "ProjectName",
        "PackageTag",
        "RootDir",
        "ProjectDir",
        "KitDir",
        "Base",
        "Notice",
    ):
        if sum(bool(re.match(rf"^\${name}\s*=", line, re.I)) for line in lines) != 1:
            report(f"define {name} once in the shared path flow")
    if rf"D:\MCP\.maintenance\zhenzhen-seedancevideo-mcp\{tag}" not in text:
        report("document the versioned maintenance directory")
    # Do not carry a verified migration forward to another target release.
    migration = (
        "| Git v0.1.3 | 迁入 v0.1.4 完整应用包已验证 | 离线回滚至 Git v0.1.3 原提交已验证 |"
        if tag == "v0.1.4"
        else "| Git v0.1.3 | 迁入及原版离线回滚待验证 | Git v0.1.3 原提交 |"
    )
    rows = [
        f"| Git v0.1.0、v0.1.1、v0.1.2 | 原目录升至 Git {tag}，见下方 Git 表 | 原 Git 标签 |",
        migration,
        "| 已安装完整包 | 正式包间升级待验证，仅做过合成演练 | 原包版本与原提交（待验证） |",
        "| 其他或不明来源 | 不支持，停止 | 保留原实例 |",
    ]
    matrix = text.partition("### 完整包路径选择\n")[2].partition("\n### ")[0]
    if [line for line in matrix.splitlines() if line.startswith("|")][2:] != rows:
        report("restore package source and original rollback mapping")
    if any(
        x not in text
        for x in (
            "TOOL_VERIFIED",
            "INSTALL_OK",
            "公开维护 ZIP 不能单独离线安装",
            "仅限本人使用，不得转发或上传",
            "从 Python 官网取得",
            "换版重新准备",
            "无需重组或联网",
        )
    ):
        report("restore personal package preparation and offline verification safeguards")

    # Keep the acceptance evidence scoped to the reviewed release, not older appendix entries.
    instructions, _, appendix = text.partition("\n## 验收记录\n")
    release = appendix.partition(f"### {tag} 正式版\n")[2].partition("\n### ")[0]
    candidate = tag == "v0.1.5" and "v0.1.5 待发布" in instructions
    if tag == "v0.1.5":
        section = f"### {tag} " + ("候选" if candidate else "正式版")
        release = appendix.partition(section + "\n")[2].partition("\n### ")[0]
        if (
            "v0.1.4 用户暂不升级" not in instructions
            or "正式包间升级及其原版回滚仍待验证" not in release
            or "本版未验证实际 Host，未调用真实供应商" not in release
        ):
            report("restore release scope and unsupported upgrade warning")
    if candidate:
        if (
            "均待本版验收" not in release
            or "正式发布、完整提交、核验块和附件摘要待确认" not in release
        ):
            report("preserve pending candidate scope")
        for variable, label in {
            "PackageCommit": "目标完整提交 SHA",
            "NoticeHash": "核验块 SHA-256",
            "TrustedHash": "核验块 SHA-256",
            "EntryHash": "包外指令 SHA-256",
        }.items():
            expected_pin = f"${variable} = (Read-Host '独立确认{label}').Trim().ToLowerInvariant()"
            if [x for x in lines if x.startswith(f"${variable} ")] != [expected_pin]:
                report("restore independent candidate pin " + variable)
    elif tag in ("v0.1.4", "v0.1.5"):
        for variable, field, length in (
            ("PackageCommit", "指向完整提交 ", 40),
            ("NoticeHash", "| notice.json | ", 64),
            ("TrustedHash", "| notice.json | ", 64),
            ("EntryHash", "| 包外组装指令 | ", 64),
        ):
            value = re.findall(rf"^\${variable} = '([0-9a-f]{{{length}}})'$", text, re.M)
            record = next((line for line in release.splitlines() if field in line), "")
            if len(value) != 1 or value[0] not in record:
                report(f"match {variable} to the release record")
    if tag == "v0.1.4" and (
        "Git v0.1.3 迁入 v0.1.4 完整应用包及原版离线回滚均已通过" not in release
        or "正式包间升级及其原版回滚仍待验证" not in release
        or "本版未验证实际 Host，未调用真实供应商" not in release
        or re.search(
            r"完整包仅供隔离演练|未对公开包重跑迁移与回滚|迁入完整包仅候选演练",
            instructions + release,
        )
    ):
        report("restore the v0.1.4 migration, offline rollback and verification limits")
    if re.search(
        r"(?:完整包|包间升级).{0,15}(?:已正式支持|正式通过|正式版已验证|正式可用|已通过|已验证)",
        instructions + "\n" + release,
    ):
        report("do not claim blanket package or package-to-package acceptance")


def check_installer(text, version, approved=None):
    """The release candidate may still lack a published setup digest."""
    from installer_release import REPO, name

    headings = re.findall(r"^## [1-6]\. (.+)$", text, re.M)
    require(headings == ["下载", "安装", "配置", "升级", "维护", "使用"], "six setup topics")
    intro = text.split("## 3. 配置", 1)[0]
    require(
        intro.count("/releases/download/") == 1
        and "只下载这一个文件" in intro
        and not re.search(r"(?i)\.ps1\b|notice\.json|\{version\}|\{sha256\}", intro),
        "single installer download",
    )
    exe = name(version)
    url = f"https://github.com/{REPO}/releases/download/v{version}/{exe}"
    require(
        f"[{exe}]({url})" in text and f"certutil -hashfile {exe} SHA256" in text,
        "fixed setup version and source required",
    )
    require(
        all(item == exe for item in re.findall(r"Seedance-Setup-[\w.-]+\.exe", text)),
        "mixed installer versions",
    )
    require(
        all(
            item in text
            for item in (
                "1 首次安装",
                "2 升级",
                "3 制作离线包",
                "4 恢复中断操作",
                "5 回滚",
                "6 只读检查",
                "0 退出",
                "SmartScreen",
                "独立凭据",
                "停机",
                "供应商",
                "原操作序号",
                "历史 CLI",
                "完整包间升级待验证",
            )
        ),
        "setup menu or support boundaries",
    )
    for i in range(4):
        origin = f"Git v0.1.{i}"
        action = "原目录升级" if i < 3 else "迁入完整包"
        require(f"| {origin} | {action} | {origin} |" in text, "wrong restore version")
    if approved is None:
        require("待确认" in text and "独立 SHA-256 对照为 `待确认`" in text, "pending publication")
    else:
        require(
            re.fullmatch("[0-9a-f]{64}", approved) and f"独立 SHA-256 对照为 `{approved}`" in text,
            "unverified setup checksum",
        )


def validate(root: Path, manual=None, loader=None, expected=None):
    manual = manual or root / "MANUAL.md"
    clean_path(root, manual)
    text = manual.read_text(encoding="utf8")

    def data(name):
        if loader:
            return loader(name)
        clean_path(root, root / name)
        return (root / name).read_bytes()

    project = tomllib.loads(data("pyproject.toml").decode())["project"]
    tag = "v" + project["version"]
    require(not expected or tag == expected, "version mismatch")
    errors = []

    def report(rule, line=1):
        errors.append(f"MANUAL.md:{line}: {rule}")

    setup = False
    if loader and git(
        root, "ls-tree", "refs/tags/" + tag + "^{commit}", "--", "installer/targets.json"
    ):
        setup = project["version"] in json.loads(data("installer/targets.json"))["versions"]
        if setup:
            check_installer(text, project["version"])
    elif not loader and (root / "installer/targets.json").is_file():
        from installer_release import check_record, enabled

        setup = enabled(project["version"])
        if setup:
            folder = root / "releases/verification" / tag
            approved = None
            if folder.is_dir():
                check_record(folder)
                approved = json.loads((folder / "index.json").read_bytes())["launcher"]["sha256"]
            # Static records land in a separate PR before the public guide.
            if "独立 SHA-256 对照为 `待确认`" in text:
                approved = None
            check_installer(text, project["version"], approved)
    # Tagged historical copies retain the original layout.
    standalone = tag in ("v0.1.4", "v0.1.5") and (not loader or DOCS in text)
    try:
        if standalone:
            check_standalone(text, report, data)
        check_document(root, manual.relative_to(root))
        linked(text, data)
        if not loader and ((root / "README.md").is_file() or (root / "AGENTS.md").exists()):
            check_document(root, "README.md")
            nav = (root / "README.md").read_text("utf8")
            linked(nav, data)
            require(
                tag in nav
                and all(f"(MANUAL.md#{i}-{h})" in nav for i, h in enumerate(SECTIONS, 1)),
                "navigation",
            )
    except (ValueError, OSError):
        report("repair Markdown fences or local links")
    for number, line in enumerate(text.splitlines(), 1):
        if SECRET.search(line) or re.search(
            r'(?i)\b(?:ZHENZHEN_SEEDANCE_API_KEY|API_KEY)\b["\x27]?\s*[:=]\s*["\x27]?[A-Za-z0-9_-]{4,}',
            line,
        ):
            report("remove embedded credentials or signed URLs", number)
    heads = list(re.finditer(r"^## (.+)$", text, re.M))
    if [h[1] for h in heads] != [f"{i}. {h}" for i, h in enumerate(SECTIONS, 1)] + ["验收记录"]:
        report("restore ordered six sections and appendix")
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
    seen = []
    directories = {"package": set(), "git": set()}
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
                channel, directory = config_example(language, token.content)
                directories[channel].add(directory)
                seen.append((channel, language))
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, yaml.YAMLError):
                report(f"repair {language} stdio configuration", line)
        elif language not in {"text", "plaintext"}:
            report("use a supported example language", line)
    try:
        package_enabled = b"package-upgrade" in data("maintenance/src/seedance_maintenance/cli.py")
    except (OSError, ValueError):
        package_enabled = False
        report("missing maintenance CLI")
    channels = ("git", "package") if package_enabled else ("git",)
    expected_examples = [
        (channel, lang) for channel in channels for lang in ("toml", "json", "yaml")
    ]
    if sorted(seen) != sorted(expected_examples) or any(len(directories[c]) != 1 for c in channels):
        report("provide matching Codex, Claude and DSH installation paths")
    for number in powershell_errors(blocks):
        report("repair PowerShell syntax", number)
    if setup:
        if not package_enabled or source_tags(data, tag) != [f"v0.1.{i}" for i in range(3)]:
            report("check setup source matrix")
        if not all(
            item in text
            for item in (
                CLI,
                "zhenzhen_seedance_video.protocol_probe",
                "Get-CimInstance Win32_Process",
                "ZHENZHEN_SEEDANCE_API_KEY",
            )
        ):
            report("restore setup checks and configuration")
        return errors
    if package_enabled:
        check_package_examples(text, blocks, report, tag, standalone)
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
        try:
            require(data("maintenance/" + tool), "empty")
        except (OSError, ValueError):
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
    if ordered_block("$Entry = Join-Path", "$Bundle =") < 0:
        report("restore portable bootstrap entry and bundle paths")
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
    try:
        sources = source_tags(data, tag)
        rows = re.findall(r"(?m)^\| *(v[0-9.]+) *\|([^|\n]*)\|([^|\n]*)\|[ \t]*$", text)
        if sorted(row[0] for row in rows) != sorted(sources) or any(
            not re.match(r"\s*直接升级至\s+" + re.escape(tag) + r"(?:，|\s*$)", action)
            or rollback.strip() != source
            for source, action, rollback in rows
        ):
            report("restore one upgrade and original rollback per matrix source")
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError):
        report("missing or inconsistent upgrade matrix")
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
    raw = data(BOOT)
    if not loader:
        if (root / ".git").exists():
            blob = git(root, "hash-object", "--path", BOOT, BOOT).strip().decode()
            if git(root, "ls-files", "-s", BOOT).split()[1:2] == [blob.encode()]:
                raw = git(root, "cat-file", "blob", blob)
            else:
                raw = raw.replace(b"\r\n", b"\n")
        else:
            raw = raw.replace(b"\r\n", b"\n")
    # Git instructions for the published tag fetch its frozen bootstrap, not this candidate.
    frozen_sizes = {"v0.1.3": 14804, "v0.1.4": 17942}
    size = frozen_sizes.get(tag, len(raw)) if package_enabled else len(raw)
    prep_index = ordered_block(
        f"$BootstrapSize = {size}\n",
        "$TrustedHash",
        "hashlib.sha256(raw)",
        "object_pairs_hook=unique",
        REPO,
        f'"{tag}"',
        "release-publish",
        "$BundleSize,$Digest = $Values",
    )
    if not (0 <= prep_index < qualification) or (
        not standalone and prep_index != (3 if package_enabled else 0)
    ):
        report("restore portable bootstrap size and preparation; reject historical placeholders")
    if (
        "Schema 5" not in text
        or ordered_block(
            "git clone", "rev-parse HEAD", "$ActualCommit -ne $ExpectedCommit", "sync --frozen"
        )
        < 0
    ):
        report("verify installation before sync")
    try:
        for folder in ("", "maintenance/"):
            meta = tomllib.loads(data(folder + "pyproject.toml").decode())["project"]
            packages = tomllib.loads(data(folder + "uv.lock").decode())["package"]
            if meta["version"] != tag[1:] or [
                x["version"] for x in packages if x["name"] == meta["name"]
            ] != [tag[1:]]:
                report("lock version mismatch")
        require(data("src/zhenzhen_seedance_video/protocol_probe.py"), "missing probe")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        report("missing or invalid lock, metadata or probe")
    target = f"--tag {tag} --expected-commit $ExpectedCommit"
    pins = "--notice $Notice --trusted-sha256 $TrustedHash"
    args = {
        "doctor": f"@Common {target}",
        "upgrade": f"@Common @Flags {target} --proof-size $ProofSize"
        f" --proof-sha256 $ProofHash {pins} --hosts-stopped",
        "rollback": "@Common @Flags --manifest $Manifest --hosts-stopped",
    }
    bindings = {
        "git clone": f"--branch {tag} --single-branch https://github.com/{REPO}.git $ProjectDir",
        "& $Python -I -B $Entry": f"{tag} $ExpectedCommit $ProofSize $ProofHash"
        f" $BundleSize $Digest $Base {pins}",
        "$Values": "= @($Check | & $Python -I -B - $Notice $TrustedHash)",
        "$ExpectedCommit,$BootstrapHash,$ProofSize,$ProofHash,$BundleSize,$Digest": "= $Values",
        "$Launch": r"""= @('--no-config','--offline','--no-python-downloads'"""
        r""",'--python',$Python,'--no-index','--find-links',"$Work\wheels",'--from',"""
        rf""""$Work\wheels\zhenzhen_seedance_maintenance-{tag[1:]}-py3-none-any.whl")""",
        "$Common": "= @('--project-dir',$ProjectDir,'--uvx',$Uvx"
        ",'--target-uv',$Uv,'--restore-uv',$Uv)",
        "$Flags": "= @('--state-dir',$StateDir,'--output-dir',$OutputDir"
        ",'--bundle',$Bundle,'--bundle-sha256',$Digest)",
        "$Url": f'= "https://raw.githubusercontent.com/{REPO}/$ExpectedCommit/{BOOT}"',
    }
    lines = [line.strip() for line in commands.splitlines()]
    for prefix, value in bindings.items():
        if [line for line in lines if line.startswith(prefix + " ")] != [prefix + " " + value]:
            report("restore verified command parameters for " + prefix)
    if (
        "need(hashlib.sha256(raw).hexdigest() == sys.argv[2])" not in lines
        or commands.count("AllowAutoRedirect=$false") != 1
    ):
        report("restore independent digest comparison and redirect policy")
    if re.search(r"待确认|待发布", commands):
        report("do not execute provisional values")
    used = set()
    for mode, required in args.items():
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
        if line.strip() != f"& $Uvx @Launch seedance-maintenance {mode} {required}":
            report(f"restore verified parameters for {mode}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manual", type=Path)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--tag")
    parser.add_argument("--commit")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--notice", type=Path)
    parser.add_argument("--trusted-sha256")
    parser.add_argument("--backfill", action="store_true")
    args = parser.parse_args()
    root = Path.cwd()
    file = root / args.manual
    copy = bool(
        args.tag
        or args.commit
        or args.prepare
        or args.authorized
        or args.backfill
        or args.notice
        or args.trusted_sha256 is not None
    )
    label = "root"
    if copy:
        label = "local copy with notice" if args.notice else "local copy (release facts pending)"
    version = (
        args.tag if args.tag and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", args.tag) else "unknown"
    )
    try:
        if copy:
            require(not args.assets, "assets require root mode")
            errors = check_copy(
                root,
                file,
                args.tag or "",
                args.commit or "",
                args.prepare,
                args.authorized,
                notice=args.notice,
                trusted=args.trusted_sha256,
                backfill=args.backfill,
            )
        else:
            require(file == root / "MANUAL.md", "expected root manual")
            if (root / ".git").exists():
                check_index(root)
            version = (
                "v"
                + tomllib.loads((root / "pyproject.toml").read_text("utf8"))["project"]["version"]
            )
            errors = validate(root)
            if args.assets:
                check_delivery(args.assets.resolve(strict=True), version[1:])
    except ManualError as exc:
        errors = [f"MANUAL.md:1: {exc}"]
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
        tarfile.TarError,
        zipfile.BadZipFile,
    ):
        errors = ["MANUAL.md:1: verify paths, ownership, release source and metadata"]
    print(
        label,
        version,
        "unverified" if errors else "static checks passed",
        "; execution and release acceptance not verified",
    )
    for error in errors[:25]:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
