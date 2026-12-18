# SPDX-License-Identifier: Apache-2.0
"""Step 2 bitwise gate: band-accumulating down-epilogue candidate vs the
existing production down -> combine chain.

Recreates the baseline's inputs deterministically (same seed and generator
order as baseline_down_combine.py), loads /work/out/baseline.pt's BF16 output,
runs band_down_candidate on each 128-column band (8 MiB L2-persisting band,
6 cooperative grid-synced slot phases, optional discard), and checks
torch.equal on every element.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import torch

from band_down_candidate import band_down_candidate
from common import EXPERTS, HIDDEN, INTER, ROWS, TOPK, sha256_tensor, write_json

from vllm.models.deepseek_v4_1.tilelang.gemm import expand_scale_codes, pack_scale_codes
from vllm.models.deepseek_v4_1.tilelang.linear import cast_mxfp8
from vllm.models.deepseek_v4_1.tilelang.moe import tile_expert_weights

BLOCK_M = 64
BLOCK_N = 128
BAND = BLOCK_N


def build_slot_layout(ids_cpu, block_m=BLOCK_M):
    """Slot-major expert tiles for one 128-col band kernel's 6 phases."""
    tiles = []
    experts = []
    starts = [0]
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
    tok = torch.stack(tiles, dim=0).contiguous()
    exp = torch.tensor(experts, dtype=torch.int32)
    st = torch.tensor(starts, dtype=torch.int32)
    return tok, exp, st


def first_mismatch(a, b):
    diff = a != b
    if not bool(diff.any()):
        return None
    idx = torch.nonzero(diff)[0].tolist()
    r, c = idx[0], idx[1]
    av, bv = int(a[r, c].view(torch.int16).item()), int(b[r, c].view(torch.int16).item())
    return {
        "row": r,
        "col": c,
        "candidate_bits_hex": hex(av & 0xFFFF),
        "reference_bits_hex": hex(bv & 0xFFFF),
        "candidate_value": float(a[r, c].float().item()),
        "reference_value": float(b[r, c].float().item()),
        "mismatch_count": int(diff.sum().item()),
    }


