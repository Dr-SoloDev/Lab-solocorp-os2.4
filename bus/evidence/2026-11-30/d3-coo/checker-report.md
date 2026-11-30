# D3 independent check — COO MCP + handoff contract

- **Date:** 2026-11-30 (UTC)
- **Identity:** pipeline-auditor subagent
- **Round 1 commit:** `952e6fc7c04151b796c6cf453b9074dc9fb426e9`
- **Round 2 commit:** `9cbbba2b721b7da45c916e6b9c3f95e6565bcbd3` (`git rev-parse HEAD` after `git checkout -q FETCH_HEAD`)
- **Worktree:** `/tmp/opencode/coo-d3-check` (detached at `origin/cert/coo-d3`; local HEAD == remote HEAD at check time)
- **Branch state:** clean before the report (`git status --short` empty), no branch edits made
- **Round 1 verdict: NEEDS WORK** (historical — findings below)
- **Round 2 final verdict: PASS** — see "Round 2 (post-fix)" at the end

## Check table

| # | Check | Verdict | Command / basis |
|:-:|:--|:--:|:--|
| 1 | Replay against committed evidence | **FAIL** | `PYTHONPATH=. .venv/bin/python3 scripts/d3_coo_eval.py --verify-against bus/evidence/2026-11-30/d3-coo/eval.json; echo exit=$?` → `exit=1`, 27 PASS / 0 FAIL, `VERIFY FAILED` on `config/departments.json` |
| 2 | No cherry-picking (script vs eval.json vs table.md vs doc §3) | **PASS** * | 27 executed cases; 25 `@case` decorators + 2 inline (X1/X2); 27/27/27/27 case IDs; only PASS/FAIL, no SKIP |
| 3 | Not tautological (V3, X1, R1) | **PASS** | Read checks + product code; exact flip conditions below; V3 confirmed by mutation |
| 4 | Adversarial mutation (isolated copy) | **PASS** | `if False and from_dept == to_dept:` → V3 FAIL, all other 26 PASS |
| 5 | Evidence integrity (`sha256.txt` vs worktree) | **FAIL** | 7/8 hashes match; `config/departments.json` recorded `d9766d…` vs actual `01b35b…` |
| 6 | Doc honesty (§1/§8/§5/§6, no D4 claim) | **PASS** † | §1 27/27/0 matches eval.json; §8 pending; §5/§6 present; no D4/production claim |

\* The literal `@case` decorator count is **25**, not 27, because X1/X2 are built inline in `run_all()`. All 27 cases are present in the script and in every evidence artifact; nothing is silently skipped. See observation N1.

† §1/§5/§6/§8 are honest about the maker's run. The doc is self-consistent with `eval.json`, but `eval.json` was generated on a different tree (see check 5). See observation N6.

---

## 1. Replay — FAIL

Command (twice, for determinism):

```bash
cd /tmp/opencode/coo-d3-check
PYTHONPATH=. /data/projects/Lab-solocorp-os2.4/.venv/bin/python3 \
  scripts/d3_coo_eval.py \
  --verify-against bus/evidence/2026-11-30/d3-coo/eval.json
echo "exit=$?"
```

Both runs: all 27 cases `[PASS]`, `[FAIL]` count = 0, then:

```text
VERIFY FAILED — the live run disagrees with the recorded one:
  - config/departments.json: sha256 changed since the recorded run
exit=1
```

The requirement was `exit=0` + `VERIFY PASSED` with identical hashes. The behavioural verdicts reproduce (27/27 PASS), but the evidence does **not** reproduce byte-for-byte at the branch tip, and the verifier exits 1.

## 2. No cherry-picking — PASS (with a harness-shape note)

| Source | Count | Notes |
|:--|:-:|:--|
| `@case("…")` decorators in `scripts/d3_coo_eval.py` | **25** | P1…R1 |
| Inline `Result(case_id="…")` in `run_all()` | **2** | X1, X2 (lines 893-906, 929-940) |
| Rows in `bus/evidence/…/eval.json` | **27** | all `PASS` |
| Rows in `bus/evidence/…/table.md` | **27** | all `**PASS**` |
| Rows in doc §3 | **27** | all `PASS` |

