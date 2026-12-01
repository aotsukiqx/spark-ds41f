"""A loopback stand-in for the serving API, so each eval harness can be smoked with no GPU.

Serves what the committed harnesses read: /v1/models, /v1/chat/completions (JSON or SSE with
tool-call deltas), /health, /version, and a Prometheus /metrics that carries the speculation
counters api_metrics.py requires. No answer comes from a model. One source is chosen:

  --oracle requests.jsonl --answer-field answer   gold choice keyed by exact prompt
                                                    (LongBench v2): "The correct answer is (X)."
  --oracle requests.jsonl --answer-field outputs   gold strings keyed by exact prompt (RULER)
  --code-oracle HumanEvalPlus.jsonl.gz             the canonical program in one Python fence,
                                                    keyed by the frozen instruction prompt
  --tool-script script.json                        per-scenario turns keyed by a substring of the
                                                    first user message (tool-eval-bench)
  --text SENTENCE                                 what any unscripted prompt gets; with --oracle
                                                    or --code-oracle this is the fallback for a
                                                    prompt the oracle does not hold

Every request is appended to --log with the SHA-256 and size of its payload and of the reply,
so a smoke receipt shows what was sent without keeping the prompts.
"""
import argparse
import gzip
import hashlib
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ('vllm:spec_decode_num_drafts_total', 'vllm:spec_decode_num_draft_tokens_total',
        'vllm:spec_decode_num_accepted_tokens_total')
LATENCIES = ('vllm:request_prefill_time_seconds', 'vllm:request_decode_time_seconds',
             'vllm:e2e_request_latency_seconds', 'vllm:time_to_first_token_seconds')


