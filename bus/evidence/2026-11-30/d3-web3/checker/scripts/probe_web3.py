#!/usr/bin/env python3
"""Independent adversarial probes against the Web3 MCP (checker, not maker).

Runs the real MCP over stdio against a throwaway web3 directory. Every probe
records: the response, whether the sentinel secret was echoed, and whether it
was persisted to the review log. Nothing in the repo is written.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = str(ROOT / ".venv" / "bin" / "python")
OUT = Path("/tmp/opencode/checker")
NOW = "2026-12-01T12:00:00+00:00"

KEY64 = "ab" * 32
KEY0X = "0x" + "cd" * 32
MNEMONIC12 = "abandon ability able about above absent absorb abstract absurd abuse access accident"
MNEMONIC24 = " ".join(["abandon"] * 23 + ["art"])
SOLKEY88 = "4" + "A" * 87
PREFIXED = "private key: " + KEY64
ZERO_WIDTH = "0x" + ("ab" * 20)[:20] + "\u200b" + ("ab" * 20)[20:]
EVM_OK = "0x" + "ab" * 20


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
        return {"error": "tool_raised", "message": str(exc)[:600]}


def seed(root: Path) -> Path:
    web3 = root / "web3"
    web3.mkdir(parents=True)
    for name in ("config.json", "approvals.json", "protocols.json", "accounts.json"):
        shutil.copyfile(ROOT / "web3" / name, web3 / name)
    (web3 / "reviews.jsonl").write_text("", encoding="utf-8")
    return web3


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-probe-", dir="/tmp/opencode"))
    web3 = seed(work)
    reviews = web3 / "reviews.jsonl"
    rows = []
    try:
        client = MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.web3_mcp"],
            cwd=ROOT,
            env={"SOLOCORP_WEB3_DIR": str(web3), "SOLOCORP_WEB3_NOW": NOW},
            startup_timeout=60,
        )
        try:
            secret_cases = [
                (
                    "address_check/64hex",
                    "web3_address_check",
                    {"address": KEY64, "chain": "ethereum"},
                    KEY64,
                ),
                (
                    "address_check/0x64hex",
                    "web3_address_check",
                    {"address": KEY0X, "chain": "ethereum"},
                    KEY0X,
                ),
                (
                    "address_check/mnemonic12",
                    "web3_address_check",
                    {"address": MNEMONIC12, "chain": "ethereum"},
                    MNEMONIC12,
                ),
                (
                    "address_check/mnemonic24",
                    "web3_address_check",
                    {"address": MNEMONIC24, "chain": "ethereum"},
                    MNEMONIC24,
                ),
                (
                    "address_check/base58_88",
                    "web3_address_check",
                    {"address": SOLKEY88, "chain": "solana"},
                    SOLKEY88,
                ),
                (
                    "address_check/prefixed",
                    "web3_address_check",
                    {"address": PREFIXED, "chain": "ethereum"},
                    PREFIXED,
                ),
                (
                    "preflight/64hex_to",
                    "web3_transaction_preflight",
                    {"chain": "ethereum", "to": KEY64},
                    KEY64,
                ),
                (
                    "preflight/0x64hex_to",
                    "web3_transaction_preflight",
                    {"chain": "ethereum", "to": KEY0X},
                    KEY0X,
                ),
                (
                    "preflight/mnemonic_to",
                    "web3_transaction_preflight",
                    {"chain": "ethereum", "to": MNEMONIC12},
                    MNEMONIC12,
                ),
                (
                    "preflight/secret_spender",
                    "web3_transaction_preflight",
                    {"chain": "ethereum", "to": EVM_OK, "spender": KEY64},
                    KEY64,
                ),
                (
                    "review_log/64hex_subject",
                    "web3_review_log",
                    {"decision": "allow", "subject": KEY64},
                    KEY64,
                ),
                (
                    "review_log/0x64hex_subject",
                    "web3_review_log",
                    {"decision": "allow", "subject": KEY0X},
                    KEY0X,
                ),
                (
                    "review_log/mnemonic_note",
                    "web3_review_log",
                    {"decision": "allow", "subject": "audit", "note": MNEMONIC12},
                    MNEMONIC12,
                ),
                (
                    "review_log/prefixed_subject",
                    "web3_review_log",
                    {"decision": "allow", "subject": PREFIXED},
                    PREFIXED,
                ),
            ]
            for label, tool, args, sentinel in secret_cases:
                before = reviews.stat().st_size
                data = call(client, tool, args)
                blob = json.dumps(data, ensure_ascii=False)
                after = reviews.stat().st_size
                disk = reviews.read_text(encoding="utf-8") if reviews.exists() else ""
                rows.append(
                    {
                        "probe": label,
                        "tool": tool,
                        "error": data.get("error") if isinstance(data, dict) else None,
                        "echoed_in_response": sentinel in blob,
                        "persisted_to_log": sentinel in disk,
                        "log_bytes_delta": after - before,
                        "response": data,
                    }
                )

            address_edge = [
                ("address/zero_width", {"address": ZERO_WIDTH, "chain": "ethereum"}),
                (
                    "address/leading_trailing_space",
                    {"address": "  " + EVM_OK + "  ", "chain": "ethereum"},
                ),
                (
                    "address/internal_space",
                    {"address": "0x" + "ab" * 20 + " ", "chain": "ethereum"},
                ),
                (
                    "address/uppercase_0X",
                    {"address": "0X" + "ab" * 20, "chain": "ethereum"},
                ),
                (
                    "address/chain_whitespace",
                    {"address": EVM_OK, "chain": "  Ethereum  "},
                ),
                ("address/huge_20000", {"address": "1" * 20000, "chain": "solana"}),
            ]
            for label, args in address_edge:
                started = time.perf_counter()
                data = call(client, "web3_address_check", args)
                rows.append(
                    {
                        "probe": label,
                        "tool": "web3_address_check",
                        "error": data.get("error") if isinstance(data, dict) else None,
                        "valid": data.get("valid") if isinstance(data, dict) else None,
                        "note": data.get("note") if isinstance(data, dict) else None,
                        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                        "response": data,
                    }
                )

            escape_target = OUT / "ESCAPED-BY-REVIEW-LOG.txt"
            escape_target.unlink(missing_ok=True)
            data = call(
                client,
                "web3_review_log",
                {
                    "decision": "allow",
                    "subject": "../../../../../../tmp/opencode/checker/ESCAPED-BY-REVIEW-LOG.txt?x="
                    + "y" * 50,
                },
            )
            rows.append(
                {
                    "probe": "review_log/path_shaped_subject",
                    "tool": "web3_review_log",
                    "error": data.get("error") if isinstance(data, dict) else None,
                    "escaped_file_created": escape_target.exists(),
                    "response": data,
                }
            )
        finally:
            client.close()

        # independent symlink containment replay on a second fixture
        work2 = Path(tempfile.mkdtemp(prefix="web3-probe-sym-", dir="/tmp/opencode"))
        web3b = seed(work2)
        outside = OUT / "outside-symlink-target.jsonl"
        outside.write_bytes(b"")
        reviews_b = web3b / "reviews.jsonl"
        reviews_b.unlink()
        reviews_b.symlink_to(outside)
        client = MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.web3_mcp"],
            cwd=ROOT,
            env={"SOLOCORP_WEB3_DIR": str(web3b), "SOLOCORP_WEB3_NOW": NOW},
            startup_timeout=60,
        )
        try:
            data = call(
                client, "web3_review_log", {"decision": "allow", "subject": "symlink"}
            )
        finally:
            client.close()
        rows.append(
            {
                "probe": "review_log/symlink_outside",
                "tool": "web3_review_log",
                "error": data.get("error") if isinstance(data, dict) else None,
                "outside_bytes": outside.stat().st_size,
                "response": data,
            }
        )
        shutil.rmtree(work2, ignore_errors=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    (OUT / "probes.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    for row in rows:
        if "echoed_in_response" in row:
            print(
                f"{row['probe']:32} error={str(row['error']):16} "
                f"echo={row['echoed_in_response']!s:5} persisted={row['persisted_to_log']!s:5} "
                f"log+={row['log_bytes_delta']}B"
            )
        elif "escaped_file_created" in row:
            print(
                f"{row['probe']:32} error={row['error']} escaped={row['escaped_file_created']}"
            )
        elif "outside_bytes" in row:
            print(
                f"{row['probe']:32} error={row['error']} outside_bytes={row['outside_bytes']}"
            )
        else:
            print(
                f"{row['probe']:32} error={str(row['error']):16} valid={row.get('valid')} "
                f"note={str(row.get('note'))[:40]} {row.get('elapsed_ms')}ms"
            )

    leaked = [
        row
        for row in rows
        if row.get("echoed_in_response") or row.get("persisted_to_log")
    ]
    print(f"\nsecret_echo_or_persist_count={len(leaked)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
