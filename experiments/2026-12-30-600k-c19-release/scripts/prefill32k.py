#!/usr/bin/env python3
"""32K prefill x N for the item-165 candidate window (arm A', threshold 16312).

Real-text 32,768-token prefill repeated N times (the recorded suites' prefill step
shape: prompts of ~32,761 real tokens). The reference is the 12-15 record
(manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched/prefill.json): mean 9321.8
tok/s, +-5% band [8855.7, 9787.9]. The report states INSIDE or OUTSIDE; both are
honest outcomes (the threshold moved 16288 -> 16312, which is what this measures).

usage: prefill32k.py URL [--repeats 3] [--timeout T]
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import urllib.request
from pathlib import Path


def tokenize(url: str, text: str) -> int:
    req = urllib.request.Request(url + "/tokenize",
                                 data=json.dumps({"model": "deepseek-v4.1-flash",
                                                  "messages": [{"role": "user", "content": text}]}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return len(json.loads(r.read())["tokens"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=600)
    args = ap.parse_args()

    # real text, ~32.7K tokens: 1,100 lines of the recorded reading-passage style,
    # padded by tokenize-verify to at least 32,768 tokens.
    line = ("The plant operators reviewed the shift log and noted the valve positions "
            "before the inspection began, as the supervisor required. ")
    text = line * 360
    n = tokenize(args.url, text)
    while n < 32768:
        text += line * 10
        n = tokenize(args.url, text)

    samples = []
    failures = 0
    for i in range(args.repeats):
        rtext = f"[repeat {i} {time.time_ns()}]\n" + text  # per-run head marker: block hashes diverge from block 0 (no prefix-cache absorption)
        payload = {"model": "deepseek-v4.1-flash", "stream": True, "max_tokens": 1,
                   "messages": [{"role": "user", "content": rtext}],
                   "chat_template_kwargs": {"thinking": False}}
        req = urllib.request.Request(args.url + "/v1/chat/completions",
                                     data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        t0 = time.monotonic()
        first = None
        try:
            with urllib.request.urlopen(req, timeout=args.timeout) as r:
                for raw in r:
                    body = raw.decode().strip()
                    if not body.startswith("data:"):
                        continue
                    data = body[5:].strip()
                    if data == "[DONE]":
                        break
                    if json.loads(data).get("choices"):
                        first = time.monotonic()
                        break
        except Exception as e:  # noqa: BLE001 - recorded, not fatal
            failures += 1
            print(f"repeat {i}: failed: {e}", file=sys.stderr)
            continue
        ttft = first - t0 if first else None
        if ttft:
            samples.append(round(n / ttft, 1))
    out = {"prompt_tokens": n, "samples": samples,
           "mean_tps": round(statistics.mean(samples), 1) if samples else None,
           "failures": failures,
           "reference_mean_tps": 9321.8, "reference_band": [8855.7, 9787.9]}
    if out["mean_tps"]:
        out["inside_band"] = 8855.7 <= out["mean_tps"] <= 9787.9
    result = dict(out)
    out = Path(os.environ.get("RH", "."))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "prefill32k.json", "w") as f:
        json.dump(result, f, indent=1)
    print("summary: " + json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
