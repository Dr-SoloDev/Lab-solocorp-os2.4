# CTO MCP — D4 Independent Verification Report

| Field | Value |
|:--|:--|
| Date | 2026-11-30 |
| Verifier | Reality Checker subagent (independent D4 verifier; did not build this MCP) |
| Repo commit | `981cb542e725de674df60cc79cafdb8a7321dd66` (`docs(runbook): CTO MCP D4 runbook`) |
| Branch | `origin/cert/cto-d4` (detached worktree at `/tmp/opencode/d4-check`) |
| Environment | Ubuntu 24.04.5 LTS · kernel 7.0.0-44-generic · x86_64 · Python 3.12.3 |
| Interpreter | worktree `.venv` symlinked per runbook §2 → `/data/projects/Lab-solocorp-os2.4/.venv` |
| Raw logs | `/tmp/opencode/d4-check-logs/` |
| Method | Followed `docs/runbooks/CTO-MCP.md` literally, in order. No product/runbook edits, no commits, no MCP restarts. |

## 1. Verification results — runbook §3 (the four commands)

All commands run from the worktree root with `source .venv/bin/activate && export PYTHONPATH=.`.

| # | Step | Command | Expected (runbook table) | Actual | Exit | Verdict |
|:-:|:--|:--|:--|:--|:--:|:--:|
| 1 | pytest | `python -m pytest tests/test_cto_real.py -q -p no:cacheprovider --no-cov` | `15 passed` | `15 passed in 1.47s` | **0** | PASS |
| 2 | D2 harness | `python scripts/verify-runtime-proof.py --cto` | `cto: 15/15 checks passed` + `result: PASS` | `cto: 15/15 checks passed in 8620ms` · `result:   PASS` | **0** | PASS |
| 3 | D3 eval | `python scripts/d3_cto_eval.py` | `cases=33 pass=33 fail=0 skip=0` + `result: PASS` | `cases=33 pass=33 fail=0 skip=0 · 21.8s` · `result:   PASS` | **0** | PASS |
| 4 | verify | `python scripts/d3_cto_eval.py --verify-against bus/evidence/2026-11-30/d3-cto/eval.json` | `VERIFY PASSED — 33 cases reproduced` (11 of 12 files compared) | `VERIFY PASSED — 33 cases reproduced with the same verdicts and identical product hashes (11 of 12 files compared; the harness itself is excluded).` | **0** | PASS (numbers) — see F1 |
| 5 | §6 restore | `git checkout -- bus/evidence/2026-11-30/d3-cto docs/certification/D3-cto-2026-11-30.md` then `git status --short` | tree clean | `0` lines; `git diff --stat` empty | 0 | PASS |

Last 5 lines of each command are in the logs; the decisive lines are reproduced above.
No unexpected `FAIL`/`Traceback` lines appeared in any log (`grep -niE "fail|error|not ok|traceback"` on the D2 log → none).

### Timing note
§3 line 49 says the D3 eval takes ~25–40 s; measured **21.8 s** (and 21.8 s on the repeat). Environment-dependent hint, not a gate — recorded as F4, no correctness impact.

## 2. Additional runbook claims

| Claim | Place | Result |
|:--|:--|:--|
| Worktree `.venv` symlink step is real and disclosed **before** the error | §2 lines 26–29; §6 line 127 | **HELD**. Worktree had no `.venv` (gitignored, `.gitignore:99`); `./.venv/bin/python3 --version` → `No such file or directory`, exit **127**. §2:26 prescribes the symlink before §3, so the reader is not left to discover it. After `ln -s … .venv`, Python 3.12.3 resolved. |
| §4 stdio snippet yields `healthy {'db': True, 'cache': True, 'modules': True}` | §4 lines 80–101 | **HELD, exact**. Output: `healthy {'db': True, 'cache': True, 'modules': True} {'tool_calls': 65, 'build_artifacts': 3, 'qa_evidence': 12}` (run as written, exit 0). |
| §8 non-goal: `engineering_build_backend` returns `not_implemented`, not success | §8 line 159 | **HELD**. Well-formed call (`spec` + `project_id`, both required by the advertised schema) → `isError: false`, payload `"status": "not_implemented"`, `"implemented": false`, `"artifacts": []`, with the "route to a coding agent" reason. |

