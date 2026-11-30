# Independent checker report — D3 Web3 MCP (round 2)

> **Checker:** pipeline-auditor (independent; did not write `web3_mcp.py`, the D3 harness, or the maker evidence)
> **When:** 2026-11-30T19:19Z (UTC) · local 2026-12-01T02:19+07
> **Repo:** `/data/projects/Lab-solocorp-os2.4` · branch `chore/main-baseline` · HEAD `99a128d` · evidence head `2908888`
> **Scope:** replay, provenance, mutation, secret-handling bypasses, regression
> **Verdict:** ❌ **NEEDS WORK** — F1 is only partially closed: the exact shapes in L7/L8 are refused, but the same key with a trivial formatting variant (`0X` prefix, zero-width character, BOM, `key=` prefix) is still echoed and appended to `reviews.jsonl`. No signature was added to §9.

---

## 0. Bottom line

| Check | Result | Note |
|:--|:--:|:--|
| Replay `python scripts/d3_web3_eval.py` | ✅ | **49/49 PASS, exit 0, 1.7s**; 2,874 tracked hashes + 2,160 mtimes identical before↔after |
| `--verify-against …/eval.json` | ✅ | exit 0, 49 cases reproduced, 8 product files compared |
| Provenance (`2908888`, ancestor, sha256) | ✅ | ancestor exit 0; `sha256sum -c` 9/9 OK; `git show 2908888:…` = `d2d0ec…` = working tree |
| Mutation refusal without `--force` | ✅ | exit 1, source + maker `mutation.json` unchanged |
| Mutation `--mutate --force` | ✅ | **8/8 ok, `restored: true`**; maker `mutation.json` restored byte-for-byte |
| Own mutations (N1–N4, none of M1–M8) | ✅ | 4/4 flipped their designated cases, source restored after each |
| Secret handling — clean shapes | ✅ | 64-hex, `0x`+hex, base58 64-byte, 12/24-word mnemonics → `secret_refused`, no echo, log unchanged |
| Secret handling — formatting variants | ❌ | **11/11 trivial variants persisted and echoed** (0X, ZWSP, BOM, `key=`, quoted mnemonic, JSON array, …) |
| Regression | ✅ | `tests/test_web3_mcp.py` **26 passed**; full suite **1734 passed, 1 skipped** |

**One line:** the maker fixed the exact strings the round-1 checker used (and the new L7/L8/M7/M8 pin them), but the guard is still an exact-shape match on the raw string. A user pasting `0Xabab…`, `abab…` with a zero-width space, or `key=abab…` gets the key echoed back and written to `reviews.jsonl`. `web3/README.md` now claims “a key or seed phrase is never echoed and never written to `reviews.jsonl`” — that claim is false for these variants.

---

## 1. Replay — 49/49 and “a plain run writes nothing”

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_web3_eval.py
```

```
cases=49 pass=49 fail=0 · 1.7s
evidence: not written (a plain run never overwrites committed evidence)
result:   PASS
```

**Exit 0.** Full stdout: `checker-round2/logs/replay.out`.

Write-discipline evidence (captured immediately before/after the plain run):

| Fingerprint | Before | After |
|:--|:--|:--|
| `git status --porcelain` | `?? out/` | `?? out/` |
| sha256 of every tracked file (2,874 files) | `logs/snapshots/tracked-before.sha256` | **diff → empty** |
| mtime of all files under `axis_mcp/ web3/ scripts/ tests/ docs/certification/ bus/` (2,160 entries) | `logs/snapshots/mtimes-before.txt` | **diff → empty** |
| `web3/reviews.jsonl` | 0 bytes, `e3b0c442…` | 0 bytes, `e3b0c442…` |
| `/tmp/opencode/web3-d3-*` leftovers | — | none |

### `--verify-against`

```bash
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json
```

```
VERIFY PASSED — 49 cases reproduced with the same verdicts and identical hashes (8 files; harness excluded).
```

**Exit 0.** Log: `checker-round2/logs/verify.out`. The harness hash is pinned separately by `sha256.txt` (below), so the exclusion is compensated.

---

## 2. Provenance

```bash
git rev-parse --abbrev-ref HEAD              # chore/main-baseline
git rev-parse HEAD                           # 99a128db86e2afe0236d1ceb0d79028cfa62ee92
git merge-base --is-ancestor 2908888 HEAD    # exit 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt   # 9/9 OK, exit 0
git show 2908888:axis_mcp/departments/web3_mcp.py | sha256sum
```

| Claim | Observed |
|:--|:--|
| Evidence `repo_head` | `2908888` — matches `git show -s --format=%h 2908888` |
| `2908888` is an ancestor of HEAD | ✅ exit 0 |
| Source at `2908888` | `d2d0ec03cda0eb9935e52b256412f21e6716e59b11d03b1831901ff08f2858bf` |
| Working-tree source | same `d2d0ec…` |
| `sha256sum -c` (9 product files) | 9/9 `OK`, exit 0 |
| Diff `49b5b17..99a128d` | source + harness + tests + evidence + my round-1 report; no untracked source edit |

The maker’s evidence was recorded at `2908888` and committed one commit later as `99a128d`; replaying at `99a128d` reproduces the exact product hashes.

---

## 3. Mutation check — refusal, then replay

### 3.1 No `--force` must refuse

```bash
python scripts/d3_web3_eval.py --mutate
```

```
refusing to overwrite bus/evidence/2026-11-30/d3-web3/mutation.json — use --force
```

**Exit 1.** Source still `d2d0ec…`; maker `mutation.json` still `8d65cfa1…`.
Log: `checker-round2/logs/mutate-refuse.out`.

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
[ok  ] M7 the review log stores secrets again: {'L7': 'FAIL', 'L8': 'FAIL'} others_pass=98%
[ok  ] M8 the detector forgets 0x-prefixed keys: {'L7': 'FAIL', 'L8': 'FAIL'} others_pass=98%

mutations=8 ok=8 restored=True
result: PASS
```

