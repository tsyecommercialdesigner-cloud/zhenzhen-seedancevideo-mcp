"""Common Windows validation entry. Local results never authorize publication."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from ci_backfill import release_identity
from ci_docs import check_document, scope
from ci_suite import LAYERS, Suite

ROOT = Path(__file__).resolve().parents[1]


def run_suite(tier, *, docs=False, record=None, junit=None):
    suite = Suite(tier, docs=docs)
    # A caller's local selection must not turn a complete run into a partial one.
    for name in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        os.environ.pop(name, None)
    temp_root = ROOT / ".cache" / "four-tier-ci"
    temp_root.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=temp_root, prefix="pytest-") as temp:
        code = pytest.main(
            [
                "-c",
                str(ROOT / "pyproject.toml"),
                "-q",
                *([f"--junitxml={junit}"] if junit else []),
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "--basetemp",
                str(Path(temp) / "state"),
                str(ROOT / "tests"),
            ],
            plugins=[suite],
        )
    if junit and os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            print(f"{tier} / {'documentation' if suite.docs else 'regular'}", file=summary)
            for group in sorted(LAYERS[tier]):
                print(f"- {group}: {suite.summary().get(group)}", file=summary)
    if record:
        if docs and not suite.docs:
            record.data.update(
                scope="regular",
                reason="missing documentation category",
                omitted=sorted(LAYERS["release"] - LAYERS[tier]),
            )
        record.data.update(counts=suite.summary(), scenarios=sorted(suite.covered))
    print(
        json.dumps(
            {
                "tier": tier,
                "docs": suite.docs,
                "counts": suite.summary(),
                "coverage": sorted(suite.covered),
                "errors": suite.errors[:10],
                "exit_code": int(code),
            },
            sort_keys=True,
        )
    )
    return int(code)


def branch_check(tier, base, target, *, lookup_dev=None, record=None, associated=True, junit=None):
    from installer_release import check_changes, check_record

    if (ROOT / ".git").exists() and all(len(ref) == 40 for ref in (base, target)):
        check_changes(
            subprocess.check_output(
                [
                    "git",
                    "diff",
                    "--name-status",
                    "--no-renames",
                    base,
                    target,
                    "--",
                    "MANUAL.md",
                    "releases/verification/",
                ],
                cwd=ROOT,
                text=True,
            )
        )

    directory = ROOT / "releases/verification"
    if directory.exists():
        for folder in directory.iterdir():
            check_record(folder)
    ready = (ROOT / "scripts/check_manual.py").is_file()
    paths, reason = scope(tier, base, target, validator_ready=ready, source_verified=associated)
    if paths:
        from ci_docs import safe_text_diff

        subprocess.run(["git", "diff", "--check", base, target], check=True)
        for name in paths:
            check_document(ROOT, name)

        if not safe_text_diff(base, target, paths):
            paths, reason = [], "executable example or uncertain semantics"
    if "MANUAL.md" in paths and release_identity(base, target, lookup_dev=lookup_dev) is False:
        paths, reason = [], "unverified release ancestry"
    print(f"Scope: {tier} / {reason}. Release facts require Agent and maintainer review.")
    if record:
        record.data.update(
            scope="documentation" if paths else "regular",
            reason=reason,
            omitted=sorted(LAYERS["release"] - LAYERS[tier])
            + (["non-documentation cases"] if paths else []),
        )
    # The manual validator also checks README navigation on the documentation path.
    required = bool(paths)
    if not paths:
        try:
            changes = subprocess.check_output(
                ["git", "diff", "--name-only", "--no-renames", "-z", base, target, "--"],
                stderr=subprocess.PIPE,
            )
            required = not changes or any(
                path in (b"README.md", b"scripts/hooks/guard_manual_write.py")
                or path.startswith(
                    (
                        b"MANUAL.md",
                        b".local/manuals/",
                        b"maintenance/",
                        b"openspec/specs/manual-writing/",
                        b"openspec/specs/engineering-practices/",
                        b"scripts/check_manual",
                        b"scripts/upgrade.ps1",
                        b"scripts/rollback.ps1",
                        b"scripts/verify_upgrade.py",
                        b"scripts/smoke.py",
                        b"scripts/maintenance",
                        b"scripts/ci_docs",
                        b"pyproject.toml",
                        b"uv.lock",
                        b".env.example",
                        b"docs/configuration.env.example",
                    )
                )
                for path in changes.split(b"\0")
            )
        except (OSError, subprocess.SubprocessError):
            required = True
    token = os.environ.pop("GH_TOKEN", None)
    try:
        options = {}
        if record:
            options["record"] = record
        if junit:
            options["junit"] = junit
        code = run_suite(tier, docs=bool(paths), **options)
    finally:
        if token is not None:
            os.environ["GH_TOKEN"] = token
    if record:
        record.data["tests_exit"] = code
        record.data["manual_required"] = required
    if required:
        manual = subprocess.run(
            [sys.executable, str(ROOT / "scripts/check_manual.py"), "MANUAL.md"]
        )
        if record:
            record.data["manual_exit"] = manual.returncode
        return code or manual.returncode
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tier", choices=sorted(LAYERS))
    parser.add_argument("--junit")
    parser.add_argument("--base", help="full comparison SHA for the checked-out branch")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.base and args.tier != "release":
        import re

        if not re.fullmatch("(?:[0-9a-f]{40}|[0-9a-f]{64})", args.base):
            parser.error("expected full SHA")
        target = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        if args.tier == "main" and os.environ.get("GITHUB_ACTIONS") == "true":
            from types import SimpleNamespace

            from quality_gate import capture

            record = SimpleNamespace(data={})
            code = branch_check(args.tier, args.base, target, junit=args.junit, record=record)
            if not code:
                capture(record.data, target)
            return code
        return branch_check(args.tier, args.base, target, junit=args.junit)
    return run_suite(args.tier, junit=args.junit)


if __name__ == "__main__":
    raise SystemExit(main())
