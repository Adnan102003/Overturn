# Overturn — Test Strategy

- **Unit Tests (`tests/unit/`):** Document parsers (TXT, MD, CSV, JSON, HTML, DOCX), chunker overlap/offsets, claim extraction & absence detection, all 5 typed defeaters, verifier verdict hierarchy (exception, override, unrelated, authority downgrade, jurisdiction mismatch), dependency graph cycle protection, text diffs, hypergeometric bound.
- **Integration Tests (`tests/integration/`):** Health check, registration, refresh-token rotation & replay rejection, document upload, Ask AI with citations/claims/defeaters, incoming exception circular alert, unrelated bulletin zero false alarms, answer revision propose/approve preserving original text, external integration API with API key & `Idempotency-Key`.
- **Security Tests (`tests/security/`):** Unauthenticated access blocked (`401`), cross-workspace isolation (`403`), confidential document non-leakage in viewer alerts, blocked file extensions rejected (`400`), prompt-injection detection & delimiter escaping, JSON log secret redaction.
- **Research Tests (`tests/research/`):** Full 400Q/2,000-doc benchmark counts, checksum reproducibility, >=100 indirect cases, synthetic label, 8-baseline execution.
- **E2E Browser Tests (`tests/e2e/overturn.spec.ts`):** Playwright spec ready to run once Node.js & Playwright are installed.
