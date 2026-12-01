"""Thai shaping guard: Pillow MUST use libraqm (RAQM), never BASIC-only.

Regression source: P3 spike Day 1 (2026-12-01) measured that the pilot
``render.py`` called ``ImageFont.truetype(path, size)`` without
``layout_engine`` — Pillow defaults to BASIC, so Thai vowels drift
(สระลอย) on กี่/ที่/น้ำ even though this host has
raqm+harfbuzz+fribidi (BASIC-vs-RAQM PSNR 22.61dB, 1.26% pixels differ).

Production rule (cherry-picked from the spike, spike itself stays local):

    ImageFont.truetype(path, size=size, layout_engine=RAQM-or-BASIC-fallback)

where the engine is ``ImageFont.Layout.RAQM`` when
``PIL.features.check("raqm")`` is true, else ``Layout.BASIC``.

What this file guards (fast, no Piper/ffmpeg/network):
1. host shaping backends are present (raqm at minimum);
2. the RAQM loading pattern resolves to Layout.RAQM on this host;
3. RAQM vs BASIC visibly differ on each floating-vowel probe
   (กี่/ที่/น้ำ) — the guard "fails on a lie": if a future Pillow ever
   renders them identically, either shaping regressed or the probe is
   dead, and this test must be updated deliberately, not silently;
4. the on-disk pilot renderer (gitignored build artifact, NOT tracked),
   when present, loads Thai fonts with ``layout_engine=RAQM``.

The pilot ``render.py`` stays gitignored (Decision Gate Q1: regenerable
build artifact). This test is the tracked production carrier of the fix.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont, features

REPO_ROOT = Path(__file__).resolve().parents[1]
# Gitignored pilot renderer — present only in checkouts that ran the pilot.
PILOT_RENDER = (
    REPO_ROOT / "central_bus" / "content" / "local_media" / "ai-history" / "render.py"
)

THAI_REG = "/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf"
PROBES = ["กี่", "ที่", "น้ำ"]

needs_raqm = pytest.mark.skipif(
    not features.check("raqm"), reason="libraqm absent on this host"
)


def load_thai_font(size: int) -> ImageFont.FreeTypeFont:
    """Production RAQM pattern (mirrors the pilot render.py fix)."""
    try:
        layout = (
            ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
        )
    except Exception:
        layout = ImageFont.Layout.BASIC
    return ImageFont.truetype(THAI_REG, size=size, layout_engine=layout)


def _render(text: str, engine) -> Image.Image:
    fnt = ImageFont.truetype(THAI_REG, 64, layout_engine=engine)
    img = Image.new("RGB", (800, 150), "white")
    ImageDraw.Draw(img).text((20, 20), text, font=fnt, fill="black")
    return img


def _differing_pixels(a: Image.Image, b: Image.Image) -> int:
    return sum(1 for pa, pb in zip(a.getdata(), b.getdata()) if pa != pb)


def test_shaping_backends_present():
    assert features.check("raqm"), "libraqm missing — Thai shaping will drift"
    assert features.check("harfbuzz"), "harfbuzz missing"
    assert features.check("fribidi"), "fribidi missing"


def test_thai_font_file_present():
    assert Path(THAI_REG).is_file(), f"Thai font missing: {THAI_REG}"


@needs_raqm
def test_load_pattern_resolves_raqm():
    fnt = load_thai_font(64)
    assert fnt.layout_engine == ImageFont.Layout.RAQM


@needs_raqm
@pytest.mark.parametrize("word", PROBES)
def test_raqm_differs_from_basic(word):
    """RAQM must shape each probe differently from BASIC (engine is live)."""
    basic = _render(word, ImageFont.Layout.BASIC)
    raqm = _render(word, ImageFont.Layout.RAQM)
    n = _differing_pixels(basic, raqm)
    assert n > 0, f"{word}: BASIC==RAQM ({n}px) — shaping probe is dead"


@needs_raqm
@pytest.mark.parametrize("word", PROBES)
def test_raqm_probe_produces_ink(word):
    raqm = _render(word, ImageFont.Layout.RAQM)
    ink = sum(1 for p in raqm.getdata() if p != (255, 255, 255))
    assert ink > 100, f"{word}: no ink under RAQM"


def test_pilot_render_uses_raqm_when_present():
    """If the gitignored pilot render.py exists on disk, its font() must
    pass layout_engine=RAQM (with BASIC fallback). Skip when absent —
    absence is normal on hosts that never ran the pilot."""
    if not PILOT_RENDER.is_file():
        pytest.skip("pilot render.py absent (expected: gitignored artifact)")
    src = PILOT_RENDER.read_text(encoding="utf-8")
    assert "layout_engine" in src, "pilot font() lost its layout_engine argument"
    assert "RAQM" in src, "pilot font() no longer references RAQM"
    spec = importlib.util.spec_from_file_location("pilot_render_guard", PILOT_RENDER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fnt = mod.font(64, bold=True)
    assert fnt.layout_engine == ImageFont.Layout.RAQM
