"""Synthetic evidence only. Never create filters or accounts on this host."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_candidate as candidate
import ci_operations as ops

pytestmark = pytest.mark.component


@pytest.mark.parametrize("tool", ["0.12.8", "0.12.9"])
def test_operation_order(tool, tmp_path):
    launches = ops.Launches(tmp_path, "source", tool)
    for operation in ops.sequence(tool):
        role, _, reject = operation.partition(":")
        if role == "rollback":
            (tmp_path / "offline").touch()
        else:
            (tmp_path / "offline").unlink(missing_ok=True)
        result = launches.run(
            role,
            [sys.executable, "-I", "-c", "import sys;sys.exit(" + str(int(bool(reject))) + ")"],
            env=os.environ,
            reject=bool(reject),
        )
        assert result.returncode == int(bool(reject))
    launches.verify()
    launches.operations[-1]["index"] = 0
    with pytest.raises(ValueError):
        launches.verify()


def test_missing_child(tmp_path):
    launches = ops.Launches(tmp_path, "source", "0.12.9")
    with pytest.raises(OSError):
        launches.run("setup", [tmp_path / "missing.exe"], env={})
    assert not launches.operations[0]["started"] and launches.active is None
    with pytest.raises(ValueError):
        launches.verify()
    launches.tunnels = 1
    with pytest.raises(ValueError, match="Overlapping"):
        with launches.operation("doctor"):
            pytest.fail("unattributed tunnel")


def test_fake_credentials(tmp_path):
    fake = tmp_path / "gh.exe"
    fake.touch()
    env = ops.member_env(
        tmp_path,
        dict(
            PATH=str(tmp_path),
            GH_TOKEN="fake",
            GITHUB_TOKEN="fake",
            GIT_ASKPASS="fake",
            NETRC="fake",
            UV_INDEX="fake",
        ),
    )
    assert "fake" not in env.values() and not env["PATH"]
    assert env["GIT_TERMINAL_PROMPT"] == "0" and env["GIT_CONFIG_VALUE_0"] == ""


def test_classification():
    events = [
        (1, "online", "API.GITHUB.com:443/repos/graphql"),
        (1, "online", "API.GITHUB.com:443/repos/graphql"),
        (2, "offline", "github.com/api/graphql?x"),
        (3, "online", "api.github.com/graphql"),
    ]
    assert ops.counts(events, candidate.REPOSITORY) == dict(rest=1, graphql=2, offline=1)
    for bad in [
        [],
        events + [(1, "offline", "api.github.com/graphql")],
        [(1, "online", "unknown/path")],
    ]:
        with pytest.raises(ValueError):
            ops.counts(bad, candidate.REPOSITORY)


def controls():
    return dict(
        proxy=["forward", "deny", "deny", "deny"],
        **{
            af: {
                proto: {who: ["reachable"] + ["policy_denied"] * 4 for who in ("parent", "child")}
                for proto in ("tcp", "udp")
            }
            for af in ("ipv4", "ipv6")
        },
    )


@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "unknown",
        "rest",
        "graphql",
        "offline",
        "leak",
        "phase",
        "wrong_group",
        "acquisition",
        "asset_count",
        "missing",
        "wrong_launch",
        "outcome",
        "start",
        "end",
        "forwarding",
        "schema",
        "mixed",
        "duplicate",
        "negative",
        "physical",
        "checks",
        "tool",
        "mode",
        "wrongtype",
    ],
)
def test_missing_evidence(fault):
    import ci_network_evidence as net
    from ci_simulation import simulated_proof
    from scoped_platform import functional

    proof = simulated_proof(candidate.REPOSITORY, "v0.1.3", "a" * 40, {}, "a" * 64)
    rows = [dict(tool=u, source=r["sha"]) for u in ("0.12.9", "0.12.8") for r in candidate.SOURCES]
    report = functional(proof, rows)
    group = report["groups"][3]
    op = group["operations"][3]
    interval = group["intervals"][1]
    if fault == "success":
        assert net.validate(report, proof, rows) is None
        return
    if fault in ("rest", "graphql", "offline"):
        op[fault] = 1
    if fault == "wrongtype":
        op["rest"] = False
    if fault == "unknown":
        op["rest"] = None
    if fault == "leak":
        op["address"] = "private-test-marker"
    if fault == "phase":
        op["phase"] = "offline"
    if fault == "outcome":
        op["outcome"] = "ok"
    if fault == "asset_count":
        op["assets"] = 0
    if fault == "acquisition":
        group["resources"]["rest"] = 1
    if fault == "tool":
        group["resources"]["uv"] = "0.12.9"
    if fault == "mode":
        group["fault"]["graphql"] = "unavailable"
    if fault == "checks":
        group["checks"]["new-data"] = False
    if fault == "missing":
        group["intervals"].pop()
    if fault == "wrong_group":
        group["case"] = report["groups"][0]["case"]
    if fault == "wrong_launch":
        group["operations"][3] = group["operations"][5]
    if fault in ("start", "end"):
        interval[fault] = 4
    if fault == "forwarding":
        interval["forwarding"] = True
    if fault == "schema":
        report["schema"] = 2
    if fault == "mixed":
        report["binding"]["attempt"] = 3
    if fault == "duplicate":
        report["groups"][1] = group
    if fault == "negative":
        report["controls"].pop("quota")
    if fault == "physical":
        report["coverage"] = "physical"
    with pytest.raises(ValueError) as exc:
        net.validate(report, proof, rows)
    assert "private-test-marker" not in str(exc.value)


def test_guard_on_developer(monkeypatch):
    import ci_isolation as guard

    monkeypatch.delenv("SEEDANCE_WFP_PROBE", raising=False)
    monkeypatch.setattr(guard.subprocess, "Popen", lambda *a, **kw: pytest.fail("launched"))
    with pytest.raises(ValueError, match="authorized"), guard.session("fake", "name", "sid"):
        pytest.fail("session")


@pytest.mark.parametrize(
    "fault",
    [
        "create_identity",
        "install",
        "baseline",
        "check",
        "drain",
        "monitor",
        "timeout",
        "cancel",
        "quarantine",
        "drift",
        "direct",
        "ok",
    ],
)
def test_boundary_lifecycle(fault):
    from unittest.mock import MagicMock

    import ci_isolation as iso

    driver = MagicMock()
    driver.controls.return_value = controls()
    driver.external_attempts.return_value = int(fault == "direct")
    driver.continuous.return_value = fault != "drift"
    if fault == "quarantine":
        driver.rescan.side_effect = ValueError()
    if fault in ("create_identity", "install", "baseline", "check", "drain", "monitor"):
        getattr(driver, fault).side_effect = ValueError()

    def exercise():
        with iso.isolated_case(driver), iso.offline(driver):
            if fault == "cancel":
                raise KeyboardInterrupt
            if fault == "timeout":
                raise TimeoutError

    if fault == "ok":
        exercise()
    else:
        with pytest.raises((ValueError, KeyboardInterrupt, TimeoutError)):
            exercise()
    assert driver.quarantine.called == (fault == "quarantine")
    assert [
        c[0]
        for c in driver.method_calls
        if c[0] in ("stop_tree", "close_proxy", "release", "remove_identity", "rescan")
    ] == ["stop_tree", "close_proxy", "release", "remove_identity", "rescan"]


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "timeout",
        "target",
        "prior",
        "route",
        "unknown",
        "drift",
        "escape",
        "missing_parent",
        "no_admin",
        "partial",
        "cancel",
    ],
)
def test_probe(tmp_path, monkeypatch, fault):
    from contextlib import contextmanager
    from unittest.mock import MagicMock

    import ci_isolation as iso

    platform = MagicMock()
    platform.elevated.return_value = fault != "no_admin"
    platform.disposable.return_value = platform.restricted.return_value = True
    platform.create_identity.return_value = "name", "sid"
    platform.binary_digest.return_value = "image"

    def sample(phase):
        first = phase == "before_policy"
        result: dict = dict(
            phase=phase,
            destination="endpoint",
            binary="image",
            identity="sid",
            parent=1,
            child=2,
            child_of=1,
            child_identity="sid",
            child_binary="image",
            independent=True,
            filter_match=True,
            proxy="forward" if phase == "proxy_only" else "deny",
        )
        for af in ("ipv4", "ipv6"):
            result[af] = {
                proto: dict.fromkeys(("parent", "child"), "echo" if first else "policy_denied")
                for proto in ("tcp", "udp")
            }
        if fault == "route":
            result["ipv6"] = dict(route_table="absent", socket="network_unreachable")
        if fault == "unknown":
            result["ipv6"] = "no_route"
        if first and fault == "prior":
            result["ipv4"]["tcp"]["parent"] = "prior_policy_denied"
        if phase == "during":
            if fault == "missing_parent":
                result.update(parent=None, child_of=None)
            if fault == "timeout":
                result["ipv4"]["udp"]["child"] = "timeout"
            if fault == "target":
                result["destination"] = "different"
            if fault == "escape":
                result["child_identity"] = "other"
            if fault == "drift":
                result["filter_match"] = False
        return result

    platform.sample.side_effect = sample

    @contextmanager
    def fake(*args):
        if fault == "partial":
            raise ValueError("partial")
        yield lambda: None

    monkeypatch.setattr(iso, "session", fake)
    env = dict(
        CANDIDATE_RUNNER_ENVIRONMENT="github-hosted",
        RUNNER_OS="Windows",
        RUNNER_ARCH="X64",
        GITHUB_ACTIONS="true",
        SEEDANCE_WFP_PROBE="authorized",
    )

    def run():
        with iso.probe(platform, tmp_path, env) as report:
            iso.validate_controls(report)
            if fault == "cancel":
                raise KeyboardInterrupt

    if fault in ("ok", "prior", "route"):
        run()
    else:
        with pytest.raises((ValueError, KeyboardInterrupt)):
            run()
    if fault == "no_admin":
        platform.create_identity.assert_not_called()
    else:
        platform.remove_identity.assert_called_once()
        platform.rescan.assert_called_once()
        if fault != "partial":
            platform.stop_tree.assert_called_once()


@pytest.mark.parametrize(
    "fault", ["ok", "id", "root", "instance", "before", "state", "output", "seal", "materials"]
)
def test_preflight(tmp_path, fault):
    import json

    app = tmp_path / "app"
    local = tmp_path / "state"
    ident = "a" * 32
    base = local / "ZhenzhenMaintenance" / ident
    base.mkdir(parents=True)
    (app / ".git").mkdir(parents=True)
    rec = dict(
        id=ident,
        root=str(app),
        instance=(app / ".git").stat().st_ino,
        before="source",
        after="target",
        state=str(local),
        output=str(tmp_path),
        items={"a": 1},
    )
    if fault in rec:
        rec[fault] = "other"
    path = base / "manifest.json"
    path.write_text(json.dumps(rec))
    (base / "seal").write_bytes(b"" if fault == "seal" else b"fake")
    if fault != "materials":
        (base / "files").mkdir()
    args = (path, ident, app, "source", "target", local, tmp_path, local)
    if fault == "ok":
        candidate.verify_backup(*args)
    else:
        with pytest.raises(ValueError):
            candidate.verify_backup(*args)


def test_proxy_ownership(tmp_path):
    group = ops.Launches(tmp_path, "source", "0.12.9")
    with group.operation("setup") as first:
        assert group.open_tunnel(first)
        group.close_tunnel()
        first.update(started=True, outcome="ok")
    with group.operation("upgrade") as next_op:
        assert not group.open_tunnel(first)
        assert group.open_tunnel(next_op)
        next_op.update(started=True, outcome="ok")
        group.close_tunnel()
    assert first["connections"] == next_op["connections"] == 1


@pytest.mark.parametrize("kind", ["credential", "absent", "digest", "unexpected", "api", "offline"])
def test_real_fixture_refusal(tmp_path, kind):
    import subprocess

    candidate.adapters(tmp_path, tmp_path, "a" * 40, tmp_path, dict(tag="v0.1.3"), {})
    prefix = f"/{candidate.REPOSITORY}/releases/download/v0.1.3/"
    env = ops.member_env(tmp_path, dict(os.environ, GH_TOKEN="fake-secret"))
    env["PYTHONPATH"] = str(tmp_path)
    if kind == "offline":
        (tmp_path / "offline").touch()
    if kind == "credential":
        (tmp_path / ".netrc").write_text("fake-secret")
        body = "open('.netrc').read()"
    else:
        host = "api.github.com" if kind == "api" else "github.com"
        path = "/latest" if kind == "unexpected" else prefix + "SHA256SUMS.txt"
        if kind == "digest":
            (tmp_path / "SHA256SUMS.txt").write_text("changed")
        body = f"""c=s.Fixture('{host}')
