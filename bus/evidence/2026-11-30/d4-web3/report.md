# D4 — Web3 MCP · Independent Reproduction Report

> **Verdict: PASSED** — every row in §3 and §4 of `docs/runbooks/WEB3-MCP.md` matched Expected exactly,
> including the one intentional non-zero exit. §6 restore returned the tree to its pre-run state.
> Two **non-blocking** findings are recorded (F1, F2) plus two documentation nits (F3, F4).

| Field | Value |
|:--|:--|
| Verifier | `Reality Checker` (independent subagent session, no prior context) |
| Date (UTC) | 2026-11-30T20:34Z |
| Date (local, +07) | 2026-12-01T03:34+07:00 |
| Commit verified | `eefaf5b5a29eaa0476e18a6f53242423e5adf4bc` (`eefaf5b`), branch `chore/main-baseline` |
| Runbook | `docs/runbooks/WEB3-MCP.md` — sha256 `f5adc277e878aa1d90dd2daffd0481582d3bb16cd44d23c683024e5168751e32` (at the commit above, **before** §10 sign-off was filled) |
| Environment | Python 3.12.3 · pytest 9.1.1 · repo `.venv` · `PYTHONPATH=.` · no services, no network |

## 0. Method + independence

- Instruction followed literally: only `docs/runbooks/WEB3-MCP.md` was read before execution.
  **Not** read: `docs/certification/D3-web3-2026-11-30.md`, `docs/certification/D1-web3-mcp.md`,
  any `bus/evidence/**/checker-report*`, `web3/README.md`, prior chat/session history, or the
  harness source. `web3/README.md` was never needed — the runbook was self-sufficient.
- The runbook's expected numbers (33 / 12 / 55 / 15) were taken from the runbook only, then compared
  against what the machine actually produced.
- Nothing was fixed. No source, harness, test, or other runbook file was edited.
  Only `§10` of the runbook and this report were written.

Baseline state at start:

```
$ git rev-parse --short HEAD        -> eefaf5b
$ git branch --show-current         -> chore/main-baseline
$ git status --short                -> ?? out/
```

`?? out/` pre-existed the run, so the post-restore state is measured against this baseline
(see §6 below), not against "empty".

## 1. §3 step 1 — unit tests

```
$ python -m pytest tests/test_web3_mcp.py -q -p no:cacheprovider --no-cov
.................................                                        [100%]
33 passed in 2.29s
EXIT_CODE=0
```

Expected `33 passed`, exit 0 → **match**.

## 2. §3 step 2 — D2 harness

```
$ python scripts/verify-web3.py
[ok  ] tools_advertised
[ok  ] four_specialists
[ok  ] evm_valid
[ok  ] solana_valid_and_invalid
[ok  ] secret_refused_without_echo
[ok  ] approval_flags
[ok  ] preflight_decisions
[ok  ] checklist_sections
[ok  ] protocol_risk_levels
[ok  ] review_appended
[ok  ] invalid_decision_refused
[ok  ] missing_config_reported

12/12 checks passed · workdir=/tmp/opencode/web3-d2-vpqiepdy
evidence: bus/evidence/2026-11-30/d2-web3
result: PASS
EXIT_CODE=0
```

Expected `12/12 checks passed` + `result: PASS`, exit 0 → **match**.

Verified extra (because "workdir=" is printed): the temp workdir **is cleaned up** after the run —
`ls -d /tmp/opencode/web3-d2-*` → `0` matches. The harness does not leak temp dirs.

## 3. §3 step 3 — replay against committed baseline

```
$ git show HEAD:bus/evidence/2026-11-30/d3-web3/eval.json > /tmp/web3-d3-baseline.json
EXIT_GITSHOW=0
-rw-rw-r-- 1 drsolodev drsolodev 62501 Dec  1 03:31 /tmp/web3-d3-baseline.json

$ python scripts/d3_web3_eval.py --verify-against /tmp/web3-d3-baseline.json

VERIFY PASSED — 55 cases reproduced with the same verdicts and identical hashes (8 files; harness excluded).
EXIT_CODE=0
```

Expected `VERIFY PASSED — 55 cases reproduced` (8 files; harness excluded), exit 0 → **match**.
Baseline came from `git show HEAD:…` exactly as mandated (never from the working file).

