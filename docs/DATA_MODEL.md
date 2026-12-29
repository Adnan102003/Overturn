# Overturn — Data Model (38 Normalized Tables)

Defined in [models.py](file:///d:/PERSONAL%20PROJECTS/Overturn/packages/core/models.py) and migrated via [0001_initial_schema.py](file:///d:/PERSONAL%20PROJECTS/Overturn/alembic/versions/0001_initial_schema.py).

## Table Groups
1. **Identity, RBAC & Workspaces:** `roles`, `users`, `user_sessions`, `workspaces`, `workspace_memberships`
2. **Knowledge Base & ACLs:** `collections`, `documents`, `document_versions`, `document_chunks`, `chunk_embeddings`, `document_permissions`
3. **RAG & Revision History:** `conversations`, `questions`, `answers`, `answer_versions`
4. **Claims & Defeater Index:** `claims`, `claim_evidence`, `claim_dependencies`, `defeaters`, `defeater_versions`, `defeater_embeddings`
5. **Monitoring & Alerts:** `matching_candidates`, `verification_results`, `impact_events`, `alerts`, `user_verdicts`, `notifications`, `non_hit_audits`
6. **Operations & Research:** `background_jobs`, `model_configurations`, `benchmark_datasets`, `benchmark_cases`, `experiments`, `benchmark_results`, `api_credentials`, `audit_logs`, `system_settings`, `idempotency_keys`

All tenant records include `workspace_id` foreign keys and indexes to enforce workspace isolation. All foreign keys enforce referential integrity (`PRAGMA foreign_keys=ON` in SQLite; native in PostgreSQL).
