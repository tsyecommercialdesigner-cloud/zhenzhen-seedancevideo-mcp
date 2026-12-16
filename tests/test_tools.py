import asyncio
import json
import os
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from test_artifacts import video
from test_scheduler import SyntheticAdapter

from zhenzhen_seedance_video.admission import AdmissionService
from zhenzhen_seedance_video.artifacts import ArtifactService
from zhenzhen_seedance_video.cleanup import CleanupService
from zhenzhen_seedance_video.config import load_configuration
from zhenzhen_seedance_video.diagnostics import Diagnostics
from zhenzhen_seedance_video.network import NetworkPolicy, origin
from zhenzhen_seedance_video.protections import Protections
from zhenzhen_seedance_video.provider import classify_http
from zhenzhen_seedance_video.provider_response import decode_response
from zhenzhen_seedance_video.rpc import RPCServer
from zhenzhen_seedance_video.scheduler import Scheduler
from zhenzhen_seedance_video.storage import Database
from zhenzhen_seedance_video.task_state import _change, _load
from zhenzhen_seedance_video.tools import READ_ONLY, TOOL_NAMES, Tools


@pytest.fixture
async def surface(monkeypatch, fake_http, request):
    monkeypatch.setenv("ZHENZHEN_SEEDANCE_API_KEY", "synthetic")
    if getattr(request, "param", None) == "provider":
        monkeypatch.delenv("ZHENZHEN_SEEDANCE_EXECUTION_MODE", raising=False)
    config = load_configuration()
    db = Database(config.state_dir)
    network = NetworkPolicy(config, _test_origins=[origin(fake_http.url)])
    admission = AdmissionService(db, config, "binding")
    artifacts = ArtifactService(db, config, network)
    cleanup = CleanupService(db, config)
    adapter = SyntheticAdapter()
    leases = SimpleNamespace(dispatch_allowed=True, network_allowed=True, hosts={})
    scheduler = Scheduler(db, config, "binding", adapter, leases=leases, delivery=artifacts)
    diagnostics = Diagnostics(config.root / "diagnostics", secrets=(config.api_key,))
    facade = Tools(
        admission, artifacts, cleanup, scheduler=scheduler, leases=leases, diagnostics=diagnostics
    )
    server = RPCServer(config, facade.handlers())
    await server.start()
    server.publish_discovery(config.root / "runtime")
    try:
        yield facade, adapter, fake_http
    finally:
        await server.close()
        await scheduler.close()
        await cleanup.close()
        await artifacts.close()
        await admission.close()
        diagnostics.close()
        await network.close()
        await db.close()


@asynccontextmanager
async def protocol():
    environment = {
        key: value
        for key, value in os.environ.items()
        if key.startswith("ZHENZHEN_SEEDANCE_") or key in {"LOCALAPPDATA", "PYTHONPATH"}
    }
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "zhenzhen_seedance_video", "stdio"], env=environment
    )
    async with stdio_client(params) as streams:
        async with ClientSession(*streams, read_timeout_seconds=10) as session:
            await session.initialize()
            yield session


async def call(session, name, **arguments):
    result = await session.call_tool(name, arguments)
    assert not result.is_error, result
    assert result.structured_content is not None, result
    return result.structured_content


async def submit(session, key="test"):
    return await call(
        session,
        "submit_video",
        request_key=key,
        request={"model": "seedance-2.0-mini-t2v", "prompt": "synthetic fox"},
    )


async def protection_snapshot(db):
    return await db.execute(
        lambda c: {
            table: [tuple(row) for row in c.execute(f"SELECT * FROM {table} ORDER BY rowid")]
            for table in (
                "tasks",
                "attempts",
                "task_events",
                "remote_observations",
                "material_copies",
                "uploads",
                "artifacts",
                "cleanup_jobs",
                "charge_observations",
            )
        },
        write=False,
    )


@pytest.mark.integration
async def test_api_protection_list_redaction_and_legacy(surface):
    facade, adapter, http = surface
    model = "seedance-2.0-mini-t2v"
    db = facade.db
    async with protocol() as first, protocol() as second:
        existing = await submit(first, "before-protection")
        await db.execute(
            lambda c: c.execute(
                "INSERT INTO preferences VALUES ('dispatch:seedance-video','true',1,"
                "'provider_adapter','2026-01-01',NULL)"
            )
        )
        await facade.protections.initialize()
        legacy = (await call(first, "list_api_protections", api_id="seedance-video"))["items"][0]
        assert (legacy["reason"], legacy["phase"], legacy["recorded_at"]) == (
            "UNKNOWN",
            "unknown",
            "2026-01-01",
        )
        await facade.protections.initialize()
        assert (await call(second, "list_api_protections"))["items"] == [legacy]
        assert (await submit(first, "blocked-by-api"))["error"] == "API_PROTECTED"
        other = await call(
            second,
            "upscale_video",
            request_key="other-api",
            request={
                "model": "zhenzhen-upscaler",
                "metadata": {
                    "content": [
                        {
                            "type": "video_url",
                            "video_url": {"url": "https://synthetic.example/input"},
                        }
                    ]
                },
            },
        )
        assert other["accepted"]
        await facade.scheduler.protect("model:" + model)
        await facade.scheduler.protect("all")
        all_records = await call(first, "list_api_protections", model_id=model)
        assert {r["scope_type"] for r in all_records["items"]} == {"global", "api", "model"}
        assert (await call(second, "list_api_protections", api_id="zhenzhen-upscaler"))["items"][0][
            "scope"
        ] == "all"
        before = await db.execute(lambda c: c.total_changes, write=False)
        page = await call(second, "list_api_protections", limit=1, model_id=model)
        assert page["next_cursor"]
        assert (await call(first, "list_api_protections", cursor=page["next_cursor"]))[
            "error"
        ] == "INVALID_CURSOR"
        assert (
            len(
                (
                    await call(
                        second,
                        "list_api_protections",
                        limit=1,
                        model_id=model,
                        cursor=page["next_cursor"],
                    )
                )["items"]
            )
            == 1
        )
        assert await db.execute(lambda c: c.total_changes, write=False) == before
        assert not adapter.queries and not http.requests
        rejected = await submit(first, "protected-new")
        assert rejected["error"] == "API_PROTECTED"
        assert "list_api_protections" in json.dumps(rejected["diagnostic"])
        assert (await submit(second, "before-protection"))["task_id"] == existing["task_id"]
        db._fault.set()
        try:
            assert (await call(second, "list_api_protections"))["stale"]
            assert (await call(second, "emergency_clear_api_protections"))["stale"]
        finally:
            db._fault.clear()


