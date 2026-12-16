"""Transactional orthogonal task facts and version/epoch control."""

import json
import sqlite3
import uuid

from .cleanup_rules import enqueue_cleanup
from .protections import blocked
from .query_diagnostics import CONFLICTS, latest_query_issue, reference_for, store_query_issue
from .storage import Database, StorageError

QUERY_ATTENTION = {
    "QUERY_RETRIES_EXHAUSTED",
    "TRACKING_TIMEOUT",
    "SUBMISSION_UNKNOWN",
    "QUERY_REQUEST_TIMEOUT",
    "QUERY_RESPONSE_INVALID",
    "PROVIDER_AUTH_OR_PERMISSION",
    "PROVIDER_RESPONSE_REJECTED",
    "PROVIDER_TEMPORARY",
    "CONNECTION_IDENTITY_UNVERIFIED",
    "CLOCK_ROLLBACK_REQUIRES_REVIEW",
}


TERMINAL = frozenset({"succeeded", "failed", "cancelled"})
REMOTE_STATES = {
    "queued": "queued",
    "in_progress": "running",
    "completed": "succeeded",
    "failed": "failed",
}
PUBLIC_FIELDS = (
    "task_id",
    "stage",
    "remote_state",
    "remote_id",
    "auto_mode",
    "delivery",
    "cleanup_state",
    "cancel_requested",
    "locally_cancelled",
    "generation_slot_held",
    "version",
    "epoch",
)


class StateError(RuntimeError):
    def __init__(self, code, snapshot=None):
        super().__init__(code)
        self.snapshot = snapshot


def _load(connection, task_id):
    row = connection.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
    if row is None:
        raise StateError("TASK_NOT_FOUND")
    return dict(row)


def _public(row):
    return {key: row[key] for key in PUBLIC_FIELDS} | {"attention": json.loads(row["attention"])}


def _version(row, expected):
    if row["version"] != expected:
        raise StateError("VERSION_CONFLICT", _public(row))


def _change(connection, row, updates, *, kind, now, force=False):
    updates = {key: value for key, value in updates.items() if row[key] != value}
    if not updates and not force:
        return _public(row)
    updates["version"] = row["version"] + 1
    # Names are internal constants, never caller-provided SQL identifiers.
    connection.execute(
        "UPDATE tasks SET " + ",".join(f"{key}=?" for key in updates) + " WHERE task_id=?",
        (*updates.values(), row["task_id"]),
    )
    row.update(updates)
    enqueue_cleanup(connection, row)
    connection.execute(
        """INSERT INTO task_events(task_id,version,epoch,kind,recorded_at,details)
           VALUES (?,?,?,?,?,'{}')""",
        (row["task_id"], row["version"], row["epoch"], kind, now),
    )
    return _public(row)


