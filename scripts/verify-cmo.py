#!/usr/bin/env python3
"""D2 harness for the CMO MCP — real stdio, temp marketing files, real exit code.

No services: the MCP reads the marketing contract, so the harness seeds a
throwaway directory (brand, metrics, briefs, experiments), pins the clock, and
checks direction/brief behaviour including the required negative cases.

Exit 0 only when every check passes. Evidence: bus/evidence/<date>/d2-cmo/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = sys.executable
REFERENCE = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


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
    marketing = root / "marketing"
    (marketing / "briefs").mkdir(parents=True)
    (marketing / "brand.json").write_text(
        json.dumps(
            {
                "name": "SoloCorp OS",
                "positioning": "AI-run organization",
                "value_props": ["one CEO, many departments"],
                "voice": {"attributes": ["clear", "direct"], "avoid": ["hype"]},
                "links": [],
            }
        ),
        encoding="utf-8",
    )
    (marketing / "metrics.json").write_text(
        json.dumps(
            {
                "channels": [
                    {
                        "name": "seo",
                        "reach": 1000,
                        "engagement": 50,
                        "leads": 10,
                        "spend_usd": 0,
                        "revenue_usd": 0,
                    },
                    {
                        "name": "paid",
                        "reach": 2000,
                        "engagement": 100,
                        "leads": 20,
                        "spend_usd": 100,
                        "revenue_usd": 300,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (marketing / "experiments.jsonl").write_text("", encoding="utf-8")
    return marketing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    workdir = Path(tempfile.mkdtemp(prefix="cmo-d2-", dir="/tmp/opencode"))
    marketing = _seed(workdir)
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    env = {
        "SOLOCORP_MARKETING_DIR": str(marketing),
        "SOLOCORP_MARKETING_NOW": REFERENCE.isoformat(),
    }

    try:
        with MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.cmo_mcp"],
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
                    "cmo_department_info",
                    "cmo_brand_guide",
                    "cmo_content_brief",
                    "cmo_campaign_plan",
                    "cmo_channel_health",
                    "cmo_seo_checklist",
                    "cmo_experiment_log",
                }
                <= set(names),
                names,
            )

            info = _decode(client.call_tool("cmo_department_info", {}))
            check(
                "eight_specialists",
                len(info.get("specialists") or []) == 8
                and any(
                    s.get("id") == "audience-insight"
                    for s in info.get("specialists", [])
                ),
                len(info.get("specialists") or []),
            )

            brand = _decode(client.call_tool("cmo_brand_guide", {}))
            check(
                "brand_configured",
                brand.get("configured") is True,
                brand.get("positioning"),
            )

            brief = _decode(
                client.call_tool(
                    "cmo_content_brief",
                    {
                        "objective": "Launch teaser",
                        "audience": "solo devs",
                        "format": "clip",
                        "state": "knows the pain",
                        "resistance": "price",
                        "proof": "3-minute demo",
                        "angle": "one person, many departments",
                    },
                )
            )
            path = Path(str(brief.get("path", "")))
            if not path.is_absolute():
                path = ROOT / path
            ok_file = path.is_file()
            ok_hash = ok_file and hashlib.sha256(
                path.read_bytes()
            ).hexdigest() == brief.get("sha256")
            check(
                "brief_written",
                brief.get("status") == "ok" and ok_file and ok_hash,
                {"path": str(path), "sha": ok_hash},
            )

            missing = _decode(
                client.call_tool(
                    "cmo_content_brief",
                    {
                        "objective": "X",
                        "audience": "Y",
                        "format": "clip",
                        "state": "",
                        "resistance": "r",
                        "proof": "p",
                        "angle": "a",
                    },
                )
            )
            check(
                "missing_insight_refused",
                missing.get("error") == "missing_insight"
                and missing.get("missing") == ["state"],
                missing.get("missing"),
            )

            bad_format = _decode(
                client.call_tool(
                    "cmo_content_brief",
                    {
                        "objective": "X",
                        "audience": "Y",
                        "format": "billboard",
                        "state": "s",
                        "resistance": "r",
                        "proof": "p",
                        "angle": "a",
                    },
                )
            )
            check(
                "invalid_format_refused",
                bad_format.get("error") == "invalid_format",
                bad_format.get("error"),
            )

            plan = _decode(
                client.call_tool(
                    "cmo_campaign_plan",
                    {
                        "goal": "launch",
                        "audience": "solo devs",
                        "channels": "seo, paid",
                    },
                )
            )
            check(
                "campaign_plan_channels",
                [c.get("name") for c in plan.get("channels") or []] == ["seo", "paid"]
                and "CFO" in str(plan.get("budget_request", "")),
                [c.get("name") for c in plan.get("channels") or []],
            )

            health = _decode(client.call_tool("cmo_channel_health", {}))
            paid = next(
                (c for c in health.get("channels") or [] if c.get("name") == "paid"), {}
            )
            check(
                "channel_ratios",
                paid.get("cost_per_lead_usd") == 5.0
                and paid.get("roi") == 2.0
                and health.get("totals", {}).get("leads") == 30,
                {"cpl": paid.get("cost_per_lead_usd"), "roi": paid.get("roi")},
            )

            seo = _decode(client.call_tool("cmo_seo_checklist", {}))
            check(
                "seo_sections",
                set((seo.get("sections") or {}).keys())
                == {"technical", "content", "links", "cannibalization"},
                list((seo.get("sections") or {}).keys()),
            )

            logged = _decode(
                client.call_tool(
                    "cmo_experiment_log",
                    {
                        "hypothesis": "shorter hook wins",
                        "metric": "CTR",
                        "result": "+12%",
                        "decision": "adopt",
                    },
                )
            )
            lines = (
                (marketing / "experiments.jsonl")
                .read_text(encoding="utf-8")
                .strip()
                .splitlines()
            )
            check(
                "experiment_appended",
                logged.get("logged") is True and len(lines) == 1,
                len(lines),
            )

            bad_decision = _decode(
                client.call_tool(
                    "cmo_experiment_log",
                    {
                        "hypothesis": "h",
                        "metric": "m",
                        "result": "r",
                        "decision": "maybe",
                    },
                )
            )
            check(
                "invalid_decision_refused",
                bad_decision.get("error") == "invalid_decision",
                bad_decision.get("error"),
            )

            original = (marketing / "brand.json").read_bytes()
            (marketing / "brand.json").unlink()
            try:
                missing_brand = _decode(client.call_tool("cmo_brand_guide", {}))
            finally:
                (marketing / "brand.json").write_bytes(original)
            check(
                "missing_brand_reported",
                missing_brand.get("error") == "missing_data",
                missing_brand.get("error"),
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
    out = ROOT / "bus" / "evidence" / day / "d2-cmo"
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
