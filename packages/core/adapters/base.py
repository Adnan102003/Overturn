"""Abstract interfaces for LLM, Embedding, Reranker, and NLI adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AdapterMetadata:
    provider: str
    model_name: str
    operating_mode: str
    is_real_ai: bool
    dimension: int | None = None
    notes: str = ""


@dataclass
class LLMResponse:
    text: str
    model_name: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0
    is_real_ai: bool = False
    raw: dict[str, Any] = field(default_factory=dict)


class EmbeddingAdapter(ABC):
    @property
    @abstractmethod
    def metadata(self) -> AdapterMetadata:
        raise NotImplementedError

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


class LLMAdapter(ABC):
    @property
    @abstractmethod
    def metadata(self) -> AdapterMetadata:
        raise NotImplementedError

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        raise NotImplementedError

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        raise NotImplementedError


class NLIAdapter(ABC):
    @property
    @abstractmethod
    def metadata(self) -> AdapterMetadata:
        raise NotImplementedError

    @abstractmethod
    def score_pair(self, premise: str, hypothesis: str) -> dict[str, float]:
        """Return probabilities: {entailment, contradiction, neutral}."""
        raise NotImplementedError
