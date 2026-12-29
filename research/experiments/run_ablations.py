"""CLI script to execute Overturn Defeater Index ablation studies on dev split."""

from __future__ import annotations

from pathlib import Path

from research.benchmarks.runner import execute_ablation_suite


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    payload = execute_ablation_suite(split="dev", candidate_budget=10, seed=42, save_dir=root / "results")
    print(f"Ablations complete | saved to {payload.get('raw_output_path')}")
    print(f"{'Ablation':28s} {'Prec':>7s} {'Rec':>7s} {'F1':>7s} {'IndRec':>7s} {'CandRec':>8s}")
    print("-" * 72)
    for item in payload["ablations"]:
        m = item["metrics"]
        print(
            f"{item['ablation']:28s} {m['precision']:7.3f} {m['recall']:7.3f} "
            f"{m['f1']:7.3f} {m['indirect_recall']:7.3f} {m['candidate_recall']:8.3f}"
        )


if __name__ == "__main__":
    main()
