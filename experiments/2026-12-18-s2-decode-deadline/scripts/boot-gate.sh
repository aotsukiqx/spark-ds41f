#!/bin/bash
# boot-gate.sh ARM NAME IMAGE SWITCH_LINES THRESHOLD DEV_LINES DEADLINE_ENV GUARD_ENV : judge
# ~/rt1218s2/boot-NAME.txt. Every rank keeps the 1214 weights and its .packed Engram rows, so the
# flipped image-candidate direction holds: reused_true=8 written_zero=8 written_positive=0
# reused_false=0 (reused=False or bytes written means a weight or a cache moved: stop). The four
# model paths name /hub/DeepSeek-V4.1-Flash-1214; the four containers run IMAGE with one image id
# and profile ARM; the command line carries --long-prefill-token-threshold THRESHOLD and
# --max-num-batched-tokens 16384 on all four; the environment carries SWITCH_LINES copy31 lines,
# SPARK_DS41F_PREFILL_CHUNK_TIER=8192, DEV_LINES dev-mode line(s), and the decode deadline/guard
# values DEADLINE_ENV/GUARD_ENV (none for the control, 96/6 for the candidate).
# Exit 0 when every check holds; 2 a file or a field is missing; 3 Engram; 4 model path; 5 image or
# profile; 6 environment; 7 running; 8 command-line prefill options; 9 deadline/guard environment.
ARM=$1; NAME=$2; IMAGE=$3; SWITCH=$4; THRESHOLD=$5; DEV=$6; DEADLINE=$7; GUARD=$8
F=~/rt1218s2/boot-$NAME.txt
[ -s "$F" ] || { echo "ABORT: $F is missing or empty (boot-arm.sh did not collect the nodes)"; exit 2; }
case "$DEV" in 0|1) ;; *) echo "ABORT: DEV_LINES is $DEV (0 for the production shape, 1 for a dev arm)"; exit 2 ;; esac
RT=$(grep -c 'reused=True' "$F"); WZ=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')
WP=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 '); RF=$(grep -c 'reused=False' "$F")
RUN=$(grep -c ' running true ' "$F"); IDS=$(grep -o ' id sha256:[0-9a-f]* ' "$F" | sort -u | wc -l | tr -d ' ')
IM=$(grep -c " image $IMAGE id sha256:[0-9a-f]* " "$F"); PR=$(grep -c " profile $ARM\$" "$F")
CM=$(grep -c '^/hub/DeepSeek-V4.1-Flash-1214$' "$F"); OTHER=$(grep -c '^/hub/' "$F")
DEVL=$(grep -c '^dev_mode_lines=1$' "$F"); DEVZ=$(grep -c '^dev_mode_lines=0$' "$F"); SW=$(grep -c "^switch_lines=$SWITCH\$" "$F")
TIER=$(grep -c '^tier8192=1$' "$F"); THR=$(grep -c "^threshold=$THRESHOLD\$" "$F"); BAT=$(grep -c '^batched=16384$' "$F")
DL=$(grep -c "^deadline_env=$DEADLINE\$" "$F"); GL=$(grep -c "^guard_env=$GUARD\$" "$F")
echo "reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF running=$RUN image_ids=$IDS image=$IMAGE x$IM profile=$ARM x$PR cmd_1214=$CM other_model_lines=$((OTHER - CM)) dev_mode_lines=1 x$DEVL dev_mode_lines=0 x$DEVZ switch_lines=$SWITCH x$SW tier8192=$TIER threshold=$THRESHOLD x$THR batched=16384 x$BAT deadline_env=$DEADLINE x$DL guard_env=$GUARD x$GL"
[ "$RT" = 8 ] && [ "$WZ" = 8 ] && [ "$WP" = 0 ] && [ "$RF" = 0 ] || { echo "ABORT: Engram not reused on every rank: reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF (8/8/0/0 expected: the weights did not change)"; exit 3; }
[ "$CM" = 4 ] && [ "$OTHER" = 4 ] || { echo "ABORT: command lines naming 1214 on $CM of 4 nodes ($OTHER /hub/ lines in all)"; exit 4; }
[ "$IM" = 4 ] && [ "$IDS" = 1 ] && [ "$PR" = 4 ] || { echo "ABORT: image $IMAGE on $IM of 4 nodes, $IDS image id(s), profile $ARM on $PR of 4 (4, 1, 4 expected)"; exit 5; }
[ "$DEVL" = "$((DEV * 4))" ] && [ "$DEVZ" = "$(( (1 - DEV) * 4 ))" ] && [ "$SW" = 4 ] && [ "$TIER" = 4 ] || { echo "ABORT: environment: dev_mode_lines=1 on $DEVL of $((DEV * 4)) expected, dev_mode_lines=0 on $DEVZ of $(( (1 - DEV) * 4)) expected, switch_lines=$SWITCH on $SW of 4, tier8192=1 on $TIER of 4"; exit 6; }
[ "$THR" = 4 ] && [ "$BAT" = 4 ] || { echo "ABORT: command line: threshold=$THRESHOLD on $THR of 4 nodes, batched=16384 on $BAT of 4"; exit 8; }
[ "$DL" = 4 ] && [ "$GL" = 4 ] || { echo "ABORT: deadline environment: deadline_env=$DEADLINE on $DL of 4 nodes, guard_env=$GUARD on $GL of 4"; exit 9; }
[ "$RUN" = 4 ] || { echo "ABORT: running on $RUN of 4 nodes"; exit 7; }
echo "boot gate ok ($NAME)"
