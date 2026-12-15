#!/bin/bash
# The two ledgers of one segment (A-Mac layout, as ruled): the engine's completed-request counters between the
# raw /metrics reads before and after the segment against the pacing proxy's inference POSTs, and the serving
# container's access log over the same window (client addresses). Reads only; one ssh to the head node.
#   a-ledger.sh <results dir> <phase dir> <start epoch> <end epoch> <label>
# <phase dir> holds metrics-before.txt and metrics-after.txt (chain.sh writes them); the proxy log is
# <results dir>/tool-eval/proxy.jsonl.
set -u
OUT=$1; DIR=$2; START=$3; END=$4; LABEL=$5
SINCE=$(date -u -r $((START - 5)) +%Y-%m-%dT%H:%M:%SZ)
UNTIL=$(date -u -r $((END + 5)) +%Y-%m-%dT%H:%M:%SZ)
echo "## $LABEL"
echo "window (Mac clock): $(date -r $START '+%Y-%m-%d %H:%M:%S %Z') to $(date -r $END '+%Y-%m-%d %H:%M:%S %Z'); access-log query (UTC, 5 s wider each side): $SINCE to $UNTIL"
python3 - "$OUT" "$DIR" "$START" "$END" "$LABEL" <<'PY'
import datetime, json, re, sys
out, d, start, end, label = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
def counters(path):
    values = {}
    for line in open(path):
        if line.startswith('vllm:request_success_total{'):
            reason = re.search(r'finished_reason="([^"]+)"', line).group(1)
            values[reason] = values.get(reason, 0.) + float(line.rsplit(' ', 1)[1])
        elif line.startswith('vllm:num_preemptions_total{'):
            values['preemptions'] = values.get('preemptions', 0.) + float(line.rsplit(' ', 1)[1])
    return values
before, after = counters(d + '/metrics-before.txt'), counters(d + '/metrics-after.txt')
delta = {k: after.get(k, 0.) - before.get(k, 0.) for k in sorted(set(before) | set(after))}
posts, statuses, other = 0, {}, 0
for line in open(out + '/tool-eval/proxy.jsonl'):
    try:
        row = json.loads(line)
    except ValueError:
        continue
    if 'method' not in row:
        continue
    received = datetime.datetime.fromisoformat(row['at']).timestamp() - row['total_s']
    if not start <= received <= end:
        continue
    if row['method'] == 'POST' and row['path'] == '/v1/chat/completions':
        posts += 1
        statuses[row['status']] = statuses.get(row['status'], 0) + 1
    else:
        other += 1
engine = delta.get('stop', 0.) + delta.get('length', 0.)
print('engine request_success_total delta: %s (stop+length = %d)' % (json.dumps(delta), engine))
print('proxy POST /v1/chat/completions in the window: %d (statuses %s); other forwarded requests in the window: %d' % (posts, statuses, other))
print('LEDGER-1 %s: engine stop+length %d, proxy POSTs %d, %s' % ('MATCH' if engine == posts else 'MISMATCH', engine, posts, label))
PY
ssh sparkeb1a 'bash -s' <<EOF
echo "access log: POST /v1/chat/completions lines in the window, then client address and status, then every other request line"
docker logs spark-ds41f --since "$SINCE" --until "$UNTIL" </dev/null 2>&1 | grep -c '"POST /v1/chat/completions' 
docker logs spark-ds41f --since "$SINCE" --until "$UNTIL" </dev/null 2>&1 | grep '"POST /v1/chat/completions' | sed -E 's/^.*INFO: +([0-9.]+):[0-9]+ - .*" ([0-9][0-9][0-9]) .*$/\1 \2/' | sort | uniq -c
docker logs spark-ds41f --since "$SINCE" --until "$UNTIL" </dev/null 2>&1 | grep -E '"(GET|POST|PUT|DELETE|HEAD) ' | grep -v '"POST /v1/chat/completions' | sed -E 's/^.*INFO: +([0-9.]+):[0-9]+ - "([A-Z]+) ([^ ]+) HTTP[^"]*" ([0-9][0-9][0-9]) .*$/\1 \2 \3 \4/' | sort | uniq -c
EOF
