# Overturn — Final Release Audit (v0.1.0 Lightweight Release)

> **Three Separate Assessments (per Research & Release Integrity Policy):**
> 1. **Software Functionality:** **Verified working (Local Release Candidate)** — 31/31 tests, 91 Python files with 0 syntax errors / 0 TODOs / 0 bare excepts, 0 missing UI handlers, 0 missing API routes across 67 OpenAPI paths, all 5 defeater categories and all 5 verdicts passed.
> 2. **Research Validity:** **`partially_supported` (2/4)** on synthetic `overturn_smoke_v1`; **`unsupported` (1/4)** on synthetic `overturn_challenge_v2` / `v3` (resource-efficiency highlight: **2.03% verifier calls** on `v3`, 69% fewer than `bm25_lexical`, `100%` candidate recall — but `bm25_lexical` tied on indirect recall).
> 3. **Production Readiness:** **NOT production-ready** — optional PostgreSQL+`pgvector`, TLS, distributed rate limiting, live browser automation (Playwright), React/Vite build, compact ONNX/Ollama neural inference, and human-validated external datasets remain unverified.

## Static & Contract Audit (`scripts/release_audit.py`)
Raw JSON: [final_release_audit_metrics.json](file:///d:/PERSONAL%20PROJECTS/Overturn/research/results/final_release_audit_metrics.json)
- Python files scanned: **91** | Syntax errors: **0** | TODO/FIXME/HACK/XXX hits: **0** (excluding audit script regex literal) | Bare `except:`: **0**
- Standalone zero-build UI: **22** JS functions | **14** event handlers checked | **0** missing handlers | **28** API calls checked vs **67** OpenAPI paths | **0** missing routes
- 5/5 Defeater types compiled: `NEW_VALUE`, `EXCEPTION`, `SCOPE_CHANGE`, `NEW_LIST_MEMBER`, `COUNTEREXAMPLE`
- 5/5 Verdicts passed: `OVERTURNS`, `NARROWS`, `EXTENDS`, `UNRELATED`, `UNCERTAIN`

## Scaling OS Memory & Computation Overhead (`win32_GetProcessMemoryInfo`)
| Workload | Defeaters | Ingest + FTS5 | Claim + Defeater Compile | Reverse Retrieval | Verification | OS RSS | Peak WS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 docs / 5 ans | 25 | 68.3 ms | 133.0 ms | 19.93 ms | 1.99 ms | **95.93 MB** | **95.93 MB** |
| 50 docs / 25 ans | 125 | 277.6 ms | 561.3 ms | 77.19 ms | 4.31 ms | **100.37 MB** | **100.37 MB** |
| 100 docs / 50 ans | 250 | 556.8 ms | 1,154.8 ms | 134.72 ms | 3.83 ms | **103.95 MB** | **104.95 MB** |

*(10× workload increase added only **+8.02 MB** RSS.)*

## Compact Semantic Verification Feasibility
- Target machine has **7.89 GB total RAM (~0.84–1.05 GB free)** and no GPU.
- Installing `onnxruntime` + `bge-small-en-v1.5` INT8 (~35 MB) / `nli-deberta-v3-small` INT8 (~140 MB) is **theoretically feasible inside the `< 750 MB` compact AI target** when loaded sequentially via `LazySingleModelSlot`, **NOT installed or executed here** without explicit owner download approval.
- Ollama 3B–8B local LLMs are **NOT recommended** while free RAM remains ~1 GB.

## Local Release Package
- Path: `dist/overturn-v0.1.0-lightweight-release.zip`
- Contents: **166 files** (**475.4 KB** compressed)
- Excluded: `.venv/`, `data/`, `.env`, `dist/`, `node_modules/`, `__pycache__/`, `.pytest_cache/`, `*.db*`, `*.pyc`, `*.log`
