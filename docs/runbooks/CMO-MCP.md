# CMO MCP — Runbook (D4)

> **เป้าหมาย:** ให้คน/agent อีกคน reproduce CMO MCP ได้จาก repo และได้ตัวเลขเดิม:
> **pytest 26 passed · D2 12/12 · D3 52/52 · mutation 8/8**
> **สถานะ:** D4 = เอกสารนี้ + ผลรันของผู้ตรวจอิสระ (§10)
> **อ่านคู่กับ:** `docs/certification/D1-cmo-mcp.md` · `docs/certification/D3-cmo-2026-11-30.md` · `marketing/README.md`

## 1. Purpose + scope

CMO MCP (มาร์ค) ให้ทิศทาง แบรนด์ และบรีฟจาก **ไฟล์จริง** ตาม contract ใน `marketing/`:

| Tool | ทำอะไร | เขียน |
|:--|:--|:--|
| `cmo_department_info` | head + specialist 8 คน + ขอบเขต | — |
| `cmo_brand_guide` | positioning/voice/links + `configured` flag | — |
| `cmo_content_brief` | บรีฟให้ Content (บังคับ insight 4 ข้อ) | `marketing/briefs/*.md` |
| `cmo_campaign_plan` | โครงแคมเปญ: ช่องทาง · phase · KPI | — |
| `cmo_channel_health` | ratio ต่อช่อง; `null` เมื่อส่วนหาร 0 | — |
| `cmo_seo_checklist` | checklist (advisory — ไม่ crawl) | — |
| `cmo_experiment_log` | บันทึก experiment | `marketing/experiments.jsonl` (append-only) |

**ไม่ทำ:** ผลิตสื่อ · ส่งข้อความ/อีเมล · เผยแพร่ · อนุมัติงบ (ส่ง CFO) · อนุมัติสัญญา (Legal) · แต่งตัวเลข · dark patterns

## 2. Prerequisites

- Python 3.12 + repo `.venv` · รันจาก **repo root** · `PYTHONPATH=.`
- **ถ้ารันจาก worktree** ที่ไม่มี `.venv`: `ln -s /data/projects/Lab-solocorp-os2.4/.venv .venv`
- **ไม่ต้องมี service ใด ๆ** — อ่าน/เขียนไฟล์เท่านั้น
- ข้อมูล: `marketing/brand.json` · `marketing/metrics.json` (tracked) · `marketing/briefs/` · `marketing/experiments.jsonl` (gitignored, ไม่บังคับ)
- `SOLOCORP_MARKETING_DIR` / `SOLOCORP_MARKETING_NOW` เป็น **test knob** ของ harness — **ห้ามตั้งใน production**

## 3. Install / verify (5 commands)

```bash
cd <repo-root>
source .venv/bin/activate && export PYTHONPATH=.

# 1) unit tests
python -m pytest tests/test_cmo_mcp.py -q -p no:cacheprovider --no-cov

# 2) D2 harness — temp marketing dir + pinned clock
python scripts/verify-cmo.py

# 3) replay เทียบ baseline ที่ commit ไว้ — ดึงจาก git ก่อน
git show HEAD:bus/evidence/2026-11-30/d3-cmo/eval.json > /tmp/cmo-d3-baseline.json
python scripts/d3_cmo_eval.py --verify-against /tmp/cmo-d3-baseline.json

# 4) fresh D3 — 52 เคส (plain run: ไม่เขียนทับหลักฐาน)
python scripts/d3_cmo_eval.py

# 5) mutation — ต้องปฏิเสธก่อน แล้วจึงบังคับ + คืนไฟล์
python scripts/d3_cmo_eval.py --mutate          # exit 1 (refusal)
python scripts/d3_cmo_eval.py --mutate --force  # 8/8
git checkout -- bus/evidence/2026-11-30/d3-cmo/mutation.json
```

| # | Command | Expected | Exit |
|:-:|:--|:--|:--:|
| 1 | pytest | `26 passed` | 0 |
| 2 | D2 harness | `12/12 checks passed` + `result: PASS` | 0 |
| 3 | replay vs committed baseline | `VERIFY PASSED — 52 cases reproduced` (6 files; harness excluded) | 0 |
| 4 | fresh D3 | `cases=52 pass=52 fail=0` + `result:   PASS` + `evidence: not written` | 0 |
| 5а | `--mutate` (ไม่ force) | `refusing to overwrite … — use --force` | 1 |
| 5б | `--mutate --force` | `mutations=8 ok=8 restored=True` + `result: PASS` | 0 |

