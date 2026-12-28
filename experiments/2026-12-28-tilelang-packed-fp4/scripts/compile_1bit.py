#!/usr/bin/env python3
"""Gate 2 of the tilelang-packed-fp4 window: compile the candidate 1-bit decode kernel
against the image's TileLang, the check the whole window exists for.

Runs INSIDE the candidate container on the head (docker exec). sys.path gets the relayed
candidate package copy (spark-ds41f-1221's packages/spark_ds41, verified by MANIFEST.json
sha256s at staging), then:

  1. import spark_ds41.tilelang.moe as the candidate copy (r4's 01-import proved this works);
  2. build MoeExpertsV41Plan with r4's recorded geo/kw (has_decode_1bit must arm, r4's
     03-cand-facts has_decode_1bit=true);
  3. prepare_weights on synthetic fp4/scale tensors (r4 proved this passes, 4.2 s);
  4. declare_kernels() -- this compiles decode_w13_1bit (prepare.call(w13_fused_swiglu_1bit,
     packed_b path). On the production TileLang v0.1.16 (13-patch series) this raised
     ValueError: mxf8f6f4 expects a_dtype and b_dtype in ('e4m3','e5m2','e2m1') ...
     got b_dtype=float4_e2m1fn (r4 5-ab.txt, gemm_mma_sm120.py _make_mma_emitter).
     With the 0014 packed-fp4 patch it must compile. The exception verbatim IS the receipt.

No weights are read; inputs are synthetic (r2's selftest construction). Compilation runs on
SM121 only: on a Mac (or any non-Linux host) this exits 3 without touching CUDA.

usage (in-container): python3.12 /probe/compile_1bit.py --package /probe/cand
                      [--out /probe/out/compile-1bit.json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", default="/probe/cand",
                    help="directory holding the relayed spark_ds41 package root")
    ap.add_argument("--out", default=os.environ.get("PFP4_PROBE_OUT") or "/probe/out/compile-1bit.json")
    args = ap.parse_args()
    plat = sys.platform
    if plat not in ("linux", "linux2"):
        print(f"probe skipped: not a Linux container (platform={plat}); the kernel compiles on SM121 only")
        return 3

    receipt = {"package": args.package, "platform": plat}
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        import torch  # noqa: E402

        sys.path.insert(0, args.package)
        import spark_ds41.tilelang.moe as cmoe  # noqa: E402  the candidate copy

        geo = dict(num_experts=384, topk=6, hidden=5120, intermediate=2304)
        kw = dict(swiglu_limit=10.0, max_rows=90, out_dtype=torch.bfloat16,
                  narrow_codes=True, slot_map=False)
        plan = cmoe.MoeExpertsV41Plan(**geo, **kw)
        receipt["has_decode_1bit"] = bool(getattr(plan, "has_decode_1bit", False))
        if not receipt["has_decode_1bit"]:
            raise RuntimeError("candidate plan did not arm the 1-bit decode family "
                               "(has_decode_1bit False): the window would measure the wrong path")

        # synthetic construction: fp4 bytes random, UE8M0 scales 2^(e-127), per-row span <= 16;
        # scale tensors are exactly 3-D [E, rows, K/32] per the candidate contract (scale_codes.py
        # raises "scale exponents must be [experts, rows, K / 32]" unless e.ndim == 3)
        torch.manual_seed(0)
        E, I, H = geo["num_experts"], geo["intermediate"], geo["hidden"]
        dev = torch.device("cuda")
        base = torch.randint(100, 124, (E, 2 * I, H // 32), dtype=torch.uint8, device=dev)
        spike = (torch.rand(base.shape, device=dev) < 0.12).to(torch.uint8) * 3
        w13_scale = (base + spike).contiguous()
        base2 = torch.randint(100, 124, (E, H, I // 32), dtype=torch.uint8, device=dev)
        spike2 = (torch.rand(base2.shape, device=dev) < 0.12).to(torch.uint8) * 3
        w2_scale = (base2 + spike2).contiguous()
        w13_bytes = torch.randint(0, 256, (E, 2 * I, H // 2), dtype=torch.uint8, device=dev)
        w2_bytes = torch.randint(0, 256, (E, H, I // 2), dtype=torch.uint8, device=dev)
        t0 = time.time()
        prepped = plan.prepare_weights(w13_bytes, w13_scale, w2_bytes, w2_scale)
        receipt["prepare_weights_s"] = round(time.time() - t0, 1)

        t0 = time.time()
        plan.declare_kernels()  # compiles decode_w13_1bit (packed fp4) and the family
        torch.cuda.synchronize()
        receipt["declare_kernels_s"] = round(time.time() - t0, 1)
        receipt["tilelang_version"] = __import__("tilelang").__version__
    except Exception as exc:  # noqa: BLE001 - the verbatim exception IS the receipt
        receipt["exception"] = repr(exc)
        with open(out, "w") as f:
            json.dump(receipt, f, indent=1)
            f.write("\n")
        print(f"compile probe FAILED: {exc!r}")
        return 4

    with open(out, "w") as f:
        json.dump(receipt, f, indent=1)
        f.write("\n")
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