**Exit 0, 14s.** The eight rows match the maker’s evidence. Post-run source hash `d2d0ec…`.
Because UTC date is still 2026-11-30, `--force` overwrote the maker’s `mutation.json`; I restored the maker’s exact bytes from a pre-run backup and verified `8d65cfa1…` again; `git status` for the evidence dir is clean.

---

## 4. My own mutations (N1–N4 — none of M1–M8, none of round-1 M7–M10)

Script: `checker-round2/scripts/own_mutations_round2.py` (backup → unique-anchor replace → `--json-only` → byte restore → sha check).
Result JSON: `checker-round2/logs/own-mutations-round2.json`. Baseline and final source sha: `d2d0ec…` (identical).

| Id | Injected defect | Expected flip | Observed | Other cases PASS | Restored |
|:--|:--|:--|:--|:--:|:--:|
| N1 | log checks `subject` but not `note` | L8 | L8 → **FAIL** | 98% | ✅ |
| N2 | detector forgets base58 64-byte keys | L7 | L7 → **FAIL** | 98% | ✅ |
| N3 | preflight drops `requires_human_review` | T1 | T1 → **FAIL** | 100% | ✅ |
| N4 | duplicate protocols accepted | R5 | R5 → **FAIL** | 100% | ✅ |

This independently confirms L7/L8 are load-bearing per field, and that T1/R5 are real coverage (not decoration).

---

## 5. Adversarial probes — the original hole and its formatting variants

Script: `checker-round2/scripts/probe_round2.py` · raw: `checker-round2/logs/probes-round2.json`.
Real MCP over stdio, throwaway `web3/` seeded from the repo contract, clock pinned to `2026-12-01T12:00:00+00:00`.
Each probe compares the exact new JSONL record, not a substring.

### 5.1 The original F1 shapes — now closed

| Probe | Result |
|:--|:--|
| `subject` 64-hex | `secret_refused`, no echo, no write |
| `subject` 64-hex uppercase | `secret_refused`, no echo, no write |
| `subject` `0x`+64-hex | `secret_refused`, no echo, no write |
| `subject` `0x`+64-hex uppercase | `secret_refused`, no echo, no write |
| `subject` base58 64-byte | `secret_refused`, no echo, no write |
| `subject` 12-word / 24-word mnemonic | `secret_refused`, no echo, no write |
| `note` 64-hex / `0x`+hex / base58 / 24-word | `secret_refused`, no echo, no write |
| `subject` with leading/trailing spaces | `secret_refused` (strip) |
| `decision` = 64-hex | `invalid_decision`, no echo, no write |

**11/11 clean shapes + the leading-space variant = 12 refused; `decision` = 64-hex → `invalid_decision`, no echo/write. All safe.** The maker’s L7/L8 claim is true for these exact forms.

### 5.2 Formatting variants — still leaked (11)

