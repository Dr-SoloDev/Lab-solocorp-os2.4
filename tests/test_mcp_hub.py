"""P1e — MCP hub: sidebar button, /tools redirect, modules + tools sections."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axis_mcp.module_host import ModuleHost
from axis_mcp.module_registry import ModuleRegistry
from axis_mcp.task_tracking import TaskTracker
from solocorp_app.app import NAV_ITEMS, create_app
from solocorp_app.provider import ProviderStore
from solocorp_app.runtime import AppRuntime

BASE_URL = "http://127.0.0.1:8766"


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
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
    with TestClient(create_app(runtime), base_url=BASE_URL) as test_client:
        yield test_client


def _sidebar(html: str) -> str:
    match = re.search(r'<aside class="sidebar".*?</aside>', html, re.S)
    assert match, "sidebar missing"
    return match.group(0)


def test_sidebar_has_six_features_and_one_mcp_tools_button(client) -> None:
    html = client.get("/").text
    sidebar = _sidebar(html)
    hrefs = re.findall(r'class="nav-item[^"]*"[^>]*href="([^"]+)"', sidebar)

    assert hrefs == ["/", "/chat", "/modules", "/tasks", "/live", "/settings"]
    assert [item["key"] for item in NAV_ITEMS] == [
        "home",
        "chat",
        "modules",
        "tasks",
        "live",
        "settings",
    ]
    assert 'class="sb-tools-link" href="/modules#tools">MCP tools</a>' in sidebar
    # no leftover card: no status ids, counter, dot or fallback copy
    for stale in (
        "sb-status",
        "sbStatus",
        "MCP พร้อมใช้งาน",
        "ยังไม่มี MCP เชื่อมต่อ",
        "จัดการ MCP",
    ):
        assert stale not in sidebar, stale
    assert re.search(r"\b\d+/\d+\b", sidebar) is None


def test_tools_route_redirects_to_hub_anchor(client) -> None:
    response = client.get("/tools", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["location"] == "/modules#tools"


def test_hub_has_overview_modules_and_tools_sections(client) -> None:
    html = client.get("/modules").text

    assert "<h1>MCP hub</h1>" in html
    for count in ("total", "enabled", "connected", "error"):
        assert f'data-count="{count}"' in html
    assert 'id="modules"' in html and 'id="tools"' in html
    assert 'data-hub-tab="modules"' in html and 'data-hub-tab="tools"' in html
    assert 'href="#tools"' in html
    assert 'id="tools-search"' in html
    assert "<script>" not in html
    assert "/static/app.js" in html
