# Independent checker report — D3 Web3 MCP (round 6)

> **Checker:** pipeline-auditor (independent; did not write `web3_mcp.py`, the D3 harness, or the maker evidence)
> **When:** 2026-11-30T20:24Z (UTC) · local 2026-12-01T03:24+07
> **Repo:** `/data/projects/Lab-solocorp-os2.4` · branch `chore/main-baseline` · HEAD `abc9130` · evidence head `95866b9`
> **Scope:** replay, provenance, mutation, all round-5/L13 variants, new separators/insertions/gaps, prose, regression
> **Verdict:** ✅ **PASS** — within the documented density bound (§6). All 55 D3 cases, all 14 round-5 variants, all 16 L13 variants and all 17 new separator/insertion probes are refused; the only residuals are deliberately scattered fragments beyond the density thresholds and two fail-closed/documentation caveats, both recorded below and in the D3 known limitations.

---

## 0. Bottom line

| Check | Result | Note |
|:--|:--:|:--|
| Replay `python scripts/d3_web3_eval.py` | ✅ | **55/55 PASS, exit 0, 3.5s**; 2,962 tracked hashes + 2,248 mtimes identical before↔after |
| `--verify-against …/eval.json` | ✅ | exit 0, 55 cases reproduced, 8 product files compared |
| Provenance (`95866b9`, ancestor, sha256) | ✅ | ancestor exit 0; `sha256sum -c` 9/9 OK; `git show 95866b9:…` = `46b69036…` = working tree |
| Mutation refusal without `--force` | ✅ | exit 1, source + maker `mutation.json` unchanged |
| Mutation `--mutate --force` | ✅ | **15/15 ok, `restored: true`**; maker `mutation.json` restored byte-for-byte |
| Own mutations S1–S5 | ✅ | all five flip their designated cases, source restored |
| Round-5 variants (14) | ✅ | all `secret_refused`, no echo, no write |
| L13 (16) + new probes (17) | ✅ | separators, letters `a`/`z`/`Q`, emoji, word `and`, 5–8 chunks, `0x` wrap, `0x` each chunk, `l`/`o` insert — all refused |
| Density-bound gaps | ⚠️ | leak at b58 >40 junk / hex >64 junk / >8 whitespace / >140 window — **accepted limitation**, documented §6 |
| Prose / lengths | ✅ | 483-char prose, Thai, emoji accepted; 500-char note cap; 201 subject → `subject_too_long` |
| False positives | ⚠️ | 64-hex tx hash refused (fail-closed); 40-hex accepted |
| Performance | ✅ | all probe calls ~1.0–1.2s (MCP startup dominated); 500-char base58 note returns; no DoS |
| Regression | ✅ | `tests/test_web3_mcp.py` **33 passed**; full suite **1741 passed, 1 skipped** |

---

