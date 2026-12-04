#!/usr/bin/env python3
"""D3 evaluation harness for the CFO MCP.

D3 asks whether the money answers are right at the edges — zero and negative
amounts, missing or corrupt files, a bad JSONL line, a month with no data, a
clamp — and whether the server stays **read-only** while answering.

Every case declares its expectation before the call. Cases that temporarily
damage a file restore it, and the final check hashes the finance files before
and after the run to prove nothing was written.

Run::

    PYTHONPATH=. .venv/bin/python3 scripts/d3_cfo_eval.py
    PYTHONPATH=. .venv/bin/python3 scripts/d3_cfo_eval.py --verify-against <eval.json>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = sys.executable
REFERENCE = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
PRODUCT_FILES = [
    "axis_mcp/departments/cfo_mcp.py",
    "finance/README.md",
    "finance/budget.json",
    "finance/subscriptions.json",
    "config/departments.json",
    "tests/test_cfo_mcp.py",
    "scripts/verify-cfo.py",
    "scripts/d3_cfo_eval.py",
]

HARNESS_NOTES = [
    "Run #1 (2026-11-30) found a real product bug: cfo_runway divided an unknown cycle by 12 "
    "(treating 'weekly' as yearly) while cfo_subscriptions counted it at face value. Fixed in "
    "cfo_mcp (monthly/unknown at face value, yearly /12) and pinned with a unit test.",
    "Two expectations were wrong on the first pass (the current month holds two ledger entries, "
    "so LLM cost is 1.5 not 0.5). The harness arithmetic was corrected; the tool was right.",
    "Checker round 1 (2026-11-30) found F1 the evidence was emitted from a dirty sibling commit, "
    "F2 the unit test asserted the pre-fix value on a fixture with no unknown cycle, and F3 the "
    "harness was date-fragile. Fixed: evidence re-run on the branch, the unit test uses a weekly "
    "row (45 vs 40.42), and the harness pins SOLOCORP_FINANCE_NOW to 2026-11-30T12:00Z.",
    "Checker round 2 found F3 was still not wired: the harness mentioned the env but never passed "
    "it to the child, so the run was date-bound. It is now in the child env, and the fix was "
    "proved by simulating a 2026-12-01 server clock: with the env the run passes (25/25), without "
    "it five cases fail (B1, B2, S1, R1, M1).",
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
    finance: Path
    ledger: Path


CASES: list[tuple[str, str, Callable[[Runtime], Result]]] = []


def case(case_id: str, title: str) -> Callable[[Callable[[Runtime], Result]], Any]:
    def register(fn: Callable[[Runtime], Result]) -> Callable[[Runtime], Result]:
        CASES.append((case_id, title, fn))
        return fn

    return register


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _month_of(moment: datetime) -> str:
    return moment.strftime("%Y-%m")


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


def _run(
    rt: Runtime,
    case_id: str,
    title: str,
    tool: str,
    expectation: str,
    fn: Callable[[], tuple[bool, str, dict[str, Any]]],
) -> Result:
    import time

    started = time.perf_counter()
    try:
        ok, actual, detail = fn()
        status = "PASS" if ok else "FAIL"
        root = "" if ok else detail.pop("_root_cause", "expectation not met")
    except Exception as exc:  # noqa: BLE001
        status = "FAIL"
        actual = f"raised {type(exc).__name__}: {exc}"
        detail = {"traceback": traceback.format_exc()[-1200:]}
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


# ── budget status ──────────────────────────────────────────────────────────


@case("B1", "budget status reports the seeded numbers")
def b1(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        data = _call(rt, "cfo_budget_status", {"dept": "cto"})
        cto = (data.get("departments") or [{}])[0]
        ok = (
            data.get("status") == "ok"
            and cto.get("budget_usd") == 100
            and cto.get("spent_usd") == 30
            and cto.get("remaining_usd") == 70
            and cto.get("state") == "ok"
            and data.get("currency") == "USD"
        )
        return (
            ok,
            f"budget={cto.get('budget_usd')} spent={cto.get('spent_usd')} left={cto.get('remaining_usd')} state={cto.get('state')}",
            {"payload": data},
        )

    return _run(
        rt,
        "B1",
        "budget status reports the seeded numbers",
        "cfo_budget_status",
        "cto: budget 100 · spent 30 · remaining 70 · state ok · currency USD",
        check,
    )


@case("B2", "all departments plus the month's LLM cost and bad lines")
def b2(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        data = _call(rt, "cfo_budget_status", {})
        ok = (
            len(data.get("departments") or []) == 3
            and (data.get("llm") or {}).get("month_cost_usd") == 1.5
            and data.get("bad_expense_lines") == 1
        )
        return (
            ok,
            f"depts={len(data.get('departments') or [])} llm={data.get('llm', {}).get('month_cost_usd')} bad={data.get('bad_expense_lines')}",
            {"payload": data},
        )

    return _run(
        rt,
        "B2",
        "all departments plus the month's LLM cost and bad lines",
        "cfo_budget_status",
        "3 departments · llm month cost 1.5 (two entries this month) · 1 bad expense line",
        check,
    )


@case("B3", "a zero budget is reported as no_budget, not ok")
def b3(rt: Runtime) -> Result:
    data = _call(rt, "cfo_budget_status", {"dept": "legal"})
    legal = (data.get("departments") or [{}])[0]
    return _run(
        rt,
        "B3",
        "a zero budget is reported as no_budget, not ok",
        "cfo_budget_status",
        "legal: state=no_budget · burn_pct=null",
        lambda: (
            legal.get("state") == "no_budget" and legal.get("burn_pct") is None,
            f"state={legal.get('state')} burn={legal.get('burn_pct')}",
            {"payload": data},
        ),
    )


@case("B4", "an unknown department is refused")
def b4(rt: Runtime) -> Result:
    data = _call(rt, "cfo_budget_status", {"dept": "marketing"})
    return _run(
        rt,
        "B4",
        "an unknown department is refused",
        "cfo_budget_status",
        "error=unknown_department",
        lambda: (
            data.get("error") == "unknown_department",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("B5", "a missing budget file is missing_data")
def b5(rt: Runtime) -> Result:
    original = (rt.finance / "budget.json").read_bytes()

    def check() -> tuple[bool, str, dict[str, Any]]:
        (rt.finance / "budget.json").unlink()
        try:
            data = _call(rt, "cfo_budget_status", {"dept": "cto"})
        finally:
            (rt.finance / "budget.json").write_bytes(original)
        return (
            data.get("error") == "missing_data",
            f"error={data.get('error')}",
            {"payload": data},
        )

    return _run(
        rt,
        "B5",
        "a missing budget file is missing_data",
        "cfo_budget_status",
        "error=missing_data (no invented numbers)",
        check,
    )


@case("B6", "a corrupt budget file is invalid_data")
def b6(rt: Runtime) -> Result:
    original = (rt.finance / "budget.json").read_bytes()

    def check() -> tuple[bool, str, dict[str, Any]]:
        (rt.finance / "budget.json").write_text("{ not json", encoding="utf-8")
        try:
            data = _call(rt, "cfo_budget_status", {"dept": "cto"})
        finally:
            (rt.finance / "budget.json").write_bytes(original)
        return (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        )

    return _run(
        rt,
        "B6",
        "a corrupt budget file is invalid_data",
        "cfo_budget_status",
        "error=invalid_data",
        check,
    )


# ── spend requests ─────────────────────────────────────────────────────────


@case("S1", "a spend within budget is approved with the numbers")
def s1(rt: Runtime) -> Result:
    data = _call(
        rt, "cfo_spend_request", {"dept": "cto", "amount_usd": 50, "category": "api"}
    )
    return _run(
        rt,
        "S1",
        "a spend within budget is approved with the numbers",
        "cfo_spend_request",
        "decision=approve · remaining_before 70 · after 20 · recorded false",
        lambda: (
            data.get("decision") == "approve"
            and data.get("remaining_after_usd") == 20
            and data.get("recorded") is False,
            f"decision={data.get('decision')} after={data.get('remaining_after_usd')}",
            {"payload": data},
        ),
    )


@case("S2", "a spend over budget is vetoed")
def s2(rt: Runtime) -> Result:
    data = _call(
        rt, "cfo_spend_request", {"dept": "cto", "amount_usd": 500, "category": "api"}
    )
    return _run(
        rt,
        "S2",
        "a spend over budget is vetoed",
        "cfo_spend_request",
        "decision=veto · veto_reason=budget_exceeded",
        lambda: (
            data.get("decision") == "veto"
            and data.get("veto_reason") == "budget_exceeded",
            f"{data.get('decision')}/{data.get('veto_reason')}",
            {"payload": data},
        ),
    )


@case("S3", "a zero budget vetoes with no_budget_allocated")
def s3(rt: Runtime) -> Result:
    data = _call(
        rt, "cfo_spend_request", {"dept": "legal", "amount_usd": 10, "category": "api"}
    )
    return _run(
        rt,
        "S3",
        "a zero budget vetoes with no_budget_allocated",
        "cfo_spend_request",
        "veto_reason=no_budget_allocated",
        lambda: (
            data.get("veto_reason") == "no_budget_allocated",
            f"reason={data.get('veto_reason')}",
            {"payload": data},
        ),
    )


@case("S4", "zero and negative amounts are refused")
def s4(rt: Runtime) -> Result:
    zero = _call(
        rt, "cfo_spend_request", {"dept": "cto", "amount_usd": 0, "category": "api"}
    )
    negative = _call(
        rt, "cfo_spend_request", {"dept": "cto", "amount_usd": -5, "category": "api"}
    )
    return _run(
        rt,
        "S4",
        "zero and negative amounts are refused",
        "cfo_spend_request",
        "both error=invalid_amount",
        lambda: (
            zero.get("error") == "invalid_amount"
            and negative.get("error") == "invalid_amount",
            f"zero={zero.get('error')} neg={negative.get('error')}",
            {"zero": zero, "negative": negative},
        ),
    )


@case("S5", "a missing category is refused")
def s5(rt: Runtime) -> Result:
    data = _call(
        rt, "cfo_spend_request", {"dept": "cto", "amount_usd": 5, "category": " "}
    )
    return _run(
        rt,
        "S5",
        "a missing category is refused",
        "cfo_spend_request",
        "error=missing_category",
        lambda: (
            data.get("error") == "missing_category",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("S6", "a spend from an unknown department is refused")
def s6(rt: Runtime) -> Result:
    data = _call(
        rt, "cfo_spend_request", {"dept": "sales", "amount_usd": 5, "category": "api"}
    )
    return _run(
        rt,
        "S6",
        "a spend from an unknown department is refused",
        "cfo_spend_request",
        "error=unknown_department (sales is planned, not operational)",
        lambda: (
            data.get("error") == "unknown_department",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


# ── LLM cost ───────────────────────────────────────────────────────────────


@case("L1", "the LLM window excludes old entries")
def l1(rt: Runtime) -> Result:
    data = _call(rt, "cfo_llm_cost", {"days": 1})
    return _run(
        rt,
        "L1",
        "the LLM window excludes old entries",
        "cfo_llm_cost",
        "days=1 → cost 0.5 · failures 0 · bad_lines 1",
        lambda: (
            data.get("total_cost_usd") == 0.5
            and data.get("failures") == 0
            and data.get("bad_lines") == 1,
            f"cost={data.get('total_cost_usd')} failures={data.get('failures')} bad={data.get('bad_lines')}",
            {"payload": data},
        ),
    )


@case("L2", "thirty days includes the recent failure")
def l2(rt: Runtime) -> Result:
    data = _call(rt, "cfo_llm_cost", {"days": 30})
    return _run(
        rt,
        "L2",
        "thirty days includes the recent failure",
        "cfo_llm_cost",
        "cost 1.5 · top agent coo-kit or cto",
        lambda: (
            data.get("total_cost_usd") == 1.5
            and data.get("top_agents")[0]["agent"] in {"coo-kit", "cto"},
            f"cost={data.get('total_cost_usd')} top={data.get('top_agents')}",
            {"payload": data},
        ),
    )


@case("L3", "ninety days includes the old failed entry")
def l3(rt: Runtime) -> Result:
    data = _call(rt, "cfo_llm_cost", {"days": 90})
    return _run(
        rt,
        "L3",
        "ninety days includes the old failed entry",
        "cfo_llm_cost",
        "cost 6.5 · failures 1",
        lambda: (
            data.get("total_cost_usd") == 6.5 and data.get("failures") == 1,
            f"cost={data.get('total_cost_usd')} failures={data.get('failures')}",
            {"payload": data},
        ),
    )


# ── subscriptions ──────────────────────────────────────────────────────────


@case("U1", "subscriptions normalise cycles and flag duplicates")
def u1(rt: Runtime) -> Result:
    data = _call(rt, "cfo_subscriptions", {})
    return _run(
        rt,
        "U1",
        "subscriptions normalise cycles and flag duplicates",
        "cfo_subscriptions",
        "count 4 · monthly 45 · duplicates [A] · next_due 2026-12-01",
        lambda: (
            data.get("count") == 4
            and data.get("monthly_total_usd") == 45
            and data.get("duplicates") == ["A"]
            and data.get("next_due") == "2026-12-01",
            f"count={data.get('count')} monthly={data.get('monthly_total_usd')} dupes={data.get('duplicates')}",
            {"payload": data},
        ),
    )


@case("U2", "an unknown billing cycle is flagged and treated monthly")
def u2(rt: Runtime) -> Result:
    data = _call(rt, "cfo_subscriptions", {})
    return _run(
        rt,
        "U2",
        "an unknown billing cycle is flagged and treated monthly",
        "cfo_subscriptions",
        "unknown_cycles [weekly] · the 5 is still counted in the monthly total",
        lambda: (
            data.get("unknown_cycles") == ["weekly"]
            and data.get("monthly_total_usd") == 45,
            f"unknown={data.get('unknown_cycles')} monthly={data.get('monthly_total_usd')}",
            {"payload": data},
        ),
    )


@case("U3", "a missing subscriptions file is missing_data")
def u3(rt: Runtime) -> Result:
    original = (rt.finance / "subscriptions.json").read_bytes()

    def check() -> tuple[bool, str, dict[str, Any]]:
        (rt.finance / "subscriptions.json").unlink()
        try:
            data = _call(rt, "cfo_subscriptions", {})
        finally:
            (rt.finance / "subscriptions.json").write_bytes(original)
        return (
            data.get("error") == "missing_data",
            f"error={data.get('error')}",
            {"payload": data},
        )

    return _run(
        rt,
        "U3",
        "a missing subscriptions file is missing_data",
        "cfo_subscriptions",
        "error=missing_data",
        check,
    )


# ── runway ─────────────────────────────────────────────────────────────────


@case("R1", "runway combines expenses, subscriptions and LLM")
def r1(rt: Runtime) -> Result:
    data = _call(rt, "cfo_runway", {"months": 3})
    components = data.get("components") or {}
    return _run(
        rt,
        "R1",
        "runway combines expenses, subscriptions and LLM",
        "cfo_runway",
        "status ok · burn 67.17 · runway 8.9 · subscriptions 45 (weekly counts monthly)",
        lambda: (
            data.get("status") == "ok"
            and data.get("monthly_burn_usd") == 67.17
            and data.get("runway_months") == 8.9
            and components.get("subscriptions_monthly_usd") == 45,
            f"burn={data.get('monthly_burn_usd')} runway={data.get('runway_months')}",
            {"payload": data},
        ),
    )


@case("R2", "zero cash is insufficient_data, not a fake runway")
def r2(rt: Runtime) -> Result:
    original = json.loads((rt.finance / "budget.json").read_text(encoding="utf-8"))

    def check() -> tuple[bool, str, dict[str, Any]]:
        document = dict(original)
        document["cash_balance_usd"] = 0
        (rt.finance / "budget.json").write_text(json.dumps(document), encoding="utf-8")
        try:
            data = _call(rt, "cfo_runway", {})
        finally:
            (rt.finance / "budget.json").write_text(
                json.dumps(original), encoding="utf-8"
            )
        return (
            data.get("status") == "insufficient_data",
            f"status={data.get('status')}",
            {"payload": data},
        )

    return _run(
        rt,
        "R2",
        "zero cash is insufficient_data, not a fake runway",
        "cfo_runway",
        "status=insufficient_data",
        check,
    )


@case("R3", "the months argument is clamped to 1..24")
def r3(rt: Runtime) -> Result:
    low = _call(rt, "cfo_runway", {"months": 0})
    high = _call(rt, "cfo_runway", {"months": 99})
    return _run(
        rt,
        "R3",
        "the months argument is clamped to 1..24",
        "cfo_runway",
        "months 0 → 1 · months 99 → 24",
        lambda: (
            low.get("months") == 1 and high.get("months") == 24,
            f"low={low.get('months')} high={high.get('months')}",
            {"low": low, "high": high},
        ),
    )


# ── monthly report ─────────────────────────────────────────────────────────


@case("M1", "the monthly report totals match the ledger")
def m1(rt: Runtime) -> Result:
    data = _call(rt, "cfo_monthly_report", {})
    totals = data.get("totals") or {}
    return _run(
        rt,
        "M1",
        "the monthly report totals match the ledger",
        "cfo_monthly_report",
        "budget 200 · spent 50 · variance 150 · llm 1.5",
        lambda: (
            totals.get("budget_usd") == 200
            and totals.get("spent_usd") == 50
            and totals.get("variance_usd") == 150
            and (data.get("llm") or {}).get("month_cost_usd") == 1.5,
            f"totals={totals}",
            {"payload": data},
        ),
    )


@case("M2", "a past month reports only its own expenses")
def m2(rt: Runtime) -> Result:
    previous = (REFERENCE.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    data = _call(rt, "cfo_monthly_report", {"month": previous})
    totals = data.get("totals") or {}
    return _run(
        rt,
        "M2",
        "a past month reports only its own expenses",
        "cfo_monthly_report",
        f"{previous}: spent 10 · variance 190",
        lambda: (
            totals.get("spent_usd") == 10 and totals.get("variance_usd") == 190,
            f"spent={totals.get('spent_usd')} variance={totals.get('variance_usd')}",
            {"payload": data},
        ),
    )


@case("M3", "zero budgets produce a note, not invented numbers")
def m3(rt: Runtime) -> Result:
    original = json.loads((rt.finance / "budget.json").read_text(encoding="utf-8"))

    def check() -> tuple[bool, str, dict[str, Any]]:
        zeros = json.loads(json.dumps(original))
        for entry in zeros["departments"].values():
            entry["monthly_usd"] = 0
        (rt.finance / "budget.json").write_text(json.dumps(zeros), encoding="utf-8")
        try:
            data = _call(rt, "cfo_monthly_report", {})
        finally:
            (rt.finance / "budget.json").write_text(
                json.dumps(original), encoding="utf-8"
            )
        ok = data.get("totals", {}).get("budget_usd") == 0 and any(
            "zero" in note for note in data.get("notes", [])
        )
        return (
            ok,
            f"budget={data.get('totals', {}).get('budget_usd')} notes={data.get('notes')}",
            {"payload": data},
        )

    return _run(
        rt,
        "M3",
        "zero budgets produce a note, not invented numbers",
        "cfo_monthly_report",
        "total budget 0 · note mentions zero",
        check,
    )


# ── runner ─────────────────────────────────────────────────────────────────


def _seed(root: Path) -> tuple[Path, Path]:
    finance = root / "finance"
    finance.mkdir()
    now = REFERENCE
    previous = (
        (now.replace(day=1) - timedelta(days=1)).replace(day=15, hour=12).isoformat()
    )
    (finance / "budget.json").write_text(
        json.dumps(
            {
                "_meta": {"schema_version": 1, "currency": "USD"},
                "cash_balance_usd": 600,
                "departments": {
                    "cto": {"monthly_usd": 100},
                    "product": {"monthly_usd": 100},
                    "legal": {"monthly_usd": 0},
                },
                "llm": {"daily_usd": 1.0},
            }
        ),
        encoding="utf-8",
    )
    (finance / "subscriptions.json").write_text(
        json.dumps(
            {
                "subscriptions": [
                    {
                        "vendor": "A",
                        "amount_usd": 20,
                        "cycle": "monthly",
                        "next_due": "2026-12-01",
                    },
                    {
                        "vendor": "A",
                        "amount_usd": 120,
                        "cycle": "yearly",
                        "next_due": "2027-01-01",
                    },
                    {"vendor": "B", "amount_usd": 10, "cycle": "monthly"},
                    {"vendor": "C", "amount_usd": 5, "cycle": "weekly"},
                ]
            }
        ),
        encoding="utf-8",
    )
    (finance / "expenses.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"dept": "cto", "amount_usd": 30, "ts": now.isoformat()}),
                json.dumps(
                    {"dept": "product", "amount_usd": 20, "ts": now.isoformat()}
                ),
                json.dumps({"dept": "cto", "amount_usd": 10, "ts": previous}),
                json.dumps({"dept": "cto", "amount_usd": 999, "ts": "not-a-date"}),
                "{not json",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    ledger = root / "ledger.jsonl"
    ledger.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "agent": "coo-kit",
                        "model": "m1",
                        "cost": 0.5,
                        "ok": True,
                        "requests": 2,
                        "ts": now.isoformat(),
                    }
                ),
                json.dumps(
                    {
                        "agent": "cto",
                        "model": "m1",
                        "cost": 1.0,
                        "ok": True,
                        "requests": 1,
                        "ts": (now - timedelta(days=2)).isoformat(),
                    }
                ),
                json.dumps(
                    {
                        "agent": "old",
                        "model": "m2",
                        "cost": 5.0,
                        "ok": False,
                        "requests": 0,
                        "ts": (now - timedelta(days=60)).isoformat(),
                    }
                ),
                "{bad ledger line",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return finance, ledger


def _hashes(paths: list[Path]) -> dict[str, str]:
    return {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()
    }


def run_all() -> tuple[list[Result], dict[str, str], float, str]:
    import time

    stamp = _now().strftime("%Y%m%dT%H%M%SZ")
    started = time.perf_counter()
    workdir = Path(tempfile.mkdtemp(prefix="cfo-d3-", dir="/tmp/opencode"))
    finance, ledger = _seed(workdir)
    watched = [
        finance / "budget.json",
        finance / "subscriptions.json",
        finance / "expenses.jsonl",
        ledger,
    ]
    before = _hashes(watched)
    results: list[Result] = []
    try:
        client = MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.cfo_mcp"],
            cwd=ROOT,
            env={
                "SOLOCORP_FINANCE_DIR": str(finance),
                "SOLOCORP_TOKEN_LEDGER": str(ledger),
                # Pin the server clock to the same instant the fixture used;
                # without this the expectations drift on month boundaries.
                "SOLOCORP_FINANCE_NOW": REFERENCE.isoformat(),
            },
            startup_timeout=60,
        )
        rt = Runtime(client=client, finance=finance, ledger=ledger)
        try:
            for case_id, title, fn in CASES:
                result = fn(rt)
                results.append(result)
                print(
                    f"[{result.status:4}] {case_id:3} {title[:56]:56} {result.duration_ms:7.0f}ms"
                    f"{'' if result.status == 'PASS' else '  ← ' + result.actual[:70]}"
                )
        finally:
            client.close()

        after = _hashes(watched)
        unchanged = before == after
        results.append(
            Result(
                case_id="X1",
                title="the finance files are not modified by any call (read-only)",
                tool="files",
                expectation="content hashes of budget/subscriptions/expenses/ledger are identical before and after",
                actual=f"files={len(watched)} unchanged={unchanged}",
                status="PASS" if unchanged else "FAIL",
                detail={"before": before, "after": after},
                root_cause="" if unchanged else "a tool wrote to the finance contract",
            )
        )
        print(
            f"[{results[-1].status:4}] X1  the finance files are not modified by any call (read-only)"
        )
    finally:
        import shutil as _shutil

        _shutil.rmtree(workdir, ignore_errors=True)

    manifest = {
        rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        for rel in PRODUCT_FILES
        if (ROOT / rel).is_file()
    }
    return results, manifest, round(time.perf_counter() - started, 2), stamp


def _table(results: list[Result]) -> str:
    rows = "\n".join(
        f"| {r.case_id} | {r.title} | `{r.tool}` | {r.expectation} | {r.actual} | **{r.status}** |"
        for r in results
    )
    return (
        "| # | Case | Tool | Expected | Actual | Verdict |\n|:--|:--|:--|:--|:--|:--:|\n"
        + rows
    )


def _doc(
    results: list[Result], manifest: dict[str, str], stamp: str, duration: float
) -> str:
    today = _now().strftime("%Y-%m-%d")
    passed = sum(1 for r in results if r.status == "PASS")
    failed = [r for r in results if r.status == "FAIL"]
    failures = (
        "\n".join(
            f"| {r.case_id} | {r.title} | {r.actual} | {r.root_cause or '(see detail)'} |"
            for r in failed
        )
        or "| — | ไม่มี FAIL ในรอบนี้ | — | — |"
    )
    manifest_rows = "\n".join(
        f"| `{rel}` | `{digest}` |" for rel, digest in sorted(manifest.items())
    )
    notes = "\n".join(f"- {n}" for n in HARNESS_NOTES)
    return f"""# D3 — CFO MCP ({today})

