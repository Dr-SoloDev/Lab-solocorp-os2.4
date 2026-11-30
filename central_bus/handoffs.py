"""Handoff contract — the COO's control-layer rules, enforced by busd (B1b).

Why this lives in busd rather than in the COO MCP
-------------------------------------------------
The COO owns the *rules*; the bus owns the *pipes*. If the COO process had to
deliver every handoff, a COO outage would stop cross-department work and the
COO would become the bottleneck the architecture is built to avoid
(`docs/plans/COO-BUS-DESIGN-v0.1.md` §2.5).

Invariants enforced here
------------------------
1. only **operational** departments (``config/departments.json``) may send or
   receive a handoff — planned departments cannot enter the loop,
2. no self-handoff,
3. a work item is required, and either artifacts or a deadline,
4. the envelope is capped (8 KB) and never carries artifact bytes — only paths,
5. a per-sender rate limit stops a flood,
6. the recipient gets the envelope in its own channel, so it does not need the
   COO to read it (store-and-forward),
7. every state change is a ledger row that can be audited later.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = ROOT / "config" / "departments.json"

SLA_HOURS = 24
MAX_ENVELOPE_BYTES = 8 * 1024
RATE_LIMIT_PER_HOUR = 30
MAX_WORK_ITEM = 120
MAX_NOTE = 400
MAX_ARTIFACTS = 20
VALID_PRIORITIES = {"P0", "P1", "P2", "P3"}
ACK_STATUSES = {"accepted", "rejected", "done"}


class HandoffError(ValueError):
    """A caller-correctable handoff error, carrying its HTTP status."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _scope(actor: dict[str, Any] | None) -> str:
    return str((actor or {}).get("scope") or "admin")


def _dept(actor: dict[str, Any] | None) -> str | None:
    value = (actor or {}).get("department_id")
    return str(value) if value else None


def _forbidden(code: str, message: str) -> HandoffError:
    return HandoffError(code, message, status_code=403)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def operational_departments() -> list[str]:
    """Read the org map. A broken map means "nobody may hand off" (fail closed)."""

    try:
        document = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return []
    return [entry["id"] for entry in document.get("operational", []) if entry.get("id")]


def policy() -> dict[str, Any]:
    """Public view of the rules, so a client can show them without guessing."""

    return {
        "contract": "handoff/1",
        "operational_departments": operational_departments(),
        "sla_hours": SLA_HOURS,
        "max_envelope_bytes": MAX_ENVELOPE_BYTES,
        "rate_limit_per_hour": RATE_LIMIT_PER_HOUR,
        "priorities": sorted(VALID_PRIORITIES),
        "ack_statuses": sorted(ACK_STATUSES),
        "source": str(POLICY_PATH.relative_to(ROOT)),
    }


def _row_to_dict(row: Any, *, include_envelope: bool = False) -> dict[str, Any]:
    data = dict(row)
    try:
        data["artifacts"] = json.loads(data.pop("artifacts_json", "[]") or "[]")
    except (TypeError, json.JSONDecodeError):
        data["artifacts"] = []
    envelope = data.pop("envelope_json", None)
    if include_envelope and envelope:
        try:
            data["envelope"] = json.loads(envelope)
        except (TypeError, json.JSONDecodeError):
            data["envelope"] = None

    deadline = _parse(data.get("deadline"))
    created = _parse(data.get("created_at"))
    overdue = bool(
        data.get("status") == "pending" and deadline is not None and deadline < datetime.now(timezone.utc)
    )
    data["overdue"] = overdue
    data["age_hours"] = (
        round((datetime.now(timezone.utc) - created).total_seconds() / 3600, 2)
        if created
        else None
    )
    return data


def _bus_root() -> Path:
    """Where department channels live.

    Overridable so a verifier can run against a throwaway root (the D2 harness
    does), while production keeps using the repo's ``central_bus/``.
    """

    return Path(os.environ.get("SOLOCORP_BUS_ROOT", ROOT / "central_bus"))


