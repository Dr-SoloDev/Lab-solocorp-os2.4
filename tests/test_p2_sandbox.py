"""P2 sandbox: net isolation + systemd-run limits + Chromium sandbox + egress audit.

Fast guard tests (no full render — the 3x sandboxed render lives in
``scripts/verify_p2_sandbox.py`` as evidence):

- raw ``unshare -n`` alone is EPERM on this host (documents why P2 uses
  ``bwrap --unshare-net`` for the same CLONE_NEWNET isolation);
- the egress counter reads 0 on loopback-only tables and >0 on a spoofed
  external peer, and the fail-closed gate raises on the spoof
  (guard "ล้มเมื่อสัญญาณเท็จ" — it must NOT pass a lie);
- a memory hog under a tiny scope limit is SIGKILLed (limit enforcement is
  real, exit 137), while the P2 4G/200% scope records exact cgroup values;
- both Chromium scene scripts keep the userns sandbox (no ``--no-sandbox``)
  and the P0 root-guard;
- the launcher wrapper builds the exact
  ``systemd-run MemoryMax=4G CPUQuota=200% + bwrap --unshare-net`` chain.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from axis_mcp.departments import content_service

REPO_ROOT = Path(__file__).resolve().parents[1]
RENDER_SCRIPT = REPO_ROOT / "scripts" / "render_campaign_media_local.py"
SCENE_SCRIPTS = [
    REPO_ROOT / "scripts" / "render_pdoom_scenes.mjs",
    REPO_ROOT / "scripts" / "render_model_health_frames.mjs",
]


def _load_renderer():
    spec = importlib.util.spec_from_file_location(
        "p2_render_campaign_media_local", str(RENDER_SCRIPT)
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _write_proc_net(directory: Path, name: str, rows: list[tuple[str, str]]) -> None:
    lines = [
        "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode"
    ]
    for index, (local, remote) in enumerate(rows):
        lines.append(
            f"   {index}: {local}:0000 {remote}:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 1 1 0000000000000000 100 0 0 10 0"
        )
    (directory / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


# ── tools: why bwrap and not raw unshare -n ──────────────────────────────


def test_p2_sandbox_tools_present():
    assert shutil.which("systemd-run") is not None, (
        "systemd-run is required for P2 limits"
    )
    assert shutil.which("bwrap") is not None, "bwrap is required for P2 net isolation"


def test_p2_raw_unshare_n_needs_privilege_but_bwrap_netns_works(tmp_path):
    if shutil.which("unshare") is None:
        pytest.skip("unshare is not installed")
    raw = subprocess.run(
        ["unshare", "-n", "true"], capture_output=True, text=True, timeout=30
    )
    assert raw.returncode != 0, (
        "raw `unshare -n` unexpectedly works here — the bwrap rationale below "
        "assumes it is EPERM; re-check the sandbox design"
    )
    assert "operation not permitted" in (raw.stderr or "").lower()
    if shutil.which("bwrap") is None:
        pytest.skip("bwrap is not installed")
    netns = subprocess.run(
        [
            "bwrap",
            "--unshare-net",
            "--bind",
            "/",
            "/",
            "--proc",
            "/proc",
            "--dev",
            "/dev",
            "bash",
            "-c",
            "cat /proc/net/tcp",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert netns.returncode == 0, f"bwrap netns failed: {netns.stderr[-800:]}"
    # Header only — zero sockets inside the isolated netns.
    assert len(netns.stdout.strip().splitlines()) == 1


# ── egress counter: zero on loopback-only, >0 on spoofed external peer ──


def test_p2_egress_counter_zero_on_loopback_only(tmp_path):
    renderer = _load_renderer()
    # 127.0.0.1 in /proc little-endian hex; wildcard remote = LISTEN, not egress.
    _write_proc_net(tmp_path, "tcp", [("0100007F", "00000000")])
    _write_proc_net(tmp_path, "tcp6", [])
    (tmp_path / "udp").write_text(
        "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode ref pointer drops\n",
        encoding="utf-8",
    )
    (tmp_path / "udp6").write_text(
        "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode ref pointer drops\n",
        encoding="utf-8",
    )
    report = renderer._count_egress_sockets(str(tmp_path))
    assert report["files_read"] == 4
    assert report["total_entries"] == 1
    assert report["egress_peers_outside_loopback"] == 0
    assert renderer._check_egress({"egress": report}) is None


def test_p2_egress_counter_detects_spoofed_external_peer(tmp_path):
    renderer = _load_renderer()
    # 8.8.8.8 little-endian hex = 08080808 ; 1.1.1.1 = 01010101.
    _write_proc_net(
        tmp_path, "tcp", [("0100007F", "00000000"), ("0100007F", "08080808")]
    )
    report = renderer._count_egress_sockets(str(tmp_path))
    assert report["egress_peers_outside_loopback"] == 1
    assert report["peer_samples"] and "08080808" in report["peer_samples"][0]


def test_p2_egress_gate_fails_closed_on_false_signal(tmp_path, monkeypatch):
    """The guard must FAIL on a spoofed dirty count — passing it is the worst failure."""

    renderer = _load_renderer()
    _write_proc_net(tmp_path, "tcp", [("0100007F", "08080808")])
    report = renderer._count_egress_sockets(str(tmp_path))
    assert report["egress_peers_outside_loopback"] > 0
    # Strict (default): raises — a "pass" here would certify a lie.
    with pytest.raises(RuntimeError, match="egress audit failed"):
        renderer._check_egress({"egress": report})
    # Lax mode downgrades to an explicit warning string, never a silent pass.
    monkeypatch.setenv("SOLOCORP_EGRESS_STRICT", "0")
    warning = renderer._check_egress({"egress": report})
    assert isinstance(warning, str) and "SOLOCORP_EGRESS_STRICT=0" in warning


def test_p2_hex_classifiers_reject_spoofed_loopback():
    renderer = _load_renderer()
    assert renderer._hex_ip_is_loopback("tcp", "0100007F") is True
    assert renderer._hex_ip_is_loopback("tcp", "0200007F") is True  # 127.0.0.x
    assert renderer._hex_ip_is_loopback("tcp", "00000000") is False  # wildcard
    assert renderer._hex_ip_is_loopback("tcp", "08080808") is False  # 8.8.8.8
    assert (
        renderer._hex_ip_is_loopback("tcp6", "00000000000000000000000001000000") is True
    )
    assert (
        renderer._hex_ip_is_loopback("tcp6", "00000000000000000000000000000000")
        is False
    )


# ── OOM/limit enforcement is real, not a printed claim ───────────────────


def test_p2_tiny_limit_kills_hog_with_sigkill():
    """50M + no swap must SIGKILL a 200M hog — proves the mechanism, not the log line."""

    if shutil.which("systemd-run") is None:
        pytest.skip("systemd-run is not installed")
    proc = subprocess.run(
        [
            "systemd-run",
            "--user",
            "--scope",
            "-p",
            "MemoryMax=50M",
            "-p",
            "MemorySwapMax=0",
            "python3",
            "-c",
            "a=bytearray(200_000_000); print('HOG-SURVIVED')",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert "HOG-SURVIVED" not in (proc.stdout or "")
    assert proc.returncode != 0, (
        "hog survived a 50M+noswap scope — limits do not enforce"
    )


def test_p2_scope_records_exact_4g_200_limits():
    if shutil.which("systemd-run") is None:
        pytest.skip("systemd-run is not installed")
    proc = subprocess.run(
        [
            "systemd-run",
            "--user",
            "--scope",
            "-p",
            "MemoryMax=4G",
            "-p",
            "CPUQuota=200%",
            "bash",
            "-c",
            "CG=$(cat /proc/self/cgroup | head -n1 | cut -d: -f3);"
            " cat /sys/fs/cgroup/$CG/memory.max; cat /sys/fs/cgroup/$CG/cpu.max",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"scope probe failed: {proc.stderr[-800:]}"
    lines = (proc.stdout or "").strip().splitlines()
    assert lines[-2].strip() == "4294967296", f"memory.max is not 4G: {lines}"
    assert lines[-1].strip().split() == ["200000", "100000"], (
        f"cpu.max is not 200%: {lines}"
    )


# ── Chromium sandbox normal + root-guard kept (P0 untouched) ────────────


@pytest.mark.parametrize("script", SCENE_SCRIPTS, ids=lambda path: path.name)
def test_p2_chromium_userns_sandbox_and_root_guard_kept(script):
    text = script.read_text(encoding="utf-8")
    # The literal flag must never reach chromium.launch — it only appears in
    # P0 comments explaining its removal ("no --no-sandbox ... removed").
    assert "'--no-sandbox'" not in text and '"--no-sandbox"' not in text
    assert "'--disable-setuid-sandbox'" not in text
    assert '"--disable-setuid-sandbox"' not in text
    assert "chromium.launch" in text
    assert "refusing to run Chrome as root" in text, "P0 root-guard must stay"
    assert "CHROME_VERSION_PIN" in text and "CHROME_SHA256_PIN" in text


# ── launcher wrapper builds the exact P2 chain ───────────────────────────


def test_p2_builder_wraps_with_4g_200_and_netns():
    base = ["/usr/bin/python3", "scripts/render_campaign_media_local.py"]
    wrapped, descriptor = content_service._build_sandbox_command(base)
    assert wrapped[:3] == ["systemd-run", "--user", "--scope"]
    assert "-p" in wrapped
    assert "MemoryMax=4G" in wrapped
    assert "CPUQuota=200%" in wrapped
    assert "bwrap" in wrapped and "--unshare-net" in wrapped
    assert wrapped[-len(base) :] == base
    assert descriptor["memory_max"] == "4G" and descriptor["cpu_quota"] == "200%"


def test_p2_builder_disable_returns_base_unchanged(monkeypatch):
    monkeypatch.setenv("SOLOCORP_SANDBOX_MODE", "disable")
    base = ["/usr/bin/python3", "scripts/render_campaign_media_local.py"]
    wrapped, descriptor = content_service._build_sandbox_command(base)
    assert wrapped == base and descriptor is None


def test_p2_builder_missing_tools_fails_closed(monkeypatch):
    monkeypatch.setattr(
        content_service,
        "_sandbox_tools_available",
        lambda: {"systemd-run": False, "bwrap": False, "unshare": True},
    )
    with pytest.raises(
        content_service.ContentServiceError, match="requires systemd-run \\+ bwrap"
    ):
        content_service._build_sandbox_command(["true"])


def test_p2_execute_wraps_worker_command(monkeypatch):
    """The real launcher path (not a mock pipeline) must route through the sandbox."""

    captured: dict = {}

    def fake_run(command, **kwargs):
        captured["argv"] = list(command)
        captured["env_active"] = (kwargs.get("env") or {}).get(
            "SOLOCORP_SANDBOX_ACTIVE"
        )
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout=json.dumps({"status": "completed"}),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = content_service._execute_local_media_pipeline({"campaign_id": "p2-probe"})
    assert result == {"status": "completed"}
    argv = captured["argv"]
    assert (
        argv[0] == "systemd-run" and "MemoryMax=4G" in argv and "CPUQuota=200%" in argv
    )
    assert "bwrap" in argv and "--unshare-net" in argv
    assert captured["env_active"] == "1"
