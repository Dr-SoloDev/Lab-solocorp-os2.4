---
name: "@axis/platform/automations"
description: ใช้งาน OpenCode Automations — ตั้งงานตามเวลา/เหตุการณ์ (at · every · cron · event) ด้วย action แบบ prompt/code/shell พร้อมข้อจำกัดจริง สูตรใช้งาน และ playbook ทดสอบปลอดภัย
version: 0.1.0
category: platform
platforms: [opencode]
trigger: "/automations"
mirror_check: L1
---

# ⏰ AXIS Automations — ตั้งงานให้ OpenCode ทำเองตามเวลา

> เรียนรู้ครั้งเดียว ใช้ได้ตลอด: ฟีเจอร์นี้**ไม่มี public docs** (404 ที่ `/docs/automations`)
> เนื้อหานี้ถอดจาก **tool schema + sqlite schema + binary ของ OpenCode 2.4.3 + การทดสอบจริง 2026-11-30**

## 🎯 Purpose

ใช้เมื่อ Owner ต้องการให้งานเกิด **ตามเวลา** หรือ **เมื่อมี event** โดยไม่ต้องนั่งเฝ้า:
- สรุป PR ทุกเช้าวันธรรมดา
- เตือนงานค้าง/เดดไลน์
- ตรวจ drift / สุขภาพระบบเป็นรอบ
- ตอบ event จาก MCP server (เช่น content gate เปลี่ยนสถานะ)

**ไม่ใช้เมื่อ:** งานนั้นเป็นงานองค์กรที่ต้องมีหลักฐานใน git, ต้องทำงานแม้ปิดแอป, หรือต้องมี retry/audit ของเราเอง → ใช้ `loop_runner` + OS cron แทน (ดูตารางตัดสินใจ)

## 🧭 Decision Table — Automations vs loop_runner

| เกณฑ์ | OpenCode Automations | `loop_runner` (cron/systemd) |
|:--|:--|:--|
| อยู่ที่ไหน | service ของ OpenCode (ลูกของ Desktop) | OS cron |
| ปิดแอปแล้วยิงไหม | ❌ ไม่ (missed `at` รันครั้งเดียวตอนกลับมา) | ✅ ยิง |
| Trigger | at / every / cron / **MCP event** | cron + interval ในโค้ด |
| Action | prompt (LLM) / code (ไม่ใช้โมเดล) / shell | python |
| เก็บที่ไหน | sqlite `~/.local/share/opencode/opencode.db` → **ไม่อยู่ใน git** | โค้ด + git + review |
| Audit | `run_count`, `last_outcome`, `last_output`, `failures` ใน DB | log + verdict log + evidence |
| เหมาะกับ | งานส่วนตัว/เตือน/สรุป/ตอบ event | งานที่ต้อง reproducible + หลักฐาน |

> ⚠️ **ห้ามทำสองที่พร้อมกัน** — ถ้า automation กับ cron ทำงานเดียวกัน จะรันซ้ำ

## 🗄️ Data model (ยืนยันจาก DB)

ตาราง `automation`: `id · project_id · session_id · directory · name · trigger(json) · tz · action(json) · status · next_due_at · expires_at · run_count · failures · last_run_at · last_message_id · last_outcome · last_output · retry_at · state · event_position · time_created/updated`

- `status`: `active` | `paused` | `done`
- `last_outcome`: `fired` | `late` | `skipped` | `disabled` | `failed` | `expired`
- ผูกกับ **project** — automation ของ repo หนึ่งไม่ปรากฏในอีก repo

## 1️⃣ Trigger (4 แบบ)

| แบบ | รูปแบบ | ตัวอย่าง |
|:--|:--|:--|
| `at` | `"in 20 minutes"` · `"2026-12-01T09:00"` + `tz` · ISO ที่มี offset | เตือนครั้งเดียว |
| `every` | `"90 seconds"` · `"5 minutes"` · `"2 hours"` | ตรวจทุก 1 ชม. |
| `cron` | 5 ช่อง + `tz` (default `Asia/Bangkok`) | `0 9 * * 1-5` |
| `event` | `{ server, event, args? }` — ต้องมี MCP server ที่ประกาศ push event | ดู `opencode.list_mcp_events` ก่อน |

**Missed-run semantics (จาก binary):**
- `at` ที่พลาด → รัน **ครั้งเดียว** เมื่อกลับมา
- `every`/`cron` ที่พลาด → เลื่อนไป slot ถัดไป (ไม่ยิงรัวย้อนหลัง)

## 2️⃣ Action (3 แบบ)

```python
# 1) shell — ไม่ใช้โมเดล, คำสั่งตายตัว
{"type": "shell", "command": "date -u +%FT%TZ >> /tmp/opencode/tick.log"}

# 2) code — Code Mode JS, ไม่ใช้โมเดล, output cap 32 KB
{"type": "code", "code": "return { state: { n: (state?.n ?? 0) + 1 } }"}

# 3) prompt — เปิด/ส่งเข้า session (ใช้ agent ปัจจุบัน), กิน token
{"type": "prompt", "prompt": "...", "to": {"session": "ses_..."}}   # หรือ {"subagent": "..."}
```

