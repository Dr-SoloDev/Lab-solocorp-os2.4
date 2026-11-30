#!/usr/bin/env python3
"""Round-6 prose / false-positive follow-up."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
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
    work = Path(tempfile.mkdtemp(prefix="web3-r6prose-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    prose_500 = (
        (("the quick brown fox jumps over the lazy dog " * 12)[:480]).strip() + " end"
    )
    prose_500 = prose_500[:500]
    prose_words = "the quick brown fox jumps over the lazy dog " * 56
    tx_hash = "0x" + "ab" * 32
    cases = [
        (
            "prose/500chars_note",
            {"decision": "allow", "subject": "tx", "note": prose_500},
            prose_500,
            "accept",
        ),
        (
            "prose/500words_note",
            {"decision": "allow", "subject": "tx", "note": prose_words},
            prose_words,
            "accept",
        ),
        (
            "prose/200chars_subject",
            {"decision": "allow", "subject": ("the quick brown fox " * 10)[:200]},
            ("the quick brown fox " * 10)[:200],
            "accept",
        ),
        (
            "fp/tx_hash_sentence",
            {
                "decision": "allow",
                "subject": "tx",
                "note": "please review tx " + tx_hash + " before signing",
            },
            "please review tx " + tx_hash + " before signing",
            "refuse",
        ),
        (
            "fp/tx_hash_40hex",
            {
                "decision": "allow",
                "subject": "tx",
                "note": "please review tx 0x" + "ab" * 20 + " before signing",
            },
            "please review tx 0x" + "ab" * 20 + " before signing",
            "accept",
        ),
        ("fp/hash_alone", {"decision": "allow", "subject": tx_hash}, tx_hash, "refuse"),
        (
            "prose/thai_300",
            {
                "decision": "allow",
                "subject": "tx",
                "note": ("การทบทวนสัญญาโดยไม่พบความเสี่ยงและอนุมัติให้มนุษย์ตรวจต่อ " * 8)[:300],
            },
            ("การทบทวนสัญญาโดยไม่พบความเสี่ยงและอนุมัติให้มนุษย์ตรวจต่อ " * 8)[:300],
            "accept",
        ),
    ]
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
            for name, args, sentinel, intent in cases:
                before = records(reviews)
                try:
                    data = decode(client.call_tool("web3_review_log", args, timeout=30))
                except MCPStdioError as exc:
                    data = {"error": "tool_raised", "message": str(exc)[:300]}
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
                    }
                )
    finally:
        shutil.rmtree(work, ignore_errors=True)
    (OUT / "probes-round6-prose.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for r in results:
        print(
            f"{r['case']:24} len={r['length']:4} error={str(r['error']):16} echo={r['echoed']!s:5} persist={r['persisted']!s:5} intent={r['intent']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
