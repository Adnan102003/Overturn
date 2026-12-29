"""Real AI Mode adapters: Ollama HTTP LLM and optional Sentence-Transformers embeddings."""

from __future__ import annotations

import time
from typing import Any

import httpx

from packages.core.adapters.base import (
    AdapterMetadata,
    EmbeddingAdapter,
    LLMAdapter,
    LLMResponse,
)


class OllamaLLMAdapter(LLMAdapter):
    """Connects to a local Ollama server (no paid API required)."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "llama3.2:3b",
        timeout_seconds: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    @property
    def metadata(self) -> AdapterMetadata:
        return AdapterMetadata(
            provider="ollama",
            model_name=self.model,
            operating_mode="real_ai",
            is_real_ai=True,
            notes=f"Local Ollama server at {self.base_url}",
        )

    def health_check(self) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                return {
                    "status": "ok" if any(self.model in m for m in models) else "model_missing",
                    "provider": "ollama",
                    "model": self.model,
                    "available_models": models,
                    "is_real_ai": True,
                    "operating_mode": "real_ai",
                }
        except Exception as exc:
            return {
                "status": "unavailable",
                "provider": "ollama",
                "model": self.model,
                "error": str(exc),
                "is_real_ai": True,
                "operating_mode": "real_ai",
            }

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if system_prompt:
            payload["system"] = system_prompt
        if json_mode:
            payload["format"] = "json"

        with httpx.Client(timeout=self.timeout_seconds) as client:
            resp = client.post(f"{self.base_url}/api/generate", json=payload)
            resp.raise_for_status()
            data = resp.json()

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return LLMResponse(
            text=data.get("response", ""),
            model_name=self.model,
            tokens_in=int(data.get("prompt_eval_count", 0)),
            tokens_out=int(data.get("eval_count", 0)),
            latency_ms=latency_ms,
            is_real_ai=True,
            raw=data,
        )


class SentenceTransformerEmbeddingAdapter(EmbeddingAdapter):
    """Optional local Sentence-Transformers adapter (loaded only when installed & selected)."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model = None
        self._dim: int | None = None

    def _load(self) -> None:
        if self._model is None:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._model = SentenceTransformer(self.model_name)
            self._dim = int(self._model.get_sentence_embedding_dimension())

    @property
    def metadata(self) -> AdapterMetadata:
        return AdapterMetadata(
            provider="sentence_transformers",
            model_name=self.model_name,
            operating_mode="real_ai",
            is_real_ai=True,
            dimension=self._dim,
            notes="Local Sentence-Transformers dense encoder.",
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        self._load()
        vecs = self._model.encode(texts, normalize_embeddings=True)  # type: ignore[union-attr]
        return [[float(x) for x in row] for row in vecs]
