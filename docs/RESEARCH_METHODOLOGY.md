# Overturn — Research Methodology

## Hypothesis
At the same candidate verification budget, indexing typed defeat conditions (the **Defeater Index**) finds more overturned/narrowed/extended answers than query similarity, lexical similarity, or top-k entry — especially for indirect changes (exceptions, scope changes, counterexamples worded unlike the original question).

## Pre-Registered Pass Marks (from PDF Section 14)
1. Overall detection recall >= **90%**
2. Indirect-defeat recall >= best cheap baseline + **15 percentage points**
3. Alert precision >= **60%**
4. Verifier calls < **5%** of full re-evaluation calls

## Experimental Protocol
- **Splits:** Separate `dev` (tuning/ablations) and frozen `test` (held-out evaluation). Never tune against `test`.
- **Reproducibility:** Fixed seeds (`seed=42`), dataset checksums, recorded model versions and operating mode, raw JSON saved to `research/results/`.
- **Non-Hit Auditing:** Random sampling of non-triggered `(chunk, claim)` pairs with rule-of-three 95% confidence upper bound (0 misses in 300 pairs ≈ 1% upper bound).
- **Honesty Policy:** Synthetic data and CPU deterministic adapters are explicitly flagged; real-LLM and human-validated validation remains future work.
