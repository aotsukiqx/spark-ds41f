#!/bin/sh
# chain_build.sh : build image --apply of the 0873 arm, then (rc 0) build distribute --apply; each through run_step.sh
# (log, rc, heartbeat, four nodes' MemAvailable under ~/rt1201a/build/memwatch-*.csv). Records under ~/rt1201a/build/.
D=$HOME/rt1201a/build
cd "$HOME/nvmodels/spark-ds41f" || exit 97
A=experiments/2026-11-30-sched-yield/tp4-switched.json
[ "$(git status --porcelain </dev/null | wc -l)" = 0 ] || { echo "image rc=96 tree dirty $(date -u +%T)" >> "$D/rc/chain.txt"; exit 96; }
sh "$HOME/rt1201a/scripts/run_step.sh" "$D" image 5400 "window A: build image --apply of spark-ds41f:sched-yield-1 (vLLM 0873)" ./bin/spark --cluster-config $A build image --apply
rc=$?; echo "image rc=$rc $(date -u +%H:%M:%SZ)" >> "$D/rc/chain.txt"
[ $rc = 0 ] || exit 1
sh "$HOME/rt1201a/scripts/run_step.sh" "$D" distribute 3600 "window A: build distribute --apply of spark-ds41f:sched-yield-1" ./bin/spark --cluster-config $A build distribute --apply
echo "distribute rc=$? $(date -u +%H:%M:%SZ)" >> "$D/rc/chain.txt"
echo "chain done $(date -u +%H:%M:%SZ)" >> "$D/rc/chain.txt"
