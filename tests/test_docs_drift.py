"""Docs drift guard — the numbers in STATUS/INDEX must match the real config.

History (2026-11-30): the org was described as "21 departments", then "4
operational + 6 planned", and each change left a stale sentence behind. This
test makes the authoritative docs fail loudly instead of drifting.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUS = (ROOT / "docs" / "STATUS.md").read_text(encoding="utf-8")
INDEX = (ROOT / "profiles" / "INDEX.md").read_text(encoding="utf-8")
ORG = json.loads((ROOT / "config" / "departments.json").read_text(encoding="utf-8"))
REGISTRY = json.loads((ROOT / "config" / "module-registry.json").read_text(encoding="utf-8"))
OPENCODE = (ROOT / "opencode.jsonc").read_text(encoding="utf-8")


def _status_count(label: str) -> int | None:
    match = re.search(rf"{label}[^|\n]*\|\s*\*\*(\d+)\*\*", STATUS)
    return int(match.group(1)) if match else None


def test_status_department_counts_match_the_org_map() -> None:
    assert _status_count("Operational departments") == len(ORG["operational"])
    assert _status_count("Planned departments") == len(ORG["planned"])


def test_status_registry_count_matches_the_tracked_config() -> None:
    modules = len([key for key in REGISTRY if key != "_meta"])
    assert _status_count("Registry modules") == modules


def test_status_mcp_count_matches_opencode() -> None:
    total = len(re.findall(r'"type":\s*"local"', OPENCODE))
    enabled = len(re.findall(r'"disabled":\s*false', OPENCODE))
    assert _status_count("MCP servers") == total
    assert f"{enabled} enabled" in STATUS


def test_index_coo_row_matches_the_org_map() -> None:
    coo_operational = any(entry["id"] == "coo" for entry in ORG["operational"])
    row = next(line for line in INDEX.splitlines() if "`02-coo`" in line)
    if coo_operational:
        assert "Operational" in row, row
    else:
        assert "Planned" in row, row


def test_authoritative_docs_do_not_claim_the_old_department_count() -> None:
    for rel in ("axis_mcp/README.md", "docs/STATUS.md", "profiles/INDEX.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "18 departments" not in text, rel
        assert "19 departments" not in text, rel


def test_rules_do_not_list_the_orchestrator_as_a_c_level_peer() -> None:
    rules = (ROOT / "rules" / "02-work.md").read_text(encoding="utf-8")
    assert "├── Orchestrator (พี่วุฒิ)" not in rules
    assert "COO (กิจ) — L3 gatekeeper" in rules


def test_coo_runbook_does_not_say_it_is_unwired() -> None:
    runbook = (ROOT / "docs" / "runbooks" / "COO-MCP.md").read_text(encoding="utf-8")
    assert "ยังไม่ wiring" not in runbook
    assert "wiring แล้ว" in runbook
