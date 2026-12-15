#!/usr/bin/env python3
"""A suite run against its recorded 1201 reference, step by step, with the hard lines.

usage: experiments/2026-12-15-ds1214-qualification/scripts/suite_lines.py RUN_DIR [REFERENCE_DIR]

The suite is read from RUN_DIR's ``suite.json`` (``suite.name``): ``release-eb1a`` (steps
model, grid, c16, c8, poisson, stall-3, stall-11, stall-15, prefill), ``single-stream`` (c1) or
``sampled`` (c16, c8, c1). REFERENCE_DIR defaults to the 1201 record of the same suite under
``manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched`` (release-eb1a: label 1201-8192,
the production image with the 1017 weights at the 8,192 prefill tier), ``...-single-stream`` and
``...-sampled``. Every step prints its exit status and seconds from ``suite.json``, and
``summary.output_tps.mean`` with the change against the reference where the step's file carries
one (the concurrency steps, and every step of the two smaller suites); the grid, stall and
prefill steps measure other things and are read from the Sonar table (``scripts/sonar_table.py``).
A step whose file is missing is ``unmeasured`` (a halted suite). The suite digests
(``suite.json`` ``suite_sha256``) must match: a changed suite is a new suite.

The hard lines: the weights changed, so the figures are 1214's own reference, except that output
tok/s may not fall more than 10 % below the reference. release-eb1a: c8 208.12 -> 187.3 and c16
274.94 -> 247.4; single-stream: c1 86.75 -> 78.1; sampled: c16 269.66 -> 242.7, c8 204.86 ->
184.4, c1 84.46 -> 76.0.

Exit status. release-eb1a: 0 when c8 and c16 are measured at or above their line, 1 when one is
below, 2 when the suite digests differ or a record cannot be read, 3 when c8 or c16 is unmeasured.
single-stream and sampled: 0 when every step has its file, a figure and exit 0, all at or above
their lines; 1 when one is below its line; 2 when the suite digests differ, the suite is not one
of the three or a record cannot be read; 3 when a step has no file, no figure or an exit other
than 0 (the step is named).
"""
import json
import sys
from pathlib import Path

SUITES = {
    "release-eb1a": {
        "reference": "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched",
        "steps": ("model", "grid", "c16", "c8", "poisson", "stall-3", "stall-11", "stall-15", "prefill"),
        "hard_line": {"c8": 187.3, "c16": 247.4},
        "every_step_is_a_gate": False,
    },
    "single-stream": {
        "reference": "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-single-stream",
        "steps": ("c1",),
        "hard_line": {"c1": 78.1},
        "every_step_is_a_gate": True,
    },
    "sampled": {
        "reference": "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled",
        "steps": ("c16", "c8", "c1"),
        "hard_line": {"c16": 242.7, "c8": 184.4, "c1": 76.0},
        "every_step_is_a_gate": True,
    },
}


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
    run, reference = Path(argv[1]), Path(argv[2] if len(argv) == 3 else "")
    try:
        run_suite = json.loads((run / "suite.json").read_text())
        name = run_suite["suite"]["name"]
        if name not in SUITES:
            raise KeyError(f"not a known suite: {name!r}")
        spec = SUITES[name]
        if len(argv) != 3:
            reference = Path(spec["reference"])
        reference_suite = json.loads((reference / "suite.json").read_text())
        digests = [run_suite["suite_sha256"], reference_suite["suite_sha256"]]
        mine = {step.get("id"): step for step in run_suite["steps"]}
        theirs = {step.get("id"): step for step in reference_suite["steps"]}
        steps, hard_line, every_step_is_a_gate = spec["steps"], spec["hard_line"], spec["every_step_is_a_gate"]
        figures = {(d, step): mean(d, step) for d in (run, reference) for step in steps}
    except (OSError, KeyError, json.JSONDecodeError) as error:
        print(f"ERROR: cannot read the suite records: {error}")
        return 2
    if digests[0] != digests[1]:
        print(f"ERROR: suite digest {digests[0]} differs from the reference's {digests[1]}: not the same suite")
        return 2
    print(f"suite digest {digests[0]} = the reference's; run {run}; reference {reference}")
    print(f"run {run_suite.get('started_utc')} to {run_suite.get('finished_utc')}, label {run_suite.get('label')}; "
          f"reference label {reference_suite.get('label')}")
    verdict, unmeasured = 0, []
    for step in steps:
        state = mine.get(step) or {}
        base = theirs.get(step) or {}
        here, there = figures[(run, step)], figures[(reference, step)]
        status = f"exit={state.get('exit')} {state.get('seconds')} s (reference exit={base.get('exit')} {base.get('seconds')} s)"
        if here is None and not (run / f"{step}.json").is_file():
            print(f"{step:9s} unmeasured (no file); {status}")
            if step in hard_line:
                unmeasured.append(step)
            continue
        if here is None:
            print(f"{step:9s} no output figure (read it from the Sonar table); {status}")
            if every_step_is_a_gate:
                unmeasured.append(step)
            continue
        line = ""
        if step in hard_line:
            below = here < hard_line[step]
            verdict = verdict or int(below)
            line = f"; hard line {hard_line[step]} -> {'BELOW' if below else 'ok'}"
        change = f"{(here / there - 1) * 100:+.1f}%" if there else "-"
        reference_text = f"reference {there:.2f} ({change})" if there else "reference -"
        print(f"{step:9s} {here:8.2f} tok/s; {reference_text}; {status}{line}")
        if every_step_is_a_gate and state.get("exit") != 0:
            unmeasured.append(step)
    if unmeasured:
        print(f"UNMEASURED{' on the hard line' if not every_step_is_a_gate else ' or not successful'}: {', '.join(unmeasured)}")
        return 3
    return verdict


if __name__ == "__main__":
    sys.exit(main(sys.argv))
