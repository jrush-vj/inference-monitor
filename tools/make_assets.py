"""Regenerates the images used by the README:  python tools/make_assets.py

  docs/assets/banner.svg      the project banner
  docs/assets/dashboard.svg   a screenshot of the dashboard drawn with sample data (nothing from a real machine)
"""

from __future__ import annotations

import io
import math
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from rich.console import Console  # noqa: E402

from inference_monitor import config, ui  # noqa: E402
from inference_monitor.engines import base  # noqa: E402

ASSETS = ROOT / "docs" / "assets"


def curve(n: int, base_v: float, amp: float, period: float, phase: float = 0.0, floor: float = 0.0) -> list[float]:
    return [max(floor, base_v + amp * math.sin((i + phase) / period) + amp * 0.35 * math.sin((i + phase) / (period * 0.37))) for i in range(n)]


def sample_snapshot() -> dict:
    st = base.blank_state()
    st.update(kind="strata", label="Vibed Strata 0.2.14", model_name="Qwen4-35B-A3B", quant="UD-IQ4_XS", model_file="Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf",
              state="generating", tps=52.4, ctx=131072, ctx_used=23400, prompt_tokens=21800, decoded=1600, n_remain=2496, kv_type="int8", kv_total=1.3 * 2**30,
              kv_used=0.23 * 2**30, expert_slots=1749, expert_cache_mib=3060, experts_total=10240, experts=256, experts_used=8, arch="qwen4exp", layers=40, attn_layers=10,
              accepted=88.0, hit_rate=72.0, spec="MTP window 3", model_bytes=int(29.8 * 2**30), vision=False,
              args="strata --serve --expert-cache auto --prefill 4096 --mmap-experts --max-context 131072 --kv int8 --kv-resident 20480 --vram-reserve-mib 700 --spec 3 --mtp rt")
    cores = [91, 12, 87, 9, 94, 14, 15, 11, 18, 10, 13, 16, 31, 24, 18, 27, 22, 35, 29, 20]
    n = 133
    hist = {"tps": curve(n, 48, 7, 9, floor=0), "power": curve(n, 62, 9, 11, 2), "util": curve(n, 61, 12, 13, 5), "vram": [7.05] * n, "cpupw": curve(n, 38, 5, 8, 1),
            "plat": curve(n, 96, 8, 10, 3), "disk": curve(n, 40, 30, 7, 4, 0), "cpu": curve(n, 38, 8, 12, 6), "gputemp": curve(n, 74, 3, 17, 2),
            "hit": curve(n, 72, 4, 9), "mtp": curve(n, 88, 5, 7, 1), "ctx": [i * 0.14 for i in range(n)]}
    return {
        "sys": {"uptime_s": 190000, "ram": {"MemTotal": int(23.2 * 2**30), "MemAvailable": int(9.4 * 2**30), "MemFree": 2 * 2**30, "Cached": int(17.6 * 2**30), "SwapTotal": 8 * 2**30,
                                             "SwapFree": int(7.8 * 2**30), "AnonPages": int(3.2 * 2**30)}, "psi": 0.2, "disk_read_mbs": 38.0,
                "cpu": {"cores": [float(c) for c in cores], "temp": 63.0, "cpu_power": 41.0, "freq_mhz": 4250.0, "engine_cpus": [0, 2, 4],
                        "topology": {"count": 20, "perf": list(range(12)), "eff": list(range(12, 20)), "hybrid": True}}},
        "gpu": {"name": "RTX 4060 Laptop GPU", "vendor": "nvidia", "vram_total": 8 * 2**30, "vram_used": int(7.05 * 2**30), "util": 61.0, "mem_util": 34.0, "power": 63.0, "power_limit": 115.0,
                "temp": 74.0, "clock": 2310.0, "clock_max": 2595.0, "pstate": "P0", "pcie": "Gen4 x8", "throttle": [], "fan_pct": 68.0},
        "state": st, "qr": {"payload": "http://192.168.1.20:8100#sk-imon-sample", "key": "sk-imo…mple", "next_rotation": time.time() + 5 * 3600 + 17 * 60, "url": "http://192.168.1.20:8100"},
        "hist": hist, "popup": None, "notice": "", "error": "", "sess": {"requests": 14, "tin": 412300, "tout": 18950},
        "live": {"model": "Qwen4-35B-A3B", "done": False,
                 "reasoning": "The user wants an LRU cache and a topological sort. A dict plus a doubly linked list gives O(1) get and put. For the sort, Kahn's algorithm, and raise ValueError when a cycle leaves nodes unvisited.",
                 "answer": "Here is the module.\n\nclass LRUCache:\n    def __init__(self, capacity):\n        self.capacity = capacity\n        self.data = {}\n\n    def get(self, key):\n        if key not in self.data:\n            return -1\n        value = self.data.pop(key)\n        self.data[key] = value\n        return value"},
    }