## 4. §3 step 4 — fresh D3 (plain run)

```
$ python scripts/d3_web3_eval.py
[PASS] I1 … X1                                    (55 lines, all [PASS])

cases=55 pass=55 fail=0 · 3.1s
evidence: not written (a plain run never overwrites committed evidence)
result:   PASS
EXIT_CODE=0
```

Expected `cases=55 pass=55 fail=0` + `result:   PASS` + `evidence: not written`, exit 0 → **match**.
Confirmed by `git status` afterwards: no evidence file was touched by the plain run.

## 5. §3 step 5 — mutation gate (must refuse first)

### 5a — refusal without `--force`

```
$ python scripts/d3_web3_eval.py --mutate

refusing to overwrite bus/evidence/2026-11-30/d3-web3/mutation.json — use --force
EXIT_CODE=1
```

Expected `refusing to overwrite … — use --force`, exit **1** → **match** (safety gate is real; it is
not advisory-only — the process actually stops before writing).

### 5b — forced mutation run

```
$ python scripts/d3_web3_eval.py --mutate --force
[ok  ] M1  the address check accepts secret-like input: {'A7': 'FAIL', 'A8': 'FAIL'} others_pass=100%
[ok  ] M2  the per-transaction cap is ignored: {'T2': 'FAIL'} others_pass=98%
[ok  ] M3  blocked selectors pass: {'T3': 'FAIL'} others_pass=100%
[ok  ] M4  a negative allowance is accepted: {'P4': 'FAIL'} others_pass=100%
[ok  ] M5  duplicate approvals are counted twice: {'P3': 'FAIL'} others_pass=100%
[ok  ] M6  the review log truncates instead of appending: {'L2': 'FAIL', 'X1': 'FAIL'} others_pass=96%
[ok  ] M7  the review log stores secrets again: {'L7': 'FAIL', 'L8': 'FAIL'} others_pass=91%
[ok  ] M8  the hex window check is removed: {'L9': 'FAIL'} others_pass=85%
[ok  ] M9  the base58 window check is removed: {'L10': 'FAIL'} others_pass=91%
[ok  ] M10 the spaced JSON array branch is removed: {'L10': 'FAIL'} others_pass=98%
[ok  ] M11 department info stops requiring human review: {'I4': 'FAIL'} others_pass=100%
[ok  ] M12 the hex prefix count is zeroed: {'L11': 'FAIL'} others_pass=85%
[ok  ] M13 the base58 prefix count is zeroed: {'L11': 'FAIL'} others_pass=91%
[ok  ] M14 NFKC normalization is removed: {'L10': 'FAIL'} others_pass=98%
[ok  ] M15 the mixed-separator window scan is removed: {'L13': 'FAIL'} others_pass=85%

mutations=15 ok=15 restored=True
evidence: bus/evidence/2026-11-30/d3-web3/mutation.json
result: PASS
EXIT_CODE=0
```

Expected `mutations=15 ok=15 restored=True` + `result: PASS`, exit 0 → **match**.

**`restored=True` corroborated independently** — `git status --short` immediately after this run:

```
 M bus/evidence/2026-11-30/d2-web3/eval.json      <- from §3 step 2 (documented side effect)
 M bus/evidence/2026-11-30/d3-web3/mutation.json  <- the forced evidence write, as documented
?? out/                                           <- pre-existing
```

No source module under `axis_mcp/` or `scripts/` was left modified → the 15 injected defects were
genuinely reverted, not left behind.

### 5c — restore the mutation evidence

```
$ git checkout -- bus/evidence/2026-11-30/d3-web3/mutation.json
EXIT_CODE=0
$ git status --short
 M bus/evidence/2026-11-30/d2-web3/eval.json
?? out/
```

## 6. §4 — MCP client over stdio

Snippet executed verbatim from the runbook:

```
$ PYTHONPATH=. .venv/bin/python3 - <<'PY'  …  PY
ok 4 None
EXIT_CODE=0
```

Expected `ok 4 None` → **match**. Meaning: `status=ok`, 4 specialists, `error=None`, and the server
exited cleanly on stdin close (`p.wait(timeout=10)` did not raise). The MCP transport works without
any wiring in `opencode.jsonc`, exactly as §4 states.

