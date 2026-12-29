"""CLI script to generate the frozen benchmark dataset and run all 8 baselines."""

from __future__ import annotations

import argparse
from pathlib import Path

from research.benchmarks.runner import execute_benchmark_suite
from research.datasets.generator import generate_benchmark, save_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Overturn research benchmark.")
    parser.add_argument("--smoke", action="store_true", help="Run fast smoke-test dataset.")
    parser.add_argument("--split", default="test", choices=["dev", "test", "all"])
    parser.add_argument("--budget", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    if args.smoke:
        bundle = generate_benchmark(
            name="overturn_smoke_v1",
            num_affected=40,
            num_unaffected=40,
            num_incoming_docs=240,
            seed=args.seed,
            is_frozen=True,
        )
        save_benchmark(bundle, root / "datasets" / "smoke" / "overturn_smoke_v1.json")
    else:
        bundle = generate_benchmark(
            name="overturn_indirect_v1",
            num_affected=200,
            num_unaffected=200,
            num_incoming_docs=2000,
            seed=args.seed,
            is_frozen=True,
        )
        save_benchmark(bundle, root / "datasets" / "benchmark" / "overturn_indirect_v1.json")

    payload = execute_benchmark_suite(
        bundle=bundle,
        split=args.split,
        candidate_budget=args.budget,
        seed=args.seed,
        save_dir=root / "results",
    )
    print(f"Benchmark complete: {bundle.name} ({args.split}) | checksum={bundle.checksum}")
    print(f"Saved raw output: {payload.get('raw_output_path')}")
    print(f"Hypothesis status: {payload['hypothesis_assessment']['status']}")
    print(f"{'Method':28s} {'Prec':>7s} {'Rec':>7s} {'F1':>7s} {'IndRec':>7s} {'VerCalls':>10s} {'Ratio':>8s}")
    print("-" * 82)
    for r in payload["results"]:
        print(
            f"{r['method_name']:28s} {r['precision']:7.3f} {r['recall']:7.3f} "
            f"{r['f1']:7.3f} {r['indirect_recall']:7.3f} {r['verifier_calls']:10d} {r['verifier_call_ratio']:8.4f}"
        )


if __name__ == "__main__":
    main()
