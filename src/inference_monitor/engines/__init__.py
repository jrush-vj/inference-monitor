"""Engine detection. The dashboard looks at what is running and picks an adapter; the user never has to say which engine."""

from __future__ import annotations

from .llamacpp import LlamaCpp
from .strata import Strata


def detect(cfg: dict):
    """Return an adapter for the running engine, or None. cfg['engine']['kind'] can force one."""
    kind = cfg["engine"].get("kind", "auto")
    order = {"llamacpp": [LlamaCpp], "strata": [Strata], "auto": [Strata, LlamaCpp]}.get(kind, [Strata, LlamaCpp])
    for adapter in order:
        found = adapter.detect(cfg)
        if found:
            return found
    return None
