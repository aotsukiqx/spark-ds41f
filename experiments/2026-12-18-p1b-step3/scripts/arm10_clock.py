# SPDX-License-Identifier: Apache-2.0
"""P1b step-3 arm10: per-call instant SM-clock sampling (H2 mechanism probe).

Same protocol as arm2 but lighter (no /metrics scrapes), and after EVERY
timed call it reads nvidia-smi clocks.sm / temperature (read-only query,
no clock locking). If the slow mode is a DVFS / power-state mode, slow
calls should carry lower instant clocks; if clocks are flat across modes,
the mechanism is elsewhere (GPU scheduler / integrated-GPU power sharing),
which without locked clocks stays unattributed.
"""

import argparse
import subprocess
import re
import time

import torch

from common3 import (
    TARGET_SHA,
    add_common_args,
    build_problem,
    curl_health,
    make_gate,
    now_utc,
    start_guard,
    timed_call,
    write_json,
)

SLOW_US = 15200.0


def smi_clock():
    cp = subprocess.run(
        ["nvidia-smi", "--query-gpu=clocks.sm,clocks.mem,temperature.gpu,utilization.gpu,power.draw",
         "--format=csv,noheader"],
        capture_output=True, text=True,
    )
    m = re.search(r"(\d+)\s*MHz,\s*(\d+)\s*MHz,\s*(\d+),\s*(\d+),\s*([\d.]+)", cp.stdout)
    return {
        "raw": cp.stdout.strip(),
        "clocks_sm": int(m.group(1)) if m else None,
        "clocks_mem": int(m.group(2)) if m else None,
        "temp": int(m.group(3)) if m else None,
        "util": int(m.group(4)) if m else None,
        "power_w": float(m.group(5)) if m else None,
    }


def main():
    ap = add_common_args(argparse.ArgumentParser())
    ap.add_argument("--side", choices=["baseline", "candidate"], required=True)
    ap.add_argument("--calls", type=int, default=120)
    args = ap.parse_args()

    t0 = time.time()
    start_guard()
    problem = build_problem(diag="none")
    out_base = problem["out_baseline"]
    out_cand = problem["out_candidate"]

    problem["run_baseline"]()
    problem["run_candidate"]()
    torch.cuda.synchronize()
    ref = out_base.clone()
    gate = make_gate(out_base, out_cand, ref, "initial_after_build")
    if not gate["ok"]:
        raise RuntimeError("initial bitwise gate failed")

    fn = problem["run_baseline"] if args.side == "baseline" else problem["run_candidate"]
    for _ in range(args.warmup):
        fn()
        torch.cuda.synchronize()
    h = curl_health(args.health_url)
    if h["returncode"] != 0 or h["http_code"] != "200":
        raise RuntimeError(f"health check failed after warmup: {h}")

    ev0 = torch.cuda.Event(enable_timing=True)
    ev1 = torch.cuda.Event(enable_timing=True)
    calls = []
    for i in range(args.calls):
        us, wall = timed_call(fn, ev0, ev1)
        smi = smi_clock()
        calls.append({"i": i, "us": us, "wall": wall, "slow": us >= SLOW_US, **smi})
        if (i + 1) % 10 == 0 or i == args.calls - 1:
            print(f"CALL {args.side} {i:03d} us={us:.2f} slow={us >= SLOW_US} smi={smi['raw']}", flush=True)
    g = make_gate(out_base, out_cand, ref, "gate_end")
    if not g["ok"]:
        raise RuntimeError("final bitwise gate failed")

    slow_cl = [c["clocks_sm"] for c in calls if c["slow"] and c["clocks_sm"]]
    fast_cl = [c["clocks_sm"] for c in calls if not c["slow"] and c["clocks_sm"]]
    result = {
        "experiment": "2026-12-18-p1b-step3 arm10 instant clocks",
        "side": args.side,
        "calls": args.calls,
        "slow_boundary_us": SLOW_US,
        "target_sha256": TARGET_SHA,
        "gates": {"initial_after_build": gate, "gate_end": g},
        "calls": calls,
        "clock_by_mode": {
            "slow_n": len(slow_cl),
            "fast_n": len(fast_cl),
            "slow_dist": {str(v): slow_cl.count(v) for v in sorted(set(slow_cl))},
            "fast_dist": {str(v): fast_cl.count(v) for v in sorted(set(fast_cl))},
        },
        "elapsed_s": time.time() - t0,
    }
    write_json(args.out, result)
    print("CLOCK_BY_MODE", result["clock_by_mode"], flush=True)
    print("DONE elapsed_s", result["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
