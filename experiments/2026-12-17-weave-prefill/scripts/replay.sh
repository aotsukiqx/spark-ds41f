#!/bin/bash
# replay.sh WEAVE_EXPECTED LABEL OUTDIR : on the head node, with the arm up, check that the container is the
# arm we were told to measure (its SPARK_DS41F_PREFILL_WEAVE_MS line is WEAVE_EXPECTED: "unset" or a number),
# then send the burst: four decoders that keep decoding, four long prompts from the 8th second 10 s apart,
# /metrics sampled every second, the engine log pulled at the end. Readings come from the engine's 10 s line
# (burst_read.py) with the Prometheus reading beside it (prefill_window.py).
# Exit: 3 the container is not the arm (WEAVE line differs, or dev mode is on); 4 a request failed;
# 5 the engine log has too few 10 s lines; 0 every request completed. Writes OUTDIR/{summary.txt,
# requests.jsonl, prometheus-1s.jsonl, engine.log, read-engine.txt, read-prometheus.txt}.
W=${1:?WEAVE_EXPECTED: unset or the budget in ms}
LABEL=${2:?label}
OUT=${3:?output directory}
HERE=$(cd "$(dirname "$0")/.." && pwd)
P=$HERE/burst-replay/prompts
MODEL=deepseek-v4.1-flash
mkdir -p "$OUT" || exit 97
date -u +%FT%TZ

# ---- 0. the arm that is up
ENVS=$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}')
NOW=$(printf '%s\n' "$ENVS" | grep '^SPARK_DS41F_PREFILL_WEAVE_MS=' | cut -d= -f2)
[ -n "$NOW" ] || NOW=unset
TIER=$(printf '%s\n' "$ENVS" | grep '^SPARK_DS41F_PREFILL_CHUNK_TIER=' | cut -d= -f2)
DEV=$(printf '%s\n' "$ENVS" | grep -c '^VLLM_SERVER_DEV_MODE=1$')
IMAGE=$(docker inspect spark-ds41f --format '{{.Config.Image}}')
echo "label=$LABEL weave_expected=$W weave_in_container=$NOW tier=$TIER dev_mode_lines=$DEV image=$IMAGE" | tee "$OUT/summary.txt"
if [ "$NOW" != "$W" ] || [ "$DEV" != 0 ]; then
  echo "STOP: the container is not the arm I was told to measure: weave=$NOW (expected $W), dev_mode_lines=$DEV (expected 0)"
  exit 3
fi
for p in p1 p2 p3 p4; do [ -s "$P/$p.txt" ] || { echo "ABORT: $P/$p.txt is missing"; exit 97; }; done
docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | sort -u | sed 's/^/model_path=/'

# ---- 1. the burst (Prometheus samples, four decoders, four long prompts)
python3 "$HERE/scripts/burst_send.py" "$P" "$OUT" </dev/null; RC=$?
[ "$RC" = 0 ] || { echo "ABORT: the burst did not complete: rc=$RC"; exit 4; }

# ---- 2. the engine log of this container
docker logs spark-ds41f > "$OUT/engine.log" 2>&1
LINES=$(grep -c 'Avg prompt throughput' "$OUT/engine.log" || true)
echo "engine_log_lines=$LINES" | tee -a "$OUT/summary.txt"
[ "$LINES" -ge 15 ] || { echo "ABORT: the engine log has $LINES ten-second lines (15 or more expected)"; exit 5; }

# ---- 3. the readings: the engine's line is the record, Prometheus the reference
python3 "$HERE/scripts/burst_read.py" "$OUT" "$LABEL" | tee "$OUT/read-engine.txt"
python3 "$HERE/burst-replay/prefill_window.py" "$OUT" | tee "$OUT/read-prometheus.txt"
grep -q 'startup: ' "$OUT/engine.log" || true
grep 'prefill weave beside decode streams\|prefill chunks beside decode streams' "$OUT/engine.log" | head -2 | cut -c1-300
echo "replay done: $LABEL"
exit 0
