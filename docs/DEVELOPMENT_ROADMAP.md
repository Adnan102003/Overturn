# Overturn — Development Roadmap

- **Phase 0–11 (Completed in v0.1.0):** Monorepo, 38-table schema, Alembic migration, dual DB support, auth/RBAC/ACLs, ingestion, hybrid RAG, claim extraction, Defeater Index, reverse retrieval, verifier, propagation, alerts, revisions, 8-baseline research harness, integration APIs, standalone console, React/TS frontend source, Docker Compose, CI, tests, documentation.
- **Next Milestones:**
  1. Execute full benchmark with real 3B–8B local LLM via Ollama on 16–32 GB / GPU hardware.
  2. Download, verify licenses, and evaluate on HoH, StreamingQA, and TimelyQABench.
  3. Commission independent human validation for the indirect-defeat benchmark (get second reviewer).
  4. Build & run `apps/web` Vite bundle and Playwright E2E suite in a Node.js 20+ environment.
  5. Add OCR pipeline (Tesseract/PaddleOCR) for scanned PDFs and Redis-backed distributed rate limiting.
