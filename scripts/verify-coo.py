#!/usr/bin/env python3
"""D2 harness for the COO MCP — real busd, real stdio, real exit code.

What D2 asks: a tool that "really calls tools" and finishes with an exit code a
checker can trust. This harness starts a **throwaway busd** (temp database, temp
bus root), drives ``axis_mcp.coo`` over MCP stdio, and asserts the contract:

* policy exposes exactly the operational set in config/departments.json,
* a valid handoff is delivered to the recipient's channel and the ledger,
* planned departments, self-handoffs and empty work items are refused,
* ack works once (a second ack is a conflict),
* an overdue handoff appears in the SLA report and can be escalated,
* the daily digest reflects what actually happened.

Exit 0 only when every check passes. Evidence goes to
``bus/evidence/<date>/d2-coo/``.

Run::

    PYTHONPATH=. .venv/bin/python3 scripts/verify-coo.py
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
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = sys.executable
from solocorp_secrets import admin_key

ADMIN_KEY = os.environ.get("SOLOCORP_API_KEY") or admin_key()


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep", action="store_true", help="keep the temp bus root for inspection"
    )
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    workdir = Path(tempfile.mkdtemp(prefix="coo-d2-", dir="/tmp/opencode"))
    db_path = workdir / "bus.db"
    bus_root = workdir / "central_bus"
    bus_root.mkdir(parents=True)
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"

    busd_log = open(workdir / "busd.log", "wb")  # noqa: SIM115 — closed in finally
    env = os.environ.copy()
    env.update(
        CENTRAL_BUS_DB_PATH=str(db_path),
        SOLOCORP_BUS_ROOT=str(bus_root),
        SOLOCORP_API_KEY=ADMIN_KEY,
    )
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

    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    mcp_env = {
        "SOLOCORP_BUS_URL": base_url,
        "SOLOCORP_API_KEY": ADMIN_KEY,
    }

    try:
        if not _wait_for_bus(base_url):
            check("busd_started", False, f"see {workdir / 'busd.log'}")
            raise RuntimeError("busd did not become healthy")

        with MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.coo"], cwd=ROOT, env=mcp_env, startup_timeout=60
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
                    "coo_bus_policy",
                    "coo_daily_digest",
                    "coo_dispatch_handoff",
                    "coo_inbox",
                    "coo_ack",
                    "coo_sla_report",
                    "coo_escalate",
                }
                <= set(names),
                names,
            )

            policy = _decode(client.call_tool("coo_bus_policy", {}))
            operational = set(policy.get("operational_departments", []))
            expected_operational = {
                entry["id"]
                for entry in json.loads(
                    (ROOT / "config" / "departments.json").read_text(encoding="utf-8")
                )["operational"]
            }
            check(
                "policy_operational_set",
                policy.get("contract") == "handoff/1"
                and operational == expected_operational,
                {"actual": sorted(operational), "expected": sorted(expected_operational)},
            )

            sent = _decode(
                client.call_tool(
                    "coo_dispatch_handoff",
                    {
                        "from_dept": "cto",
                        "to_dept": "product",
                        "work_item": "PRD-D2",
                        "artifacts": ["docs/plans/COO-BUS-DESIGN-v0.1.md"],
                        "priority": "P1",
                    },
                )
            )
            handoff = sent.get("handoff") or {}
            envelope_path = Path(str(handoff.get("envelope_path", "")))
            if not envelope_path.is_absolute():
                envelope_path = ROOT / envelope_path
            check(
                "dispatch_delivers",
                sent.get("status") == "ok"
                and handoff.get("status") == "pending"
                and envelope_path.is_file(),
                {"id": handoff.get("id"), "envelope": str(envelope_path)},
            )
            handoff_id = str(handoff.get("id", ""))

            rejected = _decode(
                client.call_tool(
                    "coo_dispatch_handoff",
                    {
                        "from_dept": "cto",
                        "to_dept": "cfo",
                        "work_item": "x",
                        "artifacts": ["a.md"],
                    },
                )
            )
            check(
                "planned_department_refused",
                rejected.get("http_status") == 422
                and (rejected.get("error") or {}).get("code") == "NOT_OPERATIONAL",
                rejected,
            )

            self_ho = _decode(
                client.call_tool(
                    "coo_dispatch_handoff",
                    {
                        "from_dept": "cto",
                        "to_dept": "cto",
                        "work_item": "x",
                        "artifacts": ["a.md"],
                    },
                )
            )
            check(
                "self_handoff_refused",
                (self_ho.get("error") or {}).get("code") == "SELF_HANDOFF",
                self_ho,
            )

            empty = _decode(
                client.call_tool(
                    "coo_dispatch_handoff",
                    {
                        "from_dept": "cto",
                        "to_dept": "legal",
                        "work_item": "  ",
                        "artifacts": ["a.md"],
                    },
                )
            )
            check(
                "missing_work_item_refused",
                (empty.get("error") or {}).get("code") == "MISSING_WORK_ITEM",
                empty,
            )

            inbox = _decode(client.call_tool("coo_inbox", {"dept": "product"}))
            check(
                "inbox_sees_the_handoff",
                inbox.get("count") == 1
                and (inbox.get("handoffs") or [{}])[0].get("id") == handoff_id,
                inbox.get("count"),
            )

            acked = _decode(
                client.call_tool(
                    "coo_ack", {"handoff_id": handoff_id, "status": "accepted"}
                )
            )
            check(
                "ack_accepts_once",
                acked.get("status") == "ok"
                and (acked.get("handoff") or {}).get("status") == "accepted",
                acked.get("handoff", {}).get("status"),
            )

            again = _decode(
                client.call_tool(
                    "coo_ack", {"handoff_id": handoff_id, "status": "done"}
                )
            )
            check(
                "double_ack_conflicts",
                again.get("http_status") == 409
                and (again.get("error") or {}).get("code") == "ALREADY_ACKNOWLEDGED",
                again.get("http_status"),
            )

            overdue = _decode(
                client.call_tool(
                    "coo_dispatch_handoff",
                    {
                        "from_dept": "cto",
                        "to_dept": "legal",
                        "work_item": "OVERDUE-D2",
                        "deadline": "2020-01-01T00:00:00+00:00",
                    },
                )
            )
            overdue_id = str((overdue.get("handoff") or {}).get("id", ""))

            sla = _decode(client.call_tool("coo_sla_report", {}))
            check(
                "sla_marks_overdue",
                sla.get("overdue") == 1 and sla.get("pending") == 1,
                {"pending": sla.get("pending"), "overdue": sla.get("overdue")},
            )

            escalated = _decode(
                client.call_tool(
                    "coo_escalate",
                    {
                        "handoff_id": overdue_id,
                        "reason": "no ack",
                        "severity": "critical",
                    },
                )
            )
            check(
                "escalation_recorded",
                escalated.get("status") == "ok"
                and (escalated.get("escalation") or {}).get("status") == "open",
                escalated.get("escalation", {}).get("escalation_id"),
            )

            digest = _decode(client.call_tool("coo_daily_digest", {}))
            check(
                "digest_reflects_reality",
                digest.get("status") == "ok"
                and digest.get("handoffs", {}).get("pending") == 1
                and digest.get("handoffs", {}).get("overdue") == 1
                and digest.get("needs_attention") is True,
                digest.get("handoffs"),
            )

        check("busd_still_healthy", _wait_for_bus(base_url, timeout=5), base_url)

    except (MCPStdioError, RuntimeError) as exc:
        check("harness_completed", False, f"{type(exc).__name__}: {exc}")
    finally:
        busd.terminate()
        try:
            busd.wait(timeout=10)
        except subprocess.TimeoutExpired:
            busd.kill()
            busd.wait(timeout=5)
        busd_log.close()

    failed = [item for item in checks if not item["ok"]]
    report = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stamp": stamp,
        "repo_head": _git_head(),
        "bus_url": base_url,
        "workdir": str(workdir),
        "checks": checks,
        "check_count": len(checks),
        "failed": failed,
        "passed": not failed,
        "duration_seconds": None,
    }

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d2-coo"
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
        import shutil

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
