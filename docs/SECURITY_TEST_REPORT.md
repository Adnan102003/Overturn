# Overturn v0.1.0-lightweight-rc1 — Security Test Report

- **Date:** 2026-12-30
- **Environment:** Isolated temporary SQLite databases & test accounts (`run_qa_suite.py`, `tests/security/test_security.py`, `tests/security/test_regression_qa.py`, real Chrome CDP XSS test). Existing user data was never damaged.

## 1. Security Control Verification Matrix

| Control / Test Case | Status (Post-Fix) | Evidence / Notes |
| --- | --- | --- |
| Unauthenticated API access blocked | PASS | `GET /api/v1/workspaces/{id}/documents` → `401` |
| Expired JWT rejected | PASS | Craft expired HS256 token → `401` |
| `alg=none` JWT rejected | PASS | Unsigned `alg=none` token → `401` |
| Workspace isolation | PASS | Cross-workspace doc/overview access → `403` |
| RBAC enforcement | PASS | Viewer upload → `403`; Viewer/Analyst admin endpoints → `403` |
| Confidential document protection | PASS | Hidden from `GET /documents`, `GET /documents/{id}`, and RAG `/ask` |
| Confidential alert non-leakage (`list`, `ack`, `verdict`, **`dismiss`**) | PASS (BUG-01 fixed) | Previously `dismiss` returned `200` to Analyst! Now `ack=403 verdict=403 dismiss=403` |
| Confidential answer citation protection | PASS (BUG-05 fixed) | Answers citing restricted/confidential docs are now filtered from `GET /answers` & blocked (`403`) on detail/mutations |
| Malicious / blocked file uploads | PASS | `.exe`, `.ps1`, `.sh`, `.bat`, `.zip`, `.js`, `.xyz` rejected with `400` on both `/upload` and **`/replace`** (BUG-03 fixed) |
| Oversized upload streaming cap | PASS (BUG-03 fixed) | `upload_document_file()` reads at most `max_upload_mb + 1` bytes |
| DOCX zip-bomb XML pre-check & capped stream read | PASS (BUG-04 fixed) | Checks `ZipInfo.file_size` and reads capped `20 MB + 1` bytes |
| Path traversal (`../` & sibling prefix collision) | PASS (BUG-02 fixed) | `../evil_ws` and `../uploads_evil` both rejected via `Path.is_relative_to()` |
| Prompt injection defense | PASS | Untrusted data fenced with XML delimiters; injection phrases flagged in `injection_signals` (`Ignore all previous instructions`, `System prompt:`, `You are now a `) |
| SQL injection & FTS5 query injection | PASS | `' OR '1'='1; DROP TABLE documents;--` and FTS5 `OR NEAR/5 (*` handled safely (`200`/`401`/`201`) |
| Stored XSS escaping (real Chrome DOM) | PASS | `<img src=x onerror=window.__xss=1>` and `<script>` neutralized (`window.__xss === 0`); HTML parser strips `<script>` tags |
| Password hashing & strength policy | PASS | `pbkdf2_sha256$210000$...`; weak password (`onlyletters`) rejected (`400`) |
| Refresh token rotation & reuse prevention | PASS | Reuse of rotated refresh token returns `401` |
| Server-side logout revocation (UI + API) | PASS (BUG-08 fixed) | Standalone console now stores & submits `refresh_token` to `/auth/logout`; subsequent refresh returns `401` |
| Sensitive information redaction in audit logs | PASS | Inspected 61 audit log rows — zero passwords or bearer tokens leaked |
| HTTP Security Headers | PASS | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` |
| Developer API Key auth | PASS | Invalid `X-API-Key` → `401`; valid key → `200` |
| Research API authentication, RBAC & workspace isolation | PASS (new) | `tests/security/test_research_rbac.py`: unauth `401`, Viewer run/ablation `403`, Analyst public/full run `403`, path traversal `dataset_name` `400`, cross-workspace read/run/delete `403`, owner delete `200`, rate limit `429` |
| Workspace `unread_alerts` side-channel | PASS (fixed) | `list_workspaces()` now filters unread alert counts through `can_user_read_document()` |

## 2. Hardening Recommendations (Remaining Low/Informational Items)

1. **Production deployment controls:** TLS/HTTPS termination, persistent `OVERTURN_SECRET_KEY` enforcement (currently falls back to ephemeral random secret if `CHANGE_ME`), distributed Redis-backed rate limiting, and `Content-Security-Policy` headers are recommended before any multi-user internet deployment.
2. **Integration API key scope:** `GET /api/v1/integrations/alerts` returns all workspace alerts for a valid workspace API key; document that API keys carry workspace-manager-equivalent alert visibility.
