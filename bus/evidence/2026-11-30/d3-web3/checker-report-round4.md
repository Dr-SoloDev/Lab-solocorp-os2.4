# Independent checker report — D3 Web3 MCP (round 4)

> **Checker:** pipeline-auditor (independent; did not write `web3_mcp.py`, the D3 harness, or the maker evidence)
> **When:** 2026-11-30T19:49Z (UTC) · local 2026-12-01T02:49+07
> **Repo:** `/data/projects/Lab-solocorp-os2.4` · branch `chore/main-baseline` · HEAD `9381cd6` · evidence head `256995d`
> **Scope:** replay, provenance, mutation, secret-handling bypasses (round-3 list, L10, new whitespace/insertion probes), regression
> **Verdict:** ❌ **NEEDS WORK** — the round-3 base58-wrapper and hex-insertion holes are **closed** (all 13 previous variants + L10 + 88 insertion positions pass). But `_secret_like()` scans **whitespace-separated tokens**, so a key split by any whitespace is stored in two halves: base58/hex with a space, NBSP, thin space, U+2028, … are echoed and appended to `reviews.jsonl`. No signature was added to §9.

---

## 0. Bottom line

| Check | Result | Note |
|:--|:--:|:--|
| Replay `python scripts/d3_web3_eval.py` | ✅ | **52/52 PASS, exit 0, 1.7s**; 2,918 tracked hashes + 2,204 mtimes identical before↔after |
| `--verify-against …/eval.json` | ✅ | exit 0, 52 cases reproduced, 8 product files compared |
| Provenance (`256995d`, ancestor, sha256) | ✅ | ancestor exit 0; `sha256sum -c` 9/9 OK; `git show 256995d:…` = `7e6631b7…` = working tree |
| Mutation refusal without `--force` | ✅ | exit 1, source + maker `mutation.json` unchanged |
| Mutation `--mutate --force` | ✅ | **11/11 ok, `restored: true`**; maker `mutation.json` restored byte-for-byte |
| Own mutations Q1–Q7 | ✅ | Q3/Q4/Q5/Q6 flip real cases; Q1/Q2/Q7 expose coverage gaps (see §4) |
| Round-3 variants (13) | ✅ | all `secret_refused`, no echo, no write |
| L10 list + 88 insertion positions | ✅ | every base58/hex wrapper/insertion tried is now refused |
| **Whitespace-split keys** | ❌ | **20 leaks** across 10 Unicode whitespace types × base58/hex |
| Length limits | ✅ | note 500 → secret_refused, 501 → note_too_long; subject 201 → subject_too_long |
| Regression | ✅ | `tests/test_web3_mcp.py` **29 passed**; full suite **1737 passed, 1 skipped** |

**In one line:** the token-level reduction fixed every single-token wrapper/insertion the round-3 checker found, and the 88-position insertion sweep is clean. But the scanner deliberately splits on whitespace, so `base58[:44] + " " + base58[44:]` (and NBSP / thin space / U+2028, and the same for hex) is accepted, echoed, and written as two tokens. Joining the halves reconstructs the key.

---

