#!/bin/bash
# boot-arm.sh ARM NAME IMAGE SWITCH_LINES THRESHOLD DEV_LINES : on the head, start the cluster from ARM
# (cluster start --replace --apply), collect each node's container facts, command-line prefill options and
# Engram lines into ~/rt1217pp/boot-NAME.txt, print the counts, then run boot-gate.sh with IMAGE (the image
# tag every node must run), SWITCH_LINES (the seven copy31 SPARK_DS41F_* lines), THRESHOLD (the
# --long-prefill-token-threshold every node's command must carry: 16288 for control and P1a, 12288 for P2)
# and DEV_LINES (the VLLM_SERVER_DEV_MODE=1 lines: 1 for the screening dev arms).
# Exit: 97 outside the checkout, the start's own rc when it is not 0, else boot-gate.sh's.
ARM=$1; NAME=$2; IMAGE=$3; SWITCH=$4; THRESHOLD=$5; DEV=$6
S=experiments/2026-12-17-prefill-p1a-p2-prep/scripts
F=~/rt1217pp/boot-$NAME.txt
cd ~/nvmodels/spark-ds41f || exit 97
mkdir -p ~/rt1217pp
date -u +%FT%TZ
echo "arm $ARM name $NAME image $IMAGE switch_lines $SWITCH threshold $THRESHOLD dev_lines $DEV"
./bin/spark --cluster-config "$ARM" cluster start --replace --apply </dev/null; src=$?
echo "start rc=$src"
date -u +%FT%TZ
[ "$src" = 0 ] || exit "$src"
echo "$ARM" > ~/rt1217pp/active-arm.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '\"--long-prefill-token-threshold\",\"[0-9]*\"' | grep -o '[0-9][0-9]*' | sed 's/^/threshold=/'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '\"--max-num-batched-tokens\",\"[0-9]*\"' | grep -o '[0-9][0-9]*' | sed 's/^/batched=/'; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | sed 's/^/dev_mode_lines=/'; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -cE '^SPARK_DS41F_(COPY_|C1_CONCAVE|UNCLAMP_DEAD|MARGINAL_TAU)' | sed 's/^/switch_lines=/'; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^SPARK_DS41F_PREFILL_CHUNK_TIER=8192$' | sed 's/^/tier8192=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done > "$F"
cat "$F"
echo "reused_true=$(grep -c 'reused=True' "$F") written_zero=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ') written_positive=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 ') reused_false=$(grep -c 'reused=False' "$F")"
bash "$S/boot-gate.sh" "$ARM" "$NAME" "$IMAGE" "$SWITCH" "$THRESHOLD" "$DEV" </dev/null
