# sales/ — Sales data contract (D2)

Source of truth for pipeline numbers. Tools read **only** these files; a
missing or invalid file is `missing_data` / `invalid_data`, never a guess.

| File | Tracked? | Purpose |
|:--|:--:|:--|
| `pipeline.json` | ✅ git | deals: id, account, stage, amount, owner, next step, email_status, updated_at |
| `signals.json` | ✅ git | the signal catalog the Owner/CMO confirms |
| `targets.json` | ✅ git | monthly target (0 until the Owner sets it) |
| `activities.jsonl` | ❌ gitignored | append-only activity log |

## pipeline.json

```jsonc
{ "deals": [
  { "deal_id": "D-001", "account": "Acme", "stage": "proposal",
    "amount_usd": 2000, "owner": "sales",
    "next_step": "send revised quote", "updated_at": "2026-11-30T12:00:00+00:00" }
] }
```

Stages: `lead` · `qualified` · `proposal` · `negotiation` · `won` · `lost`.
Weights: 0.1 · 0.25 · 0.5 · 0.75 · 1 · 0.

`email_status`: `verified` · `risky` · `guess` · `invalid` · `unknown` (default `unknown`).
`sales_pre_send_check` only passes when the address is `verified`; it never sends.

## activities.jsonl

One object per line (append-only, never edit history):

```json
{"ts":"2026-11-30T12:00:00+00:00","deal_id":"D-001","kind":"call","note":"..."}
```

`kind`: `note` · `call` · `email` · `meeting` · `proposal`.
