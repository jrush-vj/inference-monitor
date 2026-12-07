"""The sampler: collects host, GPU and engine statistics once a second and keeps the history the graphs draw."""

from __future__ import annotations

import json
import socket
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlparse

from . import control, engines, gpu, switch
from .config import expand
from .system import SystemSampler, engine_cpus

HISTORY_KEYS = ("tps", "power", "util", "vram", "cpupw", "plat", "disk", "cpu", "gputemp", "hit", "mtp", "ctx")
SAMPLE_SECONDS = 0.9
GiB = 1024**3


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def mask_key(key: str) -> str:
    return key if len(key) <= 12 else key[:6] + "…" + key[-4:]


def read_json(path: str) -> dict:
    try:
        return json.loads(expand(path).read_text())
    except (OSError, ValueError):
        return {}


def decoy_qr(cfg: dict) -> dict:
    """The decoy panel: looks like the real one (same title, a masked key line) but encodes the decoy address."""
    import hashlib

    url = cfg["qr"].get("decoy_url") or "https://example.com"
    h = hashlib.sha1(url.encode()).hexdigest()
    return {"payload": url, "key": f"sk-hl-…{h[:4]}", "url": url, "next_rotation": None, "decoy": True}


def qr_info(cfg: dict, engine_url: str = "") -> dict | None:
    """What the QR panel shows: the payload, the key (masked or not) and when the gate rotates it."""
    q = cfg["qr"]
    if not q.get("enabled"):
        return None
    gate = read_json(cfg["gate"]["state_file"]) if cfg["gate"].get("state_file") else {}
    key = gate.get("current", "")
    if not key and q.get("key_file"):
        try:
            key = expand(q["key_file"]).read_text().split()[-1]
        except (OSError, IndexError):
            key = ""
    if not key:
        return {"error": "no key: run `imon gate`, or set [qr] key_file"}
    if q.get("public_url"):
        url = q["public_url"].rstrip("/")
    else:
        gate_port = cfg["gate"]["listen"].rpartition(":")[2] if gate else ""
        port = gate_port or (urlparse(engine_url).port if engine_url else 8080) or 8080
        url = f"http://{lan_ip()}:{port}"
    payload = {"url-key": f"{url}#{key}", "key": key, "json": json.dumps({"u": url + "/v1", "k": key}, separators=(",", ":"))}.get(q["payload"], f"{url}#{key}")
    return {"payload": payload, "key": mask_key(key) if q.get("mask", True) else key, "url": url,
            "next_rotation": gate.get("next_rotation"), "rotated_at": gate.get("rotated_at"), "gate": bool(gate)}


