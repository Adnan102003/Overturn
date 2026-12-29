# Overturn — Product Requirements Document

## Core Modules (A–N)
- **A. Auth & Users:** Registration, login, logout, PBKDF2 hashing, HS256 JWT + refresh rotation, password change, profile, RBAC (`admin`, `workspace_manager`, `analyst`, `viewer`), workspaces & memberships.
- **B. Knowledge Base:** Upload (single/multi/text), collections, metadata, preview, search, versioning, replacement, archival, deletion, duplicate detection, authority/effective/publication dates, document-level ACLs. Supports PDF, TXT, Markdown, DOCX, CSV, JSON, HTML.
- **C. Ingestion Engine:** Safe parsing, normalization, chunking with overlap, SHA-256 hashing, deduplication, embedding, keyword tokenization, background jobs with retries & idempotency.
- **D. Standard RAG:** Hybrid BM25 + dense vector RRF retrieval, metadata & permission filtering, citations, conversations, watched answers, insufficient-evidence handling.
- **E. Claim Extraction:** Atomic claims with entity, attribute, value, scope, temporal info, absence flag, evidence offsets, provenance, dependencies, uncertainty notes.
- **F. Defeater Compiler:** Typed defeaters (`NEW_VALUE`, `EXCEPTION`, `SCOPE_CHANGE`, `NEW_LIST_MEMBER`, `COUNTEREXAMPLE`), keywords, hypothetical evidence, embeddings, dedup, versioning, cost tracking.
- **G. Reverse Retrieval:** Incoming chunk -> hybrid search over stored defeaters, ranking, budget caps, permission filtering, random non-hit audit.
- **H. Evidence Verification:** Heuristic NLI pre-filter + optional Ollama LLM, exception/scope/override/numeric/authority/jurisdiction/temporal checks, structured verdicts (`OVERTURNS`, `NARROWS`, `EXTENDS`, `UNRELATED`, `UNCERTAIN`), human review & false-positive feedback.
- **I. Impact Propagation:** Cycle-safe BFS traversal over `ClaimDependency`, cascading state updates, severity classification, graph API.
- **J. Alerts & Notifications:** Deduplicated, rate-limited, permission-safe alert inbox, unread counts, ack/dismiss/verdict, in-app notifications.
- **K. Answer Revision:** Preserves `original_text` and all `AnswerVersion` rows, side-by-side diffs, propose/approve/restore workflow.
- **L. Research & Evaluation:** Dataset registry, synthetic generator (400 Q / 2,000 docs / >=100 indirect), 8 baselines, metrics, ablations, raw JSON export.
- **M. Developer Integration Layer:** API keys, idempotency keys, `/api/v1/integrations/*` endpoints, OpenAPI, Python integration script.
- **N. Administration:** User/workspace management, health/readiness, jobs & retries, model configs, audit logs, telemetry, settings.
