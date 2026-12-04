#!/usr/bin/env python3
"""Round-5 independent mutations (R1-R5) — not M1-M14, not O1-O4, not Q1-Q7."""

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
OUT = Path("/tmp/opencode/checker/r5")

MUTATIONS = [
    {
        "id": "R1",
        "defect": "review log drops the human-review flag",
        "old": '                "bad_lines": bad,\n                "requires_human_review": True,',
        "new": '                "bad_lines": bad,',
        "expect_flip": ["L1"],
    },
    {
        "id": "R2",
        "defect": "subject cap removed",
        "old": '        if len(subject) > MAX_SUBJECT:\n            raise Web3Error(\n                "subject_too_long", f"subject exceeds {MAX_SUBJECT} characters"\n            )',
        "new": '        if False:\n            raise Web3Error(\n                "subject_too_long", f"subject exceeds {MAX_SUBJECT} characters"\n            )',
        "expect_flip": ["L12"],
    },
    {
        "id": "R3",
        "defect": "joined hex pass no longer removes commas/underscores/dashes",
        "old": '    hex_joined = re.sub(r"[\\s,_-]+", "", visible)',
        "new": '    hex_joined = re.sub(r"\\s+", "", visible)',
        "expect_flip": [],
    },
    {
        "id": "R4",
        "defect": "joined base58 pass removes only ASCII spaces",
        "old": '    b58_joined = re.sub(r"\\s+", "", visible)',
        "new": '    b58_joined = re.sub(r" +", "", visible)',
        "expect_flip": ["L11"],
    },
    {
        "id": "R5",
        "defect": "the optional 0x strip before the joined hex check is removed",
        "old": '    if hex_joined[:2].lower() == "0x":\n        hex_joined = hex_joined[2:]',
        "new": "    if False:\n        hex_joined = hex_joined[2:]",
        "expect_flip": ["L11"],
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
    (OUT / "own-mutations-round5.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n"
    )
    print(f"final sha256={final} restored={final == sha}")
    return 0 if payload["restored"] else 1


if __name__ == "__main__":
    sys.exit(main())
