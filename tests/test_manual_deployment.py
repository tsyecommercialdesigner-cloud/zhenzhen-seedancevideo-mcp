"""Public examples and private copies use synthetic material only."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_manual as m  # noqa: E402
import ci_acceptance  # noqa: E402

pytestmark = pytest.mark.documentation
TEXT = (ROOT / "tests/fixtures/manual-v015.txt").read_text("utf8")
TAG = "v0.1.5"


def fixture_notice(commit, bootstrap_hash):
    pin = dict(size=42, sha256="a" * 64)
    files = dict.fromkeys(
        (
            "seedance-maintenance-0.1.5-win_amd64.zip",
            "SHA256SUMS.txt",
            "zhenzhen_seedancevideo_mcp-0.1.5.tar.gz",
            "zhenzhen_seedancevideo_mcp-0.1.5-py3-none-any.whl",
        ),
        pin,
    )
    proof = dict(
        repository=m.REPO,
        tag=TAG,
        sha=commit,
        workflow_sha="c" * 40,
        run_id=1,
        attempt=1,
        files=files,
    )
    return ci_acceptance.notice(proof, pin, 1, bootstrap_hash)


@pytest.fixture(scope="module", autouse=True)
def legacy_project(tmp_path_factory):
    """Keep the old script-based delivery contract independent of the new EXE guide."""
    original = ROOT
    root = tmp_path_factory.mktemp("legacy")
    for name in (
        ".gitignore",
        "README.md",
        "pyproject.toml",
        "uv.lock",
        m.BOOT,
        "maintenance/pyproject.toml",
        "maintenance/uv.lock",
        "maintenance/src/seedance_maintenance/cli.py",
        "maintenance/src/seedance_maintenance/matrix.json",
        "src/zhenzhen_seedance_video/protocol_probe.py",
        *set(re.findall(r"/(docs/[^)#]+)", TEXT)),
    ):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((original / name).read_bytes().replace(b"0.1.6", b"0.1.5"))
    (root / "MANUAL.md").write_text(TEXT, encoding="utf8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys.modules[__name__], "ROOT", root)
        assert not m.validate(root)
        yield


@pytest.mark.component
def test_public_preparation(tmp_path):
    data = fixture_notice("b" * 40, "d" * 64)
    files = {k: v for k, v in data["assets"].items() if k != "qualification.json"}
    raw = json.dumps(data)
    invalid = [
        raw.replace('"publisher":', '"publisher":"duplicate","publisher":'),
        raw.replace(TAG, "v0.1.2"),
        raw.replace("release-draft", "release-publish"),
        raw.replace("published", "draft"),
        raw.replace("raw.githubusercontent.com", "other.invalid"),
        raw.replace('"size": 42', '"size": true'),
        raw.replace("a" * 64, "pending"),
        raw.replace('"run_id": 1', '"run_id": "1"'),
        json.dumps(dict(data, assets=files)),
    ]
    prep = next(
        block.split("```", 1)[0]
        for block in TEXT.split("```powershell")[1:]
        if "$TrustedHash" in block.split("```", 1)[0]
    )
    setup = TEXT.split("### Git 原目录升级", 1)[1].split("```powershell", 1)[1].split("```", 1)[0]
    base = next(line for line in TEXT.splitlines() if line.startswith("$Base = "))
    setup = setup.replace(r"'D:\MCP'", "$env:TEST_MCP_HOME")
    assert "$McpHome = $env:TEST_MCP_HOME" in setup
    prep = re.sub(r"(?m)^\$TrustedHash = .*", "$TrustedHash = $hash.ToLowerInvariant()", prep)
    script = tmp_path / "test.ps1"
    script.write_text(
        r"""
$folder = Join-Path $env:TEST_MCP_HOME 'zhenzhen-seedancevideo-mcp'
New-Item -ItemType Directory -Path "$folder\.git" -Force | Out-Null
function git { $global:LASTEXITCODE=0; 'v0.1.0' }
"""
        + setup
        + base
        + r"""