def emergency_args(preview, operation_id="operator-1"):
    return {
        "execute": True,
        "preview_id": preview["preview_id"],
        "operation_id": operation_id,
        "reason": "verification_failed",
        "confirmed": True,
    }


@pytest.mark.parametrize("change", ["insert", "update", "remove", "insert_remove"])
@pytest.mark.integration
async def test_emergency_preview_change_and_safe_retry(surface, change):
    facade, adapter, http = surface
    name = "emergency_clear_api_protections"
    async with protocol() as a, protocol() as b:
        await submit(a, "original-queued")
        await facade.scheduler.protect("all")
        await facade.scheduler.protect("seedance-video")
        await facade.db.execute(
            lambda c: c.execute(
                "INSERT INTO preferences VALUES ('dispatch:model:seedance-2.0-mini-t2v',"
                "'true',1,'provider_adapter','2026-01-01',NULL)"
            )
        )
        preview = await call(a, name)
        assert preview["count"] == preview["unknown_reason_count"] == 3
        assert len((await call(a, "list_api_protections", limit=1))["items"]) == 1
        if change in ("insert", "insert_remove"):
            await facade.scheduler.protect("zhenzhen-upscaler")
        if change == "update":
            await facade.scheduler.protect("all")
        if change in ("remove", "insert_remove"):
            scope = "zhenzhen-upscaler" if change == "insert_remove" else "seedance-video"
            item = next(
                i for i in (await call(b, "list_api_protections"))["items"] if i["scope"] == scope
            )
            assert (
                await call(
                    b,
                    "clear_api_protection",
                    scope=scope,
                    expected_version=item["version"],
                    evidence_kind="operator_confirmed",
                    confirmed=True,
                )
            )["ok"]
        args = emergency_args(preview)
        assert (await call(a, name, **args))["error"] == "PROTECTION_PREVIEW_EXPIRED"
        current = await call(b, name)
        args = emergency_args(current)
        assert (await call(a, name, **(args | {"confirmed": False})))["error"] == (
            "PROTECTION_CONFIRMATION_REQUIRED"
        )
        before = await protection_snapshot(facade.db)
        receipt = await call(a, name, **args)
        assert receipt["ok"] and not receipt["upstream_verified"]
        assert receipt["count"] == current["count"]
        assert (await call(a, "list_api_protections"))["items"] == []
        assert await protection_snapshot(facade.db) == before
        await facade.scheduler.protect("all")
        assert await call(b, name, **args) == receipt
        assert (await call(b, name, **(args | {"reason": "other_emergency"})))["error"] == (
            "PROTECTION_OPERATION_CONFLICT"
        )
        assert (await call(b, name))["count"] == 1
        assert not adapter.queries and not adapter.posts and not http.requests


@pytest.mark.parametrize("query_fails", [False, True], ids=["query-success", "query-failure"])
@pytest.mark.integration
async def test_verified_protection_occurrence_cannot_clear_newer_protection(
    surface, monkeypatch, query_fails
):
    facade, adapter, _ = surface
    scope, tool = "seedance-video", "clear_api_protection"
    async with protocol() as a, protocol() as b:
        task = await submit(a, "verified-original")
        queued = await submit(a, "queued-before-protection")
        tid = task["task_id"]
        # Seed a durable provider correlation without contacting a real supplier.
        await facade.db.execute(
            lambda c: c.execute(
                "UPDATE tasks SET remote_id='synthetic-id', remote_state='running', "
                "stage='tracking',"
                "generation_slot_held=1 WHERE task_id=?",
                (tid,),
            )
        )
        failure = classify_http(404, phase="query", api_id=scope)
        await facade.scheduler.protect(scope, failure=failure, phase="query", task_id=tid)
        item = (await call(a, "list_api_protections"))["items"][0]
        assert item["http_status"] == 404 and item["evidence_kind"] == "service_verified"
        args = {
            "scope": scope,
            "expected_version": item["version"],
            "evidence_kind": "service_verified",
            "confirmed": True,
        }
        before = await protection_snapshot(facade.db)
        assert (await call(b, tool, **(args | {"evidence_kind": "operator_confirmed"})))[
            "error"
        ] == "PROTECTION_CLEAR_EVIDENCE_REQUIRED"
        adapter.query_failure = True
        assert (await call(a, tool, **args))["error"] == "PROTECTION_VERIFICATION_FAILED"
        assert (await call(b, "list_api_protections"))["items"] == [item]
        adapter.query_failure = query_fails
        started, release = asyncio.Event(), asyncio.Event()
        query = adapter.query

        async def delayed(row):
            started.set()
            await release.wait()
            return await query(row)

        monkeypatch.setattr(adapter, "query", delayed)
        async with asyncio.TaskGroup() as group:
            waiting = group.create_task(call(a, tool, **args))
            async with asyncio.timeout(5):
                await started.wait()
            await facade.scheduler.protect(scope, failure=failure, phase="query", task_id=tid)
            release.set()
        conflict = waiting.result()
        current = (await call(b, "list_api_protections"))["items"][0]
        assert current["version"] != item["version"]
        assert conflict["error"] == "PROTECTION_VERSION_CONFLICT"
        assert conflict["current"] == current
        assert (await submit(b, "still-protected"))["error"] == "API_PROTECTED"
        assert await protection_snapshot(facade.db) == before
        assert not adapter.posts
        adapter.query_failure = False
        args["expected_version"] = current["version"]
        first, second = await asyncio.gather(call(a, tool, **args), call(b, tool, **args))
        assert first == second and first["upstream_verified"]
        assert len(adapter.queries) in (3, 4) and set(adapter.queries) == {tid}
        assert await protection_snapshot(facade.db) == before
        assert (await call(b, "get_task", task_id=queued["task_id"]))["stage"] == "queued"
        await facade.scheduler.protect(scope)
        assert (await call(b, tool, **args))["error"] == "PROTECTION_VERSION_CONFLICT"


