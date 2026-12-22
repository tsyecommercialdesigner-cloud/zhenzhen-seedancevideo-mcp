"""Offline tests of the member kit boundaries. No official binaries in fixtures."""

import io
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "maintenance/src")]
import embedded_build as build  # noqa: E402
from seedance_maintenance import application as app  # noqa: E402
from seedance_maintenance.bootstrap import EvidenceError, check_archive_budget, layout  # noqa: E402

pytestmark = pytest.mark.component


@pytest.mark.parametrize("role", ["service", "tool"])
def test_embedded_lock_is_specific_to_role_and_abi(role):
    wheels, lock = build.role_lock(role)
    assert all(item["notices"] and item["hash"].startswith("sha256:") for item in wheels.values())
    assert {name.split("-")[0] for name in wheels if "cp314-cp314" in name} == {
        "pywin32",
        "rpds_py",
        "pydantic_core",
        "cffi",
    }
    identity = {"embedded_lock": lock, "abi": "cp314"}
    meta = {"inputs": {role: wheels}, "identities": {role: identity}}
    app.check_role(meta, role)
    wheels["bad-1-cp312-cp312-win_amd64.whl"] = {}
    with pytest.raises(EvidenceError, match="ROLE_LOCK"):
        app.check_role(meta, role)
    identity["embedded_lock"] = app.lock_hash(role, wheels)
    with pytest.raises(EvidenceError, match="ROLE_ABI"):
        app.check_role(meta, role)


@pytest.mark.parametrize(
    "file",
    [
        "Python.exe",
        "python314.dll",
        "VCRUNTIME140.dll",
        "vcRuntime140_1.DLL",
        app.RUNTIME,
        "python314.zip",
    ],
)
def test_public_wheel_must_exclude_runtime(file):
    with ZipFile(io.BytesIO(), "w") as arc:
        arc.writestr("data/" + file, b"fixture")
        with pytest.raises(ValueError, match="runtime"):
            build.exclude_runtime(arc)


def test_repacked_runtime_rejected_before_extraction(tmp_path):
    before = set(tmp_path.iterdir())
    with pytest.raises(EvidenceError, match="OFFICIAL_RUNTIME"):
        app.embedded_files(b"x" * app.OFFICIAL["size"], tmp_path)
    assert set(tmp_path.iterdir()) == before
    assert not app.valid_name("python314.zip")
    assert app.OFFICIAL["url"] == "https://www.python.org/ftp/python/3.14.11/" + app.RUNTIME


def test_mixed_experimental_and_member_layout_rejected():
    with ZipFile(io.BytesIO(), "w") as arc:
        for name in app.EXTRAS | app.NEW:
            arc.writestr(name, b"{}")
        with pytest.raises(EvidenceError):
            layout(arc)


def powershell(tmp_path, command):
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.run(
        [
            shell,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop';" + command,
        ],
        capture_output=True,
        timeout=30,
        env=dict(
            os.environ,
            ENTRY=str(ROOT / "scripts/application_bootstrap.ps1"),
            OUT=str(tmp_path / "personal.zip"),
            FIX=str(tmp_path),
        ),
    )


@pytest.mark.parametrize(
    "bad,code",
    [
        ("missing", "KIT_COUNT"),
        ("alias", "KIT_NAMES"),
        ("../x", "KIT_NAMES"),
        ("notice.json", "UNTRUSTED_NOTICE"),
    ],
)
def test_reuse_verifies_before_writing_or_downloading(tmp_path, bad, code):
    kit = tmp_path / "personal.zip"
    with ZipFile(kit, "w") as arc:
        for name in (
            "qualification.json",
            "SHA256SUMS.txt",
            app.RUNTIME,
            "seedance-maintenance-9.9.9-win_amd64.zip",
        ):
            arc.writestr(name, b"fixture")
        if bad != "missing":
            arc.writestr("NOTICE.json" if bad == "alias" else bad, b"fixture")
    before = set(tmp_path.iterdir())
    original = kit.read_bytes()
    result = powershell(
        tmp_path,
        "& ([scriptblock]::Create([IO.File]::ReadAllText($env:ENTRY))) "
        "$env:FIX ('0'*64) v9.9.9 ('a'*40) -Prepare -Kit $env:OUT",
    )
    assert result.returncode and code.encode() in result.stderr
    assert kit.read_bytes() == original and set(tmp_path.iterdir()) == before