if ($Base -ne "$env:TEST_MCP_HOME\.maintenance\zhenzhen-seedancevideo-mcp\v0.1.5\git") {
    throw 'git path'
}
function uv { $global:LASTEXITCODE=0; $env:TEST_PYTHON }
$hash = '1'*64
try {
"""
        + prep
        + r"""
    throw 'missing notice accepted'
} catch {
    if ($_.Exception.Message -notlike '*notice.json*' -or $ExpectedCommit -or $Digest) { throw }
}
foreach ($file in Get-ChildItem *.json) {
    Copy-Item -LiteralPath $file.FullName -Destination (Join-Path $KitDir 'notice.json') -Force
    $hash = (Get-FileHash $file.FullName).Hash
    if ($file.Name -eq 'hash.json') { $hash = '1'*64 }
    $ExpectedCommit = 'stale'
    $Digest = 'stale'
    try {
"""
        + prep
        + r"""
    } catch {
        if ($file.Name -eq 'valid.json' -or $ExpectedCommit -or $Digest) { throw }
        continue
    }
    if ($file.Name -ne 'valid.json' -or $ExpectedCommit -ne ('b'*40) -or
        $BundleSize -ne 42 -or $ProofHash -ne ('a'*64)) {throw 'bad pins'}
    'PASS'
}
""",
        encoding="utf8",
    )
    for i, item in enumerate([raw, raw, *invalid]):
        (tmp_path / (["valid.json", "hash.json"][i] if i < 2 else f"{i}.json")).write_text(
            item, "utf8"
        )
    result = subprocess.run(
        ["pwsh", "-NoProfile", "-File", script],
        capture_output=True,
        timeout=30,
        env={
            **os.environ,
            "TEST_PYTHON": sys.executable,
            "TEST_MCP_HOME": str(tmp_path / "Git MCP"),
        },
    )
    assert result.returncode == 0 and b"PASS" in result.stdout, result.stderr


@pytest.mark.component
def test_structure_and_navigation(monkeypatch):
    read = Path.read_text
    monkeypatch.setattr(m, "powershell_errors", lambda blocks: [])
    for old, new in [
        ("## 2. 安装", ""),
        (m.DOCS, "docs/"),
        ("scripts/application_bootstrap.ps1)", "scripts/wrong.ps1)"),
        ("不在 GitHub Release", "请到 GitHub Release"),
        ("维护者索取", "附件中寻找"),
        ("Get-CimInstance Win32_Process", "Get-Process"),
        (". $PrepareGit", "# omitted"),
        ("Test-Path -LiteralPath $Notice -PathType Leaf", "$false"),
        ("## 2. 安装", "## 2. 安装\n## 2. 安装"),
        ("## 2. 安装", "## 4. 升级"),
        ("## 2. 安装", "## 3. 配置"),
        ("#启用供应商生成", "#不存在"),
        (TEXT[TEXT.index("## 2. 安装") : TEXT.index("## 3. 配置")], "## 2. 安装\n\n"),
        ("$BootstrapSize = 18930", "$BootstrapSize = 14806"),
        ("## 6. 使用", "## 6. 使用\n<details>\n\n```json\n{}\n```\n\n</details>"),
        ("## 1. 下载", "## 1. 下载\nAPI_KEY=FAKE_EXAMPLE"),
    ]:
        changed = TEXT.replace(old, new)
        assert TEXT != changed
        monkeypatch.setattr(
            Path,
            "read_text",
            lambda p, *a, changed=changed, **kw: (
                changed if p == ROOT / "MANUAL.md" else read(p, *a, **kw)
            ),
        )
        assert m.validate(ROOT)
    monkeypatch.setattr(
        Path,
        "read_text",
        lambda p, *a, **kw: (
            read(p, *a, **kw).replace("#1-下载", "#missing")
            if p == ROOT / "README.md"
            else read(p, *a, **kw)
        ),
    )
    assert m.validate(ROOT)


@pytest.mark.component
@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit", "apply_patch"])
def test_reminder(tool):
    for path, label in [
        ("MANUAL.md", "根手册"),
        (".local/manuals/v0.1.5/MANUAL.md", TAG),
        ("docs/MANUAL.md", ""),
    ]:
        event = dict(
            hook_event_name="PreToolUse" if tool == "Write" else "PostToolUse",
            tool_name=tool,
            cwd=str(Path(m.__file__).parents[1]),
            tool_input=dict(file_path=path, patch=f"*** Update File: {path}"),
        )
        out = subprocess.check_output(
            [sys.executable, Path(m.__file__).parent / "hooks/guard_manual_write.py"],
            input=json.dumps(event).encode(),
        )
        if not label:
            assert not out
        else:
            msg = json.loads(out)["hookSpecificOutput"]["additionalContext"]
            assert label in msg and "不授予权限" in msg


@pytest.fixture
def repo(tmp_path):
    # A disposable object database; no checkout, refs or configuration in the source project.
    root = tmp_path / "repo"
    root.mkdir()

    def git(*args):
        return m.git(root, *args).strip().decode()

    git("init", "-q")
    git("config", "core.autocrlf", "input")
    for name in [
        ".gitignore",
        "MANUAL.md",
        "pyproject.toml",
        "uv.lock",
        m.BOOT,
        "maintenance/pyproject.toml",
        "maintenance/uv.lock",
        "maintenance/src/seedance_maintenance/cli.py",
        "maintenance/src/seedance_maintenance/matrix.json",
        "src/zhenzhen_seedance_video/protocol_probe.py",
        *set(re.findall(r"/(docs/[^)#]+)", TEXT)),
    ]:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)
    git("add", ".")
    commit = git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit-tree",
        git("write-tree"),
        "-m",
        "fixture",
    )
    git("update-ref", "refs/tags/" + TAG, commit)
    return root, root / m.LOCAL / TAG / "MANUAL.md", TAG, commit


@pytest.mark.integration
def test_copy_roundtrip(repo, monkeypatch):
    root, file, tag, commit = repo
    with pytest.raises(ValueError):
        m.check_copy(root, file, tag, commit, True, False)
    assert not file.exists()
    assert not m.check_copy(root, file, tag, commit, True, True)
    owner = file.with_name("owner.json")
    assert (
        json.loads(owner.read_bytes())["source_sha256"]
        == hashlib.sha256(m.git(root, "show", commit + ":MANUAL.md")).hexdigest()
    )
    assert m.git(root, "check-ignore", file)
    original = file.read_bytes()
    assert m.DOCS.encode() in original
    file.write_bytes(original + "- 安装 通过 2026-12-21\n".encode())
    saved = file.read_bytes()
    (root / "uv.lock").write_text("bad")
    assert not m.check_copy(root, file, tag, commit, True, True)
    assert saved == file.read_bytes()
    for bad in [
        saved.replace(b"blob/", b"wrong/"),
        saved.replace(b"rollback", b"other"),
        saved + b"secret",
    ]:
        file.write_bytes(bad)
        with pytest.raises(ValueError):
            m.check_copy(root, file, tag, commit, True, True)
        assert file.read_bytes() == bad
    file.write_bytes(saved)

    def race(*args):
        file.write_bytes(original)
        return []

    monkeypatch.setattr(m, "validate", race)
    with pytest.raises(ValueError, match="concurrent"):
        m.check_copy(root, file, tag, commit, False, True)
    m.git(root, "add", "-f", file)
    with pytest.raises(ValueError, match="tracked"):
        m.check_index(root)


@pytest.mark.contract
def test_unsafe_destination(repo):
    root, file, tag, commit = repo
    for bad in ("../v0.1.5", "v0.1.5/..", "v0.1.2"):
        with pytest.raises((ValueError, subprocess.CalledProcessError)):
            m.check_copy(root, file, bad, commit, True, True)
    with pytest.raises(ValueError):
        m.check_copy(root, file, tag, "a" * 40, True, True)
    file.parent.mkdir(parents=True)
    outside = root / "outside"
    outside.write_text("keep")
    file.hardlink_to(outside)
    with pytest.raises(ValueError):
        m.clean_path(root, file)
    with pytest.raises(OSError):
        m.check_copy(root, file, tag, commit, True, True)
    file.with_name("owner.json").write_text("{}")
    with pytest.raises(ValueError):
        m.check_copy(root, file, tag, commit, True, True)
    assert outside.read_text() == "keep"


@pytest.mark.integration
def test_redirect(repo):
    root, file, tag, commit = repo
    outside = root / "elsewhere"
    outside.mkdir()
    link = root / ".local"
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", link, outside], check=True)
    else:
        link.symlink_to(outside, target_is_directory=True)
    try:
        with pytest.raises(ValueError):
            m.check_copy(root, file, tag, commit, True, True)
        assert not list(outside.iterdir())
    finally:
        if link.is_symlink():
            link.unlink()
        else:
            link.rmdir()


@pytest.mark.unit
def test_reparse_and_links(tmp_path, monkeypatch):
    path = tmp_path / "link"
    path.touch()
    real = Path.lstat
    monkeypatch.setattr(
        Path, "lstat", lambda p: os.stat_result([0o120777] + [0] * 9) if p == path else real(p)
    )
    with pytest.raises(ValueError):
        m.clean_path(tmp_path, path)
    for ref in ("#missing", "../file", "//other/file", "topic.md#missing"):
        with pytest.raises(ValueError):
            m.linked(f"[x]({ref})", lambda name: b"# title")


@pytest.mark.contract
def test_delivery(tmp_path, monkeypatch):
    import tarfile
    import zipfile

    import installer_release

    tmp_path = tmp_path / "upload"
    tmp_path.mkdir()
    with pytest.raises(m.ManualError):
        m.check_delivery(tmp_path, "1.2.3")
    for name in ("qualification.json", "SHA256SUMS.txt"):
        (tmp_path / name).write_text("fixture")
    zip_path = tmp_path / "seedance-maintenance-1.2.3-win_amd64.zip"
    for path in (zip_path, tmp_path / "zhenzhen_seedancevideo_mcp-1.2.3-py3-none-any.whl"):
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("record", "fixture")
    with tarfile.open(tmp_path / "zhenzhen_seedancevideo_mcp-1.2.3.tar.gz", "w:gz") as archive:
        archive.add(tmp_path / "qualification.json", arcname="public.json")
    with monkeypatch.context() as patch:
        patch.setattr(installer_release, "enabled", lambda version: version == "1.2.3")
        with pytest.raises(m.ManualError):
            m.check_delivery(tmp_path, "1.2.3")
        exe = tmp_path / installer_release.name("1.2.3")
        exe.write_bytes(b"fixture")
        m.check_delivery(tmp_path, "1.2.3")
        exe.unlink()
    m.check_delivery(tmp_path, "1.2.3")
    with zipfile.ZipFile(zip_path, "a") as z:
        z.writestr("renamed", m.RECORD)
    with pytest.raises(m.ManualError):
        m.check_delivery(tmp_path, "1.2.3")
    with pytest.raises(m.ManualError):
        m.public_file("package/.local/manuals/v1.0.0/MANUAL.md", b"unknown")


@pytest.mark.contract
def test_template_scope(repo):
    root, file, tag, commit = repo
    file.parent.mkdir(parents=True)
    file.write_text(m.RECORD)
    for name in m.git(root, "ls-files").decode().splitlines():
        path = root / name
        m.public_file(name, path.read_bytes())
        assert file.parent not in path.parents
    assert file.read_text() == m.RECORD
    (root / "public").write_text(m.RECORD)
    m.git(root, "add", "public")
    with pytest.raises(m.ManualError, match="marker"):
        m.check_index(root)


@pytest.mark.contract
def test_copy_requires_tag_lock_and_source(repo, monkeypatch):
    root, file, tag, commit = repo
    real = m.git

    def wrong_lock(root, *args):
        if args[-1] == commit + ":uv.lock" and args[0] == "cat-file":
            return b"package=[]"
        return real(root, *args)

    monkeypatch.setattr(m, "git", wrong_lock)
    monkeypatch.setattr(m, "powershell_errors", lambda blocks: [])
    assert any("lock" in error for error in m.check_copy(root, file, tag, commit, True, True))
    monkeypatch.setattr(m, "git", real)
    file.with_name("owner.json").unlink()
    with pytest.raises(FileNotFoundError):
        m.check_copy(root, file, tag, commit, True, True)


@pytest.mark.integration
def test_download_and_cache_checks(tmp_path, fake_http):
    """Exercise the published transport guard on loopback, never execute the result."""
    blocks = re.findall(r"```powershell\n(.*?)```", TEXT, re.S)
    fetch = next(b for b in blocks if "$Client = " in b)
    fetch = fetch[fetch.index("$Client = ") : fetch.index("& $Python -I -B $Entry")]
    cache = (
        next(b for b in blocks if "$Work = Join-Path" in b)
        .split("$Work =", 1)[0]
        .split("$PrepareGit = {")[1]
    )
    good = b"fixture"
    pin = hashlib.sha256(good).hexdigest()
    fake_http.responses.extend(
        [
            (302, {"Location": fake_http.url + "/unexpected"}, b""),
            (200, {}, b"a"),
            (200, {}, b"changed"),
            (200, {}, good),
        ]
    )
    script = tmp_path / "transport.ps1"
    script.write_text(
        "$ErrorActionPreference='Stop'\n"
        f"$Url='{fake_http.url}/bootstrap'\n$Entry='{tmp_path.as_posix()}/entry'\n"
        f"$BootstrapHash='{pin}'\n$BootstrapSize={len(good)}\n"
        "foreach ($i in 1..4) {\ntry {\n"
        + fetch
        + "\n} catch { if ($i -eq 4 -or (Test-Path $Entry)) { throw }; continue }\n"
        "if ($i -ne 4) {throw 'bad download accepted'}\n}\n"
        "$Bundle=$Entry; $Digest=$BootstrapHash; $BundleSize=$BootstrapSize\n"
        + cache
        + "[IO.File]::WriteAllText($Bundle,'changed')\ntry {\n"
        + cache
        + "\n} catch { 'REJECTED'; exit 0 }\nthrow 'cache accepted'\n",
        encoding="utf8",
    )
    result = subprocess.run(
        ["pwsh", "-NoProfile", "-File", script],
        capture_output=True,
        timeout=30,
        env={**os.environ, "NO_PROXY": "127.0.0.1"},
    )
    assert result.returncode == 0 and b"REJECTED" in result.stdout, result.stderr
    assert [path for _, path, _ in fake_http.requests] == ["/bootstrap"] * 4


@pytest.mark.component
def test_reject_unsafe_execution_and_mapping(monkeypatch):
    read = Path.read_text
    monkeypatch.setattr(m, "powershell_errors", lambda blocks: [])
    mapping = next(line for line in TEXT.splitlines() if line.startswith("| v0.1.2 |"))
    for old, new in [
        ("--expected-commit $ExpectedCommit", "--expected-commit 待确认"),
        ("- $Notice $TrustedHash", "- $Notice $Digest"),
        ("'--python',$Python", "'--python',$Uv"),
        ("--proof-size $ProofSize", "--proof-size 0"),
        ("--proof-sha256 $ProofHash", "--proof-sha256 $Digest"),
        ("--trusted-sha256 $TrustedHash", "--trusted-sha256 $Digest"),
        ("--manifest $Manifest --hosts-stopped", "--manifest $Manifest"),
        ("--manifest $Manifest", "--manifest other"),
        ("$TrustedHash --hosts-stopped", "$TrustedHash"),
        ("'--restore-uv',$Uv", "'--restore-uv',$Uvx"),
        ("'--bundle-sha256',$Digest", "'--bundle-sha256',$ProofHash"),
        ("hexdigest() == sys.argv", "hexdigest() != sys.argv"),
        ("AllowAutoRedirect=$false", "AllowAutoRedirect=$true"),
        (mapping, mapping.rsplit("v0.1.2", 1)[0] + "v0.1.0 |"),
        (mapping, mapping + "\n" + mapping),
        (mapping, ""),
    ]:
        changed = TEXT.replace(old, new)
        assert changed != TEXT
        monkeypatch.setattr(
            Path,
            "read_text",
            lambda p, *a, changed=changed, **kw: (
                changed if p == ROOT / "MANUAL.md" else read(p, *a, **kw)
            ),
        )
        assert m.validate(ROOT), old


@pytest.mark.integration
def test_release_copy(repo, tmp_path, monkeypatch):
    root, file, tag, commit = repo

    def check(**kwargs):
        return m.check_copy(root, file, tag, commit, authorized=True, **kwargs)

    assert not m.check_copy(root, file, tag, commit, True, True)
    file.write_bytes(file.read_bytes() + "- 升级 未验证 2026-12-21\n".encode())
    before = file.read_bytes()
    notice = tmp_path / "notice.json"
    data = fixture_notice(
        commit, hashlib.sha256(m.git(root, "show", commit + ":" + m.BOOT)).hexdigest()
    )

    def put(obj):
        notice.write_bytes(json.dumps(obj).encode())
        return dict(notice=notice, trusted=hashlib.sha256(notice.read_bytes()).hexdigest())

    opts = put(data)
    for bad in [{}, dict(notice=notice), dict(opts, trusted="f" * 64)]:
        with pytest.raises(ValueError):
            check(backfill=True, **bad)
    for changes in [
        dict(tag="v0.1.2"),
        dict(sha="f" * 40),
        dict(bootstrap_sha256="f" * 64),
        dict(scope={}),
        dict(status="draft"),
        dict(assets={}),
        dict(extra="PRIVATE_INPUT"),
    ]:
        with pytest.raises(ValueError) as error:
            check(backfill=True, **put(dict(data, **changes)))
        assert "PRIVATE_INPUT" not in str(error.value)
    assert file.read_bytes() == before
    opts = put(data)
    with pytest.raises(ValueError):
        check(**opts)
    with monkeypatch.context() as cli:
        cli.chdir(root)
        cli.setattr(
            sys,
            "argv",
            [
                "check_manual.py",
                str(file),
                "--tag",
                tag,
                "--commit",
                commit,
                "--authorized",
                "--notice",
                str(notice),
                "--trusted-sha256",
                opts["trusted"],
                "--backfill",
            ],
        )
        assert m.main() == 0
    saved = file.read_bytes()
    assert saved.startswith(before)
    for field in [tag, commit, "Release 1", "offline", opts["trusted"], *data["assets"], "a" * 64]:
        assert field.encode() in saved[len(before) :]
    assert not check(**opts)
    assert not check(backfill=True, **opts)
    assert file.read_bytes() == saved
    with pytest.raises(ValueError):
        check()
    for altered in [
        saved.replace(b"Release 1", b"Release 2"),
        saved + saved[len(before) :],
        saved + b"PRIVATE_INPUT",
    ]:
        file.write_bytes(altered)
        with pytest.raises(ValueError):
            check(backfill=True, **opts)
        assert file.read_bytes() == altered
    file.write_bytes(before)

    def race(*args):
        file.write_bytes(before + b"concurrent")
        return []

    monkeypatch.setattr(m, "validate", race)
    with pytest.raises(ValueError, match="concurrent"):
        check(backfill=True, **opts)
    assert file.read_bytes() == before + b"concurrent"


@pytest.mark.component
@pytest.mark.parametrize(
    "old,new",
    [
        ("app\\python.exe", "app\\wrong.exe"),
        ("'app\\.env.example'), $Config, $false", "'app\\.env.example'), $Config, $true"),
        ("--trusted-sha256',$NoticeHash", "--trusted-sha256',$KitHash"),
        ("seedance_maintenance.cli install @TargetArgs", "install.ps1"),
        ("package-upgrade @TargetArgs --hosts-stopped", "package-upgrade @TargetArgs"),
        ("package-doctor @TargetArgs", "package-doctor"),
        ("package-resume --project-dir $RootDir", "package-resume --project-dir $ToolDir"),
        ("package-rollback --project-dir $RootDir", "package-rollback --project-dir $ToolDir"),
        ("Git v0.1.3 原提交", "Git v0.1.2 原提交"),
        ("原包版本与原提交", "Git v0.1.3 原提交"),
        ("迁入及原版离线回滚待验证", "迁入完整包已验证"),
        ("v0.1.4 用户暂不升级", "v0.1.4 可以升级"),
        ("正式包间升级待验证，仅做过合成演练", "包间升级正式通过"),
        ("正式包间升级及其原版回滚仍待验证", "正式包间升级及其原版回滚已通过"),
        ("本版未验证实际 Host，未调用真实供应商", "实际 Host 和供应商均已验证"),
        ("正式包间升级及其原版回滚仍待验证", "正式包间升级已验证"),
        ("### v0.1.5 ", "### v0.1.3 "),
        (" -Kit $Kit -Prepare", " -Kit $Kit -VerifyOnly"),
        (" -Kit $Kit -VerifyOnly", " -Kit $Kit -Prepare"),
        ("$EntryHash -cne $actual", "$EntryHash -ceq $actual"),
        ("仅限本人使用，不得转发或上传", "自用包可以分发"),
        (r".maintenance\$ProjectName\$PackageTag", r".maintenance\$PackageTag"),
        ("$ProjectDir = $RootDir", "$ProjectDir = $KitDir"),
        ("$RootDir = Join-Path $McpHome", "$RootDir = Join-Path $KitDir"),
        ("$Notice = Join-Path $KitDir", "$Notice = Join-Path $RootDir"),
        ("$Base = Join-Path $KitDir", "$Base = Join-Path $ProjectDir"),
        ("$Base = Join-Path $KitDir 'git'", "$Base = Join-Path $KitDir 'git'\n$Base = $RootDir"),
        ("$Kit = Join-Path $KitDir", "$Kit = Join-Path $RootDir"),
        ("$BaseDir = Join-Path $KitDir", "$BaseDir = Join-Path $RootDir"),
        ("$KitHash = $result.SHA256", "$KitHash = (Get-FileHash $Kit).Hash"),
        ("$EntryHash = ", "$EntryHash = $null # "),
        ("$PackageCommit = ", "$PackageCommit = $null # "),
        ("$TrustedHash = ", "$TrustedHash = $null # "),
        ("$NoticeHash = ", "$NoticeHash = $null # "),
        ("$KitHash -notmatch", "$KitHash -match"),
    ],
)
def test_package_instructions(monkeypatch, old, new):
    read = Path.read_text
    monkeypatch.setattr(m, "powershell_errors", lambda blocks: [])
    changed = TEXT.replace(old, new)
    assert changed != TEXT
    monkeypatch.setattr(
        Path,
        "read_text",
        lambda p, *a, **kw: changed if p == ROOT / "MANUAL.md" else read(p, *a, **kw),
    )
    assert m.validate(ROOT)


@pytest.mark.component
@pytest.mark.parametrize("reuse", [False, True])
def test_personal_zip_template(tmp_path, reuse):
    """Run the documented Windows PowerShell flow with synthetic release bytes."""
    import base64

    home = tmp_path / "personal MCP"
    app = home / "zhenzhen-seedancevideo-mcp"
    directory = home / ".maintenance" / app.name / TAG
    directory.mkdir(parents=True)
    entry = directory / "application_bootstrap.ps1"
    entry.write_text(
        r"""
