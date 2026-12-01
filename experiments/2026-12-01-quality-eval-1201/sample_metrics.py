"""Poll a serving API's /metrics and append one JSON line per poll: the gauges and counters the production
run is judged on (README, "Watching production"). Read-only; sends nothing but GET /metrics.

  sample_metrics.py --url http://192.168.2.23:8000 --interval 5 --out results/metrics.jsonl [--duration 600]

Every line carries the counters as they are (cumulative); peaks and rates are differences between lines.
A poll that fails records the error in its line and keeps going, so a gap is visible rather than silent.
"""
import argparse
import datetime
import json
import re
import sys
import time
import urllib.request

WANTED = ('vllm:num_requests_running', 'vllm:num_requests_waiting', 'vllm:kv_cache_usage_perc',
          'vllm:num_preemptions_total', 'vllm:scheduler_local_prefill_backlog_tokens',
          'vllm:generation_tokens_total', 'vllm:prompt_tokens_total',
          'vllm:prompt_tokens_cached_total', 'vllm:time_to_first_token_seconds_sum',
          'vllm:time_to_first_token_seconds_count', 'vllm:request_queue_time_seconds_sum',
          'vllm:request_queue_time_seconds_count', 'vllm:request_prefill_time_seconds_sum',
          'vllm:request_prefill_time_seconds_count', 'vllm:e2e_request_latency_seconds_sum',
          'vllm:e2e_request_latency_seconds_count', 'vllm:request_prompt_tokens_sum',
          'vllm:request_prompt_tokens_count', 'vllm:request_generation_tokens_sum',
          'vllm:request_generation_tokens_count', 'vllm:spec_decode_num_drafts_total',
          'vllm:spec_decode_num_accepted_tokens_total', 'vllm:spec_decode_num_draft_tokens_total')


def counters(raw):
    """Name (plus finished_reason / status labels where they matter) -> value, summed over engine and model."""
    values = {}
    for line in raw.splitlines():
        if not line or line.startswith('#'):
            continue
        head, _, value = line.rpartition(' ')
        name = head.partition('{')[0]
        labels = dict(re.findall(r'(\w+)="([^"]*)"', head))
        try:
            value = float(value)
        except ValueError:
            continue
        if name == 'vllm:request_success_total':
            key = name + ':' + labels.get('finished_reason', '?')
        elif name == 'http_requests_total':
            key = name + ':' + labels.get('status', '?') + ':' + labels.get('handler', '?')
        elif name in WANTED:
            key = name
        else:
            continue
        values[key] = values.get(key, 0.) + value
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--url', required=True)
    parser.add_argument('--interval', type=float, default=5.)
    parser.add_argument('--duration', type=float, default=0., help='seconds, 0 for until stopped')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    url = args.url.rstrip('/') + '/metrics'
    started = time.monotonic()
    with open(args.out, 'a') as out:
        out.write(json.dumps({'event': 'start', 'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                              'url': url, 'interval': args.interval, 'duration': args.duration}) + '\n')
        out.flush()
        while not args.duration or time.monotonic() - started < args.duration:
            poll = time.monotonic()
            row = {'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'epoch': time.time()}
            try:
                with urllib.request.urlopen(url, timeout=10) as response:
                    row.update(counters(response.read().decode()))
            except Exception as error:
                row['error'] = '%s: %s' % (type(error).__name__, error)
            out.write(json.dumps(row) + '\n')
            out.flush()
            if row.get('error'):
                print('%s %s' % (row['at'], row['error']), file=sys.stderr, flush=True)
            time.sleep(max(0., args.interval - (time.monotonic() - poll)))
        out.write(json.dumps({'event': 'stop', 'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds')}) + '\n')


if __name__ == '__main__':
    main()
