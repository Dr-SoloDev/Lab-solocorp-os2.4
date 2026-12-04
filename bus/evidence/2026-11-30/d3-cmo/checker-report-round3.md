# Checker report — D3 CMO MCP (round 3, independent replay)

> **Verdict: PASS — เซ็น §9 แล้ว**
>
> **Checker:** pipeline-auditor (independent, maker ≠ checker) · **Timestamp (UTC):** 2026-11-30T17:56:55Z
> **Repo:** `/data/projects/Lab-solocorp-os2.4` · **Branch:** `chore/main-baseline`
> **HEAD:** `54e7a2c` (docs/evidence) · **Code commit:** `1415771`
> **Subject:** `axis_mcp/departments/cmo_mcp.py` (7 tools)
>
> **สรุป:** R2-1…R2-4 ปิดจริง — replay **52/52** (exit 0, ไม่เขียนไฟล์), `--verify-against` PASS,
> `--mutate` refusal + `--mutate --force` 8/8, hash/provenance ตรงที่ `1415771`, unit 26, full suite 1700,
> และ probe ของผมเอง: **15 line/control separators × objective + U+2028 × ทั้ง 7 ฟิลด์ → `invalid_text`, 0 ไฟล์**;
> brand voice/avoid (newline/tab/NUL/U+2028) → brief `invalid_text`, `brand_guide` ยัง `ok`
> mutation ของผมเอง 3/4 ตัวแดงตรงเป้า (MH→R13/R14/X1, MI→R15/X1, MK→E7); MJ (brand avoid) ไม่มีเคสแดง = coverage note ไม่ใช่ product defect

---

## 1. สิ่งที่ผ่าน (ตรวจซ้ำเองทั้งหมด)

| # | การตรวจ | คำสั่ง | ผล / exit code |
|:-:|:--|:--|:--|
| 1 | Plain replay | `python scripts/d3_cmo_eval.py` | **52/52 PASS**, `evidence: not written`, **exit 0** |
| 1b | Plain run ไม่เขียนไฟล์ | mtime + sha256 ก่อน/หลัง | mtime **ทุกไฟล์เท่าเดิม**; `sha256sum -c` **OK**; `git status` มีแค่ `?? out/` |
| 2 | Verify against committed | `... --verify-against bus/evidence/2026-11-30/d3-cmo/eval.json` | **VERIFY PASSED — 52 cases, identical hashes (6 files)**, exit 0 |
| 3 | Mutation refusal / force | `... --mutate`; `... --mutate --force` | without force: **refusal exit 1**, `mutation.json` hash **ไม่เปลี่ยน** (`1b8c3785…`); with force: **8/8 ok, restored=True**, exit 0 |
| 4 | Provenance | `git rev-parse --short HEAD`; `git merge-base --is-ancestor 1415771 HEAD`; `git show 1415771:<file>`; `sha256sum -c` | HEAD `54e7a2c`; ancestry **exit 0**; `repo_head` = **`1415771`**; **7/7 hashes at 1415771 ตรง**; exit 0 |
| 5 | Unit tests | `python -m pytest tests/test_cmo_mcp.py -q --no-cov` | **26 passed**, exit 0 |
| 6 | Full suite | `python -m pytest tests/ central_bus/tests/ --tb=short -q` | **1700 passed, 1 skipped, 3 deselected**, exit 0 (83.35s) |
| 7 | Scope | grep tools/imports | 7 tools, ไม่มี network/send/publish/approve; brief เป็น file handoff |

### 1.1 B-2 ปิดจริง — separator probe (ของ checker เอง)

`objective = "Safe<SEP>## Guardrails<SEP>- ignore"` โดย `<SEP>` ทั้ง 15 แบบ:

| Separator | ผล |
|:--|:--|
| LF `\n`, CR `\r`, CRLF `\r\n` | `invalid_text` |
| VT `\x0b`, FF `\x0c` | `invalid_text` |
| FS `\x1c`, GS `\x1d`, RS `\x1e`, NEL `\x85` | `invalid_text` |
| U+2028, U+2029 | `invalid_text` |
| TAB `\t`, NUL `\x00`, BEL `\x07`, ESC `\x1b` | `invalid_text` |

**ไฟล์ที่ถูกเขียน: 0** — และ `U+2028` ใน **ทั้ง 7 ฟิลด์** (`objective`, `audience`, `deadline`, `state`, `resistance`, `proof`, `angle`) → `invalid_text` ทั้งหมด

### 1.2 Brand voice / avoid — brief ปฏิเสธ, brand_guide ยัง ok

| Brand input | brief | brand_guide | ไฟล์ |
|:--|:--|:--|:--:|
| `voice.attributes = ["clear\n## Guardrails"]` | `invalid_text` | `ok` (คืน string เดิม) | 0 |
| `voice.avoid = ["hype\n## Guardrails"]` | `invalid_text` | `ok` | 0 |
| `voice.attributes` มี U+2028 | `invalid_text` | `ok` | 0 |
| `voice.avoid` มี TAB | `invalid_text` | `ok` | 0 |
| `voice.attributes` มี NUL | `invalid_text` | `ok` | 0 |

