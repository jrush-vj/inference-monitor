"""A tiny local control socket, so other programs can talk to the running dashboard.

Send one line, for example:  echo model-picker | socat - UNIX-CONNECT:$XDG_RUNTIME_DIR/inference-monitor/control.sock
Commands: model-picker (open the model popup), toggle-decoy (swap the QR code for the decoy), rotate-key (ask for a new key when the gate is used)."""

from __future__ import annotations

import os
import socket
import threading
from pathlib import Path
from typing import Callable

COMMANDS = {"model-picker", "rotate-key", "toggle-decoy"}


def socket_path(cfg: dict) -> Path:
    if cfg["control"].get("socket"):
        return Path(os.path.expanduser(cfg["control"]["socket"]))
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/inference-monitor-{os.getuid()}"
    return Path(runtime) / "inference-monitor" / "control.sock"


def serve(path: Path, handler: Callable[[str], None]) -> threading.Thread | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if path.exists():
            path.unlink()
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(path))
        os.chmod(path, 0o600)
        srv.listen(4)
    except (OSError, AttributeError):
        return None

    def run() -> None:
        while True:
            try:
                conn, _ = srv.accept()
                with conn:
                    conn.settimeout(1)
                    cmd = conn.recv(64).decode("utf-8", "replace").strip()
                    if cmd in COMMANDS:
                        handler(cmd)
            except OSError:
                continue

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def send(path: Path, command: str) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            s.connect(str(path))
            s.sendall(command.encode() + b"\n")
        return True
    except (OSError, AttributeError):
        return False
