"""Project payloads for member-side assembly. Never include the interpreter."""

import email
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZipFile

import application_inputs as inputs
import build_application as legacy
from ci_platform import require
from seedance_maintenance import application as app

HERE = Path(__file__).resolve().parent
ROLES = {"service": "zhenzhen_seedancevideo_mcp", "tool": "zhenzhen_seedance_maintenance"}
PYTHON = app.OFFICIAL["version"]


def role_lock(role):
    path = HERE / "embedded" / (role + ".lock.json")
    data = json.loads(path.read_bytes())
    require(
        data["role"] == role
        and data["python"] == PYTHON
        and data["platform"] == "win_amd64"
        and data["abi"] == "cp314",
        "wrong target",
    )
    return data["wheels"], app.lock_hash(role, data["wheels"])


def check_locks(meta, root):
    for role in ROLES:
        wheels, lock = role_lock(role)
        require(
            meta["inputs"][role] == wheels and meta["identities"][role]["embedded_lock"] == lock,
            "wrong embedded lock",
        )
        require(
            meta["identities"][role]["lock"]
            == inputs.digest(root / ("maintenance/uv.lock" if role == "tool" else "uv.lock")),
            "wrong Git lock",
        )


def build_role(role, folder, stage, version):
    from packaging.requirements import Requirement
    from packaging.tags import compatible_tags, cpython_tags
    from packaging.utils import canonicalize_name, parse_wheel_filename

    wheels, lock = role_lock(role)
    target = stage / role
    target.mkdir()
    source = Path("maintenance") if role == "tool" else Path(".")
    project = target / "maintenance" if role == "tool" else target
    shutil.copytree(
        source / "src", project / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    if role == "tool":
        base = Path("src/zhenzhen_seedance_video")
        (target / base).mkdir(parents=True)
        for name in ("ownership.py", "config.py", "windows_security.py"):
            shutil.copyfile(base / name, target / base / name)
    config = (source / "pyproject.toml").read_text(encoding="utf8")
    require(config.count('requires-python = "==3.12.14"') == 1, "unexpected Git config")
    config = config.replace('requires-python = "==3.12.14"', f'requires-python = "=={PYTHON}"')
    (project / "pyproject.toml").write_text(config, encoding="utf8")
    subprocess.run(
        [
            "uv",
            "build",
            "--python",
            sys.executable,
            "--wheel",
            str(project),
            "--out-dir",
            str(target / "dist"),
        ],
        check=True,
    )
    wheel = target / "dist" / f"{ROLES[role]}-{version}-py3-none-any.whl"
    files = [wheel, *[folder / name for name in wheels]]
    allowed = set(cpython_tags((3, 14), ["cp314"], ["win_amd64"])) | set(
        compatible_tags((3, 14), "cp314", ["win_amd64"])
    )
    versions = {parse_wheel_filename(f.name)[0]: parse_wheel_filename(f.name)[1] for f in files}
    require(len(files) == len(versions), "duplicate dependency")
    for f in files:
        name, v, _, tags = parse_wheel_filename(f.name)
        require(bool(tags & allowed), "wheel ABI")
        if f != wheel:
            item = wheels[f.name]
            require(
                item["url"].startswith("https://files.pythonhosted.org/")
                and inputs.inspect_wheel(f, item) == item,
                "wheel inputs",
            )
        with ZipFile(f) as arc:
            exclude_runtime(arc)
            (key,) = [k for k in arc.namelist() if k.endswith(".dist-info/METADATA")]
            msg = email.message_from_bytes(arc.read(key))
            require(
                canonicalize_name(str(msg["Name"])) == name and str(msg["Version"]) == str(v),
                "metadata",
            )
            from packaging.specifiers import SpecifierSet

            spec = str(msg.get("Requires-Python", ""))
            require(
                PYTHON in SpecifierSet(spec) and (f != wheel or spec == "==" + PYTHON),
                "Python version",
            )
            for line in msg.get_all("Requires-Dist", []):
                dep = Requirement(str(line))
                if dep.marker and not dep.marker.evaluate(
                    {
                        "python_version": "3.14",
                        "python_full_version": PYTHON,
                        "implementation_version": PYTHON,
                    }
                ):
                    continue
                require(
                    versions.get(canonicalize_name(dep.name)) is not None
                    and versions[canonicalize_name(dep.name)] in dep.specifier,
                    "dependency " + dep.name,
                )
    return (
        files,
        dict(
            embedded_lock=lock,
            embedded_wheel=inputs.digest(wheel),
            abi="cp314",
            config=app.pin(config.encode()),
        ),
        wheels,
    )


def exclude_runtime(arc):
    import re

    for name in arc.namelist():
        require(
            not re.fullmatch(
                r"python(w?([0-9.]+)?[.](exe|dll)|.*[.]zip)|vcruntime140(_1)?[.]dll",
                Path(name).name.lower(),
            ),
            "runtime in public payload",
        )


def check_member(name, data, *, dependency=False):
    """Only pinned third party wheels may supply native utilities."""
    path = Path(name)
    require(
        app.valid_name(name)
        and not {".ruff_cache", ".mypy_cache", ".tox", "node_modules"}.intersection(
            n.casefold() for n in path.parts
        ),
        "private or nested member",
    )
    if not dependency:
        require(
            path.suffix.lower()
            not in {".dll", ".pyd", ".exe", ".ps1", ".bat", ".cmd", ".com", ".msi", ".vbs", ".pth"}
            and not data.startswith((b"MZ", b"PK\x03\x04")),
            "unexpected program",
        )
    for base in {Path.cwd(), HERE.parent}:
        for form in (str(base), base.as_posix()):
            require(form.lower().encode() not in data.lower(), "absolute build path")


def inspect_source(path):
    with tarfile.open(path, "r:gz") as archive:
        total = 0
        for item in archive:
            require(item.isdir() or item.isfile(), "source link")
            if item.isfile():
                total += item.size
                require(item.size <= app.MAX_FILE and total <= 150_000_000, "source budget")
                stream = archive.extractfile(item)
                if stream is None:
                    raise ValueError("missing source")
                check_member(item.name, stream.read())


def inspect_zip(archive, *, dependency=False):
    exclude_runtime(archive)
    for item in app.safe_entries(archive):
        check_member(item.filename, archive.read(item), dependency=dependency)


def check_public(archive, meta, *, root=Path(".")):
    app.check_bundle(archive, meta)
    check_locks(meta, root)
    require(
        archive.read("member.ps1") == (HERE / "application_bootstrap.ps1").read_bytes(),
        "unexpected member entry",
    )
    for name in archive.namelist():
        if name.endswith(".whl") or name in {"service.zip", "tool.zip"}:
            with ZipFile(io.BytesIO(archive.read(name))) as child:
                inspect_zip(child, dependency=not name.startswith("wheels/zhenzhen_"))
                if name.endswith(".zip"):
                    role = name[:-4]
                    require(
                        all(
                            not n.lower().endswith((".exe", ".cmd", ".bat", ".ps1"))
                            or n
                            in {
                                "Lib/site-packages/pythonwin/Pythonwin.exe",
                                "Lib/site-packages/win32/pythonservice.exe",
                            }
                            for n in child.namelist()
                        ),
                        "unexpected utility",
                    )
                    require(meta["identities"][role]["abi"] == "cp314", "target ABI")


def assemble(folder, service, tool, version, commit, paths, runtime):
    raw = runtime.read_bytes()
    original, installed = app.embedded_files(raw)
    parts = {}
    bootstrap = (HERE / "application_bootstrap.ps1").read_bytes()
    meta: dict = dict(
        format=app.V2,
        platform="win_amd64",
        tag="v" + version,
        version=version,
        commit=commit,
        git_wheels={f.name: inputs.digest(f) for f in tool.parent.glob("*.whl") if f != tool},
        original=original,
        bootstrap=app.pin(bootstrap),
        inputs=dict(runtime=app.OFFICIAL),
        files=dict(runtime=installed),
        parts=dict(runtime=app.pin(raw)),
        identities={},
        paths=legacy.verified_paths(paths, version, commit),
        entries={"service": "zhenzhen_seedance_video", "tool": "seedance_maintenance.cli"},
    )
    with tempfile.TemporaryDirectory() as tmp:
        for role, public, lock in (
            ("service", service, "uv.lock"),
            ("tool", tool, "maintenance/uv.lock"),
        ):
            files, identity, wheels = build_role(role, folder, Path(tmp), version)
            with ZipFile(public) as git, ZipFile(files[0]) as private:
                exclude_runtime(git)

                def code(z):
                    return {n: z.read(n) for n in z.namelist() if ".dist-info/" not in n}

                require(code(git) == code(private), "source mismatch")
            identity.update(wheel=inputs.digest(public), lock=inputs.digest(Path(lock)))
            meta["identities"][role] = identity
            meta["inputs"][role] = wheels
            payload = legacy.component_bytes(files, role, version, commit, "314")
            parts[role + ".zip"] = payload
            meta["parts"][role] = app.pin(payload)
            meta["files"][role] = app.scan(payload)
    return {
        **parts,
        "application.json": json.dumps(meta, sort_keys=True).encode(),
        "member.ps1": bootstrap,
    }
