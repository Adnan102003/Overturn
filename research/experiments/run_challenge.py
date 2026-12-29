"""CLI script to generate and run the separately versioned challenge benchmark (v2)."""

from __future__ import annotations

from pathlib import Path

from research.benchmarks.runner import execute_benchmark_suite
from research.datasets.challenge import generate_challenge_benchmark, save_challenge_benchmark


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out_dataset = save_challenge_benchmark()
    bundle = generate_challenge_benchmark()
    out = execute_benchmark_suite(
        bundle=bundle,
        split="challenge",
        candidate_budget=5,
        seed=2026,
        save_dir=root / "results",
    )
    print(f"Challenge benchmark saved: {out_dataset} | checksum={bundle.checksum}")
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
