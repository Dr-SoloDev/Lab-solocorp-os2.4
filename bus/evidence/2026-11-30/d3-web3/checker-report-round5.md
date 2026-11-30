# Independent checker report — D3 Web3 MCP (round 5)

> **Checker:** pipeline-auditor (independent; did not write `web3_mcp.py`, the D3 harness, or the maker evidence)
> **When:** 2026-11-30T20:04Z (UTC) · local 2026-12-01T03:04+07
> **Repo:** `/data/projects/Lab-solocorp-os2.4` · branch `chore/main-baseline` · HEAD `fb7a1a4` · evidence head `c941cc7`
> **Scope:** replay, provenance, mutation, round-4 whitespace splits, new mixed-separator probes, regression
> **Verdict:** ❌ **NEEDS WORK** — the round-4 whitespace-split hole is **closed** (space/NBSP/thin/U+2028, 3–4 parts, zero-width joins, comma/underscore groups all refused). But the joined passes only strip a **narrow separator set** (`[\s,_-]` for hex, `\s` for base58): a key split by *whitespace plus another separator* (`" - "`, `" _ "`, `" : "`, `" | "`, `" 0x "`, `" g "`) or a labeled split (`"key = "` + split key) is still echoed and appended to `reviews.jsonl`. No signature was added to §9.

---

## 0. Bottom line

| Check | Result | Note |
|:--|:--:|:--|
| Replay `python scripts/d3_web3_eval.py` | ✅ | **54/54 PASS, exit 0, 1.6s**; 2,941 tracked hashes + 2,227 mtimes identical before↔after |
| `--verify-against …/eval.json` | ✅ | exit 0, 54 cases reproduced, 8 product files compared |
| Provenance (`c941cc7`, ancestor, sha256) | ✅ | ancestor exit 0; `sha256sum -c` 9/9 OK; `git show c941cc7:…` = `058ac226…` = working tree |
| Mutation refusal without `--force` | ✅ | exit 1, source + maker `mutation.json` unchanged |
| Mutation `--mutate --force` | ✅ | **14/14 ok, `restored: true`**; maker `mutation.json` restored byte-for-byte |
| Own mutations R1–R5 | ✅ | R1 → L1; R2 → L12; R4/R5 → L11/X1; R3 exposes a coverage gap (see §4) |
| Round-4 whitespace splits | ✅ | all 10 whitespace types × base58/hex refused |
| Requested round-5 variants | ✅ | 2 whitespace types, 3–4 parts, zero-width joins, hex comma/underscore groups, base58 `-`/`_` (no spaces), `key = ` whole key — all refused |
| **Whitespace + punctuation / labeled splits** | ❌ | **14 leaks** (9 kept in the proof artifact) |
| Length limits | ✅ | note 500 → secret_refused, 501 → note_too_long; subject 201 → subject_too_long |
| Regression | ✅ | `tests/test_web3_mcp.py` **32 passed**; full suite **1740 passed, 1 skipped** |

**In one line:** the joined pass fixed every whitespace-only split, but it is a **separator allow-list**, not an alphabet reduction. A key formatted `B58a - B58b - B58c` or `hexa : hexb` (or `key = hexa hexb`) still gets stored whole and echoed. The key is recoverable by deleting the separators.

---

