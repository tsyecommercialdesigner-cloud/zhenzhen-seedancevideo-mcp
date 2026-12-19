"""Candidate-only member operation records. Never put command lines in evidence."""

import os
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit

from ci_platform import require


def sequence(tool):
    require(tool in ("0.12.8", "0.12.9"), "Unsupported tool")
    parts = ["setup", "bootstrap", "doctor"]
    if tool == "0.12.8":
        parts += ["upgrade:reject", "rollback"]
    return parts + ["upgrade", "rollback:reject", "rollback", "rollback:reject"]


def member_env(home, source):
    env = {
        k: v
        for k, v in source.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "COMSPEC",
            "PATH",
            "PATHEXT",
            "OS",
            "PROCESSOR_ARCHITECTURE",
            "PROGRAMFILES",
            "PROGRAMFILES(X86)",
            "PROGRAMW6432",
            "NUMBER_OF_PROCESSORS",
            "SYSTEMDRIVE",
            "ALLUSERSPROFILE",
            "PROGRAMDATA",
            "COMMONPROGRAMFILES",
            "SSL_CERT_FILE",
            "REQUESTS_CA_BUNDLE",
            "CURL_CA_BUNDLE",
        }
    }
    profile = home / "profile"
    (profile / "roaming").mkdir(parents=True)
    env.update(
        HOME=str(profile),
        USERPROFILE=str(profile),
        APPDATA=str(profile / "roaming"),
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="credential.helper",
        GIT_CONFIG_VALUE_0="",
        PATH=os.pathsep.join(
            x
            for x in source["PATH"].split(os.pathsep)
            if x and Path(x).is_absolute() and not (Path(x) / "gh.exe").exists()
        ),
    )
    require(not shutil.which("gh", path=env["PATH"]), "gh visible")
    return env


def classify(target, repo, *, allowed=()):
    u = urlsplit(target)
    require(
        u.scheme == "https"
        and u.hostname
        and u.username is None
        and u.port in (443, None)
        and not u.fragment
        and "\\" not in target
        and not any(ord(c) < 33 for c in target),
        "Unknown request",
    )
    host = (u.hostname or "").lower().rstrip(".")
    path = unquote(u.path)
    require("%" not in path and not {"..", "."}.intersection(path.split("/")), "Unknown path")
    route = path.lower().rstrip("/")
    if host == "api.github.com" or (host == "github.com" and route.startswith("/api/")):
        return "graphql" if route in ("/graphql", "/api/graphql") else "rest"
    if target == f"https://github.com/{repo}.git":
        return "git"
    if host in ("pypi.org", "files.pythonhosted.org") and target in allowed:
        return "tool" if path.endswith("win_amd64.whl") else "dependency"
    require(
        host == "github.com" and path.startswith("/" + repo + "/releases/download/"),
        "Unexpected request",
    )
    return "asset"


def counts(events, repo):
    require(bool(events), "Missing request telemetry")
    seen = {}
    result = {"rest": 0, "graphql": 0, "offline": 0}
    for identity, phase, url in events:
        require(
            phase in ("online", "offline") and identity is not None, "Missing request attribution"
        )
        if identity in seen:
            require(seen[identity] == (phase, url), "Conflicting observation")
            continue
        seen[identity] = (phase, url)
        kind = classify("https://" + url, repo)
        if kind in ("rest", "graphql"):
            result[kind] += 1
        if phase == "offline":
            result["offline"] += 1
    return result


