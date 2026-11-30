# marketing/ — CMO data contract (D2)

Source of truth for brand and channel numbers. Tools read these files; a
missing or invalid file is `missing_data` / `invalid_data`, never a guess.

| File | Tracked? | Purpose |
|:--|:--:|:--|
| `brand.json` | ✅ git | positioning, value props, voice, links |
| `metrics.json` | ✅ git | per-channel reach / engagement / leads / spend / revenue |
| `briefs/` | ❌ gitignored | briefs the CMO issues to Content |
| `experiments.jsonl` | ❌ gitignored | append-only experiment log |

## brand.json

```jsonc
{
  "name": "SoloCorp OS",
  "positioning": "",              // Owner fills; empty means "not configured"
  "value_props": [],
  "voice": { "attributes": [], "avoid": [] },
  "links": []
}
```

## metrics.json

```jsonc
{ "channels": [
  { "name": "seo", "reach": 1000, "engagement": 50,
    "leads": 10, "spend_usd": 0, "revenue_usd": 0 }
] }
```

## Audience insight (required in every brief)

`state` · `resistance` · `proof` · `angle` — the four fields the Content team
needs before producing anything. No dark patterns: no fake urgency, no claims
that cannot be shown.
