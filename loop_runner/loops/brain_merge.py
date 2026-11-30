"""Merge the pinned brain branch into main — the Phase 4 automation.

Why (2026-11-30): the brain loop commits to ``brain/auto`` and pushes there
(PR #60), but nothing brought those commits into ``main``. That is the same
stranding failure that PR #59 had to clean up by hand. This loop performs the
merge, and fails loudly when it cannot (conflict, wrong branch, rejected push)
instead of reporting success.

It also acts as the drift detector: after a successful merge, the remote must
show zero commits on the brain branch that ``main`` does not have. If it does,
the run raises — a green log would be a lie.
"""

from __future__ import annotations

import os
import subprocess
from datetime import timedelta
from pathlib import Path

from ..runner import Loop

_REPO = os.environ.get("SOLOCORP_REPO", str(Path(__file__).parent.parent.parent))
_BRAIN_BRANCH = os.environ.get("SOLOCORP_BRAIN_BRANCH", "brain/auto")
_MAIN_BRANCH = os.environ.get("SOLOCORP_MAIN_BRANCH", "main")


class GitError(RuntimeError):
    """A git command the merge depends on failed; the run must not report success."""


def _git(args: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["git", "-C", _REPO, *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise GitError(f"git {' '.join(args)} failed ({result.returncode}): {detail}")
    return result


def _git_out(args: list[str]) -> str:
    return _git(args, check=True).stdout.strip()


def _is_ancestor(ancestor: str, descendant: str) -> bool:
    result = _git(["merge-base", "--is-ancestor", ancestor, descendant])
    if result.returncode not in (0, 1):
        detail = (result.stderr or result.stdout).strip()
        raise GitError(
            f"git merge-base --is-ancestor {ancestor} {descendant} failed "
            f"({result.returncode}): {detail}"
        )
    return result.returncode == 0


def pending_commits() -> int:
    """Commits on the brain branch that main does not have yet."""
    out = _git_out(["rev-list", "--count", f"origin/{_MAIN_BRANCH}..HEAD"])
    return int(out or "0")


def remote_drift() -> int:
    """Brain commits reachable from the remote branch but not from remote main."""
    out = _git_out(
        ["rev-list", "--count", f"origin/{_MAIN_BRANCH}..origin/{_BRAIN_BRANCH}"]
    )
    return int(out or "0")


class BrainMergeLoop(Loop):
    loop_id = "brain_merge"
    interval = timedelta(hours=2)
    trust_level = 4  # L4 — auto merge + push
    model_hint = "glm-5.2"  # cron — git ops only, no AI call

    def run(self) -> str:
        branch = _git_out(["rev-parse", "--abbrev-ref", "HEAD"])
        if branch != _BRAIN_BRANCH:
            raise GitError(
                f"HEAD is '{branch}', expected '{_BRAIN_BRANCH}' — refusing to "
                "merge from an ambient branch (pin it with SOLOCORP_BRAIN_BRANCH)"
            )

        _git(["fetch", "origin"], check=True)

        ahead = pending_commits()
        if ahead == 0:
            drift = remote_drift()
            if drift:
                raise GitError(
                    f"drift: origin/{_BRAIN_BRANCH} has {drift} commit(s) that "
                    f"origin/{_MAIN_BRANCH} does not — brain history is stranding"
                )
            return (
                f"✅ brain-merge: nothing to merge ({_BRAIN_BRANCH} = {_MAIN_BRANCH})"
            )

        # main moved since the last merge: integrate it before fast-forwarding it.
        if not _is_ancestor(f"origin/{_MAIN_BRANCH}", "HEAD"):
            merge = _git(["merge", "--no-edit", f"origin/{_MAIN_BRANCH}"])
            if merge.returncode != 0:
                _git(["merge", "--abort"])
                detail = (merge.stderr or merge.stdout).strip()
                raise GitError(
                    f"merge origin/{_MAIN_BRANCH} into {_BRAIN_BRANCH} conflicted "
                    f"(aborted, nothing pushed): {detail}"
                )
            _git(["push", "origin", f"HEAD:refs/heads/{_BRAIN_BRANCH}"], check=True)

        push = _git(["push", "origin", f"HEAD:refs/heads/{_MAIN_BRANCH}"], check=True)

        drift = remote_drift()
        if drift:
            raise GitError(
                f"drift after merge: origin/{_BRAIN_BRANCH} still has {drift} "
                f"commit(s) not on origin/{_MAIN_BRANCH}"
            )

        detail = (push.stderr or push.stdout).strip()
        summary = (
            f"✅ brain-merge: merged {ahead} commit(s) "
            f"{_BRAIN_BRANCH} → {_MAIN_BRANCH} (drift 0)"
        )
        return f"{summary}\n{detail}" if detail else summary
