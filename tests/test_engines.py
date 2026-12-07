import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from inference_monitor import config
from inference_monitor.engines import llamacpp, strata

FIX = Path(__file__).parent / "fixtures"


def serve(routes: dict):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path in routes:
                body = routes[self.path]() if callable(routes[self.path]) else routes[self.path]
                body = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def test_strata_adapter_reads_the_fork_metrics():
    srv, url = serve({"/health": (FIX / "strata_health.json").read_bytes(), "/metrics": (FIX / "strata_metrics.json").read_bytes()})
    try:
        cfg = config.load("/nonexistent")
        cfg["engine"]["url"] = url
        eng = strata.Strata.detect(cfg)
        assert eng is not None
        s = eng.sample()
        assert s["kind"] == "strata" and s["label"].startswith("Vibed Strata")
        assert s["ctx"] == 131072 and s["kv_type"] == "int8"
        assert s["expert_slots"] == 1749 and s["spec"].startswith("MTP")
        assert s["state"] == "idle" and s["recent"] and s["recent"][-1]["decode_tok_s"] > 0
        assert s["totals"]["requests"] > 0
    finally:
        srv.shutdown()


def test_strata_detection_ignores_other_servers():
    srv, url = serve({"/health": {"status": "ok"}})
    try:
        assert not strata.probe(url)
    finally:
        srv.shutdown()


def test_strata_live_states_map_to_dashboard_states():
    metrics = json.loads((FIX / "strata_metrics.json").read_text())
    for live_state, expected in (("reading", "reading prompt"), ("generating", "generating"), ("idle", "idle")):
        metrics["live"].update(state=live_state, prompt_tokens=40, generated=10, max_tokens=300, tok_s=41.3)
        srv, url = serve({"/health": (FIX / "strata_health.json").read_bytes(), "/metrics": json.dumps(metrics).encode()})
        try:
            cfg = config.load("/nonexistent")
            cfg["engine"]["url"] = url
            assert strata.Strata.detect(cfg).sample()["state"] == expected
        finally:
            srv.shutdown()


def test_llamacpp_adapter_reads_slots_and_props(monkeypatch):
    slots = [{"id": 0, "id_task": 7, "is_processing": True, "n_prompt_tokens": 500, "n_prompt_tokens_processed": 500,
              "next_token": [{"n_decoded": 20, "n_remain": 480}], "params": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0}}]
    srv, url = serve({"/props": {"build_info": "b5000-abc", "default_generation_settings": {"n_ctx": 8192}}, "/slots": slots})
    try:
        port = int(url.rsplit(":", 1)[1])
        monkeypatch.setattr(llamacpp, "find_server", lambda procs=None: {"pid": None, "port": port, "model": "/models/Qwen-Q4_K_M.gguf", "ctx": 8192, "ctk": "q8_0", "ctv": "q8_0",
                                                                         "n_cpu_moe": 10, "ngl": "99", "mmproj": False, "spec": "", "args": "-m x"})
        eng = llamacpp.LlamaCpp(config.load("/nonexistent"))
        s = eng.sample()
        assert s["kind"] == "llamacpp" and s["label"] == "llama.cpp b5000"
        assert s["state"] == "generating" and s["decoded"] == 20 and s["quant"] == "Q4_K_M"
        assert s["experts_on_cpu"].startswith("10 of")
        assert s["sampling"]["top_k"] == 20
    finally:
        srv.shutdown()


def test_find_server_picks_out_llama_server_options():
    procs = [(1, ["bash"]), (42, ["/opt/llama/bin/llama-server", "--port", "10101", "-m", "/m/a.gguf", "-c", "4096", "-ctk", "q8_0", "--n-cpu-moe", "8"])]
    found = llamacpp.find_server(procs)
    assert found["pid"] == 42 and found["port"] == 10101 and found["ctx"] == 4096 and found["n_cpu_moe"] == 8


def test_find_strata_processes():
    procs = [(5, ["python", "serve/server.py", "--engine", "strata", "--config", "/c/x.json", "--port", "8095"]), (6, ["/b/strata", "--serve", "--kv", "int8"])]
    found = strata.find_processes(procs)
    assert found["front"]["port"] == 8095 and found["front"]["config"] == "/c/x.json" and found["engine"]["pid"] == 6
