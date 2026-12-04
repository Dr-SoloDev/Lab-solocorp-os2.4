"""No credential ships in the product; auth resolves the operator key.

Rung 1 blocker F3: the packages carried a literal admin key that went into the
wheel. These tests pin the new contract:

* shipped packages contain no credential-looking literal;
* an operator key comes from env (``SOLOCORP_ADMIN_KEY`` → ``SOLOCORP_API_KEY``)
  or from a generated per-install file (0600);
* with nothing configured, team/admin scope is **denied** (fail-closed);
* the generated key survives a restart and is never printed.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

import solocorp_secrets
from axis_mcp import auth

REPO_ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ("axis_mcp", "solocorp_app", "solocorp_skills")
# The historical hardcoded credential, assembled at runtime so this file does
# not itself contain the literal it forbids. The wheel scan is the real guard.
DEV_KEY = "sk-solocorp-admin-" + "local-dev-001"


@pytest.fixture(autouse=True)
def _isolated_secret_env(monkeypatch, tmp_path: Path):
    """No inherited operator key; data root points at the test's tmp dir."""

    monkeypatch.delenv("SOLOCORP_ADMIN_KEY", raising=False)
    monkeypatch.delenv("SOLOCORP_API_KEY", raising=False)
    monkeypatch.setenv("SOLOCORP_DATA_DIR", str(tmp_path / "data"))
    solocorp_secrets.reset_hint_state()
    yield
    solocorp_secrets.reset_hint_state()


# ── the shipped tree carries no credential ─────────────────────────────────


def test_shipped_packages_contain_no_hardcoded_admin_key() -> None:
    """A proxy for the wheel: the wheel contains exactly these packages."""

    offenders: list[str] = []
    for package in SHIPPED:
        for path in (REPO_ROOT / package).rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            if DEV_KEY in path.read_text(encoding="utf-8", errors="replace"):
                offenders.append(str(path.relative_to(REPO_ROOT)))
    assert offenders == [], f"credential literal found in shipped code: {offenders}"


def test_secret_resolver_module_has_no_credential_literal() -> None:
    text = (REPO_ROOT / "solocorp_secrets.py").read_text(encoding="utf-8")
    assert DEV_KEY not in text


def test_auth_module_has_no_static_key_registry() -> None:
    assert auth.VALID_KEYS == {}
    text = (REPO_ROOT / "axis_mcp" / "auth.py").read_text(encoding="utf-8")
    assert DEV_KEY not in text


def test_coo_and_creator_have_no_default_key_literal() -> None:
    for relative in (
        "axis_mcp/coo.py",
        "solocorp_skills/creator.py",
        "central_bus/main.py",
    ):
        text = (REPO_ROOT / relative).read_text(encoding="utf-8")
        assert DEV_KEY not in text, relative


# ── resolution order ───────────────────────────────────────────────────────


def test_admin_env_wins_over_legacy_env(monkeypatch) -> None:
    monkeypatch.setenv("SOLOCORP_ADMIN_KEY", "sk-solocorp-admin-explicit")
    monkeypatch.setenv("SOLOCORP_API_KEY", "sk-solocorp-admin-legacy")

    assert solocorp_secrets.configured_admin_key() == "sk-solocorp-admin-explicit"


def test_legacy_env_is_used_when_admin_env_missing(monkeypatch) -> None:
    monkeypatch.setenv("SOLOCORP_API_KEY", "sk-solocorp-admin-legacy")

    assert solocorp_secrets.configured_admin_key() == "sk-solocorp-admin-legacy"


def test_nothing_configured_returns_none_without_creating_a_file(
    tmp_path: Path,
) -> None:
    assert solocorp_secrets.configured_admin_key() is None
    assert not solocorp_secrets.admin_key_path().exists()


# ── generation ─────────────────────────────────────────────────────────────


def test_admin_key_generates_once_and_persists_with_mode_0600(capsys) -> None:
    generated = solocorp_secrets.admin_key()
    key_path = solocorp_secrets.admin_key_path()

    assert generated.startswith(solocorp_secrets.KEY_PREFIX)
    assert key_path.is_file()
    mode = stat.S_IMODE(key_path.stat().st_mode)
    assert mode == 0o600, oct(mode)
    assert key_path.read_text(encoding="utf-8").strip() == generated

    # The hint names the path, never the key.
    captured = capsys.readouterr()
    assert str(key_path) in captured.err
    assert generated not in captured.err

    # Second call reuses the file; no second hint.
    assert solocorp_secrets.admin_key() == generated
    assert capsys.readouterr().err == ""


