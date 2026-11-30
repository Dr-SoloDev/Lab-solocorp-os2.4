#!/usr/bin/env python3
"""Round-2 probes with exact record-level echo/persistence checks."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
sys.path.insert(0, str(ROOT))
from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

OUT = Path("/tmp/opencode/checker/r2")
NOW = "2026-12-01T12:00:00+00:00"
HEX = "ab" * 32
B58 = (
    "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
    "R4kUhXRVdtSXFXMheka4Rc4P2"
)
MN12 = "abandon ability able about above absent absorb abstract absurd abuse access accident"
MN24 = " ".join(["abandon"] * 24)
JSON64 = "[" + ",".join(str(i % 256) for i in range(64)) + "]"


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


def call(client, tool, args):
    try:
        return decode(client.call_tool(tool, args))
    except MCPStdioError as exc:
        return {"error": "tool_raised", "message": str(exc)[:500]}


def records(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                rows.append({"bad_line": line})
    return rows


PROBES = [
    # original F1 shapes — must be refused, never echoed, never stored
    ("subject/hex64", {"decision": "allow", "subject": HEX}, HEX, "refuse"),
    (
        "subject/hex64_upper",
        {"decision": "allow", "subject": HEX.upper()},
        HEX.upper(),
        "refuse",
    ),
    (
        "subject/0x_hex64",
        {"decision": "allow", "subject": "0x" + HEX},
        "0x" + HEX,
        "refuse",
    ),
    (
        "subject/0x_hex64_upper",
        {"decision": "allow", "subject": "0x" + HEX.upper()},
        "0x" + HEX.upper(),
        "refuse",
    ),
    ("subject/base58_64", {"decision": "allow", "subject": B58}, B58, "refuse"),
    ("subject/mnemonic24", {"decision": "allow", "subject": MN24}, MN24, "refuse"),
    ("subject/mnemonic12", {"decision": "allow", "subject": MN12}, MN12, "refuse"),
    ("note/hex64", {"decision": "allow", "subject": "tx", "note": HEX}, HEX, "refuse"),
    (
        "note/0x_hex64",
        {"decision": "allow", "subject": "tx", "note": "0x" + HEX},
        "0x" + HEX,
        "refuse",
    ),
    (
        "note/base58_64",
        {"decision": "allow", "subject": "tx", "note": B58},
        B58,
        "refuse",
    ),
    (
        "note/mnemonic24",
        {"decision": "allow", "subject": "tx", "note": MN24},
        MN24,
        "refuse",
    ),
    # formatting variants (bypass attempts)
    (
        "subject/hex64_leading_space",
        {"decision": "allow", "subject": "  " + HEX + "  "},
        HEX,
        "refuse",
    ),
    (
        "subject/0X_hex64",
        {"decision": "allow", "subject": "0X" + HEX},
        "0X" + HEX,
        "refuse",
    ),
    (
        "subject/hex64_zero_width_start",
        {"decision": "allow", "subject": "\u200b" + HEX},
        "\u200b" + HEX,
        "refuse",
    ),
    (
        "subject/hex64_zero_width_mid",
        {"decision": "allow", "subject": HEX[:32] + "\u200b" + HEX[32:]},
        HEX[:32] + "\u200b" + HEX[32:],
        "refuse",
    ),
    (
        "subject/0x_hex64_zero_width",
        {"decision": "allow", "subject": "0x" + HEX[:32] + "\u200b" + HEX[32:]},
        "0x" + HEX[:32] + "\u200b" + HEX[32:],
        "refuse",
    ),
    (
        "subject/hex64_bom",
        {"decision": "allow", "subject": "\ufeff" + HEX},
        "\ufeff" + HEX,
        "refuse",
    ),
    (
        "subject/hex64_key_prefix",
        {"decision": "allow", "subject": "key=" + HEX},
        "key=" + HEX,
        "refuse",
    ),
    (
        "subject/base58_zero_width",
        {"decision": "allow", "subject": B58[:40] + "\u200b" + B58[40:]},
        B58[:40] + "\u200b" + B58[40:],
        "refuse",
    ),
    (
        "subject/mnemonic24_zero_width",
        {"decision": "allow", "subject": "\u200b".join(["abandon"] * 24)},
        "\u200b".join(["abandon"] * 24),
        "refuse",
    ),
    (
        "subject/mnemonic24_period",
        {"decision": "allow", "subject": MN24 + "."},
        MN24 + ".",
        "refuse",
    ),
    (
        "note/mnemonic12_quoted",
        {"decision": "allow", "subject": "tx", "note": f'"{MN12}"'},
        f'"{MN12}"',
        "refuse",
    ),
    (
        "note/json_array_64_bytes",
        {"decision": "allow", "subject": "tx", "note": JSON64},
        JSON64,
        "refuse",
    ),
    ("decision/hex64", {"decision": HEX, "subject": "tx"}, HEX, "refuse"),
    # controls — must be accepted and logged
    (
        "control/thai_subject",
        {"decision": "allow", "subject": "ทบทวนสัญญา"},
        "ทบทวนสัญญา",
        "accept",
    ),
    (
        "control/emoji_subject",
        {"decision": "allow", "subject": "review ✅ 🚀"},
        "review ✅ 🚀",
        "accept",
    ),
    (
        "control/thai_note",
        {
            "decision": "warn",
            "subject": "tx",
            "note": "ไม่พบความเสี่ยง — อนุมัติให้มนุษย์ตรวจต่อ",
        },
        "ไม่พบความเสี่ยง — อนุมัติให้มนุษย์ตรวจต่อ",
        "accept",
    ),
]


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r2b-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    rows = []
    try:
        client = MCPStdioClient(
            [
                str(ROOT / ".venv" / "bin" / "python"),
                "-m",
                "axis_mcp.departments.web3_mcp",
            ],
            cwd=ROOT,
            env={"SOLOCORP_WEB3_DIR": str(web3), "SOLOCORP_WEB3_NOW": NOW},
            startup_timeout=60,
        )
        try:
            for label, args, sentinel, intent in PROBES:
                before = records(reviews)
                data = call(client, "web3_review_log", args)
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
                rows.append(
                    {
                        "probe": label,
                        "intent": intent,
                        "error": data.get("error") if isinstance(data, dict) else None,
                        "echoed": echoed,
                        "persisted": persisted,
                        "new_lines": len(new),
                    }
                )
            # read-path classification for the new detector
            for label, tool, args, sentinel in [
                (
                    "address/0x_hex64",
                    "web3_address_check",
                    {"address": "0x" + HEX, "chain": "ethereum"},
                    "0x" + HEX,
                ),
                (
                    "address/0X_hex64",
                    "web3_address_check",
                    {"address": "0X" + HEX, "chain": "ethereum"},
                    "0X" + HEX,
                ),
                (
                    "address/base58_64",
                    "web3_address_check",
                    {"address": B58, "chain": "solana"},
                    B58,
                ),
                (
                    "preflight/0x_hex64",
                    "web3_transaction_preflight",
                    {"chain": "ethereum", "to": "0x" + HEX},
                    "0x" + HEX,
                ),
            ]:
                data = call(client, tool, args)
                rows.append(
                    {
                        "probe": label,
                        "intent": "classify",
                        "error": data.get("error") if isinstance(data, dict) else None,
                        "echoed": sentinel in json.dumps(data, ensure_ascii=False),
                        "persisted": False,
                        "new_lines": 0,
                    }
                )
        finally:
            client.close()
        leaked = [
            r
            for r in rows
            if r["intent"] == "refuse" and (r["echoed"] or r["persisted"])
        ]
        controls_ok = all(
            r["error"] is None and r["persisted"]
            for r in rows
            if r["intent"] == "accept"
        )
        payload = {
            "leak_count": len(leaked),
            "controls_ok": controls_ok,
            "rows": rows,
        }
        (OUT / "probes-round2.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        for row in rows:
            if row["intent"] == "refuse":
                status = (
                    "LEAK"
                    if (row["echoed"] or row["persisted"])
                    else ("ok" if row["error"] == "secret_refused" else "?")
                )
                print(
                    f"{row['probe']:34} error={str(row['error']):16} echo={row['echoed']!s:5} persist={row['persisted']!s:5} {status}"
                )
            elif row["intent"] == "accept":
                print(
                    f"{row['probe']:34} error={str(row['error']):16} echo={row['echoed']!s:5} persist={row['persisted']!s:5} {'ok' if row['persisted'] else 'FAIL'}"
                )
            else:
                print(
                    f"{row['probe']:34} error={str(row['error']):16} echo={row['echoed']!s:5}"
                )
        print(f"\nleak_count={len(leaked)} controls_ok={controls_ok}")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
