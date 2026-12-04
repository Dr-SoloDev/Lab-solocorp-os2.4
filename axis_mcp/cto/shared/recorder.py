"""Record every CTO MCP tool call in ``cto.db``.

Why this exists
---------------
The CTO server shipped with a ``tool_calls`` table that **nothing ever wrote**.
Health reported "healthy" because health was hardcoded, and ``qa_run_test``
returned ``"result": "passed"`` without running a test. A caller could not tell
a real run from a stub, which is exactly the failure mode ``rules/06`` §7
forbids ("ถ้าไม่มี exit code อย่าเขียน ✅").

This module makes usage observable: every tool entry point is wrapped by
:func:`recorded`, which writes one row per call — input summary, output
summary, status, error and duration. The table becomes evidence a checker can
read afterwards, and an empty table now means "nobody called it", not "the
recorder is missing".

Design notes
------------
* One writer, serialised by an ``asyncio.Lock``. The DB layer holds a single
  aiosqlite connection; concurrent writes from FastMCP calls would otherwise
  interleave.
* Recording never changes a tool's behaviour: a recorder failure is logged and
  swallowed, so observability cannot take the server down.
* ``status`` is derived from the payload the tool returned, so an honest
  ``not_implemented`` or ``error`` is recorded as such instead of being
  flattened into "completed".
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from .db import db_manager

log = logging.getLogger(__name__)

# Payload statuses that describe a finished call. Anything else is "completed".
_FAILURE_STATUSES = frozenset({"error", "failed", "not_implemented"})
_STATUS_ALIASES = {"healthy": "completed", "ok": "completed"}

_MAX_SUMMARY = 600
_MAX_ERROR = 400

_write_lock: tuple[Any, asyncio.Lock] | None = None


def _lock() -> asyncio.Lock:
    """Loop-local write lock.

    A module-global ``asyncio.Lock`` binds to the loop that first uses it, so
    reusing it from a second loop (a fresh ``asyncio.run`` in a test, or a
    restarted service) raises "attached to a different loop". Recreate per loop.
    """

    global _write_lock
    loop = asyncio.get_running_loop()
    if _write_lock is None or _write_lock[0] is not loop:
        _write_lock = (loop, asyncio.Lock())
    return _write_lock[1]


def new_id() -> str:
    return f"tc-{uuid.uuid4().hex[:16]}"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _truncate(value: Any, limit: int = _MAX_SUMMARY) -> str:
    try:
        text = (
            value
            if isinstance(value, str)
            else json.dumps(value, ensure_ascii=False, default=str)
        )
    except (TypeError, ValueError):
        text = repr(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _inputs(
    fn: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]
) -> str:
    """Summarise arguments by parameter name (falls back to positional)."""

    import inspect

    try:
        bound = inspect.signature(fn).bind_partial(*args, **kwargs)
        parts = [f"{name}={value!r}" for name, value in bound.arguments.items()]
    except (TypeError, ValueError):
        parts = [repr(a) for a in args]
        parts.extend(f"{key}={value!r}" for key, value in kwargs.items())
    return _truncate(", ".join(parts))


def _status_of(result: Any) -> str:
    if isinstance(result, dict):
        raw = str(result.get("status", "")).lower()
        if raw in _FAILURE_STATUSES:
            return raw
        if raw in _STATUS_ALIASES:
            return _STATUS_ALIASES[raw]
        if raw:
            return raw
    return "completed"


async def _begin(
    call_id: str, module: str, tool: str, trace_id: str | None, ins: str
) -> None:
    await db_manager.execute(
        "INSERT INTO tool_calls "
        "(id, module, tool_name, trace_id, status, input_summary, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (call_id, module, tool, trace_id, "running", ins, now_iso()),
    )


async def _finish(
    call_id: str,
    status: str,
    output: str | None,
    error: str | None,
) -> None:
    await db_manager.execute(
        "UPDATE tool_calls SET status = ?, output_summary = ?, error = ?, "
        "completed_at = ? WHERE id = ?",
        (status, output, error, now_iso(), call_id),
    )


def recorded(module: str, tool: str) -> Callable[..., Any]:
    """Wrap an async tool so every call lands in ``tool_calls``.

    Apply *below* ``@mcp.tool()`` so the MCP layer registers the wrapped
    function::

        @mcp.tool()
        @recorded("qa", "qa_run_test")
        async def qa_run_test(...): ...
    """

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            call_id = new_id()
            trace_id = kwargs.get("trace_id")
            if trace_id is None and len(args) > 2:
                # Positional trace_id is the third parameter on every CTO tool.
                candidate = args[2]
                trace_id = candidate if isinstance(candidate, str) else None
            started = time.perf_counter()

            try:
                await db_manager.init()
                async with _lock():
                    await _begin(
                        call_id, module, tool, trace_id, _inputs(fn, args, kwargs)
                    )
            except Exception:  # noqa: BLE001 — observability must not break the tool
                log.warning(
                    "cto recorder: could not open call %s", call_id, exc_info=True
                )

            try:
                result = await fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                try:
                    async with _lock():
                        await _finish(
                            call_id,
                            "failed",
                            None,
                            _truncate(f"{type(exc).__name__}: {exc}", _MAX_ERROR),
                        )
                except Exception:  # noqa: BLE001
                    log.warning("cto recorder: could not close failed call %s", call_id)
                raise

            try:
                async with _lock():
                    await _finish(
                        call_id,
                        _status_of(result),
                        _truncate(result),
                        None,
                    )
            except Exception:  # noqa: BLE001
                log.warning("cto recorder: could not close call %s", call_id)
            # Duration lives in the log line rather than a DB write so a slow
            # call cannot delay the response to the client.
            log.info(
                "cto tool %s.%s call=%s status=%s %.0fms",
                module,
                tool,
                call_id,
                _status_of(result),
                (time.perf_counter() - started) * 1000,
            )
            return result

        return wrapper

    return decorator
