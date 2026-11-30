# Independent checker report — D3 Web3 MCP

> **Checker:** pipeline-auditor (independent; did not write `web3_mcp.py`, the D3 harness, or the maker evidence)
> **When:** 2026-11-30T19:04Z (UTC) · local 2026-12-01T02:04+07
> **Repo:** `/data/projects/Lab-solocorp-os2.4` · branch `chore/main-baseline` · HEAD `49b5b17` · evidence head `cfdf657`
> **Scope:** replay, provenance, mutation, adversarial probes, regression
> **Verdict:** ❌ **NEEDS WORK** — one blocking secret-handling defect (F1). No signature was added to `docs/certification/D3-web3-2026-11-30.md` §9.

---

## 0. Bottom line

| Check | Result | Note |
|:--|:--:|:--|
| Replay `python scripts/d3_web3_eval.py` | ✅ | 47/47 PASS, exit 0, 1.4s; git status / 2,855 tracked hashes / 2,140 mtimes identical before↔after |
| `--verify-against …/eval.json` | ✅ | exit 0, 47 cases reproduced, 8 product files compared (harness excluded by design) |
| Provenance (`cfdf657`, ancestor, sha256) | ✅ | ancestor exit 0; `sha256sum -c` 9/9 OK; `git show cfdf657:…` = `6b4c82…` = working tree |
| Mutation refusal without `--force` | ✅ | exit 1, source hash + maker `mutation.json` unchanged |
| Mutation `--mutate --force` | ✅ | 6/6 ok, `restored: true`; maker `mutation.json` restored byte-for-byte |
| Own mutations (M7–M10, not M1–M6) | ✅ | 4/4 flipped their designated cases, source restored after each |
| No network / signing code | ✅ | AST + grep: no `requests/httpx/socket/urllib/solana/eth_account/web3/subprocess`; no secrets in `web3/*.json` |
| Regression `tests/test_web3_mcp.py` | ✅ | 23 passed in 1.02s; Thai note/protocol/approval round-trip OK |
| Secret handling (adversarial) | ❌ | **F1: `web3_review_log` echoes and persists keys/mnemonics** |

**F1 in one line:** the read-only tools refuse a 64-hex private key (`secret_refused`, no echo), but the only tool that writes —
`web3_review_log(decision, subject, note)` — accepts the same key, returns it in the response, and appends it to
`web3/reviews.jsonl`. That contradicts D1 §4.1 (“ห้ามรับ/เก็บ private key, seed phrase, mnemonic … และไม่บันทึกค่า”).

---