class Monitor(threading.Thread):
    def __init__(self, cfg: dict):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.system = SystemSampler()
        self.engine = None
        self.last_detect = 0.0
        self.data: dict = {"sys": {}, "gpu": {}, "state": None}
        self.hist = {k: deque(maxlen=700) for k in HISTORY_KEYS}
        self.lock = threading.Lock()
        self.switcher = None
        self.popup: dict | None = None
        self.notice = ("", 0.0)
        self.live: dict = {}
        self.error = "starting …"
        self.sess = {"requests": 0, "tin": 0, "tout": 0, "since": time.time()}
        self._current = None
        self._was_busy = False
        self._live_mtime = None
        self.qr_decoy = bool(cfg["qr"].get("decoy_default"))

    # ----- sampling -----
    def run(self) -> None:
        while True:
            started = time.time()
            try:
                self.tick()
                self.error = ""
            except Exception as e:  # noqa: BLE001 - shown in the header instead of crashing the dashboard
                self.error = f"{type(e).__name__}: {e}"[:80]
            time.sleep(max(0.05, SAMPLE_SECONDS - (time.time() - started)))

    def tick(self) -> None:
        s = self.system.sample()
        g = gpu.sample()
        if self.engine is None and time.time() - self.last_detect > 3:
            self.last_detect = time.time()
            self.engine = engines.detect(self.cfg)
        state = None
        if self.engine:
            state = self.engine.sample()
            if state is None:
                self.engine = None
        if state:
            s["cpu"]["engine_cpus"] = sorted(engine_cpus(state.get("pid")))
            self.track_session(state)
        qr = qr_info(self.cfg, (state or {}).get("url", ""))
        with self.lock:
            self.data = {"sys": s, "gpu": g, "state": state, "qr": qr}
            self.record(s, g, state)

    def read_live(self) -> dict:
        """The text of the reply being generated, from the file the gate (or any proxy) writes. Re-read only when it changed,
        and called on every redraw, so the live panel follows the stream instead of the one-second sampler."""
        path = self.cfg["live"].get("file") or self.cfg["gate"].get("live_file")
        if not path:
            return {}
        try:
            mtime = Path(expand(path)).stat().st_mtime
        except OSError:
            return {}
        if mtime != self._live_mtime:
            self._live_mtime, self.live = mtime, read_json(path)
        return self.live

    def track_session(self, st: dict) -> None:
        """Counts finished requests and their tokens since the dashboard started."""
        busy = st["state"] != "idle"
        if busy:
            self._current = (st.get("prompt_tokens", 0), st.get("decoded", 0))
        elif self._was_busy and self._current:
            self.sess["requests"] += 1
            self.sess["tin"] += self._current[0]
            self.sess["tout"] += self._current[1]
            self._current = None
        self._was_busy = busy

    def record(self, s: dict, g: dict, st: dict | None) -> None:
        cores = s["cpu"]["cores"]
        vals = {"tps": (st or {}).get("tps", 0), "power": g.get("power") or 0, "util": g.get("util") or 0, "vram": (g.get("vram_used") or 0) / GiB,
                "cpupw": s["cpu"].get("cpu_power") or 0, "plat": s["cpu"].get("platform_power") or 0, "disk": s.get("disk_read_mbs") or 0,
                "cpu": sum(cores) / max(1, len(cores)), "gputemp": g.get("temp") or 0, "hit": (st or {}).get("hit_rate") or 0,
                "mtp": (st or {}).get("accepted") or 0, "ctx": 100 * (st or {}).get("ctx_used", 0) / max(1, (st or {}).get("ctx", 1))}
        for k, v in vals.items():
            self.hist[k].append(float(v))

    def snapshot(self) -> dict:
        with self.lock:
            snap = dict(self.data)
            if snap.get("qr") and self.qr_decoy:
                snap["qr"] = decoy_qr(self.cfg)
            engine_totals = (self.data.get("state") or {}).get("totals")
            snap.update(hist={k: list(v) for k, v in self.hist.items()}, live=dict(self.read_live()), popup=dict(self.popup) if self.popup else None,
                        notice=self.notice[0] if time.time() < self.notice[1] else "", error=self.error, sess=dict(engine_totals or self.sess),
                        switcher=self.switcher.name if self.switcher else "")
        return snap

    # ----- the model popup -----
    def say(self, text: str, seconds: float = 8.0) -> None:
        self.notice = (text, time.time() + seconds)

    def open_picker(self) -> None:
        if self.switcher is None:
            self.switcher = switch.detect(self.cfg)
        models = self.switcher.models(self.data.get("state"))
        if not models:
            self.say("no models to switch between: see docs/model-switching.md")
            return
        cursor = next((i for i, m in enumerate(models) if m.get("loaded")), 0)
        self.popup = {"models": models, "cursor": cursor, "warn": False, "backend": self.switcher.name}

    def handle_command(self, cmd: str) -> None:
        if cmd == "model-picker":
            self.open_picker() if not self.popup else setattr(self, "popup", None)
        elif cmd == "toggle-decoy":
            self.qr_decoy = not self.qr_decoy
        elif cmd == "rotate-key":
            self.say("rotate the key with `imon gate` (it rotates on schedule)")

    def handle_key(self, key: str) -> bool:
        """Returns True when the dashboard should quit."""
        if self.popup:
            p = self.popup
            if key in ("esc", "q", "m"):
                self.popup = None
            elif key in ("up", "k"):
                p["cursor"], p["warn"] = (p["cursor"] - 1) % len(p["models"]), False
            elif key in ("down", "j"):
                p["cursor"], p["warn"] = (p["cursor"] + 1) % len(p["models"]), False
            elif key.isdigit() and 1 <= int(key) <= len(p["models"]):
                p["cursor"], p["warn"] = int(key) - 1, False
            elif key == "enter":
                busy = (self.data.get("state") or {}).get("state", "idle") != "idle"
                if busy and not p["warn"]:
                    p["warn"] = True
                    return False
                ok, msg = self.switcher.switch(p["models"][p["cursor"]]["id"])
                self.say(msg)
                self.popup = None
            return False
        if key == "q" and self.cfg["qr"].get("enabled"):
            self.qr_decoy = not self.qr_decoy  # with the QR panel on, q swaps the code; Ctrl-C quits
            return False
        if key in ("q", "ctrl-c"):
            return True
        if key == "m":
            self.open_picker()
        return False


def start_control(mon: Monitor) -> None:
    control.serve(control.socket_path(mon.cfg), mon.handle_command)
