# D3 independent check — COO MCP + handoff contract

- **Date:** 2026-11-30 (UTC)
- **Identity:** pipeline-auditor subagent
- **Round 3 commit:** `af013646dd62fae4f809b82cf736756ce9ad57b0`
- **Branch:** `feat/coo-wiring` (local HEAD == origin tip `af01364`)
- **Worktree:** `/tmp/opencode/coo-d3-check` (recreated after the `/tmp` cleanup between rounds; the prior report file was lost, so Rounds 1–2 are summarized below)
- **Final verdict: PASS** (with one non-blocking doc correction — see §5)

## History (summarized)

| Round | Commit | Verdict | Key result |
|:--|:--|:--:|:--|
| 1 | `952e6fc` | **NEEDS WORK** | Evidence generated at `9bca88d` on `chore/main-baseline`; replay exit 1; `config/departments.json` hash mismatch |
| 2 | `9cbbba2` | **PASS** | Evidence pinned to the branch; 8/8 hashes; replay exit 0; 27/27 |
| 3 | `af01364` | **PASS** | 5-department policy; P1 derives from the map; replay exit 0; 8/8 hashes |

---

# Round 3 (5-department policy)

## Commands

```bash
cd /tmp/opencode/coo-d3-check
git fetch origin feat/coo-wiring
git checkout -q FETCH_HEAD
git log --oneline -3
# af01364 chore(coo): re-issue D2/D3 evidence for the wiring commit
# ac81d21 feat(coo): wire COO into the registry and opencode, promote it to operational
# ce78606 Merge pull request #76 from Dr-SoloDev/docs/coo-d4
```

## Check table

| # | Check | Verdict | Basis |
|:-:|:--|:--:|:--|
| 1 | Evidence pins to this tree | **PASS** | `repo_head=ac81d21`; ancestor exit 0; 8/8 hashes |
| 2 | Replay | **PASS** | exit 0; 27 `[PASS]`, 0 `[FAIL]`; `VERIFY PASSED` |
| 3 | P1 policy case honest | **PASS** | Derives expected from the map; equality at line 188; title/text match |
| 4 | No regression | **PASS** | 27/27/27/27 case IDs; all PASS; X1/X2 present; no SKIP |
| 5 | Doc | **PASS** (caveat) | §1 27/27/0; §8 pending; limits unchanged; stale wiring bullet noted |

## 1. Evidence pins to this tree — PASS

`bus/evidence/2026-11-30/d3-coo/eval.json`:

- `repo_head` = `ac81d21`; `git merge-base --is-ancestor ac81d21 HEAD` → **0**. It is the parent of the evidence re-issue commit `af01364`, on this branch.
- `product_sha256` has 8 entries; recomputed against this worktree: **8/8 match**.
  - `config/departments.json` = `8f2ddee0…` (the 5-department map)
  - `scripts/d3_coo_eval.py` = `3694104a…`
  - The other six (`axis_mcp/coo.py`, `central_bus/handoffs.py`, `central_bus/main.py`, `central_bus/db.py`, `central_bus/tests/test_handoffs.py`, `tests/test_coo_mcp.py`) all match their recorded hashes.

The run happened at HEAD `ac81d21` with the final working tree, then `af01364` committed the re-issued evidence; the manifest pins the exact content. This satisfies the ancestor + hash requirement.

## 2. Replay — PASS

```bash
PYTHONPATH=. /data/projects/Lab-solocorp-os2.4/.venv/bin/python3 \
  scripts/d3_coo_eval.py \
  --verify-against bus/evidence/2026-11-30/d3-coo/eval.json
echo "exit=$?"
```

Output (two runs, both identical):

```text
[PASS] P1 … [PASS] X2        (27 PASS lines, 0 FAIL)
VERIFY PASSED — 27 cases reproduced with the same verdicts and identical hashes (7 files; harness excluded).
exit=0
```

The verifier compares 7 files by design; the 8th (the harness) was independently recomputed and matches.

