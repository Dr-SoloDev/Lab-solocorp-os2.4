#!/usr/bin/env python3
"""D3 evaluation harness for the COO MCP + handoff contract.

D3 asks a harder question than D2: not "does a tool run" but "does it behave as
declared, including when it must refuse, when the COO is down, and when the bus
is down". Every case declares its expectation **before** the call and records
expected vs actual — PASS, FAIL and SKIP alike.

Architecture under test (decision B1b):

* ``busd`` owns the handoff rules and the ledger,
* ``axis_mcp.coo`` is a thin control-layer client that carries no bytes,
* a COO outage must not stop a handoff, and a bus outage must be reported,
  not raised.

Run::

    PYTHONPATH=. .venv/bin/python3 scripts/d3_coo_eval.py
    PYTHONPATH=. .venv/bin/python3 scripts/d3_coo_eval.py --verify-against <eval.json>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = sys.executable
from solocorp_secrets import admin_key

ADMIN_KEY = os.environ.get("SOLOCORP_API_KEY") or admin_key()
PRODUCT_FILES = [
    "central_bus/handoffs.py",
    "central_bus/main.py",
    "central_bus/db.py",
    "axis_mcp/coo.py",
    "central_bus/tests/test_handoffs.py",
    "tests/test_coo_mcp.py",
    "config/departments.json",
    "scripts/d3_coo_eval.py",
]

HARNESS_NOTES = [
    "Run #1 (2026-11-30): H3 FAILED — the case compared `handoff_id` (a field that does not "
    "exist on an inbox row; the row uses `id`) and was renamed to what it actually checks "
    "(the inbox record). Root cause: a wrong expectation, not a product defect.",
    "H4 was added after the first run so the 'paths, not payloads' claim is checked against "
    "the envelope keys rather than assumed. Its first version read the envelope path from the inbox "
    "row (which only carries it on create) and was fixed to use the create response.",
]


@dataclass
class Result:
    case_id: str
    title: str
    tool: str
    expectation: str
    actual: str
    status: str = "FAIL"
    detail: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    root_cause: str = ""


@dataclass
class Runtime:
    client: MCPStdioClient
    bus_url: str
    workdir: Path
    prompt: dict[str, Any] = field(default_factory=dict)


CASES: list[tuple[str, str, Callable[[Runtime], Result]]] = []
RESILIENCE_CASE_IDS = ("X1", "X2")


def case(case_id: str, title: str) -> Callable[[Callable[[Runtime], Result]], Any]:
    def register(fn: Callable[[Runtime], Result]) -> Callable[[Runtime], Result]:
        CASES.append((case_id, title, fn))
        return fn

    return register


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _decode(value: Any) -> Any:
    if (
        isinstance(value, dict)
        and set(value) == {"result"}
        and isinstance(value["result"], str)
    ):
        value = value["result"]
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _call(rt: Runtime, tool: str, args: dict[str, Any]) -> Any:
    return _decode(rt.client.call_tool(tool, args))


def _error_code(payload: Any) -> str | None:
    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        return payload["error"].get("code")
    return None


def _run(
    rt: Runtime,
    case_id: str,
    title: str,
    tool: str,
    expectation: str,
    fn: Callable[[], tuple[bool, str, dict[str, Any]]],
) -> Result:
    started = time.perf_counter()
    try:
        ok, actual, detail = fn()
        status = "PASS" if ok else "FAIL"
        root = "" if ok else detail.pop("_root_cause", "expectation not met")
    except Exception as exc:  # noqa: BLE001 — a crash is a FAIL with a cause
        status = "FAIL"
        actual = f"raised {type(exc).__name__}: {exc}"
        detail = {"traceback": traceback.format_exc()[-1500:]}
        root = f"{type(exc).__name__}: {exc}"
    return Result(
        case_id=case_id,
        title=title,
        tool=tool,
        expectation=expectation,
        actual=actual,
        status=status,
        detail=detail,
        duration_ms=round((time.perf_counter() - started) * 1000, 1),
        root_cause=root,
    )


# ── policy + dispatch ───────────────────────────────────────────────────────


def _expected_operational() -> set[str]:
    document = json.loads(
        (ROOT / "config" / "departments.json").read_text(encoding="utf-8")
    )
    return {entry["id"] for entry in document["operational"]}


@case("P1", "busd advertises exactly the operational departments in the org map")
def p1(rt: Runtime) -> Result:
    expected = _expected_operational()
    return _run(
        rt,
        "P1",
        "busd advertises exactly the operational departments in the org map",
        "coo_bus_policy",
        "contract=handoff/1 · operational == config/departments.json (source of truth)",
        lambda: (
            lambda p: (
                p.get("contract") == "handoff/1"
                and set(p.get("operational_departments", [])) == expected,
                f"contract={p.get('contract')} depts={sorted(p.get('operational_departments', []))}",
                {"policy": p, "expected": sorted(expected)},
            )
        )(_call(rt, "coo_bus_policy", {})),
    )


@case("P2", "policy states the SLA and the envelope cap")
def p2(rt: Runtime) -> Result:
    return _run(
        rt,
        "P2",
        "policy states the SLA and the envelope cap",
        "coo_bus_policy",
        "sla_hours=24 · max_envelope_bytes=8192 · rate_limit_per_hour=30",
        lambda: (
            lambda p: (
                p.get("sla_hours") == 24
                and p.get("max_envelope_bytes") == 8192
                and p.get("rate_limit_per_hour") == 30,
                f"sla={p.get('sla_hours')} cap={p.get('max_envelope_bytes')} rate={p.get('rate_limit_per_hour')}",
                {"policy": p},
            )
        )(_call(rt, "coo_bus_policy", {})),
    )


@case("H1", "a valid handoff is delivered to the recipient channel")
def h1(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        sent = _call(
            rt,
            "coo_dispatch_handoff",
            {
                "from_dept": "cto",
                "to_dept": "product",
                "work_item": "D3-H1",
                "artifacts": ["docs/plans/COO-CHARTER-v1.0.md"],
                "priority": "P1",
                "trace_id": "d3-h1",
            },
        )
        handoff = sent.get("handoff") or {}
        rt.prompt["handoff_id"] = handoff.get("id")
        rt.prompt["envelope_path"] = handoff.get("envelope_path")
        envelope = Path(str(handoff.get("envelope_path", "")))
        if not envelope.is_absolute():
            envelope = ROOT / envelope
        body = (
            json.loads(envelope.read_text(encoding="utf-8"))
            if envelope.is_file()
            else {}
        )
        ok = (
            sent.get("status") == "ok"
            and handoff.get("status") == "pending"
            and envelope.is_file()
            and body.get("contract") == "handoff/1"
            and body.get("from") == "cto"
            and body.get("to") == "product"
            and body.get("sla_hours") == 24
        )
        return (
            ok,
            f"id={handoff.get('id')} envelope={'on-disk' if envelope.is_file() else 'MISSING'}",
            {
                "handoff": handoff,
                "envelope": body,
            },
        )

    return _run(
        rt,
        "H1",
        "a valid handoff is delivered to the recipient channel",
        "coo_dispatch_handoff",
        "status=ok · handoff.pending · envelope file exists with contract/from/to/sla",
        check,
    )


@case("H2", "the recipient sees the handoff in its inbox")
def h2(rt: Runtime) -> Result:
    return _run(
        rt,
        "H2",
        "the recipient sees the handoff in its inbox",
        "coo_inbox",
        "product inbox has 1 pending handoff with the dispatched id",
        lambda: (
            lambda p: (
                p.get("count") == 1
                and (p.get("handoffs") or [{}])[0].get("id")
                == rt.prompt.get("handoff_id"),
                f"count={p.get('count')} first={(p.get('handoffs') or [{}])[0].get('id')}",
                {"inbox": p},
            )
        )(_call(rt, "coo_inbox", {"dept": "product"})),
    )


@case("H3", "the inbox returns the full ledger record")
def h3(rt: Runtime) -> Result:
    return _run(
        rt,
        "H3",
        "a handoff can be read back by id",
        "coo_inbox",
        "the recipient record carries the same id, work_item, priority and artifacts",
        lambda: (
            lambda p: (
                p.get("id") == rt.prompt.get("handoff_id")
                and p.get("work_item") == "D3-H1"
                and p.get("priority") == "P1"
                and p.get("artifacts") == ["docs/plans/COO-CHARTER-v1.0.md"],
                f"id={p.get('id')} item={p.get('work_item')} status={p.get('status')}",
                {"handoff": p},
            )
        )(_read_handoff(rt)),
    )


def _read_handoff(rt: Runtime) -> Any:
    # The COO surface has no get-by-id tool; use the bus policy-consistent path
    # through the inbox, which returns the same ledger rows.
    inbox = _call(rt, "coo_inbox", {"dept": "product"})
    rows = inbox.get("handoffs") or []
    return rows[0] if rows else {}


@case("H4", "the envelope carries paths, not payloads")
def h4(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        envelope_path = Path(str(rt.prompt.get("envelope_path", "")))
        if not envelope_path.is_absolute():
            envelope_path = ROOT / envelope_path
        body = json.loads(envelope_path.read_text(encoding="utf-8")) if envelope_path.is_file() else {}
        allowed = {
            "contract", "handoff_id", "from", "to", "work_item", "status", "priority",
            "artifacts", "deadline", "trace_id", "note", "created_at", "acked_at", "sla_hours",
        }
        extra = set(body) - allowed
        ok = (
            bool(body)
            and not extra
            and isinstance(body.get("artifacts"), list)
            and all(isinstance(item, str) for item in body.get("artifacts", []))
            and not any(key in body for key in ("content", "body", "payload", "bytes"))
        )
        return ok, f"keys={sorted(body)} extra={sorted(extra)}", {"envelope": body}

    return _run(
        rt, "H4", "the envelope carries paths, not payloads", "coo_dispatch_handoff",
        "envelope keys are exactly the contract fields; artifacts is a list of strings", check,
    )


@case("A1", "ack moves the handoff to accepted and stamps the time")
def a1(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        acked = _call(
            rt,
            "coo_ack",
            {
                "handoff_id": rt.prompt.get("handoff_id"),
                "status": "accepted",
                "agent_id": "product",
            },
        )
        handoff = acked.get("handoff") or {}
        ok = (
            acked.get("status") == "ok"
            and handoff.get("status") == "accepted"
            and bool(handoff.get("acked_at"))
        )
        return (
            ok,
            f"status={handoff.get('status')} acked_at={'set' if handoff.get('acked_at') else 'MISSING'}",
            {
                "handoff": handoff,
            },
        )

    return _run(
        rt,
        "A1",
        "ack moves the handoff to accepted and stamps the time",
        "coo_ack",
        "status=ok · handoff.accepted · acked_at set",
        check,
    )


@case("A2", "a second ack is a conflict")
def a2(rt: Runtime) -> Result:
    return _run(
        rt,
        "A2",
        "a second ack is a conflict",
        "coo_ack",
        "http 409 · error ALREADY_ACKNOWLEDGED",
        lambda: (
            lambda p: (
                p.get("http_status") == 409
                and _error_code(p) == "ALREADY_ACKNOWLEDGED",
                f"http={p.get('http_status')} code={_error_code(p)}",
                {"payload": p},
            )
        )(
            _call(
                rt,
                "coo_ack",
                {"handoff_id": rt.prompt.get("handoff_id"), "status": "done"},
            )
        ),
    )


@case("A3", "a handoff can be rejected")
def a3(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        sent = _call(
            rt,
            "coo_dispatch_handoff",
            {
                "from_dept": "cto",
                "to_dept": "legal",
                "work_item": "D3-A3",
                "deadline": "2030-01-01T00:00:00+00:00",
            },
        )
        hid = (sent.get("handoff") or {}).get("id")
        acked = _call(
            rt, "coo_ack", {"handoff_id": hid, "status": "rejected", "note": "not ours"}
        )
        handoff = acked.get("handoff") or {}
        ok = handoff.get("status") == "rejected"
        return ok, f"status={handoff.get('status')}", {"handoff": handoff}

    return _run(
        rt,
        "A3",
        "a handoff can be rejected",
        "coo_ack",
        "rejected is a valid ack and is reflected in the ledger",
        check,
    )


# ── refusals ────────────────────────────────────────────────────────────────


def _refusal(
    rt: Runtime, case_id: str, title: str, args: dict[str, Any], code: str, note: str
) -> Result:
    return _run(
        rt,
        case_id,
        title,
        "coo_dispatch_handoff",
        f"http 422 · error {code} ({note})",
        lambda: (
            lambda p: (
                p.get("http_status") == 422 and _error_code(p) == code,
                f"http={p.get('http_status')} code={_error_code(p)}",
                {"payload": p},
            )
        )(_call(rt, "coo_dispatch_handoff", args)),
    )


@case("V1", "a planned department may not receive a handoff")
def v1(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V1",
        "a planned department may not receive a handoff",
        {"from_dept": "cto", "to_dept": "cfo", "work_item": "x", "artifacts": ["a.md"]},
        "NOT_OPERATIONAL",
        "cfo is planned, not operational",
    )


@case("V2", "an unknown department is refused")
def v2(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V2",
        "an unknown department is refused",
        {
            "from_dept": "cto",
            "to_dept": "nope",
            "work_item": "x",
            "artifacts": ["a.md"],
        },
        "NOT_OPERATIONAL",
        "nope is not in the org map",
    )


@case("V3", "self-handoff is refused")
def v3(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V3",
        "self-handoff is refused",
        {"from_dept": "cto", "to_dept": "cto", "work_item": "x", "artifacts": ["a.md"]},
        "SELF_HANDOFF",
        "from == to",
    )


@case("V4", "an empty work item is refused")
def v4(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V4",
        "an empty work item is refused",
        {
            "from_dept": "cto",
            "to_dept": "product",
            "work_item": "  ",
            "artifacts": ["a.md"],
        },
        "MISSING_WORK_ITEM",
        "work_item is whitespace",
    )


@case("V5", "a handoff with no artifact and no deadline is refused")
def v5(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V5",
        "a handoff with no artifact and no deadline is refused",
        {"from_dept": "cto", "to_dept": "product", "work_item": "x", "artifacts": []},
        "MISSING_PAYLOAD",
        "nothing to point at",
    )


@case("V6", "an artifact path may not escape the repo")
def v6(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V6",
        "an artifact path may not escape the repo",
        {
            "from_dept": "cto",
            "to_dept": "product",
            "work_item": "x",
            "artifacts": ["../../etc/passwd"],
        },
        "INVALID_ARTIFACTS",
        "'..' in path",
    )


@case("V7", "an absolute artifact path is refused")
def v7(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V7",
        "an absolute artifact path is refused",
        {
            "from_dept": "cto",
            "to_dept": "product",
            "work_item": "x",
            "artifacts": ["/etc/passwd"],
        },
        "INVALID_ARTIFACTS",
        "starts with /",
    )


@case("V8", "an invalid priority is refused")
def v8(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V8",
        "an invalid priority is refused",
        {
            "from_dept": "cto",
            "to_dept": "product",
            "work_item": "x",
            "artifacts": ["a.md"],
            "priority": "P9",
        },
        "INVALID_PRIORITY",
        "P9 is not allowed",
    )


@case("V9", "a malformed deadline is refused")
def v9(rt: Runtime) -> Result:
    return _refusal(
        rt,
        "V9",
        "a malformed deadline is refused",
        {
            "from_dept": "cto",
            "to_dept": "product",
            "work_item": "x",
            "deadline": "tomorrow",
        },
        "INVALID_DEADLINE",
        "not ISO-8601",
    )


@case("V10", "an oversized envelope is refused (paths, not payloads)")
def v10(rt: Runtime) -> Result:
    # 20 multibyte paths push the UTF-8 envelope over the 8 KB cap.
    artifacts = ["ก" * 300 for _ in range(20)]
    return _refusal(
        rt,
        "V10",
        "an oversized envelope is refused (paths, not payloads)",
        {
            "from_dept": "cto",
            "to_dept": "product",
            "work_item": "x",
            "artifacts": artifacts,
        },
        "ENVELOPE_TOO_LARGE",
        "multibyte paths exceed 8 KB",
    )


@case("V11", "the ack status is validated")
def v11(rt: Runtime) -> Result:
    return _run(
        rt,
        "V11",
        "the ack status is validated",
        "coo_ack",
        "http 422 · error INVALID_STATUS",
        lambda: (
            lambda p: (
                p.get("http_status") == 422 and _error_code(p) == "INVALID_STATUS",
                f"http={p.get('http_status')} code={_error_code(p)}",
                {"payload": p},
            )
        )(
            _call(
                rt,
                "coo_ack",
                {"handoff_id": rt.prompt.get("handoff_id"), "status": "maybe"},
            )
        ),
    )


# ── SLA + escalation + digest ───────────────────────────────────────────────


@case("S1", "an overdue handoff is flagged by the SLA report")
def s1(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        sent = _call(
            rt,
            "coo_dispatch_handoff",
            {
                "from_dept": "cto",
                "to_dept": "legal",
                "work_item": "D3-S1",
                "deadline": "2020-01-01T00:00:00+00:00",
            },
        )
        rt.prompt["overdue_id"] = (sent.get("handoff") or {}).get("id")
        report = _call(rt, "coo_sla_report", {})
        overdue_ids = {
            item.get("id") for item in report.get("items", []) if item.get("overdue")
        }
        ok = report.get("overdue", 0) >= 1 and rt.prompt["overdue_id"] in overdue_ids
        return (
            ok,
            f"pending={report.get('pending')} overdue={report.get('overdue')}",
            {"sla": report},
        )

    return _run(
        rt,
        "S1",
        "an overdue handoff is flagged by the SLA report",
        "coo_sla_report",
        "overdue >= 1 and the new handoff is in the overdue set",
        check,
    )


@case("S2", "an overdue handoff can be escalated to the CEO")
def s2(rt: Runtime) -> Result:
    return _run(
        rt,
        "S2",
        "an overdue handoff can be escalated to the CEO",
        "coo_escalate",
        "status=ok · escalation open · title names from→to",
        lambda: (
            lambda p: (
                p.get("status") == "ok"
                and (p.get("escalation") or {}).get("status") == "open"
                and bool((p.get("escalation") or {}).get("escalation_id"))
                and "cto" in str((p.get("escalation") or {}).get("title", ""))
                and "legal" in str((p.get("escalation") or {}).get("title", "")),
                f"status={p.get('status')} escalation={(p.get('escalation') or {}).get('escalation_id')}",
                {"payload": p},
            )
        )(
            _call(
                rt,
                "coo_escalate",
                {
                    "handoff_id": rt.prompt.get("overdue_id"),
                    "reason": "no ack",
                    "severity": "critical",
                },
            )
        ),
    )


@case("S3", "escalating an unknown handoff is refused")
def s3(rt: Runtime) -> Result:
    return _run(
        rt,
        "S3",
        "escalating an unknown handoff is refused",
        "coo_escalate",
        "http 404 · error HANDOFF_NOT_FOUND",
        lambda: (
            lambda p: (
                p.get("http_status") == 404 and _error_code(p) == "HANDOFF_NOT_FOUND",
                f"http={p.get('http_status')} code={_error_code(p)}",
                {"payload": p},
            )
        )(
            _call(
                rt, "coo_escalate", {"handoff_id": "ho-does-not-exist", "reason": "x"}
            )
        ),
    )


@case("D1", "the daily digest reflects queue, pending and overdue")
def d1(rt: Runtime) -> Result:
    return _run(
        rt,
        "D1",
        "the daily digest reflects queue, pending and overdue",
        "coo_daily_digest",
        "status=ok · handoffs.pending >= 1 · overdue >= 1 · needs_attention=true",
        lambda: (
            lambda p: (
                p.get("status") == "ok"
                and p.get("handoffs", {}).get("pending", 0) >= 1
                and p.get("handoffs", {}).get("overdue", 0) >= 1
                and p.get("needs_attention") is True,
                f"pending={p.get('handoffs', {}).get('pending')} overdue={p.get('handoffs', {}).get('overdue')} attention={p.get('needs_attention')}",
                {"digest": p},
            )
        )(_call(rt, "coo_daily_digest", {})),
    )


# ── rate limit ──────────────────────────────────────────────────────────────


@case("R1", "a sender is rate limited after 30 handoffs in an hour")
def r1(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        for index in range(30):
            _call(
                rt,
                "coo_dispatch_handoff",
                {
                    "from_dept": "content-creator",
                    "to_dept": "product",
                    "work_item": f"D3-FLOOD-{index}",
                    "artifacts": ["a.md"],
                },
            )
        blocked = _call(
            rt,
            "coo_dispatch_handoff",
            {
                "from_dept": "content-creator",
                "to_dept": "product",
                "work_item": "D3-FLOOD-31",
                "artifacts": ["a.md"],
            },
        )
        ok = (
            blocked.get("http_status") == 429 and _error_code(blocked) == "RATE_LIMITED"
        )
        return (
            ok,
            f"http={blocked.get('http_status')} code={_error_code(blocked)}",
            {"payload": blocked},
        )

    return _run(
        rt,
        "R1",
        "a sender is rate limited after 30 handoffs in an hour",
        "coo_dispatch_handoff",
        "31st handoff in an hour → 429 RATE_LIMITED",
        check,
    )


# ── runner ──────────────────────────────────────────────────────────────────


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_bus(base_url: str, timeout: float = 40.0) -> bool:
    deadline = time.monotonic() + timeout
    request = urllib.request.Request(f"{base_url}/v1/health")
    request.add_header("X-API-Key", ADMIN_KEY)
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(request, timeout=2) as response:  # noqa: S310 (loopback)
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.3)
    return False


def _http_post(
    base_url: str, path: str, payload: dict[str, Any]
) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        f"{base_url}{path}", data=json.dumps(payload).encode("utf-8"), method="POST"
    )
    request.add_header("X-API-Key", ADMIN_KEY)
    request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8", "replace") or "{}")


def run_all() -> tuple[list[Result], dict[str, str], float, str]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    started = time.perf_counter()
    workdir = Path(tempfile.mkdtemp(prefix="coo-d3-", dir="/tmp/opencode"))
    bus_root = workdir / "central_bus"
    bus_root.mkdir(parents=True)
    port = _free_port()
    bus_url = f"http://127.0.0.1:{port}"

    env = os.environ.copy()
    env.update(
        CENTRAL_BUS_DB_PATH=str(workdir / "bus.db"),
        SOLOCORP_BUS_ROOT=str(bus_root),
        SOLOCORP_API_KEY=ADMIN_KEY,
    )
    busd_log = open(workdir / "busd.log", "wb")  # noqa: SIM115
    busd = subprocess.Popen(
        [
            PYTHON,
            "-m",
            "uvicorn",
            "central_bus.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env=env,
        stdout=busd_log,
        stderr=subprocess.STDOUT,
    )

    results: list[Result] = []
    try:
        if not _wait_for_bus(bus_url):
            raise RuntimeError(f"busd did not start; see {workdir / 'busd.log'}")

        client = MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.coo"],
            cwd=ROOT,
            env={"SOLOCORP_BUS_URL": bus_url, "SOLOCORP_API_KEY": ADMIN_KEY},
            startup_timeout=60,
        )
        rt = Runtime(client=client, bus_url=bus_url, workdir=workdir)
        try:
            for case_id, title, fn in CASES:
                result = fn(rt)
                results.append(result)
                print(
                    f"[{result.status:4}] {case_id:3} {title[:58]:58} {result.duration_ms:7.0f}ms"
                    f"{'' if result.status == 'PASS' else '  ← ' + result.actual[:70]}"
                )
        finally:
            client.close()

        # ── resilience 1: the COO is gone, a handoff must still be delivered
        status, body = _http_post(
            bus_url,
            "/v1/handoff",
            {
                "from_dept": "legal",
                "to_dept": "product",
                "work_item": "D3-NO-COO",
                "artifacts": ["a.md"],
            },
        )
        results.append(
            Result(
                case_id="X1",
                title="a handoff works while the COO MCP is stopped",
                tool="busd /v1/handoff",
                expectation="HTTP 200 with a pending handoff (the COO is not in the delivery path)",
                actual=f"http={status} id={body.get('id')}",
                status="PASS"
                if status == 200 and body.get("status") == "pending"
                else "FAIL",
                detail={"body": body},
                root_cause="" if status == 200 else "handoff depends on COO",
            )
        )
        print(
            f"[{results[-1].status:4}] X1  a handoff works while the COO MCP is stopped"
        )

        # ── resilience 2: the bus is down, the COO reports instead of raising
        busd.terminate()
        try:
            busd.wait(timeout=10)
        except subprocess.TimeoutExpired:
            busd.kill()
            busd.wait(timeout=5)
        down_client = MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.coo"],
            cwd=ROOT,
            env={"SOLOCORP_BUS_URL": bus_url, "SOLOCORP_API_KEY": ADMIN_KEY},
            startup_timeout=60,
        )
        try:
            payload = _decode(down_client.call_tool("coo_daily_digest", {}))
        finally:
            down_client.close()
        ok = payload.get("error") == "bus_unavailable"
        results.append(
            Result(
                case_id="X2",
                title="a bus outage is reported, not raised",
                tool="coo_daily_digest",
                expectation="error=bus_unavailable (the tool returns, the server stays up)",
                actual=f"error={payload.get('error')} message={str(payload.get('message'))[:60]}",
                status="PASS" if ok else "FAIL",
                detail={"payload": payload},
                root_cause="" if ok else "tool raised or swallowed the outage",
            )
        )
        print(f"[{results[-1].status:4}] X2  a bus outage is reported, not raised")

    finally:
        if busd.poll() is None:
            busd.terminate()
            try:
                busd.wait(timeout=10)
            except subprocess.TimeoutExpired:
                busd.kill()
        busd_log.close()

    manifest = {
        rel: _sha(ROOT / rel) for rel in PRODUCT_FILES if (ROOT / rel).is_file()
    }
    return results, manifest, round(time.perf_counter() - started, 2), stamp


def _table(results: list[Result]) -> str:
    rows = "\n".join(
        f"| {r.case_id} | {r.title} | `{r.tool}` | {r.expectation} | {r.actual} | **{r.status}** |"
        for r in results
    )
    return (
        "| # | Case | Tool | Expected | Actual | Verdict |\n"
        "|:--|:--|:--|:--|:--|:--:|\n" + rows
    )


def _doc(
    results: list[Result], manifest: dict[str, str], stamp: str, duration: float
) -> str:
    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    failures = [r for r in results if r.status == "FAIL"]
    failure_block = (
        "\n".join(
            f"| {r.case_id} | {r.title} | {r.actual} | {r.root_cause or '(see detail)'} |"
            for r in failures
        )
        or "| — | ไม่มี FAIL ในรอบนี้ | — | — |"
    )
    manifest_rows = "\n".join(
        f"| `{rel}` | `{digest}` |" for rel, digest in sorted(manifest.items())
    )
    notes = "\n".join(f"- {note}" for note in HARNESS_NOTES)
    return f"""# D3 — COO MCP + handoff contract ({today})

