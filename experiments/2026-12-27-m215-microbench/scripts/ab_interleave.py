#!/usr/bin/env python3
"""Interleaved A/B decode microbench, candidate (decode 1-bit family) vs baseline
(the candidate package's own False branch), M in {1,2,3,4,8,15,16,32}, real routing.

r5 form (item 160 round 2 redesign, coordinator ruling on the 2026-12-28 plan):
ONE candidate package import, TWO plans built from the same geo/kw with the kw
switch narrow_codes True/False. The r2-r4 side-by-side form (baseline from the
in-image vllm tree + candidate from /probe/cand via a sys.path insert) is
retired: both sides now share the same TileLang stack (the A-1 image's 21-patch
series), so the only remaining causal difference is the plan's own decode tier.

- candidate plan: kw narrow_codes=True  -> has_decode_1bit True -> run() routes
  to decode_mega_1bit (M=2,3), decode_w13_1bit_m1 + decode_w2_1bit (M=1, >=16)
  or decode_w13_1bit + decode_w2_1bit (M=4..15) -- candidate-package moe.py
  7980-7990 (arm), 8532-8615 (bind), 9081-9343 (dispatch).
- baseline plan: kw narrow_codes=False -> has_decode_1bit False -> run() falls
  through to the grouped-GEMM tiers (moe.py 8644-8659 _kernels_for); with
  use_ws_mid False its mid_min_routes is 16*384=6144 (moe.py 7866-7873), so
  every M<=15 call keeps tile_height 16 -- the same tile height as the
  candidate on this whole ladder.
Both plans receive THE SAME weight objects (prepare_weight views, never
copies), the same MXFP8 input rows, the same topk ids/weights; only the plan
implementation differs. The x_rows producer is single-source from the
candidate package too (spark_ds41.tilelang.linear.empty_mxfp8 + pdl wrapper
per_token_cast) -- R3: one producer, its sha256 recorded per M.

Per M the driver records a bitwise-gate receipt (see README, "Bitwise gate"): both
sides must be bit-deterministic across repeated calls (torch.equal on a rerun);
cross-implementation equality is NOT expected and the tolerance verdict uses the
designed bounds. Timing: >= N pairs forward + >= N pairs reversed, same input
within a pair, cuda-synchronised perf_counter; diff_us = candidate - baseline in
every row. JIT first-call seconds are recorded per M (R6: the mega variant's
run-time first compile is unproven; the smoke M uses PAIRS=2 and the caller
stops on the first non-PASS gate).

TILELANG_CACHE_DIR (R5): read once at module top; the container launch passes
one value and the receipt records it with an entry count -- selftest and A/B
must share it or the A/B re-pays every JIT compile.

Host-memory sizing: MemAvailable gates the run (weights ~6.3 GiB GPU-resident,
host staging small; below MEM_MIN_GB the driver aborts before building weights)
and every receipt carries the observed value.

Node-side receipts land ONLY under $PROBE_OUT (the container's /probe/out, read
back by docker into $OUT) -- never ~, never the checkout (the item-167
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
from safetensors import safe_open  # module top (v7, r2c): the hoisted read_scale_bytes body needs it
import torch  # module top (v7, r2c)

MEM_MIN_GB = 8.0   # abort below this MemAvailable before building weights
MS = (1, 2, 3, 4, 8, 15, 16, 32)
GEO = dict(num_experts=384, topk=6, hidden=5120, intermediate=2304)
# the ONE causal difference between the two plans (r5): only narrow_codes moves
PLAN_KW_TRUE = dict(swiglu_limit=10.0, max_rows=90, out_dtype="bf16",
                    narrow_codes=True, slot_map=False)
PLAN_KW_FALSE = dict(PLAN_KW_TRUE, narrow_codes=False)

# the bitwise gate's designed bounds (README "Bitwise gate"); a per-M verdict uses
# the same denominator form the lamprey gate used (clamp_min(1e-3) on |base|)
TOL = dict(rel_p99=0.01, rel_max=0.05, abs_floor=1e-3)

# R5: one JIT cache directory for selftest AND A/B. Single source: this module
# binding is the only place the name is read; side_container.sh passes it in -e.
TILELANG_CACHE_DIR = os.environ.get("TILELANG_CACHE_DIR") or "/probe/tlcache"

# scale tensors come from the real checkpoint (not synthesized): layer 3, expert
# 0..3, w1/w3/w2 .scale, read by tensor name with safetensors.safe_open. The
# 2026-12-27 run died in BASELINE prepare_weights on synthesized scales: every
# row spanned 26 distinct exponents (randint(100,124)+3), while the checkpoint's
# real scales span at most 4 (coordinator-measured in the side container:
# distinct {119..122} or {121..124}, per-row span median 1 / p99 2 / max 4;
# NOT re-verified from this Mac -- no node access in this task's authorization).
# Module scope (v4): the selftest loads this file as a module and reads
# CHECKPOINT_DIR / SCALE_TENSORS / read_scale_bytes directly -- they must not
# live inside main(). The checkpoint path crosses processes ONLY as the
# M215_CHECKPOINT_DIR env (the container launch passes it via -e).
CHECKPOINT_DIR = os.environ.get("M215_CHECKPOINT_DIR") or "/hub/DeepSeek-V4.1-Flash-1214"
SCALE_TENSORS = {  # w13 rows = w1 rows stacked on w3 rows ([w1; w3])
    "w13": ["layers.3.ffn.experts.0.w1.scale", "layers.3.ffn.experts.0.w3.scale"],
    "w2": ["layers.3.ffn.experts.0.w2.scale"],
}


def read_scale_bytes(name):
    """One checkpoint scale tensor as raw uint8 bytes (CPU, no whole-layer
    load). float8_e8m0fnu .to(torch.int32) converts through float and
    truncates to 0 -- the 2026-12-27 misread; .view(torch.uint8) is the raw
    bytes. Both torch and safe_open bind at module top (v7, r2c)."""
    import json
    with open(os.path.join(CHECKPOINT_DIR, "model.safetensors.index.json")) as f:
        index = json.load(f)
    shard = index["weight_map"].get(name)
    if shard is None:
        raise RuntimeError(f"checkpoint index has no tensor {name!r}")
    with safe_open(os.path.join(CHECKPOINT_DIR, shard), framework="pt", device="cpu") as f:
        if name not in f.keys():
            raise RuntimeError(f"shard {shard} has no tensor {name!r}")
        return f.get_tensor(name).view(torch.uint8).cpu().contiguous()


def _bytes_for_sha(t) -> bytes:
    # numpy() has no buffer for float8_e4m3fn or bfloat16: both are read
    # through a same-memory unsigned view (1228e DEVIATIONS 6+7 -- the fp8
    # view is the .view(torch.uint8) family the checkpoint-scale reader uses;
    # bf16's view(torch.uint16) is the standard byte-exact serialization).
    # Every other dtype serializes directly.
    if t.dtype == torch.float8_e4m3fn:
        t = t.view(torch.uint8)
    elif t.dtype == torch.bfloat16:
        t = t.view(torch.uint16)
    return t.cpu().contiguous().numpy().tobytes()


def sha(t) -> str:
    return hashlib.sha256(_bytes_for_sha(t)).hexdigest()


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

    # Platform guard BEFORE any tilelang import (v2 fact pin
    # kit-driver-guard-before-tilelang): the TileLang kernels run on the SM121
    # node only; anywhere else this aborts cleanly (rc 3, receipt 00-abort.json)
    # instead of dying inside the import. torch/safetensors themselves are
    # module-top imports (v7) and load fine off the node -- the guard stays
    # ahead of the tilelang imports only.
    if sys.platform not in ("linux", "linux2"):
        log(f"ABORT: not a Linux side container (platform={sys.platform}); "
            "the TileLang kernels run on the node only")
        try:
            abort_out = Path(args.out)
            abort_out.mkdir(parents=True, exist_ok=True)
            (abort_out / "00-abort.json").write_text(json.dumps(
                {"reason": "not a Linux side container", "platform": sys.platform},
                indent=1, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            log(f"00-abort.json not writable ({exc}); aborting without receipt")
        return 3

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

    # ---- ONE candidate-package import; both plans come from it (r5) ----
    t0 = time.time()
    sys.path.insert(0, os.environ.get("PROBE_CAND") or "/probe/cand")
    import spark_ds41.tilelang.moe as cmoe  # noqa: E402
    log("PACKAGE IMPORT OK", cmoe.__file__, f"{time.time() - t0:.1f}s")
    rec("01-import.json", {
        "module": "spark_ds41.tilelang.moe (both plans; r5 kw switch)",
        "file": cmoe.__file__,
        "seconds": round(time.time() - t0, 1),
        "torch": torch.__version__,
        "tilelang_cache_dir": TILELANG_CACHE_DIR,
    })

    from spark_ds41.tilelang.linear import empty_mxfp8  # noqa: E402  (R3: single x_rows producer)
    from spark_ds41.tilelang.pdl import per_token_cast  # noqa: E402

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

    # ---- plans: same kwargs both sides EXCEPT narrow_codes (the r5 switch) ----
    kw_t = dict(PLAN_KW_TRUE)
    kw_t["out_dtype"] = out_dtype
    kw_f = dict(PLAN_KW_FALSE)
    kw_f["out_dtype"] = out_dtype
    plans = {
        "cand": cmoe.MoeExpertsV41Plan(**GEO, **kw_t),
        "base": cmoe.MoeExpertsV41Plan(**GEO, **kw_f),
    }
    rec("02-plans.json", {"geo": GEO,
                          "kw_cand": {k: (str(v) if k == "out_dtype" else v) for k, v in kw_t.items()},
                          "kw_base": {k: (str(v) if k == "out_dtype" else v) for k, v in kw_f.items()}})
    facts = {}
    for tag, plan in plans.items():
        d = {}
        for attr in ("has_decode_1bit", "has_mega_decode_1bit", "decode_block_M",
                     "block_N", "narrow_codes", "slot_map", "late_trigger_rows",
                     "mid_min_routes", "prefill_min_routes"):
            d[attr] = getattr(plan, attr, None)
        d["tile_height_rows32"] = plan.tile_height(32)
        d["kernel_names_bound"] = sorted(
            n for n in ("decode_w13_1bit", "decode_w13_1bit_m1", "decode_w2_1bit",
                        "decode_mega_1bit", "gate_up", "swiglu", "down",
                        "late_gate_up", "late_down", "mid_gate_up", "mid_swiglu",
                        "mid_down", "prefill_gate_up", "prefill_swiglu", "prefill_down")
            if hasattr(plan, n))
        facts[tag] = d
    facts["DECODE_1BIT_MAX_ROWS_routes"] = 768
    rec("03-cand-facts.json", facts)
    if not plans["cand"].has_decode_1bit:
        log("ABORT: candidate plan did not arm the 1-bit decode family "
            "(has_decode_1bit False): the microbench would measure the wrong path")
        rec("00-abort.json", {"reason": "candidate has_decode_1bit False"})
        return 3
    if plans["base"].has_decode_1bit:
        log("ABORT: baseline plan armed the 1-bit decode family "
            "(has_decode_1bit True at narrow_codes=False): the switch is dead")
        rec("00-abort.json", {"reason": "baseline has_decode_1bit True"})
        return 3

    # ---- weights: one pair of tensors fed to BOTH prepare_weights (views, no copy) ----
    torch.manual_seed(0)

    def row_int_stats(u8):
        """Pure integer per-row stats over a 2-D uint8 tensor: (spans, distinct
        counts); no encoder import -- the pre-encoder gate stays offline-safe."""
        rows = u8.reshape(-1, u8.shape[-1]).tolist()
        spans, distinct = [], []
        for r in rows:
            mn, mx = min(r), max(r)
            spans.append(mx - mn)
            distinct.append(len(set(r)))
        return spans, distinct

    def synth_scales(n_rows):
        """The checkpoint's real UE8M0 exponents, [E, n_rows, K/32] uint8 (read
        via .view(torch.uint8) -- see read_scale_bytes). w13 stacks layer-3
        expert 0's w1 and w3 scales vertically ([w1; w3], each [intermediate,
        hidden/32] -> 2*intermediate rows; the candidate packs 2*intermediate
        gate_up rows), w2 the w2 scale ([hidden, intermediate/32]); expert 0's
        byte set represents the whole layer (F5: layers 3/4/5 x experts 0/1/2
        agree, distinct {119..122}), expanded to all 384 experts. Row statistics
        are production's own (coordinator-measured). Exits 3 when a row's span
        exceeds the encoder's 15 limit or the bytes read all-zero (dtype
        misread) -- a result to report, never an input to fix or truncate."""
        which = "w13" if n_rows == 2 * GEO["intermediate"] else "w2"
        tensors = [read_scale_bytes(n) for n in SCALE_TENSORS[which]]
        # n_rows (the caller's ask) vs sum(shape[0]) (the shards' actual rows):
        # two independent sources. The next line torch.cat's the shards
        # vertically, so no single shard ever carries the full row count --
        # w13 is two [intermediate, hidden/32] halves and the cat makes the
        # 2*intermediate rows (r3's "[(2304, 160), (2304, 160)] != 4608" abort
        # was the per-shard form of this guard).
        if sum(t.shape[0] for t in tensors) != n_rows:
            raise RuntimeError(
                f"checkpoint scale rows sum {sum(t.shape[0] for t in tensors)} "
                f"({[tuple(t.shape) for t in tensors]}) != expected {n_rows}")
        u8 = torch.cat(tensors, dim=0) if len(tensors) > 1 else tensors[0]
        u8 = u8.unsqueeze(0).expand(GEO["num_experts"], -1, -1).contiguous()
        spans, distinct = row_int_stats(u8[0])
        if max(spans) > 15:
            bad = spans.index(max(spans))
            log(f"ABORT: checkpoint scale row {bad} spans {max(spans)} distinct "
                f"exponents (> 15); first 32 values {u8[0, bad].tolist()[:32]}")
            rec("00-abort.json", {"reason": "real scale row span > 15",
                                  "row": bad, "span": max(spans)})
            sys.exit(3)
        if not any(distinct):
            log("ABORT: scale bytes read all-zero -- a .to(torch.int32) dtype "
                "misread (use .view(torch.uint8)), not the checkpoint's values")
            rec("00-abort.json", {"reason": "scale bytes all-zero (dtype misread)"})
            sys.exit(3)
        log(f"scales: rows={n_rows} span max={max(spans)} "
            f"median={sorted(spans)[len(spans)//2]} distinct-per-row "
            f"median={sorted(distinct)[len(distinct)//2]} (expert-0 read, "
            "expanded to all experts)")
        return u8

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
        "note": "UE8M0 scale = 2^(e-127); fp4 bytes random; ONE tensor pair fed to both plans (r5)",
    })
    prepped = {}
    for tag in ("cand", "base"):
        t0 = time.time()
        prepped[tag] = plans[tag].prepare_weights(w13_u8, w13_scale, w2_u8, w2_scale)
        torch.cuda.synchronize()
        log(tag, f"prepare_weights {time.time() - t0:.1f}s")
    for tag in ("cand", "base"):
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
                                    "x_rows_values_sha256": sha(x_rows.values),
                                    "x_rows_scales_sha256": sha(x_rows.scales),
                                    "ids_sha256": sha(ids), "w_sha256": sha(w),
                                    "max_routes_per_expert": int(ids.unique(return_counts=True)[1].max())})
        outs = {tag: torch.zeros(m, GEO["hidden"], dtype=out_dtype, device="cuda")
                for tag in ("cand", "base")}
        first = {}
        for tag in ("cand", "base"):
            t0 = time.time()
            one_call(tag, x_rows, ids, w, outs[tag])
            torch.cuda.synchronize()
            first[tag] = round(time.time() - t0, 1)
            log(f"m{m}", tag, f"first call {first[tag]}s (JIT if slow)")
        rec(f"09-firstcall-m{m}.json", first)  # R6: mega/m1/main variant JIT is unproven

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
        for tag in ("cand", "base"):
            o2 = torch.zeros_like(outs[tag])
            one_call(tag, x_rows, ids, w, o2)
            torch.cuda.synchronize()
            stable[tag] = bool(torch.equal(o2, outs[tag]))
        gate["self_stable"] = stable
        gate["verdict"] = ("PASS" if (stable["cand"] and stable["base"]
                                      and gate["rel_p99"] <= TOL["rel_p99"]
                                      and gate["rel_max"] <= TOL["rel_max"])
                           else ("SELF-UNSTABLE" if not (stable["cand"] and stable["base"])
                                 else "TOLERANCE-EXCEEDED"))
        rec(f"11-gate-m{m}.json", gate)
        if gate["verdict"] != "PASS" and not args.skip_gate:
            log(f"m{m} gate {gate['verdict']}: rel_p99={gate['rel_p99']:.4g} "
                f"rel_max={gate['rel_max']:.4g}")
            JSONL.close()
            return 4

        for _ in range(5):
            one_call("cand", x_rows, ids, w, outs["cand"])
            one_call("base", x_rows, ids, w, outs["base"])
        torch.cuda.synchronize()

        # ---- interleaved pairs, both orders, same input within a pair ----
        rows = []
        for pair_idx in range(args.pairs):
            for order in ("AB", "BA"):
                ts = {}
                for v in (("cand", "base") if order == "AB" else ("base", "cand")):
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
        # order effect: median(second-first) per pair, the paired statistic.
        # AB runs cand first, BA runs base first, so ba.us_base - ba.us_cand is
        # cand-when-first minus cand-when-second -- the same sign convention as us.
        oe = []
        for i in range(args.pairs):
            ab = next(r for r in rows if r["pair_idx"] == i and r["order"] == "AB")
            ba = next(r for r in rows if r["pair_idx"] == i and r["order"] == "BA")
            oe.append(ba["us_base"] - ba["us_cand"])
        summaries[m] = {
            "gate_verdict": gate["verdict"],
            "AB_cand_first": stats("AB"), "BA_base_first": stats("BA"),
            "order_effect_median_us": round(sorted(oe)[len(oe) // 2], 2),
            "pairs_per_order": args.pairs,
        }
        log(f"m{m}", json.dumps(summaries[m]))

    JSONL.close()
    rec("20-summary.json", {
        "ms": list(MS), "pairs_per_order": args.pairs,
        "per_m": {str(k): v for k, v in summaries.items()},
        "note": "us = candidate - baseline in every row; AB = cand first, BA = base first",
    })
    log("DONE", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
