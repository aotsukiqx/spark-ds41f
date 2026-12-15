#!/bin/bash
# The two ledgers of the LongBench v2 run (layout D-a): the engine's completed-request counters from the raw
# /metrics read before the first segment to the one after the last (run_full.py writes both) against the pacing
# proxy's inference POSTs in the same window, and the serving container's access log from the proxy's start to
# the end of the last segment (so the one probe before the first segment is counted too). Reads only; one ssh
# to the head node (skipped when NO_SSH is set).
#   d-ledger.sh <results dir of the run> <label>
set -u
RES=$1; LABEL=$2
python3 - "$RES" "$LABEL" <<'PY'
import datetime, json, re, sys
res, label = sys.argv[1], sys.argv[2]
phases = [json.loads(line) for line in open(res + '/phases.jsonl') if line.strip()]
first, last = phases[0], phases[-1]
start, end = first['epoch'], last['end_epoch']
def counters(path):
    values = {}
    for line in open(path):
        if line.startswith('vllm:request_success_total{'):
            reason = re.search(r'finished_reason="([^"]+)"', line).group(1)
            values[reason] = values.get(reason, 0.) + float(line.rsplit(' ', 1)[1])
        elif line.startswith('vllm:num_preemptions_total{'):
            values['preemptions'] = values.get('preemptions', 0.) + float(line.rsplit(' ', 1)[1])
    return values
before_file = res + '/segments/seg-%02d-metrics-before.txt' % first['segment']
after_file = res + '/segments/seg-%02d-metrics-after.txt' % last['segment']
before, after = counters(before_file), counters(after_file)
delta = {k: after.get(k, 0.) - before.get(k, 0.) for k in sorted(set(before) | set(after))}
posts, probe, statuses = 0, 0, {}
for line in open(res + '/proxy.jsonl'):
    try:
        row = json.loads(line)
    except ValueError:
        continue
    if 'method' not in row:
        continue
    received = datetime.datetime.fromisoformat(row['at']).timestamp() - row['total_s']
    if row['method'] == 'POST' and row['path'] == '/v1/chat/completions':
        statuses[row['status']] = statuses.get(row['status'], 0) + 1
        if received < start:
            probe += 1
        elif received <= end:
            posts += 1
engine = delta.get('stop', 0.) + delta.get('length', 0.) + delta.get('repetition', 0.)
print('## %s' % label)
print('window: segment %d start %s to segment %d end %s; %d segments, %d attempts, %d finished receipts' % (
    first['segment'], first['start_utc'], last['segment'], last['end_utc'], len(phases),
    sum(p['requests'] for p in phases), sum(1 for _ in open(res + '/requests.jsonl'))))
print('engine request_success_total delta (segments/seg-%02d-metrics-before.txt to seg-%02d-metrics-after.txt): %s (stop+length+repetition = %d)' % (
    first['segment'], last['segment'], json.dumps(delta), engine))
print('proxy POST /v1/chat/completions in the window: %d (statuses %s); the probe before the window: %d; proxy POSTs in all: %d' % (
    posts, statuses, probe, posts + probe))
print('LEDGER-1 %s: engine %d, proxy POSTs in the window %d, %s' % ('MATCH' if engine == posts else 'MISMATCH', engine, posts, label))
PY
read -r SINCE UNTIL < <(python3 - "$RES" <<'PY'
import datetime, json, re, sys
res = sys.argv[1]
phases = [json.loads(line) for line in open(res + '/phases.jsonl') if line.strip()]
stamp = None
for line in open(res + '/chain.log'):
    found = re.search(r"'at':'([^']+)'", line)
    if "'event':'proxy'" in line and found:
        stamp = datetime.datetime.strptime(found.group(1)[:19], '%Y-%m-%d %H:%M:%S').astimezone()
        break
if stamp is None:
    stamp = datetime.datetime.fromtimestamp(phases[0]['epoch'])
utc = datetime.timezone.utc
print(stamp.astimezone(utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
      datetime.datetime.fromtimestamp(phases[-1]['end_epoch'] + 5, utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
PY
)
echo "access-log query (UTC): $SINCE to $UNTIL (the proxy's start to 5 s after the last segment)"
[ -n "${NO_SSH:-}" ] && exit 0
ssh sparkeb1a 'bash -s' <<EOF
echo "access log: POST /v1/chat/completions lines in the window, then client address and status, then every other request line"
docker logs spark-ds41f --since "$SINCE" --until "$UNTIL" </dev/null 2>&1 | grep -c '"POST /v1/chat/completions'
docker logs spark-ds41f --since "$SINCE" --until "$UNTIL" </dev/null 2>&1 | grep '"POST /v1/chat/completions' | sed -E 's/^.*INFO: +([0-9.]+):[0-9]+ - .*" ([0-9][0-9][0-9]) .*$/\1 \2/' | sort | uniq -c
docker logs spark-ds41f --since "$SINCE" --until "$UNTIL" </dev/null 2>&1 | grep -E '"(GET|POST|PUT|DELETE|HEAD) ' | grep -v '"POST /v1/chat/completions' | sed -E 's/^.*INFO: +([0-9.]+):[0-9]+ - "([A-Z]+) ([^ ]+) HTTP[^"]*" ([0-9][0-9][0-9]) .*$/\1 \2 \3 \4/' | sort | uniq -c
EOF
