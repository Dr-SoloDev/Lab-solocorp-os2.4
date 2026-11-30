"""P1 determinism: manifest, PSNR vs golden, FIFO queue (no fail-fast)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from axis_mcp import bus_store
from axis_mcp.departments import content_mcp, content_service

REPO_ROOT = Path(__file__).resolve().parents[1]
RENDER_SCRIPT = REPO_ROOT / "scripts" / "render_campaign_media_local.py"


def _load_renderer():
    spec = importlib.util.spec_from_file_location(
        "p1_render_campaign_media_local", str(RENDER_SCRIPT)
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def isolated_bus(tmp_path, monkeypatch):
    monkeypatch.setattr(bus_store, "BUS_ROOT", tmp_path / "central_bus")
    return tmp_path / "central_bus"


def _local_script_rows(scene_count=6):
    scenes = [
        ("0", "15", "Hook", "คุณเคยรู้สึกไหมว่าต้องแบกงานหลายอย่างไว้คนเดียว?"),
        ("15", "30", "Architecture", "SoloCorp OS แยกชั้นสั่งการออกจากชั้นส่งผ่านข้อมูลจริง"),
        (
            "30",
            "45",
            "Departments",
            "เปลี่ยน AI ตัวเดียวให้กลายเป็นทีมงานเสมือนที่มีเจ้าของงานชัดเจน",
        ),
        ("45", "60", "Local Engine", "สร้างเสียงและภาพด้วยเครื่องมือท้องถิ่นโดยไม่พึ่ง Cloud"),
        ("60", "75", "Publish Gate", "คุณยังเป็นผู้ตัดสินใจขั้นสุดท้ายก่อนเผยแพร่เสมอ"),
        ("75", "90", "Power of One", "SoloCorp OS พร้อมให้ผู้สร้างเริ่มต้นจากสิ่งที่สำคัญกับตัวเอง"),
    ]
    rows = [
        f'| {start}-{end}s | {visual} | VO: "{voice}" BGM: local synthetic bed. |'
        for start, end, visual, voice in scenes[:scene_count]
    ]
    return "# P1 test\n\n**Duration:** 90 seconds\n\n" + "\n".join(rows) + "\n"


def _ingest(campaign_id):
    return content_service.ingest_client_generated_artifact(
        campaign_id,
        "video_script",
        _local_script_rows(),
        {"client": "codex", "provider": "openai", "model": "test"},
    )


def _fake_pipeline(payload, *, hold=0.0):
    if hold:
        time.sleep(hold)
    output_dir = Path(payload["output_dir"])
    output_dir.mkdir(parents=True)
    video_path = output_dir / "test_render.mp4"
    video_path.write_bytes(b"synthetic mp4 placeholder")
    return {
        "status": "completed",
        "execution_mode": "local_ffmpeg_cli",
        "video": {
            "path": str(video_path),
            "bytes": video_path.stat().st_size,
            "sha256": "b" * 64,
            "codec": "h264",
            "width": 1080,
            "height": 1920,
        },
        "manifest": {
            "schema_version": 1,
            "files": [
                {
                    "path": "test_render.mp4",
                    "bytes": video_path.stat().st_size,
                    "sha256": "b" * 64,
                }
            ],
            "manifest_sha256": "c" * 64,
        },
        "manifest_check": {"files": 1, "manifest_sha256": "c" * 64},
        "psnr_report": [],
        "psnr_threshold_db": None,
    }


# ── manifest.json: sha ทุกไฟล์ ──────────────────────────────────────


def test_p1_manifest_roundtrip_and_self_check(tmp_path):
    renderer = _load_renderer()
    job = tmp_path / "job"
    (job / "frames").mkdir(parents=True)
    (job / "frames" / "scene-01.png").write_bytes(b"png-bytes")
    (job / "voice").mkdir()
    (job / "voice" / "scene-01.wav").write_bytes(b"\x00" * 64)

    manifest = renderer._write_job_manifest(job)
    assert (job / "manifest.json").is_file()
    assert {entry["path"] for entry in manifest["files"]} == {
        "frames/scene-01.png",
        "voice/scene-01.wav",
    }
    check = renderer._verify_job_manifest(job)
    assert check["files"] == 2
    assert check["manifest_sha256"] == manifest["manifest_sha256"]


def test_p1_manifest_detects_tamper_and_gap(tmp_path):
    renderer = _load_renderer()
    job = tmp_path / "job"
    job.mkdir()
    (job / "a.bin").write_bytes(b"original")
    renderer._write_job_manifest(job)

    (job / "a.bin").write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="manifest mismatch"):
        renderer._verify_job_manifest(job)

    (job / "a.bin").write_bytes(b"original")
    (job / "unlisted.bin").write_bytes(b"sneaked in")
    with pytest.raises(RuntimeError, match="coverage gap"):
        renderer._verify_job_manifest(job)


# ── PSNR vs golden ──────────────────────────────────────────────────


def test_p1_psnr_identical_is_inf_and_different_is_finite(tmp_path):
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is required for the PSNR probe")
    renderer = _load_renderer()
    red = tmp_path / "red.png"
    red2 = tmp_path / "red2.png"
    blue = tmp_path / "blue.png"
    for target, color in ((red, "red"), (red2, "red"), (blue, "blue")):
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:size=64x64:duration=1",
                "-frames:v",
                "1",
                str(target),
            ],
            check=True,
        )
    import math

    assert math.isinf(renderer._psnr_between_images(red, red2))
    different = renderer._psnr_between_images(red, blue)
    assert different < 40.0


# ── FIFO queue แทน fail-fast ────────────────────────────────────────


def test_p1_fifo_queue_runs_three_jobs_in_order(isolated_bus, monkeypatch):
    entries: list[str] = []
    lock = threading.Lock()

    def ordered_pipeline(payload):
        with lock:
            entries.append(payload["campaign_id"])
        return _fake_pipeline(payload, hold=1.0)

    monkeypatch.setattr(
        content_service, "_execute_local_media_pipeline", ordered_pipeline
    )
    campaigns = [f"p1-fifo-{index}" for index in range(1, 4)]
    for campaign_id in campaigns:
        _ingest(campaign_id)

    queue_dir = isolated_bus / "content" / ".local_render_queue"

    def counter_value():
        try:
            return int((queue_dir / "counter").read_text(encoding="utf-8").strip() or "0")
        except (OSError, ValueError):
            return 0

    results: dict[str, object] = {}
    errors: dict[str, str] = {}

    def run(campaign_id):
        try:
            results[campaign_id] = content_service.render_campaign_media_local(
                campaign_id
            )
        except Exception as exc:  # noqa: BLE001 - collected, asserted below
            errors[campaign_id] = str(exc)

    # Chain thread starts on the monotonic ticket counter (not wall-clock
    # stagger, not live ticket count): the counter never decreases, so even
    # if worker N-1 already finished, worker N still starts after it took
    # its ticket. Queue order is then deterministic under any scheduling,
    # and all three overlap inside the 1s pipeline hold. A worker that dies
    # before taking its ticket surfaces its error instead of timing out.
    threads = []
    for index, name in enumerate(campaigns, start=1):
        thread = threading.Thread(target=run, args=(name,))
        thread.start()
        threads.append(thread)
        deadline = time.monotonic() + 30
        while counter_value() < index:
            if not thread.is_alive():
                thread.join(timeout=10)
                assert errors == {}, f"worker died before queueing: {errors}"
                assert name in results, f"worker vanished: {name}"
            assert time.monotonic() < deadline, "ticket was never taken"
            time.sleep(0.02)
    for thread in threads:
        thread.join(timeout=120)
        assert not thread.is_alive()

    assert errors == {}, f"no job may fail under the FIFO queue: {errors}"
    assert sorted(results) == campaigns
    for campaign_id in campaigns:
        assert results[campaign_id]["execution_status"] == "completed"
    # FIFO: pipeline entry follows ticket (request) order — and crucially the
    # P0 fail-fast error is gone.
    assert entries == campaigns
    assert not any("another local render" in message for message in errors.values())


def test_p1_queue_timeout_when_mutex_pinned(isolated_bus, monkeypatch):
    from solocorp_lock import LOCK_EX, LOCK_NB, flock

    campaign_id = "p1-queue-timeout-test"
    _ingest(campaign_id)
    monkeypatch.setattr(
        content_service, "_execute_local_media_pipeline", _fake_pipeline
    )

    lock_path = isolated_bus / "content" / ".local_render.lock"
    with lock_path.open("a+b") as held:
        flock(held, LOCK_EX | LOCK_NB)
        with pytest.raises(content_service.ContentServiceError, match="timed out"):
            content_service.render_campaign_media_local(
                campaign_id, queue_timeout_seconds=1
            )

    campaign = content_service._load_campaign("p1-queue-timeout-test")
    assert all(
        asset["type"] != "local_media_render_job" for asset in campaign["assets"]
    )
    local_media = isolated_bus / "content" / "local_media"
    assert not local_media.exists() or sorted(local_media.rglob("*.mp4")) == []


# ── golden/threshold validation + passthrough ───────────────────────


def test_p1_golden_validation_rejects_missing_and_bad_threshold(isolated_bus):
    _ingest("p1-golden-invalid-test")
    with pytest.raises(
        content_service.ContentServiceError, match="golden_video not found"
    ):
        content_service.render_campaign_media_local(
            "p1-golden-invalid-test", golden_video="no-such-golden.mp4"
        )
    with pytest.raises(
        content_service.ContentServiceError, match=r"psnr_threshold_db must be within"
    ):
        content_service.render_campaign_media_local(
            "p1-golden-invalid-test", psnr_threshold_db=400.0
        )


def test_p1_manifest_and_psnr_passthrough_to_result(isolated_bus, monkeypatch):
    _ingest("p1-passthrough-test")
    monkeypatch.setattr(
        content_service, "_execute_local_media_pipeline", _fake_pipeline
    )
    result = content_service.render_campaign_media_local("p1-passthrough-test")

    assert result["execution_status"] == "completed"
    assert result["manifest"]["manifest_sha256"] == "c" * 64
    assert result["psnr_report"] == []
    campaign = content_service._load_campaign("p1-passthrough-test")
    recorded = next(
        asset
        for asset in campaign["assets"]
        if asset["type"] == "local_media_render_result"
    )
    assert recorded["manifest_sha256"] == "c" * 64
    assert recorded["manifest_files"] == 1
    stored = json.loads(
        bus_store.fetch_from_bus("content", recorded["filename"])["content"]
    )
    assert stored["manifest"]["manifest_sha256"] == "c" * 64
    assert stored["psnr_report"] == []


def test_p1_mcp_tool_rejects_missing_golden(isolated_bus):
    _ingest("p1-mcp-golden-test")
    fn = content_mcp.mcp._tool_manager.get_tool("render_campaign_media_local").fn
    payload = json.loads(
        fn("p1-mcp-golden-test", "", "", "", "no-such-golden.mp4", 40.0)
    )
    assert payload["status"] == "error"
    assert "golden_video" in payload["message"]
