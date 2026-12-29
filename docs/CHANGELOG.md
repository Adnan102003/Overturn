# Changelog

## v0.1.0-lightweight-rc1 (Final Release Audit) — 2026-12-28
- Completed full static, handler, route, 5×5 defeater/verdict matrix, and scaling OS RSS/compute audit via `scripts/release_audit.py`.
- Verified **0 syntax errors**, **0 TODOs**, **0 bare excepts**, **0 missing UI handlers**, **0 missing API routes** across 67 OpenAPI paths and 91 Python files.
- Verified scaling RSS stays flat: 10→100 docs / 5→50 answers / 25→250 defeaters grew RSS only `+8.02 MB` (`95.93` → `103.95 MB`).
- Cleaned 27 cache directories (`__pycache__`, `.pytest_cache`) while preserving all source code and research evidence.
- Packaged clean local release archive: `dist/overturn-v0.1.0-lightweight-release.zip` (166 files, 475.4 KB).

## v0.1.0 (Ultra-Lightweight CPU-First Optimization) — 2026-12-28
- SQLite + FTS5 primary DB, Win32 RSS profiler, lazy single-slot model loader, adaptive tiered verification, `overturn_challenge_v3` (**2.03% verifier calls**, 69% fewer than BM25), upgraded 40.5 KB zero-build console, 31/31 tests passing.
