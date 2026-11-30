#!/usr/bin/env python3
"""🔑 SoloCorp OS — Generate Department API Keys

สร้าง API key ให้ทุก Agent ในระบบ — แต่ละกรมมี key ของตัวเอง

วิธีใช้:
    python3 scripts/generate-dept-keys.py
    python3 scripts/generate-dept-keys.py --dept cfo-meetoo   # เฉพาะกรมเดียว
    python3 scripts/generate-dept-keys.py --list              # ดู key ที่มีอยู่
"""

from __future__ import annotations

import asyncio
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from central_bus.db import ensure_db
from central_bus.api_keys import create_api_key, list_api_keys


# ── ข้อมูลทุก Agent ──────────────────────────────────────────────────
ALL_AGENTS = [
    # Org map ids (config/departments.json) — a key's department_id must match
    # the id busd uses for handoffs, not the profile directory name.
    ("coo-kit", "coo", "COO — control layer", "control"),
    ("cto", "cto", "CTO — tech", "dept"),
    ("content-creator-sek", "content-creator", "Content Creator", "dept"),
    ("product-produck", "product", "Product", "dept"),
    ("legal-tulya", "legal", "Legal", "dept"),
    ("cfo-meetoo", "cfo", "CFO — finance", "dept"),
    ("sales", "sales", "Sales", "dept"),
]


async def generate_all(agent_filter: str | None = None):
    db = await ensure_db()

    print("=" * 70)
    print("  🔑 SoloCorp OS — Department API Keys Generator")
    print("=" * 70)

    for agent_id, dept_id, desc, scope in ALL_AGENTS:
        if agent_filter and agent_filter != agent_id:
            continue

        result = await create_api_key(
            db,
            agent_id=agent_id,
            department_id=dept_id,
            department_name=desc,
            scope=scope,
            description=f"API key for {agent_id} ({desc})",
            created_by="ceo-turbo",
        )

        full_key = result["full_key"]
        print(f"\n  📍 {agent_id:30s} [{dept_id}]")
        print(f"     🔑 {full_key}")
        print(f"     📋 Scope: {result['key_data']['scope']}")

    # Summary
    count = await db.fetch_one("SELECT COUNT(*) as cnt FROM api_keys WHERE enabled=1")
    print(f"\n{'='*70}")
    print(f"  ✅ Generated {count['cnt'] if count else 0} API keys")
    print(f"  💾 Stored in central_bus/bus.db")
    print(f"  {'='*70}")
    print()
    print("  วิธีใช้:")
    print("    export SOLOCORP_API_KEY=sk-cfo-meetoo-xxxx")
    print("    curl -H 'X-API-Key: $SOLOCORP_API_KEY' http://127.0.0.1:8099/v1/health")
    print()


async def list_existing():
    db = await ensure_db()
    keys = await list_api_keys(db)
    if not keys:
        print("  📭 No API keys found. Run without --list to generate.")
        return
    print(f"\n  🔑 Existing API keys ({len(keys)}):")
    for k in keys:
        status = "✅" if k["enabled"] else "❌"
        print(f"     {status} {k['key_prefix']:35s} → {k['department_name']:25s} [{k['scope']}]")


async def main():
    if "--list" in sys.argv:
        await list_existing()
        return

    agent_filter = None
    if "--dept" in sys.argv:
        idx = sys.argv.index("--dept")
        if idx + 1 < len(sys.argv):
            agent_filter = sys.argv[idx + 1]

    await generate_all(agent_filter)


if __name__ == "__main__":
    asyncio.run(main())