@pytest.mark.integration
async def test_normal_clear_preserves_overlapping_gate_and_rolls_back_failed_receipt(surface):
    facade, _, _ = surface
    await facade.scheduler.protect("all")
    await facade.scheduler.protect("seedance-video")
    item = (await facade.protections.list())["items"][1]
    assert item["scope"] == "seedance-video"
    args = {
        "scope": item["scope"],
        "expected_version": item["version"],
        "evidence_kind": "operator_confirmed",
        "confirmed": True,
    }
    await facade.db.execute(
        lambda c: c.execute("""
        CREATE TRIGGER fail_scope_receipt BEFORE INSERT ON preferences
        WHEN NEW.name GLOB 'protection_receipt:scope:*'
        BEGIN SELECT RAISE(ABORT, 'synthetic'); END
        """)
    )
    async with protocol() as a, protocol() as b:
        assert (await call(a, "clear_api_protection", **args))["error"] == "STORAGE_CONSTRAINT"
        assert (await call(b, "list_api_protections"))["items"][1] == item
        await facade.db.execute(lambda c: c.execute("DROP TRIGGER fail_scope_receipt"))
        result = await call(a, "clear_api_protection", **args)
        assert result["overlapping_count_at_clear"] == 1
        assert (await submit(b, "still-globally-protected"))["error"] == "API_PROTECTED"


@pytest.mark.integration
async def test_emergency_replay_survives_database_reopen_and_rollback(surface):
    facade, _, _ = surface
    protections = facade.protections
    await facade.scheduler.protect("all")
    args = emergency_args(await protections.preview())
    await facade.db.execute(
        lambda c: c.execute("""
        CREATE TRIGGER fail_protection_receipt BEFORE INSERT ON preferences
        WHEN NEW.name GLOB 'protection_receipt:bulk:*'
        BEGIN SELECT RAISE(ABORT, 'synthetic'); END
        """)
    )
    errors = await facade.handlers()["emergency_clear_api_protections"](args)
    assert errors["error"] == "STORAGE_CONSTRAINT"
    assert (await protections.preview())["count"] == 1
    await facade.db.execute(lambda c: c.execute("DROP TRIGGER fail_protection_receipt"))
    receipt = await facade.emergency_clear_api_protections(**args)
    empty = await protections.preview()
    assert not (await facade.emergency_clear_api_protections(**emergency_args(empty, "empty")))[
        "cleared"
    ]
    await facade.scheduler.protect("all")
    reopened = Database(facade.config.state_dir)
    try:
        after = Protections(reopened, facade.config)
        await after.initialize()
        assert (
            await after.emergency(args["operation_id"], args["preview_id"], args["reason"], True)
            == receipt
        )
        assert (await after.preview())["count"] == 1
    finally:
        await reopened.close()


@pytest.mark.parametrize("clear_kind", ["normal", "emergency"])
@pytest.mark.integration
async def test_protection_clear_preserves_tasks_and_safe_fifo(surface, clear_kind):
    facade, adapter, _ = surface
    scheduler = facade.scheduler
    async with protocol() as a, protocol() as b:
        keys = (
            "ready-a",
            "ready-b",
            "submitted",
            "unknown",
            "attention",
            "cancelled",
            "abandoned",
            "wrong-binding",
        )
        ids = {key: (await submit(a, key))["task_id"] for key in keys}
        await call(a, "cancel_task", task_id=ids["cancelled"], expected_version=1)
        await call(
            a,
            "abandon_task",
            task_id=ids["abandoned"],
            expected_version=1,
            reason="synthetic",
            acknowledge_remote_may_continue=True,
        )

        def seed(c):
            c.execute(
                "UPDATE tasks SET stage='tracking', remote_state='running', "
                "remote_id='remote-original', generation_slot_held=1 WHERE task_id=?",
                (ids["submitted"],),
            )
            c.execute(
                "UPDATE tasks SET stage='submitting', remote_state='unknown', "
                "generation_slot_held=1, auto_mode='needs_attention' WHERE task_id=?",
                (ids["unknown"],),
            )
            c.execute(
                "UPDATE tasks SET auto_mode='needs_attention' WHERE task_id=?", (ids["attention"],)
            )
            c.execute(
                "UPDATE tasks SET connection_binding='unmatched' WHERE task_id=?",
                (ids["wrong-binding"],),
            )
            c.execute(
                "INSERT INTO attempts (attempt_id,task_id,phase,round,epoch,state,"
                "started_at,remaining_budget) VALUES "
                "('prior-attempt',?,'submit',1,0,'finished','2026-01-01',0)",
                (ids["unknown"],),
            )
            c.execute(
                "INSERT INTO material_copies VALUES (?,?,?,?,?,'ready',0)",
                ("input-id", ids["unknown"], "synthetic/input", "hash", 12),
            )
            c.execute(
                "INSERT INTO artifacts VALUES (?,?,NULL,1,?,NULL,?,?, 'ready')",
                ("artifact-id", ids["abandoned"], "synthetic/output", "hash", 12),
            )

        await facade.db.execute(seed)
        await scheduler.protect("seedance-video")
        before = await protection_snapshot(facade.db)
        if clear_kind == "normal":
            item = (await call(a, "list_api_protections"))["items"][0]
            args = {
                "scope": item["scope"],
                "expected_version": item["version"],
                "evidence_kind": "operator_confirmed",
                "confirmed": True,
            }
            tool = "clear_api_protection"
        else:
            tool = "emergency_clear_api_protections"
            args = emergency_args(await call(a, tool))
        receipt = await call(a, tool, **args)
        assert receipt["ok"]
        assert await call(b, tool, **args) == receipt
        assert await protection_snapshot(facade.db) == before
        for key, tid in ids.items():
            assert (await submit(b, key))["task_id"] == tid
        assert await protection_snapshot(facade.db) == before
        assert not adapter.posts

        facade.db._fault.set()
        try:
            assert await scheduler.dispatch() == []
        finally:
            facade.db._fault.clear()
        # Restart scheduler execution from the same durable queue before dispatch.
        restarted = Scheduler(facade.db, facade.config, "binding", adapter, leases=scheduler.leases)
        try:
            await restarted.recover()
            # Four tasks initially contend, but two already hold a slot.
            await restarted.dispatch()
            assert adapter.posts == [ids["ready-a"]]
            adapter.status = "completed"
            await restarted.refresh(ids["submitted"])
            await restarted.dispatch()
            assert adapter.posts == [ids["ready-a"], ids["ready-b"]]
        finally:
            await restarted.close()


