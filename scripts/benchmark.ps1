# Overturn Benchmark Runner
param([switch]$Smoke)
$ErrorActionPreference = "Stop"
if ($Smoke) {
    & ".\.venv\Scripts\python.exe" -m research.experiments.run_benchmark --smoke --split test --budget 10
} else {
    & ".\.venv\Scripts\python.exe" -m research.experiments.run_benchmark --split test --budget 10
}
& ".\.venv\Scripts\python.exe" -m research.experiments.run_ablations
