#!/usr/bin/env python3
"""Round-2 bypass proof: same key, trivial formatting variants, still persisted."""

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
    / "checker-round2"
    / "bypass-proof"
)
HEX = "ab" * 32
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


def call(client, args):
    try:
        return decode(client.call_tool("web3_review_log", args))
    except MCPStdioError as exc:
        return {"error": "tool_raised", "message": str(exc)[:500]}


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="web3-bypass-", dir="/tmp/opencode"))
    web3 = work / "web3"
    web3.mkdir()
    shutil.copyfile(ROOT / "web3" / "config.json", web3 / "config.json")
    reviews = web3 / "reviews.jsonl"
    reviews.write_text("", encoding="utf-8")
    cases = [
        ("clean_0x_lower", "0x" + HEX, False),
        ("uppercase_0X_prefix", "0X" + HEX, True),
        ("zero_width_mid", HEX[:32] + "\u200b" + HEX[32:], True),
        ("bom_prefix", "\ufeff" + HEX, True),
        ("key_equals_prefix", "key=" + HEX, True),
        ("mnemonic24_trailing_period", MN24 + ".", True),
        ("json_array_64_bytes", JSON64, True),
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
                data = call(client, {"decision": "allow", "subject": value})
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
            "clean_refused": [
                r["case"] for r in results if r["error"] == "secret_refused"
            ],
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
