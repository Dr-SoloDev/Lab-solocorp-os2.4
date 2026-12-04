"""Architect module — routing and persisted pipeline definitions."""

from __future__ import annotations

from typing import Any

from axis_mcp.cto.modules.base import BaseModule
from axis_mcp.cto.shared import pipelines


class ArchitectModule(BaseModule):
    def __init__(self) -> None:
        super().__init__("architect")

    async def route(self, topic: str, trace_id: str | None = None) -> dict[str, Any]:
        """Route a technical topic to a pipeline sequence (stateless advice)."""

        return {
            "status": "ok",
            "module": "architect",
            "routed_to": ["engineering", "qa"],
            "topic": topic,
            "trace_id": trace_id,
            "note": "routing advice only — engineering build tools are not implemented here",
        }

    async def pipeline_define(
        self, pipeline_id: str, phase_sequence: list[str]
    ) -> dict[str, Any]:
        """Store a pipeline definition so it can be read back later."""

        result = await pipelines.define(pipeline_id, phase_sequence)
        if result.get("status") == "ok":
            result["module"] = "architect"
        return result

    async def pipeline_get(self, pipeline_id: str) -> dict[str, Any]:
        entry = pipelines.get(pipeline_id)
        if entry is None:
            return {
                "status": "error",
                "module": "architect",
                "error": "pipeline_not_found",
                "pipeline_id": pipeline_id,
                "known": sorted(pipelines.all_pipelines()),
            }
        return {"status": "ok", "module": "architect", **entry}

    async def health_check(self) -> dict[str, Any]:
        known = pipelines.all_pipelines()
        return {
            "module": "architect",
            "status": "healthy",
            "pipelines_defined": len(known),
        }
