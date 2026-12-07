"""llama.cpp adapter: finds llama-server, reads its /slots and /props, and works with llama-swap in front of it."""

from __future__ import annotations

import re
import time
from pathlib import Path

from . import base, gguf

QUANT_RE = re.compile(r"((?:UD-)?(?:IQ|Q)\d(?:_[A-Z0-9]+)*|BF16|F16)", re.I)


def find_server(procs: list[tuple[int, list[str]]] | None = None) -> dict | None:
    """The first running llama-server, with the options that matter."""
    for pid, argv in procs if procs is not None else base.processes():
        exe = argv[0].rsplit("/", 1)[-1]
        if exe != "llama-server" and not (len(argv) > 2 and argv[2].rsplit("/", 1)[-1] == "llama-server"):
            continue
        opt = lambda flag, d="": base.option(argv, flag, d)  # noqa: E731
        return {"pid": pid, "port": int(opt("--port", "8080") or 8080), "model": opt("-m") or opt("--model"), "ctx": int(opt("-c", "0") or 0),
                "ctk": opt("-ctk", "f16"), "ctv": opt("-ctv", "f16"), "n_cpu_moe": int(opt("--n-cpu-moe", "0") or 0), "ngl": opt("-ngl", "0"),
                "mmproj": bool(opt("--mmproj")), "spec": opt("--spec-type"), "args": " ".join(argv[1:])}
    return None


def quant_of(path: str, props: dict) -> str:
    q = props.get("model_ftype") or ""
    if q:
        return str(q)
    m = QUANT_RE.search(Path(path).name) if path else None
    return m.group(1) if m else ""


class LlamaCpp:
    kind = "llamacpp"

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.prev: dict = {}

    @staticmethod
    def detect(cfg: dict, procs=None) -> "LlamaCpp | None":
        if find_server(procs):
            return LlamaCpp(cfg)
        url = cfg["engine"].get("url")
        if url and (base.http_json(url.rstrip("/") + "/props") or {}).get("default_generation_settings"):
            return LlamaCpp(cfg)
        return None

    def sample(self) -> dict | None:
        now = time.time()
        dt = max(now - self.prev.get("t", now - 1), 0.2)
        self.prev["t"] = now
        srv = find_server()
        if srv:
            base_url = f"http://127.0.0.1:{srv['port']}"
        elif self.cfg["engine"].get("url"):
            base_url = self.cfg["engine"]["url"].rstrip("/")
            srv = {"pid": None, "port": 0, "model": "", "ctx": 0, "ctk": "f16", "ctv": "f16", "n_cpu_moe": 0, "ngl": "", "mmproj": False, "spec": "", "args": ""}
        else:
            return None
        props = base.http_json(base_url + "/props") or {}
        slots = base.http_json(base_url + "/slots") or []
        if not props and not slots:
            return None
        s = base.blank_state()
        info = gguf.gguf_info(srv["model"] or props.get("model_path", ""))
        path = srv["model"] or props.get("model_path", "")
        ctx = srv["ctx"] or (props.get("default_generation_settings") or {}).get("n_ctx", 0)
        slot = slots[0] if slots else {}
        nxt = (slot.get("next_token") or [{}])[0]
        processing = bool(slot.get("is_processing"))
        decoded = nxt.get("n_decoded", 0) if processing else 0
        if processing and self.prev.get("decoded") is not None and decoded >= self.prev["decoded"] and self.prev.get("task") == slot.get("id_task"):
            tps = (decoded - self.prev["decoded"]) / dt
            self.prev["tps"] = 0.5 * self.prev.get("tps", tps) + 0.5 * tps
        elif not processing:
            if self.prev.get("was_processing") and self.prev.get("decoded"):
                self.prev.setdefault("recent", []).append({"decode_tok_s": round(self.prev.get("last_tps", 0.0), 1), "prompt_tokens": self.prev.get("last_prompt", 0)})
                self.prev["recent"] = self.prev["recent"][-10:]
                self.prev["requests"] = self.prev.get("requests", 0) + 1
            self.prev["tps"] = 0.0
        if processing:
            self.prev["last_tps"] = self.prev.get("tps", 0.0)
            self.prev["last_prompt"] = slot.get("n_prompt_tokens", 0)
        self.prev["was_processing"] = processing
        self.prev["decoded"], self.prev["task"] = decoded, slot.get("id_task")
        ktype, vtype = srv["ctk"], srv["ctv"]
        per_tok = gguf.kv_bytes_per_token(info, ktype, vtype)
        ctx_used = slot.get("n_prompt_tokens", 0) + decoded
        s.update({
            "kind": "llamacpp", "label": "llama.cpp " + str(props.get("build_info", "")).split("-")[0].strip(), "url": base_url, "pid": srv["pid"],
            "model_name": info.get("general.name", "") or Path(path).name, "model_file": Path(path).name, "quant": quant_of(path, props),
            "model_bytes": gguf.model_size(path), "arch": info.get("_arch", ""), "layers": info.get("_layers", 0), "attn_layers": info.get("_attn_layers", 0),
            "experts": info.get("_experts", 0), "experts_used": info.get("_experts_used", 0), "ctx": ctx, "ctx_used": ctx_used, "kv_type": ktype,
            "kv_per_token": per_tok, "kv_total": per_tok * ctx, "kv_used": per_tok * ctx_used,
            "state": ("generating" if decoded else "reading prompt") if processing else "idle", "prompt_tokens": slot.get("n_prompt_tokens", 0),
            "prompt_done": slot.get("n_prompt_tokens_processed", 0), "decoded": decoded, "n_remain": nxt.get("n_remain", -1), "tps": round(self.prev.get("tps", 0.0), 1),
            "spec": srv["spec"], "experts_on_cpu": f"{srv['n_cpu_moe']} of {info.get('_layers', 0)} layers" if srv["n_cpu_moe"] else "",
            "sampling": {k: (slot.get("params") or {}).get(k) for k in ("temperature", "top_p", "top_k", "min_p")},
            "args": srv["args"], "vision": bool((props.get("modalities") or {}).get("vision")), "recent": list(self.prev.get("recent", [])),
            "requests_total": self.prev.get("requests", 0),
        })
        if srv["pid"]:
            s["mem"] = proc_memory(srv["pid"])
            s["major_faults_s"] = round((s["mem"]["majflt"] - self.prev.get("majflt", s["mem"]["majflt"])) / dt, 1)
            self.prev["majflt"] = s["mem"]["majflt"]
        return s


def proc_memory(pid: int) -> dict:
    """Resident, file-backed and swapped memory of a process, and its major page-fault count."""
    d = {}
    try:
        for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
            k, _, v = line.partition(":")
            if v.split():
                d[k] = int(v.split()[0]) * 1024
        stat = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[-1].split()
    except OSError:
        stat = []
    return {"rss": d.get("Rss", 0), "file": d.get("Pss_File", 0), "anon": d.get("Pss_Anon", 0), "swap": d.get("Swap", 0), "majflt": int(stat[9]) if len(stat) > 9 else 0}
