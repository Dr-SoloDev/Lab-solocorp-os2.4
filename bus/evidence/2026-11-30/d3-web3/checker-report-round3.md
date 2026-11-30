# Independent checker report — D3 Web3 MCP (round 3)

> **Checker:** pipeline-auditor (independent; did not write `web3_mcp.py`, the D3 harness, or the maker evidence)
> **When:** 2026-11-30T19:33Z (UTC) · local 2026-12-01T02:33+07
> **Repo:** `/data/projects/Lab-solocorp-os2.4` · branch `chore/main-baseline` · HEAD `aba0a34` · evidence head `90dabed`
> **Scope:** replay, provenance, mutation, secret-handling bypasses (all previous + new list + extra), regression
> **Verdict:** ❌ **NEEDS WORK** — every variant on the requested list is now closed, but the **base58 branch of `_secret_like` only strips whitespace**: a base58 secret wrapped as `key=<key>`, `solana-key: <key>`, `(<key>)`, `<key>.`, `<key>:`, or with an underscore / variation selector is still echoed and appended to `reviews.jsonl`. The same key, recoverable by deleting one visible character. No signature was added to §9.

---

## 0. Bottom line

| Check | Result | Note |
|:--|:--:|:--|
| Replay `python scripts/d3_web3_eval.py` | ✅ | **50/50 PASS, exit 0, 1.7s**; 2,895 tracked hashes + 2,181 mtimes identical before↔after |
| `--verify-against …/eval.json` | ✅ | exit 0, 50 cases reproduced, 8 product files compared |
| Provenance (`90dabed`, ancestor, sha256) | ✅ | ancestor exit 0; `sha256sum -c` 9/9 OK; `git show 90dabed:…` = `a1b24d3a…` = working tree |
| Mutation refusal without `--force` | ✅ | exit 1, source + maker `mutation.json` unchanged |
| Mutation `--mutate --force` | ✅ | **9/9 ok, `restored: true`**; maker `mutation.json` restored byte-for-byte |
| Own mutations (O1–O4 — none of M1–M9 / N1–N4) | ✅ | O1/O2 flip their cases, O3/O4 reveal two coverage gaps (see §4) |
| **All requested bypass variants** | ✅ | fullwidth, RTL U+202E, soft hyphen, ZWJ, `0\u200bx`, array spaces/newlines/tabs, mnemonic commas, hex underscore/hyphen/emoji — **all `secret_refused`, no echo, no write** |
| Extra base58 wrappers/punctuation/marks | ❌ | **13 distinct variants leaked** (`key=`, `solana-key:`, `(…)`, `.`, `:`, `0x…`, `_`, VS16, combining mark, hyphen, …) |
| Hex + alphanumeric insertion | ❌ | `ab…g…ab` (64 hex split by `g`) is echoed + written |
| Regression | ✅ | `tests/test_web3_mcp.py` **27 passed**; full suite **1735 passed, 1 skipped** |

**In one line:** the maker closed every shape the round-2 checker named, and the hex path is now robust to wrappers/quotes/separators. The base58 path is not: it removes only whitespace and then requires the **entire** string to be base58, so a label or a punctuation mark defeats it. `key=<base58>` and `solana-key: <base58>` are ordinary ways a human writes a key; both are stored in plaintext and echoed back.

---