Case-ID set equality: script (decorators ∪ inline) == eval.json == table.md == doc §3 → **true**; no duplicates; statuses are only `PASS`/`FAIL` (no `SKIP`).

So there is no cherry-picking: every case that exists in the script appears in every evidence artifact, and every case is executed by `run_all()`. The literal “four counts = 27” proxy only holds when the two inline cases are counted; a naive decorator count is 25. This is a harness-shape issue, not hidden evidence (N1).

## 3. Not tautological — PASS (V3, X1, R1)

### V3 — self-handoff refused (`scripts/d3_coo_eval.py:478-487`)

- Check: `_refusal(...)` (lines 430-446) requires `payload["http_status"] == 422` **and** `_error_code(payload) == "SELF_HANDOFF"`.
- Product: `central_bus/handoffs.py:176-177` raises `HandoffError("self_handoff", …)` when `from_dept == to_dept`; `central_bus/main.py:367-371` maps it to HTTP 422 with `code.upper()`.
- **Flip condition:** remove/disable lines 176-177 (or move the check after the insert). A `cto → cto` dispatch would then pass every other rule (both operational, work item present, artifact present, envelope < 8 KB, under the sender rate limit) and return 200; `_refusal` would see `http_status != 422` → **FAIL**.
- Mutation below confirms this is the only guard exercised by V3.

### X1 — handoff delivered while the COO MCP is stopped (`scripts/d3_coo_eval.py:879-906`)

- Check: after `client.close()` (line 880), a direct `POST {busd}/v1/handoff` (lines 883-892); PASS only if `status == 200 and body.get("status") == "pending"` (lines 900-902).
- `client.close()` (`axis_mcp/departments/mcp_stdio.py:169-183`) closes stdin, waits, then terminates/kills; when it returns, the COO MCP subprocess is gone. The POST is issued after that, so the COO is genuinely out of the path.
- Product: `central_bus/main.py:348-372` calls `handoffs.create_handoff` in-process; it does not proxy to the COO.
- **Flip condition:** make `/v1/handoff` depend on the COO MCP (proxy/callback), or return non-200, or return a non-`pending` status. Any of these makes X1 FAIL. The check is not vacuous: it reads a live HTTP response after the MCP process has been stopped.

### R1 — rate limit after 30 handoffs in an hour (`scripts/d3_coo_eval.py:745-785`)

- Check: 30 dispatches from `content-creator` to `product`, then the 31st must return `http_status == 429` and `RATE_LIMITED` (lines 759-771).
- Product: `central_bus/handoffs.py:271-283` counts rows from the sender in the last hour; line 277 raises when `int(recent["n"]) >= RATE_LIMIT_PER_HOUR` (30), status 429.
- **Flip condition:** delete the block, change `>=` to `>`, or raise `RATE_LIMIT_PER_HOUR` above 30 → the 31st succeeds → **FAIL**. If the first 30 are rejected for another reason (e.g. 422), nothing is inserted and the 31st is also 422, not 429 → **FAIL**. The case is not vacuous.

None of the three is vacuous. (H3 and S2 have narrower assertions than their expectation text — see N2 — but they are outside the three requested.)

## 4. Adversarial mutation — PASS (isolated copy)

```bash
cp -a /tmp/opencode/coo-d3-check /tmp/opencode/coo-d3-break
# central_bus/handoffs.py, line 176:
# -    if from_dept == to_dept:
# +    if False and from_dept == to_dept:
cd /tmp/opencode/coo-d3-break
PYTHONPATH=. /data/projects/Lab-solocorp-os2.4/.venv/bin/python3 \
  scripts/d3_coo_eval.py
```

Result:

```text
[FAIL] V3  self-handoff is refused       17ms  ← http=None code=None
...
cases=27 pass=26 fail=1 · 4.2s
result:   FAIL
exit=1
```

Exactly **V3** flipped; the other 26 cases stayed PASS. The `http=None code=None` is the expected shape: the self-handoff was accepted (200) and `_refusal` read a success payload that has no `http_status`/`error`. The mutation was run only in `/tmp/opencode/coo-d3-break`; the checker worktree was not touched.

## 5. Evidence integrity — FAIL

`sha256.txt` has 8 entries. Recomputed from the checker worktree:

