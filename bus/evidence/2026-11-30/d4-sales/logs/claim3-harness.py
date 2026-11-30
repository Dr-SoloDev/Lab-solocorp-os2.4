"""Independent verifier harness (not part of the runbook).

Calls three read-only Sales MCP tools over stdio and prints their payloads.
Run from the worktree root with PYTHONPATH=. so the worktree code is imported.
"""

import json
import subprocess
import sys

p = subprocess.Popen(
    [".venv/bin/python3", "-m", "axis_mcp.departments.sales_mcp"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=open("/tmp/opencode/sales-d4-check-logs/claim3-server-stderr.log", "w"),
    text=True,
    bufsize=1,
)


def send(o):
    p.stdin.write(json.dumps(o, separators=(",", ":")) + "\n")
    p.stdin.flush()


def read(id_):
    while True:
        line = p.stdout.readline()
        if not line:
            raise SystemExit("server closed stdout before id=%s" % id_)
        msg = json.loads(line)
        if msg.get("id") == id_:
            return msg


send(
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "sales-d4-verifier", "version": "1.0"},
        },
    }
)
read(1)
send({"jsonrpc": "2.0", "method": "notifications/initialized"})

send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
tools = read(2)["result"]["tools"]
names = [t["name"] for t in tools]
print("tools/list ->", len(names), "tools:", ",".join(names))
for t in tools:
    if t["name"] == "sales_pre_send_check":
        print("sales_pre_send_check inputSchema:", json.dumps(t["inputSchema"]))

calls = [
    (3, "sales_pipeline_summary", {}),
    (4, "sales_signals", {}),
    (5, "sales_pre_send_check", {"deal_id": "D-missing"}),
]
for id_, name, args in calls:
    send(
        {
            "jsonrpc": "2.0",
            "id": id_,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        }
    )
    msg = read(id_)
    if "error" in msg:
        print("%s -> RPC ERROR %s" % (name, json.dumps(msg["error"])))
        continue
    result = msg["result"]
    print("%s isError=%s" % (name, result.get("isError")))
    payload = json.loads(result["content"][0]["text"])
    print("%s -> %s" % (name, json.dumps(payload, ensure_ascii=False, sort_keys=True)))
    sys.stdout.flush()

p.stdin.close()
p.wait(timeout=10)
print("server exit code:", p.returncode)
