#!/bin/bash
# boot-arm.sh ARM NAME IMAGE [DEV] : on the head, start the cluster from ARM (cluster start --replace
# --apply), collect each node's container facts and Engram lines into ~/rt600kc19/boot-NAME.txt, print
# the counts, then run boot-gate.sh with IMAGE and DEV.
# Exit: 97 outside the checkout, the start's own rc when it is not 0, else boot-gate.sh's.
ARM=$1; NAME=$2; IMAGE=$3; DEV=${4:-0}
S=experiments/2026-12-30-600k-c19-release/scripts
F=~/rt600kc19/boot-$NAME.txt
cd ~/nvmodels/spark-ds41f || exit 97
mkdir -p ~/rt600kc19
date -u +%FT%TZ
echo "arm $ARM name $NAME image $IMAGE dev=$DEV"
./bin/spark --cluster-config "$ARM" cluster start --replace --apply </dev/null; src=$?
echo "start rc=$src"
date -u +%FT%TZ
[ "$src" = 0 ] || exit "$src"
echo "$ARM" > ~/rt600kc19/active-arm.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -oE '\"--max-model-len\",\"[0-9]+\"|\"--max-num-seqs\",\"[0-9]+\"|\"--max-cudagraph-capture-size\",\"[0-9]+\"|\"--long-prefill-token-threshold\",\"[0-9]+\"|\"--kv-cache-memory-bytes\",\"[0-9]+\"' | sort -u; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | sed 's/^/dev_mode_lines=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done > "$F"
cat "$F"
echo "reused_true=$(grep -c 'reused=True' "$F") written_zero=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ') written_positive=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 ') reused_false=$(grep -c 'reused=False' "$F")"
bash "$S/boot-gate.sh" "$ARM" "$NAME" "$IMAGE" "$DEV" </dev/null
