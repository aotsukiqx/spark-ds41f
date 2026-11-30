#!/bin/bash
# boot_suite.sh N PREV : the screening boot N of the mount arm. PREV names the containers it
# replaces (their logs are kept first). On the head: keep every node's container log, stop and
# remove the arm's containers, start the arm again (a fresh boot), check the bind on every node
# and the overlay's sha256 on the host side (no docker exec), then run the screening suite
# (sched-yield-screen, --cool-below 60). rc/ and logs/ under ~/rt1130b name each step:
# container-<PREV>-<node>.log, stop-<PREV>, start-b<N>, mount-check-b<N>.txt, suite-b<N>.
R="$HOME/rt1130b"
n=$1
prev=$2
arm=experiments/2026-11-30-sched-yield/screen-1129.json
overlay=experiments/2026-11-30-sched-yield/screen/scheduler.py
cd "$HOME/nvmodels/spark-ds41f" || exit 97
for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
  name=${spec%%:*}
  host=${spec#*:}
  if [ "$host" = 127.0.0.1 ]; then
    docker logs spark-ds41f > "$R/logs/container-$prev-$name.log" 2>&1 < /dev/null
  else
    ssh -n -o BatchMode=yes "$host" "docker logs spark-ds41f </dev/null" > "$R/logs/container-$prev-$name.log" 2>&1
  fi
done
bash "$R/scripts/run_step.sh" "stop-$prev" ./bin/spark --cluster-config "$arm" cluster stop --apply --remove --parallel || exit 1
bash "$R/scripts/run_step.sh" "start-b$n" ./bin/spark --cluster-config "$arm" cluster start --replace --apply --unqualified-shape || exit 1
{
  echo "mount check boot $n $(date -u +%FT%TZ)"
  echo "head: $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l)"
  for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
    name=${spec%%:*}
    host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then
      echo "-- $name $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l) $(sha256sum "$overlay" | cut -c1-64)"
      docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{println .}}{{end}}; {{.Config.Image}} {{index .Config.Labels "spark.cluster-config"}}' < /dev/null
    else
      ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f; echo \"-- \$(hostname) \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l) \$(sha256sum $overlay | cut -c1-64)\"; docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{println .}}{{end}}; {{.Config.Image}} {{index .Config.Labels \"spark.cluster-config\"}}' </dev/null" < /dev/null
    fi
  done
  echo "health $(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:8000/health < /dev/null)"
} > "$R/mount-check-b$n.txt" 2>&1
grep -q 5a185b1a647ef7717fdd7d0634a23d150e466353e1992f3e08038c302cd0e448 "$R/mount-check-b$n.txt" || { echo "overlay sha256 not found on a node"; exit 96; }
bash "$R/scripts/run_step.sh" "suite-b$n" ./bin/spark --cluster-config "$arm" bench --suite "$R/suites/sched-yield-screen.json" \
  --compare none --allow-mismatch --cool-below 60 --label "sched-yield-b$n" \
  --output "results/private/suites/sched-yield/sched-yield-b$n"
