"""Evaluation metric computation, hypergeometric miss-rate bound, and hypothesis grading."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


def hypergeometric_zero_miss_upper_bound(sample_size: int, confidence: float = 0.95) -> float:
    """Rule-of-three approximation for 0 misses found in N audited non-hit pairs.

    Matches Section 7 of the research PDF: N=300 -> ~1.0% miss rate at 95% confidence.
    """
    if sample_size <= 0:
        return 1.0
    return round(min(1.0, -math.log(1.0 - confidence) / sample_size), 4)


@dataclass
class MethodMetrics:
    method_name: str
    candidate_budget: int
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0
    indirect_total: int = 0
    indirect_tp: int = 0
    candidate_recall_hits: int = 0
    verifier_calls: int = 0
    full_reeval_calls: int = 1
    compilation_calls: int = 0
    retrieval_latency_ms: float = 0.0
    end_to_end_latency_ms: float = 0.0
    storage_bytes: int = 0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0
    indirect_recall: float = 0.0
    false_positive_rate: float = 0.0
    false_negative_rate: float = 0.0
    candidate_recall: float = 0.0
    verifier_call_ratio: float = 0.0
    total_model_calls: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    def finalize(self) -> None:
        self.precision = round(self.tp / (self.tp + self.fp), 4) if (self.tp + self.fp) > 0 else 0.0
        self.recall = round(self.tp / (self.tp + self.fn), 4) if (self.tp + self.fn) > 0 else 0.0
        self.f1 = (
            round(2 * self.precision * self.recall / (self.precision + self.recall), 4)
            if (self.precision + self.recall) > 0
            else 0.0
        )
        self.indirect_recall = (
            round(self.indirect_tp / self.indirect_total, 4) if self.indirect_total > 0 else 0.0
        )
        self.false_positive_rate = (
            round(self.fp / (self.fp + self.tn), 4) if (self.fp + self.tn) > 0 else 0.0
        )
        self.false_negative_rate = (
            round(self.fn / (self.fn + self.tp), 4) if (self.fn + self.tp) > 0 else 0.0
        )
        self.candidate_recall = (
            round(self.candidate_recall_hits / (self.tp + self.fn), 4) if (self.tp + self.fn) > 0 else 0.0
        )
        self.verifier_call_ratio = (
            round(self.verifier_calls / max(1, self.full_reeval_calls), 6)
        )
        self.total_model_calls = self.verifier_calls + self.compilation_calls


def evaluate_hypothesis(results: list[MethodMetrics]) -> dict[str, Any]:
    """Compare Overturn Defeater Index against the PDF's pre-registered pass marks.

    Pass marks:
      1. Overall detection recall >= 0.90
      2. Indirect recall >= best cheap baseline + 0.15
      3. Alert precision >= 0.60
      4. Verifier calls < 0.05 (5%) of full re-evaluation calls
    """
    by_name = {r.method_name: r for r in results}
    overturn = by_name.get("overturn_defeater_index")
    if overturn is None:
        return {"status": "not_yet_evaluated", "checks": {}, "notes": "Defeater Index results missing."}

    cheap_baselines = [
        r
        for r in results
        if r.method_name
        not in ("overturn_defeater_index", "full_reevaluation")
    ]
    best_cheap_indirect = max((b.indirect_recall for b in cheap_baselines), default=0.0)
    best_cheap_name = max(cheap_baselines, key=lambda b: b.indirect_recall).method_name if cheap_baselines else "none"

    checks = {
        "overall_recall_ge_90pct": {
            "target": 0.90,
            "actual": overturn.recall,
            "passed": overturn.recall >= 0.90,
        },
        "indirect_lift_ge_15pts": {
            "target": round(best_cheap_indirect + 0.15, 4),
            "best_cheap_baseline": best_cheap_name,
            "best_cheap_indirect_recall": best_cheap_indirect,
            "actual": overturn.indirect_recall,
            "lift": round(overturn.indirect_recall - best_cheap_indirect, 4),
            "passed": (overturn.indirect_recall - best_cheap_indirect) >= 0.15,
        },
        "alert_precision_ge_60pct": {
            "target": 0.60,
            "actual": overturn.precision,
            "passed": overturn.precision >= 0.60,
        },
        "verifier_calls_lt_5pct": {
            "target": 0.05,
            "actual": overturn.verifier_call_ratio,
            "passed": overturn.verifier_call_ratio < 0.05,
        },
    }
    passed_count = sum(1 for c in checks.values() if c["passed"])
    if passed_count == len(checks):
        status = "supported"
    elif passed_count >= 2:
        status = "partially_supported"
    else:
        status = "unsupported"

    return {
        "status": status,
        "passed_checks": passed_count,
        "total_checks": len(checks),
        "checks": checks,
        "audit_95pct_bound_if_0_in_300": hypergeometric_zero_miss_upper_bound(300, 0.95),
        "caveat": (
            "Evaluated using deterministic CPU adapters on a synthetic benchmark. "
            "Must be re-run with real local LLMs and human-validated datasets before making scientific claims."
        ),
    }
