#!/bin/sh
# launch_rt.sh : start the eighteen release-test bundles (image spark-ds41f:sched-yield-1) on the four nodes: head
# b00-b04, spark-141e b05-b09, spark-a89f b10-b13, spark-2fe7 b14-b17, three at a time on a node (run_bundles.sh,
# detached); then the watcher on the head (watch_rt.sh: hold heartbeat, ~/rt1201a/release-tests/rt.rc when all ended).
S=$HOME/rt1201a/scripts
for h in 192.168.2.20 192.168.2.21 192.168.2.22; do scp -q -o BatchMode=yes "$S/run_bundles.sh" "$h:$S/run_bundles.sh" </dev/null; done
echo "launch $(date -u +%FT%TZ)"
nohup setsid bash "$S/run_bundles.sh" ${TAG:-1201} 3 b00 b01 b02 b03 b04 >/dev/null 2>&1 </dev/null &
for spec in "192.168.2.20 b05 b06 b07 b08 b09" "192.168.2.21 b10 b11 b12 b13" "192.168.2.22 b14 b15 b16 b17"; do
  set -- $spec; h=$1; shift
  ssh -n -o BatchMode=yes "$h" "nohup setsid bash ~/rt1201a/scripts/run_bundles.sh ${TAG:-1201} 3 $* >/dev/null 2>&1 </dev/null &" </dev/null
done
sleep 8
for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
  n=${spec%%:*}; h=${spec#*:}
  if [ "$h" = 127.0.0.1 ]; then echo "-- $n: $(docker ps --format '{{.Image}} {{.Status}}' </dev/null | sort | uniq -c | tr '\n' ';')"
  else ssh -n -o BatchMode=yes "$h" "echo \"-- $n: \$(docker ps --format '{{.Image}} {{.Status}}' </dev/null | sort | uniq -c | tr '\n' ';')\"" </dev/null; fi
done
nohup setsid sh "$S/watch_rt.sh" >/dev/null 2>&1 </dev/null &
echo "watcher started $(date -u +%T)"
