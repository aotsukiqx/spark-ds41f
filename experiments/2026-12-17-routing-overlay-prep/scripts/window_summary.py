#!/usr/bin/env python3
"""Judge the routing-sample window's drift and sample adequacy from head-side receipts.

usage: window_summary.py BASELINE_TSV SAMPLE_METRICS_TSV ROUTE_STATS_TXT

BASELINE_TSV: ~/rt1217rs/baseline.tsv (one row: t_start, t_end, steps_start, steps_end,
steps_delta, gen_start, gen_end, gen_delta, running_start, running_end, waiting_start, waiting_end)
SAMPLE_METRICS_TSV: ~/rt1217rs/sample-metrics.tsv (per minute: t_end_utc, steps, gen_tokens,
running, waiting, route_delta, route_total)
ROUTE_STATS_TXT: ~/rt1217rs/route-progress.txt (the [route_stats] lines)

Prints one `drift:` line and one `adequacy:` line:
- drift PASS when the medians of per-minute steps and generation tokens are both within 1 % of the
  pre-window 60 s baseline; WATCH when both are within 2 % (at least one over 1 %); `>2%` otherwise.
  The first 5 per-minute intervals are dropped as serving warm-up when more than 10 intervals exist.
- adequacy PASS when all 40 layers have >= 500 samples each and the 1-16, 17-32 and 33-96 rows
  buckets each have >= 100 samples. The >96 bucket is reported but not required (the sampler skips
  rows > MAX_ROWS).
Exit: 0 adequate, 1 insufficient, 2 unreadable input.
"""

from __future__ import annotations

import re
import statistics
import sys
from datetime import datetime


def parse_ts(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")


def minutes_between(start: str, end: str) -> float:
    return (parse_ts(end) - parse_ts(start)).total_seconds() / 60.0


def read_tsv(path: str) -> list[dict[str, str]]:
    with open(path, encoding="utf-8") as handle:
        rows = [line.rstrip("\n").split("\t") for line in handle if line.strip()]
    if len(rows) < 2:
        raise ValueError(f"{path}: no data rows")
    header = rows[0]
    return [dict(zip(header, row)) for row in rows[1:]]


def int_or_none(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def fmt(value: float | None, digits: int = 2) -> str:
    return "na" if value is None else f"{value:.{digits}f}"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        base_rows = read_tsv(argv[0])
        sample_rows = read_tsv(argv[1])
    except (OSError, ValueError) as error:
        print(f"window_summary: {error}", file=sys.stderr)
        return 2
    base = base_rows[0]
    try:
        base_steps = int(base["steps_end"]) - int(base["steps_start"])
        base_gen = int(base["gen_end"]) - int(base["gen_start"])
        base_minutes = minutes_between(base["t_start"], base["t_end"])
    except (KeyError, ValueError) as error:
        print(f"window_summary: baseline row invalid: {error}", file=sys.stderr)
        return 2
    if base_minutes <= 0:
        print("window_summary: baseline interval is not positive", file=sys.stderr)
        return 2
    base_step_rate = base_steps / base_minutes
    base_gen_rate = base_gen / base_minutes
    base_running = []
    for key in ("running_start", "running_end"):
        value = int_or_none(base.get(key))
        if value is not None:
            base_running.append(value)

    intervals = []
    previous = None
    for row in sample_rows:
        steps = int_or_none(row.get("steps"))
        gen = int_or_none(row.get("gen_tokens"))
        stamp = row.get("t_end_utc")
        if steps is None or gen is None or not stamp:
            previous = None
            continue
        if previous is not None:
            minutes = minutes_between(previous["t"], stamp)
            if minutes > 0:
                intervals.append(
                    {
                        "steps": (steps - previous["steps"]) / minutes,
                        "gen": (gen - previous["gen"]) / minutes,
                        "running": int_or_none(row.get("running")),
                    }
                )
        previous = {"t": stamp, "steps": steps, "gen": gen}
    used = intervals[5:] if len(intervals) > 10 else intervals
    med_steps = median([item["steps"] for item in used])
    med_gen = median([item["gen"] for item in used])
    med_running = median(
        [item["running"] for item in used if item["running"] is not None]
    )
    base_running_med = median(base_running)
    step_pct = (
        None
        if med_steps is None
        else (med_steps - base_step_rate) / base_step_rate * 100.0
    )
    gen_pct = (
        None if med_gen is None else (med_gen - base_gen_rate) / base_gen_rate * 100.0
    )
    if step_pct is None or gen_pct is None:
        verdict = "unknown"
    elif abs(step_pct) < 1.0 and abs(gen_pct) < 1.0:
        verdict = "PASS"
    elif abs(step_pct) <= 2.0 and abs(gen_pct) <= 2.0:
        verdict = "WATCH"
    else:
        verdict = ">2%"
    print(
        "drift: %s step_pct=%s gen_pct=%s step_min_base=%s step_min_sample=%s "
        "gen_min_base=%s gen_min_sample=%s running_med_base=%s running_med_sample=%s "
        "intervals=%d"
        % (
            verdict,
            fmt(step_pct),
            fmt(gen_pct),
            fmt(base_step_rate),
            fmt(med_steps),
            fmt(base_gen_rate),
            fmt(med_gen),
            fmt(base_running_med),
            fmt(med_running),
            len(used),
        )
    )

    seen: set[tuple[str, str]] = set()
    buckets = {"1-16": 0, "17-32": 0, "33-96": 0, ">96": 0}
    layer_counts: dict[str, int] = {}
    steps: set[str] = set()
    line_re = re.compile(r"\[route_stats\]\s+(.*)$")
    try:
        with open(argv[2], encoding="utf-8", errors="replace") as handle:
            for line in handle:
                match = line_re.search(line)
                if not match:
                    continue
                fields = {}
                for token in match.group(1).split():
                    if "=" in token:
                        key, value = token.split("=", 1)
                        fields[key] = value
                try:
                    step = fields["step"]
                    layer = fields["layer"]
                    rows = int(fields["rows"])
                except (KeyError, ValueError):
                    continue
                key = (step, layer)
                if key in seen:
                    continue
                seen.add(key)
                layer_counts[layer] = layer_counts.get(layer, 0) + 1
                steps.add(step)
                if rows <= 16:
                    bucket = "1-16"
                elif rows <= 32:
                    bucket = "17-32"
                elif rows <= 96:
                    bucket = "33-96"
                else:
                    bucket = ">96"
                buckets[bucket] += 1
    except OSError as error:
        print(f"window_summary: {error}", file=sys.stderr)
        return 2
    min_layer = min(layer_counts.values()) if layer_counts else 0
    enough = (
        len(layer_counts) == 40
        and min_layer >= 500
        and buckets["1-16"] >= 100
        and buckets["17-32"] >= 100
        and buckets["33-96"] >= 100
    )
    print(
        "adequacy: %s layer_samples_min=%d steps=%d layers=%d bucket_1_16=%d "
        "bucket_17_32=%d bucket_33_96=%d bucket_over_96=%d"
        % (
            "PASS" if enough else "INSUFFICIENT",
            min_layer,
            len(steps),
            len(layer_counts),
            buckets["1-16"],
            buckets["17-32"],
            buckets["33-96"],
            buckets[">96"],
        )
    )
    return 0 if enough else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
