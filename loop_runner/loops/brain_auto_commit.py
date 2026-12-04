import os
import subprocess
from datetime import timedelta
from pathlib import Path

from ..runner import Loop

_REPO = os.environ.get("SOLOCORP_REPO", str(Path(__file__).parent.parent.parent))
# The destination is declared, never inherited from whatever HEAD happens to be.
# 2026-11-29: brain commits landed on a stale feature branch for days while
# `git push` exited 128 (branch/upstream name mismatch) and the log still said
# "✅ committed" — the exit code and stderr were discarded by _git().
_BRANCH = os.environ.get("SOLOCORP_BRAIN_BRANCH", "main")


class GitError(RuntimeError):
    """A git command the loop depends on failed; the run must not report success."""


def _git(args: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    """Run git in the repo and KEEP the exit code and stderr.

    ``check=True`` converts a non-zero exit into :class:`GitError` carrying
    stderr, so the failure reaches state.db (success=False), the verdict log
    (FAIL) and the cron log instead of being formatted into a success message.
    """
    result = subprocess.run(["git", "-C", _REPO, *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise GitError(f"git {' '.join(args)} failed ({result.returncode}): {detail}")
    return result


def _git_out(args: list[str]) -> str:
    return _git(args, check=True).stdout.strip()


# Phase 3 (2026-11-30): bus/ (747 tracked files) and decisions/ (ADR
# governance) were removed. Auto-committing raw bus artifacts mixed media
# into log commits, and ADRs must go through review, not an L4 loop.
_BRAIN_DIRS = ("brain/", "memory/", ".claude/")


def _is_brain_path(path: str) -> bool:
    """Only top-level brain-owned dirs, matched at the start of the path.

    Anchoring matters: a substring test made "bus/" match "central_bus/…",
    so the loop swept source code and raw media into commit 64344c4.
    """
    return path.startswith(_BRAIN_DIRS)


def _status_path(line: str) -> str:
    """Stageable path from one `git status --porcelain` line.

    Porcelain v1 is "XY path". A rename is "XY old -> new" — stage the
    destination. Quoted paths (spaces/non-ASCII) are unquoted.
    """
    path = line[3:]
    if " -> " in path:
        path = path.split(" -> ", 1)[1]
    return path.strip().strip('"')


class BrainAutoCommitLoop(Loop):
    loop_id = "brain_auto_commit"
    interval = timedelta(hours=1)
    trust_level = 4  # L4 — auto commit + push
    model_hint = "glm-5.2"  # cron — git ops only, no AI call

    def run(self) -> str:
        branch = _git_out(["rev-parse", "--abbrev-ref", "HEAD"])
        if branch != _BRANCH:
            raise GitError(
                f"HEAD is '{branch}', expected '{_BRANCH}' — refusing to commit "
                "brain on an ambient branch (pin it with SOLOCORP_BRAIN_BRANCH)"
            )

        # Do NOT strip: porcelain lines start with the XY status columns, and a
        # leading space is meaningful (" M brain/x"). Stripping shifted the path
        # left by one char, so the first changed file could be misread as
        # "rain/…" and silently skipped.
        status = _git(["status", "--porcelain"], check=True).stdout.rstrip("\n")
        if not status:
            return "✅ brain-auto-commit: nothing to commit"

        changed_files = [
            _status_path(line) for line in status.splitlines() if line.strip()
        ]
        # Only auto-commit brain/memory files — not source code
        brain_files = [f for f in changed_files if _is_brain_path(f)]
        if not brain_files:
            return f"⏭ brain-auto-commit: {len(changed_files)} changes but none are brain files — skip"

        for f in brain_files:
            _git(["add", "--", f], check=True)
        _git(
            [
                "commit",
                "-m",
                f"chore(brain): auto-commit {len(brain_files)} brain files",
            ],
            check=True,
        )
        push = _git(["push", "origin", f"HEAD:refs/heads/{_BRANCH}"], check=True)
        detail = (push.stderr or push.stdout).strip()
        summary = (
            f"✅ brain-auto-commit: committed {len(brain_files)} files → {_BRANCH}"
        )
        return f"{summary}\n{detail}" if detail else summary
