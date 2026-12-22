"""Synthetic platform, frozen bytes, member trust and refusal boundaries."""

import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_acceptance as audit
import ci_candidate
import ci_platform as ci
import quality_gate as gate
from ci_simulation import simulated_proof
from release_control import describe, digest

v = audit.verifier
R = ci.OFFICIAL
A, B, C, D, E = [s * 40 for s in "abcde"]
V = "9.9.9"
TAG = "v" + V
ZIP = f"seedance-maintenance-{V}-win_amd64.zip"


@pytest.fixture
def frozen(tmp_path):
    matrix = ci_candidate.PACKAGE / "matrix.json"
    with zipfile.ZipFile(tmp_path / ZIP, "w") as z:
        z.write(matrix, "matrix.json")
    for suffix in (".tar.gz", "-py3-none-any.whl"):
        (tmp_path / ("zhenzhen_seedancevideo_mcp-" + V + suffix)).write_bytes(b"package")
    (tmp_path / v.SUMS).write_bytes(
        "".join(f"{digest(p)}  {p.name}\n" for p in tmp_path.iterdir() if p.is_file()).encode()
    )
    return simulated_proof(R, TAG, A, describe(tmp_path, V), digest(matrix))


@pytest.mark.contract
@pytest.mark.parametrize(
    "fault",
    (
        "ok queue duplicate latest fork second missing title changed "
        "history history_missing history_mixed history_parent history_late queue_empty "
        "parent tree skip late wrongapp mixed empty foreign_link ref_link check_sha"
    ).split(),
)
def test_quality_join(frozen, monkeypatch, fault):
    r = frozen["main"]
    if fault in ("queue", "queue_empty"):
        r["event"] = "merge_group"
    record = {
        k: x
        for k, x in r.items()
        if k not in {"artifact", "job_id", "workflow_id", "app_id", "conclusion", "merged"}
    }
    repo = dict(id=100, full_name=R)
    t = "2026-12-18T10:00:00Z"
    pr: dict = dict(
        number=7,
        created_at=t,
        merged_at=t,
        merge_commit_sha=A,
        head=dict(repo=repo, ref="dev", sha=E),
        base=dict(repo=repo, ref="main", sha=D),
    )
    run: dict = dict(
        id=10,
        run_number=1,
        run_attempt=1,
        workflow_id=1,
        head_repository=repo,
        repository=repo,
        path=gate.PATH,
        event=r["event"],
        head_sha=C if fault == "queue" else E,
        head_branch="dev",
        pull_requests=[pr],
        created_at=t,
        updated_at=t,
        status="completed",
        conclusion="success",
        display_title=f"PR #7 / main / {D}",
        check_suite_id=4,
    )
    job: dict = dict(
        id=2,
        head_sha=run["head_sha"],
        status="completed",
        conclusion="success",
        completed_at=t,
        steps=[dict(name=x, conclusion="success") for x in gate.STEPS],
    )
    check: dict = dict(
        id=2,
        head_sha=run["head_sha"],
        name="quality",
        app=dict(id=15368),
        conclusion="success",
        check_suite=dict(id=4),
    )
    objects: dict = {
        sha: dict(sha=sha, tree=dict(sha="f" * 40), parents=[dict(sha=D), dict(sha=E)])
        for sha in (A, C, E)
    }
    listing = [run]
    if fault in ("empty", "queue_empty") or fault.startswith("history"):
        run["pull_requests"] = []
    if fault in ("foreign_link", "ref_link"):
        side = dict(pr["base"])
        if fault == "foreign_link":
            side["repo"] = dict(repo, full_name="other/repo")
        else:
            side["ref"] = "dev"
        run["pull_requests"] = [dict(pr, base=side)]
    if fault == "check_sha":
        check["head_sha"] = B
    if fault == "duplicate":
        run["pull_requests"].append(pr)
    if fault == "latest":
        listing.append(dict(run, id=99, run_number=2))
    if fault == "fork":
        pr["head"]["repo"] = dict(full_name="other/dev")
    if fault == "second":
        pr["base"]["ref"] = "dev"
    if fault == "missing":
        job["steps"].pop()
    if fault == "title":
        run["display_title"] = "quality"
    if fault == "changed":
        record["inputs"]["scripts"] = C
    if fault == "parent":
        objects[A]["parents"].reverse()
    if fault == "tree":
        objects[C]["tree"]["sha"] = D
    if fault == "skip":
        job["steps"][1]["conclusion"] = "skipped"
    if fault == "late":
        run["updated_at"] = t.replace("10:", "11:")
    if fault == "wrongapp":
        check["app"]["id"] = 2
    if fault == "mixed":
        record["attempt"] = 2
    routes = {
        "actions/runs/10": run,
        "actions/workflows/ci.yml": dict(id=1, path=gate.PATH),
        "check-runs/2": check,
        "git/trees/" + "f" * 40: dict(
            sha="f" * 40, truncated=False, tree=[dict(path=x, sha="f" * 40) for x in ci.INPUTS]
        ),
        **{"git/commits/" + s: o for s, o in objects.items()},
    }
    monkeypatch.setattr(ci, "api", lambda path: routes[path.removeprefix(f"repos/{R}/")])

    def pages(path, *args):
        if not fault.startswith("history"):
            return [pr] if path.endswith("/pulls") else listing
        if path.endswith(f"commits/{E}/pulls"):
            return [producer]
        if "pulls?state=all" in path:
            if fault == "history_missing":
                return []
            return [pr, dict(pr, number=8)] if fault == "history_mixed" else [pr]
        return [pr] if path.endswith("/pulls") else listing

    # #64 produced dev; only the landing and branch history identify #63 after merge.
    producer = dict(
        id=42,
        number=8,
        state="closed",
        merge_commit_sha=E,
        created_at=t,
        merged_at=t,
        head=dict(repo=repo, ref="feature/fix", sha=C),
        base=dict(repo=repo, ref="dev", sha=B),
    )
    if fault.startswith("history"):
        pr.update(id=41, state="closed")
        run["run_started_at"] = t if fault != "history_late" else t.replace("10:", "11:")
        if fault != "history_parent":
            objects[E]["parents"] = [dict(sha=B), dict(sha=C)]
    monkeypatch.setattr(ci, "pages", pages)
    monkeypatch.setattr(ci, "job_for", lambda *a: job)
    monkeypatch.setattr(ci, "report_for", lambda *a, **kw: (record, r["artifact"]))
    if fault in ("ok", "queue", "history"):
        assert gate.verify(R, A, 10, A) == r
    else:
        with pytest.raises(ValueError):
            gate.verify(R, A, 10, A)


