"""One summary of the full-set run from the receipts on disk: results/summary.json and the README's tables.

  summarize_full.py [--results results] [--record selection-full.json]

The scope (selection-full.json), every receipt and attempt (requests.jsonl), the segment timeline
(phases.jsonl, events.jsonl), the scores by domain, difficulty, length and token range, the pilot's twelve
beside the 12-01 run's and upstream 1107's, the request count from three sides (the runner, the pacing
proxy, the API's own counters), the rate at the API (proxy.jsonl), and what the sampler saw (metrics.jsonl).
"""
import argparse
import datetime
import json
import re
import statistics
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PILOT_1201 = ROOT / 'experiments/2026-12-01-quality-eval-1201/results/longbench/longbench-v2.json'
UPSTREAM_1107 = ROOT / 'experiments/2026-10-26-spark-ds41f-candidate/1107/receipts/tp4-ring/evals/longbench-v2.json'
FINAL = ('complete', 'truncated', 'missing-final', 'incomplete', 'unparsed-final')
REASONS = ('stop', 'length', 'error', 'abort', 'repetition')
BINS = ((8192, 65536, '8K-64K'), (65536, 131072, '64K-128K'), (131072, 262144, '128K-256K'),
        (262144, 393216, '256K-384K'), (393216, 524288, '384K-512K'), (524288, 10 ** 9, '512K-651K'))
LENGTHS = ('short', 'medium', 'long')
SPLITS = (('pilot', 'pilot, the 12 of 12-01'), ('heldout', 'held-out, the frozen 45'), ('other', 'the other'))


def load(path):
    return json.loads(path.read_text()) if path.exists() else None


def lines(path):
    rows = []
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows


def epoch(stamp):
    return datetime.datetime.fromisoformat(stamp.replace('Z', '+00:00')).timestamp()


def sent(row):
    """When the proxy sent a forwarded request to the API: its line is stamped when the response ended."""
    return epoch(row['at']) - row['upstream_s']


def run_posts(proxy, segments):
    """The proxy's forwarded inference POSTs, split into those of the run (sent at or after the first segment
    began) and those before it (the probe through the proxy)."""
    start = segments[0]['epoch'] if segments else float('inf')
    return [row for row in proxy if sent(row) >= start], [row for row in proxy if sent(row) < start]


def final_metrics(path):
    """The API's own counters since its start, from the last raw /metrics."""
    if not path.exists():
        return None
    values = {}
    for line in path.read_text().splitlines():
        head, _, value = line.rpartition(' ')
        name = head.partition('{')[0]
        if name in ('vllm:request_success_total', 'vllm:num_preemptions_total', 'http_requests_total',
                    'vllm:prompt_tokens_total', 'vllm:generation_tokens_total'):
            labels = dict(re.findall(r'(\w+)="([^"]*)"', head))
            key = name + ':' + ':'.join(labels[k] for k in ('finished_reason', 'handler', 'method', 'status') if k in labels)
            values[key] = values.get(key, 0.) + float(value)
    return values


def quantiles(values, digits=2):
    """Min, mean and the p50, p90, p99 and max of a list (linear between neighbours), or None when empty."""
    values = sorted(value for value in values if value is not None)
    if not values:
        return None
    out = {'n': len(values), 'min': round(values[0], digits), 'mean': round(statistics.fmean(values), digits)}
    for q in (0.5, 0.9, 0.99):
        position = q * (len(values) - 1)
        low = int(position)
        high = min(low + 1, len(values) - 1)
        out['p%d' % int(q * 100)] = round(values[low] + (values[high] - values[low]) * (position - low), digits)
    out['max'] = round(values[-1], digits)
    return out


def token_bin(row):
    return next(label for low, high, label in BINS if low <= row['prompt_tokens_untemplated'] < high)


def buckets(rows, key, order=None):
    """n, right, accuracy and the answers that did not complete, per group."""
    groups = {}
    for row in rows:
        group = groups.setdefault(key(row), {'n': 0, 'correct': 0, 'not_complete': 0})
        group['n'] += 1
        group['correct'] += row['correct']
        group['not_complete'] += row['status'] != 'complete'
    names = sorted(groups, key=order) if order else sorted(groups)
    return {name: dict(groups[name], accuracy=round(groups[name]['correct'] / groups[name]['n'], 4)) for name in names}


