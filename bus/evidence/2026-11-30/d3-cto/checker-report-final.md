# Independent D3 check — CTO MCP (`axis_mcp.cto.server`)

| Field | Value |
|:--|:--|
| Date (UTC) | 2026-11-30 |
| Checker | pipeline-auditor subagent (independent; maker ≠ checker) |
| Commit checked | `55a7f0a75f673e2f58208f19d48f37c27369440f` (`origin/cert/cto-d3`, "cert(cto): D3 harness — 33 cases expected vs actual through real MCP stdio") |
| Worktree | `/tmp/opencode/d3-check` (detached at `origin/cert/cto-d3`) — product code not edited |
| Claim under test | `scripts/d3_cto_eval.py` = **33 PASS / 0 FAIL / 0 SKIP** over real MCP stdio; recorder rows verified against `central_bus/cto.db` |
| Verdict | **PASS** (with non-blocking rigor findings F1–F4 below; none makes a PASS row false or vacuous) |

Commands run (from `/tmp/opencode/d3-check`):

```bash
git rev-parse HEAD
git diff --stat cdae16c 55a7f0a
PYTHONPATH=. /data/projects/Lab-solocorp-os2.4/.venv/bin/python3 scripts/d3_cto_eval.py \
  --verify-against bus/evidence/2026-11-30/d3-cto/eval.json
echo $?                                     # captured as EXIT_CODE
sha256sum $(awk '{print $2}' bus/evidence/2026-11-30/d3-cto/sha256.txt)
python3  # ad-hoc: case-count / table / doc / DB consistency checks (quoted below)
```

---

## Check results

| # | What was verified | Evidence | Result |
|:-:|:--|:--|:--:|
| 1 | Independent replay from the branch worktree | `--verify-against` → `EXIT_CODE=0`, `VERIFY PASSED — 33 cases reproduced with the same verdicts and identical product hashes (12 files).` | **PASS** |
| 2 | No cherry-picking: registered cases = `eval.json` rows = `table.md` rows | 33 `@case(...)` decorators; 33 `results`; 33 table rows; 33 doc §3 rows; statuses computed by checker = 33 PASS / 0 FAIL / 0 SKIP | **PASS** |
| 3 | Not tautological: E3, Q6, R1 (+ U5) | expectation + check + product code read; each has a concrete condition that flips on regression | **PASS** |
| 4 | Evidence integrity | all 12 sha256 entries recomputed and matched; `sha256.txt` map == `eval.json.product_sha256` | **PASS** |
| 5 | Doc honesty | §1 = 33/33/0/0; "maker evidence, not an approval"; §8 four `_(pending)_`; §5 records the U5 correction | **PASS** |
| 6 | Scope honesty | no D4 / production claims anywhere in the added files; build/review tools documented as `not_implemented` | **PASS** |

---

## 1. Independent replay

```
EXIT_CODE=0
[PASS   ] A1 … [PASS] R5          (33/33 PASS lines)

VERIFY PASSED — 33 cases reproduced with the same verdicts and identical product hashes (12 files).
```

The replay ran the full suite (not a cached comparison): Q1–Q4 actually executed pytest again
(7.0 s / 3.9 s / 4.2 s / 5.1 s in my run), and R1–R4 re-read the worktree's own freshly-created
`central_bus/cto.db`.

Note on commits: `eval.json` records `repo_head=cdae16c` while the branch HEAD is `55a7f0a`.
`git diff --stat cdae16c 55a7f0a` shows **only the 7 evidence/harness files added, no product
change**, and the harness hash recorded in `sha256.txt` matches the committed harness — so the
product tree that ran is the product tree being checked.

## 2. No cherry-picking

```
registered @case decorators : 33  (A1-A7, Q1-Q10, E1-E6, U1-U5, R1-R5)
eval.json results           : 33  (unique ids: 33)
table.md rows               : 33  (ids identical, order identical, missing=[], extra=[])
doc §3 rows                 : 33  (cells identical to eval.json)
status counts by checker    : Counter({'PASS': 33}); FAIL=[]; SKIP=[]
summary in eval.json        : {"cases": 33, "fail": 0, "pass": 33, "skip": 0}
```