Note on the third claim: an argument-less probe first returned a pydantic validation error (`isError: true`) because `spec` and `project_id` are required. That was my verifier mistake, not a product result; §8's claim is accurate for a well-formed call. Suggest adding the exact example call to §8 so readers don't misread the validation error as a failure (minor).

### Optional corroboration of §4's config claim
`opencode.jsonc` does contain `mcp.servers.cto` (`"type": "local"`, `"disabled": false`, module `axis_mcp.cto.server`). Actual `cwd` is `"."` (runbook snippet shows `"<repo>"`) — functionally equivalent; info only (F5).

## 3. Findings

### F1 — MEDIUM (documentation / verification logic): §3 command 4 is self-referential in the printed order
**Where:** `docs/runbooks/CTO-MCP.md:49–53`, `:135`, `:137–142`.

**What happens if you follow §3 literally:** command 3 (`d3_cto_eval.py`) writes its results to `bus/evidence/2026-11-30/d3-cto/eval.json`. Command 4 then uses **that same path** as the baseline to compare against. So command 4 compares a fresh run with a baseline that was regenerated seconds earlier from the same working tree.

**Evidence:** immediately after command 3, `git diff` on the baseline showed:
- `"repo_head": "f23886f"` → `"981cb54"`
- `"generated_at": "2026-11-30T07:11:59Z"` → `"2026-11-30T07:32:05Z"`
- new trace IDs in every `actual` field.

Command 4 still reported PASS. The §3 comment "replay เทียบกับหลักฐานที่ commit ไว้" (compare against the committed evidence) and §6 line 135 ("`--verify-against` failure means someone changed product/harness after the recorded run") therefore do not hold in this order: the drift detector cannot fire, because the baseline was just rebuilt.

**Impact:** the advertised anti-drift guarantee is not delivered by the runbook as written. The 33/33 numbers themselves are unaffected.

**Independent closure (extra step, not in the runbook):** I extracted the pristine baseline with `git show HEAD:bus/evidence/2026-11-30/d3-cto/eval.json` (repo_head **f23886f**) to `/tmp/opencode/d4-check-logs/committed-eval.json` and ran command 4 against it → `VERIFY PASSED — 33 cases reproduced … identical product hashes`. Commit `981cb54` is docs-only (+182 lines, the runbook), so the product is identical to `f23886f`; **no actual drift exists**. The runbook's own check just doesn't prove that.

**Fix (pick one):** (a) run #4 before #3; (b) insert the §6 restore between #3 and #4; (c) have #4 read `git show HEAD:…`; (d) have #3 write to a scratch path and leave committed evidence untouched.

### F2 — LOW/MEDIUM: §9 points at D4 evidence that does not exist on the branch
**Where:** `docs/runbooks/CTO-MCP.md:5`, `:172`.

Line 172 lists `bus/evidence/2026-11-30/d4-cto/` as "(verifier logs + report)", and line 5 defines D4 as this document **plus the independent verifier's run (see §9)**. On `origin/cert/cto-d4` that directory **does not exist** (`ls` → `No such file or directory`). As committed, the branch carries only the author's D2/D3 evidence; §9's D4 row is a placeholder, not evidence. A reader would take it as already-populated.

I could not create it (task prohibits commits); my logs/report remain under `/tmp/opencode/`.

