"""Benchmark and ablation execution orchestrator with raw JSON persistence."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from research.benchmarks.baselines import run_all_baselines
from research.benchmarks.metrics import evaluate_hypothesis
from research.datasets.generator import BenchmarkBundle, generate_benchmark, save_benchmark


def execute_benchmark_suite(
    bundle: BenchmarkBundle | None = None,
    split: str = "test",
    candidate_budget: int = 10,
    seed: int = 42,
    save_dir: Path | None = None,
) -> dict[str, Any]:
    if bundle is None:
        bundle = generate_benchmark(seed=seed)

    results = run_all_baselines(bundle, split=split, candidate_budget=candidate_budget)
    hypothesis = evaluate_hypothesis(results)

    payload: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "name": bundle.name,
            "version": bundle.version,
            "checksum": bundle.checksum,
            "source_type": bundle.source_type,
            "human_validated": bundle.human_validated,
            "is_frozen": bundle.is_frozen,
            "qa_total": len(bundle.qa_items),
            "incoming_docs": len(bundle.incoming_docs),
            "split": split,
            "split_qa_count": sum(1 for q in bundle.qa_items if split == "all" or q.split == split),
            "split_affected_count": sum(1 for q in bundle.qa_items if (split == "all" or q.split == split) and q.is_affected),
            "split_indirect_count": sum(1 for q in bundle.qa_items if (split == "all" or q.split == split) and q.is_affected and q.is_indirect),
        },
        "candidate_budget": candidate_budget,
        "random_seed": seed,
        "operating_mode": "lightweight_demo",
        "model_version": "hash-ngram-concept-384-v1 + lexical-numeric-nli-v1",
        "results": [asdict(r) for r in results],
        "hypothesis_assessment": hypothesis,
    }

    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        out_file = save_dir / f"benchmark_{bundle.name}_{split}_k{candidate_budget}_s{seed}.json"
        out_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        payload["raw_output_path"] = str(out_file)
    return payload


def execute_ablation_suite(
    bundle: BenchmarkBundle | None = None,
    split: str = "dev",
    candidate_budget: int = 10,
    seed: int = 42,
    save_dir: Path | None = None,
) -> dict[str, Any]:
    if bundle is None:
        bundle = generate_benchmark(
            name="overturn_ablation_smoke",
            num_affected=40,
            num_unaffected=40,
            num_incoming_docs=240,
            seed=seed,
        )

    configs: list[tuple[str, dict[str, bool]]] = [
        ("full_defeater_index", {"use_typed": True, "use_entity_attr": True, "use_keywords": True, "use_hypothetical": True, "use_semantic": True}),
        ("no_hypothetical_evidence", {"use_typed": True, "use_entity_attr": True, "use_keywords": True, "use_hypothetical": False, "use_semantic": True}),
        ("no_entity_attr_keys", {"use_typed": True, "use_entity_attr": False, "use_keywords": True, "use_hypothetical": True, "use_semantic": True}),
        ("no_keyword_triggers", {"use_typed": True, "use_entity_attr": True, "use_keywords": False, "use_hypothetical": True, "use_semantic": True}),
        ("no_typed_defeaters", {"use_typed": False, "use_entity_attr": True, "use_keywords": True, "use_hypothetical": True, "use_semantic": True}),
        ("lexical_only_no_semantic", {"use_typed": True, "use_entity_attr": True, "use_keywords": True, "use_hypothetical": True, "use_semantic": False}),
    ]

    ablations = []
    for label, cfg in configs:
        res = run_all_baselines(bundle, split=split, candidate_budget=candidate_budget, ablation=cfg)
        ov = next(r for r in res if r.method_name == "overturn_defeater_index")
        ablations.append({"ablation": label, "config": cfg, "metrics": asdict(ov)})

    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "dataset": bundle.name,
        "split": split,
        "candidate_budget": candidate_budget,
        "seed": seed,
        "ablations": ablations,
    }
    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        out = save_dir / f"ablations_{bundle.name}_{split}_k{candidate_budget}.json"
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        payload["raw_output_path"] = str(out)
    return payload
