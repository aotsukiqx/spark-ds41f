#!/usr/bin/env python3
"""Where a decode step's wall time goes in one rank's torch profiler trace, and how two traces differ.

usage:
  analyze_trace.py TRACE [--steps N] [--decode-only] [--min-ms 0.05] [--top 12] [--count 12]
                                 [--families FILE] [--json OUT]
  analyze_trace.py --diff A B [--label A=B] [--steps N,M] [--decode-only] [--top 25]
                                 [--families FILE] [--json OUT]
  analyze_trace.py --inspect TRACE [--families FILE]

Adapted from experiments/2026-11-13-upstream-primitives/analyze_trace.py (branch site/spark-eb1a) to
the traces the 1129 line writes. What it keeps: kernels are merged into their union (overlapping
launches on different streams count once) and measured against the trace window itself, never
against a client-side wall time, and every idle gap is attributed to the kernel that ran last before
it. What it adds:

- kernel families (kernel-families.json, by name) with three times per family: the row sums, the
  "owned" time (each instant to the running kernel that started first, so the family owned times add
  up to the busy time exactly; the rule of experiments/2026-11-17-indexer-decode-share/busy_time.py)
  and the "alone" time (no kernel of another family running beside it);
- a step count from the trace itself: the engine's own step annotations
  (user_annotation "execute_context_<reqs>(<tokens>)_generation_<reqs>(<tokens>)", present in every
  trace this lineage wrote since 2026-09), else --steps, else a kernel that runs once a step;
  --decode-only keeps the kernels of decode steps alone and leaves prefill-only and mixed steps out;
- --diff: the two tables the 2026-12-01 window asks for (k1 against k16, ctx0 against ctx32K): every
  family and kernel by Δ ms per step, idle gaps by the kernel before them, and the sum check.

Never quote cuda_runtime or cpu_op spans from a profiled trace as host cost: the profiler inflates
them. gpu_memcpy time is reported beside the kernels and is not part of the union.
"""

from __future__ import annotations

import argparse
import gzip
import heapq
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_FAMILIES = HERE.parent / "kernel-families.json"
STEP_ANNOTATION = re.compile(r"^execute_context_(\d+)\((\d+)\)_generation_(\d+)\((\d+)\)")
# Kernels that ran once per engine step on the 1120 line (busy_time.py); counted when a trace has
# no step annotations at all.
STEP_KERNELS = ("mhc_post_collapse_kernel",)
METADATA_KEYS = ("vllm_version", "host_name", "distributedInfo", "traceName")


class Families:
    """Kernel names to families by the ordered patterns of kernel-families.json; the first wins."""

    def __init__(self, rules: list[tuple[re.Pattern[str], str]]) -> None:
        self.rules = rules
        self.cache: dict[str, str] = {}

    def of(self, name: str) -> str:
        family = self.cache.get(name)
        if family is None:
            family = next((label for pattern, label in self.rules if pattern.search(name)), "other")
            self.cache[name] = family
        return family


def load_families(path: str | Path) -> Families:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return Families([(re.compile(pattern), label) for pattern, label in document["rules"]])


def read_trace(path: str) -> dict:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def extract(trace: dict) -> dict:
    """The X events of a trace as sorted lists: kernels (start, end, name, stream), the engine's step
    annotations (start, end, context requests, generation requests), and gpu_memcpy (start, end, name)."""
    kernels: list[tuple[float, float, str, object]] = []
    annotations: list[tuple[float, float, int, int]] = []
    memcpy: list[tuple[float, float, str]] = []
    categories: Counter[str] = Counter()
    annotation_names: Counter[str] = Counter()
    for event in trace.get("traceEvents", []):
        if event.get("ph") != "X":
            continue
        category = str(event.get("cat"))
        categories[category] += 1
        duration = event.get("dur")
        if not duration:
            continue
        start = float(event["ts"])
        end = start + float(duration)
        name = str(event.get("name", "?"))
        if category == "kernel":
            kernels.append((start, end, name, (event.get("args") or {}).get("stream")))
        elif category == "gpu_memcpy":
            memcpy.append((start, end, name))
        elif category == "user_annotation":
            annotation_names[name] += 1
            match = STEP_ANNOTATION.match(name)
            if match:
                annotations.append((start, end, int(match.group(1)), int(match.group(3))))
    kernels.sort()
    annotations.sort()
    memcpy.sort()
    return {
        "kernels": kernels, "annotations": annotations, "memcpy": memcpy,
        "categories": dict(categories), "annotation_names": dict(annotation_names),
        "meta": {key: trace[key] for key in METADATA_KEYS if key in trace},
    }