@pytest.mark.parametrize("surface", ["provider"], indirect=True)
@pytest.mark.integration
async def test_unverified_artifacts_are_advisory_across_clients(surface, tmp_path):
    facade, adapter, http = surface
    source = tmp_path / "input.png"
    source.write_bytes(b"synthetic image")
    async with protocol() as a, protocol() as b:
        task = await call(
            a,
            "submit_video",
            request_key="advisory",
            request={
                "model": "seedance-2.0-mini-i2v",
                "prompt": "synthetic fox",
                "images": [{"local_path": str(source)}],
            },
        )
        tid = task["task_id"]
        managed = facade.admission.root / (task["materials"][0]["material_id"] + ".input")
        assert managed.exists()
        await facade.scheduler.dispatch()
        adapter.status = "completed"
        await call(a, "refresh_task", task_id=tid)
        aid = (
            await facade.artifacts.register(tid, [{"url": http.url + "/video.mp4"}], complete=False)
        )[0]
        old = await call(a, "get_task", task_id=tid)
        assert old["display_stage"] != "downloaded_unverified"
        http.responses.append((200, {}, video()))
        await facade.artifacts.download(aid)
        current = await call(a, "get_task", task_id=tid)
        assert current["display_stage"] == "downloaded_unverified"
        found = await call(b, "find_task_by_request_key", request_key="advisory")
        waited = await call(
            b, "wait_task", task_id=tid, after_version=old["version"], timeout_seconds=0
        )
        assert found["version"] == waited["version"] == current["version"]
        assert found["display_stage"] == waited["display_stage"] == current["display_stage"]
        status = await call(b, "get_service_status")
        assert status["execution_mode"] == "provider"
        assert status["attention_count"] == 1 and status["actionable_attention_count"] == 0
        assert (await call(b, "list_tasks", needs_attention=True))["items"]
        assert not (await call(b, "list_tasks", actionable_only=True))["items"]
        assert not (await call(b, "find_task_by_request_key", request_key="absent"))["accepted"]
        item = (await call(b, "list_artifacts", task_id=tid))["items"][0]
        copied = await call(
            b,
            "copy_artifact",
            artifact_id=item["artifact_id"],
            target_path=str(tmp_path / "copy.mp4"),
        )
        assert copied["copied"] and (tmp_path / "copy.mp4").read_bytes() == video()
        await facade.cleanup.scan()
        await facade.cleanup.due()
        assert managed.exists() and source.exists()
        assert len(adapter.posts) == 1


@pytest.mark.contract
async def test_business_diagnostics_are_safe_and_actionable(surface):
    async with protocol() as session:
        request = {
            "model": "seedance-2.0-mini-t2v",
            "prompt": "sensitive-prompt",
            "enhance_prompt": True,
        }
        denied = await call(session, "preflight_video_task", request=request)
        assert denied["error"] == denied["diagnostic"]["code"] == "PROMPT_AUTHORIZATION_REQUIRED"
        assert denied["diagnostic"]["stage"] == "validate"
        assert "allow_once" in denied["diagnostic"]["summary"]
        policy = await call(session, "get_prompt_optimization_policy")
        assert not policy["enabled"]
        approved = await call(session, "preflight_video_task", request=request, allow_once=True)
        assert approved["authorization"]["source"] == "single_allow"
        assert not (await call(session, "get_prompt_optimization_policy"))["enabled"]
        await call(
            session,
            "set_prompt_optimization_policy",
            enabled=True,
            expected_version=policy["version"],
            confirmed=True,
        )
        shared = await call(session, "preflight_video_task", request=request)
        assert shared["authorization"]["source"] == "always_allow"
        missing = await call(session, "get_task", task_id="not-found")
        assert missing["error"] == missing["diagnostic"]["code"] == "TASK_NOT_FOUND"
        assert "find_task_by_request_key" in missing["diagnostic"]["allowed_actions"]
        retrieved = await call(
            session, "get_diagnostic", diagnostic_id=missing["diagnostic"]["diagnostic_id"]
        )
        assert retrieved == missing["diagnostic"]
        missing_management = await call(
            session, "cancel_task", task_id="not-found", expected_version=1
        )
        assert missing_management["diagnostic"]["code"] == "TASK_NOT_FOUND"
        accepted = await submit(session, "cleanup-stage")
        cleanup = await call(
            session,
            "retry_material_cleanup",
            task_id=accepted["task_id"],
            expected_version=accepted["version"],
        )
        assert (
            cleanup["error"] == cleanup["diagnostic"]["code"] == "MATERIAL_CLEANUP_NOT_AUTHORIZED"
        )
        assert cleanup["diagnostic"]["stage"] == "cleanup"
        assert (
            await call(
                session, "get_diagnostic", diagnostic_id=cleanup["diagnostic"]["diagnostic_id"]
            )
            == cleanup["diagnostic"]
        )
        for field in ("prompt", "seconds", "images"):
            final = {
                "model": "seedance-2.5-standard-draft-to-video",
                "metadata": {"draft_task_id": "draft"},
                field: "sensitive-prompt",
            }
            result = await call(session, "preflight_video_task", request=final)
            assert result["error"] == "FIELD_NOT_APPLICABLE"
            assert result["diagnostic"]["details"]["field"] == field
            assert "sensitive-prompt" not in json.dumps(result)
        multiple = await call(
            session,
            "preflight_video_task",
            request={
                "model": "seedance-2.5-standard-draft-to-video",
                "metadata": {"draft_task_id": "draft"},
                "seconds": "4",
                "images": [],
                "prompt": "sensitive-prompt",
            },
        )
        assert multiple["error"] == "FIELD_NOT_APPLICABLE"
        assert multiple["diagnostic"]["details"]["field"] == "prompt"
        unknown = await call(
            session,
            "preflight_video_task",
            request={
                "model": "seedance-2.5-standard-draft-to-video",
                "metadata": {"draft_task_id": "draft"},
                "sensitive-key": "sensitive-value",
            },
        )
        assert unknown["error"] == "UNKNOWN_OR_INAPPLICABLE_FIELD"
        assert "sensitive-key" not in json.dumps(unknown)
        assert "sensitive-value" not in json.dumps(unknown)


