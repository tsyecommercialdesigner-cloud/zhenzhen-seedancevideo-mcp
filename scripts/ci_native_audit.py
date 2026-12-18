"""Native egress evidence for a single ephemeral Windows candidate case."""

import ctypes
import ipaddress
import json
import os
import subprocess
import uuid
from contextlib import contextmanager
from pathlib import Path

from ci_platform import require


def destination(raw):
    data = bytes.fromhex(raw)
    family = int.from_bytes(data[:2], "little")
    require((family, len(data)) in ((2, 16), (23, 28)), "Unknown socket address")
    address = ipaddress.ip_address(data[4:8] if family == 2 else data[8:24])
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    require(address.is_loopback, "Native direct egress")
    return int.from_bytes(data[2:4], "big")


ROOT_IMAGES = {
    "setup": "uv.exe",
    "bootstrap": "python.exe",
    "doctor": "uvx.exe",
    "upgrade": "uvx.exe",
    "rollback": "uvx.exe",
}


def verify_tree(events, roots, port):
    """Bind evidence to a launch ordinal, never to a reusable PID or role."""
    require({role for _, role in roots} == set(ROOT_IMAGES), "Missing launch telemetry")
    images: list[set[str]] = [set() for _ in roots]
    live: dict[int, int] = {}
    next_root = 0
    active_root = None
    proxy_seen = False
    for kind, pid, value, detail in events:
        if kind == "start":
            require(pid not in live, "Ambiguous PID")
            if value == os.getpid() and next_root < len(roots) and pid == roots[next_root][0]:
                role = roots[next_root][1]
                require(
                    active_root is None and detail.lower() == ROOT_IMAGES[role],
                    "Unexpected root lifetime or image",
                )
                active_root = pid
                live[pid] = next_root
                next_root += 1
            elif value in live:
                # Descendants can outlive a root. Keep their original launch even
                # when Windows gives the next root the same numeric PID.
                launch = live[value]
                live[pid] = launch
                images[launch].add(detail.lower())
        elif kind == "end":
            if active_root == pid:
                active_root = None
            live.pop(pid, None)
        elif pid in live:
            require(kind == "socket", "Unknown native event")
            if destination(detail) == port:
                role = roots[live[pid]][1]
                require(role != "rollback", "Offline egress")
                if role == "setup":
                    proxy_seen = True
    require(not live and next_root == len(roots) and proxy_seen, "Incomplete native trace")
    for i, (_, role) in enumerate(roots):
        if role in ("doctor", "upgrade", "rollback"):
            # Even a rejected rollback inspects the tools and reads the Git HEAD.
            require(
                {"git.exe", "uv.exe", "python.exe"} <= images[i],
                f"Missing native child for {role} launch {i + 1}",
            )


def finish(name):
    # EVENT_TRACE_PROPERTIES on the pinned Windows x64 runner. Stop and retrieve
    # the final loss counters in one call, including buffers flushed at shutdown.
    buffer = ctypes.create_string_buffer(16384)
    fields = (ctypes.c_uint32 * 32).from_buffer(buffer)
    fields[0] = len(buffer)
    fields[28] = 128
    fields[29] = 8320
    stop = ctypes.WinDLL("advapi32").ControlTraceW
    stop.argtypes = [ctypes.c_ulonglong, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32]
    code = stop(0, name, buffer, 1)
    require(
        code == 0 and fields[22] == fields[24] == fields[25] == 0, "Native trace missing or lossy"
    )


@contextmanager
def capture(home, port):
    require(
        os.environ.get("CANDIDATE_RUNNER_ENVIRONMENT") == "github-hosted"
        and os.environ.get("RUNNER_OS") == "Windows"
        and os.environ.get("RUNNER_ARCH") == "X64",
        "Native trace requires dedicated Windows hosted runner",
    )
    path = home / "case.etl"
    name = "seedance-" + uuid.uuid4().hex
    roots = []
    providers = home / "providers.txt"
    try:
        providers.write_text(
            "Microsoft-Windows-Kernel-Process 0x10 5\n"
            "Microsoft-Windows-Winsock-AFD 0xffffffffffffffff 5\n",
            encoding="ascii",
        )
        subprocess.run(
            [
                "logman",
                "create",
                "trace",
                name,
                "-ets",
                "-o",
                path,
                "-pf",
                providers,
                "-bs",
                "256",
                "-nb",
                "32",
                "128",
            ],
            check=True,
        )
        try:
            yield roots
        finally:
            try:
                finish(name)
            except Exception:
                subprocess.run(["logman", "stop", name, "-ets"], check=False)
                raise
        raw = subprocess.check_output(
            [
                "pwsh",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                Path(__file__).with_name("ci_native_events.ps1"),
                path,
            ],
            timeout=180,
            encoding="utf-8",
        )
        verify_tree((json.loads(line) for line in raw.splitlines()), roots, port)
    finally:
        providers.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
