"""Public maintenance entry. Do not print raw subprocess errors or argv."""

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.ci_platform import require, sha
else:
    from .ci_platform import require, sha

from . import maintenance_release as source
from .toolchain import MATRIX, inspect_tool


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. See --help.\n")


def parser():
    p = Parser(prog="seedance-maintenance", allow_abbrev=False)
    p.add_argument("--version", action="version", version=MATRIX["target"])
    commands = p.add_subparsers(dest="mode", required=True)
    local = commands.add_parser("install", allow_abbrev=False)
    local.add_argument("--project-dir", type=Path, required=True)
    local.add_argument("--materials", type=Path, required=True)
    for name in ("tag", "expected-commit", "trusted-sha256"):
        local.add_argument("--" + name, required=True)
    for mode in (
        "package-verify",
        "package-doctor",
        "package-upgrade",
        "package-resume",
        "package-rollback",
    ):
        cmd_parser = commands.add_parser(mode, allow_abbrev=False)
        cmd_parser.add_argument("--project-dir", type=Path, required=True)
        if mode in ("package-resume", "package-rollback"):
            cmd_parser.add_argument("--manifest", type=Path, required=True)
        else:
            cmd_parser.add_argument("--materials", type=Path, required=True)
            for name in ("tag", "expected-commit", "trusted-sha256"):
                cmd_parser.add_argument("--" + name, required=True)
        if mode not in ("package-verify", "package-doctor"):
            cmd_parser.add_argument("--hosts-stopped", action="store_true", required=True)
    for cmd in ("doctor", "upgrade", "rollback"):
        c = commands.add_parser(cmd, allow_abbrev=False)
        c.add_argument("--project-dir", type=Path, required=True)
        for flag in ("uvx", "target-uv", "restore-uv"):
            c.add_argument("--" + flag)
        if cmd != "doctor":
            for flag in ("state-dir", "output-dir", "bundle"):
                c.add_argument("--" + flag, type=Path, required=True)
            c.add_argument("--bundle-sha256", required=True)
            c.add_argument("--hosts-stopped", action="store_true", required=True)
        if cmd == "upgrade":
            c.add_argument("--notice", type=Path, required=True)
            c.add_argument("--trusted-sha256", required=True)
            c.add_argument("--proof-sha256", required=True)
            c.add_argument("--proof-size", required=True, type=int)
        if cmd == "rollback":
            c.add_argument("--manifest", type=Path, required=True)
        else:
            c.add_argument("--tag", required=True)
            c.add_argument("--expected-commit", required=True)
    return p


def _record_info(folder, root, identity, current):
    from . import maintenance_state as state
    from . import recovery

    manifest = state.absolute(folder / "manifest.json")
    # Private tool directories also use UUIDs, but have no backup metadata.
    if not manifest.is_file() and not any(
        (folder / name).exists() for name in ("seal", "files", "progress")
    ):
        return None, False
    record = state.read_sealed(manifest)
    if record["root"] != str(root) or record["instance"] != identity:
        return None, False
    if not recovery.current_manifest(record):
        return dict(id=folder.name, phase="unknown", action="use original tool"), False

    try:
        phase = recovery.phase(folder)
        require(phase in ("switching", "installed", "verified", "restoring", "restored"), "phase")
        if current not in (record["before"], record["after"]):
            action = "revision mismatch"
        elif phase == "restored":
            action = "verify restored state"
        else:
            action = "verify backup and data before explicit rollback"
    except Exception:
        # Only a sealed, matching record may be identified without a valid journal.
        return dict(id=folder.name, phase="unknown", action="inspect incomplete record"), True
    return dict(id=folder.name, phase=phase, action=action), False


def recovery_info(root, current):
    """Read only authenticated metadata. Snapshot checks belong to rollback."""
    from . import maintenance_state as state

    result = []
    incomplete = False
    try:
        identity = state.absolute(root / ".git").stat().st_ino
        home = state.absolute(state.home())
        for folder in home.iterdir() if home.exists() else ():
            if len(folder.name) != 32 or set(folder.name) - set("0123456789abcdef"):
                continue
            try:
                row, partial = _record_info(folder, root, identity, current)
            except Exception:
                # An unreadable record must not hide later records or expose untrusted IDs.
                incomplete = True
                continue
            if row is not None:
                result.append(row)
            incomplete = incomplete or partial
    except Exception:
        incomplete = True
    result.sort(key=lambda row: row["id"])
    if incomplete:
        return dict(records=result, status="unknown", action="inspect private records")
    return dict(records=result, status="metadata only")


