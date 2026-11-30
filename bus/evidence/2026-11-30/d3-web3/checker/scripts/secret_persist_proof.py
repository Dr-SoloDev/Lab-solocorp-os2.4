#!/usr/bin/env python3
"""Reproduce the secret-persistence finding with artifacts kept for the report."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
sys.path.insert(0, str(ROOT))
from axis_mcp.departments.mcp_stdio import MCPStdioClient  # noqa: E402

OUT = (
    ROOT
    / "bus"
    / "evidence"
    / "2026-11-30"
    / "d3-web3"
    / "checker"
    / "secret-persist-proof"
)
KEY = "ab" * 32
MNEMONIC = "abandon ability able about above absent absorb abstract absurd abuse access accident"
EVM = "0x" + "ab" * 20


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
    work = Path(tempfile.mkdtemp(prefix="web3-proof-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    (web3 / "reviews.jsonl").write_text("", encoding="utf-8")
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
            address = decode(
                client.call_tool(
                    "web3_address_check", {"address": KEY, "chain": "ethereum"}
                )
            )
            subject = decode(
                client.call_tool(
                    "web3_review_log", {"decision": "allow", "subject": KEY}
                )
            )
            note = decode(
                client.call_tool(
                    "web3_review_log",
                    {"decision": "allow", "subject": "audit", "note": MNEMONIC},
                )
            )
            normal = decode(
                client.call_tool(
                    "web3_address_check", {"address": EVM, "chain": "ethereum"}
                )
            )
        log_bytes = (web3 / "reviews.jsonl").read_bytes()
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "reviews.jsonl").write_bytes(log_bytes)
        payload = {
            "sentinel_key": KEY,
            "sentinel_mnemonic": MNEMONIC,
            "address_check": address,
            "review_log_subject": subject,
            "review_log_note": note,
            "normal_address": normal,
            "log_sha256": hashlib.sha256(log_bytes).hexdigest(),
            "log_bytes": len(log_bytes),
            "key_in_log": KEY in log_bytes.decode("utf-8"),
            "mnemonic_in_log": MNEMONIC in log_bytes.decode("utf-8"),
            "key_in_response": KEY in json.dumps(subject, ensure_ascii=False),
            "mnemonic_in_response": MNEMONIC in json.dumps(note, ensure_ascii=False),
        }
        (OUT / "proof.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if payload["key_in_log"] and payload["mnemonic_in_log"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
