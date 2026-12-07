"""The `imon` command."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

from rich.console import Console
from rich.live import Live

from . import __version__, config, control, engines, gate, gpu, monitor, switch, ui
from .keys import KeyReader
from .system import SystemSampler


def doctor(cfg: dict) -> int:
    """Say what was found, so a new user knows why a panel is empty."""
    print(f"inference-monitor {__version__}")
    sysm = SystemSampler()
    topo = sysm.topology
    print(f"CPU     {topo['count']} threads" + (f": {len(topo['perf'])} performance + {len(topo['eff'])} efficiency" if topo["hybrid"] else ""))
    g = gpu.sample()
    print("GPU    ", f"{g['name']} ({g['vendor']}), {g['vram_total'] / 2**30:.1f} GiB" if g else "none found (install nvidia-smi, or an AMD amdgpu driver)")
    eng = engines.detect(cfg)
    if eng:
        s = eng.sample() or {}
        print("Engine ", f"{s.get('label', eng.kind)} at {s.get('url', '?')}, model {s.get('model_name', '?')}")
    else:
        print("Engine  none found. Start llama-server or the Vibed Strata server, or set [engine] url in the config.")
    sw = switch.detect(cfg)
    print("Switch ", f"{sw.name}, {len(sw.models(eng.sample() if eng else None))} models" if sw.name != "off" else "off (see docs/model-switching.md)")
    q = monitor.qr_info(cfg)
    print("QR     ", "off" if q is None else q.get("error", "ready"))
    print("Config ", config.config_path())
    return 0 if eng else 1


def run_dashboard(cfg: dict, once: bool, size: str) -> int:
    mon = monitor.Monitor(cfg)
    mon.start()
    if once:
        w, h = (int(x) for x in size.split("x")) if size else (184, 52)
        console = Console(width=w, height=h, force_terminal=True, color_system=None if os.environ.get("NO_COLOR") else "truecolor")
        time.sleep(4)
        mon.tick()
        console.print(ui.build(mon.snapshot(), cfg, console))
        return 0
    monitor.start_control(mon)
    console = Console()
    quit_flag = {"v": False}

    def on_key(key: str) -> None:
        if mon.handle_key(key):
            quit_flag["v"] = True

    keys = KeyReader(on_key)
    keys.start()
    try:
        with Live(ui.build(mon.snapshot(), cfg, console), console=console, screen=True, auto_refresh=False) as live:
            while not quit_flag["v"]:
                live.update(ui.build(mon.snapshot(), cfg, console), refresh=True)
                time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        keys.restore()
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="imon", description="Terminal dashboard for local LLM inference.")
    ap.add_argument("command", nargs="?", default="run", choices=["run", "doctor", "init", "gate", "json", "control", "version"])
    ap.add_argument("arg", nargs="?", default="", help="for `control`: model-picker")
    ap.add_argument("--config", help="path to config.toml")
    ap.add_argument("--once", action="store_true", help="draw one frame and exit")
    ap.add_argument("--size", default="", help="with --once: WIDTHxHEIGHT")
    a = ap.parse_args(argv)
    cfg = config.load(a.config)
    if a.command == "version":
        print(__version__)
        return 0
    if a.command == "doctor":
        return doctor(cfg)
    if a.command == "init":
        path = config.config_path(a.config)
        if path.exists():
            print(f"{path} already exists")
            return 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(config.example_toml())
        print(f"wrote {path}")
        return 0
    if a.command == "gate":
        gate.serve(cfg)
        return 0
    if a.command == "json":
        mon = monitor.Monitor(cfg)
        mon.tick()
        time.sleep(1)
        mon.tick()
        print(json.dumps(mon.snapshot(), default=str))
        return 0
    if a.command == "control":
        return 0 if control.send(control.socket_path(cfg), a.arg or "model-picker") else 1
    return run_dashboard(cfg, a.once, a.size)


if __name__ == "__main__":
    sys.exit(main())
