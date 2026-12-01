"""Repo-wide pytest configuration.

The product ships **no** admin credential: :mod:`solocorp_secrets` resolves one
from ``SOLOCORP_ADMIN_KEY`` / ``SOLOCORP_API_KEY`` or from
``<data root>/secret/admin.key`` (generated, mode 0600, first use).

Tests that exercise the bus and the MCP auth layer need a known key — exactly
like an operator does. This fixture configures one explicitly for the whole
suite, so no test relies on a credential compiled into the package. The value
is test-only and never imported by shipped code; individual tests can override
``SOLOCORP_API_KEY`` with ``monkeypatch`` when they test a different scope.
"""

from __future__ import annotations

import pytest

#: Test fixture credential (admin scope). Not shipped and not the historical
#: dev key: it exists only so auth tests have something configured, exactly
#: like an operator setting SOLOCORP_API_KEY.
TEST_ADMIN_KEY = "sk-solocorp-admin-test-suite-0001"


@pytest.fixture(autouse=True)
def _configured_admin_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOLOCORP_API_KEY", TEST_ADMIN_KEY)
    monkeypatch.delenv("SOLOCORP_ADMIN_KEY", raising=False)
