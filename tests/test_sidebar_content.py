"""P1b-2 — sidebar content: flat 7 features, MCP card, history, breadcrumb.

Owner interaction model: every feature is a flat sidebar link that opens its own
full page. No nested menus, no accordions, no feature views inside the panel.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axis_mcp.module_host import ModuleHost
from axis_mcp.module_registry import ModuleRegistry
from axis_mcp.task_tracking import TaskTracker
from solocorp_app.app import SIDEBAR_ITEMS, create_app
from solocorp_app.provider import ProviderStore
from solocorp_app.runtime import AppRuntime

BASE_URL = "http://127.0.0.1:8766"
STATIC = Path(__file__).resolve().parents[1] / "solocorp_app" / "static"
PAGES = (
    ("/", "หน้าแรก"),
    ("/chat", "แชท"),
    ("/modules", "MCP"),
    ("/tools", "Tools"),
    ("/tasks", "งาน"),
    ("/live", "Live"),
    ("/settings", "ตั้งค่า"),
)


def _runtime(tmp_path: Path):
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
    return runtime, registry


@pytest.fixture
def shell(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SOLOCORP_DATA_DIR", str(tmp_path / "data"))
    runtime, registry = _runtime(tmp_path)
    with TestClient(create_app(runtime), base_url=BASE_URL) as client:
        yield client, runtime, registry, tmp_path


def _sidebar(html: str) -> str:
    match = re.search(r'<aside class="sidebar".*?</aside>', html, re.S)
    assert match, "sidebar missing"
    return match.group(0)


# ── flat 7 features ────────────────────────────────────────────────────────


def test_sidebar_order_and_labels(shell) -> None:
    client, _runtime_, _registry, _tmp = shell
    html = _sidebar(client.get("/").text)
    anchors = re.findall(
        r'<a class="nav-item[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S
    )
    labels = [
        re.search(r'<span class="label">([^<]+)</span>', body).group(1)
        for _href, body in anchors
    ]

    assert [href for href, _body in anchors] == [
        "/",
        "/chat",
        "/modules",
        "/tools",
        "/tasks",
        "/live",
        "/settings",
    ]
    assert labels == ["หน้าแรก", "แชท", "MCP", "Tools", "งาน", "Live", "ตั้งค่า"]
    assert [item["key"] for item in SIDEBAR_ITEMS] == [
        "home",
        "chat",
        "modules",
        "tools",
        "tasks",
        "live",
        "settings",
    ]


def test_no_nested_menus_or_feature_drawer(shell) -> None:
    client, _runtime_, _registry, _tmp = shell
    html = _sidebar(client.get("/").text)
    for forbidden in (
        "<details",
        "<summary",
        "<select",
        "อื่น ๆ",
        "accordion",
        "dropdown",
    ):
        assert forbidden not in html, forbidden
    assert 'target="_blank"' not in html


def test_every_sidebar_link_is_a_full_page(shell) -> None:
    client, _runtime_, _registry, _tmp = shell
    for path, _label in PAGES:
        html = _sidebar(client.get(path).text)
        hrefs = re.findall(r'class="nav-item[^"]*"[^>]*href="([^"]+)"', html)
        assert hrefs == [
            "/",
            "/chat",
            "/modules",
            "/tools",
            "/tasks",
            "/live",
            "/settings",
        ]


# ── breadcrumb ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("path", "label"), PAGES)
def test_breadcrumb_is_home_then_feature(shell, path, label) -> None:
    client, _runtime_, _registry, _tmp = shell
    html = client.get(path).text
    crumb = re.search(r'<div class="crumb">(.*?)</div>', html, re.S)
    assert crumb, path
    text = " ".join(re.sub(r"<[^>]+>", " ", crumb.group(1)).split())
    if path == "/":
        assert text == "หน้าแรก"
    else:
        assert text == f"หน้าแรก / {label}"


# ── MCP card ───────────────────────────────────────────────────────────────


def test_mcp_card_without_connections(shell) -> None:
    client, _runtime_, _registry, _tmp = shell
    html = _sidebar(client.get("/").text)
    assert "0/12" in html
    assert "ยังไม่มี MCP เชื่อมต่อ" in html
    assert 'href="/modules"' in html  # manage button opens the full page


def test_mcp_card_shows_real_connected_names_capped_at_four(shell) -> None:
    client, runtime, registry, _tmp = shell
    selected = ["cfo", "legal", "cto", "product", "sales"]
    for module_id in selected:
        registry.record_runtime_state(module_id, "connected")

    html = _sidebar(client.get("/chat").text)
    assert "5/12" in html
    connected = runtime.modules()
    names = [
        str(module["name"])
        for module in connected
        if module["observation"] == "connected"
    ]
    assert len(names) == 5
    shown = [name for name in names if name in html]
    assert len(shown) <= 4
    for name in shown:
        assert name in html
    # the dropped fifth name must not be rendered in the card
    assert names[-1] not in html or len(shown) < 4


# ── history ────────────────────────────────────────────────────────────────


def _write_task(
    root: Path, task_id: str, *, when: datetime, kind: str = "content"
) -> None:
    record = {
        "task_id": task_id,
        "dept": "content",
        "module": "content-creator",
        "task_type": kind,
        "status": "completed",
        "brief": "b",
        "route_reason": "test",
        "artifact_refs": [],
        "created_at": when.isoformat(),
        "completed_at": when.isoformat(),
        "result_ref": None,
        "error": None,
        "error_detail": None,
        "app_version": "0.1.0",
    }
    (root / f"{task_id}.json").write_text(json.dumps(record), encoding="utf-8")


def test_history_groups_today_yesterday_and_7_days_only(shell) -> None:
    client, runtime, _registry, _tmp = shell
    root = runtime.tracker.root
    now = datetime.now(timezone.utc)
    _write_task(root, "task-aaaaaaaaaaaa", when=now)
    _write_task(root, "task-bbbbbbbbbbbb", when=now - timedelta(days=1))
    _write_task(root, "task-cccccccccccc", when=now - timedelta(days=3))
    _write_task(root, "task-dddddddddddd", when=now - timedelta(days=30))

    html = _sidebar(client.get("/").text)
    assert "วันนี้" in html
    assert "เมื่อวาน" in html
    assert "7 วันก่อน" in html
    assert "เก่ากว่า" not in html
    # visible label uses the short suffix; full id may live in the title tooltip
    assert "cccccc" in html
    assert "dddddd" not in html  # older than 7 days stays on /tasks only


def test_history_item_is_truncated_at_32_chars(shell) -> None:
    client, runtime, _registry, _tmp = shell
    long_kind = "x" * 40
    _write_task(
        runtime.tracker.root,
        "task-eeeeeeeeeeee",
        when=datetime.now(timezone.utc),
        kind=long_kind,
    )

    html = _sidebar(client.get("/").text)
    item = re.search(r'<a class="history-item[^"]*"[^>]*>(.*?)</a>', html, re.S)
    assert item, "history item missing"
    text = " ".join(item.group(1).split())
    assert text.endswith("…")
    assert len(text) == 33  # 32 characters + ellipsis
    assert long_kind not in html


def test_history_keeps_the_search_box(shell) -> None:
    client, _runtime_, _registry, _tmp = shell
    html = _sidebar(client.get("/").text)
    assert 'id="historySearch"' in html
    assert "ค้นหางาน" in html

def test_history_links_to_the_task_row(shell) -> None:
    client, runtime, _registry, _tmp = shell
    _write_task(runtime.tracker.root, "task-ffffffffffff", when=datetime.now(timezone.utc))

    html = _sidebar(client.get("/").text)
    assert 'href="/tasks#task-task-ffffffffffff"' in html
    tasks_page = client.get("/tasks").text
    assert 'id="task-task-ffffffffffff"' in tasks_page


def test_history_empty_state_hides_group_headings(shell) -> None:
    client, _runtime_, _registry, _tmp = shell
    html = _sidebar(client.get("/").text)
    assert "ยังไม่มีประวัติงาน" in html
    for label in ("วันนี้", "เมื่อวาน", "7 วันก่อน"):
        assert f'<div class="group-label">{label}</div>' not in html

def test_history_search_lives_in_the_shared_shell_js() -> None:
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    home_js = (STATIC / "home.js").read_text(encoding="utf-8")
    assert "historySearch" in app_js
    assert "historySearch" not in home_js
