# NEXT — ค้างอยู่ตรงไหน เริ่มต่อตรงไหน

> อัปเดตทุกครั้งก่อนเลิกงาน อ่านทุกครั้งตอนเริ่มงาน (`/bootstrap` แล้วเปิดไฟล์นี้)
> กฎ: สั้น ตรงจุด มี commit hash + คำสั่งรันต่อเสมอ

## 🅿️ PARKED — 2026-11-30 (Owner พัก: "สมองตัน คิดไม่ออก")

**หยุดตรงนี้โดยไม่มีอะไรค้างกลางอากาศ** — ทุกอย่าง commit/push แล้ว หรืออยู่ใน PR ที่เปิดรอ

- `origin/main` = **`c43ff02`** (PR #59 brain sync merged)
- worktree หลัก `/data/projects/Lab-solocorp-os2.4` = branch **`chore/main-baseline`** @ **`6919d73`** (parking commit) · main line = `c43ff02`
- `curious-nebula` = branch `main` @ `c43ff02` สะอาด
- **PR #60 เปิดอยู่ ยังไม่ merge** (CI เขียวครบ) — `fix/loop: brain auto-commit fails loud on wrong branch or rejected push`
  https://github.com/Dr-SoloDev/Lab-solocorp-os2.4/pull/60
- worktree ของ PR #60: **ถูกลบแล้ว** (tmp ถูกเคลียร์) — สร้างใหม่: `git fetch && git worktree add /tmp/opencode/brain-loop-fix origin/fix/brain-auto-commit-fail-loud`

### รอ Owner ตัดสิน (เรียงตามลำดับ)

1. **merge PR #60 ไหม** — ถ้า merge: loop จะ "แดงดัง" ทุก 30 นาทีจนกว่าจะย้าย cron ไป worktree ที่ pin branch (นั่นคือพฤติกรรมที่ถูก)
2. **ops หลัง merge** — เลือก: (ก) worktree เฉพาะ `brain/auto` + `SOLOCORP_BRAIN_BRANCH` ใน crontab (แนะนำ) / (ข) ย้าย cron ไป worktree ที่ checkout `main` (ระวัง `state.db` หาย → loop อื่น due พร้อมกัน)
3. **Phase 3** — ตัด `bus/` (747 tracked files) + `decisions/` ออกจาก `_BRAIN_DIRS` ไหม
4. **Phase 4** — merge loop + drift detector + alert (ยังไม่เริ่ม)
5. **กฎใหม่ `rules/06`** — "งานอัตโนมัติจะรายงานสำเร็จได้ต่อเมื่อมาจาก exit code + หลักฐาน" (ยังไม่เขียน)

### หลักฐานที่เก็บไว้ (เผื่อต้องดูซ้ำ)

- scratch repo ทดสอบ 4 เคส: **ถูกลบแล้ว** (tmp) — สร้างใหม่ได้จาก PR #60 body (ตาราง 4 เคส)
- rescue patch ของ `curious-nebula`: `~/.opencode/rescue/curious-nebula-staged-20261129.patch` (sha256 `64567d13…c9dbf1`) — ✅ ยังอยู่
- หลักฐาน lock drift: PR #57 `84d510b` · PR #58 `c42675c` · PR #59 `c43ff02` — ✅ อยู่บน main ครบ

### ⚠️ ตรวจซ้ำ 2026-11-30 (หลังพัก 1 วัน)

- PR #60: ยัง **OPEN · CLEAN · MERGEABLE** · head `31513e0` · CI เขียวครบ — ไม่มีใครแตะ
- `origin/main` ยัง `c43ff02` · `curious-nebula` สะอาด · rescue patch sha256 ตรง
- **cron ยังรันอยู่** — รอบล่าสุด `2026-11-30 11:00`: daily_brief ✅ · news_daily ✅ (95 ข่าว) · creator_daily ✅ · media_daily ⏭ (flowkit refused) · pipeline_executor ⏭ (queue ว่าง) · brain_auto_commit ⏭ (1 change = `out/` ไม่ใช่ brain)
- **ของใหม่ที่ยังไม่ commit:** `bus/media/creator/dr-solodev/2026-11-30/` **21 ไฟล์** (creator_daily, gate ไม่ผ่าน 2–3 ข้อ — ห้ามโพสต์จนแก้)
- ⚠️ รอบ `brain_auto_commit` ถัดไป (~12:00) จะกวาด 21 ไฟล์นี้เข้า commit ในชื่อ "brain" เพราะ `bus/` ยังอยู่ใน `_BRAIN_DIRS` (นี่คือหลักฐานสดของ Phase 3) — และ push จะล้มเงียบ (โค้ดเก่า) → commit อยู่แค่เครื่อง ไม่หาย แต่เป็น drift

### เริ่มงานครั้งหน้า (2 คำสั่ง)

```bash
cd /data/projects/Lab-solocorp-os2.4 && git log --oneline -3   # ต้องเห็น 6919d73 (parking) หรือใหม่กว่า
gh pr view 60 && gh pr checks 60                               # ดูว่า PR ยังเปิด/เขียวอยู่ไหม
```

**ห้าม:** merge PR #60 ก่อนตัดสินข้อ 2 · apply patch jsonc parity ตรง ๆ (อยู่ใน `bus/evidence/misty-cabin-wip/`)

---

## สถานะล่าสุด (2026-11-19 ก่อน restart เครื่อง) — historical


- `main` = `origin` = `canonical` = **`075f5b9`**
- CI เขียวทั้งคู่ · validator **20/20** · full suite **1354 passed**
- CTO กลับมาแล้ว (`cto` healthy) · manifest 87 agents · bootstrap **100/100**
- Stash ว่าง · worktree เหลือแค่ main/canonical/session ที่ใช้จริง
- `brain/NEXT.md` ไฟล์นี้ + `pending_next` คือตัวจริง — session-log เก่าอย่าไปขุด

## ⚠️ หลัง restart เครื่อง (ทำตามนี้ก่อนเริ่มงาน)

MCP processes ตายหมดตอนปิดเครื่อง — host จะ spawn ใหม่เอง แต่ต้องตรวจ:

```bash
cd /data/projects/Lab-solocorp-os2.4
git log --oneline -1                    # ต้องเห็น 075f5b9
python3 scripts/session-bootstrap.py    # ต้องเขียว ไม่มี PRE-FLIGHT FAIL
opencode mcp list                       # ต้องเห็น cto ✓ connected (9 connected + 1 disabled)
python3 scripts/generate-specialist-manifest.py --check  # ต้อง up-to-date
```

ถ้า `cto` ไม่ขึ้น: `bash scripts/restart-mcp.sh` (dry-run ก่อน) → `--yes` → `opencode mcp list` อีกรอบ

## ทำเสร็จแล้ว (วันนี้)

1. Preflight fix + test harness (`56555ac`, `4c137ed`)
2. Specialist roster 20 heads + 67 roles + manifest generator (`f7dd40c`→`25bd8c1`, `f7c59fb`)
3. CI debt 4 เทสต์ + `opencode.json:185` + INDEX content links (`0e01c65`, `5078c23`)
4. CTO rollback สะอาด (`d12a050` + ADR-038) → re-apply กลับ (`4f0b557` + ADR-039)
5. เคลียร์ค้างหมด: stash, patch, worktree เก่า, validator, naming (`01a40c3`, `a949834`)

## ค้างอยู่ (ทำต่อรอบหน้า)

- [ ] `misty-cabin` ถูกลบแล้ว แต่ jsonc parity (env + 5 servers) ยังเป็นแค่ patch ใน `bus/evidence/misty-cabin-wip/` — ถ้าจะทำ ค่อยเปิด issue ใหม่ อย่า apply ตรง
- [ ] `brain/learnt.md` ใน canonical — auto-commit รายชั่วโมงเก็บเอง ไม่ต้องมือ
- [ ] `/tmp/opencode/*.txt` — ของ session อื่น ไม่ใช่ของเรา
- [ ] `02-coo` ผ่านแล้ว แต่ถ้า validator เพิ่มเกณฑ์ใหม่แล้วแดง ให้แก้ตาม pattern เดิม (ดู commit `a949834`)

## เริ่มงานครั้งหน้า (3 ขั้น)

```bash
cd /data/projects/Lab-solocorp-os2.4
git log --oneline -3              # ต้องเห็น a949834 บนสุด
python3 scripts/session-bootstrap.py   # ต้องเขียว ไม่มี PRE-FLIGHT FAIL
python3 scripts/generate-specialist-manifest.py --check  # ต้อง up-to-date
```

ถ้า 3 ข้อนี้ผ่าน = ต่อได้เลย ไม่ต้องย้อนอ่านอะไรทั้งนั้น
