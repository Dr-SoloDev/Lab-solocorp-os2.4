# DESIGN — COO × Central Bus (v0.1 DRAFT)

> **คำถามจาก Owner (2026-11-30):** "COO คือ orchestrator ที่คุม Central Bus — ชั้นส่งและรับข้อมูล
> ม้าที่ส่งสารสำคัญ … แต่ Central Bus ไว้ข้างนอกลอย ๆ เหมือนยืนแก้ผ้า ควรทำยังไงดี"
> **สถานะ:** DRAFT — ต้องให้ Owner เคาะ 2 ข้อก่อนเริ่ม COO D1

---

## 1. วินิจฉัย: บัสไม่ได้ "แก้ผ้า" เพราะอยู่ข้างนอก — แต่เพราะ**ไม่มีสัญญาและไม่มีเจ้าของ**

ข้อเท็จจริงจากโค้ดวันนี้:

| ของจริง | สภาพ |
|:--|:--|
| `axis_mcp/bus_mcp.py` | 3 tools: `submit_to_bus` · `fetch_from_bus` · `list_department_bus` — รับ `dept` เป็น parameter อะไรก็ได้ |
| สิทธิ์ | ไม่มี authz ต่อช่อง — ใครมี MCP นี้ก็อ่าน/เขียนช่องใครก็ได้ |
| ข้อมูลวิ่งผ่าน | ไม่มี sender/receiver, ไม่มี ack, ไม่มี deadline, ไม่มี SLA, ไม่มี escalation |
| ช่องที่มีจริง | `central_bus/content/` ช่องเดียว — แผนกอื่นยังไม่มี mailbox |
| ที่มาของความรู้สึก "โช้ไส้" | มันเป็น **ที่เก็บไฟล์** ไม่ใช่ **ไปรษณีย์** — ไม่รู้ว่าใครส่งถึงใคร ถึงหรือยัง ตกหล่นที่ไหน |

> สรุป: ปัญหาไม่ใช่ *ตำแหน่ง* ของบัส แต่คือ **ขาดชั้นนโยบาย (policy layer) ที่ให้ความหมายกับการส่ง**
> และขาดเจ้าของที่รับผิดชอบกฎนั้น

---

## 2. ตัวเลือก 3 ทาง

| | ทาง | ข้อดี | ข้อเสีย | คำตัดสิน |
|:-:|:--|:--|:--|:--:|
| **A** | **กลืนบัสเข้า COO** (COO MCP = bus MCP) | เข้าใจง่าย "COO คุมบัส" จริง ๆ | ① แผนกอื่นต้องพึ่ง COO เพื่อย้ายข้อมูล → ผิด PRD §6.1 (dept MCP ต้อง standalone) ② busd เป็น service อายุยาว แต่ COO เป็น process ต่อ session — คนละ lifecycle ③ COO กลายเป็น single point of failure / คอขวด ที่ ADR-002/037 ตั้งใจหลีกเลี่ยง (80% direct handoff) | ❌ |
| **B** | **COO เป็นไปรษณีย์บนบัส** (bus คงเป็น platform) | แยก transport ออกจาก policy ชัด · แผนกยัง standalone · ไม่สร้างคอขวด | ต้องออกแบบ envelope + ledger + ack/SLA | ✅ **แนะนำ** |
| **C** | **เขียนเอกสารอย่างเดียว** | ถูกที่สุด | รูรั่วยังอยู่ — "แก้ผ้าแต่ใส่เนคไท" | ⚠️ |

### ทำไม B ไม่ใช่การหลบปัญหา

B ตอบคำถาม "ใครคุมบัส" แบบแยกสองชั้นให้ชัด:

- **ท่อ (pipes)** = `busd` + `bus_store` → ความทนทาน, storage, queue, facts, AAR — **ไม่มีนโยบายธุรกิจ**
- **กฎ (rules)** = `coo` MCP → ใครส่งถึงใครได้, envelope หน้าตาอย่างไร, ack, SLA, escalation, digest
- **ตู้จดหมายของตัวเอง (mailbox)** = แผนกเขียน/อ่านช่องตัวเองได้ตรง ๆ (Data Layer) — ไม่ต้องผ่าน COO

> "COO คุมบัส" = **คุมกฎและคิว ไม่ใช่คุมสาย** — เหมือนหัวหน้าไปรษณีย์ที่ไม่ได้แบกจดหมายเอง
> แต่เป็นคนกำหนดว่าจดหมายต้องมีที่อยู่ มีผู้รับเซ็นรับ และมีระบบตามจดหมายที่ไม่มีใครรับ

---

## 3. สถาปัตยกรรม B (3 ผิว / 3 ผู้ใช้)

| ผิว | ใครใช้ | เห็นอะไร |
|:--|:--|:--|
| `bus_mcp` (raw) | **admin/infra เท่านั้น** (CEO tooling, ops script) | ทุกช่อง — ต้องมี warning ว่าเป็น admin surface |
| **mailbox tools** (มีอยู่แล้วใน `departments` MCP) | แต่ละแผนก | เฉพาะช่องของตัวเอง (`department_bus_*`) |
| `coo` MCP (ใหม่) | Head ทุกแผนก + CEO | handoff/inbox/ack/SLA/escalate/digest — **ไม่เห็นไฟล์ดิบของคนอื่น** |