@pytest.mark.contract
async def test_storage_constraint_through_mcp_and_diagnostic(surface, monkeypatch):
    facade, _, _ = surface
    await facade.db.execute(lambda c: c.execute("CREATE TABLE code_sentinel (value TEXT UNIQUE)"))
    await facade.db.execute(lambda c: c.execute("INSERT INTO code_sentinel VALUES ('same')"))

    async def duplicate(task_id):
        return await facade.db.execute(
            lambda c: c.execute("INSERT INTO code_sentinel VALUES ('same')")
        )

    monkeypatch.setattr(facade.queries, "get", duplicate)
    async with protocol() as session:
        result = await call(session, "get_task", task_id="synthetic")
        diagnostic = result["diagnostic"]
        assert result["error"] == diagnostic["code"] == "STORAGE_CONSTRAINT"
        assert diagnostic["stage"] == "storage"
        assert (
            await call(session, "get_diagnostic", diagnostic_id=diagnostic["diagnostic_id"])
            == diagnostic
        )


@pytest.mark.contract
async def test_unapproved_provider_guard_through_mcp_handler(surface, monkeypatch):
    from zhenzhen_seedance_video.production import require_authorized

    facade, adapter, _ = surface
    async with protocol() as session:
        task = await submit(session, "unapproved-code")

        async def guarded_get(task_id):
            await require_authorized(facade.db, task_id)

        monkeypatch.setattr(facade.queries, "get", guarded_get)
        result = await call(session, "get_task", task_id=task["task_id"])
        diagnostic = result["diagnostic"]
        assert result["error"] == diagnostic["code"] == "PROVIDER_EXECUTION_NOT_AUTHORIZED"
        assert (
            await call(session, "get_diagnostic", diagnostic_id=diagnostic["diagnostic_id"])
            == diagnostic
        )
        assert not adapter.posts


@pytest.mark.contract
async def test_server_name_over_stdio(surface):
    environment = {
        key: value
        for key, value in os.environ.items()
        if key.startswith("ZHENZHEN_SEEDANCE_") or key in {"LOCALAPPDATA", "PYTHONPATH"}
    }
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "zhenzhen_seedance_video", "stdio"], env=environment
    )
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            result = await session.initialize()
            assert result.server_info.name == "zhenzhen-seedancevideo-mcp"
            caps = await call(session, "get_capabilities")
            assert caps["apis"][0]["api_id"] == "seedance-video"


@pytest.mark.contract
async def test_agent_contract_discovery_and_safe_validation(surface):
    async with protocol() as session:
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
        for name in ("preflight_video_task", "submit_video", "upscale_video"):
            request = tools[name].input_schema["properties"]["request"]
            assert set(("model", "prompt", "seconds", "images", "metadata")) <= set(
                request["properties"]
            )
            audio = request["properties"]["metadata"]["properties"]["generate_audio"]
            assert "default" not in audio
            assert "default" not in request["properties"]["enhance_prompt"]
            assert request["required"] == ["model"]
            validator = Draft202012Validator(request)
            media = {"type": "image_url", "image_url": {"url": {"local_path": "C:/x.png"}}}
            valid = {
                "model": "seedance-2.5-standard-multi",
                "prompt": "x",
                "metadata": {"content": [media]},
            }
            assert validator.is_valid(valid)
            assert not validator.is_valid(
                valid | {"metadata": {"content": [{"type": "image_url"}]}}
            )

        normal = {"model": "seedance-2.0-mini-t2v", "prompt": "private prompt"}
        pre = await call(session, "preflight_video_task", request=normal)
        assert pre["audio_source"] == "default"
        assert pre["effective_summary"]["metadata"]["generate_audio"] is True
        assert pre["prompt_optimization_authorization"] == pre["authorization"]
        assert "local-mode acceptance does not" in pre["authorization_scope"]
        assert pre["estimated_charge"] is None and "unknown" in pre["estimated_charge_status"]
        assert (
            await call(
                session,
                "preflight_video_task",
                request=normal | {"metadata": {"generate_audio": False}},
            )
        )["audio_source"] == "explicit"
        cases = [
            (
                {"model_id": "seedance-2.0-mini-t2v", "prompt": "private prompt"},
                "model_id",
                "model",
            ),
            (normal | {"ratio": "16:9"}, "ratio", "metadata.ratio"),
            (normal | {"seconds": 8}, "seconds", None),
            ({"prompt": "private prompt"}, "model", None),
        ]
        for request, field, suggestion in cases:
            response = await call(session, "preflight_video_task", request=request)
            diagnostic = response["diagnostic"]
            assert diagnostic["stage"] == "validate"
            assert diagnostic["code"] == response["error"]
            assert diagnostic["details"]["field"] == field
            if suggestion:
                assert diagnostic["details"]["did_you_mean"] == suggestion
            assert "private prompt" not in json.dumps(response)
            assert (
                await call(session, "get_diagnostic", diagnostic_id=diagnostic["diagnostic_id"])
            ) == diagnostic

        unsupported = await call(
            session, "preflight_video_task", request=normal | {"model": "unknown-model"}
        )
        assert unsupported["error"] == "MODEL_NOT_SUPPORTED"
        for request, field, expected in (
            (normal | {"model": 7}, "model", "string"),
            (normal | {"prompt": 7}, "prompt", "string"),
            (normal | {"seconds": 8}, "seconds", "integer string; model limits apply"),
            (normal | {"enhance_prompt": "yes"}, "enhance_prompt", "boolean"),
        ):
            error = await call(session, "preflight_video_task", request=request)
            assert error["diagnostic"]["details"] == {"field": field, "expected": expected}
            assert error["diagnostic"]["code"] == error["error"]
        out_of_range = await call(
            session, "preflight_video_task", request=normal | {"seconds": "999"}
        )
        assert out_of_range["error"] == "INVALID_DURATION"
        policy = await call(session, "get_prompt_optimization_policy")
        await call(
            session,
            "set_prompt_optimization_policy",
            enabled=True,
            expected_version=policy["version"],
            confirmed=True,
        )
        shared = await call(session, "preflight_video_task", request=normal)
        assert shared["authorization"]["enabled"] is True
        disabled = await call(
            session, "preflight_video_task", request=normal | {"enhance_prompt": False}
        )
        assert disabled["authorization"]["enabled"] is False
        missing = await call(
            session, "submit_video", request_key="invalid", request={"prompt": "private prompt"}
        )
        assert missing["error"] == "REQUIRED"
        assert missing["diagnostic"]["details"]["field"] == "model"
        secret = "Bearer-sensitive-token"
        invalid = await call(
            session,
            "preflight_video_task",
            request=normal | {"metadata": {secret: "https://example.invalid/?signature=secret"}},
        )
        assert secret not in json.dumps(invalid)
        assert "signature" not in json.dumps(invalid)

        final = await call(
            session,
            "preflight_video_task",
            request={
                "model": "seedance-2.5-standard-draft-to-video",
                "metadata": {"draft_task_id": "task_example"},
            },
        )
        assert final["ok"] and final["audio_source"] == "not_applicable"
        upscale = await call(
            session,
            "preflight_video_task",
            api_id="zhenzhen-upscaler",
            request={
                "model": "zhenzhen-upscaler",
                "metadata": {
                    "content": [
                        {"type": "video_url", "video_url": {"url": "https://example.invalid/a.mp4"}}
                    ]
                },
            },
        )
        assert upscale["ok"] and upscale["audio_source"] == "not_applicable"


