from decimal import Decimal

import pytest

from zhenzhen_seedance_video.charges import ActualCharge, record_actual_charge
from zhenzhen_seedance_video.storage import Database

pytestmark = pytest.mark.component


@pytest.fixture
async def charged_database(tmp_path):
    database = Database(tmp_path / "state")
    await database.execute(
        lambda c: (
            c.execute("""INSERT INTO tasks(task_id,request_key,api_id,
        model,kind,rule_version,intent_digest,effective_parameters,output_dir,
        connection_binding,created_at,remote_state,delivery)
        VALUES ('t','r','seedance-video','synthetic','t2v','1','digest','{}',
        'D:\\test','b','now','succeeded','ready')""").rowcount
        )
    )
    try:
        yield database
    finally:
        await database.close()


async def test_actual_amount_is_decimal_replaced_not_accumulated(charged_database):
    charge = ActualCharge(Decimal("8.750000000000000000001"), "CNY", "completed", "a" * 64)
    first = await record_actual_charge(charged_database, "t", charge, now="1")
    second = await record_actual_charge(charged_database, "t", charge, now="2")
    assert first == second
    assert first["amount"] == "8.750000000000000000001"
    refund = ActualCharge(Decimal("0"), "CNY", "failed", "b" * 64)
    result = await record_actual_charge(charged_database, "t", refund, now="3")
    assert result["amount"] == "0"
    assert (
        await charged_database.execute(
            lambda c: c.execute("SELECT delivery FROM tasks WHERE task_id='t'").fetchone()[0]
        )
        == "ready"
    )


@pytest.mark.parametrize("amount,currency", [(None, None), (Decimal("8.75"), None), (None, "CNY")])
async def test_missing_fee_is_not_zero_or_artifact_failure(charged_database, amount, currency):
    charge = ActualCharge(amount, currency, "completed", "a" * 64)
    result = await record_actual_charge(charged_database, "t", charge, now="1")
    assert result["state"] == "incomplete"
    assert result["amount"] is None
    assert await charged_database.execute(
        lambda c: c.execute("SELECT remote_state,delivery FROM tasks").fetchone()[:]
    ) == ("succeeded", "ready")


async def test_missing_later_fee_keeps_last_confirmed_value(charged_database):
    first = await record_actual_charge(
        charged_database, "t", ActualCharge(Decimal("8.75"), "CNY", "completed", "a" * 64), now="1"
    )
    later = await record_actual_charge(
        charged_database, "t", ActualCharge(None, None, "completed", "b" * 64), now="2"
    )
    assert later == first


@pytest.mark.parametrize("amount", [8.75, Decimal("NaN"), Decimal("Infinity"), Decimal("-1")])
def test_non_exact_or_invalid_amount_rejected(amount):
    with pytest.raises(ValueError, match="AMOUNT"):
        ActualCharge(amount, "CNY", "completed", "a" * 64)


async def test_failure_observations_across_restart(tmp_path):
    import json
    from pathlib import Path

    from zhenzhen_seedance_video.provider_response import decode_response
    from zhenzhen_seedance_video.task_state import TaskState

    data = json.loads(
        (
            Path(__file__).parent / "fixtures/provider/failure-observed/query-failure.json"
        ).read_bytes()
    )
    d = data["data"]
    model = d["data"]["model"]
    database = Database(tmp_path / "state")

    async def replay(usage, expected) -> None:
        if usage is None:
            d.pop("usage", None)
        else:
            d["usage"] = usage
        observation = decode_response(
            json.dumps(data).encode(), expected_model=model, expected_id=d["task_id"]
        )
        await TaskState(database).observe("t", observation, operation_epoch=0, now="1")
        row = await database.execute(
            lambda c: c.execute(
                "SELECT charge_state,actual_amount,actual_currency FROM tasks"
            ).fetchone()[:]
        )
        assert row == (
            expected,
            "0" if expected == "confirmed" else None,
            "¥" if expected == "confirmed" else None,
        )

    try:
        await database.execute(
            lambda c: (
                c.execute(
                    """INSERT INTO tasks(task_id,request_key,api_id,model,kind,rule_version,
            intent_digest,effective_parameters,output_dir,connection_binding,created_at)
        VALUES('t','r','seedance-video',?,'multi','1','d','{}','out','b','now')""",
                    (model,),
                ).rowcount
            )
        )
        await replay(None, "not_returned")
        d["data"].pop("error")
        await replay({"amount": 1}, "incomplete")
        await replay({"currency": "USD"}, "incomplete")
        await replay({"amount": False}, "invalid")
        await database.close()
        database = Database(tmp_path / "state")
        zero = {"amount": 0, "currency": "¥"}
        await replay(zero, "confirmed")
        await replay(zero, "confirmed")
        await replay({"amount": 1}, "confirmed")
        await replay({"amount": "BAD"}, "confirmed")
        await replay(None, "confirmed")
        await replay(zero, "confirmed")

        def check(c):
            assert c.execute("SELECT count(*) FROM charge_observations").fetchone()[0] == 3
            facts = json.loads(
                c.execute(
                    "SELECT facts FROM remote_observations ORDER BY rowid DESC LIMIT 1"
                ).fetchone()[0]
            )
            assert facts["provider_code"] == "1501" and "charge_issue" not in facts

        await database.execute(check)
    finally:
        await database.close()
