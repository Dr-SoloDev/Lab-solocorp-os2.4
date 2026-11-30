# COO MCP — D4 Independent Verification Report

| Field | Value |
|:--|:--|
| Date | 2026-11-30T10:03:37Z |
| Identity | Reality Checker subagent (independent D4 verifier; did not build the COO MCP) |
| Commit verified | `c150c2aed3de19cea9e15ddf3a0bcdd28ee45705` ("fix(runbook): restore both D2 and D3 evidence after a replay") |
| Worktree | `/tmp/opencode/coo-d4-check` (detached HEAD from `origin/docs/coo-d4`) |
| Host / OS | `solocorp-main`, Linux 7.0.0-44-generic x86_64 GNU/Linux |
| Python | 3.12.3 (repo `.venv`, symlinked per §2) |
| Method | Runbook followed literally, in order. No product code, runbook, or commit modified. |
| Raw logs | `/tmp/opencode/coo-d4-check-logs/` |

> **Round 1 verdict: NEEDS WORK** — all four §3 commands reproduce the runbook numbers and the tree restores clean, but claim 2 did **not** hold: the §4 snippet crashed with `KeyError: 'contract'` when busd was unavailable instead of showing `bus_unavailable`.
>
> **Final verdict after Round 2 (commit `7fca7ee`): PASS** — see “Round 2 (post-fix)” at the end of this report.

---

## 1. Step table (§3 — four commands)

All commands run from the worktree root with `source .venv/bin/activate && export PYTHONPATH=.` as §3 instructs. Exit codes captured on their own line immediately after each unpiped command (`> log 2>&1; echo "exit=$?"`).

| # | Command (exact) | Expected (runbook) | Actual | Exit | Result |
|:-:|:--|:--|:--|:--:|:--:|
| 1 | `python -m pytest tests/test_coo_mcp.py central_bus/tests/test_handoffs.py -q -p no:cacheprovider --no-cov` | `24 passed` | `24 passed, 1 warning in 1.43s` | **0** | PASS |
| 2 | `python scripts/verify-coo.py` | `13/13 checks passed` + `result: PASS` | `13/13 checks passed · workdir=/tmp/opencode/coo-d2-tn_00uce` + `result: PASS` | **0** | PASS |
| 3a | `git show HEAD:bus/evidence/2026-11-30/d3-coo/eval.json > /tmp/coo-d3-baseline.json` | (baseline from git, not from a file just written) | 27,942 bytes extracted, `generated_at: 2026-11-30T09:49:44Z` | **0** | PASS |
| 3 | `python scripts/d3_coo_eval.py --verify-against /tmp/coo-d3-baseline.json` | `VERIFY PASSED — 27 cases reproduced` (7 files compared; harness excluded) | `VERIFY PASSED — 27 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).` | **0** | PASS |
| 4 | `python scripts/d3_coo_eval.py` | `cases=27 pass=27 fail=0` + `result: PASS` | `cases=27 pass=27 fail=0 · 4.5s` + `result: PASS` | **0** | PASS |

Ordering was respected: replay (3) before fresh eval (4), baseline taken only from `git show HEAD:…`. No `[FAIL]` lines appeared in either D3 run.

Evidence: `01-pytest.log`, `02-verify-coo.log`, `03a-baseline-extract.log`, `03-verify-against.log`, `04-fresh-d3.log`.

---

## 2. Claim checks

| # | Claim | Verdict | Evidence |
|:-:|:--|:--:|:--|
| 1 | §2 worktree `.venv` symlink: was it needed, and documented before the error? | **PASS** | `source .venv/bin/activate` before §2 → `bash: .venv/bin/activate: No such file or directory`, exit 1. §2 (lines 24–27) documents `ln -s …/.venv .venv` **before** §3. Symlink applied verbatim; `git status` stayed clean (`.venv/` is gitignored, line 99). |
| 2 | §4 snippet without busd returns `bus_unavailable` instead of crashing | **FAIL** | Snippet as printed crashes: `KeyError: 'contract'`. The MCP tool itself *does* return the `bus_unavailable` payload gracefully — but the snippet cannot display it. See §2.1 below. |
| 3 | §8 non-goals: planned dept → `NOT_OPERATIONAL`; `from == to` → `SELF_HANDOFF` | **PASS** | Against a throwaway current busd: `to_dept="cfo"` → `http_status 422`, `error.code NOT_OPERATIONAL`; `from_dept="cto", to_dept="cto"` → `http_status 422`, `error.code SELF_HANDOFF`. Policy also reported `contract: handoff/1` and `operational_departments: ["cto","content-creator","product","legal"]`. |

