"""Phase 4 — the brain merge loop must merge, or fail loudly.

Owner-approved goal (2026-11-30): automate "merge brain/auto -> main" so brain
history cannot strand again, and make every failure visible. A green log that
did not merge anything is the exact bug class fixed in PR #60/#61.

These tests use real git repositories in tmp_path: a bare "origin" plus a
clone. The loop points at the clone through ``SOLOCORP_REPO``.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loop_runner.loops import brain_merge as bm


def _git(
    repo: Path, *args: str, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def _out(repo: Path, *args: str) -> str:
    return _git(repo, *args).stdout.strip()


@pytest.fixture()
def repos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"

    subprocess.run(
        ["git", "init", "--bare", "--initial-branch=main", str(remote)],
        capture_output=True,
        text=True,
        check=True,
    )
    subprocess.run(
        ["git", "clone", str(remote), str(work)],
        capture_output=True,
        text=True,
        check=True,
    )
    _git(work, "config", "user.email", "loop@test")
    _git(work, "config", "user.name", "loop-test")

    (work / "brain").mkdir()
    (work / "brain" / "learnt.md").write_text("base\n", encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "-m", "init")
    _git(work, "push", "origin", "main")

    monkeypatch.setattr(bm, "_REPO", str(work))
    monkeypatch.setattr(bm, "_BRAIN_BRANCH", "brain/auto")
    monkeypatch.setattr(bm, "_MAIN_BRANCH", "main")

    return remote, work


def _brain_commit(work: Path, text: str, message: str = "brain change") -> str:
    path = work / "brain" / "learnt.md"
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "-m", message)
    return _out(work, "rev-parse", "HEAD")


class TestMerge:
    def test_nothing_to_merge(self, repos):
        remote, work = repos
        _git(work, "checkout", "-b", "brain/auto")
        _git(work, "push", "origin", "brain/auto")

        result = bm.BrainMergeLoop().run()

        assert result.startswith("✅")
        assert "nothing to merge" in result

    def test_fast_forward_when_main_is_ancestor(self, repos):
        remote, work = repos
        _git(work, "checkout", "-b", "brain/auto")
        head = _brain_commit(work, "new line\n")
        _git(work, "push", "origin", "brain/auto")

        result = bm.BrainMergeLoop().run()

        assert "merged 1 commit(s)" in result
        assert _out(remote, "rev-parse", "main") == head
        assert bm.remote_drift() == 0

    def test_diverged_main_is_integrated_then_merged(self, repos):
        remote, work = repos
        _git(work, "checkout", "-b", "brain/auto")
        _brain_commit(work, "brain side\n")
        _git(work, "push", "origin", "brain/auto")

        _git(work, "checkout", "main")
        (work / "README.md").write_text("main side\n", encoding="utf-8")
        _git(work, "add", "-A")
        _git(work, "commit", "-m", "main change")
        _git(work, "push", "origin", "main")
        _git(work, "checkout", "brain/auto")

        result = bm.BrainMergeLoop().run()

        assert "merged 1 commit(s)" in result
        _git(work, "fetch", "origin")
        assert _out(work, "rev-list", "--count", "origin/main..HEAD") == "0"
        assert bm.remote_drift() == 0

    def test_conflict_aborts_and_pushes_nothing(self, repos):
        remote, work = repos
        _git(work, "checkout", "-b", "brain/auto")
        (work / "brain" / "learnt.md").write_text("brain wins\n", encoding="utf-8")
        _git(work, "add", "-A")
        _git(work, "commit", "-m", "brain edit")
        _git(work, "push", "origin", "brain/auto")

        main_before = _out(remote, "rev-parse", "main")

        _git(work, "checkout", "main")
        (work / "brain" / "learnt.md").write_text("main wins\n", encoding="utf-8")
        _git(work, "add", "-A")
        _git(work, "commit", "-m", "main edit")
        _git(work, "push", "origin", "main")
        _git(work, "checkout", "brain/auto")

        with pytest.raises(bm.GitError, match="conflicted"):
            bm.BrainMergeLoop().run()

        assert _out(remote, "rev-parse", "main") != main_before
        # main only received the conflicting edit, never a half-merged state
        assert _out(work, "status", "--porcelain") == ""


class TestGuards:
    def test_wrong_branch_refuses(self, repos):
        _remote, work = repos
        _git(work, "checkout", "-b", "brain/auto")
        _git(work, "checkout", "main")

        with pytest.raises(bm.GitError, match="ambient branch"):
            bm.BrainMergeLoop().run()

    def test_drift_raises_when_remote_branch_is_ahead(self, repos):
        _remote, work = repos
        _git(work, "checkout", "-b", "brain/auto")
        _git(work, "push", "origin", "brain/auto")

        # Build a commit on a temporary branch and publish it as brain/auto,
        # while the local brain/auto stays at main -> local ahead 0, remote drift 1.
        _git(work, "checkout", "-b", "tmp")
        _brain_commit(work, "stranded\n", "stranded brain commit")
        _git(work, "push", "origin", "tmp:brain/auto")
        _git(work, "checkout", "brain/auto")
        _git(work, "fetch", "origin")

        with pytest.raises(bm.GitError, match="stranding"):
            bm.BrainMergeLoop().run()
