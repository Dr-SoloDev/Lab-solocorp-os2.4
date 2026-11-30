# Independent D3 check — Sales MCP

- **Branch/commit:** `origin/cert/sales-d3` = `67893db` (evidence produced at `00b000b`)
- **Checker:** pipeline-auditor (independent; maker summary not trusted)
- **Date:** 2026-11-30
- **Worktree:** `/tmp/opencode/sales-d3-check` (checker), `/tmp/opencode/sales-d3-break` (mutation only)
- **Branch edits made by checker:** none (worktree clean apart from this untracked report; mutations confined to the break copy)

## Verdict: **NEEDS WORK**

Replay is green and provenance is sound, but two required mutation probes did **not** fail the
cases that claim to cover them. The product code is correct today; the D3 evidence cannot detect
two specific regressions. Fix the fixtures, re-issue evidence, re-run.

## Check table

| # | Required check | Result | Evidence |
|:-:|:--|:--:|:--|
| 1 | Provenance (`repo_head` ancestor; recompute hashes incl. harness) | **PASS** | `git merge-base --is-ancestor 00b000b HEAD` → exit 0; 8/8 `product_sha256` recomputed and matched; `sha256sum -c sha256.txt` → 8 OK |
| 2 | Replay against committed eval.json | **PASS** | exit 0; `31 cases reproduced … identical hashes (7 files; harness excluded)`; all rows agree |
| 3 | No cherry-picking (case count in all four places) | **PASS** | 30 `@case` + inline X1 = 31 = eval rows = table rows = doc §3 rows; no duplicate ids; no SKIP; statuses only PASS |
| 4 | Not tautological | **PARTIAL** | P2 genuine; X1 genuine; **S1 does not test its stated claim** |
| 5 | Mutation in isolated copy | **PARTIAL** | (a) P2–P7 flip → **PASS**; (b) closed-deal inclusion → **0 cases flip** → **FAIL** |
| 6 | Append-only + read-only proof | **PARTIAL** | Code is correct (`open("a")`, single write) and X1 hashes + counts 1 line; but the empty activity seed makes the “history unchanged” clause vacuous (see M4) |
| 7 | Doc honesty | **PASS (note)** | §1 = eval.json (`31 · PASS 31 · FAIL 0`, exit 0); §5 present; §6 items accurate; §8 has 4 `_(pending)_` |

## 1. Provenance

```
git merge-base --is-ancestor 00b000b HEAD   → 0
HEAD                                       → 67893db8938fdaa142851b325a8eead570ec67eb
repo_head (eval.json)                      → 00b000b
git diff --stat 00b000b..HEAD              → only bus/evidence/… (4 files) + docs/… (1 line)
```
Product files are byte-identical between `00b000b` and HEAD, so evidence produced at `00b000b`
is valid for `67893db`:

| file | recorded | recomputed | match |
|:--|:--|:--|:--:|
| `axis_mcp/departments/sales_mcp.py` | `15f751c8…` | `15f751c8…` | YES |
| `sales/README.md` | `2c45dfe4…` | `2c45dfe4…` | YES |
| `sales/pipeline.json` | `94c08678…` | `94c08678…` | YES |
| `sales/signals.json` | `8dc56600…` | `8dc56600…` | YES |
| `sales/targets.json` | `ede6af6d…` | `ede6af6d…` | YES |
| `scripts/d3_sales_eval.py` | `489b96a3…` | `489b96a3…` | YES |
| `scripts/verify-sales.py` | `e202f721…` | `e202f721…` | YES |
| `tests/test_sales_mcp.py` | `6052f8dc…` | `6052f8dc…` | YES |

## 2. Replay

```
$ PYTHONPATH=. /data/projects/Lab-solocorp-os2.4/.venv/bin/python3 \
    scripts/d3_sales_eval.py --verify-against bus/evidence/2026-11-30/d3-sales/eval.json
[PASS] B1 … [PASS] X1
VERIFY PASSED — 31 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).
exit=0
```
Evidence is internally consistent: `eval.log` has 31 result lines and its `actual` strings match
`eval.json` exactly (0 mismatches). `table.md` and doc §3 reproduce the same 31 rows.

## 3. No cherry-picking

| Source | Rows |
|:--|:--:|
| `@case` decorators in harness | 30 |
| inline X1 block (`run_all`) | 1 |
| `eval.json.results` | 31 (31 unique) |
| `table.md` | 31 |
| doc §3 | 31 |

No `SKIP` token in the harness; every status is PASS. `HARNESS_NOTES` §5 is thin (one bullet) but present.

## 4. Tautology analysis (exact line that flips on regression)

**(a) P2 — unverified address blocks the gate — GENUINE.**
Harness `P2` (`scripts/d3_sales_eval.py:393`) calls `sales_pre_send_check("D-2", …)`; D-2 has
`email_status: "guess"`. Product `axis_mcp/departments/sales_mcp.py:464`:
`check("email_verified", deal["email_status"] == "verified", …)` appends `email_verified` to
`issues` whenever the status is not `verified`. Flip that condition to always-true → P2 fails
(confirmed by M1 below).

