# CFO MCP — Independent D4 Verification Report

| Field | Value |
|:--|:--|
| Date | 2026-11-30 22:12 +07:00 |
| Verifier | TestingRealityChecker — independent subagent, did not build the CFO MCP |
| Commit verified | `4c2fdd6475017479eacdf8e7d3b115df5af40b3e` — `docs(runbook): CFO MCP D4 — reproduce 15 passed / 12-12 / 25-25` |
| Branch | `origin/docs/cfo-d4` (detached HEAD in worktree) |
| Worktree | `/tmp/opencode/cfo-d4-check` |
| Environment | Linux `solocorp-main` 7.0.0-44-generic #44~24.04.1-Ubuntu SMP PREEMPT_DYNAMIC x86_64; Python 3.12.3; repo `.venv` symlinked per §2; ran from worktree root with `PYTHONPATH=.` |
| Raw logs | `/tmp/opencode/cfo-d4-check-logs/` |

## Setup (exactly as instructed)

- `git fetch origin docs/cfo-d4` → exit 0
- `git worktree add /tmp/opencode/cfo-d4-check origin/docs/cfo-d4` → exit 0 (`HEAD is now at 4c2fdd6`)
- `ls .venv` → `No such file or directory` → followed §2: `ln -s /data/projects/Lab-solocorp-os2.4/.venv .venv` → exit 0
- Nothing else was installed or configured. No services were started (§2: none needed).

## §3 commands — expected vs actual

| # | Command (run verbatim) | Expected | Actual | Exit | Result |
|:-:|:--|:--|:--|:--:|:--:|
| 1 | `python -m pytest tests/test_cfo_mcp.py -q -p no:cacheprovider --no-cov` | `15 passed` | `15 passed in 0.99s` | 0 | PASS |
| 2 | `python scripts/verify-cfo.py` | `12/12 checks passed` + `result: PASS` | `12/12 checks passed · workdir=/tmp/opencode/cfo-d2-4tnh2jjp` + `result: PASS` | 0 | PASS |
| 3 | `git show HEAD:bus/evidence/2026-11-30/d3-cfo/eval.json > /tmp/cfo-d3-baseline.json` then `python scripts/d3_cfo_eval.py --verify-against /tmp/cfo-d3-baseline.json` | `VERIFY PASSED — 25 cases reproduced` (7 files compared; harness excluded) | `VERIFY PASSED — 25 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).` | 0 (`git show` 0) | PASS |
| 4 | `python scripts/d3_cfo_eval.py` | `cases=25 pass=25 fail=0` + `result: PASS` | `cases=25 pass=25 fail=0 · 1.3s` + `result:   PASS` | 0 | PASS |

Order was kept: replay (3) before fresh eval (4), baseline pulled only via `git show HEAD:…`. All four numbers match the runbook table.

### Log tails

Step 1 (`step1-pytest.log`):
```
...............                                                          [100%]
15 passed in 0.99s
```

Step 2 (`step2-verify.log`):
```
[ok  ] missing_budget_reported

12/12 checks passed · workdir=/tmp/opencode/cfo-d2-4tnh2jjp
evidence: bus/evidence/2026-11-30/d2-cfo
result: PASS
```

Step 3 (`step3-replay.log`):
```
[PASS] M2  a past month reports only its own expenses                     0ms
[PASS] M3  zero budgets produce a note, not invented numbers              9ms
[PASS] X1  the finance files are not modified by any call (read-only)

VERIFY PASSED — 25 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).
```

Step 4 (`step4-fresh.log`):
```
cases=25 pass=25 fail=0 · 1.3s
evidence: bus/evidence/2026-11-30/d3-cfo
doc:      docs/certification/D3-cfo-2026-11-30.md
result:   PASS
```

## The three reader-relied claims

### Claim 1 — §2 worktree `.venv` symlink

- **Needed: yes.** Demonstrated by temporarily moving the symlink and running the §3 prelude: `bash: .venv/bin/activate: No such file or directory`, exit 1. Symlink restored immediately; `readlink -f .venv` → `/data/projects/Lab-solocorp-os2.4/.venv`.
- **Documented before the error: yes.** §2 (line 26) states the exact `ln -s` command before §3; §6 (line 123) repeats the symptom → action (`No such file or directory` ตอน source → worktree ไม่มี `.venv`).
- **Result: PASS** (portability caveat in finding F2).

### Claim 2 — §4 manual stdio snippet, verbatim

Exact output (`step4-manual-stdio.log`):

```
error None missing_data
```

Exit 0. No traceback. Reason: this fresh worktree has no token ledger (`bus/system/token-ledger.jsonl` is gitignored via `.gitignore:174`), so the runbook-sanctioned `error missing_data` branch applies — explicitly allowed by §4 ("ถ้า ledger ยังไม่มี — ถูกต้อง ไม่ใช่ crash"). MCP handshake succeeded (`serverInfo: {'name': 'cfo', 'version': '1.28.1'}` from the schema probe).

