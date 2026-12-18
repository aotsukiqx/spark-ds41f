# SPDX-License-Identifier: Apache-2.0
"""(b) Cooperative launch of 48/46 CTA x 512 threads with T.sync_grid().

An LD_PRELOAD interposer logs every cudaLaunchCooperativeKernel call with
grid/block/sharedMem and cudaOccupancyMaxActiveBlocksPerMultiprocessor on the
actual TileLang kernel function.  Two shared-memory tiers are tested: minimal
(no shared allocation) and ~74 KiB (the down-GEMM pipeline's footprint), which
limits occupancy to 1 CTA/SM and therefore 48 CTAs across GB10's 48 SMs.
"""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))

import torch
import tilelang
import tilelang.language as T

from common import gpu_attrs, time_cuda, write_json

THREADS = 512
SMEM_FLOATS = 18500  # 74,000 bytes, ~the grouped down GEMM's shared footprint


@tilelang.jit
def coop_kernel(ctas: int, threads: int = THREADS, smem_floats: int = 0):
    @T.prim_func
    def main(Counter: T.Tensor((1,), T.int32), Seen: T.Tensor((ctas,), T.int32)):
        with T.Kernel(ctas, threads=threads) as bx:
            tx = T.get_thread_binding()
            if smem_floats > 0:
                buf = T.alloc_shared((smem_floats,), T.float32)
                if tx < smem_floats:
                    buf[tx] = T.float32(tx)
                T.sync_threads()
                if tx == 0:
                    if buf[0] != T.float32(0.0):
                        Counter[0] = -1
            if tx == 0:
                old = T.atomic_add(Counter[0], 1, return_prev=True)
                Seen[bx] = old
            T.sync_grid()
            if tx == 0:
                v = T.atomic_add(Counter[0], 0, return_prev=True)
                Seen[bx] = Seen[bx] * 1000 + v

    return main


def run_case(ctas: int, threads: int, smem_floats: int, label: str):
    k = coop_kernel(ctas, threads, smem_floats)
    src = k.get_kernel_source()
    host = k.get_host_source()
    counter = torch.zeros(1, dtype=torch.int32, device="cuda")
    seen = torch.zeros(ctas, dtype=torch.int32, device="cuda")
    torch.cuda.synchronize()
    k(counter, seen)
    torch.cuda.synchronize()
    c = int(counter.item())
    s = seen.cpu().tolist()
    # Every CTA saw the final counter value (ctas) after T.sync_grid().
    after = [v // 1000 * 0 + (v % 1000) for v in s]
    old = [v // 1000 for v in s]
    ok = (
        c == ctas
        and all(v == ctas for v in after)
        and sorted(old) == list(range(ctas))
        and (smem_floats == 0 or all(v >= 0 for v in s))
    )
    t = time_cuda(lambda: k(counter, seen), warmup=3, iters=20) if ok else None
    return {
        "label": label,
        "ctas": ctas,
        "threads": threads,
        "smem_floats": smem_floats,
        "shared_bytes": smem_floats * 4,
        "kernel_source_has_cooperative_groups": "cooperative_groups::this_grid().sync()"
        in src,
        "kernel_source_launch_bounds": [
            l.strip() for l in src.splitlines() if "__launch_bounds__" in l
        ],
        "launch_params": str(getattr(k, "params", "")),
        "launch_ok": bool(ok),
        "counter": c,
        "seen_after_min": min(after) if after else None,
        "seen_after_max": max(after) if after else None,
        "seen_old_min": min(old) if old else None,
        "seen_old_max": max(old) if old else None,
        "timing": t,
    }


def only49():
    k = coop_kernel(49, THREADS, SMEM_FLOATS)
    counter = torch.zeros(1, dtype=torch.int32, device="cuda")
    seen = torch.zeros(49, dtype=torch.int32, device="cuda")
    torch.cuda.synchronize()
    try:
        k(counter, seen)
        torch.cuda.synchronize()
        print("ONLY49_OK", int(counter.item()))
        return 0
    except Exception as e:  # noqa: BLE001
        print("ONLY49_ERROR", type(e).__name__, str(e).splitlines()[0][:300])
        try:
            torch.cuda.synchronize()
        except Exception as e2:  # noqa: BLE001
            print("ONLY49_SYNC_ERROR", str(e2)[:200])
        return 0


def main():
    if "--only49" in sys.argv:
        raise SystemExit(only49())

    res = {
        "gpu_attrs": gpu_attrs(),
        "cases": {},
        "launch_log_path": os.environ.get("P1B_LAUNCH_LOG"),
    }
    for label, ctas, smem in [
        ("min_46", 46, 0),
        ("min_48", 48, 0),
        ("smem74k_46", 46, SMEM_FLOATS),
        ("smem74k_48", 48, SMEM_FLOATS),
    ]:
        print("running", label, flush=True)
        res["cases"][label] = run_case(ctas, THREADS, smem, label)

    # 49 CTAs at 74 KiB shared: cooperative launch must reject if occupancy is 1.
    env = dict(os.environ)
    p = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--only49"],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    res["case_49_smem74k"] = {
        "returncode": p.returncode,
        "stdout": p.stdout.strip()[-1000:],
        "stderr": p.stderr.strip()[-1000:],
    }

    log_path = res["launch_log_path"]
    if log_path and os.path.exists(log_path):
        with open(log_path) as f:
            res["launch_log"] = f.read().splitlines()
    else:
        res["launch_log"] = []
    write_json("probe_b.json", res)
    print("PROBE_B_DONE", flush=True)


if __name__ == "__main__":
    main()