**(b) S1 — stale list excludes closed deals — NOT EXERCISED.**
Product filter: `sales_mcp.py:331` `if deal["stage"] not in OPEN_STAGES: continue`.
But the fixture seeds both closed deals at the reference instant:
`scripts/d3_sales_eval.py:872` (D-3, `won`) and `:892` (D-5, `lost`) both
`"updated_at": REFERENCE.isoformat()` → idle `0.0`, so they can never satisfy `idle > days`
(`sales_mcp.py:337`) even when the stage filter is removed. The case asserts
`count == 2 and ids == ["D-4", "D-2"]`, which verifies ordering/age but **not exclusion**.
Removing the exclusion changes nothing (M2). The unit test has the same weakness
(`tests/test_sales_mcp.py:28` seeds D-3 `won` at `REFERENCE`), and passes under M2 too.

**(c) X1 — read tools never write — GENUINE.**
Harness `run_all` (`scripts/d3_sales_eval.py:966-969`): `contract_unchanged = before == after`
over sha256 of `pipeline.json`, `targets.json`, `signals.json`, and `new_lines == 1` from the
byte delta on `activities.jsonl`. M3 (read tool writes `targets.json`) flips X1 and only X1.

## 5. Mutation results (isolated copy `/tmp/opencode/sales-d3-break`; never run in the checker worktree)

| # | Mutation | Location | Cases flipped | Suite |
|:-:|:--|:--|:--|:--|
| M1 | `sales_pre_send_check` always `ok: True`, `issues: []` | `sales_mcp.py:484-485` | **P2, P3, P4, P5, P6, P7** (6) | 25/31 · exit 1 · FAIL |
| M2 | `sales_stale_deals` includes `won`/`lost` (filter → all `STAGES`) | `sales_mcp.py:331` | **none** — S1 still `count=2 ids=['D-4','D-2']`, S2 unchanged | 31/31 · exit 0 · PASS |
| M3 | a read tool (`sales_signals`) writes `targets.json` | probe for X1 | **X1** | 30/31 · exit 1 · FAIL |
| M4 | `sales_log_activity` opens with `"w"` (truncate) instead of `"a"` | `sales_mcp.py:426` | **none** — L1 and X1 still PASS | 31/31 · exit 0 · PASS |

M2 is the required probe and it fails the expectation: the suite reports PASS while the
closed-deal exclusion is gone. M4 is an extra probe; it shows the append-only claim cannot
detect truncation because `activities.jsonl` is seeded empty
(`scripts/d3_sales_eval.py:921`) and L1's `before in after` check
(`scripts/d3_sales_eval.py:759`) is therefore `"" in after` → always true.

## 6. Append-only + read-only proof

- `sales_mcp.py` has exactly one `open()` in the module (`:426`), mode `"a"`, one `write()` of a
  single JSON line (`:427`); no `write_text`, `write_bytes`, `"w"`, or `truncate` anywhere. Code is
  append-only today.
- X1 compares sha256 content hashes of the three contract files before/after and counts
  `added.count(b"\n") == 1`. Correct as written.
- **Gap:** the activity file starts empty, so “history unchanged” is not actually tested.
  Seeding one pre-existing line older than every `updated_at` (e.g. `2025-01-01`) would make L1's
  `before in after` non-vacuous and would make M4 fail, without changing H2/H3/S1 (because
  `_last_touch` takes the max of `updated_at` and the activity timestamp).

## 7. Doc honesty

