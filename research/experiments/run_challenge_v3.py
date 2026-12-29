"""CLI script to generate & evaluate overturn_challenge_v3 (30 Qs / 360 incoming docs)."""

from __future__ import annotations

from pathlib import Path

from research.benchmarks.runner import execute_benchmark_suite
from research.datasets.challenge_v3 import generate_challenge_v3, save_challenge_v3


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out_ds = save_challenge_v3()
    bundle = generate_challenge_v3()
    out = execute_benchmark_suite(
        bundle=bundle,
        split="challenge_v3",
        candidate_budget=5,
        seed=2027,
        save_dir=root / "results",
    )
    print(f"Challenge v3 saved: {out_ds} | checksum={bundle.checksum}")
    print(f"QA={len(bundle.qa_items)} | IncomingDocs={len(bundle.incoming_docs)} | Indirect={sum(1 for q in bundle.qa_items if q.is_indirect)}")
    print(f"Saved raw results: {out.get('raw_output_path')}")
    print(f"Hypothesis status: {out['hypothesis_assessment']['status']}")
    print(f"{'Method':28s} {'Prec':>7s} {'Rec':>7s} {'F1':>7s} {'IndRec':>7s} {'CandRec':>8s} {'Calls':>7s} {'Ratio':>8s}")
    print("-" * 88)
    for r in out["results"]:
        print(
            f"{r['method_name']:28s} {r['precision']:7.3f} {r['recall']:7.3f} "
            f"{r['f1']:7.3f} {r['indirect_recall']:7.3f} {r['candidate_recall']:8.3f} "
            f"{r['verifier_calls']:7d} {r['verifier_call_ratio']:8.4f}"
        )


if __name__ == "__main__":
    main()
