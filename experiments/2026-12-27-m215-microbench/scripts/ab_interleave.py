#!/usr/bin/env python3
"""Interleaved A/B decode microbench, baseline (single grouped GEMM) vs candidate
(decode_w13_1bit 1-bit family), M in {1,2,4,8,15,16,32}, real routing.

Runs inside the side container (see scripts/side_container.sh): baseline from the
in-image tree (/opt/spark-ds41f/candidate/vllm, import before the sys.path insert),
candidate from /probe/cand (the spark-ds41f-1221 packages/spark_ds41 copy). Both
plans receive THE SAME weight objects (prepare_weight views, never copies), the
same MXFP8 input rows, the same topk ids/weights; only the plan implementation
differs.

Per M the driver records a bitwise-gate receipt (see README, "Bitwise gate"): both
sides must be bit-deterministic across repeated calls (torch.equal on a rerun);
cross-implementation equality is NOT expected and the tolerance verdict uses the
designed bounds. Timing: >= N pairs forward + >= N pairs reversed, same input
within a pair, cuda-synchronised perf_counter (the lamprey 3.x proven form);
diff_us = candidate - baseline in every row (the script's own branch semantics).

Host-memory sizing: MemAvailable gates the run (weights ~6.3 GiB GPU-resident,
host staging small; below MEM_MIN_GB the driver aborts before building weights)
and every receipt carries the observed value.

Node-side receipts land ONLY under $PROBE_OUT (the container's /probe/out, read
back by docker cp into /tmp/m215-ab/) -- never ~, never the checkout (the item-167
writeback's receipt-path rule).

usage (in-container): python3.12 /probe/ab_interleave.py --pairs 30 --out /probe/out
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

MEM_MIN_GB = 8.0   # abort below this MemAvailable before building weights
MS = (1, 2, 4, 8, 15, 16, 32)
GEO = dict(num_experts=384, topk=6, hidden=5120, intermediate=2304)
PLAN_KW = dict(swiglu_limit=10.0, max_rows=90, out_dtype="bf16",
               narrow_codes=True, slot_map=False)

# the bitwise gate's designed bounds (README "Bitwise gate"); a per-M verdict uses
# the same denominator form the lamprey gate used (clamp_min(1e-3) on |base|)
TOL = dict(rel_p99=0.01, rel_max=0.05, abs_floor=1e-3)


def sha(t) -> str:
    return hashlib.sha256(t.cpu().numpy().tobytes()).hexdigest()


def mem_available_gib() -> float:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return float(line.split()[1]) / 1048576.0
    raise RuntimeError("/proc/meminfo has no MemAvailable line")


def log(*a) -> None:
    print(f"[{datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}]", *a, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=30)
    ap.add_argument("--out", default=os.environ.get("PROBE_OUT") or "/probe/out")
    ap.add_argument("--skip-gate", action="store_true",
                    help="record the bitwise-gate receipt but never fail the run")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    def rec(name: str, obj: dict) -> None:
        (out / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
        log("rec", name)

    mem = mem_available_gib()
    rec("00-mem.json", {"mem_available_gib": round(mem, 2), "mem_min_gb": MEM_MIN_GB,
                        "sizing": "inputs are the fixed M ladder (<=32 rows); the gate "
                                  "protects the box, not the ladder"})
    if mem < MEM_MIN_GB:
        log(f"ABORT: MemAvailable {mem:.2f} GiB < {MEM_MIN_GB}")
        rec("00-abort.json", {"reason": "MemAvailable below gate", "mem_available_gib": mem})
        return 3

    # ---- imports: baseline FIRST (in-image), then the candidate package ----
    t0 = time.time()
    import vllm.models.deepseek_v4_1.tilelang.moe as bmoe  # noqa: E402
    base_import_s = time.time() - t0
    log("BASELINE IMPORT OK", bmoe.__file__, f"{base_import_s:.1f}s")
    sys.path.insert(0, os.environ.get("PROBE_CAND") or "/probe/cand")
    t0 = time.time()
    import spark_ds41.tilelang.moe as cmoe  # noqa: E402
    log("CANDIDATE IMPORT OK", cmoe.__file__, f"{time.time() - t0:.1f}s")
    import torch  # noqa: E402
    rec("01-import.json", {
        "baseline": {"module": "vllm.models.deepseek_v4_1.tilelang.moe", "file": bmoe.__file__,
                     "seconds": round(base_import_s, 1)},
        "candidate": {"module": "spark_ds41.tilelang.moe", "file": cmoe.__file__},
        "torch": torch.__version__,
    })

    from vllm.models.deepseek_v4_1.tilelang.linear import empty_mxfp8  # noqa: E402
    from vllm.models.deepseek_v4_1.tilelang.pdl import per_token_cast  # noqa: E402

    SF_BLOCK = 32
    out_dtype = torch.bfloat16

    def mxfp8_rows(rows):
        b = empty_mxfp8(rows)
        per_token_cast(rows, "e4m3", SF_BLOCK, round_sf=True,
                       use_packed_ue8m0=True,
                       out=(b.values[: rows.shape[0]], b.scales[: rows.shape[0]]))
        return b

    # ---- real routing population: the pooled per-expert route histogram (12-17
    # route-summary overall), flattened into a sampling distribution over 384 experts
    hist = {"h1": 0.618873, "h2": 0.202986, "h3_4": 0.120979,
            "h5_8": 0.044401, "h9_16": 0.010887, "h17_32": 0.001799}
    band_range = {"h1": (1, 1), "h2": (2, 2), "h3_4": (3, 4), "h5_8": (5, 8),
                  "h9_16": (9, 16), "h17_32": (17, 32)}
    random.seed(0)
    counts = []
    for name, share in hist.items():
        lo, hi = band_range[name]
        for _ in range(max(1, int(share * GEO["num_experts"] * 0.7))):
            counts.append(random.randint(lo, hi))
    p = torch.zeros(GEO["num_experts"], dtype=torch.float64)
    idx = torch.randperm(GEO["num_experts"])[: len(counts)]
    for i, c in zip(idx.tolist(), counts):
        p[i] = float(c)
    p = (p / p.sum()).float()

    def routes_for(m: int, seed: int):
        """m tokens x topk=6 DISTINCT experts each, drawn from the histogram
        population (not uniform); normalised random route weights."""
        g = torch.Generator(device="cpu").manual_seed(seed)
        ids = torch.multinomial(p, m * GEO["topk"], replacement=True, generator=g)
        ids = ids.view(m, GEO["topk"])
        # within a token the 6 experts must be distinct: redraw duplicates
        for t in range(m):
            seen = set()
            for k in range(GEO["topk"]):
                while ids[t, k].item() in seen:
                    ids[t, k] = torch.multinomial(p, 1, replacement=True, generator=g)
                seen.add(ids[t, k].item())
        w = torch.rand(m, GEO["topk"], generator=g) + 0.5
        w = (w / w.sum(-1, keepdim=True)).float()
        return ids.to(torch.int32).cuda(), w.cuda()

    # ---- plans: same kwargs both sides (the 0.3b proven form) ----
    kw = dict(PLAN_KW)
    kw["out_dtype"] = out_dtype
    plans, prepped = {}, {}
    for tag, cm in (("base", bmoe), ("cand", cmoe)):
        plans[tag] = cm.MoeExpertsV41Plan(**GEO, **kw)
    rec("02-plans.json", {"geo": GEO, "kw": {k: (str(v) if k == "out_dtype" else v)
                                            for k, v in kw.items()}})
    facts = {}
    for attr in ("has_decode_1bit", "has_mega_decode_1bit", "decode_block_M",
                 "block_N", "narrow_codes", "slot_map"):
        facts[attr] = getattr(plans["cand"], attr, None)
    facts["tile_height_rows32"] = plans["cand"].tile_height(32)
    facts["DECODE_1BIT_MAX_ROWS_routes"] = 768
    rec("03-cand-facts.json", facts)
    assert plans["cand"].has_decode_1bit, \
        "candidate plan did not arm the 1-bit decode family (has_decode_1bit False): " \
        "the microbench would measure the wrong path"

    # ---- weights: one pair of tensors fed to BOTH prepare_weights (views, no copy) ----
    torch.manual_seed(0)

    def synth_scales(n_rows):
        """[E, N, K/32] UE8M0 exponents: mostly one exponent per 32-group, a few off;
        per-row span <= 16 (4-bit codes hold 16 -- the skill's input-construction trap)."""
        base = torch.randint(100, 124,
                             (GEO["num_experts"], n_rows, GEO["hidden"] // 32),
                             dtype=torch.uint8, device="cuda")
        spike = (torch.rand(base.shape, device="cuda") < 0.12).to(torch.uint8) * 3
        return base + spike

    w13_scale = synth_scales(2 * GEO["intermediate"])
    w2_scale = synth_scales(GEO["hidden"])
    w13_u8 = torch.randint(0, 256, (GEO["num_experts"], 2 * GEO["intermediate"],
                                    GEO["hidden"] // 2), dtype=torch.uint8, device="cuda")
    w2_u8 = torch.randint(0, 256, (GEO["num_experts"], GEO["hidden"],
                                   GEO["intermediate"] // 2), dtype=torch.uint8, device="cuda")
    rec("04-weights-sha.json", {
        "w13_scale_sha256": sha(w13_scale), "w2_scale_sha256": sha(w2_scale),
        "w13_fp4_bytes_sha256": sha(w13_u8), "w2_fp4_bytes_sha256": sha(w2_u8),
        "w13_gib": round(w13_u8.numel() / 2**30, 2), "w2_gib": round(w2_u8.numel() / 2**30, 2),
        "note": "UE8M0 scale = 2^(e-127); fp4 bytes random; one tensor pair shared by both plans",
    })
    for tag in ("base", "cand"):
        t0 = time.time()
        prepped[tag] = plans[tag].prepare_weights(w13_u8, w13_scale, w2_u8, w2_scale)
        torch.cuda.synchronize()
        log(tag, f"prepare_weights {time.time() - t0:.1f}s")
    for tag in ("base", "cand"):
        t0 = time.time()
        plans[tag].declare_kernels()
        torch.cuda.synchronize()
        log(tag, f"declare_kernels {time.time() - t0:.1f}s")

    def one_call(tag, x, ids, w, o):
        plans[tag].run(x, ids, w, prepped[tag], o, workspace=None, shared=None)

    JSONL = (out / "interleave.jsonl").open("w")
    summaries = {}

    for m in MS:
        ids, w = routes_for(m, seed=1000 + m)
        torch.manual_seed(7 + m)
        x = torch.randn(m, GEO["hidden"], dtype=torch.bfloat16, device="cuda")
        x_rows = mxfp8_rows(x)
        rec(f"10-input-m{m}.json", {"rows": m, "x_sha256": sha(x),
                                    "ids_sha256": sha(ids), "w_sha256": sha(w)})
        outs = {tag: torch.zeros(m, GEO["hidden"], dtype=out_dtype, device="cuda")
                for tag in ("base", "cand")}
        for tag in ("base", "cand"):
            t0 = time.time()
            one_call(tag, x_rows, ids, w, outs[tag])
            torch.cuda.synchronize()
            log(f"m{m}", tag, f"first call {time.time() - t0:.1f}s (JIT if slow)")

        # ---- bitwise gate (README): self-stability must be exact; cross-side uses
        # the designed tolerance, never torch.equal
        gate = {"m": m}
        diff = (outs["cand"].float() - outs["base"].float()).abs()
        rel = diff / outs["base"].float().abs().clamp_min(TOL["abs_floor"])
        gate.update({
            "torch_equal": bool(torch.equal(outs["cand"], outs["base"])),
            "max_abs_err": float(diff.max()), "rel_p50": float(rel.median()),
            "rel_p99": float(rel.quantile(0.99)), "rel_max": float(rel.max()),
            "sha_base": sha(outs["base"]), "sha_cand": sha(outs["cand"]),
        })
        stable = {}
        for tag in ("base", "cand"):
            o2 = torch.zeros_like(outs[tag])
            one_call(tag, x_rows, ids, w, o2)
            torch.cuda.synchronize()
            stable[tag] = bool(torch.equal(o2, outs[tag]))
        gate["self_stable"] = stable
        gate["verdict"] = ("PASS" if (stable["base"] and stable["cand"]
                                      and gate["rel_p99"] <= TOL["rel_p99"]
                                      and gate["rel_max"] <= TOL["rel_max"])
                           else ("SELF-UNSTABLE" if not (stable["base"] and stable["cand"])
                                 else "TOLERANCE-EXCEEDED"))
        rec(f"11-gate-m{m}.json", gate)
        if gate["verdict"] != "PASS" and not args.skip_gate:
            log(f"m{m} gate {gate['verdict']}: rel_p99={gate['rel_p99']:.4g} "
                f"rel_max={gate['rel_max']:.4g}")
            JSONL.close()
            return 4

        for _ in range(5):
            one_call("base", x_rows, ids, w, outs["base"])
            one_call("cand", x_rows, ids, w, outs["cand"])
        torch.cuda.synchronize()

        # ---- interleaved pairs, both orders, same input within a pair ----
        rows = []
        for pair_idx in range(args.pairs):
            for order in ("AB", "BA"):
                ts = {}
                for v in (("base", "cand") if order == "AB" else ("cand", "base")):
                    torch.cuda.synchronize()
                    t1 = time.perf_counter()
                    one_call(v, x_rows, ids, w, outs[v])
                    torch.cuda.synchronize()
                    ts[v] = (time.perf_counter() - t1) * 1e6
                row = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                       "m": m, "pair_idx": pair_idx, "order": order,
                       "us_base": round(ts["base"], 2), "us_cand": round(ts["cand"], 2),
                       "us": round(ts["cand"] - ts["base"], 2)}  # diff = cand - base
                rows.append(row)
                JSONL.write(json.dumps(row) + "\n")
        JSONL.flush()

        def stats(order):
            d = sorted(r["us"] for r in rows if r["order"] == order)
            n = len(d)
            med = d[n // 2] if n % 2 else (d[n // 2 - 1] + d[n // 2]) / 2
            lo, hi = d[max(0, int(n * 0.025))], d[min(n - 1, int(n * 0.975))]
            return {"n": n, "median_us": round(med, 2),
                    "p2.5_us": round(lo, 2), "p97.5_us": round(hi, 2)}
        # order effect: median(second - first) per pair, the paired statistic
        oe = []
        for i in range(args.pairs):
            ab = next(r for r in rows if r["pair_idx"] == i and r["order"] == "AB")
            ba = next(r for r in rows if r["pair_idx"] == i and r["order"] == "BA")
            oe.append(min(ba["us_base"], ba["us_cand"]) * 0 + (ba["us_base"] - ba["us_cand"]))
        summaries[m] = {
            "gate_verdict": gate["verdict"],
            "AB_base_first": stats("AB"), "BA_cand_first": stats("BA"),
            "order_effect_median_us": round(sorted(oe)[len(oe) // 2], 2),
            "pairs_per_order": args.pairs,
        }
        log(f"m{m}", json.dumps(summaries[m]))

    JSONL.close()
    rec("20-summary.json", {
        "ms": list(MS), "pairs_per_order": args.pairs,
        "per_m": {str(k): v for k, v in summaries.items()},
        "note": "us = candidate - baseline in every row; AB = base first, BA = cand first",
    })
    log("DONE", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
