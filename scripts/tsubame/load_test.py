"""Load test of a model server: how does the generation speed change with the number of requests running at once?

Written 2026-11-26 after the two 27B jobs of tsubame-matrix-quote (docs/tsubame.md, sizing note): at 8 concurrent
trials a node_q job kept about 7 of the server's 32 request slots busy and never had a request waiting. Before the
concurrency of a later experiment is raised, this measures what more requests cost each single request, because a
slower request makes a step longer and a step that reaches its time limit is a changed result.

For each level N (default 8, 16, 24) the script runs N workers. A worker behaves like an agent's conversation: it
starts from a long prompt of its own (sizes cycle through --context-tokens, so the server holds a mix like the real
one: in those two jobs a call's prompt was 17k to 27k tokens at the median and 48k to 78k at the 90th percentile) and
then sends turn after turn, each turn adding the reply and a short new request, so the prefix cache is hit as in a
real run. The clock of a level starts when every worker has its first reply (the uncached first prompt is warm-up)
and runs --seconds. Meanwhile the server's /metrics page is read every five seconds.

Reported per level: generated tokens per second over all requests, tokens per second of a single request (median and
slowest tenth), the request latency, the slowdown of a single request against the first level, requests running and
waiting and the KV cache use as the server saw them, and errors. Standard library only.

    uv run python scripts/tsubame/load_test.py --base-url "$YUKA_BASE_URL" --model "$VLLM_SERVED_NAME" \
        --extra-body "$VLLM_PROBE_EXTRA_BODY" --out "$JOBS_DIR/serve-logs/${JOB_ID}__load.json"

The key is read from YUKA_API_KEY. In a job it runs when YUKA_LOAD_TEST=1 (scripts/tsubame/job_harbor.sh), after the
server is ready and before any cell: about four minutes a level, so about 0.05 pt on node_q for three levels.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics as st
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

CHARS_PER_TOKEN = 3.6      # rough, for sizing the filler; the report gives the prompt sizes the server counted
WORDS = ("ledger account balance transfer window bucket token patch merge diff index cursor schedule zone formula "
         "cell range parse error value result buffer cache entry record stream batch commit retry limit").split()


def filler(rng: random.Random, tokens: int) -> str:
    """Code-like text of about `tokens` tokens that no other worker shares."""
    out, size, target = [], 0, int(tokens * CHARS_PER_TOKEN)
    while size < target:
        a, b, c = (rng.choice(WORDS) for _ in range(3))
        line = f"def {a}_{b}_{rng.randrange(10**6)}({c}, n={rng.randrange(100)}):  # {rng.choice(WORDS)} {rng.choice(WORDS)}\n    return {c}.{a}(n) if n else {b}_{rng.randrange(1000)}({c})\n"
        out.append(line)
        size += len(line)
    return "".join(out)


class Server:
    def __init__(self, base_url: str, model: str, key: str, extra_body: dict, max_tokens: int, timeout: float):
        self.base, self.model, self.key, self.extra, self.max_tokens, self.timeout = base_url.rstrip("/"), model, key, extra_body, max_tokens, timeout

    def chat(self, messages: list[dict]) -> dict:
        body = {"model": self.model, "messages": messages, "max_tokens": self.max_tokens, "temperature": 0.7, **self.extra}
        req = urllib.request.Request(self.base + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.load(r)

    def metrics(self) -> dict[str, float]:
        """requests running and waiting and the KV cache share, whatever this server version calls them."""
        root = self.base[:-3] if self.base.endswith("/v1") else self.base
        try:
            with urllib.request.urlopen(root + "/metrics", timeout=5) as r:
                text = r.read().decode(errors="replace")
        except (OSError, urllib.error.URLError):
            return {}
        out: dict[str, float] = {}
        for line in text.splitlines():
            if line.startswith("#") or " " not in line:
                continue
            name, value = line.rsplit(" ", 1)
            for key, part in (("running", "num_requests_running"), ("waiting", "num_requests_waiting"), ("kv_cache", "cache_usage_perc")):
                if part in name and "prefix" not in name:
                    try:
                        out[key] = out.get(key, 0.0) + float(value)
                    except ValueError:
                        pass
        return out


def run_level(server: Server, n: int, seconds: float, contexts: list[int], seed: int, warmup_limit: float) -> dict:
    lock = threading.Lock()
    calls: list[dict] = []          # one row per finished request
    errors: list[str] = []
    warm = [False] * n
    stop = threading.Event()

    def worker(i: int) -> None:
        rng = random.Random(seed * 1000 + i)
        start_tokens = contexts[i % len(contexts)]

        def fresh() -> list[dict]:
            return [{"role": "system", "content": "You are reviewing a code base. Answer at length, in prose."},
                    {"role": "user", "content": f"Review {seed}-{i}-{rng.randrange(10**9)}.\n\n{filler(rng, start_tokens)}\n\nWrite a detailed review of the first functions above, at least 500 words."}]
        messages = fresh()
        while not stop.is_set():
            t0 = time.monotonic()
            try:
                reply = server.chat(messages)
            except Exception as e:      # an HTTP error or a timeout: note it, start a new conversation, go on
                with lock:
                    errors.append(f"{type(e).__name__}: {str(e)[:120]}")
                warm[i] = True
                messages = fresh()
                time.sleep(1)
                continue
            t1 = time.monotonic()
            usage = reply.get("usage") or {}
            with lock:
                calls.append({"worker": i, "start": t0, "end": t1, "warmup": not warm[i],
                              "prompt_tokens": usage.get("prompt_tokens") or 0, "completion_tokens": usage.get("completion_tokens") or 0})
            warm[i] = True
            text = (reply.get("choices") or [{}])[0].get("message", {}).get("content") or "(no text)"
            messages += [{"role": "assistant", "content": text},
                         {"role": "user", "content": f"{filler(rng, 300)}\nNow review these functions too, at least 500 words."}]

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(n)]
    t_launch = time.monotonic()
    for t in threads:
        t.start()
    while not all(warm) and time.monotonic() - t_launch < warmup_limit:
        time.sleep(0.5)
    t_start = time.monotonic()
    seen: list[dict] = []
    while time.monotonic() - t_start < seconds:
        m = server.metrics()
        if m:
            seen.append(m)
        time.sleep(min(5.0, max(0.1, seconds / 20)))
    t_end = time.monotonic()
    stop.set()
    for t in threads:
        t.join(timeout=server.timeout + 5)

    with lock:
        inside = [c for c in calls if not c["warmup"] and c["start"] >= t_start and c["end"] <= t_end]
        # a request that ends after the window still generated inside it: count its tokens by the share of its time inside
        tokens = sum(c["completion_tokens"] * max(0.0, min(c["end"], t_end) - max(c["start"], t_start)) / max(c["end"] - c["start"], 1e-9)
                     for c in calls if not c["warmup"])
        n_errors, first_errors = len(errors), errors[:3]
    speeds = sorted(c["completion_tokens"] / (c["end"] - c["start"]) for c in inside if c["completion_tokens"])
    lat = sorted(c["end"] - c["start"] for c in inside)
    prompts = sorted(c["prompt_tokens"] for c in inside)

    def q(a: list[float], p: float) -> float | None:
        return a[int(p * (len(a) - 1))] if a else None

    def col(key: str, f) -> float | None:
        v = [m[key] for m in seen if key in m]
        return f(v) if v else None

    return {"level": n, "seconds": round(t_end - t_start, 1), "warmup_seconds": round(t_start - t_launch, 1), "all_warm": all(warm),
            "requests": len(inside), "errors": n_errors, "first_errors": first_errors,
            "total_tokens_per_s": round(tokens / (t_end - t_start), 1),
            "request_tokens_per_s_median": q(speeds, 0.5), "request_tokens_per_s_p10": q(speeds, 0.1),
            "latency_s_median": q(lat, 0.5), "latency_s_p90": q(lat, 0.9),
            "prompt_tokens_median": q(prompts, 0.5), "prompt_tokens_max": prompts[-1] if prompts else None,
            "completion_tokens_mean": st.mean(c["completion_tokens"] for c in inside) if inside else None,
            "server_running_mean": col("running", st.mean), "server_waiting_max": col("waiting", max),
            "server_kv_cache_mean": col("kv_cache", st.mean), "server_kv_cache_max": col("kv_cache", max)}


def report(levels: list[dict]) -> str:
    def f(v, fmt="{:.0f}") -> str:
        return "–" if v is None else fmt.format(v)
    base = levels[0]["request_tokens_per_s_median"] if levels else None

    def kv(v) -> str:       # a share or a percentage, by server version
        return "–" if v is None else f"{v * 100:.0f}%" if v <= 1.5 else f"{v:.0f}%"
    out = ["| requests at once | generated tokens/s, all requests | tokens/s of one request, median (slowest tenth) | one request against the first level | latency, median (90%) s | prompt tokens, median (max) | server: running, waiting (max), KV cache mean (max) | requests | errors |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in levels:
        m = r["request_tokens_per_s_median"]
        slow = "–" if r is levels[0] or not (base and m) else f"{base / m:.2f}× slower" if m < base else f"{m / base:.2f}× faster"
        out.append(f"| {r['level']} | {f(r['total_tokens_per_s'])} | {f(m, '{:.1f}')} ({f(r['request_tokens_per_s_p10'], '{:.1f}')}) | {slow} | "
                   f"{f(r['latency_s_median'], '{:.1f}')} ({f(r['latency_s_p90'], '{:.1f}')}) | {f(r['prompt_tokens_median'])} ({f(r['prompt_tokens_max'])}) | "
                   f"{f(r['server_running_mean'], '{:.1f}')}, {f(r['server_waiting_max'])}, {kv(r['server_kv_cache_mean'])} ({kv(r['server_kv_cache_max'])}) | {r['requests']} | {r['errors']} |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--model", required=True, help="the served model name (without the openai/ prefix)")
    ap.add_argument("--levels", type=int, nargs="+", default=[8, 16, 24])
    ap.add_argument("--seconds", type=float, default=150.0, help="measured time per level, after the warm-up")
    ap.add_argument("--context-tokens", type=int, nargs="+", default=[16000, 24000, 32000, 64000],
                    help="starting prompt sizes; worker i takes entry i modulo the list")
    ap.add_argument("--max-tokens", type=int, default=600, help="reply cap per request (a call's median reply was about 530 tokens)")
    ap.add_argument("--extra-body", default="", help="JSON object added to every request, as the agents send it (e.g. thinking_token_budget)")
    ap.add_argument("--request-timeout", type=float, default=600.0)
    ap.add_argument("--warmup-limit", type=float, default=600.0, help="start the clock after this long even if a worker has no reply yet")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    extra = json.loads(args.extra_body) if args.extra_body.strip() else {}
    server = Server(args.base_url, args.model.removeprefix("openai/"), os.environ.get("YUKA_API_KEY", ""), extra, args.max_tokens, args.request_timeout)
    levels = []
    for k, n in enumerate(args.levels):
        print(f"level {n}: {n} workers, {args.seconds:.0f} s after warm-up", flush=True)
        levels.append(run_level(server, n, args.seconds, args.context_tokens, seed=k + 1, warmup_limit=args.warmup_limit))
        print(json.dumps(levels[-1]), flush=True)
    table = report(levels)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"base_url": args.base_url, "model": server.model, "extra_body": extra, "max_tokens": args.max_tokens,
                                    "context_tokens": args.context_tokens, "levels": levels, "table": table}, indent=1) + "\n")
    print(table)


if __name__ == "__main__":
    main()