def scores(rows):
    if not rows:
        return {'answered': 0}
    correct = sum(row['correct'] for row in rows)
    return {'answered': len(rows), 'correct': correct, 'accuracy': round(correct / len(rows), 4),
            'statuses': dict(Counter(row['status'] for row in rows)),
            'not_complete': [{'id': row['id'], 'domain': row['domain'], 'status': row['status'], 'attempt': row['attempt'],
                              'prompt_tokens': row['prompt_tokens_untemplated'],
                              'completion_tokens': (row.get('usage') or {}).get('completion_tokens')}
                             for row in rows if row['status'] != 'complete'],
            'by_domain': buckets(rows, lambda row: row['domain']),
            'by_difficulty': buckets(rows, lambda row: row['difficulty']),
            'by_length': buckets(rows, lambda row: row['benchmark_length'], LENGTHS.index),
            'by_token_bin': buckets(rows, token_bin, [label for _, _, label in BINS].index),
            'by_split': buckets(rows, lambda row: row['split'], [name for name, _ in SPLITS].index),
            'by_domain_and_difficulty': buckets(rows, lambda row: row['domain'] + ' / ' + row['difficulty'])}


def pilot(rows, meta):
    """The twelve pilot questions: what upstream 1107, the 12-01 run and this run answered."""
    earlier = {}
    for name, path in (('1107', UPSTREAM_1107), ('1201', PILOT_1201)):
        report = load(path)
        earlier[name] = {record['id']: record for record in report['phases'][-1]['records']} if report else {}
    earlier['this'] = {row['id']: row for row in rows}
    table, totals = [], {}
    for identity, question in meta.items():
        if question['split'] != 'pilot':
            continue
        row = {'id': identity, 'domain': question['domain'], 'difficulty': question['difficulty'],
               'prompt_tokens': question['prompt_tokens_untemplated']}
        for name, source in earlier.items():
            record = source.get(identity)
            row[name] = {'predicted': record['predicted'], 'status': record['status'], 'correct': record['correct']} if record else None
            total = totals.setdefault(name, [0, 0])
            if record:
                total[0] += record['correct']
                total[1] += 1
        row['expected'] = (earlier['1107'].get(identity) or earlier['1201'].get(identity) or earlier['this'][identity])['expected']
        table.append(row)
    same = sum(1 for row in table if row['this'] and row['1201'] and row['this']['predicted'] == row['1201']['predicted'])
    return {'per_question': table, 'correct': {name: '%d/%d' % (total[0], total[1]) for name, total in totals.items()},
            'same_answer_as_1201': same, 'compared': sum(1 for row in table if row['this'] and row['1201'])}


def timing(receipts, rows, segments, proxy):
    rows = [row for row in rows if row.get('usage') and row.get('ttft_s') is not None and row.get('server')]
    # The proxy's wait precedes its upstream request, so the client's first-token time carries it; paired by
    # order (one forwarded POST per attempt) and taken back out.
    forwarded = sorted((row for row in run_posts(proxy, segments)[0] if row['status'] == 200), key=sent)
    ordered = sorted(receipts, key=lambda row: row['started_epoch'])
    waited = {receipt['id']: row['waited_s'] for receipt, row in zip(ordered, forwarded)} if len(ordered) == len(forwarded) else {}
    if not rows:
        return {}
    completion = [row['usage']['completion_tokens'] for row in rows]
    own = [row for row in rows if row['server']['attribution'] == 'own']
    decode = [(row['usage']['completion_tokens'] - 1) / (row['seconds'] - row['ttft_s']) for row in rows
              if row['usage']['completion_tokens'] > 1 and row['seconds'] > row['ttft_s']]
    prefill = [row['usage']['prompt_tokens'] / row['server']['prefill_s'] for row in own if row['server'].get('prefill_s')]
    accepted = sum(segment['server']['deltas'].get('vllm:spec_decode_num_accepted_tokens_total', 0)
                   for segment in segments if 'server' in segment)
    drafts = sum(segment['server']['deltas'].get('vllm:spec_decode_num_drafts_total', 0) for segment in segments if 'server' in segment)
    labels = [label for _, _, label in BINS if any(token_bin(row) == label for row in rows)]

    def by_bin(pick, digits):
        return {label: quantiles([pick(row) for row in rows if token_bin(row) == label], digits) for label in labels}

    return {
        'requests': len(rows), 'seconds': quantiles([row['seconds'] for row in rows], 1),
        'ttft_client_s': quantiles([row['ttft_s'] for row in rows]), 'first_event_client_s': quantiles([row['first_event_s'] for row in rows]),
        'ttft_server_s': quantiles([row['server']['ttft_s'] for row in own if row['server'].get('ttft_s') is not None]),
        'completion_tokens': quantiles(completion, 0), 'completion_tokens_total': sum(completion),
        'prompt_tokens_total': sum(row['usage']['prompt_tokens'] for row in rows),
        'reasoning_tokens_total': sum((row['usage'].get('completion_tokens_details') or {}).get('reasoning_tokens') or 0 for row in rows),
        'decode_tok_s': quantiles(decode, 1), 'prefill_tok_s': quantiles(prefill, 0),
        'ttft_client_s_by_token_bin': by_bin(lambda row: row['ttft_s'], 1),
        'seconds_by_token_bin': by_bin(lambda row: row['seconds'], 1),
        'completion_tokens_by_token_bin': by_bin(lambda row: row['usage']['completion_tokens'], 0),
        'accepted_per_draft': accepted / drafts if drafts else None,
        'server_attribution': dict(Counter(row['server']['attribution'] for row in rows)),
        'template_tokens': dict(Counter(str(row['usage']['prompt_tokens'] - row['prompt_tokens_untemplated']) for row in rows)),
        'during': {'requests_with_another_running': sum(row['during']['max_running'] > 1 for row in rows),
                   'requests_with_a_queue': sum(row['during']['max_waiting'] > 0 for row in rows),
                   'polls': sum(row['during']['polls'] for row in rows), 'poll_errors': sum(row['during']['errors'] for row in rows)},
        'proxy_waited_s': quantiles(list(waited.values())) if waited else None,
        'ttft_client_less_proxy_wait_s': quantiles([row['ttft_s'] - waited[row['id']] for row in rows if row['id'] in waited])}


