#!/usr/bin/env python3
"""The steps of one rank's trace by kind (window B, 2026-12-01): how long the decode steps of the load's
full stream count took, and what the restart prefills (mixed steps) beside them cost, on the GPU and on
the host.

usage: step_kinds.py TRACE --streams N [--longest 16] [--json OUT]

A closed-loop client restarts a stream every --max-tokens tokens; the engine schedules that restart's
prefill into a step that also decodes the other streams (an annotation execute_context_<reqs>(<tokens>)
_generation_<reqs>(<tokens>) with context tokens above 0: a "mixed" step). This lists, per trace, the
steps by kind with their count, their period (annotation start to the next annotation's start, ms),
the kernel union inside those spans (GPU busy) and the remainder (GPU idle: the host), and the share
of the trace window each kind took; then the mixed steps one by one, longest first. The steady decode
step is the full-N row; the restarts' cost is the mixed rows' time above a decode step, split into GPU
work and host wait.
"""
from __future__ import annotations

import argparse
import bisect
import gzip
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

STEP = re.compile(r"execute_context_(\d+)\((\d+)\)_generation_(\d+)\((\d+)\)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("trace")
    parser.add_argument("--streams", type=int, required=True)
    parser.add_argument("--longest", type=int, default=16, help="mixed steps to list one by one")
    parser.add_argument("--json", default=None)
    args = parser.parse_args()
    opener = gzip.open if args.trace.endswith(".gz") else open
    with opener(args.trace, "rt", encoding="utf-8") as handle:
        events = json.load(handle)["traceEvents"]
    steps = sorted((float(e["ts"]), float(e["ts"]) + float(e["dur"]), e["name"]) for e in events
                   if e.get("ph") == "X" and e.get("cat") == "user_annotation" and STEP.search(e.get("name", "")))
    kernels = sorted((float(e["ts"]), float(e["ts"]) + float(e["dur"])) for e in events
                     if e.get("ph") == "X" and e.get("cat") == "kernel" and e.get("dur"))
    kernel_starts = [start for start, _end in kernels]
    window_ms = (steps[-1][1] - steps[0][0]) / 1000.0 if steps else 0.0
    n = args.streams
    rows = []
    for index, (start, end, name) in enumerate(steps):
        match = STEP.search(name)
        context, context_tokens, generation, generation_tokens = (int(match.group(i)) for i in (1, 2, 3, 4))
        finish = steps[index + 1][0] if index + 1 < len(steps) else end
        if generation == 0:
            kind = "prefill-only"
        elif context > 0:
            kind = f"mixed: prefill of {context} request(s), {context_tokens} tokens, beside {generation} decoding"
        elif generation == n:
            kind = f"decode, full {n} streams"
        else:
            kind = f"decode, {generation} stream(s)"
        busy, last_end, position = 0.0, start, bisect.bisect_left(kernel_starts, start)
        while position < len(kernels) and kernels[position][0] < finish:
            begin, stop = kernels[position]
            if stop > last_end:
                busy += min(stop, finish) - max(begin, last_end)
                last_end = stop
            position += 1
        rows.append({"period_ms": (finish - start) / 1000.0, "context": context, "context_tokens": context_tokens,
                     "generation": generation, "generation_tokens": generation_tokens, "kind": kind,
                     "busy_ms": busy / 1000.0, "idle_ms": (finish - start) / 1000.0 - busy / 1000.0})
    groups: dict[str, list] = defaultdict(list)
    for row in rows:
        groups["mixed (a restart's prefill beside the decode)" if row["kind"].startswith("mixed") else row["kind"]].append(row)
    out = {"trace": args.trace, "streams": n, "window_ms": window_ms, "steps": len(rows), "kinds": [], "mixed": []}
    print(f"trace: {args.trace}")
    print(f"steps {len(rows)} over {window_ms:.0f} ms; by kind (period = annotation start to the next step's start; "
          f"GPU busy = kernel union inside it):")
    print(f"  {'steps':>5}  {'period ms':>10}  {'median':>7}  {'min':>6}  {'max':>7}  {'GPU busy':>9}  {'GPU idle':>9}  {'share':>6}  kind")
    for kind, items in sorted(groups.items(), key=lambda item: -sum(row["period_ms"] for row in item[1])):
        periods = [row["period_ms"] for row in items]
        share = sum(periods) / window_ms if window_ms else 0.0
        out["kinds"].append({"kind": kind, "steps": len(items), "mean_ms": statistics.mean(periods), "median_ms": statistics.median(periods),
                             "min_ms": min(periods), "max_ms": max(periods), "busy_ms": sum(row["busy_ms"] for row in items),
                             "idle_ms": sum(row["idle_ms"] for row in items), "share": share})
        print(f"  {len(items):>5}  {statistics.mean(periods):>10.1f}  {statistics.median(periods):>7.1f}  {min(periods):>6.1f}  "
              f"{max(periods):>7.1f}  {sum(row['busy_ms'] for row in items) / 1000:>8.2f}s  {sum(row['idle_ms'] for row in items) / 1000:>8.2f}s  "
              f"{100 * share:>5.1f}%  {kind}")
    mixed = [row for row in rows if row["kind"].startswith("mixed")]
    if mixed:
        print(f"mixed steps one by one, longest first (top {min(args.longest, len(mixed))} of {len(mixed)}):")
        print(f"  {'context':>8} {'gen':>4} {'span ms':>8} {'GPU busy':>9} {'GPU idle':>9}  step")
        for row in sorted(mixed, key=lambda row: -row["period_ms"])[: args.longest]:
            out["mixed"].append(row)
            print(f"  {row['context_tokens']:>8} {row['generation']:>4} {row['period_ms']:>8.1f} {row['busy_ms']:>9.1f} {row['idle_ms']:>9.1f}  {row['kind']}")
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
