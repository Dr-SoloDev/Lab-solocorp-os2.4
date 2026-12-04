"""P1b-1 — unified shell: one sidebar + one topbar on every page.

Every page extends ``base.html``: sidebar (280 ↔ 72 rail), topbar with the shared
status pill, and a single content column. The old horizontal top nav must be
gone; the right panel exists only on pages that enable it (Home).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axis_mcp.module_host import ModuleHost
from axis_mcp.module_registry import ModuleRegistry
from axis_mcp.task_tracking import TaskTracker
from solocorp_app.app import create_app
from solocorp_app.provider import ProviderStore
from solocorp_app.runtime import AppRuntime

BASE_URL = "http://127.0.0.1:8766"
REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "solocorp_app" / "static"

PAGES = (
    ("/", "home"),
    ("/chat", "chat"),
    ("/modules", "modules"),
    ("/tasks", "tasks"),
    ("/settings", "settings"),
    ("/tools", "tools"),
    ("/live", "live"),
)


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


def _sidebar_nav(html: str) -> list[dict[str, str | None]]:
    block = re.search(r'<nav class="nav"[^>]*>(.*?)</nav>', html, re.S)
    assert block, "sidebar nav missing"
    anchors = re.findall(r"<a\b[^>]*>", block.group(1), re.S)
    result = []
    for anchor in anchors:
        result.append(
            {
                "href": re.search(r'href="([^"]+)"', anchor).group(1),
                "current": "aria-current" in anchor,
                "class": re.search(r'class="([^"]*)"', anchor).group(1),
            }
        )
    return result


def test_every_page_has_one_sidebar_and_topbar(client) -> None:
    for path, _key in PAGES:
        html = client.get(path).text
        assert html.count('class="sidebar"') == 1, path
        assert html.count('class="topbar"') == 1, path
        assert 'id="collapseBtn"' in html, path
        assert 'id="themeBtn"' in html, path
        assert 'id="historySearch"' in html, path
        assert 'class="crumb"' in html, path
        assert 'class="mobile-header"' in html, path


def test_old_horizontal_nav_is_gone(client) -> None:
    for path, _key in PAGES:
        html = client.get(path).text
        assert 'class="nav-link"' not in html, path
        assert '<header class="topbar">\n      <div class="brand"' not in html, path


def test_sidebar_active_state_matches_page(client) -> None:
    for path, key in PAGES:
        nav = _sidebar_nav(client.get(path).text)
        active = [item for item in nav if item["current"]]
        assert len(active) == 1, path
        href = {item["href"] for item in active}
        expected = {
            "home": "/",
            "chat": "/chat",
            "modules": "/modules",
            "tasks": "/tasks",
            "settings": "/settings",
            "tools": "/tools",
            "live": "/live",
        }[key]
        assert href == {expected}, path
        assert "active" in (active[0]["class"] or "")


def test_sidebar_lists_the_nav_items_once(client) -> None:
    nav = _sidebar_nav(client.get("/").text)
    assert [item["href"] for item in nav] == [
        "/",
        "/chat",
        "/live",
        "/modules",
        "/tools",
        "/tasks",
        "/settings",
    ]


def test_right_panel_only_on_home(client) -> None:
    home = client.get("/").text
    assert 'id="rightpanel"' in home
    assert 'id="panelBtn"' in home
    for path in ("/chat", "/modules", "/tasks", "/settings", "/tools", "/live"):
        html = client.get(path).text
        assert 'id="rightpanel"' not in html, path
        assert 'id="panelBtn"' not in html, path


def test_collapse_is_persisted_and_rail_is_72px() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "axis-sidebar" in js
    assert "SIDEBAR_KEY" in js
    assert "sb-collapsed" in js

    css = (STATIC / "home.css").read_text(encoding="utf-8")
    assert "--sidebar-w: 72px" in css or "72px" in css
    assert ".app.sb-collapsed" in css


def test_theme_toggle_is_in_the_shell(client) -> None:
    for path, _key in PAGES:
        html = client.get(path).text
        assert 'id="themeBtn"' in html, path
        assert 'id="themeLabel"' in html, path
        assert 'id="themeIcon"' in html, path


def test_sidebar_markup_has_no_inline_script(client) -> None:
    for path, _key in PAGES:
        html = client.get(path).text
        assert "<script>" not in html, path
        for src in re.findall(r'<script src="([^"]+)"', html):
            assert src.startswith("/static/"), (path, src)


def test_home_keeps_panel_widths_and_layout(client) -> None:
    html = client.get("/").text
    # the grid contract is still sidebar / main / panel from home.css
    css = (STATIC / "home.css").read_text(encoding="utf-8")
    assert "--sidebar-expanded-w: 280px" in css
    assert "--panel-expanded-w: 380px" in css
    assert 'class="chat-home"' in html
    assert 'class="composer"' in html
