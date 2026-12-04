#!/usr/bin/env python3
"""Report the doc-facing inventory from tracked sources.

No third-party dependencies. Used by README/STATUS and (optionally) a docs
drift check. `opencode.jsonc` is parsed with full-line ``//`` comments removed;
the tracked config currently uses full-line comments only.

Usage:
    python3 scripts/report-doc-counts.py
    python3 scripts/report-doc-counts.py --json
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "opencode.jsonc"


def load_jsonc(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^\s*//.*$", "", text)
    return json.loads(text)


def main() -> int:
    config = load_jsonc(CONFIG)
    servers = config.get("mcp", {}).get("servers", {})
    agents = config.get("agents", {})
    primary = sorted(
        name for name, value in agents.items() if value.get("mode") == "primary"
    )
    enabled = sorted(
        name for name, value in servers.items() if not value.get("disabled")
    )
    disabled = sorted(name for name, value in servers.items() if value.get("disabled"))

    counts = {
        "profiles": len([p for p in (ROOT / "profiles").iterdir() if p.is_dir()]),
        "skills": len(list((ROOT / "skills" / "@axis").rglob("SKILL.md"))),
        "agent_files": len(list((ROOT / ".opencode" / "agents").glob("*.md"))),
        "config_agents": len(agents),
        "primary_agents": len(primary),
        "mcp_servers": len(servers),
        "mcp_enabled": len(enabled),
        "mcp_disabled": len(disabled),
        "commands": len(config.get("commands", {})),
    }

    if "--json" in sys.argv:
        print(
            json.dumps(
                {
                    **counts,
                    "enabled_servers": enabled,
                    "disabled_servers": disabled,
                    "primary_agent_names": primary,
                },
                indent=2,
            )
        )
        return 0

    print("Source: tracked tree + opencode.jsonc")
    print(f"profiles                 {counts['profiles']}")
    print(f"skills (SKILL.md)        {counts['skills']}")
    print(f"agent files (.opencode)  {counts['agent_files']}")
    print(f"config agents            {counts['config_agents']}")
    print(f"primary agents           {counts['primary_agents']} ({', '.join(primary)})")
    print(
        f"mcp servers              {counts['mcp_servers']} ({counts['mcp_enabled']} enabled, {counts['mcp_disabled']} disabled)"
    )
    print(f"  enabled                {', '.join(enabled) or '—'}")
    print(f"  disabled               {', '.join(disabled) or '—'}")
    print(f"commands                 {counts['commands']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
