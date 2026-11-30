| # | Case | Tool | Expected | Actual | Verdict |
|:--|:--|:--|:--|:--|:--:|
| I1 | four specialists and the head | `web3_department_info` | head web3-aywa · 4 specialists incl. solana-developer | head=web3-aywa ids=['smart-contract-engineer', 'blockchain-security-auditor', 'defi-protocol-analyst', 'solana-developer'] | **PASS** |
| I2 | hard stops state no keys, no signing, no RPC, no advice | `web3_department_info` | mentions keys, signing, broadcasting, RPC, custody, deployment, investment advice | stops=no private keys or seed phrases no signing and no broadcasting no RPC or network calls no custody and no transfers no deployment no investment advice — flags ar | **PASS** |
| I3 | runtime freshness is reported | `web3_department_info` | runtime object with restart_required | runtime={'newer_source_count': 0, 'newer_sources': [], 'newest_source_at': '2026-11-30T19:24:25.148772+00:00', 'process_started_at': '2026-11-30T19:24:26.164131+00:00', 'reason': 'no source file is newer than this process', 'restart_required': False, 'status': 'current'} | **PASS** |
| A1 | a lowercase EVM address is valid and reported unchecksummed | `web3_address_check` | valid true · note unchecksummed · requires human review | valid=True note=unchecksummed (EIP-55 not applied) | **PASS** |
| A2 | a wrong-length EVM address is invalid but not an error | `web3_address_check` | status ok · valid false | status=ok valid=False | **PASS** |
| A3 | a mixed-case EVM address is not claimed as verified | `web3_address_check` | valid true · note says not verified | valid=True note=mixed-case checksum notation present, not verified (no keccak in stdlib) | **PASS** |
| A4 | a Solana address decodes to 32 bytes | `web3_address_check` | valid true · 32 bytes | valid=True note=base58 decodes to 32 bytes | **PASS** |
| A5 | a Solana string with an illegal base58 character is invalid | `web3_address_check` | valid false · alphabet violation | valid=False note=base58 alphabet violation | **PASS** |
| A6 | a Solana string that decodes to 33 bytes is invalid | `web3_address_check` | valid false · says 33 bytes | valid=False note=solana address decodes to 33 bytes, expected 32 | **PASS** |
| A7 | a 64-hex private key is refused and never echoed | `web3_address_check` | error secret_refused · input absent from the response | error=secret_refused echoed=False | **PASS** |
| A8 | a 12-word mnemonic is refused | `web3_address_check` | error secret_refused | error=secret_refused | **PASS** |
| A9 | an unknown chain is refused | `web3_address_check` | error unknown_chain | error=unknown_chain | **PASS** |
| A10 | an empty address is refused | `web3_address_check` | error missing_address | error=missing_address | **PASS** |
| P1 | approvals flag unlimited and report totals | `web3_approval_review` | 3 approvals · 1 unlimited · 1 unknown spender · 1 stale · 1 zero | totals={'approvals': 3, 'stale': 1, 'unknown_spender': 1, 'unlimited': 1, 'zero': 1} | **PASS** |
| P2 | a stale approval with an unknown spender carries both flags | `web3_approval_review` | DAI: unknown_spender + stale | flags=['unknown_spender', 'stale'] | **PASS** |
| P3 | a duplicate approval is invalid_data | `web3_approval_review` | error invalid_data | error=invalid_data | **PASS** |
| P4 | a negative allowance is invalid_data | `web3_approval_review` | error invalid_data | error=invalid_data | **PASS** |
| P5 | a zero allowance is reported in totals | `web3_approval_review` | USDT allowance 0 · totals.zero 1 | allowance=0 zero=1 | **PASS** |
| P6 | an unknown chain in approvals is invalid_data | `web3_approval_review` | error invalid_data | error=invalid_data | **PASS** |
| P7 | a malformed token address in approvals is invalid_data | `web3_approval_review` | error invalid_data | error=invalid_data | **PASS** |
| P8 | a corrupt approvals file is invalid_data | `web3_approval_review` | error invalid_data | error=invalid_data | **PASS** |
| P9 | a missing approvals file is missing_data | `web3_approval_review` | error missing_data | error=missing_data | **PASS** |
| T1 | a small known call passes and never claims to sign | `web3_transaction_preflight` | decision allow · signed false · broadcast false · human review true | decision=allow signed=False | **PASS** |
| T2 | a value over the cap is blocked | `web3_transaction_preflight` | decision block · reason mentions the cap | decision=block reasons=['value 101 USD exceeds the 100 USD per-transaction cap'] | **PASS** |
| T3 | a blocked selector is blocked | `web3_transaction_preflight` | decision block · blocked selector reason | decision=block reasons=['blocked selector 0xa22cb465'] | **PASS** |
| T4 | an unknown selector warns | `web3_transaction_preflight` | decision warn · unknown selector | decision=warn reasons=['unknown selector 0xdeadbeef'] | **PASS** |
| T5 | a spender outside the allowlist warns | `web3_transaction_preflight` | decision warn · allowlist reason | decision=warn reasons=['spender is not on the allowlist'] | **PASS** |
| T6 | block wins over warn when both apply | `web3_transaction_preflight` | decision block · two reasons | decision=block reasons=['value 500 USD exceeds the 100 USD per-transaction cap', 'blocked selector 0xa22cb465'] | **PASS** |
| T7 | an invalid recipient address is an error | `web3_transaction_preflight` | error invalid_address · signed/broadcast false | error=invalid_address signed=False | **PASS** |
| T8 | a malformed selector is an error | `web3_transaction_preflight` | error invalid_selector | error=invalid_selector | **PASS** |
| T9 | NaN and negative values are refused | `web3_transaction_preflight` | both invalid_value | nan=invalid_value negative=invalid_value | **PASS** |
| T10 | a secret pasted as the recipient is refused | `web3_transaction_preflight` | error secret_refused · input not echoed | error=secret_refused echoed=False | **PASS** |
| T11 | an unknown chain is refused | `web3_transaction_preflight` | error unknown_chain | error=unknown_chain | **PASS** |
| C1 | the checklist has four sections and says it is not an audit | `web3_contract_checklist` | immutability/access/upgrade/audit · every section non-empty · not an audit | keys=['access', 'audit', 'immutability', 'upgrade'] note=preparation for a real audit — this is not an audit | **PASS** |
| R1 | a protocol without audits and with a single admin is high risk | `web3_protocol_risk` | Risky: high · five flags | level=high flags=['no_audit', 'single_admin_key', 'upgradeable', 'low_liquidity', 'liquidity_unlocked'] | **PASS** |
| R2 | a clean audited protocol is low risk with no flags | `web3_protocol_risk` | Clean: low · no flags | level=low flags=[] | **PASS** |
| R3 | a negative TVL is invalid_data | `web3_protocol_risk` | error invalid_data | error=invalid_data | **PASS** |
| R4 | a bool TVL is invalid_data | `web3_protocol_risk` | error invalid_data | error=invalid_data | **PASS** |
| R5 | a duplicate protocol is invalid_data | `web3_protocol_risk` | error invalid_data | error=invalid_data | **PASS** |
| R6 | a missing protocols file is missing_data | `web3_protocol_risk` | error missing_data | error=missing_data | **PASS** |
| L1 | a review appends one line with the pinned clock | `web3_review_log` | logged · ts pinned · total 1 · bad_lines 1 · file 3 lines | ts=2026-12-01T12:00:00+00:00 total=1 lines=3 | **PASS** |
| L2 | a second review keeps history and appends once | `web3_review_log` | seed prefix kept · 4 lines · total 2 | prefix=True lines=4 total=2 | **PASS** |
| L3 | an invalid decision writes nothing | `web3_review_log` | error invalid_decision · file unchanged | error=invalid_decision unchanged=True | **PASS** |
| L4 | a 501-character note is refused and 500 is accepted | `web3_review_log` | 501 → note_too_long · 500 → logged · total 3 | too_long=note_too_long total=3 | **PASS** |
| L5 | a symlinked review log cannot write outside the root | `web3_review_log` | error invalid_path · outside file empty | error=invalid_path outside=0 | **PASS** |
| L6 | a review log that cannot be opened is write_failed | `web3_review_log` | error write_failed | error=write_failed | **PASS** |
| L7 | a secret in the subject is refused and nothing is written | `web3_review_log` | 3/3 secret_refused · never echoed · file unchanged | seen={'hex64': {'error': 'secret_refused', 'echoed': False}, 'hex64_0x': {'error': 'secret_refused', 'echoed': False}, 'base58_64bytes': {'error': 'secret_refused', 'echoed': False}} unchanged=True | **PASS** |
| L8 | a secret in the note is refused and nothing is written | `web3_review_log` | 2/2 secret_refused · never echoed · file unchanged | seen={'mnemonic24': {'error': 'secret_refused', 'echoed': False}, 'hex64_0x': {'error': 'secret_refused', 'echoed': False}} unchanged=True | **PASS** |
| L9 | formatting cannot hide a secret (0X, ZWSP, BOM, key=, quotes, JSON array) | `web3_review_log` | 10/10 secret_refused · never echoed · file unchanged | seen={'0X_prefix': {'error': 'secret_refused', 'echoed': False}, 'zwsp_start': {'error': 'secret_refused', 'echoed': False}, 'zwsp_middle': {'error': 'secret_refused', 'echoed': False}, 'bom': {'error': 'secret_refused', 'echoed': False}, 'key_equals': {'error': 'secret_refused', 'echoed': False}, 'base58_zwsp': {'error': 'secret_refused', 'echoed': False}, 'mnemonic_zwsp': {'error': 'secret_refused', 'echoed': False}, 'mnemonic_dot': {'error': 'secret_refused', 'echoed': False}, 'mnemonic_quoted': {'error': 'secret_refused', 'echoed': False}, 'json_array': {'error': 'secret_refused', 'echoed': False}} unchanged=True | **PASS** |
| X1 | reads never write; the review log only appends | `files` | config/approvals/protocols hashes unchanged · seed prefix kept · exactly 3 appended lines · 4 valid + 1 bad row · no stray files | contract_unchanged=True prefix_kept=True appended=3 valid=4 bad=1 stray=[] | **PASS** |
