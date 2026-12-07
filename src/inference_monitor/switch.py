"""Switching the loaded model from the dashboard.

Backends:
  llama-swap  lists the models llama-swap serves, unloads the current one and loads the chosen one.
  command     runs a shell command you configured for each model. The Vibed Strata fork uses this: point
              strata_config_dir at a folder of its JSON configs and strata_command at a restart command with {config}.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import threading
import urllib.request
from pathlib import Path

from .config import expand
from .engines import base


class Switcher:
    name = "off"

    def models(self, state: dict | None = None) -> list[dict]:
        return []

    def current(self) -> str:
        return ""

    def switch(self, model_id: str) -> tuple[bool, str]:
        return False, "model switching is not set up"


def read_key(cfg: dict) -> str:
    path = cfg["engine"].get("api_key_file")
    if not path:
        return ""
    try:
        return expand(path).read_text().split()[-1]
    except (OSError, IndexError):
        return ""


class LlamaSwap(Switcher):
    name = "llama-swap"

    def __init__(self, url: str, key: str = ""):
        self.url = url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {key}"} if key else {}

    @staticmethod
    def probe(url: str, key: str = "") -> bool:
        r = base.http_json(url.rstrip("/") + "/running", headers={"Authorization": f"Bearer {key}"} if key else {})
        return isinstance(r, dict) and "running" in r

    def models(self, state: dict | None = None) -> list[dict]:
        data = (base.http_json(self.url + "/v1/models", headers=self.headers) or {}).get("data", [])
        cur = self.current()
        return [{"id": m["id"], "name": m.get("name") or m["id"], "loaded": m["id"] == cur} for m in data if not m.get("unlisted")]

    def current(self) -> str:
        running = (base.http_json(self.url + "/running", headers=self.headers) or {}).get("running", [])
        for r in running:
            if r.get("state") in ("ready", "starting"):
                return r.get("model", "")
        return ""

    def switch(self, model_id: str) -> tuple[bool, str]:
        def work() -> None:
            base.http_json(self.url + "/unload", headers=self.headers, timeout=60)
            body = json.dumps({"model": model_id, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 1}).encode()
            hdr = dict(self.headers, **{"Content-Type": "application/json"})
            base.http_json(self.url + "/v1/chat/completions", headers=hdr, data=body, timeout=900)  # loading the model takes a while

        threading.Thread(target=work, daemon=True).start()
        return True, f"loading {model_id} …"


class Command(Switcher):
    name = "command"

    def __init__(self, entries: list[dict]):
        self.entries = entries

    def models(self, state: dict | None = None) -> list[dict]:
        """An entry counts as loaded when its `match` text appears in the running model's file name or quantisation
        (and its optional `engine` is the running engine), so the popup can show which model is current."""
        state = state or {}
        text = (str(state.get("model_file", "")) + " " + str(state.get("quant", ""))).lower()
        out = []
        for e in self.entries:
            match = str(e.get("match", "")).lower()
            loaded = bool(e.get("loaded")) or bool(match and match in text and e.get("engine") in (None, state.get("kind")))
            out.append({"id": e["name"], "name": e["name"], "loaded": loaded})
        return out

    def switch(self, model_id: str) -> tuple[bool, str]:
        for e in self.entries:
            if e["name"] == model_id:
                subprocess.Popen(e["command"], shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                return True, f"started: {e['command'][:60]}"
        return False, "unknown model"


def strata_entries(directory: str, template: str, running_config: str = "") -> list[dict]:
    out = []
    for path in sorted(Path(expand(directory)).glob("*.json")):
        try:
            cfg = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        out.append({"name": cfg.get("display_name") or cfg.get("model_name") or path.stem,
                    "command": template.replace("{config}", shlex.quote(str(path))), "loaded": str(path) == running_config})
    return out


def detect(cfg: dict) -> Switcher:
    sw = cfg["switch"]
    backend = sw.get("backend", "auto")
    key = read_key(cfg)
    if backend == "off":
        return Switcher()
    if backend in ("auto", "llama-swap"):
        urls = [cfg["engine"].get("swap_url")] + [f"http://127.0.0.1:{p}" for p in cfg["engine"].get("candidates", [])]
        for url in filter(None, urls):
            if LlamaSwap.probe(url, key):
                return LlamaSwap(url, key)
        if backend == "llama-swap":
            return Switcher()
    if sw.get("models"):
        return Command(list(sw["models"]))
    if sw.get("strata_config_dir") and sw.get("strata_command"):
        return Command(strata_entries(sw["strata_config_dir"], sw["strata_command"]))
    return Switcher()
