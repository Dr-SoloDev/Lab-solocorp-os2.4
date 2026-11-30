"""QA module — real test execution and evidence recording.

Before 2026-11-30 this module returned ``{"result": "passed"}`` without
starting a process, and ``record_evidence`` returned ``recorded_at: None``
without writing a file. Any caller that trusted it was reading a stub as proof.

Now:

* ``qa_run_test`` runs **pytest** on an allowlisted suite from
  ``config/cto-qa-suites.json``, records the real exit code, and writes the
  evidence payload (command, exit code, duration, output tail, sha256) to
  ``central_bus/content/qa_results/`` and to the ``qa_evidence`` table.
* ``qa_record_evidence`` validates the status, writes the evidence file, and
  inserts the row. It never invents a verdict; the caller supplies it.

The suite allowlist is the security boundary: no free-form path reaches the
subprocess, so the tool cannot be used to execute arbitrary commands.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from axis_mcp.cto.modules.base import BaseModule
from axis_mcp.cto.shared.db import db_manager

ROOT = Path(__file__).resolve().parent.parent.parent.parent
SUITES_PATH = ROOT / "config" / "cto-qa-suites.json"
QA_RESULTS_ROOT = Path(
    os.environ.get(
        "SOLOCORP_QA_RESULTS_ROOT", ROOT / "central_bus" / "content" / "qa_results"
    )
)

_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_VALID_STATUS = frozenset({"passed", "failed", "skipped", "error"})
_OUTPUT_TAIL_CHARS = 4000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_suites() -> dict[str, dict[str, Any]]:
    """Read the allowlist. A broken file means "no suites", never "run anything"."""

    try:
        document = json.loads(SUITES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {}
    suites = document.get("suites") if isinstance(document, dict) else None
    if not isinstance(suites, dict):
        return {}
    return {key: value for key, value in suites.items() if isinstance(value, dict)}


def _write_evidence(
    payload: dict[str, Any], task_id: str, suite_id: str
) -> tuple[Path, str]:
    """Write the exact bytes that are hashed; return (path, sha256)."""

    QA_RESULTS_ROOT.mkdir(parents=True, exist_ok=True)
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    path = QA_RESULTS_ROOT / f"qa-{suite_id}-cto-{task_id[5:13]}.json"
    path.write_bytes(body.encode("utf-8"))
    return path, digest


class QAModule(BaseModule):
    def __init__(self) -> None:
        super().__init__("qa")

    async def run_test(
        self, suite_id: str, project_id: str, trace_id: str | None = None
    ) -> dict[str, Any]:
        """Run an allowlisted pytest suite and store real evidence."""

        if not isinstance(suite_id, str) or not _SAFE_ID.fullmatch(suite_id):
            return {
                "status": "error",
                "error": "invalid_suite_id",
                "message": "suite_id must be 1-64 chars of [A-Za-z0-9_-]",
            }

        suites = _load_suites()
        suite = suites.get(suite_id)
        if suite is None:
            return {
                "status": "error",
                "error": "unknown_suite",
                "message": f"suite '{suite_id}' is not in config/cto-qa-suites.json",
                "valid_suites": sorted(suites),
            }

        paths = suite.get("paths")
        if not isinstance(paths, list) or not paths:
            return {
                "status": "error",
                "error": "invalid_suite_definition",
                "message": f"suite '{suite_id}' has no paths",
            }

        resolved: list[Path] = []
        for rel in paths:
            candidate = (ROOT / str(rel)).resolve()
            if not candidate.is_relative_to(ROOT.resolve()):
                return {
                    "status": "error",
                    "error": "path_out_of_bounds",
                    "message": f"suite path escapes the repository: {rel}",
                }
            if not candidate.exists():
                return {
                    "status": "error",
                    "error": "suite_path_missing",
                    "message": f"missing test path: {rel}",
                }
            resolved.append(candidate)

        timeout = float(suite.get("timeout_seconds", 300))
        command = [
            sys.executable,
            "-m",
            "pytest",
            *[str(p.relative_to(ROOT)) for p in resolved],
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ]
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            [str(ROOT), env.get("PYTHONPATH", "")]
        ).rstrip(os.pathsep)

        task_id = f"cto-{uuid.uuid4().hex[:12]}"
        started = time.perf_counter()
        timed_out = False
        try:
            completed = await asyncio.to_thread(
                subprocess.run,
                command,
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            exit_code = completed.returncode
            output = (completed.stdout or "") + (completed.stderr or "")
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            exit_code = 124
            partial = ""
            if isinstance(exc.output, (str, bytes)):
                partial = (
                    exc.output
                    if isinstance(exc.output, str)
                    else exc.output.decode("utf-8", "replace")
                )
            output = partial + f"\n[timeout after {timeout:.0f}s]"
        duration_ms = round((time.perf_counter() - started) * 1000, 1)

        if timed_out:
            result = "error"
        elif exit_code == 0:
            result = "passed"
        elif exit_code == 5:  # pytest: no tests collected
            result = "error"
        else:
            result = "failed"

        payload = {
            "schema_version": 1,
            "task_id": task_id,
            "department": "qa",
            "module": "cto.qa",
            "suite_id": suite_id,
            "project_id": project_id,
            "trace_id": trace_id,
            "result": result,
            "exit_code": exit_code,
            "timed_out": timed_out,
            "command": command,
            "duration_ms": duration_ms,
            "output_tail": output[-_OUTPUT_TAIL_CHARS:],
            "recorded_at": _now(),
            "recorded_by": "cto MCP qa_run_test",
        }
        path, digest = _write_evidence(payload, task_id, suite_id)

        await db_manager.execute(
            "INSERT INTO qa_evidence "
            "(id, task_id, suite_id, status, note, evidence_file, sha256, recorded_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"qe-{uuid.uuid4().hex[:16]}",
                task_id,
                suite_id,
                result,
                f"project={project_id} exit={exit_code} "
                f"{'timeout' if timed_out else 'ran'} rail",
                _relative(path),
                digest,
                payload["recorded_at"],
            ),
        )

        return {
            "status": "ok",
            "module": "qa",
            "suite_id": suite_id,
            "project_id": project_id,
            "result": result,
            "exit_code": exit_code,
            "timed_out": timed_out,
            "trace_id": trace_id,
            "task_id": task_id,
            "duration_ms": duration_ms,
            "evidence_path": _relative(path),
            "sha256": digest,
            "output_tail": payload["output_tail"][-1200:],
            "implemented": True,
        }

    async def record_evidence(
        self,
        task_id: str,
        suite_id: str,
        status: str,
        note: str = "",
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        """Store a caller-supplied verdict as evidence (never invents one)."""

        if status not in _VALID_STATUS:
            return {
                "status": "error",
                "error": "invalid_status",
                "message": f"status must be one of: {', '.join(sorted(_VALID_STATUS))}",
            }
        if not isinstance(task_id, str) or not _SAFE_ID.fullmatch(task_id):
            return {
                "status": "error",
                "error": "invalid_task_id",
                "message": "task_id must be 1-64 chars of [A-Za-z0-9_-]",
            }
        if not isinstance(suite_id, str) or not _SAFE_ID.fullmatch(suite_id):
            return {
                "status": "error",
                "error": "invalid_suite_id",
                "message": "suite_id must be 1-64 chars of [A-Za-z0-9_-]",
            }

        recorded_at = _now()
        payload = {
            "schema_version": 1,
            "task_id": task_id,
            "department": "qa",
            "module": "cto.qa",
            "suite_id": suite_id,
            "trace_id": trace_id,
            "result": status,
            "note": note,
            "recorded_at": recorded_at,
            "recorded_by": "cto MCP qa_record_evidence",
        }
        path, digest = _write_evidence(payload, task_id, suite_id)

        await db_manager.execute(
            "INSERT INTO qa_evidence "
            "(id, task_id, suite_id, status, note, evidence_file, sha256, recorded_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"qe-{uuid.uuid4().hex[:16]}",
                task_id,
                suite_id,
                status,
                note[:400],
                _relative(path),
                digest,
                recorded_at,
            ),
        )

        return {
            "status": "ok",
            "module": "qa",
            "task_id": task_id,
            "suite_id": suite_id,
            "result": status,
            "note": note,
            "trace_id": trace_id,
            "recorded_at": recorded_at,
            "evidence_path": _relative(path),
            "sha256": digest,
            "implemented": True,
        }

    async def evidence_for(self, task_id: str) -> list[dict[str, Any]]:
        """Read back evidence rows for a task (used by unified_pipeline_status)."""

        rows = await db_manager.fetch_all(
            "SELECT task_id, suite_id, status, note, evidence_file, sha256, recorded_at "
            "FROM qa_evidence WHERE task_id = ? ORDER BY recorded_at DESC",
            (task_id,),
        )
        return [dict(row) for row in rows]

    async def health_check(self) -> dict[str, Any]:
        """Report QA readiness from the allowlist, not a constant."""

        suites = _load_suites()
        try:
            import importlib.util

            pytest_importable = importlib.util.find_spec("pytest") is not None
        except (ImportError, ValueError):
            pytest_importable = False
        return {
            "module": "qa",
            "status": "healthy" if suites and pytest_importable else "degraded",
            "suites": sorted(suites),
            "suite_count": len(suites),
            "evidence_dir": _relative(QA_RESULTS_ROOT),
            "runner": "python -m pytest",
            "pytest_importable": pytest_importable,
        }


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)