def decode_only_groups(kernels: list, annotations: list, min_requests: int = 0) -> tuple[list[list], int, float]:
    """The kernels launched inside decode steps (context requests 0, generation requests above 0, and at
    least --min-requests when given), one list per step: a step owns the kernels that start from its
    annotation to the next step's (its own end for the last). Kernels outside any step and those of
    prefill-only, mixed or too-small steps are left out; their count and summed time come back with
    the groups. Without annotations everything is one group."""
    if not annotations:
        return [kernels], 0, 0.0
    bounds = []
    for index, (start, end, context, generation) in enumerate(annotations):
        finish = annotations[index + 1][0] if index + 1 < len(annotations) else end
        bounds.append((start, finish, context == 0 and generation > 0 and generation >= min_requests))
    groups: list[list] = [[] for entry in bounds if entry[2]]
    decode = [entry for entry in bounds if entry[2]]
    excluded, excluded_us = 0, 0.0
    for start, end, name, stream in kernels:
        step = next((entry for entry in bounds if entry[0] <= start < entry[1]), None)
        if step is None or not step[2]:
            excluded += 1
            excluded_us += end - start
        else:
            groups[decode.index(step)].append((start, end, name, stream))
    return [group for group in groups if group], excluded, excluded_us


def merge_sweeps(sweeps: list[dict]) -> dict:
    """Sweeps of several windows (the decode steps under --decode-only) added up."""
    if len(sweeps) == 1:
        return sweeps[0]
    out = {"busy_us": 0.0, "owned_kernel": defaultdict(float), "owned_family": defaultdict(float),
           "alone_family": defaultdict(float), "gaps": defaultdict(lambda: [0.0, 0.0])}
    for result in sweeps:
        out["busy_us"] += result["busy_us"]
        for key in ("owned_kernel", "owned_family", "alone_family"):
            for name, value in result[key].items():
                out[key][name] += value
        for name, (total, count) in result["gaps"].items():
            out["gaps"][name][0] += total
            out["gaps"][name][1] += count
    out["gaps"] = {name: tuple(value) for name, value in out["gaps"].items()}
    return dict(out)


def sweep(kernels: list, families: Families) -> dict:
    """One pass over the sorted kernel intervals: the union (busy), each kernel's and family's owned
    and alone time, and the idle gaps by the kernel that ran last before each of them."""
    events: list[tuple[float, int, int]] = []
    for index, (start, end, _name, _stream) in enumerate(kernels):
        events.append((start, 0, index))
        events.append((end, 1, index))
    events.sort()
    running: dict[int, int] = {}
    starts: list[tuple[float, int]] = []  # heap of (start, index): its root is the kernel that started first
    ended: set[int] = set()
    owned_kernel: dict[str, float] = defaultdict(float)
    owned_family: dict[str, float] = defaultdict(float)
    alone_family: dict[str, float] = defaultdict(float)
    gaps: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])  # name -> [us, count]
    busy = 0.0
    last: str | None = None
    in_gap = False
    previous: float | None = None
    for time, kind, index in events:
        if previous is not None and time > previous:
            slice_us = time - previous
            if running:
                while starts and starts[0][1] in ended:
                    heapq.heappop(starts)
                name = kernels[starts[0][1]][2]
                family = families.of(name)
                owned_kernel[name] += slice_us
                owned_family[family] += slice_us
                busy += slice_us
                if len(running) == 1:
                    alone_family[family] += slice_us
                in_gap = False
            else:
                if not in_gap:
                    gaps[last][1] += 1
                    in_gap = True
                gaps[last][0] += slice_us
        if kind == 0:
            running[index] = 1
            heapq.heappush(starts, (kernels[index][0], index))
        else:
            running.pop(index, None)
            ended.add(index)
            last = kernels[index][2]
        previous = time
    return {
        "busy_us": busy,
        "owned_kernel": dict(owned_kernel), "owned_family": dict(owned_family),
        "alone_family": dict(alone_family),
        "gaps": {name: tuple(value) for name, value in gaps.items() if name is not None},
    }


