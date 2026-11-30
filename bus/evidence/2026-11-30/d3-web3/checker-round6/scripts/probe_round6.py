#!/usr/bin/env python3
"""Round-6 probes: density-window detector — separators, inserted letters, gaps, prose, perf."""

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


def build():
    probes = []

    def add(label, value, intent="refuse", field="subject", subject="tx"):
        args = (
            {"decision": "allow", "subject": subject, "note": value}
            if field == "note"
            else {"decision": "allow", "subject": value}
        )
        probes.append((label, args, value, intent))

    # A. round-5 leaks (should now pass)
    add("r5/b58_dash_space", B58[:29] + " - " + B58[29:58] + " - " + B58[58:])
    add("r5/b58_underscore_space", B58[:29] + " _ " + B58[29:58] + " _ " + B58[58:])
    add("r5/b58_colon_space", B58[:44] + " : " + B58[44:])
    add("r5/b58_pipe_space", B58[:44] + " | " + B58[44:])
    add("r5/b58_slash_space", B58[:44] + " / " + B58[44:])
    add("r5/b58_0x_space", B58[:44] + " 0x " + B58[44:])
    add("r5/hex_colon_space", HEX[:32] + " : " + HEX[32:])
    add("r5/hex_pipe_space", HEX[:32] + " | " + HEX[32:])
    add("r5/hex_slash_space", HEX[:32] + " / " + HEX[32:])
    add("r5/hex_dot_space", HEX[:32] + " . " + HEX[32:])
    add("r5/hex_0x_space", HEX[:32] + " 0x " + HEX[32:])
    add("r5/hex_g_space", HEX[:32] + " g " + HEX[32:])
    add("r5/key_eq_split_hex", "key = " + HEX[:32] + " " + HEX[32:])
    add("r5/key_eq_split_b58", "key = " + B58[:44] + " " + B58[44:])

    # B. task list
    for ch in ("a", "z", "Q"):
        add(f"task/b58_insert_{ch}", B58[:30] + ch + B58[30:])
        add(f"task/hex_insert_{ch}", HEX[:32] + ch + HEX[32:])
    add("task/b58_emoji", B58[:44] + " 🚀 " + B58[44:])
    add("task/hex_emoji", HEX[:32] + " 🚀 " + HEX[32:])
    add("task/b58_word_and", B58[:30] + " and " + B58[30:])
    add("task/hex_word_and", HEX[:32] + " and " + HEX[32:])
    add("task/b58_5chunks_space", " ".join(B58[i : i + 18] for i in range(0, 87, 18)))
    add("task/b58_8chunks_dash", " - ".join(B58[i : i + 11] for i in range(0, 87, 11)))
    add("task/hex_5chunks_space", " ".join(HEX[i : i + 13] for i in range(0, 64, 13)))
    add("task/hex_8chunks_dash", " - ".join(HEX[i : i + 8] for i in range(0, 64, 8)))
    add("task/b58_wrap_0x", "0x" + B58)
    add(
        "task/hex_0x_each_chunk",
        " ".join("0x" + HEX[i : i + 8] for i in range(0, 64, 8)),
    )
    add("task/b58_insert_l_o", B58[:30] + "lo" + B58[30:])

    # C. spacing / long junk (limitation probes)
    add("gap/b58_100", B58[:30] + ("#" * 100) + B58[30:])
    add("gap/b58_140", B58[:30] + ("#" * 140) + B58[30:])
    add("gap/b58_150", B58[:30] + ("#" * 150) + B58[30:])
    add("gap/hex_100", HEX[:32] + ("#" * 100) + HEX[32:])
    add("gap/hex_140", HEX[:32] + ("#" * 140) + HEX[32:])
    add("gap/hex_150", HEX[:32] + ("#" * 150) + HEX[32:])
    add("gap/b58_word50", B58[:30] + " " + ("x" * 50) + " " + B58[30:])
    add("gap/hex_word50", HEX[:32] + " " + ("x" * 50) + " " + HEX[32:])

    # D. prose / false positives
    prose_en = (
        "the quick brown fox jumps over the lazy dog and keeps running across the field "
        * 7
    )[:480]
    prose_th = ("การทบทวนสัญญาโดยไม่พบความเสี่ยงและอนุมัติให้มนุษย์ตรวจต่อ " * 10)[:300]
    add("prose/en_480", prose_en, intent="accept", field="note")
    add("prose/th_300", prose_th, intent="accept", field="note")
    add("prose/emoji", "review ✅ 🚀 " * 20, intent="accept", field="note")
    add(
        "prose/en_subject_200",
        ("the quick brown fox jumps over the lazy dog " * 5)[:200],
        intent="accept",
    )
    add(
        "fp/hex_hash_in_sentence",
        "please review tx 0x" + "ab" * 32 + " before signing",
        intent="refuse",
    )
    # fp/b58_blob_200 is measured separately (density-window worst case).

    # E. length boundaries
    add("len/note_500_key", ("y" * 413) + B58, field="note")
    add("len/note_501_key", ("y" * 414) + B58, field="note")
    add("len/subject_201", "x" * 201)
    add("control/thai", "ทบทวนสัญญา", intent="accept")
    add("control/emoji", "review ✅ 🚀", intent="accept")
    return probes


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r6-", dir="/tmp/opencode"))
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
                started = time.perf_counter()
                try:
                    data = decode(client.call_tool("web3_review_log", args, timeout=60))
                    timed_out = False
                except MCPStdioError as exc:
                    data = {"error": "tool_raised", "message": str(exc)[:300]}
                    timed_out = "timed out" in str(exc).lower()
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
                rows.append(
                    {
                        "probe": label,
                        "intent": intent,
                        "error": data.get("error") if isinstance(data, dict) else None,
                        "echoed": echoed,
                        "persisted": persisted,
                        "elapsed_ms": elapsed,
                        "timed_out": timed_out,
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
    (OUT / "probes-round6.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for group in ("r5/", "task/", "gap/", "prose/", "fp/", "len/", "control/"):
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
            if mark != "ok" or r["elapsed_ms"] > 1000:
                print(
                    f"  {r['probe']:30} error={str(r['error']):16} echo={r['echoed']!s:5} persist={r['persisted']!s:5} {r['elapsed_ms']:8.1f}ms {mark}"
                )
    print(
        f"\nprobes={len(rows)} leaks={len(leaks)} missing={len(missing)} controls_bad={len(controls_bad)}"
    )
    slow = sorted(
        (r for r in rows if r["elapsed_ms"] > 1000), key=lambda r: -r["elapsed_ms"]
    )
    for r in slow:
        print(f"SLOW {r['elapsed_ms']:9.1f}ms {r['probe']} timed_out={r['timed_out']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
