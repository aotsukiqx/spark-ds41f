#!/bin/bash
# run-step.sh LOGDIR NAME CMD... : run CMD here with its output in LOGDIR/logs/NAME.log and nothing on the
# console; LOGDIR/rc/NAME.txt gets one line, "rc=N start=<UTC> end=<UTC>", when CMD ends. Start it detached
# (nohup setsid bash run-step.sh ... &) and wait for that line; never judge a step by pgrep.
D=$1; N=$2; shift 2
mkdir -p "$D/logs" "$D/rc" || exit 97
start=$(date -u +%FT%TZ)
"$@" > "$D/logs/$N.log" 2>&1 < /dev/null
rc=$?
echo "rc=$rc start=$start end=$(date -u +%FT%TZ)" > "$D/rc/$N.txt"
exit $rc
