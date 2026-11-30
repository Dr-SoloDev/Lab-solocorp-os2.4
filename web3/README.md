# web3/ — Web3 data contract (D2)

Source of truth for on-chain review. Tools read these files and answer from
them; a missing or invalid file is `missing_data` / `invalid_data`, never a
guess. **No private keys, seed phrases or mnemonics — ever.** Addresses are
public identifiers; anything that looks like a secret is refused and never
echoed back.

| File | Tracked? | Purpose |
|:--|:--:|:--|
| `config.json` | ✅ git | allowed chains, per-transaction cap, blocked/known selectors, spender allowlist |
| `accounts.json` | ✅ git | public addresses with labels (no secrets) |
| `approvals.json` | ✅ git | token approvals a human exported, for review |
| `protocols.json` | ✅ git | protocol facts a human confirmed (audits, admin key, upgradeability, TVL) |
| `reviews.jsonl` | ❌ gitignored | append-only review log written by `web3_review_log` |

## config.json

```jsonc
{
  "chains": {
    "ethereum": { "chain_id": 1, "format": "evm" },
    "solana":   { "chain_id": null, "format": "base58" }
  },
  "max_value_usd": 100,
  "blocked_selectors": { "0xa22cb465": "setApprovalForAll" },
  "known_selectors": { "0x095ea7b3": "approve", "0xa9059cbb": "transfer" },
  "spender_allowlist": []
}
```

## approvals.json

```jsonc
{ "approvals": [
  { "chain": "ethereum", "token": "USDC",
    "token_address": "0x…", "spender": "0x…", "spender_label": "Uniswap",
    "allowance": "unlimited",              // or an integer string/number
    "updated_at": "2026-11-30T00:00:00+00:00" }
] }
```

## protocols.json

```jsonc
{ "protocols": [
  { "name": "Example", "chain": "solana", "tvl_usd": 1000000,
    "audits": [{ "auditor": "X", "date": "2026-01-01" }],
    "admin_key_type": "multisig",          // multisig | single | none | unknown
    "upgradeable": false, "liquidity_locked": true }
] }
```

## Hard stops

Secret refusal applies to every text field the tools accept, including the
review log's subject and note: a key or seed phrase is never echoed and never
written to `reviews.jsonl`.

No signing, no broadcasting, no RPC, no custody, no deployment, no investment
advice. Every response carries `requires_human_review: true`; preflight is an
advisory decision, not a transaction.
