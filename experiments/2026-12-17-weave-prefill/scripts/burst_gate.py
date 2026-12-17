#!/usr/bin/env python3
"""The burst gate of item 104: a weave arm against the same-day control on the burst replay.

usage: burst_gate.py CONTROL_DIR ARM_DIR [ARM_DIR_2 ...]

Each directory holds one replay (replay.sh's OUT_DIR: engine.log, requests.jsonl). The readings are
burst_read.py's from the engine's 10-second line: per-stream decode tok/s over the windows under prefill
(``Running > 4``), the worst 10 s, and the four long prompts' walls. The owner asked for a fix that
improves both ends: the decoding streams and the long prompts. So the gate has two lines per arm, each
judged on the mean of the arm's directories when more than one is given:

  streams   per-stream decode tok/s against the control's   pass >= +25 %   | stop +10 % .. +25 %   | fail < +10 %
  prompts   the four long prompts' walls against the        pass <= +25 %   | stop +25 % .. +40 %   | fail > +40 %
            control's (sum of the four; lower is better)

The bands are written here so the window worker does not choose them. 25 % on both: the 12-17 replay
measured +50 % streams at the 4,096 tier for +30 % walls and +104 % for +60 % (Prometheus reading,
run-1217 and its reverse), so a share between those tiers should land near +25 % on both, and a budget
that buys neither is not worth an image. Exit 0 every arm passes, 3 one stops (and none fails), 1 one
fails, 2 a reading is missing.
"""
import sys
from pathlib import Path

import importlib.util

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("burst_read", HERE.parent / "scripts" / "burst_read.py")
read = importlib.util.module_from_spec(spec)
spec.loader.exec_module(read)

STREAMS = (25.0, 10.0)   # pass at or above, fail below (percent)
PROMPTS = (25.0, 40.0)   # pass at or below, fail above (percent)


def reading(directory: Path):
    log = (directory / "engine.log").read_text() if (directory / "engine.log").is_file() else ""
    engine = read.read_engine(read.engine_rows(log))
    requests = read.read_requests(directory)
    if engine is None or requests is None:
        return None
    return {"streams": engine["per_stream"], "worst": engine["worst_10s"], "walls": sum(requests["wall_s"]),
            "ok": requests["ok"]}


def mean(values):
    return sum(values) / len(values)


def verdict(value: float, pass_at: float, fail_beyond: float, higher_is_better: bool) -> str:
    if higher_is_better:
        return "pass" if value >= pass_at else "stop" if value >= fail_beyond else "fail"
    return "pass" if value <= pass_at else "stop" if value <= fail_beyond else "fail"


def main(argv):
    if len(argv) < 3:
        print(__doc__.splitlines()[0])
        return 2
    control = [reading(Path(a)) for a in argv[1].split(",")]
    if any(c is None or c["ok"] != 4 for c in control):
        print(f"ERROR: the control's readings are missing or a long prompt failed: {argv[1]}")
        return 2
    verdicts = []
    for argument in argv[2:]:
        arms = [reading(Path(a)) for a in argument.split(",")]
        if any(a is None or a["ok"] != 4 for a in arms):
            print(f"ERROR: a reading of {argument} is missing or a long prompt failed")
            return 2
        name = Path(argument.split(",")[0]).name
        streams = (mean([a["streams"] for a in arms]) / mean([c["streams"] for c in control]) - 1) * 100
        worst = (mean([a["worst"] for a in arms]) / mean([c["worst"] for c in control]) - 1) * 100
        walls = (mean([a["walls"] for a in arms]) / mean([c["walls"] for c in control]) - 1) * 100
        v_streams = verdict(streams, STREAMS[0], STREAMS[1], True)
        v_prompts = verdict(walls, PROMPTS[0], PROMPTS[1], False)
        verdicts += [v_streams, v_prompts]
        print(f"{name:12s} streams {mean([a['streams'] for a in arms]):5.1f} tok/s per stream "
              f"(control {mean([c['streams'] for c in control]):5.1f}) {streams:+6.1f}%  worst 10 s "
              f"{mean([a['worst'] for a in arms]):5.1f} (control {mean([c['worst'] for c in control]):5.1f}) {worst:+6.1f}%  -> {v_streams}")
        print(f"{'':12s} prompts walls {mean([a['walls'] for a in arms]):6.1f} s "
              f"(control {mean([c['walls'] for c in control]):6.1f}) {walls:+6.1f}%  -> {v_prompts}")
        print(f"{'':12s} lines: streams pass >= +{STREAMS[0]:.0f}%, fail < +{STREAMS[1]:.0f}%, stop between; "
              f"prompts pass <= +{PROMPTS[0]:.0f}%, fail > +{PROMPTS[1]:.0f}%, stop between")
    print("burst gate: " + ("PASS" if "fail" not in verdicts and "stop" not in verdicts
                            else "FAIL" if "fail" in verdicts else "STOP: report these lines to the coordinator"))
    return 1 if "fail" in verdicts else 3 if "stop" in verdicts else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
