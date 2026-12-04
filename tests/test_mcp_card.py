"""P1c — MCP card: ``n/m`` where m = enabled modules and n = connected.

One formula lives in :func:`solocorp_app.app._mcp_card`; the sidebar shell, the
Home mobile summary and ``/api/home/summary`` all consume it. These tests pin the
semantics the Owner asked for: 4/5 for 12 configured, 5 enabled, 4 connected;
0/5 fallback; 0/0 when nothing is enabled; and n never exceeds m.
"""

from __future__ import annotations

import re
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axis_mcp.module_host import ModuleHost
from axis_mcp.module_registry import ModuleRegistry
from axis_mcp.task_tracking import TaskTracker
from solocorp_app.app import (
    _home_context,
    _mcp_card,
    _shell_context,
    create_app,
)
from solocorp_app.provider import ProviderStore
from solocorp_app.runtime import AppRuntime

BASE_URL = "http://127.0.0.1:8766"
PAGES = ("/", "/chat", "/modules", "/tools", "/tasks", "/live", "/settings")


@pytest.fixture
def shell(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SOLOCORP_DATA_DIR", str(tmp_path / "data"))
    registry = ModuleRegistry(
        registry_path=tmp_path / "config" / "module-registry.json",
        state_path=tmp_path / "state" / "module-registry.state.json",
    )
    runtime = AppRuntime(
        registry=registry,
        host=ModuleHost(registry),
        provider=ProviderStore(
            config_path=tmp_path / "provider" / "provider.json",
            credentials_path=tmp_path / "provider" / "provider.credentials.json",
            env={},
        ),
        tracker=TaskTracker(tmp_path / "tasks"),
        health_interval=0,
    )
    with TestClient(create_app(runtime), base_url=BASE_URL) as client:
        yield client, runtime, registry


def _sidebar(html: str) -> str:
    match = re.search(r'<aside class="sidebar".*?</aside>', html, re.S)
    assert match, "sidebar missing"
    return match.group(0)


def _card(html: str) -> dict[str, str | None]:
    block = _sidebar(html)
    return {
        "label": re.search(r'id="sbStatusLabel">([^<]*)<', block).group(1),
        "count": re.search(r'id="sbStatusCount">([^<]*)<', block).group(1),
        "names": re.search(r'id="sbStatusNames">([^<]*)<', block).group(1),
        "dot": re.search(r'class="(dot-[a-z]+)" id="sbStatusDot"', block).group(1),
    }


def _mobile_mcp_value(html: str) -> str:
    match = re.search(
        r'data-card="mcp">.*?<span class="summary-value">([^<]+)</span>',
        html,
        re.S,
    )
    assert match, "mobile MCP summary card missing"
    return match.group(1)


def _configure(
    registry: ModuleRegistry, runtime: AppRuntime, *, enabled: int, connected: list[str]
):
    module_ids = [module["id"] for module in runtime.modules()]
    for index, module_id in enumerate(module_ids):
        registry.update(module_id, "enabled" if index < enabled else "disabled")
    for module_id in connected:
        registry.record_runtime_state(module_id, "connected")
    return module_ids


def test_four_of_five_semantics(shell) -> None:
    client, runtime, registry = shell
    module_ids = _configure(registry, runtime, enabled=5, connected=[])
    enabled_ids = module_ids[:5]
    connected_ids = enabled_ids[:4]
    for module_id in connected_ids:
        registry.record_runtime_state(module_id, "connected")

    html = client.get("/").text
    card = _card(html)
    assert card["label"] == "MCP พร้อมใช้งาน"
    assert card["count"] == "4/5"
    assert card["dot"] == "dot-ok"

    expected_names = [
        module["name"] for module in runtime.modules() if module["id"] in connected_ids
    ]
    shown = unescape(card["names"])
    assert [name for name in expected_names if name in shown] == expected_names
    assert len(shown.split(" · ")) == 4

    # Home mobile card uses the same value from the same helper.
    assert _mobile_mcp_value(html) == "4/5"
    # The configured total is still 12 — the card denominator is enabled, not all.
    assert runtime.counts()["total"] == 12


def test_zero_connected_fallback(shell) -> None:
    client, runtime, registry = shell
    _configure(registry, runtime, enabled=5, connected=[])

    html = client.get("/").text
    card = _card(html)
    assert card["label"] == "MCP พร้อมใช้งาน"
    assert card["count"] == "0/5"
    assert card["names"] == "ยังไม่มี MCP เชื่อมต่อ"
    assert card["dot"] == "dot-warn"
    assert _mobile_mcp_value(html) == "0/5"


def test_zero_enabled_is_zero_over_zero(shell) -> None:
    client, runtime, registry = shell
    _configure(registry, runtime, enabled=0, connected=[])

    html = client.get("/").text
    card = _card(html)
    assert card["label"] == "MCP พร้อมใช้งาน"
    assert card["count"] == "0/0"
    assert card["names"] == "ยังไม่มี MCP เชื่อมต่อ"
    assert _mobile_mcp_value(html) == "0/0"


def test_connected_never_exceeds_enabled(shell) -> None:
    client, runtime, registry = shell
    module_ids = _configure(registry, runtime, enabled=5, connected=[])
    # Five enabled connected + two disabled modules with a stale connected state.
    for module_id in module_ids:
        registry.record_runtime_state(module_id, "connected")

    html = client.get("/").text
    card = _card(html)
    assert card["count"] == "5/5"
    assert "7/5" not in html

    # The legacy counts path clamps too (direct helper contract).
    clamped = _mcp_card(counts={"enabled": 5, "total": 12, "connected": 7})
    assert clamped["count"] == "5/5"
    assert clamped["connected"] <= clamped["enabled"]


def test_shell_home_and_mobile_share_one_value(shell) -> None:
    _client, runtime, registry = shell
    _configure(registry, runtime, enabled=5, connected=[])

    shell_card = _shell_context(runtime)["mcp"]
    home_card = _home_context(runtime)["home"]["mcp"]
    assert shell_card == home_card
    assert shell_card["count"] == "0/5"


def test_no_online_copy_or_old_denominator_in_rendered_ui(shell) -> None:
    client, runtime, registry = shell
    _configure(registry, runtime, enabled=5, connected=[])
    for path in PAGES:
        html = client.get(path).text
        assert "ออนไลน์" not in html, path
        assert "0/12" not in html, path

def test_home_summary_api_exposes_the_same_card(shell) -> None:
    client, runtime, registry = shell
    _configure(registry, runtime, enabled=5, connected=[])

    payload = client.get("/api/home/summary").json()
    assert payload["mcp"]["label"] == "MCP พร้อมใช้งาน"
    assert payload["mcp"]["count"] == "0/5"
    assert payload["mcp"]["tone"] == "warn"
    assert payload["counts"]["total"] == 12
