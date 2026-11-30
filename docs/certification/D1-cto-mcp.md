# D1 — CTO MCP (`axis_mcp.cto.server`)

> **Status:** scope + boundary document (D1). No implementation claim here.
> **Maker:** CEO (เทอโบ) · **Checker:** independent agent/Owner — never the maker.
> **Date:** 2026-11-30 · Related: PR #69 (runtime), PR #71 (D3)

## 1. งานคืออะไร

หนึ่ง process ที่เป็น Data Layer ของสาย CTO ภายใต้ Two-Tier Architecture:
รับงานจาก agent/human แล้ว **บันทึกว่ารับอะไร ทำอะไร ผลเป็นอย่างไร** อย่างตรวจสอบได้

- `architect_*` — จัดเส้นทางงาน และ **เก็บ pipeline definition ลงดิสก์** (อ่านกลับได้)
- `engineering_*` — ลงทะเบียน artifact ที่มีอยู่จริงพร้อม hash; งาน build/review **ไม่ทำ** และบอกตรง ๆ
- `qa_*` — รัน pytest จาก allowlist และเก็บ evidence พร้อม sha256
- `unified_*` — health ที่วัดได้จริง (DB/cache/modules) + pipeline status จากข้อมูลจริง

ไม่ใช่: code generator, LLM, deploy tool, approver

## 2. ทำไมต้องเป็น MCP (script แทนไม่ได้)

- ต้องมี **transport กลาง** ให้ agent ทุกตัว appelได้ผ่าน client เดียว (stdio) โดยไม่แชร์ process
- ต้องมี **audit trail ที่ผูกกับ call** — `tool_calls` 1 แถว/ครั้ง ใช้ตรวจย้อนหลังได้ว่าใครเรียกอะไร เมื่อไร ผลอะไร
- ต้อง **ปฏิเสธได้** ตามขอบเขต (suite นอก allowlist, path escape, artifact ไม่มีจริง)

## 3. ตัวไหน + เครื่องมืออะไร

| ส่วน | ไฟล์ | หมายเหตุ |
|:--|:--|:--|
| Server | `axis_mcp/cto/server.py` | 12 tools, ทุกตัวห่อ `recorded()` |
| Recorder | `axis_mcp/cto/shared/recorder.py` | เขียน `tool_calls` ก่อน/หลัง body; ล้มแล้วไม่ทำให้ tool ล้ม |
| QA | `axis_mcp/cto/modules/qa_module.py` | pytest จริงจาก `config/cto-qa-suites.json` (allowlist) |
| Architect | `axis_mcp/cto/modules/architect_module.py` + `shared/pipelines.py` | persist JSON แบบ atomic |
| Engineering | `axis_mcp/cto/modules/engineering_module.py` | artifact hash; build/review = `not_implemented` |
| Health | `axis_mcp/cto/tools/unified_tools.py` | probe DB/cache, นับ usage |

## 4. ขอบเขตสิทธิ (hard stop)

- **อ่าน:** repo, `profiles/`, `config/`
- **เขียน:** `central_bus/cto.db`, `central_bus/cto-pipelines.json`,
  `central_bus/content/qa_results/qa-*-cto-*.json` — เท่านั้น
- **รัน subprocess:** เฉพาะ `python -m pytest <allowlist paths>` (ไม่รับ path จากผู้เรียก)
- **ห้าม:** รัน shell คำสั่งอิสระ · เขียน/ลบไฟล์โปรเจกต์ · เรียก LLM · deploy · publish · approve · แก้ registry
- **ไม่แตะ:** `legal_vault/**`, `family-vault/**`, `.env`, secrets

## 5. เส้นชัยของแต่ละด่าน

| ด่าน | เส้นชัย | หลักฐาน |
|:--|:--|:--|
| D1 | เอกสารนี้ + ขอบเขตตรงกับโค้ด | ไฟล์นี้ |
| D2 | เรียก tool จริงแล้วได้ผลจริง + exit code | `scripts/verify-runtime-proof.py --cto` **15/15** · `tests/test_cto_real.py` **15 passed** · evidence `bus/evidence/runtime-proof-20261130T063545Z.json` |
| D3 | ≥20 งาน: expected vs actual, ไม่ cherry-pick, FAIL มี root cause | `scripts/d3_cto_eval.py` **33 cases** · `docs/certification/D3-cto-2026-11-30.md` · `bus/evidence/2026-11-30/d3-cto/` |
| D4 | คนอื่นรันตาม runbook ได้ผลเดิม | ✅ `docs/runbooks/CTO-MCP.md` + `Reality Checker` (2026-11-30) |

## 6. สิ่งที่ D3 นี้ **ไม่** รับรอง

- `engineering_build_backend/frontend` และ `engineering_code_review` **ไม่ implement** — คืน `not_implemented` โดยเจตนา
- ไม่รับรอง concurrency/ordering (เคสวิ่งทีละตัว)
- ไม่รับรองว่า allowlist ครอบคลุมทุก test suite ของ repo — ครอบเฉพาะ 4 suite ที่ประกาศ
