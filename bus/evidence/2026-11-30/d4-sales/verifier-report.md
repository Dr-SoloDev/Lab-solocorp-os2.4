# Sales MCP — D4 Independent Verification Report

| Field | Value |
|:--|:--|
| Date | 2026-11-30, 23:10–23:16 local (+07:00) / 16:10–16:16 UTC |
| Verifier | DeepSeek V4.1 Flash 1017 — independent integration/QA verifier subagent (did not author the runbook, the Sales MCP, or its evidence) |
| Runbook under test | `docs/runbooks/SALES-MCP.md` |
| Branch / commit | `origin/docs/sales-d4` @ `96706bbcc1f7fe5add77f1a1bfc722be7af628ff` (`docs(runbook): Sales MCP D4 — reproduce 19 passed / 16-16 / 31-31`) |
| Worktree | `/tmp/opencode/sales-d4-check` (detached HEAD @ 96706bb, created with `git worktree add` from `/data/projects/Lab-solocorp-os2.4`) |
| Environment | Linux 7.0.0-44-generic x86_64 · Python 3.12.3 · shared repo `.venv` via symlink (§2) · no `SOLOCORP_*` env set · no services started |
| Raw logs | `/tmp/opencode/sales-d4-check-logs/` |
| Scope rule followed | No product code, runbook, or commit was edited. The only writes outside the worktree were `/tmp/sales-d3-baseline.json` (prescribed by §3 #3), the log directory, and the transient `.venv` symlink prescribed by §2. |

## Method

Two full passes, because §3 command 4 rewrites tracked files and I wanted a pass that never
left the literal reading order:

- **Pass A** — §3 #1,#2,#3 → §4 → claim 3 → §3 #4 → §6 restore.
- **Pass B (authoritative)** — literal order: §3 #1,#2,#3,#4 → §4 → claim 3 → §6 restore.

The runbook's only ordering constraint (line 60: replay **before** fresh eval) was respected in
both passes: the baseline was always taken with `git show HEAD:` before command 4 ran.
Both passes produced identical numbers; Pass A is therefore also evidence of run-to-run
stability, not a second experiment.

---

## Step table (§3, four commands — Pass B, exit code captured on its own line)

| # | Command (exact) | Expected (runbook) | Actual | Exit | Result |
|:-:|:--|:--|:--|:--:|:--:|
| 0 | `cd /tmp/opencode/sales-d4-check`<br>`source .venv/bin/activate && export PYTHONPATH=.` | works | activated; `python` → `.venv/bin/python` (Python 3.12.3) | 0 | PASS |
| 1 | `python -m pytest tests/test_sales_mcp.py -q -p no:cacheprovider --no-cov` | `19 passed` | `19 passed in 1.14s` | **0** | **PASS** |
| 2 | `python scripts/verify-sales.py` | `16/16 checks passed` + `result: PASS` | `16/16 checks passed · workdir=/tmp/opencode/sales-d2-pfgyxkug`<br>`result: PASS` | **0** | **PASS** |
| 3a | `git show HEAD:bus/evidence/2026-11-30/d3-sales/eval.json > /tmp/sales-d3-baseline.json` | baseline from git only | 40164 bytes, same size as tracked `eval.json` | 0 | PASS |
| 3b | `python scripts/d3_sales_eval.py --verify-against /tmp/sales-d3-baseline.json` | `VERIFY PASSED — 31 cases reproduced` (7 files; harness excluded) | `VERIFY PASSED — 31 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).` | **0** | **PASS** |
| 4 | `python scripts/d3_sales_eval.py` | `cases=31 pass=31 fail=0` + `result: PASS` | `cases=31 pass=31 fail=0 · 1.7s`<br>`result:   PASS` (three spaces, see F3) | **0** | **PASS** |

Last five lines of each log are in `B1-pytest.log` … `B5-stdio.log`. Pass A equivalents:
`01-pytest.log`, `02-verify-sales.log`, `03-replay.log`, `05-fresh-d3-pass1.log` — same numbers
(`19 passed`, `16/16`, `VERIFY PASSED`, `cases=31 pass=31 fail=0`).

Verification that the worktree's own code was exercised (not the main checkout): under the same
environment `axis_mcp.__file__` and `axis_mcp.departments.sales_mcp.__file__` both resolve inside
`/tmp/opencode/sales-d4-check/…`, with `''` (cwd) first in `sys.path`; `pytest --collect-only`
collected **19 tests** from `tests/test_sales_mcp.py` in the worktree.

---

## The three claims a reader relies on

### Claim 1 — §2 worktree `.venv` symlink: needed, and stated before the error → HOLDS

- On the fresh worktree: `ls -ld .venv` → `No such file or directory` (exit 2). §3 line 37
  (`source .venv/bin/activate`) cannot work without it.
- §2 line 28 **does** state the fix before the reader reaches §3:
  `ถ้ารันจาก worktree ที่ไม่มี .venv: ln -s /data/projects/Lab-solocorp-os2.4/.venv .venv`,
  and §6 line 127 repeats it under `No such file or directory ตอน source`.
- Applied verbatim; activation then worked; `.venv` is gitignored (`.gitignore:99-100`), so the
  symlink does not pollute the §6 `git status --short` check.
- Reader-facing oddity (F5): the symlinked `activate` exports
  `VIRTUAL_ENV=/home/drsolodev/projects/Lab-solocorp-os2.4/.venv`. That is because
  `/data/projects/Lab-solocorp-os2.4` and `/home/drsolodev/projects/Lab-solocorp-os2.4` are the
  same directory (same `stat` device+inode `2065:47448066`, bind mount). Cosmetic; the code under
  test still came from the worktree.

### Claim 2 — §4 manual stdio snippet prints `ok 0 None` → HOLDS

Run verbatim from the worktree root (snippet saved at
`/tmp/opencode/sales-d4-check-logs/04-stdio-snippet.txt`):

```
PYTHONPATH=. .venv/bin/python3 - <<'PY'
... (snippet copied character-for-character from §4) ...
PY
```

Output (`04-stdio.log`, `B5-stdio.log`):

```
ok 0 None
```

Client exit code `0`. No traceback, no stderr surfaced (the snippet sends server stderr to
`DEVNULL`). A supplementary run that captured server stderr showed only four
`INFO Processing request of type …` lines — no exception (`claim3-server-stderr.log`).
The tracked pipeline is the empty one, so `deals=0` and `error=None` is the documented-correct
result, not a degraded path.

### Claim 3 — advisory gate + no writes → HOLDS

`sales_pre_send_check` with `{"deal_id": "D-missing"}` (via `tools/call`, `isError=False`,
server exit 0):

```json
{"error": "deal_not_found", "message": "no deal D-missing", "status": "error"}
```

No crash, no traceback. Same call was made alongside `sales_pipeline_summary` and
`sales_signals` (both `status: ok`), and the contract files were hashed before and after:

| File | SHA-256 before | SHA-256 after |
|:--|:--|:--|
| `sales/pipeline.json` | `94c08678…e4365d` | `94c08678…e4365d` |
| `sales/targets.json` | `ede6af6d…55bbf` | `ede6af6d…55bbf` |
| `sales/signals.json` | `8dc56600…84bf1` | `8dc56600…84bf1` |

`diff` of the two hash lists → exit 0 (no difference). §3 #4's own case `X1` independently asserts
`contract files are untouched`. No `activities.jsonl` was created in the repo.

> Caveat attached to the runbook's wording — see F1: the *found*-deal path returns
> `ok`/`issues[]`/`send:false` as §5 says; the *not-found* path returns only
> `status:"error"` + `error:"deal_not_found"`, with **no `send` key**. §5's table (line 112) already
> documents `deal_not_found` as an error, but the same section's "ส่ง `send:false` เสมอ" sentence
> contradicts it.

---

## §6 restore

```
$ git status --short          (pre-restore)
 M bus/evidence/2026-11-30/d2-sales/eval.json
 M bus/evidence/2026-11-30/d2-sales/eval.log
 M bus/evidence/2026-11-30/d3-sales/eval.json
 M docs/certification/D3-sales-2026-11-30.md
$ git checkout -- bus/evidence/2026-11-30/d2-sales bus/evidence/2026-11-30/d3-sales docs/certification/D3-sales-2026-11-30.md
exit=0
$ git status --short          (post-restore)
(empty)
```

`git status --short` line count after restore: **0** (`07-final-status-before-report.txt`).
Per instruction, `report.md` itself then appeared as the only untracked file.
The restore list is complete: command 4 rewrote only `d3-sales/eval.json` and the D3 doc;
`eval.log`, `sha256.txt`, `table.md` came back byte-identical (they hash product files, not the
timestamped `eval.json`), so `git checkout` had nothing else to do.

---

## Findings

Severity is about what a reader or client can get wrong; none of these changes the reproduction result.

**F1 — MEDIUM (documentation, §5): "`send:false` เสมอ" is false for the unknown-deal path.**
`§5` (line 115) says `sales_pre_send_check` returns `ok` + `issues[]` + `send:false` always.
Measured:

| Input | Returned keys |
|:--|:--|
| existing deal (`D-1`, on a temp sales dir) | `status:"ok"`, `ok:false`, `issues:[...]`, `send:false`, `checks[9]`, `deal_id`, `note`, `runtime` |
| unknown deal (`D-missing`, repo data) | `status:"error"`, `error:"deal_not_found"`, `message` — **no `send`, no `issues`, no `ok`, no `checks`** |

A client written straight from that sentence (`if not payload["send"]: …`) raises `KeyError` on a
typo'd deal id. The runbook is internally inconsistent: its own table (line 112) lists
`deal_not_found` as an `error`. Fix: say "สำหรับดีลที่มีอยู่ … `send:false`; ดีลที่ไม่มี →
`status:error, error:deal_not_found` (ไม่มี `send`/`issues`)".

**F2 — LOW (§5 prose vs `checks[]` output): successful checks carry failure-looking detail text.**
In the found-deal run, `checks[]` contains
`{"check":"subject_present","detail":"subject is empty","ok":true}` next to
`{"check":"subject_length","detail":"30 chars (max 80)","ok":true}`, and the same for
`body_present` (`"body is empty"`, `ok:true`, 49 chars). §5 tells readers to "อ่าน `checks[]` ทุกตัว",
so contradictory text there is read as a false negative. (Outside the runbook's four commands —
found in a supplementary call on a temp copy under `/tmp/opencode/sales-found-4TqqN4`.)

**F3 — LOW (§3 table precision): command 4 prints `result:   PASS`, not `result: PASS`.**
Log line is `result:   PASS` (three spaces, aligned by the script); command 2 prints
`result: PASS`. A strict `grep -q "result: PASS"` passes for #2 and fails for #4. Either accept
`result:\s+PASS` or state the padding in the table.

**F4 — LOW (§3 comment placement): command 2 modifies tracked files without a local warning.**
`§3` line 42–43 comments nothing about writes, but command 2 rewrote
`bus/evidence/2026-11-30/d2-sales/{eval.json,eval.log}` (workdir name + timestamps). Only command 4
carries "เขียนทับ evidence + doc ที่ tracked → restore §6". A reader who runs #2 and then checks
`git status` sees a dirty tree with no nearby explanation — §6's checkout list does cover
`d2-sales`, so this is wording, not a bug.

**F5 — INFO (environment): shared venv reports the `/home/...` path.**
`/data/projects/Lab-solocorp-os2.4` and `/home/drsolodev/projects/Lab-solocorp-os2.4` are the same
directory (same device+inode), so `source .venv/bin/activate` shows
`VIRTUAL_ENV=/home/drsolodev/projects/Lab-solocorp-os2.4/.venv`. Nothing to fix; worth one line in
§2 so the next verifier does not think the wrong checkout is active. (Confirmed the imported
`sales_mcp` was the worktree copy.)

**F6 — LOW (§9): `bus/evidence/2026-11-30/d4-sales/` does not exist on `origin/docs/sales-d4`.**
`ls` → `No such file or directory` (exit 2). Correct by design (the verifier's output lands there
with the signing commit), but §9 does not say "ผู้ตรวจต้องสร้างโฟลเดอร์นี้". Add one clause, or the
path reads as a broken link.

**F7 — INFO (provenance): committed D3 evidence says `repo_head: "dfc89a8"`, verified at `96706bb`.**
Replay still passed because it compares verdicts and the `product_sha256` block (8 files, minus the
harness = the "7 files" in the message), which are identical across those commits. Not a failure;
a reader may wonder why the heads differ. Optionally note that the baseline is product-hash–based,
not commit-based.

**F8 — INFO (housekeeping): `scripts/verify-sales.py` leaves its temp workdir behind.**
Each run printed `workdir=/tmp/opencode/sales-d2-<random>` and left it on disk. The runbook has no
cleanup step; harmless on a dev box, worth one line if this is ever run in CI.

**Ambiguity log (places a reader must guess):**

1. §5 never shows a `sales_pre_send_check` call or names its argument. `deal_id` is only
   discoverable from `tools/list` (inputSchema: `deal_id` required, `subject`/`body` optional).
2. §9 points at `d4-sales/` without saying who creates it (F6).
3. §3 #3's baseline path `/tmp/sales-d3-baseline.json` is a fixed absolute path; concurrent runs
   would share it. Harmless for a single verifier.

---

## Verdict

**PASS.**

All four §3 commands reproduce on the stated commit with exit code 0 and the exact numbers the
table claims (19 passed · 16/16 · VERIFY PASSED 31 · 31/31), twice, from a fresh worktree with only
the §2 symlink added; §6 restores `git status --short` to empty; and the three reader-facing claims
hold (`ok 0 None` over stdio, `deal_not_found` returned without a crash, contract files unchanged
by hash).

The findings above are runbook-wording and one cosmetic tool-detail issue. **F1 is the one I would
fix before this runbook is used to build a client**, because "always `send:false`" invites a
`KeyError` on a missing deal id. Nothing found justifies withholding D4.

To be explicit about what this does **not** certify: no email is sent and none can be; §8's
non-goals (no CRM, no price approval, no concurrency testing, not wired into registry/opencode —
confirmed: `sales_mcp` appears nowhere in `opencode.jsonc`) are unchanged by this verification.
The D4 signature line in §10 is deliberately left blank.

**Verifier:** DeepSeek V4.1 Flash 1017 (independent verifier subagent)
**Verified commit:** `96706bbcc1f7fe5add77f1a1bfc722be7af628ff`
**Evidence:** `/tmp/opencode/sales-d4-check-logs/` (raw logs) + this file
**Re-assessment:** not required for D4; re-run §3 after F1's wording fix to keep the doc and the
tool in agreement.

---

# Round 2 (post-fix) — re-verification at `95c4daf`

| Field | Value |
|:--|:--|
| Date | 2026-11-30, 23:17–23:19 local (+07:00) / 16:17–16:19 UTC |
| Verifier | DeepSeek V4.1 Flash 1017 — same independent verifier, still not the author |
| Commit | `95c4daf0973061403639ebc7d703f1639bb1beb7` (`fix(runbook): the pre-send error path has no decision fields; note evidence rewrites`), parent `96706bb` |
| Delta | `git diff --stat 96706bb 95c4daf` → `docs/runbooks/SALES-MCP.md | 10 +++++++---` (1 file, +7 −3). **Docs-only** — confirmed twice: by the diff stat, and by §3 #3's replay matching the committed `product_sha256` block, so the sales code is byte-identical to round 1. |
| Logs | `R2-*` files in `/tmp/opencode/sales-d4-check-logs/`; round-1 logs preserved in `round1/` |

## Finding closure

| Finding | What `95c4daf` now says | Runtime check at `95c4daf` | Status |
|:--|:--|:--|:--:|
| **F1** (pre-send error shape) | §5 splits the two shapes: "**เมื่อสำเร็จ** คืน `ok` + `issues[]` + `checks[]` + **`send:false` เสมอ** · **เมื่อไม่พบดีล** คืน `status:error` + `error:deal_not_found` โดย **ไม่มี** `ok/issues/send` → client ต้องเช็ก `status` ก่อนอ่าน field ตัดสินใจ (อย่าอ่าน `payload["send"]` ตรง ๆ)" | `D-missing` returns exactly `{"error":"deal_not_found","message":"no deal D-missing","status":"error"}` — keys `error, message, status` only, no `ok`/`issues`/`send`/`checks`. A found deal (`D-1`) returns keys `checks, deal_id, issues, note, ok, runtime, send, status`. Both halves of the new sentence are true as written. | **CLOSED** |
| **F2** (`checks[].detail` wording) | §5 adds: "`checks[].detail` เป็นเหตุผลของกฎนั้น อ่านร่วมกับ `ok` (ข้อความอาจเป็นเชิงลบแม้กฎผ่าน)" | Found deal still returns `{"check":"subject_present","detail":"subject is empty","ok":true}` and the same for `body_present`. The doc now describes that behaviour instead of the reader being misled. No code change was made and none was required — this is an accepted-wording closure, and the wording matches the payload. | **ACCEPTED / CLOSED as documented** |
| **F3** (spacing) | §3 table row 4 now reads `` `result:   PASS` `` (ช่องว่างตามจริง) | Byte check: command 4 emits `result:···PASS` (3 spaces) and command 2 emits `result:·PASS` (1 space). Row 4's three spaces match the output exactly; row 2's one space still matches its own command. A strict grep now succeeds on both rows. | **CLOSED** |
| **F4** (silent tracked rewrites) | Note added directly under the §3 ordering warning: "หมายเหตุ: ข้อ 2 และ 4 เขียนทับ evidence ที่ tracked — §6 คืนให้ก่อน commit" | Step 2 rewrote `bus/evidence/2026-11-30/d2-sales/{eval.json,eval.log}`; step 4 rewrote `d3-sales/eval.json` + `docs/certification/D3-sales-2026-11-30.md`. Exactly ข้อ 2 และ 4, and §6 restored all four paths (verified below). | **CLOSED** |
| **F6** (`d4-sales/` path) | §9 row now reads "`bus/evidence/2026-11-30/d4-sales/` — ผู้ตรวจสร้างตอนรัน; มาพร้อม commit ที่เซ็น ไม่ใช่ commit ของ runbook" | Directory is still absent on the branch (`ls` exit 2), which is now the documented expectation: the verifier creates it and it lands with the signed commit, not with the runbook commit. | **CLOSED** |

## §3 re-run at `95c4daf` (literal order, exit code on its own line)

| # | Command (exact) | Expected | Actual | Exit | Result |
|:-:|:--|:--|:--|:--:|:--:|
| 1 | `python -m pytest tests/test_sales_mcp.py -q -p no:cacheprovider --no-cov` | `19 passed` | `19 passed in 0.98s` | **0** | PASS |
| 2 | `python scripts/verify-sales.py` | `16/16 checks passed` + `result: PASS` | `16/16 checks passed · workdir=/tmp/opencode/sales-d2-wbdjv2al`<br>`result: PASS` | **0** | PASS |
| 3 | `git show HEAD:bus/evidence/2026-11-30/d3-sales/eval.json > /tmp/sales-d3-baseline.json` then `python scripts/d3_sales_eval.py --verify-against /tmp/sales-d3-baseline.json` | `VERIFY PASSED — 31 cases reproduced` (7 files; harness excluded) | `VERIFY PASSED — 31 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).` | **0** | PASS |
| 4 | `python scripts/d3_sales_eval.py` | `cases=31 pass=31 fail=0` + `result:   PASS` | `cases=31 pass=31 fail=0 · 1.2s`<br>`result:   PASS` | **0** | PASS |

Logs: `R2-B1-pytest.log`, `R2-B2-verify-sales.log`, `R2-B3-replay.log`, `R2-B4-fresh-d3.log`, driver `R2-driver.log`.

## §4 and claim 3 at `95c4daf`

- §4 snippet verbatim → `ok 0 None`, client exit 0, no traceback (`R2-B5-stdio.log`).
- `sales_pre_send_check("D-missing")` → `{"error": "deal_not_found", "message": "no deal D-missing", "status": "error"}`, `isError=False`, server exit 0, stderr contains only `INFO Processing request` lines.
- Contract file hashes before == after the `sales_pipeline_summary` + `sales_signals` + pre-send calls, `diff` exit 0:

| File | SHA-256 (before = after) |
|:--|:--|
| `sales/pipeline.json` | `94c0867854fa0e167d193ac36a97b0333e98ed536f7afa4bb098882ff8e4365d` |
| `sales/targets.json` | `ede6af6d09761d8dee1949e20ebd1ba0f08f0f556d20a2c5e83f643cd3a55bbf` |
| `sales/signals.json` | `8dc566008f5c5f875561392f5443091ffd6a05e68354eec3e3b31218f6784bf1` |

## Restore at `95c4daf`

Pre-restore status showed the same four modified tracked paths; §6 `git checkout -- …` exit 0;
post-restore `git status --short` contains only `?? report.md` (this report — the one file the brief
allows), and `git diff --stat` is empty (no tracked change left behind).

## Residual observation (not a blocker)

`status` and `ok` are two different ideas: `status:"ok"` means the call succeeded, while `ok:false`
means the pre-send gate would block sending. The new §5 tells the reader to check `status` first,
which removes the practical `KeyError` risk from F1, but no clause defines `ok` itself, so
`status:"ok", ok:false` can still read as a contradiction to a newcomer. One short clause
("`ok` = ผลของ gate ไม่ใช่ผลของ call") would finish it. Everything measured matches the
documented shapes either way.

## Verdict (Round 2)

**PASS.** All five requested confirmations hold at `95c4daf`: F1 and F2 match the actual payloads,
F3/F4/F6 are present and correct, all four §3 commands still reproduce with exit code 0 and the
claimed numbers, and the tree restores to clean with only this report untracked. The delta is
docs-only, so round 1's runtime evidence remains valid and is now backed by round 2's independent
re-run.

**§10 sign-off line for `95c4daf`:**

```
Reality Checker subagent · 95c4daf0973061403639ebc7d703f1639bb1beb7 · 4/4 commands exit 0 · PASS
```

Left for the Owner/CEO to paste — the runbook itself was not edited and §10 was not signed by me.
