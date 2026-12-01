"""Summarise a baseline window of the sampler's metrics.jsonl into one JSON file (Runbook B, "Before").

  baseline.py --metrics results/metrics.jsonl --from EPOCH --seconds 600 --out results/baseline.json

Counts the polls in the window, the peak running and waiting gauges, the preemption and error counters at
its end, the requests the API completed in it and the mean TTFT over those (null when there were none, an
idle production), and sets max_ttft to that mean plus 15 s, or 15 s when there is no mean (watch.py --max-ttft).
"""
import argparse
import json


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--metrics', required=True)
    parser.add_argument('--from', dest='start', type=float, required=True)
    parser.add_argument('--seconds', type=float, required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    rows = []
    with open(args.metrics) as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('event') or 'vllm:num_requests_running' not in row:
                continue
            if args.start <= row['epoch'] <= args.start + args.seconds:
                rows.append(row)
    first, last = rows[0], rows[-1]
    delta = lambda key: last.get(key, 0) - first.get(key, 0)  # noqa: E731
    done = sum(delta('vllm:request_success_total:' + reason) for reason in ('stop', 'length', 'error', 'abort', 'repetition'))
    count, total = delta('vllm:time_to_first_token_seconds_count'), delta('vllm:time_to_first_token_seconds_sum')
    mean = total / count if count else None
    summary = {
        'window_start': first['at'], 'window_end': last['at'], 'seconds': round(last['epoch'] - first['epoch'], 1),
        'polls': len(rows), 'poll_errors': sum(1 for r in rows if r.get('error')),
        'peak_running': max(r['vllm:num_requests_running'] for r in rows),
        'peak_waiting': max(r.get('vllm:num_requests_waiting', 0) for r in rows),
        'requests_completed': done, 'finished_reason': {reason: delta('vllm:request_success_total:' + reason)
                                                         for reason in ('stop', 'length', 'error', 'abort', 'repetition')},
        'ttft_count': count, 'ttft_mean_s': mean, 'ttft_sum_s': total,
        'preemptions_end': last.get('vllm:num_preemptions_total', 0),
        'kv_peak': max(r.get('vllm:kv_cache_usage_perc', 0) for r in rows),
    }
    summary['max_ttft'] = round((mean or 0) + 15, 1)
    with open(args.out, 'w') as handle:
        json.dump(summary, handle, indent=2)
        handle.write('\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
