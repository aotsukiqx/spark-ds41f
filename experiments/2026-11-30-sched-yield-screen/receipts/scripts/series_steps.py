#!/usr/bin/env python3
"""The steps in a sample.py time series, with the silent stretches between them.

usage: series_steps.py SERIES.txt [--from S] [--to S] [--min-silent S] [--all]

A sample.py line carries the engine's iteration counter; this prints, for every interval in
which the counter moved, the clock time, how long the counter had stood still before it (the
engine ran a step that produced no output: a prefill chunk), the iterations in the interval,
the tokens they account for and the gauges. By default only intervals after a silent stretch
of --min-silent seconds (0.5) are printed, then a summary of those silent stretches: their
count and their lengths, which are the prefill chunk steps' durations.
"""
import argparse
import statistics
import time


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("series")
    parser.add_argument("--from", dest="since", type=float, default=0.0)
    parser.add_argument("--to", dest="until", type=float, default=float("inf"))
    parser.add_argument("--min-silent", type=float, default=0.5)
    parser.add_argument("--all", action="store_true", help="print every interval with iterations")
    args = parser.parse_args()
    rows = [line.split() for line in open(args.series) if not line.startswith("#") and line.split()[1].isdigit()]
    previous = None
    silent = 0.0
    silent_from = None
    silences = []
    shown = 0
    for row in rows:
        at, count, summed, running, waiting = float(row[0]), int(row[1]), int(row[2]), int(row[3]), int(row[4])
        if previous is not None:
            p_at, p_count, p_sum = previous
            if count < p_count:
                previous = (at, count, summed)
                continue
            steps, scheduled, dt = count - p_count, summed - p_sum, at - p_at
            if silent == 0.0:
                silent_from = p_at
            silent += dt
            if steps > 0:
                if args.since <= at <= args.until and (args.all or silent - dt >= args.min_silent):
                    clock = time.strftime("%H:%M:%S", time.gmtime(at))
                    print(f"{clock}.{int(at % 1 * 10)} after {silent - dt:4.1f}s silent: {steps:3d} iterations, "
                          f"{scheduled:6d} tokens, running={running:2d} waiting={waiting}")
                    shown += 1
                if silent - dt >= args.min_silent:
                    silences.append((silent_from, silent - dt))
                silent = 0.0
        previous = (at, count, summed)
    lengths = [length for _, length in silences]
    if lengths:
        print(f"{len(lengths)} silent stretches of at least {args.min_silent:g} s: median {statistics.median(lengths):.2f} s, "
              f"min {min(lengths):.2f} s, max {max(lengths):.2f} s; the first at "
              f"{time.strftime('%H:%M:%S', time.gmtime(silences[0][0]))}Z, the last at "
              f"{time.strftime('%H:%M:%S', time.gmtime(silences[-1][0]))}Z")
    else:
        print("no silent stretch of at least {0:g} s".format(args.min_silent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