**หลัก:** แผนกไม่ควรถือ `bus_mcp` อีกต่อไป — เหมือนไม่ให้พนักงานถือ master key ของตู้ไปรษณีย์ทั้งอาคาร

---

## 4. สัญญา Handoff (Control Layer)

```json
{
  "handoff_id": "ho-<uuid>",
  "from": "cto",
  "to": "product",
  "work_item": "PRD-2026-042",
  "status": "pending|accepted|rejected|done|expired",
  "artifacts": ["central_bus/cto/..."],
  "priority": "P0|P1|P2|P3",
  "deadline": "2026-12-01T09:00:00Z",
  "trace_id": "…",
  "created_at": "…",
  "acked_at": null
}
```

**กฎที่ COO บังคับ (และเป็นเหตุผลว่าทำไมต้องมี COO):**

1. `from` / `to` ต้องเป็นแผนก **operational** ใน `config/departments.json` (ไม่ใช่ planned/function)
2. ห้าม self-handoff (`from == to`)
3. ต้องมี `work_item` + `artifacts` อย่างน้อย 1 หรือ `deadline`
4. เขียนลง **ช่องของผู้รับ** (`central_bus/<to>/handoff-<id>.json`) + **ledger ของ COO** (1 แถว/handoff)
5. ผู้รับต้อง `ack` ภายใน SLA (ค่าเริ่มต้น **24 ชม.**) — เกิน → COO สร้าง escalation ถึง CEO
6. ทุก action ของ COO ถูกบันทึก audit (ใคร/เมื่อไร/อะไร/trace)

---

## 5. COO MCP — ขอบเขต D1 (ยังไม่ลงมือจน Owner เคาะ)

| Tool | ทำอะไร | เขียนอะไร |
|:--|:--|:--|
| `coo_daily_digest()` | สรุปงานรายวัน: queue, handoff ค้าง, SLA ใกล้ครบ, dead letter | — (read-only) |
| `coo_dispatch_handoff(...)` | ตรวจ envelope + เขียนลงช่องผู้รับ + ledger | ช่องผู้รับ + ledger |
| `coo_inbox(dept)` | รายการ handoff ที่ถึงแผนกนั้น (เฉพาะที่ COO รู้) | — |
| `coo_ack(handoff_id, status)` | ผู้รับตอบรับ/ปฏิเสธ/ปิดงาน | ledger |
| `coo_sla_report()` | อายุของ handoff ที่ยังไม่ ack + เรียงตามความเสี่ยง | — |
| `coo_escalate(handoff_id, reason)` | ยกระดับถึง CEO (บันทึก + แจ้ง) | ledger + CEO inbox |
| `coo_bus_policy()` | แสดงกฎที่บังคับอยู่ (ใครส่งถึงใครได้/SLA) | — |

**Non-goals:** ไม่ใช่ transport · ไม่ approve งาน · ไม่อ่านไฟล์ดิบของแผนกอื่น · ไม่แทนที่ busd

---

## 6. ต้องเคาะ 2 ข้อก่อนเริ่ม

| # | คำถาม | ข้อแนะนำ |
|:-:|:--|:--|
| **B1** | เลือกทาง A / B / C | **B** — COO เป็นไปรษณีย์บนบัส |
| **B2** | Owner บอกว่า "COO คือ orchestrator" — ให้ `04-orchestrator` (พี่วุฒิ) เป็น **function ใต้ COO** และย้ายออกจาก OS layer ไหม? | **ใช่** — ยุบรวมเหมือน CTO (ADR-041) แล้วอัปเดต `config/departments.json` |

---

## 7. สิ่งที่จะเกิดขึ้นถ้าเลือก B

1. `config/departments.json` — COO ได้ `function_profiles: ["04-orchestrator"]`
2. `axis_mcp/coo.py` (หรือ `axis_mcp/departments/coo_mcp.py`) — 7 tools ข้างบน + policy จาก departments.json
3. `bus_mcp` — ติดป้าย **admin surface** + เตือนใน description; ไม่ผูกกับ agent แผนก
4. ledger — ตาราง `handoffs` ใน `central_bus/coo.db` (หรือ JSONL ก่อน) + audit
5. เทสต์: envelope validation (planned dept → reject, self → reject, missing work_item → reject), ack/SLA, escalation
6. เอกสาร: ADR-042 "COO as postmaster" + runbook

> **ข้อควรระวัง:** ถ้าเลือก B แต่ยังให้แผนกถือ `bus_mcp` อยู่ = ใส่เสื้อให้บัสแต่ยังไม่ติดกระดุม
> การ "ให้บัสมีเสื้อผ้า" จบได้ก็ต่อเมื่อ **ใครถือ master key** ถูกจำกัดจริง
