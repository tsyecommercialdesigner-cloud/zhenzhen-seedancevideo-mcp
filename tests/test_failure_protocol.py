"""Existing historical hold, two stdio clients and a full backend restart."""

import asyncio
import json
from pathlib import Path

import pytest
from test_main_video_protocol import WORKER, wait_state
from test_tools import call, protocol
from test_windows_integration import backend as backend

from zhenzhen_seedance_video.admission import AdmissionService
from zhenzhen_seedance_video.models import BASE_URL
from zhenzhen_seedance_video.storage import Database
from zhenzhen_seedance_video.windows_security import CredentialBindings

pytestmark = pytest.mark.integration


async def seed(config, original):
    binding = CredentialBindings(config.root / "credentials").bind(
        api_key=config.api_key, endpoint=BASE_URL
    )
    db = Database(config.state_dir)
    adm = AdmissionService(db, config, binding)
    try:
        task = await adm.submit(
            "historical",
            {
                "model": "seedance-2.0-fast-multi",
                "prompt": "synthetic",
                "metadata": {
                    "content": [
                        {"type": "image_url", "image_url": {"url": {"local_path": str(original)}}}
                    ]
                },
            },
        )

        def historical(c):
            c.execute("""UPDATE tasks SET stage='tracking',remote_state='running',
                remote_id='task_anon_domestic_01',generation_slot_held=1,tracking_round=1,
                auto_mode='needs_attention',attention='["QUERY_RESPONSE_INVALID"]'""")
            return c.execute("SELECT managed_path FROM material_copies").fetchone()[0]

        managed = await db.execute(historical)
        # Ownership safety should leave an independently modified copy untouched.
        await asyncio.to_thread(Path(managed).write_bytes, b"changed")
        return task["task_id"]
    finally:
        await adm.close()
        await db.close()


async def test_two_clients_refresh_then_restart(backend, tmp_path, monkeypatch):
    start, control, _, config = backend
    monkeypatch.setenv("ZHENZHEN_SEEDANCE_CLEANUP_RETRIES", "1")
    original = tmp_path / "source.png"
    await asyncio.to_thread(original.write_bytes, b"original")
    tid = await seed(config, original)
    child = await start("failure-replay", worker=WORKER)
    async with protocol() as a, protocol() as b:
        result = await call(a, "list_tasks", attention_reason="QUERY_RESPONSE_INVALID")
        (held,) = result["items"]
        assert held["task_id"] == tid and held["generation_slot_held"]
        assert (await call(b, "get_service_status"))["host_count"] == 2
        waiter = asyncio.create_task(
            call(b, "wait_task", task_id=tid, after_version=held["version"], timeout_seconds=4)
        )
        refreshed = await call(a, "refresh_task", task_id=tid)
        seen = await waiter
        assert not seen["wait_timed_out"] and refreshed["query_succeeded"]
        assert seen["failure_diagnostic"] == refreshed["failure_diagnostic"]
        assert seen["charge"] == {"state": "confirmed", "amount": "0", "currency": "¥"}
        assert seen["remote_error_code"] == "PROVIDER_INPUT_IMAGE_REJECTED"
        assert seen["remote_state"] == "failed" and not seen["generation_slot_held"]
        failed = await wait_state(b, tid, lambda r: r["cleanup_state"] == "failed")
        assert "retry_material_cleanup" in failed["allowed_actions"]
    assert await asyncio.to_thread(child.wait, timeout=12) == 0
    restarted = await start("failure-replay", worker=WORKER)
    async with protocol() as c:
        row = await call(c, "find_task_by_request_key", request_key="historical")
        assert row["task_id"] == tid and row["charge"] == seen["charge"]
        diag = row["failure_diagnostic"]
        assert (
            diag
            == seen["failure_diagnostic"]
            == await call(c, "get_diagnostic", diagnostic_id=diag["diagnostic_id"])
        )
        assert not (await call(c, "list_tasks", attention_reason="QUERY_RESPONSE_INVALID"))["items"]
        problems = await call(c, "list_tasks", attention_reason="MATERIAL_CLEANUP_FAILED")
        assert problems["items"][0]["task_id"] == tid
        assert (await call(c, "get_service_status"))["generation_slots_held"] == 0
        assert not (await call(c, "list_api_protections"))["items"]
        assert not (await call(c, "list_artifacts", task_id=tid))["items"]
    assert await asyncio.to_thread(restarted.wait, timeout=12) == 0
    assert json.loads((control / "requests.jsonl").read_text()) == {"kind": "query"}
    assert await asyncio.to_thread(original.read_bytes) == b"original"
