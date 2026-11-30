# D1 — CFO MCP (`axis_mcp.departments.cfo_mcp`)

> **Status:** scope + boundary (D1). No implementation claim.
> **Maker:** CEO · **Checker:** independent agent/Owner (≠ maker)
> **Date:** 2026-11-30 · **Queue:** ADR-041 §D5 ข้อ 4 (CFO ก่อน Sales)
> **อ่านคู่กับ:** `profiles/02-cfo/SOUL.md` · `docs/plans/COO-CHARTER-v1.0.md` (ตัวอย่างขอบเขต L2)

## 1. งานคืออะไร

CFO MCP = **แผนกการเงิน (L2)** ที่ตอบคำถามเรื่องเงินด้วย **ตัวเลขจากไฟล์จริง** ไม่ใช่ความเห็น:

- **Budget status** — งบต่อแผนก vs ที่ใช้จริง (รายจ่าย + ค่า LLM)
- **Spend request** — ขอใช้จ่าย → ตรวจงบ → คืน `approve | veto` พร้อมตัวเลขและเหตุผล
- **Runway** — burn rate ต่อเดือน + เงินคงเหลือ → กี่เดือน
- **Subscriptions** — รายการจ่ายซ้ำ/วันครบกำหนด/ตัวที่ซ้ำซ้อน
- **LLM cost** — จาก `bus/system/token-ledger.jsonl` (มีจริง 168 entries)
- **Monthly report** — สรุป + variance

ไม่ใช่: ระบบบัญชี/ภาษี · ตัวโอนเงิน · ผู้อนุมัติขั้นสุดท้าย · ผู้เดาตัวเลข

## 2. ทำไมต้องเป็น MCP (script แทนไม่ได้)

- ทุกแผนกต้อง **ถามก่อนใช้จ่าย** ผ่าน transport เดียว (stdio) และได้คำตอบที่ตรวจย้อนได้
- **Veto ต้องเป็น gate ที่เรียกได้** ไม่ใช่ความเห็นในแชท — และต้องบันทึกว่าใครขอ/ใคร veto/เพราะอะไร
- ตัวเลขต้องมาจากแหล่งเดียว (ไฟล์ + ledger) ไม่ใช่ LLM คำนวณสด

## 3. ปัญหาที่เจอตอนสำรวจ (ต้องแก้ใน D2 ก่อนสร้าง tool)

| ของจริงวันนี้ | สภาพ |
|:--|:--|
| `finance/` | **ไม่มีโฟลเดอร์** แต่ `.opencode/commands/budget.md` สั่งให้ "ตรวจขอบเขตงบใน `finance/`" |
| bus facts `finance.*` / `subscription.*` | **0 แถว** — `subscription_audit` loop อ่านแล้วไม่พบข้อมูล |
| `bus/system/token-ledger.jsonl` | มีจริง **168 entries** (agent, model, tokens, cost, ts) — ใช้ได้ทันที |
| `workers/token_ledger.py` | มี `today_totals`, `read_db_usage` — ใช้ซ้ำได้ ไม่ต้องเขียนใหม่ |
| งบประมาณ/เงินคงเหลือ | ไม่มีที่เก็บ |

> ถ้าสร้าง tool บนข้อมูลว่าง = shell หลอกแบบเดียวกับ CTO ก่อน D2 → **D1 บังคับให้มี data contract ก่อน**

## 4. Data contract (สร้างใน D2)

| ไฟล์ | tracked? | เนื้อหา |
|:--|:--:|:--|
| `finance/budget.json` | ✅ git | `cash_balance_usd`, `departments{dept:{monthly_usd}}`, `llm{daily_usd}`, `currency` |
| `finance/expenses.jsonl` | ❌ gitignored | append-only 1 JSON/บรรทัด: `{id, ts, dept, amount_usd, category, note, trace_id}` |
| `finance/subscriptions.json` | ✅ git | `[{vendor, amount_usd, cycle, next_due, owner, note}]` |
| `bus/system/token-ledger.jsonl` | ❌ runtime | อ่านอย่างเดียว (ค่า LLM) |

**กฎ:** tool ห้ามคำนวณจากค่าที่ไม่มาจาก 4 แหล่งนี้ · ไฟล์หาย → คืน `missing_data` ไม่เดา

