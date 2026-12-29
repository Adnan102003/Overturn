# Overturn — Experiment Results & Scientific Neural Validation

> [!IMPORTANT]
> All local runs executed on **Windows 11, Python 3.14.7, AMD Ryzen (12 logical cores), 7.89 GB RAM (~0.86–1.44 GB free), CPU-only**.
> Frozen datasets (`overturn_smoke_v1`, `overturn_challenge_v2`, `overturn_challenge_v3`) are **synthetic and NOT human-validated**; none were modified or tuned against.
> We strictly distinguish **deterministic inference**, **neural semantic verification (INT8 ONNX embeddings & NLI)**, and **generative LLM inference (NOT loaded)**.

## 1. Official Frozen Benchmarks (Deterministic Engine — Post Morphology Fix)

| Dataset | Checksum | Prec | Rec | F1 | IndRec | CandRec | VerCalls | Call Ratio | Hypothesis Status |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `overturn_smoke_v1` (`test`, `k=10`) | `311a2a8a2444f95f` | 1.000 | **1.000** (was 0.950) | **1.000** (was 0.974) | **1.000** (was 0.917) | — | 606 | 6.31% | `partially_supported` |
| `overturn_challenge_v2` (`k=5`) | `bbeffbc650be6008` | 0.583 | 0.700 | 0.636 | 0.625 | 1.000 | 31 | 3.37% | `unsupported` |
| `overturn_challenge_v3` (`k=5`) | `e86d7bfef8e3e624` | **0.440** (was 0.417) | **0.733** (was 0.667) | **0.550** (was 0.513) | **0.680** (was 0.600) | 1.000 | 219 | **2.03%** | `unsupported` |

*Note on `challenge_v3` baselines (`k=5`):* `overturn_defeater_index` beats `bm25_lexical` on Precision (`0.440` vs `0.349`), F1 (`0.550` vs `0.473`), and uses **69% fewer verifier calls (`219` vs `703`)**, while tying `bm25_lexical` on Indirect Recall (`0.680`).

## 2. Real INT8 ONNX Neural Inference Verification (`compact_neural`)

Installed packages (Python 3.14 Windows x64): `onnxruntime 1.32.0`, `tokenizers 1.0.1` (`CompiledTokenizer` + `Truncation` API), `numpy 2.6.0`.

| Model | License | Disk Size | Dim / Task | OS RSS | Peak WS | Generative LLM? |
| --- | --- | ---: | --- | ---: | ---: | --- |
| `Xenova/bge-small-en-v1.5` (INT8 ONNX) | MIT | `33.12 MB` | 384-d semantic embedding | `146.21 MB` | `146.21 MB` | **No** |
| `Xenova/nli-deberta-v3-small` (INT8 ONNX) | Apache-2.0 | `172.71 MB` | 3-class NLI (`contra/entail/neutral`) | `380.26 MB` | **`402.01 MB`** | **No** |

- **Embedding sanity check:** `sim(attendance, medical waiver) = 0.7786` vs `sim(attendance, cafeteria soup) = 0.4611` (`328.2 ms` cold).
- **NLI sanity check (warm `~26–32 ms/pair`):**
  - `num_change`: `contradiction=0.9948`
  - `exception`: `contradiction=0.9995`
  - `entailment`: `entailment=0.9913`
  - `paraphrase_contra` (hotel Wi-Fi vs wireless network): `contradiction=0.9961`
  - `list_ext`: `neutral=0.9990`
  - `counterexample`: `contradiction=0.9813`
  - **`unrelated` (cafeteria soup vs attendance):** `contradiction=0.9814` *(critical finding: general-purpose MNLI cross-encoders over-predict contradiction on unrelated assertive sentences without topical grounding!)*

## 3. Challenge V3 Scientific Comparison (Same Candidates: 923 / 10,800 = 8.55%)

Raw JSON: [neural_vs_deterministic_challenge_v3.json](file:///d:/PERSONAL%20PROJECTS/Overturn/research/results/neural_vs_deterministic_challenge_v3.json)

| Method | Precision | Recall | F1 | IndRec | FP Events | Latency | Peak WS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `defeater_index_deterministic` | **0.464** | 0.867 | **0.605** | 0.840 | **30** | `342.7 ms` | — |
| `defeater_index_adaptive_neural` (grounded Tier-2a) | 0.375 | **0.900** | 0.529 | **0.920** | 45 | `29,028 ms` | **`402.01 MB`** |
| `defeater_index_neural_only` (ungated MNLI) | 0.031 | 0.500 | 0.058 | 0.480 | 475 | `28,614 ms` | `402.01 MB` |

### Per-Category Gold-Pair Recall (Challenge V3, 30 Qs)
| Category | Total | Deterministic | Neural-Only | Adaptive Hybrid |
| --- | ---: | ---: | ---: | ---: |
| `EXCEPTION` | 10 | 9 | 6 | **10** |
| `NEW_VALUE` | 5 | **5** | 3 | 4 |
| `SCOPE_CHANGE` | 4 | **4** | 0 | **4** |
| `NEW_LIST_MEMBER` | 3 | 0 | 1 | **1** |
| `COUNTEREXAMPLE` | 4 | **4** | 2 | **4** |
| `CONFLICTING_AUTHORITY` | 2 | **2** | 1 | **2** |
| `JURISDICTION_CONFLICT` | 2 | **2** | 2 | **2** |

## 4. Scientific Takeaways vs Research Targets

| Target | Achieved | Status |
| --- | --- | --- |
| Precision ≥ `60%` | `44.0%` (official v3 det) / `37.5%` (adaptive neural) | **NOT MET** |
| Recall ≥ `90%` | **`90.0%`** (adaptive neural) / `73.3%` (official v3 det) | **MET (adaptive neural)** |
| Indirect Recall ≥ +15 pp vs best cheap baseline | Tied `bm25_lexical` on official v3 (`68.0%`) | **NOT MET** |
| Verification Call Ratio < `5%` | **`2.03%`** (official v3) | **MET** |
| Compact Neural Peak RAM < `750 MB` | **`402.01 MB`** | **MET** |

**Honest conclusion:** General-purpose MNLI cross-encoders (`nli-deberta-v3-small`) are NOT drop-in policy-invalidation detectors (`FP=475` ungated, `0/4` on `SCOPE_CHANGE`). Grounding NLI behind Overturn's deterministic modifier & topical-overlap guardrails eliminated **90.5% of neural-only false positives (`475 → 45`)** and lifted recall to **`90.0%`** (`92.0%` indirect), **but** meeting `≥ 60%` precision across unseen domains requires either a **fine-tuned policy-revision classifier** (trained on `ContractNLI` CC BY 4.0 + `VitaminC` CC BY-SA 3.0) or a **larger generative LLM** on higher-RAM hardware.
