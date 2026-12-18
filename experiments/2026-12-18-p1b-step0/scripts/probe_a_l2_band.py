# SPDX-License-Identifier: Apache-2.0
"""(a) 8 MiB static L2-persisting band via T.annotate_l2_hit_ratio.

Band: 16,288 x 128 float32 = 8,339,456 bytes (8 MiB) on a 24 MiB L2 whose
MAX_PERSISTING_L2_CACHE_SIZE is 18,874,368 bytes (18 MiB).
Kernels:
  band_kernel: iters passes of band read (or read+write) with an optional
  48 MiB streaming read (larger than L2, evicts non-persisting band lines)
  after each pass; annotated vs unannotated.
  stream_only_kernel: the stream pass alone, to subtract its cost.
  side-stream run: checks TileLang's generated host wrapper, which passes
  only 3 args to set_access_policy_window (stream defaults to nullptr = the
  legacy default stream), against a kernel launched on a non-default stream.
Reset checks: cuCtxGetLimit before/after, explicit cuCtxResetPersistingL2Cache,
and an ordinary add-one kernel in the same process.
"""

import ctypes
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import torch
import tilelang
import tilelang.language as T

from common import ROWS, time_cuda, write_json

BAND_COLS = 128
BAND_FLOATS = ROWS * BAND_COLS  # 2,084,864 floats = 8,339,456 B
BAND_BYTES = BAND_FLOATS * 4
STREAM_FLOATS = 12 * 1024 * 1024  # 48 MiB
GRID = 48
THREADS = 512
ITERS = 16

CU_LIMIT_PERSISTING_L2_CACHE_SIZE = 0x06


@tilelang.jit
def band_kernel(
    annotate: bool,
    with_stream: bool,
    read_only: bool,
    size: int = BAND_FLOATS,
    stream_size: int = STREAM_FLOATS,
    iters: int = ITERS,
    grid: int = GRID,
    threads: int = THREADS,
):
    @T.prim_func
    def main(
        Band: T.Tensor((size,), T.float32),
        Stream: T.Tensor((stream_size,), T.float32),
        Out: T.Tensor((grid * threads,), T.float32),
    ):
        with T.Kernel(grid, threads=threads) as bx:
            if annotate:
                T.annotate_l2_hit_ratio({Band: 1.0})
            tx = T.get_thread_binding()
            acc = T.alloc_var(T.float32)
            acc = T.float32(0.0)
            idx = bx * threads + tx
            stride = grid * threads
            for it in T.serial(iters):
                for i in T.serial(T.ceildiv(size, stride)):
                    p = i * stride + idx
                    if p < size:
                        v = Band[p]
                        acc = acc + v
                        if not read_only:
                            Band[p] = v + T.float32(1.0)
                if with_stream:
                    for j in T.serial(T.ceildiv(stream_size, stride)):
                        sp = j * stride + idx
                        if sp < stream_size:
                            acc = acc + Stream[sp]
            Out[idx] = acc

    return main


@tilelang.jit
def stream_only_kernel(
    stream_size: int = STREAM_FLOATS,
    iters: int = ITERS,
    grid: int = GRID,
    threads: int = THREADS,
):
    @T.prim_func
    def main(
        Stream: T.Tensor((stream_size,), T.float32),
        Out: T.Tensor((grid * threads,), T.float32),
    ):
        with T.Kernel(grid, threads=threads) as bx:
            tx = T.get_thread_binding()
            acc = T.alloc_var(T.float32)
            acc = T.float32(0.0)
            idx = bx * threads + tx
            stride = grid * threads
            for it in T.serial(iters):
                for j in T.serial(T.ceildiv(stream_size, stride)):
                    sp = j * stride + idx
                    if sp < stream_size:
                        acc = acc + Stream[sp]
            Out[idx] = acc

    return main