@pytest.mark.parametrize("extra,code", [(0, b"KIT_COUNT"), (1, b"KIT_SIZE")])
def test_personal_container_size_boundary(tmp_path, extra, code):
    # Scale only the byte limit, keeping a readable empty ZIP at both sizes.
    kit = tmp_path / "personal.zip"
    with ZipFile(kit, "w") as archive:
        archive.comment = b"x" * extra
    assert kit.stat().st_size == 22 + extra
    before = set(tmp_path.iterdir())
    result = powershell(
        tmp_path,
        "$source=[IO.File]::ReadAllText($env:ENTRY).Replace('125000000','22');"
        "& ([scriptblock]::Create($source)) "
        "$env:FIX ('0'*64) v9.9.9 ('a'*40) -VerifyOnly -Kit $env:OUT",
    )
    assert result.returncode and code in result.stderr
    assert set(tmp_path.iterdir()) == before


def test_origin_redirects_stopped_before_transport(tmp_path):
    # Exercise the actual request guard with a synthetic redirect, without creating a socket.
    result = powershell(
        tmp_path,
        r"""
$source=[IO.File]::ReadAllText($env:ENTRY)
$begin=$source.IndexOf('function Read-PublishedBytes')
$end=$source.IndexOf('function Write-PersonalZip')
$body=$source.Substring($begin,$end-$begin)
$body=$body.Replace('$uri=[Uri]$url','$url=$bad; $uri=[Uri]$url')
$body=$body.Replace('$req=[Net.HttpWebRequest]::CreateHttp($uri)',"throw 'UNEXPECTED_TRANSPORT'")
. ([scriptblock]::Create($body))
$Tag='v9.9.9'
$runtimeName='python-3.14.11-embed-amd64.zip'
$runtimeUrl="https://www.python.org/ftp/python/3.14.11/$runtimeName"
foreach ($name in $runtimeName,'qualification.json') {
    foreach ($bad in 'http://www.python.org/','https://api.github.com/graphql',
        'https://www.python.org/ftp/python/latest/x.zip','https://github.com/other/repo',
        'https://release-assets.githubusercontent.com/wrong') {
        try { Read-PublishedBytes $name 20;throw 'ACCEPTED' }
        catch {if ($_.Exception.Message -ne 'ORIGIN') {throw}}
    }
}
Write-Output "ORIGINS_REJECTED"
""",
    )
    assert not result.returncode and b"ORIGINS_REJECTED" in result.stdout, result.stderr


@pytest.mark.parametrize("event", ["interrupt", "race", "success"])
def test_personal_zip_is_exclusive_and_cleans_partial(tmp_path, event):
    result = powershell(
        tmp_path,
        "$case='"
        + event
        + "';"
        + r"""
Add-Type -AssemblyName System.IO.Compression
$source=[IO.File]::ReadAllText($env:ENTRY)
$begin=$source.IndexOf('function Get-LocalHash')
$end=$source.IndexOf('if ($Kit) {', $source.IndexOf('function Write-PersonalZip'))
$Tag='v9.9.9'
$Kit=$env:OUT
. ([scriptblock]::Create($source.Substring($begin,$end-$begin)))
foreach ($name in $kitItems) { $contents[$name]=[Text.Encoding]::ASCII.GetBytes($name) }
if ($case -eq 'interrupt') {function Read-PersonalZip { throw 'TEST_INTERRUPTED' }}
if ($case -eq 'race') {[IO.File]::WriteAllText($Kit,'keep')}
try { Write-PersonalZip; if ($case -ne 'success') {throw 'UNEXPECTED_SUCCESS'} }
catch {
    if ($case -eq 'success' -or $_.Exception.Message -eq 'UNEXPECTED_SUCCESS') {throw}
    if ($case -eq 'interrupt' -and $_.Exception.Message -ne 'TEST_INTERRUPTED') {throw}
}
Write-Output 'CHECKED'
""",
    )
    assert not result.returncode and b"CHECKED" in result.stdout, result.stderr
    assert not list(tmp_path.glob("*.partial"))
    kit = tmp_path / "personal.zip"
    if event == "interrupt":
        assert not kit.exists()
    elif event == "race":
        assert kit.read_bytes() == b"keep"
    else:
        with ZipFile(kit) as arc:
            assert len(arc.namelist()) == 5
            assert all(arc.read(key) == key.encode() for key in arc.namelist())