def test_stored_key_is_used_after_restart(monkeypatch) -> None:
    generated = solocorp_secrets.admin_key()
    solocorp_secrets.reset_hint_state()

    # New "process": env still unset, the file is the only state.
    assert solocorp_secrets.admin_key() == generated


def test_weak_file_permissions_are_not_widened(tmp_path: Path) -> None:
    """Reusing an existing key must not write it again with a looser mode."""

    generated = solocorp_secrets.admin_key()
    path = solocorp_secrets.admin_key_path()
    os.chmod(path, 0o600)

    assert solocorp_secrets.admin_key() == generated
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


# ── auth behaviour ─────────────────────────────────────────────────────────


def test_admin_scope_denied_when_nothing_is_configured() -> None:
    assert auth.verify_scope("admin", "sk-solocorp-admin-anything") is False
    assert auth.verify_scope("team", "sk-solocorp-team-anything") is False
    assert auth.verify_scope("public", None) is True


def test_configured_key_grants_its_scope(monkeypatch) -> None:
    monkeypatch.setenv("SOLOCORP_API_KEY", "sk-solocorp-admin-operator-key")

    assert auth.verify_scope("admin", "sk-solocorp-admin-operator-key") is True
    assert auth.verify_scope("team", "sk-solocorp-admin-operator-key") is True
    assert auth.is_key_registered("sk-solocorp-admin-operator-key") is True


def test_team_key_does_not_grant_admin(monkeypatch) -> None:
    monkeypatch.setenv("SOLOCORP_API_KEY", "sk-solocorp-team-operator-key")

    assert auth.verify_scope("team", "sk-solocorp-team-operator-key") is True
    assert auth.verify_scope("admin", "sk-solocorp-team-operator-key") is False


def test_wrong_or_malformed_key_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("SOLOCORP_API_KEY", "sk-solocorp-admin-operator-key")

    assert auth.verify_scope("admin", "sk-solocorp-admin-other-key") is False
    assert auth.verify_scope("admin", "not-a-solocorp-key") is False
    assert auth.verify_scope("admin", "") is False


def test_generated_file_key_is_accepted_by_auth() -> None:
    generated = solocorp_secrets.admin_key()

    assert auth.verify_scope("admin", generated) is True
    assert auth.verify_scope("admin", generated + "x") is False


def test_server_entry_generates_the_key_on_first_run() -> None:
    """`solocorp` must not start without a resolvable admin key."""

    from solocorp_app.__main__ import _ensure_local_admin_key

    assert solocorp_secrets.configured_admin_key() is None

    _ensure_local_admin_key()

    assert solocorp_secrets.admin_key_path().is_file()
    assert solocorp_secrets.configured_admin_key()


def test_generated_key_directory_is_git_ignored() -> None:
    """Checkout dev mode writes <repo>/secret/; it must never be committed."""

    import subprocess

    repo = Path(__file__).resolve().parents[1]
    completed = subprocess.run(
        ["git", "-C", str(repo), "check-ignore", "-q", "secret/admin.key"],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode not in (0, 1):  # pragma: no cover - no git
        pytest.skip("git check-ignore is unavailable")
    assert completed.returncode == 0, "secret/admin.key must be gitignored"


def test_two_processes_agree_on_the_generated_key(tmp_path: Path) -> None:
    """Concurrent first runs must not produce two different admin keys."""

    import subprocess
    import sys

    data_root = tmp_path / "data"
    env = {
        **os.environ,
        "SOLOCORP_DATA_DIR": str(data_root),
        "PYTHONPATH": str(REPO_ROOT),
    }
    env.pop("SOLOCORP_ADMIN_KEY", None)
    env.pop("SOLOCORP_API_KEY", None)
    code = "from solocorp_secrets import admin_key; print(admin_key())"

    processes = [
        subprocess.Popen(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT),
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for _ in range(2)
    ]
    keys = []
    for process in processes:
        stdout, stderr = process.communicate(timeout=60)
        if process.returncode != 0:
            # Never skip here: a failing import/resolver is exactly the failure
            # this test exists to catch. A skip would hide it.
            pytest.fail(
                "admin key subprocess failed "
                f"(rc={process.returncode}): {stderr.decode('utf-8', 'replace')[-600:]}"
            )
        keys.append(stdout.strip().splitlines()[-1])

    assert keys[0] == keys[1]
    stored = (data_root / "secret" / "admin.key").read_text(encoding="utf-8").strip()
    assert keys[0] == stored
