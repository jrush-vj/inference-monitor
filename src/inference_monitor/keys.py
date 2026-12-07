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


def decode_all(data: str) -> list[str]:
    """Split what one read returned into keys: fast typing or a paste can deliver several at once."""
    keys, i = [], 0
    while i < len(data):
        if data[i] == "\x1b" and data[i + 1:i + 2] in ("[", "O") and i + 2 < len(data):
            keys.append(decode(data[i:i + 3]))
            i += 3
        else:
            keys.append(decode(data[i]))
            i += 1
    return [k for k in keys if k]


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
                for key in decode_all(data):
                    self.on_key(key)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, self.old)

    def restore(self) -> None:
        if self.old is not None:
            import termios

            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self.old)
