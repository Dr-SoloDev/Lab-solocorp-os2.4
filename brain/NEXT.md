# NEXT — ค้างอยู่ตรงไหน เริ่มต่อตรงไหน

> อัปเดตทุกครั้งก่อนเลิกงาน อ่านทุกครั้งตอนเริ่มงาน (`/bootstrap` แล้วเปิดไฟล์นี้)
> กฎ: สั้น ตรงจุด มี commit hash + คำสั่งรันต่อเสมอ

## 🅿️ PARKED — 2026-11-30 (อัปเดตหลัง merge PR #60)

**สถานะ: ไม่มีงานค้างกลางอากาศ** — ทุกอย่าง merge/commit/push แล้ว หรืออยู่ใน PR ที่รอ Owner

- `origin/main` = **`69c1fef`** (PR #63 brain/auto → main merged · sync แล้ว)
- worktree หลัก `/data/projects/Lab-solocorp-os2.4` = branch `chore/main-baseline` (merged `origin/main` แล้ว — ฐานเดียวกับ main)
- `curious-nebula` = branch `main` @ **`69c1fef`** สะอาด (ff แล้ว) · `brain/auto` @ `69c1fef`
- **brain loop ops pin แล้ว (2026-11-30):** worktree `~/.opencode/worktrees/brain-auto` (branch `brain/auto`) · cron env `SOLOCORP_REPO` + `SOLOCORP_BRAIN_BRANCH=brain/auto` · backup crontab: `~/.opencode/crontab-backup-20261130.txt`
- merge แล้ววันนี้: PR #57 `84d510b` · #58 `c42675c` · #59 `c43ff02` · #61 `82b0dcd` · #62 `10dfbd4` · **#60 `b954009`**

### รอ Owner ตัดสิน (ลำดับ)

1. **merge `brain/auto` → `main` เป็นรอบ** — ✅ sync แล้วครั้งแรก (PR #63) · ครั้งต่อไปเมื่อ `brain/auto` นำ main (ตรวจ: `git -C ~/.opencode/worktrees/brain-auto log --oneline origin/main..HEAD`)
2. **Phase 4** — merge loop (brain/auto → main อัตโนมัติ) + drift detector + alert
3. **Phase 3** — ตัด `bus/` (747 tracked) + `decisions/` (36 tracked) ออกจาก `_BRAIN_DIRS`
4. **กฎใหม่ `rules/06`** — "งานอัตโนมัติรายงานสำเร็จได้ต่อเมื่อมาจาก exit code + หลักฐาน"
5. **Model health Level B** — chain 5 ตัวอัปเดตล่าสุด 2026-11-13 · candidate 37 ตัว (รวม `opencode-go/deepseek-v4.1-flash` ที่ session นี้ใช้) → refresh + `--verify-all` รายเดือน
6. **Model health Level C** — `workers/` path idle (`processed 0 task(s)`) → จะเลิกใช้ไหม; ถ้าเลิก ปิด `agent_worker` cron + model check พร้อมกัน

### ทำเสร็จแล้ววันนี้ (2026-11-30)

- **PR #63 `69c1fef`** — sync `brain/auto` → main ครั้งแรก (operational note) · ทุก worktree ตรงกัน
- **PR #60 `b954009` + ops** — brain loop ปฏิเสธ branch ผิด / push ล้มดัง · cron ผูก worktree `brain/auto` · E2E: commit `d837348` ขึ้น `origin/brain/auto` สำเร็จ
- **PR #62 `10dfbd4`** — skill `@axis/platform/automations` (ทดสอบจริง 3 ตัว: fired · pause/resume · state · at→done · delete) + counts skills 16→17
- **PR #61 `82b0dcd`** — model health เลิก fail-open: ตรวจไม่ได้ → `ok=False` + `[FAIL]` + `ceo_alerts` (เดิม `[OK] 5/5` ทั้งที่ไม่ได้ตรวจ) · `TimestampedWriter` → watchdog log มีวันที่ทุกบรรทัด
- `tests/test_guard.py` date-flake (review_date ครบ 90 วันพอดี) แก้ใน PR #61
- creator drafts 21 ไฟล์ (`bus/media/creator/dr-solodev/2026-11-30/`) committed เป็น content — gate **ไม่ผ่าน** ห้ามโพสต์

### หลักฐานที่เก็บไว้

- rescue patch `curious-nebula`: `~/.opencode/rescue/curious-nebula-staged-20261129.patch` (sha256 `64567d13…`) ✅
- lock drift: PR #57 `84d510b` · PR #58 `c42675c`
- model health before/after: PR #61 `82b0dcd` (อยู่ใน PR body)
- scratch repo 4 เคสของ PR #60: ถูกลบแล้ว (tmp) — สร้างใหม่ได้จาก PR #60 body

### เริ่มงานครั้งหน้า (2 คำสั่ง)

```bash
cd /data/projects/Lab-solocorp-os2.4 && git log --oneline -3   # ต้องเห็น 69c1fef หรือใหม่กว่า
gh pr view 60 && gh pr checks 60                               # PR #60 ยังเปิดอยู่ไหม
```

**ห้าม:** merge PR #60 ก่อนตัดสินข้อ 2 · apply patch jsonc parity ตรง ๆ (`bus/evidence/misty-cabin-wip/`)

---

## 📚 ประวัติ (2026-11-19) — ห้ามใช้เป็นคำสั่ง

> ⚠️ เนื้อหาด้านล่างคือสถานะ ณ 2026-11-19 · เลข commit เก่าหมดแล้ว · คำสั่งในส่วนนี้ใช้ไม่ได้กับปัจจุบัน — ใช้ส่วน PARKED ด้านบนเท่านั้น


- `main` = `origin` = `canonical` = **`075f5b9`**
- CI เขียวทั้งคู่ · validator **20/20** · full suite **1354 passed**
- CTO กลับมาแล้ว (`cto` healthy) · manifest 87 agents · bootstrap **100/100**
- Stash ว่าง · worktree เหลือแค่ main/canonical/session ที่ใช้จริง
- `brain/NEXT.md` ไฟล์นี้ + `pending_next` คือตัวจริง — session-log เก่าอย่าไปขุด

### ⚠️ หลัง restart เครื่อง (2026-11-19)

MCP processes ตายหมดตอนปิดเครื่อง — host จะ spawn ใหม่เอง แต่ต้องตรวจ:

```bash
cd /data/projects/Lab-solocorp-os2.4
git log --oneline -1                    # ต้องเห็น 075f5b9
python3 scripts/session-bootstrap.py    # ต้องเขียว ไม่มี PRE-FLIGHT FAIL
opencode mcp list                       # ต้องเห็น cto ✓ connected (9 connected + 1 disabled)
python3 scripts/generate-specialist-manifest.py --check  # ต้อง up-to-date
```

ถ้า `cto` ไม่ขึ้น: `bash scripts/restart-mcp.sh` (dry-run ก่อน) → `--yes` → `opencode mcp list` อีกรอบ

### ทำเสร็จแล้ว (2026-11-19)

1. Preflight fix + test harness (`56555ac`, `4c137ed`)
2. Specialist roster 20 heads + 67 roles + manifest generator (`f7dd40c`→`25bd8c1`, `f7c59fb`)
3. CI debt 4 เทสต์ + `opencode.json:185` + INDEX content links (`0e01c65`, `5078c23`)
4. CTO rollback สะอาด (`d12a050` + ADR-038) → re-apply กลับ (`4f0b557` + ADR-039)
5. เคลียร์ค้างหมด: stash, patch, worktree เก่า, validator, naming (`01a40c3`, `a949834`)

### ค้างอยู่ ณ 2026-11-19 (ส่วนใหญ่ปิดแล้ว — ดู PARKED ด้านบน)

- [ ] `misty-cabin` ถูกลบแล้ว แต่ jsonc parity (env + 5 servers) ยังเป็นแค่ patch ใน `bus/evidence/misty-cabin-wip/` — ถ้าจะทำ ค่อยเปิด issue ใหม่ อย่า apply ตรง
- [ ] `brain/learnt.md` ใน canonical — auto-commit รายชั่วโมงเก็บเอง ไม่ต้องมือ
- [ ] `/tmp/opencode/*.txt` — ของ session อื่น ไม่ใช่ของเรา
- [ ] `02-coo` ผ่านแล้ว แต่ถ้า validator เพิ่มเกณฑ์ใหม่แล้วแดง ให้แก้ตาม pattern เดิม (ดู commit `a949834`)

### เริ่มงานครั้งหน้า ณ 2026-11-19 (ล้าสมัย)

```bash
cd /data/projects/Lab-solocorp-os2.4
git log --oneline -3              # ต้องเห็น a949834 บนสุด
python3 scripts/session-bootstrap.py   # ต้องเขียว ไม่มี PRE-FLIGHT FAIL
python3 scripts/generate-specialist-manifest.py --check  # ต้อง up-to-date
```

ถ้า 3 ข้อนี้ผ่าน = ต่อได้เลย ไม่ต้องย้อนอ่านอะไรทั้งนั้น
