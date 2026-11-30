"""Unified tools — health check, pipeline status, tool discovery.

``unified_technical_health`` used to hardcode ``database: connected`` and
``cache: active`` without touching either. Health that cannot fail is not
health, so this version actually queries the database, checks the cache task,
and reports usage counters from ``tool_calls`` / ``qa_evidence`` /
``build_artifacts``.
"""

from __future__ import annotations

from typing import Any

from axis_mcp.cto.shared.cache import cache
from axis_mcp.cto.shared.db import db_manager
from axis_mcp.cto.shared.pipelines import all_pipelines

TOOL_NAMESPACES: dict[str, list[str]] = {
    "architect": [
        "architect_route",
        "architect_pipeline_define",
        "architect_pipeline_get",
    ],
    "engineering": [
        "engineering_build_backend",
        "engineering_build_frontend",
        "engineering_code_review",
        "engineering_register_artifact",
    ],
    "qa": ["qa_run_test", "qa_record_evidence"],
    "unified": [
        "unified_technical_health",
        "unified_pipeline_status",
        "unified_list_tools",
    ],
}


async def _db_probe() -> tuple[bool, str | None]:
    try:
        row = await db_manager.fetch_one("SELECT 1 AS ok")
        return (row is not None, None)
    except Exception as exc:  # noqa: BLE001 — health reports, never raises
        return (False, f"{type(exc).__name__}: {exc}")


async def _usage_counts() -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in ("tool_calls", "build_artifacts", "qa_evidence"):
        try:
            row = await db_manager.fetch_one(f"SELECT COUNT(*) AS n FROM {table}")
            counts[table] = int(row["n"]) if row is not None else 0
        except Exception:  # noqa: BLE001
            counts[table] = -1
    return counts


async def unified_health_check(architect, engineering, qa) -> dict[str, Any]:
    """Health check — real DB probe, real cache state, real usage counts."""

    modules = {
        "architect": await architect.health_check(),
        "engineering": await engineering.health_check(),
        "qa": await qa.health_check(),
    }
    db_ok, db_error = await _db_probe()
    cache_ok = cache.is_running()
    module_ok = all(m.get("status") == "healthy" for m in modules.values())
    healthy = db_ok and cache_ok and module_ok

    return {
        "status": "healthy" if healthy else "degraded",
        "server": "cto",
        "modules": modules,
        "database": "connected" if db_ok else "error",
        "database_error": db_error,
        "cache": "active" if cache_ok else "stopped",
        "usage": await _usage_counts(),
        "pipelines_defined": len(all_pipelines()),
        # Every field above is measured; a caller can now fail this check.
        "checks": {"db": db_ok, "cache": cache_ok, "modules": module_ok},
    }


async def unified_pipeline_status(project_id: str) -> dict[str, Any]:
    """Combined pipeline status from persisted definitions and real rows."""

    pipelines = all_pipelines()
    artifacts: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []

    try:
        rows = await db_manager.fetch_all(
            "SELECT artifact_path, sha256, created_at FROM build_artifacts "
            "WHERE project_id = ? ORDER BY created_at DESC LIMIT 20",
            (project_id,),
        )
        artifacts = [dict(row) for row in rows]
        rows = await db_manager.fetch_all(
            "SELECT task_id, suite_id, status, evidence_file, recorded_at "
            "FROM qa_evidence ORDER BY recorded_at DESC LIMIT 10"
        )
        evidence = [dict(row) for row in rows]
    except Exception:  # noqa: BLE001 — a status read never takes the server down
        pass

    return {
        "status": "ok",
        "project_id": project_id,
        "pipeline": "architect -> engineering -> qa",
        "pipelines_defined": pipelines,
        "artifacts": {"count": len(artifacts), "items": artifacts},
        "qa_evidence": {"count": len(evidence), "items": evidence},
        "next_action": (
            "engineering_register_artifact" if not artifacts else "qa_run_test"
        ),
    }


async def unified_list_tools(namespace: str | None = None) -> dict[str, Any]:
    """List tools by namespace to prevent context saturation."""

    if namespace:
        return {"namespace": namespace, "tools": TOOL_NAMESPACES.get(namespace, [])}
    return {"namespaces": list(TOOL_NAMESPACES), "tools": TOOL_NAMESPACES}
