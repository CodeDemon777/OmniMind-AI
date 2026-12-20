"""Lightweight inference speed and host memory telemetry."""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass


@dataclass(slots=True)
class MemorySnapshot:
    total_gb: float | None
    available_gb: float | None
    used_percent: float | None
    source: str


def compute_tokens_per_sec(completion_tokens: int, latency_ms: int) -> float:
    if completion_tokens <= 0 or latency_ms <= 0:
        return 0.0
    return round(completion_tokens / (latency_ms / 1000.0), 2)


def get_memory_snapshot() -> MemorySnapshot:
    """Report real host RAM usage without adding heavy dependencies."""
    try:
        import psutil  # type: ignore

        vm = psutil.virtual_memory()
        return MemorySnapshot(
            total_gb=round(vm.total / (1024**3), 2),
            available_gb=round(vm.available / (1024**3), 2),
            used_percent=round(float(vm.percent), 1),
            source="psutil",
        )
    except Exception:
        pass

    if sys.platform == "win32":
        try:
            class _MEMORYSTATUSEX(ctypes.Structure):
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

            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return MemorySnapshot(
                    total_gb=round(stat.ullTotalPhys / (1024**3), 2),
                    available_gb=round(stat.ullAvailPhys / (1024**3), 2),
                    used_percent=float(stat.dwMemoryLoad),
                    source="windows_kernel32",
                )
        except Exception:
            pass

    return MemorySnapshot(
        total_gb=None,
        available_gb=None,
        used_percent=None,
        source="unavailable",
    )