def step_count(extracted: dict, requested: float | None, decode_only: bool, min_requests: int = 0) -> tuple[float | None, str, dict]:
    """The steps in the window: --steps when given, else the trace's step annotations (decode steps
    only under --decode-only, of at least --min-requests generation requests), else a kernel that runs
    once a step, else none."""
    annotations = extracted["annotations"]
    decode = sum(1 for item in annotations if item[2] == 0 and item[3] > 0 and item[3] >= min_requests)
    mixed = sum(1 for item in annotations if item[2] > 0 and item[3] > 0)
    prefill = sum(1 for item in annotations if item[3] == 0)
    detail = {"decode": decode, "mixed": mixed, "prefill_only": prefill}
    if requested:
        return requested, "--steps", detail
    if annotations:
        return (decode if decode_only else len(annotations)), "step annotations", detail
    counts = Counter(name for _start, _end, name, _stream in extracted["kernels"])
    for name in STEP_KERNELS:
        if counts.get(name):
            detail[f"{name} launches"] = counts[name]
            return counts[name], f"step kernel {name}", detail
    return None, "none", detail


def analyze(path: str, args: argparse.Namespace, families: Families) -> dict:
    min_requests = getattr(args, "min_requests", 0)  # sample_trace.py's checks build their own Namespace
    extracted = extract(read_trace(path))
    all_kernels = extracted["kernels"]
    if not all_kernels:
        raise SystemExit(f"{path}: no kernel events")
    report: dict = {
        "trace": path, "meta": extracted["meta"], "categories": extracted["categories"],
        "annotation_names": extracted["annotation_names"],
        "window": {
            "first_ts": all_kernels[0][0], "window_us": all_kernels[-1][1] - all_kernels[0][0],
            "launches": len(all_kernels),
            "streams": len({stream for _start, _end, _name, stream in all_kernels}),
        },
        "decode_only": bool(args.decode_only),
    }
    # Under --decode-only the window is the decode steps' own spans added up (first to last kept
    # kernel of each step), and each step is swept alone: the time of the steps left out is neither
    # busy nor idle here.
    groups, excluded, excluded_us = ([all_kernels], 0, 0.0)
    if args.decode_only:
        groups, excluded, excluded_us = decode_only_groups(all_kernels, extracted["annotations"], min_requests)
        report["excluded"] = {"kernels": excluded, "sum_us": excluded_us, "min_requests": min_requests}
        if not groups:
            raise SystemExit(f"{path}: no kernel inside a decode step")
    kernels = [kernel for group in groups for kernel in group]
    window_us = sum(group[-1][1] - group[0][0] for group in groups)
    report["window"].update(window_us=window_us, launches=len(kernels))
    steps, source, detail = step_count(extracted, args.steps, args.decode_only, min_requests)
    report["steps"] = {"count": steps, "source": source, **detail}
    result = merge_sweeps([sweep(group, families) for group in groups])
    sums_kernel: dict[str, float] = defaultdict(float)
    counts_kernel: Counter[str] = Counter()
    for start, end, name, _stream in kernels:
        sums_kernel[name] += end - start
        counts_kernel[name] += 1
    families_sum: dict[str, float] = defaultdict(float)
    families_launches: Counter[str] = Counter()
    for name, total in sums_kernel.items():
        families_sum[families.of(name)] += total
        families_launches[families.of(name)] += counts_kernel[name]
    idle_us = window_us - result["busy_us"]
    per = lambda us: (us / steps / 1000.0) if steps else None  # noqa: E731 - ms per step
    report.update({
        "per_step": {
            "window_ms": per(window_us), "busy_ms": per(result["busy_us"]), "idle_ms": per(idle_us),
            "launches": (len(kernels) / steps) if steps else None,
        },
        "idle_share": idle_us / window_us,
        "families": {
            label: {
                "sum_ms": per(families_sum[label]), "owned_ms": per(result["owned_family"].get(label, 0.0)),
                "alone_ms": per(result["alone_family"].get(label, 0.0)),
                "launches": (families_launches[label] / steps) if steps else None,
            }
            for label in sorted(families_sum)
        },
        "kernels": sorted(
            (
                {
                    "name": name, "family": families.of(name), "launches": counts_kernel[name],
                    "sum_ms": per(total), "owned_ms": per(result["owned_kernel"].get(name, 0.0)),
                }
                for name, total in sums_kernel.items()
            ),
            key=lambda row: -(row["owned_ms"] or 0.0),
        ),
        "gaps": sorted(
            (
                {
                    "before": name, "family": families.of(name), "count": int(count),
                    "idle_ms": per(total), "per_step": (count / steps) if steps else None,
                }
                for name, (total, count) in result["gaps"].items()
            ),
            key=lambda row: -(row["idle_ms"] or 0.0),
        ),
        "memcpy": {
            "count": len(extracted["memcpy"]),
            "sum_ms": per(sum(end - start for start, end, _name in extracted["memcpy"])),
        },
    })
    return report


