# BRIEF — Org × MCP Alignment (v0.1 — implemented by ADR-041)

> **สถานะ:** **Implemented** — Owner อนุมัติ 2026-11-30 → ADR-041 + `config/departments.json` + guard `tests/test_departments_map.py`
> **วันที่:** 2026-11-30 · **ผู้ร่าง:** CEO (เทอโบ) · **ผู้อนุมัติ:** Owner (L5 = โครงสร้างองค์กร)
> **ที่มา:** Owner brief 2026-11-30 — "1 MCP = 1 แผนก" + ลดจำนวนแผนกที่ซ้ำซ้อน + โฟกัสทีละงานจนจบ
> **อ่านคู่กับ:** ADR-037 (C-Suite + AI-Native OS) · ADR-036 (รวม Architect+Engineering+QA → `cto`)

---

## 1. หลักการที่ Owner วางไว้ (ถ้อยคำตั้งต้น)

1. **1 MCP = 1 แผนก** — ขอบเขตแผนกคือ MCP ที่แผนกนั้นเป็นเจ้าของ
2. **ลดจำนวนแผนก** — แผนกที่ทำงานร่วมกัน/เกี่ยวข้องกันถูกยุบรวม (เช่น สายเทคนิค → CTO)
3. **โฟกัสทีละงานจนจบ** — ไม่ข้ามไปงานอื่นก่อนเสร็จ ตามลำดับความสำคัญที่ตกลง
4. **CEO ห้ามว่าง** — ตอนสั่งลูกทีม CEO ต้องมีงานของตัวเองด้วย (ไม่ใช่แค่รอ)

> ข้อ 1 เป็นข้อที่กระทบโครงสร้างมากที่สุด เพราะมันเปลี่ยนนิยามคำว่า "แผนก" ทั้งระบบ

---

## 2. ข้อเท็จจริงปัจจุบัน — แผนกถูกนับ 3 ชั้น ไม่ตรงกัน

| ชั้น | จำนวน | คืออะไร |
|:--|:--:|:--|
| **Profile dirs** (`profiles/*/`) | **21** | เอกสารตัวตน/SOUL + agent roster — ใช้ใน docs, routing, INDEX |
| **MCP servers** (`opencode.jsonc`) | **6** | `central-bus` · `cto` · `content-creator` · `departments` · `axis-status` (+ `stealth-browser` disabled) |
| **Registry modules** (`config/module-registry.json`) | **9** | เพิ่ม `solocorp` (core) · `engineering` · `qa` · `product` · `legal` (7 connected + 2 ไม่ได้อยู่ใน opencode) |
| **แผนกที่มี MCP ของตัวเองจริง** | **4** | CTO · Content · Product · Legal |

**ปัญหา: ตัวเลข 21 / 6 / 9 / 4 ไม่เท่ากัน และไม่มีที่ไหนนิยามว่าเลขไหนคือ "ความจริง"**

---

## 3. ความขัดแย้งที่ต้องแก้ (ตรง ๆ)

| # | เรื่อง | สภาพตอนนี้ | ขัดกับหลักการอย่างไร |
|:-:|:--|:--|:--|
| C1 | **`departments` MCP** (generic) | 1 process ให้บริการ 13 แผนก | 1 MCP = **13 แผนก** — ตรงข้ามกับหลักการ และทำให้ 13 แผนก "ดูมี runtime" โดยไม่มีขอบเขตของตัวเอง |
| C2 | **`engineering` + `qa` MCP** | ยัง enabled ใน registry แต่ instruction ในตัวมันเองเขียนว่า DEPRECATED → forward ไป CTO | แผนกที่ถูกยุบแล้วยังมี MCP = นับซ้ำ (ADR-036 บอกให้เก็บจน CTO เขียว — CTO เขียว+D4 แล้ว) |
| C3 | **profile dirs ที่ถูกยุบ** | `05-architect` · `07-engineering` · `10-qa` ยังมีโฟลเดอร์และ agent เต็ม | ในเอกสารยังนับเป็น "แผนก" ทั้งที่วันนี้เป็น **function ภายใต้ CTO** |
| C4 | **`04-orchestrator`** | profile เต็ม แต่ไม่มี MCP | เป็น function ของ OS (ADR-037) ไม่ใช่แผนก — ต้องจัดประเภทให้ชัด |
| C5 | **`01-ceo`** | profile + `solocorp` core MCP | CEO ไม่ใช่ "แผนก" — เป็นชั้นควบคุม (ควรแยกจากตารางแผนก) |

---

## 4. ข้อเสนอ: นิยามใหม่ที่ทำให้ตัวเลขตรงกัน

> **"แผนก" = หน่วยที่มี MCP ของตัวเอง + มีเจ้าของ (Head) + มีช่องทางข้อมูล (Bus) + ผ่านบันได D1–D4**
> Profile ที่ไม่มี MCP = **planned / function** ไม่ใช่แผนกที่ปฏิบัติการได้

ผลลัพธ์ทันที: ตัวเลขจะกลายเป็น **4 แผนกที่ปฏิบัติการได้ + 3 ชั้นสนับสนุน** แทนที่จะเป็น 21

### 4.1 แผนกที่ปฏิบัติการได้ (Operational)

| แผนก | MCP | ครอบ function อะไร | สถานะรับรอง |
|:--|:--|:--|:--|
| **CTO** | `cto` | Architect · Engineering · QA | **D1–D4 ✅** (30 พ.ย. 2569) |
| **Content** | `content-creator` | Content · Sound Designer (ภายใน) | D1–D3 ✅ |
| **Product** | `product` | Roadmap · PRD | D1–D3 ✅ |
| **Legal** | `legal` | Compliance · Contracts | D1–D3 ✅ |

