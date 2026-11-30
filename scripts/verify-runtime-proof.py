#!/usr/bin/env python3
"""Runtime proof for the two 2026-11-30 gaps.

1. **Departments** — every profile under ``profiles/`` must answer at runtime
   through ``axis_mcp.departments.department_mcp`` (identity + status), not
   just exist as a file.
2. **CTO MCP** — the server must record tool calls, run a real pytest suite,
   write evidence with a matching sha256, and persist a pipeline definition.

The script talks to both servers over real MCP stdio (same transport the app
uses), then writes one evidence file under ``bus/evidence/``. It exits 1 if any
check fails — "could not verify" is never reported as "fine" (rules/06 §7).

Usage::

    python scripts/verify-runtime-proof.py              # both sections
    python scripts/verify-runtime-proof.py --departments
    python scripts/verify-runtime-proof.py --cto
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402
from axis_mcp.departments.profile_data import list_departments  # noqa: E402

PYTHON = sys.executable
EVIDENCE_DIR = ROOT / "bus" / "evidence"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode(value: Any) -> Any:
    """Unwrap FastMCP's ``{"result": "<json string>"}`` envelope.

    Tools that return a JSON string arrive as text content (and, on newer
    SDKs, also as ``structuredContent: {"result": "<string>"}``). Tools that
    return an object arrive directly. Accept both so the verifier measures the
    payload, not the envelope.
    """

    if isinstance(value, dict) and set(value) == {"result"} and isinstance(
        value["result"], str
    ):
        value = value["result"]
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _departments() -> dict[str, Any]:
    """Ask the generic server about every profile department."""

    departments = list_departments()
    results: list[dict[str, Any]] = []
    started = time.perf_counter()
    with MCPStdioClient(
        [PYTHON, "-m", "axis_mcp.departments.department_mcp"],
        cwd=ROOT,
        startup_timeout=45,
    ) as client:
        tools = client.request("tools/list", {})
        tool_names = sorted(
            item.get("name", "")
            for item in tools.get("tools", [])
            if isinstance(item, dict)
        )
        for entry in departments:
            dept_id = entry["id"]
            record: dict[str, Any] = {"id": dept_id, "head": entry["head"]}
            try:
                info = _decode(client.call_tool("department_info", {"dept": dept_id}))
                status = _decode(
                    client.call_tool("department_status", {"dept": dept_id})
                )
                ok = (
                    isinstance(info, dict)
                    and info.get("status") == "ok"
                    and bool(info.get("head"))
                    and isinstance(status, dict)
                    and status.get("status") == "ok"
                )
                record.update(
                    {
                        "ok": ok,
                        "specialists": info.get("specialist_count")
                        if isinstance(info, dict)
                        else None,
                        "runtime_state": status.get("runtime_state")
                        if isinstance(status, dict)
                        else None,
                        "module": status.get("module")
                        if isinstance(status, dict)
                        else None,
                    }
                )
            except (MCPStdioError, KeyError, TypeError) as exc:
                record.update({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
            results.append(record)

    elapsed = round((time.perf_counter() - started) * 1000, 1)
    failed = [r for r in results if not r.get("ok")]
    return {
        "section": "departments",
        "command": [PYTHON, "-m", "axis_mcp.departments.department_mcp"],
        "tools": tool_names,
        "total": len(results),
        "ok_count": len(results) - len(failed),
        "failed": failed,
        "duration_ms": elapsed,
        "passed": not failed,
        "departments": results,
    }


def _cto() -> dict[str, Any]:
    """Exercise every CTO tool that matters and read the recorded rows back."""

    project_id = "runtime-proof"
    pipeline_id = "runtime-proof-pipeline"
    artifact_rel = "README.md"
    checks: list[dict[str, Any]] = []
    started = time.perf_counter()

    def check(name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    with MCPStdioClient(
        [PYTHON, "-m", "axis_mcp.cto.server"],
        cwd=ROOT,
        startup_timeout=90,
    ) as client:
        tools = client.request("tools/list", {})
        tool_names = sorted(
            item.get("name", "")
            for item in tools.get("tools", [])
            if isinstance(item, dict)
        )
        check(
            "tools_advertised",
            {"qa_run_test", "qa_record_evidence", "architect_pipeline_define"}
            <= set(tool_names),
            tool_names,
        )

        health_before = client.call_tool("unified_technical_health", {})
        check(
            "db_connected",
            health_before.get("database") == "connected",
            health_before.get("database"),
        )
        check(
            "cache_active",
            health_before.get("cache") == "active",
            health_before.get("cache"),
        )
        before_calls = int(health_before.get("usage", {}).get("tool_calls", 0))

        defined = client.call_tool(
            "architect_pipeline_define",
            {
                "pipeline_id": pipeline_id,
                "phase_sequence": ["architect", "engineering", "qa"],
            },
        )
        check(
            "pipeline_define", defined.get("persisted") is True, defined.get("storage")
        )
        readback = client.call_tool(
            "architect_pipeline_get", {"pipeline_id": pipeline_id}
        )
        check(
            "pipeline_readback",
            readback.get("phases") == ["architect", "engineering", "qa"],
            readback.get("phases"),
        )

        artifact = client.call_tool(
            "engineering_register_artifact",
            {"project_id": project_id, "artifact_path": artifact_rel},
        )
        expected_sha = hashlib.sha256((ROOT / artifact_rel).read_bytes()).hexdigest()
        check(
            "artifact_hashed",
            artifact.get("sha256") == expected_sha,
            {"path": artifact_rel, "sha256": artifact.get("sha256")},
        )

        ran = client.call_tool(
            "qa_run_test", {"suite_id": "smoke", "project_id": project_id}
        )
        check("qa_ran_pytest", ran.get("implemented") is True, ran.get("command"))
        check("qa_exit_code_0", ran.get("exit_code") == 0, ran.get("exit_code"))
        check("qa_result_passed", ran.get("result") == "passed", ran.get("result"))

        evidence_path = ROOT / str(ran.get("evidence_path", ""))
        on_disk = evidence_path.is_file()
        digest_match = False
        if on_disk:
            digest_match = hashlib.sha256(
                evidence_path.read_bytes()
            ).hexdigest() == ran.get("sha256")
        check("qa_evidence_on_disk", on_disk, str(evidence_path))
        check("qa_evidence_hash", digest_match, ran.get("sha256"))

        recorded = client.call_tool(
            "qa_record_evidence",
            {
                "task_id": "runtime-proof-record",
                "suite_id": "smoke",
                "status": "passed",
                "note": "written by scripts/verify-runtime-proof.py",
            },
        )
        check(
            "qa_record_evidence",
            bool(recorded.get("recorded_at")),
            recorded.get("recorded_at"),
        )

        status = client.call_tool("unified_pipeline_status", {"project_id": project_id})
        check(
            "pipeline_status_artifacts",
            status.get("artifacts", {}).get("count", 0) >= 1,
            status.get("artifacts", {}).get("count"),
        )

        health_after = client.call_tool("unified_technical_health", {})
        after_calls = int(health_after.get("usage", {}).get("tool_calls", 0))
        check(
            "tool_calls_recorded",
            after_calls > before_calls,
            [before_calls, after_calls],
        )
        check(
            "qa_rows_recorded",
            int(health_after.get("usage", {}).get("qa_evidence", 0)) >= 2,
            health_after.get("usage", {}).get("qa_evidence"),
        )

    failed = [c for c in checks if not c["ok"]]
    return {
        "section": "cto",
        "command": [PYTHON, "-m", "axis_mcp.cto.server"],
        "tools": tool_names,
        "checks": checks,
        "check_count": len(checks),
        "failed": failed,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "passed": not failed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--departments", action="store_true", help="verify departments only"
    )
    parser.add_argument("--cto", action="store_true", help="verify the CTO MCP only")
    parser.add_argument("--quiet", action="store_true", help="do not print the table")
    args = parser.parse_args()

    run_departments = args.departments or not (args.departments or args.cto)
    run_cto = args.cto or not (args.departments or args.cto)

    report: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": _now(),
        "repo_head": _git_head(),
        "sections": [],
    }

    if run_departments:
        report["sections"].append(_departments())
    if run_cto:
        report["sections"].append(_cto())

    report["passed"] = all(section["passed"] for section in report["sections"])

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    evidence_path = EVIDENCE_DIR / f"runtime-proof-{stamp}.json"
    body = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    evidence_path.write_bytes(body.encode("utf-8"))
    report["evidence_path"] = str(evidence_path.relative_to(ROOT))
    report["evidence_sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()

    if not args.quiet:
        for section in report["sections"]:
            if section["section"] == "departments":
                print(
                    f"departments: {section['ok_count']}/{section['total']} answered "
                    f"in {section['duration_ms']:.0f}ms"
                )
                for row in section["departments"]:
                    mark = "ok" if row.get("ok") else "FAIL"
                    print(
                        f"  [{mark:4}] {row['id']:20} {row.get('runtime_state') or '-':18} "
                        f"{row.get('head') or '-'}"
                    )
            else:
                print(
                    f"cto: {section['check_count'] - len(section['failed'])}/"
                    f"{section['check_count']} checks passed in {section['duration_ms']:.0f}ms"
                )
                for row in section["checks"]:
                    mark = "ok" if row["ok"] else "FAIL"
                    print(f"  [{mark:4}] {row['check']}")
        print(f"\nevidence: {report['evidence_path']}")
        print(f"sha256:   {report['evidence_sha256']}")
        print(f"result:   {'PASS' if report['passed'] else 'FAIL'}")

    return 0 if report["passed"] else 1


def _git_head() -> str:
    import subprocess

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