@pytest.mark.parametrize("case", ["space", "disconnect", "architecture"])
def test_prepare_failure_without_network_or_output(tmp_path, case):
    import hashlib

    notice = tmp_path / "notice.json"
    notice.write_bytes(b"{}")
    command = (
        "$case='"
        + case
        + "';$pin='"
        + hashlib.sha256(notice.read_bytes()).hexdigest()
        + "';"
        + r"""
$source=[IO.File]::ReadAllText($env:ENTRY)
if ($case -eq 'architecture') {
    $env:PROCESSOR_ARCHITECTURE='ARM64'
    $want='INPUT'
} elseif ($case -eq 'space') {
    $source=$source.Replace('[IO.DriveInfo]::new($Kit.Substring(0,3)).AvailableFreeSpace','0')
    $want='SPACE'
} else {
    $start=$source.IndexOf('$notice = Read-LocalJson')
    $source=$source.Substring(0,$start)+'Read-LocalBytes ''qualification.json'' 4000000'
    $source=$source.Replace('$req=[Net.HttpWebRequest]::CreateHttp($uri)',"throw 'DISCONNECTED'")
    $want='DISCONNECTED'
}
try { & ([scriptblock]::Create($source)) $env:FIX $pin v9.9.9 ('a'*40) -Prepare -Kit $env:OUT }
catch { if ($_.Exception.Message -ne $want) {throw}; Write-Output 'STOPPED' }
"""
    )
    result = powershell(tmp_path, command)
    assert not result.returncode and b"STOPPED" in result.stdout, result.stderr
    assert not (tmp_path / "personal.zip").exists()
    assert not list(tmp_path.glob("*.partial"))


@pytest.mark.parametrize(
    "count,expanded,download,allowed",
    [
        (199, 150_000_000, 100_000_000, True),
        (200, 150_000_000, 100_000_000, False),
        (199, 150_000_001, 100_000_000, False),
        (199, 150_000_000, 100_000_001, False),
        (0, 0, 0, False),
    ],
)
def test_public_archive_budget(count, expanded, download, allowed):
    if allowed:
        check_archive_budget(count, expanded, download)
    else:
        with pytest.raises(EvidenceError, match="ARCHIVE_LIMIT"):
            check_archive_budget(count, expanded, download)


@pytest.mark.parametrize("limit", [4_000_000, 4_000_001])
def test_metadata_recovery_limit(limit):
    import json

    with ZipFile(io.BytesIO(), "w") as z:
        files = {"matrix.json": b" " * limit, "LICENSES.txt": b"license"}
        for k, v in files.items():
            z.writestr(k, v)
        z.writestr("manifest.json", json.dumps({k: app.pin(v) for k, v in files.items()}))
        if limit > 4_000_000:
            with pytest.raises(EvidenceError, match="METADATA_LIMIT"):
                layout(z)
        else:
            assert "matrix.json" in layout(z)[0]


