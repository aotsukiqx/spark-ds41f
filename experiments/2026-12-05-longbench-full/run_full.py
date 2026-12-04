"""One segment of the full LongBench v2 run against production, one request at a time.

  run_full.py --url http://127.0.0.1:8903 --cache CACHE --record selection-full.json --results results --limit 21

--url is the pacing proxy (experiments/2026-12-01-quality-eval-1201/pace_proxy.py) in front of the serving
API, so inference POSTs reach the API at least 3.5 s apart whatever this client does. A segment takes the
next --limit questions of the record that have no finished receipt, sends them one at a time and appends
one line to results/requests.jsonl the moment each ends, so a stop loses at most the request in flight
and a resume continues with the rest. An attempt that did not end in an answer (interrupted,
request-error) is no receipt for the question: a later segment asks it again as a new attempt, and both
lines stay.

The request is the committed client's (experiments/2026-11-05-answer-quality/evaluate.py): T 0, seed 0,
thinking on, reasoning_effort high, 65,536 max tokens, 1,800 s timeout, a fresh cache_salt per request
(cold prefix cache), plus stream=True with usage so the first token's time is on this client's clock; the
graded text is the same final content, and the grade is the same: the pinned official extractor, the same
statuses. Each receipt also carries what /metrics did around its request. The counters are read just
before the request is sent and just after the API has accounted it: their difference is that request's
own server timing while exactly one request completed in between (server.attribution "own"), and a poll
every --poll-interval seconds while it was in flight says whether any other request was running or
waiting (during).

Exit 0    segment finished, questions remain
      10  segment finished, nothing remains
       3  paused: a request other than this run's was seen at the API, the API stayed busy, or between two
          segments its counters moved or its process restarted. results/events.jsonl says which. Nothing
          more is sent until someone resumes (run again: the finished questions are skipped).
       4  a request failed (HTTP error, timeout, broken stream): a serving fault, not a score
       5  stopped by SIGINT or SIGTERM with a request in flight (watch.py)

Whatever the exit, one line goes to results/phases.jsonl with the segment's times, requests and counters.
"""
import argparse
import datetime
import hashlib
import http.client
import json
import os
import signal
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/2026-11-05-answer-quality'))
sys.path.insert(0, str(ROOT / 'experiments/2026-12-01-quality-eval-1201'))
from prepare import LOCK, digest, grader  # noqa: E402
from sample_metrics import counters  # noqa: E402

SUCCESS = 'vllm:request_success_total'
REASONS = ('stop', 'length', 'error', 'abort', 'repetition')
GAUGES = ('vllm:num_requests_running', 'vllm:num_requests_waiting', 'vllm:kv_cache_usage_perc',
          'vllm:scheduler_local_prefill_backlog_tokens')
EXTRA = ('vllm:request_decode_time_seconds', 'vllm:request_inference_time_seconds')
TIMING = (('vllm:time_to_first_token_seconds', 'ttft_s'), ('vllm:request_queue_time_seconds', 'queue_s'),
          ('vllm:request_prefill_time_seconds', 'prefill_s'), ('vllm:request_decode_time_seconds', 'decode_s'),
          ('vllm:request_inference_time_seconds', 'inference_s'), ('vllm:e2e_request_latency_seconds', 'e2e_s'))
TOKENS = (('vllm:request_prompt_tokens', 'prompt_tokens'), ('vllm:request_generation_tokens', 'generation_tokens'))
FINAL = ('complete', 'truncated', 'missing-final', 'incomplete', 'unparsed-final')
EXIT_DONE, EXIT_PAUSED, EXIT_REQUEST_ERROR, EXIT_INTERRUPTED = 10, 3, 4, 5


class Interrupted(Exception):
    pass


def raise_interrupted(signum, _frame):
    raise Interrupted('signal %d' % signum)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='milliseconds')


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def append(path, row):
    """One JSON line, on disk before returning."""
    with path.open('a') as handle:
        handle.write(json.dumps(row) + '\n')
        handle.flush()
        os.fsync(handle.fileno())