## 7. §6 — restore

```
$ git status --short
 M bus/evidence/2026-11-30/d2-web3/eval.json
?? out/

$ git checkout -- bus/evidence/2026-11-30/d2-web3 bus/evidence/2026-11-30/d3-web3 docs/certification/D3-web3-2026-11-30.md
EXIT_RESTORE=0

$ git status --short
?? out/

$ git diff --stat
(empty)

$ git rev-parse --short HEAD
eefaf5b
```

**Restore verified**: only `?? out/` remains (the same pre-run entry), zero tracked diff, HEAD unchanged.
The `docs/certification/D3-web3-2026-11-30.md` path in the restore command was never touched by the run;
including it is harmless.

**Important:** this report does **not** show up in `git status` — `.gitignore:173` ignores `bus/evidence/`
entirely, so `git check-ignore -v` reports `bus/evidence/2026-11-30/d4-web3/report.md` as ignored and
`git status --short` stays at ` M docs/runbooks/WEB3-MCP.md` + `?? out/`. The sibling D4 dirs
(`d4-cfo`, `d4-cmo`, `d4-coo`, `d4-cto`, `d4-sales`) *are* tracked, which means they were force-added
(`git add -f`, precedent in `AGENTS.md`). Without the same step the D4 sign-off exists only on this
host and the §9 pointer dangles in a fresh clone — see **F5**.

## 8. Extra check — does the replay verifier have teeth?

A replay that cannot fail is not evidence. Six tampered copies of the baseline were made **under
`/tmp` only** (repo untouched) and fed back through `--verify-against`:

| Test | Tamper applied to the baseline copy | Result | Exit |
|:--|:--|:--|:--:|
| t1 | flip a verdict (case `I1` PASS→FAIL) | `VERIFY FAILED … I1: committed=FAIL now=PASS` | 1 |
| t2 | rename a case (`I1`→`I9`) | `VERIFY FAILED … I9: in the committed run but not produced now` | 1 |
| t3 | drop a case | `VERIFY FAILED … I1: not present in committed run` | 1 |
| t4 | change a case's `tool` name | **VERIFY PASSED** | 0 |
| t5 | change `detail.payload.hard_stops` | **VERIFY PASSED** | 0 |
| t6 | change a recorded source `sha256` | `VERIFY FAILED … sha256 changed since the recorded run` | 1 |

Interpretation: the verifier is **not** a no-op — it genuinely pins the verdict set, the case-ID set,
and the 8 tracked source-file hashes, and it exits non-zero on any disagreement (the earlier apparent
`EXIT=0` on t1–t3 was my shell capturing `tail`, corrected above). This is exactly the semantics the
runbook advertises ("same verdicts and identical hashes"). See **F2** for the scope limit this exposes.

## 9. Expected vs Actual — every row

| # | Runbook Expected | Actual | Exit Expected | Exit Actual | Verdict |
|:-:|:--|:--|:--:|:--:|:--:|
| 1 | `33 passed` | `33 passed in 2.29s` | 0 | 0 | ✅ |
| 2 | `12/12 checks passed` + `result: PASS` | `12/12 checks passed` + `result: PASS` | 0 | 0 | ✅ |
| 3 | `VERIFY PASSED — 55 cases reproduced` (8 files; harness excluded) | same text, `(8 files; harness excluded)` | 0 | 0 | ✅ |
| 4 | `cases=55 pass=55 fail=0` + `result:   PASS` + `evidence: not written` | all three present | 0 | 0 | ✅ |
| 5a | `refusing to overwrite … — use --force` | exact message, no write | 1 | 1 | ✅ |
| 5b | `mutations=15 ok=15 restored=True` + `result: PASS` | exact, all 15 `[ok]` | 0 | 0 | ✅ |
| §4 | `ok 4 None` | `ok 4 None` | 0 | 0 | ✅ |

**Deviations: none.** 9 of 10 runbook invocations exited 0; the single non-zero exit (5a) is the
expected refusal.

Commands that exited 0: pytest · verify-web3.py · `git show` baseline · `--verify-against` ·
fresh D3 · `--mutate --force` · `git checkout mutation.json` · §4 stdio · §6 restore = **9**.

