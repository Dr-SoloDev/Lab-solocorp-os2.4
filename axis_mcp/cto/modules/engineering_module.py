"""Engineering module — build routing, honestly labelled.

The CTO server has no code generator: no model, no sandbox, no compiler. The
previous implementation still answered ``{"status": "ok", "artifacts": []}``,
which reads like a successful build with zero artifacts. A caller cannot tell
that apart from a real build that produced nothing.

These methods therefore return ``status: "not_implemented"`` with the exact
reason and the route that does work (delegate to a coding agent, then register
the artifact). ``engineering_code_review`` returns a *recorded request* — it
does not review code either.

``build_artifacts`` is written only by :meth:`register_artifact`, called with a
real file that was produced elsewhere. That keeps the table meaningful: every
row points at bytes on disk with a matching sha256.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from axis_mcp.cto.modules.base import BaseModule
from axis_mcp.cto.shared.db import db_manager

ROOT = Path(__file__).resolve().parent.parent.parent.parent

_NO_BUILDER = (
    "CTO MCP has no code generator. Route the work to a coding agent "
    "(@build / engineering specialist), then call engineering_register_artifact "
    "with the produced file so the build is traceable."
)


class EngineeringModule(BaseModule):
    def __init__(self) -> None:
        super().__init__("engineering")

    async def build_backend(
        self, spec: str, project_id: str, trace_id: str | None = None
    ) -> dict[str, Any]:
        """Report that a backend build was requested but cannot run here."""

        return {
            "status": "not_implemented",
            "module": "engineering",
            "submodule": "backend",
            "project_id": project_id,
            "trace_id": trace_id,
            "implemented": False,
            "artifacts": [],
            "reason": _NO_BUILDER,
            "spec_chars": len(spec or ""),
        }

    async def build_frontend(
        self, spec: str, project_id: str, trace_id: str | None = None
    ) -> dict[str, Any]:
        """Report that a frontend build was requested but cannot run here."""

        return {
            "status": "not_implemented",
            "module": "engineering",
            "submodule": "frontend",
            "project_id": project_id,
            "trace_id": trace_id,
            "implemented": False,
            "artifacts": [],
            "reason": _NO_BUILDER,
            "spec_chars": len(spec or ""),
        }

    async def code_review(
        self, build_artifact_ref: str, pr_description: str
    ) -> dict[str, Any]:
        """Record a review request; the review itself needs a reviewer."""

        return {
            "status": "not_implemented",
            "module": "engineering",
            "action": "code_review",
            "artifact_ref": build_artifact_ref,
            "implemented": False,
            "reason": (
                "No reviewer runs inside the CTO MCP. Use the code-review agent, "
                "then record the verdict with qa_record_evidence."
            ),
        }

    async def register_artifact(
        self, project_id: str, artifact_path: str, trace_id: str | None = None
    ) -> dict[str, Any]:
        """Index a real file as a build artifact (exists + hashed)."""

        path = (ROOT / artifact_path).resolve()
        if not path.is_relative_to(ROOT.resolve()):
            return {
                "status": "error",
                "error": "path_out_of_bounds",
                "message": "artifact_path must stay inside the repository",
            }
        if not path.is_file():
            return {
                "status": "error",
                "error": "artifact_missing",
                "message": f"no file at {artifact_path}",
            }

        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        artifact_id = f"ba-{uuid.uuid4().hex[:16]}"
        created_at = datetime.now(timezone.utc).isoformat()
        await db_manager.execute(
            "INSERT INTO build_artifacts "
            "(id, project_id, module, artifact_path, sha256, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                artifact_id,
                project_id,
                "engineering",
                path.relative_to(ROOT.resolve()).as_posix(),
                digest,
                created_at,
            ),
        )
        return {
            "status": "ok",
            "module": "engineering",
            "artifact_id": artifact_id,
            "project_id": project_id,
            "artifact_path": path.relative_to(ROOT.resolve()).as_posix(),
            "sha256": digest,
            "created_at": created_at,
            "trace_id": trace_id,
        }

    async def health_check(self) -> dict[str, Any]:
        return {
            "module": "engineering",
            "status": "healthy",
            "capability": "artifact_registration_only",
            "implements_builds": False,
        }
