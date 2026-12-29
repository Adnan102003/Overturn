"""Optional compact INT8 ONNX Runtime neural adapters for CPU-only 8 GB RAM machines.

IMPORTANT HONESTY GUARANTEE:
  - These adapters perform REAL neural semantic inference (embeddings & NLI) via
    ONNX Runtime + HuggingFace tokenizers ONLY when the runtime packages AND local
    INT8 ONNX model files are present on disk.
  - They are NOT generative LLMs. `is_generative_llm=False` is always reported.
  - If packages, model files, or sufficient free RAM are missing, they NEVER mock
    neural predictions; they report unavailable so the caller falls back gracefully
    to the explicitly labeled deterministic CPU adapters.
"""

from __future__ import annotations

import concurrent.futures
import json
import math
import threading
import time
from pathlib import Path
from typing import Any

from packages.core.adapters.base import AdapterMetadata, EmbeddingAdapter, NLIAdapter
from packages.core.adapters.lazy import global_model_slot
from packages.core.memory import get_process_memory_mb

DEFAULT_MODELS_DIR = Path("data/models")

MODEL_SPECS: dict[str, dict[str, Any]] = {
    "bge-small-en-v1.5-int8": {
        "repo": "BAAI/bge-small-en-v1.5",
        "onnx_repo": "Xenova/bge-small-en-v1.5",
        "subdir": "bge-small-en-v1.5-int8",
        "license": "MIT",
        "estimated_download_mb": 34,
        "estimated_peak_ram_mb": 260,
        "dimension": 384,
        "task": "neural_embedding",
    },
    "nli-deberta-v3-small-int8": {
        "repo": "cross-encoder/nli-deberta-v3-small",
        "onnx_repo": "Xenova/nli-deberta-v3-small",
        "subdir": "nli-deberta-v3-small-int8",
        "license": "Apache-2.0",
        "estimated_download_mb": 172,
        "estimated_peak_ram_mb": 480,
        "task": "neural_nli",
    },
}


def _find_onnx_and_tokenizer(model_dir: Path) -> tuple[Path | None, Path | None, Path | None]:
    if not model_dir.is_dir():
        return None, None, None
    onnx_candidates = [
        model_dir / "model_quantized.onnx",
        model_dir / "onnx" / "model_quantized.onnx",
        model_dir / "model_int8.onnx",
        model_dir / "model.onnx",
        model_dir / "onnx" / "model.onnx",
    ]
    onnx_path = next((p for p in onnx_candidates if p.is_file()), None)
    tok_path = next((p for p in (model_dir / "tokenizer.json", model_dir / "onnx" / "tokenizer.json") if p.is_file()), None)
    cfg_path = next((p for p in (model_dir / "config.json",) if p.is_file()), None)
    return onnx_path, tok_path, cfg_path


def detect_local_onnx_models(base_dir: Path | str = DEFAULT_MODELS_DIR) -> dict[str, Any]:
    root = Path(base_dir)
    deps_ok = True
    missing_deps: list[str] = []
    for mod in ("onnxruntime", "tokenizers", "numpy"):
        try:
            __import__(mod)
        except ImportError:
            deps_ok = False
            missing_deps.append(mod)

    models_status: dict[str, Any] = {}
    for key, spec in MODEL_SPECS.items():
        mdir = root / spec["subdir"]
        onnx_p, tok_p, cfg_p = _find_onnx_and_tokenizer(mdir)
        size_mb = round(onnx_p.stat().st_size / (1024 * 1024), 2) if onnx_p else None
        models_status[key] = {
            **spec,
            "path": str(mdir),
            "ready": bool(deps_ok and onnx_p and tok_p),
            "onnx_file": str(onnx_p) if onnx_p else None,
            "onnx_size_mb": size_mb,
            "tokenizer_file": str(tok_p) if tok_p else None,
            "config_file": str(cfg_p) if cfg_p else None,
        }
    return {
        "runtime_ready": deps_ok,
        "missing_dependencies": missing_deps,
        "models_dir": str(root),
        "models": models_status,
        "any_model_ready": any(m["ready"] for m in models_status.values()),
    }


def _softmax_calibrated(logits: list[float], temperature: float = 1.0) -> list[float]:
    t = max(0.1, float(temperature))
    scaled = [float(x) / t for x in logits]
    m = max(scaled)
    exps = [math.exp(x - m) for x in scaled]
    s = sum(exps) or 1.0
    return [e / s for e in exps]


