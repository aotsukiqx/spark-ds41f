#!/bin/sh
# watch_rt.sh : wait for the release-test bundles on the four nodes (head b00-b04, spark-141e b05-b09, spark-a89f b10-b13,
# spark-2fe7 b14-b17), refreshing the hold every minute, then write each bundle's summary lines to ~/rt1201a/release-tests/rt.rc.
R=$HOME/rt1201a/release-tests; L=$R/rt.rc; P=$R/rt-progress.txt; : > "$L"; : > "$P"; TAG=${TAG:-1201}
finished() { node=$1; shift; n=0; for b in "$@"; do if ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$node" "grep -q '^rc=' ~/spark-lab/results/$TAG/$b.log 2>/dev/null" </dev/null 2>/dev/null; then n=$((n+1)); fi; done; echo $n; }
while true; do
  python3 "$HOME/rt1201a/scripts/beat.py" "window A: release tests of spark-ds41f:sched-yield-1 on four nodes" </dev/null >/dev/null 2>&1
  a=$(finished spark-eb1a b00 b01 b02 b03 b04); b=$(finished spark-141e b05 b06 b07 b08 b09); c=$(finished spark-a89f b10 b11 b12 b13); d=$(finished spark-2fe7 b14 b15 b16 b17)
  t=$((a + b + c + d)); echo "$(date -u +%H:%M:%SZ) finished $t/18 (head $a/5, 141e $b/5, a89f $c/4, 2fe7 $d/4)" >> "$P"
  [ "$t" = "18" ] && break
  sleep 60
done
for spec in "spark-eb1a b00 b01 b02 b03 b04" "spark-141e b05 b06 b07 b08 b09" "spark-a89f b10 b11 b12 b13" "spark-2fe7 b14 b15 b16 b17"; do
  set -- $spec; node=$1; shift
  for b in "$@"; do
    ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$node" "echo \"== $node $b\"; grep -E 'files,|files not ok|^[0-9]+ (passed|failed)|^rc=|^ERROR|^FAILED' ~/spark-lab/results/$TAG/$b.log | tail -8 | cut -c1-200" </dev/null >> "$L" 2>&1
  done
done
echo "rc=done $(date -u +%H:%M:%SZ)" >> "$L"
