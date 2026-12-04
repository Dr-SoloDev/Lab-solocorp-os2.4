#!/usr/bin/env python3
"""Independent checker mutations (M7-M10) — NOT the maker's M1-M6.

Each mutation is applied to a unique anchor, the D3 harness runs in
--json-only mode, the source is restored byte-for-byte, and the sha256 is
verified after every step. Writes only to /tmp/opencode/checker.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path("/data/projects/Lab-solocorp-os2.4")
SOURCE = ROOT / "axis_mcp" / "departments" / "web3_mcp.py"
PYTHON = ROOT / ".venv" / "bin" / "python"
OUT = Path("/tmp/opencode/checker")

MUTATIONS = [
    {
        "id": "M7",
        "defect": "address validation always says valid",
        "old": '    text = address.strip()\n    if fmt == "evm":',
        "new": '    return True, "checker mutation - validation disabled"\n    text = address.strip()\n    if fmt == "evm":',
        "expect_flip": ["A2", "A5", "A6", "T7", "P7"],
    },
    {
        "id": "M8",
        "defect": "preflight accepts a secret as the recipient",
        "old": "        if _secret_like(target):",
        "new": "        if False:",
        "expect_flip": ["T10"],
    },
    {
        "id": "M9",
        "defect": "the review log follows a symlink outside the root",
        "old": '        if not path.resolve().is_relative_to(root):\n            raise Web3Error("invalid_path", "reviews.jsonl escapes the web3 root")',
        "new": '        if False:\n            raise Web3Error("invalid_path", "reviews.jsonl escapes the web3 root")',
        "expect_flip": ["L5"],
    },
    {
        "id": "M10",
        "defect": "stale approvals are never flagged",
        "old": "            stale = now - updated > timedelta(days=STALE_DAYS)",
        "new": "            stale = False",
        "expect_flip": ["P1", "P2"],
    },
]


def run_harness() -> dict[str, str]:
    proc = subprocess.run(
        [str(PYTHON), str(ROOT / "scripts" / "d3_web3_eval.py"), "--json-only"],
        cwd=str(ROOT),
        env={
            **dict(__import__("os").environ),
            "PYTHONPATH": str(ROOT),
        },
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
            flipped = {cid: statuses.get(cid) for cid in mutation["expect_flip"]}
            others = {
                k: v for k, v in statuses.items() if k not in mutation["expect_flip"]
            }
            pass_ratio = sum(1 for v in others.values() if v == "PASS") / max(
                len(others), 1
            )
            ok = restored and all(v == "FAIL" for v in flipped.values())
            rows.append(
                {
                    "id": mutation["id"],
                    "defect": mutation["defect"],
                    "flip": mutation["expect_flip"],
                    "observed": flipped,
                    "other_pass_ratio": round(pass_ratio, 3),
                    "restored": restored,
                    "ok": ok,
                }
            )
            print(
                f"[{'ok' if ok else 'FAIL':4}] {mutation['id']} {mutation['defect']}: "
                f"{flipped} others_pass={pass_ratio:.0%} restored={restored}"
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
    (OUT / "own-mutations.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n"
    )
    print(f"final sha256={final} restored={final == sha}")
    return 0 if payload["restored"] and all(r["ok"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
