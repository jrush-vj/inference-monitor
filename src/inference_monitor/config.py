"""Configuration: a TOML file with defaults for everything, so a fresh install works with no file at all."""

from __future__ import annotations

import copy
import os
import tomllib
from pathlib import Path

DEFAULTS: dict = {
    "engine": {
        # auto | llamacpp | strata
        "kind": "auto",
        # base URL of the engine's HTTP server. Empty: look on the ports below.
        "url": "",
        "candidates": [8080, 8081, 8090, 8091, 8092, 8095, 8000, 10101],
        # llama-swap base URL, if you use it (model switching and the list of models)
        "swap_url": "",
        # a file holding the API key the engine or llama-swap expects (only needed for model switching)
        "api_key_file": "",
    },
    "display": {
        "accent": "green",            # green | amber | cyan | red
        "cpu_tiles": "auto",          # auto | square | strips
        "graph_style": "area",        # area | line | blocks | spark
        "graph_window": "2m",         # 30s | 2m | 10m
        "graphs": ["tps", "power", "util", "vram", "cpupw", "plat", "cpu", "gputemp"],
        "chips": ["engine", "uptime"],  # engine | mode | uptime | context
        "chip_colours": True,
    },
    "alerts": {"rules": ["ssd", "cache", "hot"], "gpu_temp": 78, "ssd_mbs": 300, "pressure": 3.0},
    "qr": {
        "enabled": False,
        # url-key | key | json
        "payload": "url-key",
        # address other devices use to reach the server, for example http://192.168.1.20:8080
        "public_url": "",
        # a file holding a fixed API key. Ignored when the gate is running (it writes its own state file).
        "key_file": "",
        "mask": True,
        # q swaps the real code for a decoy one (a privacy shield for the screen). The default is a rickroll,
        # kept short so its code fits the panel: a longer address makes a bigger code.
        "decoy_url": "https://media.giphy.com/media/UoTiYh27n5nnmVjAi6/giphy.gif",
        "decoy_default": False,
    },
    "live": {"file": ""},
    "gate": {
        # auth = false: no keys, the gate only forwards requests and feeds the live-text panel (use it on localhost)
        "auth": True,
        "listen": "0.0.0.0:8100",
        "upstream": "http://127.0.0.1:8080",
        "rotate_at": "00:00",
        "grace_minutes": 60,
        "state_file": "~/.local/state/inference-monitor/keys.json",
        "live_file": "~/.local/state/inference-monitor/live.json",
    },
    "switch": {
        # auto | llama-swap | command | off
        "backend": "auto",
        # for the command backend: [{name = "Qwen4 IQ4_XS", command = "systemctl --user restart strata-iq4"}]
        "models": [],
        # for the Vibed Strata fork: a folder of its JSON configs and a command template with {config}
        "strata_config_dir": "",
        "strata_command": "",
    },
    "control": {"socket": ""},
}


def expand(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path)))


def config_path(explicit: str | None = None) -> Path:
    if explicit:
        return expand(explicit)
    env = os.environ.get("INFERENCE_MONITOR_CONFIG")
    if env:
        return expand(env)
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "inference-monitor" / "config.toml"


def merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge(out[key], value)
        else:
            out[key] = value
    return out


def load(explicit: str | None = None) -> dict:
    path = config_path(explicit)
    if not path.exists():
        return copy.deepcopy(DEFAULTS)
    with open(path, "rb") as f:
        return merge(DEFAULTS, tomllib.load(f))


def example_toml() -> str:
    return """# inference-monitor configuration. Every setting is optional; delete what you do not need.

[engine]
kind = "auto"             # auto | llamacpp | strata
# url = "http://127.0.0.1:8080"
# swap_url = "http://127.0.0.1:8090"   # llama-swap, for model switching
# api_key_file = "~/.config/inference-monitor/api-key"

[display]
accent = "green"          # green | amber | cyan | red
cpu_tiles = "auto"        # auto | square | strips
graph_style = "area"      # area | line | blocks | spark
graph_window = "2m"       # 30s | 2m | 10m
chips = ["engine", "uptime"]

[alerts]
rules = ["ssd", "cache", "hot"]
gpu_temp = 78
ssd_mbs = 300

[qr]
enabled = false
payload = "url-key"       # url-key | key | json
# public_url = "http://192.168.1.20:8080"
# key_file = "~/.config/inference-monitor/api-key"

[switch]
backend = "auto"          # auto | llama-swap | command | off
# [[switch.models]]
# name = "Qwen4 IQ4_XS"
# command = "systemctl --user restart strata-iq4"
"""
