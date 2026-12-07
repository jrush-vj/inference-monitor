"""Keyboard input for the dashboard: a thread that reads single keys from the terminal (Linux, macOS)."""

from __future__ import annotations

import os
import select
import sys
import threading

SEQUENCES = {"\x1b[A": "up", "\x1b[B": "down", "\x1b[C": "right", "\x1b[D": "left", "\x1bOA": "up", "\x1bOB": "down", "\r": "enter", "\n": "enter", "\x03": "ctrl-c"}


def decode(data: str) -> str:
    if data in SEQUENCES:
        return SEQUENCES[data]
    if data == "\x1b":
        return "esc"
    return data[:1].lower() if len(data) == 1 else ""


class KeyReader(threading.Thread):
    """Calls on_key(name) for each key. Does nothing when stdin is not a terminal."""

    def __init__(self, on_key):
        super().__init__(daemon=True)
        self.on_key = on_key
        self.old = None

    def run(self) -> None:
        if not sys.stdin.isatty():
            return
        try:
            import termios
            import tty
        except ImportError:
            return
        fd = sys.stdin.fileno()
        self.old = termios.tcgetattr(fd)
        tty.setcbreak(fd)
        try:
            while True:
                if not select.select([fd], [], [], 0.2)[0]:
                    continue
                data = os.read(fd, 8).decode("utf-8", "ignore")
                key = decode(data)
                if key:
                    self.on_key(key)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, self.old)

    def restore(self) -> None:
        if self.old is not None:
            import termios

            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self.old)
