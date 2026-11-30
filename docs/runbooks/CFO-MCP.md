# CFO MCP — Runbook (D4)

> **เป้าหมาย:** ให้คน/agent อีกคน reproduce CFO MCP ได้จาก repo และได้ตัวเลขเดิม:
> **pytest 15 passed · D2 12/12 · D3 25/25**
> **สถานะ:** D4 = เอกสารนี้ + ผลรันของผู้ตรวจอิสระ (§10)
> **อ่านคู่กับ:** `docs/certification/D1-cfo-mcp.md` · `docs/certification/D3-cfo-2026-11-30.md` · `finance/README.md`

## 1. Purpose + scope

CFO MCP (มีตู๋) ตอบคำถามเงินจาก **ไฟล์จริง** ตาม data contract:

| Tool | ทำอะไร | เขียน |
|:--|:--|:--|
| `cfo_budget_status` | งบต่อแผนก vs ที่ใช้จริง (รายจ่าย + LLM) | — |
| `cfo_spend_request` | ตรวจคำขอ → `approve`/`veto` พร้อมตัวเลข | **ไม่เขียน** (คำแนะนำ) |
| `cfo_llm_cost` | ค่า LLM จาก token ledger | — |
| `cfo_subscriptions` | รายจ่ายซ้ำ (normalize yearly) + ตัวซ้ำ | — |
| `cfo_runway` | burn/เดือน + cash → เดือน | — |
| `cfo_monthly_report` | สรุปเดือน + variance | — |

**ไม่ทำ:** โอนเงิน · เก็บ credential · แก้ประวัติ expenses · แปลงสกุลเงิน · อนุมัติแทน Owner

## 2. Prerequisites

- Python 3.12 + repo `.venv` · รันจาก **repo root** · `PYTHONPATH=.` ทุกคำสั่ง
- **ถ้ารันจาก worktree** ที่ไม่มี `.venv`: `ln -s /data/projects/Lab-solocorp-os2.4/.venv .venv`
- **ไม่ต้องมี service ใด ๆ** — CFO อ่านไฟล์เท่านั้น (ไม่ต้องเปิด busd)
- ข้อมูล: `finance/budget.json` · `finance/subscriptions.json` (tracked) · `finance/expenses.jsonl` (ไม่บังคับ) · token ledger
  — ledger อยู่ใน `bus/system/` ซึ่ง gitignored: worktree สดจะไม่มี และ tool จะคืน `missing_data` ตามสัญญา (ไม่ใช่ crash)
- `SOLOCORP_FINANCE_NOW` เป็น **test knob** ของ harness — **ห้ามตั้งใน production**

## 3. Install / verify (4 commands)

```bash
cd <repo-root>
source .venv/bin/activate && export PYTHONPATH=.

# 1) unit tests
python -m pytest tests/test_cfo_mcp.py -q -p no:cacheprovider --no-cov

# 2) D2 harness — temp finance dir + ledger, ขับ MCP จริง
python scripts/verify-cfo.py

# 3) replay เทียบ baseline ที่ commit ไว้ — ดึงจาก git ก่อน
git show HEAD:bus/evidence/2026-11-30/d3-cfo/eval.json > /tmp/cfo-d3-baseline.json
python scripts/d3_cfo_eval.py --verify-against /tmp/cfo-d3-baseline.json

# 4) fresh D3 — 25 เคส (เขียนทับ evidence + doc ที่ tracked → restore §6)
python scripts/d3_cfo_eval.py
```

| # | Command | Expected | Exit |
|:-:|:--|:--|:--:|
| 1 | pytest | `15 passed` | 0 |
| 2 | D2 harness | `12/12 checks passed` + `result: PASS` | 0 |
| 3 | replay vs committed baseline | `VERIFY PASSED — 25 cases reproduced` (7 files compared; harness excluded) | 0 |
| 4 | fresh D3 | `cases=25 pass=25 fail=0` + `result: PASS` | 0 |

