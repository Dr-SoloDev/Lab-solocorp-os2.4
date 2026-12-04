"""Phase B — Tools catalog: B1 API + B2/B3 lifecycle.

Contract: GET /api/tools -> {"modules": [{"id","name","status_text","tools":[{"name","description"}],"error"}]}
* Read-only, no command/api_key/brief/secret.
* Loop runtime.modules() where observation == "connected" only.
* Each module try/except separate — one failure not hiding others.
* If MCP replies tools not a list -> error, tools:[].
* Fail-open: offline -> modules:[] 200, never 500.
* Disabled / not-connected modules never appear.

Spec B4: test_tools_lists_only_connected must cover connected / disabled / error.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from axis_mcp.module_host import ModuleHost
from axis_mcp.module_registry import ModuleRegistry
from axis_mcp.task_tracking import TaskTracker
from solocorp_app.app import create_app
from solocorp_app.provider import ProviderStore
from solocorp_app.runtime import AppRuntime

BASE_URL = "http://127.0.0.1:8766"


class FakeClient:
    def __init__(self, tools=None, fail=False, bad_list=False):
        self.closed = False
        self._tools = tools
        self.fail = fail
        self.bad_list = bad_list
        self.calls = 0

    def request(self, method, params, *, timeout):
        assert method == "tools/list"
        assert timeout == 5.0
        self.calls += 1
        if self.fail:
            raise RuntimeError("module process exited")
        if self.bad_list:
            return {"tools": "not-a-list"}
        if self._tools is not None:
            return {"tools": self._tools}
        return {
            "tools": [
                {"name": "alpha_tool", "description": "alpha desc"},
                {"name": "beta_tool", "description": "x" * 200},
            ]
        }

    def call_tool(self, name, arguments, *, timeout):  # pragma: no cover
        return {}

    def close(self):
        self.closed = True


@pytest.fixture
def tmp_runtime(tmp_path: Path):
    registry = ModuleRegistry(
        registry_path=tmp_path / "config" / "module-registry.json",
        state_path=tmp_path / "state" / "module-registry.state.json",
    )
    clients: list[FakeClient] = []

    def factory(command, **kwargs):
        c = FakeClient()
        clients.append(c)
        return c

    host = ModuleHost(registry, client_factory=factory, cwd=tmp_path)
    provider = ProviderStore(
        config_path=tmp_path / "config" / "provider.json",
        credentials_path=tmp_path / "config" / "provider.credentials.json",
        env={},
    )
    tracker = TaskTracker(tmp_path / "tasks")
    runtime = AppRuntime(
        registry=registry,
        host=host,
        provider=provider,
        tracker=tracker,
        health_interval=0,
    )
    app = create_app(runtime, install_lifespan=False)
    with TestClient(app, base_url=BASE_URL) as client:
        yield SimpleNamespace(
            client=client,
            runtime=runtime,
            registry=registry,
            host=host,
            clients=clients,
            tmp=tmp_path,
        )
    runtime.close()


def test_tools_lists_only_connected(tmp_path: Path):
    """B4 gate: connected / disabled / error, fail-open, no secret, only connected."""
    # --- 1. offline fail-open: no connected -> modules:[] 200 ---
    reg = ModuleRegistry(
        registry_path=tmp_path / "config" / "module-registry.json",
        state_path=tmp_path / "state" / "s.json",
    )
    host = ModuleHost(reg, client_factory=lambda *a, **k: FakeClient(), cwd=tmp_path)
    provider = ProviderStore(
        config_path=tmp_path / "config" / "provider.json",
        credentials_path=tmp_path / "config" / "cred.json",
        env={},
    )
    rt = AppRuntime(
        registry=reg,
        host=host,
        provider=provider,
        tracker=TaskTracker(tmp_path / "tasks"),
        health_interval=0,
    )
    app = create_app(rt, install_lifespan=False)
    with TestClient(app, base_url=BASE_URL) as c:
        r = c.get("/api/tools")
        assert r.status_code == 200
        body = r.json()
        assert "modules" in body
        assert body["modules"] == []
        # no secret keys at top level either
        dumped = json.dumps(body).lower()
        for bad in (
            "command",
            "api_key",
            "api_key_ref",
            "credential",
            "secret",
            "brief",
        ):
            assert bad not in dumped

    # --- 2. connected appears, disabled do not ---
    tmp2 = Path(tempfile.mkdtemp())
    reg2 = ModuleRegistry(
        registry_path=tmp2 / "config" / "module-registry.json",
        state_path=tmp2 / "state" / "s.json",
    )
    host2 = ModuleHost(reg2, client_factory=lambda *a, **k: FakeClient(), cwd=tmp2)
    prov2 = ProviderStore(
        config_path=tmp2 / "config" / "p.json",
        credentials_path=tmp2 / "config" / "c.json",
        env={},
    )
    rt2 = AppRuntime(
        registry=reg2,
        host=host2,
        provider=prov2,
        tracker=TaskTracker(tmp2 / "tasks"),
        health_interval=0,
    )
    app2 = create_app(rt2, install_lifespan=False)
    with TestClient(app2, base_url=BASE_URL) as c:
        # connect one module
        host2.connect("content-creator")
        # disable another (should never appear even though enabled originally)
        reg2.update("cfo", "disabled")
        # also ensure cto stays enabled but not connected -> should not appear
        r = c.get("/api/tools")
        assert r.status_code == 200
        mods = r.json()["modules"]
        ids = [m["id"] for m in mods]
        assert "content-creator" in ids
        assert "cfo" not in ids
        assert "cto" not in ids
        # contract shape
        m = next(x for x in mods if x["id"] == "content-creator")
        assert set(m.keys()) >= {"id", "name", "status_text", "tools", "error"}
        assert m["status_text"] == "connected"
        assert isinstance(m["tools"], list)
        assert m["tools"][0]["name"] == "alpha_tool"
        assert "description" in m["tools"][0]
        assert m["error"] is None
        # no secret leak
        dumped = json.dumps(r.json()).lower()
        for bad in ("command", "api_key", "brief"):
            assert bad not in dumped
        # only connected modules appear -> count ==1
        assert len(mods) == 1

    # --- 3. per-module error: one good one bad, bad returns error tools:[] but other still shows ---
    tmp3 = Path(tempfile.mkdtemp())
    reg3 = ModuleRegistry(
        registry_path=tmp3 / "config" / "module-registry.json",
        state_path=tmp3 / "state" / "s.json",
    )
    # Prepare two distinct clients: good and bad
    good = FakeClient(tools=[{"name": "good_tool", "description": "ok"}])
    bad = FakeClient(bad_list=True)
    # factory not used after we inject _connections directly; but we still need a factory for connect path not taken
    host3 = ModuleHost(reg3, client_factory=lambda *a, **k: FakeClient(), cwd=tmp3)
    prov3 = ProviderStore(
        config_path=tmp3 / "config" / "p.json",
        credentials_path=tmp3 / "config" / "c.json",
        env={},
    )
    rt3 = AppRuntime(
        registry=reg3,
        host=host3,
        provider=prov3,
        tracker=TaskTracker(tmp3 / "tasks"),
        health_interval=0,
    )
    # inject connections without going through connect (so we control bad_list)
    host3._connections["content-creator"] = good
    host3._connections["cto"] = bad
    reg3.record_runtime_state("content-creator", "connected")
    reg3.record_runtime_state("cto", "connected")
    app3 = create_app(rt3, install_lifespan=False)
    with TestClient(app3, base_url=BASE_URL) as c:
        r = c.get("/api/tools")
        assert r.status_code == 200
        mods = {m["id"]: m for m in r.json()["modules"]}
        assert len(mods) == 2
        # good
        assert mods["content-creator"]["error"] is None
        assert mods["content-creator"]["tools"] == [
            {"name": "good_tool", "description": "ok"}
        ]
        # bad -> invalid list => error
        assert mods["cto"]["tools"] == []
        assert mods["cto"]["error"] is not None
        assert "invalid tools/list" in mods["cto"]["error"].lower()
        # ensure 500 never happens, other still visible
        assert "good_tool" in json.dumps(r.json())

    # --- 4. runtime error (exception during request) also per-module fail-open ---
    tmp4 = Path(tempfile.mkdtemp())
    reg4 = ModuleRegistry(
        registry_path=tmp4 / "config" / "module-registry.json",
        state_path=tmp4 / "state" / "s.json",
    )
    boom = FakeClient(fail=True)
    ok2 = FakeClient(tools=[{"name": "ok2", "description": "d2"}])
    host4 = ModuleHost(reg4, client_factory=lambda *a, **k: FakeClient(), cwd=tmp4)
    prov4 = ProviderStore(
        config_path=tmp4 / "config" / "p.json",
        credentials_path=tmp4 / "config" / "c.json",
        env={},
    )
    rt4 = AppRuntime(
        registry=reg4,
        host=host4,
        provider=prov4,
        tracker=TaskTracker(tmp4 / "tasks"),
        health_interval=0,
    )
    host4._connections["content-creator"] = ok2
    host4._connections["cto"] = boom
    reg4.record_runtime_state("content-creator", "connected")
    reg4.record_runtime_state("cto", "connected")
    app4 = create_app(rt4, install_lifespan=False)
    with TestClient(app4, base_url=BASE_URL) as c:
        r = c.get("/api/tools")
        assert r.status_code == 200
        mods = {m["id"]: m for m in r.json()["modules"]}
        assert mods["content-creator"]["tools"] == [
            {"name": "ok2", "description": "d2"}
        ]
        assert mods["cto"]["tools"] == []
        assert (
            "exited" in mods["cto"]["error"].lower()
            or "runtime" in mods["cto"]["error"].lower()
        )


def test_tools_api_never_leaks_command_or_brief(tmp_runtime):
    tmp_runtime.host.connect("content-creator")
    # create a task with secret brief to ensure it does not leak via tools
    tmp_runtime.runtime.tracker.create(
        dept="content", module="content-creator", brief="secret brief 12345"
    )
    r = tmp_runtime.client.get("/api/tools")
    assert r.status_code == 200
    dumped = json.dumps(r.json(), ensure_ascii=False)
    assert "secret brief" not in dumped
    assert "command" not in dumped.lower()
    # shape: tools entries only name+description
    for mod in r.json()["modules"]:
        for tool in mod["tools"]:
            assert set(tool.keys()) == {"name", "description"}


def test_tools_page_renders_search_and_count_chip(tmp_runtime):
    html = tmp_runtime.client.get("/tools").text
    assert 'id="tools-search"' in html
    assert 'id="tools-total"' in html
    assert "data-tools-total" in html
    assert "ยังไม่มี MCP ที่เปิด" in html
    assert "Refresh" in html
    # bottom tab still there
    assert "MCP Catalog" in html or "MCP" in html