## 1. Replay — 47/47 and “a plain run writes nothing”

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_web3_eval.py
```

```
cases=47 pass=47 fail=0 · 1.4s
evidence: not written (a plain run never overwrites committed evidence)
result:   PASS
```

**Exit code 0.** Full stdout: `checker/logs/replay.out`.

Write-discipline evidence (captured immediately before/after the plain run):

| Fingerprint | Before | After |
|:--|:--|:--|
| `git status --porcelain` | `?? out/` (pre-existing) | `?? out/` |
| sha256 of every tracked file (2,855 files) | `tracked-before.sha256` | **byte-identical diff → empty** |
| mtime of all files under `axis_mcp/ web3/ scripts/ tests/ docs/certification/ bus/` (2,140 entries) | `mtimes-before.txt` | **diff → empty** |
| `web3/reviews.jsonl` | 0 bytes, `e3b0c442…` (empty-file sha) | 0 bytes, `e3b0c442…` |
| `/tmp/opencode/web3-d3-*` leftovers | — | none |

The harness uses a throwaway `SOLOCORP_WEB3_DIR`; the real `web3/reviews.jsonl` was never touched.
The production source mtime changes later in this audit only because my mutation runs rewrote and restored the bytes
(content hash below is unchanged).

### `--verify-against`

```bash
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json
```

```
VERIFY PASSED — 47 cases reproduced with the same verdicts and identical hashes (8 files; harness excluded).
```

**Exit 0.** Log: `checker/logs/verify.out`.
`verify_against()` deliberately skips `scripts/d3_web3_eval.py` itself; the harness hash is still pinned by
`bus/evidence/2026-11-30/d3-web3/sha256.txt` (verified below), so this is a compensation, not an unverified gap.

---

## 2. Provenance

```bash
git rev-parse --abbrev-ref HEAD              # chore/main-baseline
git rev-parse HEAD                           # 49b5b17a4aebfc1de79c96dad24e19c7295f0aa3
git merge-base --is-ancestor cfdf657 HEAD    # exit 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt   # 9/9 OK, exit 0
git show cfdf657:axis_mcp/departments/web3_mcp.py | sha256sum
```

| Claim | Observed |
|:--|:--|
| Evidence `repo_head` | `cfdf657` — matches `git show -s --format=%h cfdf657` |
| `cfdf657` is an ancestor of HEAD | ✅ exit 0 |
| Source at `cfdf657` | `6b4c82058426ea94e0d25aa8967642209cf2dde62de6f6a9530d1668de8d373a` |
| Working-tree source | same `6b4c82…` |
| `sha256sum -c` (9 product files) | 9/9 `OK`, exit 0 |
| Diff `cfdf657..HEAD` | only the 6 evidence/doc files (1,778 insertions); no product source changed |

The maker’s evidence was recorded at `cfdf657` and committed one commit later as `49b5b17`; replaying at `49b5b17`
reproduces the exact product hashes. Provenance is sound.

---

## 3. Mutation check — refusal, then replay

### 3.1 No `--force` must refuse

```bash
python scripts/d3_web3_eval.py --mutate
```

```
refusing to overwrite bus/evidence/2026-11-30/d3-web3/mutation.json — use --force
```

**Exit 1.** Source still `6b4c82…`; maker `mutation.json` still `990130081852c75b65f4824894396bcef30d185ae9981a515e21f7f16b1deb9b`.
Log: `checker/logs/mutate-refuse.out`.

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

mutations=6 ok=6 restored=True
result: PASS
```

**Exit 0, 9s.** The six rows match the maker’s evidence (`other_pass_ratio` identical). Post-run source hash `6b4c82…`.
Because UTC date is still 2026-11-30, `--force` overwrote the maker’s `mutation.json`; I restored the maker’s exact bytes
from a pre-run backup and verified `990130…` again, and `git status` for the evidence dir is clean.

---

## 4. My own mutations (M7–M10 — none of them M1–M6)

Script: `checker/scripts/own_mutations.py` (backup → unique-anchor replace → `--json-only` → byte restore → sha check).
Result JSON: `checker/logs/own-mutations.json`. Baseline and final source sha: `6b4c82…` (identical).

| Id | Injected defect | Expected flip | Observed | Other cases PASS | Restored |
|:--|:--|:--|:--|:--:|:--:|
| M7 | `_validate_address` always returns valid | A2, A5, A6, T7, P7 | all 5 → **FAIL** | 93% (A1/A3/A4 also fail because their `note` text changed — explainable collateral) | ✅ |
| M8 | preflight no longer screens `to` with `_secret_like` | T10 | T10 → **FAIL** | 100% | ✅ |
| M9 | review log follows a symlink outside the root | L5 | L5 → **FAIL** | 100% | ✅ |
| M10 | stale approvals never flagged | P1, P2 | both → **FAIL** | 100% | ✅ |

This independently confirms the guards are load-bearing, including the symlink containment and the preflight secret check
that the harness covers.

---

## 5. Adversarial probes

Script: `checker/scripts/probe_web3.py` · raw results: `checker/logs/probes.json`.
Real MCP over stdio, throwaway `web3/` seeded from the repo contract, clock pinned to `2026-12-01T12:00:00+00:00`.

### 5.1 Secret-shaped inputs

