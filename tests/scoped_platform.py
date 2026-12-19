"""Simulated native boundary only. Real launch, filesystem, local proxy and release readers."""

import socket
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import ci_candidate as c
import ci_network
import ci_scoped


@contextmanager
def local_tunnel(host):
    assert host == "files.pythonhosted.org"
    left, right = socket.socketpair()
    with left, right:
        right.shutdown(socket.SHUT_WR)
        yield left


def connect(proxy):
    with socket.create_connection(("127.0.0.1", urlsplit(proxy).port), timeout=3) as sock:
        sock.sendall(b"CONNECT files.pythonhosted.org:443 HTTP/1.0\r\n\r\n")
        assert b"200" in sock.recv(512)


CHILD = """
import sys,json,os,subprocess,uuid
from pathlib import Path
role,old,version,target,tag,repo=sys.argv[1:]
home=Path.cwd()
app=home/'app'
env=app/'.venv'
if role!='setup':
    import sitecustomize as s
    assert not os.getenv('GH_TOKEN') and not os.getenv('GITHUB_TOKEN')
    subprocess.run([sys.executable,'-I','-S','-c','pass'],check=True)
if role in ('bootstrap','upgrade'):
    files=['qualification.json','SHA256SUMS.txt']
    if role=='bootstrap':files.append('seedance-maintenance-'+tag[1:]+'-win_amd64.zip')
    for f in files:
        client=s.Fixture('github.com')
        client.request('GET','/'+repo+'/releases/download/'+tag+'/'+f,headers={'User-Agent':'test'})
        data=client.getresponse().read()
    if role=='bootstrap':
        folder=home/'tool'
        (folder/'wheels').mkdir(parents=True)
        (folder/f).write_bytes(data)
        (folder/'wheels/zhenzhen_seedance_maintenance-demo.whl').touch()
        print(folder)
if role=='doctor':
    print(json.dumps(dict(supported_source=True,current=old,restore_version=version)))
out=home/'local/custom output'
if role=='upgrade':
    ident=uuid.uuid4().hex
    base=home/'local/ZhenzhenMaintenance'/ident
    (base/'files').mkdir(parents=True)
    (base/'seal').write_bytes(b'synthetic')
    record=dict(id=ident,before=old,after=target,root=str(app),instance=(app/'.git').stat().st_ino,
        state=str(home/'local/ZhenzhenSeedanceVideo/state'),output=str(out),items={'fixture':1})
    (base/'manifest.json').write_text(json.dumps(record))
    (home/'backup').write_text(ident)
    (app/'head').write_text(target)
    if (home/'interrupt').exists():
        (home/'interrupt').unlink()
        print('UPGRADE_FAILED restart=no step=6 backup='+ident)
        sys.exit(1)
    print('UPGRADE_OK',tag,target,ident)
if role=='rollback':
    assert (home/'offline').exists()
    ident=(home/'backup').read_text()
    progress=home/'local/ZhenzhenMaintenance'/ident/'progress'
    if progress.exists():
        print('reason=ALREADY_RESTORED stop')
        sys.exit(1)
    if (out/'new.mp4').exists():sys.exit(1)
    progress.write_text('restored')
    (app/'head').write_text(old)
    print('ROLLBACK_OK',old,ident)
if role in ('setup','rollback'):
    for name in ('Scripts/zhenzhen-seedance-video.exe',
                 'Lib/site-packages/idna/core.py','Lib/site-packages/idna/intranges.py'):
        f=env/name
        f.parent.mkdir(exist_ok=True,parents=True)
        f.write_bytes(b'fixture')
"""


class Platform:
    def __init__(self, patch, proof, guard):
        self.guard = guard
        self.proof = proof
        patch.setattr(
            ci_scoped.Runner,
            "case",
            lambda runner, home, source, tool, portable: self.member(
                runner, home, source, tool, portable
            ),
        )
        patch.setattr(ci_network, "tunnel", local_tunnel)
        patch.setattr(c, "git", self.git)
        original = subprocess.check_output

        def read(args, **kw):
            if args[0] == "git" and args[3] == "show":
                return (c.PACKAGE / "bootstrap.py").read_bytes()
            return original(args, **kw)

        patch.setattr(subprocess, "check_output", read)
        patch.setattr(c, "global_snapshot", lambda: tuple(sys.path))

    def git(self, root, cmd, *args):
        if cmd == "clone":
            (Path(args[-1]) / ".git").mkdir(parents=True)
        if cmd == "switch":
            (root / "head").write_text(args[-1])
        if cmd == "rev-parse":
            return self.proof["sha"] if args[-1] != "HEAD" else (root / "head").read_text()

    def member(self, runner, home, source, tool, portable):
        runner.ordinal += 1
        return Member(runner, home, tool, portable, self, source)


