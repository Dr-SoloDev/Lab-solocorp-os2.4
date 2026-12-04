# NEXT — ค้างอยู่ตรงไหน เริ่มต่อตรงไหน

> อัปเดตทุกครั้งก่อนเลิกงาน อ่านทุกครั้งตอนเริ่มงาน (`/bootstrap` แล้วเปิดไฟล์นี้)
> กฎ: สั้น ตรงจุด มี commit hash + คำสั่งรันต่อเสมอ

## 🪪 RESUME CARD — 2026-12-01 (อ่าน 30 วินาทีนี้พอ)

| | |
|:--|:--|
| `origin/main` | **`c6ec8ac`** (Web3 D4 PASSED + wiring merged) |
| Operational (9) | CTO · COO · CFO · Sales · Content · Product · Legal · CMO · **Web3** |
| Planned (1) | Support |
| Registry / servers | 12 modules · 11 opencode servers (10 enabled) |
| กติกาเหล็ก | **1 MCP = 1 แผนก** (ADR-041) · branch protection require Tests+Config Lint · Sellbird = AGPL (ideas only) · test knob (`*_NOW`) ห้ามใช้ prod · Sales/pre-send = advisory ไม่ส่ง |
| ถัดไป | **Support** (planned ตัวสุดท้าย) หรือ SOL experiment เมื่อ trigger ครบ · MKX-T รอ Owner เลือกโหมด A/B/C |
| SOL trigger | ✅ CFO D4 · ⏳ 7 วันไม่มี P0 · ⏳ ledger ตรง 1 เดือน |

**คำสั่งเริ่มงาน:**
```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
pytest tests/ central_bus/tests/ -q          # 1700 passed baseline
python scripts/validate-opencode-config.py   # OK
python scripts/verify-<dept>.py              # ตามแผนกที่ทำ
```
**Ops ที่ต้องจำ:** หลังแก้ `opencode.jsonc` host อาจเหลือ MCP หลาย generation → `bash scripts/restart-mcp.sh --yes` แล้ว reconnect 8 servers (`opencode api post "/api/experimental/mcp/<s>/connect?location[directory]=$PWD"`)

## ⏰ Automation ที่ตั้งไว้ (2026-11-30)

| ชื่อ | id | ยิงเมื่อ | ทำอะไร |
|:--|:--|:--|:--|
| ~~`coo-resume-after-break`~~ | `aut_22c1f5d220018C19CUBIUUTu4j` | **ยิงแล้ว 30 พ.ย. 21:03** · หมดอายุ | ใช้แล้ว — ไม่ต้องตั้งซ้ำ |

- เก็บใน OpenCode DB (`~/.local/share/opencode/opencode.db`) — **ไม่อยู่ใน git** จึงบันทึกไว้ที่นี่
- `status: active` · `runCount: 0` · expires 22:03 +07 (กันค้าง)
- ถ้าไม่ต้องการแล้ว: `tools.automation.delete({id})` หรือ pause

## ✅ CURRENT STATE — 2026-11-30 (Phase 3/4 + rules/06 + Model health B/C ปิดครบ)

**สถานะ: ไม่มีงานค้างจากดีไซน์เดิม** — ทุกข้อที่ค้างไว้ปิดแล้ว

- `origin/main` = **`c6ec8ac`** (Web3 D4 PASSED + wiring merged)
- worktree หลัก = `chore/main-baseline` (merged `origin/main`) · `curious-nebula` = `main` @ `c6ec8ac` สะอาด · `brain/auto` @ `c6ec8ac`
- merge วันนี้: #57 `84d510b` · #58 `c42675c` · #59 `c43ff02` · #60 `b954009` · #61 `82b0dcd` · #62 `10dfbd4` · #63 `69c1fef` · #64 `79402b2` · #65 `b6c896e` · #66 `c2ce7c1`

### ปิดแล้ว (2026-11-30)