## 10. Findings

**F1 — Low · §3 step 2 rewrites a *tracked* evidence file (documented, but sharp edge).**
`python scripts/verify-web3.py` rewrote `bus/evidence/2026-11-30/d2-web3/eval.json`. Diff is metadata
only — `generated_at`, `repo_head` (`50fbe70`→`eefaf5b`), `stamp`, `workdir` — 4 lines changed, all 12
check results byte-identical. The runbook warns about this in §3 and §6 restores it, so behaviour
matches documentation. Risk: a verifier who stops after step 2 leaves a dirty **tracked** file that a
careless `git commit -a` would absorb, silently rewriting certified evidence. Suggested hardening:
write D2 evidence to a run-scoped path, or make the harness refuse to overwrite tracked evidence
without `--force` (the D3 tooling already has exactly that pattern — see 5a).

**F2 — Medium · the replay verifier compares verdicts + hashes, not the recorded payloads.**
Per §8 / t4 / t5: editing a case's `tool` or its `detail` payload in the baseline still yields
`VERIFY PASSED` exit 0. So "replay passed" proves *same verdicts on same source*, not *same recorded
evidence*. This is consistent with the runbook's own wording, so it is **not** a deviation — but a
reader could over-read "identical hashes" (which refers to the 8 source files, not the case records).
Recommendation: either (a) state explicitly in §3 that `tool`/`detail` are not compared, or
(b) add a per-case payload hash to the baseline and compare it. Non-blocking for D4 reproduction.

**F3 — Nit · `<today>` in the §3 note is the UTC date, not the local date.**
Local clock was `2026-12-01T03:31+07:00`; evidence landed in `bus/evidence/2026-11-30/`. A verifier in
a +07 timezone running between 00:00 and 07:00 local will see the **previous** UTC date and may think
the run wrote to the wrong folder. Wording suggestion: "`bus/evidence/<UTC today>/d2-web3/`".

**F4 — Nit · §3 is titled "5 commands" but the block contains 7 invocations** (`git show` and the
final `git checkout` are separate commands). Cosmetic; no effect on reproduction.

**F5 — Low (ops) · D4 evidence lands in a gitignored path, so sign-off does not persist by default.**
`.gitignore:173` ignores `bus/evidence/`, so this report never appears in `git status`; a normal
`git add -A` / `git commit -a` cannot pick it up. The sibling D4 dirs for cfo/cmo/coo/cto/sales *are*
tracked, i.e. they were `git add -f`'d (the precedent recorded in `AGENTS.md`). Without that explicit
step, "ผลรันของผู้ตรวจ" (§9) is machine-local only, and a fresh clone sees a runbook that points at an
absent D4 artifact — while claiming D4 = runbook + independent run. Action for whoever lands this:
`git add -f bus/evidence/2026-11-30/d4-web3/report.md` (reason: D4 sign-off evidence, per AGENTS.md
precedent), or make the path tracked going forward.

**Not a finding (checked and clean):** D2 temp workdir is removed after the run
(`/tmp/opencode/web3-d2-*` → 0 matches); `--mutate` refusal genuinely writes nothing; `--mutate --force`
leaves no modified source files; the plain D3 run writes nothing.

## 11. Verdict

**PASSED (D4 — independent reproduction).**

All 7 expected rows in §3/§4 matched exactly, all exit codes matched including the intentional `1`,
and §6 restore returned the working tree to `?? out/` with HEAD unchanged at `eefaf5b`. Every number
in the runbook header (`pytest 33 · D2 12/12 · D3 55/55 · mutation 15/15`) was reproduced from a clean
checkout by someone who had not seen the prior evidence.

This certifies **reproducibility of the numbers**, not the absence of findings: F1 (tracked-file
rewrite on step 2) and F2 (payload fields not compared during replay) should be addressed before
anyone leans on this evidence as tamper-proof. F5 is purely operational but must be done for the
claim to hold across machines: force-add this report, otherwise D4 evidence does not survive a clone.
None of F1/F2/F5 blocks the D4 reproduction claim.

**Re-assessment required?** No, unless the runbook or a §3 command changes — in which case re-run and
re-sign §10.
