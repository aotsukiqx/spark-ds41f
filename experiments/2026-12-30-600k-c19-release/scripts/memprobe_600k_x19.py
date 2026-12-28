#!/usr/bin/env python3
"""19 x 600k memory + KV-occupancy probe for the item-167 candidate window (arm A'').

Sends 19 concurrent near-600k prefills (max_tokens 1, per-stream distinct text --
the A' window's prefix-cache lesson D8: byte-identical payloads get absorbed, 92%
hit, KV 0.0%) and samples every node's /proc/meminfo MemAvailable and the
spark-ds41f container's cgroup memory every 10 seconds while they run and for 60 s
after; on the head node it also reads /metrics' cache-usage gauge (the KV-pool
occupancy trace A' never sampled). The stability gate is the brief's: any node,
any sample, MemAvailable < 3.0 GiB, or the gauge's peak > 1.0, is unstable.

All files this script writes go to $RH (the checkout's receipts/head; the A' lesson D7/D10:
a script writing its JSON into the checkout CWD dirties the checkout and breaks
the restore's clean-tree gate and every brief printer).

usage: memprobe_600k_x19.py URL [--streams 19] [--tokens 596000] [--interval 10] [--tail 60] [--timeout 3600]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

NODES = ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7")


def out_dir() -> Path:
    """$RH -- experiments/2026-12-27-600k-c19/receipts/head inside the checkout the
    remote body runs from (the brief exports RH; never the home dir, never ~)."""
    env = os.environ.get("RH") or "experiments/2026-12-27-600k-c19/receipts/head"
    p = Path(env)
    if not p.is_absolute():
        p = Path.cwd() / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def node_sample(host: str) -> dict:
    """One MemAvailable + container-cgroup reading from a node, over ssh."""
    cmd = ["ssh", "-n", host,
           "ava=$(awk '/MemAvailable/{printf \"%.2f\", $2/1048576}' /proc/meminfo); "
           "pid=$(docker inspect spark-ds41f --format '{{.State.Pid}}' 2>/dev/null); "
           "cg=''; if [ -n \"$pid\" ]; then cg=$(awk '{printf \"%.2f\", $1/1073741824}' "
           "/sys/fs/cgroup/system.slice/docker-$pid.scope/memory.current 2>/dev/null || "
           "awk '{printf \"%.2f\", $1/1073741824}' /proc/$pid/root/sys/fs/cgroup/memory.current 2>/dev/null); fi; "
           "echo \"$ava $cg\""]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip()
    parts = out.split()
    return {"node": host,
            "mem_available_gib": float(parts[0]) if parts and parts[0] else None,
            "cgroup_gib": float(parts[1]) if len(parts) > 1 and parts[1] else None}


def kv_sample(url: str) -> dict:
    """One /metrics read of the KV-pool occupancy gauge.

    The gauge's exact name varies across vLLM versions; accept the known cache-usage
    spellings, take their max, and record which names were seen so the receipt is
    self-describing. A read with no gauge found is an error entry, not a zero.
    """
    try:
        with urllib.request.urlopen(url + "/metrics", timeout=30) as r:
            text = r.read().decode()
    except Exception as e:  # noqa: BLE001 - a missed sample is recorded, not fatal
        return {"kv_error": str(e)}
    names = ("vllm:gpu_cache_usage_perc", "vllm:kv_cache_usage_perc", "gpu_cache_usage_perc",
             "gpu_cache_usage%", "kv_cache_usage_perc", "kv_cache_usage%",
             "cache_usage_perc", "gpu_cache_usage")
    vals: list[float] = []
    seen: list[str] = []
    for line in text.splitlines():
        for name in names:
            if line.startswith(name):
                try:
                    vals.append(float(line.rsplit(" ", 1)[1]))
                    if name not in seen:
                        seen.append(name)
                except ValueError:
                    pass
    if not vals:
        return {"kv_error": "no cache-usage gauge found in /metrics"}
    return {"kv_cache_usage": max(vals), "kv_gauge_names": seen}


def sampler(stop: threading.Event, interval: int, samples: list, url: str | None) -> None:
    while not stop.is_set():
        for host in NODES:
            try:
                samples.append(node_sample(host))
            except Exception as e:  # noqa: BLE001 - a missed sample is recorded, not fatal
                samples.append({"node": host, "error": str(e)})
        if url:
            entry = kv_sample(url)
            entry["kv"] = True  # tag so the aggregator can pick it out
            samples.append(entry)
        stop.wait(interval)


_RUN_MARK = time.time_ns()


def distinct_text(tokens: int, streams: int) -> list[str]:
    """Per-stream distinct text: one shared sentence plus one stream-unique sentence,
    repeated. Distinctness defeats the prefix cache (A' D8: byte-identical payloads
    got absorbed, KV stayed 0.0); ~4 chars/token is only the fill estimate."""
    shared = "The committee reviewed the proposal and asked for one more revision. "
    per = "Stream {} of this review carries its own distinct sentences, figures and deadlines. "
    pieces: list[str] = []
    for s in range(streams):
        chunk = f"[run {_RUN_MARK} stream {s}]\n" + shared + per.format(s)
        reps = max(2, (tokens * 4) // len(chunk) + 2)
        pieces.append(chunk * reps)
    return pieces


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--streams", type=int, default=19)
    ap.add_argument("--tokens", type=int, default=596000)
    ap.add_argument("--interval", type=int, default=10)
    ap.add_argument("--tail", type=int, default=60)
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()

    texts = distinct_text(args.tokens, args.streams)
    stop = threading.Event()
    samples: list = []
    thread = threading.Thread(target=sampler, args=(stop, args.interval, samples, args.url),
                              daemon=True)
    thread.start()

    failures = 0
    t0 = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.streams) as pool:
        futures = []
        for text in texts:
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
    kv_vals: list[float] = []
    kv_names: set[str] = set()
    kv_errors = 0
    for s in samples:
        if s.get("kv"):
            if "kv_cache_usage" in s:
                kv_vals.append(s["kv_cache_usage"])
                kv_names.update(s.get("kv_gauge_names", ()))
            else:
                kv_errors += 1
            continue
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
    kv_peak = max(kv_vals) if kv_vals else None
    stable = (overall is not None and overall >= 3.0
              and (kv_peak is None or kv_peak <= 1.0))
    out = {"streams_sent": args.streams, "failures": failures, "wall_s": round(wall, 1),
           "nodes": nodes, "min_mem_available_gib_overall": overall,
           "kv_cache_usage_peak": kv_peak,
           "kv_samples": len(kv_vals), "kv_errors": kv_errors,
           "kv_gauge_names": sorted(kv_names),
           "stable": stable}
    path = out_dir() / "mem-600k.json"
    path.write_text(json.dumps(out, indent=1))
    brief = {k: v for k, v in out.items() if k != "nodes"}
    print("summary: " + json.dumps(brief)[:800])
    return 0


def _post(url: str, payload: dict, timeout: int) -> dict:
    req = urllib.request.Request(url + "/v1/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


if __name__ == "__main__":
    sys.exit(main())
