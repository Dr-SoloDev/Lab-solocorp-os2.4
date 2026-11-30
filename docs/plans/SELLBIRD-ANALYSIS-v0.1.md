# Sellbird (formerly Harvey) — analysis v0.1

> **วันที่:** 2026-11-30 · **ผู้วิเคราะห์:** CEO · **สถานะ:** ข้อเสนอ — ยังไม่มีการนำโค้ดมาใช้
> **Repo:** https://github.com/ethanplusai/sellbird · **ใช้ร่วมกับ:** Sales MCP D1/D2 (`docs/certification/D1-sales-mcp.md`)

## 0. สรุปสั้น (อ่านบรรทัดเดียว)

**Sellbird = ตัวอย่างสถาปัตยกรรม outreach ที่ดีมากสำหรับ "อ่านแบบ" — แต่โค้ดปัจจุบันเป็น AGPL-3.0 ไม่ใช่ MIT**
→ ใช้เป็น **แรงบันดาลใจ/แม่แบบแนวคิด** ได้ · **ห้าม copy code เข้า AXIS** · ถ้าจะใช้จริงให้รันเป็นเครื่องมือแยก

## 1. ข้อเท็จจริง (ณ 2026-11-30)

| Field | Value |
|:--|:--|
| Stars / Forks | **7,648** / **1,609** |
| Language | Python 3.11+ (FastAPI, SQLite/aiosqlite, httpx, Playwright, dnspython, aiosmtplib) |
| Version | 0.5.0 · active (push ล่าสุด 2026-11-29) · 113 open issues |
| Tests | **242 tests** (repo อ้าง) |
| MCP | มี dependency `mcp>=2.3` — ตัวโปรเจกต์มี MCP surface ของตัวเอง |
| **License** | **AGPL-3.0-only** ตั้งแต่ 0.4.0 |
| License เดิม | Harvey ≤ 0.3.x = **MIT** (เก็บ notice ไว้ใน `NOTICE`) |

### ⚠️ จุดที่ต้องแก้ความเข้าใจ

Owner แจ้งว่า "เป็น MIT" — **ไม่จริงสำหรับเวอร์ชันปัจจุบัน**
หลักฐาน:
- `pyproject.toml`: `license = "AGPL-3.0-only"`
- GitHub API: `"license": {"spdx_id": "AGPL-3.0"}`
- `NOTICE`: "Starting with version 0.4.0, Sellbird is licensed under AGPL-3.0-only.
  Versions up to and including 0.3.x were released as Harvey under the MIT License."

**ผลทางกฎหมาย:**
- **copy/ดัดแปลงโค้ด Sellbird เข้า AXIS** → ต้องเปิดซอร์ส AXIS ภายใต้ AGPL (copyleft) — ไม่เหมาะกับผลิตภัณฑ์ที่อยากปิด
- **รันเป็นโปรแกรมแยก** (internal use, ไม่แจกจ่าย) → ทำได้ แต่ถ้าแก้แล้วให้คนอื่นใช้ผ่าน network ต้องเปิด source ที่แก้
- **MIT code มีแค่ Harvey ≤0.3.x** — เก่ากว่า 2 เวอร์ชันใหญ่ ความสามารถน้อยกว่า; ถ้าอยากได้ MIT ต้อง pin tag เก่า

## 2. สถาปัตยกรรมที่น่าสนใจ (อ่านโค้ด/เอกสาร)

```
heartbeat (15m): wake → quiet hours? → budget? → decide → act → log → sleep
decide = deterministic: handle replies > send > write > prospect > idle
pipeline: DISCOVER → PROFILE → ENRICH → VERIFY → WRITE → SEND → HANDLE REPLY
gate.py: pre-send check แบบ deterministic (ไม่ใช้โมเดล)
state.py: SQLite เป็น asset (signals สะสมข้ามไตรมาส)
```

**10 แนวคิดที่ควรเอาไปใช้ (clean-room — เขียนเอง ไม่ copy):**

| # | แนวคิด | ทำไมดี |
|:-:|:--|:--|
| 1 | **Deterministic pre-send gate** | merge tag ค้าง, คำต้องห้าม, link เกิน, อีเมลใช้ไม่ได้ → ปฏิเสธก่อนส่ง โดยไม่เสีย token |
| 2 | **Approval queue เป็นค่าเริ่มต้น** | "autonomous ≠ unsupervised"; autopilot ต้องเปิดเอง |
| 3 | **แยกงานที่ตัดสินได้ด้วยโค้ดออกจากงานที่ต้องใช้ LLM** | priority จาก 4 ตัวนับ ไม่ต้องเรียกโมเดล |
| 4 | **Verification states** (verified/risky/guess/invalid) | ส่งเฉพาะ deliverable; ที่เหลือไม่ส่ง |
| 5 | **Signals catalog + ให้คนยืนยัน** | prospect list ต้องอธิบายได้ ("ทำไมคนนี้") |
| 6 | **Failure = observation** | "ไม่พบ team page" คือผลลัพธ์ ไม่ใช่ความเงียบ |
| 7 | **SQLite เป็น asset ไม่ใช่ agent** | มูลค่าอยู่ที่ข้อมูลสะสม ไม่ใช่ prompt |
| 8 | **Quiet hours / daily cap / warmup / opt-out ทันที** | ป้องกัน repute โดเมนและกฎหมาย |
| 9 | **Agent key แยก + audit + kill switch** | agent เห็น/ทำได้จำกัด ไม่ใช้ token dashboard |
| 10 | **Isolated Claude CLI** (`--safe-mode`, no CLAUDE.md/hooks/MCP, temp dir) | กัน prompt injection จาก repo ผู้ใช้ |

