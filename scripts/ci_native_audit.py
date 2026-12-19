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

AFD = {1018: "connect", 1021: "connectex", 1007: "sendto", 1013: "sendmsg"}


def destination(raw, context):
    require(isinstance(raw, str) and len(raw) in (32, 56), f"Unknown socket address {context}")
    try:
        data = bytes.fromhex(raw)
    except ValueError:
        raise ValueError(f"Unknown socket address {context}") from None
    family = int.from_bytes(data[:2], "little")
    require((family, len(data)) in ((2, 16), (23, 28)), f"Unknown socket address {context}")
    address = ipaddress.ip_address(data[4:8] if family == 2 else data[8:24])
    af = f"ipv{address.version}"
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
        af = "mapped-v4"
    port = int.from_bytes(data[2:4], "big")
    if not address.is_loopback:
        scope = next(
            (
                name
                for name in ("unspecified", "multicast", "link_local", "private", "global")
                if getattr(address, "is_" + name)
            ),
            "other",
        )
        service = {0: "zero", 53: "dns", 80: "http", 443: "https"}.get(port, "other")
        raise ValueError(
            "Native direct egress blocked (non-loopback event, outcome unverified) "
            f"{context} family={af} scope={scope} port={service}"
        )
    return port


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
    names: dict[int, str] = {}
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
            if pid in live:
                image = detail.lower()
                names[pid] = (
                    image
                    if image in (*ROOT_IMAGES.values(), "git.exe", "git-remote-https.exe")
                    else "other"
                )
        elif kind == "end":
            names.pop(pid, None)
            if active_root == pid:
                active_root = None
            live.pop(pid, None)
        elif pid in live:
            require(
                kind == "socket" and type(value) is int and value in AFD, "Unknown native event"
            )
            launch = live[pid]
            role = roots[launch][1]
            phase = status = "unknown"
            if isinstance(detail, dict):
                phase, status = detail.get("phase"), detail.get("status")
                require(
                    phase in ("0", "1", "unknown")
                    and status in ("zero", "pending", "nonzero", "unknown"),
                    "Invalid socket metadata",
                )
                detail = detail.get("address")
            context = (
                f"launch={launch + 1} role={role} process={names[pid]} "
                f"node={'root' if pid == active_root else 'child'} "
                f"event={value}/{AFD[value]} enter_exit={phase} status={status}"
            )
            if destination(detail, context) == port:
                require(role != "rollback", f"Offline egress {context}")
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
