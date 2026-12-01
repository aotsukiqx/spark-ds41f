#!/bin/sh
cd ~/nvmodels/spark-ds41f || exit 1
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json cluster start --apply --replace </dev/null
rc=$?
echo "start rc=$rc"; date -u +%FT%TZ; exit $rc
