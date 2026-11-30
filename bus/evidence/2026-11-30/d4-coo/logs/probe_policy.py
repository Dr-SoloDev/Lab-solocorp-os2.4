import json, subprocess, os, sys
url = os.environ.get("SOLOCORP_BUS_URL", "(unset)")
print("SOLOCORP_BUS_URL =", url, file=sys.stderr)
p = subprocess.Popen([".venv/bin/python3", "-m", "axis_mcp.coo"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    text=True, bufsize=1)
def send(o):
    p.stdin.write(json.dumps(o, separators=(",", ":")) + "\n"); p.stdin.flush()
send({"jsonrpc":"2.0","id":1,"method":"initialize","params":{
      "protocolVersion":"2024-11-05","capabilities":{},
      "clientInfo":{"name":"coo-runbook","version":"1.0"}}})
init = json.loads(p.stdout.readline())
print("INIT serverInfo:", json.dumps(init.get("result",{}).get("serverInfo",{})))
send({"jsonrpc":"2.0","method":"notifications/initialized"})
send({"jsonrpc":"2.0","id":2,"method":"tools/call",
      "params":{"name":"coo_bus_policy","arguments":{}}})
line = p.stdout.readline()
print("RAW RESPONSE:", line.strip())
try:
    r = json.loads(line)["result"]
    print("isError:", r.get("isError"))
    print("TEXT:", r["content"][0]["text"])
except Exception as e:
    print("PARSE ERROR:", type(e).__name__, e)
p.stdin.close(); p.wait(timeout=10)
err = p.stderr.read()
if err.strip():
    print("STDERR:", err[-2000:])