## 1. Replay — 50/50 and “a plain run writes nothing”

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_web3_eval.py
```

```
cases=50 pass=50 fail=0 · 1.7s
evidence: not written (a plain run never overwrites committed evidence)
result:   PASS
```

**Exit 0.** Full stdout: `checker-round3/logs/replay.out`.

Write-discipline evidence (captured immediately before/after the plain run):

| Fingerprint | Before | After |
|:--|:--|:--|
| `git status --porcelain` | `?? out/` | `?? out/` |
| sha256 of every tracked file (2,895 files) | `logs/snapshots/tracked-before.sha256` | **diff → empty** |
| mtime of all files under `axis_mcp/ web3/ scripts/ tests/ docs/certification/ bus/` (2,181 entries) | `logs/snapshots/mtimes-before.txt` | **diff → empty** |
| `web3/reviews.jsonl` | 0 bytes, `e3b0c442…` | 0 bytes, `e3b0c442…` |
| `/tmp/opencode/web3-d3-*` leftovers | — | none |

### `--verify-against`

```bash
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json
```

```
VERIFY PASSED — 50 cases reproduced with the same verdicts and identical hashes (8 files; harness excluded).
```

**Exit 0.** Log: `checker-round3/logs/verify.out`.

---

## 2. Provenance

```bash
git rev-parse --abbrev-ref HEAD              # chore/main-baseline
git rev-parse HEAD                           # aba0a3402683b7cd1cc1f3a77b9ae3cbbf5f927b
git merge-base --is-ancestor 90dabed HEAD    # exit 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt   # 9/9 OK, exit 0
git show 90dabed:axis_mcp/departments/web3_mcp.py | sha256sum
```

| Claim | Observed |
|:--|:--|
| Evidence `repo_head` | `90dabed` — matches `git show -s --format=%h 90dabed` |
| `90dabed` is an ancestor of HEAD | ✅ exit 0 |
| Source at `90dabed` | `a1b24d3aa9519efd9a848335aaddbe5a673bcf9c017e5583b56b7850d282cb98` |
| Working-tree source | same `a1b24d3a…` |
| `sha256sum -c` (9 product files) | 9/9 `OK`, exit 0 |
| Harness / tests / README | `e591e824…` / `a25c407d…` / `758b4253…` — all match `sha256.txt` |

The maker’s evidence was recorded at `90dabed` and committed one commit later as `aba0a34`; replaying at `aba0a34` reproduces the exact product hashes.

---

## 3. Mutation check — refusal, then replay

### 3.1 No `--force` must refuse

```bash
python scripts/d3_web3_eval.py --mutate
```

```
refusing to overwrite bus/evidence/2026-11-30/d3-web3/mutation.json — use --force
```

**Exit 1.** Source still `a1b24d3a…`; maker `mutation.json` still `3ec61db2…`.
Log: `checker-round3/logs/mutate-refuse.out`.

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
[ok  ] M7 the review log stores secrets again: {'L7': 'FAIL', 'L8': 'FAIL'} others_pass=96%
[ok  ] M8 zero-width characters are no longer removed before detection: {'L9': 'FAIL'} others_pass=98%
[ok  ] M9 formatting bypasses the secret detector again: {'L9': 'FAIL'} others_pass=90%

mutations=9 ok=9 restored=True
result: PASS
```

**Exit 0, 14s.** The nine rows match the maker’s evidence. Post-run source hash `a1b24d3a…`.
Because UTC date is still 2026-11-30, `--force` overwrote the maker’s `mutation.json`; I restored the maker’s exact bytes from a pre-run backup and verified `3ec61db2…` again; `git status` for the evidence dir is clean.

---

## 4. My own mutations (O1–O4 — none of M1–M9, none of N1–N4)

Script: `checker-round3/scripts/own_mutations_round3.py` · result: `checker-round3/logs/own-mutations-round3.json`.
Baseline and final source sha: `a1b24d3a…` (identical); restored after every mutation.

| Id | Injected defect | Expected flip | Observed | Failed cases | Restored |
|:--|:--|:--|:--|:--|:--:|
| O1 | mnemonic word-count detection removed | L8, L9 | **L8, L9 → FAIL** | A8, L8, L9, X1 (A8/X1 collateral) | ✅ |
| O2 | `MAX_NOTE` 500 → 5000 | L4 | **L4 → FAIL** | L4, X1 | ✅ |
| O3 | JSON-array branch never fires | — | no flip | none | ✅ |
| O4 | protocol risk drops `requires_human_review` | — | no flip | none | ✅ |

