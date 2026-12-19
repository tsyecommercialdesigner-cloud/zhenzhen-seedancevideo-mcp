"""Functional candidate checks. External disconnection is independently reviewed."""

import json
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from contextlib import contextmanager
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

import ci_network_evidence as net
from ci_operations import classify, counts, member_env
from ci_platform import require


class Runner:
    def __init__(self, root):
        self.root = root
        self.ordinal = 0
        self.batch: str | None = None
        self.failure = net.diagnostic(1, "observer", "missing")

    def write_failure(self, path):
        path.write_text(
            json.dumps(dict(schema=3, batch=self.batch, status="blocked", failure=self.failure))
        )

    def check(self, values, stage, index=None):
        try:
            net.check_counts(values, stage, index)
        except net.ObservationFailure as error:
            self.failure = dict(
                net.diagnostic(self.ordinal, stage, error.reason), operation=index, **error.counts
            )
            raise

    def negative_controls(self):
        from ci_candidate import REPOSITORY, adapters

        for fault in ("unavailable", "rate_limited"):
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                home = Path(tmp)
                adapters(home, home, "", home, dict(tag="v0.1.3"), {})
                env = member_env(home, dict(PATH=str(Path(sys.executable).parent)))
                env.update(PYTHONPATH=str(home), SEEDANCE_API_FAULT=fault)
                # Direct REST, retry and GraphQL; no socket opened.
                code = """import sitecustomize as s
for path in ('/repos/test','/repos/test','/graphql'):
    client=s.Fixture("api.github.com")
    client.request("GET",path,headers={"User-Agent":"control"})
    try: print(client.getresponse().status)
    except ConnectionError: print("refused")
"""
                out = subprocess.run(
                    [sys.executable, "-S", "-B", "-c", code],
                    env=env,
                    cwd=home,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                require(
                    out.returncode == 0
                    and out.stdout.splitlines()
                    == ["429" if fault == "rate_limited" else "refused"] * 3,
                    "Missing API control",
                )
                events = (home / "requests").read_text().splitlines()
                net.equal(
                    counts([(i, *v.split(" ", 1)) for i, v in enumerate(events)], REPOSITORY),
                    dict(rest=2, graphql=1, offline=0),
                    "Missing API observations",
                )
        from ci_candidate import PACKAGE

        for name, expected in (
            ("missing-asset", "NETWORK_FAILURE retry-later"),
            ("bad-digest", "BAD_DOWNLOAD"),
            ("credentials", "Credential access blocked"),
            ("redirect", "UNSAFE_REDIRECT"),
            ("cross-origin", "UNSAFE_REDIRECT"),
        ):
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                home = Path(tmp)
                adapters(home, home, "", home, dict(tag="v0.1.3"), {})
                (home / "bootstrap.py").write_bytes((PACKAGE / "bootstrap.py").read_bytes())
                (home / ".netrc").write_text("test-sentinel")
                if name == "bad-digest":
                    (home / "SHA256SUMS.txt").write_bytes(b"changed")
                code = """import sitecustomize as s, bootstrap, sys
name = sys.argv[1]
if name in ("redirect", "cross-origin"):
    def redirect(self):
        reply = s.Reply(b"")
        reply.status = 302
        reply.getheader = lambda key: ("https://api.github.com/graphql" if name=="redirect" else "https://other.invalid/file")
        return reply
    s.Fixture.getresponse = redirect
try:
    if name == "credentials":
        open(".netrc").read()
    else:
        bootstrap.artifact("v0.1.3","SHA256SUMS.txt",dict(size=7,sha256="a"*64))
except (bootstrap.EvidenceError,PermissionError) as exc:
    print(str(exc))
"""
                out = subprocess.run(
                    [sys.executable, "-S", "-B", "-c", code, name],
                    env=member_env(home, dict(PATH=str(Path(sys.executable).parent))),
                    cwd=home,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                require(out.returncode == 0 and out.stdout.strip() == expected, "Missing rejection")
                if name == "credentials":
                    require(
                        (home / "children").read_text().splitlines() == ["credential"],
                        "Missing credential control",
                    )
                else:
                    require(
                        (home / "requests").read_text().splitlines()
                        == [
                            f"online github.com/{REPOSITORY}/releases/download/"
                            "v0.1.3/SHA256SUMS.txt"
                        ]
                        * (2 if name == "missing-asset" else 1),
                        "Unexpected transfer",
                    )
        return dict.fromkeys(net.NEGATIVE, "verified")

    def case(self, home, source, tool, portable):
        self.ordinal += 1
        self.failure = net.diagnostic(self.ordinal, "observer", "missing")
        return Case(self, home, tool, portable)


class Case:
    requires_etw = False

    def __init__(self, runner, home, tool, portable):
        self.runner = runner
        self.home = home
        self.tool = tool
        self.portable = portable
        self.python = Path(getattr(sys, "_base_executable", sys.executable)).resolve()
        self.uv = (
            home / "uv.exe"
            if tool == "0.12.8"
            else Path(shutil.which("uv") or "").resolve(strict=True)
        )
        self.enabled = True
        self.intervals = []
        self.modes = []
        self.counts = {}
        self.backups = set()

    def attach(self, proxy, launches):
        self.proxy = proxy
        self.launches = launches

    def allow_forward(self, op, authority):
        return (
            self.enabled
            and op is not None
            and authority in {"pypi.org:443", "files.pythonhosted.org:443"}
        )

    def acquire(self, env):
        from ci_candidate import digest

        # Use the already provisioned pinned runner interpreter; isolate the portable uv pair.
        if self.tool == "0.12.8":
            url = self.portable["url"]
            from ci_candidate import REPOSITORY

            kind = classify(url, REPOSITORY, allowed=(url,))
            self.runner.check(
                dict(rest=int(kind == "rest"), graphql=int(kind == "graphql"), offline=0), "tools"
            )
            require(kind == "tool", "Unsupported tool URL")
            target = urlsplit(url)
            require(
                target.scheme == "https"
                and target.netloc == "files.pythonhosted.org"
                and not target.query
                and not target.fragment
                and target.path.endswith("win_amd64.whl"),
                "Invalid portable source",
            )
            proxy = urlsplit(self.proxy)
            client = HTTPSConnection("127.0.0.1", proxy.port, timeout=60)
            try:
                client.set_tunnel(target.netloc, 443)
                client.request("GET", target.path)
                with client.getresponse() as response:
                    if response.status in (301, 302, 303, 307, 308):
                        kind = classify(response.getheader("Location") or "", REPOSITORY)
                        self.runner.check(
                            dict(
                                rest=int(kind == "rest"), graphql=int(kind == "graphql"), offline=0
                            ),
                            "tools",
                        )
                    require(response.status == 200, "Portable download rejected")
                    archive = self.home / "portable.whl"
                    archive.write_bytes(response.read(100_000_000))
            finally:
                client.close()
            require(digest(archive) == self.portable["sha256"], "Wrong portable digest")
            with zipfile.ZipFile(archive) as z:
                for name in ("uv.exe", "uvx.exe"):
                    (member,) = [m for m in z.namelist() if m.endswith("/scripts/" + name)]
                    (self.home / name).write_bytes(z.read(member))
        for exe, version in [
            (self.uv, self.tool),
            (self.uv.with_name("uvx.exe"), self.tool),
            (self.python, "3.12.14"),
        ]:
            out = subprocess.check_output([exe, "--version"], text=True, env=env, timeout=30)
            require(out.split()[1] == version, "Unexpected tool version")
        return dict(rest=0, graphql=0, offline=0)

    def prepare_tools(self, env):
        from ci_candidate import digest

        entry: dict = dict(role="tools", phase="online", connections=0)
        self.launches.active = entry
        try:
            self.runner.failure = net.diagnostic(self.runner.ordinal, "tools", "unknown")
            observed = self.acquire(env)
            self.runner.check(observed, "tools")
            self.drain()
            require(self.tool != "0.12.8" or entry["connections"] > 0, "Missing portable route")
            self.tools = {
                k: (v, digest(v))
                for k, v in dict(
                    uv=self.uv, uvx=self.uv.with_name("uvx.exe"), python=self.python
                ).items()
            }
            self.resources = dict(
                observed,
                uv=self.tool,
                python="3.12.14",
                origin="portable" if self.tool == "0.12.8" else "runner",
            )
        finally:
            self.launches.active = None

    def checked_version(self, uv):
        require(self.uv == uv, "Unexpected uv")
        return self.tool

    def drain(self):
        end = time.monotonic() + 3
        while self.launches.tunnels and time.monotonic() < end:
            time.sleep(0.01)
        require(not self.launches.tunnels, "Active tunnel")

    def spawn_member(self, args, **kwargs):
        entry = self.launches.active
        self.runner.failure = dict(
            net.diagnostic(self.runner.ordinal, "launch", "unknown"), operation=entry["index"]
        )
        require(
            kwargs["env"].get("SEEDANCE_API_FAULT") == net.mode(self.tool), "Unexpected API mode"
        )
        require(self.enabled == (entry["phase"] == "online"), "Wrong forwarding phase")
        return subprocess.Popen(args, **kwargs)

    def audit_requests(self, entry):
        from ci_candidate import REPOSITORY

        i = entry["index"]
        path = self.home / f"requests-{i}"
        self.runner.failure = dict(
            net.diagnostic(self.runner.ordinal, "launch", "unknown"), operation=i
        )
        events = []
        ids = self.home / f"attempts-{i}"
        if path.exists() or ids.exists():
            lines = path.read_text().splitlines()
            tagged = ids.read_text().splitlines()
            require(lines and len(lines) == len(tagged), "Missing attempt")
            for line, tag in zip(lines, tagged, strict=True):
                token, _, observed = tag.partition(" ")
                require(len(token) == 32 and observed == line, "Unattributed request")
                events.append((token, *line.split(" ", 1)))
            require(len({event[0] for event in events}) == len(events), "Repeated attempt ID")
        if events:
            self.record_counts(i, events, REPOSITORY)
            require(all(e[1] == entry["phase"] for e in events), "Wrong request phase")

    def record_counts(self, index, events, repo):
        valid = []
        incomplete = False
        seen = {}
        for event in events:
            try:
                counts([event], repo)
                key = event[0]
                if key in seen:
                    require(seen[key] == event, "Conflicting attempt")
                else:
                    seen[key] = event
                    valid.append(event)
            except (TypeError, ValueError):
                incomplete = True
        result = counts(valid, repo) if valid else dict(rest=0, graphql=0, offline=0)
        if incomplete:
            result = {k: v or None for k, v in result.items()}
        self.counts[index] = result
        if any(result.values()):
            self.runner.failure = dict(
                net.diagnostic(self.runner.ordinal, "launch", "failed"), operation=index, **result
            )
            raise ValueError("Member request prohibited")
        require(not incomplete, "Incomplete request observations")

    def observe_launch(self, entry, pid):
        i = entry["index"]
        require(type(pid) is int and pid > 0, "Missing launch")
        if entry["role"] != "setup":
            path = self.home / f"mode-{i}"
            lines = path.read_text().splitlines() if path.exists() else []
            expected = net.mode(self.tool)
            require(
                lines and set(lines) == {expected + " " + expected}, "Missing or wrong API control"
            )
            self.modes.append(lines[0])
        entry.update(self.counts.get(i, dict(rest=0, graphql=0, offline=0)))

    @contextmanager
    def offline(self, ident, source):
        self.runner.failure = net.diagnostic(self.runner.ordinal, "isolation", "unknown")
        self.drain()
        start = len(self.launches.operations)
        expected_starts = (4, 6) if self.tool == "0.12.8" else (4,)
        require(
            self.enabled
            and not (self.home / "offline").exists()
            and ident
            and ident not in self.backups
            and len(self.intervals) < len(expected_starts)
            and start == expected_starts[len(self.intervals)],
            "Missing recovery precheck",
        )
        self.backups.add(ident)
        self.enabled = False
        yield
        self.runner.failure = net.diagnostic(self.runner.ordinal, "isolation", "unknown")
        self.drain()
        ops = self.launches.operations[start:]
        require(
            not self.enabled
            and (self.home / "offline").is_file()
            and ops
            and all(
                op["role"] == "rollback" and op["phase"] == "offline" and not op["connections"]
                for op in ops
            ),
            "Offline check interrupted",
        )
        self.runner.check(
            dict(rest=0, graphql=0, offline=sum(op["offline"] for op in ops)), "isolation"
        )
        self.intervals.append(
            dict(
                start=start,
                end=start + len(ops) - 1,
                forwarding=False,
                restored=source,
                kind="functional",
            )
        )
        self.enabled = True

    def finish_group(self, row, launches):
        self.runner.failure = net.diagnostic(self.runner.ordinal, "preservation", "unknown")
        require(len(self.modes) == len(launches.operations) - 1, "Incomplete API probes")
        rest, graphql = self.modes[0].split()
        return dict(
            case=net.digest(row),
            resources=self.resources,
            fault=dict(rest=rest, graphql=graphql),
            operations=launches.operations,
            intervals=self.intervals,
            checks=dict.fromkeys(net.DATA, True),
        )