class Launches(list):
    """In-memory PID list for optional diagnostics; export only operations."""

    def __init__(self, home, source, tool):
        super().__init__()
        self.home = home
        self.group = (source, tool)
        self.operations = []
        self.active = None
        self.tunnels = 0
        self.lock = threading.Lock()
        self.boundary = None

    @contextmanager
    def operation(self, role, reject=False):
        require(self.active is None and self.tunnels == 0, "Overlapping launch")
        index = len(self.operations)
        phase = "offline" if (self.home / "offline").exists() else "online"
        require((role == "rollback") == (phase == "offline"), "Incorrect launch phase")
        entry: dict = dict(
            index=index, role=role, phase=phase, started=False, outcome="failed", connections=0
        )
        self.operations.append(entry)
        with self.lock:
            self.active = entry
        try:
            yield entry
            require(
                entry["started"] and entry["outcome"] == ("reject" if reject else "ok"),
                "Unexpected launch outcome",
            )
            if self.boundary is not None:
                self.boundary.drain()
                self.boundary.observe_launch(entry, self[-1][0])
            deadline = time.monotonic() + 3
            while self.tunnels and time.monotonic() < deadline:
                time.sleep(0.01)
            require(self.tunnels == 0, "Undrained tunnel")
        finally:
            with self.lock:
                self.active = None
                require(not self.tunnels, "Unfinished connection")

    def open_tunnel(self, entry):
        with self.lock:
            if (
                entry is None
                or entry is not self.active
                or entry["phase"] != "online"
                or entry["role"] not in ("setup", "upgrade", "tools")
            ):
                return False
            self.tunnels += 1
            entry["connections"] += 1
            return True

    def close_tunnel(self):
        with self.lock:
            require(self.tunnels > 0, "Unattributed connection")
            self.tunnels -= 1

    def run(
        self,
        role,
        args,
        *,
        env,
        cwd=None,
        check=False,
        timeout=900,
        text=True,
        capture_output=True,
        reject=False,
    ):
        with self.operation(role, reject) as entry:
            env = dict(env, SEEDANCE_AUDIT_SUFFIX=f"-{entry['index']}")
            if self.boundary is not None:
                env["SCOPED_REQUEST_IDS"] = "1"
                check_command(role, args, env, self.boundary.tools)
            spawn = subprocess.Popen if self.boundary is None else self.boundary.spawn_member
            with spawn(
                args,
                env=env,
                cwd=cwd,
                text=text,
                stdout=subprocess.PIPE if capture_output else None,
                stderr=subprocess.PIPE if capture_output else None,
            ) as process:
                entry["started"] = True
                self.append((process.pid, role))
                try:
                    out, err = process.communicate(timeout=timeout)
                except BaseException:
                    process.kill()
                    process.communicate()
                    if self.boundary is not None:
                        self.boundary.audit_requests(entry)
                    raise
                result = subprocess.CompletedProcess(args, process.returncode, out, err)
                if self.boundary is not None:
                    self.boundary.audit_requests(entry)
                entry["outcome"] = "reject" if result.returncode else "ok"
                require(not check or not result.returncode, "Candidate invocation failed")
                return result

    def verify(self):
        require(
            len(self) == len(self.operations) and self.active is None and not self.tunnels,
            "Incomplete launch",
        )
        require(
            [e["role"] + (":reject" if e["outcome"] == "reject" else "") for e in self.operations]
            == sequence(self.group[1])
            and all(
                e["started"]
                and e["outcome"] in ("ok", "reject")
                and e["index"] == i
                and self[i][1] == e["role"]
                for i, e in enumerate(self.operations)
            ),
            "Missing or mixed operation",
        )


def check_command(role, args, env, tools):
    """Pins come from the controller before any member process starts."""
    import hashlib

    image = {
        "setup": "uv",
        "bootstrap": "python",
        "upgrade": "uvx",
        "doctor": "uvx",
        "rollback": "uvx",
    }[role]
    path, pin = tools[image]
    exe = Path(args[0])
    require(
        exe.is_absolute()
        and exe.resolve(strict=True) == Path(path).resolve(strict=True)
        and hashlib.sha256(exe.read_bytes()).hexdigest() == pin,
        "Unexpected executable",
    )
    require(
        not any(
            k.upper()
            in (
                "GIT_SSL_NO_VERIFY",
                "UV_INSECURE_HOST",
                "GH_TOKEN",
                "GITHUB_TOKEN",
                "GIT_ASKPASS",
                "NETRC",
            )
            for k in env
        ),
        "Unsafe environment",
    )
    params = list(map(str, args[1:]))
    require(
        not any(
            a.lower().startswith(
                (
                    "--allow-insecure-host",
                    "--index",
                    "--trusted-host",
                    "--extra-index",
                    "--config-file",
                )
            )
            or "://" in a
            for a in params
        ),
        "Unapproved route",
    )
    if role == "setup":
        require(
            params[:4] == ["sync", "--no-config", "--no-python-downloads", "--python"]
            and params[5:8] == ["--locked", "--no-dev", "--directory"]
            and len(params) == 9,
            "Invalid sync",
        )
    elif role == "bootstrap":
        require(
            params[0] == "-B"
            and Path(params[1]).name == "bootstrap.py"
            and "--trusted-sha256" in params,
            "Invalid bootstrap",
        )
    else:
        require(
            params[:3] == ["--no-config", "--offline", "--python"]
            and params[4:6] == ["--no-index", "--find-links"]
            and params[7] == "--from"
            and params[9:11] == ["seedance-maintenance", role],
            "Invalid maintenance invocation",
        )
        if role == "rollback":
            require("--manifest" in params and "--tag" not in params, "Invalid restore source")