> ⚠️ **ลำดับสำคัญ:** replay (ข้อ 3) **ก่อน** fresh eval (ข้อ 4) — baseline ต้องมาจาก `git show HEAD:…` เท่านั้น
> ข้อ 2 เขียน evidence D2 ใหม่ (`bus/evidence/<today>/d2-cmo/`) — ถ้าเป็นไฟล์ tracked ให้ `git checkout --` ก่อน commit
> ข้อ 4 **ไม่เขียนไฟล์** โดยดีไซน์ (เช็กเกอร์รอบ 1 บังคับ) · การบันทึกหลักฐานทำด้วย `--write-evidence` เท่านั้น และปฏิเสธถ้ามีอยู่แล้วโดยไม่มี `--force`
> **อย่ารัน `--write-evidence --force` หลัง D3 ถูกเซ็น** — จะเขียนทับ doc ที่มีลายเซ็น

## 4. MCP client (stdio)

ยัง**ไม่ wiring** ใน `opencode.jsonc` (D4 รับรองการรัน/ตรวจ; wiring เป็นขั้นถัดไป) — fragment สำหรับ client อื่น:

```jsonc
"cmo": {
  "type": "local",
  "command": ["<repo>/.venv/bin/python3", "-m", "axis_mcp.departments.cmo_mcp"],
  "cwd": "<repo>",
  "disabled": false
}
```

Manual stdio:

```bash
PYTHONPATH=. .venv/bin/python3 - <<'PY'
import json, subprocess
p = subprocess.Popen([".venv/bin/python3", "-m", "axis_mcp.departments.cmo_mcp"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    text=True, bufsize=1)
def send(o):
    p.stdin.write(json.dumps(o, separators=(",", ":")) + "\n"); p.stdin.flush()
send({"jsonrpc":"2.0","id":1,"method":"initialize","params":{
      "protocolVersion":"2024-11-05","capabilities":{},
      "clientInfo":{"name":"cmo-runbook","version":"1.0"}}})
json.loads(p.stdout.readline())
send({"jsonrpc":"2.0","method":"notifications/initialized"})
send({"jsonrpc":"2.0","id":2,"method":"tools/call",
      "params":{"name":"cmo_department_info","arguments":{}}})
r = json.loads(p.stdout.readline())["result"]
payload = json.loads(r["content"][0]["text"])
print(payload.get("status"), len(payload.get("specialists") or []), payload.get("error"))
p.stdin.close(); p.wait(timeout=10)
PY
```

ต้องได้ `ok 8 None`

## 5. Reading the output

| `error` | ความหมาย | ทำอะไร |
|:--|:--|:--|
| `missing_data` | ไฟล์ใน contract ไม่มี | สร้าง/ตรวจ `marketing/brand.json` หรือ `metrics.json` |
| `invalid_data` | ไฟล์เสีย/รูปผิด (รวม element ไม่ใช่ string, metric ไม่ใช่ตัวเลข/ติดลบ/ซ้ำช่อง) | `python -m json.tool marketing/brand.json` |
| `invalid_text` | ข้อความบรีฟมี line/control separator | ส่งหนึ่งบรรทัดต่อฟิลด์ |
| `invalid_path` | path ออกนอก marketing root (symlink) | ตรวจ `briefs/` และ `experiments.jsonl` |
| `write_failed` | เขียน experiment log ไม่ได้ | ตรวจสิทธิ์/ชนิดไฟล์ |
| `missing_objective` / `missing_audience` | บรีฟไม่มีหัวข้อ/ผู้ฟัง | เติมให้ครบ |
| `missing_insight` | ขาด insight (มี `missing: [...]` บอกว่าขาดข้อไหน) | เติม state/resistance/proof/angle |
| `invalid_format` | format นอกลิสต์ | clip · post · article · email · landing |
| `invalid_slug` | objective แปลงเป็น slug ไม่ได้ | ต้องมีอักษร a-z/0-9 (objective ภาษาไทยล้วนยังไม่รองรับ) |
| `missing_field` | campaign plan ไม่มี goal/audience | เติมให้ครบ |
| `invalid_metric` | metric ติดลบ | แก้ตัวเลข |
| `invalid_decision` | experiment decision ผิด | adopt · iterate · stop |
| `note_too_long` | note เกิน 800 ตัวอักษร | ย่อ |

