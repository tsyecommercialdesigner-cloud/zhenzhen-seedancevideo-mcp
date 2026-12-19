"""Candidate-only egress recorder. No changes to system proxy settings."""

import os
import select
import socket
import threading
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from ci_operations import Launches
from ci_platform import require


@contextmanager
def tunnel(host):
    proxy = os.getenv("HTTPS_PROXY")
    if not proxy:
        with socket.create_connection((host, 443), timeout=45) as conn:
            yield conn
        return
    upstream = urlsplit(proxy)
    require(
        upstream.scheme == "http" and upstream.hostname and not upstream.username,
        "Unsupported proxy",
    )
    client = HTTPConnection(upstream.hostname or "", upstream.port, timeout=45)
    try:
        client.set_tunnel(host, 443)
        client.connect()
        yield client.sock
    finally:
        client.close()


@contextmanager
def observe(home, roots=None):
    events: list[str] = []

    class Proxy(BaseHTTPRequestHandler):
        def setup(self):
            self.owner = roots.active if isinstance(roots, Launches) else None
            super().setup()
            self.connection.settimeout(60)

        def log_message(self, format, *args):
            pass

        def do_CONNECT(self):
            if (home / "offline").exists() or self.path not in {
                "pypi.org:443",
                "files.pythonhosted.org:443",
            }:
                events.append("blocked")
                self.send_error(403)
                return
            launches = roots if isinstance(roots, Launches) else None
            if launches is not None:
                if (
                    launches.boundary is not None
                    and launches.boundary.allow_forward(self.owner, self.path) is not True
                ) or not launches.open_tunnel(self.owner):
                    self.send_error(403)
                    return
            try:
                self.relay()
            except (ConnectionError, TimeoutError):
                # Closed keep-alive connections are routine. uv verifies received bytes.
                return

            finally:
                if launches is not None:
                    launches.close_tunnel()

        def relay(self):
            events.append("dependency")
            with tunnel(self.path.split(":")[0]) as remote:
                self.send_response_only(200)
                self.end_headers()
                links = [remote, self.connection]
                while True:
                    ready, _, _ = select.select(links, [], [], 60)
                    if not ready:
                        return
                    for src in ready:
                        data = src.recv(65536)
                        if not data:
                            return
                        links[1 - links.index(src)].sendall(data)

        def send_error(self, code, message=None, explain=None):
            events.append("blocked")
            super().send_error(code, message, explain)

    class ScopedServer(ThreadingHTTPServer):
        daemon_threads = False

        def handle_error(self, request, client_address):
            events.append("blocked")

    with ScopedServer(("127.0.0.1", 0), Proxy) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()
    require("dependency" in events and "blocked" not in events, "Unobserved or blocked egress")
    require(roots, "Missing native launch records")
    verify_children(home, roots)


def verify_children(home, roots):
    paths = set(home.glob("children*"))
    for i, (_, role) in enumerate(roots):
        path = home / f"children-{i}"
        if role in ("doctor", "upgrade", "rollback") or path in paths:
            phase = "offline" if role == "rollback" else "online"
            require(
                path in paths and set(path.read_text().splitlines()) == {phase},
                f"Child audit failed for launch {i + 1}",
            )
            paths.remove(path)
    require(not paths, "Unattributed child evidence")
