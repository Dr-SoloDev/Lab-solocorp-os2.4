#!/usr/bin/env python3
"""Round-5 probes: whitespace splits, mixed separators, wrappers, lengths."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
sys.path.insert(0, str(ROOT))
from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

OUT = Path("/tmp/opencode/checker/r5")
HEX = "ab" * 32
B58 = (
    "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
    "R4kUhXRVdtSXFXMheka4Rc4P2"
)
MN24 = " ".join(["abandon"] * 24)
WS = {
    "space": "\u0020",
    "nbsp": "\u00a0",
    "thin": "\u2009",
    "line_sep": "\u2028",
    "ogham": "\u1680",
    "enquad": "\u2000",
    "figspace": "\u2007",
}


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


def build():
    probes = []

    def add(label, value, intent="refuse", field="subject", subject="tx"):
        args = (
            {"decision": "allow", "subject": subject, "note": value}
            if field == "note"
            else {"decision": "allow", "subject": value}
        )
        probes.append((label, args, value, intent))

    # A. whitespace splits (should pass now)
    for name, ws in WS.items():
        add(f"ws/b58_{name}", B58[:44] + ws + B58[44:])
        add(f"ws/hex_{name}", HEX[:32] + ws + HEX[32:])
    # B. requested variants
    add("task/two_ws_b58", B58[:29] + " " + "\u00a0" + B58[29:])
    add("task/two_ws_hex", HEX[:21] + " " + "\u2009" + HEX[21:])
    add("task/three_parts_b58", B58[:29] + " " + B58[29:58] + " " + B58[58:])
    add("task/three_parts_hex", " ".join(HEX[i : i + 16] for i in range(0, 64, 16)))
    add("task/four_parts_hex", " ".join(HEX[i : i + 16] for i in range(0, 64, 16)))
    add("task/zwsp_b58", B58[:29] + "\u200b" + B58[29:])
    add("task/zwsp_parts_b58", B58[:20] + "\u200b " + B58[20:40] + "\u200b " + B58[40:])
    add("task/hex_commas4", ",".join(HEX[i : i + 4] for i in range(0, 64, 4)))
    add("task/hex_underscores4", "_".join(HEX[i : i + 4] for i in range(0, 64, 4)))
    add("task/b58_dashes", "-".join(B58[i : i + 20] for i in range(0, 87, 20)))
    add("task/b58_underscores", "_".join(B58[i : i + 20] for i in range(0, 87, 20)))
    add("task/key_eq_space_b58", "key = " + B58)
    add("task/key_eq_space_hex", "key = " + HEX)
    # C. mixed separators + spaces (new probes)
    add("mix/hex_colon_space", HEX[:32] + " : " + HEX[32:])
    add("mix/hex_pipe_space", HEX[:32] + " | " + HEX[32:])
    add("mix/hex_slash_space", HEX[:32] + " / " + HEX[32:])
    add("mix/hex_dot_space", HEX[:32] + " . " + HEX[32:])
    add("mix/hex_0x_space", HEX[:32] + " 0x " + HEX[32:])
    add("mix/hex_g_space", HEX[:32] + " g " + HEX[32:])
    add("mix/b58_dash_space", B58[:29] + " - " + B58[29:58] + " - " + B58[58:])
    add("mix/b58_underscore_space", B58[:29] + " _ " + B58[29:58] + " _ " + B58[58:])
    add("mix/b58_colon_space", B58[:44] + " : " + B58[44:])
    add("mix/b58_pipe_space", B58[:44] + " | " + B58[44:])
    add("mix/b58_slash_space", B58[:44] + " / " + B58[44:])
    add("mix/b58_0x_space", B58[:44] + " 0x " + B58[44:])
    add("mix/b58_z_space", B58[:44] + " z " + B58[44:])
    add("mix/key_eq_split_hex", "key = " + HEX[:32] + " " + HEX[32:])
    add("mix/key_eq_split_b58", "key = " + B58[:44] + " " + B58[44:])
    # D. lengths and controls
    add("len/note_500_key", ("x" * 413) + B58, field="note")
    add("len/note_501_key", ("x" * 414) + B58, field="note")
    add("len/subject_201", "x" * 201)
    add("len/subject_200_words", (" บาท" * 40).strip(), intent="accept")
    add("control/thai", "ทบทวนสัญญา", intent="accept")
    add("control/emoji", "review ✅ 🚀", intent="accept")
    add(
        "control/thai_note",
        "ไม่พบความเสี่ยง — อนุมัติให้มนุษย์ตรวจต่อ",
        intent="accept",
        field="note",
    )
    return probes


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r5-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    rows = []
    probes = build()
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
            for label, args, sentinel, intent in probes:
                before = records(reviews)
                try:
                    data = decode(client.call_tool("web3_review_log", args))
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
    missing = [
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
        "missing_error_count": len(missing),
        "controls_bad": len(controls_bad),
        "leaks": leaks,
        "missing": missing,
        "rows": rows,
    }
    (OUT / "probes-round5.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for group in ("ws/", "task/", "mix/", "len/", "control/"):
        subset = [r for r in rows if r["probe"].startswith(group)]
        bad = [
            r
            for r in subset
            if (r["intent"] == "refuse" and (r["echoed"] or r["persisted"]))
            or (r["intent"] == "accept" and not r["persisted"])
        ]
        print(
            f"{group:10} n={len(subset):3} bad={len(bad)}"
            + (f" -> {[r['probe'] for r in bad]}" if bad else "")
        )
        for r in subset:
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
            if mark != "ok":
                print(
                    f"  {r['probe']:32} error={str(r['error']):16} echo={r['echoed']!s:5} persist={r['persisted']!s:5} {mark}"
                )
    print(
        f"\nprobes={len(rows)} leaks={len(leaks)} missing={len(missing)} controls_bad={len(controls_bad)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