@pytest.mark.contract
async def test_mcp_observed_and_legacy_raw_status(surface):
    facade, _, _ = surface
    fixture = Path(__file__).parent / "fixtures/provider/live-observed/query-success-usage.json"
    observation = decode_response(
        fixture.read_bytes(),
        expected_model="seedance-2.0-mini-t2v",
        expected_id="task_live_probe_01",
    )
    async with protocol() as session:
        task = await submit(session, "observed-status")
        tid = task["task_id"]
        await facade.scheduler.state.observe(tid, observation, operation_epoch=0, now=1)
        result = await call(session, "get_task", task_id=tid)
        assert (result["raw_status"], result["normalized_status"], result["remote_state"]) == (
            "SUCCESS",
            "completed",
            "succeeded",
        )
        assert "example.invalid" not in json.dumps(result)
        supplied = json.loads(
            (fixture.parent.parent / "user-supplied/query-completed.json").read_bytes()
        )
        supplied["id"] = "task_live_probe_01"  # Keep the accepted remote identity.
        completed = decode_response(
            json.dumps(supplied).encode(),
            expected_model="seedance-2.0-mini-t2v",
            expected_id="task_live_probe_01",
        )
        await facade.scheduler.state.observe(tid, completed, operation_epoch=0, now=2)
        result = await call(session, "get_task", task_id=tid)
        assert result["raw_status"] == result["normalized_status"] == "completed"
        db = facade.scheduler.db
        for facts in ("{}", '{"provider_status":"Bearer secret"}'):
            await db.execute(
                lambda c, facts=facts: c.execute(
                    "UPDATE remote_observations SET facts=? WHERE task_id=?", (facts, tid)
                )
            )
            legacy = await call(session, "get_task", task_id=tid)
            assert legacy["raw_status"] is None and legacy["normalized_status"] == "completed"
            assert "secret" not in json.dumps(legacy)


@pytest.mark.contract
async def test_full_agent_workflow_and_all_tool_schemas(surface, tmp_path):
    facade, adapter, http = surface
    async with protocol() as session:
        tools = (await session.list_tools()).tools
        assert {t.name for t in tools} == set(TOOL_NAMES)
        for tool in tools:
            assert tool.output_schema
            assert tool.annotations is not None
            assert tool.annotations.read_only_hint == (tool.name in READ_ONLY)
        assert (await call(session, "get_capabilities"))["apis"][0]["model_count"] == 26
        assert (
            await call(
                session,
                "get_capabilities",
                api_id="seedance-video",
                model_id="seedance-2.0-mini-t2v",
            )
        )["operations"]["success_envelope"] == "observed_partial"
        pre = await call(
            session,
            "preflight_video_task",
            request={"model": "seedance-2.0-mini-t2v", "prompt": "secret prompt"},
        )
        assert pre["authorization"]["enabled"] is False
        assert "secret prompt" not in json.dumps(pre)
        policy = await call(session, "get_prompt_optimization_policy")
        await call(
            session,
            "set_prompt_optimization_policy",
            enabled=True,
            expected_version=policy["version"],
            confirmed=True,
        )
        task = await submit(session)
        identifier = task["task_id"]
        assert (await call(session, "find_task_by_request_key", request_key="test"))[
            "task_id"
        ] == identifier
        assert (await call(session, "get_task", task_id=identifier))["authorization"][
            "source"
        ] == "always_allow"
        await facade.scheduler.dispatch()
        adapter.query_failure = True
        for _ in range(6):
            await facade.scheduler.query(identifier, explicit=True)
        row = await call(session, "get_task", task_id=identifier)
        await call(
            session, "resume_task_tracking", task_id=identifier, expected_version=row["version"]
        )
        adapter.query_failure = False
        adapter.status = "completed"
        refreshed = await call(session, "refresh_task", task_id=identifier)
        assert refreshed["remote_state"] == "succeeded"
        artifact = (
            await facade.artifacts.register(
                identifier, [{"url": http.url + "/video?signature=private"}]
            )
        )[0]
        http.responses.append((200, {}, video()))
        await facade.artifacts.download(artifact)
        item = (await call(session, "list_artifacts", task_id=identifier))["items"][0]
        assert item["state"] == "ready"
        assert (await call(session, "verify_artifact", artifact_id=artifact))["state"] == "ready"
        copied = await call(
            session,
            "copy_artifact",
            artifact_id=artifact,
            target_path="out.mp4",
            workspace_root=str(tmp_path / "work"),
        )
        assert copied["copied"]
        assert (tmp_path / "work/out.mp4").read_bytes() == video()
        final = await call(session, "get_task", task_id=identifier)
        assert final["charge"]["amount"] is None
        assert "signature" not in json.dumps(final)
        assert (
            await call(
                session,
                "wait_task",
                task_id=identifier,
                after_version=task["version"],
                timeout_seconds=0,
            )
        )["wait_timed_out"] is False
        assert len(adapter.posts) == 1
        assert (await call(session, "get_service_status"))["generation_slots_held"] == 0
        up = await call(
            session,
            "upscale_video",
            request_key="upscale",
            request={
                "model": "zhenzhen-upscaler",
                "metadata": {
                    "content": [
                        {
                            "type": "video_url",
                            "video_url": {"url": "https://synthetic.example/source.mp4"},
                        }
                    ]
                },
            },
        )
        assert up["accepted"]
        cancelled = await call(
            session, "cancel_task", task_id=up["task_id"], expected_version=up["version"]
        )
        assert cancelled["locally_cancelled"]
        for name, args in {
            "retry_unsubmitted_task": {"task_id": identifier, "expected_version": final["version"]},
            "repair_task_materials": {
                "task_id": identifier,
                "material_id": "missing",
                "source": str(tmp_path / "missing"),
                "expected_version": final["version"],
            },
            "retry_material_cleanup": {"task_id": identifier, "expected_version": final["version"]},
            "retry_task_download": {"task_id": identifier, "expected_version": final["version"]},
        }.items():
            result = await call(session, name, **args)
            assert result is not None
        abandoned = await call(
            session,
            "abandon_task",
            task_id=up["task_id"],
            expected_version=cancelled["version"],
            reason="user decision",
            acknowledge_remote_may_continue=True,
        )
        assert abandoned["auto_mode"] == "abandoned"
        failure = await call(session, "get_task", task_id="missing")
        diagnostic = await call(
            session, "get_diagnostic", diagnostic_id=failure["diagnostic"]["diagnostic_id"]
        )
        assert diagnostic["diagnostic_id"]
        assert (await call(session, "list_tasks"))["items"]


