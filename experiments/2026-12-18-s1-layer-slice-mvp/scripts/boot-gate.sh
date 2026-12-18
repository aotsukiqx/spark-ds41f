#!/bin/bash
# boot-gate.sh ARM NAME IMAGE SWITCH_LINES THRESHOLD DEV_LINES MODE : judge ~/rt1218s1/boot-NAME.txt.
# Every rank keeps the 1214 weights and its .packed Engram rows, so reused_true=8
# written_zero=8 written_positive=0 reused_false=0 must hold. The four model paths name
# /hub/DeepSeek-V4.1-Flash-1214; the four containers run IMAGE with one image id and
# profile ARM; the command line carries --long-prefill-token-threshold THRESHOLD and
# --max-num-batched-tokens 16384 on all four; the environment carries SWITCH_LINES copy31
# lines (SPARK_DS41F_COPY_MIN_MATCH=16 counted), SPARK_DS41F_PREFILL_CHUNK_TIER=8192,
# DEV_LINES VLLM_SERVER_DEV_MODE=1 lines, and MODE:
#   control -> weave_env=none x4 probe_env=none x4 overlay_binds=0 x4 probe_sources=0 x4 weave_log=0 x4
#   probe   -> weave_env=20 x4 probe_env=/cache/weave-probe x4 overlay_binds=13 x4
#              probe_sources=5 x4 and weave_log 1 across the four nodes (scheduler runs on head)
# Exit 0 when every check holds; 2 a file or field is missing; 3 Engram; 4 model path;
# 5 image/profile; 6 environment; 7 running; 8 command-line prefill options; 9 weave env;
# 10 overlay binds; 11 weave startup log count.
ARM=$1; NAME=$2; IMAGE=$3; SWITCH=$4; THRESHOLD=$5; DEV=$6; MODE=$7
F=~/rt1218s1/boot-$NAME.txt
[ -s "$F" ] || { echo "ABORT: $F is missing or empty (boot-arm.sh did not collect the nodes)"; exit 2; }
case "$DEV" in 0|1) ;; *) echo "ABORT: DEV_LINES is $DEV (0 for the production shape, 1 for a dev arm)"; exit 2 ;; esac
case "$MODE" in
  control) WANT_WEAVE=none; WANT_PROBE=none; WANT_BINDS=0; WANT_PSRC=0; WANT_WLOG=0 ;;
  probe) WANT_WEAVE=20; WANT_PROBE=/cache/weave-probe; WANT_BINDS=13; WANT_PSRC=5; WANT_WLOG=1 ;;
  *) echo "ABORT: MODE is $MODE (control or probe)"; exit 2 ;;
esac
RT=$(grep -c 'reused=True' "$F"); WZ=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')
WP=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 '); RF=$(grep -c 'reused=False' "$F")
RUN=$(grep -c ' running true ' "$F"); IDS=$(grep -o ' id sha256:[0-9a-f]* ' "$F" | sort -u | wc -l | tr -d ' ')
IM=$(grep -c " image $IMAGE id sha256:[0-9a-f]* " "$F"); PR=$(grep -c " profile $ARM\$" "$F")
CM=$(grep -c '^/hub/DeepSeek-V4.1-Flash-1214$' "$F"); OTHER=$(grep -c '^/hub/' "$F")
DEVL=$(grep -c '^dev_mode_lines=1$' "$F"); DEVZ=$(grep -c '^dev_mode_lines=0$' "$F")
SW=$(grep -c "^switch_lines=$SWITCH\$" "$F"); TIER=$(grep -c '^tier8192=1$' "$F")
THR=$(grep -c "^threshold=$THRESHOLD\$" "$F"); BAT=$(grep -c '^batched=16384$' "$F")
WV=$(grep -c "^weave_env=$WANT_WEAVE\$" "$F"); PE=$(grep -c "^probe_env=$WANT_PROBE\$" "$F")
OB=$(grep -c "^overlay_binds=$WANT_BINDS\$" "$F"); PS=$(grep -c "^probe_sources=$WANT_PSRC\$" "$F")
WL=$(grep -c '^weave_log=1$' "$F")
echo "reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF running=$RUN image_ids=$IDS image=$IMAGE x$IM profile_ok=$PR cmd_1214=$CM other_model_lines=$((OTHER - CM)) dev_mode_lines=1 x$DEVL dev_mode_lines=0 x$DEVZ switch_lines=$SWITCH x$SW tier8192=$TIER threshold=$THRESHOLD x$THR batched=16384 x$BAT weave_env=$WANT_WEAVE x$WV probe_env=$WANT_PROBE x$PE overlay_binds=$WANT_BINDS x$OB probe_sources=$WANT_PSRC x$PS weave_log_nodes=$WL"
[ "$RT" = 8 ] && [ "$WZ" = 8 ] && [ "$WP" = 0 ] && [ "$RF" = 0 ] || { echo "ABORT: Engram not reused on every rank: reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF (8/8/0/0 expected: the weights did not change)"; exit 3; }
[ "$CM" = 4 ] && [ "$OTHER" = 4 ] || { echo "ABORT: command lines naming 1214 on $CM of 4 nodes ($OTHER /hub/ lines in all)"; exit 4; }
[ "$IM" = 4 ] && [ "$IDS" = 1 ] && [ "$PR" = 4 ] || { echo "ABORT: image $IMAGE on $IM of 4 nodes, $IDS image id(s), profile $ARM on $PR of 4 (4, 1, 4 expected)"; exit 5; }
[ "$DEVL" = "$((DEV * 4))" ] && [ "$DEVZ" = "$(( (1 - DEV) * 4 ))" ] && [ "$SW" = 4 ] && [ "$TIER" = 4 ] || { echo "ABORT: environment: dev_mode_lines=1 on $DEVL of $((DEV * 4)) expected, dev_mode_lines=0 on $DEVZ of $(( (1 - DEV) * 4)) expected, switch_lines=$SWITCH on $SW of 4, tier8192=1 on $TIER of 4"; exit 6; }
[ "$THR" = 4 ] && [ "$BAT" = 4 ] || { echo "ABORT: command line: threshold=$THRESHOLD on $THR of 4 nodes, batched=16384 on $BAT of 4"; exit 8; }
[ "$WV" = 4 ] && [ "$PE" = 4 ] || { echo "ABORT: weave/probe environment: weave_env=$WANT_WEAVE on $WV of 4 nodes, probe_env=$WANT_PROBE on $PE of 4"; exit 9; }
[ "$OB" = 4 ] && [ "$PS" = 4 ] || { echo "ABORT: overlay binds: overlay_binds=$WANT_BINDS on $OB of 4 nodes, probe_sources=$WANT_PSRC on $PS of 4"; exit 10; }
[ "$WL" = "$WANT_WLOG" ] || { echo "ABORT: weave startup log nodes=$WL (expected $WANT_WLOG)"; exit 11; }
[ "$RUN" = 4 ] || { echo "ABORT: running on $RUN of 4 nodes"; exit 7; }
echo "boot gate ok ($NAME)"
