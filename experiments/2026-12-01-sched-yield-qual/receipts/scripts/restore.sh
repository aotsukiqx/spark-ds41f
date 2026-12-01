#!/bin/bash
# restore.sh PREV : restore production at the end of window A (2026-12-01). The shape of
# experiments/2026-12-01-profile-prep/scripts/restore.sh with the running arm's config as PREV (the containers it stops
# and removes were started from it; their logs are kept first; "none" when nothing runs). Every node goes back to the
# commit production ran from before the window (~/rt1201a/production-commit.txt) and must be clean; then
# config/cluster.json starts with --replace --apply, doctor --live, /health, /v1/models and every node's docker ps
# (image, mounts, spec depth, dev/tier variables). Records under ~/rt1201a/restore: logs/, rc/, nodes-back.txt,
# restore-health.txt, restore-docker-ps.txt, hold-final.json. Stops at the first failure. The hold stays (heartbeat
# refreshed, note updated): the window is the owner's to close.
R="$HOME/rt1201a"
prev=${1:?the config the running containers were started from, or none}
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
h["current"] = sys.argv[1]; json.dump(h, open(p, "w"), indent=2, ensure_ascii=False); open(p, "a").write("\n")
print("hold heartbeat:", h["heartbeat"], "|", h["current"])
PY
}
cd "$HOME/nvmodels/spark-ds41f" || exit 97
beat "window A: restoring production"
if [ "$prev" != none ] && docker ps --filter name=spark-ds41f -q </dev/null | grep -q .; then
  for spec in $nodes; do
    name=${spec%%:*}; host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then docker logs spark-ds41f > "$W/logs/container-$(basename "$prev" .json)-$name.log" 2>&1 < /dev/null
    else ssh -n -o BatchMode=yes "$host" "docker logs spark-ds41f </dev/null" > "$W/logs/container-$(basename "$prev" .json)-$name.log" 2>&1; fi
  done
  run_step "stop-$(basename "$prev" .json)" ./bin/spark --cluster-config "$prev" cluster stop --apply --remove --parallel || exit 1
else
  echo "stop rc=skipped (no container running or none named) $(date -u +%H:%M:%SZ)" >> "$W/rc/stop.txt"
fi
short=$(git rev-parse --short "$site" </dev/null)
{
  echo "nodes back to $site $(date -u +%FT%TZ)"
  for spec in $nodes; do
    name=${spec%%:*}; host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then
      git checkout -q --detach "$site" </dev/null && echo "$name $(git rev-parse --short HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l)"
    else
      ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f && git checkout -q --detach $site </dev/null && echo \"$name \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l)\"" < /dev/null
    fi
  done
} > "$W/nodes-back.txt" 2>&1
cat "$W/nodes-back.txt"
[ "$(grep -c " $short dirty=0" "$W/nodes-back.txt")" = 4 ] || { echo "not every node is at $short and clean"; exit 95; }
beat "window A: production starting"
run_step start-production ./bin/spark --cluster-config config/cluster.json cluster start --apply --replace || exit 1
beat "window A: production up; doctor"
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
    name=${spec%%:*}; host=${spec#*:}
    if [ "$host" = 127.0.0.1 ]; then
      echo "$name $(git rev-parse --short HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l) | $(docker ps --format '{{.Names}} {{.Image}} {{.Status}} {{.Label "spark.cluster-config"}}' < /dev/null) | mounts $(docker inspect spark-ds41f --format '{{len .Mounts}}' < /dev/null) ($(docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{.}},{{end}}' < /dev/null)) | image $(docker inspect spark-ds41f --format '{{.Image}}' < /dev/null | cut -c8-19) | spec $(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' < /dev/null | grep -o 'num_speculative_tokens[^,]*' | head -1) | dev/tier env $(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' < /dev/null | grep -cE '^(VLLM_SERVER_DEV_MODE|SPARK_DS41F_PREFILL_CHUNK_TIER|VLLM_DS41_LSA)=')"
    else
      ssh -n -o BatchMode=yes "$host" "cd ~/nvmodels/spark-ds41f; echo \"$name \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l) | \$(docker ps --format '{{.Names}} {{.Image}} {{.Status}} {{.Label \"spark.cluster-config\"}}' </dev/null) | mounts \$(docker inspect spark-ds41f --format '{{len .Mounts}}' < /dev/null) (\$(docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{.}},{{end}}' </dev/null)) | image \$(docker inspect spark-ds41f --format '{{.Image}}' </dev/null | cut -c8-19) | spec \$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null | grep -o 'num_speculative_tokens[^,]*' | head -1) | dev/tier env \$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' </dev/null | grep -cE '^(VLLM_SERVER_DEV_MODE|SPARK_DS41F_PREFILL_CHUNK_TIER|VLLM_DS41_LSA)=')\"" < /dev/null
    fi
  done
  echo "leftover processes: $(for h in 127.0.0.1 192.168.2.20 192.168.2.21 192.168.2.22; do if [ $h = 127.0.0.1 ]; then pgrep -af 'sonar|scan\.py|bin/spark|release_test_runner|pytest|memwatch|docker run' </dev/null | grep -v -E 'pgrep|restore.sh'; else ssh -n -o BatchMode=yes $h "pgrep -af 'sonar|scan\.py|bin/spark|release_test_runner|pytest|docker run' </dev/null | grep -v -E 'pgrep'" </dev/null; fi; done | wc -l)"
} > "$W/restore-docker-ps.txt" 2>&1
python3 - "$site" <<'PY'
import datetime, json, os, sys
p = os.path.expanduser("~/spark-hold.json")
if os.path.exists(p):
    h = json.load(open(p))
    h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    h["rule"] = ("Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. "
                 "Production (config/cluster.json, image spark-ds41f:1129) is up again after window A (vLLM 0873 qualification: image "
                 "build, release tests, determinism gate, release suites on two boots, the 4,096 and 8,192 tiers, the context row); "
                 "the hold stays open for the owner; whoever closes the window removes this file.")
    h["note"] = ("experiments/2026-12-01-sched-yield-qual/ (window A: vLLM 0873 through the promotion gates, the 4,096 tier against the 8,192 tier); "
                 "dispatch ctx_2c0034160bde task_dd47eb1091ab; the window's measurements done, production (config/cluster.json) restored by the worker, nodes at "
                 + sys.argv[1][:9] + "; the window stays the owner's to close")
    h["current"] = "window A: measurements done; production restored; hold kept for the owner"
    json.dump(h, open(p, "w"), indent=2, ensure_ascii=False); open(p, "a").write("\n")
    json.dump(h, open(os.path.expanduser("~/rt1201a/restore/hold-final.json"), "w"), indent=2, ensure_ascii=False)
    print(json.dumps(h, indent=2, ensure_ascii=False))
PY
cat "$W/restore-health.txt" "$W/restore-docker-ps.txt"
