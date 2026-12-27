#!/usr/bin/env python3
"""The determinism gate of a candidate image on the 1214 weights: two boots against each other and against
the recorded 12 hash lines of the 1214 qualification.

usage: experiments/2026-12-16-copy31-image/scripts/det_record.py RECORD BOOT1_DIR BOOT2_DIR
       experiments/2026-12-16-copy31-image/scripts/det_record.py --one RECORD BOOT_DIR

RECORD is experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt: the output of
det_compare.py over the two boots of the 1214 qualification (site/on-main at e6e05d786), twelve lines of
eight fields ``<boot> <run> identical=True tokens=192 <12 hex> <12 hex> <12 hex> <12 hex>``, six for
det-b2 and six for det-b1. det_compare.py compares boots with each other only ("the digests are this
build's own: nothing recorded is compared"); this script adds the comparison with the record.

Each directory holds lp1.txt, lp2.txt, txt1.txt, txt2.txt, r6g_lp.txt and r6g_txt.txt (read through
det_compare.py's own loader). With two directories, both must be named det-b1 and det-b2, every run must
report identical=True and tokens=192, the repeats must agree within each boot and across the boots, and
every one of the twelve lines must equal the record's line of the same boot and run in all eight fields.
With --one, the six lines of BOOT_DIR must equal the record's det-b1 lines in fields 2 to 8 (the boot
name is not compared). Exit 0 when the record is met, 1 when a line differs or a repeat disagrees,
2 when a file, its JSON line or one of the twelve record lines is missing.
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECORD_LINES = 12
COMPARE = HERE.parents[1] / "2026-12-15-ds1214-qualification" / "scripts" / "det_compare.py"


def compare_module():
    spec = importlib.util.spec_from_file_location("det_compare", COMPARE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record_lines(path: Path, runs: tuple) -> dict:
    """The record's twelve lines by (boot, run): eight fields each, a 12-hex digest in the last four."""
    lines = {}
    for raw in path.read_text().splitlines():
        fields = raw.split()
        if (len(fields) == 8 and fields[0] in ("det-b1", "det-b2") and fields[1] in runs
                and fields[2] == "identical=True" and fields[3] == "tokens=192"
                and all(len(d) == 12 and all(c in "0123456789abcdef" for c in d) for d in fields[4:])):
            lines[(fields[0], fields[1])] = fields
    return lines


def main(argv: list[str]) -> int:
    one = bool(argv[1:2] == ["--one"])
    arguments = argv[2:] if one else argv[1:]
    if len(arguments) != (2 if one else 3):
        print(__doc__.splitlines()[0])
        return 2
    record_path, boots = Path(arguments[0]), [Path(a) for a in arguments[1:]]
    det = compare_module()
    runs = tuple(run for pair in det.RUNS for run in pair)
    try:
        recorded = record_lines(record_path, runs)
        loaded = [{run: det.load(directory, run) for run in runs} for directory in boots]
    except (OSError, ValueError, KeyError) as error:
        print(f"ERROR: {error}")
        return 2
    if len(recorded) != RECORD_LINES:
        print(f"ERROR: {record_path} holds {len(recorded)} of the {RECORD_LINES} recorded hash lines")
        return 2
    problems = 0
    for directory, results in zip(boots, loaded):
        boot = "det-b1" if one else directory.name
        if boot not in ("det-b1", "det-b2"):
            print(f"ERROR: {directory.name} is not det-b1 or det-b2 (the record's boot names)")
            return 2
        for run in runs:
            record = results[run]
            print(det.show(boot, run, record))
            if record["identical"] is not True or record["tokens"] != 192:
                print(f"FAIL {boot} {run}: identical is not true or tokens is not 192")
                problems += 1
            mine = [boot, run, f"identical={record['identical']}", f"tokens={record['tokens']}",
                    *(record[key][:12] for key in det.DIGESTS)]
            theirs = recorded[(boot, run)]
            if mine != theirs:
                print(f"DIFF {boot} {run}: {' '.join(mine[4:])} != record {' '.join(theirs[4:])}")
                problems += 1
    for results in loaded:
        for first, second in det.RUNS[:2]:
            if any(results[first][key] != results[second][key] for key in det.DIGESTS):
                print(f"FAIL: {second} differs from {first} within the boot")
                problems += 1
    if len(loaded) == 2:
        for run in runs:
            if any(loaded[0][run][key] != loaded[1][run][key] for key in det.DIGESTS):
                print(f"FAIL: det-b2 {run} differs from det-b1 {run} across the boots")
                problems += 1
        print("across det-b2 and det-b1: " + ("every run equals its counterpart" if not problems else f"{problems} problem(s)"))
    total = 6 if one else 12
    print(f"record: {total - problems if problems <= total else 0} of {total} lines equal the record in fields "
          f"{'2-8' if one else '1-8'}" + ("" if problems else "; all repeats agree"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
