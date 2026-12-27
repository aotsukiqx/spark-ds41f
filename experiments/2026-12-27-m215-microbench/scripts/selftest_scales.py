#!/usr/bin/env python3
"""Side-container scale-input selftest for the item-160 M=2..15 microbench kit.

The only check a Mac cannot make: the REAL encode path, on the REAL weights
side, once -- baseline and candidate prepare_weights against the checkpoint's
scales (read by ab_interleave.read_scale_bytes, .view(torch.uint8) -- NOT
.to(torch.int32), which truncates e8m0 bytes to 0). Prints "ok" and exits 0,
or prints the exception verbatim and exits 4. The window runs this before the
A/B driver; if it dies, the A/B would die identically at prepare_weights.

Not a Mac-side verifier: TileLang's prepare_weights / scale_codes run on
SM121 (DGX Spark) only. On a Mac this exits 3 without touching any node.

usage (in-container): python3.12 /tmp/m215-ab/selftest_scales.py \
    [--checkpoint /hub/DeepSeek-V4.1-Flash-1214] [--out /tmp/m215-ab/selftest.json]
  (--checkpoint bridges to the driver's single M215_CHECKPOINT_DIR env source,
  exported before the driver module is loaded -- v4)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", default="/hub/DeepSeek-V4.1-Flash-1214")
    ap.add_argument("--out", default=os.environ.get("M215_SELFTEST_OUT")
                    or "/tmp/m215-ab/selftest.json")
    args = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    plat = sys.platform
    if plat not in ("linux", "linux2"):
        print(f"selftest skipped: not a Linux side container (platform={plat}); "
              "TileLang prepare_weights runs on the node only")
        return 3

    receipt = {"checkpoint": args.checkpoint, "platform": plat}
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    # ONE checkpoint source: the driver binds CHECKPOINT_DIR from
    # M215_CHECKPOINT_DIR at module scope, so the path crosses as env BEFORE
    # load_module (v4). Writing it onto the loaded module was v3's dead store
    # (kit-selftest-no-driver-attr-write) -- the driver never read it back.
    os.environ["M215_CHECKPOINT_DIR"] = args.checkpoint

    try:
        driver = load_module("m215_ab_interleave",
                             os.path.join(here, "ab_interleave.py"))
        w13 = driver.read_scale_bytes(driver.SCALE_TENSORS["w13"][0])
        w3 = driver.read_scale_bytes(driver.SCALE_TENSORS["w13"][1])
        w2 = driver.read_scale_bytes(driver.SCALE_TENSORS["w2"][0])
        for label, t, want in (("w1.scale", w13, 2304), ("w3.scale", w3, 2304),
                               ("w2.scale", w2, 5120)):
            if t.shape != (want, t.shape[1]):
                raise RuntimeError(f"{label} shape {tuple(t.shape)} != ({want}, K/32)")
        spans = []
        for t in (w13, w3, w2):
            rows = t.reshape(-1, t.shape[-1]).tolist()
            spans.extend(max(r) - min(r) for r in rows)
        receipt["scale_rows"] = sum(t.shape[0] for t in (w13, w3, w2))
        receipt["scale_span_max"] = max(spans)
        receipt["scale_bytes"] = {
            "w13_sha256": __import__("hashlib").sha256(w13.numpy().tobytes()).hexdigest(),
            "w3_sha256": __import__("hashlib").sha256(w3.numpy().tobytes()).hexdigest(),
            "w2_sha256": __import__("hashlib").sha256(w2.numpy().tobytes()).hexdigest(),
        }
        if max(spans) > 15:
            raise RuntimeError(f"a checkpoint scale row spans {max(spans)} > 15")

        import torch  # noqa: E402  (import only after the offline-readable part passed)

        geo = dict(num_experts=384, topk=6, hidden=5120, intermediate=2304)
        geo.update(dict(swiglu_limit=10.0, max_rows=90, out_dtype=torch.bfloat16,
                        narrow_codes=True, slot_map=False))
        E, I, H = geo["num_experts"], geo["intermediate"], geo["hidden"]
        dev = torch.device("cuda")
        w13_bytes = torch.randint(0, 256, (E, 2 * I, H // 2), dtype=torch.uint8, device=dev)
        w2_bytes = torch.randint(0, 256, (E, H, I // 2), dtype=torch.uint8, device=dev)
        w1_scale = driver.read_scale_bytes(driver.SCALE_TENSORS["w13"][0]).to(dev)
        w3_scale = driver.read_scale_bytes(driver.SCALE_TENSORS["w13"][1]).to(dev)
        w13_scale = torch.cat([w1_scale, w3_scale], dim=0).unsqueeze(0).expand(
            E, -1, -1).contiguous()
        w2_scale = driver.read_scale_bytes(driver.SCALE_TENSORS["w2"][0]).to(dev)
        w2_scale = w2_scale.unsqueeze(0).expand(E, -1, -1).contiguous()
        receipt["scales_gpu"] = {"w13": list(w13_scale.shape), "w2": list(w2_scale.shape)}

        import vllm.models.deepseek_v4_1.tilelang.moe as bmoe  # in-image baseline
        sys.path.insert(0, os.environ.get("PROBE_CAND") or "/probe/cand")
        import spark_ds41.tilelang.moe as cmoe  # noqa: E402  the candidate copy

        t0 = time.time()
        bmoe.MoeExpertsV41Plan(**geo).prepare_weights(w13_bytes, w13_scale,
                                                      w2_bytes, w2_scale)
        receipt["baseline_prepare_s"] = round(time.time() - t0, 1)
        t0 = time.time()
        cmoe.MoeExpertsV41Plan(**geo).prepare_weights(w13_bytes, w13_scale,
                                                      w2_bytes, w2_scale)
        receipt["candidate_prepare_s"] = round(time.time() - t0, 1)
    except Exception as exc:  # noqa: BLE001 - the verbatim exception IS the receipt
        receipt["exception"] = repr(exc)
        with open(out, "w") as f:
            json.dump(receipt, f, indent=1)
        print(f"selftest FAILED: {exc!r}")
        return 4

    with open(out, "w") as f:
        json.dump(receipt, f, indent=1)
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
