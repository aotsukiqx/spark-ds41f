#!/usr/bin/env python3
"""Sonar's verdict table over suite runs whose suite definitions differ but share steps.

usage: by_id_table.py RUN LABEL [LABEL...] [--reference-repeat LABEL|PATH | --no-reference-repeat]
                      [--suites-dir DIR] [--checkout DIR]

scripts/sonar_table.py hands Sonar's suite.compare runs of ONE suite: it refuses different
suites ("a changed suite is a new suite") and zips the two runs' steps by position. A
screening subset of a suite (sched-yield-screen: six of release-eb1a v4's nine steps,
verbatim) is judged against the release suite's recorded run here: the runs' steps are paired
by id, a pair whose step definitions (command and arguments) differ is refused, and a step
either run lacks is left out. Two runs of one suite go through Sonar's own compare
unchanged. Everything else (the comparisons, intervals, recorded A/A floors, verdicts and
the rows-a-step block) is Sonar's, through scripts/sonar_table.py's own imports; the
arguments are scripts/sonar_table.py's.
"""
import argparse
import json
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run")
    parser.add_argument("labels", nargs="*")
    parser.add_argument("--suites-dir", type=Path)
    parser.add_argument("--checkout", default=str(Path.home() / "nvmodels" / "spark-ds41f"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--reference-repeat")
    group.add_argument("--no-reference-repeat", action="store_true")
    args = parser.parse_args(sys.argv[1:])
    checkout = Path(args.checkout).resolve()
    sys.path.insert(0, str(checkout / "scripts"))
    sys.path.insert(0, str(checkout))
    os.chdir(checkout)
    import sonar_table

    sonar = sonar_table.sonar
    os.environ.update(sonar.environment())
    suite = sonar.module("sonar.suite")
    same_suite = suite.compare

    def definition(index: dict, step_id: str) -> tuple | None:
        return next(((step.get("command"), step.get("args", {})) for step in index["suite"]["steps"]
                     if step["id"] == step_id), None)

    def by_id(read_json, base_dir, candidate_dir, compare_one):
        base, candidate = (json.loads((Path(d) / "suite.json").read_text()) for d in (base_dir, candidate_dir))
        if base["suite_sha256"] == candidate["suite_sha256"]:
            return same_suite(read_json, base_dir, candidate_dir, compare_one)
        theirs = {step["id"]: step for step in candidate["steps"]}
        steps = {}
        for mine in base["steps"]:
            theirs_step = theirs.get(mine["id"])
            if theirs_step is None:
                continue
            if definition(base, mine["id"]) != definition(candidate, mine["id"]):
                raise SystemExit(f"step {mine['id']} differs between {base['suite']['name']} and "
                                 f"{candidate['suite']['name']}: not the same measurement")
            if mine["exit"] != 0 or theirs_step["exit"] != 0:
                steps[mine["id"]] = {"skipped": f"exit {mine['exit']} / {theirs_step['exit']}"}
                continue
            missing = [str(Path(d) / r["output"]) for d, r in ((base_dir, mine), (candidate_dir, theirs_step))
                       if not (Path(d) / r["output"]).is_file()]
            if missing:
                steps[mine["id"]] = {"skipped": "not kept: " + ", ".join(missing)}
                continue
            steps[mine["id"]] = compare_one(read_json(str(Path(base_dir) / mine["output"])),
                                            read_json(str(Path(candidate_dir) / theirs_step["output"])))
        return {"suite": f"{base['suite']['name']} {base['suite_sha256'][:12]} -> "
                         f"{candidate['suite']['name']} {candidate['suite_sha256'][:12]}",
                "suite_sha256": base["suite_sha256"], "labels": [base.get("label"), candidate.get("label")],
                "steps": steps}

    suite.compare = by_id
    sonar_table.table(args.run, args.labels, args.suites_dir, args.reference_repeat,
                      not args.no_reference_repeat)
    return 0


if __name__ == "__main__":
    sys.exit(main())
