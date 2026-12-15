"""How identical are two tool-eval-bench runs: per scenario, the points, the grader's summary, the assistant's
text (every assistant_turn_N, assistant_reasoning_N and final_answer line of the raw log), the tool calls made
and their results. Timing fields are not compared. Offline."""
import json, re, sys
def load(p):
    d = json.load(open(p)); return {r['scenario_id']: r for r in d['scores']['scenario_results']}, d
A, da = load(sys.argv[1]); B, db = load(sys.argv[2])
def parts(raw):
    text, calls, results = [], [], []
    for line in raw.splitlines():
        if re.match(r'^(assistant_turn_\d+|assistant_reasoning_\d+|final_answer)=', line):
            text.append(line)
        elif line.startswith('tool_call='):
            calls.append(line)
        elif line.startswith('tool_result='):
            results.append(line)
    return text, calls, results
same = {'points': 0, 'summary': 0, 'text': 0, 'calls': 0, 'results': 0, 'tokens': 0}
diffs = []
for sid in sorted(A, key=lambda s: int(s.split('-')[1])):
    a, b = A[sid], B[sid]
    ta, ca, ra = parts(a['raw_log']); tb, cb, rb = parts(b['raw_log'])
    ok = {'points': a['points'] == b['points'], 'summary': a['summary'] == b['summary'],
          'text': ta == tb, 'calls': ca == cb, 'results': ra == rb,
          'tokens': (a.get('prompt_tokens'), a.get('completion_tokens')) == (b.get('prompt_tokens'), b.get('completion_tokens'))}
    for k, v in ok.items():
        same[k] += v
    if not all(ok.values()):
        diffs.append((sid, [k for k, v in ok.items() if not v], a.get('completion_tokens'), b.get('completion_tokens')))
print('scenarios compared:', len(A))
print('identical:', same)
for d in diffs:
    print('differs:', d)
