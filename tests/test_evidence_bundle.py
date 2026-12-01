"""E6 — evidence bundle: complete, verifiable, fail-closed.

The bundle is built from a **real task created by the CLI** (not a fixture),
then verified twice: intact (exit 0) and after a one-byte change (exit 1).
A task without an artifact must be refused — no empty/placeholder bundle.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from solocorp_app.cli import draft_command, evidence_command
from solocorp_app.evidence import (
    CODE_ARTIFACT_CHANGED,
    CODE_NO_ARTIFACT,
    CODE_OUT_NOT_EMPTY,
    EvidenceError,
    build_bundle,
)
from axis_mcp.task_tracking import TaskTracker

EXPECTED = {"MANIFEST.md", "SHA256SUMS", "task.json", "usage.json", "verify.sh"}


def _real_task(tmp_path: Path, monkeypatch) -> tuple[str, Path]:
    """Create one task through the CLI (the same path the app uses)."""

    data_root = tmp_path / "data"
    monkeypatch.setenv("SOLOCORP_DATA_DIR", str(data_root))
    code = draft_command(
        ["--title", "Evidence proof", "--topic", "bundle", "--audience", "operators"]
    )
    assert code == 0
    tasks = list((data_root / "central_bus" / "content" / "tasks").glob("task-*.json"))
    assert len(tasks) == 1
    record = json.loads(tasks[0].read_text(encoding="utf-8"))
    return record["task_id"], data_root


def test_bundle_has_every_required_file_and_verifies(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    task_id, data_root = _real_task(tmp_path, monkeypatch)
    capsys.readouterr()
    out = tmp_path / "bundle"

    summary = build_bundle(task_id, out)

    names = {path.name for path in out.iterdir()}
    assert EXPECTED <= names
    artifact_files = list((out / "artifact").iterdir())
    assert len(artifact_files) == 1
    assert artifact_files[0].name == Path(summary["artifacts"][0]["source"]).name

    manifest = (out / "MANIFEST.md").read_text(encoding="utf-8")
    assert task_id in manifest
    assert "Replay" in manifest
    assert "verify.sh" in manifest
    assert "commit:" in manifest

    task_copy = json.loads((out / "task.json").read_text(encoding="utf-8"))
    assert task_copy["task_id"] == task_id
    assert task_copy["status"] == "completed"
    assert task_copy["artifact_refs"]

    usage = json.loads((out / "usage.json").read_text(encoding="utf-8"))
    assert usage["state"] in ("unconfigured", "configured", "failed")
    assert "estimate" in usage

    sums = (out / "SHA256SUMS").read_text(encoding="utf-8")
    assert "artifact/" in sums
    assert "task.json" in sums
    assert "MANIFEST.md" in sums

    verify = subprocess.run(
        ["bash", str(out / "verify.sh")], capture_output=True, text=True
    )
    assert verify.returncode == 0, verify.stdout + verify.stderr
    assert "OK" in verify.stdout


def test_verify_fails_after_one_byte_changes(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    task_id, _ = _real_task(tmp_path, monkeypatch)
    capsys.readouterr()
    out = tmp_path / "bundle"
    build_bundle(task_id, out)

    artifact = next((out / "artifact").iterdir())
    with artifact.open("ab") as handle:
        handle.write(b"!")

    verify = subprocess.run(
        ["bash", str(out / "verify.sh")], capture_output=True, text=True
    )
    assert verify.returncode == 1
    assert "FAILED" in (verify.stdout + verify.stderr).upper()


def test_verify_fails_when_manifest_tampered(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    task_id, _ = _real_task(tmp_path, monkeypatch)
    capsys.readouterr()
    out = tmp_path / "bundle"
    build_bundle(task_id, out)

    manifest = out / "MANIFEST.md"
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8"
    )

    verify = subprocess.run(
        ["bash", str(out / "verify.sh")], capture_output=True, text=True
    )
    assert verify.returncode == 1


def test_task_without_artifact_is_refused(tmp_path: Path) -> None:
    tracker = TaskTracker(tmp_path / "tasks")
    record = tracker.create(
        dept="content",
        module="content-creator",
        brief="legacy task",
        task_type="content",
        route_reason="test",
    )
    tracker.update_status(record["task_id"], "completed")

    out = tmp_path / "bundle"
    with pytest.raises(EvidenceError) as excinfo:
        build_bundle(record["task_id"], out, tracker=tracker)

    assert excinfo.value.code == CODE_NO_ARTIFACT
    assert not out.exists(), "a refused bundle must not leave a directory behind"


def test_task_with_missing_artifact_file_is_refused(tmp_path: Path) -> None:
    tracker = TaskTracker(tmp_path / "tasks")
    record = tracker.create(
        dept="content", module="content-creator", brief="b", task_type="content"
    )
    missing = tmp_path / "gone.md"
    tracker.update_status(
        record["task_id"],
        "completed",
        artifact_refs=[str(missing)],
        artifacts=[{"path": str(missing), "sha256": "0" * 64, "bytes": 1}],
    )

    with pytest.raises(EvidenceError) as excinfo:
        build_bundle(record["task_id"], tmp_path / "bundle", tracker=tracker)
    assert excinfo.value.code == CODE_NO_ARTIFACT


def test_non_empty_output_directory_is_refused(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    task_id, _ = _real_task(tmp_path, monkeypatch)
    capsys.readouterr()
    out = tmp_path / "bundle"
    out.mkdir()
    (out / "stale.txt").write_text("old", encoding="utf-8")

    with pytest.raises(EvidenceError) as excinfo:
        build_bundle(task_id, out)
    assert excinfo.value.code == CODE_OUT_NOT_EMPTY


def test_unknown_task_is_refused(tmp_path: Path) -> None:
    with pytest.raises(EvidenceError) as excinfo:
        build_bundle("task-aaaaaaaaaaaa", tmp_path / "bundle")
    assert excinfo.value.code == "EVIDENCE_TASK_NOT_FOUND"


def test_cli_evidence_success_and_failure(tmp_path: Path, monkeypatch, capsys) -> None:
    task_id, _ = _real_task(tmp_path, monkeypatch)
    capsys.readouterr()

    out = tmp_path / "bundle"
    assert evidence_command(["--task", task_id, "--out", str(out)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["task_id"] == task_id
    assert payload["commit"]
    assert Path(payload["out"]).is_dir()

    # A task that does not exist is a clean failure, not a traceback.
    assert (
        evidence_command(["--task", "task-bbbbbbbbbbbb", "--out", str(tmp_path / "x")])
        == 1
    )
    captured = capsys.readouterr()
    assert "EVIDENCE_TASK_NOT_FOUND" in captured.err
    assert "Traceback" not in captured.err


def test_changed_artifact_is_refused_before_copying(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """If the source no longer matches the recorded hash, refuse the bundle."""

    task_id, data_root = _real_task(tmp_path, monkeypatch)
    capsys.readouterr()
    task_files = list(
        (data_root / "central_bus" / "content" / "tasks").glob("task-*.json")
    )
    record = json.loads(task_files[0].read_text(encoding="utf-8"))
    artifact = Path(record["artifacts"][0]["path"])
    with artifact.open("ab") as handle:
        handle.write(b"!")

    out = tmp_path / "bundle"
    with pytest.raises(EvidenceError) as excinfo:
        build_bundle(task_id, out)
    assert excinfo.value.code == CODE_ARTIFACT_CHANGED
    assert not out.exists() or not any(out.iterdir())
