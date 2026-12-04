# COO MCP — Runbook (D4)

> **เป้าหมาย:** ให้คน/agent อีกคน reproduce COO MCP + handoff contract ได้จาก repo
> โดยไม่ต้องเดา และได้ตัวเลขเดิม: **pytest 24 passed · D2 13/13 · D3 27/27**
> **สถานะ:** D4 = เอกสารนี้ + ผลรันของผู้ตรวจอิสระ (§10)
> **อ่านคู่กับ:** `docs/plans/COO-CHARTER-v1.0.md` · `docs/certification/D1-coo-mcp.md` · `docs/certification/D3-coo-2026-11-30.md`

## 1. Purpose + scope

COO MCP เป็น **Control Layer (L3)** — เจ้าของกฎ handoff, ไม่ถือข้อมูล:

| ชั้น | ใคร | ทำอะไร |
|:--|:--|:--|
| กฎ + ledger | **`busd`** (`central_bus/handoffs.py`) | ตรวจ envelope, เขียนลง channel ผู้รับ, เก็บ ledger, SLA |
| เครื่องมือ | **`axis_mcp.coo`** (stdio) | 7 tools เรียก busd — **ไม่ถือไบต์ artifact** |
| ตัดสินใจ | COO (มนุษย์/agent) | อนุมัติ **โดยข้อยกเว้น** ตาม charter — ไม่ใช่อนุมัติทุกใบ |

**ไม่ทำ:** transport · approve งบ/กฎหมาย/publish/ใบรับรอง · override safety · อ่านไฟล์ดิบแผนกอื่น

## 2. Prerequisites

- Python 3.12 + repo `.venv` · รันจาก **repo root**
- `PYTHONPATH=.` ทุกคำสั่ง
- **ถ้ารันจาก worktree** ที่ไม่มี `.venv`:
  ```bash
  ln -s /data/projects/Lab-solocorp-os2.4/.venv .venv
  ```
- **busd**: harness (D2/D3) เปิด busd ชั่วคราวเอง (DB + bus root ใน `/tmp/opencode`) — **ไม่ต้องมี service รันอยู่**
- ถ้าใช้ MCP ผ่าน client ปกติ ต้องมี busd ที่ `127.0.0.1:8099` (หรือตั้ง `SOLOCORP_BUS_URL`)
- API key: ไม่มีค่า default ในโค้ดแล้ว — busd/COO ใช้ `SOLOCORP_API_KEY` หรือ `SOLOCORP_ADMIN_KEY` ถ้าไม่ตั้ง จะ generate ที่ `<data root>/secret/admin.key` (0600) ให้เอง

## 3. Install / verify (4 commands)

```bash
cd <repo-root>          # repo หรือ worktree root (ไม่ใช่ path ตายตัว)
source .venv/bin/activate && export PYTHONPATH=.

# 1) tests ของ contract + tools
python -m pytest tests/test_coo_mcp.py central_bus/tests/test_handoffs.py -q -p no:cacheprovider --no-cov

# 2) D2 harness — เปิด busd ชั่วคราว + ขับ MCP จริง
python scripts/verify-coo.py

# 3) replay เทียบ baseline ที่ commit ไว้ — "ดึงจาก git" ไม่ใช่ไฟล์ที่เพิ่งเขียน
git show HEAD:bus/evidence/2026-11-30/d3-coo/eval.json > /tmp/coo-d3-baseline.json
python scripts/d3_coo_eval.py --verify-against /tmp/coo-d3-baseline.json

# 4) fresh D3 eval — 27 เคส (เขียนทับ evidence + doc ที่ tracked → restore ตาม §6)
python scripts/d3_coo_eval.py
```

| # | Command | Expected | Exit |
|:-:|:--|:--|:--:|
| 1 | pytest | `24 passed` | 0 |
| 2 | D2 harness | `13/13 checks passed` + `result: PASS` | 0 |
| 3 | replay vs committed baseline | `VERIFY PASSED — 27 cases reproduced` (7 files compared; harness excluded) | 0 |
| 4 | fresh D3 eval | `cases=27 pass=27 fail=0` + `result: PASS` | 0 |

> ⚠️ **ลำดับสำคัญ (บทเรียนจาก CTO D4):** ต้อง replay (ข้อ 3) **ก่อน** fresh eval (ข้อ 4)
> ถ้าสลับกัน ข้อ 3 จะเทียบกับไฟล์ที่ข้อ 4 เพิ่งเขียนทับเอง → drift detector ไม่ทำงาน
> baseline ต้องมาจาก `git show HEAD:…` เท่านั้น