> ⚠️ **ลำดับสำคัญ:** replay (ข้อ 3) **ก่อน** fresh eval (ข้อ 4) — ถ้าสลับกันจะเทียบกับไฟล์ที่เพิ่งเขียนทับเอง
> baseline ต้องมาจาก `git show HEAD:…` เท่านั้น

## 4. MCP client (stdio)

ยังไม่ wiring ใน `opencode.jsonc` (จะทำหลัง D4 ผ่าน) — fragment สำหรับ client:

```jsonc
"cfo": {
  "type": "local",
  "command": ["<repo>/.venv/bin/python3", "-m", "axis_mcp.departments.cfo_mcp"],
  "cwd": "<repo>",
  "disabled": false
}
```

Manual stdio (initialize → initialized → tools/call):

```bash
PYTHONPATH=. .venv/bin/python3 - <<'PY'
import json, subprocess
p = subprocess.Popen([".venv/bin/python3", "-m", "axis_mcp.departments.cfo_mcp"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    text=True, bufsize=1)
def send(o):
    p.stdin.write(json.dumps(o, separators=(",", ":")) + "\n"); p.stdin.flush()
send({"jsonrpc":"2.0","id":1,"method":"initialize","params":{
      "protocolVersion":"2024-11-05","capabilities":{},
      "clientInfo":{"name":"cfo-runbook","version":"1.0"}}})
json.loads(p.stdout.readline())
send({"jsonrpc":"2.0","method":"notifications/initialized"})
send({"jsonrpc":"2.0","id":2,"method":"tools/call",
      "params":{"name":"cfo_llm_cost","arguments":{"days":30}}})
r = json.loads(p.stdout.readline())["result"]
payload = json.loads(r["content"][0]["text"])
print(payload.get("status"), payload.get("total_cost_usd"), payload.get("error"))
p.stdin.close(); p.wait(timeout=10)
PY
```

ต้องได้ `ok <cost> None` (หรือ `error missing_data` ถ้า ledger ยังไม่มี — ถูกต้อง ไม่ใช่ crash)

## 5. Reading the output

| `error` | ความหมาย | ทำอะไร |
|:--|:--|:--|
| `missing_data` | ไฟล์ใน contract ไม่มี | สร้าง/ตรวจ `finance/budget.json` หรือ `subscriptions.json` |
| `invalid_data` | ไฟล์เสีย/ไม่ใช่ object/list | แก้ JSON ให้ถูก |
| `unknown_department` | ไม่อยู่ใน operational ของ `config/departments.json` | ใช้ 5 แผนก operational |
| `not_in_budget` | แผนกไม่มีงบใน `budget.json` | เพิ่มงบหรือยอมรับว่าไม่มี |
| `invalid_amount` | ≤ 0 หรือไม่ใช่ตัวเลข | แก้จำนวน |
| `missing_category` | ไม่ระบุหมวด | ใส่ category |

`cfo_spend_request` สำเร็จ: `decision=approve|veto` + `remaining_before_usd/after_usd` + `veto_reason` (`budget_exceeded` / `no_budget_allocated`)
**ไม่มีการเขียน expense** — `recorded: false` เสมอ

## 6. Troubleshooting (symptom → cause → action)

| อาการ | สาเหตุ | ทำอะไร |
|:--|:--|:--|
| `missing_data` ทั้งที่ไฟล์อยู่ | ชี้ `SOLOCORP_FINANCE_DIR` ผิด (worktree/harness) | ตรวจ env หรือใช้ repo root |
| `invalid_data` หลังแก้มือ | JSON มี comma เกิน/quote หาย | `python -m json.tool finance/budget.json` |
| runway เป็น `insufficient_data` | cash = 0 หรือ burn = 0 | ใส่ `cash_balance_usd` + บันทึกรายจ่ายจริง |
| spend ถูก veto ทั้งที่งบเหลือ | งบเป็น 0 หรือ request เกิน remaining | ดู `budget_usd/remaining_before_usd` ในผลลัพธ์ |
| D3 ตัวเลขเปลี่ยนข้ามวัน | ปกติไม่ควรเกิด (harness pin clock) — ถ้าเกิดแปลว่า env pin หลุด | ตรวจ `SOLOCORP_FINANCE_NOW` ใน harness |
| `No such file or directory` ตอน source | worktree ไม่มี `.venv` | `ln -s <main>/.venv .venv` (§2) |

