# SPDX-License-Identifier: Apache-2.0
"""B2: direct per-T.sync_grid() cost on 48 cooperative CTAs.

Compares a kernel with 100 vs 1100 grid syncs (no memory traffic) and reports
the marginal microseconds per sync.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import torch
import tilelang
import tilelang.language as T

from common import write_json


@tilelang.jit(
    pass_configs={
        tilelang.PassConfigKey.TL_DISABLE_WARP_SPECIALIZED: True,
        tilelang.PassConfigKey.TL_DISABLE_THREAD_STORAGE_SYNC: True,
        tilelang.PassConfigKey.TL_DISABLE_SAFE_MEMORY_ACCESS: True,
    }
)
def sync_kernel(ctas: int, n_sync: int, threads: int = 128):
    @T.prim_func
    def main(Out: T.Tensor((ctas,), T.int32)):
        with T.Kernel(ctas, threads=threads) as bx:
            tx = T.get_thread_binding()
            for _i in T.serial(n_sync):
                T.sync_grid()
            if tx == 0:
                Out[bx] = n_sync

    return main


def time_fn(fn, warmup=5, iters=30):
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
    return np.array(ts)


def main():
    ctas = 48
    out = torch.zeros((ctas,), dtype=torch.int32, device="cuda")
    results = {}
    for n in (100, 1100):
        k = sync_kernel(ctas, n)
        t = time_fn(lambda: k(out))
        torch.cuda.synchronize()
        assert int(out.min().item()) == n and int(out.max().item()) == n
        results[f"n_{n}"] = {
            "median_us": float(np.median(t)),
            "mean_us": float(t.mean()),
            "min_us": float(t.min()),
            "max_us": float(t.max()),
            "raw_us": t.tolist(),
        }
        print("n_sync", n, "median_us", float(np.median(t)), flush=True)
    per_sync = (results["n_1100"]["median_us"] - results["n_100"]["median_us"]) / 1000.0
    results["per_sync_us"] = float(per_sync)
    results["per_layer_240_sync_us"] = float(per_sync * 240)
    results["note"] = "48 CTAs x 128 threads; 100 vs 1100 T.sync_grid() calls, no memory traffic"
    print("per_sync_us", per_sync, "x240", per_sync * 240, flush=True)
    write_json("step1_diag_grid_sync_cost.json", results)


if __name__ == "__main__":
    main()