**Code action contract:**
- `input = { state, now, runs, args, event? }` · `state` เริ่มที่ `null`
- คืน `undefined` หรือ `{ state?, done?, send? }`
- `done: true` → หยุดถาวร (status done)
- `send` ได้ **1 ครั้ง/รอบ** · `send.to.subagent` = เปิด child ที่ไม่รายงานกลับ
- เรียก tool แบบ static: `tools.<ns>.<tool>(...)` — **authorize ครั้งเดียวตอนสร้าง**
- ไม่มี `setTimeout`/sleep · shell ที่ค้างเกิน timeout จะถูกหยุดและ throw

**Prompt action limits:**
- event-derived prompt ใหญ่เกิน **32 KiB** → `skipped` (`last_output: "Event prompt exceeds 32 KiB"`)

## 3️⃣ Runtime semantics (ถอดจาก binary — ใช้ตัดสินใจเวลา debug)

| เงื่อนไข | ผล |
|:--|:--|
| ยิงตรงเวลา | `fired` |
| ช้ากว่า due **≥ 60 วินาที** | `late` (ยังรัน) |
| action ล้มเหลว | `failed` + `retry_at = now + 5 นาที` + `failures++` |
| automations ปิดในโปรเจกต์ | `disabled` + ลองใหม่ใน **1 ชั่วโมง** |
| ถึง `expires` แล้ว | `status: done` + `expired` |
| เงื่อนไข skip (prompt ใหญ่/tools ไม่พร้อม/dedupe) | `skipped` |

- Scheduler tick ~**30 วินาที**, leader key `automation:leader` (กันรันซ้อน)
- **Tools ที่ห้ามใช้ใน automation:** `automation.create/pause/resume/delete`, `opencode.session.move`
  → automation สร้าง automation ซ้อนไม่ได้
- ปิด/เปิดใหม่: `pause` เก็บค่าทั้งหมด · `resume` — `at` ที่พลาดรันครั้งเดียว, timer อื่นไป slot ถัดไป

## 4️⃣ Prerequisites

1. **Desktop ต้องรันอยู่** — scheduler อยู่ใน `opencode-cli serve --service` ซึ่งเป็นลูกของแอป
   ```bash
   opencode service status        # ต้องได้ URL
   ps -o pid,ppid,cmd -p $(pgrep -f "opencode-cli serve --service")
   ```
2. **Config gate:** ถ้าเจอ `Automations are disabled. Set automations to true in config`
   → เพิ่ม `"automations": true` ใน `opencode.jsonc` (global หรือ project)
3. MCP event trigger: ต้องมี server ที่ประกาศ event + `opencode.list_mcp_events`

## 5️⃣ Recipes

### A. PR digest ทุกเช้าวันธรรมดา 09:00
```json
{ "trigger": {"type":"cron","cron":"0 9 * * 1-5","tz":"Asia/Bangkok"},
  "action": {"type":"prompt","prompt":"สรุป PR ที่เปิดอยู่ + งานค้างใน brain/NEXT.md ให้เหลือ 5 บรรทัด"}}
```

### B. เตือนงานค้างครั้งเดียว
```json
{ "trigger": {"type":"at","at":"2026-12-01T09:00","tz":"Asia/Bangkok"},
  "action": {"type":"prompt","prompt":"ทบทวน PR #60: merge ไหม + ops pin branch — ตอบเป็นตาราง"}}
```

### C. Drift detector รายวัน (ไม่กิน token)
```json
{ "trigger": {"type":"cron","cron":"0 8 * * *","tz":"Asia/Bangkok"},
  "action": {"type":"shell","command":"cd /data/projects/Lab-solocorp-os2.4 && git log --all --not origin/main --oneline -- brain/ | head -20"}}
```

### D. Event → gate check
```json
{ "trigger": {"type":"event","server":"content-creator","event":"<event-name>"},
  "action": {"type":"code","code":"const r = await tools['content-creator'].list_campaigns({}); return { state: { n: (state?.n ?? 0) + 1 } }"}}
```

## 6️⃣ Safe test playbook (ใช้จริง 2026-11-30)

สร้าง 3 ตัวเพื่อทดสอบทุกมิติ แล้วลบ — ใช้เวลา ~3 นาที ไม่กระทบ repo:

