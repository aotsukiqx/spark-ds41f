#!/usr/bin/env python3
"""The release-test gate's first half, on the head's checkout: triage, gate manifest, bundles, commands.

usage: experiments/2026-12-17-weave-prefill/scripts/rt_bundles.py TREE IMAGE LABEL MODEL_SNAPSHOT OUTDIR

TREE is the prepared vLLM checkout of the candidate (.work/build/vllm-19f2c20ed4d6-*/src/vllm on the
head, at the series' head). Three steps, each stopping the script when its count is not the expected one:
  1. scripts/release_tests.py check TREE BASE HEAD: the stack's and the series' test files, classified by
     config/release-tests.json (0875 adds tests/v1/spec_decode/test_concave_copy31_marginal_tau.py, which
     this branch classifies as gate): "235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61};
     0 problems".
  2. release_tests.py gate TREE HEAD OUTDIR/manifests/gate-manifest.json: "175 gate files".
  3. The gate files, sorted, in bundles of ten ( eighteen: b00 .. b17) under ~/spark-lab/bundles/LABEL/bNN
     through release_tests.py bundle, each with its docker command (scripts/lab.py kernel-local --dry-run)
     in OUTDIR/cmds/bNN.cmd and its part manifest in OUTDIR/manifests/LABEL-bNN.json. As in the 12-01 and
     12-15 gates, each bundle's candidate.json then points DS41F_SNAPSHOT and the /hub mount at the site's
     node-local weights (MODEL_SNAPSHOT, here DeepSeek-V4.1-Flash-1214): the default is the recipe's
     upstream hub cache, which this site does not have.
Exit 0 when the three steps give their counts; 1 a count differs (the lines are printed); 2 a bundle or
its dry-run command fails. The commands hardcode /home/colin/spark-lab/bundles/LABEL/bNN, the same path on
every node: copy the bundle directory and OUTDIR/cmds to the three workers before launching.
"""
import json
import subprocess
import sys
from pathlib import Path

BASE = "19f2c20ed4d64ae22bd009ceacadd85e2a81e354"
EXPECTED_CHECK = "235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61}; 0 problems"
EXPECTED_GATE_FILES = 175
CHUNK = 10
NEW_TEST = "tests/v1/spec_decode/test_concave_copy31_marginal_tau.py"


def run(*command: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *command], capture_output=True, text=True, stdin=subprocess.DEVNULL)


def main(argv: list[str]) -> int:
    if len(argv) != 6:
        print(__doc__.splitlines()[0])
        return 2
    tree, image, label, snapshot, out = argv[1], argv[2], argv[3], argv[4], Path(argv[5]).expanduser()
    (out / "manifests").mkdir(parents=True, exist_ok=True)
    (out / "cmds").mkdir(parents=True, exist_ok=True)
    checked = run("scripts/release_tests.py", "check", tree, BASE, "HEAD")
    print("check: " + checked.stdout.strip().replace("\n", " | ") + f" (rc={checked.returncode})")
    if checked.returncode or EXPECTED_CHECK not in checked.stdout:
        print("ABORT: the triage is not the expected one")
        return 1
    manifest = out / "manifests" / "gate-manifest.json"
    gated = run("scripts/release_tests.py", "gate", tree, "HEAD", str(manifest))
    print("gate: " + gated.stdout.strip() + f" (rc={gated.returncode})")
    files = sorted(json.loads(manifest.read_text())["files"])
    if gated.returncode or len(files) != EXPECTED_GATE_FILES or NEW_TEST not in files:
        print(f"ABORT: {len(files)} gate files, {EXPECTED_GATE_FILES} expected, among them {NEW_TEST}")
        return 1
    bundles = Path.home() / "spark-lab" / "bundles" / label
    for index in range(0, len(files), CHUNK):
        number, name = index // CHUNK, f"b{index // CHUNK:02d}"
        part = dict(json.loads(manifest.read_text()), files={f: json.loads(manifest.read_text())["files"][f] for f in files[index:index + CHUNK]})
        part_path = out / "manifests" / f"{label}-{name}.json"
        part_path.write_text(json.dumps(part, indent=1, sort_keys=True) + "\n")
        directory = bundles / name
        made = run("scripts/release_tests.py", "bundle", str(part_path), image, str(directory), f"{label}-{name}")
        if made.returncode:
            print(f"ABORT: bundle {name}: {made.stderr.strip()[-300:]}")
            return 2
        # The site's weights, as the 11-29, 12-01 and 12-15 gates' bundles carry them
        candidate_path = directory / "candidate.json"
        candidate = json.loads(candidate_path.read_text())
        candidate["env"]["DS41F_SNAPSHOT"] = snapshot
        candidate["mounts"] = [["~/nvmodels", "/hub"] if mount[1] == "/hub" else mount for mount in candidate["mounts"]]
        candidate["description"] += (f" Model mounts and DS41F_SNAPSHOT point at the site's node-local weights "
                                     f"({snapshot}), as serving mounts it.")
        candidate_path.write_text(json.dumps(candidate, indent=2) + "\n")
        dry = run("scripts/lab.py", "kernel-local", str(directory), "--dry-run")
        if dry.returncode:
            print(f"ABORT: dry-run {name}: {dry.stderr.strip()[-300:]}")
            return 2
        (out / "cmds" / f"{name}.cmd").write_text(dry.stdout.strip() + "\n")
        print(f"{name}: {len(files[index:index + CHUNK])} files {files[index]} .. {files[min(index + CHUNK, len(files)) - 1]} | {made.stdout.strip()}")
    last = f"b{(len(files) - 1) // CHUNK:02d}"
    print(f"bundles ready: {(len(files) + CHUNK - 1) // CHUNK} (b00..{last}), {len(files)} files; image {image}; snapshot {snapshot}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
