#!/bin/bash
# restore_tail.sh : the steps of restore_final.sh after its nodes-back check (which refused on a grep
# pattern that never matched; the nodes were at dcebc4d5b and clean): start production from
# config/cluster.json, doctor --live, /health, /v1/models, every node's docker ps, the hold's note.
# Records under ~/rt1201b/restore as restore_final.sh would (the container logs and the stop are the
# first run's). Stops at the first failure.
R="$HOME/rt1201b"
nodes="spark-eb1a:127.0.0.1 spark-141e:192.168.2.20 spark-a89f:192.168.2.21 spark-2fe7:192.168.2.22"
W="$R/restore"
mkdir -p "$W/logs" "$W/rc"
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
site=$(cat "$R/production-commit.txt"); short=$(git rev-parse --short "$site" </dev/null)
{
  echo "nodes back to $site $(date -u +%FT%TZ) (re-read before the start; the first run's check matched 'dcebc4d5 dirty=0' against 'dcebc4d5b dirty=0')"
  for spec in $nodes; do
    name=${spec%%:*}; host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then echo "$name $(git rev-parse --short HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l)"
    else ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f && echo \"$name \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l)\"" < /dev/null; fi
  done
} > "$W/nodes-back-2.txt" 2>&1
cat "$W/nodes-back-2.txt"
[ "$(grep -c " $short dirty=0" "$W/nodes-back-2.txt")" = 4 ] || { echo "not every node is at $short and clean"; exit 95; }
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
      echo "$name $(git rev-parse --short HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l) | $(docker ps --format '{{.Names}} {{.Image}} {{.Status}} {{.Label "spark.cluster-config"}}' < /dev/null) | mounts $(docker inspect spark-ds41f --format '{{len .Mounts}}' < /dev/null) | image $(docker inspect spark-ds41f --format '{{.Image}}' < /dev/null | cut -c8-19) | spec $(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' < /dev/null | grep -o 'num_speculative_tokens[^,]*' | head -1) | env $(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' < /dev/null | grep -cE '^VLLM_(SERVER_DEV_MODE|DS41_LSA)=') | profiler $(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' < /dev/null | grep -c -- '--profiler-config')"
    else
      ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f; echo \"$name \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l) | \$(docker ps --format '{{.Names}} {{.Image}} {{.Status}} {{.Label \"spark.cluster-config\"}}' </dev/null) | mounts \$(docker inspect spark-ds41f --format '{{len .Mounts}}' </dev/null) | image \$(docker inspect spark-ds41f --format '{{.Image}}' </dev/null | cut -c8-19) | spec \$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null | grep -o 'num_speculative_tokens[^,]*' | head -1) | env \$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' </dev/null | grep -cE '^VLLM_(SERVER_DEV_MODE|DS41_LSA)=') | profiler \$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null | grep -c -- '--profiler-config')\"" < /dev/null
    fi
  done
  echo "leftover processes: $(for h in 127.0.0.1 192.168.2.20 192.168.2.21 192.168.2.22; do if [ $h = 127.0.0.1 ]; then pgrep -af 'sonar|scan\.py|bin/spark|rounds\.py|sonar_run|depth_runs|chain_depth|boot_arm|restore_' </dev/null | grep -v pgrep; else ssh -n -o BatchMode=yes $h "pgrep -af 'sonar|scan\.py|bin/spark|rounds\.py|sonar_run|depth_runs|chain_depth|boot_arm|restore_' </dev/null | grep -v pgrep" </dev/null; fi; done | wc -l)"
} > "$W/restore-docker-ps.txt" 2>&1
python3 - "$site" <<'PY'
import datetime, json, os, sys
p = os.path.expanduser("~/spark-hold.json")
if os.path.exists(p):
    h = json.load(open(p))
    h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    h["note"] = ("experiments/2026-12-01-profile/ and experiments/2026-12-01-draft-depth-screen/ (window B); dispatch ctx_88a516e1aef4 task_74c3d0b0c156; "
                 "profile rounds and the draft-depth screen done, production (config/cluster.json) restored by the worker, nodes at "
                 + sys.argv[1][:9] + "; the window stays the owner's to close (window A follows)")
    h["current"] = "window B: production restored; hold kept for the owner / window A"
    json.dump(h, open(p, "w"), indent=2, ensure_ascii=False); open(p, "a").write("\n")
    print(json.dumps(h, indent=2, ensure_ascii=False))
PY
cat "$W/restore-health.txt" "$W/restore-docker-ps.txt"
