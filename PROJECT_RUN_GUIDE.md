# Overturn — Project Run Guide (Windows PowerShell)

Verified on Windows 11, Python `3.14.7`, `7.89 GB` RAM, CPU-only. Optional tools (Ollama, Docker, PostgreSQL, Node.js) are marked **[OPTIONAL]**.

## 1. Prerequisites

- **Required:** Python `3.11+` (tested on `3.14.7`), Git, `~1 GB` free disk, `~500 MB` free RAM.
- **Optional:**
  - Compact INT8 ONNX neural models (`~206 MB` disk, `~402 MB` peak RAM — **verified locally**)
  - Ollama (`16–32 GB` RAM recommended) **[OPTIONAL / UNVERIFIED]**
  - Docker Desktop (PostgreSQL + `pgvector`) **[OPTIONAL / UNVERIFIED]**
  - Node.js 20+ (React/Vite source in `apps/web/`) **[OPTIONAL / UNVERIFIED]**

## 2. Setup

```powershell
cd "D:\PERSONAL PROJECTS\Overturn"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Generate a secret key for `.env` (`OVERTURN_SECRET_KEY`):
```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 3. Database Migration (SQLite + FTS5 Default)

```powershell
.\.venv\Scripts\alembic.exe upgrade head
```

Head revision: `0002_research_access_control`.

## 4. Operating Modes (`.env`)

| Mode | Configuration | Requirements | Verified Here? |
| --- | --- | --- | --- |
| **`lightweight_demo`** *(default)* | `OVERTURN_MODE=lightweight_demo` | Core `requirements.txt` only (`~94 MB` idle RSS) | Yes |
| **`compact_neural`** *(embeddings + NLI)* | `OVERTURN_MODE=compact_neural` | `onnxruntime`, `tokenizers`, `numpy` + `data/models/` (`~402 MB` peak WS; **not** a generative LLM) | Yes |
| **`real_ai`** *(Ollama LLM)* | `OVERTURN_MODE=real_ai` | Ollama running locally | Optional / Unverified |

To enable `compact_neural`:
```powershell
.\.venv\Scripts\python.exe -m pip install onnxruntime tokenizers numpy
.\.venv\Scripts\python.exe -m scripts.download_compact_models
```
Then set `OVERTURN_MODE=compact_neural` in `.env`.

## 5. Start & Stop

```powershell
# Start API + Zero-Build Web Console
.\scripts\start.ps1

# Stop background Overturn processes
.\scripts\stop.ps1
```

- **Web Console:** http://127.0.0.1:8000/
- **OpenAPI Docs:** http://127.0.0.1:8000/docs
- **Health & Mode Disclosure:** http://127.0.0.1:8000/api/v1/health
- **Hardware & ONNX Probe:** http://127.0.0.1:8000/api/v1/system/capabilities

## 6. Create Admin Account (Optional)

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin --email admin@example.org --name "Platform Admin"
```

## 7. Run the 5-Minute Demo

- **Web UI:** Sign in → click **Load Synthetic Demo Scenario** (see [DEMO_SCRIPT.md](DEMO_SCRIPT.md)).
- **CLI:**
  ```powershell
  .\scripts\demo.ps1
  ```

## 8. Run Tests & Benchmarks

```powershell
# Automated test suite (40 tests)
.\scripts\test.ps1

# Fast smoke benchmark (80 Q / 240 docs)
.\.venv\Scripts\python.exe -m research.experiments.run_benchmark --smoke --split test --budget 10

# Challenge benchmarks (frozen synthetic datasets)
.\.venv\Scripts\python.exe -m research.experiments.run_challenge
.\.venv\Scripts\python.exe -m research.experiments.run_challenge_v3

# Runtime OS RSS & latency profiler
.\.venv\Scripts\python.exe -m scripts.profile_runtime
```

## 9. Reset Local Development Database

```powershell
Remove-Item -Path .\data\overturn.db* -Force -ErrorAction SilentlyContinue
.\.venv\Scripts\alembic.exe upgrade head
```

## 10. Common Troubleshooting

- **Port `8000` busy:** Run `.\.venv\Scripts\uvicorn.exe apps.api.main:app --host 127.0.0.1 --port 8001`.
- **SQLite locked:** Keep only one writer process active against `data/overturn.db`.
- **`python` alias opens Microsoft Store:** Call `.\.venv\Scripts\python.exe` directly.
- **Hidden alerts/answers for restricted documents:** Intentional security behavior—users without read access to a source document never see derived alerts or cited answers.
