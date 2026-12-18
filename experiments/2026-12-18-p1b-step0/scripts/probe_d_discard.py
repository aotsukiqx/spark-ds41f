# SPDX-License-Identifier: Apache-2.0
"""(d) T.import_source PTX: discard.global.L2 and system-scope release/acquire.

Compiles inline PTX helpers via T.import_source and calls them with
T.call_extern:
  - p1b_discard_l2(void*)       -> discard.global.L2 [ptr], 128
  - p1b_fence_sys()             -> fence.acq_rel.sys
  - p1b_st_release_sys(u32*,v)  -> st.release.sys.global.u32
  - p1b_ld_acquire_sys(u32*)    -> ld.acquire.sys.global.u32

Measures an 8 MiB band read while warm (L2 resident) vs after discarding
every 128 B line, and checks a two-CTA publish/consume handshake over the
system-scope instructions.  Values are checked unchanged by discard.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import torch
import tilelang
import tilelang.language as T

from common import ROWS, write_json

BAND_COLS = 128
BAND_FLOATS = ROWS * BAND_COLS  # 8 MiB
GRID = 48
THREADS = 512

PTX_HELPERS = r"""
__device__ __forceinline__ void p1b_discard_l2(float* ptr) {
  asm volatile(
      "{\n\t"
      ".reg .u64 g;\n\t"
      "cvta.to.global.u64 g, %0;\n\t"
      "discard.global.L2 [g], 128;\n\t"
      "}"
      :: "l"(ptr) : "memory");
}

__device__ __forceinline__ void p1b_fence_sys() {
  asm volatile("fence.acq_rel.sys;" ::: "memory");
}

__device__ __forceinline__ void p1b_st_release_sys(int* ptr, unsigned int v) {
  asm volatile("st.release.sys.global.u32 [%0], %1;"
               :: "l"(ptr), "r"(v) : "memory");
}

__device__ __forceinline__ unsigned int p1b_ld_acquire_sys(const int* ptr) {
  unsigned int v;
  asm volatile("ld.acquire.sys.global.u32 %0, [%1];"
               : "=r"(v) : "l"(ptr) : "memory");
  return v;
}

__device__ __forceinline__ void p1b_sys_publish(int* flag, int* data, int value) {
  *data = value;
  asm volatile("fence.acq_rel.sys;" ::: "memory");
  unsigned int one = 1u;
  asm volatile("st.release.sys.global.u32 [%0], %1;"
               :: "l"(flag), "r"(one) : "memory");
}