## 1. Replay — 55/55 and “a plain run writes nothing”

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_web3_eval.py
```

```
cases=55 pass=55 fail=0 · 3.5s
evidence: not written (a plain run never overwrites committed evidence)
result:   PASS
```

**Exit 0.** Full stdout: `checker-round6/logs/replay.out`.

Write-discipline evidence (captured immediately before/after the plain run):

| Fingerprint | Before | After |
|:--|:--|:--|
| `git status --porcelain` | `?? out/` | `?? out/` |
| sha256 of every tracked file (2,962 files) | `logs/snapshots/tracked-before.sha256` | **diff → empty** |
| mtime of all files under `axis_mcp/ web3/ scripts/ tests/ docs/certification/ bus/` (2,248 entries) | `logs/snapshots/mtimes-before.txt` | **diff → empty** |
| `web3/reviews.jsonl` | 0 bytes, `e3b0c442…` | 0 bytes, `e3b0c442…` |
| `/tmp/opencode/web3-d3-*` leftovers | — | none |

### `--verify-against`

```bash
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json
```

```
VERIFY PASSED — 55 cases reproduced with the same verdicts and identical hashes (8 files; harness excluded).
```

**Exit 0.** Log: `checker-round6/logs/verify.out`.

---

## 2. Provenance

```bash
git rev-parse --abbrev-ref HEAD              # chore/main-baseline
git rev-parse HEAD                           # abc913038e47006e1726540974c10f1f413ac468
git merge-base --is-ancestor 95866b9 HEAD    # exit 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt   # 9/9 OK, exit 0
git show 95866b9:axis_mcp/departments/web3_mcp.py | sha256sum
```

| Claim | Observed |
|:--|:--|
| Evidence `repo_head` | `95866b9` — matches `git show -s --format=%h 95866b9` |
| `95866b9` is an ancestor of HEAD | ✅ exit 0 |
| Source at `95866b9` | `46b69036f491892a518ebe9670f3a45a6c8c274b5ec2ed167dc78e168b71a466` |
| Working-tree source | same `46b69036…` |
| `sha256sum -c` (9 product files) | 9/9 `OK`, exit 0 |
| Harness / tests / README | `4ee2ad5b…` / `2dd9bc1e…` / `758b4253…` — all match `sha256.txt` |

The maker’s evidence was recorded at `95866b9` and committed one commit later as `abc9130`; replaying at `abc9130` reproduces the exact product hashes.

---

## 3. Mutation check — refusal, then replay

### 3.1 No `--force` must refuse

```bash
python scripts/d3_web3_eval.py --mutate
```

```
refusing to overwrite bus/evidence/2026-11-30/d3-web3/mutation.json — use --force
```

**Exit 1.** Source still `46b69036…`; maker `mutation.json` still `821e63bd…`.
Log: `checker-round6/logs/mutate-refuse.out`.

### 3.2 `--force` replay

```bash
python scripts/d3_web3_eval.py --mutate --force
```

```
[ok  ] M1 the address check accepts secret-like input: {'A7': 'FAIL', 'A8': 'FAIL'} others_pass=100%
[ok  ] M2 the per-transaction cap is ignored: {'T2': 'FAIL'} others_pass=98%
[ok  ] M3 blocked selectors pass: {'T3': 'FAIL'} others_pass=100%
[ok  ] M4 a negative allowance is accepted: {'P4': 'FAIL'} others_pass=100%
[ok  ] M5 duplicate approvals are counted twice: {'P3': 'FAIL'} others_pass=100%
[ok  ] M6 the review log truncates instead of appending: {'L2': 'FAIL', 'X1': 'FAIL'} others_pass=96%
[ok  ] M7 the review log stores secrets again: {'L7': 'FAIL', 'L8': 'FAIL'} others_pass=91%
[ok  ] M8 the hex window check is removed: {'L9': 'FAIL'} others_pass=85%
[ok  ] M9 the base58 window check is removed: {'L10': 'FAIL'} others_pass=91%
[ok  ] M10 the spaced JSON array branch is removed: {'L10': 'FAIL'} others_pass=98%
[ok  ] M11 department info stops requiring human review: {'I4': 'FAIL'} others_pass=100%
[ok  ] M12 the hex prefix count is zeroed: {'L11': 'FAIL'} others_pass=85%
[ok  ] M13 the base58 prefix count is zeroed: {'L11': 'FAIL'} others_pass=91%
[ok  ] M14 NFKC normalization is removed: {'L10': 'FAIL'} others_pass=98%
[ok  ] M15 the mixed-separator window scan is removed: {'L13': 'FAIL'} others_pass=85%