## 4. MCP client (stdio)

wiring แล้วใน `opencode.jsonc` (PR #77) — fragment อ้างอิงสำหรับ client อื่น:

```jsonc
"coo": {
  "type": "local",
  "command": ["<repo>/.venv/bin/python3", "-m", "axis_mcp.coo"],
  "cwd": "<repo>",
  "disabled": false,
  "env": { "SOLOCORP_BUS_URL": "http://127.0.0.1:8099" }
}
```

Manual stdio (ต้อง `initialize` → `notifications/initialized` → `tools/call`):

```bash
PYTHONPATH=. .venv/bin/python3 - <<'PY'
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
payload = json.loads(r["content"][0]["text"])
print(payload.get("contract") or payload.get("error") or payload.get("detail") or payload)
p.stdin.close(); p.wait(timeout=10)
PY
```

ต้องได้ `handoff/1` เมื่อ busd ทันสมัย · ถ้า busd ไม่รัน จะพิมพ์ `bus_unavailable` ·
ถ้า busd เป็นรุ่นเก่า (404) จะพิมพ์ `detail` ของ error — ไม่มีกรณีใดเป็น traceback

## 5. Reading the output

**`coo_dispatch_handoff`** — สำเร็จ: `{"status":"ok","handoff":{...}}` (สถานะของ handoff อยู่ใต้ `handoff`)
**ความล้มเหลว** — `{"status":"error","http_status":422,"error":{"code":"NOT_OPERATIONAL"}}`

| `error.code` | ความหมาย | ทำอะไร |
|:--|:--|:--|
| `NOT_OPERATIONAL` | ปลายทางไม่ใช่แผนก operational | ใช้ 5 แผนก: cto · content-creator · product · legal · coo (ดู `config/departments.json`) |
| `SELF_HANDOFF` | from == to | ใช้ handoff ข้ามแผนกเท่านั้น |
| `MISSING_WORK_ITEM` | ไม่มี work_item | ใส่ชื่องาน |
| `MISSING_PAYLOAD` | ไม่มี artifacts และไม่มี deadline | ใส่ path หรือ deadline |
| `INVALID_ARTIFACTS` | path เป็น absolute / มี `..` / ยาวเกิน | ใช้ path relative ใน repo |
| `ENVELOPE_TOO_LARGE` | เกิน 8 KB | ส่ง **path** ไม่ใช่เนื้อหา |
| `RATE_LIMITED` | เกิน 30/ชม. ต่อผู้ส่ง | รอรอบถัดไป |
| `ALREADY_ACKNOWLEDGED` | ack ซ้ำ (409) | ดูสถานะก่อน ack |
| `INVALID_STATUS` | ack status ไม่ใช่ accepted/rejected/done | แก้ค่า |
| `HANDOFF_NOT_FOUND` | id ไม่มี (404) | ตรวจ id จาก inbox |

**SLA:** handoff ที่ยัง `pending` และ `deadline < now` → `overdue: true` ใน `coo_sla_report`
(ค่าเริ่มต้น 24 ชม. เมื่อไม่มี deadline — ดู policy)

## 6. Troubleshooting (symptom → cause → action)

| อาการ | สาเหตุ | ทำอะไร |
|:--|:--|:--|
| `bus_unavailable` | busd ไม่รัน / URL ผิด | ตั้ง `SOLOCORP_BUS_URL` หรือเปิด busd `:8099` |
| `No such file or directory` ตอน `source .venv/bin/activate` หรือ pytest | รันจาก worktree ที่ไม่มี `.venv` | `ln -s <main>/.venv .venv` (§2) |
| `/v1/handoff` ตอบ **404** ทั้งที่ busd รันอยู่ | busd เป็น process รุ่นเก่า (เริ่มก่อนโค้ดใหม่) | รีสตาร์ท busd ให้โหลด `central_bus/main.py` รุ่นปัจจุบัน |
| `Address already in use` | port ซ้อน (harnessเลือก port เอง) | ปิด process ค้าง หรือรอแล้วรันใหม่ |
| `NOT_OPERATIONAL` ทั้งที่ตั้งใจส่งไป CFO | CFO ยัง planned | ต้องมี MCP + D1–D4 ก่อน (ADR-041) |
| เทสต์ D3 แดงเพราะ template | รัน `d3_coo_eval.py` ทับ doc ที่เซ็นแล้ว | ใช้ §6 restore |
| `pytest 24 passed` ไม่ตรง | มีคนแก้ contract/tool | อย่าเดา — อ่าน diff + รัน D2/D3 ใหม่ |

**คืน worktree ให้สะอาดหลัง replay:**

```bash
git status --short
git checkout -- bus/evidence/2026-11-30/d2-coo bus/evidence/2026-11-30/d3-coo docs/certification/D3-coo-2026-11-30.md
```

> §6 ต้องคืน **ทั้ง D2 และ D3** evidence — เจอตอน pre-check ว่า D2 harness เขียนทับ
> `bus/evidence/2026-11-30/d2-coo/` ด้วย ถ้าคืนแค่ D3 จะเหลือไฟล์สกปรก 2 ไฟล์

(ห้าม commit ไฟล์ replay ทับหลักฐานที่ผู้ตรวจเซ็นแล้ว เว้นแต่ตั้งใจออก evidence ใหม่)

## 7. Adding an operational department (ทำอย่างปลอดภัย)

1. แผนกนั้นต้องมี MCP ของตัวเอง + ผ่าน D1–D4 (ADR-041)
2. ย้ายจาก `planned` → `operational` ใน `config/departments.json`
3. `pytest tests/test_departments_map.py` ต้องผ่าน (planned ที่มี MCP = แดง)
4. รัน D2/D3 ใหม่ — เคส `policy_operational_set` (D2) / `P1` (D3) อ่านชุด operational จาก `config/departments.json` โดยตรง จึงไม่ต้องแก้ expectation เมื่อจำนวนแผนกเปลี่ยน

## 8. Non-goals — สิ่งที่ runbook นี้ **ไม่** รับรอง

- **Ack identity บังคับใช้แล้วเมื่อใช้ dept key** — busd ตรวจ `department_id` + `scope`: ส่งได้เฉพาะจากแผนกตัวเอง, ack ได้เฉพาะผู้รับ, SLA เฉพาะ control/admin (`central_bus/tests/test_handoff_auth.py`). **admin key ยังเป็น superuser โดยเจตนา**
- dispatch **ไม่ idempotent** (ยังไม่มี dedupe key)
- concurrency ไม่ได้ทดสอบ
- COO **wiring แล้ว** (registry + opencode, PR #77) — D4 นี้รับรองการรัน/ตรวจ ไม่ได้แปลว่า per-department key พร้อม
- ไม่ใช่ gate อนุมัติ: งบ (CFO) · กฎหมาย (Legal) · publish · ใบรับรอง D3/D4 · L4/L5 ยังอยู่ที่เจ้าของเดิม

## 9. Replay evidence

| สิ่ง | ที่อยู่ |
|:--|:--|
| D2 (13/13) | `bus/evidence/2026-11-30/d2-coo/` |
| D3 (27 cases) | `bus/evidence/2026-11-30/d3-coo/{eval.json,eval.log,sha256.txt,table.md}` |
| D3 ผู้ตรวจ 2 รอบ | `bus/evidence/2026-11-30/d3-coo/checker-report.md` |
| D4 ผลรันของผู้ตรวจ | `bus/evidence/2026-11-30/d4-coo/` (อยู่ใน commit เดียวกับ runbook นี้) |

## 10. Sign-off (ผู้ตรวจ ≠ ผู้ทำ)

| Field | Value |
|:--|:--|
| Verifier | `Reality Checker` subagent — independent session, 4 rounds |
| Commit ที่ตรวจ | `af01364` (5-department wiring) |
| คำสั่งที่รัน + exit code | pytest `24 passed` (0) · D2 `13/13` (0) · replay vs `git show HEAD` baseline `VERIFY PASSED 27` (0) · fresh D3 `27/27` (0) |
| §5 check | รายชื่อ 5 แผนกตรงกับ `config/departments.json` และ runtime policy |
| Restore | §6 คืนทั้ง D2 + D3 → `git status` ว่าง |
| Rounds | 1 **NEEDS WORK** (§4 crash) · 2 PASS + F7 · 3 ปิด F7 · 4 PASS บน 5 แผนก |
| Post-sign edits | §4/§8 ปรับถ้อยคำ "wiring แล้ว" ตาม PR #77 · §7 ชื่อเคส · §10 metadata — ขั้นตอน/ตัวเลขไม่เปลี่ยน |
| Verdict | **PASS** — `Reality Checker subagent · af01364 · 4/4 commands exit 0 · PASS` |
