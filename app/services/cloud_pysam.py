"""PySAM cloud readiness probe. Does not silently substitute VIDA models for SAM."""
from __future__ import annotations

from importlib import import_module


def pysam_runtime_status() -> dict:
    try:
        module = import_module("PySAM.Pvwattsv8")
    except (ImportError, OSError) as exc:
        return {
            "available": False,
            "engine": "NREL PySAM",
            "reason": "PYSAM_RUNTIME_UNAVAILABLE",
            "detail": type(exc).__name__,
        }
    return {
        "available": callable(getattr(module, "new", None)),
        "engine": "NREL PySAM",
        "model": "Pvwattsv8",
        "reason": None if callable(getattr(module, "new", None)) else "PYSAM_MODEL_UNAVAILABLE",
    }
