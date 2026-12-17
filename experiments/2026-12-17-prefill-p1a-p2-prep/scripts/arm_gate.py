#!/usr/bin/env python3
"""The screening gates for P1a and P2 against the same-day control, through Sonar's comparison.

usage: experiments/2026-12-17-prefill-p1a-p2-prep/scripts/arm_gate.py screen CONTROL_B1 CONTROL_B2 ARM_B1 ARM_B2
       experiments/2026-12-17-prefill-p1a-p2-prep/scripts/arm_gate.py record BOOT_DIR RECORD_DIR

``screen`` pairs control b1 with arm b1 and control b2 with arm b2 (a pair whose c16.json, grid.json
or prefill.json is missing is left out and said so; a skipped second boot leaves one pair), judges
the mean of the pairs on the screen-prefill-eb1a suite, and prints every pair:
  c16     decode tok/s, paired   pass >= -1.00 % | stop -2.00 % .. -1.00 % | fail < -2.00 %
  grid    decode geometric mean  pass <= +1.00 % | stop +1.00 % .. +2.00 % | fail > +2.00 %
          (step_ms: positive means a slower decode step)
  prefill 32,768 / 131,072 / 262,144 tok/s
                                 pass >= -2.00 % | stop -3.00 % .. -2.00 % | fail < -3.00 %
                                 (a positive change is the screen's signal and is reported, never failed)
"stop" means: do not go on, report the line to the coordinator and wait for a ruling.

``record`` prints one boot against the recorded production suite run (no gate; exit 0 when readable).

Exit: screen 0 every gate passes, 1 a gate fails, 3 a gate stops, 2 a run directory or its rows
cannot be read.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from spark_ds41f import sonar  # noqa: E402

TOLERANCE = 3.0
PREFILL = ("prefill 32,768 tok/s", "prefill 131,072 tok/s", "prefill 262,144 tok/s")
STEPS = ("c16", "grid", "prefill")


def rows(base: Path, candidate: Path, step: str) -> dict:
    main = sonar.module("sonar.__main__")
    _, result = main.compare_results(main.read_json(str(base / f"{step}.json")),
                                     main.read_json(str(candidate / f"{step}.json")), TOLERANCE)
    return {row["metric"]: row for row in result["rows"]}


def decode_band(value: float) -> str:
    if value < -2.00:
        return "fail"
    return "pass" if value >= -1.00 else "stop"


def grid_band(value: float) -> str:
    if value > 2.00:
        return "fail"
    return "pass" if value <= 1.00 else "stop"


def prefill_band(value: float) -> str:
    if value < -3.00:
        return "fail"
    return "pass" if value >= -2.00 else "stop"


def screen(arguments: list[str]) -> int:
    pairs = [(Path(a), Path(b)) for a, b in ((arguments[0], arguments[2]), (arguments[1], arguments[3]))]
    usable = []
    for control, arm in pairs:
        needed = [d / f"{step}.json" for d in (control, arm) for step in STEPS]
        if all(p.is_file() for p in needed):
            usable.append((control, arm))
        else:
            print(f"left out: {control} -> {arm} (a step file is missing)")
    if not usable:
        print("ERROR: no boot pair has c16.json, grid.json and prefill.json on both sides")
        return 2
    print(f"{len(usable)} boot pair(s): " + ", ".join(f"{c} -> {a}" for c, a in usable))
    verdicts = []
    try:
        for step, metric, band, rule in (
            ("c16", "decode tok/s, paired", decode_band,
             "pass >= -1.00%, fail < -2.00%, stop between"),
            ("grid", "decode geometric mean (20)", grid_band,
             "pass <= +1.00% slower, fail > +2.00%, stop between (step_ms)"),
        ):
            changes = []
            for control, arm in usable:
                row = rows(control, arm, step)[metric]
                changes.append(row["change_pct"])
                print(f"{step:7s} {metric:25s} {control.parent.name}/{control.name} -> {arm.parent.name}/{arm.name}  "
                      f"{row['change_pct']:+.2f}%  ±{row['ci95_pct']:.2f}%")
            mean = sum(changes) / len(changes)
            verdict = band(mean)
            verdicts.append(verdict)
            print(f"{step:7s} {metric:25s} mean of {len(changes)}  {mean:+.2f}%  -> {verdict} ({rule})")
        for metric in PREFILL:
            changes = []
            for control, arm in usable:
                row = rows(control, arm, "prefill")[metric]
                changes.append(row["change_pct"])
                print(f"{metric:29s}  {control.parent.name}/{control.name} -> {arm.parent.name}/{arm.name}  "
                      f"{row['change_pct']:+.2f}%  ±{row['ci95_pct']:.2f}%")
            mean = sum(changes) / len(changes)
            verdict = prefill_band(mean)
            verdicts.append(verdict)
            print(f"{metric:29s}  mean of {len(changes)}  {mean:+.2f}%  -> {verdict} "
                  "(pass >= -2.00%, fail < -3.00%, stop between; positive reported)")
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: cannot read the suite records: {error}")
        return 2
    print("screen gate: " + ("PASS" if "fail" not in verdicts and "stop" not in verdicts
                             else "FAIL" if "fail" in verdicts else "STOP: report these lines to the coordinator"))
    return 1 if "fail" in verdicts else 3 if "stop" in verdicts else 0


def record(arguments: list[str]) -> int:
    boot, reference = Path(arguments[0]), Path(arguments[1])
    try:
        for step, metric in (("c16", "decode tok/s, paired"), ("grid", "decode geometric mean (20)")):
            row = rows(reference, boot, step)[metric]
            print(f"{step:7s} {metric:25s} record -> boot  {row['change_pct']:+.2f}%  ±{row['ci95_pct']:.2f}%")
        table = rows(reference, boot, "prefill")
        for metric in PREFILL:
            row = table[metric]
            print(f"{metric:29s}  record -> boot  {row['change_pct']:+.2f}%  ±{row['ci95_pct']:.2f}%")
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: cannot read the suite records: {error}")
        return 2
    print(f"record comparison: {boot} against {reference} (no gate)")
    return 0


def main(argv: list[str]) -> int:
    command, arguments = (argv[1] if len(argv) > 1 else ""), argv[2:]
    if command == "screen" and len(arguments) == 4:
        return screen(arguments)
    if command == "record" and len(arguments) == 2:
        return record(arguments)
    print(__doc__.splitlines()[0])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
