#!/bin/sh
R=$HOME/rt1201c; { date -u +%FT%TZ
for n in spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "== $(hostname)"; docker images spark-ds41f --format "{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}"; docker rmi spark-ds41f:sched-yield-1; echo "rmi rc=$?"; docker images spark-ds41f --format "{{.Repository}}:{{.Tag}} {{.ID}}"' </dev/null; done
echo "== spark-eb1a"; docker images spark-ds41f --format "{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}"; docker rmi spark-ds41f:sched-yield-1; echo "rmi rc=$?"; docker images spark-ds41f --format "{{.Repository}}:{{.Tag}} {{.ID}}"
echo "== leftovers"; for n in spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo $(hostname) $(ps -eo cmd | grep -E "sonar|bin/spark|memwatch|hold.py" | grep -v grep | wc -l)' </dev/null; done; echo spark-eb1a $(ps -eo cmd | grep -E "sonar|bin/spark|memwatch|hold.py" | grep -v grep | wc -l)
python3 ~/rt1201c/hold.py "switched: production on spark-ds41f:1201 at the 8,192 tier since 10:50:42 UTC, nodes at 3b6d47277; receipts then close" </dev/null; cat ~/spark-hold.json
} > "$R/6-cleanup.txt" 2>&1; cat "$R/6-cleanup.txt"