def fmt(value, width: int = 10, digits: int = 3) -> str:
    if value is None:
        return " " * (width - 1) + "-"
    return f"{value:{width}.{digits}f}"


def print_report(report: dict, args: argparse.Namespace) -> None:
    meta = report["meta"]
    distributed = meta.get("distributedInfo") or {}
    print(f"trace: {report['trace']}")
    print(f"  vllm {meta.get('vllm_version', '?')} on {meta.get('host_name', '?')}, "
          f"rank {distributed.get('rank', '?')} of {distributed.get('world_size', '?')}; events: "
          + ", ".join(f"{key}={value}" for key, value in sorted(report["categories"].items())))
    if report["annotation_names"]:
        print("  step annotations: " + ", ".join(f"{count} x {name[:60]}" for name, count in
                                                 sorted(report["annotation_names"].items(), key=lambda kv: -kv[1])[:6]))
    window = report["window"]
    steps = report["steps"]
    per = report["per_step"]
    print(f"window: {window['window_us'] / 1000:.1f} ms from the first kernel to the last; GPU busy (kernel union) "
          f"{per['busy_ms'] * steps['count']:.1f} ms, idle {per['idle_ms'] * steps['count']:.1f} ms "
          f"({100 * report['idle_share']:.2f} %); {window['launches']:,} launches on {window['streams']} streams"
          + (f"; --decode-only left out {report['excluded']['kernels']:,} kernels "
             f"({report['excluded']['sum_us'] / 1000:.1f} ms)" if report["decode_only"] else ""))
    if steps["count"] is None:
        print("steps: none found (no step annotation, no --steps, no step kernel): per-step numbers need --steps")
        return
    print(f"steps: {steps['count']:g} from {steps['source']} "
          f"(decode {steps['decode']}, mixed {steps['mixed']}, prefill-only {steps['prefill_only']})")
    print(f"per step: window {per['window_ms']:.2f} ms, busy {per['busy_ms']:.2f} ms, idle {per['idle_ms']:.2f} ms, "
          f"{per['launches']:.1f} launches; memcpy {report['memcpy']['sum_ms']:.3f} ms over "
          f"{report['memcpy']['count'] / steps['count']:.1f} copies (not in the union)")
    print("families per step (owned: each instant to the kernel that started first, so owned adds up to busy; "
          "sum: row sums; alone: no other family running):")
    print(f"  {'owned ms':>9}  {'sum ms':>9}  {'alone ms':>9}  {'launches':>8}  {'busy':>6}  family")
    for label, row in sorted(report["families"].items(), key=lambda item: -(item[1]["owned_ms"] or 0.0)):
        share = 100 * row["owned_ms"] / per["busy_ms"] if per["busy_ms"] else 0.0
        print(f"  {fmt(row['owned_ms'], 9)}  {fmt(row['sum_ms'], 9)}  {fmt(row['alone_ms'], 9)}  "
              f"{fmt(row['launches'], 8, 1)}  {share:5.1f} %  {label}")
    print(f"kernels per step by owned time (top {args.count}):")
    print(f"  {'owned ms':>9}  {'sum ms':>9}  {'launches':>8}  family / kernel")
    for row in report["kernels"][:args.count]:
        print(f"  {fmt(row['owned_ms'], 9)}  {fmt(row['sum_ms'], 9)}  {fmt(row['launches'] / steps['count'], 8, 1)}  "
              f"[{row['family']}] {row['name'][:100]}")
    print(f"idle gaps of at least {args.min_ms} ms, by the kernel that ran last before the gap (top {args.top}):")
    print(f"  {'idle ms':>9}  {'gaps/step':>9}  {'mean us':>8}  kernel before the gap")
    shown = 0
    for row in report["gaps"]:
        if row["idle_ms"] * 1000 < args.min_ms:
            continue
        print(f"  {fmt(row['idle_ms'], 9)}  {fmt(row['per_step'], 9, 3)}  "
              f"{fmt(1000 * row['idle_ms'] / row['count'] if row['count'] else None, 8, 1)}  "
              f"[{row['family']}] {row['before'][:90]}")
        shown += 1
        if shown >= args.top:
            break
    if not shown:
        print("  (none)")


