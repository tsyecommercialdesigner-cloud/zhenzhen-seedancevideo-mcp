"""Decode evidence-backed compatibility envelopes without recursive field discovery."""

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Literal
from urllib.parse import urlsplit

from .charges import ActualCharge


class ResponseError(ValueError):
    """Only static codes may escape this boundary, never response contents."""

    def __init__(self, reason, field=None):
        super().__init__(reason)
        self.reason = reason
        self.field = field


@dataclass(frozen=True)
class Observation:
    remote_id: str
    model: str
    status: Literal["queued", "in_progress", "completed", "failed"]
    progress: int | float | None
    video_url: str | None = field(repr=False)
    error_code: str | None
    attention: str | None
    usage_verified: bool = False
    charge: ActualCharge | None = None
    provider_status: str | None = None
    last_frame_url: str | None = field(default=None, repr=False)
    draft_task_id: str | None = None
    provider_code: str | None = None
    charge_issue: dict[str, str] | None = None


_IMAGE_EN = "The input image may contain sensitive information, please replace it and try again."
_IMAGE_ZH = "输入图像可能包含敏感信息，请您更换后重试"
_IMAGE_MESSAGES = {_IMAGE_EN, _IMAGE_ZH, f"{_IMAGE_EN} | {_IMAGE_ZH}"}


def _checked_inner(nested, expected_id, expected_model):
    inner = nested.get("data")
    if inner is None:
        inner = {}
    if not isinstance(inner, dict):
        raise ResponseError("INVALID_RESPONSE_ENVELOPE", "data.data")
    if "id" in inner and inner["id"] != expected_id:
        raise ResponseError("REMOTE_ID_MISMATCH", "data.data.id")
    if "model" in inner and inner["model"] != expected_model:
        raise ResponseError("RESPONSE_IDENTITY_MISMATCH", "data.data.model")
    outer = nested["status"]
    if outer == "FAILURE":
        if inner.get("status") != "failed":
            raise ResponseError("FAILURE_STATUS_UNVERIFIED", "data.data.status")
    elif inner.get("status") is not None:
        expected = {"SUCCESS": "succeeded", "IN_PROGRESS": "processing"}.get(outer)
        if inner["status"] != expected:
            raise ResponseError("INNER_STATUS_UNVERIFIED", "data.data.status")
    return inner


def _image_rejected(model, nested, inner):
    error = inner.get("error")
    if (
        model != "seedance-2.0-fast-multi"
        or not isinstance(error, dict)
        or error.get("code") != "1501"
    ):
        return False
    found = False
    for value in (error.get("message"), nested.get("fail_reason")):
        if value is None:
            continue
        if not isinstance(value, str):
            return False
        if value.strip():
            if value.strip() not in _IMAGE_MESSAGES:
                return False
            found = True
    return found


def _failure_charge(usage, body):
    if usage is None:
        return None, None
    if not isinstance(usage, dict):
        return None, {"reason": "INVALID_ACTUAL_USAGE", "field": "data.usage"}
    amount = usage.get("amount")
    if amount is not None and (type(amount) not in (int, Decimal) or amount < 0):
        return None, {"reason": "INVALID_ACTUAL_AMOUNT", "field": "data.usage.amount"}
    if amount == 0:
        amount = 0  # Canonicalize signed, fractional and exponent zero without rounding.
    try:
        charge = ActualCharge(
            Decimal(amount) if amount is not None else None,
            usage.get("currency"),
            "FAILURE",
            hashlib.sha256(body).hexdigest(),
        )
    except ValueError:
        return None, {"reason": "INVALID_ACTUAL_CURRENCY", "field": "data.usage.currency"}
    return charge, None


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ResponseError("DUPLICATE_RESPONSE_FIELD")
        result[key] = value
    return result


def _constant(value):
    raise ResponseError("NONFINITE_RESPONSE_NUMBER")


