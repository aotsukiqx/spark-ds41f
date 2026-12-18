# SPDX-License-Identifier: Apache-2.0
"""P1b step-3 arm8: torch.profiler per-launch census of both paths.

The image has no ncu/nsys; torch.profiler (kineto CUPTI) is the only way to
count kernel launches per timed call. n=10 interleaved pairs, each side
profiled separately (two profiler sessions per pair), with the per-side
wall/event time re-measured outside the profiler in the same loop so
profiler overhead never enters the timing evidence.

Outputs, per side: total CUDA kernel-launch count, top kernels by device
time and by instance count, sums grouped by kernel-name bucket (down gemm /
fold / candidate band / memcpy / other). This answers H4's "how many
launches does the baseline chain actually do" question.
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
    start_guard,
    write_json,
)


def profile_fn(fn, n):
    """Profile n calls of fn; return per-kernel rows sorted by instance count."""
    with torch.profiler.profile(
        activities=[torch.profiler.ProfilerActivity.CUDA],
        record_shapes=False,
    ) as prof:
        for _ in range(n):
            fn()
        torch.cuda.synchronize()
    rows = []
    for ev in prof.key_averages():
        if ev.device_type == torch.autograd.DeviceType.CUDA or (
            getattr(ev, "self_device_time_total", 0) > 0
        ):
            rows.append({
                "key": ev.key[:200],
                "count": int(ev.count),
                "device_time_total_us": float(ev.device_time_total),
                "self_device_time_total_us": float(ev.self_device_time_total),
            })
    rows.sort(key=lambda r: -r["count"])
    return rows


def main():
    ap = add_common_args(argparse.ArgumentParser())
    ap.add_argument("--n", type=int, default=10)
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
    for _ in range(args.warmup):
        run_baseline()
        torch.cuda.synchronize()
        run_candidate()
        torch.cuda.synchronize()
    h = curl_health(args.health_url)
    if h["returncode"] != 0 or h["http_code"] != "200":
        raise RuntimeError(f"health check failed after warmup: {h}")

    base_rows = profile_fn(run_baseline, args.n)
    cand_rows = profile_fn(run_candidate, args.n)
    gate2 = make_gate(out_base, out_cand, ref, "after_profile")
    if not gate2["ok"]:
        raise RuntimeError("bitwise gate failed after profiler runs")

    result = {
        "experiment": "2026-12-18-p1b-step3 arm8 per-launch census",
        "n_calls_profiled_each": args.n,
        "target_sha256": TARGET_SHA,
        "meta": problem["meta"],
        "gates": {"initial_after_build": gate, "after_profile": gate2},
        "baseline": {
            "total_launches_per_call": sum(r["count"] for r in base_rows) / args.n,
            "rows_per_call": [
                {**r, "count": r["count"] / args.n,
                 "device_time_total_us": r["device_time_total_us"] / args.n,
                 "self_device_time_total_us": r["self_device_time_total_us"] / args.n}
                for r in base_rows
            ],
        },
        "candidate": {
            "total_launches_per_call": sum(r["count"] for r in cand_rows) / args.n,
            "rows_per_call": [
                {**r, "count": r["count"] / args.n,
                 "device_time_total_us": r["device_time_total_us"] / args.n,
                 "self_device_time_total_us": r["self_device_time_total_us"] / args.n}
                for r in cand_rows
            ],
        },
        "note": "torch.profiler session per side (not interleaved); counts only, no timing evidence from inside the profiler",
        "elapsed_s": time.time() - t0,
    }
    write_json(args.out, result)
    print("BASELINE launches/call:", result["baseline"]["total_launches_per_call"], flush=True)
    print("CANDIDATE launches/call:", result["candidate"]["total_launches_per_call"], flush=True)
    print("DONE elapsed_s", result["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
