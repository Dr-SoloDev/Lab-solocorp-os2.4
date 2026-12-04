"""COO MCP tools — payload shapes and pass-through, with a fake bus."""

from __future__ import annotations

import json

import pytest

from axis_mcp import coo


class FakeBus:
    def __init__(self, responses: dict[str, dict] | None = None) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []
        self.responses = responses or {}

    def __call__(self, method: str, path: str, payload: dict | None = None):
        self.calls.append((method, path, payload))
        for prefix, response in self.responses.items():
            if path.startswith(prefix):
                return response
        if path.startswith("/v1/health"):
            return {"status": "ok", "db": {"queue_pending": 2, "queue_failed": 0, "queue_dead": 1}}
        if path.startswith("/v1/handoff/sla/report"):
            return {"sla_hours": 24, "pending": 1, "overdue": 1, "oldest_age_hours": 30.0, "items": []}
        if path.startswith("/v1/handoff/policy"):
            return {"contract": "handoff/1", "operational_departments": ["cto", "product"]}
        if path.startswith("/v1/handoff?"):
            return {"count": 1, "handoffs": [{"id": "ho-1", "status": "pending"}]}
        if path.startswith("/v1/handoff/ho-"):
            return {"id": "ho-1", "from_dept": "cto", "to_dept": "product", "status": "pending",
                    "work_item": "PRD-1", "age_hours": 30.0, "deadline": None, "artifacts": ["a.md"]}
        return {"id": "ho-1", "status": "pending"}


@pytest.fixture
def bus(monkeypatch):
    fake = FakeBus()
    monkeypatch.setattr(coo, "_request", fake)
    return fake


def _payload(text: str) -> dict:
    return json.loads(text)


def test_policy(bus) -> None:
    data = _payload(coo.coo_bus_policy())
    assert data["status"] == "ok"
    assert data["contract"] == "handoff/1"
    assert data["runtime"]["status"] in {"current", "stale", "unknown"}


def test_daily_digest_flags_attention(bus) -> None:
    data = _payload(coo.coo_daily_digest())
    assert data["queue"] == {"pending": 2, "failed": 0, "dead": 1}
    assert data["handoffs"]["pending"] == 1
    assert data["handoffs"]["overdue"] == 1
    assert data["needs_attention"] is True


def test_dispatch_passes_the_contract_body(bus) -> None:
    data = _payload(
        coo.coo_dispatch_handoff(
            "cto", "product", "PRD-2026-042",
            artifacts=["central_bus/cto/design.md"], priority="P1", trace_id="t-1",
        )
    )
    assert data["status"] == "ok"
    assert data["handoff"]["status"] == "pending"
    method, path, payload = bus.calls[-1]
    assert (method, path) == ("POST", "/v1/handoff")
    assert payload["from_dept"] == "cto" and payload["to_dept"] == "product"
    assert payload["artifacts"] == ["central_bus/cto/design.md"]
    assert payload["priority"] == "P1" and payload["trace_id"] == "t-1"


def test_dispatch_passes_policy_errors_through(monkeypatch) -> None:
    fake = FakeBus({"/v1/handoff": {"error": {"code": "NOT_OPERATIONAL"}, "http_status": 422}})
    monkeypatch.setattr(coo, "_request", fake)
    data = _payload(coo.coo_dispatch_handoff("cto", "cfo", "PRD-1", artifacts=["a.md"]))
    assert data["http_status"] == 422
    assert data["error"]["code"] == "NOT_OPERATIONAL"


def test_inbox_encodes_the_department(bus) -> None:
    _payload(coo.coo_inbox("content-creator", status="pending"))
    method, path, _ = bus.calls[-1]
    assert method == "GET"
    assert path == "/v1/handoff?dept=content-creator&status=pending"


def test_ack_posts_status_and_note(bus) -> None:
    _payload(coo.coo_ack("ho-1", "accepted", "looks good", "product"))
    method, path, payload = bus.calls[-1]
    assert method == "POST" and path == "/v1/handoff/ho-1/ack"
    assert payload == {"status": "accepted", "note": "looks good", "agent_id": "product"}


def test_sla_report(bus) -> None:
    data = _payload(coo.coo_sla_report())
    assert data["overdue"] == 1 and data["sla_hours"] == 24


def test_escalate_reads_then_writes(bus) -> None:
    data = _payload(coo.coo_escalate("ho-1", "no ack in 30h", "critical"))
    assert data["status"] == "ok"
    assert data["escalation"]["status"] == "pending"
    methods = [(m, p) for m, p, _ in bus.calls]
    assert ("GET", "/v1/handoff/ho-1") in methods
    method, path, payload = bus.calls[-1]
    assert (method, path) == ("POST", "/v1/escalations")
    assert payload["severity"] == "critical"
    assert "cto" in payload["title"] and "product" in payload["title"]


def test_bus_unavailable_is_reported_not_raised(monkeypatch) -> None:
    monkeypatch.setattr(
        coo,
        "_request",
        lambda *a, **k: {"status": "error", "error": "bus_unavailable", "message": "refused"},
    )
    data = _payload(coo.coo_daily_digest())
    assert data["error"] == "bus_unavailable"