class TaskState:
    def __init__(self, database: Database):
        self.database = database
        self.diagnostics = None

    async def query_error(self, task_id, *, epoch, now, code, details, attention):
        def save(c):
            row = _load(c, task_id)
            if row["epoch"] != epoch:
                return _public(row)
            previous = latest_query_issue(c, task_id)
            current = reference_for(self.diagnostics, previous, task_id, code, details)
            updates = {}
            if attention and row["auto_mode"] != "abandoned":
                reasons = set(json.loads(row["attention"])) | {attention}
                updates.update(auto_mode="needs_attention", attention=json.dumps(sorted(reasons)))
            result = _change(
                c, row, updates, kind="query_error", now=now, force=current != previous
            )
            if current != previous:
                store_query_issue(c, row, current, now)
            return result

        return await self.database.execute(save)

    async def get(self, task_id):
        return await self.database.execute(lambda c: _public(_load(c, task_id)), write=False)

    async def begin_submission(
        self,
        task_id,
        *,
        expected_version,
        connection_binding,
        limit,
        now,
        deadline,
        preparation_guard=None,
    ):
        if type(limit) is not int or limit < 1:
            raise StateError("INVALID_GENERATION_LIMIT")

        def transaction(c):
            row = _load(c, task_id)
            _version(row, expected_version)
            if row["connection_binding"] != connection_binding:
                raise StateError("CONNECTION_IDENTITY_UNVERIFIED")
            if (
                row["stage"] not in ("queued", "preparing")
                or row["remote_state"] != "not_submitted"
                or row["auto_mode"] != "active"
                or row["locally_cancelled"]
            ):
                raise StateError("SUBMISSION_NOT_ALLOWED", _public(row))
            if preparation_guard is not None:
                preparation_guard(c, task_id)
            if blocked(c, row["api_id"], row["model"]):
                raise StateError("API_PROTECTED", _public(row))
            occupied = c.execute("SELECT sum(generation_slot_held) FROM tasks").fetchone()[0] or 0
            if c.execute(
                "SELECT 1 FROM material_copies WHERE task_id=? AND state!='ready'", (task_id,)
            ).fetchone():
                raise StateError("MATERIAL_NOT_READY", _public(row))
            if occupied >= limit:
                raise StateError("GENERATION_CAPACITY_UNAVAILABLE")
            attempt_id = str(uuid.uuid4())
            c.execute(
                """INSERT INTO attempts(attempt_id,task_id,phase,round,epoch,state,
                   started_at,remaining_budget) VALUES (?,?,'submit',?,?,'intent',?,0)""",
                (attempt_id, task_id, row["tracking_round"] + 1, row["epoch"], now),
            )
            result = _change(
                c,
                row,
                {
                    "stage": "submitting",
                    "remote_state": "unknown",
                    "generation_slot_held": 1,
                    "tracking_round": row["tracking_round"] + 1,
                    "tracking_started_at": now,
                    "tracking_deadline": deadline,
                },
                kind="submission_intent",
                now=now,
            )
            return result | {"attempt_id": attempt_id}

        return await self.database.execute(transaction)

    async def cancel_unsubmitted(self, task_id, *, expected_version, now):
        def transaction(c):
            row = _load(c, task_id)
            if row["locally_cancelled"]:
                return _public(row)
            _version(row, expected_version)
            if (
                row["stage"] not in ("queued", "preparing")
                or row["remote_state"] != "not_submitted"
            ):
                raise StateError("REMOTE_CANCEL_CAPABILITY_UNVERIFIED", _public(row))
            return _change(
                c,
                row,
                {
                    "stage": "settled",
                    "locally_cancelled": 1,
                    "cancel_requested": 1,
                    "generation_slot_held": 0,
                    "cleanup_state": "pending",
                    "epoch": row["epoch"] + 1,
                },
                kind="local_cancel",
                now=now,
            )

        return await self.database.execute(transaction)

    async def abandon(self, task_id, *, expected_version, reason, confirmed, now):
        if (
            confirmed is not True
            or not isinstance(reason, str)
            or not reason.strip()
            or len(reason) > 512
        ):
            raise StateError("ABANDON_CONFIRMATION_REQUIRED")

        def transaction(c):
            row = _load(c, task_id)
            # Distinct reasons are distinct management intentions.
            previous = c.execute(
                "SELECT details FROM task_events WHERE task_id=? AND kind='abandon' "
                "ORDER BY event_id DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            if (
                row["auto_mode"] == "abandoned"
                and previous
                and json.loads(previous[0]).get("reason") == reason
            ):
                return _public(row)
            _version(row, expected_version)
            result = _change(
                c,
                row,
                {
                    "auto_mode": "abandoned",
                    "generation_slot_held": 0,
                    "cleanup_state": "pending",
                    "epoch": row["epoch"] + 1,
                },
                kind="abandon",
                now=now,
            )
            c.execute(
                "UPDATE task_events SET details=? WHERE event_id=last_insert_rowid()",
                (json.dumps({"reason": reason}),),
            )
            return result

        return await self.database.execute(transaction)

    async def observe(
        self, task_id, observation, *, operation_epoch, now, query_binding=None, explicit=False
    ):
        """Only already-correlated parser observations enter this internal method.

        Explicit refresh/resume authorization remains the scheduler's job. An
        observation alone never revives stopped automatic execution.
        """

        def transaction(c):
            row = _load(c, task_id)
            if query_binding is not None and (
                query_binding != row["connection_binding"] or not row["remote_id"]
            ):
                raise StateError("QUERY_IDENTITY_UNAVAILABLE")
            if observation.model != row["model"] or (
                row["remote_id"] is not None and row["remote_id"] != observation.remote_id
            ):
                raise StateError("REMOTE_IDENTITY_MISMATCH")
            remote = REMOTE_STATES[observation.status]
            conflict = row["remote_state"] in TERMINAL and row["remote_state"] != remote
            regression = row["remote_state"] == "running" and remote == "queued"
            previous = c.execute(
                "SELECT facts FROM remote_observations WHERE task_id=? "
                "AND terminal_conflict=0 ORDER BY rowid DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            prior = json.loads(previous[0]) if previous else {}
            prior_issue = latest_query_issue(c, task_id)
            issue = {}
            if prior_issue.get("code") in CONFLICTS:
                issue = prior_issue
            facts = {
                "progress": observation.progress,
                "url": observation.video_url,
                "error_code": observation.error_code,
                "provider_status": observation.provider_status,
                "last_frame_url": observation.last_frame_url,
                "draft_task_id": observation.draft_task_id,
            }
            if remote == "failed" and not conflict:
                if observation.provider_code == "1501":
                    facts["provider_code"] = "1501"
                if (
                    row["remote_state"] == "failed"
                    and prior.get("error_code") == "PROVIDER_INPUT_IMAGE_REJECTED"
                ):
                    facts.update(
                        error_code=prior["error_code"], provider_code=prior.get("provider_code")
                    )
                charge = observation.charge
                if observation.charge_issue:
                    facts["charge_issue"] = observation.charge_issue
                elif prior.get("charge_issue") and (
                    charge is None or charge.amount is None or charge.currency is None
                ):
                    facts["charge_issue"] = prior["charge_issue"]
                failure_code = facts["error_code"]
                if failure_code not in ("PROVIDER_INPUT_IMAGE_REJECTED", "video_generation_failed"):
                    failure_code = "REMOTE_TASK_FAILED"
                facts["failure_diagnostic"] = reference_for(
                    self.diagnostics, prior.get("failure_diagnostic"), task_id, failure_code
                )
            changed = previous is not None and any(
                prior.get(k) != facts.get(k)
                for k in (
                    "progress",
                    "error_code",
                    "provider_code",
                    "charge_issue",
                    "provider_status",
                )
            )
            c.execute(
                """INSERT INTO remote_observations(observation_id,task_id,epoch,remote_id,
                   raw_status,observed_at,source,facts,terminal_conflict)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    str(uuid.uuid4()),
                    task_id,
                    operation_epoch,
                    observation.remote_id,
                    observation.status,
                    now,
                    "compatibility-parser",
                    json.dumps(facts),
                    int(conflict or regression),
                ),
            )
            if not conflict and not regression:
                c.execute("UPDATE tasks SET last_observed_at=? WHERE task_id=?", (now, task_id))
            updates = {"remote_id": observation.remote_id}
            if conflict or regression:
                reason = "REMOTE_TERMINAL_CONFLICT" if conflict else "REMOTE_STATE_REGRESSION"
                field = (
                    "data.status"
                    if observation.provider_status
                    in ("NOT_START", "IN_PROGRESS", "SUCCESS", "FAILURE")
                    else "status"
                )
                issue = reference_for(
                    self.diagnostics, prior_issue, task_id, reason, {"field": field}
                )
                reasons = set(json.loads(row["attention"])) | {reason}
                updates["attention"] = json.dumps(sorted(reasons))
                if row["auto_mode"] != "abandoned":
                    updates["auto_mode"] = "needs_attention"
            else:
                updates["remote_state"] = remote
                if observation.charge_issue and row["charge_state"] != "confirmed":
                    updates["charge_state"] = "invalid"
                if remote in TERMINAL:
                    updates["generation_slot_held"] = 0
                current = operation_epoch == row["epoch"] and row["auto_mode"] == "active"
                if (
                    current
                    and remote == "succeeded"
                    and row["delivery"] not in ("ready", "missing", "changed")
                ):
                    updates.update(
                        stage="downloading",
                        delivery="partial" if row["delivery"] == "partial" else "pending",
                    )
                    if observation.attention:
                        updates.update(
                            auto_mode="needs_attention",
                            attention=json.dumps([observation.attention]),
                        )
                elif remote == "failed" and (
                    current or (explicit and operation_epoch == row["epoch"])
                ):
                    reasons = set(json.loads(row["attention"])) - QUERY_ATTENTION
                    updates.update(
                        stage="settled",
                        attention=json.dumps(sorted(reasons)),
                    )
                    if row["auto_mode"] != "abandoned" and (
                        row["stage"] != "settled" or not reasons
                    ):
                        updates["auto_mode"] = "needs_attention" if reasons else "active"
                    if (
                        row["cleanup_state"] == "none"
                        and c.execute(
                            "SELECT 1 FROM material_copies WHERE task_id=? AND state!='cleaned'",
                            (task_id,),
                        ).fetchone()
                    ):
                        updates["cleanup_state"] = "pending"
            _change(
                c,
                row,
                updates,
                kind="remote_observation",
                now=now,
                force=(changed and not conflict and not regression) or prior_issue != issue,
            )
            if prior_issue != issue:
                store_query_issue(c, row, issue, now)

            if observation.charge is not None and not conflict and not regression:
                from .charges import record_charge_transaction

                record_charge_transaction(c, task_id, observation.charge, now=now)
            result = _public(_load(c, task_id))
            if query_binding is not None:
                result["query_succeeded"] = not conflict and not regression
            return result

        def persist(c):
            try:
                return transaction(c)
            except sqlite3.IntegrityError as error:
                # A rejected terminal fact cannot be handled as a user input conflict.
                if observation.status == "failed":
                    raise StorageError("STORAGE_FAULT") from error
                raise

        return await self.database.execute(persist)
