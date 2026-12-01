#!/bin/sh
# run_step.sh DIR NAME TIMEOUT NOTE CMD... : run CMD with output in DIR/logs/NAME.log, its start and rc in
# DIR/rc/NAME.txt, the hold's heartbeat refreshed every 60 s while it runs, and MemAvailable and GPU temperature
# of the four nodes sampled every 30 s into DIR/memwatch-NAME.csv (memwatch.py). stdin is /dev/null.
D=$1; N=$2; T=$3; NOTE=$4; shift 4
mkdir -p "$D/logs" "$D/rc"
echo "$N start $(date -u +%H:%M:%SZ)" >> "$D/rc/$N.txt"
rm -f ~/rt1201a/memwatch.stop
python3 ~/rt1201a/scripts/memwatch.py "$D/memwatch-$N.csv" 30 </dev/null >/dev/null 2>&1 &
mw=$!
timeout "$T" "$@" > "$D/logs/$N.log" 2>&1 </dev/null &
pid=$!
while kill -0 $pid 2>/dev/null; do python3 ~/rt1201a/scripts/beat.py "$NOTE" >/dev/null 2>&1 </dev/null; sleep 60; done
wait $pid; rc=$?
touch ~/rt1201a/memwatch.stop; wait $mw 2>/dev/null
echo "$N rc=$rc $(date -u +%H:%M:%SZ)" >> "$D/rc/$N.txt"
exit $rc
