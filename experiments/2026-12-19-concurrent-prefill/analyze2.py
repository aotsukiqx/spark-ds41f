#!/usr/bin/env python3
"""Report what cold_driver measured. Nothing here derives packed-prefill claims.

usage: python3 analyze2.py DRIVER_OUTPUT_DIR [--calibration]

Reads cold-n<N>-ctx<C>-r<R>.json and driver-summary.json (cold_driver.py's outputs) and prints,
per point: per-stream TTFTs, max(TTFT), aggregate = sum(prompt_tokens) / max(TTFT) as the driver
computed it, the repeat spread, and each point's inflation relative to its own c1 anchor
(measured max(TTFT) at N=1, same context — the only ratio this file is allowed to state).
Failed slots, barrier skew and reset failures are reported, never smoothed away.
"""
import argparse
import json
import sys
from pathlib import Path

CAL_BAND = 0.35


def load(path: Path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_dir")
    ap.add_argument("--calibration", action="store_true", help="print the c1 anchor check too")
    args = ap.parse_args(argv)
    run = Path(args.run_dir)
    summary = load(run / "driver-summary.json")
    if summary is None:
        print("缺 driver-summary.json (the driver did not finish its matrix)")
        return 2
    points = summary.get("points") or []
    if not points:
        print("缺 driver-summary.json has no points")
        return 2
    c1 = {}
    for point in points:
        n, context = point["n"], point["context"]
        repeats = point.get("repeats") or []
        rows = []
        for rep in repeats:
            rows.append({"repeat": rep["repeat"], "records": rep.get("records") or [],
                         "failed": rep.get("failed_slots"), "skew": rep.get("barrier_skew_s"),
                         "max_ttft": rep.get("max_ttft_s"), "aggregate": rep.get("aggregate_tps"),
                         "sum_tokens": rep.get("sum_prompt_tokens")})
        measured_c1 = [r["max_ttft"] for r in rows if r["max_ttft"] is not None]
        if n == 1 and measured_c1:
            c1[context] = sum(measured_c1) / len(measured_c1)
        for r in rows:
            per = [rec.get("ttft_s") for rec in r["records"] if rec]
            infl = (r["max_ttft"] / c1[context]) if (r["max_ttft"] and context in c1) else None
            print(f"n={n} ctx={context} r{r['repeat'] + 1}: per-stream TTFT s = "
                  f"[{', '.join('None' if t is None else f'{t:.2f}' for t in per)}], "
                  f"max={r['max_ttft'] and round(r['max_ttft'], 3)} s, "
                  f"sum_tokens={r['sum_tokens']}, aggregate="
                  f"{r['aggregate'] and round(r['aggregate'])} tok/s, skew={r['skew']} s, "
                  f"failed_slots={r['failed']}"
                  + (f", inflation vs c1(ctx={context}) = x{infl:.2f}" if infl else ", inflation vs c1 = 缺 (no clean c1)"))
            resets = point.get("reset_ok") or []
            if resets and not all(resets):
                print(f"  WARNING: reset_ok={resets} — at least one repeat is warm-contaminated; "
                      "its aggregate is not a cold reading")
        if n == 1 and args.calibration:
            cal = load(run / f"cold-n1-ctx{context}-r0.json")
            anchor = (cal or {}).get("calibration_anchor_s")
            if anchor and measured_c1:
                mean = sum(measured_c1) / len(measured_c1)
                ok = all(abs(t - anchor) / anchor <= CAL_BAND for t in measured_c1)
                print(f"calibration ctx={context}: anchor {anchor} s, measured mean "
                      f"{mean:.2f} s over {len(measured_c1)} repeat(s), in_band={ok}"
                      + ("" if ok else " — check 口径 before trusting this context's neighbours"))
    failed_points = [p["n"] for p in points if any(r["failed"] for r in rows)]
    return 0


if __name__ == "__main__":
    sys.exit(main())
