#!/usr/bin/env python3
"""Focused round-3 follow-up: wrappers/punctuation around a base58 secret."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
sys.path.insert(0, str(ROOT))
from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

OUT = Path("/tmp/opencode/checker/r3")
B58 = (
    "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
    "R4kUhXRVdtSXFXMheka4Rc4P2"
)
HEX = "ab" * 32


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


VARIANTS = [
    ("base58_clean", B58),
    ("base58_key_equals", "key=" + B58),
    ("base58_parens", "(" + B58 + ")"),
    ("base58_period", B58 + "."),
    ("base58_colon", B58 + ":"),
    ("base58_solana_label", "solana-key: " + B58),
    ("base58_0x_prefix", "0x" + B58),
    ("base58_space", B58[:44] + " " + B58[44:]),
    ("base58_newline", B58[:44] + "\n" + B58[44:]),
    ("hex_clean", "0x" + HEX),
    ("hex_g_mid", HEX[:32] + "g" + HEX[32:]),
    ("hex_parens", "(" + "0x" + HEX + ")"),
]


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r3b-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    rows = []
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
            for name, value in VARIANTS:
                before = records(reviews)
                try:
                    data = decode(
                        client.call_tool(
                            "web3_review_log", {"decision": "allow", "subject": value}
                        )
                    )
                except MCPStdioError as exc:
                    data = {"error": "tool_raised", "message": str(exc)[:300]}
                after = records(reviews)
                new = after[len(before) :]
                persisted = any(
                    row.get("subject") == value or row.get("note") == value
                    for row in new
                )
                record = data.get("record") if isinstance(data, dict) else None
                echoed = bool(record) and (
                    record.get("subject") == value or record.get("note") == value
                )
                rows.append(
                    {
                        "case": name,
                        "error": data.get("error") if isinstance(data, dict) else None,
                        "echoed": echoed,
                        "persisted": persisted,
                    }
                )
    finally:
        shutil.rmtree(work, ignore_errors=True)
    (OUT / "probes-round3-wrappers.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for row in rows:
        print(
            f"{row['case']:24} error={str(row['error']):16} echo={row['echoed']!s:5} persist={row['persisted']!s:5}"
        )
    leaks = [r for r in rows if r["echoed"] or r["persisted"]]
    print(f"leaks={len(leaks)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
