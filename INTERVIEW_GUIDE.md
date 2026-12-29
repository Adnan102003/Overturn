# Overturn — Technical Interview Guide (30 Questions & Answers)

All answers reflect the actual Overturn `v0.1.0-lightweight-rc1` implementation and verified measurements.

---

### Architecture & Core Innovation (1–7)

**1. What problem does Overturn solve that standard RAG does not?**
Standard RAG is reactive and stateless: it answers questions from the documents available *at query time*. When a new policy circular later introduces an exemption or overrides a rule from a *different* document, old answers remain silently stale. Overturn proactively monitors historical answers via **reverse retrieval** and flags invalidated, narrowed, or extended claims automatically.

**2. What is the Defeater Index, and how does it invert RAG?**
Traditional RAG maps *query → document chunks*. The Defeater Index maps *incoming document chunk → historical claims/answers*. Each answer's atomic claims are compiled into five typed **hypothetical defeat conditions** (`NEW_VALUE`, `EXCEPTION`, `SCOPE_CHANGE`, `NEW_LIST_MEMBER`, `COUNTEREXAMPLE`) stored separately from verified KB documents in `defeaters`, `defeater_versions`, and `defeater_embeddings`.

**3. Why store defeaters separately from knowledge base documents?**
Defeaters are *speculative* trigger conditions ("what would break this claim?"), never verified facts. Keeping them isolated prevents generated hypotheticals from polluting forward RAG retrieval, citations, or user answers.

**4. Why use five typed defeater categories instead of a single similarity score?**
Different updates break claims differently: `NEW_VALUE` overwrites a threshold (`OVERTURNS`), `EXCEPTION` carves out a subset (`NARROWS`), `SCOPE_CHANGE` narrows applicability (`NARROWS`), `NEW_LIST_MEMBER` adds an option (`EXTENDS`), and `COUNTEREXAMPLE` violates an absence/prohibition (`OVERTURNS`). Typed conditions let both retrieval and verification apply appropriate keywords, modifiers, and verdict semantics.

**5. How does Overturn avoid O(D × Q) brute-force re-evaluation?**
When a new document arrives, each chunk queries the Defeater Index using BM25 + vector cosine similarity capped by a per-chunk candidate budget (`k=5–15`). On `overturn_challenge_v3` (`30 Q × 360 docs = 10,800` pairs), Overturn ran only **`219` verifier calls (`2.03%`)** vs `10,800` for full re-evaluation and `703` (`6.51%`) for `bm25_lexical`.

**6. How does Overturn preserve auditability when answers are revised?**
Approving a revision (`POST /answers/{id}/revisions/{ver_id}/approve`) updates the active `Answer.text` and `current_version` pointer while keeping `Answer.original_text` and every immutable `AnswerVersion` row intact. Users can also restore any prior version, and every action writes a redacted `AuditLog` record.

**7. Explain the dependency propagation mechanism.**
Claims can be linked via `ClaimDependency` edges (`supports`, `derived_from`, `summarizes`). When a root claim is invalidated or narrowed, `propagate_impact()` traverses dependent claims up to `max_propagation_depth=5`, creating `ImpactEvent` rows and downstream alerts while suppressing duplicate revisions on indirect hops.

---

### Retrieval, Verification & Light-Weight Engineering (8–14)

**8. How does forward Hybrid RAG retrieval work?**
`packages/retrieval/hybrid.py` combines BM25 lexical scoring, 384-d cosine similarity, Reciprocal Rank Fusion (RRF), and source authority tie-breaking, filtering documents by `can_user_read_document()` *before* scoring so unauthorized documents can never enter ranking or synthesis.

**9. Why SQLite + FTS5 instead of requiring PostgreSQL + pgvector?**
Overturn targets CPU-only **8 GB RAM laptops** with zero mandatory Docker/infrastructure. SQLite in WAL mode with `PRAGMA foreign_keys=ON` and FTS5 porter stemming gives persistent ACID storage, fast BM25 search, and `94.31 MB` cold idle RSS. The SQLAlchemy schema remains PostgreSQL/`pgvector`-compatible.

**10. Walk through the Adaptive Tiered Verification pipeline.**
- **Tier 0 (`tier0_guardrail`):** Instant disjoint explicit scope-ID (`COHORT-101` vs `COHORT-999`) and explicit `no_change` disclaimer checks.
- **Tier 1 (`tier1_deterministic`):** Concept/stem overlap, unit-normalized numeric comparison, exception/scope/extension/override/counterexample detection, authority downgrade, and jurisdiction mismatch handling.
- **Tier 2a (`tier2_neural_nli`):** Optional compact INT8 ONNX NLI (`cross-encoder/nli-deberta-v3-small`) applied *only* on topically grounded pairs.
- **Tier 2b (`tier2_ai_escalated`):** Optional generative LLM escalation (Ollama) only when still `UNCERTAIN` or low-confidence.

