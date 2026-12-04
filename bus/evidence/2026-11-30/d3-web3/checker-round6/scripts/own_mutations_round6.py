#!/usr/bin/env python3
"""Round-6 independent mutations (S1-S5) — not M1-M15, not O/Q/R."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
SOURCE = ROOT / "axis_mcp" / "departments" / "web3_mcp.py"
PYTHON = ROOT / ".venv" / "bin" / "python"
OUT = Path("/tmp/opencode/checker/r6")

MUTATIONS = [
    {
        "id": "S1",
        "defect": "density window capped at 64 characters",
        "old": "        for end in range(start + 64, min(start + 140, size) + 1):",
        "new": "        for end in range(start + 64, min(start + 64, size) + 1):",
        "expect_flip": ["L13"],
    },
    {
        "id": "S2",
        "defect": "hex window allows no non-hex characters",
        "old": "            if hex_count >= 64 and length - hex_count <= 64:",
        "new": "            if hex_count >= 64 and length - hex_count <= 0:",
        "expect_flip": ["L9", "L13"],
    },
    {
        "id": "S3",
        "defect": "base58 window allows no non-base58 characters",
        "old": "            if 64 <= b58_count <= 100 and length - b58_count <= 40:",
        "new": "            if 64 <= b58_count <= 100 and length - b58_count <= 0:",
        "expect_flip": ["L10", "L13"],
    },
    {
        "id": "S4",
        "defect": "base58 window forbids any whitespace",
        "old": "            if ws_prefix[end] - ws_prefix[start] > 8:",
        "new": "            if ws_prefix[end] - ws_prefix[start] > 0:",
        "expect_flip": ["L11", "L13"],
    },
    {
        "id": "S5",
        "defect": "density window starts at 100 characters instead of 64",
        "old": "        for end in range(start + 64, min(start + 140, size) + 1):",
        "new": "        for end in range(start + 100, min(start + 140, size) + 1):",
        "expect_flip": ["A7"],
    },
]


def run_harness() -> dict[str, str]:
    proc = subprocess.run(
        [str(PYTHON), str(ROOT / "scripts" / "d3_web3_eval.py"), "--json-only"],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=600,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(
            f"harness exited {proc.returncode}: {proc.stderr.strip()[-800:]}"
        )
    return json.loads(proc.stdout.strip().splitlines()[-1])["statuses"]


def main() -> int:
    original = SOURCE.read_bytes()
    sha = hashlib.sha256(original).hexdigest()
    text = original.decode("utf-8")
    print(f"baseline sha256={sha}")
    rows = []
    try:
        for mutation in MUTATIONS:
            count = text.count(mutation["old"])
            assert count == 1, f"{mutation['id']}: anchor matched {count} times"
            SOURCE.write_text(
                text.replace(mutation["old"], mutation["new"], 1), encoding="utf-8"
            )
            try:
                statuses = run_harness()
            finally:
                SOURCE.write_bytes(original)
            restored = hashlib.sha256(SOURCE.read_bytes()).hexdigest() == sha
            observed = {cid: statuses.get(cid) for cid in mutation["expect_flip"]}
            failed = {
                cid: status for cid, status in statuses.items() if status != "PASS"
            }
            rows.append(
                {
                    "id": mutation["id"],
                    "defect": mutation["defect"],
                    "expect_flip": mutation["expect_flip"],
                    "observed": observed,
                    "failed_cases": failed,
                    "restored": restored,
                }
            )
            print(
                f"[{'ok' if restored else 'FAIL'}] {mutation['id']} {mutation['defect']}: "
                f"expected={mutation['expect_flip']} observed={observed} failed={sorted(failed)} restored={restored}"
            )
    finally:
        SOURCE.write_bytes(original)
    final = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    payload = {
        "baseline_sha256": sha,
        "final_sha256": final,
        "restored": final == sha,
        "mutations": rows,
    }
    (OUT / "own-mutations-round6.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n"
    )
    print(f"final sha256={final} restored={final == sha}")
    return 0 if payload["restored"] else 1


if __name__ == "__main__":
    sys.exit(main())
