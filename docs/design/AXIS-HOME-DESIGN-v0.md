# AXIS Home — Design Spec v0

> **Mobile (v1):** ดู [`AXIS-HOME-DESIGN-v1.md`](AXIS-HOME-DESIGN-v1.md) — เพิ่ม bottom tab bar, หน้า Home/Chat/MCP สำหรับ ≤720px และแก้ §9 (KPI cards) เฉพาะ mobile

**Status:** **Approved v0** — Owner 2026-11-29
**Source of truth:** `docs/design/mockups/axis-home-v0/index.html`
**Rule:** Do not drift from this direction without Owner approval.

---

## 1. Concept

**Chat-first AI home.** One centered chat composer, a collapsible sidebar as the control plane, and a collapsible right tool panel. Familiar to users of modern AI apps; no dashboard clutter on the home screen.

- Dark and light modes.
- Sidebar top half = navigation; bottom half = history + settings.
- Right panel = output / files / terminal / browser / inspect.
- Accent = light blue + light mint green, used for primary actions and brand, not as page background.

## 2. Layout

```text
┌───────────────┬──────────────────────────────────┬──────────────────┐
│ SIDEBAR       │ MAIN                             │ RIGHT PANEL      │
│ 280 / 72 px   │ 1fr                              │ 380 / 0 px       │
│               │                                  │                  │
│ brand         │ topbar: breadcrumb · status      │ tabs             │
│ search        │                                  │ output/files/    │
│ nav           │        AXIS mark                 │ terminal/browser/│
│ MCP status    │        greeting                  │ inspect          │
│ ───────────── │        composer                  │                  │
│ history 80%   │        suggestions               │                  │
│ settings 20%  │                                  │                  │
└───────────────┴──────────────────────────────────┴──────────────────┘
```

- Sidebar: `280px`; collapsed icon rail: `72px`.
- Right panel: `380px`; closed: `0` + hidden.
- Main chat column: `max-width: 740px`, centered.
- Sidebar top `50%`; bottom `50%` with history `flex: 4` and settings `flex: 1` (≈80/20).
- **Resizable panes (like OpenCode):** drag the 4px divider between sidebar/main or main/right panel. Sidebar range `220–420px`; right panel `300–640px`. Double-click resets (`280` / `380`); arrow keys nudge 10px; widths persist in `localStorage`.
- **Sidebar toggle:** visible in the topbar on all widths. Desktop toggles the icon rail; ≤720px opens the drawer. The sidebar’s own chevron closes the drawer on mobile (and toggles the rail on desktop); a backdrop closes it too.
- **Right panel reflow:** stays in the grid (pushes the chat, no overlay) down to `900px`; below that it becomes an overlay (responsive pass deferred).

## 3. Color tokens

### Dark

| Token | Value |
|:--|:--|
| `--bg` | `#08090B` |
| `--sidebar` | `#0B0C0F` |
| `--panel` | `#0F1014` |
| `--panel-2` | `#15171C` |
| `--line` | `#22252C` |
| `--line-soft` | `#1A1D22` |
| `--text` | `#F3F5F8` |
| `--muted` | `#9AA1AD` |
| `--faint` | `#686F7B` |
| `--hover` | `#15181E` |
| `--accent` | `#7DD3FC` |
| `--accent-2` | `#86EFAC` |
| `--accent-ink` | `#062C3A` |
| `--ok` | `#4ADE80` |

### Light

| Token | Value |
|:--|:--|
| `--bg` | `#FFFFFF` |
| `--sidebar` | `#F7F8FA` |
| `--panel` | `#FBFCFD` |
| `--panel-2` | `#F1F4F8` |
| `--line` | `#E3E7EE` |
| `--line-soft` | `#EDF0F4` |
| `--text` | `#111318` |
| `--muted` | `#5E6673` |
| `--faint` | `#8B929E` |
| `--hover` | `#EEF4F8` |
| `--accent` | `#7DD3FC` |
| `--accent-2` | `#86EFAC` |
| `--accent-ink` | `#073344` |
| `--ok` | `#16A34A` |

**Accent usage:** gradient `135deg, var(--accent), var(--accent-2)` only on the brand mark, hero mark, primary send button and similar primary actions. Text on accent uses `--accent-ink`.

## 4. Typography

- Stack: `"Noto Sans Thai", "Garuda", "Inter", system-ui, sans-serif`.
- Base `14px`; body line-height `1.55`.
- Hero `31px`, weight `650`, letter-spacing `-.02em`.
- Nav `13.5px`; history `12.5px`; settings `12.5px`; meta `10–11px`.
- Icons: line icons, `18px`, `stroke-width: 1.8`, `currentColor`.

## 5. Sidebar anatomy