| Probe | Response | Echoed? | Persisted to `reviews.jsonl`? |
|:--|:--|:--:|:--:|
| `web3_address_check` 64-hex key | `secret_refused` | no | no |
| `web3_address_check` `0x` + 64-hex | `status ok`, `valid=false` (treated as bad address) | no | no |
| `web3_address_check` 12-word mnemonic | `secret_refused` | no | no |
| `web3_address_check` 24-word mnemonic | `secret_refused` | no | no |
| `web3_address_check` 88-char base58 | `valid=false` (“decodes to 64 bytes”) | no | no |
| `web3_address_check` `"private key: …"` | `secret_refused` | no | no |
| `web3_transaction_preflight` `to` = 64-hex key | `secret_refused` | no | no |
| `web3_transaction_preflight` `to` = `0x` + key | `invalid_address` | no | no |
| `web3_transaction_preflight` `to` = mnemonic | `secret_refused` | no | no |
| `web3_transaction_preflight` `spender` = key | `secret_refused` | no | no |
| **`web3_review_log` `subject` = 64-hex key** | **`status ok`, `logged=true`** | **YES** | **YES (+179 B)** |
| **`web3_review_log` `subject` = `0x` + key** | **`status ok`, `logged=true`** | **YES** | **YES (+181 B)** |
| **`web3_review_log` `note` = 12-word mnemonic** | **`status ok`, `logged=true`** | **YES** | **YES (+204 B)** |
| **`web3_review_log` `subject` = `"private key: …"`** | **`status ok`, `logged=true`** | **YES** | **YES (+192 B)** |

### 5.2 Other probes

| Probe | Result |
|:--|:--|
| EVM address with a zero-width space | `valid=false`, no echo (6.8 ms) |
| EVM address with leading/trailing spaces | `valid=true` (stripped) |
| EVM address with an internal space | `valid=false`, no echo |
| Uppercase `0X` prefix | `valid=false` |
| `chain="  Ethereum  "` | `valid=true` (normalised) |
| 20,000-char Solana input | `valid=false` in 14.6 ms (no blow-up) |
| `subject` shaped like `../../../../tmp/...` | logged as data; **no file created outside** (`escaped=false`) |
| `reviews.jsonl` symlinked outside the root | `invalid_path`; outside file **0 bytes** |
| Thai note / Thai protocol name / Thai approval label | round-trip OK, UTF-8 not escaped |
| Normal lowercase EVM address | `valid=true`, `unchecksummed`, `requires_human_review=true` |

Nothing here signs, broadcasts, calls an RPC, or writes outside the configured `web3/` root.

---

## 6. Findings

### F1 — **BLOCKING**: the only writing tool persists and echoes secrets

**Where:** `axis_mcp/departments/web3_mcp.py` → `web3_review_log` (lines ~678–727). `subject` and `note` are only
length-checked (`note <= 500`); `_secret_like()` is applied in `web3_address_check` and `web3_transaction_preflight`,
but **not** in `web3_review_log`.

**Reproduction (kept artifacts):**

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python bus/evidence/2026-11-30/d3-web3/checker/scripts/secret_persist_proof.py
```

Observed:

```json
// web3_address_check(address="ab"*32) — the read path is safe:
{"status": "error", "error": "secret_refused",
 "message": "input looks like a private key or seed phrase — never paste it here"}

// web3_review_log(decision="allow", subject="ab"*32) — the write path is not:
{"status": "ok", "logged": true,
 "record": {"decision": "allow", "note": "",
            "subject": "abab…abab",            <-- echoed back
            "requires_human_review": true, "ts": "2026-12-01T12:00:00+00:00"}}

