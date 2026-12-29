"""Lazy single-slot model loader so an 8 GB RAM machine never loads multiple AI models at once.

Supports:
  - Optional compact ONNX embedding / NLI runtime (only if onnxruntime + tokenizers installed)
  - Optional Ollama LLM (lazy probe only when escalating borderline cases)
  - Automatic idle unload (gc.collect()) to release RAM back to the OS
"""

from __future__ import annotations

import gc
import threading
import time
from typing import Any, Callable


def detect_onnx_support() -> dict[str, Any]:
    info: dict[str, Any] = {"onnxruntime_installed": False, "tokenizers_installed": False, "compact_models_ready": False}
    try:
        import onnxruntime as ort  # type: ignore

        info["onnxruntime_installed"] = True
        info["onnxruntime_version"] = getattr(ort, "__version__", "unknown")
        info["providers"] = ort.get_available_providers()
    except ImportError:
        pass
    try:
        import tokenizers  # type: ignore  # noqa: F401

        info["tokenizers_installed"] = True
    except ImportError:
        pass
    info["compact_models_ready"] = bool(info["onnxruntime_installed"] and info["tokenizers_installed"])
    info["recommended_compact_embedding"] = "BAAI/bge-small-en-v1.5 (INT8 ONNX, ~35 MB)"
    info["recommended_compact_nli"] = "cross-encoder/nli-deberta-v3-small (INT8 ONNX, ~140 MB)"
    return info


class LazySingleModelSlot:
    """Thread-safe single-model slot: ensures AT MOST one heavy model resides in RAM at once."""

    def __init__(self, idle_unload_seconds: float = 120.0) -> None:
        self._lock = threading.Lock()
        self._active_name: str | None = None
        self._active_model: Any = None
        self._last_used: float = 0.0
        self._idle_unload_seconds = idle_unload_seconds
        self._loads = 0
        self._unloads = 0

    def get_or_load(self, name: str, loader: Callable[[], Any]) -> Any:
        with self._lock:
            if self._active_name == name and self._active_model is not None:
                self._last_used = time.monotonic()
                return self._active_model
            # Unload previous model BEFORE loading next so RAM stays bounded
            if self._active_model is not None:
                self._active_model = None
                self._active_name = None
                self._unloads += 1
                gc.collect()
            model = loader()
            self._active_name = name
            self._active_model = model
            self._last_used = time.monotonic()
            self._loads += 1
            return model

    def unload_if_idle(self) -> bool:
        with self._lock:
            if self._active_model is not None and (time.monotonic() - self._last_used) >= self._idle_unload_seconds:
                self._active_model = None
                self._active_name = None
                self._unloads += 1
                gc.collect()
                return True
            return False

    def force_unload(self) -> None:
        with self._lock:
            if self._active_model is not None:
                self._active_model = None
                self._active_name = None
                self._unloads += 1
                gc.collect()

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "loaded_model": self._active_name,
                "loads": self._loads,
                "unloads": self._unloads,
                "idle_unload_seconds": self._idle_unload_seconds,
            }


global_model_slot = LazySingleModelSlot()
