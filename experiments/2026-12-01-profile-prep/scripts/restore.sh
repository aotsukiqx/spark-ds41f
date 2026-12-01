#!/bin/bash
# restore.sh [PREV] : restore production after the 2026-12-01 profile window. The shape of
# experiments/2026-11-30-sched-yield-screen/receipts/scripts/restore.sh: keep every node's container
# log (the arm's containers are named by PREV, default the profiled arm's file name), stop and remove
# the arm's containers with the arm's profile, put every node back at the commit production ran from
# before the window (~/rt1201/production-commit.txt, which boot.sh writes; else the site's release
# commit dcebc4d5b) and clean, start production from config/cluster.json, then doctor --live,
# /health, /v1/models and every node's docker ps. Records under ~/rt1201/restore: logs/,
# rc/*.txt, nodes-back.txt, restore-health.txt, restore-docker-ps.txt. Stops at the first failure.
# The hold stays (heartbeat refreshed, note updated): the window is the owner's to close.
R="$HOME/rt1201"
prev=${1:-tp4-switched-dev-profile}
site=$(cat "$R/production-commit.txt" 2>/dev/null || true)
site=${site:-dcebc4d5bcc8004636b488cc7339afe180eaf484}
arm=experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json
nodes="spark-eb1a:127.0.0.1 spark-141e:192.168.2.20 spark-a89f:192.168.2.21 spark-2fe7:192.168.2.22"
mkdir -p "$R/restore/logs" "$R/restore/rc"
W="$R/restore"
run_step() {  # run_step.sh NAME CMD...: output in logs/NAME.log, start and rc in rc/NAME.txt
  local name=$1; shift
  echo "$name start $(date -u +%H:%M:%SZ)" >> "$W/rc/$name.txt"
  "$@" > "$W/logs/$name.log" 2>&1 < /dev/null
  local rc=$?
  echo "$name rc=$rc $(date -u +%H:%M:%SZ)" >> "$W/rc/$name.txt"
  return $rc
}
beat() { [ -f "$HOME/spark-hold.json" ] && python3 - "$1" <<'PY'
import datetime, json, os, sys
p = os.path.expanduser("~/spark-hold.json"); h = json.load(open(p))
h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
h["current"] = sys.argv[1]; json.dump(h, open(p, "w"), indent=2); print("hold heartbeat:", h["heartbeat"], "|", h["current"])
PY
}
cd "$HOME/nvmodels/spark-ds41f" || exit 97
beat "profile-prep: restoring production"
# Before the arm goes: its traces are the window's evidence; list them on every node.
{
  for spec in $nodes; do
    name=${spec%%:*}; host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then docker exec spark-ds41f sh -c 'ls -R /cache/profiles/step-attr' < /dev/null
    else ssh -n -o BatchMode=yes "$host" "docker exec spark-ds41f sh -c 'ls -R /cache/profiles/step-attr'" < /dev/null; fi | sed "s/^/$name: /"
  done
} > "$W/traces-before-stop.txt" 2>&1
for spec in $nodes; do
  name=${spec%%:*}
  host=${spec#*:}
  if [ "$host" = 127.0.0.1 ]; then
    docker logs spark-ds41f > "$W/logs/container-$prev-$name.log" 2>&1 < /dev/null
  else
    ssh -n -o BatchMode=yes "$host" "docker logs spark-ds41f </dev/null" > "$W/logs/container-$prev-$name.log" 2>&1
  fi
done
run_step "stop-$prev" ./bin/spark --cluster-config "$arm" cluster stop --apply --remove --parallel || exit 1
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
} > "$W/nodes-back.txt" 2>&1
cat "$W/nodes-back.txt"
[ "$(grep -c " $(git rev-parse --short "$site" </dev/null) dirty=0" "$W/nodes-back.txt")" = 4 ] || { echo "not every node is at $site and clean"; exit 95; }
beat "profile-prep: production starting"
run_step start-production ./bin/spark --cluster-config config/cluster.json cluster start --replace --apply || exit 1
beat "profile-prep: production up; doctor"
run_step doctor-production ./bin/spark --cluster-config config/cluster.json doctor --live
echo "doctor rc=$?"
{
  echo "health $(date -u +%FT%TZ)"
  echo "/health $(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8000/health < /dev/null)"
  echo "/v1/models $(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8000/v1/models < /dev/null)"
} > "$W/restore-health.txt" 2>&1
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
} > "$W/restore-docker-ps.txt" 2>&1
beat "profile-prep: production restored by the worker; nodes at $(echo "$site" | cut -c1-8); the window stays the owner's to close"
cat "$W/restore-health.txt" "$W/restore-docker-ps.txt"
