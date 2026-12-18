#!/bin/bash
# boot-arm-tier.sh ARM NAME IMAGE SWITCH_LINES THRESHOLD DEV_LINES TIER WEAVE :
# tier x weave variant of boot-arm.sh / boot-arm-multicut.sh (both kept unchanged for
# earlier rounds). Derived from boot-arm-multicut.sh with the node loop's ssh `-n`
# dropped (single-line remote command ending in </dev/null; the routing-overlay window
# showed `ssh -n` eats a heredoc on the remote side).
# On the head, start the cluster from ARM (cluster start --replace --apply), collect
# each node's container facts, command-line prefill options, copy31 switch count,
# tier env, dev-mode line(s), weave/probe/cuts/wall environment values, overlay bind
# count, weave startup log count and Engram lines into ~/rt1218t/boot-NAME.txt,
# print the counts, then run boot-gate-tier.sh with the same arguments.
# TIER:  8192 or 2048 (expected container env SPARK_DS41F_PREFILL_CHUNK_TIER).
# WEAVE: on  -> expected SPARK_DS41F_PREFILL_LAYER_SLICES=20 and one weave startup
#               log line on the head (cut 20, default of 0883/0884);
#        off -> expected SPARK_DS41F_PREFILL_LAYER_SLICES absent and no weave log.
# Every arm also carries SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe,
# SPARK_DS41F_WEAVE_PROBE_E1=0, SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1, 13 overlay
# binds (probe_sources=5). Exit: 97 outside the checkout, the start's own rc when
# it is not 0, else the gate's.
ARM=$1; NAME=$2; IMAGE=$3; SWITCH=$4; THRESHOLD=$5; DEV=$6; TIER=$7; WEAVE=$8
S=experiments/2026-12-18-s1-layer-slice-mvp/scripts
F=~/rt1218t/boot-$NAME.txt
cd ~/nvmodels/spark-ds41f || exit 97
mkdir -p ~/rt1218t
: > "$F"
date -u +%FT%TZ
echo "arm $ARM name $NAME image $IMAGE switch_lines $SWITCH threshold $THRESHOLD dev_lines $DEV tier $TIER weave $WEAVE"
./bin/spark --cluster-config "$ARM" cluster start --replace --apply </dev/null; src=$?
echo "start rc=$src"
date -u +%FT%TZ
[ "$src" = 0 ] || exit "$src"
echo "$ARM" > ~/rt1218t/active-arm.txt
LOG_PATTERN="prefill layer weave: cuts=20 slices=0-20,20-40"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh $n "docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '\"--long-prefill-token-threshold\",\"[0-9]*\"' | grep -o '[0-9][0-9]*' | sed 's/^/threshold=/'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '\"--max-num-batched-tokens\",\"[0-9]*\"' | grep -o '[0-9][0-9]*' | sed 's/^/batched=/'; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | sed 's/^/dev_mode_lines=/'; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -cE '^SPARK_DS41F_(COPY_|C1_CONCAVE|UNCLAMP_DEAD|MARGINAL_TAU)' | sed 's/^/switch_lines=/'; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^SPARK_DS41F_PREFILL_CHUNK_TIER=' | cut -d= -f2- | head -1 | sed 's/^/tier_env=/' | grep . || echo tier_env=none; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^SPARK_DS41F_PREFILL_LAYER_SLICES=' | cut -d= -f2 | head -1 | sed 's/^/weave_env=/' | grep . || echo weave_env=none; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=' | cut -d= -f2- | head -1 | sed 's/^/weave_cuts=/' | grep . || echo weave_cuts=none; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^SPARK_DS41F_WEAVE_PROBE_DIR=' | cut -d= -f2- | head -1 | sed 's/^/probe_env=/' | grep . || echo probe_env=none; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=' | cut -d= -f2- | head -1 | sed 's/^/wall_env=/' | grep . || echo wall_env=none; docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{println .}}{{end}}' | grep -c ':/opt/spark-ds41f/candidate/vllm/' | sed 's/^/overlay_binds=/'; docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{println .}}{{end}}' | grep -c 'probe_screen/' | sed 's/^/probe_sources=/'; docker logs spark-ds41f 2>&1 | grep -c '$LOG_PATTERN' | sed 's/^/weave_log=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null >> "$F"
done
cat "$F"
echo "reused_true=$(grep -c 'reused=True' "$F") written_zero=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ') written_positive=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 ') reused_false=$(grep -c 'reused=False' "$F")"
bash "$S/boot-gate-tier.sh" "$ARM" "$NAME" "$IMAGE" "$SWITCH" "$THRESHOLD" "$DEV" "$TIER" "$WEAVE" </dev/null
