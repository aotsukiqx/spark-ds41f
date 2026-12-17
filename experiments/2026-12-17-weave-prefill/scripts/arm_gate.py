#!/usr/bin/env python3
"""The gates of item 104 that compare one arm with the same-day control, through Sonar's own comparison.

usage: experiments/2026-12-17-weave-prefill/scripts/arm_gate.py release CONTROL_B1 CONTROL_B2 ARM_B1 ARM_B2
       experiments/2026-12-17-weave-prefill/scripts/arm_gate.py proxy CONTROL_R1 CONTROL_R2 ARM0_R1 ARM0_R2 ARM1_R1 ARM1_R2

``release`` judges Arm 1 against the control on the release-eb1a suite, boot by boot (control b1 with
Arm 1 b1, control b2 with Arm 1 b2; a boot pair whose files are missing is left out and said so). Each
value is Sonar's ``compare`` change of one boot pair, and the mean of the pairs:
  c16, c8   decode tok/s, paired   pass >= -1.00 % | stop -2.00 % .. -1.00 % | fail < -2.00 %
  poisson   decode tok/s, paired   pass >=  0.00 % | stop -1.50 % ..  0.00 % | fail < -1.50 %
  prefill   tok/s at each size     pass -2.00 % .. +2.00 % | stop below -2.00 % down to -3.00 %, or above +2.00 % | fail < -3.00 %
"stop" means: do not go on, report the line to the coordinator and wait for a ruling.

``proxy`` reads the c1 tool-call proxy's c1_tool.json (summary.output_tps.mean) of six runs and prints
every run's value. Arm 1 against Arm 0 is reported with no line (it is the number this window measures).
Arm 0 against the control is a gate on the mean of each arm's two runs: within +-2.00 % the Arm 1 minus
Arm 0 difference is attributable to the switches; outside it, stop and report to the coordinator.

Exit 0 every gate passes (proxy: Arm 0 within the band), 1 a gate fails, 3 a gate stops (and none fails),
2 a run directory or its figure cannot be read.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from spark_ds41f import sonar  # noqa: E402

TOLERANCE = 3.0
# step, metric prefix, pass bound, fail bound (percent); see the module docstring for the three bands
DECODE = (("c16", -1.00, -2.00), ("c8", -1.00, -2.00), ("poisson", 0.00, -1.50))
PROXY_STEP, PROXY_BAND = "c1_tool", 2.00


def band(name: str, value: float, pass_at: float, fail_below: float) -> str:
    """pass at or above pass_at, fail below fail_below, stop in between."""
    if value >= pass_at:
        return "pass"
    return "stop" if value >= fail_below else "fail"


def prefill_band(value: float) -> str:
    if value < -3.00:
        return "fail"
    if -2.00 <= value <= 2.00:
        return "pass"
    return "stop"


def rows(base: Path, candidate: Path, step: str) -> dict:
    main = sonar.module("sonar.__main__")
    _, result = main.compare_results(main.read_json(str(base / f"{step}.json")),
                                     main.read_json(str(candidate / f"{step}.json")), TOLERANCE)
    return {row["metric"]: row for row in result["rows"]}


def release(arguments: list[str]) -> int:
    pairs = [(Path(a), Path(b)) for a, b in ((arguments[0], arguments[2]), (arguments[1], arguments[3]))]
    usable = []
    for control, arm in pairs:
        needed = [d / f"{step}.json" for d in (control, arm) for step in ("c16", "c8", "poisson", "prefill")]
        if all(p.is_file() for p in needed):
            usable.append((control, arm))
        else:
            print(f"left out: {control.name} -> {arm.name} (a step file is missing)")
    if not usable:
        print("ERROR: no boot pair has c16.json, c8.json, poisson.json and prefill.json on both sides")
        return 2
    print(f"{len(usable)} boot pair(s): " + ", ".join(f"{c.name} -> {a.name}" for c, a in usable))
    verdicts = []
    try:
        for step, pass_at, fail_below in DECODE:
            changes = []
            for control, arm in usable:
                row = rows(control, arm, step)["decode tok/s, paired"]
                changes.append(row["change_pct"])
                print(f"{step:7s} decode tok/s, paired  {control.name} -> {arm.name}  {row['change_pct']:+.2f}%  ±{row['ci95_pct']:.2f}%")
            mean = sum(changes) / len(changes)
            verdict = band(step, mean, pass_at, fail_below)
            verdicts.append(verdict)
            rule = f"pass >= {pass_at:+.2f}%, fail < {fail_below:+.2f}%, stop between"
            print(f"{step:7s} decode tok/s, paired  mean of {len(changes)}  {mean:+.2f}%  -> {verdict} ({rule})")
        for metric in ("prefill 32,768 tok/s", "prefill 131,072 tok/s", "prefill 262,144 tok/s"):
            changes = []
            for control, arm in usable:
                row = rows(control, arm, "prefill")[metric]
                changes.append(row["change_pct"])
                print(f"{metric:29s}  {control.name} -> {arm.name}  {row['change_pct']:+.2f}%  ±{row['ci95_pct']:.2f}%")
            mean = sum(changes) / len(changes)
            verdict = prefill_band(mean)
            verdicts.append(verdict)
            print(f"{metric:29s}  mean of {len(changes)}  {mean:+.2f}%  -> {verdict} (pass -2.00% .. +2.00%, fail < -3.00%, stop otherwise)")
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: cannot read the suite records: {error}")
        return 2
    print("release gate: " + ("PASS" if "fail" not in verdicts and "stop" not in verdicts
                              else "FAIL" if "fail" in verdicts else "STOP: report these lines to the coordinator"))
    return 1 if "fail" in verdicts else 3 if "stop" in verdicts else 0


def figure(directory: Path) -> float:
    path = directory / f"{PROXY_STEP}.json"
    record = json.loads(path.read_text())
    return ((record.get("summary") or {}).get("output_tps") or {})["mean"]


def proxy(arguments: list[str]) -> int:
    try:
        values = [figure(Path(a)) for a in arguments]
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: cannot read a proxy run: {error}")
        return 2
    names = ("control r1", "control r2", "Arm 0 r1", "Arm 0 r2", "Arm 1 r1", "Arm 1 r2")
    for name, argument, value in zip(names, arguments, values):
        print(f"{name:11s} {Path(argument).name:12s} output tok/s {value:.3f}")
    control = (values[0] + values[1]) / 2
    arm0 = (values[2] + values[3]) / 2
    arm1 = (values[4] + values[5]) / 2
    for index in (0, 1):
        print(f"run {index + 1}: Arm 1 - Arm 0 {values[4 + index] / values[2 + index] * 100 - 100:+.2f}%; "
              f"Arm 0 - control {values[2 + index] / values[index] * 100 - 100:+.2f}%")
    print(f"mean of two runs: control {control:.3f}, Arm 0 {arm0:.3f}, Arm 1 {arm1:.3f} output tok/s")
    print(f"Arm 1 - Arm 0 {arm1 / arm0 * 100 - 100:+.2f}% (reported, no line)")
    between = arm0 / control * 100 - 100
    verdict = "PASS" if abs(between) <= PROXY_BAND else "STOP: report this line to the coordinator"
    print(f"Arm 0 - control {between:+.2f}% -> {verdict} (pass within +-{PROXY_BAND:.2f}%; outside, the Arm 1 difference is not attributable to the switches)")
    return 0 if verdict == "PASS" else 3


def main(argv: list[str]) -> int:
    command, arguments = (argv[1] if len(argv) > 1 else ""), argv[2:]
    if command == "release" and len(arguments) == 4:
        return release(arguments)
    if command == "proxy" and len(arguments) == 6:
        return proxy(arguments)
    print(__doc__.splitlines()[0])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
