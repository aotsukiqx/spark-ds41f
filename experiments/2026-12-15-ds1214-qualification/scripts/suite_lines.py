#!/usr/bin/env python3
"""A release-eb1a run against the recorded 1017 reference, step by step, with the one hard line.

usage: experiments/2026-12-15-ds1214-qualification/scripts/suite_lines.py RUN_DIR [REFERENCE_DIR]

RUN_DIR is a ``bench --suite release-eb1a`` output directory; REFERENCE_DIR defaults to
``manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched`` (label 1201-8192: the production
image with the 1017 weights at the 8,192 prefill tier). Every step prints its exit status and
seconds from ``suite.json``, and ``summary.output_tps.mean`` with the change against the
reference where the step's file carries one (c8, c16, poisson); the grid, stall and prefill
steps measure other things and are read from the Sonar table (``scripts/sonar_table.py``). A
step whose file is missing is ``unmeasured`` (a halted suite). The suite digests
(``suite.json`` ``suite_sha256``) must match: a changed suite is a new suite.

The hard line: the weights changed, so the figures are 1214's own reference, except that c8 and
c16 output tok/s may not fall more than 10 % below the reference (208.12 -> 187.3, 274.94 -> 247.4).
Exit 0 when c8 and c16 are measured at or above their line, 1 when one is below, 2 when the
suite digests differ or a record cannot be read, 3 when c8 or c16 is unmeasured.
"""
import json
import sys
from pathlib import Path

REFERENCE = "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched"
STEPS = ("model", "grid", "c16", "c8", "poisson", "stall-3", "stall-11", "stall-15", "prefill")
HARD_LINE = {"c8": 187.3, "c16": 247.4}


def mean(directory: Path, step: str):
    path = directory / f"{step}.json"
    if not path.is_file():
        return None
    record = json.loads(path.read_text())
    return ((record.get("summary") or {}).get("output_tps") or {}).get("mean")


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__.splitlines()[0])
        return 2
    run, reference = Path(argv[1]), Path(argv[2] if len(argv) == 3 else REFERENCE)
    try:
        suites = [json.loads((d / "suite.json").read_text()) for d in (run, reference)]
        digests = [suite["suite_sha256"] for suite in suites]
        mine = {step.get("id"): step for step in suites[0]["steps"]}
        theirs = {step.get("id"): step for step in suites[1]["steps"]}
        figures = {(d, step): mean(d, step) for d in (run, reference) for step in STEPS}
    except (OSError, KeyError, json.JSONDecodeError) as error:
        print(f"ERROR: cannot read the suite records: {error}")
        return 2
    if digests[0] != digests[1]:
        print(f"ERROR: suite digest {digests[0]} differs from the reference's {digests[1]}: not the same suite")
        return 2
    print(f"suite digest {digests[0]} = the reference's; run {run}; reference {reference}")
    print(f"run {suites[0].get('started_utc')} to {suites[0].get('finished_utc')}, label {suites[0].get('label')}; "
          f"reference label {suites[1].get('label')}")
    verdict, unmeasured = 0, []
    for step in STEPS:
        state = mine.get(step) or {}
        base = theirs.get(step) or {}
        here, there = figures[(run, step)], figures[(reference, step)]
        status = f"exit={state.get('exit')} {state.get('seconds')} s (reference exit={base.get('exit')} {base.get('seconds')} s)"
        if here is None and not (run / f"{step}.json").is_file():
            print(f"{step:9s} unmeasured (no file); {status}")
            if step in HARD_LINE:
                unmeasured.append(step)
            continue
        if here is None:
            print(f"{step:9s} no output figure (read it from the Sonar table); {status}")
            continue
        line = ""
        if step in HARD_LINE:
            below = here < HARD_LINE[step]
            verdict = verdict or int(below)
            line = f"; hard line {HARD_LINE[step]} -> {'BELOW' if below else 'ok'}"
        change = f"{(here / there - 1) * 100:+.1f}%" if there else "-"
        reference_text = f"reference {there:.2f} ({change})" if there else "reference -"
        print(f"{step:9s} {here:8.2f} tok/s; {reference_text}; {status}{line}")
    if unmeasured:
        print(f"UNMEASURED on the hard line: {', '.join(unmeasured)}")
        return 3
    return verdict


if __name__ == "__main__":
    sys.exit(main(sys.argv))
