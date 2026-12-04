#!/usr/bin/env python3
"""D2 harness for the Sales MCP — real stdio, temp sales files, real exit code.

No services: the MCP reads files, so the harness seeds a throwaway sales
directory (pipeline, target, activities), pins the clock with
SOLOCORP_SALES_NOW, and checks the answers against the seeded numbers.

Exit 0 only when every check passes. Evidence: bus/evidence/<date>/d2-sales/.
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
REFERENCE = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.isoformat()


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
    sales = root / "sales"
    sales.mkdir()
    (sales / "pipeline.json").write_text(
        json.dumps(
            {
                "deals": [
                    {
                        "deal_id": "D-1",
                        "account": "Acme",
                        "stage": "lead",
                        "amount_usd": 1000,
                        "owner": "sales",
                        "next_step": "",
                        "email_status": "verified",
                        "updated_at": _iso(REFERENCE),
                    },
                    {
                        "deal_id": "D-2",
                        "account": "Beta",
                        "stage": "proposal",
                        "amount_usd": 2000,
                        "owner": "sales",
                        "next_step": "send quote",
                        "email_status": "guess",
                        "updated_at": _iso(REFERENCE - timedelta(days=20)),
                    },
                    {
                        "deal_id": "D-3",
                        "account": "Gamma",
                        "stage": "won",
                        "amount_usd": 500,
                        "owner": "founder",
                        "next_step": "onboard",
                        "updated_at": _iso(REFERENCE),
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (sales / "targets.json").write_text(
        json.dumps({"monthly_target_usd": 5000}), encoding="utf-8"
    )
    (sales / "activities.jsonl").write_text("", encoding="utf-8")
    (sales / "signals.json").write_text(
        json.dumps(
            {
                "signals": [
                    {
                        "id": "no-online-booking",
                        "name": "No online booking",
                        "confirmed": False,
                    },
                    {
                        "id": "hiring-ops",
                        "name": "Hiring an ops role",
                        "confirmed": True,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    return sales


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    workdir = Path(tempfile.mkdtemp(prefix="sales-d2-", dir="/tmp/opencode"))
    sales = _seed(workdir)
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    env = {"SOLOCORP_SALES_DIR": str(sales), "SOLOCORP_SALES_NOW": _iso(REFERENCE)}

    try:
        with MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.sales_mcp"],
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
                    "sales_department_info",
                    "sales_pipeline_summary",
                    "sales_deal_health",
                    "sales_stale_deals",
                    "sales_forecast",
                    "sales_log_activity",
                    "sales_pre_send_check",
                    "sales_signals",
                }
                <= set(names),
                names,
            )

            summary = _decode(client.call_tool("sales_pipeline_summary", {}))
            check(
                "summary_numbers",
                summary.get("deals") == 3
                and summary.get("open_deals") == 2
                and summary.get("total_amount_usd") == 3500
                and summary.get("weighted_amount_usd") == 1600,
                {
                    k: summary.get(k)
                    for k in (
                        "deals",
                        "open_deals",
                        "total_amount_usd",
                        "weighted_amount_usd",
                    )
                },
            )

            health = _decode(client.call_tool("sales_deal_health", {"deal_id": "D-1"}))
            check(
                "health_flags_next_step",
                "no_next_step" in (health.get("flags") or []),
                health.get("flags"),
            )

            stale_one = _decode(
                client.call_tool("sales_deal_health", {"deal_id": "D-2"})
            )
            check(
                "health_flags_stale",
                "stale" in (stale_one.get("flags") or [])
                and stale_one.get("idle_days") == 20,
                {"flags": stale_one.get("flags"), "idle": stale_one.get("idle_days")},
            )

            stale = _decode(client.call_tool("sales_stale_deals", {"days": 14}))
            check(
                "stale_list",
                stale.get("count") == 1
                and (stale.get("deals") or [{}])[0].get("deal_id") == "D-2",
                stale.get("count"),
            )

            forecast = _decode(client.call_tool("sales_forecast", {}))
            check(
                "forecast_weighted",
                forecast.get("weighted_open_usd") == 1100
                and forecast.get("gap_usd") == 3400
                and forecast.get("coverage") == 0.22,
                {
                    k: forecast.get(k)
                    for k in ("weighted_open_usd", "gap_usd", "coverage")
                },
            )

            logged = _decode(
                client.call_tool(
                    "sales_log_activity",
                    {"deal_id": "D-2", "kind": "call", "note": "spoke to buyer"},
                )
            )
            check(
                "activity_logged",
                logged.get("logged") is True,
                logged.get("activity_id"),
            )

            after = _decode(client.call_tool("sales_stale_deals", {"days": 14}))
            check(
                "activity_resets_staleness", after.get("count") == 0, after.get("count")
            )

            invalid = _decode(
                client.call_tool(
                    "sales_log_activity", {"deal_id": "D-1", "kind": "fax", "note": "x"}
                )
            )
            check(
                "invalid_kind_refused",
                invalid.get("error") == "invalid_kind",
                invalid.get("error"),
            )

            unknown = _decode(
                client.call_tool("sales_deal_health", {"deal_id": "nope"})
            )
            check(
                "unknown_deal_refused",
                unknown.get("error") == "deal_not_found",
                unknown.get("error"),
            )

            # append-only: exactly one new line, and the first line is unchanged
            lines = (
                (sales / "activities.jsonl")
                .read_text(encoding="utf-8")
                .strip()
                .splitlines()
            )
            check(
                "activity_append_only",
                len(lines) == 1 and json.loads(lines[0])["kind"] == "call",
                len(lines),
            )

            pre_send = _decode(
                client.call_tool(
                    "sales_pre_send_check",
                    {
                        "deal_id": "D-1",
                        "subject": "Quick question",
                        "body": "Hi. unsubscribe",
                    },
                )
            )
            check(
                "pre_send_passes_clean",
                pre_send.get("ok") is True and pre_send.get("send") is False,
                {"issues": pre_send.get("issues"), "send": pre_send.get("send")},
            )

            pre_send_bad = _decode(
                client.call_tool(
                    "sales_pre_send_check",
                    {
                        "deal_id": "D-2",
                        "subject": "Hi {{first_name}}",
                        "body": "guarantee",
                    },
                )
            )
            issues = set(pre_send_bad.get("issues") or [])
            check(
                "pre_send_blocks_unverified_and_bad_copy",
                {
                    "email_verified",
                    "merge_tags_filled",
                    "no_banned_phrases",
                    "opt_out_present",
                }
                <= issues,
                sorted(issues),
            )

            signals = _decode(client.call_tool("sales_signals", {}))
            check(
                "signals_catalog",
                signals.get("count") == 2 and signals.get("confirmed_count") == 1,
                {
                    "count": signals.get("count"),
                    "confirmed": signals.get("confirmed_count"),
                },
            )

            original = (sales / "pipeline.json").read_bytes()
            (sales / "pipeline.json").unlink()
            try:
                missing = _decode(client.call_tool("sales_pipeline_summary", {}))
            finally:
                (sales / "pipeline.json").write_bytes(original)
            check(
                "missing_pipeline_reported",
                missing.get("error") == "missing_data",
                missing.get("error"),
            )

            document = json.loads(original)
            document["deals"][0]["stage"] = "maybe"
            (sales / "pipeline.json").write_text(json.dumps(document), encoding="utf-8")
            try:
                invalid_stage = _decode(client.call_tool("sales_pipeline_summary", {}))
            finally:
                (sales / "pipeline.json").write_bytes(original)
            check(
                "invalid_stage_refused",
                invalid_stage.get("error") == "invalid_stage",
                invalid_stage.get("error"),
            )

    except (MCPStdioError, OSError) as exc:
        check("harness_completed", False, f"{type(exc).__name__}: {exc}")

    failed = [item for item in checks if not item["ok"]]
    report = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stamp": stamp,
        "repo_head": _git_head(),
        "workdir": str(workdir),
        "checks": checks,
        "check_count": len(checks),
        "failed": failed,
        "passed": not failed,
    }
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d2-sales"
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
