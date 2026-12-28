#!/bin/bash
# Standalone-container A/B for the item-160 M=2..15 decode microbench (sparkeb1a
# head node). r5 form (round-2 ruling): a stopped-production window, an EMPTY
# GPU, and one `docker run --rm` container from the candidate image -- the
# tilelang-pfp4 brief 6.0 shape. The r2-r4 side-by-side form (docker create/cp/
# start/wait/cp/rm next to a serving container, baseline imported from the
# in-image vllm tree) is retired: the probe can never share a GPU with the
# engine (1228c OOM) and nothing here may `docker exec` into spark-ds41f.
#
# Form, per mode (selftest = window step 0, ab = the microbench):
#   docker run --rm --name m215-<mode> --gpus all \
#     -v /home/colin/nvmodels:/hub:ro          (the production container's own read bind;
#                                               the 476 GB checkpoint cannot be docker cp'd)
#     -v <CAND_DIR>:/probe/cand:ro             (the staged candidate package, read-only)
#     -v <OUT>:/probe/out                      (receipts land on the node through this bind;
#                                               --rm removes the container, so the only
#                                               way out is a mounted host directory)
#     --entrypoint bash  <IMAGE>  bash -c '... exec python3.12 /probe/<script> ...'
# --entrypoint bash sits BEFORE the image tag: the image carries a vLLM
# ENTRYPOINT, so without it every argument after the tag becomes a vLLM arg
# (1228d D1); the CMD after the tag starts with -c (1228e DEVIATION-4: a CMD
# first word `bash` is executed by the entrypoint as a script file, rc 126).
# The -c string carries $? only as the literal text the in-container shell
# expands -- the host shell never sees it.
#
# R5: TILELANG_CACHE_DIR is one required value shared by selftest and ab (a
# silent default could fork the JIT cache and make the A/B re-pay compiles).
# No docker cp in either direction; the script has no create/start/rm verbs.
#
# Receipt-path rule (item-167 writeback r1): node side writes ONLY under $OUT
# (default /tmp/m215-ab; the window brief sets ~/rtm215e) -- never ~ of the
# checkout. Mac side: the CALLER tees stdout into the project _receipts/ tree.
#
# CMD form (1228e DEVIATION-4, real docker 29.6.2): the command after the tag
# must START WITH -c. With --entrypoint bash, a CMD first word `bash` is
# PATH-resolved to /usr/bin/bash and handed to the entrypoint AS A SCRIPT FILE
# -> "/usr/bin/bash: /usr/bin/bash: cannot execute binary file" rc 126. The
# INNER travels as the single -c value.
#
# usage: side_container.sh [ab|selftest]   (mode is the only argument)
# Required env: TILELANG_CACHE_DIR, CAND_DIR (the staged package root whose
#   child is spark_ds41/), and for ab: OUT.
# Optional env: PAIRS (default 30), IMAGE (default spark-ds41f:tilelang-pfp4-A-1),
#   OUT (default /tmp/m215-ab), SKIP_GATE=1 (record-only gate).
set -euo pipefail

# Mode: first gate of the script. Anything else is refused (rc 2) before env
# or docker is touched.
MODE="${1:-ab}"
if [ "$MODE" != ab ] && [ "$MODE" != selftest ]; then
  echo "usage: side_container.sh [ab|selftest] (default ab; got: $MODE)"
  exit 2
fi

IMAGE="${IMAGE:-spark-ds41f:tilelang-pfp4-A-1}"
NAME="m215-${MODE}"
OUT="${OUT:-/tmp/m215-ab}"
PAIRS="${PAIRS:-30}"
HERE="$(cd "$(dirname "$0")" && pwd)"

# R5 single JIT cache value: required, never defaulted. The kit's kit_check
# pins that this script contains exactly one TILELANG_CACHE_DIR default-less
# requirement and the driver reads the same env name at module top.
TILELANG_CACHE_DIR="${TILELANG_CACHE_DIR:?export TILELANG_CACHE_DIR (one shared JIT cache for selftest and ab, e.g. \$OUT/tlcache)}"
CAND_DIR="${CAND_DIR:?staging must build the candidate tree (window brief 3: git archive spark-ds41f-1221 packages/spark_ds41 | tar -x --strip-components=2 into the node run dir) then point CAND_DIR at rtm215e/cand}"

mkdir -p "$OUT" "$OUT/probe-out" "$OUT/tlcache"
for f in "$CAND_DIR/spark_ds41/tilelang/moe.py" "$HERE/ab_interleave.py" "$HERE/selftest_scales.py"; do
  [ -e "$f" ] || { echo "ABORT: missing $f"; exit 3; }
done

if [ "$MODE" = selftest ]; then
  SCRIPT="selftest_scales.py"
  INNER='mkdir -p /probe/out /probe/cand-kit && cp /probe/kit/selftest_scales.py /probe/cand-kit/selftest_scales.py && exec /usr/bin/python3.12 /probe/cand-kit/selftest_scales.py --out /probe/out/selftest.json'
else
  SCRIPT="ab_interleave.py"
  INNER='mkdir -p /probe/out /probe/cand-kit && cp /probe/kit/ab_interleave.py /probe/cand-kit/ab_interleave.py && exec /usr/bin/python3.12 /probe/cand-kit/ab_interleave.py --pairs '"$PAIRS"' --out /probe/out'"${SKIP_GATE:+ --skip-gate}"
fi

# /probe/kit carries the script read-only (bind, not cp); /probe/cand-kit is a
# container-internal copy so the script's __file__ sits beside the package it
# imports from (the selftest loads the driver from its own directory).
docker run --rm --name "$NAME" --gpus all \
  -v /home/colin/nvmodels:/hub:ro \
  -v "$CAND_DIR":/probe/cand:ro \
  -v "$HERE":/probe/kit:ro \
  -v "$OUT/probe-out":/probe/out \
  -v "$OUT/tlcache":/probe/tlcache \
  --entrypoint bash -w /probe \
  -e PROBE_CAND=/probe/cand \
  -e TILELANG_CACHE_DIR="$TILELANG_CACHE_DIR" \
  -e M215_CHECKPOINT_DIR="${M215_CHECKPOINT_DIR:-/hub/DeepSeek-V4.1-Flash-1214}" \
  "$IMAGE" -c "$INNER"
RC=$?

echo "container rc=$RC (docker run --rm removed it)"
ls -l "$OUT/probe-out" | head -20 || true
exit "$RC"
