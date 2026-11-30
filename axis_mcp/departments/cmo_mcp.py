"""CMO department MCP — direction and briefs, never production.

The CMO owns positioning, demand and briefs. Media is produced by the Content
department, deals are closed by Sales, budgets are approved by the CFO, and
contracts by Legal. This server therefore only reads the brand/metrics contract
and writes two things: a brief for Content, and an append-only experiment log.

Hard stops (D1 §4): no publishing, no sending, no media production, no budget
approval, no invented numbers, and no dark patterns (no fake urgency, no claims
that cannot be shown).

Tools: department info, brand guide, content brief (requires the four audience
insight fields), campaign plan, channel health, SEO checklist, experiment log.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from ..bus_store import as_json
from ..runtime_freshness import freshness

ROOT = Path(__file__).resolve().parent.parent.parent

mcp = FastMCP(
    "cmo",
    instructions=(
        "SoloCorp CMO (มาร์ค) — marketing direction and briefs. Reads "
        "marketing/brand.json and metrics.json; writes a brief for Content and "
        "an append-only experiment log. It never produces media, sends "
        "messages, approves budget or contracts, and never invents numbers."
    ),
)

FORMATS = {"clip", "post", "article", "email", "landing"}
DECISIONS = {"adopt", "iterate", "stop"}
INSIGHT_FIELDS = ("state", "resistance", "proof", "angle")
MAX_NOTE = 800
_SLUG_RE = re.compile(r"^[a-z0-9_-]{1,64}$")


class CmoError(ValueError):
    def __init__(self, code: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra


def _now() -> datetime:
    override = os.environ.get("SOLOCORP_MARKETING_NOW")
    if override:
        parsed = _parse_ts(override)
        if parsed is not None:
            return parsed
    return datetime.now(timezone.utc)


def _parse_ts(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _marketing_dir() -> Path:
    return Path(os.environ.get("SOLOCORP_MARKETING_DIR", ROOT / "marketing"))


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise CmoError("missing_data", f"{path.name} does not exist at {path}")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise CmoError("invalid_data", f"{path.name}: {type(exc).__name__}") from exc
    if not isinstance(document, dict):
        raise CmoError("invalid_data", f"{path.name} must be a JSON object")
    return document


def _validated_brand(document: dict[str, Any]) -> dict[str, Any]:
    """Normalize brand.json, refusing shapes that would silently mislead.

    A string where a list belongs is the dangerous case: iterating it produces
    one value per character, which looks like data instead of an error.
    """

    positioning = document.get("positioning")
    if positioning is None:
        positioning = ""
    if not isinstance(positioning, str):
        raise CmoError("invalid_data", "brand.json: positioning must be a string")

    value_props = document.get("value_props")
    if value_props is None:
        value_props = []
    if not isinstance(value_props, list):
        raise CmoError("invalid_data", "brand.json: value_props must be a list")

    links = document.get("links")
    if links is None:
        links = []
    if not isinstance(links, list):
        raise CmoError("invalid_data", "brand.json: links must be a list")

    voice = document.get("voice")
    if voice is None:
        voice = {}
    if not isinstance(voice, dict):
        raise CmoError("invalid_data", "brand.json: voice must be an object")
    for key in ("attributes", "avoid"):
        values = voice.get(key)
        if values is None:
            continue
        if not isinstance(values, list):
            raise CmoError("invalid_data", f"brand.json: voice.{key} must be a list")

    return {
        "name": str(document.get("name") or ""),
        "positioning": positioning.strip(),
        "value_props": [str(item) for item in value_props],
        "voice": {
            "attributes": [str(item) for item in voice.get("attributes") or []],
            "avoid": [str(item) for item in voice.get("avoid") or []],
        },
        "links": [str(item) for item in links],
    }


def _channel_metric(row: dict[str, Any], name: str, key: str, kind: type) -> Any:
    value = row.get(key)
    if value is None:
        value = 0
    if isinstance(value, bool):
        raise CmoError("invalid_data", f"channel {name}: {key} must be a number")
    try:
        return kind(value)
    except (TypeError, ValueError) as exc:
        raise CmoError(
            "invalid_data", f"channel {name}: {key} must be a number"
        ) from exc


def _read_jsonl(path: Path) -> tuple[list[dict[str, Any]], int]:
    if not path.is_file():
        return [], 0
    rows: list[dict[str, Any]] = []
    bad = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(record, dict):
            rows.append(record)
        else:
            bad += 1
    return rows, bad


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")[:64]
    if not slug or not _SLUG_RE.fullmatch(slug):
        raise CmoError("invalid_slug", "objective must slug to 1-64 [a-z0-9_-]")
    return slug


def _error(code: str, message: str, **extra: Any) -> str:
    return as_json({"status": "error", "error": code, "message": message, **extra})


@mcp.tool()
def cmo_department_info() -> str:
    """Head, the eight specialists and the department boundary."""

    return as_json(
        {
            "status": "ok",
            "department": "cmo",
            "runtime": freshness(),
            "head": {
                "id": "cmo-mark",
                "name": "มาร์ค (Mark)",
                "role": "Chief Marketing Officer",
                "profile": "profiles/03-cmo/SOUL.md",
            },
            "specialists": [
                {"id": "growth-hacker", "role": "funnel, experiment, CAC/LTV"},
                {
                    "id": "social-media-strategist",
                    "role": "platform strategy, community",
                },
                {"id": "brand-guardian", "role": "positioning, voice, naming"},
                {
                    "id": "seo-specialist",
                    "role": "technical SEO, content, links, cannibalization",
                },
                {
                    "id": "agentic-search-optimizer",
                    "role": "WebMCP readiness (experimental)",
                },
                {
                    "id": "marketing-automation",
                    "role": "lifecycle flows, attribution plumbing",
                },
                {
                    "id": "audience-insight",
                    "role": "audience state, resistance, proof, angle",
                },
                {"id": "marketing-analyst", "role": "attribution, ROI, dashboard"},
            ],
            "scope": "direction, brand, demand and briefs",
            "data_root": "marketing/",
            "control_rule": (
                "ไม่ผลิตสื่อ · ไม่ส่งข้อความ · ไม่อนุมัติงบหรือสัญญา · "
                "ไม่แต่งตัวเลข · ไม่ใช้ dark patterns"
            ),
        }
    )


@mcp.tool()
def cmo_brand_guide() -> str:
    """Brand positioning, voice and links from marketing/brand.json."""

    try:
        brand = _validated_brand(_read_json(_marketing_dir() / "brand.json"))
        configured = bool(brand["positioning"] and brand["value_props"])
        return as_json(
            {
                "status": "ok",
                "name": brand["name"],
                "positioning": brand["positioning"],
                "value_props": brand["value_props"],
                "voice": brand["voice"],
                "links": brand["links"],
                "configured": configured,
                "note": ""
                if configured
                else "Owner has not filled positioning/value_props yet",
                "runtime": freshness(),
            }
        )
    except CmoError as exc:
        return _error(exc.code, exc.message)


@mcp.tool()
def cmo_content_brief(
    objective: str,
    audience: str,
    format: str,
    state: str,
    resistance: str,
    proof: str,
    angle: str,
    deadline: str = "",
) -> str:
    """Issue a brief for Content — the four audience insight fields are required."""

    try:
        objective = (objective or "").strip()
        audience = (audience or "").strip()
        format = (format or "").strip().lower()
        if not objective:
            raise CmoError("missing_objective", "objective is required")
        if not audience:
            raise CmoError("missing_audience", "audience is required")
        if format not in FORMATS:
            raise CmoError(
                "invalid_format", f"format must be one of: {', '.join(sorted(FORMATS))}"
            )

        insight = {
            "state": (state or "").strip(),
            "resistance": (resistance or "").strip(),
            "proof": (proof or "").strip(),
            "angle": (angle or "").strip(),
        }
        missing = [name for name, value in insight.items() if not value]
        if missing:
            raise CmoError(
                "missing_insight",
                f"audience insight is required: {', '.join(missing)}",
                missing=missing,
            )

        # brand.json is a tracked contract file. If it is missing or corrupt the
        # brief must not silently claim a voice the contract cannot confirm.
        brand = _validated_brand(_read_json(_marketing_dir() / "brand.json"))
        voice = brand["voice"]
        voice_attrs = ", ".join(voice["attributes"]) or "(not set)"
        avoid = ", ".join(voice["avoid"]) or "(not set)"

        slug = _slug(objective)
        brief_id = f"brief-{slug}-{uuid.uuid4().hex[:8]}"
        directory = (_marketing_dir() / "briefs").resolve()
        if not directory.is_relative_to(_marketing_dir().resolve()):
            raise CmoError(
                "invalid_path", "briefs directory escapes the marketing root"
            )
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{brief_id}.md"

        body = f"""# Content Brief — {objective}

