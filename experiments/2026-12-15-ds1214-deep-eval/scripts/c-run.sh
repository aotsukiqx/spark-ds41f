#!/bin/bash
# Step C of the 1214 deep evaluation: twelve scenarios chosen by number, ten times each.
# The command line is chain.sh's tool-eval client line with --scenarios added; each trial goes through the
# same gate, watch.py (queue, preemption, TTFT 15 s) and raw /metrics before and after as a chain.sh phase.
#   chosen: the nine scenarios whose points differ between 1017 and 1214 run-1 (TC-13 TC-28 TC-50 TC-63
#   TC-74 TC-99 lower, TC-51 TC-72 TC-81 higher) and three controls that must be serial and lost no points
#   (TC-08 Conditional Branching, TC-53 Conditional Planning, TC-79 Dependency-Aware Event Planning).
set -u
R=$HOME/rt1215-eval/run-c
Q=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/quality-harness
X=$Q/experiments/2026-12-01-quality-eval-1201
W=$Q/.work/quality-eval-prep
PREP=$Q/experiments/2026-12-01-quality-eval-prep
OUT=$R/quality/results
URL=http://192.168.2.23:8000
TRIALS=${TRIALS:-10}
S="TC-13 TC-28 TC-50 TC-63 TC-74 TC-99 TC-51 TC-72 TC-81 TC-08 TC-53 TC-79"
mkdir -p "$OUT/tool-eval" "$OUT/probe"
now() { date '+%Y-%m-%d %H:%M:%S %Z'; }
client() {
  echo "$W/tool-eval-bench/.venv/bin/tool-eval-bench run --base-url http://127.0.0.1:8902/v1 --model deepseek-v4.1-flash --hardmode --temperature 0 --seed 42 --parallel 1 --timeout 120 --max-turns 8 --scenarios $S --no-live --json-file $OUT/tool-eval/trial-$1/tool-eval-bench.json --output-dir $OUT/tool-eval/trial-$1/reports"
}
if lsof -nP -iTCP:8902 -sTCP:LISTEN </dev/null 2>/dev/null | grep -q .; then
  echo "STOP: port 8902 is in use; nothing started"; exit 3
fi
{ echo "run-c started $(date -u +%FT%TZ)"; echo "scenarios: $S"; echo "trials: $TRIALS"; } | tee "$R/0-start.txt"
python3 $X/sample_metrics.py --url $URL --interval 5 --out $OUT/metrics.jsonl </dev/null > $OUT/sampler.log 2>&1 &
echo $! > $OUT/sampler.pid
python3 $X/pace_proxy.py --listen 127.0.0.1:8902 --upstream 192.168.2.23:8000 --min-interval 3.5 --interval-file $OUT/tool-eval/pace.interval --log $OUT/tool-eval/proxy.jsonl </dev/null > $OUT/proxy.log 2>&1 &
echo $! > $OUT/proxy.pid
python3 $X/traffic_watch.py --metrics $OUT/metrics.jsonl --interval-file $OUT/tool-eval/pace.interval --log $OUT/traffic.log </dev/null > $OUT/traffic-watch.log 2>&1 &
echo $! > $OUT/traffic-watch.pid
sleep 5
rc=0
for t in $(seq "$TRIALS"); do
  dir=$OUT/tool-eval/trial-$t; mkdir -p "$dir"
  gate=$(python3 "$X/gate.py" --url "$URL" --wait 300 </dev/null); rc=$?
  echo "{'at':'$(now)','trial':$t,'gate':$gate}" >> "$OUT/chain.log"
  [ $rc -eq 0 ] || { echo "gate refused trial $t (exit $rc)" | tee -a "$OUT/chain.log"; break; }
  curl -s --max-time 20 "$URL/metrics" -o "$dir/metrics-before.txt"
  start_u=$(date -u '+%Y-%m-%dT%H:%M:%SZ'); t0=$(date +%s)
  ( cd "$dir" && python3 "$PREP/watch.py" --url "$URL" --waiting-polls 3 --max-ttft 15 -- $(client "$t") > "$dir/client.log" 2>&1 ); rc=$?
  end_u=$(date -u '+%Y-%m-%dT%H:%M:%SZ'); t1=$(date +%s)
  curl -s --max-time 20 "$URL/metrics" -o "$dir/metrics-after.txt"
  printf '{"trial":%d,"start_utc":"%s","end_utc":"%s","wall_seconds":%d,"exit":%d}\n' \
    "$t" "$start_u" "$end_u" $((t1 - t0)) "$rc" >> "$OUT/phases.jsonl"
  echo "trial $t exit $rc wall $((t1 - t0)) s ($start_u to $end_u)"
  [ $rc -eq 0 ] || { echo "trial $t exited $rc: stopping"; break; }
done
kill $(cat $OUT/sampler.pid $OUT/proxy.pid $OUT/traffic-watch.pid) 2>/dev/null
echo "helpers stopped"
echo "run-c ended $(date -u +%FT%TZ)" | tee -a "$R/0-start.txt"
exit $rc
