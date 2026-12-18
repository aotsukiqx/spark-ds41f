# SPDX-License-Identifier: Apache-2.0
"""(c) Cross-CTA 128-column band accumulation in site slot order.

Site combine order is slot 0..5 per token (RoutePos[row, k], k = top-k slot),
NOT expert-id order.  This probe tests per-token ticket ordering:
  - small (2 tokens, 2 CTAs) cyclic case that deadlocks when routes are
    processed in stored tile order;
  - small (64 tokens, 8 CTAs) random expert-tile case, processed slot-ascending;
  - large (16,288 tokens, 48 CTAs, production-shaped block_M=64 expert tiles)
    slot-ascending ticket kernel, plus a slot-phase + T.sync_grid() ordering
    (deadlock-free by construction) and an unordered atomic-add control.

Throughput = tokens/s and routes/s for one 128-column band (8 MiB band).
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import torch
import tilelang
import tilelang.language as T

from common import EXPERTS, INTER, HIDDEN, ROWS, TOPK, make_routing, write_json

BAND_COLS = 128
THREADS = 128
BLOCK_M = 64

FENCE_HELPER = r"""
__device__ __forceinline__ void p1b_fence_device() { __threadfence(); }
"""


@tilelang.jit
def ticket_kernel(
    rows: int,
    tiles: int,
    rows_per_tile: int,
    ctas: int,
    num_slots: int,
    ascending: bool,
    global_slot: bool,
    max_polls: int,
    threads: int = THREADS,
):
    @T.macro
    def process_route(tok, slot, Band, Tickets, TimedOut, s_ready, tx):
        if tok >= 0:
            if T.atomic_load(TimedOut[0], memory_order="relaxed") == 0:
                if tx == 0:
                    if slot == 0:
                        s_ready[0] = 1
                    else:
                        ok = T.alloc_var(T.int32)
                        polls = T.alloc_var(T.int32)
                        v = T.alloc_var(T.int32)
                        ok = 0
                        polls = 0
                        while (ok == 0) & (polls < max_polls):
                            v = T.atomic_load(Tickets[tok], memory_order="acquire")
                            if v >= slot:
                                ok = 1
                            else:
                                polls = polls + 1
                        s_ready[0] = ok
                        if ok == 0:
                            T.atomic_store(TimedOut[0], 1, memory_order="release")
                T.sync_threads()
                if s_ready[0] == 1:
                    if slot == 0:
                        Band[tok, tx] = T.float32(1.0)
                    else:
                        Band[tok, tx] = Band[tok, tx] + T.float32(1.0)
                    T.call_extern("handle", "p1b_fence_device")
                    T.sync_threads()
                    if tx == 0:
                        T.atomic_store(Tickets[tok], slot + 1, memory_order="release")
                T.sync_threads()

    @T.prim_func
    def main(
        TileToken: T.Tensor((tiles, rows_per_tile), T.int32),
        TileSlot: T.Tensor((tiles, rows_per_tile), T.int32),
        Band: T.Tensor((rows, BAND_COLS), T.float32),
        Tickets: T.Tensor((rows,), T.int32),
        TimedOut: T.Tensor((1,), T.int32),
    ):
        with T.Kernel(ctas, threads=threads) as bx:
            T.import_source(FENCE_HELPER)
            tx = T.get_thread_binding()
            s_ready = T.alloc_shared((1,), T.int32)
            if global_slot:
                for sched in T.serial(num_slots):
                    for ti in T.serial((tiles + ctas - 1) // ctas):
                        t = bx + ti * ctas
                        if t < tiles:
                            for r in T.serial(rows_per_tile):
                                tok = TileToken[t, r]
                                slot = TileSlot[t, r]
                                if (tok >= 0) & (slot == sched):
                                    process_route(tok, slot, Band, Tickets, TimedOut, s_ready, tx)
            else:
                for ti in T.serial((tiles + ctas - 1) // ctas):
                    t = bx + ti * ctas
                    if t < tiles:
                        if ascending:
                            for sched in T.serial(num_slots):
                                for r in T.serial(rows_per_tile):
                                    tok = TileToken[t, r]
                                    slot = TileSlot[t, r]
                                    if (tok >= 0) & (slot == sched):
                                        process_route(tok, slot, Band, Tickets, TimedOut, s_ready, tx)
                        else:
                            for r in T.serial(rows_per_tile):
                                tok = TileToken[t, r]
                                slot = TileSlot[t, r]
                                process_route(tok, slot, Band, Tickets, TimedOut, s_ready, tx)

    return main


@tilelang.jit
def unordered_kernel(
    rows: int,
    tiles: int,
    rows_per_tile: int,
    ctas: int,
    threads: int = THREADS,
):
    @T.prim_func
    def main(
        TileToken: T.Tensor((tiles, rows_per_tile), T.int32),
        Band: T.Tensor((rows, BAND_COLS), T.float32),
    ):
        with T.Kernel(ctas, threads=threads) as bx:
            tx = T.get_thread_binding()
            for ti in T.serial((tiles + ctas - 1) // ctas):
                t = bx + ti * ctas
                if t < tiles:
                    for r in T.serial(rows_per_tile):
                        tok = TileToken[t, r]
                        if tok >= 0:
                            T.atomic_add(Band[tok, tx], T.float32(1.0))

    return main


@tilelang.jit
def phase_kernel(
    rows: int,
    total_tiles: int,
    num_slots: int,
    rows_per_tile: int,
    ctas: int,
    threads: int = THREADS,
):
    @T.prim_func
    def main(
        TileToken: T.Tensor((total_tiles, rows_per_tile), T.int32),
        TileStart: T.Tensor((num_slots + 1,), T.int32),
        Band: T.Tensor((rows, BAND_COLS), T.float32),
    ):
        with T.Kernel(ctas, threads=threads) as bx:
            tx = T.get_thread_binding()
            for p in T.serial(num_slots):
                start = TileStart[p]
                end = TileStart[p + 1]
                nt = end - start
                for ti in T.serial((nt + ctas - 1) // ctas):
                    t = start + bx + ti * ctas
                    if t < end:
                        for r in T.serial(rows_per_tile):
                            tok = TileToken[t, r]
                            if tok >= 0:
                                if p == 0:
                                    Band[tok, tx] = T.float32(1.0)
                                else:
                                    Band[tok, tx] = Band[tok, tx] + T.float32(1.0)
                T.sync_grid()

    return main


def tensor_layout_from_order(order: torch.Tensor, num_slots: int, rows_per_tile: int):
    """Split dispatch Order into (TileToken, TileSlot) [tiles, rows_per_tile]."""
    tiles = order.numel() // rows_per_tile
    o = order.reshape(tiles, rows_per_tile)
    tok = torch.where(o >= 0, o // num_slots, torch.full_like(o, -1)).to(torch.int32)
    slot = torch.where(o >= 0, o % num_slots, torch.full_like(o, -1)).to(torch.int32)
    return tok.contiguous(), slot.contiguous()


def build_expert_layout(ids: torch.Tensor, num_slots: int = TOPK, block_m: int = BLOCK_M):
    """Build the production dispatch layout (expert ascending, route order in expert,
    per-expert padding to block_m) in torch, for the synthetic routing."""
    rows = ids.shape[0]
    flat = ids.detach().cpu().reshape(-1).to(torch.int64)
    routes = flat.numel()
    order_by_e = torch.argsort(flat, stable=True)  # route indices, grouped by expert
    counts = torch.bincount(flat, minlength=EXPERTS).cpu().tolist()
    chunks = []
    used_tiles = 0
    off = 0
    for e, cnt in enumerate(counts):
        if cnt == 0:
            continue
        chunk = order_by_e[off : off + cnt].to(torch.int32)
        off += cnt
        pad = ((cnt + block_m - 1) // block_m) * block_m
        # stable argsort on flat returns route indices in ascending route order
        if pad > cnt:
            chunk = torch.cat([chunk, torch.full((pad - cnt,), -1, dtype=torch.int32)])
        chunks.append(chunk)
        used_tiles += pad // block_m
    layout_tiles = min(routes, (routes + block_m - 1) // block_m + EXPERTS)
    assert used_tiles <= layout_tiles, (used_tiles, layout_tiles)
    if used_tiles < layout_tiles:
        chunks.append(
            torch.full(
                ((layout_tiles - used_tiles) * block_m,), -1, dtype=torch.int32
            )
        )
    order = torch.cat(chunks)
    assert order.numel() == layout_tiles * block_m, (order.numel(), layout_tiles * block_m)
    tok, slot = tensor_layout_from_order(order, num_slots, block_m)
    return tok, slot, order, int(layout_tiles), int(used_tiles)


def build_phase_layout(ids: torch.Tensor, num_slots: int = TOPK, block_m: int = BLOCK_M):
    """Slot-major dispatch: for each slot k, tokens grouped by expert, padded."""
    rows = ids.shape[0]
    ids_cpu = ids.detach().cpu().to(torch.int64)
    tiles_list = []
    starts = [0]
    for k in range(num_slots):
        flat = ids_cpu[:, k]
        order = torch.argsort(flat, stable=True)  # token indices grouped by expert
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
            for start in range(0, pad, block_m):
                tiles_list.append(toks[start : start + block_m])
        starts.append(len(tiles_list))
    total = len(tiles_list)
    tok = torch.stack(tiles_list, dim=0) if total else torch.empty((0, block_m), dtype=torch.int32)
    return tok.contiguous(), torch.tensor(starts, dtype=torch.int32), total


def timed_stateful(fn, reset, warmup: int = 2, iters: int = 10):
    for _ in range(warmup):
        reset()
        fn()
    torch.cuda.synchronize()
    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    ts = []
    for _ in range(iters):
        reset()
        ev0.record()
        fn()
        ev1.record()
        torch.cuda.synchronize()
        ts.append(ev0.elapsed_time(ev1) * 1000.0)
    a = np.array(ts)
    return {
        "iters": iters,
        "median_us": float(np.median(a)),
        "mean_us": float(a.mean()),
        "min_us": float(a.min()),
        "max_us": float(a.max()),
    }


def add_throughput(t: dict, rows: int, num_slots: int):
    t["tokens_per_s"] = rows / (t["median_us"] * 1e-6)
    t["routes_per_s"] = rows * num_slots / (t["median_us"] * 1e-6)


def main():
    res = {"band_cols": BAND_COLS, "threads": THREADS, "max_polls": {}}
    torch.cuda.init()

    # ---- 1. Guaranteed 2-token, 2-CTA cyclic deadlock case (stored order).
    # tile 0: (token1, slot1), (token0, slot0)
    # tile 1: (token0, slot1), (token1, slot0)
    tok = torch.tensor([[1, 0], [0, 1]], dtype=torch.int32, device="cuda")
    slot = torch.tensor([[1, 0], [1, 0]], dtype=torch.int32, device="cuda")
    band = torch.zeros((2, BAND_COLS), dtype=torch.float32, device="cuda")
    tickets = torch.zeros(2, dtype=torch.int32, device="cuda")
    timedout = torch.zeros(1, dtype=torch.int32, device="cuda")

    small_polls = 2_000_000
    res["max_polls"]["small"] = small_polls
    k_naive_small = ticket_kernel(2, 2, 2, 2, 2, False, False, small_polls)
    t0 = time.time()
    k_naive_small(tok, slot, band, tickets, timedout)
    torch.cuda.synchronize()
    dt = time.time() - t0
    res["small_cyclic_stored_order"] = {
        "timed_out": bool(int(timedout.item()) != 0),
        "elapsed_s": dt,
        "tickets": tickets.cpu().tolist(),
        "band_row_sums": [float(x) / BAND_COLS for x in band.cpu().sum(dim=1).tolist()],
    }

    # ---- 2. Same cyclic case processed slot-ascending: no deadlock.
    band.zero_(); tickets.zero_(); timedout.zero_()
    k_asc_small = ticket_kernel(2, 2, 2, 2, 2, True, False, small_polls)
    t0 = time.time()
    k_asc_small(tok, slot, band, tickets, timedout)
    torch.cuda.synchronize()
    dt = time.time() - t0
    res["small_cyclic_slot_ascending"] = {
        "timed_out": bool(int(timedout.item()) != 0),
        "elapsed_s": dt,
        "tickets": tickets.cpu().tolist(),
        "band_all_two": bool(torch.all(band == 2.0).item()),
    }

    # ---- 3. Small 64-token, 8-CTA, 8-tile random slot layout (ascending).
    ids_small, _ = make_routing(64, seed=20261220, device="cuda")
    # route r = tok*6+slot; tile = r % 8 (48 routes/tile, padded to 64)
    tok_s = torch.full((8, 64), -1, dtype=torch.int32)
    slot_s = torch.full((8, 64), -1, dtype=torch.int32)
    r = torch.arange(64 * 6, dtype=torch.int32)
    tls = (r % 8).tolist()
    tks = (r // 6).tolist()
    sls = (r % 6).tolist()
    counters = [0] * 8
    for ri in range(64 * 6):
        ti = tls[ri]
        pos = counters[ti]
        tok_s[ti, pos] = tks[ri]
        slot_s[ti, pos] = sls[ri]
        counters[ti] += 1
    tok_s = tok_s.cuda(); slot_s = slot_s.cuda()
    band_s = torch.zeros((64, BAND_COLS), dtype=torch.float32, device="cuda")
    tickets_s = torch.zeros(64, dtype=torch.int32, device="cuda")
    timedout_s = torch.zeros(1, dtype=torch.int32, device="cuda")
    k_small64 = ticket_kernel(64, 8, 64, 8, 6, True, False, small_polls)
    k_small64(tok_s, slot_s, band_s, tickets_s, timedout_s)
    torch.cuda.synchronize()
    res["small_64rows_8cta_ascending"] = {
        "timed_out": bool(int(timedout_s.item()) != 0),
        "tickets_all_6": bool(torch.all(tickets_s == 6).item()),
        "band_all_6": bool(torch.all(band_s == 6.0).item()),
    }

    # ---- 4. Large: 16,288 tokens, 48 CTAs, production-shaped expert tiles.
    ids, _ = make_routing(ROWS, device="cuda")
    tok_l, slot_l, order_l, tiles_l, used_l = build_expert_layout(ids)
    tok_l = tok_l.cuda(); slot_l = slot_l.cuda()
    res["large_layout"] = {
        "rows": ROWS,
        "tiles": tiles_l,
        "used_tiles": used_l,
        "layout_rows": tiles_l * BLOCK_M,
    }
    res["large_slot_histogram_routes"] = [
        int((slot_l == k).sum().item()) for k in range(TOPK)
    ]

    band_l = torch.zeros((ROWS, BAND_COLS), dtype=torch.float32, device="cuda")
    tickets_l = torch.zeros(ROWS, dtype=torch.int32, device="cuda")
    timedout_l = torch.zeros(1, dtype=torch.int32, device="cuda")

    large_polls = 500_000
    res["max_polls"]["large"] = large_polls
    # 4a. stored order (naive): test for deadlock with bounded timeout
    k_naive_l = ticket_kernel(ROWS, tiles_l, BLOCK_M, 48, TOPK, False, False, large_polls)
    band_l.zero_(); tickets_l.zero_(); timedout_l.zero_()
    t0 = time.time()
    k_naive_l(tok_l, slot_l, band_l, tickets_l, timedout_l)
    torch.cuda.synchronize()
    dt = time.time() - t0
    res["large_stored_order_tickets"] = {
        "timed_out": bool(int(timedout_l.item()) != 0),
        "elapsed_s": dt,
        "tickets_done": int((tickets_l == TOPK).sum().item()),
        "tickets_min": int(tickets_l.min().item()),
    }

    # 4b. slot-ascending order per tile
    k_asc_l = ticket_kernel(ROWS, tiles_l, BLOCK_M, 48, TOPK, True, False, large_polls)
    reset_l = lambda: (band_l.zero_(), tickets_l.zero_(), timedout_l.zero_())
    reset_l()
    t0 = time.time()
    k_asc_l(tok_l, slot_l, band_l, tickets_l, timedout_l)
    torch.cuda.synchronize()
    verify_dt = time.time() - t0
    ok_asc = (
        int(timedout_l.item()) == 0
        and bool(torch.all(tickets_l == TOPK).item())
        and bool(torch.all(band_l == float(TOPK)).item())
    )
    res["large_slot_ascending_tickets"] = {
        "two_pass_warmup_elapsed_s": verify_dt,
        "verify_ok": ok_asc,
        "timed_out": bool(int(timedout_l.item()) != 0),
        "tickets_done": int((tickets_l == TOPK).sum().item()),
    }
    if ok_asc:
        t = timed_stateful(
            lambda: k_asc_l(tok_l, slot_l, band_l, tickets_l, timedout_l),
            reset_l,
            warmup=2,
            iters=10,
        )
        add_throughput(t, ROWS, TOPK)
        res["large_slot_ascending_tickets"]["timing"] = t

    # 4b2. slot-outer across the CTA's whole tile queue (global slot phase,
    # still tickets; deadlock-free by induction on slot).
    k_global_l = ticket_kernel(ROWS, tiles_l, BLOCK_M, 48, TOPK, False, True, large_polls)
    reset_l()
    t0 = time.time()
    k_global_l(tok_l, slot_l, band_l, tickets_l, timedout_l)
    torch.cuda.synchronize()
    verify_dt = time.time() - t0
    ok_global = (
        int(timedout_l.item()) == 0
        and bool(torch.all(tickets_l == TOPK).item())
        and bool(torch.all(band_l == float(TOPK)).item())
    )
    res["large_global_slot_tickets"] = {
        "verify_elapsed_s": verify_dt,
        "verify_ok": ok_global,
        "timed_out": bool(int(timedout_l.item()) != 0),
        "tickets_done": int((tickets_l == TOPK).sum().item()),
        "tickets_min": int(tickets_l.min().item()),
    }
    if ok_global:
        t = timed_stateful(
            lambda: k_global_l(tok_l, slot_l, band_l, tickets_l, timedout_l),
            reset_l,
            warmup=2,
            iters=10,
        )
        add_throughput(t, ROWS, TOPK)
        res["large_global_slot_tickets"]["timing"] = t

    # 4c. unordered atomic add control (no ordering, no tickets)
    band_u = torch.zeros((ROWS, BAND_COLS), dtype=torch.float32, device="cuda")
    k_unord = unordered_kernel(ROWS, tiles_l, BLOCK_M, 48)
    band_u.zero_()
    k_unord(tok_l, band_u)
    torch.cuda.synchronize()
    ok_u = bool(torch.all(band_u == float(TOPK)).item())
    t = timed_stateful(
        lambda: k_unord(tok_l, band_u), lambda: band_u.zero_(), warmup=2, iters=10
    )
    add_throughput(t, ROWS, TOPK)
    res["large_unordered_atomic"] = {"verify_ok": ok_u, "timing": t}

    # 4d. slot-phase + T.sync_grid(): deadlock-free by construction
    tok_p, starts_p, total_tiles_p = build_phase_layout(ids)
    tok_p = tok_p.cuda(); starts_p = starts_p.cuda()
    res["phase_layout"] = {
        "total_tiles": int(total_tiles_p),
        "tiles_per_phase": [
            int(starts_p[i + 1] - starts_p[i]) for i in range(TOPK)
        ],
    }
    band_p = torch.zeros((ROWS, BAND_COLS), dtype=torch.float32, device="cuda")
    k_phase = phase_kernel(ROWS, int(total_tiles_p), TOPK, BLOCK_M, 48)
    band_p.zero_()
    k_phase(tok_p, starts_p, band_p)
    torch.cuda.synchronize()
    ok_p = bool(torch.all(band_p == float(TOPK)).item())
    t = timed_stateful(
        lambda: k_phase(tok_p, starts_p, band_p),
        lambda: band_p.zero_(),
        warmup=2,
        iters=10,
    )
    add_throughput(t, ROWS, TOPK)
    res["large_slot_phase_gridsync"] = {
        "verify_ok": ok_p,
        "timing": t,
        "guarantee": "6 phases; T.sync_grid() after each slot phase; expert tiles are slot-major so no cross-CTA wait inside a phase",
    }

    write_json("probe_c.json", res)
    print("PROBE_C_DONE", flush=True)
    for k in (
        "small_cyclic_stored_order",
        "small_cyclic_slot_ascending",
        "small_64rows_8cta_ascending",
        "large_stored_order_tickets",
        "large_slot_ascending_tickets",
        "large_global_slot_tickets",
        "large_unordered_atomic",
        "large_slot_phase_gridsync",
    ):
        print(k, res[k], flush=True)


if __name__ == "__main__":
    main()
