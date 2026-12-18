# SPDX-License-Identifier: Apache-2.0
"""Shared helpers for the 2026-12-18 P1b step-0 single-GPU microbenchmarks."""

import json
import os
import time

import numpy as np
import torch

OUT_DIR = os.environ.get("P1B_OUT", "/work/out")
ROWS = 16288
TOPK = 6
EXPERTS = 384
HIDDEN = 5120
INTER = 576
ROUTE_SEED = 20261218
POP_SEED = 20261219


def write_json(name: str, payload: dict) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    with open(path, "w") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
    print(f"wrote {path}", flush=True)
    return path


def gpu_attrs() -> dict:
    import ctypes

    libcuda = ctypes.CDLL("libcuda.so.1")
    attrs = {
        "MAX_THREADS_PER_BLOCK": 1,
        "MAX_SHARED_MEMORY_PER_BLOCK": 8,
        "MULTIPROCESSOR_COUNT": 16,
        "L2_CACHE_SIZE": 38,
        "MAX_PERSISTING_L2_CACHE_SIZE": 108,
        "MAX_THREADS_PER_MULTIPROCESSOR": 39,
        "MAX_SHARED_MEMORY_PER_MULTIPROCESSOR": 81,
        "MAX_REGISTERS_PER_MULTIPROCESSOR": 82,
        "MAX_BLOCKS_PER_MULTIPROCESSOR": 106,
    }
    out = {}
    for name, code in attrs.items():
        v = ctypes.c_int()
        rc = libcuda.cuDeviceGetAttribute(ctypes.byref(v), code, 0)
        out[name] = {"rc": rc, "value": v.value}
    return out


def expert_popularity(seed: int = POP_SEED) -> torch.Tensor:
    """Non-uniform expert popularity fitted to the 12-18 routing sample.

    The 12-17/18 sample only logged per-expert count histograms (h1 61.9%,
    h2 20.3%, h3-4 12.1%, distinct p50 48 at rows p50 15; see
    experiments/2026-12-17-routing-overlay-prep/receipts/head/route-summary.json).
    A symmetric Dirichlet(alpha=0.14) layer popularity reproduces those pooled
    decode-scale statistics within a couple of points (verified in this file's
    routing_stats output): p50 distinct ~50, h1 ~59%, h2 ~22%, h3-4 ~14%.
    The small decode sample cannot supply full expert ids, so the layer's
    popularity is a fitted distribution rather than a replay.
    """
    rng = np.random.default_rng(seed)
    w = rng.gamma(0.14, 1.0, size=EXPERTS)
    w = w / w.sum()
    return torch.tensor(w, dtype=torch.float32)


def make_routing(rows: int, seed: int = ROUTE_SEED, device: str = "cuda"):
    """Fixed-seed top-6 routing from the fitted non-uniform expert popularity."""
    p = expert_popularity().to(device)
    logp = torch.log(p)
    gen = torch.Generator(device=device)
    gen.manual_seed(seed)
    ids_chunks = []
    chunk = 2048
    for start in range(0, rows, chunk):
        n = min(chunk, rows - start)
        u = torch.rand((n, EXPERTS), generator=gen, device=device).clamp_min(1e-7)
        g = -torch.log(-torch.log(u))
        scores = g + logp
        ids_chunks.append(torch.topk(scores, TOPK, dim=1).indices)
    ids = torch.cat(ids_chunks, dim=0).to(torch.int64).contiguous()
    weights = (
        torch.rand((rows, TOPK), generator=gen, device=device) * 0.9 + 0.1
    ).to(torch.float32).contiguous()
    return ids, weights


def routing_stats(ids: torch.Tensor) -> dict:
    flat = ids.detach().cpu().reshape(-1).numpy()
    counts = np.bincount(flat[flat >= 0], minlength=EXPERTS)
    active = counts[counts > 0]
    total = int(active.sum())
    hist = {
        "h1": float((active == 1).mean()),
        "h2": float((active == 2).mean()),
        "h3_4": float(((active >= 3) & (active <= 4)).mean()),
        "h5_8": float(((active >= 5) & (active <= 8)).mean()),
        "h9_16": float(((active >= 9) & (active <= 16)).mean()),
        "h17_32": float(((active >= 17) & (active <= 32)).mean()),
        "h33p": float((active >= 33).mean()),
    }
    return {
        "rows": int(ids.shape[0]),
        "routes": int(total),
        "distinct": int((counts > 0).sum()),
        "min_per_expert": int(counts.min()),
        "mean_per_expert": float(counts.mean()),
        "max_per_expert": int(counts.max()),
        "p50_per_expert": float(np.median(counts)),
        "active_expert_hist": hist,
    }


def decode_scale_validation(trials: int = 300, rows: int = 15, seed: int = ROUTE_SEED + 7) -> dict:
    """Draw decode-sized layers from the same popularity to compare with the 12-18 sample."""
    p = expert_popularity().numpy().astype(np.float64)
    logp = np.log(p)
    rng = np.random.default_rng(seed)
    h = np.zeros(4, dtype=np.int64)
    distinct = []
    maxp = []
    for _ in range(trials):
        u = rng.random((rows, EXPERTS)).clip(1e-7, 1.0)
        scores = -np.log(-np.log(u)) + logp
        idx = np.argpartition(-scores, TOPK - 1, axis=1)[:, :TOPK]
        cnt = np.bincount(idx.ravel(), minlength=EXPERTS)
        nz = cnt[cnt > 0]
        distinct.append(len(nz))
        maxp.append(int(cnt.max()))
        h[0] += int((nz == 1).sum())
        h[1] += int((nz == 2).sum())
        h[2] += int(((nz >= 3) & (nz <= 4)).sum())
        h[3] += int((nz >= 5).sum())
    share = h / h.sum()
    return {
        "trials": trials,
        "rows": rows,
        "distinct_p50": float(np.median(distinct)),
        "distinct_mean": float(np.mean(distinct)),
        "max_per_expert_p50": float(np.median(maxp)),
        "hist": {
            "h1": float(share[0]),
            "h2": float(share[1]),
            "h3_4": float(share[2]),
            "h5p": float(share[3]),
        },
        "target_12_18_sample": {
            "rows_p50": 15,
            "distinct_p50": 48,
            "h1": 0.618873,
            "h2": 0.202986,
            "h3_4": 0.120979,
            "h5_8": 0.044401,
        },
    }


def time_cuda(fn, warmup: int = 3, iters: int = 20) -> dict:
    for _ in range(warmup):
        fn()
    torch.cuda.synchronize()
    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    times = []
    for _ in range(iters):
        ev0.record()
        fn()
        ev1.record()
        torch.cuda.synchronize()
        times.append(ev0.elapsed_time(ev1) * 1000.0)
    t = np.array(times)
    return {
        "warmup": warmup,
        "iters": iters,
        "median_us": float(np.median(t)),
        "mean_us": float(t.mean()),
        "min_us": float(t.min()),
        "max_us": float(t.max()),
        "p10_us": float(np.percentile(t, 10)),
        "p90_us": float(np.percentile(t, 90)),
    }


def sha256_tensor(t: torch.Tensor) -> str:
    import hashlib

    h = hashlib.sha256()
    b = t.detach().contiguous().cpu().view(torch.uint8).numpy()
    h.update(b.tobytes())
    return h.hexdigest()
