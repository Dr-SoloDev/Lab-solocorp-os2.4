#!/usr/bin/env python3
"""Run the §4 stdio snippet VERBATIM against a throwaway current busd."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path("/tmp/opencode/coo-d4-check")
PYTHON = sys.executable
ADMIN_KEY = "sk-solocorp-admin-local-dev-001"

SNIPPET = r"""
import json, subprocess
p = subprocess.Popen([".venv/bin/python3", "-m", "axis_mcp.coo"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    text=True, bufsize=1)
def send(o):
    p.stdin.write(json.dumps(o, separators=(",", ":")) + "\n"); p.stdin.flush()
send({"jsonrpc":"2.0","id":1,"method":"initialize","params":{
      "protocolVersion":"2024-11-05","capabilities":{},
      "clientInfo":{"name":"coo-runbook","version":"1.0"}}})
json.loads(p.stdout.readline())
send({"jsonrpc":"2.0","method":"notifications/initialized"})
send({"jsonrpc":"2.0","id":2,"method":"tools/call",
      "params":{"name":"coo_bus_policy","arguments":{}}})
r = json.loads(p.stdout.readline())["result"]
print(json.loads(r["content"][0]["text"])["contract"])
p.stdin.close(); p.wait(timeout=10)
"""


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_bus(base_url: str, timeout: float = 40.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        req = urllib.request.Request(f"{base_url}/v1/health")
        req.add_header("X-API-Key", ADMIN_KEY)
        try:
            with urllib.request.urlopen(req, timeout=2) as r:  # noqa: S310
                if r.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.3)
    return False


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="coo-d4-snippet-", dir="/tmp/opencode"))
    (workdir / "central_bus").mkdir()
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    print(f"temp_busd url={base_url} workdir={workdir}")
    log = open(workdir / "busd.log", "wb")
    env = os.environ.copy()
    env.update(
        CENTRAL_BUS_DB_PATH=str(workdir / "bus.db"),
        SOLOCORP_BUS_ROOT=str(workdir / "central_bus"),
        SOLOCORP_API_KEY=ADMIN_KEY,
    )
    busd = subprocess.Popen(
        [
            PYTHON,
            "-m",
            "uvicorn",
            "central_bus.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        if not wait_bus(base_url):
            print("temp busd unhealthy")
            return 1
        run_env = os.environ.copy()
        run_env["SOLOCORP_BUS_URL"] = base_url
        run_env["SOLOCORP_API_KEY"] = ADMIN_KEY
        run_env["PYTHONPATH"] = "."
        proc = subprocess.run(
            [str(ROOT / ".venv/bin/python3"), "-"],
            input=SNIPPET,
            cwd=str(ROOT),
            env=run_env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        print("snippet_exit =", proc.returncode)
        print("snippet_stdout:", proc.stdout.strip())
        print("snippet_stderr:", proc.stderr.strip()[-1500:])
        return 0
    finally:
        busd.terminate()
        try:
            busd.wait(timeout=10)
        except subprocess.TimeoutExpired:
            busd.kill()
            busd.wait(timeout=5)
        log.close()


if __name__ == "__main__":
    raise SystemExit(main())