> **Evaluated:** `{_git_head()}` · **Date:** {_now()} · **Harness:** `scripts/d3_coo_eval.py` · **Duration:** {duration:.1f}s
>
> **Status: maker evidence, not an approval.** D3 passes only after an independent checker
> re-runs the harness and signs below.
>
> **Evidence:** `bus/evidence/{today}/d3-coo/` (`eval.json`, `eval.log`, `sha256.txt`, `table.md`)

## 1. Summary

- **Cases:** {len(results)} ({len(CASES)} decorator cases + {len(RESILIENCE_CASE_IDS)} resilience cases run after the MCP is closed) · **PASS:** {passed} · **FAIL:** {failed}
- **Exit code:** `{0 if failed == 0 else 1}`
- **Method:** real MCP stdio to `axis_mcp.coo` against a throwaway `busd`
  (temp database + temp bus root). Expectations are declared before each call.

## 2. What was evaluated

| File | SHA-256 |
|:--|:--|
{manifest_rows}

## 3. Results — expected vs actual

{_table(results)}

## 4. Failures and root causes

| # | Case | Actual | Root cause / next action |
|:--|:--|:--|:--|
{failure_block}

## 5. Harness iterations

{notes}

## 6. Known limitations (not D3 failures)

- The harness uses a throwaway bus root; delivery is proven on disk, not by a
  real department agent picking the envelope up.
