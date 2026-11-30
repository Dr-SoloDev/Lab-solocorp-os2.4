# Web3 MCP — Runbook (D4)

> **เป้าหมาย:** ให้คน/agent อีกคน reproduce Web3 MCP ได้จาก repo และได้ตัวเลขเดิม:
> **pytest 33 passed · D2 12/12 · D3 55/55 · mutation 15/15**
> **สถานะ:** D4 = เอกสารนี้ + ผลรันของผู้ตรวจอิสระ (§10)
> **อ่านคู่กับ:** `docs/certification/D1-web3-mcp.md` · `docs/certification/D3-web3-2026-11-30.md` · `web3/README.md`

## 1. Purpose + scope

Web3 MCP (อัยวา) ให้คำตอบเรื่อง on-chain **จากไฟล์ที่มนุษย์ยืนยัน** แบบ offline — ไม่มี key, ไม่มี RPC, ไม่เซ็น, ไม่ส่ง:

| Tool | ทำอะไร | เขียน |
|:--|:--|:--|
| `web3_department_info` | head + specialist 4 คน + hard stops | — |
| `web3_address_check` | ตรวจ EVM (40 hex) / Solana (base58 32 bytes) + ปฏิเสธ secret | — |
| `web3_approval_review` | unlimited / unknown spender / stale / zero / duplicate | — |
| `web3_transaction_preflight` | advisory: cap · blocked selector · allowlist · signed=false | — |
| `web3_contract_checklist` | checklist เตรียม audit (ไม่ใช่ audit) | — |
| `web3_protocol_risk` | risk flags จาก `protocols.json` | — |
| `web3_review_log` | บันทึกผลทบทวน (append-only) | `web3/reviews.jsonl` |

**ไม่ทำ:** ถือ key/seed · เซ็น · broadcast · ต่อ RPC · custody · deploy · ให้คำแนะนำการลงทุน

## 2. Prerequisites

- Python 3.12 + repo `.venv` · รันจาก **repo root** · `PYTHONPATH=.`
- **ถ้ารันจาก worktree** ที่ไม่มี `.venv`: `ln -s /data/projects/Lab-solocorp-os2.4/.venv .venv`
- **ไม่ต้องมี service หรือ network ใด ๆ**
- ข้อมูล: `web3/config.json` · `accounts.json` · `approvals.json` · `protocols.json` (tracked) · `reviews.jsonl` (gitignored)
- `SOLOCORP_WEB3_DIR` / `SOLOCORP_WEB3_NOW` เป็น **test knob** ของ harness — **ห้ามตั้งใน production**

## 3. Install / verify (5 commands)

```bash
cd <repo-root>
source .venv/bin/activate && export PYTHONPATH=.

# 1) unit tests
python -m pytest tests/test_web3_mcp.py -q -p no:cacheprovider --no-cov

# 2) D2 harness — temp web3 dir + pinned clock
python scripts/verify-web3.py

# 3) replay เทียบ baseline ที่ commit ไว้ — ดึงจาก git ก่อน
git show HEAD:bus/evidence/2026-11-30/d3-web3/eval.json > /tmp/web3-d3-baseline.json
python scripts/d3_web3_eval.py --verify-against /tmp/web3-d3-baseline.json

# 4) fresh D3 — 55 เคส (plain run: ไม่เขียนทับหลักฐาน)
python scripts/d3_web3_eval.py

# 5) mutation — ต้องปฏิเสธก่อน แล้วจึงบังคับ + คืนไฟล์
python scripts/d3_web3_eval.py --mutate          # exit 1 (refusal)
python scripts/d3_web3_eval.py --mutate --force  # 15/15
git checkout -- bus/evidence/2026-11-30/d3-web3/mutation.json
```

| # | Command | Expected | Exit |
|:-:|:--|:--|:--:|
| 1 | pytest | `33 passed` | 0 |
| 2 | D2 harness | `12/12 checks passed` + `result: PASS` | 0 |
| 3 | replay vs committed baseline | `VERIFY PASSED — 55 cases reproduced` (8 files; harness excluded) | 0 |
| 4 | fresh D3 | `cases=55 pass=55 fail=0` + `result:   PASS` + `evidence: not written` | 0 |
| 5а | `--mutate` (ไม่ force) | `refusing to overwrite … — use --force` | 1 |
| 5б | `--mutate --force` | `mutations=15 ok=15 restored=True` + `result: PASS` | 0 |

