#!/usr/bin/env python3
"""A minimal trace in the format this lineage's torch profiler writes, with known numbers, and a check
of analyze_trace.py against them.

usage: sample_trace.py --out DIR          writes sample-k1.json.gz and sample-k16.json.gz
       sample_trace.py --check            writes them to a temporary directory and checks the analyzer

Each sample holds four engine steps with the profiler's own event shape (ts and dur as strings,
ph X, cat kernel / gpu_memcpy / cuda_runtime / cpu_op / user_annotation, a step annotation
"execute_context_<reqs>(<tokens>)_generation_<reqs>(<tokens>)" per step):

- two decode steps of 100 us each on the step's stream 7: moe_grouped [0,40), gemm_mxfp8 [40,70),
  oneshot_allreduce [70,80), a 2 us gap, l2_prefetch [82,90), metadata_builder [90,100); beside the
  moe kernel a second l2_prefetch on stream 9 [10,30) (overlapping: owned by the moe kernel, which
  started first, and alone-time taken from the moe family);
- one prefill-only step of 120 us (gemm_mxfp8) and one mixed step of 80 us (moe, gemm), one DtoH
  memcpy on stream 7 and host spans (cuda_runtime, cpu_op) that must not enter the kernel union.

sample-k16 differs in one thing: each decode step's moe kernel lasts 100 us and its followers move
60 us later, so the step is 160 us; the prefill-only and mixed steps are unchanged and start later.

Expected for k1 (whole window, four steps): window 400 us, busy 396 us, idle 4 us in two gaps after
oneshot_allreduce; owned moe 120 us, dense GEMM 220 us, collectives 20 us, L2 prefetch 16 us (row sums
56 us), scheduler/metadata 20 us; alone moe 80 us. Under --decode-only: two steps, window 200 us,
busy 196 us, three kernels (200 us) left out. k16 against k1 per step: window 520/4 = 130 us against
100 us, all of the +30 us in moe_grouped (60 us a step against 30).
"""
import argparse
import gzip
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_trace  # noqa: E402

DECODE = [  # (name, stream, start, end) inside a 100 us decode step
    ("moe_grouped_fp8_fp4_gemm_kernel", 7, 0, 40),
    ("l2_prefetch_kernel", 9, 10, 30),
    ("gemm_mxfp8_kernel", 7, 40, 70),
    ("oneshot_allreduce_kernel", 7, 70, 80),
    ("l2_prefetch_kernel", 7, 82, 90),
    ("metadata_builder_kernel", 7, 90, 100),
]


def events(moe_us: int) -> list[dict]:
    """The sample's events: a decode step is moe_us + 60 us long (its kernels and the 2 us gap)."""
    out: list[dict] = []

    def span(category: str, name: str, pid, tid, start: float, end: float, stream=None, extra=None):
        event = {"ph": "X", "cat": category, "name": name, "pid": pid, "tid": tid,
                 "ts": f"{start:.3f}", "dur": f"{end - start:.3f}", "args": dict(extra or {})}
        if stream is not None:
            event["args"]["stream"] = stream
        out.append(event)

    shift = moe_us - 40
    step_us = 100 + shift
    for index in range(2):
        base = index * step_us
        span("user_annotation", "execute_context_0(0)_generation_16(38)", 154, 154, base - 1, base + step_us + 1)
        for name, stream, start, end in DECODE:
            if start > 0:
                start, end = start + shift, end + shift
            else:
                end = moe_us
            span("cuda_runtime", "cudaLaunchKernel", 154, 154, base + start - 5, base + start, extra={"correlation": 1})
            span("cpu_op", "aten::empty", 154, 154, base + start - 6, base + start - 5)
            span("kernel", name, 0, stream, base + start, base + end, stream, {"correlation": 1})
        span("gpu_memcpy", "Memcpy DtoH (Device -> Pinned)", 0, 7, base + 95 + shift, base + 98 + shift)
    tail = 2 * step_us
    span("user_annotation", "execute_context_1(10)_generation_0(0)", 154, 154, tail - 1, tail + 120)
    span("kernel", "gemm_mxfp8_kernel", 0, 7, tail, tail + 120, 7)
    span("user_annotation", "execute_context_1(5)_generation_16(38)", 154, 154, tail + 119, tail + 201)
    span("kernel", "moe_grouped_fp8_fp4_gemm_kernel", 0, 7, tail + 120, tail + 160, 7)
    span("kernel", "gemm_mxfp8_kernel", 0, 7, tail + 160, tail + 200, 7)
    out.append({"ph": "M", "name": "process_name", "pid": 0, "tid": 0, "args": {"name": "VLLM::Worker_TP0"}})
    return out


def write(path: Path, moe_us: int) -> None:
    trace = {"schemaVersion": 1, "vllm_version": "0.sample", "host_name": "sample",
             "distributedInfo": {"rank": 0, "world_size": 4}, "traceName": path.name, "traceEvents": events(moe_us)}
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(trace, handle)


def close(actual, expected, what: str) -> bool:
    ok = actual is not None and abs(actual - expected) < 1e-9
    print(f"  {'ok ' if ok else 'BAD'} {what}: {actual!r} against {expected!r}")
    return ok


