"""Smoke tests for optional compact INT8 ONNX neural adapters."""

from __future__ import annotations

import pytest

from packages.core.adapters.lazy import global_model_slot
from packages.core.adapters.onnx_neural import (
    DEFAULT_MODELS_DIR,
    ONNXEmbeddingAdapter,
    ONNXNLIAdapter,
    detect_local_onnx_models,
)
from packages.core.memory import get_process_memory_mb
from packages.retrieval.vector import cosine_similarity


def test_onnx_model_probe_structure():
    probe = detect_local_onnx_models(DEFAULT_MODELS_DIR)
    assert "runtime_ready" in probe
    assert "models" in probe
    assert "bge-small-en-v1.5-int8" in probe["models"]
    assert "nli-deberta-v3-small-int8" in probe["models"]


def test_real_onnx_embedding_and_nli_inference():
    probe = detect_local_onnx_models(DEFAULT_MODELS_DIR)
    emb_info = probe["models"]["bge-small-en-v1.5-int8"]
    nli_info = probe["models"]["nli-deberta-v3-small-int8"]
    if not (emb_info["ready"] and nli_info["ready"]):
        pytest.skip("Compact INT8 ONNX models not downloaded locally.")

    try:
        emb = ONNXEmbeddingAdapter(model_dir=emb_info["path"], max_ram_mb=950.0)
        vecs = emb.embed([
            "Students must maintain 75% attendance to appear in examinations.",
            "Pupils with medical waivers may sit final exams at 65% presence.",
            "The cafeteria serves pumpkin soup on Wednesdays.",
        ])
        assert len(vecs) == 3 and len(vecs[0]) == 384
        assert cosine_similarity(vecs[0], vecs[1]) > cosine_similarity(vecs[0], vecs[2])

        nli = ONNXNLIAdapter(model_dir=nli_info["path"], max_ram_mb=950.0)
        assert nli.metadata.is_real_ai is True
        contra = nli.score_pair(
            premise="Full-time employees now receive 25 days annual paid leave instead of 20.",
            hypothesis="Full-time employees receive 20 days annual paid leave.",
        )
        assert contra["contradiction"] > 0.80

        entail = nli.score_pair(
            premise="The policy mandates 75% minimum attendance for final examinations.",
            hypothesis="Students must maintain 75% attendance to sit for exams.",
        )
        assert entail["entailment"] > 0.80

        mem = get_process_memory_mb()
        assert mem["peak_working_set_mb"] < 750.0, f"Exceeded 750 MB target: {mem}"
    finally:
        global_model_slot.force_unload()