param($Materials,$TrustedSha256,$Tag,$Commit,$Kit,[switch]$Prepare,[switch]$VerifyOnly,$Tool)
if ($Prepare) {
    [IO.File]::WriteAllText($Kit,'fixture')
    return [pscustomobject]@{ SHA256=(Get-FileHash $Kit).Hash; Verify='RECHECK' }
}
if ($VerifyOnly) { $global:checked=$true; return }
if (!$global:checked -or $Tool -ne "$KitDir\recovery\tool") { throw 'order' }
'TOOL_VERIFIED'
""",
        encoding="ascii",
    )
    setup, guard, prepare, install = [
        b.split("```", 1)[0] for b in TEXT.split("```powershell")[1:5]
    ]
    setup = setup.replace(r"D:\MCP", str(home))
    assert str(home) in setup
    guard = re.sub(
        r"(?m)^\$EntryHash = .*",
        f"$EntryHash = '{hashlib.sha256(entry.read_bytes()).hexdigest()}'",
        guard,
    )
    guard = re.sub(r"(?m)^\$PackageCommit = .*", "$PackageCommit = 'a' * 40", guard)
    guard = re.sub(r"(?m)^\$NoticeHash = .*", "$NoticeHash = 'b' * 64", guard)
    flow = setup + guard + prepare
    if reuse:
        flow += (
            """
