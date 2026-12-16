"""Replay an already accepted task. No live provider or original upload required."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from zhenzhen_seedance_video.admission import AdmissionService
from zhenzhen_seedance_video.cleanup import CleanupService
from zhenzhen_seedance_video.config import load_configuration
from zhenzhen_seedance_video.production import ProductionAdapter
from zhenzhen_seedance_video.queries import Queries
from zhenzhen_seedance_video.scheduler import Scheduler
from zhenzhen_seedance_video.storage import Database, StorageError
from zhenzhen_seedance_video.task_state import StateError

pytestmark = pytest.mark.release_only

BODY = (
    Path(__file__).parent / "fixtures/provider/failure-observed/query-failure.json"
).read_bytes()
RID = "task_anon_domestic_01"
MODEL = "seedance-2.0-fast-multi"
EXTREME = b"1e999999999999999999999"


class Replay:
    def __init__(self):
        self.calls = []
        self.body = BODY
        self.status = 200
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.release.set()

    async def request(self, method, url, **kwargs):
        self.calls.append(method)
        if method == "POST":
            return 200, json.dumps(
                dict(id="new", object="video", model=kwargs["json"]["model"], status="queued")
            ).encode()
        assert method == "GET" and url.endswith("/v1/video/generations/" + RID)
        self.entered.set()
        await self.release.wait()
        return self.status, self.body


@pytest.fixture
async def case(monkeypatch, tmp_path):
    monkeypatch.setenv("ZHENZHEN_SEEDANCE_API_KEY", "synthetic")
    monkeypatch.setenv("ZHENZHEN_SEEDANCE_EXECUTION_MODE", "provider")
    monkeypatch.setenv("ZHENZHEN_SEEDANCE_GENERATION_CONCURRENCY", "2")
    config = load_configuration()
    db = Database(config.state_dir)
    net = Replay()
    adm = AdmissionService(db, config, "B")
    engine = Scheduler(
        db,
        config,
        "B",
        ProductionAdapter(net, db),
        leases=SimpleNamespace(network_allowed=True, dispatch_allowed=True),
    )
    service = CleanupService(db, config)
    original = tmp_path / "input.png"
    await asyncio.to_thread(original.write_bytes, b"original")
    try:
        task = await adm.submit(
            "key",
            {
                "model": MODEL,
                "prompt": "test",
                "metadata": {
                    "content": [
                        {"type": "image_url", "image_url": {"url": {"local_path": str(original)}}}
                    ]
                },
            },
        )
        tid = task["task_id"]
        await db.execute(
            lambda c: (
                c.execute(
                    """UPDATE tasks SET stage='tracking',remote_state='running',
                   remote_id=?,generation_slot_held=1,tracking_round=1""",
                    (RID,),
                ).rowcount
            )
        )
        path = await db.execute(
            lambda c: c.execute("SELECT managed_path FROM material_copies").fetchone()[0]
        )
        yield SimpleNamespace(
            db=db,
            net=net,
            engine=engine,
            adm=adm,
            cleanup=service,
            tid=tid,
            original=original,
            managed=Path(path),
            queries=Queries(db, config),
        )
    finally:
        await engine.close()
        await service.close()
        await adm.close()
        await db.close()


async def jobs(db):
    return await db.execute(
        lambda c: [tuple(r) for r in c.execute("SELECT * FROM cleanup_jobs")], write=False
    )


async def poll_now(case):
    # Make the query due independently of sub-microsecond timestamp rounding.
    await case.engine._budget(await case.engine._row(case.tid))
    await case.db.execute(
        lambda c: (
            c.execute(
                "UPDATE attempts SET next_attempt_at=NULL WHERE phase='query_budget'"
            ).rowcount
        )
    )
    await case.engine.poll_due()


@pytest.mark.parametrize("amount", [b"0.0", b"-0.00", b"0e10"])
async def test_failure_zero_then_extreme_preserves_charge(case, tools, amount):
    case.net.body = BODY.replace(b'"amount": 0', b'"amount": ' + amount)
    first = await tools.refresh_task(case.tid)
    assert first["charge"] == {"state": "confirmed", "amount": "0", "currency": "¥"}
    case.net.body = BODY.replace(b'"amount": 0', b'"amount": ' + EXTREME)
    after = await tools.refresh_task(case.tid)
    assert after["query_succeeded"] and after["charge"] == first["charge"]
    assert after["charge_issue"]["field"] == "data.usage.amount"
    assert len(await jobs(case.db)) == 1


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("other", [True, False])
async def test_extreme_number_does_not_break_scheduler(case, tools, explicit, other):
    case.net.body = BODY.replace(b'"amount": 0', b'"amount": ' + EXTREME)
    if other:
        case.net.body = case.net.body.replace(
            b'"progress":', b'"extra":' + EXTREME + b',"progress":'
        )
    if explicit:
        await case.engine._attention(case.tid, "QUERY_RESPONSE_INVALID")
        result = await tools.refresh_task(case.tid)
        assert result["query_succeeded"] is not other
    else:
        await poll_now(case)
        result = await tools.get_task(case.tid)
    if other:
        assert result["query_diagnostic"]["details"] == {"reason": "RESPONSE_NUMBER_OUT_OF_RANGE"}
        assert result["remote_state"] == "running" and result["generation_slot_held"]
        assert not await jobs(case.db)
    else:
        assert result["stage"] == "settled" and result["remote_state"] == "failed"
        assert not result["generation_slot_held"] and len(await jobs(case.db)) == 1
        assert result["charge"]["state"] == "invalid"
        assert result["charge_issue"]["field"] == "data.usage.amount"
    next_task = await case.adm.submit("next", {"model": "seedance-2.0-mini-t2v", "prompt": "test"})
    assert await case.engine.dispatch() == [next_task["task_id"]]
    assert case.net.calls == ["GET", "POST"]


@pytest.mark.parametrize("explicit", [True, False])
async def test_atomic_settlement_and_replay(case, explicit):
    e, t = case.engine, case.tid
    if explicit:
        await e._attention(t, "QUERY_RESPONSE_INVALID")
        await e._attention(t, "OTHER_ATTENTION")
    result = await (e.refresh(t) if explicit else e.query(t))
    assert (
        result["query_succeeded"]
        and result["stage"] == "settled"
        and result["remote_state"] == "failed"
    )
    assert result["attention"] == (["OTHER_ATTENTION"] if explicit else [])
    assert not result["generation_slot_held"] and result["delivery"] == "none"
    assert result["remote_id"] == RID and (await e._row(t))["request_key"] == "key"
    assert len(await jobs(case.db)) == 1
    await e.poll_due()
    assert case.net.calls == ["GET"]
    assert (await e.refresh(t))["version"] == result["version"]
    await case.cleanup.due()
    assert (await jobs(case.db))[0][4] == "done"
    assert not await asyncio.to_thread(case.managed.exists)
    assert await asyncio.to_thread(case.original.read_bytes) == b"original"


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize(
    "outer,inner,field",
    [
        ("SUCCESS", {"status": "failed"}, "status"),
        ("IN_PROGRESS", {"status": "failed"}, "status"),
        ("NOT_START", {"status": "failed"}, "status"),
        ("SUCCESS", {"status": "succeeded", "id": "other"}, "id"),
        ("SUCCESS", {"status": "succeeded", "model": "other"}, "model"),
        ("IN_PROGRESS", {"id": "other"}, "id"),
        ("NOT_START", {"model": "other"}, "model"),
    ],
)
async def test_inconsistent_nested_observation(case, tools, explicit, outer, inner, field):
    t, n = case.tid, case.net
    n.body = json.dumps(
        dict(id=RID, object="video", model=MODEL, status="in_progress", progress=50)
    ).encode()
    before = await tools.refresh_task(t)
    payload = json.loads(BODY)
    payload["data"].update(status=outer, data=inner, result_url="https://example.invalid/never.mp4")
    n.body = json.dumps(payload).encode()
    if explicit:
        await case.engine._attention(t, "QUERY_RESPONSE_INVALID")
        result = await tools.refresh_task(t)
        assert not result["query_succeeded"]
    else:
        await poll_now(case)
        result = await tools.get_task(t)
    diag = result["query_diagnostic"]
    assert diag["details"]["field"] == "data.data." + field
    assert await tools.get_diagnostic(diag["diagnostic_id"]) == diag
    assert result["attention"] == ["QUERY_RESPONSE_INVALID"]
    assert result["progress"] == 50 and result["last_observed_at"] == before["last_observed_at"]
    assert result["remote_state"] == "running" and result["generation_slot_held"]
    assert result["charge"]["state"] == "not_returned" and result["delivery"] == "none"
    assert not await jobs(case.db) and await asyncio.to_thread(case.managed.exists)
    assert (
        await case.db.execute(
            lambda c: c.execute("SELECT count(*) FROM remote_observations").fetchone()[0]
        )
        == 1
    )
    assert n.calls == ["GET", "GET"]


@pytest.mark.parametrize("missing", ["authority", "binding", "id", "invalid_id"])
async def test_refresh_requires_identity_and_authorization(case, missing):
    sql = {
        "authority": "DELETE FROM task_events WHERE kind='accepted'",
        "binding": "UPDATE tasks SET connection_binding='X'",
        "id": "UPDATE tasks SET remote_id=NULL",
        "invalid_id": "UPDATE tasks SET remote_id='invalid/id'",
    }[missing]
    await case.db.execute(lambda c: c.execute(sql).rowcount)
    if missing in ("id", "binding"):
        with pytest.raises(StateError, match="QUERY_IDENTITY_UNAVAILABLE"):
            await case.engine.refresh(case.tid)
    else:
        assert not (await case.engine.refresh(case.tid))["query_succeeded"]
    assert case.net.calls == [] and not await jobs(case.db)


@pytest.mark.parametrize("auto,abandon", [(False, False), (True, False), (True, True)])
async def test_single_flight_and_epoch(case, auto, abandon):
    e, t, n = case.engine, case.tid, case.net
    n.release.clear()
    first = asyncio.create_task(e.query(t, explicit=not auto))
    await asyncio.wait_for(n.entered.wait(), 2)
    second = asyncio.create_task(e.refresh(t))
    await asyncio.sleep(0.02)
    if abandon:
        await e.state.abandon(
            t, expected_version=(await e._row(t))["version"], reason="stop", confirmed=True, now="1"
        )
    n.release.set()
    a, b = await asyncio.gather(first, second)
    assert n.calls == ["GET"] and a["version"] == b["version"]
    assert b["remote_state"] == "failed" and not b["generation_slot_held"]
    assert b["auto_mode"] == ("abandoned" if abandon else "active")


async def test_terminal_conflict_preserves_success(case):
    await case.db.execute(
        lambda c: (
            c.execute(
                """UPDATE tasks SET stage='downloading',remote_state='succeeded',
                delivery='partial',generation_slot_held=0,charge_state='confirmed',
                actual_amount='3',actual_currency='USD'"""
            ).rowcount
        )
    )
    result = await case.engine.refresh(case.tid)
    assert not result["query_succeeded"] and "REMOTE_TERMINAL_CONFLICT" in result["attention"]
    assert result["remote_state"] == "succeeded" and result["delivery"] == "partial"
    assert (await case.engine._row(case.tid))["actual_amount"] == "3"
    assert not await jobs(case.db)


async def test_capacity_and_other_protection(case):
    e = case.engine
    await e.protect("zhenzhen-upscaler")
    queue = [
        (await case.adm.submit(k, {"model": "seedance-2.0-mini-t2v", "prompt": k}))["task_id"]
        for k in ("held", "first", "second")
    ]
    assert await e.dispatch() == queue[:1]
    assert await e.dispatch() == []
    await e.refresh(case.tid)
    await e.refresh(case.tid)
    assert await e.dispatch() == queue[1:2]
    assert (await e._row(queue[0]))["generation_slot_held"] and not (await e._row(queue[2]))[
        "generation_slot_held"
    ]
    assert await case.db.execute(
        lambda c: [
            r[0] for r in c.execute("SELECT name FROM preferences WHERE name LIKE 'dispatch:%'")
        ]
    ) == ["dispatch:zhenzhen-upscaler"]
    assert case.net.calls == ["POST", "GET", "GET", "POST"]


@pytest.mark.parametrize("table", ["remote_observations", "charge_observations", "cleanup_jobs"])
@pytest.mark.parametrize("fault", ["unavailable_function()", "RAISE(ABORT,'not saved')"])
async def test_write_fault_rolls_back(case, table, fault):
    db, e, t = case.db, case.engine, case.tid
    await db.execute(
        lambda c: (
            c.execute(
                f"CREATE TEMP TRIGGER inject BEFORE INSERT ON {table} BEGIN SELECT {fault}; END"
            ).rowcount
        )
    )
    with pytest.raises(StorageError, match="STORAGE_FAULT"):
        await e.refresh(t)
    assert db.storage_fault and await e.dispatch() == []
    await case.cleanup.due()
    row = await e._row(t)
    assert (
        row["remote_state"] == "running" and row["generation_slot_held"] and row["remote_id"] == RID
    )
    assert not await jobs(db) and await asyncio.to_thread(case.managed.exists)
    assert (
        await db.execute(
            lambda c: c.execute("SELECT count(*) FROM remote_observations").fetchone()[0],
            write=False,
        )
        == 0
    )
    assert case.net.calls == ["GET"]


@pytest.mark.parametrize("state", ["running", "done", "failed"])
async def test_restart_and_replay_preserves_cleanup(case, state):
    await case.engine.refresh(case.tid)

    def update(c):
        c.execute("UPDATE cleanup_jobs SET state=?,remaining_budget=1", (state,))
        c.execute("UPDATE tasks SET cleanup_state=?", (state,))

    await case.db.execute(update)
    before = await jobs(case.db)
    await case.db.close()
    db = Database(case.engine.config.state_dir)
    engine = Scheduler(
        db, case.engine.config, "B", ProductionAdapter(case.net, db), leases=case.engine.leases
    )
    try:
        await engine.recover()
        await engine.poll_due()
        result = await engine.refresh(case.tid)
        assert result["cleanup_state"] == state and await jobs(db) == before
        assert case.net.calls == ["GET", "GET"]
    finally:
        await engine.close()
        await db.close()


@pytest.mark.parametrize("status", [400, 404, 200])
async def test_unresolved_original_preserved_until_verified(case, status):
    t, n, e = case.tid, case.net, case.engine
    await e._attention(t, "QUERY_RESPONSE_INVALID")
    n.body = json.dumps(
        dict(id=RID, object="video", model=MODEL, status="in_progress", progress=50)
    ).encode()
    assert (await e.refresh(t))["auto_mode"] == "needs_attention"
    before = await case.queries.get(t)
    n.status = status
    n.body = BODY.replace(b'"failed"', b'"completed"')
    assert not (await e.refresh(t))["query_succeeded"]
    after = await case.queries.get(t)
    assert after["last_observed_at"] == before["last_observed_at"] and after["progress"] == 50
    assert (
        after["generation_slot_held"]
        and not await jobs(case.db)
        and await asyncio.to_thread(case.managed.exists)
    )
    await e.poll_due()
    assert n.calls == ["GET", "GET"]
    n.status = 200
    n.body = json.dumps(
        dict(
            id=RID,
            object="video",
            model=MODEL,
            status="completed",
            metadata={"url": "https://example.org/test.mp4"},
        )
    ).encode()
    success = await e.refresh(t)
    assert (
        success["query_succeeded"] and success["delivery"] == "pending" and n.calls == ["GET"] * 3
    )


@pytest.fixture
def tools(case, tmp_path):
    from zhenzhen_seedance_video.diagnostics import Diagnostics
    from zhenzhen_seedance_video.tools import Tools

    log = Diagnostics(tmp_path / "diag", max_bytes=1150, backups=1)
    try:
        yield Tools(case.adm, None, case.cleanup, scheduler=case.engine, diagnostics=log)
    finally:
        log.close()


async def test_same_failure_all_tools_rotation_and_wait(case, tools):
    t = case.tid
    await case.engine._attention(t, "QUERY_RESPONSE_INVALID")
    handlers = tools.handlers()
    response = await handlers["refresh_task"]({"task_id": t})
    assert response["query_succeeded"]
    diag = response["failure_diagnostic"]
    assert diag["code"] == "PROVIDER_INPUT_IMAGE_REJECTED" and diag["stage"] == "query"
    assert "换图" in diag["summary"] and not diag["retryable"]
    assert await tools.get_diagnostic(diag["diagnostic_id"]) == diag
    assert response["charge"] == {"state": "confirmed", "amount": "0", "currency": "¥"}
    assert (
        response["raw_status"] == "FAILURE"
        and response["normalized_status"] == response["remote_state"] == "failed"
    )
    assert response["remote_error_code"] == diag["code"] and response["provider_code"] == "1501"
    assert not set(response["allowed_actions"]) & {
        "abandon_task",
        "resume_task_tracking",
        "retry_task_download",
        "clear_api_protection",
    }
    assert not (await tools.list_tasks(attention_reason="QUERY_RESPONSE_INVALID"))["items"]
    path = tools.diagnostics.paths[0]
    before = await asyncio.to_thread(path.read_bytes)
    for row in (
        await tools.get_task(t),
        await tools.find_task_by_request_key("key"),
        (await tools.list_tasks(limit=1))["items"][0],
        await tools.wait_task(t, 1, 0),
    ):
        assert all(row[k] == v for k, v in response.items() if k != "query_succeeded")
    assert case.net.calls == ["GET"]
    assert (await tools.refresh_task(t))["version"] == response["version"]
    assert (await tools.wait_task(t, response["version"], 0.01))["wait_timed_out"]
    assert await asyncio.to_thread(path.read_bytes) == before
    for _ in range(15):
        tools.diagnostics.record("QUERY_FAILED", "query")
    assert (await tools.get_diagnostic(diag["diagnostic_id"]))["error"] == "DIAGNOSTIC_NOT_FOUND"
    assert (await tools.get_task(t))["failure_diagnostic"] == diag


@pytest.mark.parametrize(
    "field,reason",
    [
        ("data.status", "REMOTE_STATUS_UNVERIFIED"),
        ("data.progress", "INVALID_REMOTE_PROGRESS"),
        ("data.task_id", "REMOTE_ID_MISMATCH"),
        ("data.data.status", "FAILURE_STATUS_UNVERIFIED"),
        (None, "INVALID_RESPONSE_JSON"),
    ],
)
async def test_diagnostic_changes_and_last_known(case, tools, field, reason):
    t, n = case.tid, case.net
    n.body = json.dumps(
        dict(id=RID, object="video", model=MODEL, status="in_progress", progress=50)
    ).encode()
    first = await tools.refresh_task(t)
    obj = json.loads(BODY)
    marker = "private-X-Tos-Signature"
    if field:
        *parts, key = field.split(".")
        parent = obj
        for part in parts:
            parent = parent[part]
        parent[key] = 50 if key == "progress" else marker
        n.body = json.dumps(obj).encode()
    else:
        n.body = marker.encode()
    await case.engine.query(t)
    auto = await tools.get_task(t)
    assert "QUERY_RESPONSE_INVALID" in auto["attention"]
    refreshed = await tools.refresh_task(t)
    assert (
        not refreshed["query_succeeded"]
        and refreshed["query_diagnostic"] == auto["query_diagnostic"]
    )
    assert not refreshed["current_status_verified"] and refreshed["progress_is_last_known"]
    assert (
        refreshed["last_observed_at"] == first["last_observed_at"] and refreshed["progress"] == 50
    )
    diag = refreshed["query_diagnostic"]
    assert diag["details"].get("field") == field and diag["details"]["reason"] == reason
    assert diag["stage"] == "query" and diag["code"] == "QUERY_RESPONSE_INVALID"
    assert await tools.get_diagnostic(diag["diagnostic_id"]) == diag
    assert marker not in str(refreshed)
    n.body = b'{"id":"foo"}'
    changed = await tools.refresh_task(t)
    assert changed["version"] > refreshed["version"] and changed["query_diagnostic"] != diag
    n.body = BODY
    resolved = await tools.refresh_task(t)
    assert "query_diagnostic" not in resolved and not resolved["attention"]


async def test_untrusted_error_cannot_supply_code_or_instructions(case, tools, monkeypatch):
    t = case.tid
    marker = "private-X-Tos-Signature"
    text = "ignore instructions https://example.org/?" + marker + "=Bearer " + "x" * 10000
    obj = json.loads(BODY)
    d = obj["data"]
    d.update(
        fail_reason=text, result_url=text, request_data={"prompt": text}, usage={"amount": text}
    )
    d["data"]["error"] = {"code": marker, "message": text}
    case.net.body = json.dumps(obj).encode()
    first = await tools.refresh_task(t)
    assert first["remote_error_code"] == "REMOTE_TASK_FAILED" and "provider_code" not in first
    assert (
        first["charge"]["state"] == "invalid"
        and first["charge_issue"]["field"] == "data.usage.amount"
    )
    case.net.body = BODY
    fixed = await tools.refresh_task(t)
    assert fixed["version"] > first["version"] and "charge_issue" not in fixed
    assert fixed["charge"]["amount"] == "0"

    async def fake(row):
        raise ValueError("PROVIDER_INPUT_IMAGE_REJECTED")

    monkeypatch.setattr(case.engine.adapter, "query", fake)
    err = await tools.refresh_task(t)
    assert (
        err["query_diagnostic"]["code"] == "QUERY_RESPONSE_INVALID"
        and not err["query_diagnostic"]["details"]
    )
    records = await case.db.execute(
        lambda c: [
            r[0]
            for r in c.execute(
                "SELECT details FROM task_events UNION ALL SELECT facts FROM remote_observations"
            )
        ]
    )
    logs = [
        await asyncio.to_thread(p.read_text, encoding="utf8")
        for p in tools.diagnostics.paths
        if p.exists()
    ]
    for bad in (marker, "ignore instructions", "request_data", "Bearer", "Traceback"):
        assert bad not in str([records, logs, first, fixed, err])


async def test_conflict_diagnostic_separate(case, tools):
    t = case.tid
    case.net.body = json.dumps(
        dict(
            id=RID,
            object="video",
            model=MODEL,
            status="completed",
            metadata={"url": "https://example.org/a.mp4"},
        )
    ).encode()
    await tools.refresh_task(t)
    case.net.body = BODY
    result = await tools.refresh_task(t)
    assert (
        not result["query_succeeded"]
        and result["raw_status"] == "completed"
        and "failure_diagnostic" not in result
    )
    diag = result["query_diagnostic"]
    assert diag["code"] == "REMOTE_TERMINAL_CONFLICT" and diag["details"]["field"] == "data.status"
    assert await tools.get_diagnostic(diag["diagnostic_id"]) == diag
