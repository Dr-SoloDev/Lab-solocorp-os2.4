#!/usr/bin/env python3
"""Round-6 performance probe: density-window worst case on base58-like input."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
sys.path.insert(0, str(ROOT))
from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

OUT = Path("/tmp/opencode/checker/r6")


def decode(value):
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


def run_case(web3: Path, name: str, args: dict, timeout: float = 15.0) -> dict:
    started = time.perf_counter()
    client = None
    try:
        client = MCPStdioClient(
            [
                str(ROOT / ".venv" / "bin" / "python"),
                "-m",
                "axis_mcp.departments.web3_mcp",
            ],
            cwd=ROOT,
            env={
                "SOLOCORP_WEB3_DIR": str(web3),
                "SOLOCORP_WEB3_NOW": "2026-12-01T12:00:00+00:00",
            },
            startup_timeout=60,
        )
        data = decode(client.call_tool("web3_review_log", args, timeout=timeout))
        error = data.get("error") if isinstance(data, dict) else None
        timed_out = False
    except MCPStdioError as exc:
        data = {"error": "tool_raised", "message": str(exc)[:300]}
        error = data["error"]
        timed_out = "timed out" in str(exc).lower()
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    return {"case": name, "error": error, "timed_out": timed_out, "elapsed_ms": elapsed}


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r6perf-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    (web3 / "reviews.jsonl").write_text("", encoding="utf-8")
    results = []
    try:
        for n in (40, 80, 100, 120, 150, 200):
            results.append(
                run_case(
                    web3, f"subject_b58_{n}", {"decision": "allow", "subject": "x" * n}
                )
            )
        for n in (100, 200, 300, 500):
            results.append(
                run_case(
                    web3,
                    f"note_b58_{n}",
                    {"decision": "allow", "subject": "tx", "note": "x" * n},
                )
            )
        results.append(
            run_case(
                web3,
                "subject_prose_200",
                {"decision": "allow", "subject": ("the quick brown fox " * 10)[:200]},
            )
        )
    finally:
        shutil.rmtree(work, ignore_errors=True)
    (OUT / "perf-round6.json").write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    for r in results:
        print(
            f"{r['case']:24} error={str(r['error']):16} timeout={r['timed_out']!s:5} {r['elapsed_ms']:10.1f}ms"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
