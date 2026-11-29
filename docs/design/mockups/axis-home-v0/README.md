# AXIS Home mockup v0 (approved)

**Approved by Owner:** 2026-11-29

- Open `index.html` in a browser.
- Design spec: [`../../AXIS-HOME-DESIGN-v0.md`](../../AXIS-HOME-DESIGN-v0.md)

## Screenshots

| File | State |
|:--|:--|
| `screenshots/dark.png` | Dark, sidebar expanded, right panel open |
| `screenshots/light.png` | Light, sidebar expanded, right panel open |
| `screenshots/dark-sidebar-collapsed.png` | Dark, icon rail, right panel open |
| `screenshots/dark-panel-closed.png` | Dark, right panel closed |
| `screenshots/app-dark.png` | Phase 1 app at `/` — dark |
| `screenshots/app-light.png` | Phase 1 app at `/` — light |
| `screenshots/phase2-dark.png` | Phase 2 data-wired home — dark |
| `screenshots/phase2-light.png` | Phase 2 data-wired home — light |
| `screenshots/phase3-terminal-dark.png` | Phase 3 read-only status terminal — dark |
| `screenshots/phase3-terminal-light.png` | Phase 3 read-only status terminal — light |
| `screenshots/phase3-browser-dark.png` | Phase 3 local page launcher — dark |

## Try

- Theme toggle: bottom-left of the sidebar.
- Sidebar collapse: chevron at the top-right of the sidebar.
- Right panel: top-right button, or close inside the panel.
- Tabs: output / files / terminal / browser / inspect.
- Composer: type and press Enter to see a demo output.

> Static mockup only. No backend or data wiring.
>
> **Phase 1:** `/` in `solocorp_app` now serves this layout statically; `/chat`, `/modules`, `/tasks`, `/settings` remain available.
> **Phase 2:** home is data-wired (modules/health, provider, registry, task history; composer posts to `/chat`).
> **Phase 3:** read-only status terminal, local page launcher, 10s live refresh, a11y basics. Embedded browser iframe awaits a CSP/`X-Frame-Options` decision.
