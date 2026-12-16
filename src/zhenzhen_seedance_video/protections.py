"""Durable dispatch gates and their versioned management operations."""

import hashlib
import hmac
import json
import re
import secrets
import uuid
from collections import Counter
from datetime import UTC, datetime

from .error_codes import PublicInputError, PublicOperationError
from .models import UPSCALER, VIDEO_MODELS

API_IDS = {"seedance-video", UPSCALER.api_id}
MODELS = dict(VIDEO_MODELS) | {UPSCALER.model_id: UPSCALER}
REASONS = {
    "PROVIDER_AUTH_OR_PERMISSION",
    "PROVIDER_RESPONSE_REJECTED",
    "UPLOAD_AUTH_OR_PERMISSION",
}
PHASES = {"submit", "query", "upload"}
EMERGENCY_REASONS = {"verification_unavailable", "verification_failed", "other_emergency"}
WARNING = "符合原条件的排队任务可能恢复派发并计费。"
REVISION = "protection_revision"


def blocked(c, api_id, model_id):
    return (
        c.execute(
            "SELECT 1 FROM preferences WHERE name IN (?,?,?) AND value='true'",
            ("dispatch:all", f"dispatch:{api_id}", f"dispatch:model:{model_id}"),
        ).fetchone()
        is not None
    )


def _active(c):
    return c.execute(
        "SELECT name,source,updated_at FROM preferences "
        "WHERE name GLOB 'dispatch:*' AND value='true' ORDER BY name"
    ).fetchall()


def _value(c, name):
    row = c.execute("SELECT value FROM preferences WHERE name=?", (name,)).fetchone()
    return json.loads(row[0]) if row else None


def _save(c, name, value, source="protection_manager", now=None):
    c.execute(
        "INSERT OR REPLACE INTO preferences VALUES (?, ?, 1, ?, ?, NULL)",
        (name, json.dumps(value), source, now or datetime.now(UTC).isoformat()),
    )


def _rotate(c):
    _save(c, REVISION, uuid.uuid4().hex)


def _metadata(source):
    if source.startswith("{"):
        try:
            parsed = json.loads(source)
            if isinstance(parsed, dict) and re.fullmatch("[0-9a-f]{32}", parsed.get("version", "")):
                return parsed
        except (ValueError, TypeError):
            pass
    return {}


def _scope_type(scope):
    if scope == "all":
        return "global"
    if scope in API_IDS:
        return "api"
    if scope.startswith("model:") and scope[6:] in MODELS:
        return "model"
    return "unknown"


def _record(row):
    name, source, updated_at = row
    scope = name.removeprefix("dispatch:")
    kind = _scope_type(scope)
    meta = _metadata(source)
    reason, phase = meta.get("reason"), meta.get("phase")
    service_check = (
        kind == "api"
        and phase == "query"
        and reason == "PROVIDER_RESPONSE_REJECTED"
        and bool(meta.get("task_id"))
    )
    evidence = "service_verified" if service_check else "operator_confirmed"
    return {
        "scope": scope if kind != "unknown" else None,
        "scope_type": kind,
        "version": meta.get("version"),
        "reason": reason if reason in REASONS else "UNKNOWN",
        "phase": phase if phase in PHASES else "unknown",
        "recorded_at": updated_at,
        "http_status": meta.get("http_status"),
        "task_id": meta.get("task_id"),
        "evidence_kind": evidence,
    }


def _summary(records):
    counts = Counter(record["scope_type"] for record in records)
    return {
        "count": len(records),
        "counts_by_scope": dict(counts),
        "unknown_reason_count": sum(record["reason"] == "UNKNOWN" for record in records),
    }


def _preview_id(c, rows):
    # The revision also detects a transient gate added and removed between previews.
    data = json.dumps([_value(c, REVISION), [list(row) for row in rows]], separators=(",", ":"))
    return "set:" + hashlib.sha256(data.encode()).hexdigest()


