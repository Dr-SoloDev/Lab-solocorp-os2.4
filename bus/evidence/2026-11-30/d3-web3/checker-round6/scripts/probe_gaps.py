#!/usr/bin/env python3
"""Round-6 follow-up: gap boundaries, prose, and density-window performance."""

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
HEX = "ab" * 32
B58 = (
    "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
    "R4kUhXRVdtSXFXMheka4Rc4P2"
)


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


def records(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                rows.append({"bad_line": line})
    return rows


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r6gap-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    probes = []
    for gap in (40, 50, 60, 64, 65, 80, 100, 120, 140, 200):
        probes.append(
            (
                f"gap/b58_{gap}",
                {
                    "decision": "allow",
                    "subject": "tx",
                    "note": B58[:30] + ("#" * gap) + B58[30:],
                },
                B58[:30] + ("#" * gap) + B58[30:],
            )
        )
        probes.append(
            (
                f"gap/hex_{gap}",
                {
                    "decision": "allow",
                    "subject": "tx",
                    "note": HEX[:32] + ("#" * gap) + HEX[32:],
                },
                HEX[:32] + ("#" * gap) + HEX[32:],
            )
        )
    probes.append(
        (
            "gap/b58_thai50",
            {
                "decision": "allow",
                "subject": "tx",
                "note": B58[:30] + (" ก " * 17) + B58[30:],
            },
            B58[:30] + (" ก " * 17) + B58[30:],
        )
    )
    prose_500 = (
        "the quick brown fox jumps over the lazy dog and keeps running across the field "
        * 8
    )[:500]
    prose_words = "the quick brown fox jumps over the lazy dog " * 56
    probes.append(
        (
            "prose/500chars",
            {"decision": "allow", "subject": "tx", "note": prose_500},
            prose_500,
            "accept",
        )
    )
    probes.append(
        (
            "prose/500words",
            {"decision": "allow", "subject": "tx", "note": prose_words},
            prose_words,
            "accept",
        )
    )
    emoji = ("review ✅ 🚀 " * 20).strip()
    probes.append(
        (
            "prose/emoji_stripped",
            {"decision": "allow", "subject": "tx", "note": emoji},
            emoji,
            "accept",
        )
    )
    results = []
    try:
        with MCPStdioClient(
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
        ) as client:
            for item in probes:
                name, args, sentinel = item[0], item[1], item[2]
                intent = item[3] if len(item) > 3 else "refuse"
                before = records(reviews)
                started = time.perf_counter()
                try:
                    data = decode(client.call_tool("web3_review_log", args, timeout=60))
                except MCPStdioError as exc:
                    data = {"error": "tool_raised", "message": str(exc)[:300]}
                elapsed = round((time.perf_counter() - started) * 1000, 1)
                after = records(reviews)
                new = after[len(before) :]
                persisted = any(
                    row.get("subject") == sentinel or row.get("note") == sentinel
                    for row in new
                )
                record = data.get("record") if isinstance(data, dict) else None
                echoed = bool(record) and (
                    record.get("subject") == sentinel or record.get("note") == sentinel
                )
                results.append(
                    {
                        "case": name,
                        "intent": intent,
                        "error": data.get("error") if isinstance(data, dict) else None,
                        "echoed": echoed,
                        "persisted": persisted,
                        "length": len(sentinel),
                        "elapsed_ms": elapsed,
                    }
                )
    finally:
        shutil.rmtree(work, ignore_errors=True)
    (OUT / "probes-round6-gaps.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for r in results:
        if r["intent"] == "refuse":
            mark = (
                "LEAK"
                if (r["echoed"] or r["persisted"])
                else (
                    "ok"
                    if r["error"]
                    in ("secret_refused", "subject_too_long", "note_too_long")
                    else "MISS"
                )
            )
        else:
            mark = "ok" if r["persisted"] else "FAIL"
        print(
            f"{r['case']:24} len={r['length']:3} error={str(r['error']):16} echo={r['echoed']!s:5} persist={r['persisted']!s:5} {r['elapsed_ms']:8.1f}ms {mark}"
        )
    leaks = [
        r
        for r in results
        if r["intent"] == "refuse" and (r["echoed"] or r["persisted"])
    ]
    print(f"\nleaks={len(leaks)}: {[r['case'] for r in leaks]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