def main():
    only_band0 = "--band0" in sys.argv
    device = "cuda"
    torch.cuda.init()
    t0 = time.time()

    base = torch.load("/work/out/baseline.pt", map_location="cpu", weights_only=False)
    ids_cpu = base["topk_ids"].to(torch.int64)
    ref = base["out_bf16"].to(device)
    ref_hash = sha256_tensor(ref)
    print("loaded baseline out", tuple(ref.shape), ref_hash, flush=True)

    # Replay baseline generator sequence exactly (see baseline_down_combine.py)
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
    print("regenerated weights/inputs", flush=True)

    hq = cast_mxfp8(x)
    A = hq.values[:ROWS].contiguous()
    SFA = hq.scales[:ROWS].contiguous().view(torch.uint32)

    tiles_full, tails_full = tile_expert_weights(
        w2_packed.view(torch.int8), BLOCK_N, interleave_gate_up=False
    )
    del w2_packed
    n_blocks = HIDDEN // BLOCK_N
    k_full = (INTER // 128)
    tiles_5d = tiles_full.view(EXPERTS, n_blocks, k_full, BLOCK_N, 128 // 2)
    tails_4d = tails_full.view(EXPERTS, n_blocks, BLOCK_N, (INTER % 128) // 2)
    print("tiled weights", tuple(tiles_full.shape), tuple(tails_full.shape), flush=True)

    tok_layout, exp_layout, starts = build_slot_layout(ids_cpu)
    total_tiles = int(tok_layout.shape[0])
    max_tiles_per_phase = int((starts[1:] - starts[:-1]).max().item())
    tok_layout = tok_layout.to(device)
    exp_layout = exp_layout.to(device)
    starts = starts.to(device)
    print(
        "slot layout total_tiles",
        total_tiles,
        "tiles_per_phase",
        (starts[1:] - starts[:-1]).tolist(),
        flush=True,
    )

    # Validate every token appears once per phase.
    for p in range(TOPK):
        p_start = int(starts[p].item())
        p_end = int(starts[p + 1].item())
        toks = tok_layout[p_start:p_end]
        live = toks[toks >= 0]
        if live.numel() != ROWS or int(torch.unique(live).numel()) != ROWS:
            raise RuntimeError(f"phase {p} token coverage wrong: {live.numel()} {torch.unique(live).numel()}")

    k = band_down_candidate(
        EXPERTS,
        BAND,
        INTER,
        TOPK,
        ROWS,
        total_tiles,
        max_tiles_per_phase,
        block_M=BLOCK_M,
        block_N=BLOCK_N,
        num_stages=3,
        threads=128,
        ctas=48,
        annotate_l2=True,
        use_discard=True,
    )
    print("candidate kernel compiled", flush=True)

    band = torch.zeros((ROWS, BAND), dtype=torch.float32, device=device)
    out_band = torch.empty((ROWS, BAND), dtype=torch.bfloat16, device=device)

    def prepare_band(b):
        tiles_b = tiles_5d[:, b].contiguous().view(EXPERTS * k_full, BLOCK_N, 64)
        tails_b = tails_4d[:, b].contiguous()
        scale_b = w2_sf[:, b * BAND : (b + 1) * BAND, :].contiguous()
        codes, scal_base = pack_scale_codes(scale_b)
        sfb_b = expand_scale_codes(codes, scal_base).contiguous()
        shared_b = shared[:, b * BAND : (b + 1) * BAND].contiguous()
        return tiles_b, tails_b, sfb_b, shared_b

    def run_band(b):
        tiles_b, tails_b, sfb_b, shared_b = prepare_band(b)
        band.zero_()
        k(
            A,
            SFA,
            tiles_b,
            tails_b,
            sfb_b,
            tok_layout,
            exp_layout,
            starts,
            shared_b,
            band,
            out_band,
        )
        return tiles_b, tails_b, sfb_b, shared_b

    # Band 0 first.
    run_band(0)
    torch.cuda.synchronize()
    eq0 = torch.equal(out_band, ref[:, :BAND])
    print("band 0 torch.equal:", eq0, flush=True)
    torch.save(out_band.detach().cpu(), "/work/out/band0_cand.pt")
    res = {
        "rows": ROWS,
        "hidden": HIDDEN,
        "band": BAND,
        "bands": n_blocks,
        "total_tiles": total_tiles,
        "tiles_per_phase": (starts[1:] - starts[:-1]).tolist(),
        "seed": 20261218,
        "baseline_out_sha256": ref_hash,
        "bands_equal": bool(eq0),
        "band0_mismatch": None if eq0 else first_mismatch(out_band, ref[:, :BAND]),
    }
    if only_band0 or not eq0:
        write_json("gate_candidate.json", res)
        print("DONE band0 only/eq=", eq0, flush=True)
        return

    candidate_out = torch.empty((ROWS, HIDDEN), dtype=torch.bfloat16, device=device)
    candidate_out[:, :BAND].copy_(out_band)
    # warm one more band, then time kernel-only per band (prepare outside the events)
    run_band(1)
    torch.cuda.synchronize()
    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    times = []
    ok_all = True
    mismatches = []
    for b in range(n_blocks):
        tiles_b, tails_b, sfb_b, shared_b = prepare_band(b)
        band.zero_()
        torch.cuda.synchronize()
        ev0.record()
        k(
            A,
            SFA,
            tiles_b,
            tails_b,
            sfb_b,
            tok_layout,
            exp_layout,
            starts,
            shared_b,
            band,
            out_band,
        )
        ev1.record()
        torch.cuda.synchronize()
        times.append(ev0.elapsed_time(ev1) * 1000.0)
        if b > 0:
            candidate_out[:, b * BAND : (b + 1) * BAND].copy_(out_band)
        eq = torch.equal(candidate_out[:, b * BAND : (b + 1) * BAND], ref[:, b * BAND : (b + 1) * BAND])
        if not eq:
            ok_all = False
            mismatches.append({"band": b, **first_mismatch(candidate_out[:, b * BAND : (b + 1) * BAND], ref[:, b * BAND : (b + 1) * BAND])})
    full_eq = torch.equal(candidate_out, ref)
    cand_hash = sha256_tensor(candidate_out)
    torch.save(
        {"out_bf16": candidate_out.detach().cpu(), "out_sha256": cand_hash},
        "/work/out/candidate.pt",
    )
    t_arr = np.array(times)
    res.update({
        "bands_equal": bool(ok_all and full_eq),
        "full_torch_equal": bool(full_eq),
        "candidate_out_sha256": cand_hash,
        "mismatches": mismatches,
        "band_times_us": {
            "median": float(np.median(t_arr)),
            "mean": float(t_arr.mean()),
            "min": float(t_arr.min()),
            "max": float(t_arr.max()),
            "sum": float(t_arr.sum()),
            "count": len(times),
        },
        "elapsed_s": time.time() - t0,
        "gpu_peak_mib": torch.cuda.max_memory_allocated() / 2**20,
    })
    write_json("gate_candidate.json", res)
    print("GATE_DONE full_equal", full_eq, "mismatches", len(mismatches), flush=True)


if __name__ == "__main__":
    main()
