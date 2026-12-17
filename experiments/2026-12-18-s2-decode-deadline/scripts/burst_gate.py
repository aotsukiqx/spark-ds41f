#!/usr/bin/env python3
"""The burst gate for the S2 decode deadline: candidate against same-day control.

usage: experiments/2026-12-18-s2-decode-deadline/scripts/burst_gate.py CONTROL_B1 CONTROL_B2 CAND_B1 CAND_B2

Each argument is a burst_replay.py output directory (prometheus-1s.jsonl, requests.jsonl,
engine.log, summary.txt). Control b1 pairs with candidate b1 and control b2 with candidate b2;
a missing or incomplete pair is reported and left out (one usable pair is enough).

Metrics per run:
  under_per_stream   generation tok/s per decoder while under prefill
                     (prometheus samples with num_requests_running > 4, 4 decoders)
  longest_prompt_s   longest wall seconds of the four long prompts (prefill + 40 tokens)
  overall_per_stream mean of the four decoders' completion_tokens / wall seconds (whole run)
  worst10_per_stream worst 10-second window per-stream generation tok/s (reported only)

Bands on the mean change over boot pairs (candidate / control - 1, percent):
  under_per_stream    pass >= +20.0% | stop  0.0% .. +20.0% | fail < 0.0%
  longest_prompt_s    pass <= +10.0% | stop +10.0% .. +15.0% | fail > +15.0%
  overall_per_stream  pass >= -2.0%  | stop -5.0% .. -2.0%  | fail < -5.0%
The stop band is reported to the coordinator for a ruling; a fail sends the window to
restore production. Any request error or missing engine.log is a fail.

Exit: 0 every gate passes (PASS), 1 a gate fails (FAIL), 3 a gate stops (STOP), 2 an input
cannot be read.
"""
import json
import sys
from pathlib import Path


def load_rows(directory: Path):
    rows = []
    for line in (directory / "prometheus-1s.jsonl").read_text().splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("iteration_tokens_total_count") is not None:
            rows.append(row)
    return rows


def analyze(directory: Path) -> dict:
    rows = load_rows(directory)
    if len(rows) < 12:
        raise ValueError(f"{directory}: too few prometheus samples ({len(rows)})")
    gen = 0.0
    secs = 0.0
    under_samples = 0
    for a, b in zip(rows, rows[1:]):
        dt = b["t"] - a["t"]
        if dt <= 0:
            continue
        if b.get("num_requests_running", 0) > 4:
            gen += max(0.0, b.get("generation_tokens_total", 0) - a.get("generation_tokens_total", 0))
            secs += dt
            under_samples += 1
    if secs <= 0:
        raise ValueError(f"{directory}: no samples with num_requests_running > 4 (replay did not overlap)")
    under = gen / secs / 4.0
    worst = None
    for i in range(len(rows) - 10):
        a, b = rows[i], rows[i + 10]
        dt = b["t"] - a["t"]
        if dt <= 0:
            continue
        value = (
            max(0.0, b.get("generation_tokens_total", 0) - a.get("generation_tokens_total", 0))
            / dt
            / 4.0
        )
        worst = value if worst is None else min(worst, value)
    reqs = [
        json.loads(line)
        for line in (directory / "requests.jsonl").read_text().splitlines()
        if line.strip()
    ]
    decs = [r for r in reqs if r.get("kind") == "decoder" and r.get("rc") == "ok"]
    longs = [r for r in reqs if r.get("kind") == "long" and r.get("rc") == "ok"]
    errors = [r for r in reqs if r.get("rc") != "ok"]
    if len(decs) < 4 or len(longs) < 4 or errors:
        raise ValueError(
            f"{directory}: incomplete replay (decoders {len(decs)}/4, long {len(longs)}/4, "
            f"errors {len(errors)})"
        )
    engine = directory / "engine.log"
    if not engine.is_file() or engine.stat().st_size == 0:
        raise ValueError(f"{directory}: engine.log missing or empty")
    overall = sum(r["completion_tokens"] / r["secs"] for r in decs) / len(decs)
    longest = max(r["secs"] for r in longs)
    return {
        "under": under,
        "worst10": worst if worst is not None else 0.0,
        "longest": longest,
        "overall": overall,
        "under_samples": under_samples,
    }


def under_band(change: float) -> str:
    if change < 0.0:
        return "fail"
    return "pass" if change >= 20.0 else "stop"


def longest_band(change: float) -> str:
    if change > 15.0:
        return "fail"
    return "pass" if change <= 10.0 else "stop"


def overall_band(change: float) -> str:
    if change < -5.0:
        return "fail"
    return "pass" if change >= -2.0 else "stop"


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(__doc__.splitlines()[0])
        return 2
    pairs = [
        (Path(argv[1]), Path(argv[3])),
        (Path(argv[2]), Path(argv[4])),
    ]
    usable = []
    try:
        for control, candidate in pairs:
            missing = [
                str(d)
                for d in (control, candidate)
                if not (d / "prometheus-1s.jsonl").is_file()
                or not (d / "requests.jsonl").is_file()
                or not (d / "engine.log").is_file()
            ]
            if missing:
                print(f"left out: {control} -> {candidate} (missing {', '.join(missing)})")
                continue
            usable.append((control, candidate, analyze(control), analyze(candidate)))
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: cannot read burst run: {error}")
        return 2
    if not usable:
        print("ERROR: no usable boot pair")
        return 2
    print(f"{len(usable)} boot pair(s): " + ", ".join(f"{c} -> {a}" for c, a, _, _ in usable))
    verdicts = []
    metrics = (
        ("under", "under_per_stream", under_band,
         "pass >= +20.00%, fail < 0.00%, stop between"),
        ("longest", "longest_prompt_s", longest_band,
         "pass <= +10.00%, fail > +15.00%, stop between"),
        ("overall", "overall_per_stream", overall_band,
         "pass >= -2.00%, fail < -5.00%, stop between"),
    )
    for key, name, band, rule in metrics:
        changes = []
        for control, candidate, ctrl_metrics, cand_metrics in usable:
            change = (cand_metrics[key] / ctrl_metrics[key] - 1.0) * 100.0
            changes.append(change)
            print(
                f"{name:18s} {control.parent.name}/{control.name} -> "
                f"{candidate.parent.name}/{candidate.name}  "
                f"{ctrl_metrics[key]:.3f} -> {cand_metrics[key]:.3f}  {change:+.2f}%"
            )
        mean = sum(changes) / len(changes)
        verdict = band(mean)
        verdicts.append(verdict)
        print(f"{name:18s} mean of {len(changes)}  {mean:+.2f}%  -> {verdict} ({rule})")
    for control, candidate, ctrl_metrics, cand_metrics in usable:
        print(
            f"worst10_per_stream {control.name} {ctrl_metrics['worst10']:.2f}  "
            f"{candidate.name} {cand_metrics['worst10']:.2f}  (reported only)"
        )
    if "fail" in verdicts:
        verdict = "FAIL"
    elif "stop" in verdicts:
        verdict = "STOP: report these lines to the coordinator"
    else:
        verdict = "PASS"
    print("burst gate: " + verdict)
    return 1 if "fail" in verdicts else 3 if "stop" in verdicts else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