**คืน worktree หลัง replay:**

```bash
git status --short
git checkout -- bus/evidence/2026-11-30/d2-cfo bus/evidence/2026-11-30/d3-cfo docs/certification/D3-cfo-2026-11-30.md
```

## 7. Adding money data (ทำอย่างปลอดภัย)

1. **งบ:** แก้ `finance/budget.json` → `departments.<id>.monthly_usd` (Owner เท่านั้น)
2. **รายจ่ายจริง:** append 1 บรรทัดใน `finance/expenses.jsonl` — ห้ามแก้/ลบของเก่า; แก้ผิดให้เพิ่มบรรทัดปรับปรุง
3. **subscriptions:** เพิ่มใน `finance/subscriptions.json` (`cycle`: monthly/yearly)
4. รัน `pytest tests/test_cfo_mcp.py` + `scripts/verify-cfo.py` — ต้องผ่าน

## 8. Non-goals — สิ่งที่ runbook นี้ **ไม่** รับรอง

- **ไม่มีการโอนเงิน/เชื่อม payment** — ทั้งหมดเป็นคำแนะนำ; Owner จ่ายเอง
  ตัวอย่าง: `cfo_spend_request(dept="legal", amount_usd=10, category="api")` → `veto` / `no_budget_allocated`, `recorded=false`
- **USD เท่านั้น** — ยังไม่แปลง THB
- **spend request ไม่บันทึกจ่าย** (Owner decision C3)
- concurrency ไม่ได้ทดสอบ
- CFO **ยังไม่ wiring** registry/opencode (D4 รับรองการรัน/ตรวจเท่านั้น)
- ไม่ใช่ที่ปรึกษาภาษี/กฎหมาย/การลงทุน

## 9. Replay evidence

| สิ่ง | ที่อยู่ |
|:--|:--|
| D2 (12/12) | `bus/evidence/2026-11-30/d2-cfo/` |
| D3 (25 cases) | `bus/evidence/2026-11-30/d3-cfo/{eval.json,eval.log,sha256.txt,table.md}` |
| D3 ผู้ตรวจ 3 รอบ | `bus/evidence/2026-11-30/d3-cfo/checker-report.md` |
| D4 ผลรันของผู้ตรวจ | `bus/evidence/2026-11-30/d4-cfo/` (เพิ่มพร้อม commit ที่เซ็นกำกับ ไม่ใช่ commit ของ runbook) |

## 10. Sign-off (ผู้ตรวจ ≠ ผู้ทำ)

| Field | Value |
|:--|:--|
| Verifier | `Reality Checker` subagent — independent session, 2 rounds |
| Commit ที่ตรวจ | `40dc492` (runbook rev2) |
| คำสั่งที่รัน + exit code | pytest `15 passed` (0) · D2 `12/12` (0) · replay vs `git show HEAD` baseline `VERIFY PASSED 25` (0) · fresh D3 `25/25` (0) |
| §4 snippet | `error None missing_data` (worktree สดไม่มี ledger) — ไม่มี traceback · handshake `cfo 1.28.1` |
| §8 check | `legal` → veto / `no_budget_allocated` / `recorded=false` · finance hashes 3/3 ไม่เปลี่ยน |
| Restore | §6 → `git status` ว่าง |
| Findings | รอบ 1 PASS + F1 (อ้าง evidence ที่ยังไม่มี) + F2 (`.venv` symlink ไม่ถูก ignore) · รอบ 2 ปิดทั้งคู่ + ยืนยัน 4/4 exit 0 |
| Verdict | `Reality Checker subagent · 40dc492 · 4/4 commands exit 0 · PASS` |