### 2.1 Claim 2 — exact output

**Environment note:** the host already runs a busd on `127.0.0.1:8099` (pid 1229), and that process is an **older generation**: `coo_bus_policy` against it returns HTTP 404 `{"detail": "Not Found", …}`. It was not restarted or killed. Two runs:

**(a) Snippet verbatim, default URL (host busd up but stale):**
```
Traceback (most recent call last):
  File "<stdin>", line 15, in <module>
KeyError: 'contract'
```
exit=1. Raw tool payload was `{"detail": "Not Found", "http_status": 404, "runtime": {…}, "status": "error"}`.

**(b) Snippet verbatim, `SOLOCORP_BUS_URL=http://127.0.0.1:8199` (closed port — the runbook's own §6 cause "busd ไม่รัน / URL ผิด"):**
```
Traceback (most recent call last):
  File "<stdin>", line 15, in <module>
KeyError: 'contract'
```
exit=1. The underlying tool response was correct and graceful:
```json
{"bus_url": "http://127.0.0.1:8199", "error": "bus_unavailable",
 "message": "URLError: <urlopen error [Errno 111] Connection refused>",
 "runtime": {"status": "current", "restart_required": false, ...}, "status": "error"}
```
(`isError: false` — the MCP did not crash.)

**(c) Control — same snippet verbatim against a throwaway current busd:** prints `handoff/1`, snippet exit 0. So the snippet's happy path is fine; only the error path is broken.

**Why it fails:** `print(json.loads(r["content"][0]["text"])["contract"])` assumes every tool response carries `contract`. Any error envelope (bus down, 404 from a stale busd, 401, 429…) raises `KeyError`. This contradicts runbook line 100: *"ต้องได้ `handoff/1` (ถ้า busd ไม่รัน จะได้ `bus_unavailable` — ถูกต้อง ไม่ใช่ crash)"* — a reader following §4 literally sees a traceback, not `bus_unavailable`.

---

## 3. §6 restore

| Step | Result |
|:--|:--|
| `git status --short` before restore | 6 modified files: `bus/evidence/2026-11-30/d2-coo/{eval.json,eval.log}`, `bus/evidence/2026-11-30/d3-coo/{eval.json,eval.log,table.md}`, `docs/certification/D3-coo-2026-11-30.md` |
| `git checkout -- bus/evidence/2026-11-30/d2-coo bus/evidence/2026-11-30/d3-coo docs/certification/D3-coo-2026-11-30.md` | exit 0 |
| `git status --short` after restore | **empty** (also empty with `--untracked-files=all`) |
| `git rev-parse HEAD` | unchanged `c150c2a` |

The §6 note is accurate: the D2 harness does dirty `d2-coo/` (2 files), so restoring only D3 would leave the tree dirty. Both paths in the restore command are required.

Only my own `report.md` appears untracked after this report is written.

---

## 4. Findings

### F1 — BLOCKING (documentation): §4 snippet crashes instead of surfacing `bus_unavailable`
- **Where:** `docs/runbooks/COO-MCP.md` §4, lines 94–100.
- **What:** `["contract"]` is indexed unconditionally; every error envelope raises `KeyError: 'contract'`.
- **Impact:** the runbook explicitly promises "ไม่ใช่ crash"; a verifier or new client author hits a traceback and cannot see the documented error code. The MCP product behavior itself is correct.
- **Doc-only fix (no product change needed):** print the parsed payload and fall back, e.g.
  `payload = json.loads(r["content"][0]["text"]); print(payload.get("contract") or payload)`
  (optionally plus a sentence: "ถ้า busd ไม่พร้อม will print `status:error, error:bus_unavailable`").
- **Re-test after fix:** rerun 2.1(b) — should print the `bus_unavailable` JSON with exit 0.

### F2 — MEDIUM (environment / missing troubleshooting row): a *running but stale* busd looks like a crash
- **Where:** §4 default URL (no `SOLOCORP_BUS_URL`), §6 troubleshooting table.
- **What:** on this host busd is listening on 8099 but predates the COO endpoints → `404 Not Found`; the snippet then raises the same `KeyError`. The table has rows for `bus_unavailable` and for `Address already in use`, but none for "busd is running and returns 404".
- **Impact:** a reader cannot distinguish "wrong branch's busd" from "snippet bug" without reading product code.
- **Suggestion:** add a row: `404 Not Found จาก busd | busd รุ่นเก่า/คนละ branch | restart busd จาก commit ที่ตรวจ หรือใช้ harness เปิด busd ชั่วคราว`.

### F3 — MINOR (precision): §6 symptom text does not match the §3 failure mode
- §6 lists `FileNotFoundError: '.venv/bin/python3'` for "รันจาก worktree". For the §3 path (`source .venv/bin/activate`) the actual failure is `bash: .venv/bin/activate: No such file or directory`, exit 1. `FileNotFoundError` matches only the §4 snippet invocation. Both are fixed by §2, but the symptom string would send a reader looking for the wrong error.

### F4 — MINOR (ambiguity): §4 does not restate cwd/PYTHONPATH
- The snippet uses relative `.venv/bin/python3` and `python -m axis_mcp.coo`, so it only works from the repo/worktree root with `PYTHONPATH=.` established in §3. A reader who jumps to §4 gets a different failure; §2/§3 cover it but §4 does not say so.

### F5 — INFORMATIONAL (verified positive): restore note is correct
- D2 harness dirties exactly `bus/evidence/2026-11-30/d2-coo/{eval.json,eval.log}`; §6's two-directory restore returns a clean tree. No extra artifacts were produced by the D3 runs.

### F6 — TRIVIAL (wording)
- §3 table says "(7 files compared; harness excluded)"; the script prints "(7 files; harness excluded)". Number matches; cosmetic only.

### Environment caveat (not a runbook defect)
- Host busd on `127.0.0.1:8099` (pid 1229) is an older generation and was left untouched. All positive/negative bus tests used throwaway busd instances (temp DB + temp bus root under `/tmp/opencode`, ephemeral ports), started and terminated by my own scripts. No MCP server was restarted or killed.

---

## 5. Verdict

**NEEDS WORK.**

- Four §3 commands: **all match** the runbook table (24 passed / 13-13 / VERIFY PASSED 27 / 27 pass), all exit 0.
- Tree restore: **clean** (empty `git status --short`; HEAD unchanged).
- Claim 1 (`.venv` symlink): **holds**.
- Claim 2 (`bus_unavailable` instead of crash): **fails at the snippet level** — the MCP is correct, the runbook's copy-paste snippet crashes with `KeyError`.
- Claim 3 (`NOT_OPERATIONAL` / `SELF_HANDOFF`): **holds** (both 422 with the documented codes).

Product code is not implicated. The blocking item is a one-line documentation fix in §4 plus a troubleshooting row for a stale busd (F2). Re-run §4's no-busd case after the fix; if it prints the `bus_unavailable` JSON, D4 can be re-assessed. I have **not** signed the runbook's §10 sign-off table.

**Evidence location:** `/tmp/opencode/coo-d4-check-logs/` (01–08 logs + probe scripts).

---

# Round 2 (post-fix) — commit `7fca7ee`

| Field | Value |
|:--|:--|
| Date | 2026-11-30T10:07:58Z |
| Identity | Reality Checker subagent (same independent verifier; did not build the COO MCP) |
| Commit | `7fca7ee7a428477ae670eac2b1f731b18f2eead6` — "fix(runbook): make §4 print the error path it promises; add stale-busd row" |
| Delta vs Round 1 | `c150c2a..7fca7ee`: **`docs/runbooks/COO-MCP.md` only**, 1 file, +6/−3 (no product code) |
| Environment | same worktree `/tmp/opencode/coo-d4-check`, Python 3.12.3, repo `.venv` symlink per §2 |
| Method | §4 snippet **extracted programmatically from the markdown** (between "Manual stdio" and the closing fence) and executed verbatim — not retyped. Live busd 8099 never contacted; all busd instances were throwaway (temp DB + temp bus root, ephemeral ports) and terminated. |

## R2 checklist

| # | Check | Actual | Result |
|:-:|:--|:--|:--:|
| 1 | §4 snippet, no busd reachable → `bus_unavailable`, exit 0, no traceback | stdout `bus_unavailable`; stderr empty; exit **0**; 0 occurrences of `Traceback` | PASS |
| 2 | §4 snippet, current throwaway busd → `handoff/1` | stdout `handoff/1`; stderr empty; exit **0** (busd `http://127.0.0.1:34797`, temp workdir `/tmp/opencode/coo-r2-snippet-yo3i8wb_`) | PASS |
| 3 | §6 row for stale busd 404 + `.venv` symptom matches real message | Both present (lines 130–131, quoted below) | PASS |
| 4 | Four §3 commands still match | 24 passed · 13/13 + PASS · VERIFY PASSED 27 · cases=27 pass=27 fail=0 + PASS; all exit **0** | PASS |
| 5 | §3 + §6 restore clean | 6 modified files → checkout → only `?? report.md` | PASS |

## R2.1 §4 outputs (snippet extracted from the file, executed verbatim)

Extraction: 895 bytes from `docs/runbooks/COO-MCP.md` → `r2-snippet.sh`; run with `bash r2-snippet.sh` from the worktree root. Logs: `r2-01-no-busd.{out,err}`, `r2-02-with-busd.out`.

**No busd reachable** (`SOLOCORP_BUS_URL=http://127.0.0.1:8199`, closed port):
```
exit=0
--- stdout ---
bus_unavailable
--- stderr ---
(empty)
--- Traceback occurrences: 0 ---
```

**Current throwaway busd:**
```
temp_busd url=http://127.0.0.1:34797 workdir=/tmp/opencode/coo-r2-snippet-yo3i8wb_
snippet_exit = 0
snippet_stdout: handoff/1
snippet_stderr: (empty)
```

This fixes F1: the error path no longer raises `KeyError`.

## R2.2 §6 rows (verified verbatim)

- **Line 130:** `| \`No such file or directory\` ตอน \`source .venv/bin/activate\` หรือ pytest | รันจาก worktree ที่ไม่มี \`.venv\` | \`ln -s <main>/.venv .venv\` (§2) |` — now matches the real `bash: .venv/bin/activate: No such file or directory` failure observed in Round 1 (F3 resolved).
- **Line 131:** `| \`/v1/handoff\` ตอบ **404** ทั้งที่ busd รันอยู่ | busd เป็น process รุ่นเก่า (เริ่มก่อนโค้ดใหม่) | รีสตาร์ท busd ให้โหลด \`central_bus/main.py\` รุ่นปัจจุบัน |` — the stale-busd row exists (F2 resolved). The endpoint wording is accurate: the stale-simulation logged the actual call as `GET /v1/handoff/policy`.

## R2.3 Four commands re-run (all four, not just replay)

Re-ran all four because the request was "run §3 + §6 once more" and the cost is ~10 s; the runbook-only diff meant the numbers were expected to be unchanged, and they are.

| # | Command | Actual (tail) | Exit | Match |
|:-:|:--|:--|:--:|:--:|
| 1 | `python -m pytest tests/test_coo_mcp.py central_bus/tests/test_handoffs.py -q -p no:cacheprovider --no-cov` | `24 passed, 1 warning in 1.22s` | **0** | ✅ 24 |
| 2 | `python scripts/verify-coo.py` | `13/13 checks passed · workdir=/tmp/opencode/coo-d2-9g6kpfzh` + `result: PASS` | **0** | ✅ 13/13 |
| 3 | `git show HEAD:bus/evidence/2026-11-30/d3-coo/eval.json > /tmp/coo-d3-baseline.json` then `python scripts/d3_coo_eval.py --verify-against /tmp/coo-d3-baseline.json` | `VERIFY PASSED — 27 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).` | **0** (both) | ✅ 27 |
| 4 | `python scripts/d3_coo_eval.py` | `cases=27 pass=27 fail=0 · 4.1s` + `result: PASS` | **0** | ✅ 27 |

Logs: `r2-10-pytest.log`, `r2-11-verify-coo.log`, `r2-12-verify-against.log`, `r2-13-fresh-d3.log`.

## R2.4 Restore

Before: the same 6 modified files (2 × `d2-coo`, 3 × `d3-coo`, 1 × D3 doc) plus `?? report.md`.
After §6's two-directory checkout: `?? report.md` only; HEAD unchanged `7fca7ee`; no throwaway busd left running (only the pre-existing live pid 1229 on 8099, untouched).

## R2 findings

### F1 — RESOLVED (was blocking)
§4 now prints `bus_unavailable` (no busd) and `handoff/1` (current busd); no traceback in either case.

### F2 — RESOLVED
§6 line 131 adds the stale-busd 404 → restart row.

### F3 — RESOLVED
§6 line 130 now quotes `No such file or directory`, matching the observed `source .venv/bin/activate` failure.

### F7 — NEW, MINOR / NON-BLOCKING (documentation): the new §4 sentence overclaims for a *stale* busd
- **Where:** §4, the line after the snippet: *"ถ้า busd ไม่รัน/เป็นรุ่นเก่า จะพิมพ์ `bus_unavailable`"*.
- **Measured:** with a running-but-stale busd simulated as 404 JSON on a free port (no live-8099 contact), the snippet prints `None`, exit 0, no traceback: `snippet_stdout: 'None'`, endpoint hit `GET /v1/handoff/policy` (`r2-03-stale-sim.out`).
- **Why:** a 404 payload is `{"detail": "Not Found", "http_status": 404, "status": "error"}` — no `contract`, no top-level `error`, so `payload.get("contract") or payload.get("error")` yields `None`.
- **Impact:** no crash and no dead end — §6 line 131 correctly diagnoses the 404 and says to restart busd — but §4 and §6 disagree on the symptom, and "ทั้งสองกรณีคือ 'ทำงานถูก'" is only true in the weak sense. A reader with a stale busd sees `None`, not the promised word.
- **Suggested one-line fix (doc only, not required for D4):** `print(payload.get("contract") or payload.get("error") or payload.get("detail"))`, or print the whole payload when `status != "ok"`.
- **Not treated as a D4 blocker:** it does not touch the four commands, the documented no-busd error path, or restore; the correct diagnosis is one row below in §6.

## R2 final verdict

**PASS.**

- 4/4 §3 commands exit 0 and reproduce the runbook numbers (24 · 13/13 · 27 · 27).
- §4 no-busd error path now prints `bus_unavailable` with exit 0 and no traceback; current-busd path prints `handoff/1`.
- §6 contains the stale-busd 404 row; the `.venv` symptom text matches the real message.
- §6 restore returns the worktree to clean; only `report.md` is untracked.
- Residual F7 is a documentation wording defect in the auxiliary snippet, mitigated by §6, and does not affect the certified procedure.

**§10 sign-off line:**

```
Reality Checker subagent · 7fca7ee · 4/4 commands exit 0 · PASS
```

---

# Round 3 (F7 closure) — commit `15d8c79`

| Field | Value |
|:--|:--|
| Date | 2026-11-30T10:09:54Z |
| Identity | Reality Checker subagent (same independent verifier) |
| Commit | `15d8c798689a20457e3551a8ebdd2c19b3d21e9f` — "fix(runbook): print the 404 detail too, so a stale busd never shows None" |
| Delta vs Round 2 | `7fca7ee..15d8c79`: **`docs/runbooks/COO-MCP.md` only**, 1 file, +3/−3 (no product code) |
| Method | §4 snippet re-extracted programmatically from the markdown (931 bytes) and executed verbatim. Live busd 8099 never contacted; throwaway busd + 404 simulator on ephemeral ports, both terminated. |

## R3.1 Code + sentence (check 1)

Print line now:
```python
print(payload.get("contract") or payload.get("error") or payload.get("detail") or payload)
```
Fall-through order: `contract` → `error` → `detail` → whole payload.

Sentence after the snippet, verbatim:
```
ต้องได้ `handoff/1` เมื่อ busd ทันสมัย · ถ้า busd ไม่รัน จะพิมพ์ `bus_unavailable` ·
ถ้า busd เป็นรุ่นเก่า (404) จะพิมพ์ `detail` ของ error — ไม่มีกรณีใดเป็น traceback
```
It names all three outcomes (handoff/1 · bus_unavailable · detail on 404) and the no-traceback guarantee. **PASS.**

## R3.2 Three conditions, verbatim snippet (check 2)

Logs: `r3-01-no-busd.{out,err}`, `r3-02-with-busd.out`, `r3-03-stale-sim.out`.

**(1) No busd reachable** (`SOLOCORP_BUS_URL=http://127.0.0.1:8199`, closed port):
```
exit=0
stdout: bus_unavailable
stderr: (empty)
traceback_count=0
```

**(2) Current throwaway busd** (`http://127.0.0.1:46611`, temp DB + temp bus root):
```
temp_busd url=http://127.0.0.1:46611 workdir=/tmp/opencode/coo-r2-snippet-82humad6
snippet_exit = 0
snippet_stdout: handoff/1
snippet_stderr: (empty)
```

**(3) 404 responder (stale busd)** (`http://127.0.0.1:53467`, responds 404 `{"detail":"Not Found",...}`):
```
stale-sim url=http://127.0.0.1:53467
snippet_exit = 0
snippet_stdout: 'Not Found'
snippet_stderr: (empty)
endpoints hit: ['GET /v1/handoff/policy']
```
`detail` text is printed; **no `None`**, no traceback. **PASS.**

## R3.3 Scope check (check 3)

`git diff --name-status 7fca7ee 15d8c79` → `M docs/runbooks/COO-MCP.md` only. No product code, tests, evidence, or config changed. **PASS.**

## R3.4 Four commands at `15d8c79` (to make the sign-off literal)

The delta is runbook-only, but the sign-off asserts 4/4 at this commit, so all four were re-run here rather than inherited from `7fca7ee`:

| # | Command | Actual | Exit |
|:-:|:--|:--|:--:|
| 1 | pytest (same args as §3) | `24 passed, 1 warning in 1.27s` | **0** |
| 2 | `python scripts/verify-coo.py` | `13/13 checks passed · workdir=/tmp/opencode/coo-d2-eipzsidu` + `result: PASS` | **0** |
| 3 | `git show HEAD:…` + `d3_coo_eval.py --verify-against` | `VERIFY PASSED — 27 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).` | **0** |
| 4 | `python scripts/d3_coo_eval.py` | `cases=27 pass=27 fail=0 · 4.1s` + `result:   PASS` | **0** |

Restore: 6 modified evidence/doc files → `git checkout -- bus/evidence/2026-11-30/d2-coo bus/evidence/2026-11-30/d3-coo docs/certification/D3-coo-2026-11-30.md` → only `?? report.md`; HEAD `15d8c79`.

Logs: `r3-10-pytest.log`, `r3-11-verify-coo.log`, `r3-12-verify-against.log`, `r3-13-fresh-d3.log`.

## R3 verdict

**PASS.**

- F7 is closed: stale busd now prints `Not Found` (the `detail` text), never `None`; the sentence names all three outcomes and the no-traceback guarantee.
- No-busd → `bus_unavailable`; current busd → `handoff/1`; both exit 0.
- Commit scope is the runbook only (+3/−3).
- 4/4 §3 commands exit 0 at this commit and reproduce 24 · 13/13 · 27 · 27; §6 restore leaves only `report.md`.

**§10 sign-off line:**

```
Reality Checker subagent · 15d8c79 · 4/4 commands exit 0 · PASS
```

---

# Round 4 (5-department wiring) — commit `af01364`

| Field | Value |
|:--|:--|
| Date | 2026-11-30T10:23:38Z |
| Identity | Reality Checker subagent (same independent verifier) |
| Commit | `af013646dd62fae4f809b82cf736756ce9ad57b0` — "chore(coo): re-issue D2/D3 evidence for the wiring commit" |
| Delta vs Round 3 | `15d8c79..af01364`, 55 files: runbook `+9/−6`; code/config/registry/scripts/tests; D2/D3 evidence re-issued; D4 logs from Rounds 1–3 committed to `bus/evidence/2026-11-30/d4-coo/` |
| Runbook sha256 | `63fa366388b4b2172c31a8833a8b6add190f47a9413a192c8a02ca5b87278a0b` |
| Worktree | `/tmp/opencode/coo-d4-check` recreated detached at `af01364` (see incident note) |

## R4.0 Setup incident and recovery (disclosed)

`/tmp` was cleaned between rounds: `/tmp/opencode/coo-d4-check` (and its logs/report) no longer existed. The setup `cd` failed, so `git fetch` + `git checkout -q FETCH_HEAD` were executed by the shell in its current directory, `/data/projects/Lab-solocorp-os2.4` — the maker's repo, which was already on branch `feat/coo-wiring` at `af01364`.

- **Effect:** HEAD was detached at the *same commit* (`af01364`). No tracked file changed: `git status --short` showed only pre-existing `?? out/`, and `git diff --stat` was empty.
- **Recovery:** `git checkout feat/coo-wiring` → branch restored, HEAD `af01364`, status unchanged (only `?? out/`). No branch content, commit, or tracked file was edited.
- **Then:** `git worktree add --detach /tmp/opencode/coo-d4-check af01364`, `.venv` re-linked per §2, and `report.md` re-seeded from the committed `bus/evidence/2026-11-30/d4-coo/verifier-report.md` (335 lines — byte-equivalent to the Rounds 1–3 report). Rounds 1–3 above are that preserved report.

## R4.1 Runbook delta accuracy (check 1) — PASS

§5 `NOT_OPERATIONAL` row, verbatim:
```
| `NOT_OPERATIONAL` | ปลายทางไม่ใช่แผนก operational | ใช้ 5 แผนก: cto · content-creator · product · legal · coo (ดู `config/departments.json`) |
```
Against the org map in this tree (`config/departments.json` → `operational[].id`):
```
cto, content-creator, product, legal, coo        (5 — same ids, same order)
```
Runtime confirmation (not just the file): D2 `policy_operational_set` →
`{'actual': ['content-creator', 'coo', 'cto', 'legal', 'product'], 'expected': ['content-creator', 'coo', 'cto', 'legal', 'product']}`; D3 P1 passed with `operational == config/departments.json`.

Both harnesses now derive the expected set from `config/departments.json` (D2 line 164–168, D3 `_expected_operational()`), so the five-department claim is asserted by the re-issued evidence, not merely documented.

§10 still carries the old sign-off (`15d8c79`), as expected; it must be replaced with the line at the end of this section.

## R4.2 Four commands at `af01364` (check 2) — PASS

| # | Command | Actual (tail) | Exit |
|:-:|:--|:--|:--:|
| 1 | `python -m pytest tests/test_coo_mcp.py central_bus/tests/test_handoffs.py -q -p no:cacheprovider --no-cov` | `24 passed, 1 warning in 1.59s` | **0** |
| 2 | `python scripts/verify-coo.py` | `13/13 checks passed · workdir=/tmp/opencode/coo-d2-ylhd391s` + `result: PASS` | **0** |
| 3 | `git show HEAD:bus/evidence/2026-11-30/d3-coo/eval.json > /tmp/coo-d3-baseline.json` then `python scripts/d3_coo_eval.py --verify-against /tmp/coo-d3-baseline.json` | `VERIFY PASSED — 27 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).` | **0** (both) |
| 4 | `python scripts/d3_coo_eval.py` | `cases=27 pass=27 fail=0 · 4.3s` + `result:   PASS` | **0** |

Logs: `r4-10-pytest.log`, `r4-11-verify-coo.log`, `r4-12-verify-against.log`, `r4-13-fresh-d3.log`.

**Order followed (check 3):** baseline was extracted with `git show HEAD:…` (HEAD = `af01364`, the re-issued evidence) **before** any D3 run, and the replay (`--verify-against`) ran **before** the fresh eval, exactly as §3's warning requires. The fresh run therefore could not contaminate the baseline.

## R4.3 Restore (check 4) — PASS

Before: `M` on `bus/evidence/2026-11-30/d2-coo/{eval.json,eval.log}`, `bus/evidence/2026-11-30/d3-coo/{eval.json,eval.log,table.md}`, `docs/certification/D3-coo-2026-11-30.md` (6 files).
Command: `git checkout -- bus/evidence/2026-11-30/d2-coo bus/evidence/2026-11-30/d3-coo docs/certification/D3-coo-2026-11-30.md` → exit 0.
After: `git status --short` → `?? report.md` only; `git diff --stat` empty; HEAD unchanged `af01364`.

## R4.4 §4 snippet (check 5) — unchanged, skipped

`git diff 15d8c79 af01364 -- docs/runbooks/COO-MCP.md` touches only the §5 row and §10. No `payload`/`print(`/snippet lines changed (the only "+" line mentioning §4 is the §10 metadata row). The three-state test from Round 3 therefore still applies and was not re-run.

## R4 findings

### F8 — MINOR / NON-BLOCKING (documentation, induced by this delta): §7 still names `policy_four_operational`
- §7 step 4 (line 154): *"รัน D3 ใหม่ — `policy_four_operational` จะเปลี่ยนเป็นจำนวนใหม่ (แก้ expectation ตามจริง)"*.
- At `15d8c79` that D2 check existed; `ac81d21` renamed it to `policy_operational_set` (D3 P1 now derives the set from `config/departments.json`). `grep -rn policy_four_operational` over the tree finds **only** this runbook line.
- Impact: a reader adding a department searches for a check that no longer exists; the "แก้ expectation" advice is also outdated because P1 reads the org map.
- Suggested fix (doc only): `รัน D3 ใหม่ — P1 derives the operational set from config/departments.json (ไม่ต้องแก้ expectation)`.
- Not a D4 blocker: §7 is the future-work how-to, not the §2–§6 reproduction procedure that was re-verified.

### F9 — INFORMATIONAL (code comment): stale "four" in the D2 harness docstring
- `scripts/verify-coo.py` line 8 still says "policy exposes the four operational departments". The check itself is correct (`policy_operational_set`, five). Comment-only.

### Observation — §10 metadata note is ambiguous
- §10's `หมายเหตุ` says "หลังเซ็นแก้เฉพาะ §10 (metadata)". The §10 fill was `32cf9a2`, but `ac81d21` afterwards changed the §5 row (4→5), so "only §10 was edited after signing" is not true of the branch as it stands. Recommend dropping or rewording that note when replacing the sign-off, and updating `Commit ที่ตรวจ` to `af01364`.

## R4 verdict

**PASS.**

- §5's five-department row matches `config/departments.json` and the runtime policy.
- 4/4 commands exit 0 at `af01364`: 24 · 13/13 · 27 · 27.
- Replay used `git show HEAD` and ran before the fresh eval.
- §6 restore is clean (only `report.md` untracked).
- §4 is unchanged, so its three-state evidence stands.
- F8/F9 and the §10 note are documentation-only and outside the certified §2–§6 procedure; F8 should be fixed in the next doc pass.

**§10 sign-off line:**

```
Reality Checker subagent · af01364 · 4/4 commands exit 0 · PASS
```
