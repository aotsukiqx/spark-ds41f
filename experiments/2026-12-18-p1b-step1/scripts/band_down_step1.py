# SPDX-License-Identifier: Apache-2.0
# Derived from experiments/2026-12-18-p1b-step0/scripts/band_down_candidate.py
# (itself derived from vLLM vllm/models/deepseek_v4_1/tilelang/moe.py
# grouped_fp8_fp4_gemm, patch_head 27b970e7, Apache-2.0).
"""P1b step 1: single-launch band-accumulating down-epilogue candidates.

Two schedules over all 40 128-column bands and the six site slot phases:

  - mode="a1": band outer. One kernel launch; for each band b, six slot phases
    separated by T.sync_grid(), tiles as in step 0. An 8 MiB Band accumulator is
    reused across bands; with annotate_l2 the single launch sets one 8 MiB
    access-policy window on Band for the whole launch.
  - mode="a2": slot phase outer, band inner. Six T.sync_grid() for the whole
    layer; each tile loops all 40 bands before moving on. Band is the full
    40 x 16,288 x 128 float32 (318 MiB) buffer and is not L2-annotated.

Arithmetic is identical to step 0 in both modes: per-route down K loop (4 full
K128 blocks + 64 tail), BF16 round of each route's result, FP32 accumulation
in site slot order 0..5, Shared added last in FP32, one final BF16 round.
"""

import tilelang
import tilelang.language as T
from tilelang.language.builtin import cp_async_barrier_noinc

FP4_TMA_K = 128
SF_BLOCK = 32

DISCARD_HELPER = r"""
__device__ __forceinline__ void p1b_discard_l2_row(float* ptr) {
  asm volatile(
      "{\n\t"
      ".reg .u64 g;\n\t"
      "cvta.to.global.u64 g, %0;\n\t"
      "discard.global.L2 [g], 128;\n\t"
      "}"
      :: "l"(ptr) : "memory");
}
"""


