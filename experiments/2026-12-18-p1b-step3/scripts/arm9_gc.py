# SPDX-License-Identifier: Apache-2.0
"""P1b step-3 arm9: GC-controlled single-arm runs (H2 mechanism probe).

Same protocol as arm2 (single side, N calls, CUDA-event timing, production
/metrics + PSI brackets), with one manipulated factor:

  --gc off : gc.disable() after warmup — if the slow mode is Python GC
             pauses landing inside the timed window, the slow rate should
             collapse toward 0.
  --gc log : gc enabled; a gc.callbacks hook records every collection with
             its wall duration, so slow calls can be correlated with
             collections that overlapped the timed window.
  --gc on  : unmodified control (identical to arm2, fresh run).

Per call, also records gc.get_count() before/after and whether a logged
collection overlapped [ev0.record, ev1.record].
"""

import argparse
import gc
import time

import torch

from common3 import (
    TARGET_SHA,
    add_common_args,
    build_problem,
    curl_health,
    make_gate,
    nvidia_smi_sample,
    now_utc,
    sample_cov,
    start_guard,
    timed_call,
    write_json,
)

SLOW_US = 15200.0


class GcLog:
    def __init__(self):
        self.events = []
        self._start = None

    def cb(self, phase, info):
        if phase == "start":
            self._start = time.time()
        else:
            self.events.append({
                "wall": time.time(),
                "gen": info.get("generation"),
                "collected": info.get("collected"),
                "uncollectable": info.get("uncollectable"),
                "dur_s": (time.time() - self._start) if self._start else None,
            })


def main():
    ap = add_common_args(argparse.ArgumentParser())
    ap.add_argument("--side", choices=["baseline", "candidate"], required=True)
    ap.add_argument("--calls", type=int, default=200)
    ap.add_argument("--gc", choices=["on", "off", "log"], default="on")
    args = ap.parse_args()

    t0 = time.time()
    start_guard()
    problem = build_problem(diag="none")
    run_baseline = problem["run_baseline"]
    run_candidate = problem["run_candidate"]
    out_base = problem["out_baseline"]
    out_cand = problem["out_candidate"]

    run_baseline()
    run_candidate()
    torch.cuda.synchronize()
    ref = out_base.clone()
    gate = make_gate(out_base, out_cand, ref, "initial_after_build")
    if not gate["ok"]:
        raise RuntimeError("initial bitwise gate failed")

    fn = run_baseline if args.side == "baseline" else run_candidate
    for _ in range(args.warmup):
        fn()
        torch.cuda.synchronize()
    h = curl_health(args.health_url)
    if h["returncode"] != 0 or h["http_code"] != "200":
        raise RuntimeError(f"health check failed after warmup: {h}")

    gclog = GcLog()
    if args.gc == "off":
        gc.disable()
    elif args.gc == "log":
        gc.callbacks.append(lambda phase, info: gclog.cb(phase, info))

    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    calls = []
    gpu_samples = [{"where": "start", "time_utc": now_utc(), **nvidia_smi_sample()}]
    try:
        for i in range(args.calls):
            pre = sample_cov(args.metrics_url)
            gc_pre = gc.get_count()
            us, wall = timed_call(fn, ev0, ev1)
            gc_post = gc.get_count()
            post = sample_cov(args.metrics_url)
            evs = [e for e in gclog.events
                   if e["wall"] >= wall - (us / 1e6) and e["wall"] <= wall]
            calls.append({
                "i": i,
                "us": us,
                "wall": wall,
                "slow": bool(us >= SLOW_US),
                "gc_count_pre": gc_pre,
                "gc_count_post": gc_post,
                "gc_overlap": evs,
                "cov_pre": pre,
                "cov_post": post,
            })
            if (i + 1) % 10 == 0 or i == args.calls - 1:
                s = nvidia_smi_sample()
                gpu_samples.append({"after_call": i, "time_utc": now_utc(), **s})
                print(f"CALL {args.side} gc={args.gc} {i:03d} us={us:.2f} slow={us >= SLOW_US}", flush=True)
    finally:
        if args.gc == "off":
            gc.enable()
        elif args.gc == "log":
            gc.callbacks.remove(gclog.cb)

    g = make_gate(out_base, out_cand, ref, "gate_end")
    if not g["ok"]:
        raise RuntimeError("final bitwise gate failed")

    slow = sum(1 for c in calls if c["slow"])
    overl = sum(1 for c in calls if c["gc_overlap"])
    both = sum(1 for c in calls if c["slow"] and c["gc_overlap"])
    result = {
        "experiment": "2026-12-18-p1b-step3 arm9 gc control",
        "side": args.side,
        "gc_mode": args.gc,
        "calls": args.calls,
        "slow_boundary_us": SLOW_US,
        "target_sha256": TARGET_SHA,
        "meta": problem["meta"],
        "gates": {"initial_after_build": gate, "gate_end": g},
        "gpu_samples": gpu_samples,
        "calls": calls,
        "gc_events": gclog.events,
        "gc_summary": {
            "n_collections": len(gclog.events),
            "n_calls_slow": slow,
            "n_calls_with_gc_overlap": overl,
            "n_calls_slow_and_overlap": both,
            "slow_rate": slow / len(calls),
            "gc_total_time_s": sum(e["dur_s"] or 0 for e in gclog.events),
        },
        "elapsed_s": time.time() - t0,
    }
    write_json(args.out, result)
    print("SUMMARY", result["gc_summary"], flush=True)
    print("DONE elapsed_s", result["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
