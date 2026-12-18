#!/bin/bash
# boot-gate.sh ARM NAME IMAGE OVERLAY_SHA : judge ~/rt1217rs/boot-NAME.txt.
# Every rank keeps the 1214 weights and its .packed Engram rows, so the image-candidate direction holds:
# reused_true=8 written_zero=8 written_positive=0 reused_false=0 (reused=False or bytes written stops).
# The four model paths name /hub/DeepSeek-V4.1-Flash-1214; the four containers run IMAGE with one image id
# and profile ARM; the command line carries --long-prefill-token-threshold 16288 and
# --max-num-batched-tokens 16384; the environment carries dev=0, the seven copy31 switches, tier8192=1
# and the three routing-sampler lines as boot-arm.sh's grep -c counts (route=1 route_every=1 route_full=1, no other ROUTE_STATS line);
# every node has the read-only overlay bind and the same model_runner.py sha256 in host checkout and
# container as OVERLAY_SHA; rank 0 on the head logs "RouteStatsSampler enabled" (1 total); the head's
# /health and /v1/models answer 200 with root /hub/DeepSeek-V4.1-Flash-1214.
# Exit 0 when every check holds; 2 a file or argument is missing; 3 Engram; 4 model path; 5 image or
# profile; 6 environment; 7 running/health; 8 command-line prefill options; 9 overlay mount or sha256;
# 10 sampler init log line.
ARM=$1; NAME=$2; IMAGE=$3; OSHA=$4
F=~/rt1217rs/boot-$NAME.txt
[ -s "$F" ] || { echo "ABORT: $F is missing or empty (boot-arm.sh did not collect the nodes)"; exit 2; }
[ -n "$OSHA" ] && [ "${#OSHA}" = 64 ] || { echo "ABORT: OVERLAY_SHA is not a 64-hex sha256"; exit 2; }
RT=$(grep -c 'reused=True' "$F"); WZ=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')
WP=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 '); RF=$(grep -c 'reused=False' "$F")
RUN=$(grep -cE '^node=[^ ]+ created .* running true ' "$F")
IDS=$(grep -o ' id sha256:[0-9a-f]* ' "$F" | sort -u | wc -l | tr -d ' ')
IM=$(grep -c " image $IMAGE id sha256:[0-9a-f]* " "$F")
PR=$(grep -c " profile $ARM\$" "$F")
MODEL1214=$(grep -cE '^node=[^ ]+ models /hub/DeepSeek-V4.1-Flash-1214$' "$F")
MODELOTHER=$(grep -E '^node=[^ ]+ models ' "$F" | grep -vcE '^node=[^ ]+ models /hub/DeepSeek-V4.1-Flash-1214$')
THR=$(grep -cE '^node=[^ ]+ prefill threshold=16288 batched=16384$' "$F")
ENVOK=$(grep -cE '^node=[^ ]+ env dev=0 switch=7 tier8192=1 route=1 route_every=1 route_full=1 route_other=0$' "$F")
OM=$(grep -cE '^node=[^ ]+ overlay_mounts=1$' "$F")
SHAOK=$(grep -cE "^node=[^ ]+ model_runner_sha=$OSHA host_overlay_sha=$OSHA\$" "$F")
SEHEAD=$(grep -c '^node=spark-eb1a sampler_enabled=1$' "$F")
SETOT=$(grep -E '^node=[^ ]+ sampler_enabled=' "$F" | grep -c 'sampler_enabled=1$')
HEALTH=$(grep -Fxc 'head health=200 models_code=200 models_root="root":"/hub/DeepSeek-V4.1-Flash-1214"' "$F")
echo "reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF running=$RUN image_ids=$IDS image=$IMAGE x$IM profile=$ARM x$PR models1214=$MODEL1214 model_other=$MODELOTHER prefill_ok=$THR env_ok=$ENVOK overlay_mounts=$OM sha_ok=$SHAOK sampler_head=$SEHEAD sampler_total=$SETOT health=$HEALTH"
[ "$RT" = 8 ] && [ "$WZ" = 8 ] && [ "$WP" = 0 ] && [ "$RF" = 0 ] || { echo "ABORT: Engram not reused on every rank: reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF (8/8/0/0 expected: the weights did not change)"; exit 3; }
[ "$MODEL1214" = 4 ] && [ "$MODELOTHER" = 0 ] || { echo "ABORT: 1214 model path on $MODEL1214 of 4 nodes (other model lines: $MODELOTHER)"; exit 4; }
[ "$IM" = 4 ] && [ "$IDS" = 1 ] && [ "$PR" = 4 ] || { echo "ABORT: image $IMAGE on $IM of 4 nodes, $IDS image id(s), profile $ARM on $PR of 4 (4, 1, 4 expected)"; exit 5; }
[ "$ENVOK" = 4 ] || { echo "ABORT: environment lines differ from dev=0 switch=7 tier8192=1 route=1 route_every=1 route_full=1 route_other=0 on $ENVOK of 4 nodes"; exit 6; }
[ "$RUN" = 4 ] && [ "$HEALTH" = 1 ] || { echo "ABORT: running on $RUN of 4 nodes, head health/models line matches on $HEALTH of 1"; exit 7; }
[ "$THR" = 4 ] || { echo "ABORT: command line threshold=16288 batched=16384 on $THR of 4 nodes"; exit 8; }
[ "$OM" = 4 ] && [ "$SHAOK" = 4 ] || { echo "ABORT: overlay mount on $OM of 4 nodes, container/host model_runner.py sha256 = $OSHA on $SHAOK of 4"; exit 9; }
[ "$SEHEAD" = 1 ] && [ "$SETOT" = 1 ] || { echo "ABORT: RouteStatsSampler enabled log: head=$SEHEAD, total rank0=$SETOT (1, 1 expected)"; exit 10; }
echo "overlay gate ok ($NAME)"
