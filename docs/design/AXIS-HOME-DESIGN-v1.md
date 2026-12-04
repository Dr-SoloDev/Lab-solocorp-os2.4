# AXIS Home — Design Spec v1 (Mobile)

> **⏸ PARKED (2026-12-05):** Owner เปลี่ยนโฟกัสไปที่ **PC UI** — mobile (M1/M2) merge แล้ว แต่ไม่ได้ใช้งานเป็นเป้าหมายหลัก · งาน QR/remote ถูกพักไว้

> **สถานะ:** ขยายจาก [`AXIS-HOME-DESIGN-v0.md`](AXIS-HOME-DESIGN-v0.md) — **desktop ไม่เปลี่ยน**
> **ที่มา:** Owner ส่งภาพ mobile 3 หน้าจอ (2026-12-04) เป็น requirement ตั้งต้น
> **ผลกระทบ:** แก้ §9 ของ v0 (KPI cards) และเพิ่ม breakpoint mobile ที่ v0 ยังไม่มี

---

## 0. สรุปการเปลี่ยนแปลงจาก v0

| | v0 | v1 |
|:--|:--|:--|
| Desktop (>900px) | sidebar 280 + main + right panel 380 | **เหมือนเดิม** |
| Tablet (721–900) | right panel overlay, sidebar drawer | เหมือนเดิม |
| **Mobile (≤720px)** | drawer + ไม่มี bottom nav | **bottom tab bar 5 ปุ่ม + layout ใหม่** |
| Home | ห้าม KPI cards (§9) | **desktop ห้าม · mobile อนุญาต 2×2 summary row** |
| MCP catalog | หน้า list เดิม | **mobile card + expandable** |
| Chat | หน้าเดิม | **mobile thread + การ์ดสรุปแผนก + การ์ด audit trail** |

> **หลัก:** v1 ไม่แก้ desktop เลย — ถ้า diff ไปโดน desktop layout ถือว่าผิด

---

## 1. Breakpoints

| ช่วง | Navigation | Layout |
|:--|:--|:--|
| **≤720px** | **bottom tab bar 5 ปุ่ม** (Home · Chat · MCP · Tools · Settings) | single column |
| 721–900px | sidebar drawer (v0) | main + right panel overlay |
| >900px | sidebar + right panel (v0) | 3 คอลัมน์ |

- Bottom tab bar: สูง **56px + safe-area-inset-bottom**
- Main content ต้องมี `padding-bottom: calc(56px + env(safe-area-inset-bottom) + 16px)`
- **ห้ามมี horizontal scroll** ที่ 320px

---

## 2. Mobile Home (`/`)

```
┌─────────────────────────────────────┐
│ [A] AXIS            ● พร้อมใช้งาน  [▣] │  header
│     Local workspace                  │
├─────────────────────────────────────┤
│              [ A ]  (gradient 72px)  │
│        สวัสดีครับ Owner               │  h1 32px / 700
│   วันนี้อยากให้ AXIS ช่วยอะไรครับ?    │  subtitle 20px muted
│                                      │
│  ┌──────────────┐ ┌──────────────┐  │
│  │ 👤 CEO: รอตรวจ│ │ 📦 MCP: 4/5  │  │  2×2 summary
│  └──────────────┘ └──────────────┘  │
│  ┌──────────────┐ ┌──────────────┐  │
│  │ 📋 งานค้าง: 0 │ │ </> CI: …    │  │
│  └──────────────┘ └──────────────┘  │
│                                      │
│  ┌────────────────────────────────┐ │
│  │ พิมพ์ข้อความ หรือสั่งงาน AXIS... │ │  composer (card)
│  │ [AXIS Core · local]  📎 🎤  [➤] │ │
│  └────────────────────────────────┘ │
│                                      │
│  ( สรุปสถานะวันนี้ ) ( เปิดแคตตาล็อก )│  chips (scroll-x)
│  ( ดูงานค้าง )                       │
│  AXIS อาจใช้เครื่องมือ MCP …        │  hint 12px
├─────────────────────────────────────┤
│  🏠     💬      📦      🛠     ⚙     │  bottom tabs
│ Home   Chat    MCP    Tools  Settings│
└─────────────────────────────────────┘
```

### Anatomy

