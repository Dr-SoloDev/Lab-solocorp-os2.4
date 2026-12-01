"""Reproducible evidence bundle for one tracked task (Rung 1 E6).

A bundle is what a person who was not in the room can replay and verify:

    <out>/
      MANIFEST.md      what this is, the commit, the provider, how to replay
      task.json        the task record exactly as stored
      artifact/<file>  a copy of every verified artifact
      usage.json       estimate vs actual tokens/cost (or an explicit "none")
      SHA256SUMS       hashes of the artifacts, task.json, usage.json, MANIFEST
      verify.sh        re-checks SHA256SUMS and exits 0/1

Fail-closed: a task without an artifact on disk is an error
(``EVIDENCE_NO_ARTIFACT``). This module never invents a file and never rewrites
the task record; it copies what already exists.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from axis_mcp import paths
from axis_mcp.task_tracking import TaskTracker

CODE_NO_ARTIFACT = "EVIDENCE_NO_ARTIFACT"
CODE_TASK_NOT_FOUND = "EVIDENCE_TASK_NOT_FOUND"
CODE_OUT_NOT_EMPTY = "EVIDENCE_OUT_NOT_EMPTY"
CODE_BAD_ARGS = "EVIDENCE_BAD_ARGS"
CODE_ARTIFACT_CHANGED = "EVIDENCE_ARTIFACT_CHANGED"

VERIFY_SCRIPT = """#!/usr/bin/env bash
# Re-check this evidence bundle. Exit 0 = intact, 1 = tampered/missing.
set -euo pipefail
cd "$(dirname "$0")"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum -c SHA256SUMS
else
  shasum -a 256 -c SHA256SUMS
fi
"""


class EvidenceError(RuntimeError):
    """A bundle cannot be built; ``code`` is the stable machine-readable reason."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_commit(repo_root: Path) -> str:
    try:
        completed = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return completed.stdout.strip() if completed.returncode == 0 else "unknown"


def _repo_root() -> Path:
    checkout = paths.checkout_root()
    if checkout is not None:
        return checkout
    return Path(__file__).resolve().parents[1]


def _usage_summary(record: dict[str, Any]) -> dict[str, Any]:
    provider = record.get("provider")
    if not isinstance(provider, dict):
        return {
            "state": "none",
            "estimate": None,
            "actual": None,
            "note": "task record has no provider usage",
        }
    return {
        "state": provider.get("state"),
        "provider": provider.get("provider"),
        "model": provider.get("model"),
        "estimate": provider.get("estimate"),
        "actual": provider.get("usage"),
        "error": provider.get("error"),
    }


def _safe_name(index: int, path: Path) -> str:
    name = path.name or f"artifact-{index}"
    return name


