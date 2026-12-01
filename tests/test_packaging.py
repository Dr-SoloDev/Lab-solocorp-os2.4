"""Packaging contract (Rung 1): what ``pip install .`` must deliver.

These tests read ``pyproject.toml`` as data. They exist because packaging
breaks silently — a missing package, entry point or package-data entry is
invisible until someone installs the wheel on a clean machine. Everything
asserted here is also executed for real in the Rung 1 acceptance run
(clean venv → install → server → module spawn → artifact).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("tomllib", reason="tomllib requires Python 3.11+")

import tomllib  # noqa: E402

from solocorp_app import APP_VERSION  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
REGISTRY = REPO_ROOT / "config" / "module-registry.json"


def _pyproject() -> dict:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def test_pyproject_exists_and_parses() -> None:
    assert PYPROJECT.is_file()
    assert _pyproject()["project"]["name"] == "solocorp"


def test_version_matches_the_app_version() -> None:
    assert _pyproject()["project"]["version"] == APP_VERSION


def test_console_script_points_at_the_module_entry() -> None:
    scripts = _pyproject()["project"]["scripts"]
    assert scripts["solocorp"] == "solocorp_app.__main__:main"

    from solocorp_app.__main__ import main

    assert callable(main)


def test_packages_cover_app_mcp_and_skills() -> None:
    find = _pyproject()["tool"]["setuptools"]["packages"]["find"]
    included = find["include"]
    for package in ("axis_mcp*", "solocorp_app*", "solocorp_skills*"):
        assert package in included
    # Runtime artifacts that live under the source tree must not ship.
    assert "axis_mcp.central_bus*" in find["exclude"]


def test_repo_root_lock_helper_is_declared_as_a_py_module() -> None:
    modules = _pyproject()["tool"]["setuptools"]["py-modules"]
    assert "solocorp_lock" in modules
    assert (REPO_ROOT / "solocorp_lock.py").is_file()


def test_runtime_dependencies_cover_a_clean_install() -> None:
    deps = "\n".join(_pyproject()["project"]["dependencies"]).lower()
    for requirement in ("fastapi", "uvicorn", "jinja2", "mcp", "python-dotenv"):
        assert requirement in deps, requirement
    # mcp 2.x changes the tool manager API this build depends on.
    assert "mcp>=1.28.1,<2.0.0" in deps


def test_python_version_floor_is_declared() -> None:
    assert _pyproject()["project"]["requires-python"].startswith(">=3.")


def test_pyproject_has_no_host_paths_or_secrets() -> None:
    text = PYPROJECT.read_text(encoding="utf-8")
    assert "/data/projects" not in text
    assert "/home/" not in text
    assert not re.search(r"sk-[A-Za-z0-9]", text)
    assert "api_key" not in text.lower()


def test_setuptools_config_does_not_hardcode_an_interpreter() -> None:
    """The install must not bake this machine's `.venv` into metadata."""

    assert ".venv/bin/python3" not in PYPROJECT.read_text(encoding="utf-8")


def test_tracked_registry_never_names_a_local_interpreter() -> None:
    document = json.loads(REGISTRY.read_text(encoding="utf-8"))
    modules = {k: v for k, v in document.items() if k != "_meta"}
    assert len(modules) == document["_meta"]["total_modules"]
    for module_id, entry in modules.items():
        assert entry["command"][0] == "self", module_id
        assert not entry["command"][0].startswith("/"), module_id
