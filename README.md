# Overturn

**Know which past answers a new document just broke.**

Overturn is an **ultra-lightweight, CPU-first proactive RAG reliability and knowledge invalidation engine** powered by the **Defeater Index**. Instead of waiting for a user to re-ask a question after a policy changes, Overturn compiles each historical answer's claims into typed **hypothetical defeat conditions** and runs bounded **reverse retrieval** whenever a new document arrives—automatically flagging invalidated, narrowed, or extended past answers with evidence diffs, audit trails, and version-preserving revisions.

Designed to run smoothly on an **8 GB RAM laptop** with **zero mandatory paid APIs, Docker, Node.js, external database server, or GPU**.

---

## Problem Statement

Standard Retrieval-Augmented Generation (RAG) systems are **stateless and reactive**:
- When a new circular introduces a **65% medical attendance exemption**, past answers stating *"75% attendance required"* remain silently stale.
- Source-level change tracking (`edited_doc_id`) completely misses **indirect invalidation**, where a brand-new document overrides, narrows, or extends an answer derived from a *different* source (`0.0%` recall in benchmarks).
- Brute-force re-evaluation of every new chunk against every historical answer is **O(D × Q)** and prohibitively expensive at scale.

## Unique Technical Contribution: The Defeater Index

Overturn inverts RAG retrieval from *question → documents* into *incoming document → historical answers*:

1. **Atomic Claim Extraction:** Decomposes each cited answer into structured claims (`entity`, `attribute`, `value`, `scope`, `temporal_info`, `is_negated_or_absence`) linked to exact document/chunk provenance.
2. **Typed Defeater Compilation:** Compiles each claim into five typed **hypothetical** defeat conditions stored separately from verified documents:
   - `NEW_VALUE` · `EXCEPTION` · `SCOPE_CHANGE` · `NEW_LIST_MEMBER` · `COUNTEREXAMPLE`
3. **Bounded Reverse Retrieval:** Incoming document chunks query the Defeater Index via SQLite FTS5 BM25 + dense vector cosine similarity with a configurable candidate budget (`k=5–15`), keeping verifier calls bounded regardless of corpus size.
4. **Adaptive Tiered Verification:**
   - **Tier 0 (`tier0_guardrail`):** Instant disjoint scope-ID and explicit `no_change` disclaimer checks.
   - **Tier 1 (`tier1_deterministic`):** Concept/stem/numeric/unit/exception/authority/jurisdiction verifier (`<1 ms/pair`).
   - **Tier 2a (`tier2_neural_nli`, optional):** Grounded INT8 ONNX cross-encoder NLI (`cross-encoder/nli-deberta-v3-small`) via `LazySingleModelSlot`, only on topically grounded pairs (never letting MNLI `neutral` override policy modifiers).
   - **Tier 2b (`tier2_ai_escalated`, optional):** Local generative LLM escalation (e.g., Ollama) only when configured and reachable.
5. **Version-Preserving Revisions & Audit Trail:** Proposes and approves revised answer versions (`v2`, `v3`, …) while permanently preserving `v1` and logging every event with secret redaction.

---

## Architecture

```mermaid
flowchart LR
    A["Historical Q&A + Cited Sources"] --> B["Claim Extractor"]
    B --> C["Typed Defeater Compiler\n(5 Categories)"]
    C --> D[("Defeater Index\nSQLite + FTS5 + Vectors")]
    E["Incoming Document\n(PDF/DOCX/TXT/MD/CSV/JSON/HTML)"] --> F["Safe Parser & Chunker"]
    F --> G["Bounded Reverse Retrieval\n(Budget k)"]
    D --> G
    G --> H["Tier-0 Guardrails\n(Scope ID / No-Change)"]
    H --> I["Tier-1 Deterministic Verifier\n(Authority / Temporal / Unit / Modifiers)"]
    I --> J{"Optional Tier-2a\nINT8 ONNX NLI"}
    J --> K["Dependency Propagation\n& Permission-Safe Alerts"]
    K --> L["Human Triage & Versioned\nAnswer Revision (v1 Preserved)"]
```

```mermaid
flowchart TD
    UI["Zero-Build HTML/CSS/JS Console\n(apps/web/standalone/index.html)"] --> API["FastAPI REST API\n(67+ OpenAPI Endpoints)"]
    API --> AUTH["PBKDF2 Auth, HS256 JWT,\nRBAC, Workspace Isolation"]
    API --> DOCS["Ingestion & Versioning\n(Upload Caps, Zip-Bomb Safe)"]
    API --> RAG["Hybrid RAG (BM25 + Vectors + RRF)"]
    API --> MON["Monitoring Pipeline\n(Defeater Index + Verifier)"]
    API --> RES["Research API\n(RBAC, Ownership, Rate Limit)"]
    DOCS --> DB[("SQLite + FTS5 (WAL)\nOptional PostgreSQL + pgvector")]
    RAG --> DB
    MON --> DB
    RES --> DB
```