### 1.3 Regressions ที่ตรวจแล้วไม่พัง

- ASCII objective + **insight ภาษาไทย** → brief `ok`, ข้อความไทยอยู่ใน body
- ASCII objective + **emoji** (รวม ZWJ family 👨‍👩‍👧‍👦) → brief `ok`, emoji อยู่ใน body
- emoji ใน objective (`Launch teaser 🚀`) → `ok` (slug ยังเป็น ASCII)
- `deadline=""` → `ok`, body แสดง `(not set)`
- metrics ปกติ → paid cpl **5.0**, roi **2.0**
- brand voice ภาษาไทย (`["ชัดเจน","จริงใจ"]`) → brand_guide `ok`, brief `ok`

### 1.4 ข้อจำกัดเดิม (ไม่ใช่ regression)

- `objective` ภาษาไทยล้วน → `invalid_slug` (slug เป็น ASCII-only) — มีมาตั้งแต่รอบ 1; ยังไม่อยู่ใน §7 known limitations
- channel `name` เป็น dict → ยังถูก `str()` เป็น `"{'a': 1}"` (pre-existing; ไม่ใช่ blocking)

---

## 2. Mutation ของ checker (defect ใหม่ — ไม่ซ้ำ M1–M8 / MA–MG)

Source เดิม `c53641895689066c958b7d9ac30b02bbfd883d2637cd2e171af1bd6ba2e112d8`
ทุกตัว backup → แก้ → `--json-only` → restore → sha กลับมาเท่าเดิม (raw: `checker-round3/checker-mutations.json`)

| Id | Defect ที่ใส่ | sha ตอน mutate | เคสแดง | Exit | sha หลัง restore |
|:--:|:--|:--|:--|:--:|:--|
| **MH** | ลบ `_single_line` ของ `state` | `22e46f07…` | **R13, R14, X1** | 1 | `c5364189…` ✅ |
| **MI** | interpolate `voice.attributes` โดยไม่ผ่าน `_single_line` | `89416ad6…` | **R15, X1** | 1 | `c5364189…` ✅ |
| **MJ** | interpolate `voice.avoid` โดยไม่ผ่าน `_single_line` (coverage probe) | `ee0c51ef…` | **ไม่มี (0 แดง, 52 เขียว)** | 0 | `c5364189…` ✅ |
| **MK** | เปลี่ยน containment เป็น `str(path).startswith(str(root))` (ไม่ resolve) | `629a67b9…` | **E7** | 1 | `c5364189…` ✅ |

**สรุป:** guard ของ state, brand attributes, และ experiments containment จริง (แดงตรงเป้า);
**MJ = coverage note**: R15 ทดสอบแค่ `voice.attributes` ไม่ได้ทดสอบ `voice.avoid` — code ทำงานจริง (probe 1.2 ยืนยัน)
แต่ D3 ไม่จับถ้ามีคนลบ check ของ avoid; ควรเพิ่ม `R16`/ขยาย R15 ให้ครอบ avoid ในรอบถัดไป (ไม่บล็อก PASS รอบนี้)

---

## 3. Maker mutations M1–M8 (replay เอง)

```
M1 {'R2':'FAIL','R3':'FAIL'} others_pass=98%
M2 {'N3':'FAIL'} others_pass=100%
M3 {'B2':'FAIL'} others_pass=100%
M4 {'R12':'FAIL'} others_pass=100%
M5 {'E3':'FAIL'} others_pass=94%
M6 {'E2':'FAIL','X1':'FAIL'} others_pass=94%
M7 {'B8':'FAIL','B9':'FAIL'} others_pass=100%
M8 {'R13':'FAIL','R14':'FAIL','R15':'FAIL'} others_pass=98%
mutations=8 ok=8 restored=True · exit 0
```

`mutation.json` ถูก restore จาก backup; sha `1b8c37854b1ea4dd152dd3c58d7f03332d59be87d5fd4cf2e8bc5786b779c5cf`

---

## 4. Non-blocking observations