@pytest.mark.unit
@pytest.mark.parametrize(
    "key,value",
    [
        ("skipped", 1),
        ("failed", 1),
        ("selected", 0),
        ("executed", 2),
        ("passed", 0),
        ("discovered", 2),
        ("executed", True),
    ],
)
def test_counts(frozen, key, value):
    r = frozen["main"]
    r["counts"]["contract"][key] = value
    with pytest.raises(ValueError):
        gate.results(r)
    if key == "discovered":
        r["scope"] = "documentation"
        assert gate.results(r) == r["counts"]


@pytest.mark.component
@pytest.mark.parametrize(
    "fault",
    (
        "ok trust proof simulated approval jobs asset extra scope format "
        "foreign mixed old matrix fake archive number step checksum"
    ).split(),
)
def test_local_audit(tmp_path, frozen, fault, monkeypatch):
    if fault == "format":
        frozen["schema"] = 6
    if fault == "old":
        frozen["schema"] = 4
    if fault == "foreign":
        frozen["main"]["head"]["repo"] = "fork"
    if fault == "mixed":
        frozen["quality_run_id"] = 1
    if fault == "matrix":
        frozen["matrix_sha256"] = "tiny"
    if fault == "fake":
        frozen["main"]["app_id"] = 4
    if fault == "archive":
        frozen["main"]["artifact"]["archive"] = "x"
    if fault == "number":
        frozen["attempt"] = True
    if fault == "step":
        frozen["main"]["counts"]["contract"]["skipped"] = 1
    if fault == "scope":
        frozen["main"]["counts"]["integration"]["discovered"] = 2
    receipt = tmp_path / v.PROOF
    receipt.write_bytes(json.dumps(frozen).encode())
    pin = audit.pin(receipt)
    block: dict = audit.notice(frozen, pin, 2, digest(Path(str(v.__file__))))
    if fault == "simulated":
        block["status"] = "simulation"
    if fault == "approval":
        block["approvals"].pop()
    if fault == "jobs":
        block["jobs"]["draft"] = "skipped"
    if fault == "asset":
        block["assets"].pop(ZIP)
    if fault == "extra":
        block["assets"]["extra"] = pin
    if fault == "proof":
        receipt.write_bytes(b"{}")
    if fault == "checksum":
        (tmp_path / v.SUMS).write_bytes(b"wrong")
    notice = tmp_path / "notice"
    notice.write_text(json.dumps(block))
    trusted = dict(
        pin, notice=str(notice), trusted_sha256="wrong" if fault == "trust" else digest(notice)
    )
    calls = []

    def fetch(url, limit):
        calls.append(url)
        assert url.startswith(f"https://github.com/{R}/releases/download/{TAG}/")
        return (tmp_path / url.split("/")[-1]).read_bytes()

    monkeypatch.setattr(v, "fetch", fetch)
    if fault == "ok":
        assert v.audit(TAG, A, trusted, frozen["files"][ZIP]) == frozen
        assert len(calls) == 2
        from ci_operations import classify

        assert [classify(url, R) for url in calls] == ["asset", "asset"]
    else:
        with pytest.raises(ValueError):
            v.audit(TAG, A, trusted, frozen["files"][ZIP])
        if fault == "trust":
            assert not calls


