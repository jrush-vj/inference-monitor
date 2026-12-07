"""The dashboard layout: header, LLM details, CPU tiles, GPU, RAM, graphs, live text and the key QR code."""

from __future__ import annotations

import math
import textwrap
import time

from rich.console import Console, Group
from rich.layout import Layout
from rich.panel import Panel
from rich.segment import Segment
from rich.text import Text

from . import widgets

GiB, MiB = 1024**3, 1024**2
ACCENTS = {"green": "#7ee787", "amber": "#f0b429", "cyan": "#2dd4bf", "red": "#ff4d4d"}
C = {"weights": "#2dd4bf", "cache": "#5b7aa8", "apps": "#f0b429", "kernel": "#8b5cf6", "free": "grey30", "gpuw": "#a78bfa", "kv": "#7ee787",
     "dim": "grey62", "warn": "#f0b429", "bad": "#ff6b6b", "teal": "#2dd4bf"}
ENGINE_BG = {"llamacpp": "#1f3a5f", "strata": "#2e2350"}
GRAPHS = {
    "tps": ("Tokens/s", "#7ee787", None, " tok/s", None), "power": ("GPU power", "#f0b429", None, " W", 115), "util": ("GPU util", "#a78bfa", 100, "%", None),
    "vram": ("VRAM", "#7ee787", None, " GiB", None), "cpupw": ("CPU power", "#f0b429", None, " W", None), "plat": ("Platform power", "#ff6b6b", None, " W", None),
    "disk": ("SSD read", "#5b7aa8", None, " MB/s", None), "cpu": ("CPU avg", "#2dd4bf", 100, "%", None), "gputemp": ("GPU temp", "#ff9f6b", None, " °C", 87),
    "hit": ("Expert hit rate", "#5b7aa8", 100, "%", None), "mtp": ("MTP accepted", "#a78bfa", 100, "%", None), "ctx": ("Context fill", "#2dd4bf", 100, "%", None),
}
WINDOW_SAMPLES = {"30s": 33, "2m": 133, "10m": 667}


# ---------- small helpers ----------
def gib(b: float, d: int = 1) -> str:
    return f"{b / GiB:.{d}f} GiB"


def mib(b: float) -> str:
    return gib(b, 2) if b >= GiB else f"{b / MiB:.0f} MiB"


def frac(a: float, b: float) -> float:
    return max(0.0, min(1.0, a / b)) if b else 0.0


def kv(label: str, value, style: str = "") -> Text:
    t = Text(no_wrap=True, overflow="ellipsis")
    t.append(f"{label:<15}", style=C["dim"])
    t.append(str(value), style=style)
    return t


def bar(segs: list, total: float, width: int) -> Text:
    t, done, acc = Text(), 0, 0.0
    for value, style, ch in segs:
        acc += value
        n = min(width, round(frac(acc, total) * width)) - done
        if n > 0:
            t.append(ch * n, style=style)
            done += n
    t.append("░" * max(0, width - done), style="grey35")
    return t


def meter(label: str, f: float, text: str, width: int, style: str) -> Text:
    t = Text(f"{label:<9}", style=C["dim"])
    t.append_text(bar([(f, style, "█")], 1, max(8, width - 9 - 27)))
    t.append(" " + text[:26])
    return t


def legend(rows: list, width: int) -> list[Text]:
    out = []
    for style, name, val in rows:
        room = max(4, width - 3 - len(val))
        t = Text(no_wrap=True)
        t.append("■ ", style=style)
        t.append(f"{name[:room]:<{room}} ", style=C["dim"])
        t.append(val)
        out.append(t)
    return out


DIGITS = {"0": ("┏━┓", "┃ ┃", "┗━┛"), "1": (" ╻ ", " ┃ ", " ╹ "), "2": ("╺━┓", "┏━┛", "┗━╸"), "3": ("╺━┓", " ━┫", "╺━┛"), "4": ("╻ ╻", "┗━┫", "  ╹"),
          "5": ("┏━╸", "┗━┓", "╺━┛"), "6": ("┏━╸", "┣━┓", "┗━┛"), "7": ("╺━┓", "  ┃", "  ╹"), "8": ("┏━┓", "┣━┫", "┗━┛"), "9": ("┏━┓", "┗━┫", "╺━┛"),
          ".": ("  ", "  ", "▪ ")}


