"""scripts/tsubame/load_test.py against a small fake server whose requests get slower as more run at once."""
from __future__ import annotations

import importlib.util
import json
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("load_test", ROOT / "scripts/tsubame/load_test.py")
load_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load_test)


class Fake(BaseHTTPRequestHandler):
    running = 0
    peak = 0
    lock = threading.Lock()
    seen: list[dict] = []
    fail_every = 0          # every n-th request answers 500
    count = 0

    def log_message(self, *a):  # quiet
        pass

    def do_GET(self):
        body = (f"# HELP vllm:num_requests_running x\nvllm:num_requests_running{{model_name=\"m\"}} {Fake.running}\n"
                f"vllm:num_requests_waiting{{model_name=\"m\"}} 0.0\nvllm:kv_cache_usage_perc{{model_name=\"m\"}} {min(1.0, Fake.running / 40)}\n"
                "vllm:prefix_cache_usage_perc 0.9\n").encode()
        self._send(body)

    def _send(self, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with Fake.lock:
            Fake.running += 1
            Fake.peak = max(Fake.peak, Fake.running)
            Fake.count += 1
            n, k = Fake.running, Fake.count
            Fake.seen.append({"auth": self.headers.get("Authorization"), "model": req["model"], "extra": req.get("thinking_token_budget"),
                              "first": req["messages"][1]["content"][:40], "turns": len(req["messages"])})
        try:
            if Fake.fail_every and k % Fake.fail_every == 0:
                self.send_response(500)
                self.end_headers()
                return
            tokens = 20
            time.sleep(tokens / (4000.0 / n))       # 4000 tokens/s shared by the running requests: one request is n times slower at n
            prompt = sum(len(m["content"]) for m in req["messages"]) // 4
            body = json.dumps({"choices": [{"message": {"content": "review text"}}], "usage": {"prompt_tokens": prompt, "completion_tokens": tokens}}).encode()
            self._send(body)
        finally:
            with Fake.lock:
                Fake.running -= 1


def serve():
    Fake.running = Fake.peak = Fake.count = Fake.fail_every = 0
    Fake.seen = []
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/v1"


def test_levels_are_measured_and_the_slowdown_is_reported():
    httpd, url = serve()
    try:
        server = load_test.Server(url, "m", "secret", {"thinking_token_budget": 64}, max_tokens=50, timeout=10)
        levels = [load_test.run_level(server, n, 1.5, [200, 400], seed=k + 1, warmup_limit=10) for k, n in enumerate((2, 6))]
    finally:
        httpd.shutdown()
    a, b = levels
    assert a["all_warm"] and b["all_warm"] and a["errors"] == b["errors"] == 0
    assert Fake.peak == 6
    assert {s["auth"] for s in Fake.seen} == {"Bearer secret"} and {s["extra"] for s in Fake.seen} == {64}
    assert len({s["first"] for s in Fake.seen if s["turns"] == 2}) == 8       # every worker of every level starts from a prompt of its own
    assert max(s["turns"] for s in Fake.seen) > 2                              # and its conversation grows
    # the fake server shares a fixed speed: the total stays near 4000 tokens/s and one request is about three times slower at 6 than at 2
    assert 2500 < a["total_tokens_per_s"] < 4400 and 2500 < b["total_tokens_per_s"] < 4400
    assert 2.0 < a["request_tokens_per_s_median"] / b["request_tokens_per_s_median"] < 4.0
    assert a["server_running_mean"] and b["server_running_mean"] > a["server_running_mean"]
    assert b["server_waiting_max"] == 0 and 0 < b["server_kv_cache_max"] <= 1
    table = load_test.report(levels)
    assert "| 2 |" in table and "| 6 |" in table and "× slower" in table.splitlines()[3]


def test_errors_are_counted_and_do_not_stop_a_level():
    httpd, url = serve()
    Fake.fail_every = 5
    try:
        server = load_test.Server(url, "m", "", {}, max_tokens=50, timeout=10)
        r = load_test.run_level(server, 3, 1.0, [100], seed=1, warmup_limit=10)
    finally:
        httpd.shutdown()
    assert r["errors"] >= 1 and r["requests"] > 0 and "HTTPError" in r["first_errors"][0]


def test_filler_is_about_the_size_asked_for_and_differs_by_seed():
    a, b = load_test.filler(random.Random(1), 1000), load_test.filler(random.Random(2), 1000)
    assert a != b and 0.9 < len(a) / (1000 * load_test.CHARS_PER_TOKEN) < 1.2
