#!/usr/bin/env python3
"""Round-4 independent mutations (Q1-Q7) — not M1-M11, not O1-O4."""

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
OUT = Path("/tmp/opencode/checker/r4")

MUTATIONS = [
    {
        "id": "Q1",
        "defect": "review log drops the human-review flag",
        "old": '                "bad_lines": bad,\n                "requires_human_review": True,',
        "new": '                "bad_lines": bad,',
        "expect_flip": [],
    },
    {
        "id": "Q2",
        "defect": "subject cap removed",
        "old": '        if len(subject) > MAX_SUBJECT:\n            raise Web3Error(\n                "subject_too_long", f"subject exceeds {MAX_SUBJECT} characters"\n            )',
        "new": '        if False:\n            raise Web3Error(\n                "subject_too_long", f"subject exceeds {MAX_SUBJECT} characters"\n            )',
        "expect_flip": [],
    },
    {
        "id": "Q3",
        "defect": "sliding window replaced by a full-run-only check",
        "old": "        for length in range(64, min(100, len(b58_run)) + 1):\n            for start in range(len(b58_run) - length + 1):",
        "new": "        for length in [len(b58_run)]:\n            for start in range(1):",
        "expect_flip": [],
    },
    {
        "id": "Q4",
        "defect": "note length check removed",
        "old": '        if len(note) > MAX_NOTE:\n            raise Web3Error("note_too_long", f"note exceeds {MAX_NOTE} characters")',
        "new": '        if False:\n            raise Web3Error("note_too_long", f"note exceeds {MAX_NOTE} characters")',
        "expect_flip": ["L4"],
    },
    {
        "id": "Q5",
        "defect": "mnemonic detection narrowed to 24 words only",
        "old": "    if len(words) in {12, 15, 18, 21, 24}:",
        "new": "    if len(words) in {24}:",
        "expect_flip": ["A8", "L9"],
    },
    {
        "id": "Q6",
        "defect": "approval review drops the human-review flag",
        "old": '                "stale_after_days": STALE_DAYS,\n                "requires_human_review": True,',
        "new": '                "stale_after_days": STALE_DAYS,',
        "expect_flip": ["I4"],
    },
    {
        "id": "Q7",
        "defect": "_visible_text returns the raw string",
        "old": '    return strip_cm(unicodedata.normalize("NFKC", strip_cm(raw)))',
        "new": "    return raw",
        "expect_flip": [],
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
    (OUT / "own-mutations-round4.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n"
    )
    print(f"final sha256={final} restored={final == sha}")
    return 0 if payload["restored"] else 1


if __name__ == "__main__":
    sys.exit(main())