@tilelang.jit(
    pass_configs={
        tilelang.PassConfigKey.TL_DISABLE_WARP_SPECIALIZED: True,
        tilelang.PassConfigKey.TL_DISABLE_THREAD_STORAGE_SYNC: True,
        tilelang.PassConfigKey.TL_DISABLE_SAFE_MEMORY_ACCESS: True,
    },
)
def band_down_step1(
    num_experts: int,
    N: int,
    K: int,
    num_slots: int,
    rows: int,
    total_tiles: int,
    max_tiles_per_phase: int,
    num_bands: int,
    block_M: int = 64,
    block_N: int = 128,
    num_stages: int = 3,
    threads: int = 128,
    ctas: int = 48,
    mode: str = "a1",
    annotate_l2: bool = True,
    annotate_a: bool = False,
    use_discard: bool = False,
    evict_first: bool = False,
    diag_skip_epilogue: bool = False,
    diag_skip_gemm: bool = False,
    epilogue_split: bool = False,
    epilogue_shared: bool = False,
    diag_no_grid_sync: bool = False,
    extra_grid_syncs: int = 0,
    combined_l2: bool = False,
):
    block_K = FP4_TMA_K
    tail = K % block_K
    k_full = K // block_K
    k_blocks = k_full + (tail > 0)
    assert tail == 64 and k_full == 4 and k_blocks == 5
    assert num_stages in (2, 3) and block_M in (64, 128) and block_N == 128
    assert N == block_N * num_bands
    assert num_slots >= 1 and threads in (128, 256, 512)
    if block_M == 128:
        assert threads in (256, 512)
    assert mode in ("a1", "a2")

    sf_words = tilelang.cdiv(K, 4 * SF_BLOCK)
    row_segments = block_K // 16
    a_segments = block_M * row_segments
    a_copies = tilelang.cdiv(a_segments, threads)
    sfa_copies = tilelang.cdiv(block_M, threads)
    sfb_copies = tilelang.cdiv(block_N, threads)
    tail_groups = tail // 16
    bt_copies = tilelang.cdiv(block_N * tail_groups, threads)
    stages = num_stages
    max_wi = (max_tiles_per_phase + ctas - 1) // ctas
    epi_lanes = block_N // 4
    epi_rows_per_iter = threads // epi_lanes
    assert threads % epi_lanes == 0 and block_M % epi_rows_per_iter == 0
    epi_iters = block_M // epi_rows_per_iter

    @T.macro
    def tma_weight_tile(B, B_shared, loaded, expert, band, ko, s):
        tile = (expert * num_bands + band) * k_full + ko
        if evict_first:
            T.tma_copy(
                B[tile : tile + 1, 0:block_N, 0:block_K],
                B_shared[s : s + 1, :, :],
                barrier=loaded[s],
                eviction_policy="evict_first",
            )
        else:
            T.tma_copy(
                B[tile : tile + 1, 0:block_N, 0:block_K],
                B_shared[s : s + 1, :, :],
                barrier=loaded[s],
            )

    @T.macro
    def load_k_tile(
        A,
        SFA,
        B,
        BT,
        SFB,
        A_shared,
        B_shared,
        SFA_shared,
        SFB_shared,
        a_row,
        sfa_row,
        loaded,
        expert,
        band,
        tx,
        ko,
        s,
    ):
        if ko < k_full:
            tma_weight_tile(B, B_shared, loaded, expert, band, ko, s)
        if tail > 0:
            if ko == k_full:
                for c in T.unroll(bt_copies):
                    e = c * threads + tx
                    if e < block_N * tail_groups:
                        n = e // tail_groups
                        g = e % tail_groups
                        T.ptx_cp_async(
                            T.access_ptr(B_shared[s, n, g * 16], "w", 8),
                            T.access_ptr(
                                BT[expert * num_bands + band, n, g * 8], "r", 8
                            ),
                            8,
                        )
        for c in T.unroll(sfb_copies):
            j = c * threads + tx
            if j < block_N:
                T.ptx_cp_async(
                    T.access_ptr(SFB_shared[s, j, 0], "w", 1),
                    T.access_ptr(
                        SFB[expert * num_bands + band, j, ko], "r", 1
                    ),
                    1,
                )
        columns = T.if_then_else(ko < k_full, row_segments, tail_groups)
        for c in T.unroll(a_copies):
            e = c * threads + tx
            if e < a_segments and e % row_segments < columns:
                T.ptx_cp_async(
                    T.access_ptr(
                        A_shared[s, e // row_segments, e % row_segments * 16],
                        "w",
                        16,
                    ),
                    T.access_ptr(
                        A[T.max(a_row[c], 0), ko * block_K + e % row_segments * 16],
                        "r",
                        16,
                    ),
                    16,
                    a_row[c] >= 0,
                )
        for c in T.unroll(sfa_copies):
            i = c * threads + tx
            if i < block_M:
                T.ptx_cp_async(
                    T.access_ptr(SFA_shared[s, i, 0], "w", 1),
                    T.access_ptr(SFA[T.max(sfa_row[c], 0), ko], "r", 1),
                    1,
                    sfa_row[c] >= 0,
                )
        cp_async_barrier_noinc(loaded[s])

    @T.macro
    def run_tile_gemm(
        A,
        SFA,
        B,
        BT,
        SFB,
        A_shared,
        B_shared,
        SFA_shared,
        SFB_shared,
        a_row,
        sfa_row,
        loaded,
        C_local,
        expert,
        band,
        tx,
        tile_counter,
    ):
        T.clear(C_local)
        for p in T.unroll(stages - 1):
            load_k_tile(
                A,
                SFA,
                B,
                BT,
                SFB,
                A_shared,
                B_shared,
                SFA_shared,
                SFB_shared,
                a_row,
                sfa_row,
                loaded,
                expert,
                band,
                tx,
                p,
                p,
            )
        for ko in T.unroll(k_blocks):
            T.sync_threads()
            nxt = ko + stages - 1
            if nxt < k_blocks:
                load_k_tile(
                    A,
                    SFA,
                    B,
                    BT,
                    SFB,
                    A_shared,
                    B_shared,
                    SFA_shared,
                    SFB_shared,
                    a_row,
                    sfa_row,
                    loaded,
                    expert,
                    band,
                    tx,
                    nxt,
                    nxt % stages,
                )
            s = ko % stages
            local_phase = (ko // stages) % 2
            waits = (k_blocks - 1 - (ko % stages)) // stages + 1
            base = T.if_then_else(waits % 2 == 1, tile_counter % 2, 0)
            T.barrier_wait(loaded[s], (local_phase + base) % 2)
            if ko < k_full:
                T.mma_gemm_blockscaled(
                    A_shared[s, :, :],
                    B_shared[s, :, :],
                    C_local,
                    SFA_shared[s, :, :],
                    SFB_shared[s, :, :],
                    transpose_B=True,
                    k_start=0,
                    sf_a_granularity_k=SF_BLOCK,
                    sf_b_granularity_k=SF_BLOCK,
                )
            if ko == k_full:
                T.mma_gemm_blockscaled(
                    A_shared[s, :, 0:tail],
                    B_shared[s, :, 0:tail],
                    C_local,
                    SFA_shared[s, :, :],
                    SFB_shared[s, :, :],
                    transpose_B=True,
                    k_start=0,
                    sf_a_granularity_k=SF_BLOCK,
                    sf_b_granularity_k=SF_BLOCK,
                )
        T.sync_threads()

    @T.macro
    def epilogue_band(
        Band,
        Shared,
        Out,
        C_local,
        rows_shared,
        band,
        phase,
        num_slots,
        block_M,
        block_N,
    ):
        for i, j in T.Parallel(block_M, block_N):
            tok = rows_shared[i]
            if tok >= 0:
                v = T.cast(T.cast(C_local[i, j], T.bfloat16), T.float32)
                if phase == 0:
                    Band[tok, j] = T.float32(0.0) + v
                elif phase < num_slots - 1:
                    Band[tok, j] = Band[tok, j] + v
                else:
                    Out[tok, band * block_N + j] = T.cast(
                        Band[tok, j]
                        + v
                        + T.cast(Shared[tok, band * block_N + j], T.float32),
                        T.bfloat16,
                    )

    @T.macro
    def epilogue_band_full(
        Band,
        Shared,
        Out,
        C_local,
        Bfrag,
        Sfrag,
        rows_shared,
        band,
        phase,
        num_slots,
        block_M,
        block_N,
    ):
        if phase == 0:
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    v = T.cast(T.cast(C_local[i, j], T.bfloat16), T.float32)
                    Band[band, tok, j] = T.float32(0.0) + v
        elif phase < num_slots - 1:
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    Bfrag[i, j] = Band[band, tok, j]
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    v = T.cast(T.cast(C_local[i, j], T.bfloat16), T.float32)
                    Bfrag[i, j] = Bfrag[i, j] + v
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    Band[band, tok, j] = Bfrag[i, j]
        else:
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    Bfrag[i, j] = Band[band, tok, j]
                    Sfrag[i, j] = Shared[tok, band * block_N + j]
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    v = T.cast(T.cast(C_local[i, j], T.bfloat16), T.float32)
                    Bfrag[i, j] = Bfrag[i, j] + v + T.cast(Sfrag[i, j], T.float32)
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    Out[tok, band * block_N + j] = T.cast(Bfrag[i, j], T.bfloat16)

    @T.macro
    def epilogue_band_split(
        Band,
        Shared,
        Out,
        C_local,
        Bfrag,
        Sfrag,
        rows_shared,
        band,
        phase,
        num_slots,
        block_M,
        block_N,
    ):
        if phase == 0:
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    v = T.cast(T.cast(C_local[i, j], T.bfloat16), T.float32)
                    Band[tok, j] = T.float32(0.0) + v
        elif phase < num_slots - 1:
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    Bfrag[i, j] = Band[tok, j]
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    v = T.cast(T.cast(C_local[i, j], T.bfloat16), T.float32)
                    Bfrag[i, j] = Bfrag[i, j] + v
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    Band[tok, j] = Bfrag[i, j]
        else:
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    Bfrag[i, j] = Band[tok, j]
                    Sfrag[i, j] = Shared[tok, band * block_N + j]
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    v = T.cast(T.cast(C_local[i, j], T.bfloat16), T.float32)
                    Bfrag[i, j] = Bfrag[i, j] + v + T.cast(Sfrag[i, j], T.float32)
            for i, j in T.Parallel(block_M, block_N):
                tok = rows_shared[i]
                if tok >= 0:
                    Out[tok, band * block_N + j] = T.cast(Bfrag[i, j], T.bfloat16)

    @T.macro
    def epilogue_band_shared(
        Band,
        Shared,
        Out,
        C_local,
        C_shared,
        L,
        S,
        rows_shared,
        tx,
        band,
        phase,
        num_slots,
        block_M,
        block_N,
    ):
        T.sync_threads()
        for i, j in T.Parallel(block_M, block_N):
            C_shared[i, j] = T.cast(C_local[i, j], T.bfloat16)
        T.sync_threads()
        lane = tx % epi_lanes
        rbase = tx // epi_lanes
        if phase == 0:
            for r in T.unroll(epi_iters):
                row = r * epi_rows_per_iter + rbase
                tok = rows_shared[row]
                if tok >= 0:
                    for v in T.vectorized(4):
                        col = lane * 4 + v
                        Band[tok, col] = T.float32(0.0) + T.cast(
                            C_shared[row, col], T.float32
                        )
            T.sync_threads()
        elif phase < num_slots - 1:
            for r in T.unroll(epi_iters):
                row = r * epi_rows_per_iter + rbase
                tok = rows_shared[row]
                if tok >= 0:
                    for v in T.vectorized(4):
                        L[r * 4 + v] = Band[tok, lane * 4 + v]
            for r in T.unroll(epi_iters):
                row = r * epi_rows_per_iter + rbase
                tok = rows_shared[row]
                if tok >= 0:
                    for v in T.vectorized(4):
                        col = lane * 4 + v
                        L[r * 4 + v] = L[r * 4 + v] + T.cast(
                            C_shared[row, col], T.float32
                        )
            for r in T.unroll(epi_iters):
                row = r * epi_rows_per_iter + rbase
                tok = rows_shared[row]
                if tok >= 0:
                    for v in T.vectorized(4):
                        Band[tok, lane * 4 + v] = L[r * 4 + v]
            T.sync_threads()
        else:
            for r in T.unroll(epi_iters):
                row = r * epi_rows_per_iter + rbase
                tok = rows_shared[row]
                if tok >= 0:
                    for v in T.vectorized(4):
                        L[r * 4 + v] = Band[tok, lane * 4 + v]
                        S[r * 4 + v] = Shared[
                            tok, band * block_N + lane * 4 + v
                        ]
            for r in T.unroll(epi_iters):
                row = r * epi_rows_per_iter + rbase
                tok = rows_shared[row]
                if tok >= 0:
                    for v in T.vectorized(4):
                        L[r * 4 + v] = L[r * 4 + v] + T.cast(
                            C_shared[row, lane * 4 + v], T.float32
                        )
            for r in T.unroll(epi_iters):
                row = r * epi_rows_per_iter + rbase
                tok = rows_shared[row]
                if tok >= 0:
                    for v in T.vectorized(4):
                        L[r * 4 + v] = L[r * 4 + v] + T.cast(
                            S[r * 4 + v], T.float32
                        )
            for r in T.unroll(epi_iters):
                row = r * epi_rows_per_iter + rbase
                tok = rows_shared[row]
                if tok >= 0:
                    for v in T.vectorized(4):
                        Out[
                            tok, band * block_N + lane * 4 + v
                        ] = T.cast(L[r * 4 + v], T.bfloat16)
            T.sync_threads()

    if mode == "a1":

        @T.prim_func
        def main(
            A: T.Tensor((rows, K), T.float8_e4m3fn),
            SFA: T.Tensor((rows, sf_words), T.uint32),
            B: T.Tensor(
                (num_experts * num_bands * k_full, block_N, block_K),
                T.float4_e2m1fn,
            ),
            BT: T.Tensor(
                (num_experts * num_bands, block_N, tail // 2), T.uint8
            ),
            SFB: T.Tensor(
                (num_experts * num_bands, block_N, sf_words), T.uint32
            ),
            TileToken: T.Tensor((total_tiles, block_M), T.int32),
            TileExpert: T.Tensor((total_tiles,), T.int32),
            TileStart: T.Tensor((num_slots + 1,), T.int32),
            Shared: T.Tensor((rows, N), T.bfloat16),
            Band: T.Tensor((rows, block_N), T.float32),
            Out: T.Tensor((rows, N), T.bfloat16),
            Policy: T.Tensor((rows, K + 4 * block_N), T.uint8),
        ):
            with T.Kernel(ctas, threads=threads) as cta:
                if use_discard:
                    T.import_source(DISCARD_HELPER)
                if annotate_l2:
                    T.annotate_l2_hit_ratio({Band: 1.0})
                if annotate_a:
                    T.annotate_l2_hit_ratio({A: 1.0})
                if combined_l2:
                    T.annotate_l2_hit_ratio({Policy: 1.0})
                tx = T.get_thread_binding()
                A_shared = T.alloc_shared(
                    (stages, block_M, block_K), T.float8_e4m3fn
                )
                B_shared = T.alloc_shared(
                    (stages, block_N, block_K), T.float4_e2m1_unpacked
                )
                SFA_shared = T.alloc_shared((stages, block_M, 1), T.uint32)
                SFB_shared = T.alloc_shared((stages, block_N, 1), T.uint32)
                rows_shared = T.alloc_shared((block_M,), T.int32)
                a_row = T.alloc_local((a_copies,), T.int32)
                sfa_row = T.alloc_local((sfa_copies,), T.int32)
                C_local = T.alloc_fragment((block_M, block_N), T.float32)
                Bfrag = T.alloc_fragment((block_M, block_N), T.float32)
                Sfrag = T.alloc_fragment((block_M, block_N), T.bfloat16)
                C_shared = (
                    T.alloc_shared((block_M, block_N), T.bfloat16)
                    if epilogue_shared
                    else None
                )
                L_epi = T.alloc_local((epi_iters * 4,), T.float32)
                S_epi = T.alloc_local((epi_iters * 4,), T.bfloat16)
                loaded = T.alloc_barrier([threads] * stages)
                tile_counter = T.alloc_var(T.int32)
                tile_counter = 0

                for band in T.serial(num_bands):
                    for phase in T.serial(num_slots):
                        start = TileStart[phase]
                        end = TileStart[phase + 1]
                        for wi in T.serial(max_wi):
                            t = start + cta + wi * ctas
                            if t < end:
                                expert = TileExpert[t]
                                if tx < block_M:
                                    rows_shared[tx] = TileToken[t, tx]
                                T.sync_threads()
                                for c in T.unroll(a_copies):
                                    a_row[c] = rows_shared[
                                        T.min(
                                            (c * threads + tx) // row_segments,
                                            block_M - 1,
                                        )
                                    ]
                                for c in T.unroll(sfa_copies):
                                    sfa_row[c] = rows_shared[
                                        T.min(c * threads + tx, block_M - 1)
                                    ]
                                if diag_skip_gemm:
                                    T.clear(C_local)
                                else:
                                    run_tile_gemm(
                                        A,
                                        SFA,
                                        B,
                                        BT,
                                        SFB,
                                        A_shared,
                                        B_shared,
                                        SFA_shared,
                                        SFB_shared,
                                        a_row,
                                        sfa_row,
                                        loaded,
                                        C_local,
                                        expert,
                                        band,
                                        tx,
                                        tile_counter,
                                    )
                                if not diag_skip_epilogue:
                                    if epilogue_shared:
                                        epilogue_band_shared(
                                            Band,
                                            Shared,
                                            Out,
                                            C_local,
                                            C_shared,
                                            L_epi,
                                            S_epi,
                                            rows_shared,
                                            tx,
                                            band,
                                            phase,
                                            num_slots,
                                            block_M,
                                            block_N,
                                        )
                                    elif epilogue_split:
                                        epilogue_band_split(
                                            Band,
                                            Shared,
                                            Out,
                                            C_local,
                                            Bfrag,
                                            Sfrag,
                                            rows_shared,
                                            band,
                                            phase,
                                            num_slots,
                                            block_M,
                                            block_N,
                                        )
                                    else:
                                        epilogue_band(
                                            Band,
                                            Shared,
                                            Out,
                                            C_local,
                                            rows_shared,
                                            band,
                                            phase,
                                            num_slots,
                                            block_M,
                                            block_N,
                                        )
                                    T.sync_threads()
                                    if use_discard:
                                        if phase == num_slots - 1:
                                            if tx < block_M:
                                                tok = rows_shared[tx]
                                                if tok >= 0:
                                                    for line in T.unroll(4):
                                                        T.call_extern(
                                                            "handle",
                                                            "p1b_discard_l2_row",
                                                            T.address_of(
                                                                Band[tok, line * 32]
                                                            ),
                                                        )
                                else:
                                    # diagnostic: consume C_local so the GEMM is not dead
                                    for i, j in T.Parallel(block_M, block_N):
                                        if i == 0:
                                            Out[rows_shared[0], band * block_N + j] = T.cast(
                                                C_local[i, j], T.bfloat16
                                            )
                                    T.sync_threads()
                                tile_counter = tile_counter + 1
                        if not diag_no_grid_sync:
                            T.sync_grid()
                            if extra_grid_syncs > 0:
                                for _es in T.serial(extra_grid_syncs):
                                    T.sync_grid()

        return main

    else:

        @T.prim_func
        def main(
            A: T.Tensor((rows, K), T.float8_e4m3fn),
            SFA: T.Tensor((rows, sf_words), T.uint32),
            B: T.Tensor(
                (num_experts * num_bands * k_full, block_N, block_K),
                T.float4_e2m1fn,
            ),
            BT: T.Tensor(
                (num_experts * num_bands, block_N, tail // 2), T.uint8
            ),
            SFB: T.Tensor(
                (num_experts * num_bands, block_N, sf_words), T.uint32
            ),
            TileToken: T.Tensor((total_tiles, block_M), T.int32),
            TileExpert: T.Tensor((total_tiles,), T.int32),
            TileStart: T.Tensor((num_slots + 1,), T.int32),
            Shared: T.Tensor((rows, N), T.bfloat16),
            Band: T.Tensor((num_bands, rows, block_N), T.float32),
            Out: T.Tensor((rows, N), T.bfloat16),
            Policy: T.Tensor((rows, K + 4 * block_N), T.uint8),
        ):
            with T.Kernel(ctas, threads=threads) as cta:
                if use_discard:
                    T.import_source(DISCARD_HELPER)
                if annotate_l2:
                    raise RuntimeError("a2 must not annotate L2")
                tx = T.get_thread_binding()
                A_shared = T.alloc_shared(
                    (stages, block_M, block_K), T.float8_e4m3fn
                )
                B_shared = T.alloc_shared(
                    (stages, block_N, block_K), T.float4_e2m1_unpacked
                )
                SFA_shared = T.alloc_shared((stages, block_M, 1), T.uint32)
                SFB_shared = T.alloc_shared((stages, block_N, 1), T.uint32)
                rows_shared = T.alloc_shared((block_M,), T.int32)
                a_row = T.alloc_local((a_copies,), T.int32)
                sfa_row = T.alloc_local((sfa_copies,), T.int32)
                C_local = T.alloc_fragment((block_M, block_N), T.float32)
                Bfrag = T.alloc_fragment((block_M, block_N), T.float32)
                Sfrag = T.alloc_fragment((block_M, block_N), T.bfloat16)
                C_shared = (
                    T.alloc_shared((block_M, block_N), T.bfloat16)
                    if epilogue_shared
                    else None
                )
                L_epi = T.alloc_local((epi_iters * 4,), T.float32)
                S_epi = T.alloc_local((epi_iters * 4,), T.bfloat16)
                loaded = T.alloc_barrier([threads] * stages)
                tile_counter = T.alloc_var(T.int32)
                tile_counter = 0

                for phase in T.serial(num_slots):
                    start = TileStart[phase]
                    end = TileStart[phase + 1]
                    for wi in T.serial(max_wi):
                        t = start + cta + wi * ctas
                        if t < end:
                            expert = TileExpert[t]
                            if tx < block_M:
                                rows_shared[tx] = TileToken[t, tx]
                            T.sync_threads()
                            for c in T.unroll(a_copies):
                                a_row[c] = rows_shared[
                                    T.min(
                                        (c * threads + tx) // row_segments,
                                        block_M - 1,
                                    )
                                ]
                            for c in T.unroll(sfa_copies):
                                sfa_row[c] = rows_shared[
                                    T.min(c * threads + tx, block_M - 1)
                                ]
                            for band in T.serial(num_bands):
                                if diag_skip_gemm:
                                    T.clear(C_local)
                                else:
                                    run_tile_gemm(
                                        A,
                                        SFA,
                                        B,
                                        BT,
                                        SFB,
                                        A_shared,
                                        B_shared,
                                        SFA_shared,
                                        SFB_shared,
                                        a_row,
                                        sfa_row,
                                        loaded,
                                        C_local,
                                        expert,
                                        band,
                                        tx,
                                        tile_counter,
                                    )
                                if not diag_skip_epilogue:
                                    epilogue_band_full(
                                        Band,
                                        Shared,
                                        Out,
                                        C_local,
                                        Bfrag,
                                        Sfrag,
                                        rows_shared,
                                        band,
                                        phase,
                                        num_slots,
                                        block_M,
                                        block_N,
                                    )
                                    T.sync_threads()
                                    if use_discard:
                                        if phase == num_slots - 1:
                                            if tx < block_M:
                                                tok = rows_shared[tx]
                                                if tok >= 0:
                                                    for line in T.unroll(4):
                                                        T.call_extern(
                                                            "handle",
                                                            "p1b_discard_l2_row",
                                                            T.address_of(
                                                                Band[
                                                                    band,
                                                                    tok,
                                                                    line * 32,
                                                                ]
                                                            ),
                                                        )
                                else:
                                    for i, j in T.Parallel(block_M, block_N):
                                        if i == 0:
                                            Out[rows_shared[0], band * block_N + j] = T.cast(
                                                C_local[i, j], T.bfloat16
                                            )
                                    T.sync_threads()
                                tile_counter = tile_counter + 1
                    if not diag_no_grid_sync:
                        T.sync_grid()
                        if extra_grid_syncs > 0:
                            for _es in T.serial(extra_grid_syncs):
                                T.sync_grid()

        return main
