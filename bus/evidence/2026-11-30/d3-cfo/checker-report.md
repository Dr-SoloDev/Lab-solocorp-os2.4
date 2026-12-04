# Independent D3 check — CFO MCP

**Checker:** pipeline-auditor (independent; maker ≠ checker)
**Worktree:** `/tmp/opencode/cfo-d3-check` @ `c3132e32f670d2f7140d5e38013807f8ea84aaf7` (detached `origin/cert/cfo-d3`)
**Checked:** 2026-11-30T14:53Z
**Branch edited by checker:** no (worktree clean; all mutations in throwaway copies)

---

## Verdict: **NEEDS WORK**

The 25-case evidence is real, reproducible **today**, non-tautological, and the
runway bug is genuinely fixed. But three defects make the artifact unusable as
a signed certificate: a false `repo_head`, a unit test that cannot fail when
the bug returns, and a harness that breaks the day after it was run. None of
the three is hard to fix; none was caught by the maker.

---

## Check table

| # | Check | Result | Evidence |
|:-:|:--|:--:|:--|
| 1 | Replay `--verify-against` | **PASS** | `exit=0`; 25 cases; `VERIFY PASSED — 25 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded)` |
| 1a | `eval.json.repo_head` is an ancestor of HEAD | **FAIL** | recorded `73db353`; `git merge-base --is-ancestor 73db353 HEAD` → exit **1**. It is a *sibling* of `c3132e3` (both children of `5e126f3`). |
| 1b | `product_sha256` matches this tree | **PASS** | 8/8 independently recomputed from `git cat-file -p HEAD:<path>` **and** from the working tree; all equal the recorded digests, including the excluded harness (`8e01ca9c…`) |
| 2 | No cherry-picking | **PASS** | 24 `@case` decorators + `X1` appended after `client.close()` = **25**; eval.json 25 / table.md 25 / doc §3 25 / eval.log 25, same ID set; 0 SKIP; X1 present and PASS |
| 3a | S2 (veto) is not tautological | **PASS** | mutation → FAIL (see M1) |
| 3b | R1 (runway) is not tautological | **PASS** | reverting the fix → R1 FAIL `burn=62.59 runway=9.6` (see M3) |
| 3c | X1 (read-only) is not tautological | **PASS** | write mutation → X1 FAIL (see M2) |
| 4 | Mutation: `cfo_spend_request` always approves | **PASS** | 23 PASS / **2 FAIL — exactly S2, S3**; exit 1 (see M1) |
| 5 | Bug-fix claim is true | **PASS (fix) / FAIL (the pin)** | old code divided any non-`monthly` cycle by 12; new code divides only `yearly`; consistent with `cfo_subscriptions`. **The "pinned with a unit test" claim is false** — the test passes against the buggy code. |
| 6 | Read-only proof is real | **PASS** | `_hashes()` = `sha256(read_bytes())` (content, not mtime); restores in `finally`; X1 runs after `client.close()`; independent recursive probe shows no write at all |
| 7 | Doc honesty | **PARTIAL** | §1 numbers match eval.json; §5 records the bug and the two wrong expectations; §8 stays `_(pending)_`; no D4/production claim. **But §5's "pinned with a unit test" is false**, and the header's `Evaluated: 73db353` is the wrong commit. |

---

## Findings

### F1 — `repo_head` is a commit that does not contain the code that was run (blocking)

`bus/evidence/2026-11-30/d3-cfo/eval.json` → `repo_head: "73db353"`, and the doc
header repeats `Evaluated: 73db353`.

- `73db353` is a **docs-only** commit (`brain/NEXT.md`); its
  `axis_mcp/departments/cfo_mcp.py` hashes to `e9b655e7…` — the **pre-fix**
  file. The recorded `product_sha256` for that file is `314204fa…`, which is
  HEAD's **post-fix** file.
- So the evidence graded the right bytes but labelled them with the wrong
  commit. Anyone following the label and checking out `73db353` gets R1 FAIL:
  measured `burn=62.59 runway=9.6` instead of `67.17 / 8.9`.
- Cause: `_git_head()` (harness L955-968) reports `git rev-parse HEAD`, which
  says nothing about a **dirty working tree**. The whole evidence set was
  produced with the fix uncommitted. `git status --porcelain` was never
  recorded.
- Not saved by the content hash in `--verify-against`, because that compares
  *files*, not the commit label — and the label is what a reader uses.