def dashboard_svg() -> None:
    cfg = config.load("/nonexistent")
    cfg["qr"]["enabled"] = True
    cfg["display"]["chips"] = ["engine", "uptime"]
    cfg["display"]["graphs"] = ["tps", "power", "util", "gputemp"]
    console = Console(width=184, height=52, force_terminal=True, color_system="truecolor", file=io.StringIO(), record=True)
    console.print(ui.build(sample_snapshot(), cfg, console))
    console.save_svg(str(ASSETS / "dashboard.svg"), title="inference-monitor", font_aspect_ratio=0.5)


def banner_svg() -> None:
    w, h = 1280, 340
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="inference-monitor: a terminal dashboard for local LLM inference">',
             '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0b0e13"/><stop offset="1" stop-color="#121a24"/></linearGradient>'
             '<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7ee787" stop-opacity="0.95"/><stop offset="1" stop-color="#7ee787" stop-opacity="0.15"/></linearGradient>'
             '<clipPath id="r"><rect width="1280" height="340" rx="18"/></clipPath></defs>',
             f'<g clip-path="url(#r)"><rect width="{w}" height="{h}" fill="url(#bg)"/>']
    # graph columns, like the braille area graphs
    x0, base_y, cw = 770, 300, 8
    for i in range(50):
        v = 0.45 + 0.28 * math.sin(i / 4.6) + 0.17 * math.sin(i / 1.7 + 1) + 0.1 * math.sin(i / 9.0)
        bh = max(8, int(v * 112))
        parts.append(f'<rect x="{x0 + i * (cw + 2)}" y="{base_y - bh}" width="{cw}" height="{bh}" rx="2" fill="url(#fade)"/>')
    # square CPU tiles
    palette = {0: "#1c603a", 1: "#967014", 2: "#a03030"}
    loads = [2, 0, 0, 1, 0, 0, 0, 2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0]
    tx, ty, ts = 1030, 34, 28
    for i, level in enumerate(loads):
        r, c = divmod(i, 5)
        fill = "#20252e" if i >= 20 else palette[level]
        parts.append(f'<rect x="{tx + c * (ts + 4)}" y="{ty + r * (ts + 4)}" width="{ts}" height="{ts}" rx="3" fill="{fill}"/>')
    parts.append(f'<g font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif">'
                 '<text x="64" y="150" fill="#e8eef7" font-size="68" font-weight="700" letter-spacing="-1.5">inference-monitor</text>'
                 '<text x="66" y="198" fill="#8c97a8" font-size="26">A terminal dashboard for local LLM inference</text>'
                 '<text x="66" y="262" fill="#7ee787" font-size="20" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">llama.cpp  ·  Vibed Strata  ·  NVIDIA  ·  AMD  ·  Intel hybrid CPUs</text></g>')
    parts.append(f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="17" fill="none" stroke="#232a35" stroke-width="2"/></g></svg>')
    (ASSETS / "banner.svg").write_text("\n".join(parts), encoding="utf-8")


if __name__ == "__main__":
    ASSETS.mkdir(parents=True, exist_ok=True)
    banner_svg()
    dashboard_svg()
    print("wrote", ASSETS / "banner.svg", "and", ASSETS / "dashboard.svg")
