"""Read-only regression and package validation. Never imported by publishing jobs."""

import hashlib
import os
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from ci_docs import SECRET, check_document
from ci_evidence import Record, command
from ci_platform import require, sha
from release_control import SUMS, verify_assets, version_at


def run(*args, cwd=None, env=None):
    subprocess.run(list(args), cwd=cwd, env=env, check=True)


def secret_found(name, content):
    # Only these complete, already-redacted regression literals are expected.
    parameter = "?X-Tos-" + "Signature="
    synthetic = {
        "tests/fixtures/provider/user-supplied/query-completed.json": f'"https://.../output.mp4{parameter}..."',
        "tests/test_diagnostics.py": f'"https://example.com/video{parameter}private"',
    }
    if name in synthetic:
        content = content.replace(synthetic[name], "")
    return bool(SECRET.search(content))


def documents(root):
    check_document(root, "README.md")
    check_document(root, "MANUAL.md")
    names = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    for name in filter(None, names):
        path = root / name
        require(not path.is_symlink() and path.is_file(), "Unexpected tracked path")
        content = path.read_bytes()
        if b"\0" not in content and secret_found(name, content.decode("utf8", errors="replace")):
            raise ValueError(f"Potential secret in {name}")
    run(sys.executable, "scripts/check_manual.py", "MANUAL.md")


def inspect_packages(folder, version):
    stem = f"zhenzhen_seedancevideo_mcp-{version}"
    source = folder / f"{stem}.tar.gz"
    wheel = folder / f"{stem}-py3-none-any.whl"
    require({source, wheel} == set(folder.iterdir()), "Expected two packages")
    with tarfile.open(source) as archive:
        members = archive.getmembers()
        require(all(m.isfile() and m.name.startswith(stem + "/") for m in members), "Invalid sdist")
        info = archive.extractfile(f"{stem}/PKG-INFO")
        require(
            info is not None and f"Version: {version}" in info.read().decode().splitlines(),
            "Unexpected source version",
        )
        source_names = [m.name[len(stem) + 1 :] for m in members]
        expected = {
            "pyproject.toml",
            "uv.lock",
            "README.md",
            "MANUAL.md",
            ".python-version",
            ".env.example",
            "PKG-INFO",
        }
        require(
            expected <= set(source_names)
            and all(
                n in expected or n == ".gitignore" or n.startswith(("src/", "docs/"))
                for n in source_names
            ),
            "Unexpected source contents",
        )
    with zipfile.ZipFile(wheel) as archive:
        wheel_names = archive.namelist()
        metadata = archive.read(stem + ".dist-info/METADATA").decode().splitlines()
        require(f"Version: {version}" in metadata, "Unexpected wheel version")
        require(
            all(
                n.startswith(("zhenzhen_seedance_video/", stem + ".dist-info/"))
                for n in wheel_names
            ),
            "Unexpected wheel contents",
        )
        require(
            stem + ".dist-info/METADATA" in wheel_names
            and stem + ".dist-info/entry_points.txt" in wheel_names,
            "Missing metadata",
        )
    for names, prefix in [(source_names, "src/"), (wheel_names, "")]:
        require(len(names) == len(set(names)), "Duplicate package path")
        for entry in names:
            path = PurePosixPath(entry.lower())
            require(
                not path.is_absolute()
                and ".." not in path.parts
                and "\\" not in entry
                and not set(path.parts).intersection(
                    {".git", ".venv", "__pycache__", "credentials", "state", ".cache"}
                )
                and not any(p.startswith(".env") and p != ".env.example" for p in path.parts)
                and path.suffix not in {".key", ".pem", ".sqlite3", ".db", ".pyc", ".log", ".mp4"},
                "Private package path",
            )
        for module in ("__init__", "cli", "protocol_probe", "frontend"):
            require(f"{prefix}zhenzhen_seedance_video/{module}.py" in names, "Missing module")
    return [source, wheel]