def lines(path):
    """The JSON lines of a file; a line cut by a kill stays unreadable and visible rather than fatal."""
    rows = []
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows


def read(url):
    """The raw /metrics text and its counters: sample_metrics.py's keys (the sampler's own), the decode and
    inference sums, and the API process's start marker (the oldest request counter's *_created stamp)."""
    with urllib.request.urlopen(url.rstrip('/') + '/metrics', timeout=10) as response:
        raw = response.read()
    text = raw.decode()
    values = counters(text)
    created = []
    for line in text.splitlines():
        if line.startswith('vllm:request_success_created{'):
            created.append(float(line.rpartition(' ')[2]))
            continue
        name = line.partition('{')[0]
        if name.endswith(('_sum', '_count')) and name.rpartition('_')[0] in EXTRA:
            values[name] = values.get(name, 0.) + float(line.rpartition(' ')[2])
    return {'at': now(), 'raw': raw, 'sha256': hashlib.sha256(raw).hexdigest(), 'values': values,
            'created': min(created) if created else None}


def completed(values):
    return sum(values.get(SUCCESS + ':' + reason, 0) for reason in REASONS)


def settled(url, wait, since=None):
    """Poll /metrics until the API is idle and, given the read a request started from, has accounted one
    request more; up to wait seconds. The read, or None when the API is not there when the wait ends."""
    deadline = time.monotonic() + wait
    while True:
        current = read(url)
        idle = not current['values'].get('vllm:num_requests_running', 0) and \
            not current['values'].get('vllm:num_requests_waiting', 0)
        if idle and (since is None or completed(current['values']) > completed(since['values'])):
            return current
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.5)


def delta(before, after, full=False):
    """What the counters did between two reads: the requests the API completed, by finish, the preemptions,
    and the mean of each server timing over those requests (the request's own when exactly one completed)."""
    a, b = before['values'], after['values']
    changes = {key: b.get(key, 0) - a.get(key, 0) for key in a.keys() | b.keys()}
    finished = {reason: changes.get(SUCCESS + ':' + reason, 0) for reason in REASONS}
    out = {'requests': sum(finished.values()), 'finished_reason': finished,
           'preemptions': changes.get('vllm:num_preemptions_total', 0),
           'counters_reset': any(value < 0 for key, value in changes.items() if key not in GAUGES)}
    for name, field in TIMING + TOKENS:
        count = changes.get(name + '_count', 0)
        out[field] = changes.get(name + '_sum', 0) / count if count else None
    drafts = changes.get('vllm:spec_decode_num_drafts_total', 0)
    out['accepted_per_draft'] = changes.get('vllm:spec_decode_num_accepted_tokens_total', 0) / drafts if drafts else None
    out['http'] = {key[len('http_requests_total:'):]: value for key, value in sorted(changes.items())
                   if value and key.startswith('http_requests_total:')}
    if full:
        out['deltas'] = {key: value for key, value in sorted(changes.items()) if value and key not in GAUGES}
    return out


class Monitor:
    """Polls /metrics every interval seconds. take() returns the polls since the last take and starts a new
    window; a poll holds the lock while it reads, so take() waits for a poll in flight and owns every poll
    that started before it."""

    def __init__(self, url, interval):
        self.url, self.interval = url, interval
        self.lock = threading.Lock()
        self.window = self.fresh()
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    @staticmethod
    def fresh():
        return {'polls': 0, 'errors': 0, 'max_running': 0, 'max_waiting': 0, 'preemptions': 0}

    def run(self):
        while not self.stopped.is_set():
            with self.lock:
                try:
                    values = read(self.url)['values']
                except Exception as error:
                    self.window['errors'] += 1
                    self.window['error'] = '%s: %s' % (type(error).__name__, error)
                else:
                    self.window['polls'] += 1
                    self.window['max_running'] = max(self.window['max_running'], values.get('vllm:num_requests_running', 0))
                    self.window['max_waiting'] = max(self.window['max_waiting'], values.get('vllm:num_requests_waiting', 0))
                    self.window['preemptions'] = values.get('vllm:num_preemptions_total', 0)
            self.stopped.wait(self.interval)

    def take(self):
        with self.lock:
            window, self.window = self.window, self.fresh()
            return window

    def stop(self):
        self.stopped.set()
        self.thread.join()


