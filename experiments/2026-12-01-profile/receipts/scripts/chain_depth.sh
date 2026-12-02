#!/bin/bash
# chain_depth.sh : window B (2026-12-01), the draft-depth screen after d2-b1's runs, on the head, in order:
#   d2 boot 2 (+ runs), d3 boot 1 with the one docker exec (+ runs), d3 boot 2 (+ runs), then the restore
#   of production (restore_final.sh with the running arm d3.json).
# Waits for d2-b1's depth_runs.py to exit first. Every step's start, rc and end go to
# ~/rt1201b/logs/chain-depth.log beside the step's own output (boot_arm.sh and depth_runs.py record under
# ~/rt1201b/depth/). Stops at the first failure: a failed boot leaves cluster start's rollback in place
# (the previous containers, API ready) and nothing is restored by this script then.
R="$HOME/rt1201b"; D="$R/depth"; M="$HOME/nvmodels/spark-ds41f"
A2=experiments/2026-12-01-draft-depth/d2.json
A3=experiments/2026-12-01-draft-depth/d3.json
log="$R/logs/chain-depth.log"
run() { local name=$1; shift; echo "== $name start $(date -u +%T)" >> "$log"; "$@" >> "$log" 2>&1 < /dev/null; local rc=$?; echo "== $name rc=$rc $(date -u +%T)" >> "$log"; return $rc; }
while pgrep -f "depth_runs[.]py d2-b1" > /dev/null; do sleep 5; done
echo "== chain start $(date -u +%T) (d2-b1's runs have exited)" >> "$log"
cd "$M" || exit 97
run boot-d2-b2 sh "$R/scripts/boot_arm.sh" "$A2" "$A2" d2-b2 0 || exit 1
run runs-d2-b2 python3 "$R/scripts/depth_runs.py" d2-b2 || exit 1
run boot-d3-b1 sh "$R/scripts/boot_arm.sh" "$A3" "$A2" d3-b1 1 || exit 1
run runs-d3-b1 python3 "$R/scripts/depth_runs.py" d3-b1 || exit 1
run boot-d3-b2 sh "$R/scripts/boot_arm.sh" "$A3" "$A3" d3-b2 0 || exit 1
run runs-d3-b2 python3 "$R/scripts/depth_runs.py" d3-b2 || exit 1
run restore bash "$R/scripts/restore_final.sh" "$A3" || exit 1
echo "== chain done $(date -u +%T)" >> "$log"
