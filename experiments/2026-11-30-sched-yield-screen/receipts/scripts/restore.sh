#!/bin/bash
# restore.sh PREV : restore production after the screening. Keep every node's container log
# (the arm's containers are named by PREV), stop and remove the arm's containers with the
# arm's profile, put every node back at the site's release commit dcebc4d5b (clean), start
# production from config/cluster.json, then doctor --live, /health, /v1/models and every
# node's docker ps. Records under ~/rt1130b: logs/container-<PREV>-<node>.log, rc/*.txt,
# nodes-back.txt, restore-health.txt, restore-docker-ps.txt. Stops at the first failure.
R="$HOME/rt1130b"
prev=$1
site=dcebc4d5bcc8004636b488cc7339afe180eaf484
arm=experiments/2026-11-30-sched-yield/screen-1129.json
nodes="spark-eb1a:127.0.0.1 spark-141e:192.168.2.20 spark-a89f:192.168.2.21 spark-2fe7:192.168.2.22"
cd "$HOME/nvmodels/spark-ds41f" || exit 97
for spec in $nodes; do
  name=${spec%%:*}
  host=${spec#*:}
  if [ "$host" = 127.0.0.1 ]; then
    docker logs spark-ds41f > "$R/logs/container-$prev-$name.log" 2>&1 < /dev/null
  else
    ssh -n -o BatchMode=yes "$host" "docker logs spark-ds41f </dev/null" > "$R/logs/container-$prev-$name.log" 2>&1
  fi
done
bash "$R/scripts/run_step.sh" "stop-$prev" ./bin/spark --cluster-config "$arm" cluster stop --apply --remove --parallel || exit 1
{
  echo "nodes back to $site $(date -u +%FT%TZ)"
  for spec in $nodes; do
    name=${spec%%:*}
    host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then
      git checkout -q --detach "$site" && echo "$name $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l)"
    else
      ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f && git checkout -q --detach $site && echo \"$name \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l)\"" < /dev/null
    fi
  done
} > "$R/nodes-back.txt" 2>&1
cat "$R/nodes-back.txt"
[ "$(grep -c "dcebc4d5b dirty=0" "$R/nodes-back.txt")" = 4 ] || { echo "not every node is at $site and clean"; exit 95; }
bash "$R/scripts/run_step.sh" start-production ./bin/spark --cluster-config config/cluster.json cluster start --replace --apply || exit 1
bash "$R/scripts/run_step.sh" doctor-production ./bin/spark --cluster-config config/cluster.json doctor --live
echo "doctor rc=$?"
{
  echo "health $(date -u +%FT%TZ)"
  echo "/health $(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8000/health < /dev/null)"
  echo "/v1/models $(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8000/v1/models < /dev/null)"
} > "$R/restore-health.txt" 2>&1
{
  echo "docker ps $(date -u +%FT%TZ)"
  for spec in $nodes; do
    name=${spec%%:*}
    host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then
      echo "$name $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l) | $(docker ps --format '{{.Names}} {{.Image}} {{.Status}} {{.Label "spark.cluster-config"}}' < /dev/null)"
    else
      ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f; echo \"$name \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l) | \$(docker ps --format '{{.Names}} {{.Image}} {{.Status}} {{.Label \"spark.cluster-config\"}}' </dev/null)\"" < /dev/null
    fi
  done
} > "$R/restore-docker-ps.txt" 2>&1
cat "$R/restore-health.txt" "$R/restore-docker-ps.txt"