def payload(case, model):
    spec = LOCK['protocol']
    return {'model': model, 'messages': [{'role': 'user', 'content': case['prompt']}],
            'temperature': spec['temperature'], 'seed': spec['seed'], 'max_tokens': spec['max_tokens'],
            'chat_template_kwargs': {'thinking': spec['thinking'], 'reasoning_effort': spec['reasoning_effort']},
            'cache_salt': uuid.uuid4().hex,
            'stream': True, 'stream_options': {'include_usage': True}}


def stream(url, body, timeout):
    """One streaming chat completion: the reasoning and the final content as the chunks carried them, the
    usage, and when the first event and the first token reached this client. A failure or a stop signal is
    returned in the reply, not raised."""
    raw = json.dumps(body).encode()
    request = urllib.request.Request(url.rstrip('/') + '/v1/chat/completions', data=raw,
                                     headers={'Content-Type': 'application/json'})
    started = time.perf_counter()
    reply = {'request_sha256': hashlib.sha256(raw).hexdigest(), 'status_code': None, 'first_event_s': None,
             'ttft_s': None, 'chunks': 0, 'reasoning': [], 'content': [], 'finish_reason': None, 'usage': None,
             'model': None, 'error': None, 'interrupted': False, 'started': now(), 'started_epoch': time.time()}
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            reply['status_code'] = response.status
            for line in response:
                line = line.strip()
                if not line.startswith(b'data:'):
                    continue
                data = line[5:].strip()
                if data == b'[DONE]':
                    break
                chunk = json.loads(data)
                at = time.perf_counter()
                if reply['first_event_s'] is None:
                    reply['first_event_s'] = at - started
                reply['model'] = reply['model'] or chunk.get('model')
                if chunk.get('error') and not chunk.get('choices'):
                    reply['error'] = json.dumps(chunk['error'])[:2000]
                    break
                if chunk.get('usage'):
                    reply['usage'] = chunk['usage']
                reply['chunks'] += 1
                for choice in chunk.get('choices') or []:
                    piece = choice.get('delta') or {}
                    reasoning = piece.get('reasoning_content') or piece.get('reasoning') or ''
                    content = piece.get('content') or ''
                    if (reasoning or content) and reply['ttft_s'] is None:
                        reply['ttft_s'] = at - started
                    reply['reasoning'].append(reasoning)
                    reply['content'].append(content)
                    if choice.get('finish_reason'):
                        reply['finish_reason'] = choice['finish_reason']
        if reply['model'] != body['model']:
            reply['error'] = 'served model identity differs: %s' % reply['model']
    except Interrupted as stop:
        reply.update(interrupted=True, error='stopped by %s with the request in flight' % stop)
    except urllib.error.HTTPError as error:
        reply.update(status_code=error.code, error=error.read(2000).decode(errors='replace'))
    except (OSError, http.client.HTTPException, ValueError) as error:
        reply['error'] = '%s: %s' % (type(error).__name__, error)
    reply['seconds'] = time.perf_counter() - started
    return reply


