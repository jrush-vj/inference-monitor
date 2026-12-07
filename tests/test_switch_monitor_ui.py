import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from rich.console import Console

from inference_monitor import config, monitor, switch, ui
from inference_monitor.engines import base


def fake_swap():
    calls = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            calls.append(self.path)
            if self.path == "/running":
                self._send({"running": [{"model": "b", "state": "ready"}]})
            elif self.path == "/v1/models":
                self._send({"data": [{"id": "a", "name": "Model A"}, {"id": "b"}, {"id": "hidden", "unlisted": True}]})
            else:
                self._send({})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            calls.append(("POST", self.path, json.loads(self.rfile.read(n))))
            self._send({})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", calls


def test_llama_swap_lists_models_and_switches():
    srv, url, calls = fake_swap()
    try:
        sw = switch.LlamaSwap(url)
        models = sw.models()
        assert [m["id"] for m in models] == ["a", "b"] and models[1]["loaded"] and not models[0]["loaded"]
        ok, msg = sw.switch("a")
        assert ok
        for _ in range(50):
            if any(isinstance(c, tuple) for c in calls):
                break
            threading.Event().wait(0.05)
        assert "/unload" in calls and ("POST", "/v1/chat/completions", {"model": "a", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 1}) in calls
    finally:
        srv.shutdown()


def test_detect_finds_llama_swap_and_falls_back_to_configured_commands():
    srv, url, _ = fake_swap()
    try:
        cfg = config.load("/nonexistent")
        cfg["engine"]["swap_url"] = url
        assert switch.detect(cfg).name == "llama-swap"
        cfg = config.load("/nonexistent")
        cfg["engine"]["candidates"] = []
        cfg["switch"]["models"] = [{"name": "X", "command": "true"}]
        assert switch.detect(cfg).name == "command"
        cfg["switch"]["backend"] = "off"
        assert switch.detect(cfg).name == "off"
    finally:
        srv.shutdown()


def test_strata_configs_become_switchable_models(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps({"display_name": "Model A", "model_name": "a"}))
    (tmp_path / "b.json").write_text(json.dumps({"model_name": "b"}))
    entries = switch.strata_entries(str(tmp_path), "systemctl --user restart strata@{config}")
    assert [e["name"] for e in entries] == ["Model A", "b"] and "a.json" in entries[0]["command"]


class FakeSwitcher(switch.Switcher):
    name = "fake"

    def __init__(self):
        self.switched = []

    def models(self, state=None):
        return [{"id": "a", "name": "A", "loaded": False}, {"id": "b", "name": "B", "loaded": True}]

    def switch(self, model_id):
        self.switched.append(model_id)
        return True, "ok"


def make_monitor(state="idle"):
    mon = monitor.Monitor(config.load("/nonexistent"))
    mon.switcher = FakeSwitcher()
    mon.data = {"sys": {}, "gpu": {}, "state": {"state": state}}
    return mon


def test_popup_opens_on_the_loaded_model_and_moves():
    mon = make_monitor()
    mon.handle_key("m")
    assert mon.popup["cursor"] == 1
    mon.handle_key("up")
    assert mon.popup["cursor"] == 0
    mon.handle_key("down")
    mon.handle_key("down")
    assert mon.popup["cursor"] == 0  # wraps
    mon.handle_key("esc")
    assert mon.popup is None


def test_popup_switches_with_a_number_and_enter():
    mon = make_monitor()
    mon.handle_key("m")
    mon.handle_key("1")
    mon.handle_key("enter")
    assert mon.switcher.switched == ["a"] and mon.popup is None


def test_switching_while_a_request_runs_needs_a_second_enter():
    mon = make_monitor(state="generating")
    mon.handle_key("m")
    mon.handle_key("1")
    mon.handle_key("enter")
    assert mon.switcher.switched == [] and mon.popup["warn"]
    mon.handle_key("enter")
    assert mon.switcher.switched == ["a"]


def test_control_command_toggles_the_popup_and_q_quits():
    mon = make_monitor()
    mon.handle_command("model-picker")
    assert mon.popup
    mon.handle_command("model-picker")
    assert mon.popup is None
    assert mon.handle_key("q") is True


