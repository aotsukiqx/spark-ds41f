#!/usr/bin/env python3
"""12 x 600k memory probe for the item-165 candidate window (arm A').

Sends 12 concurrent near-600k prefills (max_tokens 1) and samples every node's
/proc/meminfo MemAvailable and the spark-ds41f container's cgroup memory every
10 seconds while they run and for 60 s after. The stability gate is the brief's:
any node, any sample, MemAvailable < 3.0 GiB is unstable.

usage: memprobe_600k_x12.py URL [--streams 12] [--tokens 596000] [--interval 10]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import subprocess
import sys
import threading
import time
import urllib.request

NODES = ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7")


def node_sample(host: str) -> dict:
    """One MemAvailable + container-cgroup reading from a node, over ssh."""
    script = (
        "awk '/MemAvailable/ {printf \"%.2f\\n\", $2/1048576}' /proc/meminfo; "
        "docker inspect spark-ds41f --format "
        "'{{printf \"%.2f\" (div (index (split \":\" .State.Pid) 0) 1)}}' 2>/dev/null || true"
    )
    # read MemAvailable (GiB) and the container's cgroup memory.current (GiB)
    cmd = ["ssh", "-n", host,
           "ava=$(awk '/MemAvailable/{printf \"%.2f\", $2/1048576}' /proc/meminfo); "
           "pid=$(docker inspect spark-ds41f --format '{{.State.Pid}}' 2>/dev/null); "
           "cg=''; if [ -n \"$pid\" ]; then cg=$(awk '{printf \"%.2f\", $1/1073741824}' "
           "/sys/fs/cgroup/system.slice/docker-$(docker inspect spark-ds41f --format '{{.Id}}').scope/memory.current 2>/dev/null || "
           "awk '{printf \"%.2f\", $1/1073741824}' /sys/fs/cgroup/memory/memory.usage_in_bytes 2>/dev/null); fi; "
           "echo \"$ava $cg\""]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip()
    parts = out.split()
    return {"node": host,
            "mem_available_gib": float(parts[0]) if parts and parts[0] else None,
            "cgroup_gib": float(parts[1]) if len(parts) > 1 and parts[1] else None}


def sampler(stop: threading.Event, interval: int, samples: list) -> None:
    while not stop.is_set():
        for host in NODES:
            try:
                samples.append(node_sample(host))
            except Exception as e:  # noqa: BLE001 - a missed sample is recorded, not fatal
                samples.append({"node": host, "error": str(e)})
        stop.wait(interval)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--streams", type=int, default=12)
    ap.add_argument("--tokens", type=int, default=596000)
    ap.add_argument("--interval", type=int, default=10)
    ap.add_argument("--tail", type=int, default=60)
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()

    sentence = "The committee reviewed the proposal and asked for one more revision. "

    stop = threading.Event()
    samples: list = []
    thread = threading.Thread(target=sampler, args=(stop, args.interval, samples), daemon=True)
    thread.start()

    failures = 0
    t0 = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.streams) as pool:
        futures = []
        for s in range(args.streams):
            # per-stream distinct text: the stream marker sits at the head, so every
            # block hash chain diverges from block 0 - no prefix-cache absorption.
            text = f"[stream {s}]\n" + sentence * (args.tokens // 13 + 2)
            payload = {"model": "deepseek-v4.1-flash", "max_tokens": 1,
                       "messages": [{"role": "user", "content": text}],
                       "chat_template_kwargs": {"thinking": False}}
            futures.append(pool.submit(_post, args.url, payload, args.timeout))
        for f in futures:
            try:
                f.result()
            except Exception as e:  # noqa: BLE001 - recorded as a failed stream
                failures += 1
                print(f"a 600k prefill failed: {e}", file=sys.stderr)
    wall = time.monotonic() - t0
    time.sleep(args.tail)
    stop.set()
    thread.join(timeout=args.interval + 30)

    nodes: dict[str, dict] = {}
    for s in samples:
        entry = nodes.setdefault(s["node"], {"min_mem_available_gib": None,
                                             "peak_cgroup_gib": None, "samples": 0})
        entry["samples"] += 1
        if s.get("mem_available_gib") is not None:
            cur = entry["min_mem_available_gib"]
            entry["min_mem_available_gib"] = (s["mem_available_gib"]
                                              if cur is None else min(cur, s["mem_available_gib"]))
        if s.get("cgroup_gib") is not None:
            cur = entry["peak_cgroup_gib"]
            entry["peak_cgroup_gib"] = (s["cgroup_gib"]
                                        if cur is None else max(cur, s["cgroup_gib"]))
    mins = [v["min_mem_available_gib"] for v in nodes.values()
            if v["min_mem_available_gib"] is not None]
    overall = min(mins) if mins else None
    out = {"streams_sent": args.streams, "failures": failures, "wall_s": round(wall, 1),
           "nodes": nodes, "min_mem_available_gib_overall": overall,
           "stable": overall is not None and overall >= 3.0}
    with open("mem-600k.json", "w") as f:
        json.dump(out, f, indent=1)
    print("summary: " + json.dumps({k: v for k, v in out.items() if k != "nodes"})[:800])
    return 0


def _post(url: str, payload: dict, timeout: int) -> dict:
    req = urllib.request.Request(url + "/v1/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


if __name__ == "__main__":
    sys.exit(main())
