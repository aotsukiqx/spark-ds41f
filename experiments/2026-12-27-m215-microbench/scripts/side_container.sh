#!/bin/bash
# Side-container A/B for the item-160 M=2..15 decode microbench (sparkeb1a node).
#
# Form (skill spark-ds41f-side-container-kernel-screen, the docker-29 ENOEXEC
# workaround): docker create (with the production /hub read bind, v6) -> docker cp -> docker start; outputs
# read back with docker cp; the side container is removed after the readback.
# The production container spark-ds41f is never started/killed/removed here; its
# identity is read BEFORE and AFTER (read-only docker inspect) so the coordinator
# can prove no interference.
#
# Receipt-path rule (item-167 writeback r1, applied to this kit):
#   - node side: ONLY /tmp/m215-cand and /tmp/m215-ab (never ~, never the
#     checkout -- untracked files would break the next clean-repo gate);
#   - Mac side: stdout of every ssh block is tee'd into
#     _receipts/m215-ab/local/<N>-name.txt by the CALLER, not by this script.
#
# Required env: CAND_DIR=/tmp/m215-cand/spark_ds41 (the candidate spark_ds41
# package root, staged from the spark-ds41f-1221 checkout:
# cp -r packages/spark_ds41 /tmp/m215-cand/ -- CAND_DIR is the copy's inner
# package root, the same path the guard and the driver's sys.path insert want).
# Optional env: PAIRS (default 30), IMAGE (default spark-ds41f:copy31-image-1),
# NAME (default m215-ab), OUT (default /tmp/m215-ab), SKIP_GATE=1 (record-only gate).
set -euo pipefail

# Mode (v3), first gate of the script: "ab" (default) runs the interleaved A/B
# driver; "selftest" is the window's step 0 (README §5): one prepare_weights
# per side on the real checkpoint scales -- the A/B must not fire before it
# printed ok. Anything else is refused (rc 2) before env or docker is touched.
MODE="${1:-ab}"
if [ "$MODE" != ab ] && [ "$MODE" != selftest ]; then
  echo "usage: side_container.sh [ab|selftest] (default ab; got: $MODE)"
  exit 2
fi

IMAGE="${IMAGE:-spark-ds41f:copy31-image-1}"
NAME="${NAME:-m215-ab}"
CAND_DIR="${CAND_DIR:?staging step must build the candidate tree: cp -r <1221 checkout>/packages/spark_ds41 /tmp/m215-cand/ then point CAND_DIR at /tmp/m215-cand/spark_ds41}"
OUT="${OUT:-/tmp/m215-ab}"
PAIRS="${PAIRS:-30}"
HERE="$(cd "$(dirname "$0")" && pwd)"

prod_identity() {
  docker inspect spark-ds41f --format 'prod id={{.Id}} started={{.State.StartedAt}} running={{.State.Running}}' 2>/dev/null \
    || echo "prod container spark-ds41f NOT PRESENT"
}
prod_identity
mkdir -p "$OUT"
for f in "$HERE/ab_interleave.py" "$CAND_DIR/spark_ds41/tilelang/moe.py"; do
  [ -e "$f" ] || { echo "ABORT: missing $f"; exit 3; }
done

docker rm -f "$NAME" >/dev/null 2>&1 || true
if [ "$MODE" = selftest ]; then
  EXEC="exec /usr/bin/python3.12 /probe/selftest_scales.py --out /probe/out/selftest.json"
else
  EXEC="exec /usr/bin/python3.12 /probe/ab_interleave.py --pairs $PAIRS $([ "${SKIP_GATE:-0}" = 1 ] && echo --skip-gate || true) --out /probe/out"
fi
docker create --name "$NAME" --gpus all --cpuset-cpus=0-4,10-14 --memory=8g \
  -v /home/colin/nvmodels:/hub:ro \
  --entrypoint bash -w /probe \
  -e PROBE_OUT=/probe/out -e PROBE_CAND=/probe/cand \
  -e M215_CHECKPOINT_DIR="${M215_CHECKPOINT_DIR:-/hub/DeepSeek-V4.1-Flash-1214}" \
  "$IMAGE" -c "$EXEC"
docker cp "$HERE/ab_interleave.py" "$NAME:/probe/ab_interleave.py"
if [ "$MODE" = selftest ]; then
  docker cp "$HERE/selftest_scales.py" "$NAME:/probe/selftest_scales.py"
fi
docker cp "$CAND_DIR" "$NAME:/probe/cand"
docker start "$NAME"
docker wait "$NAME"
docker logs --tail 40 "$NAME" || true
mkdir -p "$OUT"
docker cp "$NAME:/probe/out" "$OUT/" || echo "WARN: no /probe/out to read back"
docker rm -f "$NAME"
prod_identity
echo "side container removed; node receipts in $OUT"
ls -l "$OUT/out" | head -30 || true