def delta_table(rows: list[dict], top: int, key_a: str, key_b: str) -> tuple[list[dict], dict | None]:
    """Rows sorted by Δ (B - A) per step, the top by |Δ| kept and the rest summed into one row."""
    rows = sorted(rows, key=lambda row: -(abs(row[key_b] - row[key_a]) if row[key_a] is not None and row[key_b] is not None else 0.0))
    if len(rows) <= top:
        return rows, None
    rest = rows[top:]
    return rows[:top], rest


def print_diff(a: dict, b: dict, label_a: str, label_b: str, top: int) -> dict:
    sa, sb = a["steps"]["count"], b["steps"]["count"]
    if not sa or not sb:
        raise SystemExit("both traces need a step count (annotations, --steps or a step kernel)")
    pa, pb = a["per_step"], b["per_step"]
    print(f"diff: A = {label_a} ({a['trace']}), steps {sa:g} from {a['steps']['source']}")
    print(f"      B = {label_b} ({b['trace']}), steps {sb:g} from {b['steps']['source']}")
    print("per step:            A          B          Δ")
    for name, key in (("window ms", "window_ms"), ("busy ms", "busy_ms"), ("idle ms", "idle_ms")):
        print(f"  {name:<12} {fmt(pa[key], 10):>10}  {fmt(pb[key], 10):>10}  {fmt(pb[key] - pa[key], 10):>10}")
    print(f"  {'launches':<12} {fmt(pa['launches'], 10, 1):>10}  {fmt(pb['launches'], 10, 1):>10}  "
          f"{fmt(pb['launches'] - pa['launches'], 10, 1):>10}")
    out: dict = {"a": label_a, "b": label_b}
    # Families by owned time.
    rows = []
    for label in sorted(set(a["families"]) | set(b["families"])):
        ra, rb = a["families"].get(label, {}), b["families"].get(label, {})
        rows.append({
            "family": label, "a_owned": ra.get("owned_ms") or 0.0, "b_owned": rb.get("owned_ms") or 0.0,
            "a_launches": ra.get("launches"), "b_launches": rb.get("launches"),
            "a_sum": ra.get("sum_ms") or 0.0, "b_sum": rb.get("sum_ms") or 0.0,
        })
    rows.sort(key=lambda row: -(row["b_owned"] - row["a_owned"]))
    print("families by owned ms per step, Δ sorted (B - A):")
    print(f"  {'Δ ms/step':>10}  {'A owned':>9}  {'B owned':>9}  {'Δ launches':>10}  {'A sum':>9}  {'B sum':>9}  family")
    for row in rows:
        delta_l = None if row["a_launches"] is None or row["b_launches"] is None else row["b_launches"] - row["a_launches"]
        print(f"  {fmt(row['b_owned'] - row['a_owned'], 10):>10}  {fmt(row['a_owned'], 9)}  {fmt(row['b_owned'], 9)}  "
              f"{fmt(delta_l, 10, 1)}  {fmt(row['a_sum'], 9)}  {fmt(row['b_sum'], 9)}  {row['family']}")
    out["families"] = rows
    # Kernels by owned time.
    ka = {row["name"]: row for row in a["kernels"]}
    kb = {row["name"]: row for row in b["kernels"]}
    rows = []
    for name in set(ka) | set(kb):
        ra, rb = ka.get(name), kb.get(name)
        rows.append({
            "name": name, "family": (ra or rb)["family"],
            "a_owned": (ra["owned_ms"] if ra else 0.0) or 0.0, "b_owned": (rb["owned_ms"] if rb else 0.0) or 0.0,
            "a_launches": ra["launches"] / sa if ra else 0.0, "b_launches": rb["launches"] / sb if rb else 0.0,
        })
    kept, rest = delta_table(rows, top, "a_owned", "b_owned")
    print(f"kernels by owned ms per step, Δ sorted (top {top}; the rest summed):")
    print(f"  {'Δ ms/step':>10}  {'A owned':>9}  {'B owned':>9}  {'A/step':>8}  {'B/step':>8}  family / kernel")
    for row in kept:
        print(f"  {fmt(row['b_owned'] - row['a_owned'], 10):>10}  {fmt(row['a_owned'], 9)}  {fmt(row['b_owned'], 9)}  "
              f"{fmt(row['a_launches'], 8, 1)}  {fmt(row['b_launches'], 8, 1)}  [{row['family']}] {row['name'][:88]}")
    if rest:
        a_rest = sum(row["a_owned"] for row in rest)
        b_rest = sum(row["b_owned"] for row in rest)
        print(f"  {fmt(b_rest - a_rest, 10):>10}  {fmt(a_rest, 9)}  {fmt(b_rest, 9)}  "
              f"{fmt(sum(row['a_launches'] for row in rest), 8, 1)}  {fmt(sum(row['b_launches'] for row in rest), 8, 1)}  "
              f"the other {len(rest)} kernels")
    out["kernels"] = kept
    # Idle gaps by the kernel before them.
    ga = {row["before"]: row for row in a["gaps"]}
    gb = {row["before"]: row for row in b["gaps"]}
    rows = []
    for name in set(ga) | set(gb):
        ra, rb = ga.get(name), gb.get(name)
        rows.append({
            "before": name, "family": (ra or rb)["family"],
            "a_idle": (ra["idle_ms"] if ra else 0.0) or 0.0, "b_idle": (rb["idle_ms"] if rb else 0.0) or 0.0,
            "a_per_step": (ra["per_step"] if ra else 0.0) or 0.0, "b_per_step": (rb["per_step"] if rb else 0.0) or 0.0,
        })
    rows.sort(key=lambda row: -(row["b_idle"] - row["a_idle"]))
    print("idle gaps per step by the kernel that ran last before them, Δ sorted (top 12):")
    print(f"  {'Δ ms/step':>10}  {'A idle':>9}  {'B idle':>9}  {'A gaps':>8}  {'B gaps':>8}  kernel before the gap")
    for row in rows[:12]:
        print(f"  {fmt(row['b_idle'] - row['a_idle'], 10):>10}  {fmt(row['a_idle'], 9)}  {fmt(row['b_idle'], 9)}  "
              f"{fmt(row['a_per_step'], 8, 3)}  {fmt(row['b_per_step'], 8, 3)}  [{row['family']}] {row['before'][:80]}")
    out["gaps"] = rows
    # The sum check: the kernel deltas and the idle delta add up to the window delta.
    kernel_delta = sum(row["b_owned"] - row["a_owned"] for row in out["kernels"]) + (
        sum(row["b_owned"] - row["a_owned"] for row in rest) if rest else 0.0)
    idle_delta = pb["idle_ms"] - pa["idle_ms"]
    window_delta = pb["window_ms"] - pa["window_ms"]
    out["check"] = {"kernels_ms": kernel_delta, "idle_ms": idle_delta, "window_ms": window_delta}
    print(f"check: Σ kernel Δ {kernel_delta:+.2f} + idle Δ {idle_delta:+.2f} = {kernel_delta + idle_delta:+.2f} "
          f"against the window Δ {window_delta:+.2f} ms per step")
    return out


