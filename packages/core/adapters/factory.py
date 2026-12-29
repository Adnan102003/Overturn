"""Adapter factory selecting real AI or CPU-friendly deterministic adapters by mode."""

from __future__ import annotations

from dataclasses import dataclass

from packages.core.adapters.base import EmbeddingAdapter, LLMAdapter, NLIAdapter
from packages.core.adapters.deterministic import (
    DeterministicLLMAdapter,
    HeuristicNLIAdapter,
    LocalHashEmbeddingAdapter,
)
from packages.core.adapters.ollama import (
    OllamaLLMAdapter,
    SentenceTransformerEmbeddingAdapter,
)
from packages.core.adapters.onnx_neural import (
    DEFAULT_MODELS_DIR,
    MODEL_SPECS,
    ONNXEmbeddingAdapter,
    ONNXNLIAdapter,
    detect_local_onnx_models,
)


@dataclass
class AdapterBundle:
    operating_mode: str
    embedding: EmbeddingAdapter
    llm: LLMAdapter
    nli: NLIAdapter
    fallback_reason: str | None = None
    neural_nli_available: bool = False
    neural_embedding_available: bool = False


def build_adapters(
    operating_mode: str = "lightweight_demo",
    embedding_provider: str = "local_hash_tfidf",
    embedding_model: str = "all-MiniLM-L6-v2",
    embedding_dim: int = 384,
    ollama_base_url: str = "http://127.0.0.1:11434",
    ollama_llm_model: str = "llama3.2:3b",
    ollama_timeout_seconds: float = 60.0,
) -> AdapterBundle:
    mode = (operating_mode or "lightweight_demo").lower()
    fallback_reason: str | None = None
    neural_nli_ok = False
    neural_emb_ok = False

    nli: NLIAdapter = HeuristicNLIAdapter(operating_mode=mode)
    onnx_probe = detect_local_onnx_models(DEFAULT_MODELS_DIR)
    nli_info = onnx_probe["models"].get("nli-deberta-v3-small-int8", {})
    emb_info = onnx_probe["models"].get("bge-small-en-v1.5-int8", {})

    if mode == "compact_neural":
        if nli_info.get("ready"):
            nli = ONNXNLIAdapter(model_dir=nli_info["path"], operating_mode="compact_neural")
            neural_nli_ok = True
        else:
            missing = onnx_probe["missing_dependencies"]
            fallback_reason = (
                f"Compact ONNX NLI unavailable (missing_deps={missing}, model_ready={nli_info.get('ready')}); "
                "using deterministic heuristic NLI fallback."
            )
            mode = "lightweight_demo"

        llm: LLMAdapter = DeterministicLLMAdapter(operating_mode=mode)
        if emb_info.get("ready"):
            embedding: EmbeddingAdapter = ONNXEmbeddingAdapter(model_dir=emb_info["path"], operating_mode=mode)
            neural_emb_ok = True
        else:
            embedding = LocalHashEmbeddingAdapter(dimension=embedding_dim, operating_mode=mode)
    elif mode == "real_ai":
        ollama = OllamaLLMAdapter(
            base_url=ollama_base_url,
            model=ollama_llm_model,
            timeout_seconds=ollama_timeout_seconds,
        )
        health = ollama.health_check()
        if health.get("status") == "ok":
            llm = ollama
        else:
            llm = DeterministicLLMAdapter(operating_mode="lightweight_demo")
            fallback_reason = (
                f"Ollama ({ollama_llm_model}) unavailable ({health.get('status')}); "
                "using explicitly labeled deterministic local fallback."
            )
            mode = "lightweight_demo"

        if embedding_provider == "sentence_transformers":
            try:
                import sentence_transformers  # noqa: F401

                embedding = SentenceTransformerEmbeddingAdapter(embedding_model)
                neural_emb_ok = True
            except ImportError:
                embedding = LocalHashEmbeddingAdapter(dimension=embedding_dim, operating_mode=mode)
                extra = "sentence-transformers not installed; using local hash embedder."
                fallback_reason = f"{fallback_reason} {extra}".strip() if fallback_reason else extra
        elif emb_info.get("ready"):
            embedding = ONNXEmbeddingAdapter(model_dir=emb_info["path"], operating_mode=mode)
            neural_emb_ok = True
        else:
            embedding = LocalHashEmbeddingAdapter(dimension=embedding_dim, operating_mode=mode)

        if nli_info.get("ready"):
            nli = ONNXNLIAdapter(model_dir=nli_info["path"], operating_mode=mode)
            neural_nli_ok = True
    else:
        llm = DeterministicLLMAdapter(operating_mode=mode)
        embedding = LocalHashEmbeddingAdapter(dimension=embedding_dim, operating_mode=mode)

    return AdapterBundle(
        operating_mode=mode,
        embedding=embedding,
        llm=llm,
        nli=nli,
        fallback_reason=fallback_reason,
        neural_nli_available=neural_nli_ok,
        neural_embedding_available=neural_emb_ok,
    )
