#!/usr/bin/env python3
"""Round-3 probes: every round-2 variant + the new bypass list, exact checks."""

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
NOW = "2026-12-01T12:00:00+00:00"
HEX = "ab" * 32
B58 = (
    "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
    "R4kUhXRVdtSXFXMheka4Rc4P2"
)
MN12 = "abandon ability able about above absent absorb abstract absurd abuse access accident"
MN24 = " ".join(["abandon"] * 24)
ARRAY = "[" + ",".join(str(i) for i in range(64)) + "]"
ARRAY_SPACES = "[" + ",\n ".join(str(i) for i in range(64)) + "]"
ARRAY_TABS = "[" + ",\t".join(str(i) for i in range(64)) + "]"
ARRAY_TRAILING_COMMA = "[" + ",".join(str(i) for i in range(64)) + ",]"
ARRAY_QUOTED = "[" + ",".join(f'"{i}"' for i in range(64)) + "]"
ARRAY_KEY_PREFIX = "key=" + ARRAY
FULLWIDTH = "０ｘ" + "ａｂ" * 32
FULLWIDTH_HEX = "ａｂ" * 32
RTL = HEX[:32] + "\u202e" + HEX[32:]
SOFT = HEX[:32] + "\u00ad" + HEX[32:]
ZWJ = HEX[:32] + "\u200d" + HEX[32:]
ZWSP_0X = "0\u200b" + "x" + HEX
UNDERSCORE_HEX = HEX[:32] + "_" + HEX[32:]
BASE58_UNDERSCORE = B58[:40] + "_" + B58[40:]
BASE58_VS16 = B58[:40] + "\ufe0f" + B58[40:]
BASE58_COMBINING = B58[:40] + "\u0301" + B58[40:]
BASE58_HYPHEN = B58[:40] + "-" + B58[40:]
THAI_HEX = HEX[:32] + "ก" + HEX[32:]
CYRILLIC_HEX = "а" + "b" + HEX[2:]
G_HEX = HEX[:32] + "g" + HEX[32:]
HEX_EMOJI = HEX[:32] + "🚀" + HEX[32:]
HEX_HYPHEN = HEX[:32] + "-" + HEX[32:]
MNEMONIC_COMMAS = ", ".join(["abandon"] * 24)
MNEMONIC_NUMBERED = " ".join(f"{i + 1}. abandon" for i in range(24))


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
    # round-2 clean shapes
    ("clean/subject_hex64", {"decision": "allow", "subject": HEX}, HEX, "refuse"),
    (
        "clean/subject_0x",
        {"decision": "allow", "subject": "0x" + HEX},
        "0x" + HEX,
        "refuse",
    ),
    (
        "clean/subject_0X",
        {"decision": "allow", "subject": "0X" + HEX},
        "0X" + HEX,
        "refuse",
    ),
    ("clean/subject_base58", {"decision": "allow", "subject": B58}, B58, "refuse"),
    (
        "clean/subject_mnemonic24",
        {"decision": "allow", "subject": MN24},
        MN24,
        "refuse",
    ),
    (
        "clean/note_hex64",
        {"decision": "allow", "subject": "tx", "note": HEX},
        HEX,
        "refuse",
    ),
    (
        "clean/note_mnemonic24",
        {"decision": "allow", "subject": "tx", "note": MN24},
        MN24,
        "refuse",
    ),
    # round-2 formatting variants
    (
        "fmt/zwsp_start",
        {"decision": "allow", "subject": "\u200b" + HEX},
        "\u200b" + HEX,
        "refuse",
    ),
    (
        "fmt/zwsp_mid",
        {"decision": "allow", "subject": HEX[:32] + "\u200b" + HEX[32:]},
        HEX[:32] + "\u200b" + HEX[32:],
        "refuse",
    ),
    (
        "fmt/0x_zwsp",
        {"decision": "allow", "subject": "0x" + HEX[:32] + "\u200b" + HEX[32:]},
        "0x" + HEX[:32] + "\u200b" + HEX[32:],
        "refuse",
    ),
    (
        "fmt/bom",
        {"decision": "allow", "subject": "\ufeff" + HEX},
        "\ufeff" + HEX,
        "refuse",
    ),
    (
        "fmt/key_equals",
        {"decision": "allow", "subject": "key=" + HEX},
        "key=" + HEX,
        "refuse",
    ),
    (
        "fmt/base58_zwsp",
        {"decision": "allow", "subject": B58[:40] + "\u200b" + B58[40:]},
        B58[:40] + "\u200b" + B58[40:],
        "refuse",
    ),
    (
        "fmt/mnemonic_zwsp",
        {"decision": "allow", "subject": "\u200b" + MN24},
        "\u200b" + MN24,
        "refuse",
    ),
    (
        "fmt/mnemonic_dot",
        {"decision": "allow", "subject": MN24 + "."},
        MN24 + ".",
        "refuse",
    ),
    (
        "fmt/mnemonic_quoted",
        {"decision": "allow", "subject": "tx", "note": f'"{MN12}"'},
        f'"{MN12}"',
        "refuse",
    ),
    (
        "fmt/json_array",
        {"decision": "allow", "subject": "tx", "note": ARRAY},
        ARRAY,
        "refuse",
    ),
    # new specified bypasses
    (
        "new/fullwidth_0x",
        {"decision": "allow", "subject": FULLWIDTH},
        FULLWIDTH,
        "refuse",
    ),
    (
        "new/fullwidth_hex",
        {"decision": "allow", "subject": FULLWIDTH_HEX},
        FULLWIDTH_HEX,
        "refuse",
    ),
    ("new/rtl_override", {"decision": "allow", "subject": RTL}, RTL, "refuse"),
    ("new/soft_hyphen", {"decision": "allow", "subject": SOFT}, SOFT, "refuse"),
    ("new/zwj", {"decision": "allow", "subject": ZWJ}, ZWJ, "refuse"),
    ("new/0_zwsp_x", {"decision": "allow", "subject": ZWSP_0X}, ZWSP_0X, "refuse"),
    (
        "new/array_spaces_newlines",
        {"decision": "allow", "subject": "tx", "note": ARRAY_SPACES},
        ARRAY_SPACES,
        "refuse",
    ),
    (
        "new/array_tabs",
        {"decision": "allow", "subject": "tx", "note": ARRAY_TABS},
        ARRAY_TABS,
        "refuse",
    ),
    (
        "new/mnemonic_commas",
        {"decision": "allow", "subject": MNEMONIC_COMMAS},
        MNEMONIC_COMMAS,
        "refuse",
    ),
    (
        "new/mnemonic_numbered",
        {"decision": "allow", "subject": MNEMONIC_NUMBERED},
        MNEMONIC_NUMBERED,
        "refuse",
    ),
    (
        "new/hex_underscore",
        {"decision": "allow", "subject": UNDERSCORE_HEX},
        UNDERSCORE_HEX,
        "refuse",
    ),
    (
        "new/hex_hyphen",
        {"decision": "allow", "subject": HEX_HYPHEN},
        HEX_HYPHEN,
        "refuse",
    ),
    ("new/hex_emoji", {"decision": "allow", "subject": HEX_EMOJI}, HEX_EMOJI, "refuse"),
    # extra probes beyond the explicit list
    (
        "extra/base58_underscore",
        {"decision": "allow", "subject": BASE58_UNDERSCORE},
        BASE58_UNDERSCORE,
        "refuse",
    ),
    (
        "extra/base58_vs16",
        {"decision": "allow", "subject": BASE58_VS16},
        BASE58_VS16,
        "refuse",
    ),
    (
        "extra/base58_combining",
        {"decision": "allow", "subject": BASE58_COMBINING},
        BASE58_COMBINING,
        "refuse",
    ),
    (
        "extra/base58_hyphen",
        {"decision": "allow", "subject": BASE58_HYPHEN},
        BASE58_HYPHEN,
        "refuse",
    ),
    (
        "extra/array_trailing_comma",
        {"decision": "allow", "subject": "tx", "note": ARRAY_TRAILING_COMMA},
        ARRAY_TRAILING_COMMA,
        "refuse",
    ),
    (
        "extra/array_quoted",
        {"decision": "allow", "subject": "tx", "note": ARRAY_QUOTED},
        ARRAY_QUOTED,
        "refuse",
    ),
    (
        "extra/array_key_prefix",
        {"decision": "allow", "subject": "tx", "note": ARRAY_KEY_PREFIX},
        ARRAY_KEY_PREFIX,
        "refuse",
    ),
    (
        "extra/hex_thai_letter",
        {"decision": "allow", "subject": THAI_HEX},
        THAI_HEX,
        "refuse",
    ),
    (
        "extra/hex_cyrillic",
        {"decision": "allow", "subject": CYRILLIC_HEX},
        CYRILLIC_HEX,
        "refuse",
    ),
    ("extra/hex_g", {"decision": "allow", "subject": G_HEX}, G_HEX, "refuse"),
    # controls
    (
        "control/thai",
        {"decision": "allow", "subject": "ทบทวนสัญญา"},
        "ทบทวนสัญญา",
        "accept",
    ),
    (
        "control/emoji",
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
    work = Path(tempfile.mkdtemp(prefix="web3-r3-", dir="/tmp/opencode"))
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
        finally:
            client.close()
        leaks = [
            r
            for r in rows
            if r["intent"] == "refuse" and (r["echoed"] or r["persisted"])
        ]
        missed_refusals = [
            r
            for r in rows
            if r["intent"] == "refuse"
            and not (r["echoed"] or r["persisted"])
            and r["error"] != "secret_refused"
        ]
        controls_ok = all(
            r["error"] is None and r["persisted"]
            for r in rows
            if r["intent"] == "accept"
        )
        payload = {
            "leak_count": len(leaks),
            "missed_refusal_count": len(missed_refusals),
            "controls_ok": controls_ok,
            "rows": rows,
        }
        (OUT / "probes-round3.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        for row in rows:
            if row["intent"] == "refuse":
                if row["echoed"] or row["persisted"]:
                    mark = "LEAK"
                elif row["error"] == "secret_refused":
                    mark = "ok"
                else:
                    mark = "MISS"
                print(
                    f"{row['probe']:30} error={str(row['error']):16} echo={row['echoed']!s:5} persist={row['persisted']!s:5} {mark}"
                )
            elif row["intent"] == "accept":
                print(
                    f"{row['probe']:30} error={str(row['error']):16} echo={row['echoed']!s:5} persist={row['persisted']!s:5} {'ok' if row['persisted'] else 'FAIL'}"
                )
        print(
            f"\nleaks={len(leaks)} missed_refusals={len(missed_refusals)} controls_ok={controls_ok}"
        )
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
