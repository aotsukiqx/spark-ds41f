#!/usr/bin/env python3
"""Show that the second brief's checks fail when the brief (or restore.sh) is changed in one place.

Each mutation below copies ``suites-window-brief.md`` (or ``restore.sh``) to a temporary directory,
changes exactly one thing, and runs ``brief_check.py --only suites --suites <copy>`` (the first
brief is not touched by any of them); the check lines that FAIL are printed and must include the
ones named for that mutation. The unmutated brief runs last and must pass everything. Nothing
mutated is left in the repository; refusing ssh, scp, sftp and rsync stubs are first on PATH.
Run from the repository root:

    python3 experiments/2026-12-15-ds1214-qualification/scripts/suites_mutation_check.py
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BRIEF = HERE.parent / "suites-window-brief.md"
CHECK = HERE / "brief_check.py"
NEW_41 = ('ZERO=$(cat ~/rt1215/drop-1017.spark-eb1a.txt ~/rt1215/drop-1017.spark-a89f.txt ~/rt1215/drop-1017.spark-2fe7.txt '
          '~/rt1215/drop-1017.spark-141e.txt 2>/dev/null | grep -c \'^rc=0$\')\n'
          '[ "$ZERO" = 4 ] || { echo "ABORT: nodes whose removal ended with rc=0: ${ZERO} of 4"; exit 3; }\n')
OLD_41 = ('if grep -L \'^rc=0$\' ~/rt1215/drop-1017.*.txt; then echo "ABORT: a node did not remove its files"; exit 3; fi\n')
DEV_ARM = "experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json"
PROD_ARM = "experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json"
SAMPLED_DIR = "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled"
REPACKED_JUDGMENT = '  if [ "$REPACKED" != 8 ] || [ "$REUSED" != 0 ] || [ "$ZERO" != 0 ]; then ENGRAM_BAD=1; fi\n'
MUTATIONS = (
    # name, what changes, the check lines that must FAIL
    ("grep-L-back-in-4.1", "brief", [("the two rc=0-counting lines", "back to the old grep -L line", NEW_41, OLD_41)],
     ["suites: 4.1 differs by one line", "suites: no grep -L", "suites: 4.1 body: four nodes exit 0"]),
    ("stop-gate-sleep-11", "brief", [("2.3 body", "sleep 10 becomes sleep 11", "  sleep 10\ndone\nif [ \"$INFLIGHT\" != \"0\" ]",
                                                    "  sleep 11\ndone\nif [ \"$INFLIGHT\" != \"0\" ]")],
     ["reused code byte for byte: 2.3"]),
    ("single-stream-without-cool-timeout", "brief", [("4.3 command", "--cool-timeout 900 removed",
                                                      "--cool-below 60 --cool-timeout 900 --label 1214-b3 --output ~/rt1215/suites/1214-single-stream",
                                                      "--cool-below 60 --label 1214-b3 --output ~/rt1215/suites/1214-single-stream")],
     ["suites: suite commands: exactly two"]),
    ("sampled-compare-directory-misspelt", "brief", [("4.4 command", "the --compare directory loses a letter",
                                                      SAMPLED_DIR + " --allow-mismatch", SAMPLED_DIR[:-2] + "dd --allow-mismatch")],
     ["suites: suite commands: exactly two"]),
    ("ssh-in-1.1", "brief", [("1.1", "an ssh sparkeb1a hostname line added",
                              "T0=$(date +%s); echo \"T0=$(date -u +%FT%TZ)\" | tee ~/rt1215w2/1-start.txt\n",
                              "T0=$(date +%s); echo \"T0=$(date -u +%FT%TZ)\" | tee ~/rt1215w2/1-start.txt\nssh sparkeb1a hostname\n")],
     ["suites: outward commands"]),
    ("timetable-4.4-starts-at-20", "brief", [("timetable", "4.4 starts at T+20 instead of T+18",
                                             "| 4.4 sampled | T+18 到 T+40 |", "| 4.4 sampled | T+20 到 T+40 |")],
     ["suites: timetable"]),
    ("4.1-judgement-always-true", "brief", [("4.1 body", "the rc=0 count is no longer judged",
                                             '[ "$ZERO" = 4 ] || { echo "ABORT: nodes whose removal ended with rc=0: ${ZERO} of 4"; exit 3; }\n',
                                             '[ "$ZERO" = 4 ] || true\n')],
     ["suites: 4.1 body: one node exits 2"]),
    ("restore-without-repacked-judgement", "restore", [("restore.sh", "the REPACKED judgement removed", REPACKED_JUDGMENT, "")],
     ["suites: restore simulation"]),
    ("single-stream-on-the-production-arm", "brief", [("4.3 block", "ARM back to the production-shape arm",
                                                       "ARM=" + DEV_ARM + "\nmkdir -p ~/rt1215/suites\ndate -u +%FT%TZ\n./bin/spark --cluster-config $ARM bench --suite single-stream",
                                                       "ARM=" + PROD_ARM + "\nmkdir -p ~/rt1215/suites\ndate -u +%FT%TZ\n./bin/spark --cluster-config $ARM bench --suite single-stream")],
     ["suites: suite commands: both suite blocks set ARM to the dev arm"]),
    ("dev-arm-hash-literal-changed", "brief", [("1.4 function", "one digit of the dev arm's sha256 literal",
                                                "795b1069dcbe49d47b2d9b09c9b7591ceeb02d79dcaa6c92aa657fe2c6364fa8 ]",
                                                "795b1069dcbe49d47b2d9b09c9b7591ceeb02d79dcaa6c92aa657fe2c6364fa9 ]")],
     ["suites: sim_pack_ok"]),
)


def run_check(environment: dict[str, str], brief: Path) -> tuple[int, list[str], str]:
    result = subprocess.run([sys.executable, str(CHECK), "--only", "suites", "--suites", str(brief)], cwd=ROOT, env=environment,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    return result.returncode, [line for line in result.stdout.splitlines() if line.startswith("FAIL")], result.stdout


def main() -> int:
    brief = BRIEF.read_text()
    restore = (HERE / "restore.sh").read_text()
    stubs = Path(tempfile.mkdtemp(prefix="ds1214-mutant-stubs-"))
    for name in ("ssh", "scp", "sftp", "rsync"):
        (stubs / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {stubs}/{name}.log\necho "{name} REFUSED" >&2\nexit 97\n')
        (stubs / name).chmod(0o755)
    environment = dict(os.environ, PATH=f"{stubs}:{os.environ.get('PATH', '')}")
    survived = 0
    with tempfile.TemporaryDirectory(prefix="ds1214-suites-mutants-") as folder:
        for name, target, changes, expected in MUTATIONS:
            source = brief if target == "brief" else restore
            for _, _, old, new in changes:
                if source.count(old) != 1:
                    print(f"{name}: the text to change occurs {source.count(old)} times, not once: update MUTATIONS")
                    survived += 1
                    break
            else:
                for what, description, old, new in changes:
                    source = source.replace(old, new)
                copy = Path(folder) / (f"{name}.md" if target == "brief" else "restore.sh")
                copy.write_text(source)
                extra = dict(environment, RESTORE_SCRIPT=str(copy)) if target == "restore" else environment
                code, failed, output = run_check(extra, copy if target == "brief" else BRIEF)
                missing = [line for line in expected if not any(line in fail for fail in failed)]
                printed = [line for line in output.splitlines() if "not the dev arm" in line and "FAIL" in line]
                verdict = "killed" if code and not missing else "SURVIVED"
                survived += verdict == "SURVIVED"
                print(f"{name}: brief_check rc={code} {verdict}; {len(failed)} FAIL line(s):")
                for fail in failed:
                    print("    " + re.sub(r";.*$", "", fail)[:200])
                if target == "restore":
                    sim = subprocess.run(["bash", str(HERE / "restore_sim.sh"), "engram-reuse"], cwd=ROOT, env=extra, stdin=subprocess.DEVNULL,
                                         capture_output=True, text=True, check=False)
                    line = next((l for l in sim.stdout.splitlines() if l.startswith("engram-reuse")), "(no engram-reuse line)")
                    print(f"    restore_sim.sh engram-reuse with the copy: rc={sim.returncode}; {line[:120]}")
                    if " FAIL " not in line:
                        missing.append("restore_sim engram-reuse")
                        verdict = "SURVIVED"
                        survived += 1
                for line in printed:
                    print("    " + line[line.index("stdout tail:"):][:260] if "stdout tail:" in line else "    " + line[:230])
                if missing:
                    print(f"    MISSING expected FAIL lines: {missing}")
        code, failed, _ = run_check(environment, BRIEF)
        print(f"unmutated: brief_check --only suites rc={code}, {len(failed)} FAIL line(s)")
        survived += code != 0
    touched = {name: len((stubs / f"{name}.log").read_text().splitlines()) for name in ("ssh", "scp", "sftp", "rsync") if (stubs / f"{name}.log").exists()}
    print(f"refusing stubs called during the mutations: {touched or 'none'}")
    survived += bool(touched)
    print(f"mutations surviving: {survived} of {len(MUTATIONS)}")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
