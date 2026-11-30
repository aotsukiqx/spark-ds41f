#!/usr/bin/env python3
"""The engine's step-tokens histogram, vllm:iteration_tokens_total: one snapshot, or the
increments between two.

usage: hist.py snap OUT.json [--url URL]        write one snapshot (buckets, count, sum, gauges)
       hist.py delta BEFORE.json AFTER.json     print each bucket's and each bucket's own increment

A bucket `le` counts the iterations that scheduled at most `le` tokens, cumulatively; a
bucket's own count is its increment less the previous bucket's. `count` is every iteration,
`sum` every scheduled token. The gauges are vllm:num_requests_running and _waiting. The
default URL is the head's own API port.
"""
import argparse
import json
import sys
import time
import urllib.request

HIST = "vllm:iteration_tokens_total"
GAUGES = {"vllm:num_requests_running": "running", "vllm:num_requests_waiting": "waiting"}


def scrape(url: str) -> dict:
    text = urllib.request.urlopen(url, timeout=10).read().decode()
    out = {"bucket": {}}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        head, _, value = line.rpartition(" ")
        name, _, labels = head.partition("{")
        if name == HIST + "_bucket":
            out["bucket"][labels.split('le="', 1)[1].split('"', 1)[0]] = float(value)
        elif name in (HIST + "_count", HIST + "_sum"):
            out[name.rsplit("_", 1)[1]] = float(value)
        elif name in GAUGES:
            out[GAUGES[name]] = float(value)
    return out


def key(le: str) -> float:
    return float("inf") if le == "+Inf" else float(le)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    snap = commands.add_parser("snap")
    snap.add_argument("out")
    snap.add_argument("--url", default="http://127.0.0.1:8000/metrics")
    delta = commands.add_parser("delta")
    delta.add_argument("before")
    delta.add_argument("after")
    args = parser.parse_args(sys.argv[1:])
    if args.command == "snap":
        snapshot = scrape(args.url)
        snapshot["ts"] = time.time()
        snapshot["utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with open(args.out, "w") as stream:
            json.dump(snapshot, stream)
        print(json.dumps(snapshot))
        return 0
    before = json.load(open(args.before))
    after = json.load(open(args.after))
    buckets = sorted(set(before["bucket"]) | set(after["bucket"]), key=key)
    print(f"{'le':>7s} {'cum+':>7s} {'own+':>7s}   (iterations by scheduled tokens; {before.get('utc')} -> {after.get('utc')})")
    previous = 0.0
    for le in buckets:
        cumulative = after["bucket"].get(le, 0.0) - before["bucket"].get(le, 0.0)
        own = cumulative - previous
        previous = cumulative
        print(f"{le:>7s} {cumulative:7.0f} {own:7.0f}")
    count = after["count"] - before["count"]
    total = after["sum"] - before["sum"]
    mean = total / count if count else 0.0
    print(f"iterations {count:.0f}, tokens {total:.0f}, mean {mean:.1f} tokens an iteration")
    return 0


if __name__ == "__main__":
    sys.exit(main())
