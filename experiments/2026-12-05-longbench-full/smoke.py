"""Smoke the full-set runner against a scripted loopback API through the pacing proxy: no GPU, nothing sent
to production.

  smoke.py --cache CACHE --work .work/longbench-full/smoke-01 --out runs/smoke-01/summary.json

mock_endpoint.py cannot vary its gauges, and the runner's pauses are what must be proven before production,
so this has its own scripted API: the same SSE chunks as that mock, a Prometheus /metrics whose counters it
keeps, and a /control endpoint that changes them while the runner runs. Seven fake questions, a record in
build_full.py's shape, and run_full.py as a subprocess through experiments/2026-12-01-quality-eval-1201/
pace_proxy.py (unmodified, 3.5 s). Every path the production run can take is driven once, and the exit
code, the receipts and events.jsonl are asserted. The work directory holds the raw outputs; the summary
is what is kept.
"""
import argparse
import datetime
import hashlib
import json
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/2026-11-05-answer-quality'))
from prepare import LOCK  # noqa: E402

HERE = ROOT / 'experiments/2026-12-05-longbench-full'
MODEL = 'deepseek-v4.1-flash'
FINISH = ('stop', 'length', 'error', 'abort', 'repetition')
TIMINGS = ('time_to_first_token_seconds', 'request_queue_time_seconds', 'request_prefill_time_seconds',
           'request_decode_time_seconds', 'request_inference_time_seconds', 'e2e_request_latency_seconds')
CASES = [  # id, answer, what the scripted API answers
    ('q1', 'B', 'gold'), ('q2', 'D', 'gold'), ('q3', 'A', 'wrong'), ('q4', 'C', 'garbage'),
    ('q5', 'B', 'length'), ('q6', 'A', 'gold'), ('q7', 'D', 'gold')]
EXPECTED = {'complete': 5, 'unparsed-final': 1, 'truncated': 1}
TOKENS = (20000, 70000, 140000, 280000, 400000, 530000, 640000)  # one per token range, for the summariser