- Concurrency is not exercised (cases run sequentially by design).
- `coo` is not yet wired into `opencode.jsonc` / the registry — that is D4 work.
- **Ack identity is advisory today:** busd authenticates the client (API key), not the
  department, so any caller can ack any handoff. Per-department keys are a separate
  security task; the ledger records `agent_id` so the gap is visible.
- Dispatch is not idempotent: two identical requests create two handoffs (no dedupe key yet).

## 7. Reproduce

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_coo_eval.py
```

Independent checker:

```bash
python scripts/d3_coo_eval.py --verify-against bus/evidence/{today}/d3-coo/eval.json
```

## 8. Independent check

| Field | Value |
|:--|:--|
| Checker | _(pending)_ |
| Re-run timestamp | _(pending)_ |
| Cases compared | _(pending)_ |
| Verdict | _(pending)_ |
"""


def _git_head() -> str:
    try:
        return (
            subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=10,
            ).stdout.strip()
            or "unknown"
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def verify_against(path: Path) -> int:
    committed = json.loads(path.read_text(encoding="utf-8"))
    expected = {row["case_id"]: row for row in committed["results"]}
    results, manifest, _, _ = run_all()

    mismatches: list[str] = []
    live_ids = {row.case_id for row in results}
    for missing in sorted(set(expected) - live_ids):
        mismatches.append(f"{missing}: in the committed run but not produced now")
    for row in results:
        prior = expected.get(row.case_id)
        if prior is None:
            mismatches.append(f"{row.case_id}: not present in committed run")
            continue
        if prior["status"] != row.status:
            mismatches.append(
                f"{row.case_id}: committed={prior['status']} now={row.status}"
            )
        if prior["expectation"] != row.expectation:
            mismatches.append(f"{row.case_id}: expectation text changed")

    compared = 0
    for rel, digest in committed.get("product_sha256", {}).items():
        if rel == "scripts/d3_coo_eval.py":
            continue
        if manifest.get(rel) != digest:
            mismatches.append(f"{rel}: sha256 changed since the recorded run")
        else:
            compared += 1

    if mismatches:
        print("\nVERIFY FAILED — the live run disagrees with the recorded one:")
        for item in mismatches:
            print(f"  - {item}")
        return 1
    print(
        f"\nVERIFY PASSED — {len(results)} cases reproduced with the same verdicts"
        f" and identical hashes ({compared} files; harness excluded)."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-against", type=Path)
    args = parser.parse_args()

    if args.verify_against:
        return verify_against(args.verify_against)

    results, manifest, duration, stamp = run_all()
    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d3-coo"
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "generated_at": _now(),
        "stamp": stamp,
        "repo_head": _git_head(),
        "summary": {"cases": len(results), "pass": passed, "fail": failed},
        "product_sha256": manifest,
        "results": [r.__dict__ for r in results],
    }
    body = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    (out / "eval.json").write_text(body, encoding="utf-8")
    (out / "eval.log").write_text(
        "\n".join(f"[{r.status:4}] {r.case_id} {r.title}: {r.actual}" for r in results)
        + f"\n\nresult: {'PASS' if failed == 0 else 'FAIL'}\n",
        encoding="utf-8",
    )
    (out / "sha256.txt").write_text(
        "\n".join(f"{digest}  {rel}" for rel, digest in sorted(manifest.items()))
        + "\n",
        encoding="utf-8",
    )
    (out / "table.md").write_text(_table(results) + "\n", encoding="utf-8")

    docs = ROOT / "docs" / "certification"
    docs.mkdir(parents=True, exist_ok=True)
    doc_path = docs / f"D3-coo-{day}.md"
    doc_path.write_text(_doc(results, manifest, stamp, duration), encoding="utf-8")

    print(f"\ncases={len(results)} pass={passed} fail={failed} · {duration:.1f}s")
    print(f"evidence: {out.relative_to(ROOT)}")
    print(f"doc:      {doc_path.relative_to(ROOT)}")
    print(f"result:   {'PASS' if failed == 0 else 'FAIL'}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
