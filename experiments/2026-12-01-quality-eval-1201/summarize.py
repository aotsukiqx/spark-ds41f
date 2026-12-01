"""One summary of the production run, from the receipts on disk: results/summary.json and markdown tables.

  summarize.py [--results results]

Per phase: times and exit status (phases.jsonl), the score, what /metrics saw while it ran (metrics.jsonl
between its start and end, and the before/after raw snapshots' histograms for TTFT quantiles), and for
tool-eval-bench the proxy's request count and rate (proxy.jsonl). Upstream 1107's tp4-ring numbers are read
from its receipts for the side-by-side; this site has no earlier run of its own.
"""
import argparse
import datetime
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECORDED = ROOT / 'experiments/2026-10-26-spark-ds41f-candidate/1107/receipts/tp4-ring/evals'
REASONS = ('stop', 'length', 'error', 'abort', 'repetition')


def load(path):
    return json.loads(path.read_text()) if path.exists() else None


def lines(path):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def phase_times(results):
    return {row['phase']: row for row in lines(results / 'phases.jsonl')}


def epoch(iso):
    """phases.jsonl carries UTC ISO stamps ('2026-12-01T11:41:01Z'); the proxy and sampler carry local ISO with offset."""
    return datetime.datetime.fromisoformat(iso.replace('Z', '+00:00')).timestamp()


def window(results, phase):
    """Sampler rows between the phase's start and end, plus the row just before (for deltas)."""
    rows = [r for r in lines(results / 'metrics.jsonl') if 'epoch' in r]
    start, end = epoch(phase['start_utc']), epoch(phase['end_utc'])
    inside = [r for r in rows if start <= r['epoch'] <= end]
    before = [r for r in rows if r['epoch'] < start]
    return (before[-1] if before else (inside[0] if inside else None)), inside


def metrics_summary(results, phase):
    first, rows = window(results, phase)
    if not rows:
        return {'polls': 0}
    last = rows[-1]
    delta = lambda key: last.get(key, 0) - first.get(key, 0)  # noqa: E731
    http = {}
    for key in last:
        if key.startswith('http_requests_total:'):
            status = key.split(':')[1]
            http[status] = http.get(status, 0) + delta(key)
    return {
        'polls': len(rows), 'poll_errors': sum(1 for r in rows if r.get('error')),
        'peak_running': max(r['vllm:num_requests_running'] for r in rows),
        'peak_waiting': max(r.get('vllm:num_requests_waiting', 0) for r in rows),
        'polls_waiting_above_0': sum(1 for r in rows if r.get('vllm:num_requests_waiting', 0) > 0),
        'polls_running_above_1': sum(1 for r in rows if r['vllm:num_requests_running'] > 1),
        'kv_peak': max(r.get('vllm:kv_cache_usage_perc', 0) for r in rows),
        'preemptions': delta('vllm:num_preemptions_total'),
        'finished_reason': {reason: delta('vllm:request_success_total:' + reason) for reason in REASONS},
        'http_requests_by_status': http,
        'prompt_tokens': delta('vllm:prompt_tokens_total'), 'prompt_tokens_cached': delta('vllm:prompt_tokens_cached_total'),
        'generation_tokens': delta('vllm:generation_tokens_total'),
        'ttft_mean_s': (delta('vllm:time_to_first_token_seconds_sum') / delta('vllm:time_to_first_token_seconds_count')
                        if delta('vllm:time_to_first_token_seconds_count') else None),
        'queue_mean_s': (delta('vllm:request_queue_time_seconds_sum') / delta('vllm:request_queue_time_seconds_count')
                         if delta('vllm:request_queue_time_seconds_count') else None),
        'accepted_per_draft': (delta('vllm:spec_decode_num_accepted_tokens_total') / delta('vllm:spec_decode_num_drafts_total')
                               if delta('vllm:spec_decode_num_drafts_total') else None),
    }


def histogram(path, name):
    buckets = {}
    if not path.exists():
        return buckets
    for line in path.read_text().splitlines():
        if line.startswith(name + '_bucket{'):
            le = re.search(r'le="([^"]+)"', line).group(1)
            buckets[le] = buckets.get(le, 0.) + float(line.rpartition(' ')[2])
    return buckets