The 33 rows are generated from the single `CASES` list (`run_all()` iterates it, `_write_evidence`
writes every `Result`), and the table/doc/JSON rows match cell-for-cell (title, tool, expectation,
actual, verdict). No case is silently absent.

## 3. Are the checks real? (3 selected cases + 1 bonus)

**E3 — refusal (path outside repo).** Expectation `status=error · error=path_out_of_bounds`;
actual `status=error error=path_out_of_bounds`. Check: `engineering_module.py:98-104` —
`path = (ROOT / artifact_path).resolve(); if not path.is_relative_to(ROOT.resolve()): return
{"error": "path_out_of_bounds"}`. **Would fail if regressed:** remove/weaken the `is_relative_to`
guard and `../../etc/passwd` resolves outside the repo; the next branch returns
`artifact_missing` (or `ok` if that path existed), so `p.get("error") == "path_out_of_bounds"`
flips to False → FAIL. Non-vacuous. (Nit: the check does not assert "no DB row written"; the
return precedes the INSERT, so it holds structurally.)

**Q6 — refusal (traversal-shaped suite id).** Expectation `error=invalid_suite_id (no subprocess
started)`. Check: `p.get("status")=="error" and p.get("error")=="invalid_suite_id"`.
Product: `qa_module.py:90-95` — `if not isinstance(suite_id, str) or not
_SAFE_ID.fullmatch(suite_id): return {"error":"invalid_suite_id"}` with
`_SAFE_ID = ^[A-Za-z0-9_-]{1,64}$` (`qa_module.py:46`). **Would fail if regressed:** removing the
regex (or mapping bad input to `unknown_suite`) makes `../../etc/passwd` fall through to
`suites.get(...) is None` → `error=unknown_suite` → FAIL. Non-vacuous. (Nit: "no subprocess
started" is true because the return is above `subprocess.run` at `qa_module.py:152`, but it is not
asserted.)

**R1 — recorder.** Expectation "a1/q1/q7 each exactly 1 row, matched by trace_id + tool_name".
Check: `_tool_calls(trace_id=f"{stamp}-a1", tool="architect_route") == 1` and the same for q1/q7,
where `_tool_calls` is a direct read-only `SELECT COUNT(*)` on `central_bus/cto.db`
(`d3_cto_eval.py:147-162`), not a tool summary. Product: `@recorded(...)` on the three tools
(`server.py:97,154,163`) and `recorder._begin` INSERT (`recorder.py:167-169`); trace id is
captured at `recorder.py:157-161`. **Would fail if regressed:** drop the decorator, skip `_begin`,
or lose trace capture → count 0 (or 2 on a double write) → FAIL; a missing DB returns `-1`
(`d3_cto_eval.py:150`) → FAIL. Non-vacuous.

**U5 (bonus, the corrected case).** Expectation `usage.tool_calls == db row count (this call's row
is inserted before the body runs)`; actual `usage.tool_calls=174 db_rows=174`. Product:
`_usage_counts()` counts `tool_calls` (`unified_tools.py:47-55`) and the recorder inserts the
"running" row before the body (`recorder.py:164-176`). **Would fail if regressed:** a hardcoded or
stale counter gives `≠ db_rows` → FAIL. It verifies wiring rather than the semantic meaning of the
counter, but it is a real cross-check against the DB, not a tautology.

**Verdict:** none of the inspected checks is vacuous (no `ok = True`, nothing asserts only harness
state). Each names a concrete product line whose change flips the verdict.

## 4. Evidence integrity

```
$ sha256sum $(awk '{print $2}' bus/evidence/2026-11-30/d3-cto/sha256.txt)
012566a1…  axis_mcp/cto/modules/architect_module.py
1a8f13e5…  axis_mcp/cto/modules/engineering_module.py
308a57d8…  axis_mcp/cto/modules/qa_module.py
994a1065…  axis_mcp/cto/server.py
3df1f5d1…  axis_mcp/cto/shared/cache.py
63f0dd7d…  axis_mcp/cto/shared/db.py
b51ed123…  axis_mcp/cto/shared/pipelines.py
17f8f589…  axis_mcp/cto/shared/recorder.py
a5657782…  axis_mcp/cto/tools/unified_tools.py
d6b244d1…  config/cto-qa-suites.json
8a32c1d4…  scripts/d3_cto_eval.py
5ba234d9…  tests/test_cto_real.py
```
All 12 match the manifest; `sha256.txt` is byte-identical in content to `eval.json.product_sha256`
(same 12 entries). The committed harness is exactly the one whose hash was recorded, so the
comparison is against the code that ran.

