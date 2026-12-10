#!/usr/bin/env bash
# The production run under one supervisor. The sampler (experiments/2026-12-01-quality-eval-1201/sample_metrics.py)
# must already be writing results/metrics.jsonl: the ten minutes before launch are its baseline, and with no
# request in them the pacing proxy and the slow-down rule start, one streaming probe goes through the proxy,
# and the segments follow, each under watch.py, until every question in scope has a receipt or a segment
# stops. Launch again after a pause: the finished questions are skipped and the ten minutes before the new
# launch are its baseline. Nothing here touches the serving configuration; the API is reached over HTTP only.
#
#   run_all.sh
#
# Environment: URL (the serving API), PY (Python 3.11 or newer), LIMIT (questions per segment, 21),
# CACHE (the frozen LongBench v2 cache directory), PROXY_LISTEN (127.0.0.1:8903).
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
X=$ROOT/experiments/2026-12-05-longbench-full
Q=$ROOT/experiments/2026-12-01-quality-eval-1201
P=$ROOT/experiments/2026-12-01-quality-eval-prep
URL=${URL:-http://192.168.2.23:8000}
PROXY_LISTEN=${PROXY_LISTEN:-127.0.0.1:8903}
PY=${PY:-python3}
LIMIT=${LIMIT:-21}
CACHE=${CACHE:-$ROOT/.work/quality-eval-prep/datasets/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1}
OUT=$X/results
mkdir -p "$OUT/probe"
log() { echo "{'at':'$(date '+%Y-%m-%d %H:%M:%S %Z')',$*}" | tee -a "$OUT/chain.log"; }

# 0. The inputs, checked before anything is sent.
[ -f "$OUT/metrics.jsonl" ] || { echo "the sampler is not writing $OUT/metrics.jsonl" >&2; exit 2; }
[ -f "$CACHE/upstream/pred.py" ] || { echo "no LongBench v2 cache at $CACHE (CACHE=...)" >&2; exit 2; }
"$PY" - "$X/selection-full.json" "$ROOT/.work/longbench-full/full-requests.jsonl" <<'EOF' || exit 2
import hashlib, json, sys
from pathlib import Path
record = json.loads(Path(sys.argv[1]).read_text())
path = Path(sys.argv[2])
assert path.stat().st_size == record['artifact']['bytes'], 'request file size differs from the record'
with path.open('rb') as stream:
    assert hashlib.file_digest(stream, 'sha256').hexdigest() == record['artifact']['sha256'], 'request file differs from the record'
print('request file matches the record: %d questions' % record['artifact']['rows'])
EOF

# 1. Baseline: the sampler's polls over the ten minutes before now (baseline.py, as on 12-01). Any request,
#    any queue or any failed poll in them stops the launch.
count=$(find "$OUT" -maxdepth 1 -name 'baseline*.json' | wc -l | tr -d ' ')
base=$OUT/baseline.json; [ "$count" -eq 0 ] || base=$OUT/baseline-$((count + 1)).json
"$PY" "$Q/baseline.py" --metrics "$OUT/metrics.jsonl" --from $(( $(date +%s) - 600 )) --seconds 600 --out "$base" > /dev/null
verdict=$("$PY" -c '
import json, sys
b = json.load(open(sys.argv[1]))
clean = b["requests_completed"] == 0 and b["peak_running"] == 0 and b["peak_waiting"] == 0 and b["poll_errors"] == 0 and b["polls"] >= 100
print("%s: %d polls over %.0f s, %d requests completed, peak running %s, waiting %s, %d poll errors" % (
    "clean" if clean else "NOT clean", b["polls"], b["seconds"], b["requests_completed"], b["peak_running"], b["peak_waiting"], b["poll_errors"]))
sys.exit(0 if clean else 1)' "$base")
log "'event':'baseline','file':'$(basename "$base")','verdict':\"$verdict\""
case "$verdict" in clean:*) ;; *) echo "ALERT baseline not idle: $verdict"; exit 3 ;; esac

# 2. The pacing proxy (inference POSTs at least 3.5 s apart at the API) and the slow-down rule.
"$PY" "$Q/pace_proxy.py" --listen "$PROXY_LISTEN" --upstream "${URL#http://}" --min-interval 3.5 \
  --interval-file "$OUT/pace.interval" --log "$OUT/proxy.jsonl" > "$OUT/proxy.stdout" 2>&1 &
PROXY=$!
"$PY" "$Q/traffic_watch.py" --metrics "$OUT/metrics.jsonl" --interval-file "$OUT/pace.interval" --log "$OUT/traffic.log" > "$OUT/traffic.stdout" 2>&1 &
TRAFFIC=$!
trap 'kill $TRAFFIC $PROXY 2>/dev/null' EXIT
for _ in $(seq 50); do curl -s -o /dev/null --max-time 2 "http://$PROXY_LISTEN/health" && break; sleep 0.2; done
log "'event':'proxy','listen':'$PROXY_LISTEN','min_interval_s':3.5"

# 3. One short streaming request through the proxy, once: the real server's stream, kept as it came.
if [ ! -f "$OUT/probe/stream-probe.txt" ]; then
  echo "probe_request_start=$(date '+%Y-%m-%d %H:%M:%S %Z')" >> "$OUT/probe/probe-times.txt"
  curl -s -N --max-time 120 "http://$PROXY_LISTEN/v1/chat/completions" -H 'Content-Type: application/json' \
    -d '{"model":"deepseek-v4.1-flash","messages":[{"role":"user","content":"Reply with the single word pong."}],"max_tokens":16,"stream":true,"stream_options":{"include_usage":true}}' \
    -o "$OUT/probe/stream-probe.txt" -w 'http=%{http_code} time_first_byte=%{time_starttransfer}s time_total=%{time_total}s\n' | tee -a "$OUT/probe/probe-times.txt"
  grep -q '^data: ' "$OUT/probe/stream-probe.txt" || { echo "ALERT the probe did not stream"; exit 4; }
fi

# 4. Segments until the set is done or one stops (run_full.py's exit codes; watch.py exits 2 on a breach).
rc=0
while :; do
  t0=$(date +%s)
  "$PY" "$P/watch.py" --url "$URL" --waiting-polls 3 --max-ttft 0 -- \
    "$PY" "$X/run_full.py" --url "http://$PROXY_LISTEN" --cache "$CACHE" --record "$X/selection-full.json" \
    --results "$OUT" --limit "$LIMIT" 2>&1 | tee -a "$OUT/driver.log"
  rc=${PIPESTATUS[0]}
  log "'event':'segment','exit':$rc,'wall_s':$(( $(date +%s) - t0 ))"
  [ $rc -eq 0 ] && continue
  break
done
if [ $rc -eq 10 ]; then
  curl -s --max-time 20 "$URL/metrics" -o "$OUT/metrics-final.txt"
  log "'event':'done'"
  echo "DONE every question in scope has a receipt"
  exit 0
fi
log "'event':'pause','last_exit':$rc"
echo "PAUSE the last segment exited $rc"
exit "$rc"
