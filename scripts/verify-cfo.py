#!/usr/bin/env python3
"""D2 harness for the CFO MCP — real stdio, temp finance files, real exit code.

Starts no services: the CFO reads files, so the harness builds a throwaway
finance directory (budget, expenses, subscriptions) and a throwaway token
ledger, points the MCP at them through the documented env vars, and checks the
money answers against the numbers it seeded.

Exit 0 only when every check passes. Evidence: bus/evidence/<date>/d2-cfo/.

Run::

    PYTHONPATH=. .venv/bin/python3 scripts/verify-cfo.py
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = sys.executable


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def _seed(root: Path) -> Path:
    finance = root / "finance"
    finance.mkdir()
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
                ]
            }
        ),
        encoding="utf-8",
    )
    (finance / "expenses.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {"dept": "cto", "amount_usd": 30, "ts": _now(), "category": "api"}
                ),
                json.dumps(
                    {
                        "dept": "product",
                        "amount_usd": 20,
                        "ts": _now(),
                        "category": "tools",
                    }
                ),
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
                        "input": 100,
                        "ts": _now(),
                    }
                ),
                json.dumps(
                    {
                        "agent": "old",
                        "model": "m2",
                        "cost": 5.0,
                        "ok": False,
                        "requests": 0,
                        "ts": (
                            datetime.now(timezone.utc) - timedelta(days=60)
                        ).isoformat(),
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return finance


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    workdir = Path(tempfile.mkdtemp(prefix="cfo-d2-", dir="/tmp/opencode"))
    finance = _seed(workdir)
    ledger = workdir / "ledger.jsonl"
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    env = {
        "SOLOCORP_FINANCE_DIR": str(finance),
        "SOLOCORP_TOKEN_LEDGER": str(ledger),
    }

    try:
        with MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.cfo_mcp"],
            cwd=ROOT,
            env=env,
            startup_timeout=60,
        ) as client:
            tools = client.request("tools/list", {})
            names = sorted(
                item.get("name", "")
                for item in tools.get("tools", [])
                if isinstance(item, dict)
            )
            check(
                "tools_advertised",
                {
                    "cfo_budget_status",
                    "cfo_spend_request",
                    "cfo_llm_cost",
                    "cfo_subscriptions",
                    "cfo_runway",
                    "cfo_monthly_report",
                }
                <= set(names),
                names,
            )

            status = _decode(client.call_tool("cfo_budget_status", {"dept": "cto"}))
            cto = (status.get("departments") or [{}])[0]
            check(
                "budget_status_numbers",
                (cto.get("budget_usd"), cto.get("spent_usd"), cto.get("remaining_usd"))
                == (100, 30, 70),
                cto,
            )

            unknown = _decode(
                client.call_tool("cfo_budget_status", {"dept": "marketing"})
            )
            check(
                "unknown_department_refused",
                unknown.get("error") == "unknown_department",
                unknown.get("error"),
            )

            approve = _decode(
                client.call_tool(
                    "cfo_spend_request",
                    {
                        "dept": "cto",
                        "amount_usd": 50,
                        "category": "api",
                        "reason": "d2",
                    },
                )
            )
            check(
                "spend_request_approves",
                approve.get("decision") == "approve"
                and approve.get("remaining_after_usd") == 20
                and approve.get("recorded") is False,
                approve.get("decision"),
            )

            veto = _decode(
                client.call_tool(
                    "cfo_spend_request",
                    {"dept": "cto", "amount_usd": 500, "category": "api"},
                )
            )
            check(
                "spend_request_vetoes",
                veto.get("decision") == "veto"
                and veto.get("veto_reason") == "budget_exceeded",
                veto.get("veto_reason"),
            )

            no_budget = _decode(
                client.call_tool(
                    "cfo_spend_request",
                    {"dept": "legal", "amount_usd": 10, "category": "api"},
                )
            )
            check(
                "zero_budget_vetoes",
                no_budget.get("veto_reason") == "no_budget_allocated",
                no_budget.get("veto_reason"),
            )

            invalid = _decode(
                client.call_tool(
                    "cfo_spend_request",
                    {"dept": "cto", "amount_usd": -1, "category": "api"},
                )
            )
            check(
                "invalid_amount_refused",
                invalid.get("error") == "invalid_amount",
                invalid.get("error"),
            )

            llm = _decode(client.call_tool("cfo_llm_cost", {"days": 30}))
            check(
                "llm_cost_window",
                llm.get("total_cost_usd") == 0.5 and llm.get("failures") == 0,
                {"cost": llm.get("total_cost_usd"), "entries": llm.get("entries")},
            )

            subs = _decode(client.call_tool("cfo_subscriptions", {}))
            check(
                "subscriptions_normalised",
                subs.get("monthly_total_usd") == 40 and subs.get("duplicates") == ["A"],
                {
                    "monthly": subs.get("monthly_total_usd"),
                    "dupes": subs.get("duplicates"),
                },
            )

            runway = _decode(client.call_tool("cfo_runway", {"months": 3}))
            check(
                "runway_computes",
                runway.get("status") == "ok" and (runway.get("runway_months") or 0) > 5,
                runway.get("runway_months"),
            )

            report = _decode(client.call_tool("cfo_monthly_report", {}))
            totals = report.get("totals") or {}
            check(
                "monthly_report_totals",
                totals.get("budget_usd") == 200 and totals.get("spent_usd") == 50,
                totals,
            )

            # missing budget is reported, not guessed
            (finance / "budget.json").rename(finance / "budget.json.hidden")
            try:
                missing = _decode(
                    client.call_tool("cfo_budget_status", {"dept": "cto"})
                )
            finally:
                (finance / "budget.json.hidden").rename(finance / "budget.json")
            check(
                "missing_budget_reported",
                missing.get("error") == "missing_data",
                missing.get("error"),
            )

    except (MCPStdioError, OSError) as exc:
        check("harness_completed", False, f"{type(exc).__name__}: {exc}")

    failed = [item for item in checks if not item["ok"]]
    report = {
        "schema_version": 1,
        "generated_at": _now(),
        "stamp": stamp,
        "repo_head": _git_head(),
        "workdir": str(workdir),
        "checks": checks,
        "check_count": len(checks),
        "failed": failed,
        "passed": not failed,
    }
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d2-cfo"
    out.mkdir(parents=True, exist_ok=True)
    body = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    (out / "eval.json").write_text(body, encoding="utf-8")
    (out / "eval.log").write_text(
        "\n".join(
            f"[{'ok' if c['ok'] else 'FAIL':4}] {c['check']}: {c['detail']}"
            for c in checks
        )
        + f"\n\nresult: {'PASS' if not failed else 'FAIL'}\n",
        encoding="utf-8",
    )

    for item in checks:
        print(f"[{'ok' if item['ok'] else 'FAIL':4}] {item['check']}")
    print(
        f"\n{len(checks) - len(failed)}/{len(checks)} checks passed · workdir={workdir}"
    )
    print(f"evidence: {out.relative_to(ROOT)}")
    print(f"result: {'PASS' if not failed else 'FAIL'}")

    if not failed and not args.keep:
        shutil.rmtree(workdir, ignore_errors=True)
    return 0 if not failed else 1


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


if __name__ == "__main__":
    raise SystemExit(main())