@pytest.mark.parametrize(
    "name",
    [
        "pkg/.env",
        "pkg/credentials.json",
        "pkg/Manual.Local.md",
        "pkg/__pycache__/cache",
        "pkg/.ruff_cache/db",
        "pkg/unexpected.exe",
        "pkg/payload.whl",
        "pkg/other.ps1",
        "pkg/python3.dll",
        "pkg/nested.zip",
        "pkg/output.mp4",
        "pkg/db.sqlite3",
    ],
)
def test_source_or_wheel_contamination(name):
    with pytest.raises(ValueError):
        build.check_member(name, b"test")


def test_project_build_path_forbidden():
    with pytest.raises(ValueError, match="build path"):
        build.check_member("pkg/module.py", str(ROOT).encode())


@pytest.mark.parametrize("case", ["valid", "extra", "swap", "cycle", "repack", "wrong_commit"])
def test_frozen_five_artifacts(tmp_path, case):
    import json

    import ci_package_gate as gate
    import ci_simulation
    from seedance_maintenance import bootstrap as b

    folder = tmp_path / "frozen"
    folder.mkdir()
    files = {}
    for name in (
        "seedance-maintenance-9.9.9-win_amd64.zip",
        "zhenzhen_seedancevideo_mcp-9.9.9-py3-none-any.whl",
        "zhenzhen_seedancevideo_mcp-9.9.9.tar.gz",
    ):
        (folder / name).write_bytes(name.encode())
        files[name] = app.pin(name.encode())
    sums = "".join(row["sha256"] + "  " + name + "\n" for name, row in files.items()).encode()
    (folder / b.SUMS).write_bytes(sums)
    files[b.SUMS] = app.pin(sums)
    proof = ci_simulation.simulated_proof(b.REPO, "v9.9.9", "a" * 40, files, "c" * 64)
    if case == "cycle":
        assert isinstance(proof["files"], dict)
        proof["files"][b.PROOF] = app.pin(b"cycle")
    (folder / b.PROOF).write_text(json.dumps(proof))
    if case == "extra":
        (folder / "personal.zip").write_bytes(b"extra")
    if case == "swap":
        next(folder.glob("*.zip")).write_bytes(b"replacement")
    if case == "wrong_commit":
        proof["sha"] = "d" * 40
    if case == "repack":
        next(folder.glob("*.zip")).rename(folder / "personal.zip")
    if case == "valid":
        assert len(gate.snapshot(folder, proof)) == 5
    else:
        with pytest.raises(ValueError):
            gate.snapshot(folder, proof)


@pytest.mark.parametrize(
    "name", ["CON.txt", "a:b", "x. ", "a//b", "../c", "COM1.txt", "bundle.zip"]
)
def test_nested_invalid_member_refuses_before_write(tmp_path, name):
    raw = io.BytesIO()
    with ZipFile(raw, "w") as arc:
        arc.writestr("before", b"not extracted")
        arc.writestr(name, b"invalid")
    target = tmp_path / "private"
    target.mkdir()
    with pytest.raises(EvidenceError):
        app.scan(raw.getvalue(), root=target)
    assert not any(target.iterdir())


def test_member_first_trust_rejects_before_any_network(tmp_path):
    result = powershell(
        tmp_path,
        r"""
$src=[IO.File]::ReadAllText($env:ENTRY)
$src=$src.Replace('$req=[Net.HttpWebRequest]::CreateHttp($uri)',"throw 'NETWORK'")
$entry=[scriptblock]::Create($src)
$path=Join-Path $env:FIX 'notice.json'
[IO.File]::WriteAllText($path,'{"sha256":"self"}')
foreach ($pin in 'self',('b'*64)) {
    try { & $entry $env:FIX $pin v9.9.9 ('a'*40) -Prepare -Kit $env:OUT;throw 'ACCEPTED' }
    catch { if ($_.Exception.Message -notin 'INPUT','UNTRUSTED_NOTICE') {throw} }
}
Write-Output 'REFUSED'
""",
    )
    assert result.returncode == 0 and b"REFUSED" in result.stdout
    assert not (tmp_path / "personal.zip").exists()


