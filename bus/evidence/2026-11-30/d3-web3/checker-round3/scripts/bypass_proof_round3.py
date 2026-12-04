#!/usr/bin/env python3
"""Round-3 bypass proof: base58 wrappers/punctuation and an alnum insertion."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
sys.path.insert(0, str(ROOT))
from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

OUT = (
    ROOT
    / "bus"
    / "evidence"
    / "2026-11-30"
    / "d3-web3"
    / "checker-round3"
    / "bypass-proof"
)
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


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-r3proof-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    cases = [
        ("base58_clean", B58, False),
        ("base58_key_equals", "key=" + B58, True),
        ("base58_solana_label", "solana-key: " + B58, True),
        ("base58_parens", "(" + B58 + ")", True),
        ("base58_period", B58 + ".", True),
        ("base58_colon", B58 + ":", True),
        ("base58_0x_prefix", "0x" + B58, True),
        ("base58_underscore", B58[:40] + "_" + B58[40:], True),
        ("base58_vs16", B58[:40] + "\ufe0f" + B58[40:], True),
        ("base58_zwsp_control", B58[:40] + "\u200b" + B58[40:], False),
        ("hex_g_mid", HEX[:32] + "g" + HEX[32:], True),
        ("hex_zwsp_control", HEX[:32] + "\u200b" + HEX[32:], False),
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
            for name, value, expect_leak in cases:
                before = reviews.read_bytes()
                try:
                    data = decode(
                        client.call_tool(
                            "web3_review_log", {"decision": "allow", "subject": value}
                        )
                    )
                except MCPStdioError as exc:
                    data = {"error": "tool_raised", "message": str(exc)[:300]}
                after = reviews.read_bytes()
                record = data.get("record") if isinstance(data, dict) else None
                results.append(
                    {
                        "case": name,
                        "error": data.get("error") if isinstance(data, dict) else None,
                        "echoed": bool(record)
                        and (
                            record.get("subject") == value
                            or record.get("note") == value
                        ),
                        "persisted": value in after.decode("utf-8"),
                        "log_delta": len(after) - len(before),
                        "expected_leak": expect_leak,
                    }
                )
        log_bytes = reviews.read_bytes()
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "reviews.jsonl").write_bytes(log_bytes)
        payload = {
            "cases": results,
            "log_sha256": hashlib.sha256(log_bytes).hexdigest(),
            "log_bytes": len(log_bytes),
            "leaks": [r["case"] for r in results if r["persisted"]],
            "refused": [r["case"] for r in results if r["error"] == "secret_refused"],
        }
        (OUT / "proof.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