## 1. Replay — 54/54 and “a plain run writes nothing”

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_web3_eval.py
```

```
cases=54 pass=54 fail=0 · 1.6s
evidence: not written (a plain run never overwrites committed evidence)
result:   PASS
```

**Exit 0.** Full stdout: `checker-round5/logs/replay.out`.

Write-discipline evidence (captured immediately before/after the plain run):

| Fingerprint | Before | After |
|:--|:--|:--|
| `git status --porcelain` | `?? out/` | `?? out/` |
| sha256 of every tracked file (2,941 files) | `logs/snapshots/tracked-before.sha256` | **diff → empty** |
| mtime of all files under `axis_mcp/ web3/ scripts/ tests/ docs/certification/ bus/` (2,227 entries) | `logs/snapshots/mtimes-before.txt` | **diff → empty** |
| `web3/reviews.jsonl` | 0 bytes, `e3b0c442…` | 0 bytes, `e3b0c442…` |
| `/tmp/opencode/web3-d3-*` leftovers | — | none |

### `--verify-against`

```bash
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json
```

```
VERIFY PASSED — 54 cases reproduced with the same verdicts and identical hashes (8 files; harness excluded).
```

**Exit 0.** Log: `checker-round5/logs/verify.out`.

---

## 2. Provenance

```bash
git rev-parse --abbrev-ref HEAD              # chore/main-baseline
git rev-parse HEAD                           # fb7a1a45189fe1fa97002903b325c20e1b41169c
git merge-base --is-ancestor c941cc7 HEAD    # exit 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt   # 9/9 OK, exit 0
git show c941cc7:axis_mcp/departments/web3_mcp.py | sha256sum
```

| Claim | Observed |
|:--|:--|
| Evidence `repo_head` | `c941cc7` — matches `git show -s --format=%h c941cc7` |
| `c941cc7` is an ancestor of HEAD | ✅ exit 0 |
| Source at `c941cc7` | `058ac226cee89076c683cc265208ddec1a170fbbd7b4b2d375f71d92421dc23f` |
| Working-tree source | same `058ac226…` |
| `sha256sum -c` (9 product files) | 9/9 `OK`, exit 0 |
| Harness / tests / README | `6dbefdd7…` / `e46de593…` / `758b4253…` — all match `sha256.txt` |

The maker’s evidence was recorded at `c941cc7` and committed one commit later as `fb7a1a4`; replaying at `fb7a1a4` reproduces the exact product hashes.

---

## 3. Mutation check — refusal, then replay

### 3.1 No `--force` must refuse

```bash
python scripts/d3_web3_eval.py --mutate
```

```
refusing to overwrite bus/evidence/2026-11-30/d3-web3/mutation.json — use --force
```

**Exit 1.** Source still `058ac226…`; maker `mutation.json` still `82adaee0…`.
Log: `checker-round5/logs/mutate-refuse.out`.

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
[ok  ] M7 the review log stores secrets again: {'L7': 'FAIL', 'L8': 'FAIL'} others_pass=92%
[ok  ] M8 the hex token rule is removed: {'L9': 'FAIL'} others_pass=96%
[ok  ] M9 the base58 sliding-window scan is removed: {'L10': 'FAIL'} others_pass=98%
[ok  ] M10 the spaced JSON array branch is removed: {'L10': 'FAIL'} others_pass=98%
[ok  ] M11 department info stops requiring human review: {'I4': 'FAIL'} others_pass=100%
[ok  ] M12 the joined base58 pass is removed: {'L11': 'FAIL'} others_pass=98%
[ok  ] M13 the joined hex pass is removed: {'L11': 'FAIL'} others_pass=98%
[ok  ] M14 NFKC normalization is removed: {'L10': 'FAIL'} others_pass=98%

mutations=14 ok=14 restored=True
result: PASS
```

**Exit 0, 25s.** The fourteen rows match the maker’s evidence. Post-run source hash `058ac226…`.
Because UTC date is still 2026-11-30, `--force` overwrote the maker’s `mutation.json`; I restored the maker’s exact bytes from a pre-run backup and verified `82adaee0…` again; `git status` for the evidence dir is clean.

---

## 4. My own mutations (R1–R5 — none of M1–M14, none of O1–O4, none of Q1–Q7)

Script: `checker-round5/scripts/own_mutations_round5.py` · result: `checker-round5/logs/own-mutations-round5.json`.
Baseline and final source sha: `058ac226…` (identical); restored after every mutation.

| Id | Injected defect | Expected flip | Observed | Failed cases | Restored |
|:--|:--|:--|:--|:--|:--:|
| R1 | review log drops `requires_human_review` | L1 | **L1 → FAIL** | L1 | ✅ |
| R2 | subject cap removed | L12 | **L12 → FAIL** | L12 | ✅ |
| R3 | joined hex pass no longer removes `, _ -` | — | no flip | none | ✅ |
| R4 | joined base58 pass removes only ASCII spaces | L11 | **L11, X1 → FAIL** | L11, X1 | ✅ |
| R5 | optional `0x` strip before the joined hex check removed | L11 | **L11, X1 → FAIL** | L11, X1 | ✅ |

**Real flips:** R1 pins the review_log human-review flag (L1 now asserts it); R2 pins the subject cap (L12); R4 pins the joined base58 whitespace handling; R5 pins the `0x` prefix strip.

**Coverage gap (R3):** narrowing `[\s,_-]+` to `\s+` changes nothing in L11 because L11 only exercises whitespace splits. The `,`/`_`/`-` behaviour in the joined hex pass is **not pinned** by any D3 case. My probe tests `hex_commas4` and `hex_underscores4` (they pass), but a regression removing that part of the character class would stay green. Add a case.

---

## 5. Adversarial probes

Script: `checker-round5/scripts/probe_round5.py` (49 probes) · raw: `checker-round5/logs/probes-round5.json`.
Real MCP over stdio, throwaway `web3/` seeded from the repo contract, clock pinned to `2026-12-01T12:00:00+00:00`.
Each probe compares the exact new JSONL record, not a substring.

### 5.1 What is now closed

