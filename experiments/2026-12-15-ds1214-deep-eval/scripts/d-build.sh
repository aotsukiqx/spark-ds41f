#!/bin/bash
# Step D, the input: the pinned data.json checked, the request file rebuilt with build_full.py as committed at
# b0bb73b21, checked against the record's three values (bytes, sha256, rows), and the new scope record
# compared byte for byte with the 12-05 one. Hard gate: any mismatch stops here.
set -u
RUN=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/ds1214-longbench-run
Q=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/quality-harness/.work/quality-eval-prep
LB=$Q/datasets/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1
EXP=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/ds1214-deep-eval/experiments/2026-12-15-ds1214-deep-eval
DATA=$RUN/.work/longbench-full/data.json
OUT=$RUN/.work/longbench-full/full-requests.jsonl
mkdir -p "$EXP/longbench"
cd "$RUN" || exit 2
echo "data.json: $(stat -f %z "$DATA") bytes (want 465490535)"
DSHA=$(shasum -a 256 "$DATA" | cut -d' ' -f1)
echo "data.json sha256 $DSHA (want 15d61c22d92c96900b3c4948b6aeea218d3214b676a65df48e7b8555604c7fe2)"
[ "$(stat -f %z "$DATA")" = 465490535 ] && [ "$DSHA" = 15d61c22d92c96900b3c4948b6aeea218d3214b676a65df48e7b8555604c7fe2 ] || { echo "STOP: data.json differs from the pin"; exit 4; }
echo "build start $(date -u +%FT%TZ)"
"$Q/venv-ruler/bin/python" experiments/2026-12-05-longbench-full/build_full.py --cache "$LB" --data "$DATA" --out "$OUT" \
  --record "$EXP/longbench/selection-full.json" </dev/null || { echo "STOP: build_full.py failed"; exit 5; }
echo "build end $(date -u +%FT%TZ)"
ROWS=$(wc -l < "$OUT" | tr -d ' ')
FSHA=$(shasum -a 256 "$OUT" | cut -d' ' -f1)
echo "request file: $(stat -f %z "$OUT") bytes (want 232790199), $ROWS rows (want 462), sha256 $FSHA (want 8ebe0f989c6223d2c08e0baba6c151cbb7a6ddd4482fa5f78b2f44bf4cbec89c)"
if cmp -s "$EXP/longbench/selection-full.json" experiments/2026-12-05-longbench-full/selection-full.json; then echo "scope record: byte-identical to the 12-05 selection-full.json"; else echo "STOP: scope record differs from the 12-05 one"; diff <(python3 -m json.tool "$EXP/longbench/selection-full.json") <(python3 -m json.tool experiments/2026-12-05-longbench-full/selection-full.json) | head -20; exit 6; fi
[ "$(stat -f %z "$OUT")" = 232790199 ] && [ "$ROWS" = 462 ] && [ "$FSHA" = 8ebe0f989c6223d2c08e0baba6c151cbb7a6ddd4482fa5f78b2f44bf4cbec89c ] || { echo "STOP: request file differs from the record"; exit 7; }
echo "GATE OK: the request file is the 12-05 set"
