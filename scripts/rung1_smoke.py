#!/usr/bin/env python3
"""Cross-platform Rung 1 smoke test: install → run → first task → evidence.

Run on Linux, macOS and Windows (CI matrix). It is deliberately **not** the
full test suite: it proves the packaged product works end to end on a clean
machine with nothing but Python 3.12:

1. create a throwaway venv and ``pip install`` this repo into it
2. start ``solocorp`` on a free loopback port and check ``/``, ``/api/modules``
   (12 modules) and ``/settings``
3. ``solocorp draft --estimate`` returns a price or ``unknown`` and runs nothing
4. ``solocorp draft`` produces a real artifact + sha256 + task record
5. ``solocorp evidence`` builds a bundle and ``verify.sh`` exits 0
6. flip one byte → ``verify.sh`` exits 1
7. stop the server cleanly

Exit 0 only when every check passes. A check that cannot run on this OS is a
**failure with a clear message**, never a silent skip.

No bash-only commands are used by this script. ``verify.sh`` itself is a bash
script (the bundle is portable because bash exists on Linux/macOS and ships
with Git for Windows); when bash is missing the smoke fails and says what to
install rather than skipping.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
IS_WINDOWS = os.name == "nt"

VENV_TIMEOUT_S = 300
PIP_TIMEOUT_S = 900
SERVER_READY_S = 90
SERVER_STOP_S = 15
DRAFT_TIMEOUT_S = 180
EVIDENCE_TIMEOUT_S = 120
VERIFY_TIMEOUT_S = 60

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WINDOWS else 0


def log(step: str, message: str) -> None:
    print(f"[{step}] {message}", flush=True)


def fail(step: str, message: str, detail: str = "") -> None:
    print(f"[FAIL {step}] {message}", file=sys.stderr, flush=True)
    if detail:
        for line in detail.strip().splitlines()[-20:]:
            print(f"    {line}", file=sys.stderr, flush=True)
    raise SystemExit(1)


def run(
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int,
    check: bool = True,
    step: str = "run",
) -> subprocess.CompletedProcess[str]:
    try:
        completed = subprocess.run(
            command,
            cwd=str(cwd) if cwd else None,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_NO_WINDOW,
        )
    except FileNotFoundError:
        fail(step, f"command not found: {command[0]}")
    except subprocess.TimeoutExpired:
        fail(step, f"timed out after {timeout}s: {' '.join(command)}")
    if check and completed.returncode != 0:
        fail(
            step,
            f"exit {completed.returncode}: {' '.join(command)}",
            detail=(completed.stdout or "") + "\n" + (completed.stderr or ""),
        )
    return completed


def venv_paths(venv: Path) -> tuple[Path, Path, Path]:
    """Return ``(python, scripts_dir, solocorp_executable)`` for this OS."""

    if IS_WINDOWS:
        python = venv / "Scripts" / "python.exe"
        scripts = venv / "Scripts"
        candidates = [
            scripts / "solocorp.exe",
            scripts / "solocorp.cmd",
            scripts / "solocorp",
        ]
    else:
        python = venv / "bin" / "python"
        scripts = venv / "bin"
        candidates = [scripts / "solocorp"]
    for candidate in candidates:
        if candidate.exists():
            return python, scripts, candidate
    return python, scripts, candidates[0]


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def http_status(url: str, timeout: float = 2.0) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:  # a 4xx/5xx is still an answer
        return exc.code, exc.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        return 0, b""


def wait_for_server(
    base_url: str, process: subprocess.Popen[str], timeout_s: int
) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stdout, stderr = process.communicate(timeout=5)
            fail(
                "server",
                f"solocorp exited before becoming ready (exit {process.returncode})",
                detail=(stdout or "") + "\n" + (stderr or ""),
            )
        status, _ = http_status(base_url + "/")
        if status == 200:
            return
        time.sleep(0.5)
    stop_process(process)
    fail("server", f"solocorp was not ready within {timeout_s}s at {base_url}")


def stop_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=SERVER_STOP_S)
    except (subprocess.TimeoutExpired, OSError):
        try:
            process.kill()
            process.wait(timeout=5)
        except (subprocess.TimeoutExpired, OSError):
            pass


def child_env(data_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["SOLOCORP_DATA_DIR"] = str(data_dir)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("SOLOCORP_API_KEY", None)
    env.pop("SOLOCORP_ADMIN_KEY", None)
    return env


def main() -> int:
    log(
        "0/8",
        f"platform={sys.platform} python={sys.version.split()[0]} repo={REPO_ROOT}",
    )
    if not (REPO_ROOT / "pyproject.toml").is_file():
        fail("0/8", f"pyproject.toml not found under {REPO_ROOT}")

    workspace = Path(tempfile.mkdtemp(prefix="rung1-smoke-"))
    server: subprocess.Popen[str] | None = None
    try:
        # ── 1. throwaway venv + install ────────────────────────────────────
        venv = workspace / "venv"
        log("1/8", f"creating venv at {venv}")
        run(
            [sys.executable, "-m", "venv", str(venv)],
            timeout=VENV_TIMEOUT_S,
            step="venv",
        )
        python, _scripts, solocorp = venv_paths(venv)
        if not python.exists():
            fail("venv", f"venv python missing: {python}")

        log("1/8", f"pip install {REPO_ROOT} (this is the slow step)")
        run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--no-input",
                str(REPO_ROOT),
            ],
            timeout=PIP_TIMEOUT_S,
            step="pip",
        )
        if not solocorp.exists():
            fail("pip", f"console script not installed: {solocorp}")
        log("1/8", "installed OK")

        data_dir = workspace / "data"
        env = child_env(data_dir)

        # ── 2. server on a free loopback port ──────────────────────────────
        port = free_port()
        base_url = f"http://127.0.0.1:{port}"
        log("2/8", f"starting solocorp --port {port}")
        server = subprocess.Popen(
            [str(solocorp), "--port", str(port)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_NO_WINDOW,
        )
        wait_for_server(base_url, server, SERVER_READY_S)

        status, body = http_status(base_url + "/")
        if status != 200:
            fail("2/8", f"GET / returned {status}")
        status, body = http_status(base_url + "/api/modules")
        if status != 200:
            fail("2/8", f"GET /api/modules returned {status}")
        try:
            modules = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            fail("2/8", f"/api/modules is not JSON: {exc}")
        count = (
            modules.get("counts", {}).get("total")
            if isinstance(modules, dict)
            else None
        )
        if count != 12:
            fail("2/8", f"/api/modules reported {count!r} modules, expected 12")
        status, _ = http_status(base_url + "/settings")
        if status != 200:
            fail("2/8", f"GET /settings returned {status}")
        log("2/8", f"server OK · 12 modules · / and /settings 200")

        stop_process(server)
        server = None
        log("2/8", "server stopped cleanly")

        # ── 3. provider config + estimate dry-run ──────────────────────────
        config = data_dir / "config"
        config.mkdir(parents=True, exist_ok=True)
        (config / "provider.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "provider": "openai",
                    "model": "gpt-4o-mini",
                    "api_key_ref": "SOLOCORP_PROVIDER_API_KEY",
                    "base_url": f"http://127.0.0.1:{free_port()}/v1",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        credentials = config / "provider.credentials.json"
        credentials.write_text(
            json.dumps({"SOLOCORP_PROVIDER_API_KEY": "sk-smoke-placeholder-0001"}),
            encoding="utf-8",
        )

        log("3/8", "solocorp draft --estimate (must not run the task)")
        estimate = run(
            [
                str(solocorp),
                "draft",
                "--title",
                "Smoke estimate",
                "--topic",
                "cross-platform estimate",
                "--audience",
                "operators",
                "--estimate",
            ],
            env=env,
            timeout=DRAFT_TIMEOUT_S,
            step="estimate",
        )
        estimate_text = estimate.stdout
        if "≈ $" not in estimate_text and "unknown" not in estimate_text:
            fail(
                "3/8",
                f"estimate printed neither a price nor 'unknown': {estimate_text!r}",
            )
        if "did not run" not in estimate_text and "ไม่ได้รันงาน" not in estimate_text:
            fail(
                "3/8",
                f"estimate output does not say the task was skipped: {estimate_text!r}",
            )
        tasks_dir = data_dir / "central_bus" / "content" / "tasks"
        if tasks_dir.exists() and any(tasks_dir.glob("task-*.json")):
            fail("3/8", "estimate dry-run created a task record")
        log("3/8", "estimate OK · no task created")

        # No credential → the real draft must not call out to any provider.
        credentials.unlink()

        # ── 4. first real task ─────────────────────────────────────────────
        log("4/8", "solocorp draft (real artifact)")
        draft = run(
            [
                str(solocorp),
                "draft",
                "--title",
                "Smoke first task",
                "--topic",
                "install → task → artifact on this OS",
                "--audience",
                "a new operator",
            ],
            env=env,
            timeout=DRAFT_TIMEOUT_S,
            step="draft",
        )
        try:
            draft_payload = json.loads(draft.stdout)
        except json.JSONDecodeError as exc:
            fail("4/8", f"draft output is not JSON: {exc}", detail=draft.stdout[:1000])
        if draft_payload.get("status") != "completed":
            fail("4/8", f"draft status is {draft_payload.get('status')!r}")
        task_id = draft_payload.get("task_id")
        artifact = Path(draft_payload.get("artifact", ""))
        if not task_id or not artifact.is_file():
            fail("4/8", f"artifact missing or task id absent: {draft_payload}")
        import hashlib

        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        if digest != draft_payload.get("sha256"):
            fail("4/8", "artifact sha256 does not match the CLI output")
        task_file = tasks_dir / f"{task_id}.json"
        if not task_file.is_file():
            fail("4/8", f"task record not written: {task_file}")
        log("4/8", f"task OK · {artifact.name} · sha256 {digest[:16]}…")

        # ── 5. evidence bundle ─────────────────────────────────────────────
        log("5/8", "solocorp evidence --task <id>")
        bundle = workspace / "bundle"
        evidence = run(
            [str(solocorp), "evidence", "--task", task_id, "--out", str(bundle)],
            env=env,
            timeout=EVIDENCE_TIMEOUT_S,
            step="evidence",
        )
        try:
            summary = json.loads(evidence.stdout)
        except json.JSONDecodeError as exc:
            fail(
                "5/8",
                f"evidence output is not JSON: {exc}",
                detail=evidence.stdout[:1000],
            )
        expected = {"MANIFEST.md", "SHA256SUMS", "task.json", "usage.json", "verify.sh"}
        present = {path.name for path in bundle.iterdir()}
        missing = expected - present
        if missing:
            fail("5/8", f"bundle is missing {sorted(missing)}")
        if not any((bundle / "artifact").iterdir()):
            fail("5/8", "bundle has no artifact copy")
        log(
            "5/8", f"bundle OK · {summary.get('files') and len(summary['files'])} files"
        )

        bash = shutil.which("bash")
        if not bash:
            fail(
                "5/8",
                "bash not found — evidence bundle verify.sh needs bash "
                "(install Git for Windows / use macOS or Linux)",
            )
        verify_intact = run(
            [bash, "verify.sh"],
            cwd=bundle,
            timeout=VERIFY_TIMEOUT_S,
            check=False,
            step="verify",
        )
        if verify_intact.returncode != 0:
            fail(
                "5/8",
                f"verify.sh on an intact bundle exited {verify_intact.returncode}",
                detail=verify_intact.stdout + "\n" + verify_intact.stderr,
            )
        log("5/8", "verify.sh OK (exit 0)")

        # ── 6. tamper detection ────────────────────────────────────────────
        log("6/8", "tampering with one artifact byte")
        copied_artifact = next((bundle / "artifact").iterdir())
        with copied_artifact.open("ab") as handle:
            handle.write(b"!")
        verify_tampered = run(
            [bash, "verify.sh"],
            cwd=bundle,
            timeout=VERIFY_TIMEOUT_S,
            check=False,
            step="verify-tampered",
        )
        if verify_tampered.returncode == 0:
            fail("6/8", "verify.sh still exits 0 after one artifact byte changed")
        log("6/8", f"tamper detected (exit {verify_tampered.returncode})")

        # ── 7. server restart on the same data dir ─────────────────────────
        port = free_port()
        base_url = f"http://127.0.0.1:{port}"
        log("7/8", "restarting solocorp on the same data dir")
        server = subprocess.Popen(
            [str(solocorp), "--port", str(port)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_NO_WINDOW,
        )
        wait_for_server(base_url, server, SERVER_READY_S)
        status, _ = http_status(base_url + "/")
        if status != 200:
            fail("7/8", f"restarted server GET / returned {status}")
        log("7/8", "restart OK")

        # ── 8. cleanup ─────────────────────────────────────────────────────
        log("8/8", "stopping server")
        stop_process(server)
        server = None
        log("8/8", "all checks passed")
        return 0
    finally:
        if server is not None:
            stop_process(server)
        shutil.rmtree(workspace, ignore_errors=True)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:  # pragma: no cover - interactive
        print("interrupted", file=sys.stderr)
        raise SystemExit(130)