def big_number(text: str, style: str, unit: str) -> list[Text]:
    rows = [Text(no_wrap=True) for _ in range(3)]
    for ch in text:
        for i, part in enumerate(DIGITS.get(ch, ("   ",) * 3)):
            rows[i].append(part + " ", style=style)
    rows[1].append(" " + unit, style=C["dim"])
    return rows


class Fn:
    """A renderable whose lines are produced by a function of the space it is given."""

    def __init__(self, fn):
        self.fn = fn

    def __rich_console__(self, console, options):
        h = options.height if options.height else max(4, console.size.height // 3)
        yield from self.fn(options.max_width, h)


def panel(title: str, fn, style: str = "grey35") -> Panel:
    return Panel(Fn(fn), title=title, title_align="left", border_style=style)


def accent_of(cfg: dict) -> str:
    return ACCENTS.get(cfg["display"].get("accent", "green"), ACCENTS["green"])


# ---------- alerts ----------
def alerts(snap: dict, cfg: dict) -> list[str]:
    rules, th = cfg["alerts"]["rules"], cfg["alerts"]
    s, g, st = snap.get("sys") or {}, snap.get("gpu") or {}, snap.get("state") or {}
    out = []
    if "hot" in rules and (g.get("temp") or 0) >= th["gpu_temp"]:
        out.append(f"GPU {g['temp']:.0f}°C")
    if "ssd" in rules and (s.get("disk_read_mbs") or 0) > th["ssd_mbs"]:
        out.append(f"SSD {s['disk_read_mbs']:.0f} MB/s")
    ram = s.get("ram") or {}
    if "cache" in rules and st.get("state", "idle") != "idle" and st.get("model_bytes") and ram.get("Cached", 1e18) < 0.9 * min(st["model_bytes"], 0.8 * ram.get("MemTotal", 1e18)):
        out.append("page cache smaller than the model")
    if "ram" in rules and (s.get("psi") or 0) > th["pressure"]:
        out.append(f"RAM pressure {s['psi']:.1f} %")
    if "swap" in rules and ram.get("SwapTotal", 0) - ram.get("SwapFree", 0) > GiB:
        out.append("swap above 1 GiB")
    return out


# ---------- panels ----------
def header(snap: dict, cfg: dict) -> Panel:
    st, s = snap.get("state"), snap.get("sys") or {}
    acc = accent_of(cfg)
    state = "LINK LOST" if snap.get("error") and not s else ((st or {}).get("state") or "no engine").upper()
    if snap.get("notice"):
        state = "SWITCHING"
    style = {"GENERATING": f"bold black on {acc}", "READING PROMPT": "bold black on #f0b429", "LINK LOST": "bold white on #ff6b6b", "SWITCHING": "bold black on #a78bfa"}.get(state, "bold white on grey30")
    t = Text(no_wrap=True, overflow="ellipsis")
    t.append(" Model: ", style=C["dim"])
    if st:
        t.append(st["model_name"] or "–", style="bold")
        t.append(f"  {st['quant']}  {st['model_file']}", style=C["dim"])
    else:
        t.append("no engine found", style=C["bad"])
    t.append("     ")
    t.append(f" {state} ", style=style)
    t.append("     Time: ", style=C["dim"])
    t.append(time.strftime("%H:%M:%S"))
    chips = cfg["display"].get("chips", [])
    if "engine" in chips and st:
        t.append("  ")
        t.append(f" {st['label']} ", style="white on " + (ENGINE_BG.get(st["kind"], "grey30") if cfg["display"].get("chip_colours", True) else "grey30"))
    if "mode" in chips and cfg["display"].get("mode_file"):
        try:
            t.append("  ")
            t.append(f" MODE · {open(cfg['display']['mode_file']).read().strip().upper()} ", style="white on grey30")
        except OSError:
            pass
    if "uptime" in chips and s.get("uptime_s"):
        u = int(s["uptime_s"])
        t.append(f"  up {u // 86400}d {u % 86400 // 3600}h {u % 3600 // 60:02d}m", style=C["dim"])
    if "context" in chips and st and st.get("ctx"):
        t.append("  ")
        t.append(f" CTX {100 * st['ctx_used'] / st['ctx']:.0f} % used ", style="white on grey30")
    al = alerts(snap, cfg)
    if al:
        t.append("  ")
        t.append(" ⚠ " + " · ".join(al) + " ", style="bold black on #ff6b6b")
    if snap.get("notice"):
        t.append("   " + snap["notice"], style="#a78bfa")
    if snap.get("error"):
        t.append(f"   {snap['error']}", style=C["bad"])
    return Panel(t, style="grey50", padding=(0, 1))


def details(snap: dict, cfg: dict) -> Panel:
    acc = accent_of(cfg)

    def draw(w, h):
        st, sess = snap.get("state"), snap.get("sess") or {}
        if not st:
            yield Text("no engine found. Start llama.cpp or Vibed Strata, or run `imon doctor`.", style=C["dim"])
            return
        yield from big_number(f"{st['tps']:.1f}", f"bold {acc}" if st["tps"] else "grey42", "tokens/s")
        yield Text("")
        pt = st["prompt_tokens"]
        yield kv("Phase", st["state"])
        yield kv("Prompt", f"{st['prompt_done']:,} / {pt:,} tokens" if st["state"] == "reading prompt" and pt else f"{pt:,} tokens (last)")
        yield kv("Generated", f"{st['decoded']:,}" + (f"  ({st['n_remain']:,} left)" if st["n_remain"] > 0 else "") if st["decoded"] else "–")
        yield meter("Context", frac(st["ctx_used"], st["ctx"]), f"{st['ctx_used']:,}/{st['ctx']:,}", w, "#2dd4bf")
        if st["kv_total"]:
            yield kv("KV cache (est)", f"{mib(st['kv_used'])} / {mib(st['kv_total'])}")
        yield Text("")
        if st["arch"]:
            yield kv("Architecture", f"{st['arch']}  {st['layers']} layers, {st['attn_layers']} with attention")
        if st["experts"]:
            yield kv("Experts", f"{st['experts_used']} of {st['experts']} per token")
        if st["expert_slots"]:
            yield kv("Experts on GPU", f"{st['expert_slots']:,} slots · {st['expert_cache_mib'] / 1024:.2f} GiB of VRAM")
        elif st["experts_on_cpu"]:
            yield kv("Experts on CPU", st["experts_on_cpu"])
        yield kv("Model file", f"{gib(st['model_bytes'])}  ·  {st['kv_type']} KV  ·  vision {'on' if st['vision'] else 'off'}")
        if st["spec"]:
            yield kv("Speculative", st["spec"])
        if st["accepted"] is not None:
            yield kv("MTP accepted", f"{st['accepted']:.0f} %")
        if st["hit_rate"] is not None:
            yield kv("Expert hits", f"{st['hit_rate']:.0f} %")
        sp = st.get("sampling") or {}
        if any(v is not None for v in sp.values()):
            yield kv("Sampling", "  ".join(f"{n}={sp[k]:.2g}" for n, k in (("temp", "temperature"), ("top_p", "top_p"), ("top_k", "top_k"), ("min_p", "min_p")) if sp.get(k) is not None))
        yield kv("Session", f"{sess.get('requests', 0)} requests  ·  {sess.get('tout', 0) / 1000:.1f}k out  ·  {sess.get('tin', 0) / 1000:.0f}k in")
        yield Text("")
        if st["args"]:
            yield Text("Launch arguments", style="bold " + C["dim"])
            args = Text()
            for tok in st["args"].split():
                args.append(tok + " ", style=C["teal"] if tok.startswith("-") else "grey85")
            yield args

    return panel("LLM DETAILS", draw)


def tile_colour(v: float, mode: str, perf: bool) -> str:
    if mode == "heat":
        f = frac(v, 100)
        return f"rgb({int(30 + 200 * f)},{int(60 + 90 * (1 - abs(f - .5) * 2))},{int(110 * (1 - f) + 20)})"
    if mode == "pe":
        shade = int(40 + 175 * frac(v, 100))
        return f"rgb({shade},{int(shade * .72)},{int(shade * .1)})" if perf else f"rgb({int(shade * .1)},{int(shade * .8)},{int(shade * .7)})"
    return "rgb(28,96,58)" if v < 40 else "rgb(150,110,20)" if v < 75 else "rgb(160,48,48)"


def cpu_panel(snap: dict, cfg: dict) -> Panel:
    acc = accent_of(cfg)

    def draw(w, h):
        s = snap.get("sys") or {}
        cpu = s.get("cpu") or {}
        cores = cpu.get("cores", [])
        topo = cpu.get("topology") or {"perf": list(range(len(cores))), "eff": [], "hybrid": False}
        avg = sum(cores) / max(1, len(cores))
        bits = [f"{avg:.0f}% avg"]
        if cpu.get("temp") is not None:
            bits.append(f"{cpu['temp']:.0f}°C")
        if cpu.get("cpu_power") is not None:
            bits.append(f"{cpu['cpu_power']:.0f} W")
        plan = None if cfg["display"].get("cpu_tiles") == "strips" else widgets.tile_plan(len(cores), w, h)
        mode = cfg["display"].get("cpu_colours", "status")
        pinned = set(cpu.get("engine_cpus", []))
        perf = set(topo["perf"])
        label = lambda i: (f"P{topo['perf'].index(i)}" if i in perf else f"E{topo['eff'].index(i)}") if topo["hybrid"] else f"C{i}"  # noqa: E731
        if not plan:
            cols = max(2, min(5, w // 7))
            for r in range(math.ceil(len(cores) / cols)):
                line = Text(no_wrap=True)
                for i in range(r * cols, min(len(cores), r * cols + cols)):
                    line.append(f"{i:>2}{cores[i]:>3.0f}%", style=f"bold white on {tile_colour(cores[i], mode, i in perf)}")
                    line.append(" ")
                yield line
            yield Text("")
            yield Text("  ".join(bits), style=C["dim"])
            return
        cols, tw, th = plan["cols"], plan["tw"], plan["th"]
        freq = cpu.get("freq_mhz")
        inner = tw - 1  # one character of every tile is its left edge
        t_ = f"{cpu['temp']:.0f}°C" if cpu.get("temp") is not None else "–"
        p_ = f"{cpu['cpu_power']:.0f}W" if cpu.get("cpu_power") is not None else "–"
        f_ = f"{freq / 1000:.1f}G" if freq else "–"
        spare_info = {"avg": ("AVG", f"{avg:.0f}%", "load"), "temp": ("TEMP", t_, "pkg"), "power": ("PWR", p_, "pkg"), "freq": ("CLK", f_, "avg"),
                      "legend": ("KEY", "P|E" if topo["hybrid"] else "load", "P left" if topo["hybrid"] else "heat"), "threads": ("RUN", f"{len(pinned)}", "threads")}
        order = cfg["display"].get("cpu_spare", ["avg", "power", "freq", "legend", "temp"])
        spare = [spare_info[k] for k in order if k in spare_info][: plan["spare"]]
        tiles = [("core", i, v) for i, v in enumerate(cores)] + [("spare", x) for x in spare] + [None] * max(0, plan["spare"] - len(spare))
        pad_top = max(0, (h - plan["rows"] * th) // 2)
        left = " " * max(0, (w - cols * tw) // 2)
        for _ in range(pad_top):
            yield Text("")
        for r in range(plan["rows"]):
            for k in range(th):
                line = Text(no_wrap=True)
                line.append(left)
                for c in range(cols):
                    tile = tiles[r * cols + c] if r * cols + c < len(tiles) else None
                    if tile is None:
                        line.append(" " * tw)
                        continue
                    if tile[0] == "spare":
                        rows = tile[1]
                        line.append("▏", style="#0a0d12 on #20252e")
                        line.append(widgets.center(rows[k] if k < len(rows) else "", inner), style=f"bold {acc if k == 1 else '#9e9e9e'} on #20252e")
                        continue
                    _, i, v = tile
                    pin = i in pinned and v > 50
                    lab = ("▸" if pin else "") + label(i)
                    rows = [lab, f"{v:.0f}%", "█" * round(v / 25) + "░" * (4 - round(v / 25))][:th]
                    style = f"bold {'#ffffff' if not pin else acc} on {tile_colour(v, mode, i in perf)}"
                    line.append("▏", style=f"#0a0d12 on {tile_colour(v, mode, i in perf)}")
                    line.append(widgets.center(rows[k], inner), style=style)
                yield line

    return panel("CPU CORES", draw)


def gpu_panel(snap: dict, cfg: dict) -> Panel:
    def draw(w, h):
        g, st = snap.get("gpu") or {}, snap.get("state") or {}
        if not g:
            yield Text("no GPU found", style=C["dim"])
            return
        used, total = g.get("vram_used") or 0, g.get("vram_total") or 1
        kvr = min(st.get("kv_total", 0), used)
        kvf = min(st.get("kv_used", 0), kvr)
        yield Text(f"{g['name']}   {gib(used, 2)} of {gib(total, 2)}  ({used / total:.0%})", no_wrap=True, overflow="ellipsis")
        yield bar([(used - kvr, C["gpuw"], "█"), (kvf, C["kv"], "█"), (kvr - kvf, C["kv"], "▒")], total, w - 2)
        yield from legend([(C["gpuw"], "Weights + compute (est.)", gib(used - kvr, 2)), (C["kv"], "KV cache filled/reserved", f"{mib(kvf)}/{mib(kvr)}"), (C["free"], "Free headroom", gib(total - used, 2))], w - 2)
        if st.get("expert_slots"):
            yield kv("Expert cache", f"{st['expert_slots']:,} slots · {st['expert_cache_mib'] / 1024:.2f} GiB in VRAM")
            yield Text("Experts on GPU".ljust(15), style=C["dim"], no_wrap=True) + bar([(st["expert_slots"], "#5b7aa8", "█")], st["experts_total"] or 1, 30) + Text(f" {100 * st['expert_slots'] / (st['experts_total'] or 1):.0f} % of {st['experts_total']:,}")
        if g.get("power") is not None:
            yield meter("Power", frac(g["power"], g.get("power_limit") or 115), f"{g['power']:.0f} W of {g.get('power_limit') or 115:.0f}", w - 2, "#f0b429")
        if g.get("util") is not None:
            yield meter("GPU", frac(g["util"], 100), f"{g['util']:.0f}%" + (f"  mem bus {g['mem_util']:.0f}%" if g.get("mem_util") is not None else ""), w - 2, "#a78bfa")
        lim = ", ".join(g.get("throttle", [])) or "nothing"
        clk = f"   clock {g['clock']:.0f}" + (f"/{g['clock_max']:.0f} MHz" if g.get("clock_max") else " MHz") if g.get("clock") else ""
        yield Text(f"{(g.get('temp') or 0):.0f}°C{clk}   {g.get('pstate', '')}  {g.get('pcie', '')}   limited by: {lim}", style=C["dim"], no_wrap=True, overflow="ellipsis")
        if g.get("fan_pct") is not None:
            margin = 87 - (g.get("temp") or 0)
            yield Text(f"Fan {g['fan_pct']:.0f} %  ·  {margin:.0f}°C below the 87°C limit", style=C["dim"], no_wrap=True)

    return panel("GPU STATS", draw)


def ram_panel(snap: dict, cfg: dict) -> Panel:
    def draw(w, h):
        s, st = snap.get("sys") or {}, snap.get("state") or {}
        r = s.get("ram")
        if not r:
            return
        total = r["MemTotal"]
        weights = (st.get("mem") or {}).get("file") or min(st.get("model_bytes", 0), r["Cached"])
        other, apps = max(0, r["Cached"] - weights), r["AnonPages"]
        kernel = max(0, total - r["MemFree"] - r["Cached"] - apps)
        yield Text(f"{gib(total - r['MemAvailable'])} in use of {gib(total)}   ({gib(r['MemAvailable'])} available)")
        yield bar([(weights, C["weights"], "█"), (other, C["cache"], "█"), (apps, C["apps"], "█"), (kernel, C["kernel"], "█")], total, w - 2)
        rows = legend([(C["weights"], "Model weights (page cache)", gib(weights)), (C["cache"], "Other cached files", gib(other)), (C["apps"], "Programs", gib(apps)),
                       (C["kernel"], "Kernel, drivers", gib(kernel)), (C["free"], "Truly free", gib(r["MemFree"]))], w // 2 - 2)
        mb = st.get("model_bytes", 0)
        right = [kv("Model in RAM", f"{gib(weights)} of {gib(mb)} ({frac(weights, mb):.0%})") if mb else kv("Model in RAM", "–"),
                 kv("Swap", f"{gib(r['SwapTotal'] - r['SwapFree'], 2)} of {gib(r['SwapTotal'])}"), kv("Pressure (10 s)", f"{s.get('psi', 0):.2f}%"),
                 kv("SSD read", f"{s.get('disk_read_mbs', 0):.1f} MB/s"), kv("Page faults", f"{st.get('major_faults_s', 0):.0f}/s")]
        for i in range(max(len(rows), len(right))):
            line = Text(no_wrap=True)
            line.append_text(rows[i] if i < len(rows) else Text(""))
            line.append(" " * max(2, w // 2 - line.cell_len))
            if i < len(right):
                line.append_text(right[i])
            yield line

    return panel("RAM STATS", draw)


def graphs_panel(snap: dict, cfg: dict) -> Panel:
    d = cfg["display"]
    window = d.get("graph_window", "2m")
    style = d.get("graph_style", "area")
    keys = [k for k in d.get("graphs", []) if k in GRAPHS] or ["tps"]

    def draw(w, h):
        cols = max(1, min(4, w // 34))
        rows = math.ceil(len(keys) / cols)
        spark = style == "spark"
        gh = 1 if spark else max(1, (h - rows) // rows - 1)
        cw = (w - (cols - 1) * 2) // cols
        braille = style in ("area", "line")
        span = WINDOW_SAMPLES.get(window, 133)
        for r in range(rows):
            blocks = []
            for key in keys[r * cols:(r + 1) * cols]:
                title, colour, vmax_fixed, unit, limit = GRAPHS[key]
                data = snap.get("hist", {}).get(key, [])
                cur, peak = (data[-1] if data else 0.0), (max(data[-span:]) if data else 0.0)
                vmax = vmax_fixed or max(1.0, peak * 1.15, (limit or 0) * 1.05)
                head = Text(no_wrap=True, overflow="ellipsis")
                head.append(f"{title} ", style=C["dim"])
                head.append(f"{cur:.1f}{unit}", style="bold")
                head.append(f" pk {peak:.1f} max {vmax:.0f}", style="grey42")
                series = widgets.downsample(data[-span:], cw * 2 if braille else cw)
                if braille:
                    rows_txt = widgets.braille_rows(series, gh, vmax, area=style == "area", limit=limit)
                else:
                    rows_txt = widgets.block_rows(series, gh, vmax)
                blocks.append([head] + [Text(t, style=colour) for t in rows_txt])
            for li in range(len(blocks[0])):
                line = Text(no_wrap=True)
                for b in blocks:
                    cell = b[li].copy()
                    cell.truncate(cw, overflow="crop", pad=True)
                    line.append_text(cell)
                    line.append("  ")
                yield line
            if not spark:
                yield Text("")

    title = {"30s": "last 30 s", "2m": "last 2 min", "10m": "last 10 min"}.get(window, "")
    return panel(f"GRAPHS · {title}", draw)


def wrap(text: str, width: int) -> list[str]:
    out: list[str] = []
    for para in text.split("\n"):
        out += textwrap.wrap(para, max(10, width), replace_whitespace=False, drop_whitespace=False, break_long_words=True) or [""]
    return out


def stream_panel(snap: dict, cfg: dict) -> Panel:
    def draw(w, h):
        lv, st = snap.get("live") or {}, snap.get("state") or {}
        if not lv or not (lv.get("reasoning") or lv.get("answer")):
            yield Text("waiting for a reply …  (live text needs the gate: see docs/key-rotation.md)", style="grey42")
            return
        pieces = []
        if lv.get("reasoning"):
            pieces += [(ln, "italic grey50") for ln in wrap(lv["reasoning"], w - 1)]
        if lv.get("answer"):
            pieces += [("─ answer ─", "grey35")] if pieces else []
            pieces += [(ln, "") for ln in wrap(lv["answer"], w - 1)]
        for text, style in pieces[-max(1, h - 2):]:
            yield Text(text, style=style, no_wrap=True, overflow="crop")
        yield Text(f"{lv.get('model', '')}  {'finished' if lv.get('done') else 'streaming …'}  {len(lv.get('answer', '')):,} chars answer  ·  {st.get('tps', 0):.1f} tok/s", style="grey42")

    return panel("LIVE TEXT", draw)


def qr_panel(snap: dict, cfg: dict) -> Panel:
    def draw(w, h):
        q = snap.get("qr")
        if not q or q.get("error"):
            yield Text((q or {}).get("error", "off"), style=C["dim"])
            return
        rows = widgets.qr_rows(q["payload"], quiet=2 if len(q["payload"]) < 40 else 1)
        if len(rows) + 3 > h or len(rows[0]) > w:
            rows = widgets.qr_rows(q["payload"], quiet=1)
        if len(rows) + 2 > h or len(rows[0]) > w:
            yield Text("terminal too small for the QR code", style=C["dim"])
            return
        for row in rows:
            yield Text(row, style="grey85", no_wrap=True)
        if q.get("next_rotation"):
            d = max(0, int(q["next_rotation"] - time.time()))
            yield Text(f"rotates in {d // 3600:02d}:{d % 3600 // 60:02d}:{d % 60:02d}", style=C["dim"])
        last = Text(q["key"], style="grey85")
        if q.get("decoy"):
            last.append(" ·", style="grey23")  # barely visible: tells the owner the decoy is showing
        yield last

    return panel("API KEY", draw)


def popup_panel(popup: dict, accent: str) -> Panel:
    lines = [Text("")]
    for i, m in enumerate(popup["models"]):
        sel = i == popup["cursor"]
        t = Text(no_wrap=True, overflow="ellipsis")
        t.append(f" {i + 1}   {m['name'][:36]:<36} {'loaded' if m.get('loaded') else '':<7}", style=f"bold black on {accent}" if sel else "grey70")
        lines.append(t)
    lines.append(Text(""))
    if popup.get("warn"):
        lines.append(Text(" A request is running. Press Enter again to switch anyway.", style="bold #f0b429"))
    else:
        lines.append(Text(" 1-9 or ↑↓ choose    Enter confirm    Esc cancel", style="grey50"))
    return Panel(Group(*lines), title="SWITCH MODEL", border_style=accent, width=60, padding=(0, 1))


class Overlay:
    """A popup drawn over the middle of the dashboard."""

    def __init__(self, base, pop: Panel):
        self.base, self.pop = base, pop

    def __rich_console__(self, console, options):
        w, h = options.max_width, options.height or console.size.height
        opts = options.update(height=h)
        base = console.render_lines(self.base, opts, pad=True)
        pop_opts = options.update(width=self.pop.width or 60, height=None)
        pop = console.render_lines(self.pop, pop_opts, pad=True)
        pw, ph = self.pop.width or 60, len(pop)
        x0, y0 = max(0, (w - pw) // 2), max(0, (h - ph) // 2)
        for i, line in enumerate(base):
            if y0 <= i < y0 + ph:
                parts = list(Segment.divide(line, [x0, x0 + pw, w]))
                line = list(parts[0]) + pop[i - y0] + (list(parts[2]) if len(parts) > 2 else [])
            yield from line
            yield Segment.line()


def build(snap: dict, cfg: dict, console: Console):
    root = Layout()
    root.split_column(Layout(name="head", size=3), Layout(name="top", ratio=5), Layout(name="bottom", ratio=4))
    root["top"].split_row(Layout(name="left", ratio=5), Layout(name="right", ratio=7))
    root["right"].split_column(Layout(name="mid", ratio=5), Layout(name="ram", ratio=3))
    root["mid"].split_row(Layout(name="cpu", ratio=4, minimum_size=26), Layout(name="gpu", ratio=6))
    parts = [Layout(name="graphs", ratio=1), Layout(name="stream", ratio=1)]
    if snap.get("qr"):
        parts.append(Layout(name="qr", size=40))
    root["bottom"].split_row(*parts)
    root["head"].update(header(snap, cfg))
    root["left"].update(details(snap, cfg))
    root["cpu"].update(cpu_panel(snap, cfg))
    root["gpu"].update(gpu_panel(snap, cfg))
    root["ram"].update(ram_panel(snap, cfg))
    root["graphs"].update(graphs_panel(snap, cfg))
    root["stream"].update(stream_panel(snap, cfg))
    if snap.get("qr"):
        root["qr"].update(qr_panel(snap, cfg))
    if snap.get("popup"):
        return Overlay(root, popup_panel(snap["popup"], accent_of(cfg)))
    return root
