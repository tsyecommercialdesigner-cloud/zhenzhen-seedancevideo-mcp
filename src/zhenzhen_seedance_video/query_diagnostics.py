"""Persist only stable diagnostic references. Rebuild text from the local catalog."""

import json
import uuid

from .diagnostics import safe_record

CONFLICTS = ("REMOTE_TERMINAL_CONFLICT", "REMOTE_STATE_REGRESSION")


def latest_query_issue(c, task_id):
    item = c.execute(
        "SELECT details FROM task_events WHERE task_id=? AND kind='query_diagnostic' "
        "ORDER BY event_id DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    return json.loads(item[0]) if item else {}


def describe(reference, task_id):
    if not isinstance(reference, dict):
        return None
    diagnostic_id = reference.get("diagnostic_id")
    if not isinstance(diagnostic_id, str):
        return None
    try:
        if str(uuid.UUID(diagnostic_id)) != diagnostic_id:
            return None
    except ValueError:
        return None
    result = safe_record(
        reference.get("code"),
        "query",
        task_id=task_id if reference.get("include_task") else None,
        details=reference.get("details"),
    )
    result["diagnostic_id"] = diagnostic_id
    return result


def reference_for(log, prior, task_id, code, details=None):
    safe = safe_record(code, "query", task_id=task_id, details=details)
    if prior and prior.get("code") == safe["code"] and prior.get("details") == safe["details"]:
        return prior
    if log is not None:
        safe = log.record(safe["code"], "query", task_id=task_id, details=safe["details"])
    return {
        "code": safe["code"],
        "diagnostic_id": safe["diagnostic_id"],
        "details": safe["details"],
        "include_task": safe["task_id"] is not None,
    }


def store_query_issue(c, row, reference, now):
    c.execute(
        """INSERT INTO task_events(task_id,version,epoch,kind,recorded_at,details)
                 VALUES (?,?,?,'query_diagnostic',?,?)""",
        (row["task_id"], row["version"], row["epoch"], now, json.dumps(reference)),
    )