**Fix:** record `HEAD` **plus** `git status --porcelain` (or refuse to emit
evidence from a dirty tree), then regenerate. Content hashes already prove the
right code; the label must stop lying.

### F2 — the "pinning" unit test cannot fail when the bug returns (blocking)

Commit message and doc §5 both say *"pinned with a unit test"*.

`tests/test_cfo_mcp.py:168` — `test_runway_counts_unknown_cycles_as_monthly` uses
the **shared fixture**, which has three subscriptions: `A monthly 20`,
`A yearly 120`, `B monthly 10`. **There is no unknown/`weekly` row.**
It asserts `subscriptions_monthly_usd == 40` (= 20 + 10 + 10) — the same value
the *pre-fix* code produces on that fixture, and the same value the neighbouring
subscription test already asserts.

Measured: with the pre-fix expression restored, **`1 passed`** for this test and
**`15 passed`** for the whole file. The guard is vacuous. This is the exact
failure mode `rules/06-certification.md` §7 names: *a guard test must fail when
the false signal returns.*

The D3 harness R1 **does** guard the bug (proved in M3); the unit test does not.

**Fix:** give the test its own fixture (or add a `weekly` row) so the assertion
flips — e.g. expect 45 with `C weekly 5` (pre-fix would give 40.42). Do not
patch the shared fixture, or the other tests' 40s change. Then correct §5 and
the commit wording.

### F3 — the harness is date-dependent; the evidence cannot be replayed tomorrow (blocking)

Seeded timestamps are relative to `now`, but assertions are month-bucketed and
`cfo_runway` walks months with a `-31d` step (`cfo_mcp.py:441-444`), which skips
a month across unequal month lengths. Running the **real product code** with the
clock patched (checker probe `/tmp/opencode/cfo-date-probe.py`, same seed recipe):

| "now" | B2 llm month (expects 1.5) | M1 llm (expects 1.5) | R1 burn (expects 67.17) | R1 runway (expects 8.9) |
|:--|:--:|:--:|:--:|:--:|
| 2026-11-30 (evidence day) | 1.5 | 1.5 | 67.17 | 8.9 |
| 2026-12-01 | **0.5** | **0.5** | **63.5** | **9.4** |
| 2026-12-15 | 1.5 | 1.5 | **63.84** | **9.4** |

Same code, different calendar → B2, M1, R1 fail. The doc §7 reproduce command
(`--verify-against …/eval.json`) therefore fails from 2026-12-01 onward for
reasons that have nothing to do with a product regression. A certificate whose
replay window is one day is not a certificate.

**Fix:** freeze the clock in the harness (inject a fixed `now` into the seed and
the expectations), or derive expected numbers from the seed instead of hard-coding
them. Do not widen the window by editing the numbers.

### F4 — `--verify-against` excludes the harness from its own hash check (minor)

`scripts/d3_cfo_eval.py:991-993` skips `scripts/d3_cfo_eval.py`. **Here it is
harmless:** HEAD's harness hashes to `8e01ca9c…`, exactly the recorded digest, so
I verified the "excluded" file independently. But as a general rule the harness
can change and replay "PASS". Either record and report the harness digest
without gating on it, or gate on it and keep a copy of the graded harness in the
evidence directory.

### F5 — D2 evidence silently rewritten inside the D3 commit (minor)

`bus/evidence/2026-11-30/d2-cfo/eval.json` changed in `c3132e3`
(`generated_at`, `stamp`, `workdir`, `repo_head` `e26f3be` → `73db353`).
Results are unchanged (still passing), so no false claim — but a certification
commit should not overwrite another tier's record, and the rewritten D2 file
now carries the same stale `repo_head: 73db353`.

### F6 — X1 watches four paths, not the directory (minor, non-blocking)

X1 hashes `budget.json`, `subscriptions.json`, `expenses.jsonl`, `ledger.jsonl`
(harness L808-814). A tool that *created* a file would not be noticed.
Independent check: I hashed the whole directory tree (file set + size + content
+ `mtime_ns`) around all six tools — 5 entries, **identical on all four
dimensions**, `WROTE ANYTHING: False`. The read-only claim holds in fact.

---

## Mutation results

All mutations ran in `/tmp/opencode/cfo-d3-break-<pid>` (copy of the tree with
`.git` excluded). The checker worktree was never modified.

