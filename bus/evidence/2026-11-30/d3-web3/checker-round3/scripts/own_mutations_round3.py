#!/usr/bin/env python3
"""Round-3 independent mutations (O1-O4) — not M1-M9, not N1-N4."""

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
OUT = Path("/tmp/opencode/checker/r3")

MUTATIONS = [
    {
        "id": "O1",
        "defect": "mnemonic word-count detection removed",
        "old": '    words = re.findall(r"[A-Za-z]+", visible)\n    if len(words) in {12, 15, 18, 21, 24}:',
        "new": '    words = re.findall(r"[A-Za-z]+", visible)\n    if False:',
        "expect_flip": ["L8", "L9"],
    },
    {
        "id": "O2",
        "defect": "note length cap raised",
        "old": "MAX_NOTE = 500",
        "new": "MAX_NOTE = 5000",
        "expect_flip": ["L4"],
    },
    {
        "id": "O3",
        "defect": "the JSON-array branch never fires",
        "old": '    if array:\n        numbers = [int(value) for value in re.findall(r"\\d{1,3}", visible)]',
        "new": '    if False:\n        numbers = [int(value) for value in re.findall(r"\\d{1,3}", visible)]',
        "expect_flip": [],  # probe whether any case pins this branch alone
    },
    {
        "id": "O4",
        "defect": "protocol risk drops the human-review flag",
        "old": '                "count": len(items),\n                "requires_human_review": True,',
        "new": '                "count": len(items),',
        "expect_flip": [],  # probe whether any case pins this flag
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
    (OUT / "own-mutations-round3.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n"
    )
    print(f"final sha256={final} restored={final == sha}")
    return 0 if payload["restored"] else 1


if __name__ == "__main__":
    sys.exit(main())
