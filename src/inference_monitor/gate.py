"""An optional gate in front of the engine: API keys that rotate on a schedule, plus a tap on the streamed text for the
dashboard's live panel. Clients use the gate's port with the current key; the gate forwards to the engine's own port.

  imon gate            run it (uses the [gate] section of the config)

The current key is written to a state file (mode 0600) that the dashboard reads to draw the QR code."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .config import expand

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade", "content-length", "host", "authorization"}


def new_key() -> str:
    return "sk-imon-" + secrets.token_urlsafe(24)


def next_rotation(rotate_at: str, now: dt.datetime) -> dt.datetime:
    hh, mm = (int(x) for x in rotate_at.split(":"))
    t = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    return t if t > now else t + dt.timedelta(days=1)


class KeyRing:
    def __init__(self, path: Path, rotate_at: str = "00:00", grace_minutes: int = 60, now=time.time):
        self.path, self.rotate_at, self.grace, self.now = path, rotate_at, grace_minutes * 60, now
        self.lock = threading.Lock()
        self.state = self._load()
        if not self.state.get("current"):
            self.rotate()

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state))
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)

    def rotate(self) -> None:
        with self.lock:
            t = self.now()
            old = self.state.get("current")
            self.state = {"current": new_key(), "previous": old or "", "previous_until": t + self.grace if old else 0, "rotated_at": t,
                          "next_rotation": next_rotation(self.rotate_at, dt.datetime.fromtimestamp(t)).timestamp()}
            self._save()

    def tick(self) -> bool:
        if self.now() >= self.state.get("next_rotation", 0):
            self.rotate()
            return True
        return False

    def valid(self, key: str) -> bool:
        if not key:
            return False
        s = self.state
        if secrets.compare_digest(key, s.get("current", "")):
            return True
        return bool(s.get("previous")) and self.now() < s.get("previous_until", 0) and secrets.compare_digest(key, s["previous"])


class LiveTap:
    """Collects the text of a streamed chat completion and writes it where the dashboard reads it."""

    def __init__(self, path: Path | None):
        self.path, self.buf, self.reasoning, self.answer, self.model, self.last = path, b"", "", "", "", 0.0

    def feed(self, chunk: bytes) -> None:
        if not self.path:
            return
        self.buf += chunk
        *lines, self.buf = self.buf.split(b"\n")
        for line in lines:
            if not line.startswith(b"data:") or b"[DONE]" in line:
                continue
            try:
                d = json.loads(line[5:])
            except ValueError:
                continue
            self.model = d.get("model", self.model)
            for ch in d.get("choices", []):
                delta = ch.get("delta") or {}
                self.reasoning += delta.get("reasoning_content") or delta.get("reasoning") or ""
                self.answer += delta.get("content") or ""
        if time.time() - self.last > 0.1:
            self.write(False)

    def write(self, done: bool) -> None:
        if not self.path:
            return
        self.last = time.time()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"model": self.model, "reasoning": self.reasoning[-6000:], "answer": self.answer[-6000:], "done": done, "t": self.last}))
        except OSError:
            pass


def make_handler(ring: "KeyRing | None", upstream: str, live_file: Path | None):
    """ring=None runs the gate without keys: it only forwards requests and taps the streamed text."""
    up = urlparse(upstream)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"  # the end of the body is the end of the connection, which keeps streaming simple

        def log_message(self, *a):
            pass

        def deny(self) -> None:
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            body = b'{"error":{"message":"invalid or expired API key","type":"authentication_error"}}'
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def handle_any(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None  # read it even when refusing: closing with unread data resets the connection
            key = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if ring is not None and not ring.valid(key):
                return self.deny()
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
            conn = http.client.HTTPConnection(up.hostname, up.port or 80, timeout=3600)
            try:
                conn.request(self.command, self.path, body=body, headers=headers)
                r = conn.getresponse()
            except OSError as e:
                self.send_response(502)
                self.end_headers()
                self.wfile.write(f"engine unreachable: {e}".encode())
                return
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in HOP:
                    self.send_header(k, v)
            self.end_headers()
            tap = LiveTap(live_file) if self.path.endswith("/chat/completions") and "text/event-stream" in (r.getheader("Content-Type") or "") else None
            try:
                while True:
                    chunk = r.read1(4096) if hasattr(r, "read1") else r.read(4096)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    if tap:
                        tap.feed(chunk)
            except (OSError, ValueError):
                pass
            finally:
                if tap:
                    tap.write(True)
                conn.close()

        do_GET = do_POST = do_PUT = do_DELETE = do_OPTIONS = handle_any

    return Handler


def serve(cfg: dict) -> None:
    g = cfg["gate"]
    host, _, port = g["listen"].rpartition(":")
    live = expand(g["live_file"]) if g.get("live_file") else None
    ring = None
    if g.get("auth", True):
        ring = KeyRing(expand(g["state_file"]), g["rotate_at"], int(g["grace_minutes"]))

        def rotator() -> None:
            while True:
                ring.tick()
                time.sleep(5)

        threading.Thread(target=rotator, daemon=True).start()
        print(f"gate on {g['listen']} -> {g['upstream']}; keys in {g['state_file']}; next rotation "
              f"{dt.datetime.fromtimestamp(ring.state['next_rotation']):%Y-%m-%d %H:%M}", flush=True)
    else:
        print(f"gate on {g['listen']} -> {g['upstream']}; no keys (live text only)", flush=True)
    ThreadingHTTPServer((host or "0.0.0.0", int(port)), make_handler(ring, g["upstream"], live)).serve_forever()
