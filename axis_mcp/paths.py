"""Relocatable runtime paths — one answer for "where does data live?".

Rung 1 (2026-12-01): the app must work when it is *installed* (``pip install``
/ ``pipx``) on a machine that has no source checkout. Before this module every
runtime path was repo-relative, so an installed package would have written
KYC-free state into ``site-packages`` — and on a read-only install it would
have failed instead.

Resolution order, highest first:

1. **Explicit env var** — ``SOLOCORP_DATA_DIR`` (new) or the legacy single
   purpose overrides ``SOLOCORP_BUS_DIR`` / ``SOLOCORP_BUS_ROOT`` /
   ``SOLOCORP_CONFIG_DIR``. Nothing else outranks an explicit answer.
2. **Source checkout** — when ``axis_mcp`` is imported from a checkout (a
   sibling ``pyproject.toml`` and ``axis_mcp/module_registry.py`` exist), the
   repo root is the data root. This keeps every existing developer workflow
   byte-identical: ``bus/``, ``central_bus/`` and ``config/`` behave as before.
3. **Installed package** — XDG data home, default
   ``~/.local/share/solocorp`` (``$XDG_DATA_HOME/solocorp`` when set).

Layout under the data root::

    <data root>/config/module-registry.json      what the operator chose
    <data root>/config/provider.json             provider choice (no secret)
    <data root>/config/provider.credentials.json credential (0600)
    <data root>/central_bus/                     artifacts, task records, db
    <data root>/bus/                             queue + evidence

Every function reads the environment at call time, so a test or a caller can
monkeypatch the environment without reloading modules. Module-level constants
elsewhere are still evaluated once at import; they call these functions, which
is why tests that patch module constants keep working.

This module deliberately imports nothing from ``solocorp_app``: department MCPs
must stay usable standalone (PRD §6.1).
"""

from __future__ import annotations

import os
from pathlib import Path

#: Directory that contains ``axis_mcp`` (``site-packages`` or the checkout).
PACKAGE_ROOT = Path(__file__).resolve().parent

#: Candidate repo root: the parent of the package directory.
CANDIDATE_ROOT = PACKAGE_ROOT.parent

#: New explicit data-root override.
DATA_DIR_ENV = "SOLOCORP_DATA_DIR"

#: Legacy overrides, kept because operators and scripts already use them.
BUS_DIR_ENV = "SOLOCORP_BUS_DIR"
CENTRAL_BUS_ROOT_ENV = "SOLOCORP_BUS_ROOT"
CONFIG_DIR_ENV = "SOLOCORP_CONFIG_DIR"

#: Directory name under the XDG data home.
APP_DIRNAME = "solocorp"

#: A directory is treated as a source checkout only when both markers exist.
#: ``pyproject.toml`` alone is not enough — a user's cwd may have one; the
#: package must also live next to the real ``axis_mcp`` tree.
_CHECKOUT_MARKERS = ("pyproject.toml", "axis_mcp/module_registry.py")


def _env_path(name: str) -> Path | None:
    """Read one path env var; empty or blank means "not set".

    Relative values are resolved against the caller's cwd so the parent process
    has one deterministic answer; :func:`child_env` then pins that absolute
    path for spawned modules.
    """

    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser()
    return path if path.is_absolute() else (Path.cwd() / path).resolve()


def checkout_root() -> Path | None:
    """Return the source checkout root, or ``None`` for an installed package."""

    for marker in _CHECKOUT_MARKERS:
        if not (CANDIDATE_ROOT / marker).exists():
            return None
    return CANDIDATE_ROOT


def default_data_root() -> Path:
    """XDG data home for an installed package (never the repo)."""

    # Read the variable directly: _env_path() resolves relative values against
    # cwd, but the XDG spec says a relative XDG_DATA_HOME must be ignored.
    raw = os.environ.get("XDG_DATA_HOME", "").strip()
    xdg = Path(raw).expanduser() if raw else None
    base = (
        xdg
        if xdg is not None and xdg.is_absolute()
        else Path.home() / ".local" / "share"
    )
    return base / APP_DIRNAME


def data_root() -> Path:
    """Root of writable runtime data (see the module docstring for ordering)."""

    override = _env_path(DATA_DIR_ENV)
    if override is not None:
        return override
    checkout = checkout_root()
    if checkout is not None:
        return checkout
    return default_data_root()


def bus_dir() -> Path:
    """Queue/evidence root (``SOLOCORP_BUS_DIR`` wins over ``data_root()/bus``)."""

    override = _env_path(BUS_DIR_ENV)
    return override if override is not None else data_root() / "bus"


def central_bus_dir() -> Path:
    """Artifact/state root (``SOLOCORP_BUS_ROOT`` wins, kept for scripts)."""

    override = _env_path(CENTRAL_BUS_ROOT_ENV)
    return override if override is not None else data_root() / "central_bus"


def config_dir() -> Path:
    """Writable config root (registry + provider choice + credential)."""

    override = _env_path(CONFIG_DIR_ENV)
    return override if override is not None else data_root() / "config"


def child_env() -> dict[str, str]:
    """Environment overrides every spawned module must inherit.

    ``SOLOCORP_DATA_DIR`` is pinned to an absolute path so a relative value (or
    a module spawned from a different cwd) cannot resolve to a different data
    root inside the child process.
    """

    return {DATA_DIR_ENV: str(data_root().resolve())}


def bundled_asset(relative: str) -> Path:
    """A read-only asset shipped inside the wheel (``axis_mcp/assets/<path>``)."""

    return PACKAGE_ROOT / "assets" / Path(relative)


def asset_path(relative: str) -> Path:
    """Repo asset when it exists, otherwise the bundled copy.

    Read-only repo material (brand guidelines, department profiles) stays the
    single source of truth in a checkout, so developers always read the file
    they just edited. An installed package has no checkout, so it falls back to
    the copy shipped in the wheel — ``tests/test_bundled_assets.py`` fails if
    the two copies ever drift.
    """

    checkout = checkout_root()
    if checkout is not None:
        candidate = checkout / relative
        if candidate.is_file():
            return candidate
    return bundled_asset(relative)