c.request('GET','{path}',headers=dict())
data=c.getresponse().read()
""".replace("dict()", "{'User-Agent':'control'}")
        if kind in ("digest", "absent"):
            (tmp_path / "bootstrap.py").write_bytes(
                (candidate.PACKAGE / "bootstrap.py").read_bytes()
            )
            body = (
                "import bootstrap; bootstrap.artifact('v0.1.3',"
                "'SHA256SUMS.txt',dict(size=7,sha256='a'*64))"
            )
    result = subprocess.run(
        [sys.executable, "-S", "-B", "-c", "import sitecustomize as s\n" + body],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode and b"fake-secret" not in result.stderr
    if kind == "credential":
        assert (tmp_path / "children").read_text().strip() == "credential"
    else:
        records = (tmp_path / "requests").read_text().splitlines()
        assert len(records) == (2 if kind == "absent" else 1) and "fake-secret" not in records[0]
        if kind in ("digest", "absent"):
            assert (b"BAD_DOWNLOAD" if kind == "digest" else b"NETWORK_FAILURE") in result.stderr
        if kind == "api":
            assert candidate.network_counts(records)["rest"] == 1
        if kind == "offline":
            assert candidate.network_counts(records)["offline"] == 1


@pytest.mark.parametrize("fault", ["success", "etw", "early_exit", "wrong_group"])
def test_optional_diagnostic(fault, tmp_path, monkeypatch, capsys):
    from contextlib import nullcontext
    from unittest.mock import MagicMock

    import ci_native_audit
    import ci_network
    from ci_simulation import simulated_proof

    driver = MagicMock()
    driver.requires_etw = fault == "etw"
    proof = simulated_proof(candidate.REPOSITORY, "v0.1.3", "a" * 40, {}, "a" * 64)
    row = dict(case="candidate", source="a" * 40, target="b" * 40, bundle="c" * 64, tool="0.12.9")
    from scoped_platform import functional

    group = functional(proof, [row])["groups"][0]
    driver.finish_group.return_value = group
    capture = MagicMock(return_value=nullcontext([]))
    monkeypatch.setattr(ci_native_audit, "capture", capture)
    monkeypatch.setattr(ci_network, "observe", lambda *a: nullcontext("http://127.0.0.1:80"))

    def run(*args):
        launches = args[-1]
        launches.group = (row["source"], row["tool"])
        for item in group["operations"]:
            launches.append((10, item["role"]))
            launches.operations.append(dict(item))
        if fault == "early_exit":
            launches.pop()
        if fault == "wrong_group":
            group["case"] = "other"
        return row

    monkeypatch.setattr(candidate, "_exercise", run)
    args = (tmp_path, tmp_path, tmp_path, None, row)
    if fault in ("early_exit", "wrong_group"):
        with pytest.raises(ValueError):
            candidate.exercise(*args, boundary=driver)
        assert "_OK" not in capsys.readouterr().out
    else:
        assert candidate.exercise(*args, boundary=driver) == row
    assert capture.call_count == int(driver.requires_etw)
    tools = driver.prepare_tools.call_args.args[0]
    assert tools["GIT_CONFIG_NOSYSTEM"] == "1" and "GITHUB_TOKEN" not in tools
    assert Path(tools["UV_CACHE_DIR"]).is_relative_to(tmp_path)


@pytest.mark.parametrize(
    "fault", ["ok", "wrong", "insecure", "token", "role", "remote", "no_manifest"]
)
def test_pinned_invocation(tmp_path, fault):
    import hashlib

    image = tmp_path / "uvx.exe"
    image.write_bytes(b"initial")
    tools = {"uvx": (image, hashlib.sha256(image.read_bytes()).hexdigest())}
    env = {}
    args = [
        image,
        "--no-config",
        "--offline",
        "--python",
        "python",
        "--no-index",
        "--find-links",
        "dir",
        "--from",
        "wheel",
        "seedance-maintenance",
        "rollback",
        "--manifest",
        "local",
    ]
    if fault == "wrong":
        image.write_bytes(b"substitution")
    if fault == "insecure":
        args.append("--allow-insecure-host=pypi.org")
    if fault == "token":
        env["GH_TOKEN"] = "fake"
    if fault == "role":
        args[11] = "upgrade"
    if fault == "remote":
        args[9] = "https://example.invalid/other"
    if fault == "no_manifest":
        args.pop(-2)
    if fault == "ok":
        ops.check_command("rollback", args, env, tools)
    else:
        with pytest.raises(ValueError):
            ops.check_command("rollback", args, env, tools)


def test_lost_controller():
    from threading import Event
    from unittest.mock import MagicMock

    import ci_isolation as iso

    stopped = Event()
    driver = MagicMock()
    driver.check.side_effect = BrokenPipeError("private-test-marker")
    driver.stop_tree.side_effect = stopped.set
    with pytest.raises(ValueError, match="Lost policy") as failure, iso.watchdog(driver, 0.01):
        assert stopped.wait(3)
    assert "private-test-marker" not in str(failure.value)


@pytest.mark.parametrize("protocol", ["tcp", "udp"])
@pytest.mark.parametrize("family", ["ipv4", "ipv6"])
def test_dynamic_scope(protocol, family):
    # Verify the native transaction and evaluate its two conjunctive conditions.
    source = (Path(candidate.__file__).parent / "ci_wfp.cpp").read_text()
    assert "FWPM_SESSION_FLAG_DYNAMIC" in source and "FWP_ACTION_PERMIT" not in source
    assert "FWPM_LAYER_ALE_AUTH_CONNECT_V" + family[-1] in source
    assert "FWPM_CONDITION_ALE_USER_ID" in source and "FWP_MATCH_FLAGS_NONE_SET" in source
    assert "FWP_CONDITION_FLAG_IS_LOOPBACK" in source and "FWPM_CONDITION_IP_PROTOCOL" not in source
    assert "FWP_ACTION_BLOCK" in source and "FwpmTransactionCommit0" in source
    import ci_isolation

    assert "conditions[0].matchType=FWP_MATCH_EQUAL" in source
    assert "conditions[0].conditionValue.sd=sd" in source
    assert "rule.numFilterConditions=2" in source
    assert "D:(A;;CC;;;" in source and ")+argv[2]" in source
    data = controls()
    data[family][protocol]["child"][2] = "echo"
    with pytest.raises(ValueError):
        ci_isolation.validate_controls(data)


@pytest.mark.parametrize(
    "fault", ["stop_tree", "close_proxy", "release", "remove_identity", "rescan"]
)
def test_unsafe_teardown(fault):
    from unittest.mock import MagicMock

    from ci_isolation import cleanup

    platform = MagicMock()
    getattr(platform, fault).side_effect = OSError("secret-path")
    with pytest.raises(ValueError, match=fault) as caught:
        cleanup(platform)
    assert "secret" not in str(caught.value)
    assert platform.release.called == (fault != "stop_tree")
    assert platform.remove_identity.called == (fault not in ("stop_tree", "release"))
    platform.rescan.assert_called_once()
    platform.quarantine.assert_called_once()


@pytest.mark.parametrize("fault", ["rest", "mixed", "missing", "offline", "phase", "duplicate"])
def test_scoped_failure_receipt(tmp_path, fault):
    import json

    from ci_scoped import Case, Runner

    runner = Runner(tmp_path)
    runner.ordinal = 2
    case = Case(runner, tmp_path, "0.12.9", {})
    api = "online api.github.com/repos/private?fake-secret"
    asset = f"online github.com/{candidate.REPOSITORY}/releases/download/v0.1.3/SHA256SUMS.txt"
    lines = {
        "rest": [api, api],
        "mixed": [api, "online private.invalid/key"],
        "missing": [asset],
        "offline": [asset.replace("online", "offline")],
        "phase": [asset],
        "duplicate": [asset, asset],
    }[fault]
    (tmp_path / "requests-3").write_text("\n".join(lines))
    if fault != "missing":
        (tmp_path / "attempts-3").write_text(
            "\n".join(
                f"{0 if fault == 'duplicate' else i:032x} {line}" for i, line in enumerate(lines)
            )
        )
    with pytest.raises((ValueError, FileNotFoundError)):
        case.audit_requests(
            dict(index=3, phase="offline" if fault in ("phase", "offline") else "online")
        )
    path = tmp_path / "failure.json"
    runner.write_failure(path)
    assert all(
        x not in path.read_text() for x in ("private", "fake-secret", "github", "SHA256SUMS")
    )
    info = json.loads(path.read_text())["failure"]
    assert info["operation"] == 3 and info["group"] == 2
    assert info["rest"] == {"rest": 2, "mixed": 1, "offline": 0}.get(fault)
    assert info["offline"] == {"offline": 1, "rest": 0}.get(fault)
    assert info["reason"] == ("failed" if fault in ("rest", "mixed", "offline") else "unknown")


@pytest.mark.parametrize(
    "fault",
    [
        "fresh",
        "reuse",
        "first",
        "expired",
        "digest",
        "changed",
        "recovery",
        "egress",
        "tls",
        "tool",
        "missing",
        "wrong",
        "unknown",
        "fake",
        "failure",
        "etw",
        "wfp",
        "resolved",
        "history",
        "tamper",
        "policy",
    ],
)
def test_physical_review(fault):
    import json

    import ci_network_evidence as net
    import ci_review as review
    from scoped_platform import record

    proof = dict(tag="v0.1.3", version="0.1.3", repository=candidate.REPOSITORY)
    matrix = json.loads((candidate.PACKAGE / "matrix.json").read_bytes())
    data = record(proof, matrix)
    test = data["test"]
    pin = review.code_pin()
    if fault in (
        "reuse",
        "first",
        "expired",
        "changed",
        "recovery",
        "egress",
        "tls",
        "tool",
        "unknown",
    ):
        if fault != "first":
            proof.update(tag="v0.1.4", version="0.1.4")
        data.update(mode="reuse", target=proof["tag"], unchanged=True)
    if fault in ("changed", "recovery", "egress", "policy"):
        data["alerts"] = [fault]
    if fault == "expired":
        test["expires"] = 5
    if fault == "digest":
        pin = "0" * 64
    if fault == "tls":
        data["conditions"]["certificates"] = "d" * 64
    if fault == "tool":
        test["inputs"]["tools"] = "e" * 64
    if fault == "missing":
        test["cases"].pop()
    if fault == "wrong":
        test["cases"][1] = test["cases"][0]
    if fault == "unknown":
        data["unchanged"] = False
    if fault == "fake":
        test["method"] = "proxy-log"
    if fault == "failure":
        test["cases"][0]["interrupted"] = "unknown"
    if fault in ("etw", "wfp"):
        data["required"] = [fault]
    if fault == "resolved":
        data["risk_resolved"] = False
    if fault == "history":
        data["history"]["paths"].pop("uv-sync")
    if fault != "tamper":
        data["test_sha256"] = net.digest(test)
    else:
        test["commit"] = "d" * 40
    if fault in ("fresh", "reuse"):
        assert review.assess(data, proof, matrix, pin, now=5) == net.digest(data)
    else:
        with pytest.raises(ValueError):
            review.assess(data, proof, matrix, pin, now=5)


@pytest.mark.parametrize(
    "fault", ["old", "skip", "enabled", "active", "marker", "attempt", "tools", "unknown", "normal"]
)
def test_recovery_step_and_failure_file(tmp_path, fault, monkeypatch):
    import json

    from ci_scoped import Case, Runner

    runner = Runner(tmp_path)
    runner.ordinal = 4
    case = Case(runner, tmp_path, "0.12.8", {})
    launches = ops.Launches(tmp_path, "source", "0.12.8")
    case.attach("local", launches)
    marker = tmp_path / "offline"

    def step(ident, number):
        with case.offline(ident, "source"):
            marker.touch()
            for _ in range(number):
                launches.operations.append(
                    dict(role="rollback", phase="offline", connections=0, offline=0)
                )
        marker.unlink()

    launches.operations.extend([{}] * 4)
    step("first", 1)
    launches.operations.append({})
    if fault == "normal":
        step("second", 3)
        assert [(r["start"], r["end"]) for r in case.intervals] == [(4, 4), (6, 8)]
        return
    with pytest.raises(ValueError):
        if fault in ("tools", "unknown"):
            monkeypatch.setattr(
                case,
                "acquire",
                lambda env: dict(rest=3 if fault == "tools" else None, graphql=0, offline=0),
            )
            case.prepare_tools({})
        else:
            if fault == "skip":
                case.intervals.clear()
            with case.offline("first" if fault == "old" else "second", "source"):
                if fault != "marker":
                    marker.touch()
                if fault == "enabled":
                    case.enabled = True
                launches.operations.append(
                    dict(
                        role="rollback",
                        phase="offline",
                        connections=int(fault == "active"),
                        offline=2 if fault == "attempt" else 0,
                    )
                )
    path = tmp_path / "roundtrips.json"
    runner.write_failure(path)
    info = json.loads(path.read_bytes())["failure"]
    assert info["group"] == 4
    assert "source" not in path.read_text() and "first" not in path.read_text()
    if fault == "tools":
        assert info["rest"] == 3 and info["stage"] == "tools"
    if fault == "attempt":
        assert info["offline"] == 2 and info["stage"] == "isolation"
    if fault == "unknown":
        assert info["rest"] is None and info["reason"] == "unknown"


def test_wrong_column_at_child_boundary(tmp_path):
    """Replay all 27 wrong-mode launches. No real HTTP client or CI write."""
    import subprocess

    from ci_scoped import Case, Runner

    runner = Runner(tmp_path)
    checked = 0
    for ordinal in range(4, 7):
        home = tmp_path / str(ordinal)
        home.mkdir()
        runner.ordinal = ordinal
        case = Case(runner, home, "0.12.8", {})
        candidate.adapters(home, home, "", home, dict(tag="v0.1.3"), {})
        env = ops.member_env(home, os.environ)
        env.update(SCOPED_REQUEST_IDS="1", SEEDANCE_API_FAULT="unavailable")
        for i, label in enumerate(ops.sequence(case.tool)):
            entry = dict(index=i, role=label.partition(":")[0], phase="online")
            env["SEEDANCE_AUDIT_SUFFIX"] = f"-{i}"
            launches = ops.Launches(home, "source", case.tool)
            launches.active = entry
            case.attach("local", launches)
            with pytest.raises(ValueError, match="Unexpected API mode"):
                case.spawn_member([], env=env)
            if i:
                subprocess.run(
                    [sys.executable, "-B", "-S", "-c", "import sitecustomize"],
                    cwd=home,
                    env=env,
                    check=True,
                    timeout=10,
                )
                with pytest.raises(ValueError, match="wrong API control"):
                    case.observe_launch(entry, 101)
            assert runner.failure["group"] == ordinal and runner.failure["operation"] == i
            checked += 1
    assert checked == 27
