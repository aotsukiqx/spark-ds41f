#!/usr/bin/env python3
"""600k single-request probe for the item-165 candidate window (arm A', max_model_len 600000).

Measures the actual prompt token count with /tokenize first (never a character
estimate), then sends one streamed chat request with max_tokens 1 -- the whole request
is one prefill -- and reports TTFT, prefill throughput (prompt tokens / TTFT), the
finish reason and whether the completion came back complete. No recorded reference
exists for a 600k prompt; this is the first measurement.

usage: probe_600k.py URL [--tokens 596000] [--timeout T]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--tokens", type=int, default=596000,
                    help="target prompt size in tokens (must stay below the arm's 600000 cap)")
    ap.add_argument("--timeout", type=int, default=1800)
    args = ap.parse_args()

    # A repeated sentence packs at a stable ratio; tokenize, then trim to the target.
    sentence = "The committee reviewed the proposal and asked for one more revision. "
    words_per_call = args.tokens
    text = sentence * (words_per_call // 8 + 2)
    text = f"[run {time.time_ns()}]\n" + text  # per-stream head marker: block hashes diverge from block 0 (no prefix-cache absorption)
    req = urllib.request.Request(args.url + "/tokenize",
                                 data=json.dumps({"model": "deepseek-v4.1-flash",
                                                  "messages": [{"role": "user", "content": text}]}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        n = len(json.loads(r.read())["tokens"])
    # trim by words until at or under target, and keep a rough one-decimal ratio
    while n > args.tokens:
        cut = max(1, int(len(text.split()) * (args.tokens / n) * 0.98))
        text = " ".join(text.split()[:cut])
        with urllib.request.urlopen(urllib.request.Request(
                args.url + "/tokenize",
                data=json.dumps({"model": "deepseek-v4.1-flash",
                                 "messages": [{"role": "user", "content": text}]}).encode(),
                headers={"Content-Type": "application/json"}), timeout=120) as r:
            n = len(json.loads(r.read())["tokens"])

    payload = {"model": "deepseek-v4.1-flash", "stream": True, "max_tokens": 1,
               "messages": [{"role": "user", "content": text}],
               "chat_template_kwargs": {"thinking": False}}
    req = urllib.request.Request(args.url + "/v1/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    first = None
    finish = None
    truncated = True
    with urllib.request.urlopen(req, timeout=args.timeout) as r:
        for raw in r:
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if body == "[DONE]":
                break
            now = time.monotonic()
            chunk = json.loads(body)
            if chunk.get("choices"):
                choice = chunk["choices"][0]
                if choice.get("delta", {}).get("content") and first is None:
                    first = now
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
                    truncated = finish == "length"
    ttft = first - t0 if first is not None else None
    out = {"prompt_tokens": n,
           "ttft_s": round(ttft, 2) if ttft is not None else None,
           "prefill_tps": round(n / ttft, 1) if ttft else None,
           "finish_reason": finish,
           "truncated": truncated}
    result = dict(out)
    out = Path(os.environ.get("RH", "."))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "probe-600k.json", "w") as f:
        json.dump(result, f, indent=1)
    print("summary: " + json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
