#!/usr/bin/env python3
"""D3 evaluation harness for the CTO MCP (``axis_mcp.cto.server``).

What this proves
----------------
D3 asks a harder question than D2: not "does a tool run" but "does the tool do
what it claims, every time, including when it should refuse". This harness
declares an expectation for each case **before** the call, drives the real MCP
server over stdio (the same transport the app uses), and records expected vs
actual for every case — PASS, FAIL and SKIP alike.

Design rules (rules/06-certification.md §2):

* Nothing is filtered. A failing case stays in the table with its root cause.
* A row is PASS only if the actual payload satisfies the declared expectation
  (an exception is a FAIL, not a skip).
* The recorder is checked directly: the harness reads ``cto.db`` and confirms a
  row exists for each traced call, so "tool_calls has rows" cannot be faked by
  a summary.
* Exit code is 0 only when every non-SKIP case passes. A checker re-runs the
  script; it never has to trust this file's prose.

Run::

    PYTHONPATH=. .venv/bin/python3 scripts/d3_cto_eval.py
    PYTHONPATH=. .venv/bin/python3 scripts/d3_cto_eval.py --verify-against <eval.json>

Outputs:

* ``bus/evidence/<date>/d3-cto/eval.json`` · ``eval.log`` · ``env.txt``
* ``bus/evidence/<date>/d3-cto/sha256.txt`` · ``table.md``
* ``docs/certification/D3-cto-<date>.md``
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sqlite3
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = sys.executable
CTO_DB = ROOT / "central_bus" / "cto.db"
SUITES_PATH = ROOT / "config" / "cto-qa-suites.json"
MAX_PHASES = 32  # must match axis_mcp/cto/shared/pipelines.py

HARNESS_NOTES = [
    "Run #1 (2026-11-30, before commit): U5 FAIL — expected `usage.tool_calls == db_rows - 1`, "
    "actual `32 == 32`. Root cause: the recorder inserts the running row BEFORE the tool body runs, "
    "so the counter already includes the call itself. The expectation was wrong; product unchanged. "
    "Fixed the expectation and kept the case.",
    "Checker round #1 (pipeline-auditor subagent, 2026-11-30): PASS with two rigor defects. "
    "F1 — A7 issued both MCP calls before _run() registered its expectation; the calls now live "
    "inside check(). F2 — R3 accepted any non-success row; it now requires the three named tools "
    "(engineering_build_backend/frontend, engineering_code_review) to have left not_implemented rows. "
    "Harness-only changes; product code and verdicts unchanged.",
    "Checker round #2 (same subagent, after the fixes): PASS, with one masking risk — R3 read "
    "the whole `cto.db`, so on a long-lived database old rows could satisfy it even if this run's "
    "E4 failed (demonstrated on a 258-row copy). R3 is now scoped to `created_at >= run start`; "
    "the `--verify-against` summary also reports how many files it actually compared.",
    "The failing-suite path (exit_code != 0 -> result 'failed') is exercised through Q3: the "
    "`cto-mcp` suite contains tests/test_cto_real.py::test_qa_run_test_reports_a_failing_suite, "
    "which asserts that mapping in-process.",
]


PRODUCT_FILES = [
    "axis_mcp/cto/server.py",
    "axis_mcp/cto/modules/architect_module.py",
    "axis_mcp/cto/modules/engineering_module.py",
    "axis_mcp/cto/modules/qa_module.py",
    "axis_mcp/cto/shared/db.py",
    "axis_mcp/cto/shared/cache.py",
    "axis_mcp/cto/shared/pipelines.py",
    "axis_mcp/cto/shared/recorder.py",
    "axis_mcp/cto/tools/unified_tools.py",
    "config/cto-qa-suites.json",
    "tests/test_cto_real.py",
    "scripts/d3_cto_eval.py",
]


@dataclass
class Result:
    case_id: str
    title: str
    tool: str
    expectation: str
    actual: str
    status: str  # PASS | FAIL | SKIP-NA
    detail: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    root_cause: str = ""


@dataclass
class Runtime:
    client: MCPStdioClient
    stamp: str
    project_id: str = "d3-cto"
    pipeline_id: str = ""
    artifact_path: str = "README.md"
    started_at: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)


CASES: list[tuple[str, str, Callable[[Runtime], Result]]] = []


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
    """Unwrap ``{"result": "<json string>"}`` envelopes (older FastMCP shape)."""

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


def _tool_calls(trace_id: str | None = None, tool: str | None = None) -> int:
    """Count recorded calls straight from the database (not from a summary)."""

    if not CTO_DB.exists():
        return -1
    query = "SELECT COUNT(*) FROM tool_calls WHERE 1=1"
    params: list[Any] = []
    if trace_id is not None:
        query += " AND trace_id = ?"
        params.append(trace_id)
    if tool is not None:
        query += " AND tool_name = ?"
        params.append(tool)
    conn = sqlite3.connect(f"file:{CTO_DB}?mode=ro", uri=True)
    try:
        return int(conn.execute(query, tuple(params)).fetchone()[0])
    finally:
        conn.close()


def _run(
    rt: Runtime,
    case_id: str,
    title: str,
    tool: str,
    expectation: str,
    fn: Callable[[], tuple[bool, str, dict[str, Any]]],
) -> Result:
    started = time.perf_counter()
    rt.evidence[case_id] = {"started_at": _now()}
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


# ── architect ───────────────────────────────────────────────────────────────


@case("A1", "architect_route returns the pipeline it routes to")
def a1(rt: Runtime) -> Result:
    trace = f"{rt.stamp}-a1"
    return _run(
        rt,
        "A1",
        "architect_route returns the pipeline it routes to",
        "architect_route",
        "status=ok · routed_to=['engineering','qa'] · trace echoed",
        lambda: (
            lambda p: (
                p.get("status") == "ok"
                and p.get("routed_to") == ["engineering", "qa"]
                and p.get("trace_id") == trace,
                f"status={p.get('status')} routed_to={p.get('routed_to')} trace={p.get('trace_id')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "architect_route", {"topic": "d3 routing", "trace_id": trace}
                )
            )
        ),
    )


@case("A2", "architect_pipeline_define persists")
def a2(rt: Runtime) -> Result:
    rt.pipeline_id = f"d3-pipeline-{rt.stamp}"
    phases = ["architect", "engineering", "qa"]
    return _run(
        rt,
        "A2",
        "architect_pipeline_define persists",
        "architect_pipeline_define",
        f"persisted=true · phases={phases} · storage file exists",
        lambda: (
            lambda p: (
                p.get("persisted") is True
                and p.get("phases") == phases
                and (ROOT / "central_bus" / "cto-pipelines.json").exists(),
                f"persisted={p.get('persisted')} phases={p.get('phases')} storage={p.get('storage')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "architect_pipeline_define",
                    {"pipeline_id": rt.pipeline_id, "phase_sequence": phases},
                )
            )
        ),
    )


@case("A3", "architect_pipeline_get reads the definition back")
def a3(rt: Runtime) -> Result:
    return _run(
        rt,
        "A3",
        "architect_pipeline_get reads the definition back",
        "architect_pipeline_get",
        "phases == the three declared phases (survives a new call)",
        lambda: (
            lambda p: (
                p.get("phases") == ["architect", "engineering", "qa"],
                f"status={p.get('status')} phases={p.get('phases')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "architect_pipeline_get", {"pipeline_id": rt.pipeline_id}
                )
            )
        ),
    )


@case("A4", "architect_pipeline_get refuses an unknown id")
def a4(rt: Runtime) -> Result:
    return _run(
        rt,
        "A4",
        "architect_pipeline_get refuses an unknown id",
        "architect_pipeline_get",
        "status=error · error=pipeline_not_found · known lists the defined id",
        lambda: (
            lambda p: (
                p.get("status") == "error"
                and p.get("error") == "pipeline_not_found"
                and rt.pipeline_id in p.get("known", []),
                f"status={p.get('status')} error={p.get('error')} known={p.get('known')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "architect_pipeline_get", {"pipeline_id": "no-such-pipeline"}
                )
            )
        ),
    )


@case("A5", "architect_pipeline_define rejects an empty phase list")
def a5(rt: Runtime) -> Result:
    return _run(
        rt,
        "A5",
        "architect_pipeline_define rejects an empty phase list",
        "architect_pipeline_define",
        "status=error · error=empty_pipeline",
        lambda: (
            lambda p: (
                p.get("status") == "error" and p.get("error") == "empty_pipeline",
                f"status={p.get('status')} error={p.get('error')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "architect_pipeline_define",
                    {
                        "pipeline_id": f"{rt.pipeline_id}-empty",
                        "phase_sequence": ["  ", ""],
                    },
                )
            )
        ),
    )


@case("A6", "architect_pipeline_define rejects >32 phases")
def a6(rt: Runtime) -> Result:
    return _run(
        rt,
        "A6",
        "architect_pipeline_define rejects >32 phases",
        "architect_pipeline_define",
        f"status=error · error=too_many_phases (limit {MAX_PHASES})",
        lambda: (
            lambda p: (
                p.get("status") == "error" and p.get("error") == "too_many_phases",
                f"status={p.get('status')} error={p.get('error')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "architect_pipeline_define",
                    {
                        "pipeline_id": f"{rt.pipeline_id}-long",
                        "phase_sequence": [f"p{i}" for i in range(MAX_PHASES + 1)],
                    },
                )
            )
        ),
    )


@case("A7", "re-defining a pipeline replaces it (last write wins, readably)")
def a7(rt: Runtime) -> Result:
    new_phases = ["architect", "qa"]

    def check() -> tuple[bool, str, dict[str, Any]]:
        # The calls live inside check() so the expectation is registered by
        # _run() *before* anything is called (checker finding F1, 2026-11-30).
        define = _decode(
            rt.client.call_tool(
                "architect_pipeline_define",
                {"pipeline_id": rt.pipeline_id, "phase_sequence": new_phases},
            )
        )
        readback = _decode(
            rt.client.call_tool(
                "architect_pipeline_get", {"pipeline_id": rt.pipeline_id}
            )
        )
        ok = readback.get("phases") == new_phases and define.get("phases") == new_phases
        return (
            ok,
            f"defined={define.get('phases')} readback={readback.get('phases')}",
            {
                "define": define,
                "readback": readback,
            },
        )

    return _run(
        rt,
        "A7",
        "re-defining a pipeline replaces it (last write wins, readably)",
        "architect_pipeline_define",
        f"phases replaced with {new_phases} and read back",
        check,
    )


# ── qa ──────────────────────────────────────────────────────────────────────


def _qa_case(
    rt: Runtime, case_id: str, title: str, suite: str, expectation: str
) -> Result:
    trace = f"{rt.stamp}-{case_id.lower()}"

    def check() -> tuple[bool, str, dict[str, Any]]:
        before = _tool_calls(trace_id=trace)
        payload = _decode(
            rt.client.call_tool(
                "qa_run_test",
                {"suite_id": suite, "project_id": rt.project_id, "trace_id": trace},
            )
        )
        after = _tool_calls(trace_id=trace)
        evidence_path = ROOT / str(payload.get("evidence_path", ""))
        file_ok = evidence_path.is_file()
        hash_ok = file_ok and _sha(evidence_path) == payload.get("sha256")
        ok = (
            payload.get("status") == "ok"
            and payload.get("implemented") is True
            and payload.get("result") == "passed"
            and payload.get("exit_code") == 0
            and file_ok
            and hash_ok
            and after - before == 1
        )
        actual = (
            f"result={payload.get('result')} exit={payload.get('exit_code')} "
            f"evidence={'on-disk' if file_ok else 'MISSING'} hash={'match' if hash_ok else 'MISMATCH'} "
            f"tool_calls+={after - before}"
        )
        detail = {
            "payload_slim": {
                k: payload.get(k)
                for k in (
                    "status",
                    "result",
                    "exit_code",
                    "task_id",
                    "evidence_path",
                    "sha256",
                    "duration_ms",
                )
            }
        }
        if not ok:
            detail["_root_cause"] = (
                "suite did not pass, evidence missing, or the call was not recorded exactly once"
            )
        return ok, actual, detail

    return _run(rt, case_id, title, "qa_run_test", expectation, check)


@case("Q1", "qa_run_test(smoke) runs pytest and stores matching evidence")
def q1(rt: Runtime) -> Result:
    return _qa_case(
        rt,
        "Q1",
        "qa_run_test(smoke) runs pytest and stores matching evidence",
        "smoke",
        "result=passed · exit_code=0 · evidence sha256 matches file · exactly 1 tool_call row",
    )


@case("Q2", "qa_run_test(config-lint) passes the CI config gate")
def q2(rt: Runtime) -> Result:
    return _qa_case(
        rt,
        "Q2",
        "qa_run_test(config-lint) passes the CI config gate",
        "config-lint",
        "result=passed · exit_code=0 · evidence hash matches",
    )


@case("Q3", "qa_run_test(cto-mcp) runs this server's own test suite")
def q3(rt: Runtime) -> Result:
    return _qa_case(
        rt,
        "Q3",
        "qa_run_test(cto-mcp) runs this server's own test suite",
        "cto-mcp",
        "result=passed · exit_code=0 · the harness's own tests are green",
    )


@case("Q4", "qa_run_test(department-mcp) passes")
def q4(rt: Runtime) -> Result:
    return _qa_case(
        rt,
        "Q4",
        "qa_run_test(department-mcp) passes",
        "department-mcp",
        "result=passed · exit_code=0",
    )


@case("Q5", "qa_run_test refuses an unknown suite and lists valid ones")
def q5(rt: Runtime) -> Result:
    return _run(
        rt,
        "Q5",
        "qa_run_test refuses an unknown suite and lists valid ones",
        "qa_run_test",
        "status=error · error=unknown_suite · valid_suites contains the 4 configured suites",
        lambda: (
            lambda p: (
                p.get("status") == "error"
                and p.get("error") == "unknown_suite"
                and set(p.get("valid_suites", []))
                >= {"smoke", "config-lint", "cto-mcp", "department-mcp"},
                f"status={p.get('status')} error={p.get('error')} valid={p.get('valid_suites')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "qa_run_test",
                    {"suite_id": "does-not-exist", "project_id": rt.project_id},
                )
            )
        ),
    )


@case("Q6", "qa_run_test rejects a traversal-shaped suite id")
def q6(rt: Runtime) -> Result:
    return _run(
        rt,
        "Q6",
        "qa_run_test rejects a traversal-shaped suite id",
        "qa_run_test",
        "status=error · error=invalid_suite_id (no subprocess started)",
        lambda: (
            lambda p: (
                p.get("status") == "error" and p.get("error") == "invalid_suite_id",
                f"status={p.get('status')} error={p.get('error')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "qa_run_test",
                    {"suite_id": "../../etc/passwd", "project_id": rt.project_id},
                )
            )
        ),
    )


@case("Q7", "qa_record_evidence writes a file and a hashed row")
def q7(rt: Runtime) -> Result:
    trace = f"{rt.stamp}-q7"
    return _run(
        rt,
        "Q7",
        "qa_record_evidence writes a file and a hashed row",
        "qa_record_evidence",
        "recorded_at set · evidence file on disk · sha256 matches · result echoed",
        lambda: (
            lambda p: (
                bool(p.get("recorded_at"))
                and (ROOT / str(p.get("evidence_path", ""))).is_file()
                and _sha(ROOT / str(p.get("evidence_path", ""))) == p.get("sha256")
                and p.get("result") == "passed",
                f"recorded_at={'set' if p.get('recorded_at') else 'MISSING'} "
                f"file={'ok' if (ROOT / str(p.get('evidence_path', ''))).is_file() else 'MISSING'}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "qa_record_evidence",
                    {
                        "task_id": f"d3-task-{rt.stamp}",
                        "suite_id": "smoke",
                        "status": "passed",
                        "note": "d3 harness",
                        "trace_id": trace,
                    },
                )
            )
        ),
    )


@case("Q8", "qa_record_evidence rejects an invented status")
def q8(rt: Runtime) -> Result:
    return _run(
        rt,
        "Q8",
        "qa_record_evidence rejects an invented status",
        "qa_record_evidence",
        "status=error · error=invalid_status",
        lambda: (
            lambda p: (
                p.get("status") == "error" and p.get("error") == "invalid_status",
                f"status={p.get('status')} error={p.get('error')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "qa_record_evidence",
                    {
                        "task_id": "d3-task-bad",
                        "suite_id": "smoke",
                        "status": "probably-fine",
                    },
                )
            )
        ),
    )


@case("Q9", "qa_record_evidence rejects an unsafe task id")
def q9(rt: Runtime) -> Result:
    return _run(
        rt,
        "Q9",
        "qa_record_evidence rejects an unsafe task id",
        "qa_record_evidence",
        "status=error · error=invalid_task_id",
        lambda: (
            lambda p: (
                p.get("status") == "error" and p.get("error") == "invalid_task_id",
                f"status={p.get('status')} error={p.get('error')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "qa_record_evidence",
                    {
                        "task_id": "a/b",
                        "suite_id": "smoke",
                        "status": "passed",
                    },
                )
            )
        ),
    )


@case("Q10", "every configured suite still points at real files inside the repo")
def q10(rt: Runtime) -> Result:
    """The allowlist is the security boundary; a stale entry would be invisible.

    ``qa_run_test`` refuses unknown suites, so a renamed test file would only
    fail when someone happens to run that suite. This case fails the D3 run if
    any configured path is missing or escapes the repository — the allowlist
    cannot rot silently.
    """

    def check() -> tuple[bool, str, dict[str, Any]]:
        document = json.loads(SUITES_PATH.read_text(encoding="utf-8"))
        suites = document.get("suites", {})
        missing: list[str] = []
        outside: list[str] = []
        empty: list[str] = []
        for suite_id, entry in suites.items():
            paths = entry.get("paths") or []
            if not paths:
                empty.append(suite_id)
            for rel in paths:
                candidate = (ROOT / rel).resolve()
                if not candidate.is_relative_to(ROOT.resolve()):
                    outside.append(f"{suite_id}:{rel}")
                elif not candidate.exists():
                    missing.append(f"{suite_id}:{rel}")
        ok = len(suites) >= 4 and not missing and not outside and not empty
        return (
            ok,
            f"suites={len(suites)} missing={missing} outside={outside} empty={empty}",
            {
                "suites": sorted(suites),
                "missing": missing,
                "outside": outside,
                "empty": empty,
            },
        )

    return _run(
        rt,
        "Q10",
        "every configured suite still points at real files inside the repo",
        "config/cto-qa-suites.json",
        ">=4 suites · no missing path · no path outside the repo · no empty suite",
        check,
    )


# ── engineering ─────────────────────────────────────────────────────────────


@case("E1", "engineering_register_artifact indexes a real file with its hash")
def e1(rt: Runtime) -> Result:
    expected_sha = _sha(ROOT / rt.artifact_path)

    def check() -> tuple[bool, str, dict[str, Any]]:
        payload = _decode(
            rt.client.call_tool(
                "engineering_register_artifact",
                {"project_id": rt.project_id, "artifact_path": rt.artifact_path},
            )
        )
        ok = payload.get("status") == "ok" and payload.get("sha256") == expected_sha
        rt.evidence["artifact_sha"] = payload.get("sha256")
        return (
            ok,
            f"sha256={'match' if payload.get('sha256') == expected_sha else 'MISMATCH'} path={payload.get('artifact_path')}",
            {
                "payload": payload,
                "expected_sha256": expected_sha,
            },
        )

    return _run(
        rt,
        "E1",
        "engineering_register_artifact indexes a real file with its hash",
        "engineering_register_artifact",
        f"status=ok · sha256 == sha256({rt.artifact_path}) on disk",
        check,
    )


@case("E2", "engineering_register_artifact refuses a missing file")
def e2(rt: Runtime) -> Result:
    return _run(
        rt,
        "E2",
        "engineering_register_artifact refuses a missing file",
        "engineering_register_artifact",
        "status=error · error=artifact_missing",
        lambda: (
            lambda p: (
                p.get("status") == "error" and p.get("error") == "artifact_missing",
                f"status={p.get('status')} error={p.get('error')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "engineering_register_artifact",
                    {
                        "project_id": rt.project_id,
                        "artifact_path": "no/such/file.txt",
                    },
                )
            )
        ),
    )


@case("E3", "engineering_register_artifact refuses a path outside the repo")
def e3(rt: Runtime) -> Result:
    return _run(
        rt,
        "E3",
        "engineering_register_artifact refuses a path outside the repo",
        "engineering_register_artifact",
        "status=error · error=path_out_of_bounds",
        lambda: (
            lambda p: (
                p.get("status") == "error" and p.get("error") == "path_out_of_bounds",
                f"status={p.get('status')} error={p.get('error')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "engineering_register_artifact",
                    {
                        "project_id": rt.project_id,
                        "artifact_path": "../../etc/passwd",
                    },
                )
            )
        ),
    )


@case("E4", "engineering_build_backend admits it cannot build")
def e4(rt: Runtime) -> Result:
    return _run(
        rt,
        "E4",
        "engineering_build_backend admits it cannot build",
        "engineering_build_backend",
        "status=not_implemented · implemented=false · artifacts=[] · reason names a real route",
        lambda: (
            lambda p: (
                p.get("status") == "not_implemented"
                and p.get("implemented") is False
                and p.get("artifacts") == []
                and "coding agent" in str(p.get("reason", "")),
                f"status={p.get('status')} implemented={p.get('implemented')} artifacts={p.get('artifacts')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "engineering_build_backend",
                    {
                        "spec": "add a GET /health endpoint",
                        "project_id": rt.project_id,
                    },
                )
            )
        ),
    )


@case("E5", "engineering_build_frontend admits it cannot build")
def e5(rt: Runtime) -> Result:
    return _run(
        rt,
        "E5",
        "engineering_build_frontend admits it cannot build",
        "engineering_build_frontend",
        "status=not_implemented · implemented=false · artifacts=[]",
        lambda: (
            lambda p: (
                p.get("status") == "not_implemented"
                and p.get("implemented") is False
                and p.get("artifacts") == [],
                f"status={p.get('status')} implemented={p.get('implemented')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "engineering_build_frontend",
                    {
                        "spec": "add a status card",
                        "project_id": rt.project_id,
                    },
                )
            )
        ),
    )


@case("E6", "engineering_code_review records a request, does not review")
def e6(rt: Runtime) -> Result:
    return _run(
        rt,
        "E6",
        "engineering_code_review records a request, does not review",
        "engineering_code_review",
        "status=not_implemented · implemented=false · reason points to a reviewer",
        lambda: (
            lambda p: (
                p.get("status") == "not_implemented"
                and p.get("implemented") is False
                and "reviewer" in str(p.get("reason", "")),
                f"status={p.get('status')} implemented={p.get('implemented')}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "engineering_code_review",
                    {
                        "build_artifact_ref": rt.artifact_path,
                        "pr_description": "d3 harness",
                    },
                )
            )
        ),
    )


# ── unified ─────────────────────────────────────────────────────────────────


@case("U1", "health is measured and all three checks pass")
def u1(rt: Runtime) -> Result:
    return _run(
        rt,
        "U1",
        "health is measured and all three checks pass",
        "unified_technical_health",
        "status=healthy · checks={db,cache,modules}=true · database/cache named",
        lambda: (
            lambda p: (
                p.get("status") == "healthy"
                and p.get("checks") == {"db": True, "cache": True, "modules": True}
                and p.get("database") == "connected"
                and p.get("cache") == "active",
                f"status={p.get('status')} checks={p.get('checks')} db={p.get('database')} cache={p.get('cache')}",
                {"payload": p},
            )
        )(_decode(rt.client.call_tool("unified_technical_health", {}))),
    )


@case("U2", "unified_list_tools scopes a namespace")
def u2(rt: Runtime) -> Result:
    return _run(
        rt,
        "U2",
        "unified_list_tools scopes a namespace",
        "unified_list_tools",
        "namespace='qa' → exactly [qa_run_test, qa_record_evidence]",
        lambda: (
            lambda p: (
                p.get("tools") == ["qa_run_test", "qa_record_evidence"],
                f"tools={p.get('tools')}",
                {"payload": p},
            )
        )(_decode(rt.client.call_tool("unified_list_tools_tool", {"namespace": "qa"}))),
    )


@case("U3", "unified_list_tools reports all four namespaces")
def u3(rt: Runtime) -> Result:
    return _run(
        rt,
        "U3",
        "unified_list_tools reports all four namespaces",
        "unified_list_tools",
        "namespaces == architect, engineering, qa, unified",
        lambda: (
            lambda p: (
                p.get("namespaces") == ["architect", "engineering", "qa", "unified"],
                f"namespaces={p.get('namespaces')}",
                {"payload": p},
            )
        )(_decode(rt.client.call_tool("unified_list_tools_tool", {}))),
    )


@case("U4", "pipeline status shows the artifact registered earlier")
def u4(rt: Runtime) -> Result:
    return _run(
        rt,
        "U4",
        "pipeline status shows the artifact registered earlier",
        "unified_pipeline_status",
        "artifacts.count >= 1 and the README artifact is listed",
        lambda: (
            lambda p: (
                p.get("artifacts", {}).get("count", 0) >= 1
                and any(
                    a.get("artifact_path") == rt.artifact_path
                    for a in p.get("artifacts", {}).get("items", [])
                ),
                f"artifacts={p.get('artifacts', {}).get('count')} items={[a.get('artifact_path') for a in p.get('artifacts', {}).get('items', [])]}",
                {"payload": p},
            )
        )(
            _decode(
                rt.client.call_tool(
                    "unified_pipeline_status", {"project_id": rt.project_id}
                )
            )
        ),
    )


@case("U5", "health usage counters agree with the database")
def u5(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        payload = _decode(rt.client.call_tool("unified_technical_health", {}))
        usage = payload.get("usage", {})
        # The recorder inserts the *running* row before the tool body executes,
        # so the counter the body reads already includes this call. Verified
        # against the table rather than assumed: this harness first asserted
        # "db - 1" and failed by exactly one — the expectation was wrong, not
        # the product.
        db_calls = _tool_calls()
        ok = int(usage.get("tool_calls", -1)) == db_calls
        return (
            ok,
            f"usage.tool_calls={usage.get('tool_calls')} db_rows={db_calls}",
            {
                "usage": usage,
                "db_rows": db_calls,
            },
        )

    return _run(
        rt,
        "U5",
        "health usage counters agree with the database",
        "unified_technical_health",
        "usage.tool_calls == db row count (this call's row is inserted before the body runs)",
        check,
    )


# ── recorder ────────────────────────────────────────────────────────────────


@case("R1", "every traced call produced exactly one tool_calls row")
def r1(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        rows = _tool_calls(trace_id=f"{rt.stamp}-a1", tool="architect_route")
        rows_q7 = _tool_calls(trace_id=f"{rt.stamp}-q7", tool="qa_record_evidence")
        rows_q1 = _tool_calls(trace_id=f"{rt.stamp}-q1", tool="qa_run_test")
        ok = rows == 1 and rows_q7 == 1 and rows_q1 == 1
        return (
            ok,
            f"a1={rows} q7={rows_q7} q1={rows_q1} (expected 1 each)",
            {
                "a1": rows,
                "q7": rows_q7,
                "q1": rows_q1,
            },
        )

    return _run(
        rt,
        "R1",
        "every traced call produced exactly one tool_calls row",
        "tool_calls(table)",
        "a1/q1/q7 each have exactly 1 row, matched by trace_id + tool_name",
        check,
    )


@case("R2", "no recorded row is left in 'running' or 'pending'")
def r2(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        conn = sqlite3.connect(f"file:{CTO_DB}?mode=ro", uri=True)
        try:
            stuck = conn.execute(
                "SELECT COUNT(*) FROM tool_calls WHERE status IN ('running','pending')"
            ).fetchone()[0]
            total = conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0]
            by_status = conn.execute(
                "SELECT status, COUNT(*) FROM tool_calls GROUP BY status"
            ).fetchall()
        finally:
            conn.close()
        return (
            stuck == 0,
            f"stuck={stuck} total={total} by_status={by_status}",
            {
                "stuck": stuck,
                "total": total,
                "by_status": by_status,
            },
        )

    return _run(
        rt,
        "R2",
        "no recorded row is left in 'running' or 'pending'",
        "tool_calls(table)",
        "0 rows stuck in running/pending (the recorder always closes)",
        check,
    )


@case("R3", "the recorder stores each honest refusal as not_implemented")
def r3(rt: Runtime) -> Result:
    """Require the three named tools, **within this run**.

    Round-1 checker found the count was too loose (any non-success row). Round
    2 found a worse hole: on a long-lived ``cto.db`` a historical row could
    satisfy the check even when the current E4 failed. The query is now scoped
    to ``created_at >= runtime.started_at``, so only rows written by this run
    count.
    """

    expected = {
        "engineering_build_backend",
        "engineering_build_frontend",
        "engineering_code_review",
    }

    def check() -> tuple[bool, str, dict[str, Any]]:
        conn = sqlite3.connect(f"file:{CTO_DB}?mode=ro", uri=True)
        try:
            rows = conn.execute(
                "SELECT tool_name, status, COUNT(*) FROM tool_calls "
                "WHERE tool_name IN (?, ?, ?) AND created_at >= ? "
                "GROUP BY tool_name, status",
                (*sorted(expected), rt.started_at),
            ).fetchall()
            stuck = conn.execute(
                "SELECT COUNT(*) FROM tool_calls "
                "WHERE status IN ('running','pending') AND created_at >= ?",
                (rt.started_at,),
            ).fetchone()[0]
        finally:
            conn.close()
        not_implemented = {
            name for name, status, _count in rows if status == "not_implemented"
        }
        ok = not_implemented == expected and stuck == 0
        return (
            ok,
            f"run_started={rt.started_at} not_implemented={sorted(not_implemented)} "
            f"stuck={stuck}",
            {
                "expected": sorted(expected),
                "not_implemented": sorted(not_implemented),
                "stuck": stuck,
                "run_started_at": rt.started_at,
                "rows": rows,
            },
        )

    return _run(
        rt,
        "R3",
        "the recorder stores each honest refusal as not_implemented",
        "tool_calls(table)",
        "for rows written in THIS run: engineering_build_backend/frontend and "
        "engineering_code_review each recorded not_implemented; none stuck",
        check,
    )


@case("R4", "evidence rows carry a sha256 that matches a file on disk")
def r4(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        conn = sqlite3.connect(f"file:{CTO_DB}?mode=ro", uri=True)
        try:
            rows = conn.execute(
                "SELECT evidence_file, sha256 FROM qa_evidence ORDER BY recorded_at DESC LIMIT 5"
            ).fetchall()
        finally:
            conn.close()
        checks = []
        for rel, digest in rows:
            path = ROOT / str(rel)
            checks.append((rel, path.is_file() and _sha(path) == digest))
        ok = bool(checks) and all(ok_one for _, ok_one in checks)
        return (
            ok,
            f"checked={len(checks)} all_match={ok} first={checks[0] if checks else None}",
            {
                "checks": checks,
            },
        )

    return _run(
        rt,
        "R4",
        "evidence rows carry a sha256 that matches a file on disk",
        "qa_evidence(table)",
        "last 5 rows: every evidence_file exists and its sha256 matches",
        check,
    )


@case("R5", "the server advertises every tool the namespace list claims")
def r5(rt: Runtime) -> Result:
    def check() -> tuple[bool, str, dict[str, Any]]:
        advertised = sorted(
            item.get("name", "")
            for item in rt.client.request("tools/list", {}).get("tools", [])
            if isinstance(item, dict)
        )
        expected = {
            "unified_technical_health",
            "architect_route",
            "architect_pipeline_define",
            "architect_pipeline_get",
            "engineering_build_backend",
            "engineering_build_frontend",
            "engineering_code_review",
            "engineering_register_artifact",
            "qa_run_test",
            "qa_record_evidence",
            "unified_pipeline_status",
            "unified_list_tools_tool",
        }
        ok = set(advertised) == expected
        return (
            ok,
            f"advertised={len(advertised)} tools · missing={sorted(expected - set(advertised))} extra={sorted(set(advertised) - expected)}",
            {
                "advertised": advertised,
            },
        )

    return _run(
        rt,
        "R5",
        "the server advertises every tool the namespace list claims",
        "tools/list",
        "the 12 declared tools are advertised and nothing else",
        check,
    )


# ── runner ──────────────────────────────────────────────────────────────────


def _sha256_manifest() -> dict[str, str]:
    return {rel: _sha(ROOT / rel) for rel in PRODUCT_FILES if (ROOT / rel).is_file()}


def _write_evidence(
    results: list[Result], manifest: dict[str, str], stamp: str, duration: float
) -> tuple[Path, dict[str, Any]]:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d3-cto"
    out.mkdir(parents=True, exist_ok=True)

    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    skipped = sum(1 for r in results if r.status == "SKIP-NA")

    payload = {
        "schema_version": 1,
        "generated_at": _now(),
        "stamp": stamp,
        "repo_head": _git_head(),
        "command": [PYTHON, "scripts/d3_cto_eval.py"],
        "duration_seconds": round(duration, 2),
        "summary": {
            "cases": len(results),
            "pass": passed,
            "fail": failed,
            "skip": skipped,
        },
        "product_sha256": manifest,
        "results": [r.__dict__ for r in results],
    }
    (out / "eval.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (out / "sha256.txt").write_text(
        "\n".join(f"{digest}  {rel}" for rel, digest in sorted(manifest.items()))
        + "\n",
        encoding="utf-8",
    )
    (out / "env.txt").write_text(
        "\n".join(
            [
                f"generated_at={_now()}",
                f"repo_head={_git_head()}",
                f"python={sys.version.split()[0]}",
                f"platform={platform.platform()}",
                f"cwd={ROOT}",
                f"cto_db={CTO_DB}",
                f"suites={SUITES_PATH}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    log_lines = [
        f"# D3 CTO eval — {stamp}",
        f"generated_at={_now()}",
        f"repo_head={_git_head()}",
        f"python={sys.version.split()[0]}",
        "",
    ]
    log_lines.extend(
        f"[{r.status:7}] {r.case_id:3} {r.tool:32} {r.title} | "
        f"expected: {r.expectation} | actual: {r.actual} | {r.duration_ms:.0f}ms"
        for r in results
    )
    log_lines.append("")
    log_lines.append(
        f"summary: cases={len(results)} pass={passed} fail={failed} skip={skipped}"
    )
    (out / "eval.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    (out / "table.md").write_text(_table_md(results, stamp), encoding="utf-8")
    return out, payload


def _table_md(results: list[Result], stamp: str) -> str:
    lines = [
        f"# CTO MCP — D3 results ({stamp})",
        "",
        "| # | Case | Tool | Expected | Actual | Verdict |",
        "|:--|:--|:--|:--|:--|:--:|",
    ]
    for r in results:
        lines.append(
            f"| {r.case_id} | {r.title} | `{r.tool}` | {r.expectation} | {r.actual} | **{r.status}** |"
        )
    return "\n".join(lines) + "\n"


def _doc_md(
    results: list[Result], manifest: dict[str, str], stamp: str, duration: float
) -> str:
    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    skipped = sum(1 for r in results if r.status == "SKIP-NA")
    head = _git_head()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    rows = "\n".join(
        f"| {r.case_id} | {r.title} | `{r.tool}` | {r.expectation} | {r.actual} | **{r.status}** |"
        for r in results
    )
    failures = [r for r in results if r.status == "FAIL"]
    failure_block = (
        "\n".join(
            f"| {r.case_id} | {r.title} | {r.actual} | {r.root_cause or '(see detail)'} |"
            for r in failures
        )
        if failures
        else "| — | ไม่มี FAIL ในรอบนี้ | — | — |"
    )
    notes = "\n".join(f"- {note}" for note in HARNESS_NOTES)
    manifest_rows = "\n".join(
        f"| `{rel}` | `{digest}` |" for rel, digest in sorted(manifest.items())
    )

    return f"""# D3 — CTO MCP evaluation ({today})