### 4.2 ชั้นสนับสนุน (ไม่ใช่แผนก)

| ชั้น | อะไร | เหตุผล |
|:--|:--|:--|
| **Control** | CEO (`01-ceo`) | ชั้นตัดสินใจ ไม่ผลิตงาน |
| **OS services** | `solocorp` core · `central-bus` · `axis-status` | โครงสร้างพื้นฐาน ไม่มี domain งาน |
| **Functions** | `04-orchestrator` · `05-architect` · `07-engineering` · `10-qa` | งานที่ CTO/OS ดูดเข้าไปแล้ว (ADR-036/037) |

### 4.3 แผนกที่ยัง "planned" (ยังไม่มี MCP = ยังไม่นับ)

`COO` · `CFO` · `CMO` · `Design` · `Sales` · `Support` · `Web3` · `NetEng` · `CyberSec` · `Psychology` · `R&D Lab`

> ทั้ง 11 มี SOUL + agent roster ครบ แต่ยัง **ไม่มีขอบเขต MCP** → ตามนิยามใหม่ = ยังไม่ปฏิบัติการ
> `departments` MCP ใช้ได้เฉพาะ **อ่านสถานะ** ของกลุ่มนี้ ไม่ใช่ runtime ของแผนก

---

## 5. สิ่งที่ต้องตัดสิน (L5 — Owner เท่านั้น)

| # | คำถาม | ตัวเลือก | ข้อแนะนำ |
|:-:|:--|:--|:--|
| **D1** | นิยามแผนก = "มี MCP ของตัวเอง" ไหม? | A) ใช่ (นิยาม §4) · B) ไม่ใช่ (profile ก็นับ) | **A** — ทำให้ตัวเลขตรงและตรวจได้ |
| **D2** | `departments` MCP (13 แผนกใน 1 process) ทำอย่างไร? | A) ยุบทันที · B) เก็บเป็น **read-only org directory** มีวันหมดอายุ · C) แยกเป็น MCP ต่อแผนก (13 process) | **B** — ใช้ดูสถานะ planned ได้ แต่ห้ามนับเป็น runtime ของแผนก; C แพงเกิน (13×~60MB) |
| **D3** | `engineering` + `qa` MCP (deprecated) | A) ปิด/ลบออกจาก registry ทันที · B) เก็บต่ออีก 1 release | **A** — CTO ปิด D4 แล้ว ตามเงื่อนไข ADR-036 |
| **D4** | ลำดับแผนกที่จะสร้าง MCP ต่อไป (ทีละตัวจนจบ) | ดู §6 | **COO ก่อน** |

---

## 6. ลำดับงานที่เสนอ (โฟกัสทีละงานจนจบ — ห้ามข้าม)

| ลำดับ | งาน | นิยาม "เสร็จ" | เหตุผล |
|:--:|:--|:--|:--|
| **1** | **ล็อกข้อตกลงนี้เป็น ADR** | ADR merged + registry/STATUS แก้ตาม + ไม่มีตัวเลขขัดกัน | ทุกงานที่เหลืออ้างนิยามนี้ |
| **2** | **COO MCP** (`axis_mcp.coo`) | D1–D4 ครบ · tools: queue triage / daily digest / escalation · ผ่านผู้ตรวจอิสระ | COO คือคนที่กัน Owner ออกจาก L1–L3 — leverage สูงสุดต่อเวลาคุณ |
| **3** | **เก็บกวาดขอบเขต** | ปิด `engineering`/`qa` + ติดป้าย `departments` ว่า directory + อัปเดต INDEX/STATUS ให้ตรง | ปิด C1–C3 ให้ตัวเลขนิ่ง |
| **4** | แผนกถัดไป (CFO หรือ Sales) | D1–D4 | เลือกตามรายได้/ความเสี่ยงตอนนั้น |

> กติกา: ลำดับ 2–4 ห้ามเริ่มก่อนลำดับก่อนหน้าปิดครบ (รวมผู้ตรวจเซ็น)

---

## 7. สิ่งที่จะเปลี่ยนทันทีหลัง D1–D4 อนุมัติ

1. `profiles/INDEX.md` — แยกชัด: Operational / Support layer / Planned
2. `docs/STATUS.md` — เลิกนับ "21 แผนก" เป็นความจริง; รายงานเป็น "4 operational + 11 planned"
3. `config/module-registry.json` — ถอด `engineering`/`qa`; ทำ `departments` เป็น read-only directory (ถ้าเลือก B)
4. `decisions/ADR-041` — บันทึกนิยาม "1 MCP = 1 แผนก" + ผลการยุบรวม
5. `brain/NEXT.md` — คิวงานตาม §6

---

## 8. สิ่งที่ผมยังไม่รู้ (ต้องได้จากคุณ)

1. **โน้ตในสมุดของคุณ** — ผมจะเทียบกับข้อเท็จจริงใน §2 และปรับ brief ให้ตรงของจริง (คุณคือ source of truth)
2. **เจตนาของการยุบรวม**: ยุบเพราะ "คนละงานแต่ใช้ข้อมูลร่วม" หรือ "ลด cognitive load ของ Owner" — สองเหตุผลนี้ให้คำตอบต่างกันว่าแผนกไหนควรเกิดก่อน
3. **แผนกที่คุณถือว่าตายแล้ว** (ไม่ต้องมี MCP) — ถ้ามี บอกได้เลย ผมจะตัดออกจาก §4.3
