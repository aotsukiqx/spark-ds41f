#!/bin/bash
# rt_run.sh LABEL RTDIR MAXPAR bNN... : on this node, run the release-test bundles' docker commands
# RTDIR/cmds/bNN.cmd, at most MAXPAR at a time; a bundle's output goes to RTDIR/results/LABEL/bNN.log with an
# "rc=N <UTC>" line at its end, and "node done <UTC>" goes to RTDIR/results/LABEL/node-done.txt when the last
# one ended. Start it detached (nohup setsid bash rt_run.sh ... &) and wait for the rc lines, not for pgrep.
L=$1; D=$2; max=$3; shift 3
O=$D/results/$L; mkdir -p "$O"
for b in "$@"; do
  while [ "$(jobs -rp | wc -l)" -ge "$max" ]; do sleep 5; done
  ( echo "start $(date -u +%FT%TZ)" > "$O/$b.log"; sh "$D/cmds/$b.cmd" >> "$O/$b.log" 2>&1 </dev/null; echo "rc=$? $(date -u +%FT%TZ)" >> "$O/$b.log" ) &
  sleep 2
done
wait
echo "node done $(date -u +%FT%TZ)" > "$O/node-done.txt"