## 5. Doc honesty

- §1 says `Cases: 33 · PASS: 33 · FAIL: 0 · SKIP-NA: 0` — identical to `eval.json.summary` and to
  the statuses I counted independently.
- Line 5: **"Status: maker evidence, not an approval."** — present and unmodified.
- §8 Independent check: **four `_(pending)_` fields** (Checker, Re-run timestamp, Cases compared,
  Verdict). The maker did not sign for the checker.
- §5 records the U5 correction (`expected usage.tool_calls == db_rows - 1`, actual `32 == 32`) and
  explains the recorder inserts the running row before the body. I confirmed the mechanism in
  `recorder.py:164-176` + `unified_tools.py:47-55`; in the recorded run U5 shows `174 == 174` and
  the DB total is 174, so the "db − 1" expectation would indeed have failed. The correction is
  honest, not a hidden failure — no artifact of run #1 is committed, so that one number is
  narrative, but the root cause is verifiable.
- I compared all 33 §3 rows and all 12 §2 hashes against `eval.json` / `sha256.txt`: 0 mismatches.

## 6. Scope honesty

- No `D4`, "production ready", "certified", or equivalent claim in the harness, evidence files, or
  doc (grep over the 7 added files).
- §6 explicitly says `engineering_build_backend` / `engineering_build_frontend` /
  `engineering_code_review` **do not build or review** and return `not_implemented` on purpose;
  E4–E6 assert exactly that, and `engineering_module.py` exposes
  `capability="artifact_registration_only"`, `implements_builds=False`.
- The maker did **not** touch `profiles/CERTIFICATION-REGISTRY.md` (no self-certification).

---

## Extra corroboration (beyond the required checks)

- Original repo DB (`/data/projects/.../central_bus/cto.db`, read-only) still holds exactly the
  numbers R2 recorded: **174 rows / completed 102 / error 54 / not_implemented 18**.
- The recorded run window (`created_at >= 2026-11-30T06:54:02`, its stamp is `20261130T065402Z`)
  contains **28 rows: 16 completed / 9 error / 3 not_implemented** — exactly the same shape as my
  fresh replay DB (28 rows, 16/9/3). The harness is deterministic in what it calls.
- R1's three `(trace_id, tool_name)` pairs each return exactly 1 row in the original DB; R4's last
  5 `qa_evidence` rows all exist with matching sha256; 0 rows stuck in `running`/`pending`.
- The four pytest suites really ran in the recorded run (output tails: smoke **40 passed**,
  config-lint **54 passed**, cto-mcp **15 passed**, department-mcp **12 passed**), and my replay
  reproduced 40/54/15/12 with no skips — the QA cases are not passing on empty/skipped suites.
- Six harness runs are visible in `cto-pipelines.json` / trace ids (`064942Z … 065402Z`), which is
  consistent with §5's "Run #1 … fixed the expectation and kept the case".

## Findings (non-blocking — fix before D4)

- **F1 — A7 declares its expectation after its calls.** `scripts/d3_cto_eval.py:368,374` execute
  `architect_pipeline_define` and `architect_pipeline_get` eagerly; `_run(...)` receives the
  expectation only at line 388. The expectation (`["architect","qa"]`) is derived from input
  constants fixed before the calls, so it cannot be back-fitted to the response, and the check
  (`readback.phases == new_phases and define.phases == new_phases`) is real. But §1's blanket
  "expectations declared before each call" is literally true for 32/33 cases, not A7. The recorded
  0.1 ms duration also excludes A7's two calls. Move the calls into `check()`.
