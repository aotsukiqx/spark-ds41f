#!/bin/bash
# run_bundles.sh LABEL MAXPAR bNN... : on this node, run the bundles' docker commands (~/rt1201a/release-tests/cmds/bNN.cmd)
# at most MAXPAR at a time; a bundle's output goes to ~/spark-lab/results/<LABEL>/bNN.log with an rc= line at its end.
L=$1; max=$2; shift 2
D=$HOME/rt1201a/release-tests; O=$HOME/spark-lab/results/$L; mkdir -p "$O"
for b in "$@"; do
  while [ "$(jobs -rp | wc -l)" -ge "$max" ]; do sleep 5; done
  ( echo "start $(date -u +%H:%M:%SZ)" > "$O/$b.log"; sh "$D/cmds/$b.cmd" >> "$O/$b.log" 2>&1 </dev/null; echo "rc=$? $(date -u +%H:%M:%SZ)" >> "$O/$b.log" ) &
  sleep 2
done
wait
echo "node done $(date -u +%H:%M:%SZ)" > "$O/node-done.txt"
