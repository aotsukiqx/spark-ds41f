# SPDX-License-Identifier: Apache-2.0
"""P1b step-3 arm2: single-arm long run for time-clustering (H2).

One side (baseline or candidate) timed N times in one process with CUDA
events; every call carries wall-clock and a production /metrics + PSI
bracket identical to arm1's, so the gap structure matches the interleaved
reference. Slow-event clustering is computed offline by analyze_step3.py
(run-length / conditional slow probability).
"""

import argparse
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


def main():
    ap = add_common_args(argparse.ArgumentParser())
    ap.add_argument("--side", choices=["baseline", "candidate"], required=True)
    ap.add_argument("--calls", type=int, default=200)
    args = ap.parse_args()

    t0 = time.time()
    start_guard(args.health_url)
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

    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    calls = []
    gpu_samples = [{"where": "start", "time_utc": now_utc(), **nvidia_smi_sample()}]
    for i in range(args.calls):
        pre = sample_cov(args.metrics_url)
        us, wall = timed_call(fn, ev0, ev1)
        post = sample_cov(args.metrics_url)
        calls.append({
            "i": i,
            "us": us,
            "wall": wall,
            "slow": bool(us >= SLOW_US),
            "cov_pre": pre,
            "cov_post": post,
        })
        if (i + 1) % 10 == 0 or i == args.calls - 1:
            s = nvidia_smi_sample()
            gpu_samples.append({"after_call": i, "time_utc": now_utc(), **s})
            print(f"CALL {args.side} {i:03d} us={us:.2f} slow={us >= SLOW_US}", flush=True)
        if (i + 1) % 50 == 0:
            g = make_gate(out_base, out_cand, ref, f"gate_call_{i}")
            if not g["ok"]:
                raise RuntimeError(f"bitwise gate failed at call {i}")
    g = make_gate(out_base, out_cand, ref, "gate_end")
    if not g["ok"]:
        raise RuntimeError("final bitwise gate failed")

    result = {
        "experiment": "2026-12-18-p1b-step3 arm2 single-arm",
        "side": args.side,
        "calls": args.calls,
        "slow_boundary_us": SLOW_US,
        "target_sha256": TARGET_SHA,
        "meta": problem["meta"],
        "protocol": {
            "warmup_calls": args.warmup,
            "covariates": "curl /metrics + meminfo + PSI bracket around every call (same as arm1)",
            "clock_locked": False,
        },
        "gates": {"initial_after_build": gate, "gate_end": g},
        "gpu_samples": gpu_samples,
        "calls": calls,
        "gpu_peak_mib": torch.cuda.max_memory_allocated() / 2**20,
        "elapsed_s": time.time() - t0,
    }
    write_json(args.out, result)
    print("DONE elapsed_s", result["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