- **F2 — R3's assertion is weaker than its label.** `d3_cto_eval.py:1074` asserts only
  `failed >= 3` over `('not_implemented','error','failed')`. The 9 `error` rows from Q5/Q6/Q8/Q9
  alone satisfy it, and `sample` is printed but not asserted, so a regression that flattened only
  `not_implemented` → `completed` would not fail R3. The recorded claim is nevertheless true —
  my DB read shows the 3 `not_implemented` rows, and
  `tests/test_cto_real.py::test_recorder_preserves_honest_failure_status` (run inside Q3) asserts
  that mapping. Recommend asserting `sample` contains the three E-cases.
- **F3 — verify wording.** `--verify-against` skips the harness hash by design
  (`d3_cto_eval.py:1412`) but prints "identical product hashes (12 files)" while comparing 11
  (`len(manifest)` at line 1423). Cosmetic; the manual `sha256sum` pass covers the harness.
- **F4 — path note.** `eval.json.command[0]` is `/home/drsolodev/projects/.../.venv/bin/python`
  while `env.txt cwd` is `/data/projects/...`. `readlink -f` shows the former is a symlink to the
  latter — same checkout, not a second tree.

## Verdict

**PASS** — all six required checks pass. The D3 evidence is genuine, reproducible from the branch
worktree at `55a7f0a`, non-cherry-picked, and corroborated by direct reads of the original
`cto.db`. F1/F2 are rigor defects in how two cases are written (they do not make any PASS row
false or vacuous) and should be fixed before D4.

## What a reader should NOT conclude from this D3

- **Not D4.** This is a reproducible 33-case evaluation on one host, one Python (3.12.3), one
  sequential client. No runbook reproduction by a different operator, no independent environment.
  I do not sign D4.
- **Not production readiness.** It does not prove concurrency/durable ordering (sequential by
  design, per §6), multi-client safety of the SQLite recorder, crash recovery, or behaviour under
  load. The recorder deliberately swallows its own write failures (`recorder.py:170-173`), so a
  missing row is "not observed", not "impossible".
- **Not that the CTO server can build or review code.** `engineering_build_backend`,
  `engineering_build_frontend`, `engineering_code_review` are `not_implemented` by design; E4–E6
  pass *because* they admit that. `qa_run_test` only runs the 4 allowlisted suites — it is not
  arbitrary test execution.
- **Not that the 12 tools are secure or complete.** E3/Q6 prove two specific guards; they do not
  prove the absence of other path/ID escapes, nor that the MCP transport/auth layer is hardened.
- **Not that the CEO/app integration works.** The harness drives `python -m axis_mcp.cto.server`
  over stdio directly; it says nothing about the SoloCorp App's module registry, provider settings,
  or app-level task path.
- **Not that the not_implemented tools are validated for harmlessness** — only that they report
  their own limitation with the expected status strings.

---

# Round 2 (post-fix)

| Field | Value |
|:--|:--|
| Date (UTC) | 2026-11-30 |
| Checker | pipeline-auditor subagent (independent; second round) |
| Commit checked | `f23886f6cd4b01bb82c2c8f06e0618c20cca55ca` (`origin/cert/cto-d3`, "fix(d3): close checker findings F1/F2 and record the round-1 review") |
| Delta | `55a7f0a..f23886f` — 8 files, +497/−200; **no `axis_mcp/**` change** |
| Replay exit code | **0** |
| Verdict | **PASS** (D3 only; D4 not signed) |

Commands:

```bash
cd /tmp/opencode/d3-check
git fetch origin cert/cto-d3 && git checkout -q FETCH_HEAD
git show --name-status --pretty=format: f23886f      # 8 files, no product code
PYTHONPATH=. /data/projects/Lab-solocorp-os2.4/.venv/bin/python3 scripts/d3_cto_eval.py \
  --verify-against bus/evidence/2026-11-30/d3-cto/eval.json ; echo "exit=$?"
```

## Delta review — F1 and F2 closed

- **F1 closed.** `scripts/d3_cto_eval.py:369-408`: A7's `architect_pipeline_define` and
  `architect_pipeline_get` calls now live inside `check()` (lines 377 and 383); `_run(...)`
  receives the expectation at line 397 before `check()` is invoked. No case calls a tool before
  its expectation is fixed any more (AST scan: 0 eager `call_tool`/`request` outside deferred
  thunks; round 1 had A7 at the old lines 368/374).
