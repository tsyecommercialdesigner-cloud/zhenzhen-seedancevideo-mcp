"""Bounded diagnostic records: untrusted strings never become log messages."""

import json
import logging
import re
import threading
import uuid
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .error_codes import PUBLIC_ERROR_CODES
from .windows_security import protect_directory, reject_reparse_path

CATALOG = {
    "API_PROTECTED": ("当前范围的派发已受保护，请查询范围及原因", False, ("list_api_protections",)),
    "PROTECTION_PREVIEW_EXPIRED": (
        "保护集合已变化，请重新预览并确认",
        False,
        ("emergency_clear_api_protections",),
    ),
    "PROTECTION_VERIFICATION_FAILED": (
        "本次查询未能核实上游恢复",
        False,
        ("list_api_protections",),
    ),
    "REMOTE_TASK_FAILED": ("供应商报告任务失败", False, ("get_task",)),
    "video_generation_failed": ("供应商报告视频生成失败", False, ("get_task",)),
    "PROVIDER_INPUT_IMAGE_REJECTED": (
        "供应商提示输入图片可能含敏感信息。请检查图片，换图须明确新建任务，原任务不会自动重试。",
        False,
        ("get_task",),
    ),
    "QUERY_RESPONSE_INVALID": (
        "查询回执无法核实，请核对原任务，勿重复提交",
        False,
        ("get_task", "refresh_task"),
    ),
    "REMOTE_TERMINAL_CONFLICT": ("回执与已确认终态冲突，请核对原任务", False, ("get_task",)),
    "REMOTE_STATE_REGRESSION": ("回执状态回退，请核对原任务", False, ("get_task",)),
    "RESPONSE_INVALID": ("供应商响应无法按已确认契约解析", False, ("refresh_task",)),
    "CAPABILITY_UNVERIFIED": ("此接口能力尚未核实", False, ("get_capabilities",)),
    "QUERY_FAILED": ("查询暂未取得有效结果", True, ("get_task", "refresh_task")),
    "DOWNLOAD_FAILED": ("产物尚未完成下载", True, ("retry_task_download",)),
    "STORAGE_FAULT": ("本地持久化异常，自动执行已受保护", False, ("get_service_status",)),
    "STORAGE_CONSTRAINT": ("本地数据约束未满足，请查询当前状态", False, ("get_task",)),
    "PROVIDER_EXECUTION_NOT_AUTHORIZED": (
        "该任务缺少供应商执行授权，请先核对原任务状态",
        False,
        ("get_task",),
    ),
    "INTERNAL_ERROR": ("本地操作异常，请按诊断标识核查", False, ("get_service_status",)),
    "PROMPT_AUTHORIZATION_REQUIRED": (
        "提示词优化需用户明确同意：可单次 allow_once，或查询并明确设置共享偏好",
        False,
        (
            "get_prompt_optimization_policy",
            "set_prompt_optimization_policy",
            "preflight_video_task",
        ),
    ),
    "TASK_NOT_FOUND": (
        "本地任务不存在；可检查标识或用原 request_key 查找，不代表远端不存在",
        False,
        ("find_task_by_request_key", "list_tasks"),
    ),
}
PARAMETER_CODES = frozenset(
    "AUTO_DURATION_REQUIRES_MINUS_ONE BOOLEAN_REQUIRED CANONICAL_CONTENT_REQUIRED "
    "DRAFT_NOT_ELIGIBLE DURATION_CONFLICT EDIT_AUTO_DURATION_REQUIRED FIELD_NOT_APPLICABLE "
    "FINITE_NUMBER_REQUIRED IMAGE_SIZE_EXCEEDED INVALID_CHOICE INVALID_DURATION "
    "INVALID_IMAGE_FORMAT INVALID_JSON_VALUE INVALID_MEDIA_ENTRY INVALID_REFERENCE_DURATION "
    "MODEL_NOT_SUPPORTED NONEMPTY_CONTENT_REQUIRED OBJECT_REQUIRED ONE_OR_TWO_IMAGES_REQUIRED "
    "ONE_VIDEO_REQUIRED REFERENCE_TOTAL_DURATION_EXCEEDED REFERENCE_VIDEO_AND_ADAPTIVE_REQUIRED "
    "REQUIRED TOO_MANY_MEDIA TYPE_MISMATCH UNKNOWN_OR_INAPPLICABLE_FIELD URL_REQUIRED "
    "MP4_REQUIRED".split()
)
CATALOG.update(
    {
        code: ("请求参数无效，请按字段提示修正", False, ("get_capabilities",))
        for code in PARAMETER_CODES
    }
)
for _code in PUBLIC_ERROR_CODES:
    CATALOG.setdefault(
        _code, ("本地操作未完成，请按错误码检查状态", False, ("get_service_status",))
    )
