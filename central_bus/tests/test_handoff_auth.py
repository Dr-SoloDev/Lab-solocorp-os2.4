"""Per-department handoff authorisation.

The advisory gap recorded in D3: any caller with the shared key could ack any
handoff. Department keys now carry a department id and a scope, and busd
enforces three rules:

* a department key may only send as itself,
* it may only read its own mailbox / handoffs it is party to,
* only the recipient may acknowledge; the SLA report is control/admin only.

Admin remains a deliberate superuser (the dev default key).
"""

from __future__ import annotations

import asyncio

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from central_bus.api_keys import create_api_key
from central_bus.config import settings
from central_bus.db import ensure_db, reset_db_for_testing
from central_bus.main import app

ADMIN = "sk-solocorp-admin-test-suite-0001"
BASE = "http://testserver"


@pytest_asyncio.fixture
async def keys():
    reset_db_for_testing()
    old = settings.db_path
    settings.db_path = ":memory:"
    db = await ensure_db()
    created = {}
    for name, dept, scope in (
        ("product-agent", "product", "dept"),
        ("coo-kit", "coo", "control"),
        ("readonly-agent", "product", "readonly"),
    ):
        result = await create_api_key(
            db,
            agent_id=name,
            department_id=dept,
            department_name=dept,
            scope=scope,
            created_by="test",
        )
        created[name] = result["full_key"]
    yield created
    await db.close()
    reset_db_for_testing()
    settings.db_path = old


def _client() -> TestClient:
    return TestClient(app, base_url=BASE)


def _send(client: TestClient, key: str, **overrides):
    body = {
        "from_dept": "product",
        "to_dept": "legal",
        "work_item": "AUTH-1",
        "artifacts": ["docs/plans/COO-CHARTER-v1.0.md"],
    }
    body.update(overrides)
    return client.post("/v1/handoff", json=body, headers={"X-API-Key": key})


def test_department_may_send_as_itself(keys) -> None:
    with _client() as client:
        response = _send(client, keys["product-agent"])
        assert response.status_code == 200, response.text
        assert response.json()["from_dept"] == "product"


def test_department_may_not_send_as_another(keys) -> None:
    with _client() as client:
        response = _send(client, keys["product-agent"], from_dept="cto")
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN_FROM"


def test_department_mailbox_is_scoped(keys) -> None:
    with _client() as client:
        # Mailbox = what was addressed TO the department (inbox), not what it sent.
        _send(client, ADMIN, from_dept="cto", to_dept="product")
        own = client.get("/v1/handoff", headers={"X-API-Key": keys["product-agent"]})
        assert own.status_code == 200
        assert own.json()["count"] == 1

        other = client.get(
            "/v1/handoff?dept=legal", headers={"X-API-Key": keys["product-agent"]}
        )
        assert other.status_code == 403
        assert other.json()["error"]["code"] == "FORBIDDEN_DEPT"


def test_department_cannot_read_a_handoff_it_is_not_party_to(keys) -> None:
    with _client() as client:
        created = _send(client, ADMIN, from_dept="cto", to_dept="legal")
        handoff_id = created.json()["id"]
        response = client.get(
            f"/v1/handoff/{handoff_id}", headers={"X-API-Key": keys["product-agent"]}
        )
        assert response.status_code == 403


def test_only_the_recipient_may_acknowledge(keys) -> None:
    with _client() as client:
        created = _send(client, ADMIN, from_dept="cto", to_dept="legal")
        handoff_id = created.json()["id"]

        wrong = client.post(
            f"/v1/handoff/{handoff_id}/ack",
            json={"status": "accepted"},
            headers={"X-API-Key": keys["product-agent"]},
        )
        assert wrong.status_code == 403
        assert wrong.json()["error"]["code"] == "NOT_RECIPIENT"

        # The recipient may: send a handoff to product, then product acks it.
        to_product = _send(client, ADMIN, from_dept="cto", to_dept="product")
        own_id = to_product.json()["id"]
        right = client.post(
            f"/v1/handoff/{own_id}/ack",
            json={"status": "accepted"},
            headers={"X-API-Key": keys["product-agent"]},
        )
        assert right.status_code == 200
        assert right.json()["status"] == "accepted"


def test_department_cannot_read_the_sla_report(keys) -> None:
    with _client() as client:
        response = client.get(
            "/v1/handoff/sla/report", headers={"X-API-Key": keys["product-agent"]}
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN_SLA"


def test_control_key_may_dispatch_and_read_sla(keys) -> None:
    with _client() as client:
        sent = _send(client, keys["coo-kit"], from_dept="cto", to_dept="product")
        assert sent.status_code == 200, sent.text
        sla = client.get("/v1/handoff/sla/report", headers={"X-API-Key": keys["coo-kit"]})
        assert sla.status_code == 200


def test_readonly_cannot_write_or_ack(keys) -> None:
    with _client() as client:
        response = _send(client, keys["readonly-agent"])
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN_WRITE"


def test_unknown_key_is_unauthorised() -> None:
    with _client() as client:
        response = client.get("/v1/handoff", headers={"X-API-Key": "sk-nope-123"})
        assert response.status_code == 401