def sample_release():
    import json

    import ci_acceptance
    import ci_simulation
    from seedance_maintenance import bootstrap as b

    files = {
        name: app.pin(b"fixture")
        for name in (
            "seedance-maintenance-9.9.9-win_amd64.zip",
            "zhenzhen_seedancevideo_mcp-9.9.9.tar.gz",
            "zhenzhen_seedancevideo_mcp-9.9.9-py3-none-any.whl",
        )
    }
    sums = "".join(row["sha256"] + "  " + name + "\n" for name, row in files.items()).encode()
    files[b.SUMS] = app.pin(sums)
    proof = ci_simulation.simulated_proof(b.REPO, "v9.9.9", "a" * 40, files, "b" * 64)
    data = json.dumps(proof).encode()
    notice = ci_acceptance.notice(proof, app.pin(data), 42, "c" * 64)
    return data, sums, notice


@pytest.mark.parametrize("case", ["version", "truncated", "draft"])
def test_preparation_refuses_untrusted_release_before_output(tmp_path, case):
    import json

    data, _, notice = sample_release()
    if case == "draft":
        notice["status"] = "draft"
    if case == "version":
        notice["tag"] = "v9.9.8"
    raw = json.dumps(notice).encode()
    (tmp_path / "notice.json").write_bytes(raw)
    (tmp_path / "short").write_bytes(data[:-1])
    before = set(tmp_path.iterdir())
    command = (
        "$pin='"
        + app.pin(raw)["sha256"]
        + "';"
        + r"""
$source=[IO.File]::ReadAllText($env:ENTRY)
$source=$source.Replace('$req=[Net.HttpWebRequest]::CreateHttp($uri)',
    'return ,([IO.File]::ReadAllBytes((Join-Path $env:FIX "short")))')
try {
    & ([scriptblock]::Create($source)) $env:FIX $pin v9.9.9 ('a'*40) -Prepare -Kit $env:OUT
    throw 'ACCEPTED'
}
catch {Write-Output $_.Exception.Message}
"""
    )
    result = powershell(tmp_path, command)
    assert result.returncode == 0
    assert result.stdout.strip() == (b"FILE_DIGEST" if case == "truncated" else b"RELEASE")
    assert set(tmp_path.iterdir()) == before


@pytest.mark.parametrize("fault", ["missing", "other_repo", "substitute", "bad_proof", "no_anchor"])
def test_rehashed_personal_zip_cannot_authorize_its_contents(tmp_path, fault):
    import hashlib
    import json

    from seedance_maintenance import bootstrap as b

    data, sums, notice = sample_release()
    if fault == "other_repo":
        notice["repository"] = "other/repo"
    original = json.dumps(notice).encode()
    trusted = b.digest(original)
    kit = tmp_path / "personal.zip"
    with ZipFile(kit, "w") as z:
        z.writestr("notice.json", original)
        z.writestr(b.PROOF, b"other" if fault == "bad_proof" else data)
        z.writestr(b.SUMS, sums)
        z.writestr("seedance-maintenance-9.9.9-win_amd64.zip", b"swapped")
        if fault != "missing":
            z.writestr(app.RUNTIME, b"not a runtime")
    if fault == "no_anchor":
        trusted = hashlib.sha256(kit.read_bytes()).hexdigest()
    result = powershell(
        tmp_path,
        "& ([scriptblock]::Create([IO.File]::ReadAllText($env:ENTRY))) "
        f"$env:FIX '{trusted}' v9.9.9 ('a'*40) -VerifyOnly -Kit $env:OUT",
    )
    expected = {"missing": "KIT_COUNT", "other_repo": "IDENTITY", "no_anchor": "UNTRUSTED_NOTICE"}
    assert result.returncode and expected.get(fault, "FILE_DIGEST").encode() in result.stderr