**Result: PASS.**

### Claim 3 — §8 `cfo_spend_request`, 0-budget department, no write

The runbook provides no invocation example for `cfo_spend_request`, so argument names were read from the live MCP `tools/list` schema (`dept`, `amount_usd`, `category`, optional `reason`). Call used: `{"dept":"legal","amount_usd":10,"category":"d4-verifier-check"}` (legal = `monthly_usd: 0` in `finance/budget.json`).

Result (`claim3-spend-call.log`):
```json
"decision": "veto",
"veto_reason": "no_budget_allocated",
"recorded": false,
"budget_usd": 0.0,
"remaining_before_usd": 0.0,
"remaining_after_usd": -10.0,
"status": "ok"
```
`decision='veto' veto_reason='no_budget_allocated' recorded=False` — all three confirmed.

Write check (`claim3-expenses-beforeafter.log`, `before.hashes` / `after.hashes`):
- `finance/expenses.jsonl`: absent before → still absent after (the file is optional per §2 and gitignored; this run had none).
- All existing finance files: SHA-256 identical before/after (3/3, `diff` exit 0): `budget.json 7c217c…241a`, `README.md c52bd3…6858`, `subscriptions.json b45bfb…301d`.
- Directory listing unchanged; no new file appeared.

**Result: PASS** (the tool did not write).

## §6 restore

`git status --short` before restore:
```
 M bus/evidence/2026-11-30/d2-cfo/eval.json
 M bus/evidence/2026-11-30/d3-cfo/eval.json
 M docs/certification/D3-cfo-2026-11-30.md
```

Ran §6 verbatim: `git checkout -- bus/evidence/2026-11-30/d2-cfo bus/evidence/2026-11-30/d3-cfo docs/certification/D3-cfo-2026-11-30.md` → exit 0.

`git status --short` after restore: **empty**. No untracked leftovers. HEAD still `4c2fdd6`, `git diff --stat` empty, no commits made.

## Findings

**F1 — §9 claims D4 evidence that does not exist in this commit (top finding).**
§9 table says D4 verifier output lives at `bus/evidence/2026-11-30/d4-cfo/` "(ใน commit เดียวกับ runbook นี้)". Commit `4c2fdd6` only adds `docs/runbooks/CFO-MCP.md` (165 lines); `git ls-tree -r HEAD | grep d4-cfo` returns nothing, and the directory does not exist in the worktree. Non-blocking for the four numbers, but a reader/reviewer following §9 finds nothing. Fix: commit the D4 evidence with the sign-off, or reword the row (e.g. "จะเพิ่มใน commit sign-off").

**F2 — `.venv` symlink cleanliness is machine-local, not reproducible on a fresh clone.**
The symlink stays out of `git status` only because this clone's untracked `.git/info/exclude` contains `.venv` (line 9). `.gitignore:99` is `.venv/`, which matches directories only; a symlink is not a directory (verified in a scratch repo: symlink shows `?? .venv`, real dir does not). On a fresh clone, following §2 then §6 leaves `?? .venv`, so the "must be empty" restore check fails for another verifier. Fix: use `.venv` (no trailing slash) in `.gitignore`, or instruct removing the symlink before the final status check.

**F3 — §8 has no call example for `cfo_spend_request`; expenses non-write check is degenerate in a fresh worktree.**
A reader must inspect `tools/list` or source to learn `dept`/`amount_usd`/`category`. Also `finance/expenses.jsonl` is optional (absent here), so "line count/hash unchanged" is really "still absent" — it still proves no write, but the runbook does not say that. Fix: add a one-line invocation example and note the absent-file case.

**F4 — minor wording: required ledger vs sanctioned missing-ledger branch.**
§2 lists the token ledger as required data; §4 correctly says a missing ledger yields `error missing_data`. In a fresh worktree the ledger is gitignored/absent, so the `ok <cost>` branch is never exercised. Worth stating the ledger path and that fresh worktrees will take the `error` branch.

## Verdict

**PASS**

- All four §3 commands match the table exactly (`15 passed`, `12/12`, `VERIFY PASSED — 25`, `cases=25 pass=25 fail=0`), all exit 0.
- The tree restores clean after §6 in this environment (`git status --short` empty).
- All three reader-relied claims hold: the `.venv` symlink was needed and documented in advance; §4 prints the sanctioned `error None missing_data` with no traceback; §8 yields `veto` / `no_budget_allocated` / `recorded: false` with zero writes to `finance/`.

Findings F1–F4 are documentation/reproducibility defects to fix before claiming the runbook is portable to a fresh clone; none changes any of the verified numbers. The runbook was not edited and D4 was not signed (§10 left untouched).

