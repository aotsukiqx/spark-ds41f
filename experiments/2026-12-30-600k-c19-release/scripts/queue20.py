#!/usr/bin/env python3
"""20th-request queue probe for the item-167 candidate window (arm A'', max_num_seqs 19).

Run while the 19 x 600k fill of measurement 5.3 is in flight. It sends one more
near-600k request and watches /metrics' vllm:num_requests_waiting peak (the 20th
request should be admitted to the waiting queue, not rejected -- max_num_seqs caps
running streams, not the queue), how long it waits (queue_time from the engine's
per-request metrics or the probe's own timestamps), and the HTTP outcome.

All files this script writes go to $RH (the checkout's receipts/head; A' lesson D7/D10).

usage: queue20.py URL [--tokens 596000] [--timeout 3600]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import threading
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


def waiting_count(url: str) -> float | None:
    try:
        with urllib.request.urlopen(url + "/metrics", timeout=10) as r:
            text = r.read().decode()
    except Exception:  # noqa: BLE001 - a missed poll is not a zero
        return None
    for line in text.splitlines():
        if line.startswith("vllm:num_requests_waiting{"):
            return float(line.rsplit(" ", 1)[1])
    return None


def tokenize_len(url: str, text: str) -> int:
    req = urllib.request.Request(url + "/tokenize",
                                 data=json.dumps({"model": "deepseek-v4.1-flash",
                                                  "messages": [{"role": "user", "content": text}]}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return len(json.loads(r.read())["tokens"])


def build_text(tokens: int) -> str:
    """Distinct text (prefix-cache rule); trimmed to <= tokens by /tokenize."""
    shared = "The committee reviewed the proposal and asked for one more revision. "
    unique = "This twentieth request carries its own distinct figures, deadlines and names. "
    text = (shared + unique) * (tokens // 8 + 2)
    text = f"[run {time.time_ns()}]\n" + text  # per-stream head marker: block hashes diverge from block 0 (no prefix-cache absorption)
    n = tokenize_len(_url, text)
    while n > tokens:
        cut = max(1, int(len(text.split()) * (tokens / n) * 0.98))
        text = " ".join(text.split()[:cut])
        n = tokenize_len(_url, text)
    return text


_url: str = "http://127.0.0.1:8000"


def main() -> int:
    global _url
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--tokens", type=int, default=596000)
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()
    _url = args.url

    stop = threading.Event()
    polls: list[float] = []
    peak = [0.0, 0]  # peak waiting, poll count

    def poller() -> None:
        while not stop.is_set():
            w = waiting_count(_url)
            if w is not None:
                peak[1] += 1
                peak[0] = max(peak[0], w)
            polls.append(time.monotonic())
            stop.wait(2.0)

    thread = threading.Thread(target=poller, daemon=True)
    thread.start()

    text = build_text(args.tokens)
    payload = {"model": "deepseek-v4.1-flash", "max_tokens": 1,
               "messages": [{"role": "user", "content": text}],
               "chat_template_kwargs": {"thinking": False}}
    req = urllib.request.Request(args.url + "/v1/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    status = None
    t0 = time.monotonic()
    first = None
    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as r:
            status = r.status
            body_text = r.read().decode()
    except urllib.error.HTTPError as e:
        status = e.code
        body_text = e.read().decode()[:400]
    sent = time.monotonic()
    elapsed = sent - t0
    finish = None
    if status == 200:
        try:
            finish = json.loads(body_text)["choices"][0].get("finish_reason")
        except Exception:  # noqa: BLE001 - non-JSON body recorded verbatim
            finish = body_text[:120]
    time.sleep(5)
    stop.set()
    thread.join(timeout=10)
    out = {"prompt_tokens": getattr(build_text, "last_n", None),
           "http_status": status, "queue_or_prefill_wall_s": round(elapsed, 2),
           "waiting_peak": peak[0], "waiting_polls": peak[1],
           "finish_reason": finish,
           "note": "wall includes queue wait + 600k prefill; waiting_peak>0 means the request entered the waiting queue"}
    path = out_dir() / "queue-20.json"
    path.write_text(json.dumps(out, indent=1))
    print("summary: " + json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
