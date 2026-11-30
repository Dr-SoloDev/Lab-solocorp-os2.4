# D1 — CMO MCP (`axis_mcp.departments.cmo_mcp`)

> **Status:** scope + boundary (D1). No implementation claim.
> **Maker:** CEO · **Checker:** independent agent/Owner (≠ maker)
> **Date:** 2026-11-30 · **Queue:** Owner — CMO เป็นแผนก planned ถัดไป
> **อ่านคู่กับ:** `profiles/03-cmo/SOUL.md` · ADR-041 · `docs/showcase/SALES-DEPARTMENT-CATALOG.md`

## 1. งานคืออะไร

CMO MCP = แผนกการตลาด (L2) ที่ **คิดทิศทาง + ออกบรีฟ** ไม่ผลิตสื่อเอง:

- **Brand guide** — positioning/voice/do-don't จาก `marketing/brand.json`
- **Content brief** — บรีฟให้ Content ผลิต (บังคับมี Audience insight 4 ข้อ)
- **Campaign plan** — แผนแคมเปญ + channel matrix + คำขอ预算 إلى CFO
- **Channel health** — reach/engagement/leads/spend/revenue จาก metrics
- **SEO checklist** — technical/content/links/cannibalization (advisory)
- **Experiment log** — สมมติฐาน/ตัวชี้วัด/ผล/คำตัดสิน (append-only)
- **Department info** — head + 8 specialist

ไม่ใช่: ผู้ผลิตคลิป/ภาพ/เสียง · ผู้ส่งอีเมลขาย · ผู้อนุมัติงบ · ผู้เซ็นสัญญา · ผู้แต่งตัวเลข

## 2. ทีม (8 specialist)

| # | Role | ขอบเขต |
|:-:|:--|:--|
| 01 | Growth Hacker | funnel, experiment, CAC/LTV |
| 02 | Social Media Strategist | platform strategy, community |
| 03 | Brand Guardian | positioning, voice, naming |
| 04 | SEO Specialist | technical, content, links, cannibalization |
| 05 | Agentic Search Optimizer | WebMCP (draft 2026 — experimental) |
| 06 | Marketing Automation & Lifecycle | flow, lead scoring, attribution |
| 07 | **Audience Insight Specialist** | ผู้ฟัง/แรงต้าน/หลักฐาน/มุมข้อความ — **ไม่ใช้คำว่า psychologist** |
| 08 | Marketing Analyst | attribution, ROI, dashboard |

## 3. Data contract (สร้างใน D2)

| ไฟล์ | tracked? | เนื้อหา |
|:--|:--:|:--|
| `marketing/brand.json` | ✅ git | positioning, value props, voice, links (Owner เติม) |
| `marketing/metrics.json` | ✅ git | channels: reach/engagement/leads/spend/revenue |
| `marketing/briefs/` | ❌ gitignored | บรีฟที่ออกให้ Content |
| `marketing/experiments.jsonl` | ❌ gitignored | append-only experiment log |

**กฎ:** ห้ามแต่งตัวเลข · ไฟล์หาย = `missing_data` · brief ที่ไม่มี Audience insight = `missing_insight`

## 4. Audience insight — บังคับ 4 ข้อในทุกบรีฟ

1. **state** — ผู้ฟังอยู่ตรงไหน (ไม่รู้ปัญหา / เปรียบเทียบ / พร้อมซื้อ)
2. **resistance** — แรงต้านจริง (ราคา/ความเคยชิน/ความน่าเชื่อถือ)
3. **proof** — ต้องพิสูจน์อะไร (ตัวเลข/เคส/สาธิต)
4. **angle** — มุมข้อความที่ทำให้เห็นทางออก

**เส้นแดง:** ไม่ fake urgency · ไม่อ้างผลที่พิสูจน์ไม่ได้ · ไม่ใช้ความกลัวขายของ

## 5. เครื่องมือ (7)

| Tool | ทำอะไร | เขียน |
|:--|:--|:--|
| `cmo_department_info` | head + 8 specialist + scope | — |
| `cmo_brand_guide` | อ่าน brand.json + `configured` flag | — |
| `cmo_content_brief` | บรีฟให้ Content (บังคับ 4 insight) | `marketing/briefs/` |
| `cmo_campaign_plan` | plan + channel matrix + budget request | — |
| `cmo_channel_health` | metrics + ratios (null เมื่อส่วนหารเป็น 0) | — |
| `cmo_seo_checklist` | checklist 4 หมวด (advisory, ไม่ crawl) | — |
| `cmo_experiment_log` | บันทึก experiment | `experiments.jsonl` (append) |

## 6. เส้นชัยของแต่ละด่าน

| ด่าน | เส้นชัย | หลักฐาน |
|:--|:--|:--|
| D1 | เอกสารนี้ | ไฟล์นี้ |
| D2 | temp marketing dir: brand/brief/campaign/metrics/seo/experiment + missing_data + missing_insight + exit 0 | `scripts/verify-cmo.py` + tests |
| D3 | ≥20 เคส: insight ขาดทีละข้อ · format ผิด · metrics ติดลบ · experiment decision ผิด · ไฟล์เสีย | `scripts/d3_cmo_eval.py` |
| D4 | runbook + ผู้ตรวจอิสระ | `docs/runbooks/CMO-MCP.md` |

## 7. สิ่งที่ D1 นี้ **ไม่** รับรอง

- ไม่มีข้อมูลแบรนด์/ตัวเลขจริง — `brand.json` ว่างจนกว่า Owner เติม
- ไม่ได้ crawl เว็บ/Search Console — SEO checklist เป็น advisory
- WebMCP ยังเป็น draft 2026 — Agentic Search เป็น experimental
- ยังไม่ operational จนผ่าน D4 + wiring