**11. What bug did you catch with generic concepts in `deterministic.py`?**
In the live demo browser screenshot, the *Medical Exemption Circular* falsely raised a `NARROWS` alert on *Contractor 30-Day Notice* (`lexical=0.00, concept=0.25`) because both matched the generic modal concept `must`/`requirement`. Exporting `GENERIC_CONCEPT_IDS` and requiring at least one shared lexical stem or non-generic domain concept eliminated the false positive (`4 → 3` demo alerts).

**12. Why did `COHORT-101` vs `COHORT-999` originally fail?**
`_SCOPE_ID_RE` used `\b[A-Z]{1,4}[-_]?\d{2,6}\b`, which only matched 1–4 letter prefixes. `"COHORT"` is 6 letters, so Tier-0 skipped it and returned a false `OVERTURNS`. Widening it to `[A-Z]{1,10}` fixed disjoint cohort matching with zero regression on frozen benchmarks.

**13. How do you manage memory on an 8 GB RAM machine with no GPU?**
`LazySingleModelSlot` enforces **at most one loaded neural model in RAM at once**—explicitly dropping and calling `gc.collect()` before loading the next model—plus `batch_size=1` micro-batching, `intra_op_num_threads=2`, configurable `max_ram_mb`, and idle auto-unload. Actual Win32 `GetProcessMemoryInfo` measured **`402.01 MB` Peak Working Set** after swapping `bge-small` → `nli-deberta-v3-small`.

**14. What scaling bottleneck did your 1,000-document benchmark expose?**
Ingest throughput stayed flat (`~42.6 docs/s`) and incoming monitoring stayed flat (`228 ms`) up to `1,000` docs (`170.87 MB` peak WS, `10.52 MB` DB). However, forward `ask` latency scaled linearly (`100 ms → 418 ms`) because `hybrid_retrieve()` loads all active workspace chunks/embeddings into Python memory. Fix: pre-filter candidates with SQLite FTS5 BM25 before fetching vectors.

---

### Real Neural AI & Scientific Validation (15–21)

**15. Are you running a generative LLM? How does Overturn distinguish inference types?**
No generative LLM is loaded locally. `/api/v1/health` and the Settings UI explicitly disclose three booleans: `deterministic_inference`, `neural_semantic_verification` (true when INT8 ONNX embedding/NLI models are active), and `generative_llm_inference` (false unless Ollama is live).

**16. Which exact pretrained neural models did you integrate and why?**
- `Xenova/bge-small-en-v1.5` (MIT, `33.12 MB` INT8 ONNX, 384-d embeddings) for compact semantic similarity.
- `Xenova/nli-deberta-v3-small` (Apache-2.0, `172.71 MB` INT8 ONNX, 3-class NLI) for contradiction/entailment verification.
Both have official `cp314` Windows x64 `onnxruntime` support and fit well under the `750 MB` RAM target.

**17. What compatibility issue did `tokenizers 1.0.1` cause and how did you fix it?**
`tokenizers 1.0.1` removed `enable_truncation`/`no_padding` and pair keyword arguments, introducing `Truncation(max_length=...)`, `tokenizer.compile()`, and tuple pair encoding `tok.encode((premise, hypothesis))`. `_prepare_encoder()` in `onnx_neural.py` supports both `1.0+` and legacy `0.x`.

**18. Why did ungated `nli-deberta-v3-small` perform terribly (`Precision=0.031, FP=475`) on Challenge V3?**
General-purpose MNLI cross-encoders over-predict `contradiction` on unrelated assertive pairs (`"cafeteria serves pumpkin soup"` vs `"75% attendance"` scored `0.9814` contradiction!) and label policy `SCOPE_CHANGE` (`0/4`) and `NEW_LIST_MEMBER` (`1/3`) as `neutral`. They are **not** drop-in policy-invalidation detectors without topical grounding and modifier protection.

**19. What happened when you grounded NLI behind Overturn's Tier-0/Tier-1 guardrails?**
False positives dropped by **90.5% (`475 → 45`)**, recall rose from **`0.867` to `0.900`** (meeting the `≥ 90%` target), and indirect recall reached **`0.920`**. `EXCEPTION` hit `10/10`, `SCOPE_CHANGE` `4/4`, `COUNTEREXAMPLE` `4/4`, and `NEW_LIST_MEMBER` rose from `0/3 → 1/3`. However, precision (`0.375` adaptive neural / `0.440` official deterministic) remained below the `60%` target.

**20. How do you ensure `id2label` ordering isn't accidentally swapped across NLI models?**
`ONNXNLIAdapter` dynamically reads `config.json["id2label"]` and maps labels containing `contra`/`entail` rather than hardcoding class indices. For `nli-deberta-v3-small`, it verified `0=contradiction, 1=entailment, 2=neutral`.

