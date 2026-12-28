#!/bin/bash
# boot-gate.sh ARM NAME IMAGE [DEV] : judge ~/rt600kc19/boot-NAME.txt, the file boot-arm.sh wrote.
# This window keeps the copy31 image and the 1214 weights and moves only the sizing, so every rank
# must reuse its .packed Engram rows: reused_true=8 written_zero=8 written_positive=0 reused_false=0
# (reused=False means a weight or cache moved: stop and report). The six sizing pins are the A''
# bootgate receipt's exact grep forms (len600k/seqs19/kv/cs114/thr16270; gpu-mu 0.82 is carried by
# the recipe and asserted in the render, not re-grepped here). DEV=1 additionally requires one
# VLLM_SERVER_DEV_MODE=1 env line per container; DEV=0 requires none.
# Exit 0 when every check holds; 2 a file is missing; 3 Engram; 4 command lines; 5 image or profile;
# 6 environment; 7 running.
ARM=$1; NAME=$2; IMAGE=$3; DEV=${4:-0}
F=~/rt600kc19/boot-$NAME.txt
[ -s "$F" ] || { echo "ABORT: $F is missing or empty (boot-arm.sh did not collect the nodes)"; exit 2; }
RT=$(grep -c 'reused=True' "$F"); WZ=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')
WP=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 '); RF=$(grep -c 'reused=False' "$F")
RUN=$(grep -c ' running true ' "$F"); IDS=$(grep -o ' id sha256:[0-9a-f]* ' "$F" | sort -u | wc -l | tr -d ' ')
IM=$(grep -c " image $IMAGE id sha256:[0-9a-f]* " "$F"); PR=$(grep -c " profile $ARM\$" "$F")
CM=$(grep -c '^/hub/DeepSeek-V4.1-Flash-1214$' "$F"); OTHER=$(grep -c '^/hub/' "$F")
LEN=$(grep -c '"--max-model-len","600000"' "$F"); SEQ=$(grep -c '"--max-num-seqs","19"' "$F")
KV=$(grep -c '"--kv-cache-memory-bytes","11274289152"' "$F"); CS=$(grep -c '"--max-cudagraph-capture-size","114"' "$F")
THR=$(grep -c '"--long-prefill-token-threshold","16270"' "$F")
DEVL=$(grep -c '^dev_mode_lines=1$' "$F"); DEVZ=$(grep -c '^dev_mode_lines=0$' "$F")
echo "reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF running=$RUN image_ids=$IDS image=$IMAGE x$IM profile=$ARM x$PR cmd_1214=$CM len600k=$LEN seqs19=$SEQ kv=$KV cs114=$CS thr16270=$THR dev1=$DEVL dev0=$DEVZ dev_expect=$DEV"
[ "$RT" = 8 ] && [ "$WZ" = 8 ] && [ "$WP" = 0 ] && [ "$RF" = 0 ] || { echo "ABORT: Engram not reused on every rank: reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF (8/8/0/0 expected: image moves, weights do not)"; exit 3; }
[ "$CM" = 4 ] && [ "$OTHER" = 4 ] || { echo "ABORT: command lines naming 1214 on $CM of 4 nodes ($OTHER /hub/ lines in all; 4 expected)"; exit 4; }
[ "$LEN" = 4 ] && [ "$SEQ" = 4 ] && [ "$KV" = 4 ] && [ "$CS" = 4 ] && [ "$THR" = 4 ] || { echo "ABORT: sizing pins len/seqs/kv/cs/thr = $LEN/$SEQ/$KV/$CS/$THR of 4 (the six-pin A'' gate, DEV-side re-check)"; exit 4; }
[ "$IM" = 4 ] && [ "$IDS" = 1 ] && [ "$PR" = 4 ] || { echo "ABORT: image $IMAGE on $IM of 4 nodes, $IDS image id(s), profile $ARM on $PR of 4 (4, 1, 4 expected)"; exit 5; }
if [ "$DEV" = 1 ]; then
  [ "$DEVL" = 4 ] || { echo "ABORT: dev mode on $DEVL of 4 nodes (4 expected for the dev arm)"; exit 6; }
else
  [ "$DEVZ" = 4 ] || { echo "ABORT: dev mode on $((4 - DEVZ)) of 4 nodes (0 expected for the capacity arm)"; exit 6; }
fi
[ "$RUN" = 4 ] || { echo "ABORT: running on $RUN of 4 nodes"; exit 7; }
echo "boot gate ok ($NAME)"
