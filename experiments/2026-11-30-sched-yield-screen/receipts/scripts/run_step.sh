#!/bin/bash
# run_step.sh NAME CMD... : run CMD with this script's standard input closed, its output in
# ~/rt1130b/logs/NAME.log, and its start, end and exit code in ~/rt1130b/rc/NAME.txt (the
# format of the 11-29 receipts: "<name> start <UTC>", "<name> rc=<n> <UTC>"). Launch it
# detached:  nohup setsid bash ~/rt1130b/run_step.sh NAME CMD... >/dev/null 2>&1 </dev/null &
# Exit 97 when the checkout is missing (nothing ran).
cd "$HOME/nvmodels/spark-ds41f" || exit 97
R="$HOME/rt1130b"
mkdir -p "$R/logs" "$R/rc"
name=$1
shift
echo "$name start $(date -u +%H:%M:%SZ)" >> "$R/rc/$name.txt"
"$@" > "$R/logs/$name.log" 2>&1 < /dev/null
rc=$?
echo "$name rc=$rc $(date -u +%H:%M:%SZ)" >> "$R/rc/$name.txt"
exit $rc
