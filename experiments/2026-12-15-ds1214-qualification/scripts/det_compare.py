#!/usr/bin/env python3
"""Compare the six determinism runs of one 1214 boot with each other, and with another boot's.

usage: experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py BOOT1_DIR [BOOT2_DIR]

Each directory holds lp1.txt, lp2.txt, txt1.txt, txt2.txt, r6g_lp.txt and r6g_txt.txt: one JSON
line per run, the output of ``scripts/sonar_determinism.py URL [URL --no-logprobs]`` and of
``experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide [URL
--no-logprobs]``. Prints one line per run: ``identical`` and the first 12 hex digits of its four
digests. Within a boot, the second run of each tool must equal its first (the weights changed, so
the digests are this build's own: nothing recorded is compared). With two directories, every run
of the second boot must equal its counterpart of the first. Exit 0 when every comparison holds,
1 when one fails, 2 when a file or its JSON line is missing.
"""
import json
import sys
from pathlib import Path

RUNS = (("lp1", "lp2"), ("txt1", "txt2"), ("r6g_lp",), ("r6g_txt",))
DIGESTS = ("reference_sha256", "long_sha256", "reference_text_sha256", "long_text_sha256")
KEYS = ("identical", "tokens", *DIGESTS)


def load(directory: Path, run: str) -> dict:
    path = directory / f"{run}.txt"
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing")
    lines = [line for line in path.read_text().splitlines() if line.startswith('{"summary"')]
    if not lines:
        raise ValueError(f"{path} holds no JSON summary line (the run did not finish)")
    record = json.loads(lines[-1])
    missing = [key for key in KEYS if key not in record]
    if missing:
        raise ValueError(f"{path}: the summary lacks {', '.join(missing)}")
    return {key: record[key] for key in KEYS}


def show(boot: str, run: str, record: dict) -> str:
    digests = " ".join(record[key][:12] for key in DIGESTS)
    return f"{boot} {run:7s} identical={record['identical']} tokens={record['tokens']} {digests}"


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__.splitlines()[0])
        return 2
    boots = {}
    try:
        for argument in argv[1:]:
            directory = Path(argument)
            boots[directory.name] = {run: load(directory, run) for pair in RUNS for run in pair}
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}")
        return 2
    names = list(boots)
    failures = 0
    for boot, runs in boots.items():
        for run, record in runs.items():
            print(show(boot, run, record))
            if record["identical"] is not True or record["tokens"] != 192:
                print(f"FAIL {boot} {run}: identical is not true or tokens is not 192")
                failures += 1
        for first, second in RUNS[:2]:
            if any(runs[first][key] != runs[second][key] for key in DIGESTS):
                print(f"FAIL {boot}: {second} differs from {first} within the boot")
                failures += 1
    if len(names) == 2:
        first, second = names
        for run in boots[first]:
            if any(boots[first][run][key] != boots[second][run][key] for key in DIGESTS):
                print(f"FAIL {second} {run} differs from {first} {run} across the boots")
                failures += 1
        print(f"across {first} and {second}: " + ("every run equals its counterpart" if not failures else f"{failures} difference(s)"))
    else:
        print(f"within {names[0]}: " + ("both repeats equal" if not failures else f"{failures} difference(s)"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
