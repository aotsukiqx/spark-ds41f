#!/bin/sh
cd ~/nvmodels/spark-ds41f || exit 1
python3 ~/rt1201c/hold.py "stage 1: release-eb1a on the 1201 dev arm at 8,192 running (label 1201-8192)" </dev/null
date -u +%FT%TZ
./bin/spark --cluster-config experiments/2026-12-01-sched-yield-qual/tp4-switched-dev-8192.json bench --suite release-eb1a --compare none --allow-mismatch --cool-below 60 --label 1201-8192 --output results/private/suites/1201-8192/1201-8192 </dev/null
rc=$?
echo "bench rc=$rc"
date -u +%FT%TZ
exit $rc