## 3. P1 policy case — PASS (honest, with a tautology caveat)

- `_expected_operational()` (lines 169-175) reads `(ROOT / "config" / "departments.json")` and returns `{entry["id"] for entry in document["operational"]}`.
- `p1()` computes `expected = _expected_operational()` (line 178) before the call.
- The equality is line **188**:

```python
and set(p.get("operational_departments", [])) == expected,
```

If busd advertised the old 4-department set (or any set different from the map), this comparison is `False`; `_run()` sets `status = "FAIL"` (line 144). It is not a check that can silently pass on a mismatch.

- Title/expectation now match what it checks: "busd advertises exactly the operational departments in the org map" / "operational == config/departments.json (source of truth)". The table and doc §3 P1 rows show the actual 5-department list: `['content-creator', 'coo', 'cto', 'legal', 'product']`.
- **Caveat:** busd's `handoffs.operational_departments()` and the harness both read the same `config/departments.json`. P1 is therefore a *consistency* check (advertised policy == source of truth), not an independent validation that the map itself is correct. It catches a stale/cached/hardcoded busd response, which is the failure mode the case is meant to catch.

## 4. No regression — PASS

| Source | Rows | Unique | Statuses |
|:--|:-:|:-:|:--|
| committed `eval.json` | 27 | 27 | PASS |
| live replay | 27 | 27 | PASS |
| `table.md` | 27 | 27 | PASS |
| doc §3 | 27 | 27 | PASS |

- Set equality (committed == live == table == doc §3): **true**; no `SKIP`; X1 and X2 are present in all sets.
- `eval.json.summary` = `{cases: 27, pass: 27, fail: 0}`; `eval.log` ends `result: PASS`.
- The product handoff code (`central_bus/handoffs.py`) is identical to the Round 2 tree (`git diff 9cbbba2..af01364 -- central_bus/handoffs.py` is empty); the V3 self-handoff guard is still at line 176 and the replay exercises it.

## 5. Doc — PASS, with one non-blocking correction

- §1: `Cases: 27 (25 decorator cases + 2 resilience cases …) · PASS: 27 · FAIL: 0` — matches `eval.json`.
- §8: all four fields are `_(pending)_`. The old 4-department signature is **not** present in the doc; no reuse.
- §6: the five limitations are unchanged from Round 2 (throwaway bus root, no concurrency, ack identity advisory, no idempotency, wiring).
- **Caveat (non-blocking):** §6 still says "`coo` is not yet wired into `opencode.jsonc` / the registry — that is D4 work." That is stale on this branch: `opencode.jsonc` line 480 defines the `coo` MCP (`"disabled": false`), `config/module-registry.json` line 150 has `"coo": {"status": "enabled"}`, and commit `ac81d21` is literally "wire COO into the registry and opencode". The sentence understates integration and should be corrected in the doc/harness template before D4/STATUS claims. It does not affect the 27 D3 behavioral verdicts.
- Related observation: `docs/STATUS.md` line 56 already claims COO D1–D4, while `docs/runbooks/COO-MCP.md` §8 still says "COO ยังไม่ wiring registry/opencode". Reconcile those in the docs pass; not a D3 behavior failure.

## Verdict: PASS

All required Round 3 checks pass: the evidence pins to this branch lineage with 8/8 hashes, the replay exits 0 with `VERIFY PASSED` at 27/27, P1 now derives the 5-department set from the org map, the case sets are identical, and §8 is still pending so the old signature is not reused.

**Sign-off line for doc §8 (not inserted by me, per "do not edit the branch"):**

```text
pipeline-auditor subagent · af013646dd62fae4f809b82cf736756ce9ad57b0 · 27/27 · 2026-11-30 · PASS
```

## What I did not do

- Did not edit or commit on `feat/coo-wiring`; the report file is untracked.
- Did not fill doc §8 and did not sign D4.
- Did not re-run the mutation: `central_bus/handoffs.py` is unchanged from Round 2 and the V3 guard is intact at line 176; the 27-case replay covers it.
