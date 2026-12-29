# Overturn — Known Limitations (Ultra-Lightweight Edition)

1. **Deterministic CPU mode by default:** Real neural inference (compact ONNX `bge-small-en-v1.5` / `nli-deberta-v3-small` or Ollama) is optional and NOT installed on this 7.89 GB RAM (~0.86 GB free) machine. Deterministic verification is clearly tagged `is_real_ai=False`.
2. **Optional React/Vite & Playwright E2E:** Node.js/npm/Playwright are not installed locally, so live browser automation and React bundling were not executed. The primary zero-build HTML/CSS/JS console IS verified via FastAPI (`200 OK`, 40.5 KB).
3. **Optional PostgreSQL + `pgvector` & Docker:** Retained as enterprise config, **not executed live** locally. Primary database is verified **SQLite + FTS5**.
4. **Synthetic benchmarks only:** `overturn_smoke_v1`, `overturn_challenge_v2`, and `overturn_challenge_v3` are synthetic and not human-validated. `HoH`, `StreamingQA`, and `TimelyQABench` are not downloaded.
5. **No OCR for scanned PDFs** and single-process in-memory rate limiter.