> ⚠️ **ลำดับสำคัญ:** replay (ข้อ 3) **ก่อน** fresh eval (ข้อ 4) — baseline ต้องมาจาก `git show HEAD:…` เท่านั้น
> ข้อ 2 เขียน evidence D2 ใหม่ (`bus/evidence/<today>/d2-web3/`) — ถ้าเป็นไฟล์ tracked ให้ `git checkout --` ก่อน commit
> ข้อ 4 **ไม่เขียนไฟล์** · การบันทึกหลักฐานทำด้วย `--write-evidence` เท่านั้น และปฏิเสธถ้ามีอยู่แล้วโดยไม่มี `--force`
> **อย่ารัน `--write-evidence --force` หลัง D3 ถูกเซ็น** — จะเขียนทับ doc ที่มีลายเซ็น

## 4. MCP client (stdio)

ยัง**ไม่ wiring** ใน `opencode.jsonc` (D4 รับรองการรัน/ตรวจ; wiring เป็นขั้นถัดไป) — fragment สำหรับ client อื่น:

```jsonc
"web3": {
  "type": "local",
  "command": ["<repo>/.venv/bin/python3", "-m", "axis_mcp.departments.web3_mcp"],
  "cwd": "<repo>",
  "disabled": false
}
```

Manual stdio:

```bash
PYTHONPATH=. .venv/bin/python3 - <<'PY'
import json, subprocess
p = subprocess.Popen([".venv/bin/python3", "-m", "axis_mcp.departments.web3_mcp"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    text=True, bufsize=1)
def send(o):
    p.stdin.write(json.dumps(o, separators=(",", ":")) + "\n"); p.stdin.flush()
send({"jsonrpc":"2.0","id":1,"method":"initialize","params":{
      "protocolVersion":"2024-11-05","capabilities":{},
      "clientInfo":{"name":"web3-runbook","version":"1.0"}}})
json.loads(p.stdout.readline())
send({"jsonrpc":"2.0","method":"notifications/initialized"})
send({"jsonrpc":"2.0","id":2,"method":"tools/call",
      "params":{"name":"web3_department_info","arguments":{}}})
r = json.loads(p.stdout.readline())["result"]
payload = json.loads(r["content"][0]["text"])
print(payload.get("status"), len(payload.get("specialists") or []), payload.get("error"))
p.stdin.close(); p.wait(timeout=10)
PY
```

ต้องได้ `ok 4 None`

## 5. Reading the output

| `error` | ความหมาย | ทำอะไร |
|:--|:--|:--|
| `missing_data` | ไฟล์ใน contract ไม่มี | ตรวจ `web3/config.json` ฯลฯ |
| `invalid_data` | ไฟล์เสีย/รูปผิด (chain, address, allowance, TVL, admin key) | `python -m json.tool web3/<file>` |
| `secret_refused` | อินพุตดูเป็น private key / seed / keypair | **ห้าม paste** — ใช้วิธีอื่น |
| `invalid_path` | `reviews.jsonl` ออกนอก root (symlink) | ทำให้เป็นไฟล์จริง |
| `write_failed` | เขียน log ไม่ได้ | ตรวจสิทธิ์/ชนิดไฟล์ |
| `unknown_chain` | chain ไม่อยู่ใน config | เพิ่มใน `config.json` หรือใช้ chain ที่มี |
| `missing_address` / `invalid_address` | ที่อยู่หาย/รูปผิด | ตรวจรูปแบบ |
| `missing_to` | preflight ไม่มีผู้รับ | เติม `to` |
| `invalid_value` | value ไม่ใช่ตัวเลข/ติดลบ/NaN | แก้ค่า |
| `invalid_selector` | selector ไม่ใช่ 0x+8 hex | แก้ selector |
| `missing_subject` / `subject_too_long` | review subject ว่าง/เกิน 200 | แก้ subject |
| `note_too_long` | note เกิน 500 | ย่อ |
| `invalid_decision` | decision ผิด | allow · warn · block |

`web3_transaction_preflight` — สำเร็จคืน `decision: allow|warn|block` + `reasons[]`
· **`signed:false` และ `broadcast:false` เสมอ** — ไม่ใช่ธุรกรรม
· `block` ชนะ `warn`; cap ตรวจก่อน selector
· `web3_address_check` คืน `valid` (ไม่ error) เมื่อรูปแบบผิด — client ต้องอ่าน `valid`

## 6. Troubleshooting (symptom → cause → action)