| Zone | Content |
|:--|:--|
| Header | AXIS mark + “Local workspace” + collapse chevron |
| Search | “ค้นหา MCP, งาน, ประวัติ...” + `⌘K` |
| Navigation | **รายการแบน 7 ฟีเจอร์** (Owner, 2026-12-05): หน้าแรก · แชท · MCP · Tools · งาน · Live · ตั้งค่า · ทุกอันเปิด **หน้าเต็ม** · ห้าม nested / “อื่น ๆ” |
| MCP status | “MCP พร้อมใช้งาน 4/5” + list + “จัดการ MCP” |
| History (80% of lower) | “วันนี้ / เมื่อวาน / 7 วันก่อน” + items |
| Settings (20% of lower) | Theme toggle · Settings · Owner profile |

**Active nav state:** `--hover` background + `inset 2px 0 0 var(--accent)`.

**Collapsed state:** 72px icon rail; labels/history/search/status hidden; chevron rotates.

## 6. Main area

- Topbar: breadcrumb “หน้าแรก / แชท”, status pill “พร้อมใช้งาน”, right-panel toggle.
- Hero: AXIS mark, “สวัสดีครับ Owner”, “วันนี้อยากให้ AXIS ช่วยอะไรครับ?”.
- Composer: `740px` max, `18px` radius, panel background, subtle shadow; textarea + model chip “AXIS Core · local” + attach + mic + gradient send button.
- Suggestions: 3 outlined chips.
- Hint: small muted line about MCP tools.

## 7. Right panel

- Header “แผงเครื่องมือ” + close.
- Tabs: ผลลัพธ์ · ไฟล์ · เทอร์มินัล · เบราว์เซอร์ · ตรวจสอบ.
- Content:
  - Output: centered empty state.
  - Files: file rows.
  - Terminal: dark terminal block with `axis status --short` demo.
  - Browser: framed placeholder with URL bar.
  - Inspect: module/task/provider rows with status dots.
- Footer note: panel is collapsible.

## 8. Interactions

- Sidebar collapse/expand.
- Resize sidebar and right panel by dragging the dividers; double-click resets; keyboard arrows nudge.
- Right panel open/close.
- Theme toggle dark ↔ light; persists.
- Nav links to `/modules`, `/tasks`, `/settings`; active state on home.
- Right panel tab switching; arrow keys move between tabs.
- Enter in composer submits the brief to `/chat` (app); the mockup file uses a demo response.
- Terminal tab loads a read-only `axis status --short`-style summary; refresh button.
- Browser tab opens a local path in a new tab; external URLs are rejected.
- Live status refresh every 10s; pauses while the page is hidden.
- Responsive: right panel stays in-grid down to `900px`; below that it becomes an overlay; sidebar becomes a drawer ≤720px.

## 9. Boundaries

- The mockup file remains static; the app implements Phase 1–3.
- Do not add KPI cards, charts or tables to the home screen.
- Do not touch publish/finance behavior.
- Terminal is **read-only** — no arbitrary shell execution.
- Browser is a **local page launcher** — no arbitrary external URLs; iframe embedding is deferred until the CSP/`X-Frame-Options` decision is reviewed.
- Source of truth for visual review is the mockup file, not screenshots alone.

## 10. Implementation status

> **2026-12-05 — PC UI shipped:** light theme default + dark toggle · sidebar บนทุกหน้า (280↔72) ·
> 7 ฟีเจอร์แบน · MCP card `connected/enabled` · history 3 กลุ่ม · breadcrumb
> → ดู [`docs/checkpoints/2026-12-05-pc-ui.md`](../checkpoints/2026-12-05-pc-ui.md)

- [x] **Phase 1:** static `/` home route in `solocorp_app` using this layout. Implemented on `feat/axis-home-v0`.
- [x] `/chat`, `/modules`, `/tasks`, `/settings` remain available; sidebar links navigate to them.
- [x] **Phase 2:** real modules/health/counts, provider state, registry validity, task history grouped by date, history search, right-panel output/files/inspect.
- [x] Home composer posts the brief to the existing `/chat` CEO route (CSRF-protected).
- [x] **Phase 3:** read-only terminal status console; local page launcher; 10s live status refresh.
- [x] A11y basics: skip link, focus-visible, tablist arrow keys, `aria-live` status, reduced-motion.
- [ ] Embedded browser iframe — needs a CSP/`X-Frame-Options` security decision.
- [ ] Drawer focus trap / inert background; optional keyboard shortcuts.

## 11. Decisions (resolved 2026-12-05)

| # | Decision | Outcome |
|:-:|:--|:--|
| 1 | `/` vs `/home` | **`/`** คือ Home (ตามที่ implement) |
| 2 | Right panel default | **เปิด** บน Home (desktop) · ปิดบน mobile ≤720 |
| 3 | History empty state | แสดง **"ยังไม่มีประวัติงาน"** · ไม่มี demo items |
| 4 | Search behavior | ค้นหาจริง (กรอง list) · ยังไม่ซ่อนหัวกลุ่มว่าง |
| 5 | Navigation structure | **รายการแบน 7 ฟีเจอร์** · ทุกอันเปิดหน้าเต็ม |
| 6 | Theme default | **light** · dark เลือกได้ |

**Open (ยังไม่ตัดสิน):** embedded browser iframe (CSP) · keyboard shortcuts