CATALOG.setdefault("INVALID_TOOL_INPUT", ("工具输入无效", False, ("get_capabilities",)))
SAFE_FIELDS = frozenset(
    "request model model_id prompt seconds images metadata metadata.resolution metadata.ratio "
    "metadata.generate_audio metadata.duration metadata.seed metadata.return_last_frame "
    "metadata.draft metadata.draft_task_id metadata.output_format metadata.content "
    "metadata.omni_reference_task_type enhance_prompt ratio resolution generate_audio "
    "duration".split()
)
SUGGESTIONS = {
    "model_id": "model",
    "ratio": "metadata.ratio",
    "resolution": "metadata.resolution",
    "generate_audio": "metadata.generate_audio",
    "duration": "metadata.duration",
}
STAGES = frozenset(
    {"startup", "admission", "submit", "query", "validate", "download", "cleanup", "storage"}
)
STATES = frozenset({"queued", "in_progress", "completed", "failed"})

QUERY_REASONS = {
    "REMOTE_STATUS_UNVERIFIED": "未知任务状态",
    "FAILURE_STATUS_UNVERIFIED": "内层失败状态缺失或矛盾",
    "INNER_STATUS_UNVERIFIED": "内外层状态组合未经核实或相互矛盾",
    "INVALID_REMOTE_PROGRESS": "进度格式异常",
    "RESPONSE_IDENTITY_MISMATCH": "模型或响应身份不符",
    "REMOTE_ID_MISMATCH": "任务标识缺失或不符",
    "INVALID_REMOTE_ID": "任务标识格式异常",
    "INVALID_RESPONSE_JSON": "无法解析查询正文",
    "INVALID_RESPONSE_ENVELOPE": "回执结构不受支持",
    "DUPLICATE_RESPONSE_FIELD": "回执字段重复",
    "NONFINITE_RESPONSE_NUMBER": "回执数字无效",
    "RESPONSE_NUMBER_OUT_OF_RANGE": "回执数字超出可表示范围",
    "RESPONSE_TOO_LARGE": "回执超过大小限制",
    "DRAFT_TASK_ID_MISMATCH": "样片标识不符",
    "INVALID_ACTUAL_AMOUNT": "实扣金额格式异常",
    "INVALID_ACTUAL_USAGE": "实扣信息格式异常",
    "SUCCESS_ENVELOPE_UNVERIFIED": "成功回执结构未核实",
}
QUERY_FIELDS = frozenset(
    "status model object progress task_id id data.status data.progress data.task_id "
    "data.properties.origin_model_name data.data data.data.status data.data.id "
    "data.data.model data.usage data.usage.amount data.data.content.draft_task_id".split()
)


def _identifier(value):
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        return value
    return None


