"""Local-only, isolated stdio protocol smoke check for installed distributions."""

import asyncio
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .ownership import OwnershipError, ProcessIdentity, confirm_exited


async def _probe(root: Path):
    install = root / "installation"
    install.mkdir()
    (install / ".env").write_text(
        "ZHENZHEN_SEEDANCE_API_KEY=probe-placeholder\n"
        "ZHENZHEN_SEEDANCE_EXECUTION_MODE=local\n"
        "ZHENZHEN_SEEDANCE_SHUTDOWN_GRACE_SECONDS=1\n"
        "ZHENZHEN_SEEDANCE_SHUTDOWN_DRAIN_SECONDS=1\n",
        encoding="utf-8",
    )
    executable = Path(sys.executable)
    flags = []
    if (Path(sys.prefix) / "application.id").exists():
        from .config import installation_root

        app = installation_root() / "app"

        def snapshot(folder):
            hashes = {}
            for path in folder.rglob("*"):
                if path.is_symlink() or path.is_junction():
                    raise RuntimeError("PROBE_LINK")
                if path.is_file():
                    hashes[path.relative_to(folder)] = hashlib.sha256(path.read_bytes()).digest()
            return hashes

        source = snapshot(app)
        marker = (app / "application.id").read_text("ascii")
        if marker.startswith("application-v2 "):
            from . import __version__

            if marker.split()[2] != __version__:
                raise RuntimeError("PROBE_VERSION")
            receipt = app.parent / "application.json"
            if receipt.exists():
                if receipt.is_symlink():
                    raise RuntimeError("PROBE_LINK")
                meta = json.loads(receipt.read_bytes())
                expected = meta["files"]["runtime"] | meta["files"]["service"]
                if (
                    meta["version"] != __version__
                    or meta["commit"] != marker.split()[3]
                    or {key.as_posix(): value.hex() for key, value in source.items()}
                    != {key: pin["sha256"] for key, pin in expected.items()}
                ):
                    raise RuntimeError("PROBE_RECEIPT")

        replica = install / "app"
        shutil.copytree(app, replica, symlinks=True)
        if source != snapshot(replica):
            raise RuntimeError("PROBE_COPY_MISMATCH")
        (install / ".probe-local").touch()
        executable = replica / "python.exe"
        flags = ["-I", "-B"]
    else:
        # sitecustomize is inherited by the backend too; the frontend alone cannot
        # override its child process's installation-root resolution.
        (install / "sitecustomize.py").write_text(
            "import os\nfrom pathlib import Path\n"
            "from zhenzhen_seedance_video import config\n"
            "config.installation_root=lambda: Path(os.environ['SEEDANCE_PROBE_CONFIG_ROOT'])\n"
            "config._read_user_environment=lambda excluded: {}\n",
            encoding="utf-8",
        )
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("ZHENZHEN_SEEDANCE_")
        and key.upper() not in {"API_KEY", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"}
    }
    environment["LOCALAPPDATA"] = str(root)
    if flags:
        environment.pop("PYTHONPATH", None)
        environment.pop("PYTHONHOME", None)
    else:
        environment["SEEDANCE_PROBE_CONFIG_ROOT"] = str(install)
        environment["PYTHONPATH"] = str(install)
    params = StdioServerParameters(
        command=str(executable),
        args=[*flags, "-m", "zhenzhen_seedance_video", "stdio"],
        env=environment,
    )
    discovery = root / "ZhenzhenSeedanceVideo" / "runtime" / "discovery.json"
    identity = None
    try:
        with open(os.devnull, "w", encoding="utf-8") as error_sink:  # noqa: ASYNC230
            async with stdio_client(params, errlog=error_sink) as streams:
                async with ClientSession(*streams, read_timeout_seconds=30) as session:
                    init = await session.initialize()
                    names = {item.name for item in (await session.list_tools()).tools}
                    resources = await session.list_resources()
                    templates = await session.list_resource_templates()
                    prompts = await session.list_prompts()
                    if resources.resources or templates.resource_templates or prompts.prompts:
                        raise RuntimeError("PROBE_UNEXPECTED_CAPABILITIES")
                    if not {"get_service_status", "get_capabilities"} <= names:
                        raise RuntimeError("PROBE_TOOLS_MISSING")
                    status = await session.call_tool("get_service_status", {})
                    caps = await session.call_tool("get_capabilities", {})
                    if status.is_error or caps.is_error:
                        raise RuntimeError("PROBE_TOOL_FAILED")
                    if status.structured_content.get("execution_mode") != "local":
                        raise RuntimeError("PROBE_MODE_MISMATCH")
                    if status.structured_content.get("dispatch_allowed") is not False:
                        raise RuntimeError("PROBE_DISPATCH_ENABLED")
                    apis = {
                        item["api_id"]: item["model_count"]
                        for item in caps.structured_content["apis"]
                    }
                    if apis != {"seedance-video": 26, "zhenzhen-upscaler": 1}:
                        raise RuntimeError("PROBE_CAPABILITIES_MISMATCH")
                    data = json.loads(discovery.read_text(encoding="utf-8"))
                    identity = ProcessIdentity(data["pid"], data["created_at"])
                    result = (
                        f"protocol={init.protocol_version} tools={len(names)} "
                        "resources=0 templates=0 prompts=0 local=ok"
                    )
    finally:
        if identity is None and discovery.exists():
            data = json.loads(discovery.read_text(encoding="utf-8"))
            identity = ProcessIdentity(data["pid"], data["created_at"])
        if identity is not None:
            deadline = asyncio.get_running_loop().time() + 45
            while True:
                try:
                    confirm_exited(identity)
                    break
                except OwnershipError as error:
                    if str(error) != "OLD_PROCESS_STILL_ALIVE":
                        raise
                    if asyncio.get_running_loop().time() >= deadline:
                        raise RuntimeError("PROBE_BACKEND_EXIT_UNCONFIRMED") from None
                    await asyncio.sleep(0.2)
    return result


def main():
    if sys.platform != "win32":
        print("PROBE_WINDOWS_REQUIRED", file=sys.stderr)
        return 2
    root = Path(tempfile.mkdtemp(prefix="seedance-probe-"))
    try:
        result = asyncio.run(asyncio.wait_for(_probe(root), timeout=120))
        shutil.rmtree(root)
        print(result)
        return 0
    except Exception as error:
        # Never output configuration values, upstream content, or raw tracebacks.
        print(
            f"PROBE_FAILED: {type(error).__name__}; isolated directory retained: {root}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
