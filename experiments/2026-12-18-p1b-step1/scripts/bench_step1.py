# SPDX-License-Identifier: Apache-2.0
"""P1b step 1 benchmark driver: full-layer 16,288 x 5,120 band-down variants.

Recreates the step-0 inputs deterministically (seed 20261218), loads the
baseline BF16 output (\"/work/out/baseline.pt\", hash b5d84e6d...), runs one
variant kernel over all 40 bands in a single launch, checks torch.equal and
sha256, and records raw event timing series.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import torch

from band_down_step1 import band_down_step1
from common import EXPERTS, HIDDEN, INTER, ROWS, TOPK, sha256_tensor, write_json

from vllm.models.deepseek_v4_1.tilelang.gemm import expand_scale_codes, pack_scale_codes
from vllm.models.deepseek_v4_1.tilelang.linear import cast_mxfp8
from vllm.models.deepseek_v4_1.tilelang.moe import tile_expert_weights

BLOCK_M = 64
BLOCK_N = 128
BANDS = HIDDEN // BLOCK_N
TARGET_SHA = "b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1"


def build_slot_layout(ids_cpu, block_m=BLOCK_M):
    # slot-major expert tiles, padded to block_m per (expert, slot)
    tiles = []
    experts = []
    starts = [0]
    live_per_phase = []
    for k in range(TOPK):
        flat = ids_cpu[:, k].to(torch.int64)
        order = torch.argsort(flat, stable=True)
        counts = torch.bincount(flat, minlength=EXPERTS).cpu().tolist()
        off = 0
        before = len(tiles)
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


def first_mismatch(a, b):
    diff = a != b
    if not bool(diff.any()):
        return None
    idx = torch.nonzero(diff)[0].tolist()
    r, c = idx[0], idx[1]
    av = int(a[r, c].view(torch.int16).item()) & 0xFFFF
    bv = int(b[r, c].view(torch.int16).item()) & 0xFFFF
    return {
        "row": r,
        "col": c,
        "candidate_bits_hex": hex(av),
        "reference_bits_hex": hex(bv),
        "candidate_value": float(a[r, c].float().item()),
        "reference_value": float(b[r, c].float().item()),
        "mismatch_count": int(diff.sum().item()),
    }


def build_inputs(mode, block_m=BLOCK_M):
    t0 = time.time()
    device = "cuda"
    torch.cuda.init()
    base = torch.load("/work/out/baseline.pt", map_location="cpu", weights_only=False)
    ids_cpu = base["topk_ids"].to(torch.int64)
    ref = base["out_bf16"].to(device)
    ref_hash = sha256_tensor(ref)
    assert ref_hash == TARGET_SHA, ref_hash
    del base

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
    x = (torch.randn((ROWS, INTER), generator=gen, device=device) * 0.5).bfloat16()
    shared = (torch.randn((ROWS, HIDDEN), generator=gen, device=device) * 0.1).bfloat16()

    hq = cast_mxfp8(x)
    A = hq.values[:ROWS].contiguous()
    SFA = hq.scales[:ROWS].contiguous().view(torch.uint32)
    del hq, x

    tiles_full, tails_full = tile_expert_weights(
        w2_packed.view(torch.int8), BLOCK_N, interleave_gate_up=False
    )
    del w2_packed
    k_full = INTER // 128
    # sfb full layer in [expert, band, 128, sf_words] order to match weight tiles
    sfb_full = torch.empty(
        (EXPERTS, BANDS, BLOCK_N, (INTER + 127) // 128),
        dtype=torch.uint32,
        device=device,
    )
    for b in range(BANDS):
        scale_b = w2_sf[:, b * BLOCK_N : (b + 1) * BLOCK_N, :].contiguous()
        codes, scal_base = pack_scale_codes(scale_b)
        sfb_full[:, b] = expand_scale_codes(codes, scal_base)
    del w2_sf
    sfb_view = sfb_full.reshape(EXPERTS * BANDS, BLOCK_N, -1)

    tok_layout, exp_layout, starts, live_per_phase = build_slot_layout(ids_cpu, block_m)
    total_tiles = int(tok_layout.shape[0])
    max_tiles_per_phase = int((starts[1:] - starts[:-1]).max().item())
    tok_layout = tok_layout.to(device)
    exp_layout = exp_layout.to(device)
    starts = starts.to(device)
    n_live_rows = sum(live_per_phase)
    print(
        "layout total_tiles",
        total_tiles,
        "tiles_per_phase",
        (starts[1:] - starts[:-1]).tolist(),
        "live_rows",
        n_live_rows,
        "capacity_rows",
        total_tiles * block_m,
        "padding_frac",
        round(1.0 - n_live_rows / (total_tiles * BLOCK_M), 4),
        flush=True,
    )
    print("inputs built in %.2fs" % (time.time() - t0), flush=True)
    return {
        "ref": ref,
        "block_m": block_m,
        "A": A,
        "SFA": SFA,
        "tiles_full": tiles_full,
        "tails_full": tails_full,
        "sfb": sfb_view,
        "tok": tok_layout,
        "exp": exp_layout,
        "starts": starts,
        "shared": shared,
        "total_tiles": total_tiles,
        "max_tiles_per_phase": max_tiles_per_phase,
        "live_per_phase": live_per_phase,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--mode", default="a1", choices=["a1", "a2"])
    ap.add_argument("--annotate-l2", action="store_true")
    ap.add_argument("--no-annotate-l2", action="store_true")
    ap.add_argument("--discard", action="store_true")
    ap.add_argument("--evict-first", action="store_true")
    ap.add_argument("--stages", type=int, default=3)
    ap.add_argument("--ctas", type=int, default=48)
    ap.add_argument("--warmup", type=int, default=3)
    ap.add_argument("--iters", type=int, default=10)
    ap.add_argument("--no-check", action="store_true")
    ap.add_argument("--diag-skip-epilogue", action="store_true")
    ap.add_argument("--diag-skip-gemm", action="store_true")
    ap.add_argument("--epilogue-split", action="store_true")
    ap.add_argument("--threads", type=int, default=128)
    ap.add_argument("--block-m", type=int, default=64)
    ap.add_argument("--annotate-a", action="store_true")
    ap.add_argument("--diag-no-grid-sync", action="store_true")
    ap.add_argument("--epilogue-shared", action="store_true")
    ap.add_argument("--extra-grid-syncs", type=int, default=0)
    ap.add_argument("--combined-l2", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.annotate_l2 and args.no_annotate_l2:
        raise SystemExit("conflicting annotate flags")
    annotate = args.mode == "a1"
    if args.no_annotate_l2:
        annotate = False
    if args.annotate_l2:
        annotate = True

    inp = build_inputs(args.mode, args.block_m)
    device = "cuda"
    if args.mode == "a1":
        band = torch.empty((ROWS, BLOCK_N), dtype=torch.float32, device=device)
    else:
        band = torch.empty((BANDS, ROWS, BLOCK_N), dtype=torch.float32, device=device)
    out = torch.empty((ROWS, HIDDEN), dtype=torch.bfloat16, device=device)
    policy_buf = torch.empty((ROWS, INTER + 4 * BLOCK_N), dtype=torch.uint8, device=device)
    combined_check = None
    if args.combined_l2:
        assert args.mode == "a1", "combined window only for a1"
        ab = torch.empty((ROWS, INTER + 4 * BLOCK_N), dtype=torch.uint8, device=device)
        a_flat = ab.reshape(-1)
        a_bytes = ROWS * INTER
        A_view = a_flat[:a_bytes].view(torch.float8_e4m3fn).view(ROWS, INTER)
        A_view.copy_(inp["A"])
        Band_view = a_flat[a_bytes:].view(torch.float32).view(ROWS, BLOCK_N)
        base = ab.data_ptr()
        combined_check = {
            "base": base,
            "A_offset": A_view.data_ptr() - base,
            "Band_offset": Band_view.data_ptr() - base,
            "total_bytes": int(ab.numel()),
            "A_bytes": int(a_bytes),
            "Band_bytes": int(Band_view.numel() * 4),
            "inside": bool(
                A_view.data_ptr() >= base
                and A_view.data_ptr() + a_bytes <= base + ab.numel()
                and Band_view.data_ptr() >= base
                and Band_view.data_ptr() + Band_view.numel() * 4 <= base + ab.numel()
            ),
        }
        print("combined check", combined_check, flush=True)
        inp["A"] = A_view
        band = Band_view
        policy_buf = ab

    kernel = band_down_step1(
        EXPERTS,
        HIDDEN,
        INTER,
        TOPK,
        ROWS,
        inp["total_tiles"],
        inp["max_tiles_per_phase"],
        BANDS,
        block_M=args.block_m,
        block_N=BLOCK_N,
        num_stages=args.stages,
        threads=args.threads,
        ctas=args.ctas,
        mode=args.mode,
        annotate_l2=annotate,
        annotate_a=args.annotate_a,
        use_discard=args.discard,
        evict_first=args.evict_first,
        diag_skip_epilogue=args.diag_skip_epilogue,
        diag_skip_gemm=args.diag_skip_gemm,
        epilogue_split=args.epilogue_split,
        epilogue_shared=args.epilogue_shared,
        diag_no_grid_sync=args.diag_no_grid_sync,
        extra_grid_syncs=args.extra_grid_syncs,
        combined_l2=args.combined_l2,
    )
    print("kernel compiled", args.name, flush=True)

    def run():
        kernel(
            inp["A"],
            inp["SFA"],
            inp["tiles_full"],
            inp["tails_full"],
            inp["sfb"],
            inp["tok"],
            inp["exp"],
            inp["starts"],
            inp["shared"],
            band,
            out,
            policy_buf,
        )

    run()
    torch.cuda.synchronize()

    res = {
        "name": args.name,
        "mode": args.mode,
        "annotate_l2": annotate,
        "use_discard": args.discard,
        "evict_first": args.evict_first,
        "stages": args.stages,
        "ctas": args.ctas,
        "diag_skip_epilogue": args.diag_skip_epilogue,
        "diag_skip_gemm": args.diag_skip_gemm,
        "epilogue_split": args.epilogue_split,
        "epilogue_shared": args.epilogue_shared,
        "extra_grid_syncs": args.extra_grid_syncs,
        "combined_l2": args.combined_l2,
        "combined_check": combined_check,
        "threads": args.threads,
        "block_m": args.block_m,
        "annotate_a": args.annotate_a,
        "diag_no_grid_sync": args.diag_no_grid_sync,
        "rows": ROWS,
        "hidden": HIDDEN,
        "bands": BANDS,
        "total_tiles": inp["total_tiles"],
        "tiles_per_phase": (inp["starts"][1:] - inp["starts"][:-1]).tolist(),
        "live_rows": sum(inp["live_per_phase"]),
        "seed": 20261218,
        "baseline_out_sha256": TARGET_SHA,
    }
    if not args.no_check and not args.diag_skip_epilogue:
        eq = torch.equal(out, inp["ref"])
        out_hash = sha256_tensor(out)
        res["torch_equal"] = bool(eq)
        res["out_sha256"] = out_hash
        res["sha_match"] = bool(out_hash == TARGET_SHA)
        if not eq:
            res["first_mismatch"] = first_mismatch(out, inp["ref"])
            print("MISMATCH", res["first_mismatch"], flush=True)
        print("check equal", eq, "sha_match", res["sha_match"], out_hash, flush=True)
    else:
        print("correctness check skipped", flush=True)

    for _ in range(args.warmup):
        run()
    torch.cuda.synchronize()
    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    times = []
    for _ in range(args.iters):
        ev0.record()
        run()
        ev1.record()
        torch.cuda.synchronize()
        times.append(ev0.elapsed_time(ev1) * 1000.0)
    t = np.array(times)
    res["timing"] = {
        "warmup": args.warmup,
        "iters": args.iters,
        "raw_us": times,
        "median_us": float(np.median(t)),
        "mean_us": float(t.mean()),
        "min_us": float(t.min()),
        "max_us": float(t.max()),
        "p10_us": float(np.percentile(t, 10)),
        "p90_us": float(np.percentile(t, 90)),
    }
    res["ratio_vs_baseline_15484"] = res["timing"]["median_us"] / 15484.0
    res["gpu_peak_mib"] = torch.cuda.max_memory_allocated() / 2**20
    out_path = args.out or f"/work/out/step1_{args.name}.json"
    res["elapsed_s"] = time.time()
    write_json(os.path.basename(out_path), res)
    print(
        "RESULT",
        args.name,
        "median_us",
        res["timing"]["median_us"],
        "ratio",
        res["ratio_vs_baseline_15484"],
        "equal",
        res.get("torch_equal"),
        flush=True,
    )


if __name__ == "__main__":
    main()