- §1 `**Cases:** 31 · **PASS:** 31 · **FAIL:** 0`, exit `0` — matches `eval.json.summary`.
- §2 hashes match the recomputed tree (8/8).
- §3 31 rows, same actuals as `eval.json` / `eval.log`.
- §5 present (one bullet: run #1).
- §6 limitations accurate: advisory gate, closed deals excluded by design, no concurrency,
  pipeline-weighted forecast.
- §8 still has four `_(pending)_` fields — not pre-signed.
- **Note:** the S1 row’s expectation text “(won/lost excluded)” over-claims coverage for the
  reason in §4(b). The product behavior is correct, but the row does not demonstrate it.

## 8. Required fixes before a PASS sign-off

1. **S1:** seed at least one stale closed deal — e.g. D-3 `won` at `REFERENCE - 30 days` — or add
   an S3 that asserts a closed deal never appears even when its idle time exceeds the threshold.
   Re-run M2: S1 (or S3) must flip to FAIL.
2. **L1/X1:** seed `activities.jsonl` with one pre-existing line whose timestamp predates every
   `updated_at` (e.g. `2025-01-01`, deal D-1). Re-run M4 (`"a"` → `"w"`): L1 or X1 must flip.
   Verify H2/H3/S1 actuals are unchanged by the seed.
3. **Minor:** `verify_against` skips `scripts/d3_sales_eval.py` in the hash comparison and compares
   only `status` + `expectation` text (not `actual`). Consider including the harness hash or a
   normalized `actual` to detect harness drift. Not blocking.

## 9. Sign-off

Not signed PASS. §8 should read:

```
pipeline-auditor · 67893db · 31/31 · 2026-11-30 · NEEDS WORK
```

The `PASS` line becomes signable only after fixes 1–2 land, evidence is re-issued, and this
replay + M2 + M4 are re-run. D4 is out of scope and is **not** signed.

---

# Round 2 (post-fix) — `cecec98`

Re-checked after the maker's fixture fix (`dfc89a8`) and evidence re-issue (`cecec98`).

## Verdict: **PASS**

Round-1 blockers are resolved: both vacuous guards now flip under the same mutations, replay is
green, provenance holds, and the change is scoped to the harness, the unit test, the doc and the
evidence — no product code changed.

## Check table

| # | Check | Result | Evidence |
|:-:|:--|:--:|:--|
| 1 | M2 flips S1/S2 | **PASS** | 29/31 · exit 1 · S1 `count=3 ids=['D-5','D-4','D-2']`, S2 `ids=['D-5','D-4']` |
| 2 | M4 flips L1/X1 | **PASS** | 29/31 · exit 1 · L1 `logged=True new_lines=0`; X1 `new_lines=0 history_kept=False` |
| 3 | Fixtures + unit tripwires | **PASS** | D-5 lost at `REFERENCE-60d`; activity seed at `REFERENCE-70d`; X1 `history_kept`; unit tests fail under both mutations |
| 4 | Replay + provenance | **PASS** | exit 0 · 31 cases · 7 files identical · `repo_head=dfc89a8` ancestor of `cecec98` · 8/8 hashes incl. harness |
| 5 | Scope | **PASS** | 7 files: harness, unit test, doc, 4 evidence files; `git diff 67893db cecec98 -- axis_mcp/ sales/` empty; `sales_mcp.py` = `15f751c8…` since `00b000b` |
| 6 | Doc honesty | **PASS** | §5 records round-1 NEEDS WORK + fixture fix; §8 has 4 `_(pending)_`; §1 = eval.json (31/31, exit 0) |

## Mutation details (isolated `/tmp/opencode/sales-d3-break3`)

M2 — `sales_mcp.py:331` filter → `set(STAGES)` (closed stages included):

```
[FAIL] S1  count=3 ids=['D-5', 'D-4', 'D-2']
[FAIL] S2  ids=['D-5', 'D-4']
summary {'cases': 31, 'fail': 2, 'pass': 29} · exit 1
```

The stale lost deal D-5 (60 days) is exactly the tripwire. Unit tests under M2:
`2 failed, 17 passed` (`test_stale_list_only_open_deals` catches the extra deal).

M4 — restore filter, `sales_mcp.py:426` `open("a")` → `open("w")`:

```
[FAIL] L1  logged=True new_lines=0
[FAIL] X1  contract_unchanged=True new_lines=0 history_kept=False
summary {'cases': 31, 'fail': 2, 'pass': 29} · exit 1
```

Unit tests under M4: `1 failed, 18 passed`
(`test_log_activity_appends_and_resets_staleness` — seeded line lost).

## Fixture change confirmed

- `scripts/d3_sales_eval.py:892` D-5 `lost`, `updated_at = REFERENCE - 60 days` → stale.
- `scripts/d3_sales_eval.py:924-934` `activities.jsonl` pre-seeded with one D-3 note at
  `REFERENCE - 70 days` (older than every `updated_at`, so `_last_touch` and H2/H3/S1 are unchanged).
- L1 `before in after` is now non-vacuous (seed non-empty). Note: the literal assertion
  `before != ""` the round-2 brief mentions is **not** present; the non-empty seed makes the
  existing check equivalent, and M4 proves it bites. Non-blocking wording gap.
- X1 computes `history_kept = activity_before in activity_after`
  (`scripts/d3_sales_eval.py:983-984`) and reports it in the actual string.
- Unit fixture mirrors both: D-3 `won` at `REFERENCE - 60d` and a seeded activity line
  (`tests/test_sales_mcp.py`), with `test_log_activity_appends_and_resets_staleness` asserting
  two lines and history preservation.

## Residual (non-blocking)

- Only the `lost` branch of the exclusion is exercised: D-3 (`won`) is still fresh, so a
  hypothetical regression that includes `won` but not `lost` would not flip S1. The requested
  mutation (remove the single membership filter) is caught, and the filter is one condition, so
  this is a narrow residual, not a blocker.
- `verify_against` still excludes the harness from its own hash comparison by design; the
  harness hash was checked separately and matches (8/8).

## Sign-off

```
pipeline-auditor · cecec98 · 31/31 · 2026-11-30 · PASS
```

D4 is out of scope and is **not** signed. The branch was not edited; the only change in the
checker worktree is this untracked report.