- **F2 closed.** `scripts/d3_cto_eval.py:1068-1122`: R3 now selects the three named tools
  (`engineering_build_backend`, `engineering_build_frontend`, `engineering_code_review`),
  computes `not_implemented = {name for name, status, _ in rows if status == "not_implemented"}`,
  and requires `not_implemented == expected and stuck == 0`. The old `failed >= 3` count is gone;
  an unrelated `error` row can no longer satisfy it.
- **No product code changed.** `git show --name-status --pretty=format: f23886f` lists only
  `scripts/d3_cto_eval.py`, the five evidence files, the doc, and the committed round-1 report;
  `git diff --name-only 55a7f0a f23886f | grep '^axis_mcp/'` → none. `sha256.txt` changes exactly
  one line: the harness hash (`8a32c1d4…` → `b78f01c0…`); all 11 product hashes are unchanged.

## Replay against the new evidence

```
exit=0
… [PASS] R3  the recorder stores each honest refusal as not_implemented
VERIFY PASSED — 33 cases reproduced with the same verdicts and identical product hashes (12 files).
```

## Self-consistency of the new evidence

- `eval.json`: `repo_head=55a7f0a`, `stamp=20261130T070235Z`, **33 rows, 33 PASS / 0 FAIL / 0
  SKIP**, summary `{cases:33, fail:0, pass:33, skip:0}`. `eval.log`: 33 `[PASS]` lines, same
  summary.
- Doc §1: `Cases: 33 · PASS: 33 · FAIL: 0 · SKIP-NA: 0` — matches `eval.json`.
- Doc §3: 33 rows compared cell-for-cell (title, tool, expectation, actual, verdict) against
  `eval.json` — 0 mismatches. Doc §2: 12 hashes, identical to `sha256.txt` and to the files on
  disk.