| Probe | Response | Echoed? | Persisted? |
|:--|:--|:--:|:--:|
| `subject` = `0X` + hex64 (same key, uppercase prefix) | `status ok` | **YES** | **YES** |
| `subject` = ZWSP + hex64 | `status ok` | **YES** | **YES** |
| `subject` = hex64 with ZWSP in the middle | `status ok` | **YES** | **YES** |
| `subject` = `0x` + hex64 with ZWSP after `0x` | `status ok` | **YES** | **YES** |
| `subject` = BOM + hex64 | `status ok` | **YES** | **YES** |
| `subject` = `key=` + hex64 | `status ok` | **YES** | **YES** |
| `subject` = base58 64-byte with ZWSP | `status ok` | **YES** | **YES** |
| `subject` = 24-word mnemonic joined by ZWSP | `status ok` | **YES** | **YES** |
| `subject` = 24-word mnemonic + trailing `.` | `status ok` | **YES** | **YES** |
| `note` = quoted 12-word mnemonic (`"abandon …"`) | `status ok` | **YES** | **YES** |
| `note` = JSON array of 64 integers (Solana keypair export) | `status ok` | **YES** | **YES** |

Controls (must be accepted): Thai subject, emoji subject, Thai note — all `status ok` and logged. ✅

**Artifact proof:** `checker-round2/bypass-proof/` contains the exact echoed response and the resulting log:

```bash
python bus/evidence/2026-11-30/d3-web3/checker-round2/scripts/bypass_proof.py
```

```
clean_0x_lower                → secret_refused
uppercase_0X_prefix           → logged (+181 B)
zero_width_mid                → logged (+182 B)
bom_prefix                    → logged (+182 B)
key_equals_prefix             → logged (+183 B)
mnemonic24_trailing_period    → logged (+307 B)
json_array_64_bytes           → logged (+298 B)

log_bytes=1333  log_sha256=0f9a1e16c0ecbaff79fd4ddb79f8445d3e504c4e5aaba496a4a8a61367d7ed67
```

`checker-round2/bypass-proof/reviews.jsonl` contains the literal `0Xabab…`, `﻿abab…` (BOM), `abab…` with ZWSP, `key=abab…`, `abandon … abandon.`, and `[0,1,…,63]` — all recoverable secrets.

---

## 6. Finding F1-residual — **BLOCKING**

**Where:** `axis_mcp/departments/web3_mcp.py` → `_secret_like()` and `web3_review_log()`.

The new guard is real:

```python
if _secret_like(subject) or _secret_like(note):
    raise Web3Error("secret_refused", ...)
```

but `_secret_like` matches the **raw** string:

```python
def _secret_like(text: str) -> bool:
    stripped = text.strip()
    if re.fullmatch(r"(?:0x)?[0-9a-fA-F]{64}", stripped): return True
    words = stripped.split()
    if len(words) in {12,15,18,21,24} and all(word.isalpha() for word in words): return True
    if 80 <= len(stripped) <= 100 and set(stripped) <= set(_B58_ALPHABET):
        ... decoded length 64 ...
    lowered = stripped.lower()
    return any(lowered.startswith(prefix) for prefix in ("private","privkey","seed","mnemonic","secret"))
```

Root causes of the bypasses:

1. **`0X` is not matched** — the regex only accepts lowercase `0x`; the prefix list does not include `0x`. `0X` + the same 64 hex digits is stored.
2. **Unicode format characters are not removed** — `str.strip()` does not remove U+200B (ZWSP), U+FEFF (BOM), or U+00AD (soft hyphen); they sit inside the value, so the hex regex and base58 length/alphabet checks fail. The hex digits remain intact and recoverable.
3. **Wrappers/quotes are not removed** — `key=` + hex and a quoted mnemonic (`"abandon …"`) fall outside the shape.
4. **Punctuation is not trimmed for mnemonics** — a trailing `.` makes `word.isalpha()` false.
5. **No Solana keypair-array format** — `[0,1,…,63]` (64 integers 0–255) is the standard `solana-keygen` export; it is not detected.

**Why this is a D3 failure, not a style issue**

- D1 §4.1: *“ห้ามรับ/เก็บ private key, seed phrase, mnemonic — ถ้าอินพุตดูเป็น secret → `secret_refused` และไม่บันทึกค่า”*. The 64 hex digits are the key; `0X`/ZWSP/BOM/`key=` are formatting, not a different value. The log stores the key in recoverable plaintext and the response echoes it.
- `web3/README.md` (updated in this round) now says: *“Secret refusal applies to every text field the tools accept, including the review log's subject and note: a key or seed phrase is never echoed and never written to `reviews.jsonl`.”* The probe falsifies that sentence.
- The new L7/L8 cases cover only the clean shapes; there is no case for `0X`, ZWSP, BOM, `key=`, quoted mnemonic, or JSON array. The mutation M7/M8 proves the guard for those clean shapes only. So 49/49 is green on an incomplete input set.