> **Evaluated:** `{_git_head()}` · **Date:** {_now().isoformat()} · **Harness:** `scripts/d3_cfo_eval.py` · **Duration:** {duration:.1f}s
>
> **Status: maker evidence, not an approval.** An independent checker must replay and sign.

## 1. Summary

- **Cases:** {len(results)} · **PASS:** {passed} · **FAIL:** {len(failed)}
- **Exit code:** `{0 if not failed else 1}`
- **Method:** MCP stdio against a throwaway finance directory and token ledger;
  expectations declared before each call; a content-hash check proves the tools are read-only.

## 2. What was evaluated

| File | SHA-256 |
|:--|:--|
{manifest_rows}

## 3. Results — expected vs actual

{_table(results)}

## 4. Failures and root causes

| # | Case | Actual | Root cause / next action |
|:--|:--|:--|:--|
{failures}

## 5. Harness iterations

{notes}

## 6. Known limitations (not D3 failures)

- The spend request is advice only; it writes nothing (Owner decision C3).
- Currency conversion is not implemented (USD only, THB display is out of scope).
- Concurrency is not exercised (cases run sequentially).

## 7. Reproduce

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_cfo_eval.py
python scripts/d3_cfo_eval.py --verify-against bus/evidence/{today}/d3-cfo/eval.json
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
    live = {r.case_id for r in results}
    for missing in sorted(set(expected) - live):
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
        if rel == "scripts/d3_cfo_eval.py":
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
        f"\nVERIFY PASSED — {len(results)} cases reproduced with the same verdicts "
        f"and identical hashes ({compared} files; harness excluded)."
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
    failed = [r for r in results if r.status == "FAIL"]
    day = _now().strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d3-cfo"
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "generated_at": _now().isoformat(),
        "stamp": stamp,
        "repo_head": _git_head(),
        "summary": {"cases": len(results), "pass": passed, "fail": len(failed)},
        "product_sha256": manifest,
        "results": [r.__dict__ for r in results],
    }
    body = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    (out / "eval.json").write_text(body, encoding="utf-8")
    (out / "eval.log").write_text(
        "\n".join(f"[{r.status:4}] {r.case_id} {r.title}: {r.actual}" for r in results)
        + f"\n\nresult: {'PASS' if not failed else 'FAIL'}\n",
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
    doc_path = docs / f"D3-cfo-{day}.md"
    doc_path.write_text(_doc(results, manifest, stamp, duration), encoding="utf-8")

    print(f"\ncases={len(results)} pass={passed} fail={len(failed)} · {duration:.1f}s")
    print(f"evidence: {out.relative_to(ROOT)}")
    print(f"doc:      {doc_path.relative_to(ROOT)}")
    print(f"result:   {'PASS' if not failed else 'FAIL'}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