def ask(url, monitor, model, case, meta, attempt, number, index, before, extract, private, settle):
    """One question: the request, its grade, and its receipt line."""
    reply = stream(url, payload(case, model), LOCK['protocol']['request_timeout_s'])
    if reply['error']:
        after, accounted = read(url), False  # nothing to wait for: the request did not end well
    else:
        after = settled(url, settle, before)
        accounted = after is not None
        after = after or read(url)
    during, server = monitor.take(), delta(before, after)
    server.update(attribution='own' if server['requests'] == 1 else 'mixed', settled=accounted)
    content, reasoning = ''.join(reply['content']), ''.join(reply['reasoning'])
    error = reply['error'] or (None if reply['finish_reason'] else 'stream ended without a finish reason')
    if reply['interrupted']:
        status, predicted, correct = 'interrupted', None, False
    elif error:
        status, predicted, correct = 'request-error', None, False
    else:
        predicted = extract(content)
        complete = reply['finish_reason'] == 'stop' and bool(content.strip())
        status = ('truncated' if reply['finish_reason'] == 'length' else
                  'missing-final' if not content.strip() else
                  'incomplete' if not complete else
                  'unparsed-final' if predicted is None else 'complete')
        correct = complete and predicted == case['answer']
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (private / ('%s-%d.json' % (case['id'], attempt))).open('x') as handle:
        json.dump(dict(reply, reasoning=reasoning, content=content), handle)
    return {'id': case['id'], 'domain': case['domain'], 'difficulty': case['difficulty'],
            'benchmark_length': case['benchmark_length'], 'split': meta['split'],
            'prompt_tokens_untemplated': case['prompt_tokens_untemplated'], 'prompt_sha256': case['prompt_sha256'],
            'attempt': attempt, 'segment': number, 'index': index, 'started': reply['started'],
            'started_epoch': reply['started_epoch'], 'ended': now(), 'seconds': reply['seconds'],
            'first_event_s': reply['first_event_s'], 'ttft_s': reply['ttft_s'], 'chunks': reply['chunks'],
            'status': status, 'finish_reason': reply['finish_reason'], 'correct': correct,
            'expected': case['answer'], 'predicted': predicted, 'usage': reply['usage'],
            'final_sha256': hashlib.sha256(content.encode()).hexdigest(),
            'request_sha256': reply['request_sha256'], 'reasoning_characters': len(reasoning),
            'content_characters': len(content), 'final_content': content, 'http_status': reply['status_code'],
            'error': error, 'server': server, 'during': during}


def since_previous(previous, receipts, first):
    """What the API did between the last segment's end and now, and whether that stops this segment.
    After a segment that ended cleanly, any request not this run's, any preemption or any error stops it;
    after a pause the same numbers are information only (the run was not sending). A restarted API process
    is returned apart, for --accept-restart to decide."""
    restarted = previous.get('engine_created') is not None and first['created'] != previous['engine_created']
    if not previous.get('after_values'):
        return None, restarted, False
    since = delta({'values': previous['after_values']}, first)
    own = sum(1 for r in receipts if r['status'] not in FINAL and r.get('started_epoch', 0) >= previous['end_epoch'])
    since.update(own_abandoned_attempts=own, other_requests=since['requests'] - own)
    moved = previous['exit'] in (0, EXIT_DONE) and bool(
        since['other_requests'] > 0 or since['preemptions'] or since['finished_reason']['error'])
    return since, restarted, moved