@pytest.mark.integration
async def test_two_clients_pagination_wait_and_exception_visibility(surface):
    facade, _, _ = surface
    async with protocol() as a, protocol() as b:
        tasks = [await submit(a, str(i)) for i in range(3)]
        identifier = tasks[0]["task_id"]

        def change(c):
            return _change(
                c,
                _load(c, identifier),
                {"attention": '["QUERY_RETRIES_EXHAUSTED"]', "auto_mode": "needs_attention"},
                kind="test",
                now="later",
            )

        await facade.db.execute(change)
        actionable = await call(a, "list_tasks", actionable_only=True, limit=1)
        assert actionable["items"][0]["task_id"] == identifier
        assert (await call(a, "get_service_status"))["actionable_attention_count"] == 1
        for session in (a, b):
            assert len((await call(session, "list_tasks", needs_attention=True))["items"]) == 1
        first = await call(a, "list_tasks", limit=1)
        wrong_cursor = await call(
            b, "list_tasks", limit=1, cursor=first["next_cursor"], actionable_only=True
        )
        assert wrong_cursor["error"] == "INVALID_CURSOR"
        second = await call(b, "list_tasks", limit=1, cursor=first["next_cursor"])
        assert second["items"][0]["task_id"] == tasks[1]["task_id"]
        invalid = await call(
            b, "list_tasks", limit=1, cursor=first["next_cursor"], needs_attention=True
        )
        assert invalid["ok"] is False
        waited = await call(a, "wait_task", task_id=identifier, after_version=1, timeout_seconds=1)
        assert waited["version"] == 2 and not waited["wait_timed_out"]
        await facade.db.execute(
            lambda c: c.execute(
                "UPDATE tasks SET last_observed_at='timestamp-only' WHERE task_id=?", (identifier,)
            )
        )
        waited = await call(
            a, "wait_task", task_id=identifier, after_version=2, timeout_seconds=0.1
        )
        assert waited["wait_timed_out"]
        await facade.db.execute(
            lambda c: _change(
                c, _load(c, identifier), {"attention": "[]"}, kind="resolved", now="later"
            )
        )
        assert not (await call(b, "list_tasks", needs_attention=True))["items"]
        for item in tasks[1:]:
            await facade.db.execute(
                lambda c, task_id=item["task_id"]: _change(
                    c,
                    _load(c, task_id),
                    {"attention": '["QUERY_RETRIES_EXHAUSTED","FUTURE_REASON"]'},
                    kind="test",
                    now="later",
                )
            )
        page = await call(a, "list_tasks", actionable_only=True, limit=1)
        assert page["next_cursor"]
        following = await call(
            b, "list_tasks", actionable_only=True, limit=1, cursor=page["next_cursor"]
        )
        assert {page["items"][0]["task_id"], following["items"][0]["task_id"]} == {
            item["task_id"] for item in tasks[1:]
        }
        assert (await call(b, "get_service_status"))["actionable_attention_count"] == 2
        invalid = await call(
            a, "wait_task", task_id=identifier, after_version=2, timeout_seconds=31
        )
        assert invalid["ok"] is False


@pytest.mark.integration
async def test_local_queries_provider_gate_and_sanitized_errors(surface, monkeypatch):
    facade, _, _ = surface
    facade.scheduler = None
    async with protocol() as session:
        task = await submit(session)
        unavailable = await call(session, "refresh_task", task_id=task["task_id"])
        assert unavailable["error"] == "CAPABILITY_UNVERIFIED"
        facade.db._fault.set()
        assert (await call(session, "get_task", task_id=task["task_id"]))["stale"]
        assert (await call(session, "get_service_status"))["storage_fault"]
        facade.db._fault.clear()

        async def fail(task_id):
            raise RuntimeError("Traceback API_KEY=synthetic https://secret/?token=private " * 1000)

        monkeypatch.setattr(facade.queries, "get", fail)
        result = await call(session, "get_task", task_id=task["task_id"])
        assert result["error"] == "INTERNAL_ERROR"
        assert not any(word in json.dumps(result) for word in ("Traceback", "private", "API_KEY"))

        async def fail_uppercase(task_id):
            raise RuntimeError("SYNTHETIC_SECRET_TOKEN")

        monkeypatch.setattr(facade.queries, "get", fail_uppercase)
        result = await call(session, "get_task", task_id=task["task_id"])
        assert result["error"] == result["diagnostic"]["code"] == "INTERNAL_ERROR"
        assert "SYNTHETIC_SECRET_TOKEN" not in json.dumps(result)


