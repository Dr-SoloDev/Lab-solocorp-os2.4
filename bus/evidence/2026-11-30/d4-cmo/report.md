# D4 — Independent Reproduction Report (CMO MCP)

> **Verifier:** `Reality Checker` subagent — independent session, no prior chat/certification history read before running.
> **Rule followed:** opened only `docs/runbooks/CMO-MCP.md`, executed §3 (1→5) in order, then §4, then §6 restore.
> D3/checker docs were opened **after** all runs finished, for comparison only.

| Field | Value |
|:--|:--|
| Repo | `/data/projects/Lab-solocorp-os2.4` |
| Commit checked (`git rev-parse --short HEAD`) | **`27725aa`** (`docs(cmo): D4 runbook — reproduce 26 tests, 12/12 D2, 52/52 D3, 8/8 mutation`) |
| Local time / UTC at run | `2026-12-01 01:06 +07` = `2026-11-30 18:06 UTC` |
| Working tree before run | `?? out/` only (pre-existing, not caused by this run) |
| Verdict | **PASSED** — all §3 rows + §4 matched Expected exactly (text, numbers, exit codes) |

---

## 1. Commands executed and real exit codes

Every command was run as `cd /data/projects/Lab-solocorp-os2.4 && source .venv/bin/activate && export PYTHONPATH=.`.

| # | Runbook § | Command | Expected exit | Real exit | Real output (key line) |
|:-:|:--|:--|:--:|:--:|:--|
| 1 | §3.1 | `python -m pytest tests/test_cmo_mcp.py -q -p no:cacheprovider --no-cov` | 0 | **0** | `26 passed in 0.97s` |
| 2 | §3.2 | `python scripts/verify-cmo.py` | 0 | **0** | `12/12 checks passed · workdir=/tmp/opencode/cmo-d2-v58o177k` + `evidence: bus/evidence/2026-11-30/d2-cmo` + `result: PASS` |
| 3a | §3.3 | `git show HEAD:bus/evidence/2026-11-30/d3-cmo/eval.json > /tmp/cmo-d3-baseline.json` | (n/a) | **0** | 56,328-byte baseline written |
| 3b | §3.3 | `python scripts/d3_cmo_eval.py --verify-against /tmp/cmo-d3-baseline.json` | 0 | **0** | `VERIFY PASSED — 52 cases reproduced with the same verdicts and identical hashes (6 files; harness excluded).` |
| 4 | §3.4 | `python scripts/d3_cmo_eval.py` | 0 | **0** | `cases=52 pass=52 fail=0 · 1.6s` + `evidence: not written (a plain run never overwrites committed evidence)` + `result:   PASS` |
| 5a | §3.5 | `python scripts/d3_cmo_eval.py --mutate` | 1 | **1** | `refusing to overwrite bus/evidence/2026-11-30/d3-cmo/mutation.json — use --force` |
| 5b | §3.5 | `python scripts/d3_cmo_eval.py --mutate --force` | 0 | **0** | `mutations=8 ok=8 restored=True` + `evidence: bus/evidence/2026-11-30/d3-cmo/mutation.json` + `result: PASS` |
| 5c | §3.5 | `git checkout -- bus/evidence/2026-11-30/d3-cmo/mutation.json` | 0 | **0** | file returned to HEAD |
| 6 | §4 | manual stdio MCP snippet (verbatim from runbook) | n/a | **0** | `ok 8 None` |
| 7 | §6 | `git status --short` (before restore) | n/a | **0** | `M d2-cmo/eval.json`, `M d2-cmo/eval.log`, `?? out/` |
| 8 | §6 | `git checkout -- bus/evidence/2026-11-30/d2-cmo bus/evidence/2026-11-30/d3-cmo docs/certification/D3-cmo-2026-11-30.md` | 0 | **0** | — |
| 9 | §6 | `git status --short` (after restore) | n/a | **0** | `?? out/` **only** |
| 10 | extra | `sha256sum -c bus/evidence/2026-11-30/d3-cmo/sha256.txt` | 0 | **0** | 7/7 `OK` |

**Totals:** 11 commands executed → **10 × exit 0**, 1 × exit 1 (`5a`, the designed refusal).

## 2. Actual vs Expected — line by line