**Required fix (maker’s job — I did not modify source)**

1. Normalize before detection:
   - `unicodedata.normalize("NFKC", text)`;
   - drop characters in Unicode categories `Cf` and `Cc` (ZWSP, ZWNJ, ZWJ, BOM, soft hyphen, control chars);
   - strip quotes/brackets/punctuation around the value;
   - case-insensitive `0[xX]` prefix.
2. Detect a 64-hex sequence **anywhere** after removing separators (fail-closed); do not require the whole string to be exactly 64 hex.
3. For mnemonics, tokenize on non-letters (`re.findall(r"[A-Za-z]+", ...)`) and check 12/15/18/21/24 words.
4. Detect a 64-element numeric array with all values 0–255 (Solana keypair export).
5. Apply to **both** `subject` and `note`, before opening the file; return `secret_refused` with no value in the message.
6. Add D3 case(s) `L9` for the formatting variants (0X, ZWSP, BOM, `key=`, quoted mnemonic, JSON array) → `secret_refused`, no echo, log byte-identical; add a mutation that removes normalization (or the 0X/ZWSP handling) and requires L9 to fail. Add matching unit tests.
7. Re-run 50+/50+ and the mutation set; update `sha256.txt`/`eval.json`; the checker re-signs only after replay.

Trade-off to state explicitly: a broader detector may refuse legitimate text containing a 64-hex sequence (e.g., a tx hash). Under D1’s hard stop, fail-closed is the correct default; if a tx-hash exemption is needed, it should be an explicit, separate field, not free text.

---

## 7. Regression

```bash
python -m pytest tests/test_web3_mcp.py -q --no-cov
# 26 passed in 1.20s — exit 0

python -m pytest tests/ central_bus/tests/ --tb=short -q
# 1734 passed, 1 skipped, 3 deselected, 123 warnings in 142.27s — exit 0
```

Thai/emoji controls in the live MCP: Thai subject, emoji subject, Thai note → `status ok`, logged as UTF-8. ✅

---

## 8. What I could **not** verify

| Item | Status / why |
|:--|:--|
| Completeness of secret detection | I found 11 bypasses; I cannot prove there is no other encoding (base64, split across lines, homoglyphs). The README’s absolute claim (“never echoed and never written”) is falsified by the 11 above. |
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
python scripts/d3_web3_eval.py                                  # exit 0, 49/49
git status --porcelain > /tmp/after.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/after.sha
diff /tmp/before.status /tmp/after.status && diff /tmp/before.sha /tmp/after.sha

# 2) provenance
git merge-base --is-ancestor 2908888 HEAD; echo $?             # 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt         # 9/9 OK
git show 2908888:axis_mcp/departments/web3_mcp.py | sha256sum   # d2d0ec…

# 3) verify + mutation
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json   # PASS
python scripts/d3_web3_eval.py --mutate                          # exit 1 (refusal)
python scripts/d3_web3_eval.py --mutate --force                  # 8/8 ok, restored=True
# restore the maker file if UTC date is still 2026-11-30

# 4) adversarial proofs
python bus/evidence/2026-11-30/d3-web3/checker-round2/scripts/probe_round2.py
python bus/evidence/2026-11-30/d3-web3/checker-round2/scripts/own_mutations_round2.py
python bus/evidence/2026-11-30/d3-web3/checker-round2/scripts/bypass_proof.py
python -m pytest tests/test_web3_mcp.py -q --no-cov
python -m pytest tests/ central_bus/tests/ --tb=short -q
```

Artifacts: `checker-round2/logs/` (replay, verify, mutation, probes, own-mutations, bypass, full-suite, snapshots) and
`checker-round2/bypass-proof/` (response + exact log bytes + sha256).
`bus/evidence/` is gitignored (`.gitignore:173`); the maker’s committed evidence was force-added. These checker artifacts
exist on disk; force-add only if they must land in git.

---

## 10. Verdict

**NEEDS WORK.** The round-2 replay/provenance/mutation/regression claims are **reproduced**, and the exact clean secret
shapes from round 1 are now refused correctly. But the same key with a trivial formatting variant is still echoed and
persisted, so the secret-handling hard stop is not met and the updated README claim is false. The 49/49 set has no case
on those variants, so the green result is incomplete.

**No signature was added.** §9 of `docs/certification/D3-web3-2026-11-30.md` remains `_(pending)_`.
Re-submit after normalization + L9 + mutation; I will re-run this exact check and sign only if the new artefacts pass.