class State:
    def __init__(self, args):
        self.lock = threading.Lock()
        self.log = args.log.open('a') if args.log else None
        self.model = args.model
        self.counters = {name: 0 for name in SPEC + ('vllm:request_success_total',
                                                     'vllm:generation_tokens_total',
                                                     'vllm:num_preemptions_total')}
        self.counters.update({name + suffix: 0 for name in LATENCIES for suffix in ('_sum', '_count')})
        self.requests = 0
        self.oracle = {}
        if args.oracle:
            field = args.answer_field
            for line in Path(args.oracle).read_text().splitlines():
                row = json.loads(line)
                if field == 'answer':
                    answer = 'The correct answer is (' + row[field] + ').'
                else:
                    answer = ', '.join(row[field])
                self.oracle[row['prompt']] = answer
        if args.code_oracle:
            lock = json.loads((ROOT / 'experiments/2026-11-05-answer-quality/evalplus.lock.json').read_text())
            prefix = lock['protocol']['instruction_prefix'] + '\n```python\n'
            with gzip.open(args.code_oracle, 'rt') as stream:
                for line in stream:
                    case = json.loads(line)
                    key = prefix + case['prompt'].strip() + '\n```'
                    self.oracle[key] = '```python\n' + case['prompt'] + case['canonical_solution'] + '\n```'
        self.tool_script = json.loads(Path(args.tool_script).read_text()) if args.tool_script else {}
        self.text = args.text

    def answer(self, payload):
        """(content, reasoning, tool_calls, finish_reason) for one chat request."""
        messages = payload['messages']
        first_user = next((m['content'] for m in messages if m['role'] == 'user'), '')
        turns = sum(1 for m in messages if m['role'] == 'assistant')
        for needle, steps in self.tool_script.items():
            if needle in first_user:
                step = steps[min(turns, len(steps) - 1)]
                if 'tool' in step:
                    return '', step.get('reasoning', ''), [{'name': step['tool'], 'arguments': step['arguments']}], 'tool_calls'
                return step['content'], step.get('reasoning', ''), [], 'stop'
        content = self.oracle.get(first_user, self.text) if turns == 0 else self.text
        return content, 'mock reasoning', [], 'stop'

    def render_metrics(self):
        lines = []
        with self.lock:
            for name, value in self.counters.items():
                lines.append(f'{name}{{engine="0",model_name="{self.model}"}} {value}')
        lines.append(f'vllm:num_requests_running{{engine="0",model_name="{self.model}"}} 0')
        lines.append(f'vllm:num_requests_waiting{{engine="0",model_name="{self.model}"}} 0')
        return '\n'.join(lines) + '\n'

    def record(self, path, payload, reply, finish):
        completion = max(1, len(reply) // 4)
        prompt = max(1, sum(len(json.dumps(m)) for m in payload.get('messages', [])) // 4)
        with self.lock:
            self.requests += 1
            self.counters['vllm:request_success_total'] += 1
            self.counters['vllm:generation_tokens_total'] += completion
            for name, step in zip(SPEC, (1, 5, 3)):
                self.counters[name] += max(1, completion // 3) * step
            for i, name in enumerate(LATENCIES):
                self.counters[name + '_sum'] += completion * (0.1 + 0.05 * i)
                self.counters[name + '_count'] += 1
            if self.log:
                self.log.write(json.dumps({
                    'at': time.time(), 'path': path, 'stream': bool(payload.get('stream')),
                    'request_sha256': hashlib.sha256(json.dumps(payload).encode()).hexdigest(),
                    'messages': len(payload.get('messages', [])), 'tools': len(payload.get('tools') or []),
                    'prompt_chars': sum(len(json.dumps(m)) for m in payload.get('messages', [])),
                    'max_tokens': payload.get('max_tokens', payload.get('max_completion_tokens')),
                    'chat_template_kwargs': payload.get('chat_template_kwargs'),
                    'prompt_tokens_est': prompt, 'completion_tokens_est': completion,
                    'finish_reason': finish,
                    'reply_sha256': hashlib.sha256(reply.encode()).hexdigest()}) + '\n')
                self.log.flush()
        return prompt, completion


def chunks(state, payload, content, reasoning, tool_calls, finish):
    """OpenAI-style SSE chunks: role, reasoning, tool-call id then arguments, content, finish, usage."""
    base = {'id': 'chatcmpl-' + uuid.uuid4().hex, 'object': 'chat.completion.chunk',
            'created': int(time.time()), 'model': state.model}
    prompt, completion = state.record('/v1/chat/completions', payload, json.dumps([content, tool_calls]), finish)
    yield base | {'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': ''}, 'finish_reason': None}]}
    if reasoning:
        yield base | {'choices': [{'index': 0, 'delta': {'reasoning_content': reasoning}, 'finish_reason': None}]}
    for index, call in enumerate(tool_calls):
        yield base | {'choices': [{'index': 0, 'delta': {'tool_calls': [{'index': index, 'id': 'call_' + uuid.uuid4().hex[:16],
                                                                           'type': 'function', 'function': {'name': call['name'], 'arguments': ''}}]},
                                   'finish_reason': None}]}
        arguments = json.dumps(call['arguments'])
        yield base | {'choices': [{'index': 0, 'delta': {'tool_calls': [{'index': index, 'function': {'arguments': arguments[:len(arguments) // 2]}}]},
                                   'finish_reason': None}]}
        yield base | {'choices': [{'index': 0, 'delta': {'tool_calls': [{'index': index, 'function': {'arguments': arguments[len(arguments) // 2:]}}]},
                                   'finish_reason': None}]}
    if content:
        half = len(content) // 2
        for piece in (content[:half], content[half:]):
            if piece:
                yield base | {'choices': [{'index': 0, 'delta': {'content': piece}, 'finish_reason': None}]}
    yield base | {'choices': [{'index': 0, 'delta': {}, 'finish_reason': finish}]}
    yield base | {'choices': [], 'usage': usage(prompt, completion, reasoning)}


def usage(prompt, completion, reasoning):
    return {'prompt_tokens': prompt, 'completion_tokens': completion, 'total_tokens': prompt + completion,
            'prompt_tokens_details': {'cached_tokens': 0, 'created_cache_tokens': 0, 'multimodal_tokens': None},
            'completion_tokens_details': {'reasoning_tokens': max(0, completion - 1) if reasoning else 0}}


def completion(state, payload, content, reasoning, tool_calls, finish):
    prompt, done = state.record('/v1/chat/completions', payload, json.dumps([content, tool_calls]), finish)
    message = {'role': 'assistant', 'content': content}
    if reasoning:
        message['reasoning_content'] = reasoning
    if tool_calls:
        message['tool_calls'] = [{'id': 'call_' + uuid.uuid4().hex[:16], 'type': 'function',
                                  'function': {'name': call['name'], 'arguments': json.dumps(call['arguments'])}}
                                 for call in tool_calls]
    return {'id': 'chatcmpl-' + uuid.uuid4().hex, 'object': 'chat.completion', 'created': int(time.time()),
            'model': state.model, 'choices': [{'index': 0, 'message': message, 'finish_reason': finish}],
            'usage': usage(prompt, done, reasoning)}


def handler(state):
    class Handler(BaseHTTPRequestHandler):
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
                self.send(200, state.render_metrics().encode(), 'text/plain; version=0.0.4')
            elif path == '/v1/models':
                self.send(200, json.dumps({'object': 'list', 'data': [{'id': state.model, 'object': 'model',
                                                                        'owned_by': 'mock'}]}).encode())
            elif path == '/version':
                self.send(200, b'{"version":"mock"}')
            elif path in ('/health', '/v1/models/' + state.model):
                self.send(200, b'{}')
            else:
                self.send(404, b'{"error":"mock: no such path"}')

        def do_POST(self):
            if self.path.split('?')[0] != '/v1/chat/completions':
                return self.send(404, b'{"error":"mock: no such path"}')
            raw = self.rfile.read(int(self.headers.get('Content-Length', 0)))
            payload = json.loads(raw)
            if payload.get('model') != state.model:
                return self.send(404, json.dumps({'error': {'message': 'model ' + payload.get('model', '') + ' not found',
                                                             'type': 'NotFoundError', 'code': 404}}).encode())
            content, reasoning, tool_calls, finish = state.answer(payload)
            if payload.get('stream'):
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                for chunk in chunks(state, payload, content, reasoning, tool_calls, finish):
                    self.wfile.write(('data: ' + json.dumps(chunk) + '\n\n').encode())
                    self.wfile.flush()
                self.wfile.write(b'data: [DONE]\n\n')
                self.wfile.flush()
                return
            body = json.dumps(completion(state, payload, content, reasoning, tool_calls, finish)).encode()
            self.send(200, body)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--port', type=int, default=8901)
    parser.add_argument('--model', default='deepseek-v4.1-flash')
    parser.add_argument('--oracle')
    parser.add_argument('--answer-field', choices=['answer', 'outputs'], default='answer')
    parser.add_argument('--code-oracle')
    parser.add_argument('--tool-script')
    parser.add_argument('--text', default='The correct answer is nothing in particular.')
    parser.add_argument('--log', type=Path)
    args = parser.parse_args()
    state = State(args)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), handler(state))
    print(json.dumps({'mock': True, 'port': args.port, 'model': args.model, 'oracle_entries': len(state.oracle),
                      'tool_scripts': len(state.tool_script)}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