| งาน | หลักฐาน |
|:--|:--|
| **Phase 3** — `_BRAIN_DIRS` = `brain/`, `memory/`, `.claude/` | PR #64 · filter tests (bus/decisions ไม่ถูกเลือก) |
| **Phase 4** — `brain_merge` (2h) + drift detector | PR #64 · 6 tests (ff/diverged/conflict/drift/wrong branch) · prod smoke `nothing to merge` |
| **rules/06 §7** — automation success = exit code | PR #65 |
| **Model health B** — verify จริง 5/5 + monthly cron | `--verify-all` 5/5 · cron `0 9 1 * *` → `logs/model-health-verify.log` |
| **Model health C** — agent_worker cron ปิด | 4,429 รัน `processed 0` vs 1 รันมีงาน · queue served by pipeline_executor · backup `~/.opencode/crontab-before-levelbc-20261130.txt` |

### ops ปัจจุบัน (2026-11-30)

- brain loop → `~/.opencode/worktrees/brain-auto` (branch `brain/auto`) ผ่าน `SOLOCORP_REPO` + `SOLOCORP_BRAIN_BRANCH`
- `brain_merge` (2h) merge `brain/auto` → `main` · conflict/rejected push/drift = **FAIL**
- watchdog ตรวจชื่อโมเดลทุก 5 นาที · ตรวจจริงเดือนละครั้ง (วันที่ 1, 09:00)
- `agent_worker` cron ปิด (เปิดคืน = uncomment บรรทัดใน crontab)
- backups: `~/.opencode/crontab-backup-20261130.txt` (ก่อน pin) · `~/.opencode/crontab-before-levelbc-20261130.txt` (ก่อน B/C)


### CTO MCP + Department runtime ปิดแล้ว (2026-11-30)

| งาน | หลักฐาน |
|:--|:--|
| **CTO MCP เคยเป็น shell** — ไม่มีโค้ดไหนเขียน `tool_calls`/`build_artifacts`/`qa_evidence`; `qa_run_test` คืน "passed" โดยไม่รันอะไร; health hardcode | PR #69 |
| recorder ครอบทุก tool → 1 แถว/ครั้ง (input/output/status/error) · `not_implemented` ไม่ถูกกลบ | `axis_mcp/cto/shared/recorder.py` · 3 tests |
| `qa_run_test` รัน pytest จริงจาก allowlist `config/cto-qa-suites.json` + evidence sha256 + แถว `qa_evidence` | exit 0 · ไฟล์ตรง hash |
| `architect_pipeline_define` persist + `architect_pipeline_get` | `central_bus/cto-pipelines.json` |
| `engineering_build_*`/`code_review` = `not_implemented` (ไม่แกล้ง ok) · เพิ่ม `engineering_register_artifact` | 4 tests |
| `unified_technical_health` probe DB + cache + usage — **fail ได้** | `checks: db/cache/modules` |
| generic `departments` MCP — identity/roster/module/bus I/O ครบ 21 แผนก | `axis_mcp/departments/department_mcp.py` · `profile_data.py` |
| registry 5 → 9 modules (+`departments`, `product`, `legal`, `cto`) · heartbeat 9/9 connected | `config/module-registry.json` |
| `heartbeat()` ใช้ `portable_command()` → worktree ไม่มี `.venv` ไม่พังทั้งกระดาน | 9/9 connected |
| หลักฐานรวม | `scripts/verify-runtime-proof.py` → departments 21/21 · cto 15/15 · PASS · evidence `bus/evidence/runtime-proof-20261130T063545Z.json` |
| **ops gotcha:** `restart-mcp.sh --yes` แล้ว host ไม่ reconnect เอง | PR #70 · reconnect ด้วย `/api/experimental/mcp/<s>/connect?location[directory]=$PWD` |

