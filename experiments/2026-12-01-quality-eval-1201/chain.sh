#!/usr/bin/env bash
# Run the production phases in the order given, each under watch.py, with a gate and a 60 s gap between them.
#
#   chain.sh tool-eval longbench ruler evalplus
#
# Before each phase: wait (up to 5 min) for an idle API and refuse to start while the preemption, error or
# abort counters are above zero (gate.py). During: watch.py polls /metrics every 5 s and stops the client on
# a queue (waiting above 0 for three polls), a preemption, or --max-ttft (Runbook B's limit for the two
# short-prompt phases; off for LongBench and RULER, whose own 16K-524K prefills set the window's TTFT).
# After: raw /metrics, the phase's times and exit status in results/phases.jsonl. Stops at the first phase
# that exits non-zero; everything before it is already on disk. Concurrency 1 throughout; tool-eval-bench
# goes through pace_proxy.py (inference POSTs at least 3.5 s apart), the others are one request at a time
# for tens of seconds or more each. Nothing here touches the serving configuration.
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
X=$ROOT/experiments/2026-12-01-quality-eval-1201
W=$ROOT/.work/quality-eval-prep
ANSWER=$ROOT/experiments/2026-11-05-answer-quality
PREP=$ROOT/experiments/2026-12-01-quality-eval-prep
URL=${URL:-http://192.168.2.23:8000}
OUT=${OUT:-$X/results}
PY=$W/venv-ruler/bin/python
LB=$W/datasets/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1
RU=$W/datasets/ruler/db43f92ff634bbce1c33d1fb15858aec4bba509a/policy-65536-v1/pilot
EP=$W/datasets/evalplus/v0.1.10
SET=$PREP/ruler-corpus-2026-12-01
now() { date '+%Y-%m-%d %H:%M:%S %Z'; }

client() {
  case "$1" in
    tool-eval) echo "$W/tool-eval-bench/.venv/bin/tool-eval-bench run --base-url http://127.0.0.1:8902/v1 --model deepseek-v4.1-flash --hardmode --temperature 0 --seed 42 --parallel 1 --timeout 120 --max-turns 8 --no-live --json-file $OUT/tool-eval/tool-eval-bench.json --output-dir $OUT/tool-eval/reports" ;;
    longbench) echo "$PY $ANSWER/evaluate.py --url $URL --cache $LB --split pilot --private $OUT/longbench/private --out $OUT/longbench/longbench-v2.json" ;;
    ruler) echo "$PY $X/run_ruler_upto_524k.py --url $URL --cache $RU --split pilot --set-dir $SET --private $OUT/ruler/private --out $OUT/ruler/ruler.json" ;;
    evalplus) echo "$PY $ANSWER/generate_code.py --url $URL --cache $EP --concurrency 1 --private $OUT/humanevalplus/private --out $OUT/humanevalplus/generation.json" ;;
    *) echo "unknown phase $1" >&2; exit 2 ;;
  esac
}

max_ttft() {
  case "$1" in tool-eval|evalplus) echo "${MAX_TTFT:-15}" ;; *) echo 0 ;; esac
}

for phase in "$@"; do
  dir=$OUT/$phase; mkdir -p "$dir"
  gate=$(python3 "$X/gate.py" --url "$URL" --wait 300); rc=$?
  echo "{'at':'$(now)','phase':'$phase','gate':$gate}" >> "$OUT/chain.log"
  [ $rc -eq 0 ] || { echo "gate refused $phase (exit $rc): $gate" | tee -a "$OUT/chain.log"; exit $((10 + rc)); }
  curl -s --max-time 20 "$URL/metrics" -o "$dir/metrics-before.txt"
  start=$(now); start_u=$(date -u '+%Y-%m-%dT%H:%M:%SZ'); t0=$(date +%s)
  cd "$dir"
  python3 "$PREP/watch.py" --url "$URL" --waiting-polls 3 --max-ttft "$(max_ttft "$phase")" -- $(client "$phase") > "$dir/client.log" 2>&1; rc=$?
  end=$(now); end_u=$(date -u '+%Y-%m-%dT%H:%M:%SZ'); t1=$(date +%s)
  curl -s --max-time 20 "$URL/metrics" -o "$dir/metrics-after.txt"
  printf '{"phase":"%s","start":"%s","start_utc":"%s","end":"%s","end_utc":"%s","wall_seconds":%d,"exit":%d,"command":"%s"}\n' \
    "$phase" "$start" "$start_u" "$end" "$end_u" $((t1 - t0)) "$rc" "$(client "$phase")" >> "$OUT/phases.jsonl"
  echo "{'at':'$(now)','phase':'$phase','exit':$rc,'wall_s':$((t1 - t0))}" >> "$OUT/chain.log"
  [ $rc -eq 0 ] || { echo "phase $phase exited $rc" | tee -a "$OUT/chain.log"; exit "$rc"; }
  [ "$phase" = "${@: -1}" ] || sleep 60
done
echo "{'at':'$(now)','chain':'done'}" >> "$OUT/chain.log"