// web3_review_log(decision="allow", subject="audit", note=<12-word mnemonic>):
{"status": "ok", "logged": true, "record": {… "note": "abandon ability … accident" …}}
```

`web3/reviews.jsonl` in the throwaway root after those two calls (383 bytes,
sha256 `26c16a260a08a5ec013f8dd349389d571807da5bb551daf70f586d690916269b`):

```json
{"decision": "allow", "note": "", "requires_human_review": true, "subject": "abababababababababababababababababababababababababababababababab", "ts": "2026-12-01T12:00:00+00:00"}
{"decision": "allow", "note": "abandon ability able about above absent absorb abstract absurd abuse access accident", "requires_human_review": true, "subject": "audit", "ts": "2026-12-01T12:00:00+00:00"}
```

Artifacts: `checker/secret-persist-proof/proof.json`, `checker/secret-persist-proof/reviews.jsonl`,
`checker/logs/proof.out`.

**Why this fails D3, not just “nice to have”**

- D1 §4.1 is explicit: *“ห้ามรับ/เก็บ private key, seed phrase, mnemonic — ถ้าอินพุตดูเป็น secret → `secret_refused`
  และไม่บันทึกค่า”*. This is exactly the case the hard stop names.
- `web3/README.md` promises: *“No private keys, seed phrases or mnemonics — ever. … anything that looks like a secret is
  refused and never echoed back.”*
- The on-disk log is gitignored, but it is still plaintext on the host, and the response is echoed into the call log /
  conversation — two copies of the secret.
- The harness missed it: A7/A8 cover `web3_address_check` only; T10 covers `web3_transaction_preflight` only. **No case
  calls `web3_review_log` with secret-shaped input**, and the mutation set has no mutation for the log’s secret screen.
  A green 47/47 therefore does not cover the one tool that writes.

**Required fix (maker’s job — I did not modify source)**

1. Extend/reuse `_secret_like` on **both** `subject` and `note` before building the record; raise
   `Web3Error("secret_refused", …)` with **no value in the message**, and never open the file.
2. Extend `_secret_like` to cover the shapes that now slip through:
   `0x[0-9a-fA-F]{64}` and base58 strings that decode to 64 bytes (the address path already detects 64 bytes but calls it
   `valid=false`, not `secret_refused`).
3. Add D3 cases, e.g. `L7` secret `subject` → `secret_refused` + log byte-identical; `L8` secret `note` → same.
4. Add a mutation that removes the new check (`if _secret_like(...)` → `if False:`) and requires `L7`/`L8` to fail.
5. Re-run 47+2 and the mutation set; update `sha256.txt`/`eval.json`; the checker re-signs only after replay.

### F2 — Secondary: secret classification is narrower than “looks like a secret”

`0x` + 64-hex and 88-char base58 keys are **not** refused with `secret_refused`; they fall through to
`valid=false` / `invalid_address`. No echo and no write were observed on those paths, so this is not a leak by itself —
but it is narrower than D1 §4.1, and it is the same predicate the fix in F1 must strengthen. I would fix both together.

### F3 — Minor observations (not blockers)

- `verify_against()` excludes `scripts/d3_web3_eval.py` from hash comparison. Compensated by `sha256.txt` (9/9 OK),
  but a future harness edit could pass `--verify-against` while the recorded harness differs; consider comparing
  `source_sha256` from `mutation.json` and the harness hash from `sha256.txt` inside `verify_against`.
- `web3/accounts.json` is in the D1 data contract (“validator ปฏิเสธ secrets”), but no tool reads or validates it.
  The file is empty and tracked, so no live impact; the doc/implementation wording should be reconciled (or an
  accounts validator added) before it holds data.
- The D3 doc’s “Known limitations” already says concurrency is not exercised; I did not test a TOCTOU swap between the
  symlink `resolve()` check and `open()`. Low practical risk for a local single-user app, but untested.
- `web3_review_log` has no bound on `subject` (only `note <= 500`). A very large subject produces a very large line in
  the local log; not a secret leak, but worth a bound when touching this function.

---

## 7. What I could **not** verify

| Item | Status / why |
|:--|:--|
| Symlink TOCTOU race (swap between check and open) | Not tested; requires a concurrent attacker. Reported as a limit, not a pass. |
| Behaviour inside a real MCP host / production `web3/` dir | Tests used the documented `SOLOCORP_WEB3_DIR`/`SOLOCORP_WEB3_NOW` knobs and a temp contract, so host-specific paths and permissions were not exercised. |
| Network isolation at runtime (firewall/namespace) | Not exercised; instead proved statically that the module imports no network client and contains no RPC/key/signing calls (AST import set + grep). |
| Full repo suite | Out of scope for this check; only `tests/test_web3_mcp.py` was run per the brief. |
| Real chain data / RPC correctness | Out of scope by design (offline contract). |

“ตรวจไม่ได้ = ไม่ผ่าน” applies to the items above only where they are part of the D3 claim; they are not counted as PASS.

---

## 8. Regression

```bash
python -m pytest tests/test_web3_mcp.py -q --no-cov
# 23 passed in 1.02s — exit 0

