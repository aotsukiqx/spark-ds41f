#!/bin/bash
# restore_final.sh PREV : restore production at the end of window B (2026-12-01). The shape of
# experiments/2026-12-01-profile-prep/scripts/restore.sh with the running arm's config as PREV (the containers it
# stops and removes were started from it; their logs are kept first). Every node goes back to the commit
# production ran from before the window (~/rt1201b/production-commit.txt; else dcebc4d5b) and must be clean;
# then config/cluster.json starts with --replace --apply, doctor --live, /health, /v1/models and every
# node's docker ps. Records under ~/rt1201b/restore: logs/, rc/, nodes-back.txt, restore-health.txt,
# restore-docker-ps.txt, final-state.txt. Stops at the first failure. The hold stays (heartbeat
# refreshed, note updated): the window is the owner's to close.
R="$HOME/rt1201b"
prev=${1:?the config the running containers were started from}
site=$(cat "$R/production-commit.txt" 2>/dev/null || true)
site=${site:-dcebc4d5bcc8004636b488cc7339afe180eaf484}
nodes="spark-eb1a:127.0.0.1 spark-141e:192.168.2.20 spark-a89f:192.168.2.21 spark-2fe7:192.168.2.22"
mkdir -p "$R/restore/logs" "$R/restore/rc"
W="$R/restore"
run_step() {  # run_step NAME CMD...: output in logs/NAME.log, start and rc in rc/NAME.txt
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
h["current"] = sys.argv[1]; json.dump(h, open(p, "w"), indent=2, ensure_ascii=False); print("hold heartbeat:", h["heartbeat"], "|", h["current"])
PY
}
cd "$HOME/nvmodels/spark-ds41f" || exit 97
beat "window B: restoring production"
for spec in $nodes; do
  name=${spec%%:*}
  host=${spec#*:}
  if [ "$host" = 127.0.0.1 ]; then
    docker logs spark-ds41f > "$W/logs/container-$(basename "$prev" .json)-$name.log" 2>&1 < /dev/null
  else
    ssh -n -o BatchMode=yes "$host" "docker logs spark-ds41f </dev/null" > "$W/logs/container-$(basename "$prev" .json)-$name.log" 2>&1
  fi
done
run_step "stop-$(basename "$prev" .json)" ./bin/spark --cluster-config "$prev" cluster stop --apply --remove --parallel || exit 1
{
  echo "nodes back to $site $(date -u +%FT%TZ)"
  for spec in $nodes; do
    name=${spec%%:*}
    host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then
      git checkout -q --detach "$site" && echo "$name $(git rev-parse --short HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l)"
    else
      ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f && git checkout -q --detach $site && echo \"$name \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l)\"" < /dev/null
    fi
  done
} > "$W/nodes-back.txt" 2>&1
cat "$W/nodes-back.txt"
[ "$(grep -c "$(echo "$site" | cut -c1-8) dirty=0" "$W/nodes-back.txt")" = 4 ] || { echo "not every node is at $site and clean"; exit 95; }
beat "window B: production starting"
run_step start-production ./bin/spark --cluster-config config/cluster.json cluster start --apply --replace || exit 1
beat "window B: production up; doctor"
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
      echo "$name $(git rev-parse --short HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l) | $(docker ps --format '{{.Names}} {{.Image}} {{.Status}} {{.Label "spark.cluster-config"}}' < /dev/null) | mounts $(docker inspect spark-ds41f --format '{{len .Mounts}}' < /dev/null) | image $(docker inspect spark-ds41f --format '{{.Image}}' < /dev/null | cut -c8-19) | spec $(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' < /dev/null | grep -o 'num_speculative_tokens[^,]*' | head -1) | env $(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' < /dev/null | grep -cE '^VLLM_(SERVER_DEV_MODE|DS41_LSA)=')"
    else
      ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f; echo \"$name \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l) | \$(docker ps --format '{{.Names}} {{.Image}} {{.Status}} {{.Label \"spark.cluster-config\"}}' </dev/null) | mounts \$(docker inspect spark-ds41f --format '{{len .Mounts}}' </dev/null) | image \$(docker inspect spark-ds41f --format '{{.Image}}' </dev/null | cut -c8-19) | spec \$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null | grep -o 'num_speculative_tokens[^,]*' | head -1) | env \$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' </dev/null | grep -cE '^VLLM_(SERVER_DEV_MODE|DS41_LSA)=')\"" < /dev/null
    fi
  done
  echo "leftover processes: $(for h in 127.0.0.1 192.168.2.20 192.168.2.21 192.168.2.22; do if [ $h = 127.0.0.1 ]; then pgrep -af 'sonar|scan\.py|bin/spark|rounds\.py|sonar_run|depth_runs' </dev/null | grep -v pgrep; else ssh -n -o BatchMode=yes $h "pgrep -af 'sonar|scan\.py|bin/spark|rounds\.py|sonar_run|depth_runs' </dev/null | grep -v pgrep" </dev/null; fi; done | wc -l)"
} > "$W/restore-docker-ps.txt" 2>&1
python3 - "$site" <<'PY'
import datetime, json, os, sys
p = os.path.expanduser("~/spark-hold.json")
if os.path.exists(p):
    h = json.load(open(p))
    h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    h["note"] = ("experiments/2026-12-01-profile-prep/ and experiments/2026-12-01-draft-depth/ (window B); dispatch ctx_88a516e1aef4 task_74c3d0b0c156; "
                 "profile rounds and the draft-depth screen done, production (config/cluster.json) restored by the worker, nodes at "
                 + sys.argv[1][:8] + "; the window stays the owner's to close (window A follows)")
    h["current"] = "window B: production restored; hold kept for the owner / window A"
    json.dump(h, open(p, "w"), indent=2, ensure_ascii=False); open(p, "a").write("\n")
    print(json.dumps(h, indent=2, ensure_ascii=False))
PY
cat "$W/restore-health.txt" "$W/restore-docker-ps.txt"