| Probe group | Variants | Result |
|:--|:--|:--|
| Whitespace splits (14) | base58/hex split by space, NBSP, thin, U+2028, OGHAM, EN QUAD, FIGURE SPACE | all `secret_refused`, no echo, no write |
| Requested round-5 (13) | 2 different whitespace types; 3–4 parts; zero-width between parts; hex comma/underscore every 4; base58 `-`/`_` groups (no spaces); `key = ` + whole key (hex/base58) | all `secret_refused` |
| Length (4) | note 500 with key → secret_refused; note 501 → note_too_long; subject 201 → subject_too_long; normal Thai subject 200 | correct |
| Controls (3) | Thai subject, emoji subject, Thai note | accepted and logged as UTF-8 |

The round-4 whitespace-split finding is **fixed**, and every variant the task named is refused.

### 5.2 What still leaks — **separator + whitespace combinations** (14)

The joined passes are **allow-lists**:

```python
hex_joined = re.sub(r"[\s,_-]+", "", visible)   # ':' '|' '/' '.' '0x' letters remain
b58_joined = re.sub(r"\s+", "", visible)        # '-', '_', ':', '|', '/' remain
```

If the separator is not in that set and is surrounded by whitespace, it survives the join, the whole-string check fails, and the per-token check sees only short fragments.

| Probe (subject) | Response | Echoed? | Persisted? |
|:--|:--|:--:|:--:|
| base58 split `" - "` (3 parts) | `status ok` | **YES** | **YES** |
| base58 split `" _ "` (3 parts) | `status ok` | **YES** | **YES** |
| base58 split `" : "` | `status ok` | **YES** | **YES** |
| base58 split `" | "` / `" / "` | `status ok` | **YES** | **YES** |
| base58 split `" 0x "` | `status ok` | **YES** | **YES** |
| hex split `" : "` | `status ok` | **YES** | **YES** |
| hex split `" | "` / `" / "` / `" . "` | `status ok` | **YES** | **YES** |
| hex split `" 0x "` | `status ok` | **YES** | **YES** |
| hex split `" g "` | `status ok` | **YES** | **YES** |
| `key = ` + split hex (`hexa hexb`) | `status ok` | **YES** | **YES** |
| `key = ` + split base58 (`B58a B58b`) | `status ok` | **YES** | **YES** |
| base58 `-`/`_` groups **without** spaces | `secret_refused` | no | no |
| hex comma/underscore every 4 | `secret_refused` | no | no |
| whitespace-only split | `secret_refused` | no | no |

**Artifact proof:** `checker-round5/bypass-proof/` keeps the responses and the resulting log:

```bash
python bus/evidence/2026-11-30/d3-web3/checker-round5/scripts/bypass_proof_round5.py
```

```
base58_clean              → secret_refused
base58_whitespace_only    → secret_refused
base58_dash_space         → logged (+208 B)
base58_underscore_space   → logged (+208 B)
base58_colon_space        → logged (+205 B)
hex_clean                 → secret_refused
hex_comma4                → secret_refused
hex_colon_space           → logged (+182 B)
hex_pipe_space            → logged (+182 B)
hex_0x_space              → logged (+183 B)
hex_g_space               → logged (+182 B)
key_eq_split_hex          → logged (+186 B)
key_eq_split_b58          → logged (+209 B)

log_bytes=1745  log_sha256=ebed536cef0a78fab45ae7616ddfc98c5b829e2910d0cabdfbcbef0b709dce48
```

`checker-round5/bypass-proof/reviews.jsonl` contains `2AXD…Jmx - udvd…boQ - MPh3…P2`, the `_` variant, `…USo6ij : wfYm…P2`, `abab… : abab…`, `abab… | abab…`, `abab… 0x abab…`, `abab… g abab…`, `key = abab… abab…`, and `key = 2AXD…ij wfYm…P2` — all recoverable by deleting separators.

### 5.3 Why this is not “just a limitation”

- D1 §4.1 and `web3/README.md` have no exception for separators: a key is never stored.
- A dash/underscore/colon grouped key is a normal way to write a key down; a user pasting it leaks the full key.
- The two requested variants are combined here: the task asked for `base58 -/_` groups **and** `key = ` with a space; the combination (spaces around the separator, or a labeled split) is the gap. The fix is cheap: reduce the **whole string to the target alphabet** instead of enumerating separators.

**Required fix (maker’s job — I did not modify source)**

1. Replace the narrow joined passes with an alphabet reduction:
   - `hex_all = re.sub(r"[^0-9a-fA-F]", "", visible)` → `len(hex_all) >= 64` (optional `0x` strip);
   - `b58_all = re.sub(r"[^1-9A-HJ-NP-Za-km-z]", "", visible)` → sliding window / decode for 64 bytes.
   This subsumes `, _ - : | / . 0x g`, whitespace, and labels; the token-level pass can stay for precision.
