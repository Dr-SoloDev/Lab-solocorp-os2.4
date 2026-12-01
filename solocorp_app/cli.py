"""``solocorp`` command line — one server, one real first task.

``solocorp`` with no subcommand runs the app server (unchanged). The ``draft``
subcommand exists for Rung 1: a person who just installed the package needs one
task that finishes with a real file on disk, without learning MCP or Python.
It uses the exact runtime path the app uses — registry → module host → stdio
subprocess → Content MCP tool — so a success here also proves the installed
module wiring works on that machine.

It never publishes anything and never calls a model: the Content draft is a
scaffold file plus provenance, marked ``human_review_required``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Sequence

DRAFT_TIMEOUT_S = 120.0
DRAFT_TOOL = "create_content_draft"
CONTENT_MODULE = "content-creator"


def _draft_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="solocorp draft",
        description=(
            "Create one Content draft artifact through the Content MCP module "
            "(writes a real file, never publishes)."
        ),
    )
    parser.add_argument("--title", required=True, help="draft title")
    parser.add_argument("--topic", required=True, help="what the draft is about")
    parser.add_argument(
        "--audience", required=True, help="who the draft is written for"
    )
    parser.add_argument(
        "--type",
        default="article",
        choices=("article", "social_post", "newsletter"),
        help="content type (default: article)",
    )
    parser.add_argument(
        "--campaign",
        default="",
        help="optional campaign id to group versions under",
    )
    return parser


def _payload(result: Any) -> dict[str, Any]:
    """Unwrap an MCP tool result into the JSON document the tool returned.

    FastMCP returns ``{"result": "<json text>"}`` for a tool that returns a
    string. Older/other servers may answer with the document directly, so both
    shapes are accepted.
    """

    if isinstance(result, dict):
        inner = result.get("result")
        if isinstance(inner, str):
            try:
                decoded = json.loads(inner)
            except json.JSONDecodeError:
                return result
            if isinstance(decoded, dict):
                return decoded
        return result
    return {}


def _artifact_path(result: dict[str, Any]) -> Path | None:
    """Resolve the tool's relative path to a real file on this machine.

    ``bus_store`` reports a path relative to the repo root in a checkout and
    relative to the bus root when the data root lives elsewhere, so both
    anchors are tried before giving up.
    """

    raw = result.get("path")
    if not isinstance(raw, str) or not raw:
        return None
    candidate = Path(raw)
    if candidate.is_absolute():
        return candidate if candidate.is_file() else None

    from axis_mcp import paths

    for anchor in (paths.data_root(), paths.central_bus_dir()):
        resolved = (anchor / raw).resolve()
        if resolved.is_file():
            return resolved
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def draft_command(argv: Sequence[str] | None = None) -> int:
    """Run one real Content draft; return a process exit code."""

    args = _draft_parser().parse_args(list(argv) if argv is not None else None)

    from axis_mcp import paths
    from axis_mcp.module_host import ModuleHost
    from axis_mcp.module_registry import ModuleRegistry

    registry = ModuleRegistry()
    host = ModuleHost(registry)
    tool_args = {
        "title": args.title,
        "topic": args.topic,
        "target_audience": args.audience,
        "content_type": args.type,
        "campaign_id": args.campaign,
    }
    try:
        result = host.call_tool(
            CONTENT_MODULE, DRAFT_TOOL, tool_args, timeout=DRAFT_TIMEOUT_S
        )
    except Exception as exc:  # noqa: BLE001 - one clear message, not a traceback
        detail = f"{type(exc).__name__}: {exc}"[:800]
        print(f"solocorp draft failed: {detail}", file=sys.stderr)
        print(
            "hint: run `solocorp` and check Modules → content-creator, or set "
            "SOLOCORP_DATA_DIR to a writable directory.",
            file=sys.stderr,
        )
        return 1
    finally:
        host.close_all()

    if not isinstance(result, dict):
        print(
            f"solocorp draft failed: unexpected tool result: {result!r}"[:800],
            file=sys.stderr,
        )
        return 1

    payload = _payload(result)
    path = _artifact_path(payload)
    summary: dict[str, Any] = {
        "status": payload.get("status", "created"),
        "tool": DRAFT_TOOL,
        "module": CONTENT_MODULE,
        "filename": payload.get("filename"),
        "bytes": payload.get("bytes"),
        "data_root": str(paths.data_root()),
        "human_review_required": payload.get("human_review_required", True),
    }
    if path is not None:
        summary["artifact"] = str(path)
        summary["sha256"] = _sha256(path)
    else:
        summary["artifact"] = payload.get("path")
        summary["warning"] = "artifact path could not be resolved on this machine"

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if path is not None else 1