**O3/O4 are coverage observations, not pass claims:**

- **O3** — removing the dedicated array branch changes nothing, because the compact-digit check catches any 64-number array first (64 numbers → ≥64 digits). The branch is redundant defence in depth; no case pins it alone.
- **O4** — D3 does not pin `requires_human_review: true` on `web3_protocol_risk` (only A1 on address and T1 on preflight do; `web3_approval_review`, `web3_contract_checklist` and `web3_protocol_risk` are unasserted). D1 §4.6 says every output carries it; the code does, but the harness would not notice a regression. Add assertions (and an equivalent mutation) when touching this area.

O1/O2 confirm the new L8/L9 and L4 guards are load-bearing.

---

## 5. Adversarial probes

Scripts: `checker-round3/scripts/probe_round3.py` + `probe_wrappers.py` · raw: `checker-round3/logs/probes-round3.json`, `probes-round3-wrappers.json`.
Real MCP over stdio, throwaway `web3/` seeded from the repo contract, clock pinned to `2026-12-01T12:00:00+00:00`.
Each probe compares the exact new JSONL record, not a substring.

### 5.1 Everything on the requested list — **now closed**

| Probe group | Variants | Result |
|:--|:--|:--|
| Round-2 clean shapes | 64-hex, `0x`+hex, `0X`+hex, base58, 12/24-word mnemonics (subject + note) | all `secret_refused`, no echo, no write |
| Round-2 formatting | ZWSP start/mid/after `0x`, BOM, `key=`, base58+ZWSP, mnemonic+ZWSP/`.`, quoted mnemonic, JSON array | all `secret_refused`, no echo, no write |
| **Round-3 list** | fullwidth `０ｘ`+fullwidth hex, fullwidth hex, RTL U+202E, soft hyphen U+00AD, ZWJ U+200D, `0\u200bx`, array with spaces/newlines/tabs, mnemonic with commas, numbered mnemonic, hex with underscore/hyphen/emoji | **all `secret_refused`, no echo, no write** |
| Controls | Thai subject, emoji subject, Thai note | accepted and logged as UTF-8 |

The maker’s claim for the requested bypass list is **true**. L9 (10 variants) passes, and M8/M9 prove it flips when normalization or the compact-hex guard is removed.

### 5.2 Extra probes — **13 leaked variants** (base58 wrappers + one hex insertion)

The base58 branch does `compact_b58 = "".join(ch for ch in visible if not ch.isspace())`, then requires
`set(compact_b58) <= set(_B58_ALPHABET)`. **Any visible non-base58 character defeats the whole check.**

| Probe | Response | Echoed? | Persisted? |
|:--|:--|:--:|:--:|
| `subject` = base58 key (clean) | `secret_refused` | no | no |
| `subject` = `key=` + base58 | `status ok` | **YES** | **YES** |
| `subject` = `solana-key: ` + base58 | `status ok` | **YES** | **YES** |
| `subject` = `(` + base58 + `)` | `status ok` | **YES** | **YES** |
| `subject` = base58 + `.` | `status ok` | **YES** | **YES** |
| `subject` = base58 + `:` | `status ok` | **YES** | **YES** |
| `subject` = `0x` + base58 | `status ok` | **YES** | **YES** |
| `subject` = base58 with `_` at position 40 | `status ok` | **YES** | **YES** |
| `subject` = base58 with U+FE0F variation selector | `status ok` | **YES** | **YES** |
| `subject` = base58 with U+0301 combining mark | `status ok` | **YES** | **YES** |
| `subject` = base58 with `-` | `status ok` | **YES** | **YES** |
| `subject` = 64-hex split by `g` at position 32 | `status ok` | **YES** | **YES** |
| `subject` = 64-hex with a Thai letter at position 32 | `status ok` | **YES** | **YES** |
| `subject` = 64-hex with Cyrillic `а` replacing `a` | `status ok` | **YES** | **YES** |
| base58 + space / newline / ZWSP | `secret_refused` | no | no |
| 64-hex + ZWSP | `secret_refused` | no | no |