@pytest.mark.integration
def test_batch(frozen, tmp_path, monkeypatch):
    from ci_simulation import regression_fields

    monkeypatch.setattr(
        ci,
        "api",
        lambda path: dict(
            type="file", encoding="base64", content="YQ==" if "maintenance/" in path else "Yg=="
        ),
    )
    (tmp_path / v.PROOF).write_text(json.dumps(frozen))
    reg: dict = dict(
        tier="release",
        scope="full",
        exit_code=0,
        sha=A,
        tree="f" * 40,
        workflow_sha=B,
        repository=R,
        run_id="20",
        attempt="1",
        job_id=42,
        **regression_fields(frozen),
        counts=dict.fromkeys(
            ["contract", "unit", "component", "integration", "release_only"],
            frozen["main"]["counts"]["contract"],
        ),
    )
    rows = [
        dict(
            case="candidate",
            source=s["sha"],
            target=A,
            bundle=digest(tmp_path / ZIP),
            tool=t,
            run=20,
            attempt=1,
            job=42,
            rest=0,
            graphql=0,
            offline=0,
            interruption=t == "0.12.8",
        )
        for t in ("0.12.9", "0.12.8")
        for s in ci_candidate.SOURCES
    ]
    import ci_review
    from scoped_platform import functional, reviewed

    report = functional(frozen, rows)
    monkeypatch.setattr(ci_review, "accepted", reviewed)
    assert len(audit.aggregate(tmp_path, frozen, reg, report, candidate_job=55)) == 64
    for patch in [
        dict(workflow="other"),
        dict(event="push"),
        dict(source=C),
        dict(target="dev"),
        dict(python="3"),
        dict(uv="uv 0.12.90"),
        dict(steps=reg["steps"][-2:]),
        dict(steps=reg["steps"] * 2),
        dict(steps=[dict(reg["steps"][0], exit=False), *reg["steps"][1:]]),
        dict(maintenance=reg["service"]),
        dict(service=dict(reg["service"], version="other")),
    ]:
        with pytest.raises(ValueError):
            audit.aggregate(tmp_path, frozen, dict(reg, **patch), report, candidate_job=55)
    for bad in (rows[:-1], [dict(rows[0], rest=1), *rows[1:]], rows[::-1]):
        with pytest.raises(ValueError):
            audit.aggregate(tmp_path, frozen, reg, dict(report, rows=bad), candidate_job=55)


@pytest.mark.unit
def test_network_controls():
    assert ci_candidate.network_counts(
        ["online api.github.com/repos", "offline api.github.com/graphql"]
    ) == dict(rest=1, graphql=1, offline=1)
    for raw in (b'{"x":1,"x":1}', b'{"x":{"a":1,"a":1}}'):
        with pytest.raises(ValueError):
            v.strict(raw)
    for url in (
        "https://api.github.com/graphql",
        "https://api.github.com/repos",
        "https://github.com/api/v3",
    ):
        with pytest.raises(v.EvidenceError):
            v.fetch(url)


@pytest.mark.contract
def test_missing_pre_migration_attachment(monkeypatch):
    monkeypatch.setattr(ci, "pages", lambda *a: [])
    with pytest.raises(ValueError, match="Missing or ambiguous candidate"):
        ci.report_for(R, 50240308211, 1, quality=True)


@pytest.mark.integration
@pytest.mark.parametrize(
    "fault", ["ok", "approval", "unfinished", "bootstrap", "unpublished", "scope"]
)
def test_completed_audit(tmp_path, frozen, monkeypatch, fault):
    import hashlib

    import audit_public_release as publisher

    folder = tmp_path / "retained"
    folder.mkdir()
    for name in frozen["files"]:
        (tmp_path / name).rename(folder / name)
    tmp_path = folder
    notes = "release notes"
    frozen["notes_sha256"] = hashlib.sha256(notes.encode()).hexdigest()
    (tmp_path / v.PROOF).write_bytes(json.dumps(frozen).encode())
    run = dict(
        id=20,
        run_attempt=1,
        head_sha=B,
        workflow_id=11,
        path=ci.RELEASE_WORKFLOW,
        event="workflow_dispatch",
        head_branch="main",
        repository={"full_name": R},
        status="in_progress" if fault == "unfinished" else "completed",
        conclusion="success",
    )
    monkeypatch.setattr(
        ci,
        "api",
        lambda path: run if path.endswith("/20") else dict(id=11, path=ci.RELEASE_WORKFLOW),
    )
    monkeypatch.setattr(audit, "complete", lambda p, name, step: 41 + audit.JOBS.index(name))
    approvals = []

    def approve(p, stage):
        if fault == "approval" and stage == "publish":
            raise ValueError("missing approval")
        approvals.append(stage)

    monkeypatch.setattr(publisher.release, "approved", approve)
    monkeypatch.setattr(publisher.release, "qualify", lambda identity: frozen)
    monkeypatch.setattr(publisher.release, "proof_for", lambda *a: frozen)
    monkeypatch.setattr(
        publisher.release, "verify_remote", lambda *a: dict(published_at=fault != "unpublished")
    )
    monkeypatch.setattr(publisher.subprocess, "check_output", lambda *a: b"bootstrap")
    fetched = []
    monkeypatch.setattr(v, "artifact", lambda tag, name, pin: fetched.append(name))
    monkeypatch.setattr(v, "fetch", lambda url: b"bad" if fault == "bootstrap" else b"bootstrap")
    if fault == "scope":
        old = audit.notice
        monkeypatch.setattr(audit, "notice", lambda *a: dict(old(*a), scope={}))
    if fault == "ok":
        block = publisher.audit(tmp_path, 123, notes)
        assert approvals == ["draft", "publish"] and set(fetched) == set(block["assets"])
        assert block["release_id"] == 123 and block["scope"] == v.SCOPE
    else:
        with pytest.raises(ValueError):
            publisher.audit(tmp_path, 123, notes)


