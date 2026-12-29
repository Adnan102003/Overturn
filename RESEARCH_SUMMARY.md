# Overturn — Research Summary

> **Scope & Honesty Statement:** All local benchmark numbers below were measured on **synthetic, non-human-validated** frozen datasets (`overturn_smoke_v1`, `overturn_challenge_v2`, `overturn_challenge_v3`) on Windows 11, Python `3.14.7`, `7.89 GB` RAM, CPU-only. Overturn explicitly separates **deterministic verification**, **compact INT8 ONNX neural semantic verification** (`bge-small-en-v1.5`, `nli-deberta-v3-small`), and **generative LLM inference** (not executed locally).

---

## 1. Research Question & Hypothesis

**Problem:** Retrieval-Augmented Generation (RAG) systems suffer from *silent staleness*: a newly published document (e.g., an exception circular) can invalidate or narrow a previously generated answer derived from a *different* source document.

**Hypothesis:** Compiling historical answers into a typed **Defeater Index** of hypothetical defeat conditions (`NEW_VALUE`, `EXCEPTION`, `SCOPE_CHANGE`, `NEW_LIST_MEMBER`, `COUNTEREXAMPLE`) and performing bounded reverse retrieval achieves:
1. Overall recall **≥ 90%**
2. Indirect recall lift **≥ +15 pp** over the best cheap baseline
3. Alert precision **≥ 60%**
4. Verifier call ratio **< 5%** of exhaustive `D × Q` re-evaluation

## 2. Methodology

- **Frozen Benchmarks:** SHA-checksummed synthetic suites with zero test-set tuning:
  - `overturn_smoke_v1` (`311a2a8a2444f95f`, `80 Q / 240 docs`, `k=10`)
  - `overturn_challenge_v2` (`bbeffbc650be6008`, zero cohort/unit IDs, unseen templates, authority/jurisdiction conflicts, `k=5`)
  - `overturn_challenge_v3` (`e86d7bfef8e3e624`, `30 Q / 360 docs / 25 indirect`, multi-domain: clinical, research ethics, rebates, warehouse PPE, KYC, warranty, `k=5`)
- **8 Evaluated Baselines:** `source_change_tracking`, `keyword_similarity`, `bm25_lexical`, `query_semantic_similarity`, `top_k_retrieval_entry`, `entailment_claim_pairs`, **`overturn_defeater_index`**, `full_reevaluation`.
- **Verification Comparison on Challenge V3:** Evaluated `deterministic`, `neural_only` (`nli-deberta-v3-small-int8`), and `adaptive_hybrid` (grounded Tier-2a ONNX NLI) over identical candidate sets (`923 / 10,800` pairs) while measuring OS-level Peak Working Set via Win32 `GetProcessMemoryInfo`.

## 3. Experimental Findings

### Official Frozen Benchmarks (Deterministic Engine)
| Dataset | Prec | Rec | F1 | IndRec | CandRec | VerCalls Ratio | Status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `overturn_smoke_v1` | `1.000` | `1.000` | `1.000` | `1.000` | `1.000` | `6.31%` (`606`) | `partially_supported` |
| `overturn_challenge_v2` | `0.583` | `0.700` | `0.636` | `0.625` | `1.000` | `3.37%` (`31`) | `unsupported` |
| `overturn_challenge_v3` | `0.440` | `0.733` | `0.550` | `0.680` | `1.000` | **`2.03%`** (`219`) | `unsupported` |

*Key resource-efficiency result:* On `challenge_v3`, `overturn_defeater_index` matched `bm25_lexical`'s indirect recall (`0.680`) while outperforming it on precision (`0.440` vs `0.349`) and F1 (`0.550` vs `0.473`) using **69% fewer verifier calls (`219` vs `703`)** and retaining **`100%` candidate recall**.

### Real INT8 ONNX Neural Comparison (Challenge V3, Same 923 Candidates)
| Method | Precision | Recall | F1 | IndRec | FP Events | Peak WS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `defeater_index_deterministic` | **`0.464`** | `0.867` | **`0.605`** | `0.840` | **`30`** | — |
| `defeater_index_adaptive_neural` | `0.375` | **`0.900`** | `0.529` | **`0.920`** | `45` | **`402.01 MB`** |
| `defeater_index_neural_only` | `0.031` | `0.500` | `0.058` | `0.480` | `475` | `402.01 MB` |

### Error Analysis Insights
1. **MNLI Domain Mismatch:** Unmodified `cross-encoder/nli-deberta-v3-small` predicted `contradiction=0.9814` on two totally unrelated assertive sentences (`cafeteria serves pumpkin soup` vs `75% attendance`), producing **`475` false positives** ungated. It also classified `SCOPE_CHANGE` (`0/4`) and most `NEW_LIST_MEMBER` (`1/3`) as `neutral`.
2. **Grounding Mitigation:** Restricting Tier-2a NLI strictly to topically grounded pairs and protecting explicit policy modifiers cut neural-only false positives by **90.5% (`475 → 45`)** and lifted recall to **`90.0%`** (`92.0%` indirect; `10/10` on `EXCEPTION`, `4/4` on `SCOPE_CHANGE`/`COUNTEREXAMPLE`).
3. **Remaining Gap:** Open-domain `NEW_LIST_MEMBER` paraphrases (`heat pump` ↔ `geothermal`, `refrigerated stock` ↔ `thermal-stable formulations`) remain difficult for lexical concepts (`0/3` det, `1/3` neural), and precision (`37.5%–44.0%`) stays below the `60%` target.

## 4. Candidate External Datasets (Verified Licenses, Not Yet Downloaded)

| Dataset | Relevance | Verified License |
| --- | --- | --- |
| **ContractNLI** | Document-level policy/NDA entailment & contradiction with spans | **CC BY 4.0** (Stanford NLP) |
| **VitaminC** | Contrastive factual revisions across Wikipedia edit histories | **CC BY-SA 3.0** |
| **FEVER** | General claim verification (`Supported` / `Refuted` / `NEI`) | **CC BY-SA 3.0** |

## 5. Honest Hypothesis Verdict & Limitations

- **Verified:** Verifier call efficiency **< 5%** (`2.03%` on `challenge_v3`), **`100%` candidate recall**, **`90.0%` recall** with grounded compact INT8 ONNX NLI, and **`402.01 MB` peak RAM** (`< 750 MB` target).
- **Unmet:** Precision **`≥ 60%`** and **`+15 pp` indirect recall lift over BM25** remain unmet on synthetic `challenge_v2`/`v3`. Overall hypothesis status is honestly classified as **`partially_supported` (`smoke_v1`) / `unsupported` (`challenge_v2`, `challenge_v3`)**.
- **Next scientific step:** Fine-tune a compact revision-classification model on `ContractNLI` + `VitaminC` (and evaluate with real generative LLMs on higher-RAM hardware) before claiming external validity.
