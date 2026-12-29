# Overturn v0.1.0-lightweight-rc1 — Real Browser Manual / Interactive Test Report

- **Target URL:** `http://127.0.0.1:8000/`
- **UI Served:** Zero-build standalone console (`apps/web/standalone/index.html`, `44,382` bytes post-fix)
- **Browser Engine:** Real Google Chrome (`--headless=new`) via Chrome DevTools Protocol (CDP)
- **Viewport Sizes Tested:** Desktop `1280×800`, Mobile `375×812` (2× DPR)
- **Console Errors / Uncaught JS Exceptions:** `0` / `0`
- **Unexpected HTTP `>= 400`:** Initial pass had `/favicon.ico` `404` (**FIXED** post-fix: `0` 404s); remaining `401` (invalid login test) and `403` (admin routes for `workspace_manager`) were expected.

## 1. Interactive View & Workflow Coverage

| Page / Workflow | Status | Observations | Screenshot |
| --- | --- | --- | --- |
| Auth / Login & Register | PASS | Invalid credentials show `Invalid email or password.`; registration logs in & creates workspace | `01_auth_login.png` |
| Overview Dashboard | PASS | KPI cards, active mode pill, RSS pill, demo loader, quick nav buttons | `02_overview_initial.png`, `04_overview_after_demo.png` |
| Load Synthetic Demo | PASS | Ingested 5 docs, 2 answers, 3 claims, 15 defeaters; redirected to Alert Inbox | `03_alert_inbox_fixed.png` |
| Alert Inbox | PASS (post-fix) | Initially showed 4 alerts (1 false positive) + `<pre>` scrollbar + no Apply button. Post-fix: 3 accurate alerts, wrapping `<pre>`, working `Apply Revision` button | `03_alert_inbox.png`, `03_alert_inbox_fixed.png` |
| Knowledge Base | PASS (API/view) | Displays document table, authority, access, status. *Gap: no search/preview/version/delete controls in standalone UI* | `05_knowledge_base.png` |
| Upload Document (Text & File) | PASS | Text form ingested doc, auto-triggered reverse monitoring, showed alert count toast | — |
| Ask AI (RAG) | PASS | Returned grounded extractive answer with `[1]`, `[2]` citations, claims/defeaters count | `09_ask_ai_result.png` |
| Watched Answers & Version History | PASS (post-fix) | `Inspect` renders `Answer Versions`; `Apply Revision` produced `v2 (approved)` preserving `v1 (approved)` | `13_answers_v2_history.png` |
| Claim Explorer | PASS | Claims table displays text, entity, attribute, value, scope, lifecycle state | — |
| Defeater Explorer | PASS | All 5 defeater type KPI cards (`COUNTEREXAMPLE`, `EXCEPTION`, `NEW_LIST_MEMBER`, `NEW_VALUE`, `SCOPE_CHANGE`) & table | `06_defeater_explorer.png` |
| Dependency Graph | PASS | Displays claim nodes & lifecycle badges (`3 nodes, 0 edges` in demo) | `07_dependency_graph.png` |
| Research Benchmarks Dashboard | PASS | Clean empty state & Smoke/Full benchmark trigger buttons | `08_research_dashboard.png` |
| Developer API Keys | PASS | Workspace API key management view renders cleanly | — |
| Background Jobs (non-admin) | PASS (expected 403) | Clean message: `Admin role required to inspect global background jobs.` | — |
| Audit Logs (non-admin) | PASS (expected 403) | Clean message: `Admin role required to view global audit logs.` | — |
| Administration (non-admin) | PASS (expected 403) | Clean message: `Administrator role required.` | — |
| System Profile & Settings | PASS | Live Process RSS (`79.91 MB`), Peak WS (`99.89 MB`), Host Free RAM (`1.03 GB`), Light/Dark theme toggle works | `10_settings_dark_mode.png` |
| Help & Documentation | PASS | Overview of 5 defeater types and OpenAPI link | — |
| Stored XSS Escaping | PASS | Uploaded `<img src=x onerror=window.__xss=1>` and `<script>` payload; `window.__xss === 0` | — |
| Responsive Mobile (`375×812`) | PASS (post-fix) | Initially hid sidebar with no menu button. Post-fix: `Menu` button opens full slide-out drawer | `11_mobile_375px.png`, `11_mobile_375px_fixed.png`, `12_mobile_drawer_open.png` |
| Sign Out | PASS (post-fix) | Returns to auth screen and now revokes server-side `refresh_token` via `POST /api/v1/auth/logout` | — |

## 2. Screenshot Inventory (`docs/screenshots/`)

1. `01_auth_login.png` — Login / Registration screen
2. `02_overview_initial.png` — Overview Dashboard (empty workspace)
3. `03_alert_inbox.png` — Alert Inbox (pre-fix: shows BUG-07 false positive & `<pre>` scrollbar)
4. `03_alert_inbox_fixed.png` — Alert Inbox (post-fix: 3 alerts, wrapped `<pre>`, `Apply Revision` button)
5. `04_overview_after_demo.png` — Overview Dashboard after demo seeding
6. `05_knowledge_base.png` — Knowledge Base document list
7. `06_defeater_explorer.png` — Defeater Index Explorer (all 5 categories)
8. `07_dependency_graph.png` — Claim Dependency Graph
9. `08_research_dashboard.png` — Research Benchmarks & 8-Baseline Evaluation
10. `09_ask_ai_result.png` — Ask AI grounded response with citations
11. `10_settings_dark_mode.png` — Settings & live memory stats in Dark Mode
12. `11_mobile_375px.png` — Mobile `375×812` (pre-fix: no navigation menu)
13. `11_mobile_375px_fixed.png` — Mobile `375×812` (post-fix: `Menu` button visible)
14. `12_mobile_drawer_open.png` — Mobile `375×812` slide-out navigation drawer open
15. `13_answers_v2_history.png` — Watched Answers showing `v2 (approved)` and preserved `v1 (approved)`

## 3. Standalone Console Gaps Noted (Not Implemented in Zero-Build HTML)

- Knowledge Base UI lacks search input, document preview dialog, version history view, and delete/archive buttons (all backend APIs exist and passed API tests).
- No UI dialog for creating new workspaces or editing user profile / changing password (backend APIs exist).
- Mobile navigation drawer closes on navigation selection, but lacks an explicit close `×` button or backdrop click handler.
- Non-admin users see role-gated notices on Admin/Jobs/Audit views cleanly; full Admin UI verification was performed via API tests.
