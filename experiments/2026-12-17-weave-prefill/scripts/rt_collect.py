#!/usr/bin/env python3
"""The release-test gate's second half, on the head: gather every bundle's per-file lines and compare them
with the 1201 baseline file by file.

usage: experiments/2026-12-17-weave-prefill/scripts/rt_collect.py LABEL RTDIR OUTDIR
       experiments/2026-12-17-weave-prefill/scripts/rt_collect.py --compare RESULTS.jsonl

Every node's ~/.cache/spark-lab/compile/release-tests/LABEL-bNN/results.jsonl is read (the head locally,
the workers over ssh -n) into OUTDIR/results.jsonl with its node and bundle, and each bundle's log
RTDIR/results/LABEL/bNN.log must end with rc=0. The baseline is
experiments/2026-12-01-sched-yield-qual/receipts/release-tests/results.jsonl: 174 files of the same gate on
the 1201 image (spark-ds41f-1201), every one status ok with its passed/failed/error/skipped counts.
The rule: every file of this run is status ok with no failure; every baseline file is measured; the
per-file counts equal the baseline's for every file but those the series changed (EXEMPT, below), whose
counts may differ; the new file of 0875 is measured and ok.

--compare judges a results.jsonl that was already collected (the desk check of the rule on real lines; the
bundle logs are not read then).

Exit 0 when the gate holds, 1 when a rule fails (the lines are printed), 2 when a node cannot be read or
a bundle has no results.
"""
import collections
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASELINE = ROOT / "experiments/2026-12-01-sched-yield-qual/receipts/release-tests/results.jsonl"
NODES = (("spark-eb1a", None), ("spark-141e", "spark-141e"), ("spark-a89f", "spark-a89f"), ("spark-2fe7", "spark-2fe7"))
COUNTS = ("passed", "failed", "error", "skipped")
# The two source files the patches change under vllm/ and the gate tests that read what they change:
# 0876 changes tests/v1/spec_decode/test_adaptive_verification.py itself (it adds a test), and
# tests/v1/structured_output/test_copy_draft_bitmask_rows.py reads the copy-draft configuration fields that
# 0875 adds to vllm/config/speculative.py. 0877 changes vllm/v1/core/sched/scheduler.py and its gate test is
# tests/v1/core/test_prefill_yield.py. Their counts may differ from the baseline's; no other file's may.
EXEMPT = ("tests/v1/spec_decode/test_adaptive_verification.py", "tests/v1/structured_output/test_copy_draft_bitmask_rows.py",
          "tests/v1/core/test_prefill_yield.py")
NEW = "tests/v1/spec_decode/test_concave_copy31_marginal_tau.py"


def sh(host: str | None, command: str) -> str:
    if host is None:
        return subprocess.run(["sh", "-c", command], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout
    return subprocess.run(["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, command],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout


def collect(label: str, rtdir: str) -> tuple[list[dict], dict[str, str], list[str]]:
    results, rcs, unreadable = [], {}, []
    for node, host in NODES:
        names = sh(host, f"ls ~/.cache/spark-lab/compile/release-tests/ 2>/dev/null | grep '^{label}-'").split()
        if not names:
            unreadable.append(f"{node}: no {label}-bNN result directory")
        for lab in names:
            lines = [line for line in sh(host, f"cat ~/.cache/spark-lab/compile/release-tests/{lab}/results.jsonl 2>/dev/null").splitlines()
                     if line.strip()]
            if not lines:
                unreadable.append(f"{node}: {lab} has no results.jsonl lines")
            for line in lines:
                record = json.loads(line)
                record["node"], record["bundle"] = node, lab
                results.append(record)
            rcs[lab] = sh(host, f"grep -h '^rc=' {rtdir}/results/{label}/{lab[len(label) + 1:]}.log 2>/dev/null").strip()
    return results, rcs, unreadable


def judge(results: list[dict], rcs: dict[str, str] | None) -> int:
    base = {}
    for line in BASELINE.read_text().splitlines():
        if line.strip():
            record = json.loads(line)
            base[record["file"]] = record
    mine = {record["file"]: record for record in results}
    totals = collections.Counter()
    for record in results:
        for key in COUNTS:
            totals[key] += record.get(key, 0)
    bad_rc = {} if rcs is None else {lab: rc for lab, rc in rcs.items() if not rc.startswith("rc=0 ")}
    not_ok = sorted(f for f, r in mine.items() if r.get("status") != "ok" or r.get("failures"))
    missing = sorted(set(base) - set(mine))
    differences = sorted(f for f in set(base) & set(mine) if f not in EXEMPT
                         and any(base[f].get(k, 0) != mine[f].get(k, 0) for k in COUNTS))
    print(f"{len(results)} file lines; totals {dict(totals)}; baseline {len(base)} files")
    print("bundles whose log does not end with rc=0: " + ("not read (--compare)" if rcs is None
          else f"{len(bad_rc)}" + (f" {bad_rc}" if bad_rc else "")))
    print(f"files not ok or with failures: {len(not_ok)}" + (f" {not_ok}" if not_ok else ""))
    print(f"baseline files not measured: {len(missing)}" + (f" {missing}" if missing else ""))
    print(f"files whose counts differ from the baseline (outside the {len(EXEMPT)} exempt): {len(differences)}")
    for f in differences:
        print(f"  {f}: baseline {[base[f].get(k, 0) for k in COUNTS]} -> {[mine[f].get(k, 0) for k in COUNTS]}")
    for f in EXEMPT:
        if f in base and f in mine:
            print(f"  exempt {f}: baseline {[base[f].get(k, 0) for k in COUNTS]} -> {[mine[f].get(k, 0) for k in COUNTS]}")
    print(f"new file {NEW}: " + ("measured, status " + str(mine[NEW].get("status")) if NEW in mine else "NOT measured"))
    ok = (not bad_rc and not not_ok and not missing and not differences and NEW in mine and mine[NEW].get("status") == "ok")
    print("release-test gate: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--compare"] and len(argv) == 3:
        lines = [line for line in Path(argv[2]).read_text().splitlines() if line.strip()]
        try:
            return judge([json.loads(line) for line in lines], None)
        except json.JSONDecodeError as error:
            print(f"ERROR: {argv[2]}: {error}")
            return 2
    if len(argv) != 4:
        print(__doc__.splitlines()[0])
        return 2
    label, rtdir, out = argv[1], argv[2], Path(argv[3]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    try:
        results, rcs, unreadable = collect(label, rtdir)
    except json.JSONDecodeError as error:
        print(f"ERROR: a results.jsonl line is not JSON: {error}")
        return 2
    if unreadable:
        print("ERROR: " + "; ".join(unreadable))
        return 2
    (out / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in results))
    return judge(results, rcs)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
