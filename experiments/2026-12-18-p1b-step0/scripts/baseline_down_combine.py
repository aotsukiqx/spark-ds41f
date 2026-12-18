# SPDX-License-Identifier: Apache-2.0
"""Step 0.4: the existing production down -> combine chain, unchanged.

Runs the locked vLLM TileLang kernels (copy31 image, patch_head 27b970e7):
  prefill down grouped_fp8_fp4_gemm (384 experts, N=5120, K=576, block_M=64,
    block_N=128, 3 stages, coded/narrow scales, swizzle_panel=4, late trigger)
  combine moe_combine_v41 fold (slot order FP32 + shared, one BF16 round)

Saves the single-layer output with torch.save and records timings / hashes.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

import torch

from common import (
    EXPERTS,
    HIDDEN,
    INTER,
    ROWS,
    TOPK,
    decode_scale_validation,
    gpu_attrs,
    make_routing,
    routing_stats,
    sha256_tensor,
    time_cuda,
    write_json,
)

from vllm.models.deepseek_v4_1.tilelang import prepare
from vllm.models.deepseek_v4_1.tilelang.linear import cast_mxfp8
from vllm.models.deepseek_v4_1.tilelang.moe import (
    MoeExpertsV41Plan,
    _present,
    carve,
    workspace_bytes,
)

LIMIT = 10.0


def main():
    t0 = time.time()
    device = "cuda"
    torch.cuda.init()
    attrs = gpu_attrs()
    print("gpu attrs:", attrs, flush=True)

    ids, route_weights = make_routing(ROWS, device=device)
    stats = routing_stats(ids)
    decode_stats = decode_scale_validation()
    print("routing stats:", stats, flush=True)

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

    # ---- down weights: packed E2M1 + UE8M0 scales, prepared exactly as the
    # production TileLangExperts.process_weights_after_loading does.
    gen = torch.Generator(device=device)
    gen.manual_seed(20261218)
    w2_packed = torch.randint(
        0, 256, (EXPERTS, HIDDEN, INTER // 2), dtype=torch.uint8, device=device, generator=gen
    )
    w2_sf = torch.randint(
        118, 122, (EXPERTS, HIDDEN, INTER // 32), dtype=torch.uint8, device=device, generator=gen
    )
    # Pin one row of expert 1 to a 6-value span so the wide (4-bit code) branch runs.
    w2_sf[1, 0, 0] = 118
    w2_sf[1, 0, 1] = 123
    print("weights generated", flush=True)

    # prepare_weight mutates nothing; run it with the same plan.
    weight_tuple = plan.prepare_weight(w2_packed, w2_sf, gate_up=False)
    del w2_packed, w2_sf
    torch.cuda.empty_cache()
    print(
        "down weights prepared:",
        [(tuple(t.shape), str(t.dtype)) if t is not None else None for t in weight_tuple],
        flush=True,
    )

    # ---- dispatch layout (production prefill dispatch, int64 ids)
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

    # ---- down activation input: MXFP8 cast of BF16 token rows, gathered into layout.
    x = (torch.randn((ROWS, INTER), generator=gen, device=device) * 0.5).bfloat16()
    hq_tok = cast_mxfp8(x)
    # Trailing tiles past num_tiles are not initialized by dispatch; tail rows are
    # never read by the down kernel (TileExpert < 0 early-returns). Mask them for
    # the Python-side gather too.
    tile_ids = tile_expert.repeat_interleave(dispatch.block_M)
    live = (tile_ids >= 0) & (order >= 0)
    tok_idx = torch.where(live, order // TOPK, torch.zeros_like(order)).long()
    A = hq_tok.values[tok_idx].contiguous()
    SFA = hq_tok.scales[tok_idx].contiguous().view(torch.uint32)
    print("down input", tuple(A.shape), A.dtype, tuple(SFA.shape), SFA.dtype, flush=True)

    shared = (torch.randn((ROWS, HIDDEN), generator=gen, device=device) * 0.1).bfloat16()
    out_bf16 = torch.empty((ROWS, HIDDEN), dtype=torch.bfloat16, device=device)
    out_fp32 = torch.empty((ROWS, HIDDEN), dtype=torch.float32, device=device)
    y = torch.empty((layout_rows, HIDDEN), dtype=torch.bfloat16, device=device)

    # ---- compile/bind the exact production call tuples
    kern = plan.kernels()
    _d_fn, _d_args, _d_kwargs = kern["prefill_down"]
    print("prefill_down call:", type(_d_fn).__name__, _d_args, _d_kwargs, flush=True)
    down = prepare.launch(kern["prefill_down"])
    print("down compiled", flush=True)
    fold_call = plan.prefill_dispatch[torch.int64].kernels()["fold_kernels"][False]
    print("fold call:", type(fold_call[0]).__name__, fold_call[1], fold_call[2], flush=True)
    fold = prepare.launch(fold_call)
    combine_fp32_call = plan.prefill_dispatch[torch.int64].kernels()["combine_kernels"][
        (False, False)
    ]
    combine_fp32 = prepare.launch(combine_fp32_call)
    print("combine kernels compiled", flush=True)

    present = _present(weight_tuple)

    def run_down():
        down(A, SFA, *present, order, tile_expert, y)

    def run_fold():
        fold(y, route_pos, layout_weights[: ROWS * TOPK].view(ROWS, TOPK), shared, out_bf16)

    def run_combine_fp32():
        combine_fp32(
            y,
            route_pos,
            layout_weights[: ROWS * TOPK].view(ROWS, TOPK),
            y,  # unused when shared=False
            out_fp32,
        )

    # correctness: output finite
    run_down()
    run_fold()
    run_combine_fp32()
    torch.cuda.synchronize()
    print(
        "finite:",
        bool(torch.isfinite(out_bf16).all()),
        "live y finite:",
        bool(torch.isfinite(y[tile_ids >= 0].float()).all()),
        "out absmax:",
        float(out_bf16.float().abs().max().item()),
        flush=True,
    )

    down_t = time_cuda(run_down)
    fold_t = time_cuda(run_fold)
    comb_fp32_t = time_cuda(run_combine_fp32)
    # baseline chain is down -> fold combine (shared in FP32, one BF16 round)
    chain_t = time_cuda(lambda: (run_down(), run_fold()))

    y_hash = sha256_tensor(y)
    out_hash = sha256_tensor(out_bf16)
    out_fp32_hash = sha256_tensor(out_fp32)

    torch.save(
        {
            "out_bf16": out_bf16.detach().cpu(),
            "route_pos": route_pos.detach().cpu().clone(),
            "layout_weights": layout_weights.detach().cpu().clone(),
            "topk_ids": ids.detach().cpu(),
            "route_weights": route_weights.detach().cpu(),
            "rows": ROWS,
            "seed": 20261218,
            "out_sha256": out_hash,
        },
        "/work/out/baseline.pt",
    )
    print("saved /work/out/baseline.pt", flush=True)

    peak_gpu = torch.cuda.max_memory_allocated() / 2**20
    result = {
        "rows": ROWS,
        "layout_rows": layout_rows,
        "tiles": int(tile_expert.shape[0]),
        "live_tiles": int((tile_expert >= 0).sum().item()),
        "hidden": HIDDEN,
        "intermediate": INTER,
        "topk": TOPK,
        "experts": EXPERTS,
        "seed": 20261218,
        "routing_stats": stats,
        "decode_scale_validation": decode_stats,
        "gpu_attrs": attrs,
        "down_call": {"args": [str(a) for a in _d_args], "kwargs": {k: str(v) for k, v in _d_kwargs.items()}},
        "down_timing": down_t,
        "fold_combine_timing": fold_t,
        "fp32_combine_timing": comb_fp32_t,
        "chain_down_plus_fold_timing": chain_t,
        "y_sha256": y_hash,
        "out_bf16_sha256": out_hash,
        "out_fp32_sha256": out_fp32_hash,
        "out_absmax": float(out_bf16.float().abs().max().item()),
        "peak_gpu_allocated_mib": peak_gpu,
        "elapsed_s": time.time() - t0,
    }
    write_json("baseline.json", result)
    print("DONE baseline elapsed_s", result["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