def build_bundle(
    task_id: str,
    out_dir: str | Path,
    *,
    tracker: TaskTracker | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Create the bundle; raises :class:`EvidenceError` on any unsafe case."""

    tracker = tracker or TaskTracker()
    record = tracker.get(task_id)
    if record is None:
        raise EvidenceError(CODE_TASK_NOT_FOUND, f"task {task_id} not found")

    artifacts = record.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        raise EvidenceError(
            CODE_NO_ARTIFACT,
            f"task {task_id} has no verified artifact (status={record.get('status')}); "
            "refusing to build a bundle that cannot be verified",
        )

    verified: list[dict[str, Any]] = []
    for entry in artifacts:
        raw_path = entry.get("path") if isinstance(entry, dict) else None
        if not isinstance(raw_path, str) or not raw_path:
            continue
        path = Path(raw_path)
        if not path.is_file():
            continue
        recorded = entry.get("sha256")
        actual = _sha256(path)
        if isinstance(recorded, str) and recorded and recorded != actual:
            # The file no longer matches what the task recorded: a bundle would
            # either lie (new hash) or fail verify (old hash). Refuse instead.
            raise EvidenceError(
                CODE_ARTIFACT_CHANGED,
                f"artifact {path} changed since the task completed "
                f"(recorded {recorded[:12]}…, now {actual[:12]}…)",
            )
        verified.append(
            {
                "path": path,
                "sha256": actual,
                "bytes": path.stat().st_size,
            }
        )

    if not verified:
        raise EvidenceError(
            CODE_NO_ARTIFACT,
            f"task {task_id} lists artifacts but none exist on disk; "
            "refusing to build an unverifiable bundle",
        )

    out = Path(out_dir)
    if out.exists() and any(out.iterdir()):
        raise EvidenceError(CODE_OUT_NOT_EMPTY, f"output directory {out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    artifact_dir = out / "artifact"
    artifact_dir.mkdir(parents=True, exist_ok=True)

    copied: list[dict[str, Any]] = []
    for index, entry in enumerate(verified):
        source: Path = entry["path"]
        target = artifact_dir / _safe_name(index, source)
        if target.exists():
            target = artifact_dir / f"{index}-{source.name}"
        shutil.copyfile(source, target)
        copied.append(
            {
                "file": f"artifact/{target.name}",
                "source": str(source),
                "sha256": entry["sha256"],
                "bytes": entry["bytes"],
            }
        )

    # task.json — the record exactly as it is on disk.
    raw_task_path = Path(tracker.root) / f"{task_id}.json"
    try:
        raw_text = raw_task_path.read_text(encoding="utf-8")
        task_document = json.loads(raw_text)
    except (OSError, json.JSONDecodeError):
        raw_text = json.dumps(record, ensure_ascii=False, indent=2)
        task_document = record
    (out / "task.json").write_text(raw_text, encoding="utf-8")

    usage = _usage_summary(task_document if isinstance(task_document, dict) else record)
    (out / "usage.json").write_text(
        json.dumps(usage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    commit = _git_commit(repo_root or _repo_root())
    manifest = _manifest_markdown(task_id, task_document, copied, usage, commit)
    (out / "MANIFEST.md").write_text(manifest, encoding="utf-8")

    # SHA256SUMS covers the payload + task + usage + manifest (not itself, not verify.sh).
    sums: list[str] = []
    for name in ["task.json", "usage.json", "MANIFEST.md"] + [
        c["file"] for c in copied
    ]:
        sums.append(f"{_sha256(out / name)}  {name}")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")

    verify_path = out / "verify.sh"
    verify_path.write_text(VERIFY_SCRIPT, encoding="utf-8")
    try:
        os.chmod(verify_path, 0o755)
    except OSError:  # pragma: no cover - filesystem without POSIX modes
        pass

    return {
        "task_id": task_id,
        "status": record.get("status"),
        "out": str(out),
        "commit": commit,
        "files": sorted(
            ["MANIFEST.md", "SHA256SUMS", "task.json", "usage.json", "verify.sh"]
            + [c["file"] for c in copied]
        ),
        "artifacts": copied,
        "usage": usage,
        "verify": f"bash {verify_path}",
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def _manifest_markdown(
    task_id: str,
    record: dict[str, Any],
    copied: list[dict[str, Any]],
    usage: dict[str, Any],
    commit: str,
) -> str:
    lines = [
        f"# Evidence bundle — {task_id}",
        "",
        "Built by `solocorp evidence`. Everything in this directory is a copy of",
        "what the app recorded; nothing here was generated by hand.",
        "",
        "## Facts",
        "",
        f"- commit: `{commit}`",
        f"- task: `{task_id}`",
        f"- status: `{record.get('status')}`",
        f"- module: `{record.get('module')}`",
        f"- created: `{record.get('created_at')}`",
        f"- completed: `{record.get('completed_at')}`",
        f"- route: {record.get('route_reason') or '—'}",
        "",
        "## Provider",
        "",
        f"- state: `{usage.get('state')}`",
        f"- provider/model: `{usage.get('provider')}` / `{usage.get('model')}`",
        f"- estimate: `{(usage.get('estimate') or {}).get('formatted') if isinstance(usage.get('estimate'), dict) else usage.get('estimate')}`",
        f"- actual usage: `{json.dumps(usage.get('actual'), ensure_ascii=False)}`",
        "",
        "## Artifacts",
        "",
    ]
    for entry in copied:
        lines.append(
            f"- `{entry['file']}` — {entry['bytes']} bytes · sha256 `{entry['sha256']}`"
        )
        lines.append(f"  - original path: `{entry['source']}`")
    lines.extend(
        [
            "",
            "## Verify",
            "",
            "```bash",
            "bash verify.sh          # exit 0 = intact, exit 1 = missing/tampered",
            "```",
            "",
            "`SHA256SUMS` lists `task.json`, `usage.json`, `MANIFEST.md` and every",
            "artifact copy. Flip one byte anywhere in those files and `verify.sh`",
            "fails.",
            "",
            "## Replay",
            "",
            "The task was produced through the tracked path (brief → route →",
            "Content MCP → verified artifact). To reproduce the artifact kind:",
            "",
            "```bash",
            "# start the app, set the same provider at /settings, then:",
            'solocorp draft --title "<title>" --topic "<topic>" --audience "<audience>"',
            "```",
            "",
            "The original brief is in `task.json` (`brief`). Replays are new tasks",
            "with new ids; compare `artifact/` content, not the id.",
            "",
        ]
    )
    return "\n".join(lines)


__all__ = [
    "CODE_ARTIFACT_CHANGED",
    "CODE_BAD_ARGS",
    "CODE_NO_ARTIFACT",
    "CODE_OUT_NOT_EMPTY",
    "CODE_TASK_NOT_FOUND",
    "EvidenceError",
    "build_bundle",
]
