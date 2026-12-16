#!/usr/bin/env python3
"""The switch window's throughput gate: one boot of the release against a recorded reference, through Sonar's own comparison.

usage: experiments/2026-12-16-copy31-release/scripts/ref_gate.py REFERENCE_DIR CANDIDATE_DIR

REFERENCE_DIR is a recorded run of the release-eb1a suite (a release's manifests/suites/<name>-tp4-switched: c16.json,
c8.json, poisson.json and prefill.json); CANDIDATE_DIR is one boot's run directory of the same suite. Each value is
Sonar's ``compare`` change of that single pair, the call experiments/2026-12-16-copy31-image/scripts/arm_gate.py makes
(``rows``), judged with that script's ``band``, ``DECODE`` and ``prefill_band``: the bounds are read from the sealed
script, not copied here, so they are the candidate window's:
  c16, c8   decode tok/s, paired   pass >= -1.00 % | stop -2.00 % .. -1.00 % | fail < -2.00 %
  poisson   decode tok/s, paired   pass >=  0.00 % | stop -1.50 % ..  0.00 % | fail < -1.50 %
  prefill   tok/s at each size     pass -2.00 % .. +2.00 % | stop below -2.00 % down to -3.00 %, or above +2.00 % | fail < -3.00 %
Exit 0 every line passes, 3 a line stops (and none fails), 1 a line fails, 2 a record cannot be read.
"""
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ARM_GATE = HERE.parents[1] / "2026-12-16-copy31-image" / "scripts" / "arm_gate.py"
PREFILL_METRICS = ("prefill 32,768 tok/s", "prefill 131,072 tok/s", "prefill 262,144 tok/s")
STEPS = ("c16", "c8", "poisson", "prefill")


def arm_gate():
    spec = importlib.util.spec_from_file_location("arm_gate", ARM_GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def judge(gate, decode: dict, prefill: dict) -> list:
    """The verdict of each line, printed: ``decode`` by step (c16, c8, poisson), ``prefill`` by metric."""
    verdicts = []
    for step, pass_at, fail_below in gate.DECODE:
        value = decode[step]
        verdict = gate.band(step, value, pass_at, fail_below)
        verdicts.append(verdict)
        print(f"{step:7s} decode tok/s, paired  reference -> candidate  {value:+.2f}%  -> {verdict} "
              f"(pass >= {pass_at:+.2f}%, fail < {fail_below:+.2f}%, stop between)")
    for metric in PREFILL_METRICS:
        value = prefill[metric]
        verdict = gate.prefill_band(value)
        verdicts.append(verdict)
        print(f"{metric:29s}  reference -> candidate  {value:+.2f}%  -> {verdict}")
    return verdicts


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.splitlines()[0])
        return 2
    reference, candidate = Path(argv[1]), Path(argv[2])
    missing = [str(path) for path in (d / f"{step}.json" for d in (reference, candidate) for step in STEPS) if not path.is_file()]
    if missing:
        print("ERROR: missing: " + ", ".join(missing))
        return 2
    gate = arm_gate()
    print(f"reference {reference.name} -> candidate {candidate.name} (one pair, judged as the single pair)")
    try:
        decode = {step: gate.rows(reference, candidate, step)["decode tok/s, paired"]["change_pct"] for step in ("c16", "c8", "poisson")}
        prefill_rows = gate.rows(reference, candidate, "prefill")
        prefill = {metric: prefill_rows[metric]["change_pct"] for metric in PREFILL_METRICS}
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: cannot read the suite records: {error}")
        return 2
    verdicts = judge(gate, decode, prefill)
    print("release gate: " + ("PASS" if "fail" not in verdicts and "stop" not in verdicts
                              else "FAIL" if "fail" in verdicts else "STOP: report these lines to the coordinator"))
    return 1 if "fail" in verdicts else 3 if "stop" in verdicts else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
