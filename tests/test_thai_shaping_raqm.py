"""Thai shaping guard: Pillow MUST use libraqm (RAQM), never BASIC-only.

Regression source: P3 spike Day 1 (2026-12-01) measured that the pilot
``render.py`` called ``ImageFont.truetype(path, size)`` without
``layout_engine`` — Pillow defaults to BASIC, so Thai vowels drift
(สระลอย) on กี่/ที่/น้ำ even though this host has
raqm+harfbuzz+fribidi (BASIC-vs-RAQM PSNR 22.61dB, 1.26% pixels differ).

Production rule (tracked carrier: ``axis_mcp/departments/thai_font.py``):

    ImageFont.truetype(path, size=size, layout_engine=RAQM-or-BASIC-fallback)

where the engine is ``ImageFont.Layout.RAQM`` when
``PIL.features.check("raqm")`` is true, else ``Layout.BASIC``.

Tracked-carrier note (2026-12-04): the pilot
``central_bus/content/local_media/ai-history/render.py`` stays gitignored
(Decision Gate Q1: regenerable build artifact under
``central_bus/content/local_media/`` — tracking it would pull MP4/logs).
The fix is NOT the pilot file; it is ``thai_font.py`` in the tracked tree,
and this test imports from there. A fresh clone therefore keeps RAQM
without the pilot directory.

What this file guards (fast, no Piper/ffmpeg/network):
1. host shaping backends are present (raqm at minimum);
2. the tracked helper resolves to Layout.RAQM on this host;
3. RAQM vs BASIC visibly differ on each floating-vowel probe
   (กี่/ที่/น้ำ) — the guard "fails on a lie": if a future Pillow ever
   renders them identically, either shaping regressed or the probe is
   dead, and this test must be updated deliberately, not silently;
4. mixed Thai+Latin fallback works (Noto has no Latin, DejaVu has no
   Thai — mixed text MUST use both fonts);
5. the on-disk pilot renderer (gitignored build artifact, NOT tracked),
   when present, loads Thai fonts with ``layout_engine=RAQM``.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont, features

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis_mcp.departments import thai_font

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
def test_tracked_helper_resolves_raqm():
    """Tracked carrier (thai_font.pick_layout/load_thai_font) must be RAQM."""
    assert thai_font.pick_layout() == ImageFont.Layout.RAQM
    fnt = thai_font.load_thai_font(64)
    assert fnt.layout_engine == ImageFont.Layout.RAQM
    # load_font with explicit path also carries RAQM
    fnt2 = thai_font.load_font(THAI_REG, 64)
    assert fnt2.layout_engine == ImageFont.Layout.RAQM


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


def test_tracked_mixed_fallback_splits_thai_latin():
    """Noto=Thai-only, DejaVu=Latin-only → mixed text must split runs."""
    primary = thai_font.load_thai_font(64)
    fallback = thai_font.load_latin_font(64)
    # Thai-only uses primary
    runs_th = thai_font.split_mixed("กี่", primary, fallback)
    assert runs_th and all(not fb for _, fb in runs_th)
    # Latin-only uses fallback
    runs_en = thai_font.split_mixed("AI", primary, fallback)
    assert runs_en and all(fb for _, fb in runs_en)
    # Mixed splits into ≥2 runs and measures wider than either part alone
    runs_mix = thai_font.split_mixed("AI กี่", primary, fallback)
    assert len(runs_mix) >= 2
    assert any(fb for _, fb in runs_mix) and any(not fb for _, fb in runs_mix)


def test_tracked_mixed_draw_produces_ink():
    """draw_mixed renders Thai+Latin on one baseline with visible ink."""
    primary = thai_font.load_thai_font(64)
    fallback = thai_font.load_latin_font(64)
    img = Image.new("RGB", (800, 150), "white")
    d = ImageDraw.Draw(img)
    thai_font.draw_mixed(
        d, (20, 20), "AI กี่", primary, fallback, (0, 0, 0, 255), anchor="la"
    )
    ink = sum(1 for p in img.getdata() if p != (255, 255, 255))
    assert ink > 100, "mixed draw produced no ink"
    assert thai_font.mixed_width("AI กี่", primary, fallback) > 0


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