@pytest.mark.contract
def test_capture_actual_candidate(tmp_path, monkeypatch, frozen):
    row = frozen["main"]
    event = tmp_path / "pr.json"
    pr: dict = {"number": 7}
    for side in ("base", "head"):
        pr[side] = dict(row[side], repo=dict(full_name=R))
    event.write_text(json.dumps(dict(pull_request=pr)))
    for key, value in dict(
        EVENT_PATH=str(event),
        REPOSITORY=R,
        REPOSITORY_ID="100",
        EVENT_NAME="pull_request",
        SHA=C,
        WORKFLOW_SHA=C,
        RUN_ID="10",
        RUN_ATTEMPT="1",
        JOB="gate",
    ).items():
        monkeypatch.setenv("GITHUB_" + key, value)
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setattr(gate.platform, "python_version", lambda: "3.12.14")
    monkeypatch.setattr(
        gate.subprocess,
        "check_output",
        lambda args, **kw: "uv 0.12.9" if args[0] == "uv" else "f" * 40,
    )
    gate.capture(row, C)
    assert gate.parse((tmp_path / "evidence.json").read_bytes()) == {
        k: v
        for k, v in row.items()
        if k not in {"artifact", "job_id", "workflow_id", "app_id", "conclusion", "merged"}
    }
    with pytest.raises(OSError):
        monkeypatch.setenv("RUNNER_TEMP", str(event))
        gate.capture(row, C)


@pytest.mark.component
@pytest.mark.parametrize("path", ["repos/demo", "graphql"])
@pytest.mark.parametrize("fault", ["unavailable", "rate_limited"])
def test_child_api_control(tmp_path, path, fault):
    import os
    import subprocess

    ci_candidate.adapters(tmp_path, tmp_path, A, tmp_path, dict(tag=TAG), {})
    code = (
        "import http.client; c=http.client.HTTPSConnection('api.github.com'); "
        f"c.request('GET','/{path}',headers={{'User-Agent':'control'}});print(c.getresponse().status)"
    )
    # -S suppresses site startup. Explicitly load the recorder before making the attempt.
    code = "import sitecustomize as s; assert s.http.client.HTTPSConnection is s.Fixture; " + code
    result = subprocess.run(
        [sys.executable, "-S", "-B", "-c", code],
        cwd=tmp_path,
        env=dict(os.environ, PYTHONPATH=str(tmp_path), SEEDANCE_API_FAULT=fault),
        capture_output=True,
        timeout=15,
    )
    if fault == "unavailable":
        assert result.returncode != 0 and b"API unavailable" in result.stderr
    else:
        assert result.returncode == 0 and result.stdout.strip() == b"429"
    counts = ci_candidate.network_counts((tmp_path / "requests").read_text().splitlines())
    assert counts == dict(rest=int(path != "graphql"), graphql=int(path == "graphql"), offline=0)


@pytest.mark.component
def test_forbidden_tunnel_fails_batch(tmp_path, network_guard):
    import socket

    from ci_network import observe

    with pytest.raises(ValueError, match="egress"), observe(tmp_path) as url:
        port = int(url.rsplit(":", 1)[1])
        network_guard.add(port)
        with socket.create_connection(("127.0.0.1", port), timeout=3) as channel:
            channel.sendall(b"CONNECT api.github.com:443 HTTP/1.0\r\n\r\n")
            assert b"403" in channel.recv(512)


def socket_event(pid, event, address, ticks=100):
    return ("socket", pid, event, dict(address=address, ticks=ticks, phase="1", status="zero"))


