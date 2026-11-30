"""Fail-loud contract for BrainAutoCommitLoop (incident 2026-11-29).

The loop pushed with a bare ``git push`` while its upstream was ``origin/main``
and HEAD was a stale feature branch: ``push.default=simple`` rejected it with
exit 128, but ``_git()`` returned stdout only, so the run printed
``✅ committed 1 files``. Six days of brain commits stranded on a branch that
was never merged, and the log claimed success every 30 minutes.

These tests pin the contract that makes that impossible:
1. git exit codes and stderr survive ``_git``;
2. the loop refuses to run when HEAD is not the declared branch;
3. push names its destination explicitly;
4. a failed push raises (state.db success=False + FAIL verdict) and never
   yields a success string.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loop_runner.loops import brain_auto_commit as bac


def _completed(returncode: int = 0, stdout: str = "", stderr: str = ""):
    return subprocess.CompletedProcess(
        args=["git"], returncode=returncode, stdout=stdout, stderr=stderr
    )


class TestGitKeepsFailure:
    def test_returns_exit_code_and_stderr(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            bac.subprocess, "run", lambda *a, **k: _completed(128, "", "fatal: nope")
        )
        result = bac._git(["push"])
        assert result.returncode == 128
        assert "fatal: nope" in result.stderr

    def test_check_raises_with_stderr(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            bac.subprocess,
            "run",
            lambda *a, **k: _completed(128, "", "fatal: upstream mismatch"),
        )
        with pytest.raises(bac.GitError, match="upstream mismatch"):
            bac._git(["push"], check=True)


class TestBranchPin:
    def test_refuses_when_head_is_not_declared_branch(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[list[str]] = []

        def fake_git(args, *, check=False):
            calls.append(list(args))
            if args[:2] == ["rev-parse", "--abbrev-ref"]:
                return _completed(0, "chore/main-baseline\n")
            return _completed(0, "")

        monkeypatch.setattr(bac, "_git", fake_git)

        with pytest.raises(bac.GitError, match="refusing to commit"):
            bac.BrainAutoCommitLoop().run()

        mutating = [c for c in calls if c and c[0] in {"add", "commit", "push"}]
        assert mutating == []

    def test_detached_head_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            bac, "_git", lambda args, *, check=False: _completed(0, "HEAD\n")
        )
        with pytest.raises(bac.GitError, match="expected"):
            bac.BrainAutoCommitLoop().run()


class TestPushDestination:
    def test_push_names_the_declared_branch(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[list[str]] = []

        def fake_git(args, *, check=False):
            calls.append(list(args))
            if args[:2] == ["rev-parse", "--abbrev-ref"]:
                return _completed(0, f"{bac._BRANCH}\n")
            if args[0] == "status":
                return _completed(0, " M brain/learnt.md\n")
            return _completed(0, "")

        monkeypatch.setattr(bac, "_git", fake_git)

        result = bac.BrainAutoCommitLoop().run()

        push = [c for c in calls if c and c[0] == "push"]
        assert push == [["push", "origin", f"HEAD:refs/heads/{bac._BRANCH}"]]
        assert bac._BRANCH in result
        assert result.startswith("✅")

    def test_push_failure_never_reports_success(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fake_run(cmd, **kwargs):
            joined = " ".join(cmd)
            if "rev-parse" in joined:
                return _completed(0, f"{bac._BRANCH}\n")
            if "status" in joined:
                return _completed(0, " M brain/learnt.md\n")
            if "push" in joined:
                return _completed(128, "", "fatal: the remote end hung up unexpectedly")
            return _completed(0, "")

        monkeypatch.setattr(bac.subprocess, "run", fake_run)

        with pytest.raises(bac.GitError, match="remote end hung up"):
            bac.BrainAutoCommitLoop().run()


class TestExecuteRecordsFailure:
    def test_execute_records_success_false_on_git_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import loop_runner.runner as runner_module

        recorded: list[dict] = []
        verdicts: list[tuple] = []

        monkeypatch.setattr(runner_module, "record", lambda *a, **k: recorded.append(k))
        monkeypatch.setattr(
            runner_module, "append_verdict", lambda *a, **k: verdicts.append(a)
        )
        monkeypatch.setattr(
            bac.BrainAutoCommitLoop,
            "run",
            lambda self: (_ for _ in ()).throw(bac.GitError("push rejected")),
        )

        loop = bac.BrainAutoCommitLoop()
        monkeypatch.setattr(loop, "should_run", lambda: True)

        with pytest.raises(bac.GitError):
            loop.execute()

        assert recorded and recorded[0]["success"] is False
        assert verdicts and verdicts[0][1] == "FAIL"