def _decode_json(body):
    # Defer range errors until we know whether only the optional failure fee is affected.
    invalid = object()
    count = 0

    def number(token):
        nonlocal count
        try:
            if "." not in token and "e" not in token and "E" not in token:
                return int(token)
            value = Decimal(token)
            if value.is_finite():
                return value
        except (InvalidOperation, ValueError):
            pass
        count += 1
        return invalid

    data = json.loads(
        body,
        object_pairs_hook=_pairs,
        parse_constant=_constant,
        parse_float=number,
        parse_int=number,
    )
    if count:
        nested = (
            data.get("data") if isinstance(data, dict) and data.get("code") == "success" else None
        )
        usage = (
            nested.get("usage")
            if isinstance(nested, dict) and nested.get("status") == "FAILURE"
            else None
        )
        if count != 1 or not isinstance(usage, dict) or usage.get("amount") is not invalid:
            raise ResponseError("RESPONSE_NUMBER_OUT_OF_RANGE")
    return data


def decode_response(
    body: bytes,
    *,
    expected_model: str,
    expected_id: str | None = None,
    limit: int = 2 * 1024 * 1024,
) -> Observation:
    """Return observed facts, without inferring acceptance from HTTP status.

    Missing/invalid download URLs preserve the confirmed successful outcome,
    with attention required. URL network safety belongs to the downloader.
    Progress is observational; it never determines the outcome.
    """
    if len(body) > limit:
        raise ResponseError("RESPONSE_TOO_LARGE")
    try:
        data = _decode_json(body)
    except ResponseError:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise ResponseError("INVALID_RESPONSE_JSON") from None
    if not isinstance(data, dict):
        raise ResponseError("INVALID_RESPONSE_ENVELOPE")
    charge = None
    last_frame_url = None
    draft_task_id = None
    provider_status = data.get("status")
    envelope = data.get("code") == "success" and isinstance(data.get("data"), dict)
    if envelope:
        nested = data["data"]
        provider_status = nested.get("status")
        if not isinstance(expected_id, str) or not expected_id.strip() or len(expected_id) > 512:
            raise ResponseError("QUERY_ID_REQUIRED")
        if provider_status not in ("NOT_START", "IN_PROGRESS", "SUCCESS", "FAILURE"):
            raise ResponseError("REMOTE_STATUS_UNVERIFIED", "data.status")
        properties = nested.get("properties")
        if (
            not isinstance(properties, dict)
            or properties.get("origin_model_name") != expected_model
        ):
            raise ResponseError("RESPONSE_IDENTITY_MISMATCH", "data.properties.origin_model_name")
        if nested.get("task_id") != expected_id:
            raise ResponseError("REMOTE_ID_MISMATCH", "data.task_id")
        inner = _checked_inner(nested, expected_id, expected_model)
        progress = nested.get("progress")
        if progress is not None:
            if not isinstance(progress, str) or not re.fullmatch(r"(?:100|[0-9]{1,2})%", progress):
                raise ResponseError("INVALID_REMOTE_PROGRESS", "data.progress")
            progress = int(progress[:-1])
        if provider_status == "FAILURE":
            # Failed tasks may echo arbitrary text even in result_url.
            rejected = _image_rejected(expected_model, nested, inner)
            charge, issue = _failure_charge(nested.get("usage"), body)
            return Observation(
                expected_id,
                expected_model,
                "failed",
                progress,
                None,
                "PROVIDER_INPUT_IMAGE_REJECTED" if rejected else "REMOTE_TASK_FAILED",
                None,
                provider_status=provider_status,
                provider_code="1501" if rejected else None,
                usage_verified=charge is not None,
                charge=charge,
                charge_issue=issue,
            )
        if nested["status"] == "SUCCESS" and "usage" in nested:
            usage = nested["usage"]
            if not isinstance(usage, dict):
                raise ResponseError("INVALID_ACTUAL_USAGE", "data.usage")
            amount = usage.get("amount")
            if amount is not None and type(amount) not in (int, Decimal):
                raise ResponseError("INVALID_ACTUAL_AMOUNT", "data.usage.amount")
            try:
                charge = ActualCharge(
                    Decimal(amount) if amount is not None else None,
                    usage.get("currency"),
                    "SUCCESS",
                    hashlib.sha256(body).hexdigest(),
                )
            except ValueError:
                raise ResponseError("INVALID_ACTUAL_USAGE", "data.usage") from None
        if nested["status"] == "SUCCESS":
            content = inner.get("content")
            if (
                expected_model.startswith("seedance-2.5-")
                and expected_model.endswith(("-t2v", "-i2v", "-multi"))
                and isinstance(content, dict)
                and content.get("draft") is True
                and "draft_task_id" in content
            ):
                draft_task_id = content["draft_task_id"]
                if not isinstance(draft_task_id, str) or draft_task_id != expected_id:
                    raise ResponseError("DRAFT_TASK_ID_MISMATCH", "data.data.content.draft_task_id")
            candidate = content.get("last_frame_url") if isinstance(content, dict) else None
            if isinstance(candidate, str):
                try:
                    parsed = urlsplit(candidate)
                    if (
                        parsed.scheme == "https"
                        and parsed.hostname
                        and not parsed.username
                        and not parsed.password
                        and not any(c.isspace() for c in candidate)
                    ):
                        last_frame_url = candidate
                except ValueError:
                    pass
        data = {
            "id": nested.get("task_id"),
            "object": "video",
            "model": expected_model,
            "status": {
                "NOT_START": "queued",
                "IN_PROGRESS": "in_progress",
                "SUCCESS": "completed",
            }[nested["status"]],
            "progress": progress,
            "metadata": {"url": nested.get("result_url")},
        }
    elif data.get("status") == "SUCCESS" or (
        isinstance(data.get("data"), dict) and data["data"].get("status") == "SUCCESS"
    ):
        raise ResponseError("SUCCESS_ENVELOPE_UNVERIFIED")
    if "task_id" in data and data["task_id"] != data.get("id"):
        raise ResponseError("REMOTE_ID_MISMATCH", "task_id")
    remote_id = data.get("id")
    if not isinstance(remote_id, str) or not remote_id.strip() or len(remote_id) > 512:
        raise ResponseError("INVALID_REMOTE_ID", "id")
    if expected_id is not None and remote_id != expected_id:
        raise ResponseError("REMOTE_ID_MISMATCH", "id")
    if data.get("object") != "video" or data.get("model") != expected_model:
        raise ResponseError(
            "RESPONSE_IDENTITY_MISMATCH", "object" if data.get("object") != "video" else "model"
        )
    status = data.get("status")
    if status not in ("queued", "in_progress", "completed", "failed"):
        raise ResponseError("REMOTE_STATUS_UNVERIFIED", "status")
    progress = data.get("progress")
    # Range-check before conversion or storage. Even a valid JSON integer can
    # overflow the floating point checks used to display a progress value.
    if progress is not None and (
        type(progress) not in (int, float, Decimal) or not 0 <= progress <= 100
    ):
        raise ResponseError("INVALID_REMOTE_PROGRESS", "progress")
    if isinstance(progress, Decimal):
        progress = float(progress)
    video_url = None
    attention = None
    if status == "completed":
        metadata = data.get("metadata")
        candidate = metadata.get("url") if isinstance(metadata, dict) else None
        try:
            parsed = urlsplit(candidate) if isinstance(candidate, str) else None
            valid = (
                parsed is not None
                and parsed.scheme == "https"
                and parsed.hostname
                and not parsed.username
                and not parsed.password
                and isinstance(candidate, str)
                and not any(character.isspace() for character in candidate)
            )
            if valid:
                video_url = candidate
        except ValueError:
            pass
        if video_url is None:
            attention = "RESULT_URL_UNAVAILABLE"
    # Do not expose upstream free text or unknown error codes as Agent instructions.
    error_code = None
    if status == "failed":
        error = data.get("error")
        error_code = (
            "video_generation_failed"
            if isinstance(error, dict) and error.get("code") == "video_generation_failed"
            else "REMOTE_TASK_FAILED"
        )
    return Observation(
        remote_id,
        expected_model,
        status,
        progress,
        video_url,
        error_code,
        attention,
        charge is not None,
        charge,
        provider_status,
        last_frame_url,
        draft_task_id,
    )