| # | Expected (runbook §3 table) | Actual | Match |
|:-:|:--|:--|:--:|
| 1 | `26 passed`, exit 0 | `26 passed in 0.97s`, exit 0 | ✅ exact |
| 2 | `12/12 checks passed` + `result: PASS`, exit 0 | `12/12 checks passed …` + `result: PASS`, exit 0 | ✅ exact |
| 3 | `VERIFY PASSED — 52 cases reproduced` (6 files; harness excluded), exit 0 | `VERIFY PASSED — 52 cases reproduced with the same verdicts and identical hashes (6 files; harness excluded).`, exit 0 | ✅ exact |
| 4 | `cases=52 pass=52 fail=0` + `result:   PASS` + `evidence: not written`, exit 0 | all three present verbatim, exit 0 | ✅ exact |
| 5а | `refusing to overwrite … — use --force`, exit 1 | exact string with absolute-relative evidence path, exit 1 | ✅ exact |
| 5б | `mutations=8 ok=8 restored=True` + `result: PASS`, exit 0 | exact string, M1–M8 all `[ok]`, exit 0 | ✅ exact |
| §4 | `ok 8 None` | `ok 8 None` | ✅ exact |
| §6 | `git status --short` leaves only `?? out/` | `?? out/` only | ✅ exact |

## 3. Independent cross-checks (beyond the Expected table)

1. **Committed mutation evidence content** — `bus/evidence/2026-11-30/d3-cmo/mutation.json` holds 8 entries `M1…M8`, every `ok: true`, `restored: true`. The printed `mutations=8 ok=8` is backed by file content, not only stdout.
2. **Committed D3 eval content** — `eval.json` has 52 result entries, `summary: {cases: 52, pass: 52, fail: 0}`, `schema_version: 1`.
3. **Hash provenance** — `sha256sum -c sha256.txt` verified all 7 recorded hashes (`cmo_mcp.py`, `marketing/README.md`, `brand.json`, `metrics.json`, `d3_cmo_eval.py`, `verify-cmo.py`, `tests/test_cmo_mcp.py`) against the current working tree at `27725aa` → identical.
4. **Carry-forward provenance** — committed `eval.json` was produced at `repo_head: 1415771`, an **ancestor** of `27725aa`; the replay at `27725aa` reproduces the same verdicts and identical hashes. This is exactly what the §3.3 replay row is designed to prove.

## 4. Deviations / findings

**Blocking deviations: none.** No §3/§4 row deviated in text, number, or exit code.

**Findings (documentation-level, non-blocking):**

- **F1 — Evidence dir is UTC-dated; §6 restore is hard-coded to `2026-11-30`.**
  `scripts/verify-cmo.py:328` and `scripts/d3_cmo_eval.py` derive the evidence day from `datetime.now(timezone.utc).strftime("%Y-%m-%d")`.
  My run started at `01:06 +07` (= `2026-11-30 18:06 UTC`), so the harness wrote into the tracked `bus/evidence/2026-11-30/d2-cmo/`, modifying `eval.json` + `eval.log` (only volatile fields: tmp workdir, `stamp`, `generated_at`, `repo_head`) — §3 note covers this and §6 restored it.
  **Risk:** a verifier running after `00:00 UTC` (i.e. ≥ 07:00 local) gets a *new* path `bus/evidence/2026-12-01/{d2,d3}-cmo/` that §6's `git checkout -- 2026-11-30/...` does not touch, so the stated end-state "only `?? out/`" would be unreachable without extra cleanup. Suggest making §6 date-aware or explicitly saying the evidence day is UTC.
- **F2 — Replay compares 6 of 7 recorded hashes.** `sha256.txt` lists 7 files; the replay reports "6 files; harness excluded" (the harness's own `scripts/d3_cmo_eval.py` is skipped). All 7 were independently verified by `sha256sum -c`. No contradiction, wording only.
- **F3 — Pre-existing `?? out/`.** Present before any command; not produced by this verification, not removed (outside my mandate).

## 5. Restore result

```
$ git checkout -- bus/evidence/2026-11-30/d2-cmo bus/evidence/2026-11-30/d3-cmo docs/certification/D3-cmo-2026-11-30.md   # exit 0
$ git status --short
?? out/
```

Working tree is back to its pre-run state (`?? out/` only). `mutation.json` was restored twice (once by `restored=True` in 5b, once by the explicit `git checkout --` at 5c) and is byte-identical to HEAD. `docs/certification/D3-cmo-2026-11-30.md` was untouched throughout.

## 6. Verdict

**PASSED** at commit `27725aa`.

All six rows of §3 plus the §4 stdio check matched their Expected strings, numbers and exit codes exactly; §6 restore returned the tree to `?? out/` only; committed evidence content and hashes were independently re-verified. One documentation-grade gap (F1, UTC-dated evidence dir vs fixed restore path) is recorded for the runbook owner and does not affect this run's result.

**Signed:** `Reality Checker` (independent verifier, not the author of the runbook or harness) — 2026-11-30T18:10Z

> **Note for the signing commit:** `bus/evidence/` is gitignored (`.gitignore:173`), so this report shows as `!!` and not `??`. It must be force-added (`git add -f bus/evidence/2026-11-30/d4-cmo/report.md`) together with the §10 edit to `docs/runbooks/CMO-MCP.md`. Final tree state after my work: `M docs/runbooks/CMO-MCP.md` + `?? out/` (pre-existing); no other tracked file changed.