### F3 — LOW: "repo root" is ambiguous for worktree followers
§2:26–29 anticipates worktrees, but §3:40 hardcodes `cd /data/projects/Lab-solocorp-os2.4  # repo root ของคุณ`. A worktree follower must substitute the worktree path and infer that §2's symlink applies; §6:127 only explains it after the error. The prerequisite **is** disclosed before §3 (claim 1 held), but §3 should say "the checkout you are verifying" rather than a fixed path.

### F4 — INFO: timing hint
§3:49 says ~25–40 s; measured 21.8 s (twice). Not a gate.

### F5 — INFO: §4 config snippet vs actual file
Runbook shows `"cwd": "<repo>"`; `opencode.jsonc` has `"cwd": "."` with an absolute interpreter path. Equivalent when launched at repo root. No action needed.

### F6 — INFO: missing-args probe
Captured above; suggests adding a concrete `engineering_build_backend` example call to §8.

## 4. State hygiene

| Check | Result |
|:--|:--|
| `git status --short` immediately after §6 restore | **empty (0 lines)** |
| `git diff --stat` after restore | **empty** |
| Tracked files modified by the run | 5 (evidence `env.txt`, `eval.json`, `eval.log`, `table.md`; `docs/certification/D3-cto-2026-11-30.md`) — all restored via §6 `git checkout --` |
| Runtime artifacts | gitignored as §2:32–33 states: `central_bus/cto.db`, `central_bus/cto-pipelines.json`, `central_bus/content/qa_results/qa-*-cto-*.json`, plus a new `bus/evidence/runtime-proof-20261130T073124Z.json` from the D2 run (not tracked) |
| Commits made | none |
| MCP servers restarted/killed | none |
| Main checkout touched | read/fetch + `git worktree add` only |

> After the clean-status check above, this `report.md` was written into the worktree, so `git status --short` now additionally shows `?? report.md`. That is the verifier's own artifact, not product dirt; the runbook's restore requirement was met (0 lines) before it was created.

## 5. Verdict

**PASS** — D4 reproduction.

All four §3 commands reproduced the runbook's numbers exactly with exit 0 (`15 passed` · `15/15` · `33/33` · `VERIFY PASSED`, 11 of 12 files), the worktree restored clean, and all three extra claims (§2 symlink, §4 health line, §8 `not_implemented`) held exactly.

Two documentation fixes are required before this runbook can be relied on as advertised, neither of which changes the reproduction result:
1. **F1** — command 4 compares against a baseline that command 3 has just overwritten; reorder or restore in between, otherwise the drift detector is self-referential. (I closed this gap independently: the pristine `f23886f` baseline also reproduces 33/33 with identical product hashes.)
2. **F2** — §9's `bus/evidence/2026-11-30/d4-cto/` does not exist on the branch; the D4 evidence row is unfilled.

Raw logs: `/tmp/opencode/d4-check-logs/01-pytest.log`, `02-d2-harness.log`, `03-d3-eval.log`, `04-verify.log`, `05-stdio-health.log`, `06-build-backend.log`, `07-build-backend-valid.log`, `08-verify-pristine-baseline.log`, `committed-eval.json`.

---

# Round 2 (rev2) — re-verification of `9806835`

| Field | Value |
|:--|:--|
| Date | 2026-11-30 |
| Commit under test | `98068358d6d67065f8c2a46c6ca2984bc503e3f8` (`docs(runbook): rev2 — replay against the committed baseline before the fresh eval (D4 finding F1)`) |
| Branch | `origin/cert/cto-d4` (worktree `/tmp/opencode/d4-check`) |
| Verifier | Reality Checker subagent (same independent verifier as round 1) |
| Environment | Ubuntu 24.04.5 LTS · Python 3.12.3 via worktree `.venv` symlink (§2) |

## 1. Delta confirmation

