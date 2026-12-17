#!/usr/bin/env python3
"""Parse `[route_stats]` lines for the proposed MoE routing sampler.

Input lines are produced by the env-gated overlay described in
`experiments/2026-12-17-routing-sample/README.md`, one line per sampled
layer per sampled decode step:

  [route_stats] step=123 rows=96 live_rows=96 layer=0 distinct=52 routes=576 \
      max=9 tiles16=61 b17_32=3 h1=22 h2=12 h3_4=9 h5_8=6 h9_16=2 \
      h17_32=3 h33_64=0 h65_128=0 h129p=0 [counts=<base64 uint16[384]>]

`tiles16` is sum_e ceil(count_e / 16), the current 16-row grouped-GEMM tile
work. `b17_32` counts experts with 17 <= count_e <= 32, each carrying two
16-row tiles today; `2 * b17_32 / tiles16` is the tile share a 17-32-row
kernel could address. `counts` is optional (SPARK_DS41F_ROUTE_STATS_FULL=1)
and is the exact little-endian uint16 per-expert route count array.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import statistics
import sys
from collections import defaultdict

BINS = (
    "h1",
    "h2",
    "h3_4",
    "h5_8",
    "h9_16",
    "h17_32",
    "h33_64",
    "h65_128",
    "h129p",
)
INT_KEYS = (
    "step",
    "rows",
    "live_rows",
    "layer",
    "distinct",
    "routes",
    "max",
    "tiles16",
    "b17_32",
    *BINS,
)
LINE_RE = re.compile(r"\[route_stats\]\s+(.*)$")


def parse_line(line: str) -> dict | None:
    match = LINE_RE.search(line)
    if not match:
        return None
    fields: dict[str, int | str] = {}
    for token in match.group(1).split():
        if "=" not in token:
            continue
        key, value = token.split("=", 1)
        if key in INT_KEYS:
            try:
                fields[key] = int(value)
            except ValueError:
                return None
        elif key == "counts":
            fields[key] = value
        else:
            return None
    if any(k not in fields for k in INT_KEYS):
        return None
    sample = {k: int(fields[k]) for k in INT_KEYS}
    if sample["tiles16"] <= 0 or sample["distinct"] < 0 or sample["routes"] < 0:
        return None
    if sum(sample[b] for b in BINS) != sample["distinct"]:
        return None
    if sample["b17_32"] != sample["h17_32"]:
        return None
    counts_b64 = fields.get("counts")
    if counts_b64 is not None:
        try:
            raw = base64.b64decode(counts_b64, validate=True)
        except Exception:
            return None
        if not raw or len(raw) % 2:
            return None
        counts = [
            int.from_bytes(raw[i : i + 2], "little") for i in range(0, len(raw), 2)
        ]
        if (
            sum(counts) != sample["routes"]
            or sum(1 for c in counts if c > 0) != sample["distinct"]
            or sum((c + 15) // 16 for c in counts) != sample["tiles16"]
            or sum(1 for c in counts if 17 <= c <= 32) != sample["b17_32"]
        ):
            return None
        sample["counts"] = counts
    return sample


def quantiles(values: list[float]) -> dict[str, float]:
    if not values:
        return {"mean": 0.0, "p50": 0.0, "p90": 0.0, "max": 0.0}
    ordered = sorted(values)
    n = len(ordered)
    p50 = statistics.median(ordered)
    p90 = ordered[min(n - 1, int(0.9 * (n - 1) + 0.999999))]
    return {
        "mean": round(statistics.fmean(ordered), 3),
        "p50": round(float(p50), 3),
        "p90": round(float(p90), 3),
        "max": round(float(ordered[-1]), 3),
    }


def summarise_group(samples: list[dict]) -> dict:
    if not samples:
        return {"samples": 0}
    band_tiles = sum(2 * s["b17_32"] for s in samples)
    total_tiles = sum(s["tiles16"] for s in samples)
    band_shares = [2 * s["b17_32"] / s["tiles16"] for s in samples]
    hist_totals = {b: sum(s[b] for s in samples) for b in BINS}
    distinct_total = sum(hist_totals.values())
    return {
        "samples": len(samples),
        "steps": len({s["step"] for s in samples}),
        "rows": quantiles([s["rows"] for s in samples]),
        "live_rows": quantiles([s["live_rows"] for s in samples]),
        "routes": quantiles([s["routes"] for s in samples]),
        "distinct": quantiles([s["distinct"] for s in samples]),
        "max_per_expert": quantiles([s["max"] for s in samples]),
        "tiles16": quantiles([s["tiles16"] for s in samples]),
        "band_experts_17_32": quantiles([s["b17_32"] for s in samples]),
        "band_tile_share_mean": round(statistics.fmean(band_shares), 6),
        "band_tile_share_pooled": round(band_tiles / total_tiles, 6),
        "expert_hist_pooled": {
            b: {
                "experts": hist_totals[b],
                "share": round(hist_totals[b] / distinct_total, 6)
                if distinct_total
                else 0.0,
            }
            for b in BINS
        },
    }


def row_bucket(rows: int) -> str:
    if rows <= 16:
        return "1-16"
    if rows <= 32:
        return "17-32"
    if rows <= 96:
        return "33-96"
    return ">96"


def summarise(samples: list[dict]) -> dict:
    by_layer: dict[int, list[dict]] = defaultdict(list)
    by_bucket: dict[str, list[dict]] = defaultdict(list)
    by_step: dict[int, list[dict]] = defaultdict(list)
    for s in samples:
        by_layer[s["layer"]].append(s)
        by_bucket[row_bucket(s["rows"])].append(s)
        by_step[s["step"]].append(s)
    layer_rows = {str(k): summarise_group(v) for k, v in sorted(by_layer.items())}
    bucket_rows = {k: summarise_group(v) for k, v in sorted(by_bucket.items())}
    step_summary = summarise_group(samples)
    return {
        "overall": step_summary,
        "by_rows_bucket": bucket_rows,
        "by_layer": layer_rows,
        "step_count": len(by_step),
    }


def self_test() -> int:
    # Step 1: 5 live rows + 1 padding row (6 rows, top-6 -> 30 routes).
    # Layer 0 counts 17, 7, 6 (hist 5_8 x2, 17_32 x1): tiles 2+1+1=4, band 2.
    # Layer 1 counts 20, 5, 5: tiles 2+1+1=4, band 2.
    step1_layer0 = {
        "step": 1,
        "rows": 6,
        "live_rows": 5,
        "layer": 0,
        "distinct": 3,
        "routes": 30,
        "max": 17,
        "tiles16": 4,
        "b17_32": 1,
        "h1": 0,
        "h2": 0,
        "h3_4": 0,
        "h5_8": 2,
        "h9_16": 0,
        "h17_32": 1,
        "h33_64": 0,
        "h65_128": 0,
        "h129p": 0,
    }
    step1_layer1 = dict(
        step1_layer0,
        layer=1,
        distinct=3,
        routes=30,
        max=20,
        b17_32=1,
        h5_8=2,
        h17_32=1,
    )
    # Step 2: layer 0 all experts <= 16, no band; tiles 2.
    step2_layer0 = {
        "step": 2,
        "rows": 12,
        "live_rows": 12,
        "layer": 0,
        "distinct": 2,
        "routes": 72,
        "max": 60,
        "tiles16": 2 + 4,  # counts 60 and 12 -> ceil(60/16)=4, ceil(12/16)=1 => 5
        "b17_32": 0,
        "h1": 0,
        "h2": 0,
        "h3_4": 0,
        "h5_8": 0,
        "h9_16": 1,
        "h17_32": 0,
        "h33_64": 0,
        "h65_128": 0,
        "h129p": 0,
    }
    # Correct tiles for counts 60 and 12 is 4 + 1 = 5.
    step2_layer0["tiles16"] = 5
    step2_layer0["h33_64"] = 1
    # Step 3: 24 rows (17-32 bucket), counts 60, 60, 24 -> tiles 4+4+2=10.
    step3_layer0 = dict(
        step2_layer0,
        step=3,
        rows=24,
        live_rows=24,
        distinct=3,
        routes=144,
        max=60,
        tiles16=10,
        b17_32=1,
        h9_16=0,
        h17_32=1,
        h33_64=2,
    )
    counts = [0] * 384
    counts[0], counts[1], counts[2] = 17, 7, 6
    counts_b64 = base64.b64encode(b"".join(c.to_bytes(2, "little") for c in counts)).decode()
    lines = [
        "(Worker_TP0) INFO [route_stats] "
        + " ".join(f"{k}={v}" for k, v in step1_layer0.items())
        + f" counts={counts_b64}",
        "(Worker_TP0) INFO [route_stats] "
        + " ".join(f"{k}={v}" for k, v in step1_layer1.items()),
        "(Worker_TP0) INFO [route_stats] "
        + " ".join(f"{k}={v}" for k, v in step2_layer0.items()),
        "(Worker_TP0) INFO [route_stats] "
        + " ".join(f"{k}={v}" for k, v in step3_layer0.items()),
        "malformed [route_stats] step=oops rows=1",
        "unrelated log line",
    ]
    parsed = [s for s in (parse_line(line) for line in lines) if s is not None]
    assert len(parsed) == 4, parsed
    assert parsed[0]["counts"][0:3] == [17, 7, 6]
    result = summarise(parsed)
    overall = result["overall"]
    assert overall["samples"] == 4
    assert result["step_count"] == 3
    assert overall["steps"] == 3
    assert overall["band_tile_share_pooled"] == round(6 / 23, 6), overall
    assert result["by_layer"]["0"]["band_tile_share_pooled"] == round(4 / 19, 6)
    assert result["by_rows_bucket"]["1-16"]["samples"] == 3
    assert result["by_rows_bucket"]["1-16"]["band_tile_share_pooled"] == round(
        4 / 13, 6
    )
    assert result["by_rows_bucket"]["17-32"]["samples"] == 1
    assert result["by_rows_bucket"]["17-32"]["band_tile_share_pooled"] == 0.2
    print("self-test PASS")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", help="log files; stdin when omitted")
    parser.add_argument("--json", dest="json_path", help="write summary JSON here")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    lines = []
    if args.files:
        for path in args.files:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                lines.extend(handle)
    else:
        lines = sys.stdin.readlines()
    samples = [s for s in (parse_line(line) for line in lines) if s is not None]
    if not samples:
        print("no [route_stats] lines found", file=sys.stderr)
        return 1
    result = summarise(samples)
    text = json.dumps(result, indent=2, sort_keys=True)
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
