# finance/ — CFO data contract (D1 → D2)

Source of truth for money numbers. Tools read **only** from these files; a
missing or unreadable file is reported as `missing_data`, never guessed.

| File | Tracked? | Purpose |
|:--|:--:|:--|
| `budget.json` | ✅ git | cash balance, per-department monthly budget, LLM daily cap |
| `subscriptions.json` | ✅ git | recurring vendors and their next due date |
| `expenses.jsonl` | ❌ gitignored | append-only ledger, one JSON object per line |
| `reports/` | ❌ gitignored | generated monthly reports |

## budget.json

```jsonc
{
  "_meta": { "schema_version": 1, "currency": "USD" },
  "cash_balance_usd": 0,
  "departments": { "cto": { "monthly_usd": 0 } },
  "llm": { "daily_usd": 1.0 }
}
```

Seed values are **0 on purpose** until the Owner sets real numbers; a zero
budget yields a `veto` with `no_budget_allocated`, not an invented figure.

## expenses.jsonl

One object per line, append-only (never edit or delete a line; add a correction
line instead):

```json
{"id":"exp-...","ts":"2026-11-30T21:00:00+07:00","dept":"cto","amount_usd":12.5,"category":"api","note":"...","trace_id":"..."}
```

## subscriptions.json

```jsonc
{ "subscriptions": [
  { "vendor": "OpenCode Go", "amount_usd": 20, "cycle": "monthly", "next_due": "2026-12-01", "owner": "cto" }
] }
```

`cycle` is `monthly` or `yearly`; tools normalise yearly to monthly.