def accounting(receipts, segments, proxy, polls):
    """The same count from the runner, the proxy and the API, and the rate at the API."""
    forwards, probes = run_posts(proxy, segments)
    out = {'runner': {'attempts': len(receipts), 'finished': sum(row['status'] in FINAL for row in receipts),
                      'not_finished': dict(Counter(row['status'] for row in receipts if row['status'] not in FINAL))},
           'proxy': {'inference_posts': len(forwards), 'status': dict(Counter(str(row['status']) for row in forwards)),
                     'errors': sum(1 for row in forwards if row['error']),
                     'posts_before_the_run': [{'at': row['at'], 'status': row['status']} for row in probes]},
           'api_segments': {'requests': sum(segment.get('server', {}).get('requests', 0) for segment in segments),
                            'finished_reason': {reason: sum(segment.get('server', {}).get('finished_reason', {}).get(reason, 0)
                                                            for segment in segments) for reason in REASONS},
                            'segments_with_coverage': sum(1 for segment in segments if segment.get('server', {}).get('coverage_ok')),
                            'segments': len(segments)}}
    if segments and polls:
        before = [poll for poll in polls if poll['epoch'] < segments[0]['epoch']]
        after = [poll for poll in polls if poll['epoch'] <= segments[-1]['end_epoch']]
        if before and after:
            a, b = before[-1], after[-1]
            out['api_sampler'] = {
                'window': '%s to %s' % (a['at'], b['at']),
                'requests_completed': sum(b.get('vllm:request_success_total:' + reason, 0) - a.get('vllm:request_success_total:' + reason, 0)
                                          for reason in REASONS),
                'finished_reason': {reason: b.get('vllm:request_success_total:' + reason, 0) - a.get('vllm:request_success_total:' + reason, 0)
                                    for reason in REASONS},
                'inference_posts_by_status': {key.split(':')[1]: b[key] - a.get(key, 0) for key in b
                                              if key.startswith('http_requests_total:') and key.endswith(':/v1/chat/completions')
                                              and b[key] != a.get(key, 0)},
                'preemptions': b.get('vllm:num_preemptions_total', 0) - a.get('vllm:num_preemptions_total', 0)}
    if len(forwards) > 1:
        sent = sorted(epoch(row['at']) - row['upstream_s'] for row in forwards)
        span, gaps = sent[-1] - sent[0], [later - earlier for earlier, later in zip(sent, sent[1:])]
        out['rate'] = {'inference_posts': len(forwards), 'span_s': round(span, 1), 'requests_per_s': round((len(sent) - 1) / span, 4),
                       'requests_per_hour': round(3600 * (len(sent) - 1) / span, 1), 'min_gap_s': round(min(gaps), 3),
                       'gaps_under_3_5_s': sum(gap < 3.49 for gap in gaps), 'paced_posts': sum(row['waited_s'] > 0 for row in forwards),
                       'waited_s_total': round(sum(row['waited_s'] for row in forwards), 1),
                       'intervals_s': sorted({row['interval_s'] for row in forwards if row['interval_s'] is not None})}
    return out


