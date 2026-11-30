#!/bin/bash
# status.sh [NAME] : refresh the maintenance hold's heartbeat, then show step NAME's rc lines
# and the last TAIL (default 12) lines of its log. Exit 0 when the step has no rc line yet.
bash "$HOME/rt1130b/hold.sh" >/dev/null 2>&1
[ -n "$1" ] || exit 0
cat "$HOME/rt1130b/rc/$1.txt" 2>/dev/null
tail -n "${TAIL:-12}" "$HOME/rt1130b/logs/$1.log" 2>/dev/null
grep -q " rc=" "$HOME/rt1130b/rc/$1.txt" 2>/dev/null
