"""Print, for the scenarios named, every assistant turn with more than one requested call: the turn, the calls,
in each run given. Offline."""
import json, re, sys
def load(p):
    d = json.load(open(p)); return {r['scenario_id']: r for r in d['scores']['scenario_results']}
runs = [(name, load(path)) for name, path in (a.split('=', 1) for a in sys.argv[2:])]
for sid in sys.argv[1].split(','):
    print('=====', sid)
    for name, S in runs:
        r = S[sid]; cur = None; out = []
        for line in r['raw_log'].splitlines():
            if line.startswith('assistant_turn_'):
                cur = {'n': len(out) + 1, 'calls': [], 'results': [], 'text': line[15:70]}; out.append(cur)
            elif cur is not None and line.startswith('tool_call='):
                cur['calls'].append(line[10:150])
            elif cur is not None and line.startswith('tool_result='):
                cur['results'].append(line[12:110])
        multi = [x for x in out if len(x['calls']) > 1]
        print('  %s pts=%d turns=%d multi=%s' % (name, r['points'], r['turn_count'], ' | '.join('turn%d: %s' % (x['n'], ' + '.join(x['calls'])) for x in multi) or 'none'))
        for x in multi:
            for c, res in zip(x['calls'], x['results']):
                print('      %s -> %s' % (c[:120], res[:90]))
