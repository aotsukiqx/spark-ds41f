#!/usr/bin/env python3
"""memwatch_sum.py OUT.csv : the lowest MemAvailable (GiB) a node reached and the highest GPU temperature (C) a node
reached in a memwatch file."""
import csv, sys, collections
low = collections.defaultdict(lambda: float("inf")); high = collections.defaultdict(lambda: -1.0); rows = 0
for r in csv.DictReader(open(sys.argv[1])):
    if not r.get("memavail_gib"): continue
    rows += 1; low[r["node"]] = min(low[r["node"]], float(r["memavail_gib"]))
    if r.get("gpu_c"): high[r["node"]] = max(high[r["node"]], float(r["gpu_c"]))
print(f"rows {rows}")
for n in sorted(low): print(f"{n}: lowest MemAvailable {low[n]:.2f} GiB, highest GPU {high[n]:.0f} C")