**21. How did you avoid overfitting or cheating on benchmarks?**
All three datasets (`overturn_smoke_v1`, `overturn_challenge_v2`, `overturn_challenge_v3`) are frozen with SHA-based checksums. Only domain-general fixes (plural `exemptions?`, `contradicting/contradicted`, `GENERIC_CONCEPT_IDS`, wider `[A-Z]{1,10}` scope-ID regex, grounded NLI gating) were applied, and we honestly classify `challenge_v2`/`v3` as **`unsupported`** when targets aren't met.

---

### Security, RBAC & Testing (22–27)

**22. How does Overturn prevent confidential document leakage across RAG, alerts, and answers?**
- Retrieval checks `can_user_read_document()` *before* scoring.
- Alerts (`list`, `get`, `acknowledge`, `verdict`, `dismiss`) and Notifications check document read permissions.
- `BUG-01` caught `dismiss_alert()` missing that check—fixed and covered by regression test.
- `BUG-05` caught `GET /answers` leaking confidential cited quotes—fixed via `_can_user_read_answer()`.
- `list_workspaces()` filters `unread_alerts` counts to avoid a count side-channel.

**23. How are passwords, JWTs, and refresh tokens secured?**
Passwords use stdlib PBKDF2-HMAC-SHA256 (`210,000` iterations) with random 16-byte salt and `hmac.compare_digest()`. Access tokens are HS256 JWTs with `exp`, `jti`, and `typ=access` (rejecting expired and `alg=none` tokens). Refresh tokens are stored hashed, rotated on every refresh (reuse returns `401`), revoked on password change, and revoked server-side when clicking **Sign Out** in the UI.

**24. What path-traversal and upload vulnerabilities did you find and fix?**
- `resolve_safe_storage_path()` used `str.startswith()`, allowing sibling prefix collisions (`../uploads_evil`). Fixed with `Path.is_relative_to()` (`BUG-02`).
- `replace_document()` omitted `validate_upload_file()` causing HTTP `500` on `.exe`; `upload_document_file()` called unbounded `await file.read()`. Fixed with validation (`400`) and capped `max_bytes + 1` reads (`BUG-03`).
- `_parse_docx()` read full XML before checking the `20 MB` cap. Fixed with `ZipInfo.file_size` + capped stream read (`BUG-04`).

**25. How did you harden the Research API?**
Added `workspace_id`, `created_by`, and `visibility` (`public`/`workspace`/`private`) via Alembic migration `0002_research_access_control`, enforced `research:run` (`viewer` gets `403`, `analyst` limited to smoke/ablations, `manager+` for full/public runs), cross-workspace isolation (`403`), `dataset_name` regex validation (`400`), 5 runs/min per-user sliding-window rate limit (`429`), single-flight execution lock, and audit logging.

**26. How does Overturn defend against prompt injection and XSS?**
Retrieved/incoming text is wrapped in XML delimiters (`fence_untrusted_text()`) and scanned for injection signals (`ignore previous instructions`, `system prompt:`, etc.). In the zero-build HTML UI, every dynamic value passes through `esc()`, and Chrome DOM testing verified `<img src=x onerror=window.__xss=1>` executes nothing (`window.__xss === 0`). The HTML parser also strips `<script>`/`<style>` tags on ingest.

**27. How did you perform real browser E2E testing without Node.js/Playwright?**
Using a lightweight pure-stdlib RFC6455 WebSocket client speaking Chrome DevTools Protocol (CDP) directly to locally installed Google Chrome (`--headless=new`), executing real clicks/forms, inspecting `Runtime.consoleAPICalled` / `Network.responseReceived`, capturing 19 real PNG screenshots, and testing mobile `375×812` layouts.

---

### Frontend, Release & Next Steps (28–30)

**28. Why keep a zero-build HTML/CSS/JS console alongside optional React/Vite code?**
It removes Node.js and webpack/vite RAM overhead completely on 8 GB machines, ships as a single `~44 KB` file served directly by FastAPI, and still delivers full workflows (search, preview/version/permission modals, workspace/member management, revisions, Research dashboard, mobile drawer, dark mode).

**29. What production hardening is still needed before public deployment?**
PostgreSQL + `pgvector` live testing, TLS/HTTPS termination, enforcing a persistent `OVERTURN_SECRET_KEY`, Redis-backed distributed rate limiting, CSP headers, FTS5 pre-filtering for forward `ask` at `5,000+` docs, and rebuilding the release archive after recent patches.

**30. If you had two more weeks to push research precision past `60%`, what would you do next?**
Download and adapt **ContractNLI** (`CC BY 4.0`) and **VitaminC** (`CC BY-SA 3.0`) as human-validated external evaluation sets, fine-tune a compact DeBERTa-v3-small or ModernBERT-tiny classifier specifically for *policy-revision classification* (`OVERTURNS` / `NARROWS` / `EXTENDS` / `UNRELATED`), and evaluate against real local/hosted generative LLMs on higher-RAM hardware.
