#!/usr/bin/env python3
"""Round 2 audit: does the §4 snippet print `bus_unavailable` for a STALE busd (404)?

Simulates a running-but-old busd with a 404 JSON responder on a free port.
Does not touch the live 8099.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path("/tmp/opencode/coo-d4-check")
SNIPPET = Path("/tmp/opencode/coo-d4-check-logs/r3-snippet.sh")
HITS: list[str] = []


class Stale(BaseHTTPRequestHandler):
    def _reply(self) -> None:
        HITS.append(f"{self.command} {self.path}")
        body = json.dumps(
            {"detail": "Not Found", "http_status": 404, "status": "error"}
        ).encode()
        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = _reply
    do_POST = _reply

    def log_message(self, *_args) -> None:  # silence
        pass


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> int:
    port = free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Stale)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{port}"
    print(f"stale-sim url={base_url}")
    env = os.environ.copy()
    env["SOLOCORP_BUS_URL"] = base_url
    proc = subprocess.run(
        ["bash", str(SNIPPET)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    srv.shutdown()
    print("snippet_exit =", proc.returncode)
    print("snippet_stdout:", repr(proc.stdout.strip()))
    print("snippet_stderr:", proc.stderr.strip()[-800:] or "(empty)")
    print("endpoints hit:", HITS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
