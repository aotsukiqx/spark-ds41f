#!/usr/bin/env bash
# Wait for the baseline window to end, write results/baseline.json (baseline.py), then run chain.sh on the
# phases given, with watch.py's TTFT limit for the short-prompt phases set from the baseline (mean + 15 s).
#
#   BASELINE=600 launch_chain.sh tool-eval longbench ruler
#
# The sampler (sample_metrics.py) must already be writing results/metrics.jsonl; the window starts at its
# first poll. Nothing is sent to the serving API during the baseline.
set -u
X=$(cd "$(dirname "$0")" && pwd)
OUT=$X/results
BASELINE=${BASELINE:-600}
first=$(grep -v '"event"' "$OUT/metrics.jsonl" | head -1 | jq -r .epoch)
[ -n "$first" ] || { echo "no poll in $OUT/metrics.jsonl yet" >&2; exit 2; }
wait=$(python3 -c "import time; print(max(0., $first + $BASELINE - time.time()))")
echo "$(date '+%Y-%m-%d %H:%M:%S %Z') baseline ends in ${wait}s" | tee -a "$OUT/chain.log"
sleep "$wait"
python3 "$X/baseline.py" --metrics "$OUT/metrics.jsonl" --from "$first" --seconds "$BASELINE" --out "$OUT/baseline.json"
export MAX_TTFT=$(jq -r .max_ttft "$OUT/baseline.json")
exec bash "$X/chain.sh" "$@"