class State:
    """What the scripted API counts, and what it is told to do."""

    def __init__(self, cases):
        self.lock = threading.Lock()
        self.created = time.time()
        self.oracle = {case['prompt']: case for case in cases}
        self.extra_running = self.extra_waiting = 0
        self.statuses, self.scripts, self.log = {}, {}, []
        self.reset()

    def reset(self):
        self.success = {finish: 0 for finish in FINISH}
        self.sums = {name: 0. for name in TIMINGS}
        self.count = self.inference = self.running = 0
        self.prompt = self.generation = self.drafts = self.preemptions = 0
        self.http = {}

    def hit(self, handler, method='GET', status='2xx'):
        with self.lock:
            key = (handler, method, status)
            self.http[key] = self.http.get(key, 0) + 1

    def control(self, payload):
        with self.lock:
            self.extra_running = payload.get('extra_running', self.extra_running)
            self.extra_waiting = payload.get('extra_waiting', self.extra_waiting)
            self.statuses.update({int(k): v for k, v in payload.get('statuses', {}).items()})
            self.scripts.update({int(k): v for k, v in payload.get('scripts', {}).items()})
            if payload.get('foreign_completions'):
                self.success['stop'] += payload['foreign_completions']
                self.count += payload['foreign_completions']
            if payload.get('restart'):
                self.reset()
                self.created = time.time()

    def render(self):
        lines = []
        label = lambda finish: 'engine="0",finished_reason="%s",model_name="%s"' % (finish, MODEL)  # noqa: E731
        with self.lock:
            lines += ['vllm:num_requests_running{%s} %d' % ('engine="0",model_name="%s"' % MODEL, self.running + self.extra_running),
                      'vllm:num_requests_waiting{engine="0",model_name="%s"} %d' % (MODEL, self.extra_waiting),
                      'vllm:kv_cache_usage_perc{engine="0",model_name="%s"} 0.01' % MODEL,
                      'vllm:num_preemptions_total{engine="0",model_name="%s"} %d' % (MODEL, self.preemptions),
                      'vllm:generation_tokens_total{engine="0",model_name="%s"} %d' % (MODEL, self.generation),
                      'vllm:prompt_tokens_total{engine="0",model_name="%s"} %d' % (MODEL, self.prompt),
                      'vllm:prompt_tokens_cached_total{engine="0",model_name="%s"} 0' % MODEL,
                      'vllm:spec_decode_num_drafts_total{engine="0",model_name="%s"} %d' % (MODEL, self.drafts),
                      'vllm:spec_decode_num_accepted_tokens_total{engine="0",model_name="%s"} %d' % (MODEL, self.drafts * 3),
                      'vllm:spec_decode_num_draft_tokens_total{engine="0",model_name="%s"} %d' % (MODEL, self.drafts * 5)]
            for finish in FINISH:
                lines.append('vllm:request_success_total{%s} %d' % (label(finish), self.success[finish]))
                lines.append('vllm:request_success_created{%s} %r' % (label(finish), self.created))
            for name in TIMINGS:
                lines.append('vllm:%s_sum{engine="0",model_name="%s"} %r' % (name, MODEL, self.sums[name]))
                lines.append('vllm:%s_count{engine="0",model_name="%s"} %d' % (name, MODEL, self.count))
            for name, value in (('request_prompt_tokens', self.prompt), ('request_generation_tokens', self.generation)):
                lines.append('vllm:%s_sum{engine="0",model_name="%s"} %d' % (name, MODEL, value))
                lines.append('vllm:%s_count{engine="0",model_name="%s"} %d' % (name, MODEL, self.count))
            for (handler, method, status), value in sorted(self.http.items()):
                lines.append('http_requests_total{handler="%s",method="%s",status="%s"} %d' % (handler, method, status, value))
        return '\n'.join(lines) + '\n'

    def infer(self, payload, handler):
        prompt = payload['messages'][0]['content']
        with self.lock:
            self.inference += 1
            number, script, status = self.inference, dict(self.scripts.get(self.inference, {})), self.statuses.get(self.inference)
            self.running += 1
        self.hit('/v1/chat/completions', 'POST', '2xx' if not status else '5xx')
        started, finish, prefill = time.perf_counter(), 'stop', script.get('prefill', 0.4)
        content, generation, chunks = '', 0, 0

        def event(obj):
            handler.wfile.write(('data: ' + json.dumps(obj) + '\n\n').encode())
            handler.wfile.flush()

        try:
            if status:
                time.sleep(prefill)
                body = json.dumps({'object': 'error', 'error': {'message': 'scripted', 'type': 'ServerError', 'code': status}}).encode()
                handler.send_response(status)
                handler.send_header('Content-Type', 'application/json')
                handler.send_header('Content-Length', str(len(body)))
                handler.end_headers()
                handler.wfile.write(body)
                finish = None
                return
            assert payload.get('stream') and payload.get('stream_options', {}).get('include_usage'), 'the runner streams with usage'
            case = self.oracle[prompt]
            content = {'gold': 'The correct answer is (%s).' % case['answer'],
                       'wrong': 'The correct answer is (%s).' % {'A': 'B', 'B': 'C', 'C': 'D', 'D': 'A'}[case['answer']],
                       'garbage': '§⊘☃∅ nothing in particular', 'length': 'The correct answer is (%s).' % case['answer']}[case['variant']]
            finish = 'length' if case['variant'] == 'length' else 'stop'
            handler.send_response(200)
            handler.send_header('Content-Type', 'text/event-stream')
            handler.send_header('Cache-Control', 'no-cache')
            handler.end_headers()
            base = {'id': 'chatcmpl-' + uuid.uuid4().hex, 'object': 'chat.completion.chunk', 'created': int(time.time()), 'model': MODEL}
            time.sleep(prefill)
            event(base | {'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': ''}, 'finish_reason': None}]})
            chunks += 1
            if script.get('foreign'):
                with self.lock:
                    self.extra_running += 1
            for index in range(script.get('reasoning_chunks', 3)):
                event(base | {'choices': [{'index': 0, 'delta': {'reasoning_content': 'thinking %d ' % index}, 'finish_reason': None}]})
                chunks += 1
                time.sleep(script.get('chunk_delay', 0.02))
            for piece in (content[:len(content) // 2], content[len(content) // 2:]):
                event(base | {'choices': [{'index': 0, 'delta': {'content': piece}, 'finish_reason': None}]})
                chunks += 1
                time.sleep(script.get('chunk_delay', 0.02))
            event(base | {'choices': [{'index': 0, 'delta': {}, 'finish_reason': finish}]})
            event(base | {'choices': [], 'usage': {'prompt_tokens': len(prompt) // 4, 'completion_tokens': chunks,
                                                   'total_tokens': len(prompt) // 4 + chunks}})
            handler.wfile.write(b'data: [DONE]\n\n')
            handler.wfile.flush()
            generation = chunks
        except (BrokenPipeError, ConnectionResetError):
            finish = 'abort'
        finally:
            with self.lock:
                self.running -= 1
                if script.get('foreign'):
                    self.extra_running -= 1
                if finish:
                    self.success[finish] += 1
                    self.count += 1
                    self.prompt += len(prompt) // 4
                    self.generation += generation
                    self.drafts += max(1, generation // 2)
                    total = time.perf_counter() - started
                    for name, value in (('time_to_first_token_seconds', prefill), ('request_queue_time_seconds', 0.),
                                        ('request_prefill_time_seconds', prefill), ('request_decode_time_seconds', total - prefill),
                                        ('request_inference_time_seconds', total), ('e2e_request_latency_seconds', total)):
                        self.sums[name] += value
                if script.get('extra'):
                    self.success['stop'] += 1
                    self.count += 1
                if script.get('preempt'):
                    self.preemptions += 1
                self.log.append({'n': number, 'at': time.time(), 'prompt': prompt, 'stream': payload.get('stream'),
                                 'cache_salt': payload.get('cache_salt'), 'script': script, 'finish': finish})


class API(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass  # a client that goes away mid-stream (the stop check) is the test, not an error to print


def handler(state):
    class Handler(BaseHTTPRequestHandler):
        # HTTP/1.0: every response ends with its connection, as a chunked stream ends with its last chunk.

        def log_message(self, *_):
            pass

        def send(self, code, body, content_type='application/json'):
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split('?')[0]
            if path == '/metrics':
                state.hit('/metrics')
                self.send(200, state.render().encode(), 'text/plain; version=0.0.4')
            elif path == '/state':
                with state.lock:
                    body = json.dumps({'inference': state.inference, 'running': state.running + state.extra_running,
                                       'log': state.log}).encode()
                self.send(200, body)
            else:
                self.send(404, b'{"error":"scripted API: no such path"}')

        def do_POST(self):
            length = int(self.headers.get('Content-Length') or 0)
            payload = json.loads(self.rfile.read(length)) if length else {}
            if self.path.split('?')[0] == '/control':
                state.control(payload)
                self.send(200, b'{}')
            elif self.path.split('?')[0] == '/v1/chat/completions':
                state.infer(payload, self)
            else:
                self.send(404, b'{"error":"scripted API: no such path"}')

    return Handler


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def epoch(stamp):
    return datetime.datetime.fromisoformat(stamp).timestamp()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--cache', type=Path, required=True, help='the frozen LongBench v2 cache (the pinned extractor)')
    parser.add_argument('--work', type=Path, required=True, help='where the fake inputs and outputs go (out of Git)')
    parser.add_argument('--out', type=Path, required=True, help='the summary to keep')
    parser.add_argument('--api-port', type=int, default=8914)
    parser.add_argument('--proxy-port', type=int, default=8913)
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    for stale in work.glob('results-*'):
        subprocess.run(['rm', '-rf', str(stale)], check=True)
    for name in ('proxy.jsonl', 'pace.interval'):  # the proxy appends: a stale log would be counted again
        (work / name).unlink(missing_ok=True)

    cases = [{'id': identity, 'domain': 'Single-Document QA', 'difficulty': 'easy', 'benchmark_length': 'short',
              'prompt_tokens_untemplated': TOKENS[index], 'context_sha256': 'c' * 64, 'split': 'other', 'answer': answer,
              'variant': variant, 'prompt': 'Smoke question %s: what is the correct answer?' % identity}
             for index, (identity, answer, variant) in enumerate(CASES)]
    for case in cases:
        case['prompt_sha256'] = hashlib.sha256(case['prompt'].encode()).hexdigest()
    requests = work / 'smoke-requests.jsonl'
    requests.write_text(''.join(json.dumps(case) + '\n' for case in cases))
    record = work / 'smoke-record.json'
    record.write_text(json.dumps({'benchmark': 'LongBench v2 (smoke)', 'dataset_sha256': LOCK['dataset']['sha256'],
                                  'protocol': LOCK['protocol'], 'scope': 'the seven smoke questions',
                                  'counts': {'dataset': len(cases), 'in_scope': len(cases), 'out_of_scope': 0}, 'out_of_scope': [],
                                  'max_model_len': 716800, 'template_tokens': 30,
                                  'artifact': {'path': str(requests), 'rows': len(cases),
                                               'sha256': hashlib.sha256(requests.read_bytes()).hexdigest()},
                                  'questions': [{k: v for k, v in case.items() if k not in ('prompt', 'answer', 'variant')}
                                                for case in cases]}) + '\n')

    state = State(cases)
    api = API(('127.0.0.1', args.api_port), handler(state))
    threading.Thread(target=api.serve_forever, daemon=True).start()
    proxy = subprocess.Popen([sys.executable, str(ROOT / 'experiments/2026-12-01-quality-eval-1201/pace_proxy.py'),
                              '--listen', '127.0.0.1:%d' % args.proxy_port, '--upstream', '127.0.0.1:%d' % args.api_port,
                              '--min-interval', '3.5', '--interval-file', str(work / 'pace.interval'),
                              '--log', str(work / 'proxy.jsonl')], stdout=subprocess.DEVNULL)
    api_url, proxy_url = 'http://127.0.0.1:%d' % args.api_port, 'http://127.0.0.1:%d' % args.proxy_port

    def control(**payload):
        urllib.request.urlopen(urllib.request.Request(api_url + '/control', data=json.dumps(payload).encode()), timeout=5).read()

    def scripted():
        return json.loads(urllib.request.urlopen(api_url + '/state', timeout=5).read())

    def command(results, limit, extra=()):
        return [sys.executable, str(HERE / 'run_full.py'), '--url', proxy_url, '--cache', str(args.cache),
                '--requests', str(requests), '--record', str(record), '--results', str(results), '--limit', str(limit),
                '--idle-wait', '2', '--settle', '3', '--poll-interval', '0.2'] + list(extra)

    def run(results, limit, extra=()):
        done = subprocess.run(command(results, limit, extra), capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    checks = []

    def check(name, ok, **detail):
        checks.append(dict({'check': name, 'pass': bool(ok)}, **detail))
        print(('ok    ' if ok else 'FAIL  ') + name, flush=True)

    try:
        time.sleep(0.5)
        fresh = lambda name: work / ('results-' + name)  # noqa: E731
        receipts = lambda name: lines(fresh(name) / 'requests.jsonl')  # noqa: E731
        phases = lambda name: lines(fresh(name) / 'phases.jsonl')  # noqa: E731

        # 1. The plain path: a segment of three, then the rest.
        rc, out = run(fresh('a'), 3)
        rows = receipts('a')
        check('a segment of three: exit 0, three complete receipts graded as the committed client grades them',
              rc == 0 and [r['status'] for r in rows] == ['complete'] * 3 and [r['correct'] for r in rows] == [True, True, False]
              and all(r['server']['attribution'] == 'own' and r['server']['settled'] and r['ttft_s'] is not None
                      and r['first_event_s'] <= r['ttft_s'] and r['attempt'] == 1 and r['usage']['completion_tokens'] > 0
                      for r in rows), exit=rc, statuses=[r['status'] for r in rows], output=out[-600:])
        check('the segment record: coverage, counters and times', len(phases('a')) == 1
              and phases('a')[0]['server']['coverage_ok'] and phases('a')[0]['requests'] == 3
              and phases('a')[0]['engine_created'] is not None and phases('a')[0]['after_values'])
        rc, out = run(fresh('a'), 100)
        rows = receipts('a')
        check('the rest of the set: exit 10, seven finished receipts, one per question',
              rc == 10 and len(rows) == 7 and len({r['id'] for r in rows}) == 7
              and Counter(r['status'] for r in rows) == Counter(EXPECTED) and sum(r['correct'] for r in rows) == 4,
              exit=rc, statuses=dict(Counter(r['status'] for r in rows)), output=out[-600:])
        private = list((fresh('a') / 'private').rglob('*.json'))
        check('a final content is kept per receipt, the reasoning only privately',
              all(r['content_characters'] == len(r['final_content']) for r in rows) and len(private) == 7
              and all(json.loads(path.read_text())['reasoning'] for path in private))
        forwarded = [row for row in lines(work / 'proxy.jsonl') if row.get('inference')]
        sent = [epoch(row['at']) - row['upstream_s'] for row in forwarded]
        gaps = [b - a for a, b in zip(sent, sent[1:])]
        check('through the proxy: seven inference POSTs, at least 3.5 s apart at the API, the stream passed chunk by chunk',
              len(forwarded) == 7 and min(gaps) >= 3.49 and any(row['waited_s'] > 0 for row in forwarded)
              and all(row['status'] == 200 and row['chunks'] >= 5 for row in forwarded),
              gaps_s=[round(gap, 2) for gap in gaps], waited_s=[row['waited_s'] for row in forwarded])
        rc, out = run(fresh('a'), 100)
        check('nothing pending: exit 10 and no request', rc == 10 and scripted()['inference'] == 7, exit=rc)

        # 2. A request that fails: a serving fault is not a score, and the question is asked again.
        control(statuses={str(scripted()['inference'] + 2): 500})
        rc, out = run(fresh('b'), 3)
        rows = receipts('b')
        check('HTTP 500 on the second request: exit 4 after a request-error receipt, nothing retried in the segment',
              rc == 4 and [r['status'] for r in rows] == ['complete', 'request-error'] and rows[1]['http_status'] == 500
              and rows[1]['correct'] is False and not rows[1]['predicted'] and 'HTTP 500' in out
              and phases('b')[-1]['exit'] == 4, exit=rc, output=out[-600:])
        rc, out = run(fresh('b'), 3)
        rows = receipts('b')
        check('resume after the fault: the question is asked again as attempt 2 and answered',
              rc == 0 and len(rows) == 5 and rows[2]['id'] == rows[1]['id'] and rows[2]['attempt'] == 2
              and rows[2]['status'] == 'complete' and rows[2]['server']['attribution'] == 'own', exit=rc, output=out[-600:])

        # 3. Another request in flight while ours is.
        control(scripts={str(scripted()['inference'] + 1): {'foreign': True, 'reasoning_chunks': 10, 'chunk_delay': 0.1}})
        rc, out = run(fresh('b'), 3)
        rows = receipts('b')
        check('a request not this run\'s in flight: exit 3 after that request, its receipt shows running peak 2',
              rc == 3 and len(rows) == 6 and rows[-1]['during']['max_running'] == 2 and 'during question' in out
              and phases('b')[-1]['exit'] == 3, exit=rc, during=rows[-1]['during'], output=out[-600:])
        rc, out = run(fresh('b'), 3)
        check('resume after that pause: the set finishes (exit 10), eight receipts, seven questions',
              rc == 10 and len(receipts('b')) == 8 and len({r['id'] for r in receipts('b')}) == 7, exit=rc, output=out[-600:])

        # 4. watch.py's stop: SIGINT with a request in flight.
        control(scripts={str(scripted()['inference'] + 1): {'prefill': 0.5, 'chunk_delay': 0.25, 'reasoning_chunks': 20}})
        before = scripted()['inference']
        process = subprocess.Popen(command(fresh('c'), 3), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        while scripted()['inference'] == before:
            time.sleep(0.05)
        time.sleep(1.5)
        process.send_signal(signal.SIGINT)
        out = process.communicate(timeout=30)[0]
        rc = process.returncode
        time.sleep(1.0)
        rows = receipts('c')
        check('SIGINT with a request in flight: exit 5, one interrupted receipt, the API aborted the request',
              rc == 5 and len(rows) == 1 and rows[0]['status'] == 'interrupted' and 'stopped by signal' in rows[0]['error']
              and scripted()['log'][-1]['finish'] == 'abort' and phases('c')[-1]['exit'] == 5,
              exit=rc, error=rows[0]['error'] if rows else None, output=out[-600:])
        rc, out = run(fresh('c'), 3)
        rows = receipts('c')
        check('resume after the stop: the interrupted question is asked again as attempt 2',
              rc == 0 and len(rows) == 4 and rows[1]['id'] == rows[0]['id'] and rows[1]['attempt'] == 2
              and rows[1]['status'] == 'complete',
              exit=rc, since_previous=phases('c')[-1].get('since_previous'), output=out[-600:])

        # 5. A busy API before a segment.
        control(extra_running=1)
        count = len(receipts('c'))
        rc, out = run(fresh('c'), 3)
        check('the API busy before the segment: exit 3 after the idle wait, nothing sent',
              rc == 3 and 'not idle' in out and len(receipts('c')) == count and phases('c')[-1]['requests'] == 0, exit=rc, output=out[-600:])
        control(extra_running=0)
        rc, out = run(fresh('c'), 100)
        check('resume when the API is idle again: the set finishes (eight receipts, the interrupted attempt among them)',
              rc == 10 and len(receipts('c')) == 8 and len({r['id'] for r in receipts('c')}) == 7, exit=rc, output=out[-600:])

        # 6. Between two clean segments: traffic, then a restart.
        rc, out = run(fresh('d'), 2)
        control(foreign_completions=1)
        rc, out = run(fresh('d'), 2)
        check('a request not this run\'s completed between two clean segments: exit 3 before anything is sent',
              rc == 3 and 'since the last segment' in out and len(receipts('d')) == 2 and phases('d')[-1]['requests'] == 0
              and phases('d')[-1]['since_previous']['other_requests'] == 1, exit=rc, output=out[-600:])
        rc, out = run(fresh('d'), 2)
        check('resume after that pause: proceeds (the pause\'s numbers are information only)',
              rc == 0 and len(receipts('d')) == 4, exit=rc, output=out[-600:])
        control(restart=True)
        rc, out = run(fresh('d'), 2)
        check('the API process restarted: exit 3 before anything is sent', rc == 3 and 'restarted' in out
              and len(receipts('d')) == 4, exit=rc, output=out[-600:])
        rc, out = run(fresh('d'), 3, ['--accept-restart'])
        check('--accept-restart: continues over the restart to the end of the set', rc == 10 and len(receipts('d')) == 7,
              exit=rc, output=out[-600:])

        # 7. Another request completing inside one of ours.
        control(scripts={str(scripted()['inference'] + 2): {'extra': True}})
        rc, out = run(fresh('e'), 3)
        rows = receipts('e')
        check('a request not this run\'s completing inside a request\'s window: exit 3, the receipt says mixed',
              rc == 3 and len(rows) == 2 and rows[-1]['server']['attribution'] == 'mixed' and rows[-1]['server']['requests'] == 2,
              exit=rc, server=rows[-1]['server'] if rows else None, output=out[-600:])
        pauses = sum(len(lines(path / 'events.jsonl')) for path in work.glob('results-*'))
        check('every pause is one line in events.jsonl: %d' % pauses, pauses == 7, pauses=pauses)
    finally:
        proxy.terminate()
        proxy.wait(timeout=10)
        api.shutdown()
        api.server_close()
    summary = {'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'python': sys.version.split()[0],
               'checks': checks, 'pass': all(row['pass'] for row in checks),
               'scripted_api_requests': len(state.log), 'proxy_min_interval_s': 3.5}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2) + '\n')
    print('%s: %d of %d checks pass' % (args.out, sum(row['pass'] for row in checks), len(checks)), flush=True)
    return 0 if summary['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