def test_exclusive_extraction_and_exact_limits(tmp_path, monkeypatch):
    raw = io.BytesIO()
    with ZipFile(raw, "w") as z:
        z.writestr("file", b"12")
        z.writestr("last", b"34")
    monkeypatch.setattr(app, "LIMIT", 4)
    monkeypatch.setattr(app, "MAX_FILES", 2)
    monkeypatch.setattr(app, "MAX_FILE", 2)
    pins = app.scan(raw.getvalue())
    app.scan(raw.getvalue(), pins, tmp_path)
    with pytest.raises(FileExistsError):
        app.scan(raw.getvalue(), pins, tmp_path)
    assert (tmp_path / "file").read_bytes() == b"12"
    monkeypatch.setattr(app, "LIMIT", 3)
    with pytest.raises(EvidenceError):
        app.scan(raw.getvalue(), pins, tmp_path)


def test_verify_command_survives_new_session_and_relocation(tmp_path, monkeypatch):
    import hashlib
    import json

    monkeypatch.delenv("PSModulePath", raising=False)
    # Stand in for the previously validated release. Keep the actual ZIP writer,
    # reader, notice pin, preparation result and generated command.
    source = (ROOT / "scripts/application_bootstrap.ps1").read_text(encoding="utf8")
    start = source.index("$notice = Read-LocalJson")
    end = source.index("    if ($Prepare -or $VerifyOnly)", start)
    source = (
        source[:start]
        + r"""
if ($download) {
    foreach ($name in $kitItems[1..4]) { $contents[$name]=[Text.Encoding]::ASCII.GetBytes($name) }
}
if ($Kit) {
    $meta=@{platform='win_amd64'; bootstrap=@{sha256=$env:ENTRY_PIN}}
    $zip=[IO.MemoryStream]::new()
"""
        + source[end:]
    )
    entry = tmp_path / "member's offline entry.ps1"
    entry.write_bytes(source.encode())
    monkeypatch.setenv("ENTRY_PIN", hashlib.sha256(entry.read_bytes()).hexdigest())
    notice = tmp_path / "notice.json"
    notice.write_bytes(b"{}")
    pin = hashlib.sha256(notice.read_bytes()).hexdigest()
    prepare = f"""
$path=Join-Path $env:FIX "member's offline entry.ps1"
& {{
    $TrustedEntry=[scriptblock]::Create([IO.File]::ReadAllText($path))
    & $TrustedEntry $env:FIX '{pin}' v9.9.9 ('a'*40) -Prepare -Kit $env:OUT
}} | ConvertTo-Json -Compress
"""
    kit = tmp_path / "personal.zip"
    first = None
    for reuse in (False, True):
        assert kit.exists() == reuse
        prepared = powershell(tmp_path, prepare)
        assert not prepared.returncode, prepared.stderr
        result = json.loads(prepared.stdout)
        assert result["Platform"] == "win_amd64" and result["Tag"] == "v9.9.9"
        assert Path(result["Path"]) == kit
        assert result["SHA256"].lower() == hashlib.sha256(kit.read_bytes()).hexdigest()
        if not reuse:
            first = result
            notice.unlink()
        else:
            assert result == first

    moved = kit.rename(tmp_path / "member's kit.zip")
    command = result["Verify"]
    inputs = r"""
$answers=[Collections.Queue]::new()
$answers.Enqueue((Join-Path $env:FIX "member's offline entry.ps1"))
$answers.Enqueue((Join-Path $env:FIX "member's kit.zip"))
function Read-Host { $answers.Dequeue() }
"""
    for outer in ("", "$TrustedEntry={throw 'STALE'};"):
        checked = powershell(tmp_path, inputs + outer + command + " | ConvertTo-Json -Compress")
        assert not checked.returncode, checked.stderr
        assert json.loads(checked.stdout) == {**result, "Path": str(moved)}

    moved.write_bytes(b"changed")
    rejected = powershell(tmp_path, inputs + command)
    assert rejected.returncode and b"KIT_DIGEST" in rejected.stderr
    entry.write_bytes(b"throw 'REPLACEMENT_RAN'")
    rejected = powershell(tmp_path, inputs + command)
    assert rejected.returncode and b"ENTRY_DIGEST" in rejected.stderr
    assert b"REPLACEMENT_RAN" not in rejected.stderr