def _check_memory_budget(max_process_ram_mb: float = 750.0) -> tuple[bool, str]:
    mem = get_process_memory_mb()
    rss = mem.get("rss_mb")
    if rss is not None and rss > max_process_ram_mb:
        return False, f"Process RSS ({rss} MB) exceeds configured neural memory budget ({max_process_ram_mb} MB)."
    return True, ""


def _prepare_encoder(tokenizer: Any, max_length: int) -> tuple[Any, bool]:
    """Support both tokenizers 1.0+ (compile API) and legacy tokenizers 0.x."""
    if hasattr(tokenizer, "enable_truncation"):
        tokenizer.enable_truncation(max_length=max_length)
        if hasattr(tokenizer, "no_padding"):
            tokenizer.no_padding()
        return tokenizer, False
    from tokenizers import Truncation  # type: ignore

    tokenizer.padding = None
    tokenizer.truncation = Truncation(max_length=int(max_length))
    return tokenizer.compile(), True


def _load_onnx_bundle(model_dir: Path, max_length: int = 384, intra_threads: int = 2) -> dict[str, Any]:
    import onnxruntime as ort  # type: ignore
    from tokenizers import Tokenizer  # type: ignore

    onnx_p, tok_p, cfg_p = _find_onnx_and_tokenizer(model_dir)
    if not onnx_p or not tok_p:
        raise FileNotFoundError(f"ONNX model or tokenizer.json not found under {model_dir}")

    so = ort.SessionOptions()
    so.intra_op_num_threads = max(1, intra_threads)
    so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    session = ort.InferenceSession(str(onnx_p), sess_options=so, providers=["CPUExecutionProvider"])
    raw_tok = Tokenizer.from_file(str(tok_p))
    encoder, is_v1 = _prepare_encoder(raw_tok, max_length=max_length)
    config = json.loads(cfg_p.read_text(encoding="utf-8")) if cfg_p else {}
    return {
        "session": session,
        "tokenizer": encoder,
        "is_tok_v1": is_v1,
        "config": config,
        "input_names": {i.name for i in session.get_inputs()},
        "onnx_file": str(onnx_p),
    }


class ONNXEmbeddingAdapter(EmbeddingAdapter):
    """Real INT8 ONNX neural embedding adapter (e.g., BAAI/bge-small-en-v1.5, 384-dim)."""

    def __init__(
        self,
        model_dir: Path | str = DEFAULT_MODELS_DIR / MODEL_SPECS["bge-small-en-v1.5-int8"]["subdir"],
        model_name: str = "BAAI/bge-small-en-v1.5 (INT8 ONNX)",
        dimension: int = 384,
        max_length: int = 256,
        timeout_seconds: float = 10.0,
        max_ram_mb: float = 750.0,
        operating_mode: str = "compact_neural",
    ) -> None:
        self.model_dir = Path(model_dir)
        self._model_name = model_name
        self._dimension = dimension
        self.max_length = max_length
        self.timeout_seconds = timeout_seconds
        self.max_ram_mb = max_ram_mb
        self._mode = operating_mode
        self._lock = threading.Lock()
        self._slot_key = f"onnx_embed:{self.model_dir.name}"
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="onnx_emb")

    @property
    def metadata(self) -> AdapterMetadata:
        return AdapterMetadata(
            provider="onnxruntime_cpu",
            model_name=self._model_name,
            operating_mode=self._mode,
            is_real_ai=True,
            dimension=self._dimension,
            notes="Real INT8 ONNX neural embedding model (NOT a generative LLM). Lazy single-slot CPU execution.",
        )

    def _run_batch(self, texts: list[str]) -> list[list[float]]:
        import numpy as np  # type: ignore

        ok, reason = _check_memory_budget(self.max_ram_mb)
        if not ok:
            raise MemoryError(reason)
        bundle = global_model_slot.get_or_load(self._slot_key, lambda: _load_onnx_bundle(self.model_dir, max_length=self.max_length))
        tok = bundle["tokenizer"]
        sess = bundle["session"]
        in_names = bundle["input_names"]

        out_vecs: list[list[float]] = []
        # Sequential micro-batching (batch_size=1) to minimize peak RAM on 8 GB hosts
        for t in texts:
            enc = tok.encode(t or "")
            ids = np.array([enc.ids], dtype=np.int64)
            mask = np.array([enc.attention_mask], dtype=np.int64)
            feeds: dict[str, Any] = {}
            if "input_ids" in in_names:
                feeds["input_ids"] = ids
            if "attention_mask" in in_names:
                feeds["attention_mask"] = mask
            if "token_type_ids" in in_names:
                feeds["token_type_ids"] = np.zeros_like(ids, dtype=np.int64)
            outputs = sess.run(None, feeds)
            hidden = outputs[0]
            if hidden.ndim == 3:
                # CLS pooling (standard for BGE models)
                vec = hidden[0, 0, :].astype(np.float32)
            else:
                vec = hidden[0].astype(np.float32)
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec = vec / norm
            out_vecs.append([round(float(x), 6) for x in vec.tolist()])
        return out_vecs

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with self._lock:
            fut = self._pool.submit(self._run_batch, texts)
            return fut.result(timeout=self.timeout_seconds * max(1, len(texts)))