def inspect(path: str, families: Families, min_requests: int = 0) -> None:
    """What a trace holds, so the step-count source and the family rules can be judged before analysis."""
    extracted = extract(read_trace(path))
    kernels = extracted["kernels"]
    meta = extracted["meta"]
    distributed = meta.get("distributedInfo") or {}
    print(f"trace: {path}")
    print(f"  vllm {meta.get('vllm_version', '?')} on {meta.get('host_name', '?')}, "
          f"rank {distributed.get('rank', '?')} of {distributed.get('world_size', '?')}; trace name {meta.get('traceName')}")
    print("  X events by category: " + ", ".join(f"{key}={value}" for key, value in sorted(extracted["categories"].items())))
    print(f"  {len(kernels):,} kernels, {(kernels[-1][1] - kernels[0][0]) / 1000:.1f} ms window, "
          f"streams {sorted({stream for _s, _e, _n, stream in kernels})}")
    if extracted["annotation_names"]:
        print("  user annotations: " + ", ".join(f"{count} x {name[:70]}" for name, count in
                                                 sorted(extracted["annotation_names"].items(), key=lambda kv: -kv[1])[:10]))
    else:
        print("  user annotations: none")
    steps, source, detail = step_count(extracted, None, False, min_requests)
    decode_steps, _, decode_detail = step_count(extracted, None, True, min_requests)
    print(f"  steps: {steps if steps is not None else 'none'} from {source} under --decode-only: {decode_steps}; {detail}; "
          f"decode steps of at least {min_requests} generation requests: {decode_detail['decode']}")
    counts = Counter(name for _start, _end, name, _stream in kernels)
    sums: dict[str, float] = defaultdict(float)
    for start, end, name, _stream in kernels:
        sums[name] += end - start
    print(f"  {len(counts)} kernel names; the top 25 by summed time (row sums, overlaps counted):")
    for name, total in sorted(sums.items(), key=lambda item: -item[1])[:25]:
        print(f"    {total / 1000:10.1f} ms {counts[name]:8d} x  [{families.of(name)}] {name[:90]}")
    others = [name for name in counts if families.of(name) == "other"]
    print(f"  {len(others)} names fall in 'other'" + (": " + ", ".join(sorted(others)[:12]) if others else ""))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("traces", nargs="*", help="TRACE, or A B with --diff")
    parser.add_argument("--diff", action="store_true", help="compare two traces per step")
    parser.add_argument("--inspect", action="store_true", help="describe one trace and stop")
    parser.add_argument("--label", default="A,B", help="--diff: names for the two traces (default A,B)")
    parser.add_argument("--steps", default=None,
                        help="steps in the window (one number, or A,B with --diff); overrides the trace's own count")
    parser.add_argument("--decode-only", action="store_true",
                        help="keep the kernels of decode steps alone (needs step annotations)")
    parser.add_argument("--min-requests", type=int, default=0,
                        help="with --decode-only: keep the decode steps of at least this many generation requests "
                             "(a run's ramp-down steps carry fewer streams than its load)")
    parser.add_argument("--min-ms", type=float, default=0.05, help="smallest idle gap to list, per step (default 0.05)")
    parser.add_argument("--top", type=int, default=12, help="gap rows to list / kernel rows in --diff (default 12)")
    parser.add_argument("--count", type=int, default=12, help="kernels to list per trace (default 12)")
    parser.add_argument("--families", default=str(DEFAULT_FAMILIES), help="kernel family rules (default: beside the script)")
    parser.add_argument("--json", default=None, help="write the analysis to this file")
    args = parser.parse_args(argv)
    families = load_families(args.families)
    if args.inspect:
        if len(args.traces) != 1:
            parser.error("--inspect takes one trace")
        inspect(args.traces[0], families, args.min_requests)
        return 0
    if args.diff:
        if len(args.traces) != 2:
            parser.error("--diff takes two traces")
        labels = re.split(r"[,=]", args.label)
        if args.steps:
            parts = args.steps.split(",")
            if len(parts) != 2:
                parser.error("--steps with --diff is A,B")
            steps = [float(part) if part else None for part in parts]
        else:
            steps = [None, None]
        first = argparse.Namespace(**{**vars(args), "steps": steps[0]})
        second = argparse.Namespace(**{**vars(args), "steps": steps[1]})
        a = analyze(args.traces[0], first, families)
        b = analyze(args.traces[1], second, families)
        out = print_diff(a, b, labels[0], labels[1] if len(labels) > 1 else "B", args.top)
        if args.json:
            Path(args.json).write_text(json.dumps({"a": a, "b": b, "diff": out}, indent=1) + "\n", encoding="utf-8")
        return 0
    if len(args.traces) != 1:
        parser.error("one trace, or two with --diff")
    if args.steps:
        args.steps = float(args.steps)
    report = analyze(args.traces[0], args, families)
    print_report(report, args)
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