## 1. Replay — 52/52 and “a plain run writes nothing”

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_web3_eval.py
```

```
cases=52 pass=52 fail=0 · 1.7s
evidence: not written (a plain run never overwrites committed evidence)
result:   PASS
```

**Exit 0.** Full stdout: `checker-round4/logs/replay.out`.

Write-discipline evidence (captured immediately before/after the plain run and the verify run):

| Fingerprint | Before | After |
|:--|:--|:--|
| `git status --porcelain` | `?? out/` | `?? out/` |
| sha256 of every tracked file (2,918 files) | `logs/snapshots/tracked-before.sha256` | **diff → empty** |
| mtime of all files under `axis_mcp/ web3/ scripts/ tests/ docs/certification/ bus/` (2,204 entries) | `logs/snapshots/mtimes-before.txt` | **diff → empty** |
| `web3/reviews.jsonl` | 0 bytes, `e3b0c442…` | 0 bytes, `e3b0c442…` |
| `/tmp/opencode/web3-d3-*` leftovers | — | none |

### `--verify-against`

```bash
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json
```

```
VERIFY PASSED — 52 cases reproduced with the same verdicts and identical hashes (8 files; harness excluded).
```

**Exit 0.** Log: `checker-round4/logs/verify.out`.

---

## 2. Provenance

```bash
git rev-parse --abbrev-ref HEAD              # chore/main-baseline
git rev-parse HEAD                           # 9381cd66ad2135a866a5514db1ee5bbd074f7561
git merge-base --is-ancestor 256995d HEAD    # exit 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt   # 9/9 OK, exit 0
git show 256995d:axis_mcp/departments/web3_mcp.py | sha256sum
```

| Claim | Observed |
|:--|:--|
| Evidence `repo_head` | `256995d` — matches `git show -s --format=%h 256995d` |
| `256995d` is an ancestor of HEAD | ✅ exit 0 |
| Source at `256995d` | `7e6631b70ae8836b75802c01c2b4f32cdd83b27fc877b9e821432cbf63b86825` |
| Working-tree source | same `7e6631b7…` |
| `sha256sum -c` (9 product files) | 9/9 `OK`, exit 0 |
| Harness / tests / README | `9d316083…` / `9f2a3181…` / `758b4253…` — all match `sha256.txt` |

The maker’s evidence was recorded at `256995d` and committed one commit later as `9381cd6`; replaying at `9381cd6` reproduces the exact product hashes.

---

## 3. Mutation check — refusal, then replay

### 3.1 No `--force` must refuse

```bash
python scripts/d3_web3_eval.py --mutate
```

```
refusing to overwrite bus/evidence/2026-11-30/d3-web3/mutation.json — use --force
```

**Exit 1.** Source still `7e6631b7…`; maker `mutation.json` still `912bfc26…`.
Log: `checker-round4/logs/mutate-refuse.out`.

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
[ok  ] M7 the review log stores secrets again: {'L7': 'FAIL', 'L8': 'FAIL'} others_pass=94%
[ok  ] M8 the hex token rule is removed: {'L9': 'FAIL'} others_pass=88%
[ok  ] M9 the base58 sliding-window scan is removed: {'L10': 'FAIL'} others_pass=94%
[ok  ] M10 the spaced JSON array branch is removed: {'L10': 'FAIL'} others_pass=98%
[ok  ] M11 department info stops requiring human review: {'I4': 'FAIL'} others_pass=100%

mutations=11 ok=11 restored=True
result: PASS
```

**Exit 0, 19s.** The eleven rows match the maker’s evidence. Post-run source hash `7e6631b7…`.
Because UTC date is still 2026-11-30, `--force` overwrote the maker’s `mutation.json`; I restored the maker’s exact bytes from a pre-run backup and verified `912bfc26…` again; `git status` for the evidence dir is clean.

---

## 4. My own mutations (Q1–Q7 — none of M1–M11, none of O1–O4)

Script: `checker-round4/scripts/own_mutations_round4.py` · result: `checker-round4/logs/own-mutations-round4.json`.
Baseline and final source sha: `7e6631b7…` (identical); restored after every mutation.

| Id | Injected defect | Expected flip | Observed | Failed cases | Restored |
|:--|:--|:--|:--|:--|:--:|
| Q1 | review log drops `requires_human_review` | — | no flip | none | ✅ |
| Q2 | subject cap removed | — | no flip | none | ✅ |
| Q3 | sliding window → full-run only | — | **L10, X1 → FAIL** | L10, X1 | ✅ |
| Q4 | note length check removed | L4 | **L4 → FAIL** | L4, X1 | ✅ |
| Q5 | 12-word mnemonic detection removed | A8, L9 | **A8, L9 → FAIL** | A8, L9, X1 | ✅ |
| Q6 | approval review drops `requires_human_review` | I4 | **I4 → FAIL** | I4 | ✅ |
| Q7 | `_visible_text` returns raw | — | no flip | none | ✅ |

**Real flips:** Q3 confirms the sliding window is load-bearing for labels that themselves contain base58 letters (e.g., `key=`), not just the wrappers that reduce cleanly. Q4/Q5/Q6 confirm the note cap, 12-word mnemonic branch and approval human-review flag.

**Coverage gaps (no flip — the harness would not catch a regression):**