**Verifier's note:** `report.md` itself is the only post-restore addition (untracked) in the worktree. Final check after writing this report:

```
$ git status --short
?? report.md
$ git rev-parse HEAD
4c2fdd6475017479eacdf8e7d3b115df5af40b3e
$ git diff --stat
(empty)
```

No tracked file is modified, no commit was made, and the runbook is untouched.

---

# Round 2 (post-fix) — commit `40dc492`

| Field | Value |
|:--|:--|
| Date | 2026-11-30 22:16 +07:00 |
| Commit | `40dc49200e7fca3f0279783334c11f044c2785ff` — `fix(runbook): the D4 evidence arrives with the sign-off commit; ignore the .venv symlink` |
| Delta vs `4c2fdd6` | `git diff --stat 4c2fdd6 40dc492`: `.gitignore +1`, `docs/runbooks/CFO-MCP.md +5 −2` — only these two files |
| Worktree | `/tmp/opencode/cfo-d4-check` (detached HEAD at `40dc492`) |
| Round 2 logs | `/tmp/opencode/cfo-d4-check-logs/round2-*` |

## F1 — CLOSED

§9 now reads: “`bus/evidence/2026-11-30/d4-cfo/` (เพิ่มพร้อม commit ที่เซ็นกำกับ ไม่ใช่ commit ของ runbook)” — i.e. the evidence arrives with the signed commit, not this runbook commit. That matches reality: `git ls-tree -r HEAD | grep d4-cfo` → no output (`grep_exit=1`); the directory is absent at `40dc492`, which is now consistent with the text.

## F2 — CLOSED

Proven in a scratch clone with a default `info/exclude` (no `.venv` line), checked out at `40dc492`:

```
$ cat "$(git rev-parse --git-path info/exclude)"   # default comments only, no .venv
$ ln -s /data/projects/Lab-solocorp-os2.4/.venv .venv
$ git check-ignore -v .venv
.gitignore:100:.venv	.venv
checkignore_exit=0
$ git status --short
(empty)
```

After §2's `ln -s` and §6's restore (`git checkout -- bus/evidence/... docs/certification/...`, exit 0), `git status --short` is empty. A/B control: restoring the old `.gitignore` from `4c2fdd6` makes `?? .venv` appear; restoring the fixed `.gitignore` makes it disappear. The fix is what does it.

## Four §3 commands at `40dc492`

| # | Command | Expected | Actual | Exit | Result |
|:-:|:--|:--|:--|:--:|:--:|
| 1 | `python -m pytest tests/test_cfo_mcp.py -q -p no:cacheprovider --no-cov` | `15 passed` | `15 passed in 1.08s` | 0 | PASS |
| 2 | `python scripts/verify-cfo.py` | `12/12 checks passed` + `result: PASS` | `12/12 checks passed · workdir=/tmp/opencode/cfo-d2-t4mpcr0l` + `result: PASS` | 0 | PASS |
| 3 | `git show HEAD:…/eval.json > /tmp/cfo-d3-baseline.json` + `python scripts/d3_cfo_eval.py --verify-against /tmp/cfo-d3-baseline.json` | `VERIFY PASSED — 25 cases reproduced` (7 files) | `VERIFY PASSED — 25 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).` | 0 (`git show` 0) | PASS |
| 4 | `python scripts/d3_cfo_eval.py` | `cases=25 pass=25 fail=0` + `result: PASS` | `cases=25 pass=25 fail=0 · 1.4s` + `result:   PASS` | 0 | PASS |

§4 snippet re-run at `40dc492`: `error None missing_data`, exit 0, no traceback — still the documented fresh-worktree outcome.

## Restore

Before: ` M bus/evidence/2026-11-30/d2-cfo/eval.json`, ` M bus/evidence/2026-11-30/d3-cfo/eval.json`, ` M docs/certification/D3-cfo-2026-11-30.md`, `?? report.md`. §6 checkout exit 0. After: only `?? report.md`. HEAD `40dc492`; `git diff --stat` empty; no commits, no runbook edits.

## Minor ambiguities — ADDRESSED

- **F3 (§8 call shape):** present — “ตัวอย่าง: `cfo_spend_request(dept="legal", amount_usd=10, category="api")` → `veto` / `no_budget_allocated`, `recorded=false`”.
- **F4 (§2 ledger):** present — “ledger อยู่ใน `bus/system/` ซึ่ง gitignored: worktree สดจะไม่มี และ tool จะคืน `missing_data` ตามสัญญา (ไม่ใช่ crash)”.

## Round 2 verdict

**PASS.** F1 and F2 are closed; the four §3 commands still match exactly (all exit 0); restore leaves only this report; the two minor ambiguities are now documented. No new findings.

**§10 sign-off line (for the signed commit, not written by me):**

```
Reality Checker subagent · 40dc492 · 4/4 commands exit 0 · PASS
```