def window(polls, start, end):
    """What the sampler saw between two epochs: the polls, the peaks, the counter differences."""
    inside = [poll for poll in polls if start <= poll['epoch'] <= end]
    if not inside:
        return {'polls': 0}
    before = [poll for poll in polls if poll['epoch'] < start and 'vllm:num_requests_running' in poll]
    a, b = (before[-1] if before else inside[0]), inside[-1]  # counted from the last poll before the window
    peak = lambda key: max([poll.get(key, 0) for poll in inside if key in poll] or [0])  # noqa: E731
    return {'window': '%s to %s' % (a['at'], b['at']), 'polls': len(inside),
            'poll_errors': sum(1 for poll in inside if poll.get('error')),
            'peak_running': peak('vllm:num_requests_running'), 'peak_waiting': peak('vllm:num_requests_waiting'),
            'polls_waiting_above_0': sum(poll.get('vllm:num_requests_waiting', 0) > 0 for poll in inside),
            'polls_running_above_1': sum(poll.get('vllm:num_requests_running', 0) > 1 for poll in inside),
            'preemptions': b.get('vllm:num_preemptions_total', 0) - a.get('vllm:num_preemptions_total', 0),
            'kv_peak': peak('vllm:kv_cache_usage_perc'),
            'finished_reason': {reason: b.get('vllm:request_success_total:' + reason, 0) - a.get('vllm:request_success_total:' + reason, 0)
                                for reason in REASONS}}


def timeline(segments, receipts, events):
    rows, paused = [], 0.
    for index, segment in enumerate(segments):
        done = [row for row in receipts if row['segment'] == segment['segment']]
        row = {'segment': segment['segment'], 'start': segment['start'], 'end': segment['end'],
               'wall_s': round(segment['end_epoch'] - segment['epoch']), 'requests': segment['requests'],
               'correct': segment['correct'], 'exit': segment['exit'], 'reason': segment.get('reason'),
               'mean_ttft_s': round(statistics.fmean([r['ttft_s'] for r in done if r.get('ttft_s') is not None]), 1) if any(r.get('ttft_s') is not None for r in done) else None}
        if index:
            gap = segment['epoch'] - segments[index - 1]['end_epoch']
            row['gap_before_s'] = round(gap)
            if gap > 120:
                paused += gap
                row['paused_before'] = [event['reason'] for event in events if event['segment'] == segment['segment']]
        rows.append(row)
    if segments:
        elapsed = segments[-1]['end_epoch'] - segments[0]['epoch']
        return {'segments': rows, 'elapsed_s': round(elapsed), 'segment_wall_s': round(sum(s['end_epoch'] - s['epoch'] for s in segments)),
                'paused_s': round(paused), 'active_s': round(elapsed - paused)}
    return {'segments': rows}


