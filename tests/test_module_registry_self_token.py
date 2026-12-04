"""The ``self`` interpreter token in the module registry (Rung 1).

A shipped registry must not name one machine's interpreter. ``command[0] ==
"self"`` resolves to ``sys.executable`` — the interpreter running the app —
so a pipx install, a plain venv install and a repo checkout all spawn modules
with the right Python. Stored interpreter paths keep working unchanged; that
backward compatibility is tested here too because old registries are on disk
in every existing checkout.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from axis_mcp import module_registry
from axis_mcp.module_registry import ModuleRegistry, portable_command
from axis_mcp.module_registry_schema import validate_config, validate_config_module

REPO_ROOT = Path(__file__).resolve().parents[1]


def _entry(command: list[str]) -> dict:
    return {
        "status": "enabled",
        "transport": "stdio",
        "command": command,
        "description": "test module",
    }


# ── resolver ────────────────────────────────────────────────────────────────


def test_self_token_resolves_to_running_interpreter() -> None:
    assert portable_command(["self", "-m", "axis_mcp.server"]) == [
        sys.executable,
        "-m",
        "axis_mcp.server",
    ]


def test_self_token_alone_resolves() -> None:
    assert portable_command(["self"]) == [sys.executable]


def test_existing_interpreter_path_is_preserved() -> None:
    """Backward compat: a configured interpreter that exists is authoritative."""

    command = [sys.executable, "-m", "axis_mcp.server"]
    assert portable_command(command) == command


def test_missing_venv_interpreter_falls_back_to_running_interpreter() -> None:
    """Old registries stored `.venv/bin/python3`; absent here → sys.executable."""

    missing = str(Path("/nonexistent-rung1").resolve() / ".venv" / "bin" / "python3")
    assert portable_command([missing, "-m", "axis_mcp.server"]) == [
        sys.executable,
        "-m",
        "axis_mcp.server",
    ]


def test_repo_venv_path_is_kept_when_it_exists() -> None:
    """In this checkout `.venv/bin/python3` exists, so it is not rewritten."""

    repo_python = REPO_ROOT / ".venv" / "bin" / "python3"
    if not repo_python.exists():  # pragma: no cover - environment dependent
        pytest.skip("repo .venv is not installed")
    assert portable_command([".venv/bin/python3", "-m", "axis_mcp.server"]) == [
        ".venv/bin/python3",
        "-m",
        "axis_mcp.server",
    ]


def test_non_python_command_is_untouched() -> None:
    command = ["/bin/echo", "tool"]
    assert portable_command(command) == command


# ── shipped defaults and tracked config ─────────────────────────────────────


def test_every_default_module_uses_the_self_token() -> None:
    for module_id, entry in module_registry.DEFAULT_MODULES.items():
        command = entry.get("command")
        assert isinstance(command, list) and command, module_id
        assert command[0] == module_registry.SELF_PYTHON_TOKEN, module_id
        assert "-m" in command, module_id


def test_tracked_config_uses_the_self_token() -> None:
    document = json.loads(
        module_registry.DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    )
    modules = {k: v for k, v in document.items() if k != "_meta"}
    assert modules
    for module_id, entry in modules.items():
        assert entry["command"][0] == "self", module_id


def test_tracked_config_and_defaults_validate() -> None:
    assert validate_config(module_registry.DEFAULT_MODULES) == []
    document = json.loads(
        module_registry.DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    )
    assert validate_config(document) == []


def test_registry_resolves_self_when_reading_module_config(tmp_path: Path) -> None:
    config = tmp_path / "config" / "module-registry.json"
    config.parent.mkdir(parents=True)
    config.write_text(
        json.dumps(
            {
                "_meta": {"schema_version": 2, "total_modules": 1},
                "content-creator": _entry(
                    ["self", "-m", "axis_mcp.departments.content_mcp"]
                ),
            }
        ),
        encoding="utf-8",
    )
    registry = ModuleRegistry(registry_path=config, state_path=tmp_path / "state.json")

    resolved = registry.module_config("content-creator")
    assert resolved["command"] == [
        sys.executable,
        "-m",
        "axis_mcp.departments.content_mcp",
    ]


# ── schema ──────────────────────────────────────────────────────────────────


def test_schema_accepts_self_only_as_interpreter() -> None:
    assert validate_config_module("m", _entry(["self", "-m", "pkg"])) == []


def test_schema_rejects_self_outside_position_zero() -> None:
    errors = validate_config_module("m", _entry(["python3", "-m", "self"]))
    assert errors and "self" in errors[0]
