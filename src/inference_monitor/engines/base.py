"""Helpers shared by the engine adapters."""

from __future__ import annotations

import glob
import json
import urllib.request
from pathlib import Path

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never go through a proxy to reach localhost


def http_json(url: str, timeout: float = 2.0, headers: dict | None = None, data: bytes | None = None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with _opener.open(req, timeout=timeout) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def processes() -> list[tuple[int, list[str]]]:
    """(pid, argv) of every process we are allowed to read."""
    out = []
    for p in glob.glob("/proc/[0-9]*"):
        try:
            raw = Path(p + "/cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        argv = [a.decode("utf-8", "replace") for a in raw if a]
        if argv:
            out.append((int(p.rsplit("/", 1)[-1]), argv))
    return out


def option(argv: list[str], flag: str, default: str = "") -> str:
    return argv[argv.index(flag) + 1] if flag in argv and argv.index(flag) + 1 < len(argv) else default


def blank_state() -> dict:
    """The fields the dashboard reads. Adapters fill in what their engine can tell them."""
    return {
        "kind": "", "label": "", "version": "", "url": "", "pid": None, "model_name": "", "model_file": "", "quant": "", "model_bytes": 0,
        "arch": "", "layers": 0, "attn_layers": 0, "experts": 0, "experts_used": 0,
        "ctx": 0, "ctx_used": 0, "kv_type": "", "kv_per_token": 0.0, "kv_total": 0.0, "kv_used": 0.0,
        "state": "idle", "prompt_tokens": 0, "prompt_done": 0, "decoded": 0, "n_remain": -1, "tps": 0.0,
        "spec": "", "accepted": None, "hit_rate": None, "expert_slots": 0, "expert_cache_mib": 0, "experts_total": 0, "experts_on_cpu": "",
        "sampling": {}, "args": "", "vision": False, "recent": [], "requests_total": 0, "mem": {}, "major_faults_s": 0.0,
        "queued": 0, "file_mb_last": 0.0, "totals": None,
    }
