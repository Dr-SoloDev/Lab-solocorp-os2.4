# SoloCorp OS — Current State (2026-11-29)

**Scope:** single source of truth for the facts that README, ARCHITECTURE, AGENTS and the PRD link to.
**Snapshot:** docs branch based on `origin/main` at `c3a8988` (PR #55 merged).
**Regenerate inventory:** `python3 scripts/report-doc-counts.py`

---

## 1. What is implemented

| Area | Status | Evidence |
|:--|:--|:--|
| Local app shell / home UI | **Implemented** | `solocorp_app/`; `/`, `/chat`, `/modules`, `/tasks`, `/settings`, `/live` |
| Provider configuration | **Implemented** | `solocorp_app/provider.py`, `/settings/provider`; `tests/test_solocorp_app_provider.py` |
| Module registry UI (health, enable/disable) | **Implemented** | `/modules`, `/api/modules`; `tests/test_solocorp_app_runtime.py` |
| Tracked CEO task path | **Implemented at app level** | `solocorp_app/runtime.py::run_ceo_turn`; `tests/test_solocorp_app_ceo_loop.py` (fake MCP client) |
| Home UI Phase 1–3 | **Implemented** | `docs/design/AXIS-HOME-DESIGN-v0.md`, `solocorp_app/templates/home.html` |
| Read-only status terminal / local page launcher / live refresh | **Implemented** | `/api/home/summary`, `/api/home/terminal`; `home.js` |
| Real Content module end-to-end run | **Not verified** | app-level path is tested with a fake module; a real provider + real Content MCP run is still pending |
| Independent app-shell certification | **Not passed** | department certifications are tracked separately in `profiles/CERTIFICATION-REGISTRY.md` |

> “Tracked task path implemented at app level” means: brief → route → task record → module tool call → terminal status. It does **not** mean the Content Creator module has been certified end-to-end on this host.

## 2. Inventory (tracked tree + `opencode.jsonc`)

| Item | Count |
|:--|:--:|
| Profile directories | **21** (incl. `02-coo`, `cto`) |
| Canonical skills (`skills/@axis/**/SKILL.md`) | **16** |
| OpenCode agent files (`.opencode/agents/*.md`) | **87** |
| Config agents (`opencode.jsonc` → `agents`) | **24** (3 primary: `axis-ceo`, `ceo-turbo`, `coo-kit`) |
| MCP servers (`opencode.jsonc` → `mcp.servers`) | **5** (4 enabled, `stealth-browser` disabled) |
| Pipeline commands (`opencode.jsonc` → `commands`) | **13** |

Canonical config is **`opencode.jsonc` only**. `opencode.json` is retired; historical ADRs may still mention it.

## 3. Certification snapshot

- `content-creator-sek` — D1 + D2 + D3
- `product-produck` — D1 + D2 + D3
- `legal-tulya` — D1 + D2 + D3
- `axis-status MCP` — D1–D4
- App shell — D3 not passed (operational runs, not independent D3/D4)

Source: [`profiles/CERTIFICATION-REGISTRY.md`](../profiles/CERTIFICATION-REGISTRY.md). Do not describe a department as D3/D4 unless the registry says so.

## 4. Explicitly NOT done

- Real Content module E2E with a real provider and real Content MCP (only fake-client tests so far).
- Independent app-shell D3/D4 certification.
- Concat render proof (`render_campaign_with_concat` has never run on this host).
- Degraded publication (NO-GO pending a D1 waiver + real degraded render).
- Full MVP delivery; hosted multi-user service, billing, all departments, full autonomous worker pool.

## 5. Verify

```bash
python3 scripts/report-doc-counts.py
python -m pytest tests/test_solocorp_app_runtime.py tests/test_solocorp_app_boundary.py tests/test_solocorp_app_ceo_loop.py -q
python -m solocorp_app --port 8766   # open http://127.0.0.1:8766/
```

## 6. Related

- Product direction / MVP scope: [`docs/prds/PRD-SOLOCORP-LOCAL-FIRST-MCP-APP-MVP-v1.0.md`](prds/PRD-SOLOCORP-LOCAL-FIRST-MCP-APP-MVP-v1.0.md)
- Home design: [`docs/design/AXIS-HOME-DESIGN-v0.md`](design/AXIS-HOME-DESIGN-v0.md)
- Runtime plan: [`docs/plans/SOLOCORP-APP-LOCAL-RUNTIME-DESIGN-v0.1.md`](plans/SOLOCORP-APP-LOCAL-RUNTIME-DESIGN-v0.1.md)
- Certification registry: [`profiles/CERTIFICATION-REGISTRY.md`](../profiles/CERTIFICATION-REGISTRY.md)