# Thai round-trip (custom probe, exit 0):
# address valid=true · Thai note written as UTF-8 (not \u escapes)
# protocol name "โปรโตคอลทดสอบ" · approval token "ยูเอสดีซี" · label "ผู้ดูแลที่อนุญาต"
```

---

## 9. Reproduction (copy-paste)

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.

# 1) replay + write discipline
git status --porcelain > /tmp/before.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/before.sha
python scripts/d3_web3_eval.py                                  # exit 0, 47/47
git status --porcelain > /tmp/after.status
git ls-files -z | while IFS= read -r -d '' f; do [ -f "$f" ] && sha256sum "$f"; done > /tmp/after.sha
diff /tmp/before.status /tmp/after.status && diff /tmp/before.sha /tmp/after.sha

# 2) provenance
git merge-base --is-ancestor cfdf657 HEAD; echo $?             # 0
sha256sum -c bus/evidence/2026-11-30/d3-web3/sha256.txt         # 9/9 OK
git show cfdf657:axis_mcp/departments/web3_mcp.py | sha256sum   # 6b4c82…

# 3) verify + mutation
python scripts/d3_web3_eval.py --verify-against bus/evidence/2026-11-30/d3-web3/eval.json   # PASS
python scripts/d3_web3_eval.py --mutate                          # exit 1 (refusal)
python scripts/d3_web3_eval.py --mutate --force                  # 6/6 ok, restored=True
# restore the maker file if UTC date is still 2026-11-30:
#   cp <backup> bus/evidence/2026-11-30/d3-web3/mutation.json

# 4) adversarial proofs (write only to /tmp/opencode and checker/)
python bus/evidence/2026-11-30/d3-web3/checker/scripts/probe_web3.py
python bus/evidence/2026-11-30/d3-web3/checker/scripts/own_mutations.py
python bus/evidence/2026-11-30/d3-web3/checker/scripts/secret_persist_proof.py   # demonstrates F1
python -m pytest tests/test_web3_mcp.py -q --no-cov
```

Artifacts: `checker/logs/` (replay, verify, mutation, probes, own-mutations, proof) and
`checker/secret-persist-proof/` (response + exact log bytes + sha256).
Note: `bus/evidence/` is gitignored (`.gitignore:173`); the maker’s committed evidence was force-added. These checker
artifacts exist on disk; force-add only if they must land in git.

---

## 10. Verdict

**NEEDS WORK.** The replay, provenance, mutation guard, write-discipline and regression claims are all **reproduced** —
the maker did not overstate those. But the D3 gate also covers secret handling, and the only tool that writes
(`web3_review_log`) echoes and persists private-key-shaped and mnemonic-shaped input, violating D1 §4.1 and the
`web3/README.md` promise. The 47/47 set has no case on that path, so the green result is incomplete rather than wrong.

**No signature was added.** §9 of `docs/certification/D3-web3-2026-11-30.md` remains `_(pending)_`.
Re-submit after F1 is fixed with: two new log-secret cases, one new mutation, updated `sha256.txt`/`eval.json`, and a
fresh replay; I will re-run this exact check and sign only if the new artefacts pass.