$global:saved = $KitHash
function Read-Host($prompt) {
    if ($prompt -notlike '*SHA256*') { throw 'unexpected path prompt' }
    return $global:saved
}
"""
            + setup
            + guard
        )
    script = (
        flow
        + install
        + r"""
if ($RootDir -ne "$McpHome\zhenzhen-seedancevideo-mcp" -or $ProjectDir -ne $RootDir -or
    $KitDir -ne "$McpHome\.maintenance\zhenzhen-seedancevideo-mcp\v0.1.5" -or
    $Kit -ne "$KitDir\Seedance-v0.1.5-win_amd64.zip" -or
    $ToolExe -ne "$KitDir\recovery\tool\python.exe" -or
    $TargetArgs[1] -ne $RootDir -or $TargetArgs[3] -ne "$KitDir\recovery\materials") {throw 'paths'}
'PATHS_OK'
"""
    )
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-EncodedCommand",
            base64.b64encode(script.encode("utf-16le")).decode(),
        ],
        env={k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"},
        capture_output=True,
        timeout=90,
    )
    assert result.returncode == 0 and b"PATHS_OK" in result.stdout, result.stderr
    assert b"TOOL_VERIFIED" in result.stdout and not app.exists()


@pytest.mark.component
def test_manual_shutdown_gate(tmp_path):
    """Run only the reviewed process check with synthetic CIM data."""
    blocks = re.findall(r"```powershell\n(.*?)```", TEXT, re.S)
    check = next(b for b in blocks if "Get-CimInstance Win32_Process" in b)
    guard = next(b for b in blocks if "seedance-maintenance upgrade " in b).split(". $PrepareGit")[
        0
    ]
    script = tmp_path / "shutdown.ps1"
    script.write_text(
        r"""