**Status:** ready for Content · **Format:** {format}
**Audience:** {audience}
**Deadline:** {deadline or "(not set)"}
**Brand voice:** {voice_attrs}
**Avoid:** {avoid}

## Audience insight (required)

- **State:** {insight["state"]}
- **Resistance:** {insight["resistance"]}
- **Proof:** {insight["proof"]}
- **Angle:** {insight["angle"]}

## Objective

{objective}

## Deliverable

Content produces the {format}. The CMO does not produce media.

## Guardrails

- No fake urgency, no claims that cannot be shown, no fear-based selling.
- Evidence above is the only proof allowed in the piece.
- Questions go back through the brief owner, not straight to a specialist.
"""
        path.write_text(body, encoding="utf-8")
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        return as_json(
            {
                "status": "ok",
                "brief_id": brief_id,
                "path": str(path.relative_to(ROOT))
                if path.is_relative_to(ROOT)
                else str(path),
                "sha256": digest,
                "format": format,
                "handoff": "Content Creator (ผ่าน Central Bus หรือ /workspace)",
                "runtime": freshness(),
            }
        )
    except CmoError as exc:
        return _error(exc.code, exc.message, **exc.extra)


@mcp.tool()
def cmo_campaign_plan(goal: str, audience: str, channels: str = "") -> str:
    """A deterministic campaign skeleton — channel roles, KPIs, budget request."""

    try:
        goal = (goal or "").strip()
        audience = (audience or "").strip()
        if not goal or not audience:
            raise CmoError("missing_field", "goal and audience are required")
        channel_list: list[str] = []
        for item in (channels or "").split(","):
            name = item.strip().lower()
            if name and name not in channel_list:
                channel_list.append(name)
        if not channel_list:
            channel_list = ["seo", "social", "content", "email"]
        roles = {
            "seo": "ค้นหาเจตนาสูง — บทความ/หน้ารองรับคำค้น",
            "social": "การรับรู้และชุมชน — โพสต์/ตอบกลับ",
            "content": "หลักฐานเชิงลึก — คลิป/เคส/สาธิต",
            "email": " nurturing ผู้ที่สนใจแล้ว",
            "community": "ความสัมพันธ์ระยะยาว",
            "paid": "เร่งการรับรู้ (ต้องขออนุมัติงบ)",
        }
        phases = [
            {"phase": "research", "output": "audience insight 4 ข้อ + จุดต่าง"},
            {
                "phase": "brief",
                "output": "content brief พร้อม proof",
                "tool": "cmo_content_brief",
            },
            {"phase": "produce", "output": "สื่อจาก Content (ไม่ใช่ CMO)"},
            {"phase": "distribute", "output": "โพสต์/เผยแพร่ตามช่อง"},
            {"phase": "measure", "output": "metrics + experiment log"},
        ]
        return as_json(
            {
                "status": "ok",
                "goal": goal,
                "audience": audience,
                "channels": [
                    {"name": name, "role": roles.get(name, "ตามความเหมาะสม")}
                    for name in channel_list
                ],
                "phases": phases,
                "kpis": ["reach", "engagement_rate", "leads", "cost_per_lead"],
                "budget_request": (
                    "ต้องยื่นผ่าน CFO (cfo_spend_request) — CMO อนุมัติงบเองไม่ได้"
                ),
                "risks": [
                    "อย่าเริ่มผลิตก่อน brief มี insight ครบ",
                    "อย่าวัดด้วย reach อย่างเดียว — ต้องมี leads",
                ],
                "runtime": freshness(),
            }
        )
    except CmoError as exc:
        return _error(exc.code, exc.message)


@mcp.tool()
def cmo_channel_health() -> str:
    """Channel metrics with ratios; null when the denominator is zero."""

    try:
        document = _read_json(_marketing_dir() / "metrics.json")
        rows = document.get("channels")
        if not isinstance(rows, list):
            raise CmoError("invalid_data", "channels must be a list")
        channels = []
        totals = {
            "reach": 0,
            "engagement": 0,
            "leads": 0,
            "spend_usd": 0.0,
            "revenue_usd": 0.0,
        }
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise CmoError("invalid_data", f"channels[{index}] must be an object")
            name = str(row.get("name") or "unknown")
            reach = _channel_metric(row, name, "reach", int)
            engagement = _channel_metric(row, name, "engagement", int)
            leads = _channel_metric(row, name, "leads", int)
            spend = _channel_metric(row, name, "spend_usd", float)
            revenue = _channel_metric(row, name, "revenue_usd", float)
            if min(reach, engagement, leads, spend, revenue) < 0:
                raise CmoError("invalid_metric", f"negative metric on channel {name}")
            totals["reach"] += reach
            totals["engagement"] += engagement
            totals["leads"] += leads
            totals["spend_usd"] += spend
            totals["revenue_usd"] += revenue
            channels.append(
                {
                    "name": name,
                    "reach": reach,
                    "engagement": engagement,
                    "leads": leads,
                    "spend_usd": round(spend, 2),
                    "revenue_usd": round(revenue, 2),
                    "engagement_rate": round(engagement / reach, 4) if reach else None,
                    "cost_per_lead_usd": round(spend / leads, 2) if leads else None,
                    "roi": round((revenue - spend) / spend, 2) if spend else None,
                }
            )
        return as_json(
            {
                "status": "ok",
                "channels": channels,
                "count": len(channels),
                "totals": {
                    **totals,
                    "spend_usd": round(totals["spend_usd"], 2),
                    "revenue_usd": round(totals["revenue_usd"], 2),
                    "engagement_rate": round(totals["engagement"] / totals["reach"], 4)
                    if totals["reach"]
                    else None,
                    "cost_per_lead_usd": round(totals["spend_usd"] / totals["leads"], 2)
                    if totals["leads"]
                    else None,
                    "roi": round(
                        (totals["revenue_usd"] - totals["spend_usd"])
                        / totals["spend_usd"],
                        2,
                    )
                    if totals["spend_usd"]
                    else None,
                },
                "runtime": freshness(),
            }
        )
    except CmoError as exc:
        return _error(exc.code, exc.message)


@mcp.tool()
def cmo_seo_checklist() -> str:
    """The SEO checklist (advisory; nothing is crawled or changed here)."""

    return as_json(
        {
            "status": "ok",
            "note": "advisory only — no crawl, no Search Console, no page changes",
            "sections": {
                "technical": [
                    "robots.txt และ sitemap ถูกต้อง",
                    "Core Web Vitals: LCP<2.5s · INP<200ms · CLS<0.1",
                    "canonical self-referencing",
                    "structured data (Article/Product/FAQ) ไม่มี error",
                ],
                "content": [
                    "หนึ่งหน้า = หนึ่งเจตนาค้นหา",
                    "H1 เดียว + H2/H3 ตาม PAA",
                    "E-E-A-T: ผู้เขียน/แหล่งอ้างอิง",
                    "คำตอบสั้นสำหรับ featured snippet",
                ],
                "links": [
                    "internal links ไป pillar/cluster",
                    "backlinks คุณภาพ (ไม่ใช่ link scheme)",
                    "unlinked mentions → ขอลิงก์",
                ],
                "cannibalization": [
                    "ตรวจ GSC (page+query) ก่อนแก้ title/H1",
                    "หนึ่งคีย์เวิร์ดมีเจ้าของหน้าเดียว",
                    "ถ้าชน → รวม/รีไรต์/ทำ internal link หาเจ้าของ",
                ],
            },
            "runtime": freshness(),
        }
    )


@mcp.tool()
def cmo_experiment_log(
    hypothesis: str, metric: str, result: str, decision: str, note: str = ""
) -> str:
    """Append one marketing experiment (history is never edited)."""

    try:
        hypothesis = (hypothesis or "").strip()
        metric = (metric or "").strip()
        result = (result or "").strip()
        decision = (decision or "").strip().lower()
        if not hypothesis or not metric or not result:
            raise CmoError(
                "missing_field", "hypothesis, metric and result are required"
            )
        if decision not in DECISIONS:
            raise CmoError(
                "invalid_decision",
                f"decision must be one of: {', '.join(sorted(DECISIONS))}",
            )
        note = (note or "").strip()
        if len(note) > MAX_NOTE:
            raise CmoError("note_too_long", f"note exceeds {MAX_NOTE} characters")

        record = {
            "ts": _now().isoformat(),
            "hypothesis": hypothesis,
            "metric": metric,
            "result": result,
            "decision": decision,
            "note": note,
        }
        path = _marketing_dir() / "experiments.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        rows, bad = _read_jsonl(path)
        return as_json(
            {
                "status": "ok",
                "logged": True,
                "experiment_id": f"exp-{uuid.uuid4().hex[:10]}",
                "record": record,
                "total_experiments": len(rows) - 1,  # exclude the one just written
                "bad_lines": bad,
            }
        )
    except CmoError as exc:
        return _error(exc.code, exc.message)


if __name__ == "__main__":
    mcp.run()