| อาการ | สาเหตุ | ทำอะไร |
|:--|:--|:--|
| `missing_data` ทั้งที่ไฟล์อยู่ | ชี้ `SOLOCORP_WEB3_DIR` ผิด | ใช้ repo root หรือตรวจ env |
| address ถูกปฏิเสธทั้งที่ถูก | checksum note เป็นข้อมูล ไม่ใช่ error | อ่าน `valid` |
| preflight `block` ทั้งที่ตั้งใจ | cap/selector ใน config | Owner แก้ `config.json` (ไม่ใช่ code) |
| review log ปฏิเสธข้อความยาว | note >500 หรือ subject >200 | ย่อ |
| D3 ตัวเลขเปลี่ยนข้ามวัน | ปกติไม่เกิด (pin clock) | ตรวจ `SOLOCORP_WEB3_NOW` |
| `No such file or directory` ตอน source | worktree ไม่มี `.venv` | symlink (§2) |

**คืน worktree หลัง replay:**

```bash
git status --short
git checkout -- bus/evidence/2026-11-30/d2-web3 bus/evidence/2026-11-30/d3-web3 docs/certification/D3-web3-2026-11-30.md
```

## 7. Adding data (ทำอย่างปลอดภัย)

1. **Chain/cap/selector:** `web3/config.json` — Owner แก้; ค่าเป็น advisory
2. **Address:** `web3/accounts.json` — **public address เท่านั้น** ห้าม key/seed (validator ปฏิเสธ)
3. **Approvals:** export จาก wallet เป็น `approvals.json` — spender/token/allowance/updated_at
4. **Protocols:** ข้อเท็จจริงที่มนุษย์ยืนยัน (audits, admin key, upgradeable, TVL) — MCP ไม่ดึงสด
5. **Review:** ใช้ `web3_review_log` (append-only) — ห้ามแก้ประวัติ
6. รัน `pytest tests/test_web3_mcp.py` + `scripts/verify-web3.py`

## 8. Non-goals — สิ่งที่ runbook นี้ **ไม่** รับรอง

- **ไม่มี RPC/network** — TVL, audits, approvals มาจากไฟล์ที่มนุษย์ยืนยัน
- ไม่เซ็น/ไม่ broadcast/ไม่ custody/ไม่ deploy
- checklist เป็นการเตรียม audit **ไม่ใช่ audit**
- ไม่ใช่คำแนะนำการลงทุน — flags เป็นข้อมูล
- EVM checksum notation รายงานแต่ไม่ verify (ไม่มี keccak ใน stdlib)
- **secret detector มีขอบเขต:** คีย์ที่ถูกแยกด้วย junk เกินกว่า density bound (base58 >40 ตัวนอก alphabet, hex >64 ตัวนอก hex, whitespace >8, หน้าต่าง >140 chars) จะถูกมองเป็น prose — ดู D3 §7
- 64-hex tx hash ถูกปฏิเสธแบบ fail-closed (แยกจาก private key ไม่ได้) — ใช้ field อื่นสำหรับ hash
- concurrency ไม่ได้ทดสอบ
- **ยังไม่ wiring** (registry/opencode) — ขั้นถัดไปหลัง D4

## 9. Replay evidence

| สิ่ง | ที่อยู่ |
|:--|:--|
| D2 (12/12) | `bus/evidence/2026-11-30/d2-web3/` |
| D3 (55 cases) | `bus/evidence/2026-11-30/d3-web3/{eval.json,eval.log,sha256.txt,table.md}` |
| Mutation (15 defects) | `bus/evidence/2026-11-30/d3-web3/mutation.json` |
| D3 ผู้ตรวจ 6 รอบ | `bus/evidence/2026-11-30/d3-web3/checker-report*.md` + `checker*/` |
| D4 ผลรันของผู้ตรวจ | `bus/evidence/2026-11-30/d4-web3/` — ผู้ตรวจสร้างตอนรัน |

## 10. Sign-off (ผู้ตรวจ ≠ ผู้ทำ)

