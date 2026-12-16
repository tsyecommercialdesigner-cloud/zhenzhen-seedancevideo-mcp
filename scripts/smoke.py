"""Isolated discovery only, using the maintenance SDK and the installed CLI."""

import asyncio
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import cast

import win32api
import win32job
from ci_platform import require
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import PaginatedRequestParams

from zhenzhen_seedance_video.frontend import create_server
from zhenzhen_seedance_video.ownership import OwnershipError, ProcessIdentity, confirm_exited


def contain_children():
    # This process is a disposable verifier. Closing its last handle bounds orphan lifetime.
    handle = win32job.CreateJobObject(None, uuid.uuid4().hex)
    job = int(cast(int, handle))
    kind = win32job.JobObjectExtendedLimitInformation
    limits = win32job.QueryInformationJobObject(job, kind)
    limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, kind, limits)
    win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
    return handle


async def discover(session, version):
    init = await session.initialize()
    caps = init.capabilities
    require(
        init.server_info.name == "zhenzhen-seedancevideo-mcp"
        and init.protocol_version == "2025-11-25"
        and caps.tools is not None,
        "server",
    )
    trusted = {t.name: t.input_schema for t in await create_server().list_tools()}
    if version == "0.1.0.dev3":
        for name in (
            "clear_api_protection",
            "list_api_protections",
            "emergency_clear_api_protections",
        ):
            trusted.pop(name)
    cursor = None
    seen = set()
    found = {}
    while True:
        page = await session.list_tools(params=PaginatedRequestParams(cursor=cursor))
        for tool in page.tools:
            require(tool.name not in found and tool.name in trusted, "extra tool")
            found[tool.name] = tool.input_schema
        cursor = page.next_cursor
        if cursor is None:
            break
        require(cursor and cursor not in seen and len(seen) < 100, "cursor")
        seen.add(cursor)
    require(found == trusted, "tool schema")
    for capability, call, field in (
        (caps.resources, session.list_resources, "resources"),
        (caps.resources, session.list_resource_templates, "resource_templates"),
        (caps.prompts, session.list_prompts, "prompts"),
    ):
        require(capability is not None, "missing capability")
        result = await call()
        require(not getattr(result, field) and result.next_cursor is None, "unexpected items")
    status = await session.call_tool("get_service_status", {})
    require(
        not status.is_error
        and status.structured_content
        and status.structured_content["execution_mode"] == "local"
        and status.structured_content["dispatch_allowed"] is False,
        "unexpected mode",
    )


async def probe(folder, exe, version):
    (folder / ".env").write_text(
        "ZHENZHEN_SEEDANCE_API_KEY=probe-placeholder\n"
        "ZHENZHEN_SEEDANCE_EXECUTION_MODE=local\n"
        "ZHENZHEN_SEEDANCE_SHUTDOWN_GRACE_SECONDS=1\n"
        "ZHENZHEN_SEEDANCE_SHUTDOWN_DRAIN_SECONDS=1\n"
    )
    (folder / "sitecustomize.py").write_text(
        "import os\ntry:\n from pathlib import Path\n"
        " from zhenzhen_seedance_video import config\n"
        " config.installation_root=lambda: Path(__file__).parent\n"
        " config._read_user_environment=lambda excluded: {}\n"
        "except BaseException:\n os._exit(5)\n"
    )
    env = dict(
        LOCALAPPDATA=str(folder),
        PYTHONPATH=str(folder),
        PYTHONNOUSERSITE="1",
        PYTHONDONTWRITEBYTECODE="1",
        ZHENZHEN_SEEDANCE_EXECUTION_MODE="local",
    )
    server = StdioServerParameters(command=str(exe), args=["stdio"], env=env, cwd=str(folder))
    with open(os.devnull, "w") as sink:  # noqa: ASYNC230
        async with stdio_client(server, errlog=sink) as streams:
            async with ClientSession(*streams, read_timeout_seconds=20) as session:
                await discover(session, version)
                path = folder / "ZhenzhenSeedanceVideo" / "runtime" / "discovery.json"
                data = json.loads(path.read_bytes())
                backend = ProcessIdentity(data["pid"], data["created_at"])
    while True:
        try:
            confirm_exited(backend)
            break
        except OwnershipError as exc:
            if str(exc) != "OLD_PROCESS_STILL_ALIVE":
                raise
            await asyncio.sleep(0.2)


if __name__ == "__main__":
    try:
        guard = contain_children()
        with tempfile.TemporaryDirectory(prefix="maintenance-stdio-") as temp:
            cli = Path(sys.argv[1]) / ".venv/Scripts/zhenzhen-seedance-video.exe"
            asyncio.run(asyncio.wait_for(probe(Path(temp), cli, sys.argv[2]), 60))
        print("DISCOVERY_OK")
    except Exception:
        sys.exit("DISCOVERY_FAILED")