def bucket_quantile(counts, total, q):
    """Linear interpolation inside the cumulative bucket that holds q·total (Prometheus' histogram_quantile)."""
    target, previous_count, previous_le = q * total, 0., 0.
    for le in sorted(counts, key=float):
        if counts[le] >= target:
            if le == float('inf') or counts[le] <= previous_count:
                return None if le == float('inf') else le
            return round(previous_le + (le - previous_le) * (target - previous_count) / (counts[le] - previous_count), 3)
        previous_count, previous_le = counts[le], le
    return None


def quantiles(results, phase, names):
    """Quantiles of the phase's own requests, from the raw /metrics snapshots chain.sh took around it."""
    folder = results / phase
    before, after = folder / 'metrics-before.txt', folder / 'metrics-after.txt'
    result = {}
    for name in names:
        a, b = histogram(before, name), histogram(after, name)
        counts = {float(le): b[le] - a.get(le, 0) for le in b}
        total = counts.get(float('inf'), 0)
        if total > 0:
            result[name] = {'count': total, **{'p%d' % int(q * 100): bucket_quantile(counts, total, q) for q in (0.5, 0.9, 0.99)}}
    return result


def tool_eval(results, phase):
    report = load(results / 'tool-eval' / 'tool-eval-bench.json')
    if not report:
        return {'status': 'no JSON'}
    scores = report['scores']
    out = {'final_score': scores['final_score'], 'total_points': scores['total_points'],
                                     'max_points': scores['max_points'], 'rating': scores.get('rating'),
                                     'safety_warnings': scores.get('safety_warnings'), 'metadata': {
                                         k: report['metadata'].get(k) for k in (
                                             'tool_version', 'backend', 'engine_name', 'engine_version', 'server_model_id',
                                         'max_model_len', 'max_tokens', 'parallel', 'thinking_enabled', 'temperature', 'seed',
                                         'max_turns', 'timeout_seconds', 'scenario_selector')},
                                     'median_turn_ms': scores.get('median_turn_ms'), 'turns': sum(
                                         r['turn_count'] for r in scores['scenario_results']),
                                     'total_tokens': scores.get('total_tokens')}
    for label, low, high in (('standard', 1, 69), ('hard', 70, 10 ** 6)):
        rows = [r for r in scores['scenario_results'] if low <= int(r['scenario_id'].split('-')[1]) <= high]
        out[label] = {'scenarios': len(rows), 'points': sum(r['points'] for r in rows),
                      'pass': sum(r['status'] == 'pass' for r in rows), 'partial': sum(r['status'] == 'partial' for r in rows),
                      'fail': sum(r['status'] == 'fail' for r in rows), 'error': sum(r['status'] == 'error' for r in rows),
                      'not_pass': [r['scenario_id'] + ':' + r['status'] for r in rows if r['status'] != 'pass']}
    proxy = [r for r in lines(results / 'tool-eval' / 'proxy.jsonl') if r.get('inference')]
    posts = [r for r in proxy if r['path'] == '/v1/chat/completions' and epoch(r['at']) >= epoch(phase['start_utc'])]
    if len(posts) > 1:
        # The proxy stamps a request when its response ends; the serving API saw it from that minus the upstream time.
        sent = [epoch(r['at']) - r['upstream_s'] for r in posts]
        span = sent[-1] - sent[0]
        out['proxy'] = {'inference_posts': len(posts), 'status': {s: sum(r['status'] == s for r in posts) for s in {r['status'] for r in posts}},
                        'span_s': round(span, 1), 'requests_per_s': round((len(posts) - 1) / span, 3) if span else None,
                        'min_gap_at_api_s': round(min(b - a for a, b in zip(sent, sent[1:])), 3),
                        'paced': sum(r['waited_s'] > 0 for r in posts), 'waited_s_total': round(sum(r['waited_s'] for r in posts), 1),
                        'upstream_s': {'min': min(r['upstream_s'] for r in posts), 'median': statistics.median(r['upstream_s'] for r in posts),
                                       'max': max(r['upstream_s'] for r in posts)},
                        'intervals_s': sorted({r['interval_s'] for r in posts if r['interval_s'] is not None}),
                        'errors': [r for r in posts if r['error']]}
    return out


