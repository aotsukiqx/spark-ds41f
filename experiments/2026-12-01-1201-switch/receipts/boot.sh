#!/bin/sh
cd ~/nvmodels/spark-ds41f || exit 1
python3 ~/rt1201c/hold.py "stage 1: booting the 1201 dev arm at 8,192 (e1e7618ac)" </dev/null
./bin/spark --cluster-config experiments/2026-12-01-sched-yield-qual/tp4-switched-dev-8192.json cluster start --replace --apply --unqualified-shape </dev/null
rc=$?
echo "start rc=$rc"
exit $rc
