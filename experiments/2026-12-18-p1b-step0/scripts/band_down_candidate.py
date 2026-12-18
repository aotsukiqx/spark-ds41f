# SPDX-License-Identifier: Apache-2.0
# Derived from vLLM vllm/models/deepseek_v4_1/tilelang/moe.py (patch_head
# 27b970e7, Apache-2.0): the grouped down GEMM K loop, TMA/cp.async staging,
# scale handling and blockscaled MMA, with the epilogue replaced by a static
# 8 MiB L2-persisting band accumulated in site slot order across six
# cooperative grid-synced phases.
"""Single-band (128-column) band-accumulating down-epilogue candidate kernel.

Grid: 48 cooperative CTAs x 128 threads, ~74 KiB shared, occupancy 1 CTA/SM.
For one 128-column band:
  - six slot phases; phase k processes the slot-major expert tiles for slot k
    (block_M=64, block_N=128, K=576, 4 full K128 blocks + 64 tail, 3 stages).
  - each route's down result is rounded to BF16 and accumulated into
    Band[token, 0:128] in FP32 in slot order (phase 0 writes, phases 1..4 add,
    phase 5 adds Shared and writes Out BF16).
  - T.sync_grid() between phases orders all CTAs without tickets.
  - T.annotate_l2_hit_ratio({Band: 1.0}) keeps the 8,339,456-byte Band
    persisting across the six phases (TB scale codes are uncoded for the
    candidate: expand_scale_codes(pack_scale_codes()) gives the same uint32
    scale words as the production narrow/wide coded path).
  - optional discard.global.L2 of each finished Band row after phase 5.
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
def band_down_candidate(
    num_experts: int,
    N: int,
    K: int,
    num_slots: int,
    rows: int,
    total_tiles: int,
    max_tiles_per_phase: int,
    block_M: int = 64,
    block_N: int = 128,
    num_stages: int = 3,
    threads: int = 128,
    ctas: int = 48,
    annotate_l2: bool = True,
    use_discard: bool = False,
    debug_write_band: bool = False,
):
    block_K = FP4_TMA_K
    tail = K % block_K
    k_full = K // block_K
    k_blocks = k_full + (tail > 0)
    assert tail == 64 and k_full == 4 and k_blocks == 5
    assert num_stages == 3 and block_M == 64 and block_N == 128 and N == block_N
    assert num_slots >= 1 and threads == 128 and ctas == 48

    sf_words = tilelang.cdiv(K, 4 * SF_BLOCK)
    row_segments = block_K // 16
    a_segments = block_M * row_segments
    a_copies = tilelang.cdiv(a_segments, threads)
    sfa_copies = tilelang.cdiv(block_M, threads)
    sfb_copies = tilelang.cdiv(block_N, threads)
    tail_groups = tail // 16
    bt_copies = tilelang.cdiv(block_N * tail_groups, threads)
    stages = num_stages

    @T.macro
    def tma_weight_tile(B, B_shared, loaded, expert, ko, s):
        tile = expert * k_full + ko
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
        tx,
        ko,
        s,
    ):
        # weights: TMA for full K128 blocks, packed tail cp.async for the 64 tail
        if ko < k_full:
            tma_weight_tile(B, B_shared, loaded, expert, ko, s)
        if tail > 0:
            if ko == k_full:
                for c in T.unroll(bt_copies):
                    e = c * threads + tx
                    if e < block_N * tail_groups:
                        n = e // tail_groups
                        g = e % tail_groups
                        T.ptx_cp_async(
                            T.access_ptr(B_shared[s, n, g * 16], "w", 8),
                            T.access_ptr(BT[expert, n, g * 8], "r", 8),
                            8,
                        )
        # uncoded scale word per row for this K block
        for c in T.unroll(sfb_copies):
            j = c * threads + tx
            if j < block_N:
                T.ptx_cp_async(
                    T.access_ptr(SFB_shared[s, j, 0], "w", 1),
                    T.access_ptr(SFB[expert, j, ko], "r", 1),
                    1,
                )
        # activations (token rows; padding rows zero-filled without reading)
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

    @T.prim_func
    def main(
        A: T.Tensor((rows, K), T.float8_e4m3fn),
        SFA: T.Tensor((rows, sf_words), T.uint32),
        B: T.Tensor((num_experts * k_full, block_N, block_K), T.float4_e2m1fn),
        BT: T.Tensor((num_experts, block_N, tail // 2), T.uint8),
        SFB: T.Tensor((num_experts, block_N, sf_words), T.uint32),
        TileToken: T.Tensor((total_tiles, block_M), T.int32),
        TileExpert: T.Tensor((total_tiles,), T.int32),
        TileStart: T.Tensor((num_slots + 1,), T.int32),
        Shared: T.Tensor((rows, block_N), T.bfloat16),
        Band: T.Tensor((rows, block_N), T.float32),
        Out: T.Tensor((rows, block_N), T.bfloat16),
    ):
        with T.Kernel(ctas, threads=threads) as cta:
            if use_discard:
                T.import_source(DISCARD_HELPER)
            if annotate_l2:
                T.annotate_l2_hit_ratio({Band: 1.0})
            tx = T.get_thread_binding()
            A_shared = T.alloc_shared((stages, block_M, block_K), T.float8_e4m3fn)
            B_shared = T.alloc_shared(
                (stages, block_N, block_K), T.float4_e2m1_unpacked
            )
            SFA_shared = T.alloc_shared((stages, block_M, 1), T.uint32)
            SFB_shared = T.alloc_shared((stages, block_N, 1), T.uint32)
            rows_shared = T.alloc_shared((block_M,), T.int32)
            a_row = T.alloc_local((a_copies,), T.int32)
            sfa_row = T.alloc_local((sfa_copies,), T.int32)
            C_local = T.alloc_fragment((block_M, block_N), T.float32)
            loaded = T.alloc_barrier([threads] * stages)
            tile_counter = T.alloc_var(T.int32)
            tile_counter = 0

            for phase in T.serial(num_slots):
                start = TileStart[phase]
                end = TileStart[phase + 1]
                for wi in T.serial((max_tiles_per_phase + ctas - 1) // ctas):
                    t = start + cta + wi * ctas
                    if t < end:
                        expert = TileExpert[t]
                        if tx < block_M:
                            rows_shared[tx] = TileToken[t, tx]
                        T.sync_threads()
                        for c in T.unroll(a_copies):
                            a_row[c] = rows_shared[
                                T.min((c * threads + tx) // row_segments, block_M - 1)
                            ]
                        for c in T.unroll(sfa_copies):
                            sfa_row[c] = rows_shared[
                                T.min(c * threads + tx, block_M - 1)
                            ]
                        T.clear(C_local)
                        # prologue stages 0,1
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
                                tx,
                                p,
                                p,
                            )
                        # K loop: 5 blocks, 3 stages; loads/waits per stage: 2,2,1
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
                                    tx,
                                    nxt,
                                    nxt % stages,
                                )
                            s = ko % stages
                            local_phase = (ko // stages) % 2
                            base = T.if_then_else(
                                ko % stages == 2, tile_counter % 2, 0
                            )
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
                        # band epilogue: BF16 round each route, FP32 add slot order
                        for i, j in T.Parallel(block_M, block_N):
                            tok = rows_shared[i]
                            if tok >= 0:
                                v = T.cast(T.cast(C_local[i, j], T.bfloat16), T.float32)
                                if phase == 0:
                                    Band[tok, j] = T.float32(0.0) + v
                                elif phase < num_slots - 1:
                                    Band[tok, j] = Band[tok, j] + v
                                else:
                                    Out[tok, j] = T.cast(
                                        Band[tok, j]
                                        + v
                                        + T.cast(Shared[tok, j], T.float32),
                                        T.bfloat16,
                                    )
                                if debug_write_band:
                                    Out[tok, j] = T.cast(Band[tok, j], T.bfloat16)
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
                                                T.address_of(Band[tok, line * 32]),
                                            )
                        tile_counter = tile_counter + 1
                T.sync_grid()

    return main
