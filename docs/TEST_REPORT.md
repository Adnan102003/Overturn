# Overturn — Test Report (Ultra-Lightweight Edition)

- **Date:** 2026-12-28
- **Environment:** Windows 11, Python 3.14.7, **SQLite + FTS5** (WAL + FK pragmas), AMD Ryzen 12 logical cores, 7.89 GB RAM (~0.86 GB free).

| Suite | Passed | Failed | Skipped | Blocked | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| Unit Tests (`tests/unit/`) | 18 | 0 | 0 | 0 | `test_core_pipeline.py` (7) + `test_db_and_jobs.py` (6) + `test_lightweight_features.py` (5: SQLite FTS5 chunk/defeater BM25 & isolation, Win32 RSS/Peak Working Set, lazy single-slot model loader & unload, adaptive Tier-0/1/2 escalation, challenge v3 integrity) |
| Integration Tests (`tests/integration/`) | 7 | 0 | 0 | 0 | Full E2E lifecycle, external API keys & idempotency, password change revokes refresh sessions, RBAC, versioning/duplicates/archival, claim dependency propagation, capabilities & insufficient evidence |
| Security Tests (`tests/security/`) | 4 | 0 | 0 | 0 | Auth 401, cross-workspace 403, confidential alert non-leakage, blocked uploads, prompt injection & escaping, log redaction |
| Research Tests (`tests/research/`) | 2 | 0 | 0 | 0 | Full 400Q/2,000-doc checksum reproducibility + 8-baseline smoke runner |
| **Total Pytest** | **31** | **0** | **0** | **0** | `31 passed, 1 warning in 18.18s` (up from 15 -> 26 -> 31) |
| OS RSS & Latency Profiler | 1 | 0 | 0 | 0 | Idle RSS **`93.28 MB`**, post-demo Peak Working Set **`101.40 MB`**, startup **`315.1 ms`**, `/health` **`15.88 ms`**, `/ready` **`11.17 ms`**, demo E2E **`349.9 ms`** |
| Challenge Benchmarks (`v2`, `v3`) | 2 | 0 | 0 | 0 | `v3`: **2.03% verifier calls** (219/10,800), highest recall (`0.667`), 100% candidate recall |
| Optional Compact ONNX / Ollama | 0 | 0 | 0 | 1 | **Not installed locally** (0.86 GB free RAM) |
| Optional React/Vite & Playwright E2E | 0 | 0 | 0 | 1 | **Blocked:** Node.js/npm/Playwright not installed locally |
| Optional Live PostgreSQL + `pgvector` | 0 | 0 | 0 | 1 | **Blocked:** Docker/PostgreSQL not installed locally |

## Bugs Fixed in This Pass
1. **64-bit Win32 handle truncation (`0xc0000008`)** in `packages/core/memory.py`: added explicit `argtypes`/`restype` (`wintypes.HANDLE`) for `GetCurrentProcess` & `GetProcessMemoryInfo`.
2. **Windows temp SQLite file lock** in `scripts/profile_runtime.py`: added `dispose_engine(db_url)` in `finally`.
3. **Misplaced `%20` path files** corrected cleanly into `d:\PERSONAL PROJECTS\Overturn`.
