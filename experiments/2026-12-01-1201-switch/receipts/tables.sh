#!/bin/sh
# the 8,192 reference boot (one boot) against the 4,096 record and the 11-29 record
M=$HOME/nvmodels/spark-ds41f; T=$HOME/rt1201c/tables; mkdir -p "$T"; cd "$M" || exit 97
R4=results/private/suites/1201-4096-record
R11=manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched
RR=experiments/2026-11-29-site-on-main/receipts/suites/cand-again/release
git -C "$M" show ca4aa90fe:manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched/suite.json > /tmp/.probe.json 2>/dev/null || echo "note: 4,096 record not on this commit (needs relay)"
python3 scripts/sonar_table.py 1201-8192 1201-8192 $R4 --no-reference-repeat > "$T/vs-4096.txt" 2> "$T/vs-4096.err"; echo "vs-4096 rc=$? $(wc -l < "$T/vs-4096.txt") lines"
python3 scripts/sonar_table.py 1201-8192 1201-8192 $R11 --reference-repeat $RR > "$T/vs-1129.txt" 2> "$T/vs-1129.err"; echo "vs-1129 rc=$? $(wc -l < "$T/vs-1129.txt") lines"