| # | Mutation | Result |
|:-:|:--|:--|
| M1 | `cfo_spend_request`: three-branch veto logic replaced by `decision, veto_reason = "approve", ""` | **23 PASS / 2 FAIL — S2, S3 exactly.** `exit=1`. `S2 ← approve/`, `S3 ← reason=` |
| M2 | `cfo_spend_request` appends a line to `expenses.jsonl` (a write) | **X1 FAIL** + S1/R1/M1 FAIL (downstream totals moved). Proves X1 has teeth. |
| M3 | `cfo_runway`: restore the pre-fix `… if cycle == "monthly" else amount / 12` | **24 PASS / 1 FAIL — R1 only** (`burn=62.59 runway=9.6`). Proves R1 guards the bug. |
| M4 | `--verify-against` against the committed eval.json, with mutated code | `VERIFY FAILED`; lists `S1/R1/M1/X1 committed=PASS now=FAIL` **and** `cfo_mcp.py: sha256 changed`. Verify has teeth. |

---

## The bug fix (verified)

`git show c3132e3 -- axis_mcp/departments/cfo_mcp.py` (identical patch exists at
local `893b928`, which is **not** an ancestor of HEAD):

```diff
-            subs_monthly += (
-                amount
-                if str(row.get("cycle", "monthly")).lower() == "monthly"
-                else amount / 12
-            )
+            cycle = str(row.get("cycle") or "monthly").lower()
+            subs_monthly += amount / 12 if cycle == "yearly" else amount
```

- Old: any cycle that was not exactly `monthly` was divided by 12 — a `weekly`
  row treated as yearly. New: only `yearly` is normalised; monthly and unknown
  count at face value.
- Consistency with `cfo_subscriptions` (`cfo_mcp.py:395-399`): it maps unknown
  cycles to `monthly`, counts them at face value, and *also* reports them in
  `unknown_cycles`. Runway has no such field, so it counts silently — the
  totals now agree, which is the claim being made. Confirmed by U2 (`45`) and
  R1 (`subscriptions_monthly_usd == 45`).
- The **fix is real**; only the claim that a unit test pins it is false (F2).

---

## Read-only proof (verified)

- `_hashes()` → `hashlib.sha256(p.read_bytes())` — **content**, not mtime
  (harness L795-798).
- Temporary damage is restored in `finally`: B5 L250-251, B6 L276-277,
  U3 L524-525, R2 L576-579, M3 L668-671.
- X1 is computed after `client.close()` (`unchanged = before == after`,
  L835-839), then the temp dir is removed.
- Independent recursive probe: no file added, removed, resized, rewritten or
  touched.

---

## Doc honesty detail

| Item | Result |
|:--|:--|
| §1 cases/pass/fail/exit vs eval.json | matches: 25 / 25 / 0 / `0` |
| §2 hash table vs eval.json + sha256.txt | matches, 8/8 |
| §3 table vs table.md and eval.json | identical, 25 rows |
| §4 failures | `—` (none) — correct |
| §5 bug recorded | yes, and accurate |
| §5 "pinned with a unit test" | **false** (F2) |
| §5 two wrong expectations | recorded; internally consistent with the seed (current month holds two ledger entries → 1.5), not independently verifiable from history |
| §8 | `_(pending)_` — untouched, correct |
| D4 / production readiness claim | none; header says "maker evidence, not an approval" |

---

## What must change before this can be signed

1. **F1** — record `HEAD` + dirty state (or regenerate on a clean tree), so
   `repo_head` names a commit that actually contains `314204fa…`.
2. **F2** — make the unit test fail when the two-line fix is reverted (it
   currently passes: 15/15), then correct §5 and the commit wording.
3. **F3** — freeze or inject the clock so `--verify-against` still passes on a
   later date; today it only passes on 2026-11-30.
4. Optional but cheap: F4 (stop excluding the harness, or record it), F5 (do not
   rewrite D2 evidence inside a D3 commit), F6 (watch the directory, not four
   paths).

The 25 results themselves need no change. Re-run after the fixes and the
sign-off below can be applied at the new branch head.

---

## Sign-off

**Withheld — verdict NEEDS WORK.** The PASS line is **not** earned while F1–F3
are open, and §8 must stay `_(pending)_`.

State of the certificate today:

```
pipeline-auditor · c3132e3 · 25/25 · 2026-11-30 · NEEDS WORK
```

