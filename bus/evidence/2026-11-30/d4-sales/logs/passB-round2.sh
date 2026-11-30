#!/usr/bin/env bash
# Pass B — literal runbook order (§3 #1..#4 -> §4 -> claim-3 hashes -> §6 restore)
# Every exit code is captured on its own line, never after a pipe.
set -u
L=/tmp/opencode/sales-d4-check-logs
R=/tmp/opencode/sales-d4-check
cd "$R" || exit 99
source .venv/bin/activate && export PYTHONPATH=.

echo "=== §3 #1: pytest ==="
python -m pytest tests/test_sales_mcp.py -q -p no:cacheprovider --no-cov > "$L/R2-B1-pytest.log" 2>&1
echo "exit=$?"

echo "=== §3 #2: verify-sales.py ==="
python scripts/verify-sales.py > "$L/R2-B2-verify-sales.log" 2>&1
echo "exit=$?"

echo "=== §3 #3: replay vs committed baseline ==="
git show HEAD:bus/evidence/2026-11-30/d3-sales/eval.json > /tmp/sales-d3-baseline.json
echo "baseline_write_exit=$?"
python scripts/d3_sales_eval.py --verify-against /tmp/sales-d3-baseline.json > "$L/R2-B3-replay.log" 2>&1
echo "exit=$?"

echo "=== §3 #4: fresh D3 ==="
python scripts/d3_sales_eval.py > "$L/R2-B4-fresh-d3.log" 2>&1
echo "exit=$?"

echo "=== §4: manual stdio (verbatim) ==="
PYTHONPATH=. .venv/bin/python3 - > "$L/R2-B5-stdio.log" 2>&1 <<'PY'
import json, subprocess
p = subprocess.Popen([".venv/bin/python3", "-m", "axis_mcp.departments.sales_mcp"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    text=True, bufsize=1)
def send(o):
    p.stdin.write(json.dumps(o, separators=(",", ":")) + "\n"); p.stdin.flush()
send({"jsonrpc":"2.0","id":1,"method":"initialize","params":{
      "protocolVersion":"2024-11-05","capabilities":{},
      "clientInfo":{"name":"sales-runbook","version":"1.0"}}})
json.loads(p.stdout.readline())
send({"jsonrpc":"2.0","method":"notifications/initialized"})
send({"jsonrpc":"2.0","id":2,"method":"tools/call",
      "params":{"name":"sales_pipeline_summary","arguments":{}}})
r = json.loads(p.stdout.readline())["result"]
payload = json.loads(r["content"][0]["text"])
print(payload.get("status"), payload.get("deals"), payload.get("error"))
p.stdin.close(); p.wait(timeout=10)
PY
echo "exit=$?"

echo "=== claim 3: hashes before ==="
sha256sum sales/pipeline.json sales/targets.json sales/signals.json > "$L/R2-B6-hashes-before.txt"
echo "exit=$?"

echo "=== claim 3: summary + signals + pre-send(D-missing) ==="
PYTHONPATH=. .venv/bin/python3 "$L/claim3-harness.py" > "$L/R2-B7-claim3-calls.log" 2>&1
echo "exit=$?"

echo "=== claim 3: hashes after ==="
sha256sum sales/pipeline.json sales/targets.json sales/signals.json > "$L/R2-B8-hashes-after.txt"
echo "exit=$?"
diff "$L/R2-B6-hashes-before.txt" "$L/R2-B8-hashes-after.txt"
echo "hash_diff_exit=$?"

echo "=== §6: restore ==="
echo "\$ git status --short (pre-restore)"
git status --short
echo "\$ git checkout -- bus/evidence/2026-11-30/d2-sales bus/evidence/2026-11-30/d3-sales docs/certification/D3-sales-2026-11-30.md"
git checkout -- bus/evidence/2026-11-30/d2-sales bus/evidence/2026-11-30/d3-sales docs/certification/D3-sales-2026-11-30.md
echo "exit=$?"
echo "\$ git status --short (post-restore)"
git status --short
echo "=== done ==="
