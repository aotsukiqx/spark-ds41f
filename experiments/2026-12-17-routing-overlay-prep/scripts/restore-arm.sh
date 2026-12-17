#!/bin/bash
# restore-arm.sh PROD_SHA : on the head, stop what the overlay arm started, return all four nodes to
# PROD_SHA (detached and clean, dropping the site/routing-overlay branch), start production from
# config/cluster.json, and verify the four nodes, health, models root and doctor --live.
# Exit 2 missing argument, 3 a node still runs a container, 4 a node is not back at PROD_SHA clean,
# 5 production start failed, 6 a verify check failed, 97 outside the checkout.
PROD_SHA=${1:?PROD_SHA}
D=~/rt1217rs
mkdir -p "$D"
cd ~/nvmodels/spark-ds41f || exit 97
date -u +%FT%TZ
ACTIVE=$(cat "$D/active-arm.txt" 2>/dev/null || echo config/cluster.json)
echo "stopping what was started from $ACTIVE"
./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n "$n" 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee "$D/restore-stopped.txt"
[ "$(grep -c 'containers=0 apps=0' "$D/restore-stopped.txt")" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n "$n" "git -C ~/nvmodels/spark-ds41f checkout -q --detach $PROD_SHA </dev/null; git -C ~/nvmodels/spark-ds41f branch -D site/routing-overlay >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee "$D/restore-checkouts.txt"
[ "$(grep -c " $PROD_SHA dirty=0\$" "$D/restore-checkouts.txt")" = 4 ] || { echo "ABORT: a node is not back at $PROD_SHA clean; nothing started"; exit 4; }
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; src=$?
echo "restore start rc=$src"
[ "$src" = 0 ] || { echo "ABORT: production start failed"; exit 5; }
URL=http://localhost:8000
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n "$n" "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | tr -d ' ') route=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^SPARK_DS41F_ROUTE_STATS' | tr -d ' ') overlay=\$(docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{println .}}{{end}}' | grep -c 'model_runner.py:/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py' | tr -d ' ')\"" </dev/null
done | tee "$D/verify-nodes.txt"
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
while read -r line; do
  n=$(printf '%s\n' "$line" | awk '{print $1}')
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n HEAD" "$(f sha)" "$PROD_SHA"
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image tag" "$(f image)" spark-ds41f:copy31-image-1
  need "$n image id" "$(f id)" sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n model paths" "$(f paths)" 1
  need "$n names 1214" "$(f is1214)" 1
  need "$n dev mode lines" "$(f dev)" 0
  need "$n route stats env lines" "$(f route)" 0
  need "$n overlay mount lines" "$(f overlay)" 0
done < "$D/verify-nodes.txt"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n "$n" "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-440" </dev/null
done | tee "$D/restore-engram.txt"
need "reused=True lines" "$(grep -c 'reused=True' "$D/restore-engram.txt")" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' "$D/restore-engram.txt" | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' "$D/restore-engram.txt")" 0
need "health" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$URL/health" </dev/null)" 200
need "models" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$URL/v1/models" </dev/null)" 200
need "models root" "$(curl -s --max-time 10 "$URL/v1/models" </dev/null | grep -o '"root":"[^"]*"' | head -1)" '"root":"/hub/DeepSeek-V4.1-Flash-1214"'
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; rc=$?
need "doctor --live rc" "$rc" 0
date -u +%FT%TZ
echo "problems=$PROBLEMS"
[ "$PROBLEMS" = 0 ] || exit 6
echo "restore verify ok"
