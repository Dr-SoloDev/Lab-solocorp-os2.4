"""Repo-state invariants: artifacts the code creates at runtime never become source.

These are not behavior tests. A missing ``.gitignore`` line is invisible to every
other suite — the tree simply stays dirty forever, and the dirt gets normalized
("it was already there"). Both failure modes were observed on 2026-11-29:

* ``config/.module-registry.json.lock`` — untracked, never ignored (fixed in
  PR #57, guarded in ``tests/test_module_registry.py``).
* 19 campaign/render ``flock`` files under ``central_bus/content/`` — tracked in
  git as if they were source (untracked here).

``flock`` locks an inode, so a lock file is created once and never unlinked: it
cannot be cleaned up by the code, which makes "is it ignored?" a permanent
invariant instead of a one-off cleanup.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _require_git_checkout() -> None:
    try:
        inside = _git("rev-parse", "--is-inside-work-tree")
    except (OSError, subprocess.SubprocessError):  # pragma: no cover - no git
        pytest.skip("git is unavailable")
    if inside.returncode != 0:  # pragma: no cover - not a checkout
        pytest.skip("not a git checkout")


def test_no_content_flock_files_are_tracked() -> None:
    """Campaign/render lock files are runtime state, never source."""

    _require_git_checkout()

    listed = _git("ls-files", "-z", "--", "central_bus/content")
    assert listed.returncode == 0, listed.stderr

    tracked = [path for path in listed.stdout.split("\0") if path]
    locks = [
        path
        for path in tracked
        if Path(path).name.startswith(".") and path.endswith(".lock")
    ]

    assert locks == [], (
        "flock lock files must not be tracked — they are created on demand and "
        f"never unlinked; untrack with `git rm --cached`: {locks}"
    )


def test_content_flock_pattern_is_gitignored() -> None:
    """The next campaign/render lock must not show up as untracked."""

    _require_git_checkout()

    sample = "central_bus/content/.campaign_example.lock"
    completed = _git("check-ignore", "-q", sample)
    if completed.returncode not in (0, 1):  # pragma: no cover - old git
        pytest.skip("git check-ignore is unavailable")

    assert completed.returncode == 0, (
        f"{sample} must be covered by .gitignore — every campaign/render run "
        "creates one and the code never deletes it"
    )
