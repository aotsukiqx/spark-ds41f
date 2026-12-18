# SPDX-License-Identifier: Apache-2.0
"""B3 reference: production down kernel timing with swizzle_panel=4 vs 0.

Uses the exact baseline_down_combine setup (same seed/inputs/dispatch) and
compiles grouped_fp8_fp4_gemm with the production kwargs except swizzle_panel.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import torch

from common import (
    EXPERTS,
    HIDDEN,
    INTER,
    ROWS,
    TOPK,
    gpu_attrs,
    make_routing,
    write_json,
)
from vllm.models.deepseek_v4_1.tilelang import prepare
from vllm.models.deepseek_v4_1.tilelang.moe import grouped_fp8_fp4_gemm
from vllm.models.deepseek_v4_1.tilelang.linear import cast_mxfp8
from vllm.models.deepseek_v4_1.tilelang.moe import (
    MoeExpertsV41Plan,
    _present,
    carve,
    workspace_bytes,
)

LIMIT = 10.0


def time_cuda(fn, warmup=3, iters=10):
    for _ in range(warmup):
        fn()
    torch.cuda.synchronize()
    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    ts = []
    for _ in range(iters):
        ev0.record()
        fn()
        ev1.record()
        torch.cuda.synchronize()
        ts.append(ev0.elapsed_time(ev1) * 1000.0)
    t = np.array(ts)
    return {
        "raw_us": ts,
        "median_us": float(np.median(t)),
        "mean_us": float(t.mean()),
        "min_us": float(t.min()),
        "max_us": float(t.max()),
    }


def main():
    device = "cuda"
    torch.cuda.init()
    ids, route_weights = make_routing(ROWS, device=device)
    plan = MoeExpertsV41Plan(
        EXPERTS,
        TOPK,
        HIDDEN,
        INTER,
        swiglu_limit=LIMIT,
        out_dtype=torch.float32,
        idx_dtypes=(torch.int64,),
    )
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
    weight_tuple = plan.prepare_weight(w2_packed, w2_sf, gate_up=False)
    del w2_packed, w2_sf
    dispatch = plan.prefill_dispatch[torch.int64]
    dispatch.bind()
    dspecs = dispatch.workspace_specs(ROWS)
    dscratch = torch.empty(workspace_bytes(dspecs), dtype=torch.uint8, device=device)
    layout = dispatch.dispatch(ids, route_weights, carve(dscratch, dspecs))
    order = layout["order"]
    tile_expert = layout["tile_expert"]
    x = (torch.randn((ROWS, INTER), generator=gen, device=device) * 0.5).bfloat16()
    hq_tok = cast_mxfp8(x)
    tile_ids = tile_expert.repeat_interleave(dispatch.block_M)
    live = (tile_ids >= 0) & (order >= 0)
    tok_idx = torch.where(live, order // TOPK, torch.zeros_like(order)).long()
    A = hq_tok.values[tok_idx].contiguous()
    SFA = hq_tok.scales[tok_idx].contiguous().view(torch.uint32)
    y = torch.empty((order.shape[0], HIDDEN), dtype=torch.bfloat16, device=device)
    present = _present(weight_tuple)
    out = {"tiles": int(tile_expert.shape[0]), "live_tiles": int((tile_expert >= 0).sum().item())}
    for sw in (0, 4):
        fn, args, kwargs = prepare.call(
            grouped_fp8_fp4_gemm,
            EXPERTS,
            HIDDEN,
            INTER,
            TOPK,
            False,
            64,
            num_stages=3,
            block_N=128,
            coded_scales=True,
            narrow_codes=True,
            swizzle_panel=sw,
            trigger_after_loop=True,
        )
        down = prepare.launch((fn, args, kwargs))
        print("compiled swizzle", sw, flush=True)

        def run():
            down(A, SFA, *present, order, tile_expert, y)

        run()
        torch.cuda.synchronize()
        t = time_cuda(run, warmup=2, iters=8)
        out[f"swizzle_{sw}"] = t
        print("swizzle", sw, "median_us", t["median_us"], flush=True)
    write_json("step1_diag_baseline_swizzle.json", out)


if __name__ == "__main__":
    main()
