# Overturn v0.1.0-lightweight-rc1 — Performance & RAM Test Report

- **Date:** 2026-12-30
- **Hardware:** Windows 11, AMD Ryzen (12 logical cores), **`7.89 GB` total RAM** (`0.72–1.44 GB` free during test runs), CPU-only, no GPU.
- **Measurement Method:** Win32 `GetProcessMemoryInfo` (`rss_mb`, `peak_working_set_mb`, `private_bytes_mb`), `time.perf_counter()`, `time.process_time()`, SQLite file size on disk.

## 1. Cold-Start Single-Process Runtime Profile (`python -m scripts.profile_runtime`)

| Metric | Measured Value |
| --- | ---: |
| Application Startup | `256.5 ms` |
| `/api/v1/health` Latency | `13.68 ms` |
| `/api/v1/ready` Latency | `10.00 ms` |
| Root Web Console `/` (`44,382` bytes) | `75.20 ms` |
| Full Synthetic Demo E2E (5 docs, 2 answers, 3 claims, 15 defeaters, alerts) | `278.0 ms` |
| **Idle Process RSS** | **`94.31 MB`** (`77.72 MB` private bytes) |
| **Post-Demo RSS / Peak Working Set** | **`102.32 MB`** (`84.33 MB` private bytes) |
| Live Uvicorn Server RSS (observed in Chrome topbar / Settings) | `72.66–79.91 MB` (`99.89 MB` peak) |

## 2. Scaling Benchmark: 10 → 100 → 500 → 1,000 Documents (`perf_scaling.py`)

Isolated temporary SQLite + FTS5 databases (`lightweight_demo` mode, `18` concurrent read requests across 6 threads per tier).

| Docs | Ans / Defeaters | Ingest Total / Per Doc | Throughput | CPU Time (Ingest) | Ask + Compile / Q | Incoming Monitor (Rev. Ret. + Verify + Alert) | 18 Concurrent Reqs | Error Rate | DB Size | Peak Working Set |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **10** | 5 / 50 | `256.6 ms` / `25.66 ms` | `38.97 docs/s` | `281.2 ms` | `86.16 ms` | `200.07 ms` (10 cand, 1 alert) | `310.8 ms` | `0.0%` | `1.07 MB` | **`107.19 MB`** |
| **100** | 10 / 100 | `2,317.5 ms` / `23.17 ms` | `43.15 docs/s` | `2,343.8 ms` | `105.72 ms` | `156.36 ms` (15 cand, 1 alert) | `310.1 ms` | `0.0%` | `2.32 MB` | **`111.80 MB`** |
| **500** | 25 / 250 | `11,236.5 ms` / `22.47 ms` | `44.50 docs/s` | `11,015.6 ms` | `242.39 ms` | `232.14 ms` (15 cand, 1 alert) | `533.3 ms` | `0.0%` | `6.42 MB` | **`124.36 MB`** |
| **1,000** | 25 / 250 | `24,510.3 ms` / `24.51 ms` | `40.80 docs/s` | `23,875.0 ms` | `432.71 ms` | `232.28 ms` (15 cand, 1 alert) | `578.4 ms` | `0.0%` | `10.52 MB` | **`138.77 MB`** |

### RSS Progression Within Each Tier
- **10 docs:** Idle `99.12` → After Ingest `100.61` → After Ask `102.66` → After Monitor `103.78` → Final `106.99 MB`
- **100 docs:** Idle `104.50` → After Ingest `105.80` → After Ask `107.93` → After Monitor `108.12` → Final `111.59 MB`
- **500 docs:** Idle `107.07` → After Ingest `108.41` → After Ask `118.78` → After Monitor `120.21` → Final `124.15 MB`
- **1,000 docs:** Idle `116.67` → After Ingest `118.37` → After Ask `130.94` → After Monitor `132.21` → Final `135.04 MB`

*(Note: sequential tiers ran inside one Python interpreter process, so `rss_idle_mb` grew slightly due to Python allocator arena retention; a fresh cold-start server measures `94.31 MB` idle RSS.)*

## 3. Key Findings & Bottlenecks

- **Lightweight RAM goal met decisively:** Even at **1,000 documents / 250 defeaters**, total OS Peak Working Set stayed at **`138.77 MB`** (< 1.8% of the 7.89 GB system RAM) with **zero child model processes** and **zero errors**.
- **Near-constant ingest throughput:** `~40–45 docs/sec` (`~23–25 ms/doc`) across 10 → 1,000 documents.
- **Near-constant incoming monitoring latency:** `156–232 ms` regardless of corpus size (`10` vs `1,000` docs) thanks to bounded reverse retrieval (`budget=15`).
- **Identified scaling bottleneck:** Forward `ask` latency (`hybrid_retrieve()`) grows linearly from `86.2 ms` (10 docs) to `432.7 ms` (1,000 docs) because it loads all active workspace chunks and embeddings into Python memory. Recommended optimization: pre-filter candidates with SQLite FTS5 BM25 before fetching embedding vectors.
- **Heavy generative LLMs NOT tested:** Host free RAM ranged from `0.72 GB` to `1.44 GB`; local Ollama 3B–8B models were not installed or executed to avoid exhausting system memory.

## 4. Repeated 1,000-Doc Scaling & Compact ONNX Neural Memory (Post-Implementation)

### Repeated Deterministic Mode (`lightweight_demo`, after installing `onnxruntime` / `tokenizers` / `numpy`)
| Docs | Ingest Throughput | Ask + Compile / Q | Incoming Monitor | 18 Concurrent Reqs | DB Size | Peak Working Set | Errors |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **10** | `42.43 docs/s` | `100.16 ms` | `128.70 ms` | `287.0 ms` | `0.98 MB` | `138.29 MB` | `0` |
| **100** | `46.48 docs/s` | `105.79 ms` | `155.42 ms` | `300.2 ms` | `2.33 MB` | `142.80 MB` | `0` |
| **500** | `43.27 docs/s` | `239.30 ms` | `230.72 ms` | `558.0 ms` | `6.44 MB` | `157.60 MB` | `0` |
| **1,000** | `42.63 docs/s` | `418.03 ms` | `227.99 ms` | `649.5 ms` | `10.52 MB` | **`170.87 MB`** | `0` |

### Compact INT8 ONNX Neural Mode (`compact_neural`, Win32 `GetProcessMemoryInfo`)
| Stage | OS RSS | Peak Working Set | Notes |
| --- | ---: | ---: | --- |
| Cold idle (`uvicorn` `/api/v1/health`) | `125.43 MB` | `125.43 MB` | Models lazy-loaded on demand |
| After `bge-small-en-v1.5-int8` embedding (`33.12 MB`) | `146.21 MB` | `146.21 MB` | 384-d cosine verified |
| After swapping to `nli-deberta-v3-small-int8` (`172.71 MB`) | `380.26 MB` | **`402.01 MB`** | **Well below `750 MB` target**; `26–32 ms/pair` warm |
