#!/usr/bin/env python3
"""D4 claim check: NOT_OPERATIONAL for planned cfo, SELF_HANDOFF for from==to.

Starts a throwaway busd (temp DB + temp bus root, free port) the same way the
documented D2 harness does, drives axis_mcp.coo over MCP stdio, prints raw JSON.
Writes nothing into the repo.
"""

from __future__ import annotations

import json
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
sys.path.insert(0, str(ROOT))
from axis_mcp.departments.mcp_stdio import MCPStdioClient  # noqa: E402

PYTHON = sys.executable
ADMIN_KEY = "sk-solocorp-admin-local-dev-001"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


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


def decode(value):
    if (
        isinstance(value, dict)
        and set(value) == {"result"}
        and isinstance(value["result"], str)
    ):
        value = value["result"]
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="coo-d4-claim3-", dir="/tmp/opencode"))
    db_path = workdir / "bus.db"
    bus_root = workdir / "central_bus"
    bus_root.mkdir(parents=True)
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    print(f"temp_busd workdir={workdir} url={base_url}")

    log = open(workdir / "busd.log", "wb")
    env = os.environ.copy()
    env.update(
        CENTRAL_BUS_DB_PATH=str(db_path),
        SOLOCORP_BUS_ROOT=str(bus_root),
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
    rc = 1
    try:
        if not wait_bus(base_url):
            print("FAIL: temp busd did not become healthy")
            print((workdir / "busd.log").read_text(errors="replace")[-2000:])
            return 1
        print("temp busd healthy")
        with MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.coo"],
            cwd=ROOT,
            env={"SOLOCORP_BUS_URL": base_url, "SOLOCORP_API_KEY": ADMIN_KEY},
            startup_timeout=60,
        ) as client:
            policy = decode(client.call_tool("coo_bus_policy", {}))
            print("POLICY:", json.dumps(policy, ensure_ascii=False))
            print("POLICY.contract =", policy.get("contract"))
            print(
                "POLICY.operational_departments =",
                policy.get("operational_departments"),
            )

            print("\n--- CLAIM 3a: to_dept='cfo' (planned) ---")
            cfo = decode(
                client.call_tool(
                    "coo_dispatch_handoff",
                    {
                        "from_dept": "cto",
                        "to_dept": "cfo",
                        "work_item": "d4-claim3-planned-cfo",
                        "artifacts": ["docs/runbooks/COO-MCP.md"],
                        "priority": "P2",
                    },
                )
            )
            print("RAW:", json.dumps(cfo, ensure_ascii=False))
            print("http_status =", cfo.get("http_status"))
            print("error.code =", (cfo.get("error") or {}).get("code"))

            print("\n--- CLAIM 3b: from_dept == to_dept ('cto') ---")
            selfho = decode(
                client.call_tool(
                    "coo_dispatch_handoff",
                    {
                        "from_dept": "cto",
                        "to_dept": "cto",
                        "work_item": "d4-claim3-self-handoff",
                        "artifacts": ["docs/runbooks/COO-MCP.md"],
                        "priority": "P2",
                    },
                )
            )
            print("RAW:", json.dumps(selfho, ensure_ascii=False))
            print("http_status =", selfho.get("http_status"))
            print("error.code =", (selfho.get("error") or {}).get("code"))
            rc = 0
    finally:
        busd.terminate()
        try:
            busd.wait(timeout=10)
        except subprocess.TimeoutExpired:
            busd.kill()
            busd.wait(timeout=5)
        log.close()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
