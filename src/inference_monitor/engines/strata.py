"""Vibed Strata adapter. The fork's server answers /health, /v1/models and a JSON /metrics with the engine settings,
the live request and the last requests, so no log scraping is needed."""

from __future__ import annotations

import json
import time
from pathlib import Path

from . import base, gguf


def find_processes(procs: list[tuple[int, list[str]]] | None = None) -> dict:
    """The Python front end (serve/server.py ... --engine strata) and the engine binary (strata --serve)."""
    out: dict = {"front": None, "engine": None}
    for pid, argv in procs if procs is not None else base.processes():
        if any(a.endswith("serve/server.py") for a in argv) and base.option(argv, "--engine") == "strata":
            out["front"] = {"pid": pid, "config": base.option(argv, "--config"), "port": int(base.option(argv, "--port", "8080") or 8080)}
        elif argv[0].rsplit("/", 1)[-1] == "strata" and "--serve" in argv:
            out["engine"] = {"pid": pid, "argv": argv}
    return out


def load_config(path: str) -> dict:
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}


def probe(url: str) -> bool:
    return (base.http_json(url.rstrip("/") + "/health") or {}).get("service") == "strata"


def find_url(cfg: dict) -> str | None:
    if cfg["engine"].get("url"):
        return cfg["engine"]["url"].rstrip("/") if probe(cfg["engine"]["url"]) else None
    fp = find_processes().get("front")
    candidates = ([fp["port"]] if fp else []) + list(cfg["engine"].get("candidates", []))
    for port in candidates:
        url = f"http://127.0.0.1:{port}"
        if probe(url):
            return url
    return None


class Strata:
    kind = "strata"

    def __init__(self, cfg: dict, url: str):
        self.cfg, self.url = cfg, url
        self.prev: dict = {}

    @staticmethod
    def detect(cfg: dict) -> "Strata | None":
        url = find_url(cfg)
        return Strata(cfg, url) if url else None

    def sample(self) -> dict | None:
        m = base.http_json(self.url + "/metrics")
        health = base.http_json(self.url + "/health") or {}
        if not m:
            return None
        eng, live, reqs = m.get("engine", {}), m.get("live", {}), m.get("requests", [])
        procs = find_processes()
        conf = load_config((procs["front"] or {}).get("config", "")) if procs["front"] else {}
        argv = conf.get("args", [])
        native = base.option(argv, "--native")
        info = gguf.gguf_info(native) if native else {}
        s = base.blank_state()
        decoding = live.get("state") == "generating"
        reading = live.get("state") == "reading"
        ctx = eng.get("context") or health.get("max_context", 0)
        kv = eng.get("kv", "")
        per_tok = gguf.kv_bytes_per_token(info, kv, kv)
        prompt = live.get("prompt_tokens") or 0
        ctx_used = prompt + (live.get("generated") or 0) if (decoding or reading) else (reqs[0]["prompt_tokens"] + reqs[0]["output_tokens"] if reqs else 0)
        total_experts = (info.get("_experts") or 256) * (info.get("_layers") or 40)
        last = reqs[0] if reqs else {}
        offered = sum(r.get("drafts_offered", 0) for r in reqs[:5])
        accepted = sum(r.get("drafts_accepted", 0) for r in reqs[:5])
        s.update({
            "kind": "strata", "label": "Vibed Strata " + str(eng.get("engine", "")), "version": str(eng.get("engine", "")), "url": self.url,
            "pid": (procs["engine"] or procs["front"] or {}).get("pid"), "model_name": info.get("general.name", "") or eng.get("model", ""),
            "model_file": Path(native).name if native else eng.get("model", ""), "quant": quant_from(native), "model_bytes": gguf.model_size(native),
            "arch": info.get("_arch", ""), "layers": info.get("_layers", 0), "attn_layers": info.get("_attn_layers", 0), "experts": info.get("_experts", 0),
            "experts_used": info.get("_experts_used", 0), "ctx": ctx, "ctx_used": ctx_used, "kv_type": kv, "kv_per_token": per_tok, "kv_total": per_tok * ctx,
            "kv_used": per_tok * ctx_used, "state": "generating" if decoding else "reading prompt" if reading else "idle", "prompt_tokens": prompt,
            "prompt_done": live.get("prompt_read") or (prompt if decoding else 0), "decoded": live.get("generated") or 0,
            "n_remain": (live.get("max_tokens") or 0) - (live.get("generated") or 0) if (decoding and live.get("max_tokens")) else -1,
            "tps": round(live.get("tok_s") or 0.0, 1), "spec": f"MTP window {eng.get('mtp_max')}" if eng.get("drafting") == "mtp" else str(eng.get("drafting", "")),
            "accepted": round(100 * accepted / offered, 1) if offered else None, "hit_rate": round(100 * last["hit_rate"], 1) if last.get("hit_rate") is not None else None,
            "expert_slots": eng.get("expert_slots", 0), "expert_cache_mib": eng.get("expert_cache_mib", 0), "experts_total": total_experts,
            "args": " ".join(argv) if argv else "", "queued": live.get("queued", 0), "file_mb_last": last.get("file_mb", 0.0),
            "recent": [{"decode_tok_s": r.get("decode_tok_s") or 0.0, "prompt_tokens": r.get("prompt_tokens", 0), "ttft_s": r.get("first_engine_token_s"),
                        "finish": r.get("finish")} for r in reqs[:10][::-1]], "requests_total": len(reqs),
            "sampling": {}, "vision": bool(eng.get("images")),
        })
        s["conversation_cache_mib"] = eng.get("conversation_cache_mib", 0)
        t = m.get("totals") or {}
        if t:
            s["totals"] = {"requests": t.get("requests", 0), "tin": t.get("prompt_tokens", 0), "tout": t.get("output_tokens", 0)}
        return s


def quant_from(path: str) -> str:
    import re
    m = re.search(r"((?:UD-)?(?:IQ|Q)\d(?:_[A-Z0-9]+)*)", Path(path).name, re.I) if path else None
    return m.group(1) if m else ""