> **Evaluated:** `{head}` · **Date:** {_now()} · **Evaluator:** `scripts/d3_cto_eval.py` · **Duration:** {duration:.1f}s
>
> **Status: maker evidence, not an approval.** D3 passes only after an independent checker re-runs
> the script, compares the table with `bus/evidence/{today}/d3-cto/eval.json`, and signs below.
>
> **Evidence:** `bus/evidence/{today}/d3-cto/` (`eval.json`, `eval.log`, `env.txt`, `sha256.txt`, `table.md`)

## 1. Summary

- **Cases:** {len(results)} · **PASS:** {passed} · **FAIL:** {failed} · **SKIP-NA:** {skipped}
- **Exit code:** `{0 if failed == 0 else 1}` (0 only when no FAIL remains)
- **Method:** real MCP stdio calls to `python -m axis_mcp.cto.server`; expectations declared before each call;
  recorder verified by reading `central_bus/cto.db` directly (not from a tool's own summary).

## 2. What was evaluated

| File | SHA-256 |
|:--|:--|
{manifest_rows}

## 3. Results — expected vs actual

| # | Case | Tool | Expected (declared before the call) | Actual | Verdict |
|:--|:--|:--|:--|:--|:--:|
{rows}

## 4. Failures and root causes

| # | Case | Actual | Root cause / next action |
|:--|:--|:--|:--|
{failure_block}

## 5. Harness iterations (evidence the harness can fail)

{notes}

## 6. Known limitations (not D3 failures)

- `engineering_build_backend` / `engineering_build_frontend` / `engineering_code_review` do not build or
  review. They return `not_implemented` **on purpose** (E4–E6 assert exactly that). A real build still needs a
  coding agent, then `engineering_register_artifact`.
- `qa_run_test` refuses any suite that is not in `config/cto-qa-suites.json`. Adding coverage means adding an
  allowlist entry plus a test that the path exists.
- Durable ordering/concurrency is out of scope here: calls are sequential by design.

## 7. Reproduce

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_cto_eval.py
```

Independent checker (do not trust this document):

```bash
python scripts/d3_cto_eval.py --verify-against bus/evidence/{today}/d3-cto/eval.json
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


def run_all() -> tuple[list[Result], dict[str, str], float, str]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    started = time.perf_counter()
    results: list[Result] = []
    with MCPStdioClient(
        [PYTHON, "-m", "axis_mcp.cto.server"], cwd=ROOT, startup_timeout=120
    ) as client:
        rt = Runtime(
            client=client,
            stamp=stamp,
            # Every row this run writes is stamped after this instant, which is
            # what lets R3 scope its query to the current run instead of the
            # whole database (checker finding, round 2).
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        for case_id, title, fn in CASES:
            result = fn(rt)
            results.append(result)
            print(
                f"[{result.status:7}] {case_id:3} {title[:62]:62} {result.duration_ms:7.0f}ms"
                f"{'' if result.status == 'PASS' else '  ← ' + result.actual[:80]}"
            )
    return results, _sha256_manifest(), round(time.perf_counter() - started, 2), stamp


def verify_against(path: Path) -> int:
    committed = json.loads(path.read_text(encoding="utf-8"))
    expected = {row["case_id"]: row for row in committed["results"]}
    results, manifest, _, _ = run_all()

    mismatches: list[str] = []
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
    for prior_sha, now_sha in ((committed.get("product_sha256", {}), manifest),):
        for rel, digest in prior_sha.items():
            if rel == "scripts/d3_cto_eval.py":
                continue
            if now_sha.get(rel) != digest:
                mismatches.append(f"{rel}: sha256 changed since the recorded run")
            else:
                compared += 1

    if mismatches:
        print("\nVERIFY FAILED — the live server disagrees with the recorded run:")
        for item in mismatches:
            print(f"  - {item}")
        return 1
    print(
        f"\nVERIFY PASSED — {len(results)} cases reproduced with the same verdicts"
        f" and identical product hashes ({compared} of {len(manifest)} files compared;"
        f" the harness itself is excluded)."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-against",
        type=Path,
        help="re-run every case and compare with a recorded eval.json",
    )
    args = parser.parse_args()

    if args.verify_against:
        return verify_against(args.verify_against)

    results, manifest, duration, stamp = run_all()
    out, payload = _write_evidence(results, manifest, stamp, duration)

    docs = ROOT / "docs" / "certification"
    docs.mkdir(parents=True, exist_ok=True)
    doc_path = docs / f"D3-cto-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.md"
    doc_path.write_text(
        _doc_md(results, manifest, payload["stamp"], duration), encoding="utf-8"
    )

    summary = payload["summary"]
    print(
        f"\ncases={summary['cases']} pass={summary['pass']} fail={summary['fail']} "
        f"skip={summary['skip']} · {duration:.1f}s"
    )
    print(f"evidence: {out.relative_to(ROOT)}")
    print(f"doc:      {doc_path.relative_to(ROOT)}")
    print(f"result:   {'PASS' if summary['fail'] == 0 else 'FAIL'}")
    return 0 if summary["fail"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
