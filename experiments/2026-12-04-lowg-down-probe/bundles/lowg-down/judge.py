#!/usr/bin/env python3
"""Judge two runs of ``lowg_down.py`` from their ``output.txt``: the record's criterion,
with the bounds two repeats give. Pure Python; it reads two files and nothing else.

    python3 judge.py <run 1>/output.txt <run 2>/output.txt

Bounds: a run's reading is the median of seven replays. The spread of a reading is the
larger of its two runs' difference and FLOOR of its mean (two runs cannot call a smaller
difference real). A difference within the spread is "about equal" (=); one beyond it is
"clearly" faster or slower.

Criterion (the ruling of 2026-12-04 on item 28), at the points whose live down set fits
the L2 (G <= FIT_G), each state of the next window's fill on its own:
- (b) = (a) in every comparison: the L2's state does not change down's time; the room is
  the pipeline's fill and drain. Direction A takes it, and a prefetch (direction C) is not
  set up.
- (b) clearly faster than (a) in at least half the comparisons: weights left in L2 pay,
  and direction C's prefetch is worth building.
- anything between is mixed: read the table.
"""
import json
import sys

FLOOR = 0.02
FIT_G = 16
UNDER_CEILING = 0.85
# reading: (arm, the arm's event span, the derived key when spans are subtracted)
READINGS = {"a": ("A", "down_us", "down_a_us"), "b": ("B", "down_us", "down_b_us")}


def load(path):
    """(setup line, {(series, experts): point line}, done line)."""
    setup, points, done = None, {}, None
    with open(path) as handle:
        for line in handle:
            if not line.startswith("{"):
                continue
            record = json.loads(line)
            if record["case"] == "setup":
                setup = record
            elif record["case"] == "point":
                points[(record["series"], record["experts"])] = record
            elif record["case"] == "done":
                done = record
    return setup, points, done


def reading(runs, series, group, state, key):
    """The two runs' values of one reading, or None when a run lacks it."""
    arm, span, derived_key = READINGS[key]
    out = []
    for _, points, _ in runs:
        record = points.get((series, group))
        if record is None or state not in record:
            return None
        derived = record[state]["derived"]
        if derived["method"] == "events":
            out.append(record[state]["arms"][arm][span])
        elif derived_key not in derived:
            return None
        else:
            out.append(derived[derived_key])
    return out


def compare(first, second):
    """``second`` against ``first``: "=" within the spread, "faster" or "slow" beyond
    it, and the difference as per cent of the first."""
    mean_first, mean_second = sum(first) / len(first), sum(second) / len(second)
    spread = max(abs(first[0] - first[1]), abs(second[0] - second[1]), FLOOR * mean_first)
    delta = mean_first - mean_second  # positive: the second reads faster
    verdict = "=" if abs(delta) <= spread else ("faster" if delta > 0 else "slow")
    percent = round(100 * delta / mean_first, 1) if mean_first else 0.0
    return verdict, percent


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    runs = [load(path) for path in argv[1:]]
    for path, (setup, points, done) in zip(argv[1:], runs):
        print(f"{path}: {len(points)} points; setup {json.dumps(setup)}; done {json.dumps(done)}")
    keys = sorted({key for _, points, _ in runs for key in points})
    mean = lambda values: "-" if values is None else f"{sum(values) / len(values):8.2f}"
    tally = []
    print("series  G rows state |      a_us      b_us  b-vs-a     % |  a GB/s  b GB/s  read GB/s |")
    for series, group in keys:
        sample = next(points[(series, group)] for _, points, _ in runs if (series, group) in points)
        for state in ("off", "on"):
            if state not in sample:
                continue
            a = reading(runs, series, group, state, "a")
            b = reading(runs, series, group, state, "b")
            if a is None or b is None:
                continue
            ab, ab_pct = compare(a, b)
            if group <= FIT_G:
                tally.append((series, group, state, ab))
            derived = sample[state]["derived"]
            under = derived["down_b_gbs"] < UNDER_CEILING * derived["read_cold_gbs"]
            print(f"{series:>6} {group:>3} {sample['rows']:>4} {state:<4} | {mean(a)} {mean(b)} {str(ab):>7} "
                  f"{str(ab_pct):>7} | {derived['down_a_gbs']:>7.1f} {derived['down_b_gbs']:>7.1f} "
                  f"{derived['read_cold_gbs']:>10.1f} | {'under the ceiling' if under else 'near the ceiling'}")

    faster = sum(1 for *_, verdict in tally if verdict == "faster")
    slower = sum(1 for *_, verdict in tally if verdict == "slow")
    verdict = {"fit_g": FIT_G, "floor": FLOOR, "comparisons": len(tally),
               "clearly_faster": faster, "clearly_slower": slower,
               "points": [list(item) for item in tally]}
    if not tally:
        verdict["verdict"] = "no point with G <= 16 in both runs"
    elif faster >= len(tally) / 2:
        verdict["verdict"] = ("(b) clearly faster than (a): weights left in L2 pay; "
                              "direction C's prefetch is worth building")
    elif faster == 0 and slower == 0:
        verdict["verdict"] = ("(b) = (a): the L2's state does not change down's time; the room is the "
                              "pipeline's fill and drain, direction A takes it, a prefetch is not set up")
    else:
        verdict["verdict"] = "mixed: (b) differs from (a) beyond the spread in some points only; read the table"
    print(json.dumps(verdict, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
