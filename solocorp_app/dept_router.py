"""Deterministic department router (MVP).

No LLM picks the department or the tool here. A keyword map selects a
department, a stable allowlist selects a zero-argument tool, and the app calls
that tool through the existing ModuleHost connection. If the department is not
enabled/connected the turn fails with a readable error instead of silently
connecting or inventing work.

Safe tools are discovered from each connected MCP via ``tools/list`` and cached
for five minutes. Only tools whose ``inputSchema.required`` is empty are called
with ``{}``; a tool that needs arguments is never guessed.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from axis_mcp import paths

DEPT_TOOL_TIMEOUT_S = 20.0
DISCOVERY_TIMEOUT_S = 5.0
DISCOVERY_TTL_S = 300.0

#: Stable allowlist per department, in default preference order. Only these
#: zero-argument tools may be called by the MVP router.
DEPT_ALLOWLIST: dict[str, tuple[str, ...]] = {
    "cfo": (
        "cfo_budget_status",
        "cfo_runway",
        "cfo_llm_cost",
        "cfo_subscriptions",
        "cfo_monthly_report",
    ),
    "cmo": (
        "cmo_brand_guide",
        "cmo_channel_health",
        "cmo_seo_checklist",
        "cmo_department_info",
    ),
    "sales": (
        "sales_pipeline_summary",
        "sales_forecast",
        "sales_stale_deals",
        "sales_signals",
    ),
    "legal": (
        "legal_list_matters",
        "legal_department_info",
    ),
    "web3": (
        "web3_approval_review",
        "web3_protocol_risk",
        "web3_contract_checklist",
        "web3_department_info",
    ),
}

#: Keyword → department. Order is the tie-breaker when a brief matches more
#: than one department. "คอนเทนต์" is deliberately absent: content has its own
#: route and must not be swallowed by CMO.
DEPT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "cfo": (
        "cfo",
        "การเงิน",
        "งบ",
        "ประมาณการ",
        "เงินสด",
        "runway",
        "ค่าใช้จ่าย",
        "subscription",
        "บัญชี",
        "budget",
        "finance",
        "cash",
    ),
    "cmo": (
        "cmo",
        "การตลาด",
        "แบรนด์",
        "seo",
        "แคมเปญ",
        "โฆษณา",
        "marketing",
        "brand",
        "campaign",
    ),
    "sales": (
        "sales",
        "ขาย",
        "ดีล",
        "pipeline",
        "forecast",
        "ลูกค้า",
        "deal",
    ),
    "legal": (
        "legal",
        "กฎหมาย",
        "สัญญา",
        "compliance",
        "ตรวจสอบเอกสาร",
        "contract",
    ),
    "web3": (
        "web3",
        "blockchain",
        "crypto",
        "กระเป๋า",
        "on-chain",
        "solana",
        "defi",
    ),
}

_DEPARTMENT_ORDER = ("cfo", "cmo", "sales", "legal", "web3")
_CACHE: dict[tuple[int, str], tuple[float, "DiscoveryResult"]] = {}


@dataclass(frozen=True)
class ToolInfo:
    name: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)
    requires_args: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }


@dataclass(frozen=True)
class DiscoveryResult:
    tools: list[ToolInfo] = field(default_factory=list)
    all_tools: list[ToolInfo] = field(default_factory=list)
    reason: str | None = None


@dataclass(frozen=True)
class DepartmentDecision:
    module_id: str
    tool_name: str | None = None
    reason: str = ""
    error: dict[str, str] | None = None


def clear_tool_cache() -> None:
    _CACHE.clear()


def _cache_key(host: Any, module_id: str) -> tuple[int, str]:
    return (id(host), module_id)


def _schema_requires_args(schema: Any) -> bool:
    if not isinstance(schema, dict):
        return False
    required = schema.get("required")
    return isinstance(required, list) and bool(required)


def discover_tools_detail(
    host: Any, module_id: str, *, now: float | None = None
) -> DiscoveryResult:
    """Discover tools and report why discovery failed (cached 5 minutes)."""

    key = _cache_key(host, module_id)
    current = time.monotonic() if now is None else now
    cached = _CACHE.get(key)
    if cached is not None and current - cached[0] < DISCOVERY_TTL_S:
        return cached[1]

    client = None
    try:
        client = host.get_client(module_id)
    except Exception:  # noqa: BLE001 - discovery is fail-soft
        client = None
    if client is None:
        # Do not cache "not connected": the host may lazily connect on the
        # very next call_tool(), and the route summary must see that.
        return DiscoveryResult(reason=f"{module_id} is not connected")

    try:
        response = client.request("tools/list", {}, timeout=DISCOVERY_TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001 - discovery is fail-soft
        result = DiscoveryResult(
            reason=f"tools/list failed: {type(exc).__name__}: {exc}"[:300]
        )
        _CACHE[key] = (current, result)
        return result

    raw_tools = response.get("tools") if isinstance(response, dict) else None
    if not isinstance(raw_tools, list):
        result = DiscoveryResult(reason="tools/list returned no tools list")
        _CACHE[key] = (current, result)
        return result

    all_tools: list[ToolInfo] = []
    for item in raw_tools:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name:
            continue
        schema = item.get("inputSchema")
        if not isinstance(schema, dict):
            schema = {}
        description = item.get("description")
        all_tools.append(
            ToolInfo(
                name=name,
                description=description if isinstance(description, str) else "",
                input_schema=schema,
                requires_args=_schema_requires_args(schema),
            )
        )

    result = DiscoveryResult(
        tools=[tool for tool in all_tools if not tool.requires_args],
        all_tools=all_tools,
    )
    _CACHE[key] = (current, result)
    return result


def discover_tools(host: Any, module_id: str) -> list[dict[str, Any]]:
    """Return only safe (zero-argument) tools; [] if discovery fails."""

    return [tool.as_dict() for tool in discover_tools_detail(host, module_id).tools]


def detect_department(brief: str) -> str | None:
    text = str(brief or "").lower()
    for module_id in _DEPARTMENT_ORDER:
        if any(keyword.lower() in text for keyword in DEPT_KEYWORDS[module_id]):
            return module_id
    return None


def _error(code: str, message: str, hint: str) -> dict[str, str]:
    return {"code": code, "message": message[:300], "hint": hint[:300]}


def _module_view(
    modules: list[dict[str, Any]], module_id: str
) -> dict[str, Any] | None:
    for module in modules or []:
        if isinstance(module, dict) and module.get("id") == module_id:
            return module
    return None


def _choose_tool(
    brief: str, module_id: str, discovery: DiscoveryResult
) -> tuple[str | None, dict[str, str] | None]:
    lowered = str(brief or "").lower()
    safe_names = {tool.name for tool in discovery.tools}

    # A tool that needs arguments must never be called with guessed values.
    for tool in discovery.all_tools:
        if tool.requires_args and tool.name.lower() in lowered:
            return None, _error(
                "TOOL_REQUIRES_ARGS",
                f"{module_id} tool {tool.name} requires arguments",
                "ต้องใช้ข้อมูลเพิ่ม — ระบุข้อมูลที่ tool ต้องใช้ก่อน แล้วส่งใหม่อีกครั้ง",
            )

    for tool_name in DEPT_ALLOWLIST[module_id]:
        if tool_name in safe_names and tool_name.lower() in lowered:
            return tool_name, None
    for tool_name in DEPT_ALLOWLIST[module_id]:
        if tool_name in safe_names:
            return tool_name, None
    return None, None


def route_department(
    brief: str, modules: list[dict[str, Any]], host: Any
) -> DepartmentDecision | None:
    """Choose a department/tool deterministically; None means content route."""

    module_id = detect_department(brief)
    if module_id is None:
        return None

    module = _module_view(modules, module_id)
    if module is None or not module.get("enabled"):
        return DepartmentDecision(
            module_id=module_id,
            reason=f"department {module_id} is disabled",
            error=_error(
                "DEPARTMENT_DISABLED",
                f"{module_id} is disabled",
                f"ไปที่ Modules (MCP) → เปิด {module_id} แล้วลองใหม่",
            ),
        )

    discovery = discover_tools_detail(host, module_id)
    if discovery.reason == f"{module_id} is not connected":
        # Lazy connect: the host's call_tool() starts the module on first use.
        # The stable allowlist is already zero-argument, so no args are guessed.
        lowered = str(brief or "").lower()
        tool_name = next(
            (
                name
                for name in DEPT_ALLOWLIST[module_id]
                if name.lower() in lowered
            ),
            DEPT_ALLOWLIST[module_id][0],
        )
        return DepartmentDecision(
            module_id=module_id,
            tool_name=tool_name,
            reason=(
                f"Department route: {module_id} → {tool_name} "
                "(lazy connect on first call)"
            ),
        )
    if discovery.reason is not None:
        return DepartmentDecision(
            module_id=module_id,
            reason=(
                f"department {module_id} tools unavailable; falling back to content"
                f": {discovery.reason}"
            ),
        )

    tool_name, tool_error = _choose_tool(brief, module_id, discovery)
    if tool_error is not None:
        return DepartmentDecision(
            module_id=module_id,
            tool_name=None,
            reason=f"department {module_id} tool needs arguments",
            error=tool_error,
        )
    if tool_name is None:
        required_allowlist = [
            tool
            for tool in discovery.all_tools
            if tool.requires_args and tool.name in DEPT_ALLOWLIST[module_id]
        ]
        if required_allowlist:
            tool = required_allowlist[0]
            return DepartmentDecision(
                module_id=module_id,
                tool_name=None,
                reason=f"department {module_id} tool needs arguments",
                error=_error(
                    "TOOL_REQUIRES_ARGS",
                    f"{module_id} tool {tool.name} requires arguments",
                    "ต้องใช้ข้อมูลเพิ่ม — ระบุข้อมูลที่ tool ต้องใช้ก่อน แล้วส่งใหม่อีกครั้ง",
                ),
            )
        return DepartmentDecision(
            module_id=module_id,
            reason=f"department {module_id} has no safe allowlisted tool; falling back to content",
        )
    return DepartmentDecision(
        module_id=module_id,
        tool_name=tool_name,
        reason=f"Department route: {module_id} → {tool_name} (zero-argument allowlist)",
    )


def available_route_summary(host: Any, modules: list[dict[str, Any]]) -> str:
    """Render the routes that are actually runnable right now (for the prompt)."""

    lines: list[str] = []
    for module_id in _DEPARTMENT_ORDER:
        module = _module_view(modules, module_id)
        if not module or not module.get("enabled"):
            continue
        if module.get("observation") == "connected":
            discovery = discover_tools_detail(host, module_id)
            if discovery.reason is not None:
                continue
            safe_names = {tool.name for tool in discovery.tools}
            names = [
                name for name in DEPT_ALLOWLIST[module_id] if name in safe_names
            ]
        else:
            # Enabled but not connected yet: the allowlist is zero-arg and the
            # host will connect lazily when the tool is called.
            names = list(DEPT_ALLOWLIST[module_id])
        if names:
            lines.append(f"{module_id} → {', '.join(names)}")

    content = _module_view(modules, "content-creator")
    if content and content.get("enabled"):
        lines.append("content-creator → create_content_draft")

    return " · ".join(lines) or "content-creator → create_content_draft"


def tool_output_text(result: Any) -> str:
    """Convert an MCP tool result to readable text; empty string means no output."""

    payload: Any = result
    if isinstance(result, dict):
        inner = result.get("result")
        if isinstance(inner, str):
            try:
                payload = json.loads(inner)
            except json.JSONDecodeError:
                return inner.strip()
        else:
            payload = result

    if isinstance(payload, (dict, list)):
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = "" if payload is None else str(payload)
    return text.strip()


def write_department_artifact(
    brief: str,
    module_id: str,
    tool_name: str,
    output: str,
    *,
    task_id: str,
    at: str | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Write the department result markdown and return path/sha256/bytes."""

    text = str(output or "").strip()
    if not text:
        raise ValueError("department tool returned no output")
    timestamp = at or datetime.now(timezone.utc).isoformat()
    base = Path(root) if root is not None else paths.central_bus_dir() / "content"
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{module_id}-{task_id}.md"
    document = (
        f"# {brief.strip()}\n\n"
        f"> module: {module_id} · tool: {tool_name} · at: {timestamp}\n\n"
        f"## ผลลัพธ์\n{text}\n"
    )
    path.write_text(document, encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "path": str(path),
        "sha256": digest,
        "bytes": path.stat().st_size,
    }


__all__ = [
    "DEPT_ALLOWLIST",
    "DEPT_KEYWORDS",
    "DEPT_TOOL_TIMEOUT_S",
    "DepartmentDecision",
    "DiscoveryResult",
    "ToolInfo",
    "available_route_summary",
    "clear_tool_cache",
    "detect_department",
    "discover_tools",
    "discover_tools_detail",
    "route_department",
    "tool_output_text",
    "write_department_artifact",
]