| องค์ประกอบ | สเปก |
|:--|:--|
| Header | logo 36px + ชื่อ AXIS 17px/600 + "Local workspace" 13px muted · ขวา: status pill + panel toggle 40px |
| Hero mark | 72px rounded-16 · gradient `--axis-gradient` · ตัว "A" ขาว 32px/700 |
| Greeting | 32px/700 · subtitle 20px `--muted` |
| Summary card | 2 คอลัมน์ · gap 12px · radius 14 · icon 20px + label 15px + value 17px/700 |
| Composer | radius 18 · padding 16 · textarea autosize 1–5 บรรทัด · ปุ่มส่ง 44px gradient |
| Model chip | `AXIS Core · local` · radius 999 · 13px |
| Chips | scroll-x · radius 999 · border `--line` · 15px |
| Hint | 12px `--muted` · max 2 บรรทัด |
| Bottom tabs | 5 ปุ่ม · icon 22px + label 11px · active = `--accent` + `aria-current="page"` |

### กติกาข้อมูล (สำคัญ)

| ค่า | แหล่งข้อมูล | ถ้าไม่มี |
|:--|:--|:--|
| `CEO: รอตรวจ` | จำนวน task ที่รออนุมัติ/รอตรวจ | `—` |
| `MCP: n/m พร้อม` | `/api/modules` → connected / total | `—` |
| `งานค้าง: n` | queue depth | `—` |
| `CI: n tests ผ่าน` | **ยังไม่มีแหล่งข้อมูลในแอป** → **ห้าม hardcode** | แสดง `—` หรือซ่อนการ์ด |

> ❌ ห้ามใส่ `841 tests` หรือตัวเลขจากภาพ mockup ลงโค้ด

---

## 3. Mobile Chat (`/chat`)

```
┌─────────────────────────────────────┐
│ ‹ Home          Chat      ● พร้อมใช้งาน│
├─────────────────────────────────────┤
│                    ┌───────────────┐ │
│                    │AXIS ช่วยสรุป…│ │  user bubble (mint)
│                    └───────────────┘ │
│  [A] ┌───────────────────────────────┐│
│      │ AXIS · สรุปสถานะวันนี้ครับ     ││
│      │ 👤 CEO            → [รอตรวจ]  ││
│      │ 👤 CEO - มอบหมายงาน… [รอตรวจ] ││
│      │ 👤 CFO - ตรวจงบ Q3  ● อนุมัติ  ││
│      │ 👤 CMO - แคมเปญใหม่ ● กำลังทำ  ││
│      │ 👤 QA  - Regression ● มอบหมาย  ││
│      └───────────────────────────────┘│
│      ┌───────────────────────────────┐│
│      │ 🔗 Central Bus        Audit ›  ││
│      │ Audit Trail • Handoff สำเร็จ   ││
│      │ task.summary.today → CEO, CFO ││
│      │ trace_id: …          [สำเร็จ]  ││
│      └───────────────────────────────┘│
│  [A] ต้องการให้เจาะลึกส่วนไหนเพิ่มไหม ││
├─────────────────────────────────────┤
│ [พิมพ์ข้อความ…]  📎 🎤  [➤]          │  sticky composer
│  🏠     💬      📦      🛠     ⚙      │
└─────────────────────────────────────┘
```

### Anatomy

| องค์ประกอบ | สเปก |
|:--|:--|
| Top bar | `‹ Home` (40px) · title center 17px/600 · status pill ขวา |
| User bubble | ขวา · พื้น `--accent-soft` · radius 18 (มุมขวาล่าง 6) |
| Assistant card | ซ้าย · avatar 32px · radius 16 · border `--line` |
| Department row | icon 22px + label 15px · badge ขวา (5 สีตามสถานะ) |
| Audit card | radius 14 · header (icon + ชื่อ + chevron) · body mono 13px · badge ขวาล่าง |
| Composer | **sticky bottom** เหนือ bottom tabs · ระยะห่าง 12px |
| Timestamp | 12px muted · แสดงเมื่อเว้นช่วง >5 นาที |

### กติกาข้อมูล

- การ์ดสรุปแผนก **render จาก task record จริง** (route/plan) — ไม่มีข้อมูล = ไม่แสดงการ์ด
- `trace_id` ต้องมาจาก Central Bus จริง — **ห้ามแต่งค่า** (ภาพตัวอย่างใช้ `CB-2025-09-03-0942` เป็น illustration เท่านั้น)
- badge สถานะ: `รอตรวจ` (neutral) · `อนุมัติแล้ว` (success) · `กำลังดำเนินการ` (info) · `มอบหมายแล้ว` (muted)

---

## 4. Mobile MCP Catalog (`/modules`)

