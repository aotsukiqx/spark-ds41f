#!/bin/bash
# boot-gate.sh ARM NAME IMAGE WEAVE : judge ~/rt1217wp/boot-NAME.txt, the file boot-arm.sh wrote.
# This window changes the image and keeps the 1214 weights, so every rank must reuse its .packed Engram
# rows: reused_true=8 written_zero=8 written_positive=0 reused_false=0 (reused=False means a weight or a
# cache changed: stop and report). The four command lines must name /hub/DeepSeek-V4.1-Flash-1214; the four
# containers must run IMAGE with one image id, carry the profile label ARM, no VLLM_SERVER_DEV_MODE line,
# and the weave line the arm was booted for: none when WEAVE is "unset", else exactly WEAVE_LINES=4 lines
# reading SPARK_DS41F_PREFILL_WEAVE_MS=<WEAVE> (the number the arm's config sets, which is what the replay's
# own arm check reads). Exit 0 when every check holds; 2 a file or a field is missing; 3 Engram; 4 command
# lines; 5 image or profile; 6 environment; 7 running.
ARM=$1; NAME=$2; IMAGE=$3; WEAVE=$4
F=~/rt1217wp/boot-$NAME.txt
[ -s "$F" ] || { echo "ABORT: $F is missing or empty (boot-arm.sh did not collect the nodes)"; exit 2; }
RT=$(grep -c 'reused=True' "$F"); WZ=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')
WP=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 '); RF=$(grep -c 'reused=False' "$F")
RUN=$(grep -c ' running true ' "$F"); IDS=$(grep -o ' id sha256:[0-9a-f]* ' "$F" | sort -u | wc -l | tr -d ' ')
IM=$(grep -c " image $IMAGE id sha256:[0-9a-f]* " "$F"); PR=$(grep -c " profile $ARM\$" "$F")
CM=$(grep -c '^/hub/DeepSeek-V4.1-Flash-1214$' "$F"); OTHER=$(grep -c '^/hub/' "$F")
DEV=$(grep -c '^dev_mode_lines=1$' "$F")
# Each node prints one weave_lines=N line and N weave_line=... lines. Unset: N is 0 on all four and no
# weave_line= is printed at all. A value: N is 1 on all four, exactly four weave_line= lines in all, and
# every one of them reads the value (a node carrying another value shows as a line that does not match).
TOTAL_WL=$(grep -c '^weave_line=' "$F")
if [ "$WEAVE" = unset ]; then
  WL=$(grep -c '^weave_lines=0$' "$F"); WN=$((4 - TOTAL_WL))
else
  WL=$(grep -c '^weave_lines=1$' "$F"); WN=$(grep -c "^weave_line=SPARK_DS41F_PREFILL_WEAVE_MS=$WEAVE\$" "$F")
fi
echo "reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF running=$RUN image_ids=$IDS image=$IMAGE x$IM profile=$ARM x$PR cmd_1214=$CM other_model_lines=$((OTHER - CM)) dev_mode_lines=1 x$DEV weave=$WEAVE weave_lines_ok x$WL weave_line_match x$WN weave_lines_in_all=$TOTAL_WL"
[ "$RT" = 8 ] && [ "$WZ" = 8 ] && [ "$WP" = 0 ] && [ "$RF" = 0 ] || { echo "ABORT: Engram not reused on every rank: reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF (8/8/0/0 expected: the weights did not change)"; exit 3; }
[ "$CM" = 4 ] && [ "$OTHER" = 4 ] || { echo "ABORT: command lines naming 1214 on $CM of 4 nodes ($OTHER /hub/ lines in all; 4 nodes on /hub/DeepSeek-V4.1-Flash-1214 expected)"; exit 4; }
[ "$IM" = 4 ] && [ "$IDS" = 1 ] && [ "$PR" = 4 ] || { echo "ABORT: image $IMAGE on $IM of 4 nodes, $IDS image id(s), profile $ARM on $PR of 4 (4, 1, 4 expected)"; exit 5; }
[ "$DEV" = 0 ] && [ "$WL" = 4 ] && [ "$WN" = 4 ] && [ "$TOTAL_WL" = "$([ "$WEAVE" = unset ] && echo 0 || echo 4)" ] || { echo "ABORT: environment: dev mode on $DEV of 4 nodes (0 expected), the weave count right on $WL of 4, the weave value matching on $WN of 4 ($WEAVE expected), weave lines in all $TOTAL_WL"; exit 6; }
[ "$RUN" = 4 ] || { echo "ABORT: running on $RUN of 4 nodes"; exit 7; }
echo "boot gate ok ($NAME)"
