#!/bin/bash
# boot-gate-tier.sh ARM NAME IMAGE SWITCH_LINES THRESHOLD DEV_LINES TIER WEAVE :
# judge ~/rt1218t/boot-NAME.txt for the S1 tier x weave probe window. Same facts as
# boot-gate-multicut.sh plus a generic TIER env check and the WEAVE on/off env check.
# TIER: 8192 or 2048 -> container env SPARK_DS41F_PREFILL_CHUNK_TIER=TIER on all 4.
# WEAVE: on  -> SPARK_DS41F_PREFILL_LAYER_SLICES=20 on all 4, weave startup log line
#               on the head (1 node), no SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS;
#        off -> SPARK_DS41F_PREFILL_LAYER_SLICES absent on all 4 (weave_env=none),
#               no weave startup log line, no cuts env.
# All four arms carry SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe,
# SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1, 13 overlay binds, probe_sources=5.
# Exit 0 when every check holds; 2 missing field/argument; 3 Engram; 4 model path;
# 5 image/profile; 6 base environment (dev lines/copy31 switches); 7 running;
# 8 command-line prefill options; 9 weave/probe/cuts/wall env; 10 overlay binds;
# 11 weave startup log count; 12 TIER env.
ARM=$1; NAME=$2; IMAGE=$3; SWITCH=$4; THRESHOLD=$5; DEV=$6; TIER=$7; WEAVE=$8
F=~/rt1218t/boot-$NAME.txt
[ -s "$F" ] || { echo "ABORT: $F is missing or empty (boot-arm-tier.sh did not collect the nodes)"; exit 2; }
case "$DEV" in 0|1) ;; *) echo "ABORT: DEV_LINES is $DEV (0 for the production shape, 1 for a dev arm)"; exit 2 ;; esac
case "$TIER" in 8192|2048) WANT_TIER=$TIER ;; *) echo "ABORT: TIER is $TIER (8192 or 2048)"; exit 2 ;; esac
case "$WEAVE" in
  on) WANT_WEAVE=20; WANT_WLOG=1 ;;
  off) WANT_WEAVE=none; WANT_WLOG=0 ;;
  *) echo "ABORT: WEAVE is $WEAVE (on or off)"; exit 2 ;;
esac
WANT_CUTS=none; WANT_PROBE=/cache/weave-probe; WANT_WALL=1
WANT_BINDS=13; WANT_PSRC=5
RT=$(grep -c 'reused=True' "$F"); WZ=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')
WP=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 '); RF=$(grep -c 'reused=False' "$F")
RUN=$(grep -c ' running true ' "$F"); IDS=$(grep -o ' id sha256:[0-9a-f]* ' "$F" | sort -u | wc -l | tr -d ' ')
IM=$(grep -c " image $IMAGE id sha256:[0-9a-f]* " "$F"); PR=$(grep -c " profile $ARM\$" "$F")
CM=$(grep -c '^/hub/DeepSeek-V4.1-Flash-1214$' "$F"); OTHER=$(grep -c '^/hub/' "$F")
DEVL=$(grep -c '^dev_mode_lines=1$' "$F"); DEVZ=$(grep -c '^dev_mode_lines=0$' "$F")
SW=$(grep -c "^switch_lines=$SWITCH\$" "$F")
TI=$(grep -c "^tier_env=$WANT_TIER\$" "$F")
THR=$(grep -c "^threshold=$THRESHOLD\$" "$F"); BAT=$(grep -c '^batched=16384$' "$F")
WV=$(grep -c "^weave_env=$WANT_WEAVE\$" "$F"); WC=$(grep -c "^weave_cuts=$WANT_CUTS\$" "$F")
PE=$(grep -c "^probe_env=$WANT_PROBE\$" "$F"); WE=$(grep -c "^wall_env=$WANT_WALL\$" "$F")
OB=$(grep -c "^overlay_binds=$WANT_BINDS\$" "$F"); PS=$(grep -c "^probe_sources=$WANT_PSRC\$" "$F")
WL=$(grep -c '^weave_log=1$' "$F")
echo "reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF running=$RUN image_ids=$IDS image=$IMAGE x$IM profile_ok=$PR cmd_1214=$CM other_model_lines=$((OTHER - CM)) dev_mode_lines=1 x$DEVL dev_mode_lines=0 x$DEVZ switch_lines=$SWITCH x$SW tier_env=$WANT_TIER x$TI threshold=$THRESHOLD x$THR batched=16384 x$BAT weave_env=$WANT_WEAVE x$WV weave_cuts=$WANT_CUTS x$WC probe_env=$WANT_PROBE x$PE wall_env=$WANT_WALL x$WE overlay_binds=$WANT_BINDS x$OB probe_sources=$WANT_PSRC x$PS weave_log_nodes=$WL"
[ "$RT" = 8 ] && [ "$WZ" = 8 ] && [ "$WP" = 0 ] && [ "$RF" = 0 ] || { echo "ABORT: Engram not reused on every rank: reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF (8/8/0/0 expected: the weights did not change)"; exit 3; }
[ "$CM" = 4 ] && [ "$OTHER" = 4 ] || { echo "ABORT: command lines naming 1214 on $CM of 4 nodes ($OTHER /hub/ lines in all)"; exit 4; }
[ "$IM" = 4 ] && [ "$IDS" = 1 ] && [ "$PR" = 4 ] || { echo "ABORT: image $IMAGE on $IM of 4 nodes, $IDS image id(s), profile $ARM on $PR of 4 (4, 1, 4 expected)"; exit 5; }
[ "$DEVL" = "$((DEV * 4))" ] && [ "$DEVZ" = "$(( (1 - DEV) * 4 ))" ] && [ "$SW" = 4 ] || { echo "ABORT: environment: dev_mode_lines=1 on $DEVL of $((DEV * 4)) expected, dev_mode_lines=0 on $DEVZ of $(( (1 - DEV) * 4)) expected, switch_lines=$SWITCH on $SW of 4"; exit 6; }
[ "$THR" = 4 ] && [ "$BAT" = 4 ] || { echo "ABORT: command line: threshold=$THRESHOLD on $THR of 4 nodes, batched=16384 on $BAT of 4"; exit 8; }
[ "$WV" = 4 ] && [ "$WC" = 4 ] && [ "$PE" = 4 ] && [ "$WE" = 4 ] || { echo "ABORT: weave/probe/cuts/wall env: weave_env=$WANT_WEAVE on $WV, weave_cuts=$WANT_CUTS on $WC, probe_env=$WANT_PROBE on $PE, wall_env=$WANT_WALL on $WE of 4"; exit 9; }
[ "$OB" = 4 ] && [ "$PS" = 4 ] || { echo "ABORT: overlay binds: overlay_binds=$WANT_BINDS on $OB of 4 nodes, probe_sources=$WANT_PSRC on $PS of 4"; exit 10; }
[ "$TI" = 4 ] || { echo "ABORT: tier env: SPARK_DS41F_PREFILL_CHUNK_TIER=$WANT_TIER on $TI of 4 nodes"; exit 12; }
[ "$WL" = "$WANT_WLOG" ] || { echo "ABORT: weave startup log nodes=$WL (expected $WANT_WLOG)"; exit 11; }
[ "$RUN" = 4 ] || { echo "ABORT: running on $RUN of 4 nodes"; exit 7; }
echo "boot gate ok ($NAME)"