---

## Screenshots (Real Google Chrome Verification)

| Alert Inbox (Evidence Diff & Apply Revision) | Defeater Index Explorer (5 Categories) |
| :---: | :---: |
| ![Alert Inbox](docs/screenshots/03_alert_inbox_fixed.png) | ![Defeater Explorer](docs/screenshots/06_defeater_explorer.png) |

| Answer Version History (`v1` Preserved, `v2` Approved) | Research Benchmarks (8-Baseline Comparison) |
| :---: | :---: |
| ![Answer Version History](docs/screenshots/13_answers_v2_history.png) | ![Research Dashboard](docs/screenshots/16_research_dashboard_full.png) |

| Document Preview Modal | Honest 3-Way Inference Disclosure & Settings |
| :---: | :---: |
| ![Document Preview Modal](docs/screenshots/14_kb_preview_modal.png) | ![Settings Disclosure](docs/screenshots/17_settings_inference_disclosure.png) |

| Workspace & Member Management | Mobile Responsive Drawer (`375px`) |
| :---: | :---: |
| ![Workspaces UI](docs/screenshots/15_workspaces_ui.png) | ![Mobile Drawer](docs/screenshots/12_mobile_drawer_open.png) |

---

## Technology Stack

- **Backend:** Python 3.14, FastAPI, SQLAlchemy 2.1, Alembic (head: `0002_research_access_control`), Pydantic v2, Uvicorn
- **Storage & Search:** SQLite (WAL + FK pragmas) + **SQLite FTS5** BM25 porter search (optional PostgreSQL + `pgvector` schema compatible)
- **Primary UI:** Zero-build standalone HTML/CSS/JS SPA (`~44 KB`, served directly at `/`, light/dark theme, mobile drawer, strict DOM escaping) — optional React/Vite source retained in `apps/web/`
- **Document Parsing:** `pypdf` (PDF), stdlib XML/ZIP with zip-bomb caps (DOCX), stdlib `csv`, `json`, `html.parser` (strips `<script>`), TXT, Markdown
- **Security:** PBKDF2-HMAC-SHA256 (`210,000` iterations), HS256 JWT + rotating refresh tokens, server-side logout revocation, workspace & document-level RBAC, confidential alert/answer filtering, prompt-injection fencing, `is_relative_to()` path-traversal defense, audit log redaction, Research API RBAC & rate limiting
- **Optional Compact Neural Mode:** `onnxruntime 1.32.0`, `tokenizers 1.0.1`, `numpy 2.6.0` — lazy single-slot CPU execution of `Xenova/bge-small-en-v1.5` (MIT, `33.12 MB`) and `Xenova/nli-deberta-v3-small` (Apache-2.0, `172.71 MB`)

---

## Verified Performance & Benchmarks

> **Honest Disclosure — Three Distinct Inference Types:**
> 1. **Deterministic verification** (`lightweight_demo`): Rule/concept/stem/numeric/authority engine (`is_real_ai=False`).
> 2. **Neural semantic verification** (`compact_neural`): Real INT8 ONNX embedding & NLI models (`neural_semantic_verification=True`, **not** generative LLMs).
> 3. **Generative LLM inference** (`real_ai`): **Not loaded or verified** in this 8 GB RAM local environment (`generative_llm_inference=False`).
>
> All benchmarks below use **synthetic, non-human-validated** frozen datasets. Do not treat synthetic metrics as real-world clinical/legal accuracy.

### OS Memory & 1,000-Document Scaling (`Windows 11`, `7.89 GB` RAM, CPU-Only)

| Workload | Mode | Peak Working Set | Key Latency / Throughput | Errors |
| --- | --- | ---: | --- | ---: |
| Cold idle server | `lightweight_demo` | **`94.31 MB`** | Startup `256.5 ms`, `/health` `13.68 ms` | 0 |
| Live server after E2E UI | `lightweight_demo` | `115.54 MB` | Demo E2E `278.0 ms` | 0 |
| **1,000 docs / 25 ans / 250 defeaters** | `lightweight_demo` | **`170.87 MB`** | Ingest `42.63 docs/s`, monitor **`227.99 ms`**, 18 concurrent reads `649.5 ms`, DB `10.52 MB` | 0 |
| `bge-small-en-v1.5-int8` embedding | `compact_neural` | `146.21 MB` | 384-d similarity (`0.7786` related vs `0.4611` unrelated) | 0 |
| `nli-deberta-v3-small-int8` NLI (swapped) | `compact_neural` | **`402.01 MB`** | Warm `26–32 ms/pair` *(well under `750 MB` target)* | 0 |

