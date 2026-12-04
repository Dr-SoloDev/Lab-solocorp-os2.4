"""Tracked Thai Pillow font helper — RAQM shaping + mixed fallback.

Production carrier of the P3-spike RAQM fix (2026-12-01).

Background
----------
The pilot renderer ``central_bus/content/local_media/ai-history/render.py``
is a gitignored build artifact (``.gitignore: central_bus/content/local_media/``,
Decision Gate Q1 — regenerable output). Its ``font()`` fix
(``layout_engine=RAQM`` + BASIC fallback + Thai/Latin mixed fallback)
lived only on disk, so a fresh clone lost it. This module promotes that
logic into the tracked tree so every clone gets it; the pilot keeps
working by importing from here when available (fallback: its own copy).

What lives here (mirrors pilot ``render.py`` lines ~109-204):

- :func:`pick_layout` — RAQM when libraqm present, else BASIC.
- :func:`load_font` — ``ImageFont.truetype(..., layout_engine=...)``.
- :func:`load_thai_font` / :func:`load_latin_font` — system-font defaults
  (``/usr/share/fonts/...``) so a fresh clone works without the pilot's
  ``fonts/`` directory; explicit ``path`` override for the pilot/tests.
- :func:`glyph_supported` / :func:`split_mixed` / :func:`mixed_width` /
  :func:`draw_mixed` — NotoSansThai has no Latin, DejaVu has no Thai, so
  mixed strings MUST measure+draw with both fonts (proven 2026-11-30).

No secrets, no network, no Piper/ffmpeg. Pillow-only.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from PIL import ImageDraw, ImageFont as _ImageFont

# System defaults — present on a fresh clone (no pilot fonts needed).
THAI_REGULAR = os.environ.get(
    "SOLOCORP_THAI_FONT",
    "/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf",
)
THAI_BOLD = os.environ.get(
    "SOLOCORP_THAI_FONT_BOLD",
    "/usr/share/fonts/truetype/noto/NotoSansThai-Bold.ttf",
)
THAI_SERIF = os.environ.get(
    "SOLOCORP_THAI_FONT_SERIF",
    "/usr/share/fonts/truetype/noto/NotoSerifThai-Regular.ttf",
)
LATIN_REGULAR = os.environ.get(
    "SOLOCORP_LATIN_FONT",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
LATIN_BOLD = os.environ.get(
    "SOLOCORP_LATIN_FONT_BOLD",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
LATIN_MONO = os.environ.get(
    "SOLOCORP_LATIN_MONO_FONT",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
)
LATIN_MONO_BOLD = os.environ.get(
    "SOLOCORP_LATIN_MONO_BOLD_FONT",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
)

# Pilot-local fonts (gitignored) win when present — keeps pilot pixels identical.
_PILOT_FONT_DIR = (
    Path(__file__).resolve().parents[2]
    / "central_bus"
    / "content"
    / "local_media"
    / "ai-history"
    / "fonts"
)


def _pilot_font(name: str) -> str | None:
    candidate = _PILOT_FONT_DIR / name
    return str(candidate) if candidate.is_file() else None


def thai_font_path(bold: bool = False, serif: bool = False) -> str:
    """Resolve a Thai font file: pilot-local first, else system default."""
    if serif:
        return _pilot_font("NotoSerifThai-Regular.ttf") or THAI_SERIF
    if bold:
        return _pilot_font("NotoSansThai-Bold.ttf") or THAI_BOLD
    return _pilot_font("NotoSansThai-Regular.ttf") or THAI_REGULAR


def pick_layout():
    """Return RAQM when libraqm is present, else BASIC (never raises)."""
    from PIL import ImageFont, features

    try:
        if features.check("raqm"):
            return ImageFont.Layout.RAQM
    except Exception:
        pass
    return ImageFont.Layout.BASIC


def load_font(path: str | Path, size: int):
    """Load a font with RAQM shaping (BASIC fallback)."""
    from PIL import ImageFont

    return ImageFont.truetype(str(path), size=size, layout_engine=pick_layout())


def load_thai_font(
    size: int, bold: bool = False, serif: bool = False, path: str | Path | None = None
):
    """Load a Thai font with RAQM shaping.

    ``path`` overrides auto-resolution (tests/pilot use this).
    """
    return load_font(path or thai_font_path(bold=bold, serif=serif), size)


def load_latin_font(
    size: int, bold: bool = False, mono: bool = False, path: str | Path | None = None
):
    """Load the Latin fallback (DejaVu — has no Thai glyphs by design)."""
    if path is None:
        if mono and bold:
            path = LATIN_MONO_BOLD
        elif mono:
            path = LATIN_MONO
        elif bold:
            path = LATIN_BOLD
        else:
            path = LATIN_REGULAR
    from PIL import ImageFont

    # Latin shaping needs no complex layout; keep BASIC-explicit for stability.
    try:
        return ImageFont.truetype(str(path), size=size)
    except Exception:
        return load_font(path, size)


@lru_cache(maxsize=1024)
def _cached_thai_font(
    size: int, bold: bool = False, serif: bool = False
):  # pragma: no cover - convenience cache
    return load_thai_font(size, bold=bold, serif=serif)


@lru_cache(maxsize=1024)
def _cached_latin_font(
    size: int, bold: bool = False, mono: bool = False
):  # pragma: no cover - convenience cache
    return load_latin_font(size, bold=bold, mono=mono)


def glyph_supported(font, ch: str) -> bool:
    """Pillow has no font fallback; detect .notdef by comparing its bitmap."""
    if ch.isspace():
        return True
    return bytes(font.getmask(ch)) != bytes(font.getmask("\uffff"))


def split_mixed(text: str, primary, fallback) -> tuple[tuple[str, bool], ...]:
    """Split text into (run, use_fallback) runs.

    ``primary`` = Thai font (Noto), ``fallback`` = Latin font (DejaVu).
    Mirrors pilot ``mixed_runs()`` but takes font objects so it is
    testable without pilot globals.
    """
    runs: list[tuple[str, bool]] = []
    current = ""
    use_fallback = False
    for ch in text:
        want_fallback = not glyph_supported(primary, ch)
        if current and want_fallback != use_fallback:
            runs.append((current, use_fallback))
            current = ""
        current += ch
        use_fallback = want_fallback
    if current:
        runs.append((current, use_fallback))
    void = fallback  # keep signature explicit; fallback used via flag below
    _ = void
    return tuple(runs)


def mixed_width(text: str, primary, fallback) -> float:
    """Measure mixed text width using both fonts (never one alone)."""
    total = 0.0
    for run, use_fallback in split_mixed(text, primary, fallback):
        total += (fallback if use_fallback else primary).getlength(run)
    return total


def draw_mixed(
    draw,
    xy: tuple[float, float],
    text: str,
    primary,
    fallback,
    fill: tuple[int, int, int, int],
    anchor: str = "la",
) -> None:
    """Draw mixed Thai/Latin text on one baseline (mirrors pilot)."""
    total = sum(
        (fallback if use_fallback else primary).getlength(run)
        for run, use_fallback in split_mixed(text, primary, fallback)
    )
    x, y = xy
    if anchor.startswith("m"):
        x -= total / 2
    elif anchor.startswith("r"):
        x -= total
    run_anchor = "l" + (anchor[1] if len(anchor) > 1 else "a")
    for run, use_fallback in split_mixed(text, primary, fallback):
        run_font = fallback if use_fallback else primary
        draw.text((x, y), run, font=run_font, fill=fill, anchor=run_anchor)
        x += run_font.getlength(run)
