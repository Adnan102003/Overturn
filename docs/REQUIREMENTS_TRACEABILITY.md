# Overturn — Requirements Traceability Matrix

| Module | Requirement | Implementation | Verification |
| --- | --- | --- | --- |
| A | Auth, RBAC, Workspaces | `apps/api/routers/auth.py`, `workspaces.py`, `packages/security/*` | `test_api_workflow.py`, `test_security.py` |
| B | Knowledge Base & Versions | `apps/api/routers/documents.py` | `test_api_workflow.py`, `test_security.py` |
| C | Ingestion & Chunking | `packages/ingestion/*` | `test_core_pipeline.py` |
| D | Hybrid RAG & Citations | `packages/retrieval/*`, `apps/api/routers/rag.py` | `test_api_workflow.py`, `seed_demo.py` |
| E | Claim Extraction & Graph | `packages/claims/*`, `apps/api/routers/claims.py` | `test_core_pipeline.py` |
| F | Defeater Compiler & Index | `packages/defeaters/compiler.py`, `index.py` | `test_core_pipeline.py`, `seed_demo.py` |
| G | Reverse Retrieval & Audit | `packages/defeaters/reverse_retrieval.py` | `test_api_workflow.py`, `seed_demo.py` |
| H | Verifier & NLI | `packages/verifier/engine.py` | `test_core_pipeline.py` |
| I | Impact Propagation | `packages/claims/graph.py` | `test_core_pipeline.py` |
| J | Permission-Safe Alerts | `packages/monitoring/*`, `apps/api/routers/alerts.py` | `test_security.py`, `seed_demo.py` |
| K | Answer Revision History | `packages/verifier/reviser.py`, `apps/api/routers/rag.py` | `test_api_workflow.py` |
| L | Research & 8 Baselines | `research/datasets/*`, `research/benchmarks/*`, `apps/api/routers/research.py` | `test_research.py` |
| M | External Integration APIs | `apps/api/routers/integrations.py`, `scripts/integration_example.py` | `test_api_workflow.py` |
| N | Administration & Jobs | `apps/api/routers/admin.py`, `apps/api/services/worker.py` | Live API & unit checks |
| UI | Web Console + React/TS | `apps/web/standalone/index.html` (verified live) & `apps/web/src/*` (unbuilt locally due to missing Node.js) | Standalone console HTML served by FastAPI |