| Field | Value |
|:--|:--|
| Verifier | `Reality Checker` subagent — independent session, no prior context; อ่านเฉพาะ runbook นี้ก่อนรัน (ไม่เปิด D1/D3 cert, checker-report, ประวัติแชท, harness source) |
| Commit ที่ตรวจ | `eefaf5b` (`eefaf5b5a29eaa0476e18a6f53242423e5adf4bc`) · branch `chore/main-baseline` · runbook sha256 `f5adc277e878aa1d90dd2daffd0481582d3bb16cd44d23c683024e5168751e32` (ก่อนเติม §10) · Python 3.12.3 / pytest 9.1.1 |
| คำสั่งที่รัน + exit code | §3.1 pytest → `33 passed in 2.29s` · **0** — §3.2 `verify-web3.py` → `12/12 checks passed` + `result: PASS` · **0** — §3.3 `git show` → **0**; `--verify-against` → `VERIFY PASSED — 55 cases reproduced … (8 files; harness excluded)` · **0** — §3.4 fresh → `cases=55 pass=55 fail=0` + `evidence: not written` + `result:   PASS` · **0** — §3.5a `--mutate` → `refusing to overwrite … — use --force` · **1** (ต้องเกิด) — §3.5b `--mutate --force` → `mutations=15 ok=15 restored=True` + `result: PASS` · **0** — `git checkout -- …mutation.json` → **0**. **สรุป 9/10 exit 0 + 1 refusal ตามสเปก** |
| §4 snippet | `ok 4 None` · exit **0** — `status=ok`, 4 specialists, `error=None`; server ออกสะอาดเมื่อ stdin ปิด (`p.wait(timeout=10)` ไม่ raise) |
| Restore | §6 → `git checkout -- bus/evidence/2026-11-30/{d2-web3,d3-web3} docs/certification/D3-web3-2026-11-30.md` exit **0** · `git status --short` เหลือ `?? out/` เท่านั้น (สถานะเดิมก่อนรัน) · `git diff --stat` ว่าง · HEAD ยัง `eefaf5b` · `restored=True` ของ mutation ยืนยันแยก: หลัง §3.5b ไม่มีไฟล์ใต้ `axis_mcp/` หรือ `scripts/` ถูกแก้ |
| Findings | **F1 (Low)** §3.2 เขียนทับ tracked `bus/evidence/2026-11-30/d2-web3/eval.json` — diff แค่ metadata 4 บรรทัด (`generated_at`, `repo_head` `50fbe70`→`eefaf5b`, `stamp`, `workdir`), ผล 12 ข้อเหมือนเดิมทุกไบต์; ตรงตามที่ §3 เตือนและ §6 คืนได้ แต่ถ้าข้าม §6 จะเหลือ tracked file สกปรกที่ `git commit -a` กลืนได้ → ควรให้ harness ปฏิเสธเขียนทับ tracked evidence โดยไม่มี `--force` แบบเดียวกับ D3 · **F2 (Medium)** `--verify-against` ตรวจ verdict + case-set + sha256 ของ 8 ไฟล์ แต่ **ไม่เทียบ** ฟิลด์ `tool` และ `detail` (tamper 2 ฟิลด์นี้ยัง `VERIFY PASSED` exit 0; tamper status/case_id/ตัดเคส/sha256 → `VERIFY FAILED` exit 1) — สอดคล้องถ้อยคำ "same verdicts and identical hashes" แต่ควรระบุขอบเขตใน §3 หรือเพิ่ม per-case payload hash · **F3 (nit)** `<today>` ในหมายเหตุ §3 คือวันที่ **UTC** ไม่ใช่ local (รัน 2026-12-01 03:31 +07 แต่ evidence ลง `2026-11-30`) · **F4 (nit)** §3 หัวข้อเขียน "5 commands" แต่บล็อกมี 7 invocation · **ตรวจแล้วไม่ใช่ปัญหา:** D2 ลบ temp workdir (`/tmp/opencode/web3-d2-*` = 0), `--mutate` ไม่เขียนอะไรจริง, plain run ไม่แตะ evidence · **F5 (Low/ops)** `.gitignore:173` ignore `bus/evidence/` → report D4 นี้ไม่โผล่ใน `git status` และ `git add -A` เก็บไม่ได้; d4-cfo/cmo/coo/cto/sales ที่ track อยู่คือเคย `git add -f` (precedent `AGENTS.md`) → ต้อง `git add -f bus/evidence/2026-11-30/d4-web3/report.md` ไม่งั้นหลักฐาน D4 (§9) หายจาก clone ใหม่ |
| Verdict | **PASSED (D4 — independent reproduction)** — §3 ทั้ง 7 แถว และ §4 ตรง Expected เป๊ะ รวม exit `1` ที่ต้องเกิด; restore คืนต้นไม้กลับ `?? out/` และ HEAD ไม่เปลี่ยน · F1/F2 ไม่บล็อก D4 (F2 จำกัดความหมายของ "replay ผ่าน" ไม่ใช่การกัดกร่อนการ reproduce) · หลักฐานเต็ม: `bus/evidence/2026-11-30/d4-web3/report.md` |
