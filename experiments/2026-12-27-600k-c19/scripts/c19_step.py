#!/usr/bin/env python3
"""c19 step measurement for the item-167 candidate window (600k x 19 arm A'').

Nineteen streams hold 32K contexts each (the 2026-12-01-profile reading's口径: the
steady c8 step was 88.5 ms at 32K per stream, c16 130.5 ms with sixteen distinct
prompts; the A' window measured c12 at 71.5-75.9 ms per-request). For each run:
fill the 19 streams' KV with one prefill each, then send one streamed decode request
per stream and read the engine's Prometheus request counters before and after the
window. Both step-time views land on one receipt:

- counter view: wall-window seconds / (running+waiting counter delta) -- the family
  the recorded c8/c16 suite files summarize as steps_per_s (12-16: c8 82.5, c16 126.4);
- per-request view: each streamed request's first/last-token timestamps --
  1000 x (last - first) / (chunks - 1) (the A' window's only readable view).

The A' window's 5.1 counter view was structurally null (post-completion read); here
the before-counter read happens AFTER the fill returns (in-flight between the two
counter reads is only this run's decodes), and the window starts before the decode
threads are submitted.

usage: c19_step.py URL [--runs N] [--seconds S] [--context-tokens 32768] [--streams 19]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import statistics
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def out_dir() -> Path:
    """$RH -- experiments/2026-12-27-600k-c19/receipts/head inside the checkout the
    remote body runs from (the brief exports RH; never the home dir, never ~)."""
    env = os.environ.get("RH") or "experiments/2026-12-27-600k-c19/receipts/head"
    p = Path(env)
    if not p.is_absolute():
        p = Path.cwd() / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def post_json(url: str, path: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(url + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def counter_requests(url: str) -> float:
    """vllm:num_requests_running + waiting -- the scheduler's admission counters.

    The step count between two reads is the decode steps the engine served in that
    window (admitted requests hold counters up for their whole decode)."""
    with urllib.request.urlopen(url + "/metrics", timeout=30) as r:
        text = r.read().decode()
    total = 0.0
    seen = 0
    for line in text.splitlines():
        if line.startswith("vllm:num_requests_running{") or line.startswith("vllm:num_requests_waiting{"):
            total += float(line.rsplit(" ", 1)[1])
            seen += 1
    if seen < 2:
        raise RuntimeError("metrics unreadable: fewer than both counter lines")
    return total


def stream_decode(url: str, prompt: str, max_tokens: int, timeout: float) -> dict:
    """One streamed decode; returns first-token offset, last-token offset, chunk count."""
    payload = {"model": "deepseek-v4.1-flash", "stream": True,
               "messages": [{"role": "user", "content": prompt}],
               "max_tokens": max_tokens,
               "chat_template_kwargs": {"thinking": False}}
    req = urllib.request.Request(url + "/v1/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    first = last = None
    chunks = 0
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if body == "[DONE]":
                break
            chunks += 1
            now = time.monotonic()
            if first is None:
                first = now
            last = now
    return {"first": first, "last": last, "chunks": chunks}


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    at = (len(ordered) - 1) * q
    low = int(at)
    high = min(low + 1, len(ordered) - 1)
    frac = at - low
    return ordered[low] * (1 - frac) + ordered[high] * frac


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--seconds", type=int, default=120)
    ap.add_argument("--context-tokens", type=int, default=32768)
    ap.add_argument("--streams", type=int, default=19)
    ap.add_argument("--timeout", type=int, default=1200)
    args = ap.parse_args()

    # ~4 chars per token is only the fill estimate; the receipt's step figures do not
    # depend on it, and the 600k probe (/tokenize) is the tokenized measurement.
    lorem = ("the quick brown fox jumps over the lazy dog " * 1000)[:args.context_tokens * 4]
    run_rows = []
    counter_views = []
    per_req_views = []
    for i in range(1, args.runs + 1):
        fill_payload = {"model": "deepseek-v4.1-flash", "max_tokens": 1,
                        "chat_template_kwargs": {"thinking": False}}
        for s in range(args.streams):
            post_json(args.url, "/v1/chat/completions",
                      {**fill_payload,
                       "messages": [{"role": "user",
                                     "content": "Summarize the document.\n\n" + lorem + f" variant {s}"}]},
                      timeout=args.timeout)
        # the before-read happens after the fill returns: in-flight between the two
        # counter reads is only this run's own decodes
        before = counter_requests(args.url)
        t0 = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.streams) as pool:
            futures = [pool.submit(stream_decode, args.url,
                                   "Summarize the document.\n\n" + lorem + f" decode {i}/{s}",
                                   4096, args.timeout)
                       for s in range(args.streams)]
            samples = []
            for f in futures:
                try:
                    samples.append(f.result())
                except (urllib.error.URLError, RuntimeError, TimeoutError) as e:
                    print(f"run {i}: a decode request failed: {e}", file=sys.stderr)
        wall = time.monotonic() - t0
        after = counter_requests(args.url)
        steps = after - before
        counter_ms = 1000.0 * wall / steps if steps > 0 else None
        per_req = [1000.0 * (r["last"] - r["first"]) / (r["chunks"] - 1)
                   for r in samples
                   if r["first"] is not None and r["last"] is not None and r["chunks"] > 1]
        row = {"i": i, "wall_s": round(wall, 2), "counter_steps": steps,
               "counter_step_ms_median": round(counter_ms, 2) if counter_ms else None,
               "step_ms_median": round(statistics.median(per_req), 2) if per_req else None,
               "step_ms_p90": round(percentile(per_req, 0.90), 2) if per_req else None,
               "requests_ok": len(per_req)}
        run_rows.append(row)
        if counter_ms:
            counter_views.append(counter_ms)
        if per_req:
            per_req_views.append(statistics.median(per_req))
        print(json.dumps(row))
    summary = {"runs_n": len(run_rows), "runs": run_rows,
               "counter_step_ms_median_overall": round(statistics.median(counter_views), 2) if counter_views else None,
               "step_ms_median_overall": round(statistics.median(per_req_views), 2) if per_req_views else None,
               "reference_c8_ms": 88.5, "reference_c16_ms": 130.5,
               "reference_aprime_c12_per_request_ms": [71.53, 75.88]}
    path = out_dir() / "c19-step.json"
    path.write_text(json.dumps(summary, indent=1))
    print("summary: " + json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