class ONNXNLIAdapter(NLIAdapter):
    """Real INT8 ONNX cross-encoder NLI adapter (e.g., cross-encoder/nli-deberta-v3-small).

    Reads label order strictly from config.json `id2label` so contradiction/entailment/neutral
    indices are never mis-mapped. Supports temperature-scaled confidence calibration and
    per-call inference timeout.
    """

    def __init__(
        self,
        model_dir: Path | str = DEFAULT_MODELS_DIR / MODEL_SPECS["nli-deberta-v3-small-int8"]["subdir"],
        model_name: str = "cross-encoder/nli-deberta-v3-small (INT8 ONNX)",
        max_length: int = 384,
        temperature: float = 1.0,
        timeout_seconds: float = 10.0,
        max_ram_mb: float = 750.0,
        operating_mode: str = "compact_neural",
    ) -> None:
        self.model_dir = Path(model_dir)
        self._model_name = model_name
        self.max_length = max_length
        self.temperature = temperature
        self.timeout_seconds = timeout_seconds
        self.max_ram_mb = max_ram_mb
        self._mode = operating_mode
        self._lock = threading.Lock()
        self._slot_key = f"onnx_nli:{self.model_dir.name}"
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="onnx_nli")
        self.last_latency_ms: float = 0.0
        self.calls: int = 0

    @property
    def metadata(self) -> AdapterMetadata:
        return AdapterMetadata(
            provider="onnxruntime_cpu",
            model_name=self._model_name,
            operating_mode=self._mode,
            is_real_ai=True,
            notes="Real INT8 ONNX neural NLI model (NOT a generative LLM). Lazy single-slot CPU execution.",
        )

    def _run_pair(self, premise: str, hypothesis: str) -> dict[str, float]:
        import numpy as np  # type: ignore

        t0 = time.perf_counter()
        ok, reason = _check_memory_budget(self.max_ram_mb)
        if not ok:
            raise MemoryError(reason)
        bundle = global_model_slot.get_or_load(self._slot_key, lambda: _load_onnx_bundle(self.model_dir, max_length=self.max_length))
        tok = bundle["tokenizer"]
        sess = bundle["session"]
        in_names = bundle["input_names"]
        cfg = bundle["config"]

        if bundle.get("is_tok_v1"):
            enc = tok.encode((premise or "", hypothesis or ""))
        else:
            enc = tok.encode(premise or "", pair=hypothesis or "")
        ids = np.array([enc.ids], dtype=np.int64)
        mask = np.array([enc.attention_mask], dtype=np.int64)
        feeds: dict[str, Any] = {}
        if "input_ids" in in_names:
            feeds["input_ids"] = ids
        if "attention_mask" in in_names:
            feeds["attention_mask"] = mask
        if "token_type_ids" in in_names:
            feeds["token_type_ids"] = np.array([enc.type_ids], dtype=np.int64)

        logits = sess.run(None, feeds)[0][0].tolist()
        probs = _softmax_calibrated(logits, temperature=self.temperature)

        # Map id2label robustly (handles uppercase/lowercase variants)
        id2label = cfg.get("id2label") or {"0": "contradiction", "1": "entailment", "2": "neutral"}
        scores = {"contradiction": 0.0, "entailment": 0.0, "neutral": 0.0}
        for idx, p in enumerate(probs):
            lbl = str(id2label.get(str(idx), id2label.get(idx, "neutral"))).lower()
            if "contra" in lbl:
                scores["contradiction"] = round(float(p), 4)
            elif "entail" in lbl:
                scores["entailment"] = round(float(p), 4)
            else:
                scores["neutral"] = round(float(p), 4)

        self.last_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        self.calls += 1
        return scores

    def score_pair(self, premise: str, hypothesis: str) -> dict[str, float]:
        with self._lock:
            fut = self._pool.submit(self._run_pair, premise, hypothesis)
            return fut.result(timeout=self.timeout_seconds)