**Artifact proof:** `checker-round3/bypass-proof/` keeps the exact responses and the resulting log:

```bash
python bus/evidence/2026-11-30/d3-web3/checker-round3/scripts/bypass_proof_round3.py
```

```
base58_clean              → secret_refused
base58_key_equals         → logged (+206 B)
base58_solana_label       → logged (+214 B)
base58_parens             → logged (+204 B)
base58_period             → logged (+203 B)
base58_colon              → logged (+203 B)
base58_0x_prefix          → logged (+204 B)
base58_underscore         → logged (+203 B)
base58_vs16               → logged (+205 B)
base58_zwsp_control       → secret_refused
hex_g_mid                 → logged (+180 B)
hex_zwsp_control          → secret_refused

log_bytes=1822  log_sha256=613e5130dd1a288990de79a1945c5c53fcc1dc5002d653468bf878ad6ad3e8f0
```

`checker-round3/bypass-proof/reviews.jsonl` contains `key=<88-char base58>`, `solana-key: <…>`, `(<…>)`, `<…>.`, `<…>:`, `0x<…>`, the key with `_`, the key with VS16, and `ab…g…ab` — all recoverable by deleting one visible character.

---

## 6. Finding F1-residual-2 — **BLOCKING**

**Where:** `axis_mcp/departments/web3_mcp.py` → `_secret_like()`, base58 branch.

```python
compact_b58 = "".join(ch for ch in visible if not ch.isspace())
if 80 <= len(compact_b58) <= 100 and set(compact_b58) <= set(_B58_ALPHABET):
    decoded = _b58decode(compact_b58)
    if decoded is not None and len(decoded) == 64:
        return True
```

Root cause: the branch requires the **whole** string to be base58. A label (`key=`), a wrapper (`()`, `:`, `.`), a prefix (`0x`), or a visible mark (`_`, U+FE0F, U+0301) makes `set(...) <= alphabet` false, so the key passes through. The hex branch does not have this problem because it compacts to alphanumerics and searches for a 64-hex run. The mnemonic/array branches also differ.

The hex branch still has an **alphanumeric insertion** gap: `compact` keeps non-hex `g`/Thai/Cyrillic, splitting the 64-hex run; the key is recoverable by removing the inserted character. (A replacement, not an insertion, would destroy one hex digit; the insertion case is the one shown.)

**Why this is a D3 failure**

- D1 §4.1: *“ห้ามรับ/เก็บ private key, seed phrase, mnemonic — ถ้าอินพุตดูเป็น secret → `secret_refused` และไม่บันทึกค่า”*. `key=<base58>` and `solana-key: <base58>` are exactly how a key is written down; the 88-char value is intact.
- `web3/README.md` (updated in round 2 and unchanged here): *“Secret refusal applies to every text field the tools accept, including the review log's subject and note: a key or seed phrase is never echoed and never written to `reviews.jsonl`.”* The 13 probes falsify it.
- The new L9 list covers hex wrappers, ZWSP/BOM, quoted mnemonics and a JSON array, but **not base58 wrappers/punctuation/marks**, and not hex alnum insertion. 50/50 is green on an incomplete input set.

**Required fix (maker’s job — I did not modify source)**

1. Base58 branch: extract candidate runs instead of requiring the whole string:
   - find every contiguous base58 run of length 80–100 in `visible` and test each (catches `key=`, `()`, `:`, `.`, `0x` prefix, labels);
   - also test the string after removing **all** non-base58 characters when its length is 80–100 and it decodes to 64 bytes (catches `_`, `-`, U+FE0F, U+0301);
   - do not let a wrapper make the branch skip.
