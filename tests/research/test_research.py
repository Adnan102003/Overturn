"""Research integrity tests: benchmark counts, reproducibility, and 8-baseline evaluation."""

from __future__ import annotations

from research.benchmarks.runner import execute_benchmark_suite
from research.datasets.generator import generate_benchmark


def test_full_benchmark_spec_and_reproducibility():
    b1 = generate_benchmark(num_affected=200, num_unaffected=200, num_incoming_docs=2000, seed=42)
    b2 = generate_benchmark(num_affected=200, num_unaffected=200, num_incoming_docs=2000, seed=42)
    assert b1.checksum == b2.checksum
    assert len(b1.qa_items) == 400
    assert len(b1.incoming_docs) == 2000
    assert sum(1 for q in b1.qa_items if q.is_affected) == 200
    assert sum(1 for q in b1.qa_items if not q.is_affected) == 200
    assert sum(1 for q in b1.qa_items if q.is_affected and q.is_indirect) >= 100
    assert b1.source_type == "synthetic"
    assert b1.human_validated is False


def test_smoke_benchmark_runs_all_eight_baselines():
    bundle = generate_benchmark(name="pytest_smoke", num_affected=30, num_unaffected=30, num_incoming_docs=180, seed=7)
    out = execute_benchmark_suite(bundle=bundle, split="test", candidate_budget=10, seed=7)
    names = {r["method_name"] for r in out["results"]}
    assert len(names) == 8
    assert "overturn_defeater_index" in names
    assert "source_change_tracking" in names
    assert out["hypothesis_assessment"]["status"] in {"supported", "partially_supported", "unsupported"}