## 3. สิ่งที่ **ไม่ควร** ทำ

- ❌ copy ไฟล์/โค้ดจาก repo (AGPL) หรือ vendor เข้า `axis_mcp/`
- ❌ เพิ่มเป็น dependency ในผลิตภัณฑ์ที่ปิดsource
- ❌ ให้ agent ส่งอีเมลเองโดยไม่มี approval gate — ขัด hard stop ของ Sales MCP (D1 §5)
- ❌ เก็บ mailbox credential/OAuth token ใน repo หรือใน agent memory
- ❌ ยิง cold email จากโดเมนหลักของ AXIS โดยไม่มี warmup + legal review

## 4. Fit กับ AXIS Sales MCP (D1/D2 ที่เพิ่งสร้าง)

| Sellbird | AXIS Sales MCP วันนี้ | ข้อเสนอ |
|:--|:--|:--|
| pipeline + stages | ✅ มี (`pipeline.json`) | คงไว้ |
| verification states | ❌ ยังไม่มี | เพิ่ม field `email_status` ในดีล (D3) |
| pre-send gate | ❌ ไม่มี (และไม่ส่ง) | เพิ่ม `sales_pre_send_check` แบบ **advisory** (ไม่ส่ง) |
| approval queue | — | อยู่นอก scope Sales MCP (Owner/COO อนุมัติ) |
| signals catalog | ❌ ยังไม่มี | เพิ่ม `sales_signals()` อ่านจาก `sales/signals.json` (D3) |
| activity log | ✅ มี (append-only) | คงไว้ |
| forecast | ✅ มี | คงไว้ |

> **ข้อสรุป:** AXIS ควร borrow *pattern* 3 อย่างใน D3 — verification state, pre-send checker, signals catalog
> แต่ **ไม่ควร** กลายเป็นระบบส่งอีเมลในเฟสนี้

## 5. ทางเลือกการใช้งาน (เรียงตามความเสี่ยง)

| ทาง | ข้อดี | ข้อเสีย | คำตัดสิน |
|:--|:--|:--|:--|
| **A. Inspiration only** (ตอนนี้) | ปลอดภัยทาง license · ได้ pattern | ไม่ได้ระบบส่งจริง | ✅ **แนะนำตอนนี้** |
| **B. รัน Sellbird แยกเครื่อง** (operator tool) | ได้ระบบครบ · ไม่ปนโค้ด | ต้องมี Claude/ChatGPT plan · ดูแล mailbox/โดเมน · AGPL ถ้าแก้/ให้คนอื่นใช้ | ⏳ เมื่อมี offer จริง |
| **C. พอร์ตโค้ดเข้า AXIS** | รวม UX | AGPL บังคับเปิด source · แบก dependency หนัก (Playwright ฯลฯ) | ❌ |

## 6. ความเป็นจริงเรื่องต้นทุน/ปฏิบัติการ (ถ้าไปทาง B)

- ต้องมี **Claude Pro/Max หรือ ChatGPT plan + Codex CLI** — AXIS ใช้ OpenCode Go อยู่; ต้องเพิ่ม/เช่า
- mailbox แยกโดเมน + warmup (~$7/เดือน + เวลา 2–4 สัปดาห์)
- ที่อยู่/ข้อมูลติดต่อจริง = **PDPA (ไทย) / GDPR (EU) / CAN-SPAM (US)** — ต้องมีฐานทางกฎหมาย, opt-out, บันทึก consent
- อัตราตอบกลับต่ำเป็นปกติ; ต้องวัดด้วยตัวเลขจริง ไม่ใช่ความหวัง

## 7. Security checklist (ถ้าจะลอง)

1. รันในเครื่อง/บัญชีแยก · ไม่ใช้โดเมนหลัก
2. ตรวจ MCP surface ของ Sellbird ก่อนต่อ agent (keys, scope, audit)
3. ห้ามให้ agent เห็น credential — ใช้ keyring/OAuth ของแอป
4. ตั้ง daily cap + quiet hours + kill switch
5. Log ทุกการส่ง; ทบทวนรายสัปดาห์
6. Legal review ก่อนส่งจริงครั้งแรก

## 8. ข้อเสนอต่อ Owner

1. **บันทึกว่า license = AGPL-3.0** (แก้ความเข้าใจเดิม) — อย่าเพิ่งนำโค้ดมาใช้
2. ให้ Sales MCP D3 เพิ่ม 3 pattern: `email_status`, `sales_pre_send_check` (advisory), `sales_signals`
3. เก็บ Sellbird เป็น **benchmark** ในแคตตาล็อก: "คู่แข่ง/แรงบันดาลใจ" ไม่ใช่ dependency
4. ถ้าจะทดลองส่งจริง → ทาง B (แยกเครื่อง) + legal + โดเมนแยก + งบ ≤ ที่ Owner กำหนด
