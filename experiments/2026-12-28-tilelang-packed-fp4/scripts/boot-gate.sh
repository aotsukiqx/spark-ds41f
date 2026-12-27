#!/bin/bash
# boot-gate.sh ARM NAME IMAGE : judge ~/rtpfp428/boot-NAME.txt, the file boot-arm.sh wrote.
# This window changes the image and keeps the 1214 weights, so every rank must reuse its .packed
# Engram rows: reused_true=8 written_zero=8 written_positive=0 reused_false=0 (reused=False means a
# weight or cache moved: stop and report). The four command lines must name /hub/DeepSeek-V4.1-Flash-1214;
# the four containers must run IMAGE with one image id and carry the profile label ARM. DEV=1 adds the
# dev-mode check: one VLLM_SERVER_DEV_MODE=1 line per container (the candidate arms carry none).
# Exit 0 when every check holds; 2 a file or a field is missing; 3 Engram; 4 command lines;
# 5 image or profile; 6 environment; 7 running.
ARM=$1; NAME=$2; IMAGE=$3; DEV=${4:-0}
F=~/rtpfp428/boot-$NAME.txt
[ -s "$F" ] || { echo "ABORT: $F is missing or empty (boot-arm.sh did not collect the nodes)"; exit 2; }
RT=$(grep -c 'reused=True' "$F"); WZ=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')
WP=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 '); RF=$(grep -c 'reused=False' "$F")
RUN=$(grep -c ' running true ' "$F"); IDS=$(grep -o ' id sha256:[0-9a-f]* ' "$F" | sort -u | wc -l | tr -d ' ')
IM=$(grep -c " image $IMAGE id sha256:[0-9a-f]* " "$F"); PR=$(grep -c " profile $ARM\$" "$F")
CM=$(grep -c '^/hub/DeepSeek-V4.1-Flash-1214$' "$F"); OTHER=$(grep -c '^/hub/' "$F")
DEVL=$(grep -c '^dev_mode_lines=1$' "$F")
echo "reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF running=$RUN image_ids=$IDS image=$IMAGE x$IM profile=$ARM x$PR cmd_1214=$CM other_model_lines=$((OTHER - CM)) dev_mode_lines=1 x$DEVL dev_expect=$DEV"
[ "$RT" = 8 ] && [ "$WZ" = 8 ] && [ "$WP" = 0 ] && [ "$RF" = 0 ] || { echo "ABORT: Engram not reused on every rank: reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF (8/8/0/0 expected: image moves, weights do not)"; exit 3; }
[ "$CM" = 4 ] && [ "$OTHER" = 4 ] || { echo "ABORT: command lines naming 1214 on $CM of 4 nodes ($OTHER /hub/ lines in all; 4 nodes on /hub/DeepSeek-V4.1-Flash-1214 expected)"; exit 4; }
[ "$IM" = 4 ] && [ "$IDS" = 1 ] && [ "$PR" = 4 ] || { echo "ABORT: image $IMAGE on $IM of 4 nodes, $IDS image id(s), profile $ARM on $PR of 4 (4, 1, 4 expected)"; exit 5; }
if [ "$DEV" = 1 ]; then
  [ "$DEVL" = 4 ] || { echo "ABORT: dev mode on $DEVL of 4 nodes (4 expected for a dev arm)"; exit 6; }
else
  [ "$DEVL" = 0 ] || { echo "ABORT: dev mode on $DEVL of 4 nodes (0 expected for a candidate arm)"; exit 6; }
fi
[ "$RUN" = 4 ] || { echo "ABORT: running on $RUN of 4 nodes"; exit 7; }
echo "boot gate ok ($NAME)"
