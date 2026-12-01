#!/bin/sh
# build_prepare.sh : build prepare --lock of the 0873 arm (experiments/2026-11-30-sched-yield/tp4-switched.json) on the
# head, up to four attempts (GitHub fetches flake with a GnuTLS recv error), detached; logs in ~/rt1201a/build/logs/,
# the attempts' rc in ~/rt1201a/build/rc/prepare.txt, the four nodes' MemAvailable in ~/rt1201a/build/memwatch-prepare.csv.
D=$HOME/rt1201a/build; mkdir -p "$D/logs" "$D/rc"
cd "$HOME/nvmodels/spark-ds41f" || exit 97
echo "prepare start $(date -u +%H:%M:%SZ) HEAD $(git rev-parse --short=9 HEAD </dev/null)" >> "$D/rc/prepare.txt"
rm -f ~/rt1201a/memwatch.stop
python3 ~/rt1201a/scripts/memwatch.py "$D/memwatch-prepare.csv" 30 </dev/null >/dev/null 2>&1 &
mw=$!
rc=99
for i in 1 2 3 4; do
  echo "attempt $i start $(date -u +%H:%M:%SZ)" >> "$D/rc/prepare.txt"
  ./bin/spark --cluster-config experiments/2026-11-30-sched-yield/tp4-switched.json build prepare --lock > "$D/logs/prepare-$i.log" 2>&1 </dev/null &
  pid=$!
  while kill -0 $pid 2>/dev/null; do python3 ~/rt1201a/scripts/beat.py "window A: build prepare --lock of the 0873 arm (attempt $i)" >/dev/null 2>&1 </dev/null; sleep 60; done
  wait $pid; rc=$?
  echo "attempt $i rc=$rc $(date -u +%H:%M:%SZ)" >> "$D/rc/prepare.txt"
  [ $rc = 0 ] && break
  sleep 20
done
touch ~/rt1201a/memwatch.stop; wait $mw 2>/dev/null
echo "prepare rc=$rc $(date -u +%H:%M:%SZ)" >> "$D/rc/prepare.txt"