__device__ __forceinline__ int p1b_sys_wait_read(const int* flag, const int* data) {
  unsigned int v = 0u;
  for (int i = 0; i < 100000000; ++i) {
    asm volatile("ld.acquire.sys.global.u32 %0, [%1];"
                 : "=r"(v) : "l"(flag) : "memory");
    if (v == 1u) break;
  }
  if (v != 1u) return -1;
  return *data;
}
"""


@tilelang.jit
def read_band_kernel(size: int = BAND_FLOATS, grid: int = GRID, threads: int = THREADS):
    @T.prim_func
    def main(Band: T.Tensor((size,), T.float32), Out: T.Tensor((grid * threads,), T.float32)):
        with T.Kernel(grid, threads=threads) as bx:
            tx = T.get_thread_binding()
            acc = T.alloc_var(T.float32)
            acc = T.float32(0.0)
            idx = bx * threads + tx
            stride = grid * threads
            for i in T.serial(T.ceildiv(size, stride)):
                p = i * stride + idx
                if p < size:
                    acc = acc + Band[p]
            Out[idx] = acc

    return main


@tilelang.jit
def discard_band_kernel(size: int = BAND_FLOATS, grid: int = GRID, threads: int = THREADS):
    @T.prim_func
    def main(Band: T.Tensor((size,), T.float32)):
        with T.Kernel(grid, threads=threads) as bx:
            T.import_source(PTX_HELPERS)
            tx = T.get_thread_binding()
            idx = bx * threads + tx
            stride = grid * threads
            lines = size // 32  # 128 B = 32 float32
            for i in T.serial(T.ceildiv(lines, stride)):
                line = i * stride + idx
                if line < lines:
                    T.call_extern("handle", "p1b_discard_l2", T.address_of(Band[line * 32]))

    return main


@tilelang.jit
def sys_handshake_kernel(threads: int = 32):
    @T.prim_func
    def main(
        Flag: T.Tensor((1,), T.int32),
        Data: T.Tensor((1,), T.int32),
        Out: T.Tensor((2,), T.int32),
    ):
        with T.Kernel(2, threads=threads) as bx:
            T.import_source(PTX_HELPERS)
            tx = T.get_thread_binding()
            if tx == 0:
                if bx == 0:
                    T.call_extern(
                        "handle",
                        "p1b_sys_publish",
                        T.address_of(Flag[0]),
                        T.address_of(Data[0]),
                        0x12345678,
                    )
                else:
                    v = T.call_extern(
                        "int32",
                        "p1b_sys_wait_read",
                        T.address_of(Flag[0]),
                        T.address_of(Data[0]),
                    )
                    Out[1] = v
                    Out[0] = Flag[0]

    return main


def timed_single(fn, ev0, ev1):
    ev0.record()
    fn()
    ev1.record()
    torch.cuda.synchronize()
    return ev0.elapsed_time(ev1) * 1000.0


def main():
    res = {
        "band_bytes": BAND_FLOATS * 4,
        "grid": GRID,
        "threads": THREADS,
        "line_bytes": 128,
        "lines": BAND_FLOATS // 32,
    }
    torch.cuda.init()
    band = torch.randn(BAND_FLOATS, dtype=torch.float32, device="cuda")
    band_ref = band.clone()
    out = torch.empty(GRID * THREADS, dtype=torch.float32, device="cuda")

    k_read = read_band_kernel()
    k_discard = discard_band_kernel()
    k_sys = sys_handshake_kernel()

    # Compile-only evidence: source has the helpers.
    src_d = k_discard.get_kernel_source()
    res["device_source_excerpt"] = [l for l in src_d.splitlines() if "discard.global.L2" in l or "p1b_discard_l2" in l][:8]
    try:
        ptx_path = "/work/out/probe_d.ptx"
        k_discard.export_ptx(ptx_path)
        with open(ptx_path) as f:
            ptx = f.read()
        res["ptx_export"] = {
            "path": ptx_path,
            "has_discard": "discard.global.L2" in ptx,
            "has_fence_sys": "fence.acq_rel.sys" in ptx,
            "has_st_release_sys": "st.release.sys" in ptx,
            "has_ld_acquire_sys": "ld.acquire.sys" in ptx,
        }
    except Exception as e:  # noqa: BLE001
        res["ptx_export"] = {"error": repr(e)[:500]}
    try:
        ptx_sys_path = "/work/out/probe_d_sys.ptx"
        k_sys.export_ptx(ptx_sys_path)
        with open(ptx_sys_path) as f:
            ptx_sys = f.read()
        res["ptx_export_sys"] = {
            "has_fence_sys": "fence.acq_rel.sys" in ptx_sys,
            "has_st_release_sys": "st.release.sys" in ptx_sys,
            "has_ld_acquire_sys": "ld.acquire.sys" in ptx_sys,
        }
    except Exception as e:  # noqa: BLE001
        res["ptx_export_sys"] = {"error": repr(e)[:500]}

    # Warm/cold band read timing.
    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    k_read(band, out)
    torch.cuda.synchronize()
    warm, cold = [], []
    for _ in range(12):
        # warm the band, then time a warm read
        k_read(band, out)
        torch.cuda.synchronize()
        warm.append(timed_single(lambda: k_read(band, out), ev0, ev1))
        # discard every line, time the first read after discard
        k_discard(band)
        torch.cuda.synchronize()
        cold.append(timed_single(lambda: k_read(band, out), ev0, ev1))

    import numpy as np

    warm_a, cold_a = np.array(warm), np.array(cold)
    res["read_timing_us"] = {
        "warm_median": float(np.median(warm_a)),
        "warm_mean": float(warm_a.mean()),
        "cold_median": float(np.median(cold_a)),
        "cold_mean": float(cold_a.mean()),
        "cold_over_warm": float(np.median(cold_a) / np.median(warm_a)),
        "warm_gbps": BAND_FLOATS * 4 / (np.median(warm_a) * 1e-6) / 1e9,
        "cold_gbps": BAND_FLOATS * 4 / (np.median(cold_a) * 1e-6) / 1e9,
    }
    res["discard_preserves_values"] = bool(torch.equal(band, band_ref))
    # A second discard + read resolves the same values too.
    k_discard(band)
    k_read(band, out)
    torch.cuda.synchronize()
    res["post_discard_finite"] = bool(torch.isfinite(out).all())

    # System-scope release/acquire handshake.
    flag = torch.zeros(1, dtype=torch.int32, device="cuda")
    data = torch.zeros(1, dtype=torch.int32, device="cuda")
    sys_out = torch.full((2,), -7, dtype=torch.int32, device="cuda")
    k_sys(flag, data, sys_out)
    torch.cuda.synchronize()
    res["sys_handshake"] = {
        "flag": int(flag.item()),
        "data": int(data.item()),
        "out": sys_out.cpu().tolist(),
        "ok": bool(int(flag.item()) == 1 and sys_out.cpu().tolist() == [1, 0x12345678]),
    }
    sys_src = k_sys.get_kernel_source()
    res["sys_source_has_helpers"] = [
        l for l in sys_src.splitlines() if "p1b_sys_publish" in l or "p1b_sys_wait_read" in l
    ][:8]

    write_json("probe_d.json", res)
    print("PROBE_D_DONE", flush=True)
    print(res["read_timing_us"], res["sys_handshake"], flush=True)


if __name__ == "__main__":
    main()