def safe_record(code, stage, *, task_id=None, details=None, secrets=(), summary_limit=512):
    """Allowlist first, secret removal second, length limits last.

    HTML, traceback, provider instructions and arbitrary nested objects are
    deliberately discarded. The caller supplies internal task IDs only.
    """
    code = code if isinstance(code, str) and code in CATALOG else "INTERNAL_ERROR"
    message, retryable, actions = CATALOG[code]
    record = {
        "diagnostic_id": str(uuid.uuid4()),
        "code": code,
        "stage": stage if isinstance(stage, str) and stage in STAGES else "unknown",
        "summary": message,
        "retryable": retryable,
        "needs_attention": True,
        "allowed_actions": list(actions),
        "task_id": _identifier(task_id),
        "details": {},
    }
    if isinstance(details, dict):
        field = details.get("field")
        if code in (
            "QUERY_RESPONSE_INVALID",
            "REMOTE_TERMINAL_CONFLICT",
            "REMOTE_STATE_REGRESSION",
        ):
            reason = details.get("reason")
            if type(reason) is str and reason in QUERY_REASONS:
                record["details"]["reason"] = reason
                record["summary"] = QUERY_REASONS[reason] + "，请核对原任务，勿重复提交"
            if type(field) is str and field in QUERY_FIELDS:
                record["details"]["field"] = field
        if code in PARAMETER_CODES and isinstance(field, str) and field in SAFE_FIELDS:
            record["details"]["field"] = field
            if code == "UNKNOWN_OR_INAPPLICABLE_FIELD" and field in SUGGESTIONS:
                record["details"]["did_you_mean"] = SUGGESTIONS[field]
            if code == "TYPE_MISMATCH" and field in {"model", "prompt"}:
                record["details"]["expected"] = "string"
            if code in {"TYPE_MISMATCH", "INVALID_DURATION"} and field == "seconds":
                record["details"]["expected"] = "integer string; model limits apply"
            if code == "BOOLEAN_REQUIRED":
                record["details"]["expected"] = "boolean"
        for key in ("attempt", "http_status"):
            value = details.get(key)
            if type(value) is int and 0 <= value <= 2147483647:
                record["details"][key] = value
        state = details.get("remote_status")
        if isinstance(state, str) and state in STATES:
            record["details"]["remote_status"] = state
    # Even allowlisted identifier fields must not leak a configured secret.
    for secret in secrets:
        if secret and record["task_id"] and secret in record["task_id"]:
            record["task_id"] = None
    record["summary"] = record["summary"][:summary_limit]
    return record


class Diagnostics:
    """Single-backend structured log; no root logger or stdout handler.

    Retention applies only to diagnostic files. It never touches task state.
    """

    def __init__(
        self,
        directory: Path,
        *,
        max_bytes=10485760,
        backups=5,
        detail_limit=8192,
        summary_limit=512,
        secrets=(),
    ):
        if min(max_bytes, backups, detail_limit, summary_limit) <= 0:
            raise ValueError("INVALID_DIAGNOSTIC_LIMIT")
        self.directory = directory
        self.detail_limit = detail_limit
        self.summary_limit = summary_limit
        self._secrets = tuple(secrets)
        self._lock = threading.RLock()
        protect_directory(directory)
        self.paths = [directory / "events.jsonl"] + [
            directory / f"events.jsonl.{index}" for index in range(1, backups + 1)
        ]
        for path in self.paths:
            reject_reparse_path(path)
        self.handler = RotatingFileHandler(
            self.paths[0], maxBytes=max_bytes, backupCount=backups, encoding="utf-8"
        )
        self.logger = logging.Logger("private-diagnostics", level=logging.INFO)
        self.logger.propagate = False
        self.logger.addHandler(self.handler)
        self.max_bytes = max_bytes

    def record(self, code, stage, *, task_id=None, details=None):
        record = safe_record(
            code,
            stage,
            task_id=task_id,
            details=details,
            secrets=self._secrets,
            summary_limit=self.summary_limit,
        )
        encoded = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) + 2 > min(self.detail_limit, self.max_bytes):
            raise ValueError("DIAGNOSTIC_LIMIT_TOO_SMALL_FOR_REQUIRED_FIELDS")
        with self._lock:
            self.logger.info(encoded)
            self.handler.flush()
        return record

    def get(self, diagnostic_id):
        try:
            uuid.UUID(diagnostic_id)
        except (ValueError, TypeError, AttributeError):
            return None
        with self._lock:
            for path in self.paths:
                reject_reparse_path(path)
                if not path.exists():
                    continue
                # Bound even externally modified log files; do not return raw data.
                if path.stat().st_size > self.max_bytes:
                    continue
                with path.open("r", encoding="utf-8") as stream:
                    for line in stream:
                        if len(line.encode("utf-8")) > self.detail_limit:
                            continue
                        try:
                            data = json.loads(line)
                        except ValueError:
                            continue
                        if not isinstance(data, dict) or data.get("diagnostic_id") != diagnostic_id:
                            continue
                        result = safe_record(
                            data.get("code"),
                            data.get("stage"),
                            task_id=data.get("task_id"),
                            details=data.get("details"),
                            secrets=self._secrets,
                            summary_limit=self.summary_limit,
                        )
                        result["diagnostic_id"] = diagnostic_id
                        return result
        return None

    def close(self):
        with self._lock:
            self.handler.close()
            self.logger.removeHandler(self.handler)