@pytest.mark.unit
@pytest.mark.parametrize(
    "fault",
    (
        "ok missing isolated wrong_parent native_ipv4 native_ipv6 offline "
        "no_proxy no_transport udp_only rollback_transport live"
    ).split(),
)
def test_native_children(fault):
    import os

    from ci_native_audit import verify_tree

    roots = list(enumerate(("setup", "bootstrap", "doctor", "upgrade", "rollback"), 1))
    events = []
    local = "02001f907f000001" + "00" * 8
    for pid, role in roots:
        events.append(
            ("start", pid, os.getpid(), {1: "uv.exe", 2: "python.exe"}.get(pid, "uvx.exe"))
        )
        if role == "setup" and fault != "no_proxy":
            events.append(socket_event(pid, 1018, local))
            if fault != "no_transport":
                events.append(
                    (
                        "transport",
                        pid,
                        42 if fault == "udp_only" else 12,
                        dict(address=local, ticks=99),
                    )
                )
        if role == "rollback" and fault == "rollback_transport":
            events.append(("transport", pid, 12, dict(address=local, ticks=99)))
        if role in ("doctor", "upgrade", "rollback"):
            for child, name in enumerate(("python.exe", "git.exe", "uv.exe"), 10):
                if fault == "missing" and child == 11:
                    continue
                events.append(("start", child, 999 if fault == "wrong_parent" else pid, name))
                if fault == "isolated" and child == 10:
                    events.append(socket_event(child, 1018, "020001bbcb007101" + "00" * 8))
                if fault == "native_ipv4" and child == 12:
                    events.append(socket_event(child, 1021, "020001bbcb007101" + "00" * 8))
                if fault == "native_ipv6" and child == 11:
                    events.append(
                        socket_event(child, 1007, "170001bb" + "00" * 4 + "20010db8" + "00" * 16)
                    )
                if fault == "offline" and role == "rollback":
                    events.append(socket_event(child, 1018, local))
                events.append(("end", child, 0, ""))
        if fault != "live":
            events.append(("end", pid, 0, ""))
    if fault == "ok":
        verify_tree(events, roots, 8080)
    else:
        with pytest.raises(ValueError):
            verify_tree(events, roots, 8080)


@pytest.mark.component
def test_labels_are_not_process_evidence(tmp_path, network_guard, monkeypatch):
    import socket
    from contextlib import contextmanager

    import ci_network

    @contextmanager
    def tunnel(host):
        left, right = socket.socketpair()
        right.close()
        with left:
            yield left

    monkeypatch.setattr(ci_network, "tunnel", tunnel)
    (tmp_path / "children").write_text("online\noffline\n")
    with pytest.raises(ValueError, match="Missing native"), ci_network.observe(tmp_path) as url:
        port = int(url.rsplit(":", 1)[1])
        network_guard.add(port)
        with socket.create_connection(("127.0.0.1", port), timeout=4) as client:
            client.sendall(b"CONNECT pypi.org:443 HTTP/1.0\r\n\r\n")
            assert b"200" in client.recv(512)


@pytest.mark.unit
def test_missing_native_observer(tmp_path, monkeypatch):
    import ci_native_audit as native

    monkeypatch.delenv("CANDIDATE_RUNNER_ENVIRONMENT", raising=False)
    with pytest.raises(ValueError, match="dedicated"), native.capture(tmp_path, 8080):
        pytest.fail("missing audit must not start a candidate")


@pytest.mark.component
def test_native_event_projection(tmp_path):
    import subprocess

    script = Path(__file__).resolve().parents[1] / "scripts/ci_native_events.ps1"
    result = subprocess.check_output(
        [
            "pwsh",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            r"""
function Get-WinEvent {
    param($Path,[switch]$Oldest)
    $event=[pscustomobject]@{ProviderName="Microsoft-Windows-Kernel-Process";Id=1}
    $event | Add-Member ScriptMethod ToXml {
        '<Event><EventData><Data Name="ProcessID">22</Data>
<Data Name="ParentProcessID">11</Data>
<Data Name="ImageName">C:\private\git.exe</Data></EventData></Event>'
    }
    $event
    $afd=[pscustomobject]@{ProviderName="Microsoft-Windows-Winsock-AFD";Id=1018;ProcessId=22;TimeCreated=[datetime]::new(100,[DateTimeKind]::Utc)
    Properties=@([pscustomobject]@{Value=1},[pscustomobject]@{Value=259},
    [pscustomobject]@{Value=16},
    [pscustomobject]@{Value=[byte[]](2,0,31,144,127,0,0,1,0,0,0,0,0,0,0,0)},
    [pscustomobject]@{Value=[byte[]](2,0,1,187,203,0,113,1,0,0,0,0,0,0,0,0)})}
    $afd | Add-Member ScriptMethod ToXml {
        '<Event><EventData><Data Name="EnterExit">1</Data><Data Name="Status">259</Data>
<Data Name="AddressLen">16</Data><Data Name="Address">...</Data>
<Data Name="Extra">private</Data></EventData></Event>'
    }
    $afd
    $afd.Properties[2].Value=15
    $afd
    $net=[pscustomobject]@{ProviderName="Microsoft-Windows-Kernel-Network";Id=12;Version=0;ProcessId=999;TimeCreated=$afd.TimeCreated;Properties=@(
        [pscustomobject]@{Value=[uint16]0x901f},
        [pscustomobject]@{Value=[uint32]0x0100007f},
        [pscustomobject]@{Value=[uint32]22},
        [pscustomobject]@{Value=[uint32]777})}
    $net | Add-Member ScriptMethod ToXml {
        '<Event><EventData><Data Name="dport"/><Data Name="daddr"/>
<Data Name="PID"/><Data Name="saddr"/></EventData></Event>'
    }
    $net
    $net.Id=58
    $net.Properties[1].Value=[Net.IPAddress]::IPv6Loopback.GetAddressBytes()
    $net
    $event.Id=2
    $event
}
& """
            + "'"
            + str(script).replace("'", "''")
            + "' synthetic",
        ],
        cwd=tmp_path,
        text=True,
        timeout=30,
    )
    assert [json.loads(line) for line in result.splitlines()] == [
        ["start", 22, 11, "git.exe"],
        [
            "socket",
            22,
            1018,
            dict(
                address="02001F907F0000010000000000000000", ticks=100, phase="1", status="pending"
            ),
        ],
        ["socket", 22, 1018, dict(address="", ticks=100, phase="1", status="pending")],
        ["transport", 22, 12, dict(address="02001F907F0000010000000000000000", ticks=100)],
        ["transport", 22, 58, dict(address="17001F90" + "00" * 19 + "01" + "00" * 4, ticks=100)],
        ["end", 22, 0, ""],
    ]


