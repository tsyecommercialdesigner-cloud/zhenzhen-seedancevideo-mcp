"""Build a Windows maintenance bundle from the independent lock, never from site-packages."""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

from ci_platform import require
from packaging.utils import parse_wheel_filename

PACKAGE = Path("maintenance")
DIST = "zhenzhen-seedance-maintenance"


def describe(data):
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def bundle(wheels, dest, version, *, application=None):
    lock = tomllib.loads((PACKAGE / "uv.lock").read_text())
    packages = {p["name"]: p for p in lock["package"]}
    # Use Windows marker evaluation for the active lock rather than including foreign wheels.
    from packaging.requirements import Requirement

    export = subprocess.check_output(
        [
            "uv",
            "export",
            "--project",
            str(PACKAGE),
            "--frozen",
            "--no-dev",
            "--no-emit-project",
            "--no-hashes",
            "--no-annotate",
            "--no-header",
        ],
        text=True,
    )
    required = {DIST}
    for line in export.splitlines():
        if not line.strip():
            continue
        req = Requirement(line)
        require(not req.url, "URL dependency")
        if not req.marker or req.marker.evaluate():
            required.add(req.name)
    matrix = (PACKAGE / "src/seedance_maintenance/matrix.json").read_bytes()
    require(json.loads(matrix)["target"] == version, "matrix mismatch")
    files = {"matrix.json": matrix}
    licenses = []
    for file in sorted(wheels.iterdir()):
        require(
            file.is_file() and not file.is_symlink() and file.suffix == ".whl", "unexpected file"
        )
        name, v, _, _ = parse_wheel_filename(file.name)
        require(
            name in required and str(v) == packages[name]["version"], "unlocked or duplicate wheel"
        )
        required.remove(name)
        data = file.read_bytes()
        if name != DIST:
            require(
                any(
                    w["hash"] == "sha256:" + describe(data)["sha256"]
                    and w["url"].endswith("/" + file.name)
                    for w in packages[name]["wheels"]
                ),
                "wheel digest",
            )
        with zipfile.ZipFile(file) as z:
            names = z.namelist()
            require(len(set(names)) == len(names), "duplicate members")
            for entry in names:
                require(
                    not entry.startswith("/")
                    and "\\" not in entry
                    and ":" not in entry
                    and ".." not in entry.split("/")
                    and Path(entry).name not in (".env", "credentials.json")
                    and not entry.endswith((".pem", ".key", ".pfx")),
                    "unsafe wheel",
                )
                if name == DIST:
                    require(
                        entry.startswith(
                            (
                                "seedance_maintenance/",
                                f"zhenzhen_seedance_maintenance-{version}.dist-info/",
                            )
                        ),
                        "extra files",
                    )
                if ".dist-info/" in entry and re.search(
                    r"(?i)/(license|copying|notice)[^/]*$", entry
                ):
                    licenses.append(entry + "\n" + z.read(entry).decode(errors="replace"))
            (metadata,) = [n for n in names if n.endswith(".dist-info/METADATA")]
            require(not re.search(rb"(?im)^Requires-Dist:.* @ ", z.read(metadata)), "URL metadata")
            if name == DIST:
                require(
                    z.read("seedance_maintenance/bootstrap.py")
                    == (PACKAGE / "src/seedance_maintenance/bootstrap.py").read_bytes(),
                    "bootstrap drift",
                )
                require(z.read("seedance_maintenance/matrix.json") == matrix, "wheel matrix")
        files["wheels/" + file.name] = data
    require(not required, "missing dependency")
    files["LICENSES.txt"] = "\n\n".join(licenses).encode()
    if application is not None:
        from build_application import payloads

        (tool,) = wheels.glob("zhenzhen_seedance_maintenance-*.whl")
        if application.get("runtime") is not None:
            from embedded_build import exclude_runtime

            for wheel in wheels.glob("*.whl"):
                with zipfile.ZipFile(wheel) as archive:
                    exclude_runtime(archive)
        files.update(payloads(tool=tool, version=version, **application))
    files["manifest.json"] = json.dumps(
        {k: describe(v) for k, v in files.items()}, sort_keys=True
    ).encode()
    if application is not None:
        require(
            len(files) < 200 and sum(map(len, files.values())) <= 150_000_000,
            "application layout budget",
        )
    with zipfile.ZipFile(dest, "x", zipfile.ZIP_DEFLATED) as z:
        for path, content in files.items():
            z.writestr(path, content)
    if application is not None:
        require(dest.stat().st_size <= 100_000_000, "application download budget")
    with zipfile.ZipFile(dest) as z:
        require(
            dest.stat().st_size <= 100_000_000
            and len(z.filelist) < 200
            and sum(i.file_size for i in z.filelist) <= 150_000_000,
            "ZIP budget",
        )
        require(all(z.read(k) == v for k, v in files.items()), "corrupt ZIP")
        if application is not None:
            from build_application import verify_build

            verify_build(z, application["service"], version, application["commit"], Path.cwd())


def build(folder, version, *, service=None, commit=None):
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        wheels = temp / "wheels"
        output = temp / "requirements.txt"
        subprocess.run(
            [
                "uv",
                "export",
                "--directory",
                "maintenance",
                "--locked",
                "--no-dev",
                "--no-emit-project",
                "-o",
                output,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--disable-pip-version-check",
                "--require-hashes",
                "--no-deps",
                "--only-binary=:all:",
                "-r",
                output,
                "-d",
                wheels,
            ],
            check=True,
        )
        subprocess.run(["uv", "build", "--wheel", "maintenance", "--out-dir", wheels], check=True)
        dest = folder / f"seedance-maintenance-{version}-win_amd64.zip"
        (wheels / ".gitignore").unlink(missing_ok=True)
        application = None
        if service is not None:
            from build_application import release_inputs

            application = release_inputs(temp / "inputs", service, commit)
        bundle(wheels, dest, version, application=application)
        return dest
