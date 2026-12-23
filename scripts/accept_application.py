"""Maintainer-only handoff. Run in a disposable detached checkout at the A commit."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import ci_application as app
import ci_handoff as handoff
import ci_package_gate as gate
import release_control as release
from ci_platform import require


def retry(source, error):
    print(source, type(error).__name__, handoff.REASONS)
    reason = input("修复环境后输入上列原因之一以完整重测该场景，其他输入停止 ").strip()
    require(reason in handoff.REASONS, "Stopped")
    return reason


def check_guest():
    require(shutil.which("wsb"), "Windows Sandbox CLI required")
    identity = app.start_guest(
        "<Configuration><ClipboardRedirection>Disable</ClipboardRedirection></Configuration>"
    )
    try:
        raw = app.wsb(
            "exec",
            "--id",
            identity,
            "-r",
            "System",
            "-c",
            r"C:\Windows\System32\cmd.exe /d /c exit 0",
        )
        require(gate.verifier.strict(raw.encode())["ExitCode"] == 0, "Missing guest console")
    finally:
        app.stop_guest(identity)


def run(run_id, attempt, sha, output, interactive=False):
    require(type(attempt) is int and attempt == 1, "Only initial build attempts")
    require(not output.exists(), "Choose a new receipt")

    def git(*args):
        return subprocess.check_output(["git", *args]).decode().strip()

    require(
        Path.cwd().resolve() == Path(__file__).resolve().parents[1]
        and git("rev-parse", "HEAD") == sha
        and git("rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
        and not git("status", "--porcelain"),
        "Use a clean detached checkout",
    )
    check_guest()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = root / "frozen"
        _, _, files, proof, _ = release.receive(root, run_id, sha)
        report = app.candidate(
            folder, files[release.PROOF]["sha256"], sha, retry=retry if interactive else None
        )
        receipt = handoff.project(proof, gate.metadata(folder, proof), files, report)
        raw = handoff.encode(receipt)
    with output.open("x", encoding="utf8") as stream:
        stream.write(raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", type=int)
    parser.add_argument("attempt", type=int)
    parser.add_argument("sha")
    parser.add_argument("output", type=Path)
    parser.add_argument("--interactive", action="store_true")
    run(**vars(parser.parse_args()))
