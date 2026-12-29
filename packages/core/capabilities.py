"""Hardware & local model capability detector for memory-aware AI execution."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
from dataclasses import asdict, dataclass
from typing import Any

import httpx


@dataclass
class MachineCapabilities:
    os_platform: str
    cpu_cores: int
    ram_total_gb: float
    ram_free_gb: float
    ram_load_pct: int
    disk_free_gb: float
    gpu_detected: bool
    ollama_reachable: bool
    ollama_models: list[str]
    sentence_transformers_installed: bool
    recommended_tier: str
    recommended_mode: str
    recommended_llm_model: str | None
    notes: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _read_memory_gb() -> tuple[float, float, int]:
    try:
        if platform.system() == "Windows":
            class _MEM(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            m = _MEM()
            m.dwLength = ctypes.sizeof(m)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return (
                round(m.ullTotalPhys / 1e9, 2),
                round(m.ullAvailPhys / 1e9, 2),
                int(m.dwMemoryLoad),
            )
    except Exception:
        pass
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        total = round(pages * page_size / 1e9, 2)
        return total, round(total * 0.4, 2), 60
    except Exception:
        return 0.0, 0.0, 0


def probe_ollama(base_url: str = "http://127.0.0.1:11434") -> tuple[bool, list[str]]:
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(f"{base_url.rstrip('/')}/api/tags")
            resp.raise_for_status()
            models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
            return True, models
    except Exception:
        return False, []


def detect_capabilities(ollama_base_url: str = "http://127.0.0.1:11434") -> MachineCapabilities:
    total_gb, free_gb, load_pct = _read_memory_gb()
    disk_free = round(shutil.disk_usage(".").free / 1e9, 2)
    gpu_detected = shutil.which("nvidia-smi") is not None
    ollama_ok, ollama_models = probe_ollama(ollama_base_url)

    try:
        import sentence_transformers  # noqa: F401

        st_ok = True
    except ImportError:
        st_ok = False

    if gpu_detected and total_gb >= 15.0:
        tier = "standard_ollama_8b"
        rec_mode = "real_ai" if ollama_ok else "lightweight_demo"
        rec_model = "llama3.1:8b"
        notes = "Sufficient RAM and GPU detected for local 8B quantized models via Ollama."
    elif total_gb >= 14.0 and free_gb >= 4.0:
        tier = "small_ollama_3b"
        rec_mode = "real_ai" if ollama_ok else "lightweight_demo"
        rec_model = "llama3.2:3b"
        notes = "CPU-only 16GB-class machine suitable for 3B quantized Ollama models."
    elif total_gb >= 7.0 and free_gb >= 2.2:
        tier = "tiny_quantized_ollama_1b"
        rec_mode = "real_ai" if ollama_ok else "lightweight_demo"
        rec_model = "llama3.2:1b"
        notes = "Constrained 8GB machine: only tiny 1B Q4 models fit safely when free RAM >= 2.2 GB."
    else:
        tier = "cpu_deterministic_lightweight"
        rec_mode = "lightweight_demo"
        rec_model = None
        notes = (
            f"Low free RAM ({free_gb} GB free / {total_gb} GB total, {load_pct}% load). "
            "Do NOT force 3B-8B local LLMs; use CPU deterministic lightweight_demo mode."
        )

    return MachineCapabilities(
        os_platform=platform.platform(),
        cpu_cores=os.cpu_count() or 1,
        ram_total_gb=total_gb,
        ram_free_gb=free_gb,
        ram_load_pct=load_pct,
        disk_free_gb=disk_free,
        gpu_detected=gpu_detected,
        ollama_reachable=ollama_ok,
        ollama_models=ollama_models,
        sentence_transformers_installed=st_ok,
        recommended_tier=tier,
        recommended_mode=rec_mode,
        recommended_llm_model=rec_model,
        notes=notes,
    )