def main():
    args = parser().parse_args()
    try:
        require(
            sys.platform == "win32"
            and platform.machine().upper() == "AMD64"
            and (
                sys.version_info[:3] == (3, 12, 14)
                or (
                    (args.mode == "install" or args.mode.startswith("package-"))
                    and sys.version_info[:3] == (3, 14, 11)
                )
            ),
            "unsupported interpreter",
        )
        from . import maintenance_state as state

        root = args.project_dir
        if args.mode.startswith("package-"):
            from . import package_install, package_transfer
            from .bootstrap import EvidenceError

            try:
                if args.mode in ("package-resume", "package-rollback"):
                    record = package_transfer.execute(
                        root, manifest=args.manifest, rollback=args.mode == "package-rollback"
                    )
                else:
                    require(
                        args.tag == "v" + MATRIX["target"] and sha(args.expected_commit), "target"
                    )
                    require(not package_install.state.overlap(root, args.materials), "materials")
                    verified = package_install.official(
                        args.materials, args.tag, args.expected_commit, args.trusted_sha256
                    )
                    if args.mode == "package-verify":
                        print(json.dumps({"result": "MATERIALS_OK"}))
                        return 0
                    if args.mode == "package-doctor":
                        record = package_transfer.doctor(root, verified[2])
                        print(json.dumps(record))
                        return 1 if record["blockers"] else 0
                    record = package_transfer.execute(root, verified=verified)
                print(json.dumps(record))
                return 0
            except EvidenceError as error:
                print(str(error), "action=verify-original-materials-or-manifest", file=sys.stderr)
                return 1
        if args.mode == "install":
            from . import package_install

            require(args.tag == "v" + MATRIX["target"] and sha(args.expected_commit), "target")
            require(not package_install.state.overlap(root, args.materials), "materials")
            try:
                verified = package_install.official(
                    args.materials, args.tag, args.expected_commit, args.trusted_sha256
                )
            except Exception:
                print("MATERIALS_INVALID action=reacquire-verified-kit", file=sys.stderr)
                return 1
            record = package_install.install(*verified[:3], root, *verified[3:])
            print(json.dumps({"result": "INSTALL_OK", **record}))
            return 0
        require(root.is_absolute() and (root / ".git").is_dir(), "installation")
        if args.mode != "rollback":
            require(args.tag == "v" + MATRIX["target"] and sha(args.expected_commit), "target")
        reports = [
            inspect_tool(role, value)
            for role, value in (
                ("launcher", args.uvx),
                ("target", args.target_uv),
                ("restore", args.restore_uv),
            )
        ]
        valid = all(r["status"] == "pass" for r in reports)
        if args.mode == "doctor" or not valid:
            current = source.git(root, "rev-parse", "HEAD")
            version = source.version(root, current)
            try:
                row = source.historical(version, current)
                supported = source.origin(root) and source.local_tag_matches(root, row)
            except ValueError:
                supported = False
            history = state.inspect_history()
            valid = valid and history["status"] in ("observed", "no_database")
            done = current == getattr(args, "expected_commit", None) and version == MATRIX["target"]
            print(
                json.dumps(
                    dict(
                        history=history,
                        tools=reports,
                        maintenance=MATRIX["target"],
                        python=platform.python_version(),
                        platform=MATRIX["platform"],
                        restore_version=version if supported else None,
                        python_path=sys.executable,
                        next_step=history["action"]
                        if history["status"] in ("pending_admission", "unknown")
                        else "already installed"
                        if done
                        else "upgrade preflight"
                        if valid and supported
                        else "verify source and portable tools",
                        current=current,
                        version=version,
                        supported_source=supported,
                        recovery=recovery_info(root, current),
                        lock_check="unknown",
                        release="unverified",
                        host="unverified",
                        provider="unverified",
                    )
                )
            )
            return 0 if args.mode == "doctor" and valid and (supported or done) else 1
        from .maintenance import execute_cli

        return execute_cli(args, reports)
    except Exception as exc:
        from . import maintenance_state as state

        print(
            f"{args.mode.upper()}_FAILED reason={state.reason(exc)} step=1 "
            "current=unknown backup=none "
            "restart=no action=check-installation-and-tools",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