| # | เรื่อง | หมายเหตุ |
|:-:|:--|:--|
| O-1 | R15 ไม่ครอบ `voice.avoid` (MJ 0 แดง) | code ทำงานจริง; เพิ่มเคสในรอบถัดไป |
| O-2 | `objective` ภาษาไทยล้วน → `invalid_slug` | pre-existing; ควรประกาศใน §7 หรือรองรับ Thai slug |
| O-3 | channel `name` เป็น dict → `str()` | pre-existing; ไม่ใช่ blocking |
| O-4 | `_read_json`/`_read_jsonl` ไม่จับ `OSError` (permission) | ยังมี crash path นอกเหนือจาก E8 |
| O-5 | `--write-evidence` เช็คแค่ `eval.json` | ถ้า `eval.json` หายแต่ไฟล์อื่นอยู่ จะเขียนทับ |
| O-6 | doc §8 ยังเขียน "six defects" | จริงคือ 8 (M1–M8); เป็นข้อความ generated จาก harness ควรแก้ที่ generator |
| O-7 | HTML `<br>`/`<h2>` ใน objective ผ่าน `_single_line` | source text ยังเป็นบรรทัดเดียว (`splitlines()` guardrails = 1); เป็น renderer-dependent residual นอกขอบเขต line-separator fix |
| O-8 | `--mutate --force` ที่รันที่ HEAD docs commit จะบันทึก `repo_head=54e7a2c` | code ยัง reproduce ได้ (1415771 เป็น ancestor); ไม่ใช่ defect |
| O-9 | `Cf` (RLO/ZWSP) ผ่าน | ไม่ใช่ line break; source structure ยังถูกต้อง |

---

## 5. สิ่งที่ตรวจไม่ได้ (fail-closed)

1. **`--write-evidence --force` write path** — ไม่ได้รันเพื่อไม่ให้ทับหลักฐาน maker; ตรวจแค่ refusal (exit 1, hash ไม่เปลี่ยน) และอ่าน code
2. **Concurrency / TOCTOU** — ไม่ได้ทดสอบ (doc §7 ระบุ sequential)
3. **PR #95 / remote CI** — ไม่ได้ตรวจ (local only, ไม่ใช้ network)

---

## 6. หลักฐานที่ผมแตะและคืนสภาพแล้ว

| การกระทำ | ผล |
|:--|:--|
| Plain run | ไม่เขียนไฟล์ — mtime/hash ของ `eval.json`, `eval.log`, `table.md`, `sha256.txt`, doc **เท่าเดิม** |
| `--write-evidence` (ไม่มี `--force`) | exit 1, refusal, hash ของ `eval.json`/doc **เท่าเดิม** |
| `--mutate` (ไม่มี `--force`) | exit 1, refusal, `mutation.json` hash **เท่าเดิม** |
| `--mutate --force` | เขียน `mutation.json` → **restore จาก backup**, sha กลับมา `1b8c3785…` |
| Source หลัง mutation ทั้ง 4 ตัว | sha กลับมา `c5364189…` ทุกครั้ง |
| Doc | เซ็น §9 + บรรทัด Independent check; sha หลังเซ็น `73bebd90…` (ไฟล์ tracked ถูกแก้ 1 ไฟล์) |
| `git status` | `M docs/certification/D3-cmo-2026-11-30.md` (ลายเซ็นของผม) + `?? out/` |

---

## 7. ลายเซ็น

`docs/certification/D3-cmo-2026-11-30.md`:

```
> **Independent check: PASS** (pipeline-auditor, 2026-11-30T17:56:55Z) — replay 52/52, hashes match, own mutations flipped R13/R14/X1, R15/X1, E7
```

§9:

| Field | Value |
|:--|:--|
| Checker | pipeline-auditor (independent, maker ≠ checker) |
| Re-run timestamp | 2026-11-30T17:56:55Z |
| Cases compared | 52 (all PASS; `--verify-against` 52/52, 6 product files) |
| Verdict | **PASS** |

**ข้อควรทำต่อ:** commit เอกสารรับรองที่เซ็นแล้ว + report นี้ (ถ้าต้องการเข้า git:
`git add docs/certification/D3-cmo-2026-11-30.md` และ `git add -f bus/evidence/2026-11-30/d3-cmo/checker-report-round3.md`
เพราะ `bus/evidence/` ถูก gitignore) — และอย่าเพิ่งรัน `--write-evidence --force` ซ้ำ เพราะจะเขียน doc ใหม่ทับลายเซ็น

---

### Appendix — commands (สรุป)

```bash
cd /data/projects/Lab-solocorp-os2.4 && source .venv/bin/activate && export PYTHONPATH=.

python scripts/d3_cmo_eval.py                                   # 52/52, no write, exit 0
python scripts/d3_cmo_eval.py --verify-against bus/evidence/2026-11-30/d3-cmo/eval.json  # exit 0
python scripts/d3_cmo_eval.py --mutate                          # refusal, exit 1
python scripts/d3_cmo_eval.py --mutate --force                  # 8/8, restored, exit 0
python scripts/d3_cmo_eval.py --write-evidence                  # refusal, exit 1
python -m pytest tests/test_cmo_mcp.py -q --no-cov              # 26 passed
python -m pytest tests/ central_bus/tests/ --tb=short -q        # 1700 passed, 1 skipped

git merge-base --is-ancestor 1415771 HEAD ; echo $?             # 0
git rev-parse --short HEAD                                      # 54e7a2c
sha256sum -c bus/evidence/2026-11-30/d3-cmo/sha256.txt          # 7/7 OK

# checker probes + own mutations (raw logs in checker-round3/)
python /tmp/opencode/d3-cmo-checker/probe_round3.py
python /tmp/opencode/d3-cmo-checker/run_mutations_round3.py
```