def snapshot():
    st = base.blank_state()
    st.update(kind="strata", label="Vibed Strata 0.1.60", model_name="Qwen4-35B-A3B", quant="UD-IQ4_XS", model_file="x.gguf", state="generating", tps=48.2, ctx=131072,
              ctx_used=20000, prompt_tokens=18000, decoded=2000, kv_type="int8", expert_slots=1749, expert_cache_mib=3060, experts_total=10240, accepted=88.0, hit_rate=72.0,
              spec="MTP window 3", args="strata --serve --kv int8", model_bytes=20 * 2**30)
    cores = [85.0 if i in (0, 2, 4) else 10.0 + i * 2 for i in range(20)]
    return {"sys": {"uptime_s": 90000, "ram": {"MemTotal": 24 * 2**30, "MemAvailable": 10 * 2**30, "MemFree": 2 * 2**30, "Cached": 12 * 2**30, "SwapTotal": 8 * 2**30, "SwapFree": 8 * 2**30, "AnonPages": 2 * 2**30},
                    "psi": 0.1, "disk_read_mbs": 12.0, "cpu": {"cores": cores, "temp": 61.0, "cpu_power": 38.0, "freq_mhz": 4100.0, "engine_cpus": [0, 2, 4],
                                                                "topology": {"count": 20, "perf": list(range(12)), "eff": list(range(12, 20)), "hybrid": True}}},
            "gpu": {"name": "RTX 4060 Laptop GPU", "vendor": "nvidia", "vram_total": 8 * 2**30, "vram_used": 7 * 2**30, "util": 60.0, "mem_util": 30.0, "power": 62.0, "power_limit": 115.0,
                    "temp": 74.0, "clock": 2300.0, "clock_max": 2595.0, "pstate": "P0", "pcie": "Gen4 x8", "throttle": [], "fan_pct": 70.0},
            "state": st, "qr": {"payload": "http://192.168.1.2:8100#sk-imon-abcdef", "key": "sk-imo…cdef", "next_rotation": 4e9, "url": "http://192.168.1.2:8100"},
            "hist": {k: [float(i % 50) for i in range(200)] for k in ui.GRAPHS}, "live": {"reasoning": "thinking about it", "answer": "Here is the answer", "model": "m", "done": False},
            "popup": None, "notice": "", "error": "", "sess": {"requests": 3, "tin": 5000, "tout": 900}}


def render(snap, cfg=None, w=184, h=52):
    cfg = cfg or config.load("/nonexistent")
    console = Console(width=w, height=h, force_terminal=True, color_system=None, record=True)
    console.print(ui.build(snap, cfg, console))
    return console.export_text()


def test_dashboard_renders_every_panel():
    cfg = config.load("/nonexistent")
    cfg["qr"]["enabled"] = True
    text = render(snapshot(), cfg)
    for needle in ("LLM DETAILS", "CPU CORES", "GPU STATS", "RAM STATS", "GRAPHS", "LIVE TEXT", "API KEY", "Vibed Strata 0.1.60", "P0", "E7", "AVG", "Expert cache", "Here is the answer"):
        assert needle in text, needle
    assert any(0x2800 <= ord(c) <= 0x28FF for c in text), "graphs should use braille dots"


def test_cpu_panel_shows_a_square_block_and_marks_engine_threads():
    text = render(snapshot())
    rows = [line for line in text.splitlines() if "▏" in line]
    assert len(rows) == 10, "5 rows of tiles, 2 lines each"
    assert "▸P0" in text and "▸P2" in text and "▸P1" not in text


def test_dashboard_renders_without_an_engine_and_without_a_gpu():
    snap = {"sys": snapshot()["sys"], "gpu": {}, "state": None, "qr": None, "hist": {}, "live": {}, "popup": None, "notice": "", "error": "", "sess": {}}
    text = render(snap)
    assert "no engine found" in text and "no GPU found" in text


def test_popup_is_drawn_over_the_dashboard():
    snap = snapshot()
    snap["popup"] = {"models": [{"id": "a", "name": "Qwen4 IQ4_XS", "loaded": True}, {"id": "b", "name": "Qwen4 XL", "loaded": False}], "cursor": 0, "warn": False}
    text = render(snap)
    assert "SWITCH MODEL" in text and "Qwen4 XL" in text and "LLM DETAILS" in text
    snap["popup"]["warn"] = True
    assert "Press Enter again" in render(snap)


def test_graph_styles_all_render():
    for style in ("area", "line", "blocks", "spark"):
        cfg = config.load("/nonexistent")
        cfg["display"]["graph_style"] = style
        assert "GRAPHS" in render(snapshot(), cfg)


def test_small_terminals_do_not_crash():
    for w, h in ((80, 24), (120, 30), (200, 60)):
        assert "CPU CORES" in render(snapshot(), None, w, h)