def _write_envelope(to_dept: str, handoff_id: str, envelope: dict[str, Any]) -> str:
    """Deliver the envelope to the recipient's own channel (atomic)."""

    bus_root = _bus_root().resolve()
    directory = (bus_root / to_dept).resolve()
    if not directory.is_relative_to(bus_root):
        raise HandoffError("invalid_destination", "destination escapes the bus root")
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"handoff-{handoff_id}.json"
    body = json.dumps(envelope, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    with tempfile.NamedTemporaryFile(
        mode="wb", dir=directory, prefix=f".{destination.name}.", delete=False
    ) as handle:
        temporary = Path(handle.name)
        handle.write(body)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(destination)
    try:
        return str(destination.relative_to(ROOT.resolve()))
    except ValueError:
        return str(destination)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _coerce(payload: dict[str, Any], operational: list[str]) -> dict[str, Any]:
    """Validate a handoff body; every failure names the field and the reason."""

    if not isinstance(payload, dict):
        raise HandoffError("invalid_body", "body must be a JSON object")

    from_dept = _text(payload.get("from_dept"))
    to_dept = _text(payload.get("to_dept"))
    for label, value in (("from_dept", from_dept), ("to_dept", to_dept)):
        if not value:
            raise HandoffError("missing_field", f"{label} is required")
        if value not in operational:
            raise HandoffError(
                "not_operational",
                f"{label} '{value}' is not an operational department "
                f"(ADR-041; operational: {', '.join(sorted(operational)) or 'none'})",
            )
    if from_dept == to_dept:
        raise HandoffError("self_handoff", "from_dept and to_dept must differ")

    work_item = _text(payload.get("work_item"))
    if not work_item:
        raise HandoffError("missing_work_item", "work_item is required")
    if len(work_item) > MAX_WORK_ITEM:
        raise HandoffError("work_item_too_long", f"work_item exceeds {MAX_WORK_ITEM} characters")

    raw_artifacts = payload.get("artifacts") or []
    if not isinstance(raw_artifacts, list) or len(raw_artifacts) > MAX_ARTIFACTS:
        raise HandoffError(
            "invalid_artifacts",
            f"artifacts must be a list of at most {MAX_ARTIFACTS} repo-relative paths",
        )
    artifacts: list[str] = []
    for item in raw_artifacts:
        path = _text(item)
        if not path or len(path) > 300:
            raise HandoffError("invalid_artifacts", "each artifact must be a path of 1-300 chars")
        if path.startswith("/") or ".." in Path(path).parts:
            raise HandoffError(
                "invalid_artifacts",
                f"artifact '{path}' must be repo-relative with no '..'",
            )
        artifacts.append(path)

    deadline = payload.get("deadline")
    if deadline is not None:
        deadline = _text(deadline)
        if deadline and _parse(deadline) is None:
            raise HandoffError("invalid_deadline", "deadline must be ISO-8601")
        deadline = deadline or None

    if not artifacts and not deadline:
        raise HandoffError(
            "missing_payload",
            "a handoff needs at least one artifact path or a deadline",
        )

    priority = _text(payload.get("priority")) or "P2"
    if priority not in VALID_PRIORITIES:
        raise HandoffError("invalid_priority", f"priority must be one of {sorted(VALID_PRIORITIES)}")

    note = _text(payload.get("note"))
    if len(note) > MAX_NOTE:
        raise HandoffError("note_too_long", f"note exceeds {MAX_NOTE} characters")

    trace_id = _text(payload.get("trace_id")) or None
    if trace_id and len(trace_id) > 120:
        raise HandoffError("invalid_trace_id", "trace_id exceeds 120 characters")

    return {
        "from_dept": from_dept,
        "to_dept": to_dept,
        "work_item": work_item,
        "artifacts": artifacts,
        "deadline": deadline,
        "priority": priority,
        "note": note,
        "trace_id": trace_id,
    }


async def create_handoff(
    db: Any, payload: dict[str, Any], actor: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Validate and deliver one handoff. Raises :class:`HandoffError`."""

    fields = _coerce(payload, operational_departments())
    if _scope(actor) == "readonly":
        raise _forbidden("forbidden_write", "read-only keys cannot dispatch handoffs")
    if _scope(actor) == "dept" and fields["from_dept"] != _dept(actor):
        raise _forbidden(
            "forbidden_from",
            f"this key belongs to '{_dept(actor)}' and may not send as "
            f"'{fields['from_dept']}'",
        )

    created_at = _now()
    handoff_id = f"ho-{uuid.uuid4().hex[:16]}"
    envelope = {
        "contract": "handoff/1",
        "handoff_id": handoff_id,
        "from": fields["from_dept"],
        "to": fields["to_dept"],
        "work_item": fields["work_item"],
        "status": "pending",
        "priority": fields["priority"],
        "artifacts": fields["artifacts"],
        "deadline": fields["deadline"],
        "trace_id": fields["trace_id"],
        "note": fields["note"],
        "created_at": created_at,
        "acked_at": None,
        "sla_hours": SLA_HOURS,
    }
    encoded = json.dumps(envelope, ensure_ascii=False, sort_keys=True).encode("utf-8")
    if len(encoded) > MAX_ENVELOPE_BYTES:
        raise HandoffError(
            "envelope_too_large",
            f"envelope is {len(encoded)} bytes (limit {MAX_ENVELOPE_BYTES}); "
            "send paths, not payloads",
        )

    window_start = datetime.now(timezone.utc).timestamp() - 3600
    cutoff = datetime.fromtimestamp(window_start, timezone.utc).isoformat()
    recent = await db.fetch_one(
        "SELECT COUNT(*) AS n FROM handoffs WHERE from_dept = ? AND created_at >= ?",
        (fields["from_dept"], cutoff),
    )
    if recent is not None and int(recent["n"]) >= RATE_LIMIT_PER_HOUR:
        raise HandoffError(
            "rate_limited",
            f"{fields['from_dept']} sent {int(recent['n'])} handoffs in the last hour "
            f"(limit {RATE_LIMIT_PER_HOUR})",
            status_code=429,
        )

    envelope_path = _write_envelope(fields["to_dept"], handoff_id, envelope)

    await db.execute(
        "INSERT INTO handoffs "
        "(id, from_dept, to_dept, work_item, status, priority, artifacts_json, "
        " deadline, trace_id, note, envelope_json, created_at, acked_at, updated_at) "
        "VALUES (?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, NULL, ?)",
        (
            handoff_id,
            fields["from_dept"],
            fields["to_dept"],
            fields["work_item"],
            fields["priority"],
            json.dumps(fields["artifacts"], ensure_ascii=False),
            fields["deadline"],
            fields["trace_id"],
            fields["note"],
            json.dumps(envelope, ensure_ascii=False, sort_keys=True),
            created_at,
            created_at,
        ),
    )

    row = await db.fetch_one("SELECT * FROM handoffs WHERE id = ?", (handoff_id,))
    result = _row_to_dict(row, include_envelope=True)
    result["envelope_path"] = envelope_path
    return result


async def list_handoffs(
    db: Any,
    *,
    dept: str | None = None,
    status: str | None = None,
    limit: int = 50,
    actor: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if _scope(actor) in {"dept", "readonly"}:
        own = _dept(actor)
        if dept and dept != own:
            raise _forbidden(
                "forbidden_dept", f"this key may only read its own mailbox ({own})"
            )
        dept = own
    sql = "SELECT * FROM handoffs"
    clauses: list[str] = []
    params: list[Any] = []
    if dept:
        clauses.append("to_dept = ?")
        params.append(dept)
    if status:
        clauses.append("status = ?")
        params.append(status)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(max(1, min(int(limit), 200)))
    rows = await db.fetch_all(sql, tuple(params))
    return [_row_to_dict(row) for row in rows]


async def get_handoff(
    db: Any, handoff_id: str, actor: dict[str, Any] | None = None
) -> dict[str, Any]:
    row = await db.fetch_one("SELECT * FROM handoffs WHERE id = ?", (handoff_id,))
    if row is None:
        raise HandoffError("handoff_not_found", f"no handoff {handoff_id}", status_code=404)
    if _scope(actor) in {"dept", "readonly"}:
        own = _dept(actor)
        if own not in {row["from_dept"], row["to_dept"]}:
            raise _forbidden("forbidden_dept", "this key is not a party to that handoff")
    return _row_to_dict(row, include_envelope=True)


async def ack_handoff(
    db: Any,
    handoff_id: str,
    status: str,
    note: str = "",
    agent_id: str = "",
    actor: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if _scope(actor) == "readonly":
        raise _forbidden("forbidden_ack", "read-only keys cannot acknowledge")
    if status not in ACK_STATUSES:
        raise HandoffError(
            "invalid_status",
            f"status must be one of: {', '.join(sorted(ACK_STATUSES))}",
        )
    current = await db.fetch_one("SELECT * FROM handoffs WHERE id = ?", (handoff_id,))
    if current is None:
        raise HandoffError("handoff_not_found", f"no handoff {handoff_id}", status_code=404)
    if _scope(actor) == "dept" and current["to_dept"] != _dept(actor):
        raise _forbidden(
            "not_recipient",
            f"handoff {handoff_id} is addressed to '{current['to_dept']}', "
            f"not '{_dept(actor)}'",
        )
    if current["status"] != "pending":
        raise HandoffError(
            "already_acknowledged",
            f"handoff {handoff_id} is already '{current['status']}'",
            status_code=409,
        )

    now = _now()
    extra = f"\nack by {agent_id}: {note}".strip() if agent_id or note else ""
    await db.execute(
        "UPDATE handoffs SET status = ?, acked_at = ?, updated_at = ?, "
        "note = CASE WHEN ? = '' THEN note ELSE COALESCE(note, '') || ? END "
        "WHERE id = ?",
        (status, now, now, extra, extra, handoff_id),
    )
    row = await db.fetch_one("SELECT * FROM handoffs WHERE id = ?", (handoff_id,))
    return _row_to_dict(row, include_envelope=True)


async def sla_report(
    db: Any, actor: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Pending handoffs with age and overdue flag, riskiest first."""

    if _scope(actor) not in {"admin", "control"}:
        raise _forbidden("forbidden_sla", "the SLA report is control/admin only")
    rows = await db.fetch_all(
        "SELECT * FROM handoffs WHERE status = 'pending' ORDER BY created_at ASC"
    )
    items = [_row_to_dict(row) for row in rows]
    overdue = [item for item in items if item["overdue"]]
    return {
        "sla_hours": SLA_HOURS,
        "pending": len(items),
        "overdue": len(overdue),
        "oldest_age_hours": items[0]["age_hours"] if items else None,
        "items": items,
    }


async def create_escalation(
    db: Any, *, source: str, title: str, detail: str, severity: str = "warning"
) -> dict[str, Any]:
    if severity not in {"info", "warning", "critical"}:
        raise HandoffError("invalid_severity", "severity must be info|warning|critical")
    escalation_id = f"esc-{uuid.uuid4().hex[:12]}"
    now = _now()
    await db.execute(
        "INSERT INTO escalations "
        "(id, project_id, source_agent, severity, title, detail, status, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, 'open', ?)",
        (escalation_id, None, source, severity, title[:200], detail[:2000], now),
    )
    return {
        "escalation_id": escalation_id,
        "source": source,
        "severity": severity,
        "title": title,
        "status": "open",
        "created_at": now,
    }