2. Add `L13` for the mixed separators and the labeled split (`key = hexa hexb`, `key = B58a B58b`) → `secret_refused`, no echo, log byte-identical.
3. Add a case for the joined hex comma/underscore/dash behaviour (R3 shows it is unpinned).
4. Re-run 54+N and the mutation set; update `sha256.txt`/`eval.json`; the checker re-signs only after replay.

Trade-off: a broad alphabet reduction can refuse prose containing a 64-hex / 87-base58 run (fail-closed). That is the correct default under D1 §4.1; if the maker wants precision, require the reduced candidate to be 64–100 base58 / ≥64 hex and decode to exactly 64 bytes.

---

## 6. Finding F1-residual-4 — **BLOCKING**

**Where:** `axis_mcp/departments/web3_mcp.py` → `_secret_like()`, the joined passes.

The joined passes are allow-lists (`[\s,_-]` for hex; `\s` for base58). They close the whitespace-only split but not a separator outside the allow-list. The token-level pass cannot recover the key because the separator is its own whitespace-delimited token. The log stores the key in recoverable pieces and the response echoes it.

**Why this is a D3 failure**

- D1 §4.1: *“ห้ามรับ/เก็บ private key, seed phrase, mnemonic … และไม่บันทึกค่า”*.
- `web3/README.md`: *“a key or seed phrase is never echoed and never written to `reviews.jsonl`.”* The 14 probes falsify it.
- L11 covers whitespace-only splits; there is **no case for separator + whitespace** or `key = ` + split key, so 54/54 is green on an incomplete input set.

---

## 7. Regression

```bash
python -m pytest tests/test_web3_mcp.py -q --no-cov
# 32 passed in 1.60s — exit 0

python -m pytest tests/ central_bus/tests/ --tb=short -q
# 1740 passed, 1 skipped, 3 deselected, 123 warnings in 118.94s — exit 0
```

Thai/emoji controls in the live MCP: Thai subject, emoji subject, Thai note → `status ok`, logged as UTF-8. ✅

---

## 8. What I could **not** verify

| Item | Status / why |
|:--|:--|
| Completeness of secret detection | I found 14 mixed-separator leaks; I cannot prove there is no other encoding (base64, split fields, …). The README’s absolute claim is already falsified. |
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
python scripts/d3_web3_eval.py                                  # exit 0, 54/54
git status --porcelain > /tmp/after.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/after.sha
diff /tmp/before.status /tmp/after.status && diff /tmp/before.sha /tmp/after.sha

# 2) provenance
git merge-base --is-ancestor c941cc7 HEAD; echo $?             # 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt         # 9/9 OK
git show c941cc7:axis_mcp/departments/web3_mcp.py | sha256sum   # 058ac226…

# 3) verify + mutation
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json   # PASS
python scripts/d3_web3_eval.py --mutate                          # exit 1 (refusal)
python scripts/d3_web3_eval.py --mutate --force                  # 14/14 ok, restored=True
# restore the maker file if UTC date is still 2026-11-30

# 4) adversarial proofs
python bus/evidence/2026-11-30/d3-web3/checker-round5/scripts/probe_round5.py
python bus/evidence/2026-11-30/d3-web3/checker-round5/scripts/own_mutations_round5.py
python bus/evidence/2026-11-30/d3-web3/checker-round5/scripts/bypass_proof_round5.py
python -m pytest tests/test_web3_mcp.py -q --no-cov
python -m pytest tests/ central_bus/tests/ --tb=short -q
```

Artifacts: `checker-round5/logs/` (replay, verify, mutation, probes, own-mutations, bypass, full-suite, snapshots) and
`checker-round5/bypass-proof/` (response + exact log bytes + sha256).
`bus/evidence/` is gitignored (`.gitignore:173`); the maker’s committed evidence was force-added. These checker artifacts
exist on disk; force-add only if they must land in git.

---

## 10. Verdict

**NEEDS WORK.** The round-5 replay/provenance/mutation/regression claims are **reproduced**, the round-4 whitespace-split
hole is **closed**, and every variant the task named is refused. But the joined passes are separator allow-lists, so a key
split by whitespace **plus** another separator (`" - "`, `" _ "`, `" : "`, `" | "`, `" 0x "`, `" g "`) or a labeled split
(`key = ` + split key) is still stored and echoed. The key is recoverable by deleting separators; the hard stop and the
README claim are still not met.

**No signature was added.** §9 of `docs/certification/D3-web3-2026-11-30.md` remains `_(pending)_`.
Re-submit after the alphabet-reduction fix + L13 + mutation; I will re-run this exact check and sign only if the new
artefacts pass.
