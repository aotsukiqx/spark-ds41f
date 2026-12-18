# SPDX-License-Identifier: Apache-2.0
"""P1b step-3 arm1: interleaved A/B with per-call production covariates.

Same problem, gate and interleaved protocol as step 2 (30 forward AB +
30 reverse BA pairs by default, CUDA-event timing, one sync between the
pair's two calls, health check before every pair), plus:

  - a production /metrics + PSI + MemAvailable bracket around EVERY call
    (pre, mid between the pair's two calls, post), so H1 (production
    preemption) reads from counter first-differences, not sample instants;
  - wall-clock stamps per call (also used by the H2 analysis as the
    interleaved reference series);
  - --diag skip_gemm / skip_epilogue: candidate runs the step-1 diagnostic
    variant (torch_equal=False on the candidate side by design; the gate
    then only asserts the BASELINE side and records the mismatch).

With --diag none (default) the full bitwise gate applies exactly as step 2.
"""

import argparse
import time

import torch

from common3 import (  # noqa: F401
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
from covariates import metrics_delta  # noqa: E402

SLOW_US = 15200.0  # step-2 bimodality boundary


def relaxed_gate(out_base, out_cand, ref, tag, diag):
    """Baseline side must always match; candidate side recorded, required
    to match only when diag is none."""
    g = make_gate(out_base, out_cand, ref, tag)
    if diag == "none":
        if not g["ok"]:
            raise RuntimeError(f"bitwise gate failed: {tag}")
    else:
        base_ok = g["checks"]["A_baseline"]["torch_equal_ref"] and g["checks"]["A_baseline"]["sha_match"]
        if not base_ok:
            raise RuntimeError(f"baseline side of gate failed: {tag}")
        g["ok"] = bool(base_ok)  # candidate side intentionally mismatching
        g["diag_mode"] = diag
    return g


def run_group(group, order, n_pairs, fns, args, diag, ref, out_base, out_cand,
              gates, gpu_samples):
    run_first, run_second = fns
    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    ev2 = torch.cuda.Event(enable_timing=True)
    ev3 = torch.cuda.Event(enable_timing=True)
    pairs = []
    url = args.health_url
    for i in range(n_pairs):
        h = curl_health(url)
        if h["returncode"] != 0 or h["http_code"] != "200":
            raise RuntimeError(f"health check failed before {group} pair {i}: {h}")
        pre = sample_cov(args.metrics_url)
        t_first, w_first = timed_call(run_first, ev0, ev1)
        mid = sample_cov(args.metrics_url)
        t_second, w_second = timed_call(run_second, ev2, ev3)
        post = sample_cov(args.metrics_url)
        d1 = metrics_delta(pre, mid)
        d2 = metrics_delta(mid, post)
        dpair = metrics_delta(pre, post)
        if order == "AB":
            a_us, b_us = t_first, t_second
        else:
            b_us, a_us = t_first, t_second
        pair = {
            "pair_index": i,
            "group": group,
            "order": order,
            "first_call": "A_baseline" if order == "AB" else "B_candidate",
            "a_us": float(a_us),
            "b_us": float(b_us),
            "diff_us": float(b_us - a_us),
            "a_slow": bool(a_us >= SLOW_US),
            "b_slow": bool(b_us >= SLOW_US),
            "wall_first": w_first,
            "wall_second": w_second,
            "cov_pre": pre,
            "cov_mid": mid,
            "cov_post": post,
            "delta_first": d1,
            "delta_second": d2,
            "delta_pair": dpair,
        }
        pairs.append(pair)
        print(
            f"PAIR {group} {i:02d} {order} a={a_us:.2f} b={b_us:.2f} "
            f"diff={b_us - a_us:+.2f} dtok={dpair.get('delta_iteration_tokens_total_count')}",
            flush=True,
        )
        if i == 0 or i == n_pairs - 1:
            tag = f"{group}_pair_{i}"
            gates[tag] = relaxed_gate(out_base, out_cand, ref, tag, diag)
        if (i + 1) % 5 == 0 or i == n_pairs - 1:
            s = nvidia_smi_sample()
            gpu_samples.append({"group": group, "after_pair_index": i,
                                "time_utc": now_utc(), **s})
    return pairs


def main():
    ap = add_common_args(argparse.ArgumentParser())
    ap.add_argument("--diag", choices=["none", "skip_gemm", "skip_epilogue"], default="none")
    args = ap.parse_args()

    t0 = time.time()
    start_guard(args.health_url)
    problem = build_problem(diag=args.diag)
    run_baseline = problem["run_baseline"]
    run_candidate = problem["run_candidate"]
    out_base = problem["out_baseline"]
    out_cand = problem["out_candidate"]

    h = curl_health(args.health_url)
    if h["returncode"] != 0 or h["http_code"] != "200":
        raise RuntimeError(f"health check failed at start: {h}")

    run_baseline()
    run_candidate()
    torch.cuda.synchronize()
    ref = out_base.clone()
    gates = {}
    gates["initial_after_build"] = relaxed_gate(out_base, out_cand, ref, "initial_after_build", args.diag)

    for _ in range(args.warmup):
        run_baseline()
        torch.cuda.synchronize()
        run_candidate()
        torch.cuda.synchronize()

    cov0 = sample_cov(args.metrics_url)
    gpu_samples = [{"where": "start", "time_utc": now_utc(), **nvidia_smi_sample()}]

    forward = run_group("forward", "AB", args.pairs,
                        (run_baseline, run_candidate), args, args.diag,
                        ref, out_base, out_cand, gates, gpu_samples)
    reverse = run_group("reverse", "BA", args.pairs,
                        (run_candidate, run_baseline), args, args.diag,
                        ref, out_base, out_cand, gates, gpu_samples)
    cov1 = sample_cov(args.metrics_url)
    gpu_samples.append({"where": "end", "time_utc": now_utc(), **nvidia_smi_sample()})

    result = {
        "experiment": "2026-12-18-p1b-step3 arm1 interleaved + covariates",
        "diag": args.diag,
        "target_sha256": TARGET_SHA,
        "meta": problem["meta"],
        "protocol": {
            "pairs_per_order": args.pairs,
            "warmup_calls_each": args.warmup,
            "slow_boundary_us": SLOW_US,
            "covariates_per_call": "curl /metrics (vllm counters) + /proc/meminfo + /proc/pressure/memory brackets pre/mid/post around every call (mid sits between the pair's two calls); health check separately per pair",
            "timer": "torch.cuda.Event, 4 events per pair, one torch.cuda.synchronize() between the pair's two calls",
            "clock_locked": False,
            "health_url_inside_container": args.health_url,
        },
        "gates": gates,
        "gpu_samples": gpu_samples,
        "cov_run_start": cov0,
        "cov_run_end": cov1,
        "forward_AB": {"pairs": forward},
        "reverse_BA": {"pairs": reverse},
        "gpu_peak_mib": torch.cuda.max_memory_allocated() / 2**20,
        "elapsed_s": time.time() - t0,
    }
    write_json(args.out, result)
    print("DONE elapsed_s", result["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