`cmo_content_brief` — สำเร็จคืน `status:"ok"` + `path` + `sha256` + `handoff: Content Creator`
· `missing_insight` คืน `missing` เป็น list เสมอ — client ต้องอ่าน `missing` ก่อนเดา
· `cmo_brand_guide` คืน `configured:false` + `note` เมื่อ Owner ยังไม่กรอก positioning/value_props (ไม่ใช่ error)
· `status:"ok"` = call ทำงานจบ — ไม่ได้แปลว่า brief ถูกอนุมัติ; Content ต้องผลิตและผ่าน publish gate ของแผนกตัวเอง

## 6. Troubleshooting (symptom → cause → action)

| อาการ | สาเหตุ | ทำอะไร |
|:--|:--|:--|
| `missing_data` ทั้งที่ไฟล์อยู่ | ชี้ `SOLOCORP_MARKETING_DIR` ผิด | ใช้ repo root หรือตรวจ env |
| brand guide คืน `configured:false` | positioning/value_props ว่าง | Owner กรอก `marketing/brand.json` |
| brief ถูกปฏิเสธ `invalid_text` | มี `\n` / `\u2028` / tab ในฟิลด์ | ส่งหนึ่งบรรทัด |
| brief ถูกปฏิเสธ `invalid_path` | `briefs/` เป็น symlink ออกนอก root | ทำให้เป็นโฟลเดอร์จริง |
| channel ratio เป็น `null` | ส่วนหารเป็น 0 (reach/leads/spend) | ถูกต้อง — ไม่ใช่บั๊ก |
| experiment append ไม่ได้ | `experiments.jsonl` เป็น dir/symlink นอก root | ตรวจชนิดไฟล์ |
| D3 ตัวเลขเปลี่ยนข้ามวัน | ปกติไม่เกิด (pin clock) — ถ้าเกิด env หลุด | ตรวจ `SOLOCORP_MARKETING_NOW` ใน harness |
| `No such file or directory` ตอน source | worktree ไม่มี `.venv` | symlink (§2) |

**คืน worktree หลัง replay:**

```bash
git status --short
git checkout -- bus/evidence/2026-11-30/d2-cmo bus/evidence/2026-11-30/d3-cmo docs/certification/D3-cmo-2026-11-30.md
```

## 7. Adding data (ทำอย่างปลอดภัย)

1. **แบรนด์:** `marketing/brand.json` — Owner กรอก positioning/value_props/voice (ทุก element เป็น string, one line)
2. **ตัวเลขช่องทาง:** `marketing/metrics.json` — ตัวเลขจริงเท่านั้น; จำนวนเต็ม ≥0; ชื่อช่องห้ามซ้ำ; ไม่มี NaN/Infinity
3. **บรีฟ:** ใช้ `cmo_content_brief` (บังคับ insight 4 ข้อ) — ห้ามเขียนไฟล์เอง
4. **Experiment:** ใช้ `cmo_experiment_log` (append-only) — ห้ามแก้ประวัติ
5. รัน `pytest tests/test_cmo_mcp.py` + `scripts/verify-cmo.py`

## 8. Non-goals — สิ่งที่ runbook นี้ **ไม่** รับรอง

- **ไม่มีการผลิตสื่อ/เผยแพร่** — CMO ส่งบรีฟให้ Content ผ่านไฟล์เท่านั้น
- ไม่ส่งข้อความ/อีเมล และไม่แตะ platform API (metrics มาจากไฟล์)
- ไม่อนุมัติงบ (CFO) หรือสัญญา (Legal)
- concurrency ไม่ได้ทดสอบ
- **ยังไม่ wiring** (registry/opencode) — เป็นขั้นถัดไปหลัง D4
- HTML tags ในข้อความ (เช่น `<br>`) ผ่าน single-line check — source text ยังบรรทัดเดียว; การ render ขึ้นกับ client

## 9. Replay evidence

| สิ่ง | ที่อยู่ |
|:--|:--|
| D2 (12/12) | `bus/evidence/2026-11-30/d2-cmo/` |
| D3 (52 cases) | `bus/evidence/2026-11-30/d3-cmo/{eval.json,eval.log,sha256.txt,table.md}` |
| Mutation (8 defects) | `bus/evidence/2026-11-30/d3-cmo/mutation.json` |
| D3 ผู้ตรวจ 3 รอบ | `bus/evidence/2026-11-30/d3-cmo/checker-report*.md` + `checker*/` |
| D4 ผลรันของผู้ตรวจ | `bus/evidence/2026-11-30/d4-cmo/` — ผู้ตรวจสร้างตอนรัน; มาพร้อม commit ที่เซ็น ไม่ใช่ commit ของ runbook |