> ยังไม่ผ่าน: CTO = D2 (ไม่ใช่ D3) · `engineering_build_*` ไม่ implement จริง · Desktop session ต้อง reconnect หลัง restart MCP


### CTO MCP — D3 ปิดแล้ว (2026-11-30)

| งาน | หลักฐาน |
|:--|:--|
| D1 (เดิมไม่มี — มีแต่ D1 ของ cto-triage) | `docs/certification/D1-cto-mcp.md` (PR #71) |
| D2 | `verify-runtime-proof.py --cto` **15/15** · `tests/test_cto_real.py` **15 passed** |
| **D3** — 33 เคส ผ่าน MCP stdio จริง ประกาศ expected ก่อนเรียก | `scripts/d3_cto_eval.py` · **33 PASS / 0 FAIL / 0 SKIP** · `docs/certification/D3-cto-2026-11-30.md` · `bus/evidence/2026-11-30/d3-cto/` |
| ผู้ตรวจอิสระ `pipeline-auditor` 3 รอบ → **PASS + เซ็น D3** | `checker-report-final.md` · replay exit 0 · 11/12 product hashes |
| ปิด finding F1 (A7 ยิงก่อนประกาศ) · F2 (R3 หลวม) · masking (R3 อ่าน DB ทั้งก้อน) | R3 scope `created_at >= run start` · mutate `engineering_module.py:48` → E4/Q3/R3 แดง |
| registry | `profiles/CERTIFICATION-REGISTRY.md` → cto MCP **D1–D4 ✅ ครบ** |

> ยังไม่รับรอง: `engineering_build_*` / `code_review` คืน `not_implemented` โดยเจตนา (E4–E6 ยืนยัน) · concurrency ไม่ได้ทดสอบ · D4 ยังไม่ทำ


### CTO MCP — D4 ปิดแล้ว (2026-11-30)

| งาน | หลักฐาน |
|:--|:--|
| Runbook rev2 | `docs/runbooks/CTO-MCP.md` — 4 คำสั่ง + ตัวเลข/exit code · stdio ตัวอย่าง · troubleshooting 9 อาการ · non-goals |
| ผู้ตรวจอิสระ `Reality Checker` (ไม่เคยเห็นงาน) | เดินตามโดยไม่ใบ้: **4/4 คำสั่ง exit 0** · `15 passed` · `15/15` · `VERIFY PASSED` · `33/33` · tree สะอาด |
| Finding ที่ผู้ตรวจจับได้ | **F1** §3 เดิม replay หลัง fresh eval → drift detector ไม่ทำงาน · **F2** อ้าง evidence dir ที่ยังไม่มี · **F3** `cd` path ตายตัว |
| ปิด finding | rev2: baseline จาก `git show HEAD:…` และ replay **ก่อน** fresh eval · mutated baseline (`A1 PASS→FAIL`) → exit 1 พิสูจน์ว่า detector ไม่หลอก |
| หลักฐาน | `bus/evidence/2026-11-30/d4-cto/` (report 2 รอบ + logs 14 ไฟล์) |
| PR | #72 (merged `c5e570f`) |



### COO — D1 + D2 ปิดแล้ว (2026-11-30)

| งาน | หลักฐาน |
|:--|:--|
| Owner อนุมัติ charter | `docs/plans/COO-CHARTER-v1.0.md` **APPROVED** · decision matrix (อนุมัติโดยข้อยกเว้น) |
| D1 scope | `docs/certification/D1-coo-mcp.md` — 7 tools · hard stops · orchestrator เป็น function ใต้ COO (B2) |
| D2: busd บังคับกฎ (B1b) | `handoffs` table + `/v1/handoff` (policy/create/list/get/ack/sla) + `/v1/escalations` |
| D2: COO MCP | `axis_mcp/coo.py` — ไม่ถือไบต์ artifact · bus ล่มรายงานไม่ throw |
| หลักฐาน D2 | `scripts/verify-coo.py` **13/13 · exit 0** · `bus/evidence/2026-11-30/d2-coo/` |
| tests | handoff 15 + coo 9 · full suite **1624 passed** |
| D3: 27 เคส ผ่าน MCP + busd จริง | `scripts/d3_coo_eval.py` **27 PASS / 0 FAIL** · `docs/certification/D3-coo-2026-11-30.md` · `bus/evidence/2026-11-30/d3-coo/` |
| ผู้ตรวจอิสระ 2 รอบ → PASS | รอบ 1 **NEEDS WORK** (evidence ข้าม tree) → re-run บน branch 8/8 hashes → รอบ 2 PASS · sign-off ใน §8 |
| D4 runbook + ผู้ตรวจอิสระ 3 รอบ | `docs/runbooks/COO-MCP.md` · `Reality Checker` **4/4 exit 0** · sign-off ใน §10 · `bus/evidence/2026-11-30/d4-coo/` |
| **COO ครบ D1–D4** | registry: coo MCP D1✅ D2✅ D3✅ **D4✅** |
| PR | #74 (D2) + #75 (D3) + #76 (D4) merged `ce78606` |

**Wiring ปิดแล้ว (2026-11-30):** registry 8 modules · opencode 7 servers · COO operational (5 dept)
· busd รีสตาร์ท (user unit) → `/v1/handoff/policy` = 5 แผนก · heartbeat 8/8 · D2 13/13 · D3 27/27
· **live check จาก session:** `coo_bus_policy` = handoff/1 (5 dept) · `coo_daily_digest` = ok (queue 0)

**Security debt ปิดแล้ว (2026-11-30):** busd บังคับ scope `admin/control/dept/readonly` —
dept ส่งได้เฉพาะจากตัวเอง · ack เฉพาะผู้รับ · SLA เฉพาะ control/admin · readonly เขียนไม่ได้
(`central_bus/tests/test_handoff_auth.py` 9 tests) · busd รีสตาร์ทแล้ว · unauth = 401
**Dept keys ออกแล้ว (2026-11-30 21:04 +07):** 5 คีย์ (coo=control, อื่น ๆ=dept)
เก็บที่ `~/.hermes/solocorp/dept-keys-20261130T140408Z.json` (0600) — **ห้าม commit/พิมพ์เต็ม**
live test: dept ส่งเอง 200 · ปลอมเป็น cto 403 · อ่าน SLA 403 · control 200 · cleanup แล้ว

**Org view ปิดแล้ว (PR #80):** `departments.department_list` = 5 operational + 5 planned + functions
(ไม่นับ 21 profile เป็นแผนก) · ลบ handoff envelope ที่หลุดเข้า git 36 ไฟล์ + gitignore

**CFO D2 ปิดแล้ว (PR #82):** `finance/` contract (budget/subscriptions/expenses) +
`axis_mcp/departments/cfo_mcp.py` 6 tools (read-only) + `scripts/verify-cfo.py` **12/12** +
`tests/test_cfo_mcp.py` 14 tests · full suite **1654 passed**

**SOL treasury:** บันทึกเป็น PARKED variant B (investor/dividend · ไม่รู้ private key · แตะเงินไม่ได้)
พร้อมบันได devnet → mainnet ≤3,000 THB → revenue-linked · เริ่มเมื่อบ้านนิ่ง (CFO D4 + 7 วันไม่มี P0 + ledger ตรง 1 เดือน)

**CFO D3 ปิดแล้ว (PR #84):** 25 เคส · **เจอบั๊กจริง** (runway หาร cycle ที่ไม่รู้จักด้วย 12) + interlock test
· ผู้ตรวจ 3 รอบ (รอบ 1–2 = NEEDS WORK จริง: evidence ข้าม tree · interlock ปลอม · env pin ไม่ได้ต่อสาย)
· หลักฐาน `bus/evidence/2026-11-30/d3-cfo/` · registry: **CFO D1–D3 ✅**

**CFO D4 ปิดแล้ว (PR #85):** runbook `docs/runbooks/CFO-MCP.md` + `Reality Checker` 2 รอบ
· 4/4 คำสั่ง exit 0 · §8 no-write proof · F1/F2 (evidence อ้างก่อนมี · `.venv` symlink ไม่ถูก ignore) แก้แล้ว
· registry: **CFO D1–D4 ✅**

**CFO operational ปิดแล้ว (PR #86):** 6 operational · 4 planned · 9 modules · 8 servers
· heartbeat 9/9 · departments 21/21 · full suite 1655 · live `cfo_budget_status` 6 แผนก
· MCP generations ถูกรวมเหลือชุดเดียว (restart + reconnect 7 servers)

**Sales = แผนกแยก (Owner 2026-11-30):** ไม่ยุบรวม CMO — ชื่อเป็นสินทรัพย์แบรนด์
· catalog entry: `docs/showcase/SALES-DEPARTMENT-CATALOG.md` (one-liner + 6 clip hooks)
· สถานะจริง: planned · ยังไม่มี MCP → ถ้าจะให้ operational ต้อง D1–D4

**Sales D1+D2 ปิดแล้ว (PR #88):** `sales/` contract + `sales_mcp` 6 tools + harness **13/13** + 14 tests
· full suite **1669 passed** · `docs/certification/D1-sales-mcp.md`

**Sellbird analysis (PR #89):** `docs/plans/SELLBIRD-ANALYSIS-v0.1.md`
· **license = AGPL-3.0-only** (MIT เฉพาะ Harvey ≤0.3.x) → ห้าม copy โค้ด
· เก็บเป็น benchmark; borrow 3 patterns ใน Sales D3: `email_status` · `sales_pre_send_check` (advisory) · `sales_signals`

**Sales patterns ปิดแล้ว (PR #90):** `email_status` · `sales_pre_send_check` (advisory, send:false) · `sales_signals`
· harness **16/16** · tests **19** · full suite **1674** · ไม่มีโค้ด upstream (clean-room)

**✅ Process fix (2026-11-30):** เปิด branch protection บน `main` แล้ว —
require `Tests + Coverage Gate` + `Config Lint (skills / agents / permissions)`
· force-push / delete branch ปิด · admin ไม่ถูกบังคับ (Owner ยัง bypass ได้ถ้าจำเป็น)

**Sales D3 ปิดแล้ว (PR #91):** 31 เคส · ผู้ตรวจ 2 รอบ (รอบ 1 จับ guard หลอก: closed filter + truncate log)
· แก้ fixture ให้ mutation แดงจริง · registry: **Sales D1–D3 ✅**

**Sales D4 ปิดแล้ว (PR #92):** runbook + `Reality Checker` 2 รอบ · 4/4 exit 0
· F1 สำคัญ: §5 สัญญา field ที่ไม่มีบน error path → แก้แล้ว · registry **Sales D1–D4 ✅**

**Sales operational ปิดแล้ว (PR #93):** 7 operational · 3 planned · 10 modules · 9 servers
· heartbeat 10/10 · full suite 1674 · live sales pipeline 0 / signals 4 (honest)
· MCP generations เหลือ 8 process (1/server) · branch protection บล็อก merge ก่อน CI ผ่าน (ทำงานจริง)

**CMO D3 ปิดแล้ว — เซ็น PASS (PR #95, `5edb692`):** 52 เคส · mutation 8/8 · checker 3 รอบ
· รอบ 1 เจอ 5 blocking (NaN JSON, markdown injection, symlink, provenance, overwrite) → แก้
· รอบ 2 เจอ B-2 ยังรั่วผ่าน U+2028/2029/VT/FF + brand voice newline → แก้ด้วย splitlines + Cc/Zl/Zp
· รอบ 3 PASS: replay 52/52 · hashes ตรง · checker mutation MH/MI/MK แดงจริง
· full suite **1700 passed** · evidence `bus/evidence/2026-11-30/d3-cmo/` (report 1–3)
· CI: เพิ่มติดตั้ง `fonts-noto-core` (runner drift ทำ content tests แดงชั่วคราว)

**CMO D4 + wiring ปิดแล้ว (PR #96, `29c195e`):** runbook `docs/runbooks/CMO-MCP.md` + `Reality Checker` blind run
· 11 คำสั่ง → 10 × exit 0 + 1 × exit 1 (refusal ตามดีไซน์) · ทุกแถวตรง · restore clean
· operational **8** · planned **2** · 11 modules · 10 servers · live `cmo` tool: ok/8 specialists/restart_required false
· full suite **1700 passed** · F1 (วันที่ UTC) แก้ด้วย post-sign note

**Web3 D4 + wiring ปิดแล้ว (PR #99, `c6ec8ac`):** D3 55/55 · mutation 15/15 · checker 6 รอบ
· เจอ secret-persistence จริง (review log เขียน key) + formatting/whitespace/separator bypass → แก้จน PASS
· D4 runbook + Reality Checker blind: 9/10 exit 0 + 1 refusal ตามดีไซน์ · operational **9** · planned **1**
· D4 findings ค้าง (ไม่บล็อก): F1 D2 harness เขียนทับ tracked evidence · F2 verifier ไม่เทียบ tool/detail · F5 report ต้อง force-add
· full suite **1741 passed**

**ถัดไป:** **Support** (planned ตัวสุดท้าย) หรือ SOL experiment เมื่อ trigger ครบ · MKX-T (`/data/projects/mkx-t`) รอ Owner เลือก A/B/C

**SOL experiment trigger:** ✅ CFO D4 · ⏳ 7 วันไม่มี P0 · ⏳ ledger ตรง 1 เดือน

### Org model ล็อกแล้ว — 1 MCP = 1 แผนก (2026-11-30)

| งาน | หลักฐาน |
|:--|:--|
| Owner decision (L5) + ADR-041 | `decisions/ADR-041-one-mcp-one-department.md` |
| **Single source of truth** | `config/departments.json` — 5 operational · 5 planned · 7 function ใต้ CTO · support layers · bridge มีวันหมดอายุ |
| Guard กันตัวเลขเพี้ยน | `tests/test_departments_map.py` 8 tests (operational ต้องมี MCP · planned ห้ามมี · ห้าม module ที่ถูกยุบกลับมา · profile ครบ 21 · CTO ต้องถือ tech ครบ 7) |
| ถอดของซ้ำ | `engineering` + `qa` ออกจาก registry (**9 → 7**) |
| `departments` MCP | เปลี่ยนบทบาทเป็น org directory (read-only bridge, expires 2027-01-31) + รายงาน `classification` |
| INDEX/STATUS | ชี้ที่แผนที่ ไม่นับ 21 เอง |
| CI | PR #73 merged `711bd7c` · full suite **1599 passed, 1 skipped** |

**Operational (4):** CTO (ครอบ architect/engineering/design/ui/qa/neteng/cybersec) · Content · Product · Legal
**Planned (6):** COO · CFO · CMO · Sales · Support · Web3
**คิวถัดไป:** COO MCP D1→D4 (ยังไม่เริ่ม — รอเริ่มงานรอบใหม่) · คลังกำลังพลสำหรับ planned dept: `/home/drsolodev/projects/agency-agents`

### P0 house-audit ปิดแล้ว (2026-11-30)

| งาน | หลักฐาน |
|:--|:--|
| permission action `bash` → `shell` (36 กฎ) + ตัด `list`/`todowrite` | PR #67 · validator `permission-actions` 136 กฎ |
| skill ที่โฆษณาได้: 15 ตัวเดิมไม่มี description | เพิ่มครบ · validator `skill-description` 22 skills · server log `skills rescanned` 20 ตัว |
| CI config-lint warn-only → strict | `.github/workflows/ci.yml` |
| พิสูจน์กฎจริง (session ใหม่ 2.4.3) | `echo` ผ่าน · `git branch -D` + `rm -rf` ถูก **permission rejected** |
| ⚠️ session ที่เปิดอยู่ก่อนแก้ ยังใช้สิทธิ์ชุดเก่า | ต้องเปิดแชทใหม่/รีสตาร์ท service ถึงจะบังคับใช้ |


### P1 house-audit ปิดแล้ว (2026-11-30)

| งาน | หลักฐาน |
|:--|:--|
| `skills` config → V2 array (`.opencode/skills`, `skills/@axis`) | PR #68 |
| ลบ ID ชน: `cto-deploy` / `cto-smoke-test` (validator allowlist ว่าง + fail ถ้ามี entry ค้าง) | PR #68 |
| Skill ใหม่ 8 ตัว: permissions · snapshots · worktrees · references · plugins · context · attachments · cli | PR #68 · 25 manifests · 30 advertised |
| Canonical skills 17 → 25 | README + `docs/STATUS.md` |
| **Version alignment:** `~/.opencode/bin/opencode` → symlink `2.4.3` (Desktop bundle) | backup: `~/.opencode/bin/opencode-2.2.2.bak` · `opencode --version` = 2.4.3 |
| Model health ยัง 5/5 บน 2.4.3 (395 models, candidates 37) | `scripts/check-model-health.py` |

### ค้างต่อ (product — ไม่ใช่งานดีไซน์เดิม)

1. Real Content module E2E + independent app-shell D3/D4 (`docs/STATUS.md §4`)
2. CCP-01: รอ parent/student written approval + signed CLA
3. Concat render proof + degraded publication (NO-GO จนมี waiver)
4. เฝ้าผลรอบแรกของ cron ใหม่: `brain_merge` (ทุก 2 ชม.) และ monthly verify (1 ธ.ค. 09:00)
5. (optional) Model health chain ผ่านจริง 5/5; candidate 37 ตัวยังไม่เพิ่ม — เพิ่มเมื่อต้องการ
6. (optional) model chain refresh — 37 candidates ยังไม่เพิ่ม; 5/5 ที่มีอยู่ผ่านจริง
7. **COO MCP** — D1–D4 ✅ + wiring ✅ · operational แล้ว · ถัดไป per-dept API keys / CFO หรือ Sales
8. **engineering_build_*** — ยังไม่ implement จริง (คืน `not_implemented` + route) — ต้องมีการตัดสินใจว่าจะสร้าง codegen หรือไม่
9. **เก็บกวาด runtime labels** — `department_mcp` ยัง list 21 profile dirs (มี `classification` แล้ว) ให้เปลี่ยนเป็น org view เต็มรูปแบบในรอบถัดไป

### 🔁 หลัง restart MCP (2026-11-30)

`bash scripts/restart-mcp.sh --yes` จะ kill generation แต่ **host ไม่ reconnect เอง** — ต้องสั่งต่อ:

```bash
D=$PWD
for s in cto departments axis-status central-bus content-creator; do
  opencode api post "/api/experimental/mcp/$s/connect?location[directory]=$D"
done
opencode api get "/api/mcp?location[directory]=$D"   # ต้อง connected ครบ
```

### เริ่มงานครั้งหน้า

```bash
cd /data/projects/Lab-solocorp-os2.4 && git log --oneline -3   # ต้องเห็น 5edb692 หรือใหม่กว่า
crontab -l | grep -E "SOLOCORP_BRAIN|check-model-health|agent_worker"
```

**ห้าม:** apply patch jsonc parity ตรง ๆ (`bus/evidence/misty-cabin-wip/`) · re-enable `agent_worker` โดยไม่เช็ก queue ก่อน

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