def check(directory: Path) -> int:
    families = analyze_trace.load_families(analyze_trace.DEFAULT_FAMILIES)
    write(directory / "sample-k1.json.gz", 40)
    write(directory / "sample-k16.json.gz", 100)
    report = analyze_trace.analyze(str(directory / "sample-k1.json.gz"), argparse.Namespace(steps=None, decode_only=False), families)
    good = True
    per, steps = report["per_step"], report["steps"]
    good &= steps["count"] == 4 and steps["decode"] == 2 and steps["mixed"] == 1 and steps["prefill_only"] == 1
    print(f"  {'ok ' if good else 'BAD'} steps {steps['count']} ({steps['source']}): decode {steps['decode']}, "
          f"mixed {steps['mixed']}, prefill-only {steps['prefill_only']}")
    good &= close(per["window_ms"], 0.100, "whole window per step ms")
    good &= close(per["busy_ms"], 0.099, "busy per step ms")
    good &= close(per["idle_ms"], 0.001, "idle per step ms")
    good &= close(per["launches"], 3.75, "launches per step")
    rows = report["families"]
    good &= close(rows["MoE grouped GEMM"]["owned_ms"], 0.030, "owned MoE grouped GEMM per step ms")
    good &= close(rows["MoE grouped GEMM"]["alone_ms"], 0.020, "alone MoE grouped GEMM per step ms")
    good &= close(rows["dense GEMM"]["owned_ms"], 0.055, "owned dense GEMM per step ms")
    good &= close(rows["collectives"]["owned_ms"], 0.005, "owned collectives per step ms")
    good &= close(rows["L2 prefetch"]["owned_ms"], 0.004, "owned L2 prefetch per step ms (overlap counts once)")
    good &= close(rows["L2 prefetch"]["sum_ms"], 0.014, "sum L2 prefetch per step ms (row sums)")
    good &= close(rows["scheduler/metadata"]["owned_ms"], 0.005, "owned scheduler/metadata per step ms")
    good &= close(sum(row["owned_ms"] for row in rows.values()), per["busy_ms"], "owned families add up to busy")
    gaps = {row["before"]: row for row in report["gaps"]}
    good &= close(gaps["oneshot_allreduce_kernel"]["idle_ms"], 0.001, "gap after oneshot_allreduce per step ms")
    good &= gaps["oneshot_allreduce_kernel"]["count"] == 2
    good &= close(report["memcpy"]["sum_ms"], 0.0015, "memcpy per step ms (outside the union)")
    good &= report["memcpy"]["count"] == 2
    good &= report["kernels"][0]["name"] == "gemm_mxfp8_kernel" and close(report["kernels"][0]["owned_ms"], 0.055, "top kernel by owned time")
    decode = analyze_trace.analyze(str(directory / "sample-k1.json.gz"), argparse.Namespace(steps=None, decode_only=True), families)
    good &= decode["steps"]["count"] == 2 and decode["excluded"]["kernels"] == 3 and decode["window"]["launches"] == 12
    print(f"  {'ok ' if good else 'BAD'} --decode-only: steps {decode['steps']['count']}, left out "
          f"{decode['excluded']['kernels']} kernels ({decode['excluded']['sum_us']:.0f} us)")
    good &= close(decode["per_step"]["window_ms"], 0.100, "decode-only window per step ms")
    good &= close(decode["per_step"]["busy_ms"], 0.098, "decode-only busy per step ms")
    good &= close(decode["per_step"]["idle_ms"], 0.002, "decode-only idle per step ms")
    good &= close(decode["families"]["MoE grouped GEMM"]["owned_ms"], 0.040, "decode-only owned MoE per step ms")
    good &= decode["window"]["launches"] == 12
    other = analyze_trace.analyze(str(directory / "sample-k16.json.gz"), argparse.Namespace(steps=None, decode_only=False), families)
    kernels = {row["name"]: row for row in other["kernels"]}
    good &= close(kernels["moe_grouped_fp8_fp4_gemm_kernel"]["owned_ms"], 0.060, "k16 owned moe per step ms")
    good &= close(other["per_step"]["window_ms"], 0.130, "k16 window per step ms")
    forced = analyze_trace.analyze(str(directory / "sample-k16.json.gz"), argparse.Namespace(steps=8, decode_only=False), families)
    good &= forced["steps"]["source"] == "--steps" and close(forced["per_step"]["window_ms"], 0.065, "--steps override")
    print("  " + ("PASS" if good else "FAIL"))
    return 0 if good else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", help="write the two samples here")
    parser.add_argument("--check", action="store_true", help="check analyze_trace.py against the samples")
    args = parser.parse_args()
    if not args.out and not args.check:
        parser.error("pass --out DIR or --check")
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        write(out / "sample-k1.json.gz", 40)
        write(out / "sample-k16.json.gz", 100)
        print(f"wrote {out / 'sample-k1.json.gz'} and {out / 'sample-k16.json.gz'}")
    if args.check:
        with tempfile.TemporaryDirectory() as directory:
            return check(Path(directory))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
