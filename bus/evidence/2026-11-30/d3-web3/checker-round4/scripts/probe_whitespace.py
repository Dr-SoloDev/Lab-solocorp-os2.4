#!/usr/bin/env python3
"""Round-4 follow-up: whitespace-separated keys and length boundaries."""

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
HEX = "ab" * 32
B58 = (
    "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
    "R4kUhXRVdtSXFXMheka4Rc4P2"
)
WHITESPACE = {
    "space_U0020": "\u0020",
    "nbsp_U00A0": "\u00a0",
    "ogham_U1680": "\u1680",
    "enquad_U2000": "\u2000",
    "emspace_U2003": "\u2003",
    "figspace_U2007": "\u2007",
    "thinspace_U2009": "\u2009",
    "hairspace_U200A": "\u200a",
    "linesep_U2028": "\u2028",
    "parasep_U2029": "\u2029",
    "newline_U000A": "\n",
    "tab_U0009": "\t",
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


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r4ws-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    probes = []
    for name, ws in WHITESPACE.items():
        probes.append(
            (
                f"b58_split_{name}",
                {"decision": "allow", "subject": B58[:44] + ws + B58[44:]},
                B58[:44] + ws + B58[44:],
            )
        )
        probes.append(
            (
                f"hex_split_{name}",
                {"decision": "allow", "subject": HEX[:32] + ws + HEX[32:]},
                HEX[:32] + ws + HEX[32:],
            )
        )
    # true note-length boundaries (B58 is 87 chars)
    probes.append(
        (
            "note_500_key",
            {"decision": "allow", "subject": "tx", "note": ("x" * 413) + B58},
            ("x" * 413) + B58,
        )
    )
    probes.append(
        (
            "note_501_key",
            {"decision": "allow", "subject": "tx", "note": ("x" * 414) + B58},
            ("x" * 414) + B58,
        )
    )
    probes.append(
        ("subject_201", {"decision": "allow", "subject": "x" * 201}, "x" * 201)
    )
    probes.append(
        (
            "subject_200_plain_words",
            {"decision": "allow", "subject": (" բառ" * 40).strip()},
            (" բառ" * 40).strip(),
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
    (OUT / "probes-round4-whitespace.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for row in results:
        mark = ""
        if row["intent"] == "refuse" and (row["echoed"] or row["persisted"]):
            mark = "LEAK"
        elif row["intent"] == "refuse" and row["error"] in (
            "secret_refused",
            "note_too_long",
            "subject_too_long",
        ):
            mark = "ok"
        elif row["intent"] == "accept" and row["persisted"]:
            mark = "ok"
        else:
            mark = "?"
        print(
            f"{row['case']:30} len={row['length']:3} error={str(row['error']):16} echo={row['echoed']!s:5} persist={row['persisted']!s:5} {mark}"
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