- **Q1** — `web3_review_log` now returns `requires_human_review: true`, but no case asserts it. I4 checks 5 read tools only; the write tool is not in the list.
- **Q2** — `MAX_SUBJECT = 200` / `subject_too_long` has no D3 case. My probe verifies the behaviour (201 → `subject_too_long`), but the evidence set does not pin it.
- **Q7** — `_visible_text` normalization (NFKC + C/M stripping) is not pinned by L9/L10: the token-level reductions already remove the invisible/combining characters in those variants. **Fullwidth NFKC** is not in L9/L10 at all (my probe tests it and it passes; a regression removing NFKC would not flip a D3 case).

These are secondary; the blocking issue is §5.

---

## 5. Adversarial probes

Scripts: `checker-round4/scripts/probe_round4.py` (153 probes) + `probe_whitespace.py` · raw: `checker-round4/logs/probes-round4.json`, `probes-round4-whitespace.json`.
Real MCP over stdio, throwaway `web3/` seeded from the repo contract, clock pinned to `2026-12-01T12:00:00+00:00`.
Each probe compares the exact new JSONL record, not a substring.

### 5.1 What is now closed

| Probe group | Variants | Result |
|:--|:--|:--|
| Round-3 clean + formatting (13) | 64-hex/0x/0X/base58/mnemonics, ZWSP/BOM, key=, base58+ZWSP, mnemonic dot/quote, fullwidth, RTL, soft hyphen, ZWJ, `0\u200bx`, underscore/hyphen, hex+g/Thai/Cyrillic | all `secret_refused`, no echo, no write |
| L10 wrappers | `key=`, `solana-key:`, `()`, `.`, `:`, `0x`, `_`, `-`, VS16, combining, spaced JSON array | all `secret_refused` |
| New base58 insertions | `zz` prefix/suffix; `z`/`zz`/`zzz`/`a`/`5`/`0`/`O`/`I`/`l` in the middle; **`z` inserted at all 89 positions** | **all `secret_refused`** |
| Length limits | note 400/500 with key → secret_refused; note 501 → note_too_long; subject 201 → subject_too_long | correct |
| Controls | Thai / emoji subject, Thai note | accepted and logged as UTF-8 |

The round-3 base58-wrapper and hex-insertion findings are **fixed**.

### 5.2 What still leaks — **whitespace splits the key**

`_secret_like()` does `for token in re.split(r"\s+", visible)` and scans each token. Any whitespace inserted into a key therefore splits it into two tokens, each too short to match. `_visible_text` removes C (newline/tab) so those are caught, but it does **not** remove Zs/Zl/Zp — space, NBSP, thin space, U+2028 etc. remain and trigger the split.

| Probe (subject) | Response | Echoed? | Persisted? |
|:--|:--|:--:|:--:|
| base58 clean | `secret_refused` | no | no |
| base58 with **space** at 44 | `status ok` | **YES** | **YES** |
| base58 with **NBSP** U+00A0 | `status ok` | **YES** | **YES** |
| base58 with **thin space** U+2009 | `status ok` | **YES** | **YES** |
| base58 with **line separator** U+2028 | `status ok` | **YES** | **YES** (log bytes contain it) |
| base58 with newline / tab | `secret_refused` | no | no |
| hex clean | `secret_refused` | no | no |
| **hex with space** at 32 | `status ok` | **YES** | **YES** |
| **hex with NBSP** U+00A0 | `status ok` | **YES** | **YES** |
| hex with newline / tab | `secret_refused` | no | no |

The whitespace probe covered 10 Unicode whitespace types × 2 encodings = **20 leaks**:
space, NBSP, OGHAM SPACE MARK, EN QUAD, EM SPACE, FIGURE SPACE, THIN SPACE, HAIR SPACE, LINE SEPARATOR, PARAGRAPH SEPARATOR. Newline/tab are caught only because they are category C and are stripped; all other whitespace splits the token.

**Artifact proof:** `checker-round4/bypass-proof/` keeps the responses and the resulting log:

```bash
python bus/evidence/2026-11-30/d3-web3/checker-round4/scripts/bypass_proof_round4.py
```