## 10. Sign-off (ผู้ตรวจ ≠ ผู้ทำ)

| Field | Value |
|:--|:--|
| Verifier | `Reality Checker` subagent — independent session (อ่านเฉพาะ runbook นี้ก่อนรัน) · รัน 2026-12-01 01:06 +07 = 2026-11-30 18:06 UTC |
| Commit ที่ตรวจ | `27725aa` — `docs(cmo): D4 runbook — reproduce 26 tests, 12/12 D2, 52/52 D3, 8/8 mutation` |
| คำสั่งที่รัน + exit code | 11 คำสั่ง → **10 × exit 0**, 1 × exit 1 (ตามดีไซน์) · `pytest` 0 → `26 passed` · `verify-cmo.py` 0 → `12/12` + `result: PASS` · `git show HEAD:…eval.json` 0 · `--verify-against` 0 → `VERIFY PASSED — 52 cases` (6 files) · fresh D3 0 → `cases=52 pass=52 fail=0` + `evidence: not written` · `--mutate` **1** → `refusing to overwrite … use --force` · `--mutate --force` 0 → `mutations=8 ok=8 restored=True` · `git checkout -- …mutation.json` 0 |
| §4 snippet | รัน verbatim → `ok 8 None`, exit 0 |
| Restore | §6 `git checkout -- bus/evidence/2026-11-30/{d2,d3}-cmo docs/certification/D3-cmo-2026-11-30.md` exit 0 → `git status --short` เหลือ `?? out/` เท่านั้น (มีอยู่ก่อนรัน) · `sha256sum -c …/sha256.txt` 7/7 OK |
| Findings | ไม่มี deviation ต่อตาราง Expected (§3 ทุกแถว + §4 ตรงเป๊ะทั้งข้อความ/ตัวเลข/exit code) · **F1 (เอกสาร, ไม่บล็อก):** harness ใช้ **วันที่ UTC** (`datetime.now(timezone.utc)`) เป็นชื่อโฟลเดอร์ evidence แต่ §6 restore hard-code `2026-11-30` → ผู้ตรวจที่รันหลัง 00:00 UTC (≥07:00 local) จะได้ `bus/evidence/<วันใหม่>/{d2,d3}-cmo/` ที่ §6 ไม่ได้ checkout คืน ทำให้ end-state "เหลือ `?? out/`" ไม่จริง · **F2:** `sha256.txt` มี 7 ไฟล์ แต่ replay เทียบ 6 (ตัด harness ตัวเอง) — ตรวจ 7/7 ด้วย `sha256sum -c` แล้ว OK · **F3:** `eval.json` ที่ commit ผลิตที่ `1415771` (ancestor ของ `27725aa`) — replay ที่ `27725aa` ให้ verdict/hash เดิม |
| Verdict | **PASSED** ที่ `27725aa` — หลักฐานเต็ม: `bus/evidence/2026-11-30/d4-cmo/report.md` |

### Post-sign note (maker — ไม่กระทบผลตรวจ)

- **F1 (ที่อยู่หลักฐานตามวันที่ UTC):** §6 hard-code `2026-11-30` แต่ harness ตั้งชื่อโฟลเดอร์ด้วย **วันที่ UTC ของตอนรัน** — ถ้ารันหลัง 00:00 UTC ให้ดูชื่อวันจากผลลัพธ์ (`evidence: bus/evidence/<วัน>/d2-cmo`) แล้ว `git checkout -- bus/evidence/<วัน>/d2-cmo bus/evidence/<วัน>/d3-cmo docs/certification/D3-cmo-2026-11-30.md` (doc D3 ไม่ขึ้นกับวัน) หรือ `git checkout -- bus/evidence` เฉพาะไฟล์ที่ tracked
- **F2/F3** เป็นคำอธิบายของหลักฐานเดิม ไม่ต้องแก้: `sha256.txt` ครอบ 7 ไฟล์ (harness ตัดตัวเองตอน replay) และ `eval.json` ผลิตที่ `1415771` ซึ่งเป็น ancestor ของ `27725aa` — replay ให้ verdict/hash เดิม