@pytest.mark.integration
async def test_protocol_cancellation_and_committed_management(surface, monkeypatch):
    facade, _, _ = surface
    accepted = asyncio.Event()
    release = asyncio.Event()
    original = facade.admission.submit

    async def delayed(*args, **kwargs):
        result = await original(*args, **kwargs)
        accepted.set()
        await release.wait()
        return result

    monkeypatch.setattr(facade.admission, "submit", delayed)
    async with protocol() as a, protocol() as b:
        submitting = asyncio.create_task(submit(a, "cancel-waiter"))
        await asyncio.wait_for(accepted.wait(), 5)
        submitting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await submitting
        release.set()
        found = await call(b, "find_task_by_request_key", request_key="cancel-waiter")
        assert found["accepted"] and not found["locally_cancelled"]
        identifier = found["task_id"]
        waiting = asyncio.create_task(
            call(
                a,
                "wait_task",
                task_id=identifier,
                after_version=found["version"],
                timeout_seconds=30,
            )
        )
        await asyncio.sleep(0.1)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        committed = asyncio.Event()
        finish = asyncio.Event()
        cancel = facade.state.cancel_unsubmitted

        async def lost(*args, **kwargs):
            result = await cancel(*args, **kwargs)
            committed.set()
            await finish.wait()
            return result

        monkeypatch.setattr(facade.state, "cancel_unsubmitted", lost)
        operation = asyncio.create_task(
            call(a, "cancel_task", task_id=identifier, expected_version=found["version"])
        )
        await asyncio.wait_for(committed.wait(), 5)
        operation.cancel()
        with pytest.raises(asyncio.CancelledError):
            await operation
        finish.set()
        current = await call(b, "get_task", task_id=identifier)
        assert current["locally_cancelled"] and current["version"] > found["version"]


@pytest.mark.integration
async def test_duplicate_resume_and_conflict_over_protocol(surface):
    facade, _, _ = surface
    async with protocol() as a, protocol() as b:
        task = await submit(a)
        identifier = task["task_id"]
        await facade.scheduler.dispatch()
        row = await call(a, "get_task", task_id=identifier)
        abandoned = await call(
            a,
            "abandon_task",
            task_id=identifier,
            expected_version=row["version"],
            reason="pause tracking",
            acknowledge_remote_may_continue=True,
        )
        results = await asyncio.gather(
            *(
                call(
                    s,
                    "resume_task_tracking",
                    task_id=identifier,
                    expected_version=abandoned["version"],
                )
                for s in (a, b)
            )
        )
        assert results[0]["version"] == results[1]["version"]
        assert results[0]["generation_slot_held"] == 1
        rounds = await facade.db.execute(
            lambda c: c.execute(
                "SELECT tracking_round FROM tasks WHERE task_id=?", (identifier,)
            ).fetchone()[0],
            write=False,
        )
        assert rounds == 2
        stale = await call(
            a,
            "abandon_task",
            task_id=identifier,
            expected_version=abandoned["version"],
            reason="new decision",
            acknowledge_remote_may_continue=True,
        )
        assert stale["error"] == "VERSION_CONFLICT"
        assert stale["task"]["version"] == results[0]["version"]


@pytest.mark.integration
async def test_copy_cancellation_before_publish_preserves_target(surface, tmp_path, monkeypatch):
    facade, adapter, http = surface
    async with protocol() as a, protocol() as b:
        task = await submit(a)
        identifier = task["task_id"]
        await facade.scheduler.dispatch()
        adapter.status = "completed"
        await facade.scheduler.refresh(identifier)
        artifact = (await facade.artifacts.register(identifier, [{"url": http.url + "/video"}]))[0]
        http.responses.append((200, {}, video()))
        await facade.artifacts.download(artifact)
        entered = threading.Event()
        release = threading.Event()
        cancelled = asyncio.Event()
        original = facade.artifacts.copy

        def hook(point):
            if point == "copy_before_publish":
                entered.set()
                release.wait(5)

        async def copy(*args, **kwargs):
            try:
                return await original(*args, **kwargs, hook=hook)
            except asyncio.CancelledError:
                cancelled.set()
                raise

        monkeypatch.setattr(facade.artifacts, "copy", copy)
        target = tmp_path / "protected.mp4"
        target.write_bytes(b"existing user file")
        operation = asyncio.create_task(
            call(a, "copy_artifact", artifact_id=artifact, target_path=str(target), overwrite=True)
        )
        assert await asyncio.to_thread(entered.wait, 5)
        operation.cancel()
        with pytest.raises(asyncio.CancelledError):
            await operation
        await asyncio.sleep(0.15)
        release.set()
        await asyncio.wait_for(cancelled.wait(), 5)
        assert target.read_bytes() == b"existing user file"
        assert (await call(b, "get_task", task_id=identifier))["delivery"] == "ready"


@pytest.mark.integration
async def test_bounded_pages_and_oversized_response_preserve_identity(surface, monkeypatch):
    facade, _, _ = surface
    from dataclasses import replace

    limits = dict(facade.config.limits) | {"TOOL_RESPONSE_BYTES_LIMIT": 3000}
    facade.config = replace(facade.config, limits=limits)
    facade.queries.config = facade.config
    async with protocol() as session:
        for i in range(5):
            await submit(session, str(i))
        page = await call(session, "list_tasks", limit=5)
        assert 0 < len(page["items"]) < 5
        assert len(json.dumps(page, ensure_ascii=False).encode()) < 3000
        assert page["next_cursor"]
        task = page["items"][0]

        async def oversized(task_id):
            return task | {"untrusted_extra": "x" * 40000}

        monkeypatch.setattr(facade.queries, "get", oversized)
        result = await call(session, "get_task", task_id=task["task_id"])
        assert result["truncated"] and result["task_id"] == task["task_id"]
        assert result["version"] == task["version"] and result["allowed_actions"]
        assert "untrusted_extra" not in result


@pytest.mark.integration
async def test_observed_progress_changes_version_but_observation_time_does_not(surface):
    from dataclasses import replace

    facade, adapter, _ = surface
    async with protocol() as session:
        task = await submit(session)
        identifier = task["task_id"]
        await facade.scheduler.dispatch()
        await facade.scheduler.refresh(identifier)
        first = await call(session, "get_task", task_id=identifier)
        await facade.scheduler.refresh(identifier)
        same = await call(
            session,
            "wait_task",
            task_id=identifier,
            after_version=first["version"],
            timeout_seconds=0.01,
        )
        assert same["wait_timed_out"]
        row = await facade.scheduler._row(identifier)
        observation = replace(await adapter.query(row), progress=75)
        await facade.state.observe(
            identifier, observation, operation_epoch=row["epoch"], now="later"
        )
        changed = await call(
            session,
            "wait_task",
            task_id=identifier,
            after_version=first["version"],
            timeout_seconds=0,
        )
        assert not changed["wait_timed_out"] and changed["progress"] == 75