```
base58_clean              → secret_refused
base58_space              → logged (+203 B)
base58_nbsp               → logged (+204 B)
base58_thin_space         → logged (+205 B)
base58_line_sep           → logged (+205 B)
base58_newline_control    → secret_refused
hex_clean                 → secret_refused
hex_space                 → logged (+180 B)
hex_nbsp                  → logged (+181 B)
hex_newline_control       → secret_refused

log_bytes=1178  log_sha256=3eb5195025df5582526e24c3201f18bf0b7ee56ff27f12677a093ac3f286e2ca
```

`checker-round4/bypass-proof/reviews.jsonl` contains `2AXD…ij wfYm…P2` (space), the same with NBSP/thin/U+2028, and `abab…ab abab…ab` (hex). Joining the two halves reconstructs the key.

### 5.3 On the “space split is not one key” limitation

The maker proposes that a key cut into two whitespace tokens should not be caught. **I do not accept that limitation**, for four reasons:

1. D1 §4.1 and `web3/README.md` have **no whitespace exception**: a key or seed phrase is never stored.
2. Hex keys are routinely displayed in space-separated groups (4/8 chars); a user pasting that format leaks the full key.
3. NBSP, thin space, U+2028, etc. are **invisible formatting**, the same class as ZWSP that was fixed in round 2. Calling them “two tokens” re-opens that bypass.
4. Both halves are in the log; an attacker joins them trivially.

If the maker wants to keep the token-level scan for false-positive control, add a **second global pass**: reduce the whole `visible` string (or adjacent token joins) to hex / base58 and scan. For example:

- hex: `hex_all = re.sub(r"[^0-9a-fA-F]", "", visible)` → `len(hex_all) >= 64` (whitespace and punctuation are removed);
- base58: `b58_all = re.sub(r"[^1-9A-HJ-NP-Za-km-z]", "", visible)` → sliding window over `b58_all` (whitespace is removed; labels still reduce to the key run);
- or join adjacent tokens (up to 2–3) and test the concatenation.

The fail-closed false-positive risk (a normal sentence containing 64 hex chars) is acceptable under D1 §4.1; if the maker wants to reduce it, require the joined candidate to be 64–100 base58 / ≥64 hex and decode to exactly 64 bytes.

### 5.4 A false positive worth noting (not blocking)

A plain 200-character base58-like subject (`"x" * 200`) is refused as `secret_refused` because some 64–100-char windows decode to 64 bytes. That is fail-closed and not a leak, but it means a long base58-looking subject is rejected even when it is not a key. If the maker cares, require a plausible decoded length/leading byte or cap the window set; not a D3 failure.

---

## 6. Finding F1-residual-3 — **BLOCKING**

**Where:** `axis_mcp/departments/web3_mcp.py` → `_secret_like()`, the per-token loop.

```python
for token in re.split(r"\s+", visible):
    ...
    hex_run = re.sub(r"[^0-9a-fA-F]", "", token)
    if len(hex_run) >= 64:
        return True
    b58_run = re.sub(r"[^1-9A-HJ-NP-Za-km-z]", "", token)
    ...
```

The reduction is correct **within a token**, but the tokenization discards the relationship between adjacent tokens. Any whitespace that survives `_visible_text` (all Zs/Zl/Zp: space, NBSP, thin space, U+2028, …) splits a key into two fragments; neither fragment is 64 hex / 80–100 base58, so both are stored.

**Why this is a D3 failure**

- D1 §4.1: *“ห้ามรับ/เก็บ private key, seed phrase, mnemonic … และไม่บันทึกค่า”*. A key with a space is still the key; the log stores it in two recoverable pieces.
- `web3/README.md`: *“a key or seed phrase is never echoed and never written to `reviews.jsonl`.”* The 20 probes falsify it.
- L10 covers single-token wrappers/insertions; there is **no case for whitespace-separated keys**, so 52/52 is green on an incomplete input set.

**Required fix (maker’s job — I did not modify source)**