class Protections:
    def __init__(self, database, configuration, *, verification_binding=None):
        self.db, self.config = database, configuration
        self.verification_binding = verification_binding
        self._cursor_key = secrets.token_bytes(32)

    def _record(self, c, row):
        record = _record(row)
        if record["evidence_kind"] == "service_verified":
            eligible = (
                self.verification_binding is not None
                and c.execute(
                    "SELECT 1 FROM tasks WHERE task_id=? AND api_id=? "
                    "AND connection_binding=? AND remote_id IS NOT NULL AND remote_id!=''",
                    (record["task_id"], record["scope"], self.verification_binding),
                ).fetchone()
            )
            if not eligible:
                record["evidence_kind"] = "operator_confirmed"
        return record

    async def initialize(self):
        def migrate(c):
            changed = False
            for name, source, updated_at in _active(c):
                if not _metadata(source):
                    _save(c, name, True, json.dumps({"version": uuid.uuid4().hex}), updated_at)
                    changed = True
            if changed or _value(c, REVISION) is None:
                _rotate(c)

        await self.db.execute(migrate)

    async def activate(self, scope, *, now, failure=None, phase=None, task_id=None):
        if _scope_type(scope) == "unknown":
            scope = "all"
        reason = failure.code if failure else None
        status = failure.http_status if failure else None
        metadata = {
            "version": uuid.uuid4().hex,
            "reason": reason if reason in REASONS else None,
            "phase": phase if phase in PHASES else None,
            "http_status": status if type(status) is int and 100 <= status <= 599 else None,
            "task_id": task_id,
        }

        def persist(c):
            _save(c, "dispatch:" + scope, True, json.dumps(metadata), now)
            _rotate(c)

        await self.db.execute(persist)

    async def list(self, *, api_id=None, model_id=None, limit=None, cursor=None):
        if model_id is not None:
            model = MODELS.get(model_id)
            if model is None or (api_id is not None and api_id != model.api_id):
                raise PublicInputError("MODEL_NOT_SUPPORTED")
            api_id = model.api_id
        if api_id is not None and api_id not in API_IDS:
            raise PublicInputError("INVALID_PROTECTION_SCOPE")
        limit = self.config.limits["PAGE_DEFAULT_SIZE"] if limit is None else limit
        if type(limit) is not int or not 1 <= limit <= self.config.limits["PAGE_MAX_SIZE"]:
            raise PublicInputError("INVALID_PAGE_SIZE")

        def read(c):
            rows = _active(c)
            context = f"{_preview_id(c, rows)}|{api_id}|{model_id}"
            offset = 0
            if cursor is not None:
                match = re.fullmatch(r"([1-9][0-9]{0,8})\.([a-f0-9]{64})", cursor)
                if match is None or not hmac.compare_digest(
                    match[2], self._cursor_signature(context, match[1])
                ):
                    raise PublicInputError("INVALID_CURSOR")
                offset = int(match[1])
            records = []
            for row in rows:
                record = self._record(c, row)
                scope = record["scope"]
                if (
                    api_id is None
                    or scope in ("all", api_id)
                    or (
                        record["scope_type"] == "model"
                        and MODELS[scope[6:]].api_id == api_id
                        and (model_id is None or scope[6:] == model_id)
                    )
                ):
                    records.append(record)
            items = []
            budget = self.config.limits["TOOL_RESPONSE_BYTES_LIMIT"] - 512
            for record in records[offset : offset + limit]:
                if len(json.dumps(items + [record]).encode()) > budget:
                    break
                items.append(record)
            if not items and offset < len(records):
                raise PublicOperationError("RESPONSE_LIMIT_TOO_SMALL")
            next_offset = offset + len(items)
            return {
                "items": items,
                "next_cursor": (
                    f"{next_offset}.{self._cursor_signature(context, str(next_offset))}"
                    if next_offset < len(records)
                    else None
                ),
                "stale": self.db.storage_fault,
            }

        return await self.db.execute(read, write=False)

    def _cursor_signature(self, context, offset):
        return hmac.new(self._cursor_key, f"{context}|{offset}".encode(), "sha256").hexdigest()

    async def preview(self):
        def read(c):
            rows = _active(c)
            return {
                "preview_id": _preview_id(c, rows),
                **_summary([_record(row) for row in rows]),
                "warning": WARNING,
                "lookup_tool": "list_api_protections",
                "stale": self.db.storage_fault,
            }

        return await self.db.execute(read, write=False)

    async def clear(self, scope, expected_version, evidence_kind, confirmed, verify):
        if confirmed is not True:
            raise PublicOperationError("PROTECTION_CONFIRMATION_REQUIRED")
        if _scope_type(scope) == "unknown" or not re.fullmatch("[a-f0-9]{32}", expected_version):
            raise PublicInputError("INVALID_PROTECTION_SCOPE")
        name = "dispatch:" + scope
        receipt_key = "protection_receipt:scope:" + expected_version

        def inspect(c):
            rows = _active(c)
            current = next((self._record(c, row) for row in rows if row[0] == name), None)
            if current is None:
                receipt = _value(c, receipt_key)
                if (
                    receipt
                    and receipt["scope"] == scope
                    and receipt["evidence_kind"] == evidence_kind
                ):
                    return None, receipt
            if current is None or current["version"] != expected_version:
                return None, {
                    "ok": False,
                    "error": "PROTECTION_VERSION_CONFLICT",
                    "current": current,
                }
            return current, None

        current, response = await self.db.execute(inspect, write=False)
        if response is not None:
            return response
        if evidence_kind != current["evidence_kind"]:
            raise PublicOperationError("PROTECTION_CLEAR_EVIDENCE_REQUIRED")
        if evidence_kind == "service_verified":
            try:
                await verify(current)
            except PublicOperationError:
                _, response = await self.db.execute(inspect, write=False)
                if response is not None:
                    return response
                raise

        def clear(c):
            latest, response = inspect(c)
            if response is not None:
                return response
            if latest is None or latest["evidence_kind"] != evidence_kind:
                raise PublicOperationError("PROTECTION_CLEAR_EVIDENCE_REQUIRED")
            now = datetime.now(UTC).isoformat()
            c.execute("DELETE FROM preferences WHERE name=?", (name,))
            _rotate(c)
            remaining = [_record(row) for row in _active(c)]
            kind = _scope_type(scope)
            overlaps = sum(
                item["scope"] == "all"
                or kind == "global"
                or (
                    kind == "api"
                    and item["scope_type"] == "model"
                    and MODELS[item["scope"][6:]].api_id == scope
                )
                or (kind == "model" and item["scope"] == MODELS[scope[6:]].api_id)
                for item in remaining
            )
            result = {
                "ok": True,
                "scope": scope,
                "version": expected_version,
                "evidence_kind": evidence_kind,
                "cleared_at": now,
                "upstream_verified": evidence_kind == "service_verified",
                "overlapping_count_at_clear": overlaps,
            }
            _save(c, receipt_key, result, now=now)
            return result

        return await self.db.execute(clear)

    async def emergency(self, operation_id, preview_id, reason, confirmed):
        if confirmed is not True:
            raise PublicOperationError("PROTECTION_CONFIRMATION_REQUIRED")
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", operation_id)
            or not re.fullmatch(r"set:[a-f0-9]{64}", preview_id)
            or reason not in EMERGENCY_REASONS
        ):
            raise PublicInputError("INVALID_PROTECTION_OPERATION")
        key = "protection_receipt:bulk:" + hashlib.sha256(operation_id.encode()).hexdigest()

        def clear(c):
            previous = _value(c, key)
            if previous is not None:
                if (previous["preview_id"], previous["reason"]) != (preview_id, reason):
                    raise PublicOperationError("PROTECTION_OPERATION_CONFLICT")
                return previous
            rows = _active(c)
            if not hmac.compare_digest(preview_id, _preview_id(c, rows)):
                raise PublicOperationError("PROTECTION_PREVIEW_EXPIRED")
            now = datetime.now(UTC).isoformat()
            c.execute("DELETE FROM preferences WHERE name GLOB 'dispatch:*' AND value='true'")
            if rows:
                _rotate(c)
            result = {
                "ok": True,
                "cleared": bool(rows),
                "preview_id": preview_id,
                "reason": reason,
                "cleared_at": now,
                "evidence_kind": "emergency",
                "upstream_verified": False,
                **_summary([_record(row) for row in rows]),
            }
            _save(c, key, result, now=now)
            return result

        return await self.db.execute(clear)
