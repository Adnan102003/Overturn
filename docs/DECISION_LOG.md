# Overturn — Decision Log

| # | Decision | Rationale |
| --- | --- | --- |
| D-01 | Dual DB strategy (SQLite WAL default + PostgreSQL/pgvector Docker) | Detected 7.89 GB RAM (~0.8 GB free) with no local PostgreSQL or Docker. SQLite gives zero-setup verified execution; PostgreSQL+pgvector runs in Docker Compose. |
| D-02 | Three explicit operating modes (`lightweight_demo`, `deterministic_test`, `real_ai`) | Prevents misrepresenting deterministic CPU outputs as real neural LLM inference while keeping the entire system runnable without multi-GB weights. |
| D-03 | Stdlib PBKDF2-HMAC-SHA256 & HS256 JWT tokens | Zero C-extension build failures on Windows Python 3.14.7. |
| D-04 | Pure-stdlib DOCX/HTML/CSV/JSON parsers + `pypdf` | Safe, fast, minimal footprint, zip-bomb cap (20 MB XML). |
| D-05 | Zero-build standalone HTML/JS console served by FastAPI alongside full React+TS+Vite+Tailwind source | Node.js is not installed locally; standalone console gives an immediately runnable, database-backed live UI while `apps/web` stays ready for `npm install && npm run build`. |
| D-06 | Immutable `original_text` + versioned `answer_versions` | Never silently overwrite historical answers; all revisions preserve audit trail. |
| D-07 | Mandatory document ACL check before retrieval, alert listing, and notifications | Prevents restricted document leakage via invalidation alerts. |
| D-08 | Separate `dev` / frozen `test` splits + synthetic label | Preserves research integrity and prevents overclaiming. |
