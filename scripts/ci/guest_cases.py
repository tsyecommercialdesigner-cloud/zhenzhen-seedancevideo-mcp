"""Test-only offline faults. Imported only by the Sandbox observer."""

import io
import json
import re
import runpy
import sys
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from seedance_maintenance import application as app
from seedance_maintenance import application_source, bootstrap, package_install, package_transfer


def reject(name, operation, reason):
    try:
        operation()
    except Exception as error:
        if str(error) != reason:
            raise
        print("REJECTED_" + name)
        return 1
    raise AssertionError("accepted")


def negative(case, root, folder, tag, commit, pin):
    def verify(sha=commit):
        return package_install.official(folder, tag, sha, pin)

    archive = next(folder.glob("seedance-maintenance-*.zip"))
    if case == "batch":
        wrong = ("f" if commit[0] != "f" else "a") + commit[1:]
        return reject(case, lambda: verify(wrong), "EVIDENCE_MISMATCH")
    if case == "corrupt":
        with archive.open("r+b") as stream:
            stream.write(b"invalid")
        return reject(case, verify, "EVIDENCE_MISMATCH")
    verified = verify()
    if len(verified) != 4:
        raise AssertionError("expected application-v2")
    raw, trusted, meta, runtime = verified
    if case == "unsafe":
        with ZipFile(io.BytesIO(raw)) as z:
            buffer = io.BytesIO(z.read("service.zip"))
        with ZipFile(buffer, "a") as z:
            z.writestr("../outside.txt", "invalid")
        return reject(case, lambda: app.scan(buffer.getvalue()), "PAYLOAD_PATH")
    if case == "legacy":
        old = runpy.run_path(str(Path(__file__).with_name("original.py")))
        return reject(
            case,
            lambda: old["unpack"](
                raw, bootstrap.strict((folder / bootstrap.PROOF).read_bytes()), root
            ),
            "ARCHIVE_PATH",
        )

    def install():
        return package_install.install(raw, trusted, meta, root, runtime)

    if case == "lock":
        with package_install.StableLock(package_transfer.shared_root() / "runtime", "startup.lock"):
            return reject(case, install, "LOCK_BUSY")
    if case == "space":
        from types import SimpleNamespace

        with patch.object(
            package_install.shutil, "disk_usage", return_value=SimpleNamespace(free=0)
        ):
            return reject(case, install, "SPACE")
    raise ValueError("case")


def seed(root, verified):
    """A predecessor-shaped fixture, never added to the distributable matrix."""
    raw, pin, meta, runtime = verified
    before = next(
        row["source"]
        for row in meta["paths"]
        if row["source"]["kind"] == "git" and row["source"]["version"] == "0.1.3"
    )
    root.mkdir()
    image = root / "app"
    app.expand(raw, pin, image, "service", meta["commit"], runtime)
    files = meta["files"]
    version = before["version"]
    for key in files["service"]:
        if key == "application.id":
            updated = f"application-v2 service {version} {before['sha']}\n".encode()
        elif "zhenzhen_seedancevideo_mcp-" in key and key.endswith(".dist-info/METADATA"):
            updated = re.sub(
                rb"(?m)^Version: [^\r\n]+",
                b"Version: " + version.encode(),
                (image / key).read_bytes(),
            )
        else:
            continue
        (image / key).write_bytes(updated)
        files["service"][key] = app.pin(updated)
    receipt = json.dumps(
        dict(format=app.V2, version=version, commit=before["sha"], files=files)
    ).encode()
    (root / "application.json").write_bytes(receipt)
    (root.parent / "synthetic.pin").write_text(app.pin(receipt)["sha256"])
    (root.parent / "Output").mkdir()
    (root.parent / "Output/test.mp4").write_bytes(b"synthetic")
    (root / ".env").write_text(
        "ZHENZHEN_SEEDANCE_EXECUTION_MODE=local\n"
        "ZHENZHEN_SEEDANCE_API_KEY=placeholder\nZHENZHEN_SEEDANCE_OUTPUT_DIR=C:\\Output\n"
    )
    print("SEEDED")


def synthetic_route(meta, source):
    # Only the test predecessor is added. The normal route and ancestry checks still run.
    from seedance_maintenance.application_routes import route

    original = next(
        r
        for r in meta["paths"]
        if r["source"]["kind"] == "git" and r["source"]["version"] == "0.1.3"
    )
    previous = dict(original["source"], kind="package", digest=Path("C:/synthetic.pin").read_text())
    return route(dict(meta, paths=[dict(original, source=previous, restore=previous)]), source)


def simulate(stage, root, folder, tag, commit, pin):
    t = package_transfer
    manifest_file = root.parent / "backup.id"

    def checked():
        return package_install.official(folder, tag, commit, pin)

    if stage == "seed":
        seed(root, checked())
        return 0
    application_source.route = synthetic_route
    if stage == "doctor":
        result = t.doctor(root, checked()[2])
        if result["blockers"] or result["action"] != "package-upgrade":
            raise AssertionError("doctor")
        print("package-upgrade")
        return 0
    if stage in ("upgrade", "resume"):
        verified = checked()
        if stage == "resume":
            rename = Path.rename

            def stop_before_publish(self, target):
                if self.name == "new" and target == root:
                    raise InterruptedError("test interruption")
                return rename(self, target)

            with patch.object(Path, "rename", stop_before_publish):
                try:
                    t.execute(root, verified=verified)
                except bootstrap.EvidenceError as exc:
                    if not isinstance(exc.__cause__, InterruptedError) or root.exists():
                        raise
                    ident = (t.shared_root() / "runtime/package.pending").read_text("ascii")
                    manifest_file.write_text(ident)
                    print(json.dumps(dict(backup=ident, result="INTERRUPTED")))
                    return 1
            raise AssertionError("no interruption")
        result = t.execute(root, verified=verified)
        manifest_file.write_text(result["backup"])
    else:
        ident = manifest_file.read_text()
        manifest = t.state.home() / ident / "manifest.json"
        if stage == "new-data":
            newer = root.parent / "Output/after.mp4"
            newer.write_bytes(b"new")
            identity = root.stat().st_ino
            try:
                t.execute(root, manifest=manifest, rollback=True)
            except bootstrap.EvidenceError as exc:
                if (
                    str(exc.__cause__) != "NEW_OR_CHANGED_DATA"
                    or newer.read_bytes() != b"new"
                    or root.stat().st_ino != identity
                ):
                    raise
                print("PROTECTED")
                return 1
            raise AssertionError("changed output was replaced")
        result = t.execute(root, manifest=manifest, rollback=stage == "rollback")
        if result["backup"] != ident:
            raise AssertionError("wrong backup")
        if stage == "continued":
            current = root.stat().st_ino
            if t.execute(root, manifest=manifest) != result or root.stat().st_ino != current:
                raise AssertionError("repeat changed instance")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    case, project, materials, tag, commit, pin = sys.argv[1:]
    root = Path(project)
    if case in ("seed", "doctor", "upgrade", "rollback", "resume", "continued", "new-data"):
        sys.exit(simulate(case, root, Path(materials), tag, commit, pin))
    code = negative(case, root, Path(materials), tag, commit, pin)
    if root.exists() or (root.parent / "outside.txt").exists():
        raise AssertionError("unexpected write")
    sys.exit(code)
