# Overturn — System Architecture

```mermaid
flowchart LR
  U[User / External RAG] --> API[FastAPI API Layer]
  API --> AUTH[Auth, RBAC & Document ACLs]
  API --> ING[Ingestion Pipeline]
  API --> RAG[Hybrid RAG Engine]
  ING --> CHUNKS[(Document Chunks & Embeddings)]
  RAG --> CHUNKS
  RAG --> CLM[Claim Extractor]
  CLM --> DEF[Defeater Compiler]
  DEF --> IDX[(Defeater Index)]
  ING --> REV[Reverse Retrieval Engine]
  REV --> IDX
  REV --> VER[Evidence Verifier & NLI]
  VER --> PROP[Impact Propagation Graph]
  PROP --> ALT[Permission-Safe Alerts]
  ALT --> RVS[Revision Builder & History]
  API --> JOB[Persistent Job Queue & Worker]
  API --> RES[Research Benchmark & 8 Baselines]
```

## Database Dual-Mode Strategy
- **Local Zero-Setup Default:** SQLite (WAL mode, foreign keys enabled, JSON vectors with exact cosine similarity + BM25Okapi lexical scorer).
- **Production / Docker Mode:** PostgreSQL 16 + `pgvector` extension (`docker-compose.yml`), managed via Alembic (`0001_initial_schema`).

## Operating Modes
1. `lightweight_demo`: CPU-friendly deterministic lexical-semantic engine (<150 MB RAM, zero external downloads).
2. `deterministic_test`: Predictable test adapters used by `pytest`.
3. `real_ai`: Local Ollama LLM (`llama3.2:3b` etc.) + optional Sentence-Transformers embeddings, with automatic fallback disclosure when unreachable.
