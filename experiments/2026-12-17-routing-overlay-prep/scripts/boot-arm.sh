#!/bin/bash
# boot-arm.sh ARM NAME IMAGE OVERLAY_SHA : on the head, start the cluster from ARM
# (cluster start --replace --apply), collect each node's container facts, overlay bind, container-side
# model_runner.py sha256, environment lines, Engram rows and sampler init line into
# ~/rt1217rs/boot-NAME.txt, print the counts, then run boot-gate.sh with IMAGE (the image tag every
# node must run) and OVERLAY_SHA (the overlay's sha256 every node's host and container copy must equal).
# Exit: 97 outside the checkout, the start's own rc when it is not 0, else boot-gate.sh's.
ARM=$1; NAME=$2; IMAGE=$3; OSHA=$4
S=$(cd "$(dirname "$0")" && pwd)
F=~/rt1217rs/boot-$NAME.txt
cd ~/nvmodels/spark-ds41f || exit 97
mkdir -p ~/rt1217rs
date -u +%FT%TZ
echo "arm $ARM name $NAME image $IMAGE overlay_sha $OSHA"
./bin/spark --cluster-config "$ARM" cluster start --replace --apply </dev/null; src=$?
echo "start rc=$src"
date -u +%FT%TZ
[ "$src" = 0 ] || exit "$src"
echo "$ARM" > ~/rt1217rs/active-arm.txt
: > "$F"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n "$n" "NODE=$n bash -s" <<'NODE' >> "$F"
N="${NODE:?}"
inspect=$(docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels "spark.cluster-config"}}' </dev/null)
echo "node=$N $inspect"
model=$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | paste -sd, -)
echo "node=$N models ${model:-none}"
threshold=$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null | grep -o '"--long-prefill-token-threshold","[0-9]*"' | grep -o '[0-9][0-9]*')
batched=$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null | grep -o '"--max-num-batched-tokens","[0-9]*"' | grep -o '[0-9][0-9]*')
echo "node=$N prefill threshold=${threshold:-none} batched=${batched:-none}"
env_lines=$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' </dev/null)
dev=$(printf '%s\n' "$env_lines" | grep -c '^VLLM_SERVER_DEV_MODE=1$')
sw=$(printf '%s\n' "$env_lines" | grep -cE '^SPARK_DS41F_(COPY_|C1_CONCAVE|UNCLAMP_DEAD|MARGINAL_TAU)')
tier=$(printf '%s\n' "$env_lines" | grep -c '^SPARK_DS41F_PREFILL_CHUNK_TIER=8192$')
route=$(printf '%s\n' "$env_lines" | grep -c '^SPARK_DS41F_ROUTE_STATS=1$')
route_every=$(printf '%s\n' "$env_lines" | grep -c '^SPARK_DS41F_ROUTE_STATS_EVERY=25$')
route_full=$(printf '%s\n' "$env_lines" | grep -c '^SPARK_DS41F_ROUTE_STATS_FULL=0$')
route_other=$(printf '%s\n' "$env_lines" | grep -cE '^SPARK_DS41F_ROUTE_STATS_(LAYERS|RANK|MAX_ROWS)=')
echo "node=$N env dev=$dev switch=$sw tier8192=$tier route=$route route_every=$route_every route_full=$route_full route_other=$route_other"
binds=$(docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{println .}}{{end}}' </dev/null)
overlay=$(printf '%s\n' "$binds" | grep -c '/experiments/2026-12-17-routing-overlay-prep/overlay/model_runner.py:/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py:ro$')
echo "node=$N overlay_mounts=$overlay"
csha=$(docker exec spark-ds41f sha256sum /opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py </dev/null 2>&1 | awk '{print $1}')
hsha=$(sha256sum ~/nvmodels/spark-ds41f/experiments/2026-12-17-routing-overlay-prep/overlay/model_runner.py </dev/null 2>&1 | awk '{print $1}')
echo "node=$N model_runner_sha=${csha:-none} host_overlay_sha=${hsha:-none}"
docker logs spark-ds41f 2>&1 </dev/null | grep 'Engram packed rows' | sed "s/^/node=$N engram /" | cut -c1-460
sampler=$(docker logs spark-ds41f 2>&1 </dev/null | grep -c 'RouteStatsSampler enabled')
echo "node=$N sampler_enabled=$sampler"
NODE
done
health=$(curl -s --retry 5 --retry-connrefused --retry-delay 2 -o /dev/null -w '%{http_code}' --max-time 10 http://localhost:8000/health </dev/null)
models_code=$(curl -s --retry 5 --retry-connrefused --retry-delay 2 -o /dev/null -w '%{http_code}' --max-time 10 http://localhost:8000/v1/models </dev/null)
models_root=$(curl -s --max-time 10 http://localhost:8000/v1/models </dev/null | grep -o '"root":"[^"]*"' | head -1)
echo "head health=$health models_code=$models_code models_root=$models_root" >> "$F"
cat "$F"
echo "reused_true=$(grep -c 'reused=True' "$F") written_zero=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ' || true) written_positive=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 ' || true) reused_false=$(grep -c 'reused=False' "$F" || true)"
bash "$S/boot-gate.sh" "$ARM" "$NAME" "$IMAGE" "$OSHA" </dev/null