```
┌─────────────────────────────────────┐
│ ‹ Home [A] AXIS   แคตตาล็อก MCP  ● [▣]│
│ ┌─────────────────────────────────┐ │
│ │ 🔍 ค้นหา MCP...                 │ │
│ └─────────────────────────────────┘ │
│ ● พร้อมใช้งาน 4/5    อัปเดตล่าสุด ⟳ │
│ ┌─────────────────────────────────┐ │
│ │ [icon] Content CTO   [พร้อมใช้งาน]││
│ │        คำอธิบาย…        [toggle] ∨││
│ └─────────────────────────────────┘ │
│ ┌─────────────────────────────────┐ │
│ │ [icon] Central Bus   [พร้อมใช้งาน]││
│ │        …              [toggle] ∨ ││
│ │ ┌────────┬────────┬───────────┐ │ │
│ │ │เวอร์ชัน│การเชื่อมต่อ│ อัปไทม์   │ │ │
│ │ │ v2.4.1 │ ใช้งานอยู่ │  99.9%   │ │ │
│ │ └────────┴────────┴───────────┘ │ │
│ │ คำอธิบายยาว…                     │ │
│ │ [        ⚙ จัดการ MCP          ] │ │  gradient
│ └─────────────────────────────────┘ │
│  🏠     💬      📦      🛠     ⚙      │
└─────────────────────────────────────┘
```

### Anatomy

| องค์ประกอบ | สเปก |
|:--|:--|
| Search | sticky ใต้ header · radius 999 · 44px |
| Status row | dot + "พร้อมใช้งาน n/m" + "อัปเดตล่าสุด: …" + refresh 40px |
| Module card | icon 48px (สีตามแผนก) + ชื่อ 17px/650 + desc 14px + badge + toggle + chevron |
| Toggle | 48×28 · `role="switch"` · `aria-checked` |
| Expand | แสดง 3 stats (เวอร์ชัน / การเชื่อมต่อ / อัปไทม์) + คำอธิบายยาว + ปุ่มจัดการ |
| "จัดการ MCP" | gradient full-width · 48px · ไป `/settings` หรือ detail |
| สถานะ | `พร้อมใช้งาน` green · `ไม่ได้เชื่อมต่อ` neutral · `ข้อผิดพลาด` red |

### กติกา

- toggle = enable/disable จริงผ่าน API เดิม (`POST /modules/{id}/enable|disable`) — มี CSRF
- "อัปไทม์" ถ้าไม่มีข้อมูลจริง → `—`
- ห้ามแสดงตัวเลขจาก mockup

---

## 5. §9 ของ v0 — แก้ไข

| กติกาเดิม (v0) | v1 |
|:--|:--|
| "Do not add KPI cards, charts or tables to the home screen" | **desktop: ห้ามเหมือนเดิม** · **mobile: อนุญาตเฉพาะ 2×2 summary row** (4 ค่า, ไม่มีกราฟ, ไม่มีตาราง) |
| — | ห้ามเพิ่ม KPI ใด ๆ ที่ไม่ระบุใน §2 |

---

## 6. A11y / interaction

- tap target ≥ **44×44px** ทุกปุ่ม
- `aria-current="page"` บน tab ที่ active · `aria-checked` บน switch · `aria-expanded` บน expand
- ความต่างสีข้อความ ≥ 4.5:1 (WCAG AA)
- `prefers-reduced-motion` → ปิด transition
- focus-visible ring ชัดทุก interactive
- bottom tabs ต้องไม่ทับ content (padding-bottom ตาม §1)
- ภาษาไทย: `line-height` ≥1.5 · ไม่ตัดคำกลางคำ

---

## 7. Acceptance (ตรวจได้ด้วยภาพ)

1. screenshot ที่ **390×844** ครบ 3 หน้า: Home · Chat · MCP
2. ไม่มี horizontal scroll ที่ **320px**
3. bottom tab bar ทำงาน: active state ตรงหน้า + `aria-current`
4. composer บน Home และ Chat ส่งงานได้จริง (ไม่ใช่ mockup)
5. ค่าทั้ง 4 ในการ์ด summary มาจาก API จริง — ตัด API แล้วต้องขึ้น `—` ไม่ error
6. desktop (1600px) **diff จาก v0 = 0** (sidebar + right panel ยังเหมือนเดิม)
7. ไม่มีตัวเลข hardcode ใน template (grep `841`, `4/5`, `99.9%` → 0 hit)

---

## 8. สิ่งที่ห้ามทำ

1. ❌ เปลี่ยน Home desktop เป็น dashboard / KPI cards
2. ❌ ใส่ตัวเลขตัวอย่างจาก mockup ลงโค้ด
3. ❌ ทำ mobile โดยแก้ desktop layout
4. ❌ ลบ/อ่อน test เดิมเพื่อให้ layout ใหม่ผ่าน
5. ❌ ใส่ `trace_id` ปลอมใน UI

---

*CEO · 2026-12-05 · อ้างอิง `AXIS-HOME-DESIGN-v0.md`, mockups `axis-home-v0/`, ภาพ mobile 3 ใบจาก Owner (2026-12-04)*