1. Add the global pass in §5.3 (whole-string reduction or adjacent-token joins) for hex and base58.
2. Add D3 case `L11` covering base58 and hex split by space, NBSP, thin space, U+2028 (→ `secret_refused`, no echo, log byte-identical), plus a mutation that removes the global pass → L11 fails.
3. Add cases for the secondary gaps: `requires_human_review` on `web3_review_log`, `subject_too_long`, and a fullwidth/NFKC variant (Q1/Q2/Q7 show no current coverage).
4. Re-run 52+N and the mutation set; update `sha256.txt`/`eval.json`; the checker re-signs only after replay.

---

## 7. Regression

```bash
python -m pytest tests/test_web3_mcp.py -q --no-cov
# 29 passed in 1.22s — exit 0

python -m pytest tests/ central_bus/tests/ --tb=short -q
# 1737 passed, 1 skipped, 3 deselected, 123 warnings in 118.31s — exit 0
```

Thai/emoji controls in the live MCP: Thai subject, emoji subject, Thai note → `status ok`, logged as UTF-8. ✅

---

## 8. What I could **not** verify

| Item | Status / why |
|:--|:--|
| Completeness of secret detection | I found 20 whitespace-split leaks; I cannot prove there is no other encoding (base64, split fields, …). The README’s absolute claim is already falsified. |
| Real MCP host / production `web3/` dir | Tests used the documented `SOLOCORP_WEB3_DIR`/`SOLOCORP_WEB3_NOW` knobs and a temp contract; host-specific paths/permissions were not exercised. |
| Network isolation at runtime | Not exercised; proved statically that the module imports no network client and contains no RPC/key/signing calls (AST + grep). |
| Symlink TOCTOU race | Not tested (concurrent swap between `resolve()` and `open()`); low practical risk, but untested. |

“ตรวจไม่ได้ = ไม่ผ่าน” applies where these are part of the D3 claim; they are not counted as PASS.

---

## 9. Reproduction

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.

# 1) replay + write discipline
git status --porcelain > /tmp/before.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/before.sha
python scripts/d3_web3_eval.py                                  # exit 0, 52/52
git status --porcelain > /tmp/after.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/after.sha
diff /tmp/before.status /tmp/after.status && diff /tmp/before.sha /tmp/after.sha

# 2) provenance
git merge-base --is-ancestor 256995d HEAD; echo $?             # 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt         # 9/9 OK
git show 256995d:axis_mcp/departments/web3_mcp.py | sha256sum   # 7e6631b7…

# 3) verify + mutation
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json   # PASS
python scripts/d3_web3_eval.py --mutate                          # exit 1 (refusal)
python scripts/d3_web3_eval.py --mutate --force                  # 11/11 ok, restored=True
# restore the maker file if UTC date is still 2026-11-30

# 4) adversarial proofs
python bus/evidence/2026-11-30/d3-web3/checker-round4/scripts/probe_round4.py
python bus/evidence/2026-11-30/d3-web3/checker-round4/scripts/probe_whitespace.py
python bus/evidence/2026-11-30/d3-web3/checker-round4/scripts/own_mutations_round4.py
python bus/evidence/2026-11-30/d3-web3/checker-round4/scripts/bypass_proof_round4.py
python -m pytest tests/test_web3_mcp.py -q --no-cov
python -m pytest tests/ central_bus/tests/ --tb=short -q
```

Artifacts: `checker-round4/logs/` (replay, verify, mutation, probes, own-mutations, bypass, full-suite, snapshots) and
`checker-round4/bypass-proof/` (response + exact log bytes + sha256).
`bus/evidence/` is gitignored (`.gitignore:173`); the maker’s committed evidence was force-added. These checker artifacts
exist on disk; force-add only if they must land in git.

---

## 10. Verdict

**NEEDS WORK.** The round-4 replay/provenance/mutation/regression claims are **reproduced**, and the round-3 base58-wrapper
and hex-insertion holes are **closed** — the 88-position insertion sweep and every L10 wrapper are clean. But the
token-level scan splits on whitespace, so a key with a space, NBSP, thin space or U+2028 is echoed and persisted in two
halves. The same key is recoverable by joining them; the hard stop and the README claim are still not met.

**No signature was added.** §9 of `docs/certification/D3-web3-2026-11-30.md` remains `_(pending)_`.
Re-submit after the global whitespace pass + L11 + mutation; I will re-run this exact check and sign only if the new
artefacts pass.
