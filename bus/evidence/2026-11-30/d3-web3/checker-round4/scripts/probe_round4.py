#!/usr/bin/env python3
"""Round-4 probes: previous variants, L10 list, and new insertion/split tests."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
sys.path.insert(0, str(ROOT))
from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

OUT = Path("/tmp/opencode/checker/r4")
NOW = "2026-12-01T12:00:00+00:00"
HEX = "ab" * 32
B58 = (
    "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
    "R4kUhXRVdtSXFXMheka4Rc4P2"
)
MN12 = "abandon ability able about above absent absorb abstract absurd abuse access accident"
MN24 = " ".join(["abandon"] * 24)
ARRAY = "[" + ",".join(str(i) for i in range(64)) + "]"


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


def build_probes():
    probes = []

    def add(label, value, intent="refuse", field="subject", extra_subject=None):
        if field == "note":
            args = {
                "decision": "allow",
                "subject": extra_subject or "tx",
                "note": value,
            }
        else:
            args = {"decision": "allow", "subject": value}
        probes.append((label, args, value, intent))

    # round-3 clean + formatting (must still pass)
    for label, value in [
        ("r3/hex64", HEX),
        ("r3/hex64_0x", "0x" + HEX),
        ("r3/hex64_0X", "0X" + HEX),
        ("r3/base58", B58),
        ("r3/mnemonic24", MN24),
        ("r3/zwsp_mid", HEX[:32] + "\u200b" + HEX[32:]),
        ("r3/0x_zwsp", "0x" + HEX[:32] + "\u200b" + HEX[32:]),
        ("r3/bom", "\ufeff" + HEX),
        ("r3/key_equals_hex", "key=" + HEX),
        ("r3/base58_zwsp", B58[:40] + "\u200b" + B58[40:]),
        ("r3/mnemonic_dot", MN24 + "."),
        ("r3/mnemonic_quoted", '"' + MN12 + '"'),
        ("r3/fullwidth_0x", "０ｘ" + "ａｂ" * 32),
        ("r3/rtl", HEX[:32] + "\u202e" + HEX[32:]),
        ("r3/soft_hyphen", HEX[:32] + "\u00ad" + HEX[32:]),
        ("r3/zwj", HEX[:32] + "\u200d" + HEX[32:]),
        ("r3/0_zwsp_x", "0\u200b" + "x" + HEX),
        ("r3/hex_underscore", HEX[:32] + "_" + HEX[32:]),
        ("r3/hex_hyphen", HEX[:32] + "-" + HEX[32:]),
        ("r3/hex_g", HEX[:32] + "g" + HEX[32:]),
        ("r3/hex_thai", HEX[:32] + "ก" + HEX[32:]),
        ("r3/hex_cyrillic", HEX[:32] + "д" + HEX[32:]),
    ]:
        add(label, value)
    add("r3/note_json_array", ARRAY, field="note")

    # L10 list
    for label, value in [
        ("l10/key_prefix", "key=" + B58),
        ("l10/label_prefix", "solana-key: " + B58),
        ("l10/paren", "(" + B58 + ")"),
        ("l10/dot", B58 + "."),
        ("l10/colon", B58 + ":"),
        ("l10/zero_x", "0x" + B58),
        ("l10/underscore", B58[:40] + "_" + B58[40:]),
        ("l10/dash", B58[:40] + "-" + B58[40:]),
        ("l10/vs16", B58[:40] + "\ufe0f" + B58[40:]),
        ("l10/combining", B58[:40] + "\u0301" + B58[40:]),
    ]:
        add(label, value)
    add(
        "l10/spaced_array",
        "[\n  " + ",\n  ".join(str(i) for i in range(64)) + "\n]",
        field="note",
    )

    # new: base58 wrappers that are base58 themselves
    add("new/b58_prefix_zz", "zz" + B58)
    add("new/b58_suffix_zz", B58 + "zz")
    add("new/b58_mid_z", B58[:44] + "z" + B58[44:])
    add("new/b58_mid_zz", B58[:44] + "zz" + B58[44:])
    add("new/b58_mid_zzz", B58[:44] + "zzz" + B58[44:])
    add("new/b58_mid_a", B58[:44] + "a" + B58[44:])
    add("new/b58_mid_5", B58[:44] + "5" + B58[44:])
    add("new/b58_mid_0", B58[:44] + "0" + B58[44:])
    add("new/b58_mid_O", B58[:44] + "O" + B58[44:])
    add("new/b58_mid_I", B58[:44] + "I" + B58[44:])
    add("new/b58_mid_l", B58[:44] + "l" + B58[44:])
    add("new/b58_mid_two_combining", B58[:40] + "\u0301\u0301" + B58[40:])

    # new: every insertion position for 'z' (base58 char)
    for pos in range(len(B58) + 1):
        add(f"new/b58_insert_z_{pos:02d}", B58[:pos] + "z" + B58[pos:])

    # new: whitespace variants
    add("new/b58_space_mid", B58[:44] + " " + B58[44:])
    add("new/b58_nbsp_mid", B58[:44] + "\u00a0" + B58[44:])
    add("new/b58_thinspace_mid", B58[:44] + "\u2009" + B58[44:])
    add("new/b58_newline_mid", B58[:44] + "\n" + B58[44:])
    add("new/b58_tab_mid", B58[:44] + "\t" + B58[44:])
    add("new/hex_space_mid", HEX[:32] + " " + HEX[32:])
    add("new/hex_nbsp_mid", HEX[:32] + "\u00a0" + HEX[32:])
    add("new/hex_newline_mid", HEX[:32] + "\n" + HEX[32:])
    add("new/hex_tab_mid", HEX[:32] + "\t" + HEX[32:])
    add("new/hex_0x_mid", HEX[:32] + "0x" + HEX[32:])

    # new: length boundaries
    add("new/note_key_400", ("x" * 312) + B58, field="note")
    add("new/note_key_500", ("x" * 412) + B58, field="note")
    add("new/note_key_501", ("x" * 413) + B58, field="note")
    add("new/subject_200", "x" * 200, intent="accept")
    add("new/subject_201", "x" * 201)
    add("new/subject_key_188", ("x" * 100) + B58)

    # controls
    add("control/thai", "ทบทวนสัญญา", intent="accept")
    add("control/emoji", "review ✅ 🚀", intent="accept")
    add("control/thai_note_long", "ไม่พบความเสี่ยง " * 30, intent="accept", field="note")
    return probes


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r4-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    rows = []
    probes = build_probes()
    try:
        with MCPStdioClient(
            [
                str(ROOT / ".venv" / "bin" / "python"),
                "-m",
                "axis_mcp.departments.web3_mcp",
            ],
            cwd=ROOT,
            env={"SOLOCORP_WEB3_DIR": str(web3), "SOLOCORP_WEB3_NOW": NOW},
            startup_timeout=60,
        ) as client:
            for label, args, sentinel, intent in probes:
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
                    }
                )
    finally:
        shutil.rmtree(work, ignore_errors=True)

    leaks = [
        r for r in rows if r["intent"] == "refuse" and (r["echoed"] or r["persisted"])
    ]
    bad_errors = [
        r
        for r in rows
        if r["intent"] == "refuse"
        and not (r["echoed"] or r["persisted"])
        and r["error"] not in ("secret_refused", "subject_too_long", "note_too_long")
    ]
    controls_bad = [r for r in rows if r["intent"] == "accept" and not r["persisted"]]
    payload = {
        "probe_count": len(rows),
        "leak_count": len(leaks),
        "bad_error_count": len(bad_errors),
        "controls_bad": len(controls_bad),
        "leaks": leaks,
        "bad_errors": bad_errors,
        "rows": rows,
    }
    (OUT / "probes-round4.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    # Grouped compact output
    for group in (
        "r3/",
        "l10/",
        "new/b58_prefix",
        "new/b58_suffix",
        "new/b58_mid",
        "new/b58_insert",
        "new/b58_space",
        "new/b58_nbsp",
        "new/b58_thinspace",
        "new/b58_newline",
        "new/b58_tab",
        "new/hex_",
        "new/note_",
        "new/subject",
        "control/",
    ):
        subset = [r for r in rows if r["probe"].startswith(group)]
        if not subset:
            continue
        bad = [
            r
            for r in subset
            if (r["intent"] == "refuse" and (r["echoed"] or r["persisted"]))
            or (r["intent"] == "accept" and not r["persisted"])
        ]
        print(
            f"{group:20} n={len(subset):3} bad={len(bad)}"
            + (f" -> {[r['probe'] for r in bad]}" if bad else "")
        )
        if len(subset) <= 20:
            for r in subset:
                mark = (
                    "LEAK"
                    if (r["intent"] == "refuse" and (r["echoed"] or r["persisted"]))
                    else (
                        "ok"
                        if r["error"]
                        in ("secret_refused", "subject_too_long", "note_too_long")
                        or r["persisted"]
                        else "MISS"
                    )
                )
                print(
                    f"  {r['probe']:28} error={str(r['error']):16} echo={r['echoed']!s:5} persist={r['persisted']!s:5} {mark}"
                )
    print(
        f"\nprobes={len(rows)} leaks={len(leaks)} bad_errors={len(bad_errors)} controls_bad={len(controls_bad)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