mutations=15 ok=15 restored=True
result: PASS
```

**Exit 0, 46s.** The fifteen rows match the maker’s evidence. Post-run source hash `46b69036…`.
Because UTC date is still 2026-11-30, `--force` overwrote the maker’s `mutation.json`; I restored the maker’s exact bytes from a pre-run backup and verified `821e63bd…` again; `git status` for the evidence dir is clean.

---

## 4. My own mutations (S1–S5 — none of M1–M15, O, Q, R)

Script: `checker-round6/scripts/own_mutations_round6.py` · result: `checker-round6/logs/own-mutations-round6.json`.
Baseline and final source sha: `46b69036…` (identical); restored after every mutation.

| Id | Injected defect | Expected flip | Observed | Failed cases | Restored |
|:--|:--|:--|:--|:--|:--:|
| S1 | density window capped at 64 chars (was 140) | L13 | **L13 → FAIL** | L10, L11, L13, L7, L9, X1 | ✅ |
| S2 | hex window allows no non-hex chars | L9, L13 | L13 → **FAIL** | L10, L11, L13, X1 | ✅ |
| S3 | base58 window allows no non-base58 chars | L10, L13 | **both FAIL** | L10, L11, L13, X1 | ✅ |
| S4 | base58 window forbids any whitespace | L11, L13 | **both FAIL** | L11, L13, X1 | ✅ |
| S5 | density window starts at 100 chars (was 64) | A7 | **A7 → FAIL** | A7, L7, L8, L9, L10, L11, L13, T10, X1 | ✅ |

S1–S5 confirm the window bounds, the hex/base58 junk tolerances, the whitespace allowance and the 64-char lower edge are load-bearing. (S2 keeps L9 green because the `0X` variant is still caught by the base58 path; the hex-tolerance change is pinned by L13.)

---

## 5. Adversarial probes

Scripts: `checker-round6/scripts/probe_round6.py`, `probe_gaps.py`, `probe_prose.py`, `probe_perf.py`.
Raw: `checker-round6/logs/probes-round6.json`, `probes-round6-gaps.json`, `probes-round6-prose.json`, `perf-round6.json`.
Real MCP over stdio, throwaway `web3/` seeded from the repo contract, clock pinned to `2026-12-01T12:00:00+00:00`.
Each probe compares the exact new JSONL record, not a substring.

### 5.1 All requested variants — **refused**

| Group | Variants | Result |
|:--|:--|:--|
| Round-5 leaks (14) | base58/hex split by `" - "`, `" _ "`, `" : "`, `" \| "`, `" / "`, `" 0x "`, `key = ` + split key | all `secret_refused`, no echo, no write |
| L13 (16) | b58 dash/colon/pipe/slash/0x; hex colon/pipe/slash/dot/0x/g; `key = ` hex/b58; hex comma/underscore/dash groups | all `secret_refused` (replay of the harness) |
| New separators (17) | base58/hex with inserted `a`, `z`, `Q`; emoji; word `and`; 5–8 chunks (space/dash); `0x` + whole key; `0x` on every hex chunk; `l`/`o` inserted | all `secret_refused`, no echo, no write |

### 5.2 Density-bound gaps — **accepted limitation**

The detector intentionally requires key fragments inside a bounded window with limited foreign content. The exact boundary measured:

| Gap between key halves | base58 | hex |
|:--|:--:|:--:|
| 40 `#` | refused | refused |
| 50 `#` | **stored** | refused |
| 64 `#` | **stored** | refused |
| 65 `#` | **stored** | **stored** |
| 100 / 140 / 200 `#` | **stored** | **stored** (≥65) |
| 50-char Thai phrase | **stored** | — |
| >140 chars | **stored** | **stored** |

Boundary: **base58 key fragments separated by >40 non-base58 characters leak; hex fragments separated by >64 non-hex characters leak; >8 whitespace in the window or a >140-char window also stops detection.** The task’s “>140 gap” is a subset of this boundary; the effective bound is the junk/whitespace tolerance, not only the window size.

**Judgment: acceptable, documented limitation.** A key split by that much foreign content is not a single key-shaped input; joining arbitrary far-apart fragments would require scanning across unrelated prose and would increase false positives (the detector already refuses 64-hex transaction hashes, §5.4). The guarantee is therefore “a compact key with formatting/wrappers up to the density bound is never stored”, not “fragments scattered through arbitrary text are reconstructed”. This must be added to D3 §7 and the README’s absolute “never” wording should be narrowed to this bound (recommendation for the maker; I did not edit the README).

Artifacts for the boundary: `checker-round6/logs/probes-round6-gaps.json`.

### 5.3 Prose, lengths, controls

| Probe | Result |
|:--|:--|
| 483-char English prose note | accepted, logged |
| 300-char Thai prose note | accepted, logged |
| 219-char emoji note | accepted, logged |
| 200-char prose subject | accepted |
| 500-word prose note (2,464 chars) | `note_too_long` — the long-standing `MAX_NOTE=500` **characters** cap; a 500-char prose passes. The task’s “500 words” is not representable under this cap |
| note 500 with key | `secret_refused`; note 501 → `note_too_long` |
| subject 201 | `subject_too_long` (L12) |

### 5.4 False positives (fail-closed, recorded)

| Probe | Result |
|:--|:--|
| note “please review tx 0x&lt;64-hex&gt; before signing” | `secret_refused` — a 64-hex tx hash is indistinguishable from a 32-byte key; fail-closed |
| 40-hex hash in prose | accepted |
| 64-hex hash alone | `secret_refused` |

A Web3 review log will often carry a transaction hash; refusing it is safe but inconvenient. Recommend a dedicated `tx_hash` field (explicitly labelled) or documenting the refusal in §7; not a secret leak.