def verify_install(folder, version):
    for package in inspect_packages(folder, version):
        with tempfile.TemporaryDirectory(prefix="release-install-") as tmp:
            home = Path(tmp)
            venv = home / "venv"
            python = venv / "Scripts/python.exe"
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.upper().startswith(
                    (
                        "ZHENZHEN_",
                        "GITHUB_",
                        "GH_",
                        "PYTHONPATH",
                        "VIRTUAL_ENV",
                        "UV_PROJECT_ENVIRONMENT",
                    )
                )
            }
            env.update(
                UV_CACHE_DIR=str(home / "empty-cache"),
                UV_LINK_MODE="copy",
                ZHENZHEN_SEEDANCE_API_KEY="release-probe-placeholder",
                ZHENZHEN_SEEDANCE_EXECUTION_MODE="local",
            )
            lock = home / "requirements.txt"
            subprocess.run(
                [
                    "uv",
                    "export",
                    "--frozen",
                    "--no-dev",
                    "--no-emit-project",
                    "--format",
                    "requirements-txt",
                    "--output-file",
                    str(lock),
                ],
                check=True,
                env=env,
                stdout=subprocess.DEVNULL,
            )
            run("uv", "venv", "--python", "3.12.14", str(venv), cwd=home, env=env)
            run(
                "uv",
                "pip",
                "install",
                "--python",
                str(python),
                "--require-hashes",
                "-r",
                str(lock),
                cwd=home,
                env=env,
            )
            run(
                "uv",
                "pip",
                "install",
                "--python",
                str(python),
                "--no-deps",
                str(package.resolve()),
                cwd=home,
                env=env,
            )
            run("uv", "pip", "check", "--python", str(python), cwd=home, env=env)
            run(
                str(python),
                "-I",
                "-c",
                "import sys,pathlib,zhenzhen_seedance_video as v; "
                "assert pathlib.Path(v.__file__).resolve().is_relative_to("
                "pathlib.Path(sys.prefix).resolve())",
                cwd=home,
                env=env,
            )
            cli = venv / "Scripts/zhenzhen-seedance-video.exe"
            actual = subprocess.check_output([str(cli), "--version"], cwd=home, env=env, text=True)
            require(actual.strip() == version, "Installed version mismatch")
            subprocess.run(
                [str(python), "-I", "-m", "zhenzhen_seedance_video.protocol_probe"],
                cwd=home,
                env=env,
                check=True,
                timeout=180,
            )


def build(folder, version):
    folder.mkdir()
    run("uv", "build", "--out-dir", str(folder))
    # uv may add its own output-directory marker. Never include it as an asset.
    (folder / ".gitignore").unlink(missing_ok=True)
    packages = list(inspect_packages(folder, version))
    from build_maintenance import build as build_tool

    packages.append(
        build_tool(
            folder,
            version,
            service=next(p for p in packages if p.suffix == ".whl"),
            commit=os.environ["MAIN_SHA"],
        )
    )
    (folder / SUMS).write_text(
        "".join(
            f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n" for file in packages
        ),
        encoding="ascii",
        newline="\n",
    )
    verify_assets(folder, version)


def audit_project(project):
    with tempfile.TemporaryDirectory() as tmp:
        requirements = Path(tmp) / "locked.txt"
        subprocess.run(
            [
                "uv",
                "export",
                "--project",
                project,
                "--frozen",
                "--no-emit-project",
                "--output-file",
                str(requirements),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        run(
            sys.executable,
            "-m",
            "pip_audit",
            "--cache-dir",
            str(Path(tmp) / "audit-cache"),
            "--strict",
            "--disable-pip",
            "--require-hashes",
            "-r",
            str(requirements),
        )


def audit():
    for project in (".", "maintenance"):
        audit_project(project)


def full(record, folder, version):
    for args in (
        ("uv", "lock", "--check"),
        ("uv", "lock", "--check", "--directory", "maintenance"),
        ("uv", "run", "--frozen", "ruff", "check", "."),
        ("uv", "run", "--frozen", "ruff", "format", "--check", "."),
        ("uv", "run", "--frozen", "pyright"),
    ):
        with record.step(" ".join(args)):
            run(*args)
    with record.step("documentation and secrets"):
        documents(Path.cwd())
    with record.step("dependency audit"):
        audit()
    with record.step("full regression"):
        import ci_check
        import coverage

        ci_check.ROOT = Path.cwd()
        cov = coverage.Coverage(
            source=["src", "maintenance/src"], data_file=str(folder.parent / ".coverage")
        )
        with cov.collect():
            code = ci_check.run_suite("release", record=record)
        cov.save()
        record.data["coverage_percent"] = cov.report()
        if code:
            raise subprocess.CalledProcessError(code, "full regression")
    with record.step("build distributions"):
        build(folder, version)


def main():
    env = os.environ
    target = sha(env["MAIN_SHA"])
    temp = Path(env["RUNNER_TEMP"])
    record = Record("release", "workflow_dispatch", "main", None, target)
    with record.persist(temp / "regression.json"):
        record.identify(int(env["REGRESSION_JOB"]))
        require(record.data["sha"] == target and version_at(".") == env["VERSION"], "Wrong target")
        record.data.update(
            scope="full", reason="explicit release", node=command("node", "--version")
        )
        import tomllib
        from importlib.metadata import version as installed

        for name, base in (("service", Path.cwd()), ("maintenance", Path("maintenance"))):
            meta = tomllib.loads((base / "pyproject.toml").read_text())
            require(
                meta["build-system"]["requires"] == ["hatchling==1.33.0"]
                and meta["project"]["version"] == env["VERSION"],
                "build metadata",
            )
            record.data[name] = dict(
                version=env["VERSION"],
                builder=meta["build-system"]["requires"],
                lock=hashlib.sha256(
                    (base / "uv.lock").read_bytes().replace(b"\r\n", b"\n")
                ).hexdigest(),
            )
        record.data["checkers"] = {
            k: installed(k) for k in ("ruff", "pyright", "pip", "pip-audit", "pytest", "coverage")
        }
        full(record, temp / "frozen", env["VERSION"])


if __name__ == "__main__":
    main()