The exact line to paste into §8 **after** F1–F3 are fixed and replayed (replace
`<commit>` with that run's branch head):

```
pipeline-auditor · <commit> · 25/25 · 2026-11-30 · PASS
```

D4 is not signed, not implied, and not assessed here. Signing D3 does not make
the department production-ready.

---

# Round 2 (post-fix)

**Commit checked:** `0d25c6a3822b9d8c2ccda65c20c94534dd5b0fc0` (`origin/cert/cfo-d3`)
**Checked:** 2026-11-30T15:05Z · **Branch edited:** no (mutations in `/tmp/opencode/cfo-d3-break2`, `cfo-d3-f3`, `cfo-d3-f3b`)

## Verdict: **NEEDS WORK** — F1 and F2 are fixed; **F3 is not**.

The maker changed the product to read `SOLOCORP_FINANCE_NOW`, but **never
passes it to the MCP child process**. The harness seeds at a frozen reference
and asks a product that still reads the wall clock. Today the two agree, so
25/25 reproduces; from 2026-12-01 the same commit fails 5 cases. The claim in
§5 and in the commit message ("the harness pins SOLOCORP_FINANCE_NOW") is false.

## Check table

| # | Check | Result | Evidence |
|:-:|:--|:--:|:--|
| 1 | F1 provenance — `repo_head` is an ancestor, not a sibling | **PASS (with residual)** | recorded `c3132e3`; `git merge-base --is-ancestor c3132e3 HEAD` → **exit 0**; it is the **direct parent** of `0d25c6a` |
| 1a | every `product_sha256` recomputed from this tree, harness included | **PASS** | 8/8 match both `HEAD:<path>` and the working tree; `cfo_mcp.py` `877cc5c1…` = the post-fix file |
| 1b | R1 passes at the recorded `repo_head` | **PASS** | `git archive c3132e3` → harness `25 pass / 0 fail`, R1 PASS |
| 2 | F2 interlock is real | **PASS** | test writes a `weekly` row, asserts 45; with only the runway fix reverted → **`assert 40.42 == 45`, 1 failed**, exit 1 |
| 3 | F3 date stability | **FAIL** | `SOLOCORP_FINANCE_NOW` is **never placed in the child env**; simulated wall clock 2026-12-01 → **5 FAIL** (B1, B2, S1, R1, M1) |
| 4 | Replay today | **PASS** | `exit=0`, 25 cases, `identical hashes (7 files; harness excluded)` |
| 5 | No silent rewrites | **PASS** | `0d25c6a` touches exactly 6 files: `cfo_mcp.py`, D3 `eval.json`, D3 `sha256.txt`, D3 doc, harness, test. **`d2-cfo` untouched.** |
| 6 | Doc honesty | **PARTIAL** | §5 names F1–F3 with fixes; §8 still `_(pending)_` and no D4 claim. **But §5's F3 sentence is false** (see F3). |

## F1 — fixed, with one residual

Acceptance criteria met: `repo_head` is an ancestor (direct parent), the
recorded hashes are this tree's, and R1 passes at that commit.

Residual (not blocking): the tree at `c3132e3` does **not** contain the graded
bytes — 5 of 8 recorded hashes match, **3 differ**:

| File | recorded | at `c3132e3` |
|:--|:--|:--|
| `axis_mcp/departments/cfo_mcp.py` | `877cc5c1…` | `314204fa…` |
| `scripts/d3_cfo_eval.py` | `10dd31c9…` | `8e01ca9c…` |
| `tests/test_cfo_mcp.py` | `fe0d0946…` | `99c614b3…` |

So the evidence was still emitted from an uncommitted tree; it is now
reproducible from **`0d25c6a`** (every hash matches HEAD), and `repo_head` is at
least an honest ancestor. The field would be truer if it named `HEAD` plus a
`dirty: true` flag. Round 1's harm (checkout → wrong code) is gone.

## F2 — fixed, and verified the hard way

`tests/test_cfo_mcp.py::test_runway_counts_unknown_cycles_at_face_value` appends
`{"vendor": "C", "amount_usd": 5, "cycle": "weekly"}` and asserts
`subscriptions_monthly_usd == 45`.

- With the fix: `1 passed`; whole file `15 passed`.
- With **only** the runway expression reverted to
  `subs_monthly += amount if cycle == "monthly" else amount / 12`:
  **`assert 40.42 == 45` → 1 failed**, exit 1.

The interlock is real. No further action.

## F3 — NOT fixed: the reference is never handed to the server

`cfo_mcp._now()` now reads `SOLOCORP_FINANCE_NOW` (product side ✅), but the
harness never puts it in the MCP child environment:

```python
env={
    "SOLOCORP_FINANCE_DIR": str(finance),
    "SOLOCORP_TOKEN_LEDGER": str(ledger),
},          # ← no SOLOCORP_FINANCE_NOW
```

`MCPStdioClient` builds the child env from `os.environ.copy()` plus that dict
(`mcp_stdio.py:33-41`), and nothing in the process sets the variable — the only
occurrence in the harness is the note string on line 60. So the server still
calls `datetime.now(timezone.utc)`, while `_seed()` is frozen at
`REFERENCE = 2026-11-30T12:00Z`.

Measured, committed code, product clock simulated (no host change):

| Test | Setup | Result |
|:--|:--|:--|
| **C** | committed harness + product `_now()` returning **2026-12-01T12:00Z** | **20 PASS / 5 FAIL** — `B1 spent=0.0`, `B2 llm=0.0`, `S1 after=50.0`, `R1 burn=50.0 runway=12.0`, `M1 spent=0.0` |
| **D** | same simulated clock **+ one line** `"SOLOCORP_FINANCE_NOW": REFERENCE.isoformat()` | **25 PASS / 0 FAIL** |
| A | committed code, `REFERENCE` moved to 2026-12-15, clock real | 19 PASS / 6 FAIL |
| B | A + env wire | 24 PASS / 1 FAIL (R1 63.84 — the reference instant itself is not arbitrary; see below) |

C vs D isolates the defect to the missing env line. A and B are extra: they show
`cfo_runway`'s `-31d` month walk makes the *reference instant* special, so the
pin must stay at `2026-11-30T12:00Z` — which is what the code intends.

Consequence: the committed evidence is valid **on 2026-11-30 only**. The doc §7
reproduce command fails the next day. A one-day replay window is the F3 finding,
still open.

**Fix (one line):** add `"SOLOCORP_FINANCE_NOW": REFERENCE.isoformat()` to the
child env in `run_all()`, re-run, re-issue evidence, and correct §5 + the commit
message. Optionally also assert inside the harness that the server's month key
equals `REFERENCE`'s month, so a future silent unwiring fails loudly instead of
waiting for the calendar.

## Replay (round 2)

```
VERIFY PASSED — 25 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).
exit=0
```

The excluded harness was checked independently: `10dd31c9…` = HEAD = working
tree, so the exclusion caused no gap again (F4 from round 1 remains a latent
weakness, not an active one).

## Doc honesty detail

- §5 now names F1, F2, F3 — accurate on F1 and F2.
- §5 F3 sentence ("the harness pins SOLOCORP_FINANCE_NOW to 2026-11-30T12:00Z")
  is **false**: no such env entry exists in the harness. It must not ship as is.
- §8 remains `_(pending)_`; no D4 or production claim. Correct.
- Header still reads `Evaluated: c3132e3` — now an ancestor, but the graded tree
  is `0d25c6a` (see F1 residual).

## Sign-off

**Withheld.** §8 stays `_(pending)_`. State today:

```
pipeline-auditor · 0d25c6a · 25/25 · 2026-11-30 · NEEDS WORK
```

After the one-line env wire, a fresh replay, corrected §5 and re-issued
evidence, the line to paste (replace `<commit>` with that run's head):

```
pipeline-auditor · <commit> · 25/25 · 2026-11-30 · PASS
```

D4 is not signed and not implied. F1 and F2 are closed; F3 is the only thing
between this and a signature, and it is a one-line change plus a re-run.

---

# Round 3 (F3 closure)

**Commit checked:** `1ae502b` (`origin/cert/cfo-d3`), delta from `0d25c6a`
**Checked:** 2026-11-30T15:12Z · **Branch edited:** no (copies in `/tmp/opencode/cfo-d3-r3`)

## Verdict: **PASS** — F3 is closed; the two-way clock experiment flips as it must.

`SOLOCORP_FINANCE_NOW` is now in the **child env dict**, and the same committed
harness that failed 5 cases under a simulated tomorrow passes 25/25 with the
wire and drops back to 20/25 the moment the wire is removed. That is the
falsifiable pair round 2 asked for.

## Check table

| # | Check | Result | Evidence |
|:-:|:--|:--:|:--|
| 1 | Env actually passed | **PASS** | `env={…, "SOLOCORP_FINANCE_NOW": REFERENCE.isoformat()}` sits in the `MCPStdioClient(...)` call (harness L831-837), not in a comment; `MCPStdioClient` copies `os.environ` then `.update(env)` (`mcp_stdio.py:33-41`) |
| 2 | My experiment flips, both directions | **PASS** | **E: 25/25** with the wire; **F: 20/25** without it — B1, B2, S1, R1, M1 exactly |
| 3 | Provenance | **PASS** | `repo_head` `0d25c6a` → `merge-base --is-ancestor` **exit 0** (direct parent); 8/8 recorded hashes match `HEAD` **and** the worktree, harness `cff3b1e2…` included; `git show --stat` touches only harness + D3 doc + D3 evidence — no product code, no `tests/`, **no d2-cfo** |
| 4 | Doc honesty | **PASS** | §5 has the round-2 bullet: F3 "still not wired", the 2026-12-01 simulation, 25/25 with vs 5 fails without — matches what I measured. §8 still `_(pending)`; no D4 or production claim |
| 5 | Replay | **PASS** | `exit=0`, 25 cases, `VERIFY PASSED — … identical hashes (7 files; harness excluded)` |

## Check 2 detail — the committed harness, both ways

Isolated copy of `1ae502b`; harness byte-identical to HEAD (`cff3b1e2…`);
**only** the server's fallback clock patched to `2026-12-01T12:00Z` so `_now()`
still falls back to "tomorrow" whenever the env is absent.

| Test | Harness | Result |
|:--|:--|:--|
| **E** | committed (env wire present) | **25 PASS / 0 FAIL**, `result: PASS` |
| **F** | same, env line deleted | **20 PASS / 5 FAIL** — `B1 spent=0.0`, `B2 llm=0.0`, `S1 after=50.0`, `R1 burn=50.0 runway=12.0`, `M1 spent=0.0` |

E and F differ by one line and nothing else. The pin is real, and a future
silent unwiring now fails visibly. The harness note's claim ("with the env
25/25, without it five cases fail (B1, B2, S1, R1, M1)") is accurate.

## Residuals (recorded, not blocking)

- **R1 — `repo_head` names the parent, the graded harness is at HEAD.**
  `0d25c6a` holds harness `10dd31c9…`; the evidence records `cff3b1e2…`, which
  exists only at `1ae502b`. The evidence is emitted before the commit, so the
  label always lags by one. It is an ancestor and all hashes match HEAD, so
  reproduction from `1ae502b` is exact (`--verify-against` passes), but the
  header's "Evaluated: 0d25c6a" would send a reader to an older harness. This
  is the third occurrence of the same pattern; the durable fix is to record
  `HEAD` + `dirty: true` at emission time. Did not block: the manifest is
  content-addressed and matches this tree.
- **R2 — harness still excluded from its own hash gate** (`F4`, round 1). I
  verified `cff3b1e2…` by hand; latent weakness only.
- **R3 — `SOLOCORP_FINANCE_NOW` is a live production knob.** Any deployment
  that sets it silently moves every month bucket in every money answer. The
  docstring calls it test-only, and only the harness sets it — but nothing
  prevents an operator from setting it. Consider a prefix guard or a documented
  "never set outside tests" line in `finance/README.md`.
- **R4 — commit message arithmetic.** `0d25c6a` says "D2 harness still
  13?/12?"; a verification commit should not carry unresolved counts. Cosmetic.

## Sign-off

Applied to §8 (checker writes it; the maker left it pending):

```
pipeline-auditor · 1ae502b · 25/25 · 2026-11-30 · PASS
```

- **Replay:** `exit=0`, 25/25, identical hashes.
- **F1:** closed (ancestor `0d25c6a`; 8/8 hashes match `1ae502b`).
- **F2:** closed (reverting the runway fix → `assert 40.42 == 45`, fails).
- **F3:** closed (E 25/25 ↔ F 20/25, one line apart).
- Independent read-only proof from round 1 still holds (no writes; recursive
  probe clean), and the D3 bug fix from round 1 is unchanged in this delta.

**D4 is not signed, not implied, and not assessed.** D3 means the 25 declared
cases were independently reproduced and the two guards are real; it says
nothing about production readiness, multi-user behaviour, currency, or the
Concat/Render paths.
