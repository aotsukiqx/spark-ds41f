"""Slow the paced run when production is serving someone else; read-only apart from one small file.

Reads the sampler's metrics.jsonl (sample_metrics.py) as it grows. With the benchmark at concurrency 1,
`vllm:num_requests_running` above 1 means a request that is not ours is in flight (so does `num_requests_waiting`
above 0: a queue is forming). On the first such poll this writes --slow to --interval-file (pace_proxy.py
re-reads it per request: 10 s is 0.1 requests per second) and, after --clear-after seconds without one, writes
--default back. Every change is one line in --log with the poll that caused it. The other abort conditions
(preemptions, errors, a queue that persists) are watch.py's and gate.py's.

  traffic_watch.py --metrics results/metrics.jsonl --interval-file results/tool-eval/pace.interval --log results/traffic.log
"""
import argparse
import datetime
import json
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--metrics', required=True)
    parser.add_argument('--interval-file', required=True)
    parser.add_argument('--log', required=True)
    parser.add_argument('--default', type=float, default=3.5)
    parser.add_argument('--slow', type=float, default=10.)
    parser.add_argument('--clear-after', type=float, default=120.)
    parser.add_argument('--interval', type=float, default=5.)
    args = parser.parse_args()
    current, last_foreign, position = None, None, 0
    log = open(args.log, 'a')

    def set_interval(value, why):
        nonlocal current
        with open(args.interval_file, 'w') as handle:
            handle.write('%s\n' % value)
        current = value
        line = json.dumps({'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                           'interval_s': value, 'why': why})
        log.write(line + '\n')
        log.flush()
        print(line, flush=True)

    set_interval(args.default, 'start')
    while True:
        with open(args.metrics, 'rb') as handle:
            handle.seek(position)
            text = handle.read()
            position = handle.tell()
        for line in text.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('event') or 'vllm:num_requests_running' not in row:
                continue
            running, waiting = row['vllm:num_requests_running'], row.get('vllm:num_requests_waiting', 0)
            if running > 1 or waiting > 0:
                last_foreign = (row['epoch'], row['at'])
                if current != args.slow:
                    set_interval(args.slow, 'foreign request: running %s waiting %s at %s' % (running, waiting, row['at']))
            elif current == args.slow and last_foreign and row['epoch'] - last_foreign[0] >= args.clear_after:
                set_interval(args.default, 'no foreign request for %d s (last at %s)' % (args.clear_after, last_foreign[1]))
        time.sleep(args.interval)


if __name__ == '__main__':
    main()