class Member(ci_scoped.Case):
    def __init__(self, runner, home, tool, portable, platform, source):
        super().__init__(runner, home, tool, portable)
        self.guard = platform.guard
        self.proof = platform.proof
        self.source = source
        self.python = Path(sys.executable)
        self.uv = home / "uv.exe"

    def attach(self, proxy, launches):
        super().attach(proxy, launches)
        self.guard.add(urlsplit(proxy).port)
        self.proxy = proxy

    def acquire(self, env):
        assert not any(k in env for k in ("GH_TOKEN", "GITHUB_TOKEN", "GIT_ASKPASS"))
        self.uv.touch()
        (self.home / "uvx.exe").touch()
        if self.tool == "0.12.8":
            connect(self.proxy)
        return dict(rest=0, graphql=0, offline=0)

    def spawn_member(self, args, **kwargs):
        role = self.launches.active["role"]
        if role in ("setup", "upgrade"):
            connect(self.proxy)
        if role == "rollback":
            assert (
                not self.enabled
                and Path(args[args.index("--manifest") + 1]).parent.name
                == (self.home / "backup").read_text()
            )
        kwargs["cwd"] = self.home
        return super().spawn_member(
            [
                self.python,
                "-S",
                "-B",
                "-c",
                CHILD,
                role,
                self.source["sha"],
                self.source["version"],
                self.proof["sha"],
                self.proof["tag"],
                c.REPOSITORY,
            ],
            **kwargs,
        )


def record(proof, matrix) -> dict:
    import ci_network_evidence as net
    import ci_review as review

    conditions = dict.fromkeys(("tools", "environment", "certificates", "proxy"), "a" * 64)
    result: dict = dict(
        repository=proof["repository"],
        target=proof["tag"],
        mode="fresh",
        conditions=conditions,
        risk_resolved=True,
        alerts=[],
        required=[],
        etw="not_required",
        wfp="not_required",
        code_review="passed",
        history=dict(
            samples=net.HISTORY,
            old_outcome="unresolved",
            paths=dict.fromkeys(net.PATHS, "reviewed"),
        ),
        test=dict(
            commit="b" * 40,
            tag=proof["tag"],
            issued=1,
            expires=10,
            evidence_sha256="c" * 64,
            method="external-network-disconnected",
            inputs=review.inputs(review.ROOT, conditions),
            cases=[
                dict(
                    source=r["sha"],
                    uv="0.12.9",
                    normal="passed",
                    interrupted="passed",
                    data="preserved",
                    protocol="passed",
                )
                for r in matrix["sources"]
            ],
        ),
    )

    result["test_sha256"] = net.digest(result["test"])
    return result


def reviewed(proof, matrix, report, strict):
    import ci_review as review

    return review.assess(record(proof, matrix), proof, matrix, report["inputs"], now=5)


def functional(proof, rows) -> dict:
    import ci_network_evidence as net
    import ci_operations as ops
    import ci_review

    groups = []
    for row in rows:
        tool = row["tool"]
        operations = []
        for i, label in enumerate(ops.sequence(tool)):
            role, _, outcome = label.partition(":")
            operations.append(
                dict(
                    index=i,
                    role=role,
                    outcome=outcome or "ok",
                    started=True,
                    phase="offline" if role == "rollback" else "online",
                    connections=int(role in ("setup", "upgrade")),
                    assets={"bootstrap": 3, "upgrade": 2}.get(role, 0),
                    rest=0,
                    graphql=0,
                    offline=0,
                )
            )
        portable = tool == "0.12.8"
        intervals = [
            dict(start=a, end=b, forwarding=False, restored=row["source"], kind="functional")
            for a, b in ([(4, 4), (6, 8)] if portable else [(4, 6)])
        ]
        mode = "rate_limited" if portable else "unavailable"
        groups.append(
            dict(
                case=net.digest(row),
                resources=dict(
                    rest=0,
                    graphql=0,
                    offline=0,
                    uv=tool,
                    python="3.12.14",
                    origin="portable" if portable else "runner",
                ),
                fault=dict(rest=mode, graphql=mode),
                operations=operations,
                intervals=intervals,
                checks=dict.fromkeys(net.DATA, True),
            )
        )
    return dict(
        schema=3,
        binding=net.binding(proof),
        inputs=ci_review.code_pin(),
        rows=rows,
        groups=groups,
        controls=dict.fromkeys(net.NEGATIVE, "verified"),
        coverage="functional_application_and_commands",
    )