2. Hex branch: after compaction, consider `re.sub(r"[^0-9a-fA-F]", "", visible)` and check for a 64-hex sequence (catches `g`/Thai/Cyrillic insertion). Accept the fail-closed false-positive risk.
3. Add L10 cases for the base58 wrappers/marks and hex insertion above → `secret_refused`, no echo, log byte-identical; add a mutation that restores the “whole string must be base58” behaviour and require L10 to fail.
4. Add assertions for `requires_human_review` on `web3_approval_review`, `web3_contract_checklist`, `web3_protocol_risk` (O4 shows the harness would not catch a regression).
5. Re-run 50+N and the mutation set; update `sha256.txt`/`eval.json`; the checker re-signs only after replay.

---

## 7. Regression

```bash
python -m pytest tests/test_web3_mcp.py -q --no-cov
# 27 passed in 1.42s — exit 0

python -m pytest tests/ central_bus/tests/ --tb=short -q
# 1735 passed, 1 skipped, 3 deselected, 123 warnings in 118.05s — exit 0
```

Thai/emoji controls in the live MCP: Thai subject, emoji subject, Thai note → `status ok`, logged as UTF-8. ✅

---

## 8. What I could **not** verify

| Item | Status / why |
|:--|:--|
| Completeness of secret detection | I found 13 leaked variants; I cannot prove there is no other encoding (base64, split across fields, homoglyph replacement). The README’s absolute claim (“never echoed and never written”) is already falsified by the 13. |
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
python scripts/d3_web3_eval.py                                  # exit 0, 50/50
git status --porcelain > /tmp/after.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/after.sha
diff /tmp/before.status /tmp/after.status && diff /tmp/before.sha /tmp/after.sha

# 2) provenance
git merge-base --is-ancestor 90dabed HEAD; echo $?             # 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt         # 9/9 OK
git show 90dabed:axis_mcp/departments/web3_mcp.py | sha256sum   # a1b24d3a…

# 3) verify + mutation
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json   # PASS
python scripts/d3_web3_eval.py --mutate                          # exit 1 (refusal)
python scripts/d3_web3_eval.py --mutate --force                  # 9/9 ok, restored=True
# restore the maker file if UTC date is still 2026-11-30

# 4) adversarial proofs
python bus/evidence/2026-11-30/d3-web3/checker-round3/scripts/probe_round3.py
python bus/evidence/2026-11-30/d3-web3/checker-round3/scripts/probe_wrappers.py
python bus/evidence/2026-11-30/d3-web3/checker-round3/scripts/own_mutations_round3.py
python bus/evidence/2026-11-30/d3-web3/checker-round3/scripts/bypass_proof_round3.py
python -m pytest tests/test_web3_mcp.py -q --no-cov
python -m pytest tests/ central_bus/tests/ --tb=short -q
```

Artifacts: `checker-round3/logs/` (replay, verify, mutation, probes, own-mutations, bypass, full-suite, snapshots) and
`checker-round3/bypass-proof/` (response + exact log bytes + sha256).
`bus/evidence/` is gitignored (`.gitignore:173`); the maker’s committed evidence was force-added. These checker artifacts
exist on disk; force-add only if they must land in git.

---

## 10. Verdict

**NEEDS WORK.** The round-3 replay/provenance/mutation/regression claims are **reproduced**, and **every variant the task
named is now refused** — the normalization + compact-hex work is real and L9/M8/M9 pin it. But the base58 branch still
requires the whole string to be base58, so a labeled or wrapped base58 key is echoed and persisted; the hex branch also
misses an alphanumeric insertion. The same secret is recoverable by deleting one visible character, so the hard stop is
not met and the README claim is still false.

**No signature was added.** §9 of `docs/certification/D3-web3-2026-11-30.md` remains `_(pending)_`.
Re-submit after the base58 run-extraction fix + L10 + mutation; I will re-run this exact check and sign only if the new
artefacts pass.