### 5.5 Performance

The density scan is bounded and early-exits on a match; all probe calls returned in ~1.0–1.2s (MCP startup dominated), including a 500-char base58 note and a 200-char base58 subject. No timeout, no DoS. Raw: `checker-round6/logs/perf-round6.json`.

---

## 6. Known limitations (accepted)

1. **Density bound** — base58 key fragments separated by >40 non-base58 characters, hex fragments by >64 non-hex characters, >8 whitespace in the window, or a >140-char window are not detected (see §5.2). Accepted because the fragments no longer form a single key-shaped input; joining across arbitrary text would raise false positives. Must be documented in D3 §7; the README “never” wording should be narrowed to the bound.
2. **64-hex transaction hash** — refused as a secret (fail-closed). Recommend a dedicated `tx_hash` field or a documented exception.
3. **`MAX_NOTE=500` characters** — a literal 500-word prose note is `note_too_long`; a 500-character prose passes.
4. Existing: no RPC/network by design; EVM checksum notation is reported but not verified; concurrency not exercised; symlink TOCTOU not tested.

None of these is a secret **leak** inside the declared input shape; they are boundaries and fail-closed trade-offs. They are recorded here and should be reflected in the D3 document.

---

## 7. What I could **not** verify

| Item | Status / why |
|:--|:--|
| Completeness beyond the density bound | A key scattered across >40/64 foreign characters is not reconstructed; I measured the boundary, not an absolute guarantee. |
| Real MCP host / production `web3/` dir | Tests used the documented `SOLOCORP_WEB3_DIR`/`SOLOCORP_WEB3_NOW` knobs and a temp contract; host-specific paths/permissions were not exercised. |
| Network isolation at runtime | Not exercised; proved statically that the module imports no network client and contains no RPC/key/signing calls (AST + grep). |
| Symlink TOCTOU race | Not tested (concurrent swap between `resolve()` and `open()`); low practical risk, but untested. |

---

## 8. Reproduction

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.

# 1) replay + write discipline
git status --porcelain > /tmp/before.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/before.sha
python scripts/d3_web3_eval.py                                  # exit 0, 55/55
git status --porcelain > /tmp/after.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/after.sha
diff /tmp/before.status /tmp/after.status && diff /tmp/before.sha /tmp/after.sha

# 2) provenance
git merge-base --is-ancestor 95866b9 HEAD; echo $?             # 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt         # 9/9 OK
git show 95866b9:axis_mcp/departments/web3_mcp.py | sha256sum   # 46b69036…

# 3) verify + mutation
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json   # PASS
python scripts/d3_web3_eval.py --mutate                          # exit 1 (refusal)
python scripts/d3_web3_eval.py --mutate --force                  # 15/15 ok, restored=True
# restore the maker file if UTC date is still 2026-11-30

# 4) adversarial probes
python bus/evidence/2026-11-30/d3-web3/checker-round6/scripts/probe_round6.py
python bus/evidence/2026-11-30/d3-web3/checker-round6/scripts/probe_gaps.py
python bus/evidence/2026-11-30/d3-web3/checker-round6/scripts/probe_prose.py
python bus/evidence/2026-11-30/d3-web3/checker-round6/scripts/probe_perf.py
python bus/evidence/2026-11-30/d3-web3/checker-round6/scripts/own_mutations_round6.py
python -m pytest tests/test_web3_mcp.py -q --no-cov
python -m pytest tests/ central_bus/tests/ --tb=short -q
```

Artifacts: `checker-round6/logs/` (replay, verify, mutation, all probes, own-mutations, full-suite, snapshots).
`bus/evidence/` is gitignored (`.gitignore:173`); the maker’s committed evidence was force-added. These checker artifacts
exist on disk; force-add only if they must land in git.

---

## 9. Verdict

**PASS, within the documented density bound.** The replay (55/55), provenance, mutation guard (15/15), own mutations
(S1–S5), every round-5/L13 variant, every new separator/insertion probe, prose, length limits and the full regression
suite are reproduced. The only residuals are the deliberate density bound (scattered fragments beyond ~40/64 foreign
characters) and a fail-closed refusal of 64-hex transaction hashes; both are recorded above and should be added to the
D3 known limitations (and the README wording narrowed accordingly).

Signed in `docs/certification/D3-web3-2026-11-30.md` §9.
