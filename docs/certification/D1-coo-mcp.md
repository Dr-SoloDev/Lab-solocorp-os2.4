# D1 — COO MCP (`axis_mcp.coo` / `axis_mcp.departments.coo_mcp`)

> **Status:** scope + boundary (D1). No implementation claim.
> **Maker:** CEO · **Checker:** independent agent/Owner (≠ maker)
> **Date:** 2026-11-30 · **Decisions:** B1b (busd enforces) · B2 (orchestrator is a COO function)
> **อ่านคู่กับ:** `docs/plans/COO-BUS-DESIGN-v0.1.md` §8–§9 · ADR-041 · ADR-002 (Two-Tier)

## 1. งานคืออะไร

COO MCP คือ **Control Layer ที่ระดับ L3** — ไม่ผลิตงาน แต่ทำให้งานเดิน:

- **Daily ops:** สรุปคิว/งานค้าง/งานเกิน SLA ให้ CEO ดูบรรทัดเดียว
- **Handoff governance:** ตรวจ envelope (from/to/work_item/artifacts/deadline) แล้วให้ `busd` บังคับกฎและส่งของ
- **Evidence gate:** อนุมัติงาน L1–L3 ได้ **เมื่อมีหลักฐาน** (maker ≠ checker) — ไม่มีหลักฐาน = ตีกลับ
- **Escalation:** งานเกิน SLA / ชนกฎ = ยกระดับถึง CEO พร้อมเหตุผล

ไม่ใช่: transport · code generator · ผู้อนุมัติงบ/กฎหมาย/การเผยแพร่ · ผู้ออกใบรับรอง

## 2. ทำไมต้องเป็น MCP (script แทนไม่ได้)

- ต้องเป็น **เครื่องมือที่ทุก Head เรียกได้** ผ่าน transport เดียว (stdio) ไม่ใช่ shell script ที่ใครก็รัน
- ต้องมี **audit trail ต่อ handoff** (ใครส่ง ถึงใคร เมื่อไร ack หรือยัง) — ตรวจย้อนหลังได้
- ต้อง **ปฏิเสธได้ตามนโยบาย**: ส่งข้ามแผนกที่ไม่มีสิทธิ์, self-handoff, envelope ใหญ่เกิน, แผนก planned

## 3. ตัวไหน + เครื่องมืออะไร

| Tool | ทำอะไร | เขียน |
|:--|:--|:--|
| `coo_daily_digest()` | queue + handoff ค้าง + เกิน SLA + dead letter | — |
| `coo_dispatch_handoff(...)` | ตรวจ envelope → เรียก `busd POST /v1/handoff` | ledger (ผ่าน busd) |
| `coo_inbox(dept)` | handoff ที่ถึงแผนก (จาก ledger) | — |
| `coo_ack(handoff_id, status)` | ผู้รับตอบรับ/ปฏิเสธ/ปิด | ledger |
| `coo_sla_report()` | อายุงานที่ยังไม่ ack เรียงตามความเสี่ยง | — |
| `coo_escalate(handoff_id, reason)` | ยกระดับถึง CEO | ledger + CEO alert |
| `coo_bus_policy()` | กฎที่บังคับอยู่ (แผนกไหนส่งถึงไหนได้, SLA) | — |

**สถาปัตยกรรม:** กฎและ ledger อยู่ที่ `busd` (B1b) — COO เป็นเจ้าของกฎ/ผู้เฝ้า ไม่ใช่ผู้แบกของ
ถ้า COO process ล่ม handoff ยังวิ่ง; digest/SLA หยุดชั่วคราว (ยอมรับได้)

## 4. ขอบเขตสิทธิ (hard stop)

**อ่าน:** queue/facts/handoff ledger ของ busd · `config/departments.json` · status summary
**เขียน:** handoff ledger + escalation + ack (ผ่าน busd) — เท่านั้น
**ห้าม:**
- เขียน/ลบไฟล์ในช่องแผนก หรือ artifact ใด ๆ (Data Layer เป็นของแผนก)
- อนุมัติ: งบ (CFO veto) · กฎหมาย (Legal + human review) · publish (human approval gate) · ใบรับรอง D3/D4 (checker) · L4/L5
- override QA FAIL / security BLOCKED / mirror check
- ถือ `bus_mcp` แบบ raw (นั่นคือ admin surface)

## 5. เส้นชัยของแต่ละด่าน

| ด่าน | เส้นชัย | หลักฐานที่จะแนบ |
|:--|:--|:--|
| D1 | เอกสารนี้ + ขอบเขตตรงกับโค้ด | ไฟล์นี้ |
| D2 | harness เรียก tool จริง + `busd /v1/handoff` ทำงาน + exit 0 | `scripts/verify-coo.py` + tests |
| D3 | ≥20 เคส: validation (planned/self/missing), ack/SLA/expire, escalate, COO-down behaviour | `scripts/d3_coo_eval.py` + evidence |
| D4 | runbook + ผู้ตรวจอิสระรันตามได้ | `docs/runbooks/COO-MCP.md` |

## 6. สิ่งที่ D1 นี้ **ไม่** รับรอง

- ไม่อ้างว่า orchestration ทั้งหมดอยู่ใน COO — กลไกยังกระจาย (busd routing · loop_runner · pipeline_executor)
- ไม่รับรองว่า COO อนุมัติงานได้ทุกชนิด — เฉพาะ L1–L3 ที่มีหลักฐาน ตาม §4
- ไม่ได้แก้ `busd` ในดีไซน์นี้ — endpoint/`handoffs` table เป็นงาน D2