def table(headers, rows):
    cell = lambda value: '' if value is None else str(value)  # noqa: E731
    out = ['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join('---' for _ in headers) + ' |']
    out += ['| ' + ' | '.join(cell(value) for value in row) + ' |' for row in rows]
    return '\n'.join(out)


def clock(stamp):
    return datetime.datetime.fromisoformat(stamp).astimezone().strftime('%H:%M:%S')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--results', type=Path, default=HERE / 'results')
    parser.add_argument('--record', type=Path, default=HERE / 'selection-full.json')
    args = parser.parse_args()
    results = args.results
    record = json.loads(args.record.read_text())
    meta = {question['id']: question for question in record['questions']}
    receipts = lines(results / 'requests.jsonl')
    segments, events = lines(results / 'phases.jsonl'), lines(results / 'events.jsonl')
    proxy = [row for row in lines(results / 'proxy.jsonl') if row.get('inference')]
    polls = [row for row in lines(results / 'metrics.jsonl') if 'epoch' in row]
    final = {}
    for receipt in receipts:  # the latest finished attempt of a question is its answer
        if receipt['status'] in FINAL:
            final[receipt['id']] = receipt
    rows = list(final.values())
    out_of_scope = record['out_of_scope']
    summary = {
        'scope': {'dataset': record['counts']['dataset'], 'in_scope': record['counts']['in_scope'], 'out_of_scope': len(out_of_scope),
                  'out_of_scope_tokens': {'min': min(q['prompt_tokens_untemplated'] for q in out_of_scope),
                                          'max': max(q['prompt_tokens_untemplated'] for q in out_of_scope)} if out_of_scope else None,
                  'out_of_scope_by_length': dict(Counter(q['benchmark_length'] for q in out_of_scope)),
                  'rule': record['scope'], 'max_model_len': record['max_model_len'], 'max_tokens': record['protocol']['max_tokens'],
                  'template_tokens': record['template_tokens'], 'artifact': record['artifact']},
        'score': scores(rows), 'not_answered': [identity for identity in meta if identity not in final],
        'pilot': pilot(rows, meta), 'timing': timing(receipts, rows, segments, proxy),
        'accounting': accounting(receipts, segments, proxy, polls),
        'watch': window(polls, segments[0]['epoch'], segments[-1]['end_epoch']) if segments else {'polls': 0},
        'sampler': {'polls': len(polls), 'poll_errors': sum(1 for poll in polls if poll.get('error')),
                    'first': polls[0]['at'] if polls else None, 'last': polls[-1]['at'] if polls else None},
        'baselines': {path.name: load(path) for path in sorted(results.glob('baseline*.json'))},
        'traffic_rule': lines(results / 'traffic.log'), 'timeline': timeline(segments, receipts, events), 'events': events,
        'final_metrics': final_metrics(results / 'metrics-final.txt')}
    (results / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')

    score, accounting_, timing_ = summary['score'], summary['accounting'], summary['timing']
    print('== Score: %s of %s in scope answered' % (score['answered'], summary['scope']['in_scope']))
    if rows:
        print('right %d of %d (%.1f%%), statuses %s' % (score['correct'], score['answered'], 100 * score['accuracy'], score['statuses']))
        for name in ('by_domain', 'by_difficulty', 'by_length', 'by_token_bin', 'by_split'):
            print('--', name)
            print(table(['group', 'n', 'right', 'accuracy', 'not complete'],
                        [[key, value['n'], value['correct'], value['accuracy'], value['not_complete']] for key, value in score[name].items()]))
        print('-- not complete')
        print(table(['id', 'domain', 'status', 'attempt', 'prompt tokens', 'completion tokens'],
                    [[r['id'][:8], r['domain'], r['status'], r['attempt'], r['prompt_tokens'], r['completion_tokens']] for r in score['not_complete']]))
    print('-- pilot twelve')
    print(summary['pilot']['correct'], 'same answer as 12-01 on %s of %s compared' % (summary['pilot']['same_answer_as_1201'], summary['pilot']['compared']))
    print(table(['id', 'domain', 'difficulty', 'prompt tokens', 'expected', '1107', '12-01', 'this run'],
                [[r['id'][:8], r['domain'], r['difficulty'], r['prompt_tokens'], r['expected'],
                  '%s %s' % (r['1107']['predicted'], r['1107']['status']) if r['1107'] else None,
                  '%s %s' % (r['1201']['predicted'], r['1201']['status']) if r['1201'] else None,
                  '%s %s' % (r['this']['predicted'], r['this']['status']) if r['this'] else None] for r in summary['pilot']['per_question']]))
    print('== Timing')
    for key in ('requests', 'seconds', 'ttft_client_s', 'first_event_client_s', 'ttft_server_s', 'proxy_waited_s',
                'ttft_client_less_proxy_wait_s', 'completion_tokens', 'completion_tokens_total', 'prompt_tokens_total',
                'reasoning_tokens_total', 'decode_tok_s', 'prefill_tok_s', 'accepted_per_draft', 'server_attribution',
                'template_tokens', 'during'):
        print(key, json.dumps(timing_.get(key)))
    for key in ('ttft_client_s_by_token_bin', 'seconds_by_token_bin', 'completion_tokens_by_token_bin'):
        print(key, json.dumps(timing_.get(key)))
    print('== Accounting')
    print(json.dumps(accounting_, indent=1))
    print('final metrics since the API start', json.dumps(summary['final_metrics']))
    print('== Watch')
    print(json.dumps(summary['watch'], indent=1))
    print('sampler', json.dumps(summary['sampler']))
    print('== Baselines')
    print(json.dumps(summary['baselines'], indent=1))
    print('== Traffic rule')
    print(json.dumps(summary['traffic_rule'], indent=1))
    print('== Timeline', {k: v for k, v in summary['timeline'].items() if k != 'segments'})
    print(table(['#', 'start', 'end', 'wall s', 'gap before s', 'requests', 'right', 'mean TTFT s', 'exit', 'reason'],
                [[r['segment'], clock(r['start']), clock(r['end']), r['wall_s'], r.get('gap_before_s'), r['requests'], r['correct'],
                  r['mean_ttft_s'], r['exit'], (r['reason'] or '')[:80] + (' ...' if r['reason'] and len(r['reason']) > 80 else '')]
                 for r in summary['timeline']['segments']]))


if __name__ == '__main__':
    main()