@tilelang.jit
def add_one_kernel(n: int, threads: int = 256):
    @T.prim_func
    def main(A: T.Tensor((n,), T.float32), B: T.Tensor((n,), T.float32)):
        with T.Kernel(T.ceildiv(n, threads), threads=threads) as bx:
            tx = T.get_thread_binding()
            i = bx * threads + tx
            if i < n:
                B[i] = A[i] + T.float32(1.0)

    return main


def limit_get(libcuda):
    v = ctypes.c_size_t(0)
    rc = libcuda.cuCtxGetLimit(ctypes.byref(v), CU_LIMIT_PERSISTING_L2_CACHE_SIZE)
    return rc, int(v.value)


def main():
    res = {
        "band_rows": ROWS,
        "band_cols": BAND_COLS,
        "band_bytes": BAND_BYTES,
        "stream_bytes": STREAM_FLOATS * 4,
        "grid": GRID,
        "threads": THREADS,
        "iters": ITERS,
    }
    torch.cuda.init()
    libcuda = ctypes.CDLL("libcuda.so.1")
    # Device attribute MAX_ACCESS_POLICY_WINDOW_SIZE = 109
    v = ctypes.c_int()
    rc_win = libcuda.cuDeviceGetAttribute(ctypes.byref(v), 109, 0)
    res["max_access_policy_window_size"] = {"rc": rc_win, "value": v.value}

    band = torch.zeros(BAND_FLOATS, dtype=torch.float32, device="cuda")
    stream = torch.randn(STREAM_FLOATS, dtype=torch.float32, device="cuda")
    out = torch.empty(GRID * THREADS, dtype=torch.float32, device="cuda")

    k_stream = stream_only_kernel()
    # host source checks
    k_no = band_kernel(False, False, False)
    k_yes = band_kernel(True, False, False)

    def host_check(host):
        return {
            "has_set_window": "__tvm_cuda_stream_set_access_policy_window" in host,
            "set_call_num_args_3": "__tvm_cuda_stream_set_access_policy_window_packed, (TVMFFIAny*) stack_ffi_any, 3,"
            in host,
            "has_reset": "__tvm_cuda_stream_reset_access_policy_window" in host,
            "reset_call_num_args_0": "__tvm_cuda_stream_reset_access_policy_window_packed, (TVMFFIAny*) stack_ffi_any, 0,"
            in host,
        }

    res["host_source"] = {
        "annotated": host_check(k_yes.get_host_source()),
        "unannotated": host_check(k_no.get_host_source()),
    }

    variants = {}
    kernels = {
        "band_only_rw_unannotated": band_kernel(False, False, False),
        "band_only_rw_annotated": band_kernel(True, False, False),
        "band_only_read_unannotated": band_kernel(False, False, True),
        "band_only_read_annotated": band_kernel(True, False, True),
        "band_stream_rw_unannotated": band_kernel(False, True, False),
        "band_stream_rw_annotated": band_kernel(True, True, False),
        "band_stream_read_unannotated": band_kernel(False, True, True),
        "band_stream_read_annotated": band_kernel(True, True, True),
    }

    # stream_only baseline
    t_stream = time_cuda(lambda: k_stream(stream, out), warmup=3, iters=20)
    t_stream["bytes_moved"] = ITERS * STREAM_FLOATS * 4
    t_stream["gbps"] = t_stream["bytes_moved"] / (t_stream["median_us"] * 1e-6) / 1e9
    res["stream_only"] = t_stream

    for name, k in kernels.items():
        torch.cuda.synchronize()
        rc0, lim0 = limit_get(libcuda)
        t = time_cuda(
            lambda k=k: k(band, stream, out) if "stream" in name else k(band, stream, out),
            warmup=3,
            iters=20,
        )
        torch.cuda.synchronize()
        rc1, lim1 = limit_get(libcuda)
        is_stream = "band_stream" in name
        is_read = "_read_" in name
        band_bytes = ITERS * BAND_BYTES * (1 if is_read else 2)
        total_bytes = band_bytes + (t_stream["bytes_moved"] if is_stream else 0)
        t["bytes_moved"] = total_bytes
        t["gbps"] = total_bytes / (t["median_us"] * 1e-6) / 1e9
        if is_stream:
            t["band_estimated_us"] = t["median_us"] - t_stream["median_us"]
            t["band_estimated_gbps"] = band_bytes / (
                t["band_estimated_us"] * 1e-6
            ) / 1e9
        t["limit_before_bytes"] = lim0
        t["limit_after_bytes"] = lim1
        t["limit_rc"] = [rc0, rc1]
        variants[name] = t
    res["timings_default_stream"] = variants

    def speedup(unannot, annot):
        return (
            variants[unannot]["median_us"] / variants[annot]["median_us"],
            variants[unannot]["band_estimated_us"] / variants[annot]["band_estimated_us"]
            if "band_estimated_us" in variants[annot]
            else None,
        )

    res["ratios_unannotated_over_annotated"] = {
        "band_only_rw_total_and_band": speedup(
            "band_only_rw_unannotated", "band_only_rw_annotated"
        ),
        "band_only_read_total_and_band": speedup(
            "band_only_read_unannotated", "band_only_read_annotated"
        ),
        "band_stream_rw_total_and_band": speedup(
            "band_stream_rw_unannotated", "band_stream_rw_annotated"
        ),
        "band_stream_read_total_and_band": speedup(
            "band_stream_read_unannotated", "band_stream_read_annotated"
        ),
    }

    # Same comparison on a non-default stream. Host source passes 3 args to
    # set_access_policy_window, whose stream defaults to nullptr (legacy default
    # stream), while the kernel launches on the torch current stream handle.
    side = torch.cuda.Stream()
    res["timings_side_stream"] = {"side_stream_handle": int(side.cuda_stream)}
    ks_un = band_kernel(False, True, False)
    ks_an = band_kernel(True, True, False)
    with torch.cuda.stream(side):
        for name, k in [
            ("band_stream_rw_unannotated", ks_un),
            ("band_stream_rw_annotated", ks_an),
        ]:
            res["timings_side_stream"][name] = time_cuda(
                lambda k=k: k(band, stream, out), warmup=3, iters=10
            )

    # Reset safety: explicit cuCtxResetPersistingL2Cache and an ordinary kernel.
    torch.cuda.synchronize()
    rc_rst = libcuda.cuCtxResetPersistingL2Cache()
    torch.cuda.synchronize()
    rc_lim, lim_after_reset = limit_get(libcuda)

    n = 1 << 20
    a = torch.randn(n, dtype=torch.float32, device="cuda")
    b = torch.empty_like(a)
    k_add = add_one_kernel(n)
    k_add(a, b)
    torch.cuda.synchronize()
    res["reset_check"] = {
        "cuCtxResetPersistingL2Cache_rc": int(rc_rst),
        "cuCtxGetLimit_rc": int(rc_lim),
        "limit_after_reset_bytes": lim_after_reset,
        "normal_kernel_equal": bool(torch.equal(b, a + 1.0)),
        "normal_kernel_timing": time_cuda(lambda: k_add(a, b), warmup=3, iters=20),
    }
    k_yes(band, stream, out)
    k_no(band, stream, out)
    torch.cuda.synchronize()
    res["reset_check"]["annotated_and_plain_after_reset_ok"] = bool(
        torch.isfinite(out).all()
    )
    rc_rst2 = libcuda.cuCtxResetPersistingL2Cache()
    rc_lim2, lim_end = limit_get(libcuda)
    res["reset_check"]["final_reset_rc"] = int(rc_rst2)
    res["reset_check"]["final_limit_bytes"] = lim_end

    write_json("probe_a.json", res)
    print("PROBE_A_DONE", flush=True)
    print(res["ratios_unannotated_over_annotated"], flush=True)


if __name__ == "__main__":
    main()