```js
// 1) shell: proves scheduler + file write (no tokens)
await tools.automation.create({name:"test-shell-tick",
  trigger:{type:"every", every:"1 minute"},
  action:{type:"shell", command:"date -u +%FT%TZ >> /tmp/opencode/automation-test.log"},
  expires:"in 8 minutes"});

// 2) code: proves state persistence (no tokens)
await tools.automation.create({name:"test-code-state",
  trigger:{type:"every", every:"1 minute"},
  action:{type:"code", code:"return { state: { n: (state && state.n ? state.n : 0) + 1 } }"},
  expires:"in 8 minutes"});

// 3) at: proves one-shot
await tools.automation.create({name:"test-at-oneshot",
  trigger:{type:"at", at:"in 1 minute"},
  action:{type:"shell", command:"echo oneshot >> /tmp/opencode/automation-test.log"}});
```

ตรวจ:
```js
const l = await tools.automation.list({});
// ดู runCount, lastOutcome, lastRunAt, nextDueAt, state
```
```bash
cat /tmp/opencode/automation-test.log      # ต้องมีบรรทัดเวลาเพิ่มขึ้น
```

**ลบให้หมดหลังทดสอบ** (อย่าทิ้ง test ไว้ใน DB):
```js
await tools.automation.delete({id: "aut_..."});
```

**ห้ามทดสอบด้วย `prompt` เป็นตัวแรก** — กิน token + อาจค้าง permission

## 7️⃣ ผลทดสอบจริง 2026-11-30 (หลักฐาน)

สร้าง 3 ตัวที่ 12:10:20 (+07) · due 12:11:20 · pause 12:11:30–12:12:54 · resume · delete 12:14:13

| ตัว | ผลที่คาด | ผลจริง |
|:--|:--|:--|
| `test-shell-tick` (every 60s) | log มีเวลาเพิ่มทุกนาที | `fired` 12:11:20 → (paused) ไม่ยิง 12:12:20 → `fired` 12:13:20 · **runCount 2** · log 3 บรรทัด |
| `test-code-state` (every 60s) | `state.n` เพิ่มขึ้น | `state: {"n":1}` → `{"n":2}` · runCount 2 |
| `test-at-oneshot` (at +1m) | `status: done`, runCount 1 | **done** · `fired` 12:11:20 · runCount 1 |

**บทเรียนที่ยืนยันด้วยตาจริง:**
1. **pause ไม่ชดเชย** — ปิดตอน due 12:12:20 แล้ว resume → `nextDueAt` กระโดดไป 12:13:20 (ไม่มี backlog)
2. **`at` จบตัวเอง** — หลังยิงครั้งเดียว `status: done` · `nextDueAt` หายไป
3. **`lastOutput` ของ shell** = `"Exit code: 0\n(no output)"` → debug ได้โดยไม่ต้องเปิด log ระบบ
4. **เวลาใน list เป็น +07** (`Asia/Bangkok`) แม้ไม่ได้ระบุ `tz` ใน trigger
5. **state เป็น JSON จริง** — เก็บ object ข้ามรอบได้
6. **ลบแล้วหายจาก DB จริง** — `delete` คืน `removed: true`, list เหลือ 0


## 8️⃣ Pitfalls checklist

- [ ] ปิด Desktop → automation ไม่ยิง (ตรวจ `opencode service status` ก่อนสรุปว่า "พัง")
- [ ] อย่าตั้งซ้ำกับ cron/loop_runner ที่ทำงานเดียวกัน
- [ ] `prompt` ที่ต้องขอ permission จะค้าง → ออกแบบ action ให้ non-interactive
- [ ] `prompt` กิน token แต่**ไม่ผ่าน** token ledger ของเรา → ตรวจ `bus/system/token-ledger.jsonl` แยก
- [ ] automation เก็บใน DB → **ไม่อยู่ใน git**: บันทึกสิ่งที่สร้างใน `brain/NEXT.md` หรือ `docs/` ด้วย
- [ ] `event` trigger ต้องมี server ที่ประกาศ event จริง — ถ้าไม่มี จะสร้างไม่ผ่าน
- [ ] `expires` ควรใส่ทุกครั้งสำหรับ test (กันของค้างใน DB)

## 9️⃣ Tool API quick reference

| tool | ใช้ทำอะไร |
|:--|:--|
| `automation.create({name, trigger, action, expires?})` | สร้าง → คืน `id` (`aut_…`) + `nextDueAt` |
| `automation.list()` | ดูทั้งหมด + `now` (UTC) + `runCount`/`lastOutcome`/`state` |
| `automation.pause({id})` / `resume({id})` | หยุด/ทำต่อ (เก็บค่า) |
| `automation.delete({id})` | ลบถาวร |

> UI: Desktop → แท็บ Automations → `New automation` (เขียนเป็นภาษาธรรมชาติได้)
> ตัวเดียวกันแต่คนละทาง — ใช้ tool เมื่อต้องการความแม่นยำ/ทำเป็นชุด

## 🔗 Related

- `skills/@axis/coo/daily-ops` — งานประจำวัน
- `loop_runner/` — scheduler ฝั่ง OS (งานที่ต้องมีหลักฐาน)
- `brain/NEXT.md` — บันทึก automation ที่สร้างไว้จริง
