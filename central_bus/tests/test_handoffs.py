"""Handoff contract tests — validation, delivery, ack, SLA, escalation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import pytest_asyncio

from central_bus import handoffs
from central_bus.db import DbManager


@pytest_asyncio.fixture
async def db():
    manager = DbManager(db_path=":memory:")
    await manager.init()
    yield manager
    await manager.close()


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Point ROOT/POLICY_PATH at tmp so nothing is written into the repo."""

    policy = tmp_path / "config" / "departments.json"
    policy.parent.mkdir(parents=True)
    policy.write_text(
        json.dumps(
            {
                "operational": [
                    {"id": "cto"},
                    {"id": "product"},
                    {"id": "legal"},
                    {"id": "content-creator"},
                ],
                "planned": [{"id": "cfo"}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(handoffs, "ROOT", tmp_path)
    monkeypatch.setattr(handoffs, "POLICY_PATH", policy)
    return tmp_path


def _valid(**overrides):
    body = {
        "from_dept": "cto",
        "to_dept": "product",
        "work_item": "PRD-2026-042",
        "artifacts": ["central_bus/cto/design.md"],
        "priority": "P1",
    }
    body.update(overrides)
    return body


async def test_policy_lists_operational_departments(workspace) -> None:
    rules = handoffs.policy()
    assert rules["contract"] == "handoff/1"
    assert set(rules["operational_departments"]) == {
        "cto",
        "product",
        "legal",
        "content-creator",
    }
    assert rules["sla_hours"] == 24


async def test_create_delivers_envelope_to_recipient(db, workspace) -> None:
    result = await handoffs.create_handoff(db, _valid())
    assert result["status"] == "pending"
    assert result["from_dept"] == "cto" and result["to_dept"] == "product"
    envelope_path = workspace / result["envelope_path"]
    assert envelope_path.is_file()
    envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
    assert envelope["contract"] == "handoff/1"
    assert envelope["handoff_id"] == result["id"]
    assert envelope["artifacts"] == ["central_bus/cto/design.md"]


async def test_planned_department_is_refused(db, workspace) -> None:
    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.create_handoff(db, _valid(to_dept="cfo"))
    assert exc.value.code == "not_operational"


async def test_self_handoff_is_refused(db, workspace) -> None:
    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.create_handoff(db, _valid(to_dept="cto"))
    assert exc.value.code == "self_handoff"


async def test_missing_work_item_is_refused(db, workspace) -> None:
    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.create_handoff(db, _valid(work_item="  "))
    assert exc.value.code == "missing_work_item"


async def test_needs_artifacts_or_deadline(db, workspace) -> None:
    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.create_handoff(db, _valid(artifacts=[]))
    assert exc.value.code == "missing_payload"


async def test_artifact_path_may_not_escape(db, workspace) -> None:
    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.create_handoff(db, _valid(artifacts=["../../etc/passwd"]))
    assert exc.value.code == "invalid_artifacts"


async def test_envelope_cap_rejects_payloads(db, workspace, monkeypatch) -> None:
    monkeypatch.setattr(handoffs, "MAX_ENVELOPE_BYTES", 200)
    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.create_handoff(db, _valid())
    assert exc.value.code == "envelope_too_large"


async def test_rate_limit_stops_a_flood(db, workspace, monkeypatch) -> None:
    monkeypatch.setattr(handoffs, "RATE_LIMIT_PER_HOUR", 2)
    await handoffs.create_handoff(db, _valid())
    await handoffs.create_handoff(db, _valid())
    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.create_handoff(db, _valid())
    assert exc.value.code == "rate_limited"
    assert exc.value.status_code == 429


async def test_ack_sets_status_and_time(db, workspace) -> None:
    created = await handoffs.create_handoff(db, _valid())
    acked = await handoffs.ack_handoff(db, created["id"], "accepted", "looks good", "product")
    assert acked["status"] == "accepted"
    assert acked["acked_at"]
    assert "ack by product" in (acked["note"] or "")

    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.ack_handoff(db, created["id"], "done")
    assert exc.value.code == "already_acknowledged"


async def test_ack_rejects_an_invalid_status(db, workspace) -> None:
    created = await handoffs.create_handoff(db, _valid())
    with pytest.raises(handoffs.HandoffError) as exc:
        await handoffs.ack_handoff(db, created["id"], "maybe")
    assert exc.value.code == "invalid_status"


async def test_sla_report_marks_overdue(db, workspace) -> None:
    await handoffs.create_handoff(
        db, _valid(deadline="2020-01-01T00:00:00+00:00", artifacts=[])
    )
    report = await handoffs.sla_report(db)
    assert report["pending"] == 1
    assert report["overdue"] == 1
    assert report["items"][0]["overdue"] is True


async def test_list_filters_by_recipient_and_status(db, workspace) -> None:
    first = await handoffs.create_handoff(db, _valid())
    await handoffs.create_handoff(db, _valid(to_dept="legal", artifacts=["a.md"]))
    await handoffs.ack_handoff(db, first["id"], "done")

    product = await handoffs.list_handoffs(db, dept="product")
    assert len(product) == 1 and product[0]["id"] == first["id"]
    pending = await handoffs.list_handoffs(db, status="pending")
    assert len(pending) == 1 and pending[0]["to_dept"] == "legal"


async def test_escalation_is_recorded(db, workspace) -> None:
    result = await handoffs.create_escalation(
        db, source="coo", title="overdue", detail="x", severity="critical"
    )
    assert result["status"] == "open"
    row = await db.fetch_one("SELECT * FROM escalations WHERE id = ?", (result["escalation_id"],))
    assert row is not None and row["severity"] == "critical"


# ── endpoint surface ────────────────────────────────────────────────────────


def test_endpoints_create_list_and_ack(workspace, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from central_bus.config import settings
    from central_bus.db import ensure_db, reset_db_for_testing
    from central_bus.main import app

    import asyncio

    reset_db_for_testing()
    old = settings.db_path
    settings.db_path = ":memory:"
    asyncio.run(ensure_db())
    client = TestClient(app)
    client.headers.setdefault("X-API-Key", "sk-solocorp-admin-test-suite-0001")
    try:
        policy = client.get("/v1/handoff/policy")
        assert policy.status_code == 200 and policy.json()["contract"] == "handoff/1"

        created = client.post("/v1/handoff", json=_valid())
        assert created.status_code == 200, created.text
        handoff_id = created.json()["id"]

        listed = client.get("/v1/handoff?dept=product")
        assert listed.status_code == 200 and listed.json()["count"] == 1

        acked = client.post(f"/v1/handoff/{handoff_id}/ack", json={"status": "accepted"})
        assert acked.status_code == 200 and acked.json()["status"] == "accepted"

        bad = client.post("/v1/handoff", json=_valid(to_dept="cfo"))
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "NOT_OPERATIONAL"
    finally:
        reset_db_for_testing()
        settings.db_path = old
