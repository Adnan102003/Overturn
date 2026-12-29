# Overturn — Research Reproduction Guide

1. Generate the frozen synthetic benchmark (`seed=42`, 200 affected + 200 unaffected Qs, 2,000 incoming docs, >=100 indirect cases) and run all 8 baselines:
   ```powershell
   .\.venv\Scripts\python.exe -m research.experiments.run_benchmark --split test --budget 10 --seed 42
   ```
2. Run the dev-split ablation suite:
   ```powershell
   .\.venv\Scripts\python.exe -m research.experiments.run_ablations
   ```
3. Raw JSON artifacts (including checksum, model version, operating mode, per-method metrics, and hypothesis assessment) are saved to `research/results/`.
4. Compare results against Section 14 pass marks in `docs/EXPERIMENT_RESULTS.md`.
