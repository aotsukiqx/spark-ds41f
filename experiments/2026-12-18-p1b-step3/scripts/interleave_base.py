# SPDX-License-Identifier: Apache-2.0
"""P1b step 3 copy of the step-2 interleaved A/B problem builder, with a
--diag hook: build_problem(diag=...) runs the candidate kernel in the
step-1 diagnostic modes (skip_gemm / skip_epilogue). Everything else
(routing, weights, layouts, compiled kernels, candidate config) is
unchanged, so the step-2 numbers remain comparable.

A = production down (grouped_fp8_fp4_gemm, prefill tier) + fold combine.
B = step-1 final band-down kernel:
    mode=a1, annotate_l2=True, use_discard=True, evict_first=True,
    epilogue_split=True, threads=256, stages=3, ctas=48, block_m=64,
    annotate_a=False, combined_l2=False, epilogue_shared=False, diag off.

Both paths use the same seed-20261218 routing/weights/activations and must
produce the same output sha256:
    b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1

Protocol:
  - warmup both paths to steady state
  - forward group: A then B, 30 pairs
  - reverse group: B then A, 30 pairs
  - per pair, each call is timed with CUDA events; between the two calls of a
    pair there is one torch.cuda.synchronize()
  - curl health must return 200 before every timed pair
  - nvidia-smi clocks.sm / temperature.gpu sampled every 5 pairs
  - outputs of both paths checked torch.equal to the reference and sha256 at
    the first and last pair of each group (plus an initial gate)
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
STEP1_SCRIPTS = os.path.normpath(
    os.path.join(HERE, "..", "..", "2026-12-18-p1b-step1", "scripts")
)
sys.path.insert(0, STEP1_SCRIPTS)

from band_down_step1 import band_down_step1  # noqa: E402
from common import (  # noqa: E402
    EXPERTS,
    HIDDEN,
    INTER,
    ROWS,
    TOPK,
    gpu_attrs,
    make_routing,
    routing_stats,
    sha256_tensor,
    write_json,
)

from vllm.models.deepseek_v4_1.tilelang import prepare  # noqa: E402
from vllm.models.deepseek_v4_1.tilelang.gemm import (  # noqa: E402
    expand_scale_codes,
    pack_scale_codes,
)
from vllm.models.deepseek_v4_1.tilelang.linear import cast_mxfp8  # noqa: E402
from vllm.models.deepseek_v4_1.tilelang.moe import (  # noqa: E402
    MoeExpertsV41Plan,
    _present,
    carve,
    workspace_bytes,
)

TARGET_SHA = "b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1"
LIMIT = 10.0
BLOCK_M = 64
BLOCK_N = 128
BANDS = HIDDEN // BLOCK_N

CANDIDATE_CONFIG = {
    "mode": "a1",
    "annotate_l2": True,
    "annotate_a": False,
    "use_discard": True,
    "evict_first": True,
    "epilogue_split": True,
    "epilogue_shared": False,
    "threads": 256,
    "stages": 3,
    "ctas": 48,
    "block_m": BLOCK_M,
    "block_n": BLOCK_N,
    "combined_l2": False,
    "diag_skip_epilogue": False,
    "diag_skip_gemm": False,
    "diag_no_grid_sync": False,
    "extra_grid_syncs": 0,
}


def mem(tag: str) -> None:
    print(
        f"MEM {tag}: alloc={torch.cuda.memory_allocated() / 2**20:.1f} MiB "
        f"peak={torch.cuda.max_memory_allocated() / 2**20:.1f} MiB",
        flush=True,
    )


def build_slot_layout(ids_cpu, block_m=BLOCK_M):
    """Step-1 slot-major expert tile layout (copied from bench_step1.py)."""
    tiles = []
    experts = []
    starts = [0]
    live_per_phase = []
    for k in range(TOPK):
        flat = ids_cpu[:, k].to(torch.int64)
        order = torch.argsort(flat, stable=True)
        counts = torch.bincount(flat, minlength=EXPERTS).cpu().tolist()
        off = 0
        for e, cnt in enumerate(counts):
            if cnt == 0:
                continue
            toks = order[off : off + cnt].to(torch.int32)
            off += cnt
            pad = ((cnt + block_m - 1) // block_m) * block_m
            if pad > cnt:
                toks = torch.cat([toks, torch.full((pad - cnt,), -1, dtype=torch.int32)])
            for s in range(0, pad, block_m):
                tiles.append(toks[s : s + block_m])
                experts.append(e)
        starts.append(len(tiles))
        live_per_phase.append(int((ids_cpu[:, k] >= 0).sum().item()))
    tok = torch.stack(tiles, dim=0).contiguous()
    exp = torch.tensor(experts, dtype=torch.int32)
    st = torch.tensor(starts, dtype=torch.int32)
    return tok, exp, st, live_per_phase


def build_problem(diag="none"):
    """Recreate the step-0/step-1 inputs and both runners in one process.

    diag: "none" (default) or "skip_gemm" / "skip_epilogue" — only the
    candidate kernel's diag flags change; the baseline path is untouched.
    """
    t0 = time.time()
    device = "cuda"
    torch.cuda.init()
    attrs = gpu_attrs()
    print("gpu attrs:", attrs, flush=True)

    # --- routing: exact step-0/step-1 seed (make_routing uses ROUTE_SEED)
    ids, route_weights = make_routing(ROWS, device=device)
    stats = routing_stats(ids)
    print("routing stats:", stats, flush=True)
    ids_cpu = ids.detach().cpu().to(torch.int64)

    plan = MoeExpertsV41Plan(
        EXPERTS,
        TOPK,
        HIDDEN,
        INTER,
        swiglu_limit=LIMIT,
        out_dtype=torch.float32,
        idx_dtypes=(torch.int64,),
    )
    assert plan.tile_height(ROWS) == 64, plan.tile_height(ROWS)
    assert plan.slot_map is False and plan.narrow_codes is True
    print("plan kernels keys:", list(plan.kernels()), flush=True)

    # --- weights: exact step-0/step-1 generator order
    gen = torch.Generator(device=device)
    gen.manual_seed(20261218)
    w2_packed = torch.randint(
        0, 256, (EXPERTS, HIDDEN, INTER // 2), dtype=torch.uint8, device=device, generator=gen
    )
    w2_sf = torch.randint(
        118, 122, (EXPERTS, HIDDEN, INTER // 32), dtype=torch.uint8, device=device, generator=gen
    )
    w2_sf[1, 0, 0] = 118
    w2_sf[1, 0, 1] = 123
    print("weights generated", flush=True)
    mem("weights_generated")

    weight_tuple = plan.prepare_weight(w2_packed, w2_sf, gate_up=False)
    print(
        "down weights prepared:",
        [(tuple(t.shape), str(t.dtype)) if t is not None else None for t in weight_tuple],
        flush=True,
    )
    # Candidate scale tiles, byte-identical to bench_step1.build_inputs.
    k_full = INTER // 128
    sfb_full = torch.empty(
        (EXPERTS, BANDS, BLOCK_N, (INTER + 127) // 128),
        dtype=torch.uint32,
        device=device,
    )
    for b in range(BANDS):
        scale_b = w2_sf[:, b * BLOCK_N : (b + 1) * BLOCK_N, :].contiguous()
        codes, scal_base = pack_scale_codes(scale_b)
        sfb_full[:, b] = expand_scale_codes(codes, scal_base)
    sfb_view = sfb_full.reshape(EXPERTS * BANDS, BLOCK_N, -1)
    del w2_packed, w2_sf
    torch.cuda.empty_cache()
    mem("weights_prepared")

    # --- baseline dispatch layout (exact baseline_down_combine.py sequence)
    dispatch = plan.prefill_dispatch[torch.int64]
    dispatch.bind()
    print("dispatch kernels bound", flush=True)
    dspecs = dispatch.workspace_specs(ROWS)
    dscratch = torch.empty(workspace_bytes(dspecs), dtype=torch.uint8, device=device)
    layout = dispatch.dispatch(ids, route_weights, carve(dscratch, dspecs))
    order = layout["order"]
    route_pos = layout["route_pos"]
    layout_weights = layout["layout_weights"]
    tile_expert = layout["tile_expert"]
    layout_rows = order.shape[0]
    print(
        "layout: layout_rows",
        layout_rows,
        "tiles",
        tile_expert.shape[0],
        "live tiles",
        int((tile_expert >= 0).sum().item()),
        flush=True,
    )
    assert layout_rows == dispatch.tiles(ROWS) * dispatch.block_M
    mem("baseline_layout")

    # --- x / shared from the same generator state as step-0/step-1
    x = (torch.randn((ROWS, INTER), generator=gen, device=device) * 0.5).bfloat16()
    hq_tok = cast_mxfp8(x)
    del x
    # baseline down activation: gathered into layout rows
    tile_ids = tile_expert.repeat_interleave(dispatch.block_M)
    live = (tile_ids >= 0) & (order >= 0)
    tok_idx = torch.where(live, order // TOPK, torch.zeros_like(order)).long()
    A_base = hq_tok.values[tok_idx].contiguous()
    SFA_base = hq_tok.scales[tok_idx].contiguous().view(torch.uint32)
    # candidate down activation: natural token rows (step-1 build_inputs)
    A_cand = hq_tok.values[:ROWS].contiguous()
    SFA_cand = hq_tok.scales[:ROWS].contiguous().view(torch.uint32)
    del hq_tok
    print(
        "down input baseline", tuple(A_base.shape), A_base.dtype,
        tuple(SFA_base.shape), SFA_base.dtype,
        "candidate", tuple(A_cand.shape), A_cand.dtype,
        tuple(SFA_cand.shape), SFA_cand.dtype,
        flush=True,
    )

    shared = (torch.randn((ROWS, HIDDEN), generator=gen, device=device) * 0.1).bfloat16()
    out_bf16 = torch.empty((ROWS, HIDDEN), dtype=torch.bfloat16, device=device)
    out_cand = torch.empty((ROWS, HIDDEN), dtype=torch.bfloat16, device=device)
    y = torch.empty((layout_rows, HIDDEN), dtype=torch.bfloat16, device=device)
    mem("shared_and_outputs")

    # --- candidate tile layout (exact build_slot_layout from bench_step1.py)
    tok_layout, exp_layout, starts, live_per_phase = build_slot_layout(ids_cpu, BLOCK_M)
    total_tiles = int(tok_layout.shape[0])
    max_tiles_per_phase = int((starts[1:] - starts[:-1]).max().item())
    tok_layout = tok_layout.to(device)
    exp_layout = exp_layout.to(device)
    starts = starts.to(device)
    assert total_tiles == 2373, total_tiles
    assert max_tiles_per_phase == 403, max_tiles_per_phase
    assert sum(live_per_phase) == 97728
    print(
        "layout total_tiles",
        total_tiles,
        "tiles_per_phase",
        (starts[1:] - starts[:-1]).tolist(),
        "live_rows",
        sum(live_per_phase),
        "capacity_rows",
        total_tiles * BLOCK_M,
        "padding_frac",
        round(1.0 - sum(live_per_phase) / (total_tiles * BLOCK_M), 4),
        flush=True,
    )

    # --- compile/bind the exact production call tuples
    kern = plan.kernels()
    _d_fn, _d_args, _d_kwargs = kern["prefill_down"]
    print(
        "prefill_down call:",
        type(_d_fn).__name__,
        _d_args,
        _d_kwargs,
        flush=True,
    )
    down = prepare.launch(kern["prefill_down"])
    print("down compiled", flush=True)
    fold_call = plan.prefill_dispatch[torch.int64].kernels()["fold_kernels"][False]
    print("fold call:", type(fold_call[0]).__name__, fold_call[1], fold_call[2], flush=True)
    fold = prepare.launch(fold_call)
    print("fold compiled", flush=True)
    present = _present(weight_tuple)
    fold_weights = layout_weights[: ROWS * TOPK].view(ROWS, TOPK)

    # --- candidate kernel: exact step-1 final config
    # prepare_weight() builds weight_tuple[0:2] with
    # tile_expert_weights(w.view(int8), block_N=128, interleave_gate_up=False),
    # identical to bench_step1.build_inputs' separate call. Assert shape below.
    tiles_full, tails_full = weight_tuple[0], weight_tuple[1]
    assert tuple(tiles_full.shape) == (EXPERTS * BANDS * k_full, BLOCK_N, 64), tiles_full.shape
    assert tuple(tails_full.shape) == (EXPERTS * BANDS, BLOCK_N, 32), tails_full.shape
    print("tiles_full", tuple(tiles_full.shape), tiles_full.dtype,
          "tails_full", tuple(tails_full.shape), tails_full.dtype,
          "sfb_view", tuple(sfb_view.shape), sfb_view.dtype, flush=True)

    band = torch.empty((ROWS, BLOCK_N), dtype=torch.float32, device=device)
    policy_buf = torch.empty((ROWS, INTER + 4 * BLOCK_N), dtype=torch.uint8, device=device)
    kernel = band_down_step1(
        EXPERTS,
        HIDDEN,
        INTER,
        TOPK,
        ROWS,
        total_tiles,
        max_tiles_per_phase,
        BANDS,
        block_M=CANDIDATE_CONFIG["block_m"],
        block_N=CANDIDATE_CONFIG["block_n"],
        num_stages=CANDIDATE_CONFIG["stages"],
        threads=CANDIDATE_CONFIG["threads"],
        ctas=CANDIDATE_CONFIG["ctas"],
        mode=CANDIDATE_CONFIG["mode"],
        annotate_l2=CANDIDATE_CONFIG["annotate_l2"],
        annotate_a=CANDIDATE_CONFIG["annotate_a"],
        use_discard=CANDIDATE_CONFIG["use_discard"],
        evict_first=CANDIDATE_CONFIG["evict_first"],
        diag_skip_epilogue=(diag == "skip_epilogue"),
        diag_skip_gemm=(diag == "skip_gemm"),
        epilogue_split=CANDIDATE_CONFIG["epilogue_split"],
        epilogue_shared=CANDIDATE_CONFIG["epilogue_shared"],
        diag_no_grid_sync=CANDIDATE_CONFIG["diag_no_grid_sync"],
        extra_grid_syncs=CANDIDATE_CONFIG["extra_grid_syncs"],
        combined_l2=CANDIDATE_CONFIG["combined_l2"],
    )
    print("candidate kernel compiled", flush=True)
    mem("all_compiled")

    def run_baseline():
        down(A_base, SFA_base, *present, order, tile_expert, y)
        fold(y, route_pos, fold_weights, shared, out_bf16)

    def run_candidate():
        kernel(
            A_cand,
            SFA_cand,
            tiles_full,
            tails_full,
            sfb_view,
            tok_layout,
            exp_layout,
            starts,
            shared,
            band,
            out_cand,
            policy_buf,
        )

    meta = {
        "rows": ROWS,
        "layout_rows": layout_rows,
        "tiles_baseline": int(tile_expert.shape[0]),
        "live_tiles_baseline": int((tile_expert >= 0).sum().item()),
        "total_tiles_candidate": total_tiles,
        "live_rows_candidate": sum(live_per_phase),
        "tiles_per_phase": (starts[1:] - starts[:-1]).tolist(),
        "routing_stats": stats,
        "gpu_attrs": attrs,
        "baseline_down_call": {
            "args": [str(a) for a in _d_args],
            "kwargs": {k: str(v) for k, v in _d_kwargs.items()},
        },
        "candidate_config": CANDIDATE_CONFIG,
        "diag": diag,
        "seed": 20261218,
        "inputs_built_s": time.time() - t0,
    }
    return {
        "run_baseline": run_baseline,
        "run_candidate": run_candidate,
        # zero-arg segment callables for arm7: the exact tensor sequence of
        # run_baseline(), split at the down/fold boundary
        "down_fn": lambda: down(A_base, SFA_base, *present, order, tile_expert, y),
        "fold_fn": lambda: fold(y, route_pos, fold_weights, shared, out_bf16),
        "out_baseline": out_bf16,
        "out_candidate": out_cand,
        "meta": meta,
    }


def down_segment_runner(problem):
    """arm7 helper: A timed as two segments (down events, fold events).

    Takes the dict returned by build_problem() (uses its compiled down/fold
    launchers), returns a runner that takes four CUDA events and returns
    (down_us, fold_us, wall). The tensor sequence is exactly run_baseline()'s;
    only the event brackets differ.
    """
    down_fn = problem["down_fn"]
    fold_fn = problem["fold_fn"]

    def runner(ev0, ev1, ev2, ev3):
        ev0.record()
        down_fn()
        ev1.record()
        torch.cuda.synchronize()
        ev2.record()
        fold_fn()
        ev3.record()
        torch.cuda.synchronize()
        return (
            float(ev0.elapsed_time(ev1) * 1000.0),
            float(ev2.elapsed_time(ev3) * 1000.0),
            time.time(),
        )

    return runner


def make_gate(out_base, out_cand, ref, tag):
    results = {}
    ok = True
    for label, tensor in (("A_baseline", out_base), ("B_candidate", out_cand)):
        eq_ref = bool(torch.equal(tensor, ref))
        sh = sha256_tensor(tensor)
        entry = {
            "torch_equal_ref": eq_ref,
            "sha256": sh,
            "sha_match": sh == TARGET_SHA,
        }
        results[label] = entry
        ok = ok and eq_ref and sh == TARGET_SHA
    out = {"tag": tag, "ok": ok, "checks": results}
    print("GATE", json.dumps(out, sort_keys=True), flush=True)
    return out


def curl_health(url):
    cp = subprocess.run(
        ["curl", "-s", "-m", "3", "-o", "/dev/null", "-w", "%{http_code}", url],
        capture_output=True,
        text=True,
    )
    return {
        "returncode": cp.returncode,
        "http_code": cp.stdout.strip(),
        "stderr": cp.stderr.strip(),
    }


def nvidia_smi_sample():
    cp = subprocess.run(
        ["nvidia-smi", "--query-gpu=clocks.sm,temperature.gpu", "--format=csv,noheader"],
        capture_output=True,
        text=True,
    )
    raw = cp.stdout.strip()
    m = re.search(r"(\d+)\s*MHz\s*,\s*(\d+)", raw)
    entry = {
        "returncode": cp.returncode,
        "raw": raw,
        "stderr": cp.stderr.strip(),
        "clocks_sm_mhz": int(m.group(1)) if m else None,
        "temperature_gpu_c": int(m.group(2)) if m else None,
    }
    return entry


def summarize(pairs):
    diffs = np.array([p["diff_us"] for p in pairs], dtype=np.float64)
    a = np.array([p["a_us"] for p in pairs], dtype=np.float64)
    b = np.array([p["b_us"] for p in pairs], dtype=np.float64)
    ratio_pair = np.array([p["ratio_us"] for p in pairs], dtype=np.float64)
    rng = np.random.default_rng(20261218)
    boot = np.median(
        rng.choice(diffs, size=(10000, len(diffs)), replace=True), axis=1
    )
    ci_lo, ci_hi = np.percentile(boot, [2.5, 97.5])
    med = float(np.median(diffs))
    if ci_lo <= 0.0 <= ci_hi:
        conclusion = "tie"
    elif ci_hi < 0.0:
        conclusion = "candidate_faster"
    else:
        conclusion = "candidate_slower"
    return {
        "n_pairs": int(len(pairs)),
        "diff_us_median": med,
        "diff_us_mean": float(np.mean(diffs)),
        "diff_us_min": float(np.min(diffs)),
        "diff_us_max": float(np.max(diffs)),
        "diff_us_ci95_bootstrap_lo": float(ci_lo),
        "diff_us_ci95_bootstrap_hi": float(ci_hi),
        "ci_method": "percentile bootstrap of the paired-diff median, 10000 resamples, seed 20261218",
        "count_diff_negative_b_faster": int(np.sum(diffs < 0.0)),
        "count_diff_positive_b_slower": int(np.sum(diffs > 0.0)),
        "count_diff_zero": int(np.sum(diffs == 0.0)),
        "baseline_median_us": float(np.median(a)),
        "baseline_mean_us": float(np.mean(a)),
        "baseline_min_us": float(np.min(a)),
        "baseline_max_us": float(np.max(a)),
        "candidate_median_us": float(np.median(b)),
        "candidate_mean_us": float(np.mean(b)),
        "candidate_min_us": float(np.min(b)),
        "candidate_max_us": float(np.max(b)),
        "ratio_candidate_median_over_baseline_median": float(np.median(b) / np.median(a)),
        "ratio_paired_median": float(np.median(ratio_pair)),
        "conclusion": conclusion,
    }


def run_group(
    group,
    order,
    n_pairs,
    run_baseline,
    run_candidate,
    gate_fn,
    health_fn,
    health_url,
    health_log,
    gpu_samples,
    gates,
):
    print(f"=== GROUP {group} order={order} n={n_pairs} ===", flush=True)
    pairs = []
    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    ev2 = torch.cuda.Event(enable_timing=True)
    ev3 = torch.cuda.Event(enable_timing=True)
    for i in range(n_pairs):
        h = health_fn(health_url)
        health_log.append(
            {
                "where": f"{group}_pair_{i}_pre",
                "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                **h,
            }
        )
        if h["returncode"] != 0 or h["http_code"] != "200":
            raise RuntimeError(f"health check failed before {group} pair {i}: {h}")
        if order == "AB":
            first_fn, second_fn = run_baseline, run_candidate
        else:
            first_fn, second_fn = run_candidate, run_baseline
        ev0.record()
        first_fn()
        ev1.record()
        torch.cuda.synchronize()
        ev2.record()
        second_fn()
        ev3.record()
        torch.cuda.synchronize()
        t_first = ev0.elapsed_time(ev1) * 1000.0
        t_second = ev2.elapsed_time(ev3) * 1000.0
        if order == "AB":
            a_us, b_us = t_first, t_second
        else:
            b_us, a_us = t_first, t_second
        pair = {
            "pair_index": i,
            "group": group,
            "order": order,
            "first_call": "A_baseline" if order == "AB" else "B_candidate",
            "second_call": "B_candidate" if order == "AB" else "A_baseline",
            "a_us": float(a_us),
            "b_us": float(b_us),
            "diff_us": float(b_us - a_us),
            "ratio_us": float(b_us / a_us),
        }
        pairs.append(pair)
        print(
            f"PAIR {group} {i:02d} {order} a={a_us:.2f} b={b_us:.2f} "
            f"diff={b_us - a_us:+.2f}",
            flush=True,
        )
        if i == 0 or i == n_pairs - 1:
            tag = f"{group}_pair_{i}"
            g = gate_fn(tag)
            gates[tag] = g
            if not g["ok"]:
                raise RuntimeError(f"bitwise gate failed: {tag}")
        if (i + 1) % 5 == 0 or i == n_pairs - 1:
            s = nvidia_smi_sample()
            gpu_samples.append(
                {
                    "group": group,
                    "order": order,
                    "after_pair_index": i,
                    "n_pairs_done": i + 1,
                    "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    **s,
                }
            )
            print("NVIDIA", group, i, s["raw"], flush=True)
    h = health_fn(health_url)
    health_log.append(
        {
            "where": f"{group}_end",
            "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            **h,
        }
    )
    if h["returncode"] != 0 or h["http_code"] != "200":
        raise RuntimeError(f"health check failed at end of {group}: {h}")
    return pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=30)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--out", default="step2_interleave.json")
    ap.add_argument(
        "--health-url",
        default=os.environ.get("P1B_HEALTH_URL", "http://172.17.0.1:8000/health"),
    )
    args = ap.parse_args()
    if args.pairs < 30:
        print("WARNING: pairs < 30 (smoke/debug run)", flush=True)

    t0 = time.time()
    problem = build_problem()
    run_baseline = problem["run_baseline"]
    run_candidate = problem["run_candidate"]
    out_base = problem["out_baseline"]
    out_cand = problem["out_candidate"]

    health_log = []
    gpu_samples = []
    gates = {}

    def check_health(url):
        return curl_health(url)

    h = check_health(args.health_url)
    health_log.append(
        {
            "where": "start",
            "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            **h,
        }
    )
    if h["returncode"] != 0 or h["http_code"] != "200":
        raise RuntimeError(f"health check failed at start: {h}")
    gs = nvidia_smi_sample()
    gpu_samples.append(
        {
            "group": "start",
            "order": None,
            "after_pair_index": None,
            "n_pairs_done": 0,
            "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            **gs,
        }
    )
    print("START health", h, "nvidia", gs["raw"], flush=True)

    # first correctness gate + reference tensor
    run_baseline()
    run_candidate()
    torch.cuda.synchronize()
    ref = out_base.clone()
    initial_gate = make_gate(out_base, out_cand, ref, "initial_after_build")
    gates["initial_after_build"] = initial_gate
    if not initial_gate["ok"]:
        raise RuntimeError("initial bitwise gate failed")

    # warmup both to steady state
    print(f"WARMUP {args.warmup} calls each", flush=True)
    for _ in range(args.warmup):
        run_baseline()
        torch.cuda.synchronize()
        run_candidate()
        torch.cuda.synchronize()
    h = check_health(args.health_url)
    health_log.append(
        {
            "where": "after_warmup",
            "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            **h,
        }
    )
    if h["returncode"] != 0 or h["http_code"] != "200":
        raise RuntimeError(f"health check failed after warmup: {h}")

    def gate_fn(tag):
        return make_gate(out_base, out_cand, ref, tag)

    forward_pairs = run_group(
        "forward",
        "AB",
        args.pairs,
        run_baseline,
        run_candidate,
        gate_fn,
        check_health,
        args.health_url,
        health_log,
        gpu_samples,
        gates,
    )
    reverse_pairs = run_group(
        "reverse",
        "BA",
        args.pairs,
        run_baseline,
        run_candidate,
        gate_fn,
        check_health,
        args.health_url,
        health_log,
        gpu_samples,
        gates,
    )
    all_pairs = forward_pairs + reverse_pairs
    f_sum = summarize(forward_pairs)
    r_sum = summarize(reverse_pairs)
    c_sum = summarize(all_pairs)

    dir_agree = f_sum["conclusion"] == r_sum["conclusion"]
    if not dir_agree:
        overall_note = "order_effect_not_excluded"
    else:
        overall_note = f"both_orders_{c_sum['conclusion']}"

    result = {
        "experiment": "2026-12-18-p1b-step2 interleaved A/B",
        "target_sha256": TARGET_SHA,
        "meta": problem["meta"],
        "protocol": {
            "pairs_per_order": args.pairs,
            "warmup_calls_each": args.warmup,
            "groups": ["forward: A(baseline) then B(candidate)", "reverse: B(candidate) then A(baseline)"],
            "timer": "torch.cuda.Event(enable_timing=True), 4 events per pair, one torch.cuda.synchronize() between the pair's two calls and one after the second",
            "between_pair_calls": "one torch.cuda.synchronize()",
            "clock_locked": False,
            "health_url_inside_container": args.health_url,
            "health_note": "in-container curl of the Docker bridge gateway 172.17.0.1:8000 hits the same 0.0.0.0:8000 production listener as host localhost:8000; checked before every timed pair",
            "nvidia_smi_query": "nvidia-smi --query-gpu=clocks.sm,temperature.gpu --format=csv,noheader every 5 pairs",
        },
        "gates": gates,
        "health_checks": health_log,
        "gpu_samples": gpu_samples,
        "forward_AB": {
            "order": "AB",
            "pairs": forward_pairs,
            "summary": f_sum,
        },
        "reverse_BA": {
            "order": "BA",
            "pairs": reverse_pairs,
            "summary": r_sum,
        },
        "combined": {
            "pairs": all_pairs,
            "summary": c_sum,
        },
        "order_consistency": {
            "forward_conclusion": f_sum["conclusion"],
            "reverse_conclusion": r_sum["conclusion"],
            "directions_agree": bool(dir_agree),
            "note": overall_note,
        },
        "gpu_peak_mib": torch.cuda.max_memory_allocated() / 2**20,
        "elapsed_s": time.time() - t0,
    }
    write_json(args.out, result)
    print("SUMMARY forward", json.dumps(f_sum, sort_keys=True), flush=True)
    print("SUMMARY reverse", json.dumps(r_sum, sort_keys=True), flush=True)
    print("SUMMARY combined", json.dumps(c_sum, sort_keys=True), flush=True)
    print("ORDER_CONSISTENCY", json.dumps(result["order_consistency"], sort_keys=True), flush=True)
    print("DONE elapsed_s", result["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
