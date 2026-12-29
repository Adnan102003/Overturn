# Overturn — Security Model

## Defense-in-Depth Controls
- **Authentication:** PBKDF2-HMAC-SHA256 (210,000 iterations, random 16-byte salt) password hashing; HS256 JWT access tokens with expiration & JTI; opaque refresh tokens stored as SHA-256 hashes with rotation & revocation on logout or password change.
- **Authorization & Isolation:** Four RBAC roles (`admin`, `workspace_manager`, `analyst`, `viewer`), enforced per endpoint and scoped by `workspace_id`. Cross-workspace access returns HTTP `403`.
- **Document-Level ACLs Before Alerting:** `can_user_read_document` runs BEFORE retrieval, BEFORE alert listing, and BEFORE notification dispatch. Users without read access to a `restricted`/`confidential` document never receive alerts revealing its text.
- **Upload Safety:** Extension allow/block lists (`.exe`, `.ps1`, `.sh`, `.js`, etc. rejected), size limits (`OVERTURN_MAX_UPLOAD_MB`), filename sanitization, resolved path-traversal checks, DOCX XML size cap (20 MB) against zip bombs.
- **Prompt Injection Defense:** Uploaded document content is treated strictly as untrusted data. Regex heuristics flag injection phrases into metadata; `fence_untrusted_text` wraps retrieved chunks and escapes closing delimiters before passing to LLMs.
- **API Protections:** Sliding-window rate limiting (`X-RateLimit-Remaining`), alert flooding cap per incoming document (`OVERTURN_ALERT_RATE_LIMIT_PER_DOC`), idempotency keys, security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`).
- **Audit & Secret Redaction:** Automatic JSON log redaction for `password`, `secret`, `token`, `authorization`, `api_key`, `Bearer`, and `ovt_` tokens. API keys are returned ONCE upon creation and stored only as SHA-256 hashes.

## Known Security Gaps
- In-memory rate limiter resets on restart and is single-process (use Redis/gateway in multi-replica deployments).
- CSRF tokens are unnecessary for header-borne Bearer/API-key auth, but would be required if switching to cookies.
- No automated malware/AV scanning on uploaded binaries.
