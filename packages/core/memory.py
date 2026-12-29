"""OS-level process memory measurement (actual RSS and Peak Working Set, not just tracemalloc)."""

from __future__ import annotations

import ctypes
import os
import platform
from ctypes import wintypes
from typing import Any


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_process_memory_mb() -> dict[str, Any]:
    """Return actual OS Resident Set Size (RSS) and Peak Working Set in MB."""
    if platform.system() == "Windows":
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            ]
            psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
            proc = kernel32.GetCurrentProcess()
            counters = _PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            ok = psapi.GetProcessMemoryInfo(proc, ctypes.byref(counters), counters.cb)
            if ok:
                return {
                    "pid": os.getpid(),
                    "rss_mb": round(counters.WorkingSetSize / (1024 * 1024), 2),
                    "peak_working_set_mb": round(counters.PeakWorkingSetSize / (1024 * 1024), 2),
                    "private_bytes_mb": round(counters.PagefileUsage / (1024 * 1024), 2),
                    "method": "win32_GetProcessMemoryInfo",
                }
        except Exception as exc:
            return {"pid": os.getpid(), "rss_mb": None, "peak_working_set_mb": None, "error": str(exc)}

    try:
        import resource

        usage = resource.getrusage(resource.RUSAGE_SELF)
        rss = usage.ru_maxrss / (1024 * 1024) if platform.system() == "Darwin" else usage.ru_maxrss / 1024.0
        return {
            "pid": os.getpid(),
            "rss_mb": round(rss, 2),
            "peak_working_set_mb": round(rss, 2),
            "method": "posix_rusage",
        }
    except Exception:
        return {"pid": os.getpid(), "rss_mb": None, "peak_working_set_mb": None, "method": "unavailable"}