@pytest.mark.component
@pytest.mark.parametrize("fault", ["loss", "empty", "interrupted"])
def test_trace_teardown_without_live_session(tmp_path, monkeypatch, fault):
    import ci_native_audit as native

    for key, value in (
        ("CANDIDATE_RUNNER_ENVIRONMENT", "github-hosted"),
        ("RUNNER_OS", "Windows"),
        ("RUNNER_ARCH", "X64"),
    ):
        monkeypatch.setenv(key, value)
    calls = []
    trace = tmp_path / "case.etl"

    def simulate(args, **kw):
        calls.append(args[:3])
        if args[1] == "create":
            trace.touch()
            assert "-pf" in args
            assert "Microsoft-Windows-Kernel-Network" in (tmp_path / "providers.txt").read_text()

    def finish(name):
        calls.append(["finish", name])
        if fault == "loss":
            raise ValueError("loss")

    monkeypatch.setattr(native.subprocess, "run", simulate)
    monkeypatch.setattr(native.subprocess, "check_output", lambda *a, **kw: "")
    monkeypatch.setattr(native, "finish", finish)
    with pytest.raises(
        ValueError,
        match={"loss": "loss", "empty": "Missing launch", "interrupted": "interrupted"}[fault],
    ):
        with native.capture(tmp_path, 8080):
            if fault == "interrupted":
                raise ValueError("interrupted")
    assert calls[0] == ["logman", "create", "trace"] and calls[1][0] == "finish"
    if fault == "loss":
        assert calls[-1] == ["logman", "stop", calls[1][1]]
    assert not trace.exists() and not (tmp_path / "providers.txt").exists()


@pytest.mark.unit
@pytest.mark.parametrize(
    "fault",
    [
        "clean",
        "empty_middle",
        "partial_middle",
        "orphan",
        "split",
        "upgrade_missing",
        "pid_overlap",
        "late_child",
        "late_proxy",
        "noise",
        "no_exit",
        "bad_root",
        "wrong_parent",
        "doctor_missing",
    ],
)
def test_per_launch_native_trace(fault):
    import os

    from ci_native_audit import verify_tree

    parent = os.getpid()
    roles = (
        "setup",
        "bootstrap",
        "doctor",
        "upgrade",
        "rollback",
        "upgrade",
        "rollback",
        "rollback",
    )
    # Windows may recycle a PID after exit, even for the same operation.
    roots = [(parent + 10, role) for role in roles]
    events = []
    local = "02001f907f000001" + "00" * 8
    external = "020001bbcb007101" + "00" * 8
    delayed = parent + 100
    for index, (pid, role) in enumerate(roots):
        image = {"setup": "uv.exe", "bootstrap": "python.exe"}.get(role, "uvx.exe")
        if fault == "bad_root" and index == 6:
            image = "other.exe"
        events.append(("start", pid, parent, image))
        if role == "setup":
            events.append(socket_event(pid, 1018, local))
            events.append(("transport", pid, 12, dict(address=local, ticks=99)))
        elif role != "bootstrap":
            for j, name in enumerate(("python.exe", "git.exe", "uv.exe")):
                child = parent + 20 + j
                if index == 6 and fault in ("empty_middle", "orphan"):
                    if fault == "orphan":
                        events.append(socket_event(child, 1018, external))
                    continue
                if fault == "split" and role == "rollback" and j != (4, 6, 7).index(index):
                    continue
                if (
                    (fault == "partial_middle" and index == 6 and j == 2)
                    or (fault == "upgrade_missing" and index == 5 and j == 1)
                    or (fault == "doctor_missing" and index == 2)
                ):
                    continue
                owner = parent + 200 if fault == "wrong_parent" and index == 6 else pid
                events.append(("start", child, owner, name))
                if fault == "pid_overlap" and index == 6:
                    events.append(("start", child, pid, name))
                if fault == "late_child" and index == 4 and j == 2:
                    events.append(("start", delayed, child, "helper.exe"))
                if not (fault == "no_exit" and index == 7 and j == 1):
                    events.append(("end", child, 0, ""))
        if index == 4 and fault == "late_proxy":
            events.append(("start", delayed, pid, "helper.exe"))
        if index == 5 and fault in ("late_child", "late_proxy"):
            if fault == "late_proxy":
                events.append(socket_event(delayed, 1018, local))
            events.append(("end", delayed, 0, ""))
        events.append(("end", pid, 0, ""))
        if fault == "noise":
            events.extend(
                [
                    ("start", pid, parent + 200, "background.exe"),
                    socket_event(pid, 1018, external),
                    ("end", pid, 0, ""),
                ]
            )
    if fault in ("clean", "late_child", "noise"):
        verify_tree(events, roots, 8080)
    else:
        with pytest.raises(ValueError):
            verify_tree(events, roots, 8080)


