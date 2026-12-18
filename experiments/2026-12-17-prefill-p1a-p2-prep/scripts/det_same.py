#!/usr/bin/env python3
"""Compare the six determinism runs of two boots field by field (the digests and identical/tokens).

usage: experiments/2026-12-17-prefill-p1a-p2-prep/scripts/det_same.py BOOT_A BOOT_B

Each directory holds lp1.txt, lp2.txt, txt1.txt, txt2.txt, r6g_lp.txt and r6g_txt.txt, the
output of scripts/sonar_determinism.py URL [--no-logprobs] and of
experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide
[--no-logprobs] URL (read through det_compare.py's own loader). Exit 0 when every run of
both boots has identical=True, tokens=192 and all four digests equal between the boots;
1 when one differs; 2 when a file or its JSON line is missing.
"""
import importlib.util
import sys
from pathlib import Path

COUPLED = (
    Path(__file__).resolve().parents[1] / "2026-12-15-ds1214-qualification" / "scripts" / "det_compare.py"
)
FALLBACK = Path(__file__).resolve().parents[3] / "experiments" / "2026-12-15-ds1214-qualification" / "scripts" / "det_compare.py"


def det_module():
    path = COUPLED if COUPLED.is_file() else FALLBACK
    spec = importlib.util.spec_from_file_location("det_compare", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.splitlines()[0])
        return 2
    det = det_module()
    runs = tuple(run for pair in det.RUNS for run in pair)
    try:
        a, b = (Path(x) for x in argv[1:3])
        loaded = [{run: det.load(directory, run) for run in runs} for directory in (a, b)]
    except (OSError, ValueError, KeyError, ModuleNotFoundError) as error:
        print(f"ERROR: {error}")
        return 2
    problems = 0
    for directory, results in zip((a, b), loaded):
        for run in runs:
            record = results[run]
            print(det.show(directory.name, run, record))
            if record["identical"] is not True or record["tokens"] != 192:
                print(f"FAIL {directory.name} {run}: identical is not true or tokens is not 192")
                problems += 1
    for run in runs:
        mine = [loaded[1][run][key] for key in det.DIGESTS]
        theirs = [loaded[0][run][key] for key in det.DIGESTS]
        if mine != theirs:
            print(f"DIFF {run}: {a.name} {' '.join(x[:12] for x in theirs)} != {b.name} {' '.join(x[:12] for x in mine)}")
            problems += 1
    print(f"same-boot determinism: {len(runs)} runs, " + ("all equal in 1-8" if not problems else f"{problems} problem(s)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
