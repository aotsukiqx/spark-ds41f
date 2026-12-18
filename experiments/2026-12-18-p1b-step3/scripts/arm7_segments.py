# SPDX-License-Identifier: Apache-2.0
"""P1b step-3 arm7: baseline segment timing (down vs fold) in interleaved
context, to place the candidate's ~+450 µs (H4) against where the baseline
spends its time.

A = production down + fold, timed as TWO segments (two event pairs inside
the A call: down events, then fold events, one sync between them). The
candidate side runs as one undivided call, exactly as arm1. Protocol matches
arm1 otherwise: forward AB 30 + reverse BA 30 by default, per-call production
/metrics + PSI brackets, health check per pair, bitwise gates on both paths.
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
from interleave_base import down_segment_runner  # noqa: E402

SLOW_US = 15200.0


def main():
    ap = add_common_args(argparse.ArgumentParser())
    args = ap.parse_args()

    t0 = time.time()
    start_guard(args.health_url)
    problem = build_problem(diag="none")
    run_baseline = problem["run_baseline"]
    run_candidate = problem["run_candidate"]
    run_baseline_segments = down_segment_runner(problem)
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

    ev = [torch.cuda.Event(enable_timing=True) for _ in range(4)]
    ev0, ev1, ev2, ev3 = ev

    def run_group(group, order, n_pairs):
        pairs = []
        for i in range(n_pairs):
            hh = curl_health(args.health_url)
            if hh["returncode"] != 0 or hh["http_code"] != "200":
                raise RuntimeError(f"health check failed before {group} pair {i}")
            pre = sample_cov(args.metrics_url)
            if order == "AB":
                d_us, f_us, w_a = run_baseline_segments(ev0, ev1, ev2, ev3)
                b_us, _ = timed_call(run_candidate, ev0, ev1)
            else:
                b_us, _ = timed_call(run_candidate, ev0, ev1)
                d_us, f_us, w_a = run_baseline_segments(ev0, ev1, ev2, ev3)
            post = sample_cov(args.metrics_url)
            pair = {
                "pair_index": i,
                "group": group,
                "order": order,
                "a_us": float(d_us + f_us),
                "b_us": float(b_us),
                "down_us": float(d_us),
                "fold_us": float(f_us),
                "diff_us": float(b_us - d_us - f_us),
                "a_slow": bool(d_us + f_us >= SLOW_US),
                "wall_a": w_a,
                "cov_pre": pre,
                "cov_post": post,
            }
            pairs.append(pair)
            print(
                f"PAIR {group} {i:02d} {order} down={d_us:.1f} fold={f_us:.1f} "
                f"a={d_us + f_us:.1f} b={b_us:.1f}",
                flush=True,
            )
            if i == 0 or i == n_pairs - 1:
                g = make_gate(out_base, out_cand, ref, f"{group}_pair_{i}")
                if not g["ok"]:
                    raise RuntimeError(f"bitwise gate failed: {group} pair {i}")
            if (i + 1) % 5 == 0 or i == n_pairs - 1:
                s = nvidia_smi_sample()
                gpu_samples.append({"group": group, "after_pair_index": i,
                                    "time_utc": now_utc(), **s})
        return pairs

    gpu_samples = []
    forward = run_group("forward", "AB", args.pairs)
    reverse = run_group("reverse", "BA", args.pairs)

    result = {
        "experiment": "2026-12-18-p1b-step3 arm7 baseline segments",
        "target_sha256": TARGET_SHA,
        "meta": problem["meta"],
        "protocol": {
            "pairs_per_order": args.pairs,
            "warmup_calls_each": args.warmup,
            "segments": "A split into down events + fold events, one sync between; B one call",
            "clock_locked": False,
        },
        "forward_AB": {"pairs": forward},
        "reverse_BA": {"pairs": reverse},
        "gpu_peak_mib": torch.cuda.max_memory_allocated() / 2**20,
        "elapsed_s": time.time() - t0,
    }
    write_json(args.out, result)
    print("DONE elapsed_s", result["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