@pytest.mark.unit
@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "missing",
        "mixed",
        "legacy",
        "offline_request",
        "swap",
        "partial",
        "unattributed",
        "direct",
    ],
)
def test_launch_log_isolation(tmp_path, fault):
    from ci_network import verify_children

    roots = [
        (101, role)
        for role in (
            "setup",
            "bootstrap",
            "doctor",
            "upgrade",
            "rollback",
            "upgrade",
            "rollback",
            "rollback",
        )
    ]
    base = f"online github.com/{R}/releases/download/{TAG}/"
    for i, (_, role) in enumerate(roots):
        if role in ("doctor", "upgrade", "rollback"):
            (tmp_path / f"children-{i}").write_text("offline" if role == "rollback" else "online")
        if role in ("bootstrap", "upgrade"):
            assets = [v.SUMS, v.PROOF]
            if role == "bootstrap":
                assets.append(ZIP)
            (tmp_path / f"requests-{i}").write_text("\n".join(base + n for n in assets))
    if fault == "missing":
        (tmp_path / "children-6").unlink()
    if fault == "mixed":
        (tmp_path / "children-6").write_text("offline\nonline")
    if fault == "legacy":
        (tmp_path / "children").write_text("online\noffline")
    if fault == "offline_request":
        (tmp_path / "requests-6").write_text(base + v.PROOF)
    if fault == "swap":
        (tmp_path / "requests-3").unlink()
    if fault == "partial":
        (tmp_path / "requests-5").write_text(base + v.SUMS)
    if fault == "unattributed":
        (tmp_path / "requests").write_text(base + v.PROOF)
    if fault == "direct":
        (tmp_path / "children-4").write_text("offline\ndirect")

    def check():
        verify_children(tmp_path, roots)
        assert ci_candidate.verify_requests(tmp_path, roots, TAG, ZIP) == dict(
            rest=0, graphql=0, offline=0
        )

    if fault == "ok":
        check()
    else:
        with pytest.raises(ValueError):
            check()


@pytest.mark.component
def test_adapter_forwards_launch_to_descendants(tmp_path):
    import os
    import subprocess

    ci_candidate.adapters(tmp_path, tmp_path, A, tmp_path, dict(tag=TAG), {})
    for i in range(2):
        if i:
            (tmp_path / "offline").touch()
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys, subprocess; "
                "subprocess.run([sys.executable, '-B', '-c', 'pass'], check=True)",
            ],
            env=dict(os.environ, PYTHONPATH=str(tmp_path), SEEDANCE_AUDIT_SUFFIX=f"-{i}"),
            cwd=tmp_path,
            check=True,
            timeout=20,
        )
    from ci_network import verify_children

    verify_children(tmp_path, [(1, "doctor"), (1, "rollback")])


@pytest.mark.component
@pytest.mark.parametrize("ip", ["127.0.0.1", "127.0.0.2", "::1", "::ffff:127.0.0.1"])
def test_etw_loopback_sockaddr(ip):
    import ipaddress
    import struct

    from ci_native_audit import destination

    addr = ipaddress.ip_address(ip)
    v4 = addr.version == 4
    raw = struct.pack("<H", 2 if v4 else 23) + struct.pack(">H", 8080)
    raw += addr.packed + bytes(8) if v4 else bytes(4) + addr.packed + bytes(4)
    assert destination(raw.hex(), "fixture") == 8080


@pytest.mark.component
@pytest.mark.parametrize("event", [1018, 1021, 1007, 1013])
@pytest.mark.parametrize("status", ["nonzero", "pending", "zero"])
def test_etw_redaction_and_failed_attempts(event, status):
    import os

    from ci_native_audit import verify_tree

    roots = list(enumerate(("setup", "bootstrap", "doctor", "upgrade", "rollback"), 1))
    raw = "020001bbcb007101" + "00" * 8
    events = [
        ("start", 1, os.getpid(), "uv.exe"),
        ("start", 83871, 1, "private-token.exe"),
        ("socket", 83871, event, dict(address=raw, ticks=100, phase="1", status=status)),
    ]
    with pytest.raises(ValueError, match="Native direct egress") as error:
        verify_tree(events, roots, 8080)
    message = str(error.value)
    for allowed in (
        "outcome unverified",
        "launch=1 role=setup process=other node=child",
        f"event={event}/",
        f"enter_exit=1 status={status} family=ipv4",
        "port=https",
    ):
        assert allowed in message
    for private in (raw, "203.0.113.1", "private-token", "83871"):
        assert private not in message


@pytest.mark.component
@pytest.mark.parametrize("raw", ["", "not-a-secret" * 4, "00" * 16, "ff" * 16])
def test_etw_malformed_address_is_not_direct_evidence(raw):
    from ci_native_audit import destination

    with pytest.raises(ValueError, match="^Unknown socket address launch=2$"):
        destination(raw, "launch=2")


