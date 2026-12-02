#!/usr/bin/env python3
"""Families per step by step length, within one rank's trace (window B, 2026-12-01).

usage: steps_by_span.py TRACE [--families FILE] [--min-requests N] [--buckets 60,100,160] [--json OUT]

analyze_trace.py averages every step of a trace. A c16-k1 run has two kinds of step at the same
sixteen streams and the same 96 scheduled tokens: the lockstep steps of its first request (every stream
on the same token of the same text) and the drift steps once the streams have restarted at different
times (sixteen different positions of that text). This splits the trace's decode steps of at least
--min-requests generation requests into buckets by their own length (first to last kernel inside the
step annotation, ms), and prints per bucket the number of steps, the mean length, and every family's
owned ms per step (the same sweep as analyze_trace.py: each instant to the running kernel that started
first). Never quote cuda_runtime or cpu_op spans from a profiled trace as host cost.
"""
from __future__ import annotations

import argparse
import bisect
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("analyze_trace", HERE / "analyze_trace.py")
analyze_trace = importlib.util.module_from_spec(spec)
sys.modules["analyze_trace"] = analyze_trace
spec.loader.exec_module(analyze_trace)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("trace")
    parser.add_argument("--families", default=str(analyze_trace.DEFAULT_FAMILIES))
    parser.add_argument("--min-requests", type=int, default=0)
    parser.add_argument("--buckets", default="60,100,160", help="upper edges in ms; the last bucket is open")
    parser.add_argument("--json", default=None)
    args = parser.parse_args()
    families = analyze_trace.load_families(args.families)
    extracted = analyze_trace.extract(analyze_trace.read_trace(args.trace))
    annotations = extracted["annotations"]
    kernels = extracted["kernels"]
    edges = [float(value) for value in args.buckets.split(",")]
    bounds = []
    for index, (start, end, context, generation) in enumerate(annotations):
        finish = annotations[index + 1][0] if index + 1 < len(annotations) else end
        bounds.append((start, finish, context, generation))
    groups: dict[int, list] = defaultdict(list)
    spans: dict[int, list] = defaultdict(list)
    labels = [f"< {edge:g} ms" for edge in edges] + [f">= {edges[-1]:g} ms"]
    kept = {index: (start, finish, generation) for index, (start, finish, context, generation) in enumerate(bounds)
            if context == 0 and generation >= max(args.min_requests, 1)}
    order = sorted(kept, key=lambda index: kept[index][0])
    starts = [kept[index][0] for index in order]
    per_step: dict[int, list] = defaultdict(list)
    for start, end, name, stream in kernels:
        position = bisect.bisect_right(starts, start) - 1
        if position < 0:
            continue
        index = order[position]
        if start < kept[index][1]:
            per_step[index].append((start, end, name, stream))
    for index, group in per_step.items():
        span_ms = (max(end for _s, end, _n, _st in group) - min(start for start, _e, _n, _st in group)) / 1000.0
        bucket = next((i for i, edge in enumerate(edges) if span_ms < edge), len(edges))
        groups[bucket].extend(group)
        spans[bucket].append(span_ms)
    out = {"trace": args.trace, "min_requests": args.min_requests, "kept_steps": len(kept), "steps_with_kernels": len(per_step),
           "annotation_names": extracted["annotation_names"], "buckets": []}
    print(f"trace: {args.trace}")
    print(f"decode steps of at least {args.min_requests} generation requests: {len(kept)} ({len(per_step)} with kernels); "
          f"buckets by step length: {', '.join(labels)}")
    all_families = set()
    for bucket in sorted(groups):
        group = sorted(groups[bucket])
        result = analyze_trace.sweep(group, families)
        count = float(len(spans[bucket]))
        sums: dict[str, float] = defaultdict(float)
        for start, end, name, _stream in group:
            sums[families.of(name)] += end - start
        owned = {label: result["owned_family"].get(label, 0.0) / count / 1000.0 for label in sums}
        all_families.update(sums)
        row = {"bucket": labels[bucket], "steps": int(count), "mean_span_ms": sum(spans[bucket]) / count,
               "min_span_ms": min(spans[bucket]), "max_span_ms": max(spans[bucket]),
               "busy_ms": result["busy_us"] / count / 1000.0, "launches": len(group) / count,
               "owned_ms": owned, "sum_ms": {label: value / count / 1000.0 for label, value in sums.items()}}
        out["buckets"].append(row)
    print()
    print("steps per bucket, their own length and the kernel union:")
    print(f"  {'bucket':>10}  {'steps':>5}  {'span ms':>8}  {'min':>6}  {'max':>6}  {'busy ms':>8}  {'launches':>8}")
    for row in out["buckets"]:
        print(f"  {row['bucket']:>10}  {row['steps']:>5}  {row['mean_span_ms']:>8.1f}  {row['min_span_ms']:>6.1f}  "
              f"{row['max_span_ms']:>6.1f}  {row['busy_ms']:>8.1f}  {row['launches']:>8.1f}")
    print()
    print("families by owned ms per step (each instant to the running kernel that started first):")
    print("  " + f"{'family':<30}" + "".join(f"{row['bucket']:>14}" for row in out["buckets"]))
    for label in sorted(all_families, key=lambda name: -(out["buckets"][-1]["owned_ms"].get(name, 0.0) if out["buckets"] else 0.0)):
        print("  " + f"{label:<30}" + "".join(f"{row['owned_ms'].get(label, 0.0):>14.3f}" for row in out["buckets"]))
    if out["buckets"]:
        first, last = out["buckets"][0], out["buckets"][-1]
        print()
        print(f"Δ per step, {last['bucket']} minus {first['bucket']} (steps {last['steps']} against {first['steps']}):")
        deltas = sorted(((label, last["owned_ms"].get(label, 0.0) - first["owned_ms"].get(label, 0.0)) for label in all_families),
                        key=lambda item: -item[1])
        print(f"  {'Δ ms/step':>10}  {first['bucket']:>12}  {last['bucket']:>12}  family")
        for label, delta in deltas:
            print(f"  {delta:>10.3f}  {first['owned_ms'].get(label, 0.0):>12.3f}  {last['owned_ms'].get(label, 0.0):>12.3f}  {label}")
        total = sum(delta for _label, delta in deltas)
        print(f"  Σ kernel Δ {total:+.3f} against the span Δ {last['mean_span_ms'] - first['mean_span_ms']:+.3f} ms per step")
        out["delta_last_minus_first"] = {"kernels_ms": total, "span_ms": last["mean_span_ms"] - first["mean_span_ms"],
                                          "families": dict(deltas)}
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