| Item | Result |
|:--|:--|
| **F1 closed** | §3 rev2 now extracts the baseline with `git show HEAD:bus/evidence/2026-11-30/d3-cto/eval.json > /tmp/cto-d3-baseline.json` and runs `--verify-against /tmp/cto-d3-baseline.json` as **step 3, before** the fresh eval (step 4). A warning block after the code fence states the order requirement explicitly and why ("ถ้าสลับกัน … drift detector ไม่มีทางทำงาน"). Table renumbered accordingly. |
| **F1 detector non-vacuous** | Mutated baseline (`A1` `status` PASS→FAIL) → **exit 1**, `VERIFY FAILED — the live server disagrees with the recorded run: - A1: committed=FAIL now=PASS`. It names the case. |
| **F2 closed** | `bus/evidence/2026-11-30/d4-cto/` exists in this commit: `verifier-round1-report.md`, `env.txt`, and 9 files under `logs/` (8 `*.log` + `committed-eval.json`). All 9 logs and the report are **byte-identical** to my round-1 artifacts (`diff -q` → IDENTICAL for every file). §9 wording now points at this path and says it is in the same commit as the runbook — matches reality. Minor wording nit only: "9 raw logs" counts 8 `.log` files + the baseline JSON. |
| **F3 (bonus)** | §3 now says `cd <repo-root>  # repo หรือ worktree root ของคุณ (ไม่ใช่ path ตายตัว)` — the fixed-path ambiguity is fixed. |
| **No product drift** | `git show --stat 9806835`: only `docs/runbooks/CTO-MCP.md` (+23/−8) and `bus/evidence/2026-11-30/d4-cto/**` (new). `git show --name-only --format="" 9806835 \| grep '^axis_mcp/'` → none. Product code untouched. |

## 2. Commands and exit codes (rev2)

### 2a. Full rev2 §3 order re-run at `9806835` (all four commands)

| # | Command | Result | Exit |
|:-:|:--|:--|:--:|
| 1 | `python -m pytest tests/test_cto_real.py -q -p no:cacheprovider --no-cov` | `15 passed in 1.39s` | **0** |
| 2 | `python scripts/verify-runtime-proof.py --cto` | `cto: 15/15 checks passed in 7742ms` · `result: PASS` | **0** |
| 3 | `git show HEAD:…/eval.json > /tmp/cto-d3-baseline.json` + `--verify-against /tmp/cto-d3-baseline.json` | `VERIFY PASSED — 33 cases reproduced … (11 of 12 files compared…)` | **0** |
| 4 | `python scripts/d3_cto_eval.py` | `cases=33 pass=33 fail=0 skip=0 · 20.0s` · `result: PASS` | **0** |

### 2b. Non-vacuity probe and restore

| # | Command | Result | Exit |
|:-:|:--|:--|:--:|
| 5 | `--verify-against` mutated baseline (`A1` PASS→FAIL) | `VERIFY FAILED — … - A1: committed=FAIL now=PASS` | **1** |
| 6 | §6 `git checkout -- bus/evidence/2026-11-30/d3-cto docs/certification/D3-cto-2026-11-30.md` | tracked dirty lines after: **0** | 0 |

Notes:
- The `--verify-against` step is non-destructive: after both replays the worktree still showed only the verifier's own `?? report.md`; only the fresh eval (step 4) rewrites tracked evidence — restored via §6.
- One intermediate command exited **127** (`python: command not found`) because I invoked `python` without activating the venv in that subshell. That is a verifier shell error, not a product result; the mutated-baseline run was repeated with `.venv/bin/python3` and is the record above.
- Final `git status --short`: only `?? report.md` (this verifier report, untracked by design). `git status --short --untracked-files=no` → 0 lines.

## 3. Verdict (round 2)

**PASS** — rev2 closes F1 with a detector that is proven to fire on drift (exit 1, names A1) and to pass on the pristine committed baseline (exit 0), closes F2 with evidence that is byte-identical to the round-1 artifacts, and changes no product code. No new findings blocking certification.

**Sign-off:** `Reality Checker subagent · 9806835 · 4/4 commands exit 0 · rev2 · PASS`