### Frozen Synthetic Benchmarks (Deterministic Engine)

| Dataset | Checksum | Prec | Rec | F1 | IndRec | CandRec | VerCalls Ratio | Hypothesis Status |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `overturn_smoke_v1` (`test`, `k=10`) | `311a2a8a2444f95f` | `1.000` | `1.000` | `1.000` | `1.000` | `1.000` | `6.31%` (`606`) | `partially_supported` |
| `overturn_challenge_v2` (`k=5`) | `bbeffbc650be6008` | `0.583` | `0.700` | `0.636` | `0.625` | `1.000` | `3.37%` (`31`) | `unsupported` |
| `overturn_challenge_v3` (`k=5`) | `e86d7bfef8e3e624` | `0.440` | `0.733` | `0.550` | `0.680` | `1.000` | **`2.03%`** (`219`) | `unsupported` |

*On `overturn_challenge_v3`, Overturn uses **69% fewer verifier calls** than `bm25_lexical` (`219` vs `703`) with higher precision (`0.440` vs `0.349`) and F1 (`0.550` vs `0.473`), while tying on indirect recall (`0.680`).*

### Challenge V3 — Real INT8 ONNX Neural Comparison (923 / 10,800 Candidates)

| Method | Precision | Recall | F1 | IndRec | FP Events | Peak WS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `defeater_index_deterministic` | **`0.464`** | `0.867` | **`0.605`** | `0.840` | **`30`** | — |
| `defeater_index_adaptive_neural` | `0.375` | **`0.900`** | `0.529` | **`0.920`** | `45` | **`402.01 MB`** |
| `defeater_index_neural_only` (ungated MNLI) | `0.031` | `0.500` | `0.058` | `0.480` | `475` | `402.01 MB` |

### Quality Verification Status

- **Automated Pytest:** **`40 passed, 0 failed, 0 warnings`** (`34.44s`, includes security, Research API RBAC, regression tests, and live INT8 ONNX smoke tests)
- **Real Chrome Browser E2E:** **`20/20 passed`** (`0` console errors, `0` JS exceptions, `0` 404s)
- **Core QA Suite (all 5 defeater categories, 7 file formats, security):** **`59/59 passed`**

---

## Quick Start (Windows PowerShell)

```powershell
# 1. Setup virtual environment & install core Python dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env

# 2. Initialize / migrate SQLite + FTS5 database
.\.venv\Scripts\alembic.exe upgrade head

# 3. Start API & Web Console
.\scripts\start.ps1
```

Open **http://127.0.0.1:8000/** (Web Console) or **http://127.0.0.1:8000/docs** (OpenAPI).

Optional compact INT8 ONNX neural mode (~`206 MB` model download, CPU-only, peak `402 MB`):
```powershell
.\.venv\Scripts\python.exe -m pip install onnxruntime tokenizers numpy
.\.venv\Scripts\python.exe -m scripts.download_compact_models
# Set OVERTURN_MODE=compact_neural in .env, then restart .\scripts\start.ps1
```

See [PROJECT_RUN_GUIDE.md](PROJECT_RUN_GUIDE.md), [DEMO_SCRIPT.md](DEMO_SCRIPT.md), [RESEARCH_SUMMARY.md](RESEARCH_SUMMARY.md), [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md), and [RESUME_POINTS.md](RESUME_POINTS.md).

---

## Known Limitations & Honest Assessment

- **Software Functionality:** Verified local release candidate (not yet hardened for internet-facing production).
- **Research Validity:** `partially_supported` on synthetic `smoke_v1`; `unsupported` on harder `challenge_v2`/`v3` (precision `< 60%` target, indirect recall tied with BM25). External validation on public datasets (`ContractNLI` CC BY 4.0, `VitaminC` CC BY-SA 3.0, `FEVER` CC BY-SA 3.0) is future work.
- **General-purpose MNLI cross-encoders** over-predict `contradiction` on unrelated assertive pairs (`FP=475` ungated) and output `neutral` for policy `SCOPE_CHANGE` (`0/4`); grounded hybrid gating cuts neural-only FPs by `90.5%`, but reaching `≥ 60%` precision requires a domain-fine-tuned revision classifier or larger generative LLM.
- **Forward `ask` scaling:** `hybrid_retrieve()` scans active workspace vectors in Python (`418 ms` at `1,000` docs); add FTS5 candidate pre-filtering before vector scoring for `5,000+` doc workspaces.
- **Optional enterprise infra unverified locally:** PostgreSQL + `pgvector`, TLS termination, distributed Redis rate limiting, React/Vite production build, and local Ollama generative LLMs.

## License

MIT — see [LICENSE](LICENSE).
