"""The wheel must carry the repo material the Content path reads.

``create_content_draft`` needs the approved brand guidelines. A checkout reads
``docs/brand/BRAND-GUIDELINES-v1.md``; an installed package reads the copy in
``axis_mcp/assets``. Two copies are a drift risk, so equality is a test — not a
promise.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

pytest.importorskip("tomllib", reason="tomllib requires Python 3.11+")

import tomllib  # noqa: E402

from axis_mcp import paths  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
BRAND_RELATIVE = Path("docs/brand/BRAND-GUIDELINES-v1.md")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def test_bundled_brand_guidelines_match_the_repo_file() -> None:
    repo_file = REPO_ROOT / BRAND_RELATIVE
    bundled = paths.bundled_asset(str(BRAND_RELATIVE))

    assert repo_file.is_file()
    assert bundled.is_file(), "the wheel copy of the brand guidelines is missing"
    assert _sha256(bundled) == _sha256(repo_file), (
        "axis_mcp/assets copy drifted from docs/brand/BRAND-GUIDELINES-v1.md — "
        "update both in the same commit"
    )


def test_package_data_ships_templates_static_and_assets() -> None:
    document = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    package_data = document["tool"]["setuptools"]["package-data"]

    assert "templates/*.html" in package_data["solocorp_app"]
    assert "static/*" in package_data["solocorp_app"]

    axis_data = package_data["axis_mcp"]
    assert "assets/docs/brand/*.md" in axis_data
    assert "departments/content_skills/media-production/*.md" in axis_data


def test_required_files_exist_where_package_data_expects_them() -> None:
    assert (REPO_ROOT / "solocorp_app" / "templates" / "base.html").is_file()
    assert (REPO_ROOT / "solocorp_app" / "static" / "app.css").is_file()
    assert (
        REPO_ROOT
        / "axis_mcp"
        / "departments"
        / "content_skills"
        / "media-production"
        / "SKILL.md"
    ).is_file()


def test_bundled_model_prices_match_the_repo_table() -> None:
    """The wheel must price models the same way the repo does."""

    relative = Path("config/model-prices.json")
    repo_file = REPO_ROOT / relative
    bundled = paths.bundled_asset(str(relative))

    assert repo_file.is_file()
    assert bundled.is_file(), "the wheel copy of model-prices.json is missing"
    assert _sha256(bundled) == _sha256(repo_file), (
        "axis_mcp/assets copy drifted from config/model-prices.json — "
        "update both in the same commit"
    )


def test_package_data_ships_the_price_table() -> None:
    document = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    axis_data = document["tool"]["setuptools"]["package-data"]["axis_mcp"]
    assert "assets/config/*.json" in axis_data
