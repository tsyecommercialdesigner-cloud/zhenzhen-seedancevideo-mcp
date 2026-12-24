"""Sandbox-only application and child command observations. Never bundled."""

import ipaddress
import re
import runpy
import subprocess
import sys
import uuid
from pathlib import Path


def local(host):
    if not host or host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def inspect_event(event, args):
    if event == "urllib.Request":
        from urllib.parse import urlsplit

        url = urlsplit(args[0])
        if not local(url.hostname):
            return (
                "graphql"
                if url.path.rstrip("/") == "/graphql"
                else "rest"
                if url.hostname == "api.github.com"
                else "offline"
            )
    if event == "http.client.send":
        request = args[1]
        if isinstance(request, bytes) and request.startswith((b"POST /graphql ", b"GET /graphql ")):
            return "graphql"
    if event in (
        "socket.connect",
        "socket.sendto",
        "socket.sendmsg",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "http.client.connect",
    ):
        host = args[0] if event.startswith("socket.get") else args[1]
        if isinstance(host, tuple):
            host = host[0]
        if not local(host):
            return "offline"
    if event in ("os.system", "os.startfile", "os.spawn"):
        return "unknown"
    return None


def native(argv):
    name = Path(argv[0]).stem.lower()
    if name == "git":
        flags = ["--no-replace-objects"]
        for option in (
            "core.hooksPath=NUL",
            "core.fsmonitor=false",
            "core.autocrlf=true",
            "credential.helper=",
            "core.quotePath=false",
            "protocol.allow=never",
        ):
            flags.extend(["-c", option])
        rest = argv[1 + len(flags) :]
        if argv[1 : 1 + len(flags)] == flags and (
            rest
            in (
                ["config", "--local", "--no-includes", "--list", "--name-only"],
                ["config", "--local", "--get-all", "remote.origin.url"],
                ["rev-parse", "--show-toplevel"],
                ["rev-parse", "HEAD"],
                ["rev-parse", "refs/tags/v0.1.3^{commit}"],
                ["status", "--porcelain", "--untracked-files=no"],
                ["ls-files", "--", ".env", ".venv"],
                ["ls-files", "-v"],
                ["ls-files", "--others", "-z"],
            )
            or (
                len(rest) == 2
                and rest[0] == "show"
                and re.fullmatch(r"[a-f0-9]{40}:(pyproject\.toml|uv\.lock)", rest[1])
            )
        ):
            return "git"
    if name == "powershell" and argv[1:] == [
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "Get-CimInstance Win32_Process | Where-Object { $_.Name -match "
        "'^(pythonw?|zhenzhen-seedance-video|codex|claude|deepseek.*|dsh)\\.exe$' } | "
        "ForEach-Object { if (!$_.ExecutablePath) {throw 'unknown'}; $_.ExecutablePath }",
    ]:
        return "writers"
    if name == "python" and argv[1:] == [
        "-I",
        "-B",
        "-c",
        "import sys,platform;print(platform.python_version());print(sys._base_executable)",
    ]:
        return "base"
    return "unknown"


def observe(folder, token):
    import ctypes

    import win32process

    def split(command):
        count = ctypes.c_int()
        parse = ctypes.windll.shell32.CommandLineToArgvW
        parse.restype = ctypes.POINTER(ctypes.c_wchar_p)
        values = parse(command, ctypes.byref(count))
        try:
            return values[: count.value]
        finally:
            ctypes.windll.kernel32.LocalFree(values)

    def record(value):
        with (folder / (token + ".log")).open("a", encoding="ascii") as log:
            print(value, file=log)

    record("started")

    def hook(event, args):
        reason = inspect_event(event, args)
        if reason:
            record(reason)
            raise PermissionError("unexpected outbound attempt")

    sys.addaudithook(hook)

    def instrument(argv):
        argv = list(map(str, argv))
        if Path(argv[0]).stem.lower() == "python" and "-m" in argv:
            i = argv.index("-m")
            if argv[i + 1] in ("zhenzhen_seedance_video", "zhenzhen_seedance_video.protocol_probe"):
                child = uuid.uuid4().hex
                record("child " + child)
                return (
                    argv[:i] + [str(Path(__file__).resolve()), str(folder), child] + argv[i + 1 :]
                )
        kind = native(argv)
        record(kind)
        if kind == "unknown":
            raise PermissionError("unclassified child")
        return argv

    original = subprocess.Popen.__init__

    def launch(self, args, *extra, **kwargs):
        command = split(args) if isinstance(args, str) else args
        original(self, instrument(command), *extra, **kwargs)

    subprocess.Popen.__init__ = launch
    create = win32process.CreateProcess

    def hidden(exe, command, *args):
        argv = instrument(split(command))
        return create(exe, subprocess.list2cmdline(argv), *args)

    win32process.CreateProcess = hidden


if __name__ == "__main__":
    directory, identity, module = sys.argv[1:4]
    observe(Path(directory), identity)
    if module == "seedance_maintenance.cli" and Path("C:/synthetic.pin").exists():
        case = runpy.run_path(str(Path(__file__).with_name("guest_cases.py")))
        case["application_source"].route = case["synthetic_route"]
    sys.argv = sys.argv[3:]
    if module == "fixture":
        runpy.run_path(str(Path(__file__).with_name("guest_cases.py")), run_name="__main__")
    else:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
