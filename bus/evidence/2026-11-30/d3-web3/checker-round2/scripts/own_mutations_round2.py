#!/usr/bin/env python3
"""Round-2 independent mutations (N1-N4) — not M1-M8, not round-1 M7-M10."""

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
OUT = Path("/tmp/opencode/checker/r2")

MUTATIONS = [
    {
        "id": "N1",
        "defect": "the log checks the subject but not the note",
        "old": "        if _secret_like(subject) or _secret_like(note):",
        "new": "        if _secret_like(subject):",
        "expect_flip": ["L8"],
    },
    {
        "id": "N2",
        "defect": "the detector forgets base58 64-byte keys",
        "old": "    if 80 <= len(stripped) <= 100 and set(stripped) <= set(_B58_ALPHABET):",
        "new": "    if False:",
        "expect_flip": ["L7"],
    },
    {
        "id": "N3",
        "defect": "preflight drops the human-review flag",
        "old": '                "signed": False,\n                "broadcast": False,\n                "requires_human_review": True,',
        "new": '                "signed": False,\n                "broadcast": False,',
        "expect_flip": ["T1"],
    },
    {
        "id": "N4",
        "defect": "duplicate protocols are accepted",
        "old": "            if name.lower() in seen:",
        "new": "            if False:",
        "expect_flip": ["R5"],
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
    (OUT / "own-mutations-round2.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n"
    )
    print(f"final sha256={final} restored={final == sha}")
    return 0 if payload["restored"] and all(r["ok"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