@pytest.mark.component
@pytest.mark.parametrize("failure", ["native", "proxy", "none"])
def test_roundtrip_result_waits_for_audits(monkeypatch, capsys, tmp_path, failure):
    from contextlib import contextmanager

    import ci_native_audit
    import ci_network

    @contextmanager
    def observe(*args):
        yield "http://127.0.0.1:8080"
        if failure == "proxy":
            raise ValueError("proxy rejected")

    @contextmanager
    def capture(*args):
        yield [(1, "setup")]
        if failure == "native":
            raise ValueError("native rejected")

    result = dict(case="candidate", source=A, target=B, bundle=C, tool="0.12.9")
    monkeypatch.setattr(ci_network, "observe", observe)
    monkeypatch.setattr(ci_native_audit, "capture", capture)
    monkeypatch.setattr(ci_candidate, "_exercise", lambda *args: result)
    args = (tmp_path, tmp_path, tmp_path, "uv", {})
    if failure == "none":
        assert ci_candidate.exercise(*args) == result
        assert capsys.readouterr().out.count("CANDIDATE_ROUNDTRIP_OK") == 1
    else:
        with pytest.raises(ValueError, match=failure + " rejected"):
            ci_candidate.exercise(*args)
        assert "ROUNDTRIP_OK" not in capsys.readouterr().out


@pytest.mark.component
@pytest.mark.parametrize(
    "case,expected",
    [
        ("before", "udp_send"),
        ("after", "udp_send"),
        ("edge", "udp_send"),
        ("tcp", "tcp_connect"),
        ("mixed", "ambiguous"),
        ("reuse", "unmatched"),
        ("sibling", "unmatched"),
        ("late", "unmatched"),
        ("port", "unmatched"),
        ("ip", "unmatched"),
        ("v6", "udp_send"),
        ("mapped", "udp_send"),
        ("absent", "unmatched"),
        ("only", "transport_only"),
    ],
)
def test_transport_correlation(case, expected):
    import os

    from ci_native_audit import ROOT_IMAGES, WINDOW_TICKS, verify_tree

    roots = list(enumerate(ROOT_IMAGES, 1))
    events = []
    for pid, role in roots[:4]:
        events.append(("start", pid, os.getpid(), ROOT_IMAGES[role]))
        if pid != 4:
            events.append(("end", pid, 0, ""))
    child = 83871
    start = ("start", child, 4, "uv.exe")
    events.append(start)
    raw = "0200c35008080808" + "00" * 8
    if case == "v6":
        raw = "1700c350" + "00" * 4 + "20010db8" + "00" * 16
    afd = "1700c350" + "00" * 14 + "ffff08080808" + "00" * 4 if case == "mapped" else raw
    event = socket_event(child, 1013, afd)
    if case not in ("before", "only"):
        events.append(event)
    if case == "reuse":
        events.extend([("end", child, 0, ""), start])
    if case == "sibling":
        child += 1
        events.append(("start", child, 4, "git.exe"))
    dest = (
        raw.replace("c350", "c351")
        if case == "port"
        else raw.replace("08080808", "08080404")
        if case == "ip"
        else raw
    )
    delta = {"edge": WINDOW_TICKS, "late": WINDOW_TICKS + 1, "before": -1}.get(case, 1)
    if case != "absent":
        kind = {"tcp": 12, "v6": 58}.get(case, 42)
        events.append(("transport", child, kind, dict(address=dest, ticks=100 + delta)))
    if case == "mixed":
        events.append(("transport", child, 12, dict(address=raw, ticks=105)))
    if case == "before":
        events.append(event)
    with pytest.raises(ValueError, match="Native direct egress") as exc:
        verify_tree(events, roots, 8080)
    message = str(exc.value)
    assert f"transport={expected}" in message and "launch=4 role=upgrade process=uv.exe" in message
    assert ("event=42/udp_send" if case == "only" else "event=1013/sendmsg") in message
    for secret in (raw, afd, "83871", "50000", "8.8.8.8", "2001:db8"):
        assert secret not in message


@pytest.mark.unit
@pytest.mark.parametrize(
    "event,ticks,address",
    [
        (12, None, "02001f907f000001" + "00" * 8),
        (42, False, "02001f907f000001" + "00" * 8),
        (58, 1, "02001f907f000001" + "00" * 8),
        (28, 1, "invalid-private"),
        (43, 1, "invalid-private"),
    ],
)
def test_invalid_transport(event, ticks, address):
    import os

    from ci_native_audit import ROOT_IMAGES, verify_tree

    roots = list(enumerate(ROOT_IMAGES, 1))
    with pytest.raises(ValueError, match="timestamp|family|address|Unknown native event") as exc:
        verify_tree(
            [
                ("start", 1, os.getpid(), "uv.exe"),
                ("transport", 1, event, dict(address=address, ticks=ticks)),
            ],
            roots,
            8080,
        )
    assert address not in str(exc.value)
