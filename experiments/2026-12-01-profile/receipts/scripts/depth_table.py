#!/usr/bin/env python3
"""Draft-depth screening table (window B, 2026-12-01): depths 2 and 3 against the depth-5 controls.

usage: depth_table.py --control RUN=SONAR_RESULT.json ... --arm PREFIX=RESULTS.json ... [--markdown]

--control names the depth-5 controls as raw Sonar results (the 2026-11-30 scan's a-k16 / b-ctx0 and the
2026-11-29 single-stream c1); --arm names the depth arms' results-<PREFIX>.json as depth_runs.py wrote
them (PREFIX = d2-b1, d2-b2, d3-b1, d3-b2; depth and boot parsed from the prefix). Prints one row per
run: step ms and interval, output tok/s and interval, tokens per step and per stream per step, accepted
per draft, draft tokens per draft (the verified rows), position survival, TTFT, against the control, then
the c16 k16 break-even: the speculative path at depth 5 is 62.2 ms (132.7 - 70.5, the no-speculation
floor of experiments/2026-11-30-step-attribution); with draft iterations per step I(d) (the engine's
spec_decode_num_drafts counter over the window's steps), a depth whose draft iterations take the share f
of that path saves 62.2 x f x (1 - I(d)/I(5)), so f = (step5 - step(d)) / (62.2 x (1 - I(d)/I(5))).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

FLOOR_K16 = 70.5  # ms, v1-k16 (no drafter), experiments/2026-11-30-step-attribution
BREAK_EVEN = {  # README of experiments/2026-12-01-draft-depth: the step a depth must not exceed
    ("k16", 3): 124.6, ("k16", 2): 114.1, ("k8", 3): 83.5, ("k8", 2): 76.5, ("c1", 3): 24.5, ("c1", 2): 22.4,
}


def sonar_result(path: Path) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    summary, workload = document["summary"], document["workload"]
    server, latency = summary["server"], summary["latency"]
    mean = lambda block: round(block["mean"], 3)
    return {
        "step_ms": round(1000 / server["steps_per_s"]["mean"], 2), "step_ci_pct": server["steps_per_s"].get("ci95_pct"),
        "out_tps": mean(summary["output_tps"]), "out_tps_ci_pct": summary["output_tps"].get("ci95_pct"),
        "tok_per_step": mean(server["output_tokens_per_step"]),
        "tok_per_stream_per_step": round(server["output_tokens_per_step"]["mean"] / workload["concurrency"], 3),
        "accepted_per_draft": mean(server["accepted_per_draft"]), "draft_tokens_per_draft": mean(server["draft_tokens_per_draft"]),
        "survival": [round(server[f"survival_at_{k}"]["mean"], 3) for k in range(5)],
        "ttft_p50_ms": round(latency["ttft_s"]["p50"] * 1000), "ttft_p99_ms": round(latency["ttft_s"]["p99"] * 1000),
        "per_stream_tps": mean(latency["per_user_tps"]), "requests": summary["requests"]["sent"], "failed": summary["requests"]["failed"],
    }


def pct(a: float, b: float) -> str:
    return f"{100 * (a / b - 1):+.1f} %"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--control", action="append", default=[], help="RUN=SONAR_RESULT.json (k16, k8, c1)")
    parser.add_argument("--arm", action="append", default=[], help="PREFIX=RESULTS.json")
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    controls = {}
    for item in args.control:
        run, path = item.split("=", 1)
        controls[run] = sonar_result(Path(path))
    arms = []
    for item in args.arm:
        prefix, path = item.split("=", 1)
        results = json.loads(Path(path).read_text(encoding="utf-8"))
        for label, entry in results["runs"].items():
            run = label.rsplit("-", 1)[1]
            if run in ("k16", "k8", "c1") and "step_ms" in entry:
                arms.append((prefix, run, entry))
    arms.sort(key=lambda row: (int(row[0][1]), row[0], {"k16": 0, "k8": 1, "c1": 2}.get(row[1], 9)))
    header = ("| Depth | Boot | Run | Step ms | ±% | Tok/s | ±% | Tok/step | Tok/stream/step | Accepted/draft | Draft tok/draft | "
              "Survival 0-4 | TTFT p50/p99 ms | Step vs 5 | Tok/s vs 5 | Break-even step | Max GPU C |")
    sep = "|" + "---:|" * 17
    rows = []
    for run, control in controls.items():
        rows.append(f"| 5 (control) | 11-30 | {run} | {control['step_ms']} | ±{control['step_ci_pct']:.1f} | {control['out_tps']} | "
                    f"±{control['out_tps_ci_pct']:.1f} | {control['tok_per_step']} | {control['tok_per_stream_per_step']} | "
                    f"{control['accepted_per_draft']} | {control['draft_tokens_per_draft']} | {'/'.join(f'{s:.3f}' for s in control['survival'])} | "
                    f"{control['ttft_p50_ms']}/{control['ttft_p99_ms']} | | | | |")
    for prefix, run, entry in arms:
        depth = prefix[1]
        boot = prefix.split("-b")[1]
        control = controls.get(run)
        iters = None
        delta = entry.get("spec_counters_delta") or {}
        drafts = delta.get("vllm:spec_decode_num_drafts_total")
        if drafts is not None and entry.get("window_steps"):
            iters = round(drafts / entry["window_steps"], 3)
        gpu = entry.get("max_gpu_c_during") or {}
        rows.append(f"| {depth} | {boot} | {run} | {entry['step_ms']} | ±{entry['step_ci_pct']:.1f} | {entry['out_tps']} | "
                    f"±{entry['out_tps_ci_pct']:.1f} | {entry['tok_per_step']} | {entry['tok_per_stream_per_step']} | "
                    f"{entry['accepted_per_draft']} | {entry['draft_tokens_per_draft']} | {'/'.join(f'{s:.3f}' for s in entry['survival'])} | "
                    f"{entry['ttft_p50_ms']}/{entry['ttft_p99_ms']} | "
                    + (f"{entry['step_ms'] - control['step_ms']:+.1f} ms ({pct(entry['step_ms'], control['step_ms'])}) | {pct(entry['out_tps'], control['out_tps'])} | "
                       f"≤ {BREAK_EVEN[(run, int(depth))]} ms: {'met' if entry['step_ms'] <= BREAK_EVEN[(run, int(depth))] else 'not met'} | "
                       if control else " | | | ")
                    + f"{max(gpu.values()) if gpu else ''} |")
    print("Draft-depth screen, depths 2 and 3 against the depth-5 controls (c16 k=16, c8 k=8 from 2026-11-30; c1 from 2026-11-29).")
    print()
    print(header)
    print(sep)
    print("\n".join(rows))
    print()
    print("The engine's spec-decode counters over each run (deltas from before the warm-up to after the window; "
          "vllm:spec_decode_num_drafts_total counts one draft per request per step, num_draft_tokens the rows sent to verification, "
          "num_accepted the accepted ones): drafts per draft token, tokens per step:")
    for prefix, run, entry in arms:
        delta = entry.get("spec_counters_delta") or {}
        drafts = delta.get("vllm:spec_decode_num_drafts_total", 0)
        draft_tokens = delta.get("vllm:spec_decode_num_draft_tokens_total", 0)
        accepted = delta.get("vllm:spec_decode_num_accepted_tokens_total", 0)
        print(f"  {prefix:6s} {run}: drafts {drafts:.0f}, draft tokens per draft {draft_tokens / drafts if drafts else 0:.3f}, "
              f"accepted per draft {accepted / drafts if drafts else 0:.3f}, accepted per draft token {accepted / draft_tokens if draft_tokens else 0:.3f}")
    # c16 k16 break-even, under the README's model of the draft iterations (I(5) 4.6, I(3) 2.8, I(2) 1.8 a step)
    k16 = [row for row in arms if row[1] == "k16"]
    control = controls.get("k16")
    if k16 and control:
        print()
        spec5 = control["step_ms"] - FLOOR_K16
        print(f"c16 k=16 break-even: the speculative path at depth 5 is {spec5:.1f} ms ({control['step_ms']} - {FLOOR_K16}, the "
              f"no-speculation floor v1-k16); the README's 62.2 used the recorded 132.7. Under the README's draft iterations "
              "I(5) 4.6, I(3) 2.8, I(2) 1.8 a step, a depth whose iterations take the share f of that path saves "
              "spec5 x f x (1 - I(d)/I(5)), so f = saved / (spec5 x (1 - I(d)/I(5))):")
        for prefix, run, entry in k16:
            depth = int(prefix[1])
            iters = {3: 2.8, 2: 1.8}.get(depth)
            if not iters:
                continue
            saved = control["step_ms"] - entry["step_ms"]
            share = 1 - iters / 4.6
            f = saved / (spec5 * share) if share else float("nan")
            print(f"  depth {depth} boot {prefix.split('-b')[1]}: step {entry['step_ms']} ms, saved {saved:+.1f} ms of {spec5:.1f}; "
                  f"1 - I(d)/I(5) = {share:.2f}; f = {saved:+.1f} / ({spec5:.1f} x {share:.2f}) = {f:+.2f} "
                  f"(the README needs f >= 0.33 at depth 3, >= 0.49 at depth 2)")
        print("Throughput break-even (tokens per step x steps per second): the depth must keep tokens per stream per step above "
              "control x step(d) / step(5):")
        for prefix, run, entry in k16:
            depth = int(prefix[1])
            needed = control["tok_per_stream_per_step"] * entry["step_ms"] / control["step_ms"]
            print(f"  depth {depth} boot {prefix.split('-b')[1]}: tokens per stream per step {entry['tok_per_stream_per_step']:.3f} against the "
                  f"{needed:.3f} needed at its step ({entry['step_ms']} ms): {'above' if entry['tok_per_stream_per_step'] > needed else 'below'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