## 5. เครื่องมือ (6) + ขอบเขตเขียน

| Tool | ทำอะไร | เขียน |
|:--|:--|:--|
| `cfo_budget_status(dept, period)` | งบ vs ใช้จริง (expenses + LLM) | — |
| `cfo_spend_request(dept, amount_usd, category, reason)` | ตรวจงบ → `approve`/`veto` + ตัวเลข + บันทึกคำขอ | `expenses.jsonl` (เฉพาะเมื่อ approved? ดู §7) |
| `cfo_runway()` | burn/เดือน + cash → เดือน | — |
| `cfo_subscriptions()` | รายการ + due + ตัวซ้ำ | — |
| `cfo_llm_cost(days)` | จาก ledger: calls/tokens/cost/top agents | — |
| `cfo_monthly_report(month)` | สรุป + variance | — |

> **D2 จะเริ่มจาก 3 tools ที่ข้อมูลจริงรองรับ** (`llm_cost`, `subscriptions`, `budget_status`) แล้วค่อยเพิ่ม spend/runway เมื่อมี budget seed

## 6. ขอบเขตสิทธิ (hard stop)

- **ห้าม** โอนเงิน/เรียก payment API/เก็บเลขบัญชีหรือบัตร — ไม่มี credential ใด ๆ ใน MCP นี้
- **ห้าม** อนุมัติแทน Owner/CEO: `veto` เป็นคำแนะนำที่บันทึกได้ แต่การจ่ายจริงเป็นอำนาจ Owner
- **ห้าม** แก้/ลบประวัติ `expenses.jsonl` (append-only) — แก้ผิดให้เพิ่มรายการปรับปรุง
- **ห้าม** อ่าน `.env`/API key เพื่อไปคำนวณบิล
- อ่าน: `finance/**`, `bus/system/token-ledger.jsonl`, `config/departments.json`
- เขียน: `finance/expenses.jsonl` (เฉพาะบันทึกคำขอ/รายจ่ายที่ยืนยันแล้ว) + `finance/reports/*.md`

## 7. ประเด็นที่ต้องตัดสินก่อน D2 (Owner)

| # | คำถาม | ค่าเริ่มต้นที่เสนอ |
|:-:|:--|:--|
| C1 | สกุลเงิน | **USD** (ledger เป็น USD) — แสดง THB เป็น secondary ได้ถ้าขอ |
| C2 | งบเริ่มต้นต่อแผนก | ตั้ง 0 ทั้งหมดก่อน แล้ว Owner เติมจริง (กันตัวเลขปลอม) |
| C3 | `spend_request` ที่ approve แล้วควรเขียน expense ทันทีไหม | **ไม่** — เขียนเมื่อมีคนยืนยันจ่ายจริง (แยก request กับ actual) |
| C4 | cash balance | Owner ใส่เองใน `budget.json` (ไม่ต้องเชื่อมธนาคาร) |

## 8. เส้นชัยของแต่ละด่าน

| ด่าน | เส้นชัย | หลักฐานที่จะแนบ |
|:--|:--|:--|
| D1 | เอกสารนี้ + ขอบเขตตรงกับของจริง | ไฟล์นี้ |
| D2 | harness กับ finance dir ชั่วคราว: budget 100/spent 30 → เหลือ 70 · overspend → veto · ไม่มี budget → `missing_data` · LLM cost จาก ledger จริง · exit 0 | `scripts/verify-cfo.py` + tests |
| D3 | ≥20 เคส: ขอบเขตเงินติดลบ/ศูนย์ · dept ไม่รู้จัก · JSONL เสีย 1 บรรทัด · append-only · currency · เดือนเปลี่ยนปี | `scripts/d3_cfo_eval.py` |
| D4 | runbook + ผู้ตรวจอิสระรันตามได้ | `docs/runbooks/CFO-MCP.md` |

## 9. สิ่งที่ D1 นี้ **ไม่** รับรอง

- ไม่รับรองว่า `finance/` มีข้อมูลจริง — D2 จะสร้างโครง + ค่า 0 และรายงานว่ายังไม่มีงบ
- ไม่ใช่ระบบบัญชี/ภาษี และไม่ให้คำแนะนำการลงทุน
- ไม่แทนที่ `subscription_audit` loop (loop ยังสรุปเชิงบรรยาย; MCP ให้ตัวเลข)