def longbench(results):
    report = load(results / 'longbench' / 'longbench-v2.json')
    if not report:
        return {'status': 'no JSON'}
    current = report['phases'][-1]
    rows = current['records']
    return {'complete': report.get('complete'), 'correct': current.get('correct'), 'total': current.get('total'),
            'accuracy': current.get('accuracy'), 'wall_seconds': round(current.get('wall_seconds', 0)),
            'median_request_seconds': round(current.get('median_request_seconds', 0), 1),
            'statuses': {s: sum(r['status'] == s for r in rows) for s in sorted({r['status'] for r in rows})},
            'prompt_tokens': sum(r['usage']['prompt_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
            'completion_tokens': sum(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
            'median_completion_tokens': statistics.median(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
            'max_completion_tokens': max(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
            'server_metrics': 'present' if current.get('server_metrics') else 'missing',
            'records': [{'id': r['id'], 'domain': r['domain'], 'difficulty': r['difficulty'], 'correct': r['correct'],
                         'status': r['status'], 'seconds': round(r['seconds'], 1),
                         'prompt_tokens': r['usage']['prompt_tokens'] if 'usage' in r else None,
                         'completion_tokens': r['usage']['completion_tokens'] if 'usage' in r else None,
                         'expected': r['expected'], 'predicted': r['predicted']} for r in rows]}


def ruler(results):
    report = load(results / 'ruler' / 'ruler.json')
    if not report:
        return {'status': 'no JSON'}
    rows = report['records']
    tiers = {}
    for r in rows:
        tier = tiers.setdefault(r['generator_length'], {'cases': 0, 'correct': 0, 'score': 0.})
        tier['cases'] += 1
        tier['correct'] += r['correct']
        tier['score'] += r['score']
    tasks = {}
    for r in rows:
        task = tasks.setdefault(r['task'], {'cases': 0, 'correct': 0, 'score': 0.})
        task['cases'] += 1
        task['correct'] += r['correct']
        task['score'] += r['score']
    return {'complete': report.get('complete'), 'correct': report.get('correct'), 'total': len(rows),
            'mean_official_score': report.get('mean_official_score'), 'wall_seconds': round(report.get('wall_seconds', 0)),
            'tiers_run': report.get('tiers_run'), 'skipped': len(report.get('skipped_out_of_context', [])),
            'statuses': {s: sum(r['status'] == s for r in rows) for s in sorted({r['status'] for r in rows})},
            'by_tier': {str(k): dict(v, score=round(v['score'] / v['cases'], 1)) for k, v in sorted(tiers.items())},
            'by_task': {k: dict(v, score=round(v['score'] / v['cases'], 1)) for k, v in sorted(tasks.items())},
            'prompt_tokens': sum(r['usage']['prompt_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
            'completion_tokens': sum(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
            'median_completion_tokens': statistics.median(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
            'max_completion_tokens': max(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
            'median_request_seconds': round(statistics.median(r['seconds'] for r in rows), 1),
            'server_metrics': 'present' if report.get('server_metrics') else 'missing',
            'records': [{'id': r['id'], 'score': r['score'], 'status': r['status'], 'seconds': round(r['seconds'], 1),
                         'prompt_tokens': r['usage']['prompt_tokens'] if 'usage' in r else None,
                         'completion_tokens': r['usage']['completion_tokens'] if 'usage' in r else None} for r in rows]}


def evalplus(results):
    generation = load(results / 'humanevalplus' / 'generation.json')
    if not generation:
        return {'status': 'no JSON'}
    rows = generation['records']
    out = {'complete': generation.get('complete'), 'total': len(rows), 'concurrency': generation.get('concurrency'),
           'wall_seconds': round(generation.get('wall_seconds', 0)),
           'statuses': {s: sum(r['status'] == s for r in rows) for s in sorted({r['status'] for r in rows})},
           'completion_tokens': sum(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
           'median_completion_tokens': statistics.median(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
           'max_completion_tokens': max(r['usage']['completion_tokens'] for r in rows) if all('usage' in r for r in rows) else None,
           'median_request_seconds': round(statistics.median(r['seconds'] for r in rows), 1),
           'server_metrics': 'present' if generation.get('server_metrics') else 'missing'}
    grade = load(results / 'humanevalplus' / 'humanevalplus-grade.json')
    if grade:
        out['grade'] = {'complete': grade.get('complete'), 'total': len(grade['records']),
                        'base_passed': sum(r.get('base', {}).get('passed', False) for r in grade['records']),
                        'plus_passed': sum(r.get('plus', {}).get('passed', False) for r in grade['records']),
                        'correct': sum(r.get('correct', False) for r in grade['records']),
                        'statuses': {s: sum(r['status'] == s for r in grade['records']) for s in sorted({r['status'] for r in grade['records']})},
                        'failed': [r['id'] for r in grade['records'] if not r.get('correct')]}
    return out


def upstream_1107():
    out = {}
    tool = load(RECORDED / 'tool-eval-bench.json')
    if tool:
        s = tool['scores']
        out['tool-eval'] = {'final_score': s['final_score'], 'total_points': s['total_points'], 'max_points': s['max_points']}
        for label, low, high in (('standard', 1, 69), ('hard', 70, 10 ** 6)):
            rows = [r for r in s['scenario_results'] if low <= int(r['scenario_id'].split('-')[1]) <= high]
            out['tool-eval'][label] = {'scenarios': len(rows), 'points': sum(r['points'] for r in rows),
                                       'pass': sum(r['status'] == 'pass' for r in rows), 'partial': sum(r['status'] == 'partial' for r in rows),
                                       'fail': sum(r['status'] == 'fail' for r in rows)}
    lb = load(RECORDED / 'longbench-v2.json')
    if lb:
        out['longbench'] = {'correct': lb['phases'][-1]['correct'], 'total': lb['phases'][-1]['total'],
                            'wall_seconds': round(lb['phases'][-1]['wall_seconds'])}
    ru = load(RECORDED / 'ruler.json')
    if ru:
        out['ruler'] = {'correct': ru['correct'], 'total': len(ru['records']), 'mean_official_score': ru['mean_official_score'],
                        'wall_seconds': round(ru['wall_seconds']), 'stage': ru['stage']}
    gr = load(RECORDED / 'humanevalplus-grade.json')
    if gr:
        out['evalplus'] = {'base_passed': sum(r['base']['passed'] for r in gr['records']),
                           'plus_passed': sum(r['plus']['passed'] for r in gr['records']), 'total': len(gr['records'])}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--results', type=Path, default=Path(__file__).resolve().parent / 'results')
    args = parser.parse_args()
    results = args.results
    times = phase_times(results)
    summary = {'upstream_1107_tp4_ring': upstream_1107(), 'baseline': load(results / 'baseline.json'),
               'traffic': lines(results / 'traffic.log'), 'phases': {}}
    for phase in ('tool-eval', 'longbench', 'ruler', 'evalplus'):
        if phase not in times:
            continue
        entry = dict(times[phase])
        entry['metrics'] = metrics_summary(results, times[phase])
        entry['quantiles'] = quantiles(results, phase, (
            'vllm:time_to_first_token_seconds', 'vllm:inter_token_latency_seconds', 'vllm:request_prefill_time_seconds',
            'vllm:e2e_request_latency_seconds', 'vllm:request_prompt_tokens', 'vllm:request_generation_tokens'))
        entry['score'] = {'tool-eval': tool_eval, 'longbench': longbench, 'ruler': ruler, 'evalplus': evalplus}[phase](
            results, times[phase]) if phase == 'tool-eval' else {'longbench': longbench, 'ruler': ruler, 'evalplus': evalplus}[phase](results)
        summary['phases'][phase] = entry
    (results / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: v for k, v in summary.items() if k != 'phases'}, indent=1))
    for phase, entry in summary['phases'].items():
        print('==', phase, entry['start'], '->', entry['end'], 'exit', entry['exit'])
        print(json.dumps(entry['metrics']))
        print(json.dumps(entry['score'])[:1500])


if __name__ == '__main__':
    main()
