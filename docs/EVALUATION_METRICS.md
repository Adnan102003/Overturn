# Overturn — Evaluation Metrics

Implemented in [metrics.py](file:///d:/PERSONAL%20PROJECTS/Overturn/research/benchmarks/metrics.py):

- **Precision:** `TP / (TP + FP)`
- **Recall:** `TP / (TP + FN)`
- **F1 Score:** `2 * P * R / (P + R)`
- **Indirect-Defeat Recall:** `indirect_TP / indirect_total`
- **False-Positive Rate:** `FP / (FP + TN)`
- **False-Negative Rate:** `FN / (FN + TP)`
- **Candidate Retrieval Recall:** fraction of truly defeated answers appearing inside candidate budget `k`
- **Verifier Calls & Ratio:** `verifier_calls / (|answers| * |incoming_docs|)`
- **Compilation Overhead:** `compilation_calls` + serialized index `storage_bytes`
- **Total Model Calls:** `verifier_calls + compilation_calls`
- **Latency:** `retrieval_latency_ms` & `end_to_end_latency_ms`
- **95% Miss-Rate Upper Bound:** `-ln(1 - 0.95) / N` (rule-of-three for 0 misses in `N` audited non-hits; `N=300` -> `0.0100`).