| File | Recorded | Actual | Match |
|:--|:--|:--|:--:|
| `axis_mcp/coo.py` | `0728fd…` | `0728fd…` | ✅ |
| `central_bus/db.py` | `38eeaf…` | `38eeaf…` | ✅ |
| `central_bus/handoffs.py` | `f681b5…` | `f681b5…` | ✅ |
| `central_bus/main.py` | `d6d135…` | `d6d135…` | ✅ |
| `central_bus/tests/test_handoffs.py` | `1e4d18…` | `1e4d18…` | ✅ |
| `config/departments.json` | `d9766d…` | `01b35b…` | ❌ |
| `scripts/d3_coo_eval.py` | `a1c443…` | `a1c443…` | ✅ (excluded from verify by design) |
| `tests/test_coo_mcp.py` | `6efe52…` | `6efe52…` | ✅ |

**7/8 match; 1 mismatch.** The harness hash matches, but `verify_against` skips it by design.

Provenance of the mismatch:

- `eval.json` records `repo_head: 9bca88d` (generated 2026-11-30T09:42:01Z, 22 s before commit `952e6fc`).
- `9bca88d` is **not an ancestor of HEAD** (`git merge-base --is-ancestor 9bca88d HEAD` → exit 1). It exists only on `chore/main-baseline` (`git branch -a --contains 9bca88d`).
- `HEAD` (`952e6fc`) is based on `682f5d6` (PR #74 merge); `config/departments.json` at `9bca88d` and at HEAD differ (`git diff 9bca88d HEAD -- config/departments.json` → 12 insertions, 76 deletions).
- The difference is **not** the four operational departments: both revisions list `cto, content-creator, product, legal`. It is the COO’s `planned` entry (scope/bottleneck/planned_functions), a `_meta.bus_contract` note, and `support_layers` (`04-orchestrator` placement), i.e. the org-map commit `6eee97c` (“COO absorbs the orchestrator role”) that is on `chore/main-baseline`, not on the cert branch.

Consequence: the 27 behavioural verdicts reproduce (all PASS), but the recorded evidence is from a different tree. The byte-level hash claim is false at the branch tip, and the replay cannot pass. The worktree is clean, so this is branch content, not a local edit.

## 6. Doc honesty — PASS (with caveats)

- **§1** “Cases: 27 · PASS: 27 · FAIL: 0” matches `eval.json` (`summary: {cases:27, pass:27, fail:0}`; 27 results, all PASS). “Exit code: 0” is consistent with a 0-failure run (the harness returns 0 iff `failed == 0`); `eval.json` itself does not record the exit code.
- **§8** all four fields are still `_(pending)_` (Checker, Re-run timestamp, Cases compared, Verdict). No signature was added by me.
- **§5** records H3’s wrong field (`handoff_id` vs the row’s `id`) and H4’s addition after run #1. It says H4 checks the envelope keys “rather than assumed”; the commit message is more specific (“H4 wrong source for the envelope path”). Accurate in substance, less explicit than the commit message (N6).
- **§6** records the honest limitations: throwaway bus root / delivery proven on disk only, no concurrency, not wired into `opencode.jsonc`/registry (D4 work), ack identity advisory (busd authenticates the client key, not the department), no idempotency. All are present and consistent with the code (`axis_mcp/coo.py` passes `agent_id` through; `create_handoff` has no dedupe key; `config/module-registry.json` has no `coo` entry).
- **No D4 / production claim:** the header says “maker evidence, not an approval”; §6 says wiring “is D4 work”; §8 is pending. Confirmed.
- **Caveat (cross-ref check 5):** §2’s `config/departments.json` hash and “Evaluated: 9bca88d” describe a tree that is not this branch. The doc is self-consistent with `eval.json`, but `eval.json` is not branch-reproducible.

## Verdict: NEEDS WORK

Blocking findings:

1. **Replay fails (check 1).** `--verify-against` exits 1 with `VERIFY FAILED` on `config/departments.json`. The required `exit=0` + `VERIFY PASSED` did not occur.
2. **Evidence is from a foreign tree (check 5).** `eval.json` was generated at `9bca88d` on `chore/main-baseline`, not at `952e6fc` on `cert/coo-d3`; the recorded `config/departments.json` hash (`d9766d…`) is not the branch’s file (`01b35b…`).

The 27 behavioural verdicts themselves are reproducible (27 PASS / 0 FAIL in both replay runs), and V3 is proven non-vacuous by mutation. The failure is evidence integrity/provenance, not a demonstrated handoff-contract defect.

**Required fix:** re-run the harness at the branch tip (or first merge the intended org-map base, then re-run) so `eval.json`, `sha256.txt`, `table.md`, and the doc are regenerated against the tree being certified; commit the regenerated evidence; then a checker re-runs `--verify-against` and, only if it prints `VERIFY PASSED` with 27 cases and identical hashes, fills §8. Do not hand-edit the hash.

## Non-blocking observations

- **N1 — decorator count.** The harness has 25 `@case` decorators + 2 inline cases (X1/X2). The four evidence artifacts all carry 27 case IDs, so nothing is skipped; but a literal “decorator count = 27” check fails. Register X1/X2 via `@case` or document the inline registration if a future checker is expected to count decorators.
- **N2 — H3/S2 expectation text overclaims.** H3’s expectation says “the same id, work_item, priority and artifacts”, but the check (lines 290-293) asserts only `id` and `work_item`. S2 says “title names from→to”, but line 681 asserts only `"cto" in title`. Tighten the check or the wording.
- **N3 — X1/X2 expectations are inline after the call.** Unlike `_run` cases, X1/X2 construct `Result(expectation=…)` after the HTTP call. The strings are static, so the risk of retrofitting is low, but it weakens the “expectations declared before each call” claim. Also X1’s `root_cause` is empty when HTTP 200 but `status != pending` (minor).
- **N4 — `verify_against` scope.** It iterates live results only (a case deleted from the script but present in the committed evidence would not be flagged), and compares status + expectation, not `actual`. It also skips the harness hash by design. Consider set equality and `actual` comparison for a stronger D4 runbook.
- **N5 — `eval.json` does not record the exit code** (the doc’s “Exit code: 0” is an inference from `fail == 0`). Minor.
- **N6 — H4 wording.** §5 says H4 was “added after the first run … rather than assumed”; the commit message says “H4 wrong source for the envelope path”. The doc could state the wrong-source defect explicitly.
- **N7 — org-map context.** The cert branch’s `config/departments.json` still has COO as `planned` with `mcp: null` and `04-orchestrator` under `os_functions`; the evidence branch gives COO the orchestrator scope/bottleneck entry. This is the source of the hash drift. It does not change the four operational departments or the 27 handoff verdicts, but the org-model commit `6eee97c` should be merged (or consciously excluded) before the evidence is regenerated.

## What I did not do

- Did not sign D4 or fill doc §8.
- Did not edit or commit on `cert/coo-d3`; the checker worktree was clean before this report (the report file itself is untracked).
- Did not run the mutation in the checker worktree; it ran only in `/tmp/opencode/coo-d3-break`.
- Did not touch the working tree of `/data/projects/Lab-solocorp-os2.4` (only the instructed `git fetch` and `git worktree add`).

---

# Round 2 (post-fix)

- **Commit:** `9cbbba2b721b7da45c916e6b9c3f95e6565bcbd3` (short `9cbbba2`), parent `952e6fc`
- **Date:** 2026-11-30
- **Worktree:** `/tmp/opencode/coo-d3-check` (detached at `origin/cert/coo-d3`)
- **Final verdict: PASS**

## Commands

```bash
cd /tmp/opencode/coo-d3-check
git fetch origin cert/coo-d3
git checkout -q FETCH_HEAD
git log --oneline -3
# 9cbbba2 fix(d3-coo): pin the evidence to the branch under test and close the checker findings
# 952e6fc cert(coo): D3 — 27 cases through the COO MCP and a real busd
# 682f5d6 Merge pull request #74 from Dr-SoloDev/feat/coo-d2
```

## 1. Evidence pins to the branch — PASS

`eval.json`:

- `repo_head` = `952e6fc`; `git merge-base --is-ancestor 952e6fc HEAD` → **0**. `952e6fc` is the parent of `9cbbba2`, on this branch, not a foreign branch.
- `product_sha256` has 8 entries; recomputed in this worktree: **8/8 match** (`match=8 mismatch=0`), including `config/departments.json` = `01b35b…` and `scripts/d3_coo_eval.py` = `ee77c4a…`.
- The fix commit changes 6 files: the four evidence files, the doc, and the harness. The seven product files (bus/COO/config/tests) are unchanged from `952e6fc`; the recorded harness hash pins the fixed harness. The run happened at HEAD `952e6fc` with the fixed working tree 14 s before commit `9cbbba2`; the manifest, not `repo_head`, pins the exact content. This satisfies the stated ancestor + hash requirement.

## 2. Replay — PASS

```bash
PYTHONPATH=. /data/projects/Lab-solocorp-os2.4/.venv/bin/python3 \
  scripts/d3_coo_eval.py \
  --verify-against bus/evidence/2026-11-30/d3-coo/eval.json
echo "exit=$?"
```

Output: 27 `[PASS]`, 0 `[FAIL]`, then:

```text
VERIFY PASSED — 27 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).
exit=0
```

The verifier compares 7 files by design; the 8th (the harness) was independently recomputed and matches.

## 3. Non-blocking findings closed — PASS

- **N1 — 25 + 2.** Doc §1 (line 12): `27 (25 decorator cases + 2 resilience cases run after the MCP is closed)`. The script defines `RESILIENCE_CASE_IDS = ("X1", "X2")` (line 91) and `_doc()` computes `len(CASES)` + `len(RESILIENCE_CASE_IDS)` (line 1004). The naive decorator count is now accounted for.
- **N2 — H3 / S2.** H3 now asserts `priority == "P1"` (line 295) and `artifacts == ["docs/plans/COO-CHARTER-v1.0.md"]` (line 296), not just id/work_item. S2 now asserts a truthy `escalation_id` (line 685) and both `"cto"` (line 686) and `"legal"` (line 687) in the title.
- **N4 — missing committed case.** `verify_against` now computes `live_ids = {row.case_id for row in results}` (line 1087), flags `set(expected) - live_ids` (line 1088) with `<id>: in the committed run but not produced now` (line 1089), and retains the symmetric live-not-committed check (line 1093). A committed case omitted from the live run now fails verification.
- **N6 — H4 source.** Doc §5 (line 71): "Its first version read the envelope path from the inbox row (which only carries it on create) and was fixed to use the create response." `HARNESS_NOTES` carries the same sentence.

Remaining minor notes (not blocking, not required this round): X1/X2 expectations are still inline after the call (static strings); `eval.json` still does not record the exit code; `verify_against` still compares status/expectation rather than `actual`; the org-map commit `6eee97c` is still not on this branch (the evidence now matches this branch's map, so this is no longer a provenance problem).

## 4. Case-set integrity — PASS

| Source | Rows | Unique | Statuses |
|:--|:-:|:-:|:--|
| committed `eval.json` | 27 | 27 | PASS |
| live replay | 27 | 27 | PASS |
| `table.md` | 27 | 27 | PASS |
| doc §3 | 27 | 27 | PASS |

Set equality (committed == live == table == doc §3): **true**. No `SKIP`; `eval.json.summary` = `{cases: 27, pass: 27, fail: 0}`; `eval.log` ends `result: PASS`; doc §8 remains `_(pending)_` (no sign-off inserted by me).

## Delta quality

- The fix is not cosmetic: H3 and S2 are strictly stronger assertions, and the `verify_against` missing-case guard is new; all are exercised by the round-2 replay.
- No mutation re-run was needed: the product code under test (`central_bus/handoffs.py` etc.) is unchanged from Round 1, so the Round 1 V3 mutation result still applies. The harness changed only in the cases/notes/guard, not in the V3 path.

## Verdict: PASS

All four round-2 checks pass. The Round 1 blocking findings are closed: the evidence now pins to this branch's lineage (ancestor `repo_head`, 8/8 hashes) and the replay exits 0 with `VERIFY PASSED` at 27/27.

**Sign-off line for doc §8 (not inserted by me, per "do not edit the branch"):**

```text
pipeline-auditor subagent · 9cbbba2b721b7da45c916e6b9c3f95e6565bcbd3 · 27/27 · 2026-11-30 · PASS
```
