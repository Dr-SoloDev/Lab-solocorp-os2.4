"""Persisted pipeline definitions for the Architect module.

``architect_pipeline_define`` used to return the phases it was given and store
nothing, so a definition vanished the moment the connection closed. A pipeline
that cannot be read back is not a definition — it is an echo.

Storage is one JSON document (``central_bus/cto-pipelines.json``, git-ignored
runtime state) written atomically. The file is owned by this server, so a
process-level lock is enough; a second writer is a deployment error, not a
concurrency case.
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_PATH = ROOT / "central_bus" / "cto-pipelines.json"

_MAX_PHASES = 32

_lock: tuple[Any, asyncio.Lock] | None = None


def _store_path() -> Path:
    override = os.environ.get("SOLOCORP_CTO_PIPELINES_PATH")
    return Path(override) if override else DEFAULT_PATH


def _lock_obj() -> asyncio.Lock:
    """Loop-local lock (a global lock breaks on a second event loop)."""

    global _lock
    loop = asyncio.get_running_loop()
    if _lock is None or _lock[0] is not loop:
        _lock = (loop, asyncio.Lock())
    return _lock[1]


def _read() -> dict[str, Any]:
    path = _store_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeError):
        # A corrupt store must not take the Architect module down; the next
        # write replaces it and the caller sees an empty set.
        return {}
    return data if isinstance(data, dict) else {}


def _write(data: dict[str, Any]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temp = Path(handle.name)
    try:
        with handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


async def define(pipeline_id: str, phases: list[str]) -> dict[str, Any]:
    """Store (or replace) a pipeline definition and return the stored value."""

    from datetime import datetime, timezone

    cleaned = [str(p).strip() for p in phases if str(p).strip()]
    if not cleaned:
        return {
            "status": "error",
            "error": "empty_pipeline",
            "message": "phase_sequence must contain at least one phase",
        }
    if len(cleaned) > _MAX_PHASES:
        return {
            "status": "error",
            "error": "too_many_phases",
            "message": f"phase_sequence is limited to {_MAX_PHASES} phases",
        }

    async with _lock_obj():
        data = _read()
        entry = {
            "pipeline_id": pipeline_id,
            "phases": cleaned,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        data[pipeline_id] = entry
        _write(data)

    return {
        "status": "ok",
        "module": "architect",
        "pipeline_id": pipeline_id,
        "phases": cleaned,
        "persisted": True,
        "storage": str(_store_path().relative_to(ROOT))
        if _store_path().is_relative_to(ROOT)
        else str(_store_path()),
    }


def get(pipeline_id: str) -> dict[str, Any] | None:
    entry = _read().get(pipeline_id)
    return entry if isinstance(entry, dict) else None


def all_pipelines() -> dict[str, Any]:
    return _read()