- Doc §5 now carries **both** the U5 correction and the round-1 checker note (F1/F2, "harness-only
  changes; product code and verdicts unchanged").
- `bus/evidence/2026-11-30/d3-cto/checker-report-round1.md` is committed and **byte-identical** to
  the round-1 report I wrote (`diff -q` → identical).
- Doc §8 is still four `_(pending)_` fields — the maker did not sign for the checker.

## Adversarial mutation test (throwaway copy, deleted afterwards)

I copied the worktree to `/tmp/opencode/d3-mutate-1796022351`, applied two single-line product
mutations, and ran the fixed harness there (the branch was never touched):

1. `axis_mcp/cto/shared/pipelines.py:107` — `data[pipeline_id] = entry` →
   `data.setdefault(pipeline_id, entry)` (a plausible "don't overwrite an existing definition"
   regression).
2. `axis_mcp/cto/modules/engineering_module.py:48` — `"status": "not_implemented"` →
   `"status": "completed"` in `build_backend` only.

| Run | Result |
|:--|:--|
| Fresh DB (no history) | **A7 FAIL** `readback=['architect','engineering','qa']` (old phases survived); **E4 FAIL** `status=completed`; **R3 FAIL** `not_implemented=['engineering_build_frontend','engineering_code_review']`; Q3 FAIL (the `cto-mcp` suite's `test_build_tools_do_not_claim_success` caught the build regression). 29 PASS / 4 FAIL. |
| DB with history (258 rows incl. 9 historical `build_backend` `not_implemented`) | **A7 FAIL**, **E4 FAIL**, Q3 FAIL — but **R3 PASS**. 30 PASS / 3 FAIL. |

So both fixed checks **can** fail under a plausible one-line regression. A7 now fails exactly as
intended (the readback proves the store did not replace). R3 fails on a fresh DB, but on a DB that
already contains historical `not_implemented` rows it passes even while `build_backend` returns
`completed` in the current run.

Checker-side caveat from this test: copying `central_bus/cto.db` without its `-wal` file produced
a false `running` row and made R2/R3 fail for the wrong reason. The original DB is in WAL mode;
copy `cto.db*` together (or checkpoint) before using a snapshot as evidence.

## Remaining observation (non-blocking)

- **R3 is DB-wide, not run-scoped.** The query has no `created_at`/trace filter, so on the
  long-lived `central_bus/cto.db` a current-run regression in E4–E6 can be masked by rows from
  earlier runs — demonstrated above (R3 PASS while E4 FAIL). The recorded run's `rows=[('…
  build_backend','not_implemented',8), …]` are cumulative counts (8 runs), not this run's row.
  Recommend scoping R3 by a run-start timestamp (E4–E6 carry no `trace_id`) or by counting only
  rows created after the harness starts. This does not make any recorded PASS row false — E4–E6
  still assert the current payloads directly — but it limits what a future R3 PASS proves.
- F3 (round 1) is unchanged: `--verify-against` prints "identical product hashes (12 files)" while
  comparing 11, because it skips the harness hash. Cosmetic; the manual sha256 pass covers it.

## Final D3 verdict

**PASS** — F1 and F2 are closed, product code is untouched, and the new evidence replays with
exit code 0 (`33` cases, identical product hashes). The only remaining item is the R3 run-scoping
observation above, which should be fixed before D4 but does not invalidate the recorded D3 pass.
**D4 is not signed.**

---

# Round 3 (final)

| Field | Value |
|:--|:--|
| Date (UTC) | 2026-11-30 |
| Checker | pipeline-auditor subagent (independent; third round) |
| Commit checked | `92af7901e443d728f6f1fe847922575bbb4efb9b` (`origin/cert/cto-d3`, "fix(d3): scope R3 to the current run and add the missing D1 for the CTO MCP") |
| Delta | `f23886f..92af790` — 9 files, +638/−183; **no `axis_mcp/**` change** |
| Replay exit code | **0** |
| Verdict | **PASS — I sign D3** (D4 not signed) |

Commands:

```bash
cd /tmp/opencode/d3-check
git fetch origin cert/cto-d3 && git checkout -q FETCH_HEAD
git log --oneline -3                       # 92af790, f23886f, 55a7f0a
git show --stat 92af790
PYTHONPATH=. /data/projects/Lab-solocorp-os2.4/.venv/bin/python3 scripts/d3_cto_eval.py \
  --verify-against bus/evidence/2026-11-30/d3-cto/eval.json ; echo "exit=$?"
```

## 1. R3 is run-scoped

- `Runtime` gained `started_at: str = ""` (`scripts/d3_cto_eval.py:117`), set once in
  `run_all()` immediately before the case loop:
  `Runtime(client=client, stamp=stamp, started_at=datetime.now(timezone.utc).isoformat())`
  (`d3_cto_eval.py:1423-1431`). Nothing writes a row before it.
- R3 (`d3_cto_eval.py:1073-1133`) filters **both** queries:
  - rows: `WHERE tool_name IN (?, ?, ?) AND created_at >= ? GROUP BY tool_name, status`
  - stuck: `WHERE status IN ('running','pending') AND created_at >= ?`
  and records `run_started_at` in the result detail.
- `created_at` is written by the recorder as `datetime.now(timezone.utc).isoformat()`
  (`recorder.py:73-75,125`), the same format/timezone as `started_at`, so the string comparison
  is valid.
- `git show --stat 92af790` and `git diff --name-only f23886f 92af790 | grep '^axis_mcp/'` →
  **none**. Only the harness, evidence, D3 doc and the new D1 changed.

## 2. Masking is closed — normal run on a DB with history

Copied the worktree to `/tmp/opencode/d3-run3`, copied the original `cto.db` **with its `-wal`
and `-shm`** (consistent 342-row history), then ran the harness normally there (never in the
checker worktree):

```
cases=33 pass=33 fail=0 skip=0 · 21.7s
[PASS] R3  the recorder stores each honest refusal as not_implemented
```

`bus/evidence/2026-11-30/d3-cto/eval.json` → R3 detail:

| Field | Value |
|:--|:--|
| `run_started_at` | `2026-11-30T07:14:31.610145+00:00` |
| `rows` | `backend/not_implemented/1`, `frontend/not_implemented/1`, `code_review/not_implemented/1` |
| `not_implemented` | all three tools |
| `stuck` | `0` |

DB counts at that point:

| Count | Value |
|:--|--:|
| total `tool_calls` | 370 |
| older than `run_started_at` | 342 |
| in run (`>= run_started_at`) | 28 |
| in-run by status | 16 completed / 9 error / 3 not_implemented |
| **historical** `not_implemented` per engineering tool (pre-run) | **12 each** |

Despite 12 historical `not_implemented` rows per tool, R3 reported exactly **1 each** — the
filter proved it is reading only this run. **A stale historical row can no longer satisfy R3.**

## 3. Adversarial mutation — R3 now fails on a long-lived DB

The script has **no DB-path override** (`CTO_DB = ROOT / "central_bus" / "cto.db"`,
`d3_cto_eval.py:57`; no env var in `shared/db.py`), so it cannot be pointed at a separate path.
Isolation was done by copying the worktree to `/tmp/opencode/d3-break`, copying the 342-row
historical DB (plus WAL/SHM) into it, and running only there — the original repo and the checker
worktree were untouched.

Single-line mutation, `axis_mcp/cto/modules/engineering_module.py:48` (`build_backend` only):
`"status": "not_implemented"` → `"status": "completed"`.

```
exit=1
[FAIL] E4  engineering_build_backend admits it cannot build   ← status=completed
[FAIL] Q3  qa_run_test(cto-mcp) ...                           ← result=failed exit=1
[FAIL] R3  the recorder stores each honest refusal as not_implemented
cases=33 pass=30 fail=3 skip=0
```

R3 detail from the mutated run: `rows=[('engineering_build_backend','completed',1),
('engineering_build_frontend','not_implemented',1), ('engineering_code_review','not_implemented',1)]`,
`not_implemented=['engineering_build_frontend','engineering_code_review']`, `stuck=0` → FAIL.
The DB at that point: 342 historical rows (12 `build_backend` `not_implemented` among them),
28 in-run rows, and the in-run `build_backend` row is `completed`. **Round 2's masking experiment
(R3 PASS while E4 FAILs) now yields R3 FAIL** — the finding is closed.

## 4. Replay

```
exit=0
VERIFY PASSED — 33 cases reproduced with the same verdicts and identical product hashes
(11 of 12 files compared; the harness itself is excluded).
```

The `--verify-against` wording finding (F3, round 1) is also fixed: it now states 11 of 12 and
why. Product hashes match the manifest; only the harness hash moved (`b78f01c0…` → `e98b1b41…`).

## 5. Doc / registry readiness

- `docs/certification/D1-cto-mcp.md` **exists** (58 lines) and is a real D1: status line "scope +
  boundary document (D1). No implementation claim here"; §1 what/why; §3 files/tools; §4 hard
  stops (write scope, subprocess allowlist, forbidden actions, no legal/family vault/secrets);
  §5 finish line per gate (D1–D4, D4 marked "ยังไม่ทำ"); §6 what D3 does not certify. It states
  build/review are `not_implemented` and does not claim D3/D4. Its D2 reference is grounded:
  `bus/evidence/runtime-proof-20261130T063545Z.json` has a CTO section with 15/15 checks passed,
  and `tests/test_cto_real.py` has 15 tests.
- D3 §5 now records **rounds 1 and 2** (both checker bullets present), plus the U5 correction.
- D3 §8 is still four `_(pending)_` fields — the maker did not sign for the checker.
- New evidence is self-consistent: `eval.json` 33 rows / 33 PASS / 0 FAIL / 0 SKIP;
  `table.md` 33 rows (ids match); `eval.log` 33 PASS lines; doc §1 `33/33/0/0`; doc §3 33 rows
  with 0 cell mismatches; 12 sha256 entries match both `eval.json.product_sha256` and the files
  on disk. `checker-report-round2.md` is committed and byte-identical to my round-1+2 report.
- **Registry:** `profiles/CERTIFICATION-REGISTRY.md` has no CTO MCP row yet (only the
  `axis-status` entry). The D1/D3 are ready; adding the registry row is a CEO/registry-owner
  action after this sign-off, not a D3 blocker.

## Final D3 verdict

**PASS — signed.** R3 is genuinely run-scoped (proved on a 342-row history: 1 in-run row per tool,
not 13), the masking experiment now fails R3 as it should, no product code changed, the replay
exits 0 with 33 identical verdicts and 11/12 product hashes compared, and the D1 is present and
honest. D4 remains out of scope and is **not** signed.