$ErrorActionPreference='Stop'
function Get-CimInstance {
    if ($case -eq 'error') { throw 'CIM unavailable' }
    if ($case -eq 'empty') { return }
    [pscustomobject]@{ProcessId=123; Name='python.exe'; CommandLine=$case}
}
foreach ($case in 'empty','python -m unrelated backend','python -m zhenzhen_seedance_video backend',
                  'python -I -B -m "zhenzhen_seedance_video" stdio','error') {
    $blocked = $false
    try {
"""
        + check
        + r"""
    } catch { $blocked=$true }
    $expected = $case -notin 'empty','python -m unrelated backend'
    if ($blocked -ne $expected) { throw "incorrect process check: $case" }
    $stopped=$false
    try {
"""
        + guard
        + r"""
    } catch { $stopped=$true }
    if ($stopped -ne $expected) { throw 'upgrade guard' }
}
""",
        encoding="utf8",
    )
    subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-File", script], check=True, timeout=30
    )


@pytest.mark.component
@pytest.mark.parametrize("heading", ["可选隔离方案", "首次获取和资格核验"])
def test_missing_bootstrap_section_is_rejected(monkeypatch, heading):
    read = Path.read_text
    path = ROOT / "MANUAL.md"
    original = TEXT
    start = original.index("**" + heading + "**")
    end = original.index("\n**", start)
    changed = original[:start] + original[end:]
    monkeypatch.setattr(
        Path, "read_text", lambda self, *a, **kw: changed if self == path else read(self, *a, **kw)
    )
    assert any("portable bootstrap" in error for error in m.validate(ROOT))