def test_qr_info_masks_the_key_and_reads_a_static_key_file(tmp_path):
    key = tmp_path / "key"
    key.write_text("sk-secret-1234567890abcd\n")
    cfg = config.load("/nonexistent")
    assert monitor.qr_info(cfg) is None
    cfg["qr"].update(enabled=True, key_file=str(key), public_url="http://10.0.0.2:8080")
    cfg["gate"]["state_file"] = str(tmp_path / "none.json")
    info = monitor.qr_info(cfg)
    assert info["payload"] == "http://10.0.0.2:8080#sk-secret-1234567890abcd" and "secret" not in info["key"]
    cfg["qr"]["payload"] = "key"
    assert monitor.qr_info(cfg)["payload"] == "sk-secret-1234567890abcd"


def test_command_entries_are_marked_loaded_by_match():
    sw = switch.Command([{"name": "IQ4 on llama", "command": "true", "match": "IQ4_XS", "engine": "llamacpp"},
                         {"name": "IQ4 on fork", "command": "true", "match": "IQ4_XS", "engine": "strata"}])
    state = {"kind": "strata", "model_file": "Qwen4-UD-IQ4_XS-00001.gguf", "quant": "UD-IQ4_XS"}
    assert [m["loaded"] for m in sw.models(state)] == [False, True]
    assert [m["loaded"] for m in sw.models(None)] == [False, False]


def test_live_text_is_reread_when_the_file_changes(tmp_path):
    live = tmp_path / "live.json"
    cfg = config.load("/nonexistent")
    cfg["live"]["file"] = str(live)
    mon = monitor.Monitor(cfg)
    assert mon.read_live() == {}
    live.write_text(json.dumps({"answer": "one", "done": False}))
    assert mon.read_live()["answer"] == "one"
    import os
    live.write_text(json.dumps({"answer": "one two", "done": False}))
    os.utime(live, (live.stat().st_atime, live.stat().st_mtime + 5))
    assert mon.snapshot()["live"]["answer"] == "one two"


def qr_monitor(tmp_path, enabled=True):
    key = tmp_path / "key"
    key.write_text("sk-real-secret-1234567890\n")
    cfg = config.load("/nonexistent")
    cfg["qr"].update(enabled=enabled, key_file=str(key), public_url="http://10.0.0.2:8080")
    cfg["gate"]["state_file"] = str(tmp_path / "none.json")
    mon = monitor.Monitor(cfg)
    mon.data = {"sys": {}, "gpu": {}, "state": None, "qr": monitor.qr_info(cfg)}
    return mon, cfg


def test_q_swaps_the_qr_code_for_the_decoy_and_back(tmp_path):
    mon, cfg = qr_monitor(tmp_path)
    real = mon.snapshot()["qr"]["payload"]
    assert real == "http://10.0.0.2:8080#sk-real-secret-1234567890"
    assert mon.handle_key("q") is False              # q no longer quits while the QR panel is on
    shown = mon.snapshot()["qr"]
    assert shown["payload"] == cfg["qr"]["decoy_url"] and shown["decoy"] and shown["next_rotation"] is None
    assert "secret" not in json.dumps(shown) and "10.0.0.2" not in json.dumps(shown)
    mon.handle_key("q")
    assert mon.snapshot()["qr"]["payload"] == real
    assert mon.handle_key("ctrl-c") is True


def test_q_still_quits_when_there_is_no_qr_panel(tmp_path):
    mon, _ = qr_monitor(tmp_path, enabled=False)
    assert mon.handle_key("q") is True


def test_decoy_can_be_the_default_and_toggled_from_the_control_socket(tmp_path):
    mon, cfg = qr_monitor(tmp_path)
    mon.handle_command("toggle-decoy")
    assert mon.snapshot()["qr"]["decoy"]
    cfg["qr"]["decoy_default"] = True
    assert monitor.Monitor(cfg).qr_decoy is True


def test_decoy_panel_draws_the_decoy_code_and_never_the_real_key(tmp_path):
    from inference_monitor import widgets
    mon, cfg = qr_monitor(tmp_path)
    mon.handle_key("q")
    snap = snapshot()
    snap["qr"] = mon.snapshot()["qr"]
    text = render(snap, cfg)
    expected = widgets.qr_rows(cfg["qr"]["decoy_url"], quiet=1)
    assert all(row in text for row in expected[:3]), "the decoy code must fit the panel"
    assert "API KEY" in text and "secret" not in text and "terminal too small" not in text
