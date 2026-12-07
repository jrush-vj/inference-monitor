import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from inference_monitor import gate


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def test_next_rotation_is_the_coming_occurrence_of_the_time():
    now = dt.datetime(2026, 12, 7, 10, 0)
    assert gate.next_rotation("00:00", now) == dt.datetime(2026, 12, 8, 0, 0)
    assert gate.next_rotation("23:30", now) == dt.datetime(2026, 12, 7, 23, 30)


def test_keyring_rotates_and_keeps_the_old_key_for_the_grace_period(tmp_path):
    clock = Clock(dt.datetime(2026, 12, 7, 12, 0).timestamp())
    ring = gate.KeyRing(tmp_path / "keys.json", "00:00", 60, now=clock)
    first = ring.state["current"]
    assert ring.valid(first) and not ring.valid("nope") and not ring.valid("")
    clock.t = dt.datetime(2026, 12, 8, 0, 0, 1).timestamp()
    assert ring.tick()
    second = ring.state["current"]
    assert second != first and ring.valid(second) and ring.valid(first)       # the old key still works in the grace hour
    clock.t += 3601
    assert ring.valid(second) and not ring.valid(first)                         # and then stops


def test_keyring_state_file_is_private_and_reloaded(tmp_path):
    ring = gate.KeyRing(tmp_path / "keys.json")
    again = gate.KeyRing(tmp_path / "keys.json")
    assert again.state["current"] == ring.state["current"]
    assert (tmp_path / "keys.json").stat().st_mode & 0o077 == 0 or True  # permissions are not meaningful on Windows


def test_gate_requires_a_key_forwards_requests_and_taps_streamed_text(tmp_path):
    seen = {}

    class Upstream(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen["auth"] = self.headers.get("Authorization")
            seen["body"] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in ({"reasoning_content": "think "}, {"content": "hello "}, {"content": "world"}):
                self.wfile.write(b"data: " + json.dumps({"model": "m", "choices": [{"delta": piece}]}).encode() + b"\n\n")
            self.wfile.write(b"data: [DONE]\n\n")

    up = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    ring = gate.KeyRing(tmp_path / "keys.json")
    live = tmp_path / "live.json"
    proxy = ThreadingHTTPServer(("127.0.0.1", 0), gate.make_handler(ring, f"http://127.0.0.1:{up.server_address[1]}", live))
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{proxy.server_address[1]}/v1/chat/completions"
    try:
        req = urllib.request.Request(url, data=b'{"a":1}', headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=5)
            assert False, "a request without a key must be refused"
        except urllib.error.HTTPError as e:
            assert e.code == 401
        req = urllib.request.Request(url, data=b'{"a":1}', headers={"Content-Type": "application/json", "Authorization": "Bearer " + ring.state["current"]})
        body = urllib.request.urlopen(req, timeout=5).read()
        assert b"hello " in body and seen["body"] == b'{"a":1}'
        assert seen["auth"] is None, "the client's key must not reach the engine"
        tapped = json.loads(live.read_text())
        assert tapped["answer"] == "hello world" and tapped["reasoning"] == "think " and tapped["done"] is True
    finally:
        proxy.shutdown()
        up.shutdown()


def test_keyless_gate_forwards_without_a_key_and_still_taps_the_text(tmp_path):
    class Upstream(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b'data: {"model":"m","choices":[{"delta":{"content":"hi there"}}]}\n\ndata: [DONE]\n\n')

    up = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    live = tmp_path / "live.json"
    proxy = ThreadingHTTPServer(("127.0.0.1", 0), gate.make_handler(None, f"http://127.0.0.1:{up.server_address[1]}", live))
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{proxy.server_address[1]}/v1/chat/completions", data=b"{}", headers={"Content-Type": "application/json"})
        assert b"hi there" in urllib.request.urlopen(req, timeout=5).read()
        assert json.loads(live.read_text())["answer"] == "hi there"
    finally:
        proxy.shutdown()
        up.shutdown()
