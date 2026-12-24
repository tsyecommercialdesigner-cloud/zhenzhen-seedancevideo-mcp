"""Local fixtures only. Never dispatch a workflow or run a downloaded executable."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_acceptance
import ci_handoff
import installer_release as setup
from ci_simulation import simulated_proof
from test_ci_package_gate import metadata

pytestmark = pytest.mark.component


@pytest.fixture
def frozen(tmp_path):
    folder = tmp_path / "frozen"
    folder.mkdir()
    return folder


def batch(root, version="0.1.5"):
    assets = {}
    for name in (
        f"seedance-maintenance-{version}-win_amd64.zip",
        f"zhenzhen_seedancevideo_mcp-{version}.tar.gz",
        f"zhenzhen_seedancevideo_mcp-{version}-py3-none-any.whl",
        "SHA256SUMS.txt",
    ):
        raw = name.encode()
        (root / name).write_bytes(raw)
        assets[name] = setup.pin(raw)
    p = simulated_proof(setup.REPO, "v" + version, "a" * 40, assets, "b" * 64)
    raw = json.dumps(p).encode()
    (root / setup.PROOF).write_bytes(raw)
    return p, ci_acceptance.notice(p, setup.pin(raw), 18, "e" * 64)


def activate(monkeypatch, frozen):
    monkeypatch.setattr(setup, "enabled", lambda version: version == "1.2.3")
    p, n = batch(frozen, "1.2.3")
    exe = frozen / setup.name(p["version"])
    exe.write_bytes(b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0d\x86")
    return p, n, exe


@pytest.mark.parametrize("fault", ["missing", "extra", "platform", "wrong-name", "valid"])
def test_exact_set(frozen, monkeypatch, fault):
    p, n, exe = activate(monkeypatch, frozen)
    inner = n["assets"]
    if fault == "valid":
        files = setup.outer(frozen, p, inner)
        assert len(files) == 6 and len(inner) == 5
        meta = metadata(p["version"], p["sha"])
        receipt = ci_handoff.expected(p, meta, files, {})
        ci_handoff.validate(receipt, p, meta, files)
        exe.write_bytes(exe.read_bytes() + b"changed")
        with pytest.raises(ValueError):
            ci_handoff.validate(receipt, p, meta, setup.outer(frozen, p, inner))
        return
    if fault == "missing":
        exe.unlink()
    if fault == "extra":
        (frozen / "other").touch()
    if fault == "platform":
        exe.write_bytes(b"MZ")
    if fault == "wrong-name":
        exe.rename(frozen / "different.exe")
    with pytest.raises(ValueError):
        setup.outer(frozen, p, inner)


def test_previous_release_unchanged(frozen):
    p, n = batch(frozen)
    assert setup.outer(frozen, p, n["assets"]) == n["assets"]
    (frozen / setup.name("0.1.5")).touch()
    with pytest.raises(ValueError):
        setup.outer(frozen, p, n["assets"])


@pytest.mark.parametrize(
    "fault",
    [
        "valid",
        "notice",
        "run",
        "attempt",
        "extra",
        "proof",
        "revoked",
        "wrong-folder",
        "jobs",
        "approvals",
    ],
)
def test_static_materials(frozen, monkeypatch, fault):
    p, n, _ = activate(monkeypatch, frozen)
    files = setup.outer(frozen, p, n["assets"])
    raw = json.dumps(n, sort_keys=True).encode()
    idx: dict[str, object] = dict(setup.public_index(n, raw, files, int(p["run_id"]) + 1))
    path = frozen / ("v2" if fault == "wrong-folder" else p["tag"])
    path.mkdir()
    if fault in ("jobs", "approvals"):
        n[fault] = {}
        raw = json.dumps(n).encode()
        idx["notice"] = setup.pin(raw)
    if fault == "notice":
        raw += b" "
    if fault == "run":
        idx["publish_run"] = p["run_id"]
    if fault == "attempt":
        idx["attempt"] = 2
    if fault == "extra":
        (path / "sidecar").touch()
    if fault == "proof":
        idx["proof"] = {}
    if fault == "revoked":
        idx["status"] = "revoked"
    (path / "notice.json").write_bytes(raw)
    (path / "index.json").write_text(json.dumps(idx))
    if fault == "valid":
        setup.check_record(path)
    else:
        with pytest.raises(ValueError):
            setup.check_record(path)


def test_candidate_only(frozen, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "maintenance/src"))
    import ci_application

    p, n, exe = activate(monkeypatch, frozen)
    files = setup.outer(frozen, p, n["assets"])
    n["release_id"] = 1
    raw = json.dumps(n).encode()
    (frozen / "notice.json").write_bytes(raw)

    def stop(*args):
        raise ValueError("no guest")

    monkeypatch.setattr(ci_application, "start_guest", stop)
    with pytest.raises(ValueError, match="no guest"):
        ci_application.prepare(frozen, files, p, setup.pin(raw)["sha256"])
    idx = json.loads((frozen / "frozen/index.json").read_bytes())
    assert idx["status"] == "candidate" and idx["publish_run"] == 0
    assert idx["launcher"] == files[exe.name] and idx["notice"] == setup.pin(raw)
    assert (frozen / "frozen" / exe.name).read_bytes() == exe.read_bytes()
    assert not (frozen / "online/setup.exe").exists()
    with pytest.raises(ValueError):
        setup.public_index(n, raw, files, idx["publish_run"])


def test_append_or_withdraw_pair():
    pair = "A\treleases/verification/v1.2.3/index.json\nA\treleases/verification/v1.2.3/notice.json"
    setup.check_changes(pair)
    setup.check_changes(pair.replace("A", "D"))
    for wrong in (
        pair.replace("A", "M"),
        pair.splitlines()[0],
        pair + "\nM\tMANUAL.md",
        pair.replace("v1.", "v2.", 1),
    ):
        with pytest.raises(ValueError):
            setup.check_changes(wrong)


@pytest.mark.parametrize(
    "wrong",
    [
        "valid",
        "pending",
        "version",
        "link",
        "menu",
        "rollback",
        "digest",
        "topic",
        "extra",
        "script",
    ],
)
def test_member_guide(wrong):
    from check_manual import check_installer

    path = Path(__file__).resolve().parents[1] / "docs/windows-installer-member.md"
    raw = path.read_text(encoding="utf8")
    text = raw.replace("{version}", "1.2.3").replace("{sha256}", "a" * 64)
    if wrong == "valid":
        check_installer(text, "1.2.3", "a" * 64)
    elif wrong == "pending":
        check_installer(text.replace("a" * 64, "待确认"), "1.2.3")
    else:
        old, new = {
            "version": ("1.2.3", "1.2.2"),
            "link": ("github.com", "example.org"),
            "menu": ("5 回滚", "5 重置"),
            "rollback": ("迁入完整包 | Git v0.1.3", "迁入完整包 | Git v0.1.2"),
            "digest": ("a" * 64, "b" * 64),
            "topic": ("## 3. 配置", "## 3. 遗漏"),
            "extra": ("只下载这一个文件", "另取 notice.json"),
            "script": ("启动前用", "运行 setup.ps1 后用"),
        }[wrong]
        with pytest.raises(ValueError):
            check_installer(text.replace(old, new), "1.2.3", "a" * 64)


@pytest.mark.parametrize("stage", ["install", "upgrade", "continued", "rollback"])
def test_exe_guest_requires_menu(stage, monkeypatch, frozen):
    import ci_package_gate as gate
    from test_ci_package_gate import sample

    proof, _, _ = activate(monkeypatch, frozen)
    files = {setup.name("1.2.3"): {"sha256": "a" * 64}}
    meta = metadata("1.2.3", proof["sha"])
    report = sample(proof, files)
    steps = [step for row in report["rows"] for step in row["steps"]]
    for item in steps:
        if item["stage"] in ("install", "upgrade", "continued", "rollback"):
            item["command"] = "setup.exe " + item["stage"]
    assert gate.validate(proof, meta, files, report)
    next(s for s in steps if s["stage"] == stage)["command"] = "python.exe " + stage
    with pytest.raises(ValueError, match="Mixed guest"):
        gate.validate(proof, meta, files, report)


def test_menu_upgrade_requires_both_observations(tmp_path):
    import ci_application

    folder = tmp_path / "upgrade"
    folder.mkdir()
    (folder / "root.log").write_text("started\n")
    with pytest.raises(ValueError, match="Missing process observation"):
        ci_application.observations(tmp_path, "upgrade", menu=True)
    (folder / "preflight.log").write_text("started\n")
    assert ci_application.observations(tmp_path, "upgrade", menu=True)["processes"] == 2
    with pytest.raises(ValueError):
        ci_application.observations(tmp_path, "upgrade")