def segment(args, meta, batch, pending, number, previous, receipts, extract, results):
    receipts_path, events_path, segments = results / 'requests.jsonl', results / 'events.jsonl', results / 'segments'
    segments.mkdir(exist_ok=True)
    code, reason, run = 0, None, []
    prior = Counter(r['id'] for r in receipts)
    monitor = Monitor(args.url, args.poll_interval)
    entry = {'segment': number, 'start': now(), 'start_utc': utc(), 'epoch': time.time(), 'limit': args.limit,
             'answered_before': len(args.done), 'pending_before': pending}

    def pause(why, **detail):
        append(events_path, dict({'at': now(), 'segment': number, 'event': 'pause', 'reason': why}, **detail))
        print('PAUSE segment %d: %s' % (number, why), flush=True)

    first = before = None
    try:
        first = settled(args.url, args.idle_wait)
        if first is None:
            current = read(args.url)
            code, reason = EXIT_PAUSED, 'the API is not idle %d s before the segment (running %s, waiting %s)' % (
                args.idle_wait, current['values'].get('vllm:num_requests_running'),
                current['values'].get('vllm:num_requests_waiting'))
            pause(reason)
        elif previous:
            since, restarted, moved = since_previous(previous, receipts, first)
            entry['since_previous'] = since
            causes = []
            if restarted and not args.accept_restart:
                causes.append('the API process restarted since the last segment (created %s, was %s)'
                              % (first['created'], previous.get('engine_created')))
            if moved:
                causes.append('since the last segment the API completed %d request(s) not this run\'s, '
                              '%d preemption(s), %d error(s)' % (since['other_requests'], since['preemptions'],
                                                                 since['finished_reason']['error']))
            if causes:
                code, reason = EXIT_PAUSED, '; '.join(causes)
                pause(reason)
        if code == 0:
            before = first
            (segments / ('seg-%02d-metrics-before.txt' % number)).write_bytes(first['raw'])
            monitor.take()
            print('SEGMENT %d start: %d questions, %d answered before, %d pending' % (
                number, len(batch), len(args.done), pending), flush=True)
            for index, case in enumerate(batch):
                gap, ready = monitor.take(), settled(args.url, args.idle_wait)
                if ready is None or gap['max_running'] or gap['max_waiting']:
                    current = ready or read(args.url)
                    code, reason = EXIT_PAUSED, (
                        'a request other than this run\'s at the API before question %d (%s): running %s, waiting %s'
                        % (index + 1, case['id'], current['values'].get('vllm:num_requests_running'),
                           current['values'].get('vllm:num_requests_waiting')))
                    pause(reason, gap=gap)
                    break
                receipt = ask(args.url, monitor, args.model, case, meta[case['id']], prior[case['id']] + 1, number,
                               index, ready, extract, results / 'private' / ('seg-%02d' % number), args.settle)
                run.append(receipt)
                append(receipts_path, receipt)
                print('REQ %d %d/%d %s %s %s %d tokens, %s out, ttft %s s, %s s, %s, expected %s predicted %s' % (
                    number, index + 1, len(batch), case['id'][:8], receipt['split'], receipt['domain'],
                    case['prompt_tokens_untemplated'], (receipt['usage'] or {}).get('completion_tokens'),
                    None if receipt['ttft_s'] is None else round(receipt['ttft_s'], 2),
                    None if receipt['seconds'] is None else round(receipt['seconds'], 1), receipt['status'],
                    receipt['expected'], receipt['predicted']), flush=True)
                if receipt['status'] == 'request-error':
                    code, reason = EXIT_REQUEST_ERROR, 'question %d (%s): HTTP %s %s' % (
                        index + 1, case['id'], receipt['http_status'], receipt['error'])
                elif receipt['status'] == 'interrupted':
                    code, reason = EXIT_INTERRUPTED, 'question %d (%s) %s' % (index + 1, case['id'], receipt['error'])
                elif receipt['during']['max_running'] > 1 or receipt['during']['max_waiting'] > 0 \
                        or receipt['server']['requests'] != 1 or receipt['server']['preemptions']:
                    code, reason = EXIT_PAUSED, (
                        'a request other than this run\'s at the API during question %d (%s): running peak %s, '
                        'waiting peak %s, requests the API completed in its window %s'
                        % (index + 1, case['id'], receipt['during']['max_running'], receipt['during']['max_waiting'],
                           receipt['server']['requests']))
                if code:
                    pause(reason, during=receipt['during'], server=receipt['server'])
                    break
    except Interrupted as stop:
        code, reason = EXIT_INTERRUPTED, 'stopped by %s between requests' % stop
        pause(reason)
    except Exception as error:
        traceback.print_exc()
        code, reason = 1, '%s: %s' % (type(error).__name__, error)
        pause(reason)
    try:
        monitor.stop()
    except Exception:
        pass
    after = None
    try:
        after = read(args.url)
        (segments / ('seg-%02d-metrics-after.txt' % number)).write_bytes(after['raw'])
    except Exception as error:
        print('metrics unreadable at the segment end: %s' % error, flush=True)
    entry.update(end=now(), end_utc=utc(), end_epoch=time.time(), requests=len(run), ids=[r['id'] for r in run],
                 correct=sum(r['correct'] for r in run), statuses=dict(Counter(r['status'] for r in run)),
                 exit=code, reason=reason, engine_created=(after or first or {}).get('created'),
                 before={'at': first['at'], 'sha256': first['sha256']} if first else None,
                 after={'at': after['at'], 'sha256': after['sha256']} if after else None,
                 after_values=after['values'] if after else None)
    if before and after:
        entry['server'] = delta(before, after, full=True)
        entry['server']['coverage_ok'] = entry['server']['requests'] == len(run)
        if code == 0 and not entry['server']['coverage_ok']:
            code = entry['exit'] = EXIT_PAUSED
            reason = entry['reason'] = 'the API accounted %d requests in the segment, this run sent %d' % (
                entry['server']['requests'], len(run))
            pause(reason)
    if code == 0 and len(run) == pending and all(r['status'] in FINAL for r in run):
        entry['exit'] = code = EXIT_DONE
    append(results / 'phases.jsonl', entry)
    print('SEGMENT %d end: exit %d, %d requests, %d right, %s' % (
        number, code, len(run), entry['correct'], reason or 'clean'), flush=True)
    if code == EXIT_DONE:
        print('DONE every question in scope has a receipt', flush=True)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--url', required=True, help='the pacing proxy in front of the serving API, http://HOST:PORT')
    parser.add_argument('--cache', type=Path, required=True, help='the frozen LongBench v2 cache (the pinned extractor)')
    parser.add_argument('--requests', type=Path, help="the request file build_full.py wrote (default: the record's)")
    parser.add_argument('--record', type=Path, required=True, help='its scope record')
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--limit', type=int, default=21, help='questions in this segment')
    parser.add_argument('--model', default='deepseek-v4.1-flash')
    parser.add_argument('--idle-wait', type=float, default=120., help='seconds to wait for an idle API before a request')
    parser.add_argument('--settle', type=float, default=20., help='seconds to wait for the API to account an ended request')
    parser.add_argument('--poll-interval', type=float, default=5., help='seconds between the in-flight /metrics polls')
    parser.add_argument('--accept-restart', action='store_true',
                        help='continue although the API process restarted since the last segment')
    args = parser.parse_args()
    signal.signal(signal.SIGINT, raise_interrupted)
    signal.signal(signal.SIGTERM, raise_interrupted)

    results = args.results.resolve()
    results.mkdir(parents=True, exist_ok=True)
    record = json.loads(args.record.read_text())
    assert record['protocol'] == LOCK['protocol'] and record['dataset_sha256'] == LOCK['dataset']['sha256']
    path = args.requests or ROOT / record['artifact']['path']
    assert digest(path) == record['artifact']['sha256'], 'request file differs from the record'
    cases = [json.loads(line) for line in path.read_text().splitlines()]
    meta = {question['id']: question for question in record['questions']}
    assert [c['id'] for c in cases] == list(meta) and len(cases) == record['artifact']['rows'], \
        'request file differs from the record'
    assert all(c['prompt_sha256'] == meta[c['id']]['prompt_sha256'] and c['answer'] in 'ABCD' for c in cases)
    receipts, phases = lines(results / 'requests.jsonl'), lines(results / 'phases.jsonl')
    args.done = {r['id'] for r in receipts if r['status'] in FINAL}
    pending = [c for c in cases if c['id'] not in args.done]
    if not pending:
        print('DONE every question in scope has a receipt', flush=True)
        return EXIT_DONE
    return segment(args, meta, pending[:args.limit], len(pending), len(phases) + 1,
                   phases[-1] if phases else None, receipts, grader(args.cache), results)


if __name__ == '__main__':
    sys.exit(main())
