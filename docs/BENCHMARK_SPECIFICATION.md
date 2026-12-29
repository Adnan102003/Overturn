# Overturn — Benchmark Specification

Implemented in [generator.py](file:///d:/PERSONAL%20PROJECTS/Overturn/research/datasets/generator.py), [baselines.py](file:///d:/PERSONAL%20PROJECTS/Overturn/research/benchmarks/baselines.py), and [runner.py](file:///d:/PERSONAL%20PROJECTS/Overturn/research/benchmarks/runner.py).

## Full Benchmark Scale
- 200 questions with affected answers (`is_affected=True`)
- 200 questions with unaffected answers (`is_affected=False`)
- 2,000 incoming documents (200 defeating docs + 1,800 distractors & hard negatives)
- >= 100 indirect defeat cases (exceptions, scope changes, new list members, counterexamples)
- Even/odd deterministic `test` / `dev` split with SHA-256 checksum pinning.

## 8 Compared Methods (Equal Candidate Budget `k`)
1. `source_change_tracking`
2. `keyword_similarity`
3. `bm25_lexical`
4. `query_semantic_similarity`
5. `top_k_retrieval_entry`
6. `entailment_claim_pairs`
7. `overturn_defeater_index`
8. `full_reevaluation` (exhaustive reference)
