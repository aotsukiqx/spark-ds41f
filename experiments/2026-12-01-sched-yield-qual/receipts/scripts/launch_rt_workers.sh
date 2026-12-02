#!/bin/sh
# launch_rt_workers.sh : start the release-test bundles on the three workers (spark-141e b05-b09, spark-a89f b10-b13,
# spark-2fe7 b14-b17), three at a time on a node (run_bundles.sh, detached). The head's own five start from launch_rt.sh.
S=$HOME/rt1201a/scripts
for spec in "192.168.2.20 b05 b06 b07 b08 b09" "192.168.2.21 b10 b11 b12 b13" "192.168.2.22 b14 b15 b16 b17"; do
  set -- $spec; h=$1; shift
  ssh -n -o BatchMode=yes "$h" "mkdir -p ~/rt1201a/scripts" </dev/null
  scp -q -o BatchMode=yes "$S/run_bundles.sh" "$h:$S/run_bundles.sh" </dev/null
  ssh -n -o BatchMode=yes "$h" "nohup setsid bash ~/rt1201a/scripts/run_bundles.sh ${TAG:-1201} 3 $* >/dev/null 2>&1 </dev/null &" </dev/null
done
sleep 10
for h in 192.168.2.20 192.168.2.21 192.168.2.22; do
  ssh -n -o BatchMode=yes "$h" 'echo "$(hostname): $(docker ps --format "{{.Image}} {{.Status}}" </dev/null | sort | uniq -c | tr "\n" ";") runs: $(ls ~/spark-lab/results/${TAG:-1201}/ 2>/dev/null | tr "\n" " ")"' </dev/null
done
echo "head: $(docker ps --format '{{.Image}} {{.Status}}' </dev/null | sort | uniq -c | tr '\n' ';')"
date -u +%T
