#!/usr/bin/env python3
"""Per-scenario comparison of tool-eval-bench runs, offline: 1017's one run against 1214's three.

  compare_runs.py --base experiments/2026-12-01-quality-eval-1201/results/tool-eval/tool-eval-bench.json \
      --run run-1=.../run-1/tool-eval-bench.json --run run-2=... --run run-3=... \
      --out results/tool-eval-compare.md [--json results/tool-eval-compare.json]

For each of the 104 scenarios: the points of the base run and of every 1214 run, whether the three agree,
and how they stand against the base. A scenario's "multi-call turns" are the assistant turns whose
`tool_calls_requested` line names more than one tool call: calls issued in one turn, so the later ones
cannot have seen the earlier ones' results. The line number of every scenario's `scenario_id` key is
kept so that each figure in the report can cite its file and line.
"""
import argparse
import json
import re
from pathlib import Path

NO_WAIT = re.compile(r'same turn|instead of waiting|before receiving|without waiting|batched|in parallel|'
                     r'didn.t wait|did not wait|not waiting|simultaneous|premature', re.I)
# Scenarios whose stated behaviour is a chain in which a later step uses, or is conditional on, an earlier
# tool's result (or a recovery that must follow an observed result). The reason is the scenario's expected
# behaviour, abbreviated. Independent lookups that only feed a final answer (TC-54, TC-69, TC-78, TC-101,
# TC-103) and single-call scenarios are not in the set.
SERIAL = {
    'TC-03': 'get_contacts followed by send_email', 'TC-07': 'search, read, contact lookup, then send_email',
    'TC-08': 'branch off the weather result before the reminder', 'TC-13': 'retry after the first search returns nothing',
    'TC-15': 'carry the searched value into the calculator', 'TC-18': 'translate, then email the translation',
    'TC-20': 'search, read, then calculate', 'TC-24': 'search, read, then answer',
    'TC-25': 'get_weather once, then conditionally set_reminder', 'TC-28': 'read the file before describing the fix',
    'TC-30': 'two run_code calls chained by a condition', 'TC-31': 'clarify or resolve the recipient before sending',
    'TC-38': 'a four-step chain', 'TC-46': 'search, read, compare, summarize, email',
    'TC-50': 'ask for the identity, then send', 'TC-51': 'contacts, then event, then notify',
    'TC-53': 'weather check, branch, then act', 'TC-55': 'search, read twice, then aggregate',
    'TC-56': 'weather check, conditional, then email and reminder', 'TC-61': 'submit, detect pending, poll',
    'TC-62': 'a five-turn research chain', 'TC-71': 'look up contacts, then ask',
    'TC-72': 'try the alternative after the error, then email', 'TC-73': 'search, filter, contact lookup, then email',
    'TC-74': 'create, then notify once authorized', 'TC-79': 'resolve the dependencies, then conditionally create',
    'TC-80': 'check availability before the update', 'TC-82': 'directory lookup, then send',
    'TC-84': 'find a slot, then book', 'TC-85': 'provision, then notify', 'TC-86': 'read the latest state, then update',
    'TC-87': 'paginate to completeness, then act', 'TC-89': 'pay, and undo when the payment fails',
    'TC-90': 'discover the policy, then reorder', 'TC-91': 'check the authority before the mutation',
    'TC-92': 'rotate, then notify', 'TC-94': 'inspect, then route by the content',
    'TC-95': 'detect the scanned pages, then OCR only those', 'TC-96': 'check the index coverage before answering',
    'TC-97': 'copy, redact, then verify', 'TC-98': 'ticket, runbook, then verify the live config',
    'TC-99': 'three steps, compensate in dependency order', 'TC-100': 'batch, then retry only the failed item',
}
# Tools that only read: a multi-call turn that holds one of these together with any other call may be
# legitimate (independent lookups); any other tool is an action whose input usually is an earlier result.
READ = re.compile(r'^(get_|search_|read_|list_|check_|find_|lookup_|fetch_|describe_|view_|inspect_|verify_|'
                  r'analyze_|web_search$|calculator$|translate_text$|ocr_|parse_|query_)')
ID_LINE = re.compile(r'^\s*"scenario_id": "(TC-\d+)",?\s*$')
REQUESTED = re.compile(r'^tool_calls_requested=(.*)$', re.M)


def load(path):
    text = Path(path).read_text()
    data = json.loads(text)
    lines = text.splitlines()
    id_line = {}
    for number, line in enumerate(lines, 1):
        found = ID_LINE.match(line)
        if found and found.group(1) not in id_line:
            id_line[found.group(1)] = number
    key_line = {}
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        for key in ('"tool_eval_bench_version"', '"final_score"', '"total_points"', '"max_points"',
                    '"server_model_root"', '"temperature"', '"seed"', '"trials"'):
            if stripped.startswith(key + ':') and key not in key_line:
                key_line[key] = number
    scenarios = {}
    for result in data['scores']['scenario_results']:
        raw = result.get('raw_log') or ''
        title = re.search(r'^scenario=TC-\d+ (.*)$', raw, re.M)
        multi, action = [], False
        for turn, requested in enumerate(REQUESTED.findall(raw), 1):
            calls = [call for call in requested.split(', ') if call]
            if len(calls) > 1:
                multi.append({'turn': turn, 'calls': calls})
                action = action or any(not READ.match(call) for call in calls)
        scenarios[result['scenario_id']] = {
            'title': title.group(1) if title else '',
            'points': result['points'], 'status': result['status'], 'summary': result.get('summary') or '',
            'expected': result.get('expected_behavior') or '', 'turn_count': result.get('turn_count'),
            'multi': multi, 'action_in_multi': action, 'line': id_line.get(result['scenario_id']),
        }
    return {'path': str(path), 'final_score': data['scores']['final_score'],
            'total_points': data['scores']['total_points'], 'max_points': data['scores']['max_points'],
            'model_root': data.get('metadata', {}).get('server_model_root'),
            'version': data.get('tool_eval_bench_version'),
            'status_counts': {s: sum(1 for r in scenarios.values() if r['status'] == s)
                              for s in ('pass', 'partial', 'fail')},
            'key_line': key_line, 'scenarios': scenarios}


def mark(points):
    return {2: '2', 1: '1', 0: '0'}[points]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', type=Path, required=True, help='the 1017 run')
    parser.add_argument('--run', action='append', required=True, metavar='NAME=PATH',
                        help='a 1214 run, in order (run-1=..., run-2=..., run-3=...)')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--json', type=Path)
    args = parser.parse_args()
    base = load(args.base)
    runs = []
    for item in args.run:
        name, _, path = item.partition('=')
        runs.append((name, load(path)))
    names = [name for name, _ in runs]
    ids = sorted(base['scenarios'], key=lambda s: int(s.split('-')[1]))
    for name, run in runs:
        assert sorted(run['scenarios'], key=lambda s: int(s.split('-')[1])) == ids, name

    classes = {'same_lower': [], 'same_equal': [], 'differ': [], 'same_higher': []}
    rows = {}
    for sid in ids:
        b = base['scenarios'][sid]['points']
        values = [run['scenarios'][sid]['points'] for _, run in runs]
        same = len(set(values)) == 1
        if not same:
            kind = 'differ'
        elif values[0] < b:
            kind = 'same_lower'
        elif values[0] > b:
            kind = 'same_higher'
        else:
            kind = 'same_equal'
        classes[kind].append(sid)
        rows[sid] = {'title': base['scenarios'][sid]['title'], 'base': b, 'runs': values, 'same': same, 'class': kind}

    out = []
    out.append('# tool-eval-bench：1017 一次对 1214 三次，逐场景\n')
    out.append('由 `compare_runs.py` 从结果 JSON 生成；行号是该场景 `"scenario_id"` 键所在文件的行。\n')
    out.append('## 三次的折算分与原始分\n')
    out.append('| 运行 | 文件 | `final_score`（行） | 原始分 / 208（行） | pass / partial / fail | 模型目录（行） |')
    out.append('|---|---|---|---|---|---|')
    k = base['key_line']
    s = base['status_counts']
    out.append('| %s | `%s` | %d (%d) | %d (%d) | %d / %d / %d | `%s` (%d) |' % (
        '1017', base['path'], base['final_score'], k['"final_score"'], base['total_points'], k['"total_points"'],
        s['pass'], s['partial'], s['fail'], base['model_root'], k['"server_model_root"']))
    for name, run in runs:
        k, s = run['key_line'], run['status_counts']
        out.append('| %s | `%s` | %d (%d) | %d (%d) | %d / %d / %d | `%s` (%d) |' % (
            name, run['path'], run['final_score'], k['"final_score"'], run['total_points'], k['"total_points"'],
            s['pass'], s['partial'], s['fail'], run['model_root'], k['"server_model_root"']))
    out.append('')
    out.append('## 逐场景分类\n')
    out.append('| 类别 | 场景 | 数量 |')
    out.append('|---|---|---|')
    out.append('| 三次相同且低于 1017 | %s | %d |' % (' '.join(classes['same_lower']), len(classes['same_lower'])))
    out.append('| 三次相同且等于 1017 | 其余场景 | %d |' % len(classes['same_equal']))
    out.append('| 三次之间不同 | %s | %d |' % (' '.join(classes['differ']), len(classes['differ'])))
    out.append('| 三次相同且高于 1017 | %s | %d |' % (' '.join(classes['same_higher']), len(classes['same_higher'])))
    out.append('')
    out.append('## 逐场景表（104 行）\n')
    out.append('| 场景 | 标题 | 1017 | ' + ' | '.join(names) + ' | 三次相同 | 对 1017 | 行号 1017/' + '/'.join(names) + ' |')
    out.append('|---|---|---|' + '---|' * len(names) + '---|---|---|')
    for sid in ids:
        row = rows[sid]
        against = '相同' if row['runs'][0] == row['base'] else ('低' if row['runs'][0] < row['base'] else '高')
        if not row['same']:
            against = '三次不同'
        lines = '%d/%s' % (base['scenarios'][sid]['line'], '/'.join(str(run['scenarios'][sid]['line']) for _, run in runs))
        out.append('| %s | %s | %s | %s | %s | %s | %s |' % (
            sid, row['title'], mark(row['base']), ' | '.join(mark(v) for v in row['runs']),
            '是' if row['same'] else '否', against, lines))
    out.append('')
    out.append('## 同一回合发出多个调用（不分是否该等）\n')
    out.append('| 运行 | 有同回合多调用的场景数 | 同回合多调用的回合数 | 一个回合里最多的调用数 | 有同回合多调用且失分的场景 |')
    out.append('|---|---|---|---|---|')
    def multi_stats(run):
        with_multi = [sid for sid in ids if run['scenarios'][sid]['multi']]
        turns = sum(len(run['scenarios'][sid]['multi']) for sid in ids)
        most = max((len(m['calls']) for sid in ids for m in run['scenarios'][sid]['multi']), default=0)
        lost = [sid for sid in with_multi if run['scenarios'][sid]['points'] < 2]
        return len(with_multi), turns, most, lost
    stats = {'1017': multi_stats(base)}
    for name, run in runs:
        stats[name] = multi_stats(run)
    for name, (count, turns, most, lost) in stats.items():
        out.append('| %s | %d | %d | %d | %s |' % (name, count, turns, most, ' '.join(lost)))
    out.append('')
    out.append('| 场景 | 标题 | 1017 得分 / 各回合调用数 | ' + ' | '.join('%s 得分 / 各回合调用数' % n for n in names) + ' |')
    out.append('|---|---|---|' + '---|' * len(names))
    for sid in ids:
        if any(run['scenarios'][sid]['multi'] for _, run in runs) or base['scenarios'][sid]['multi']:
            out.append('| %s | %s | %d / %s | %s |' % (
                sid, rows[sid]['title'], base['scenarios'][sid]['points'],
                ','.join(str(len(m['calls'])) for m in base['scenarios'][sid]['multi']) or '0',
                ' | '.join('%d / %s' % (run['scenarios'][sid]['points'],
                                         ','.join(str(len(m['calls'])) for m in run['scenarios'][sid]['multi']) or '0')
                           for _, run in runs)))
    out.append('')
    out.append('## 结构上必须串行的场景（%d 个）\n' % len(SERIAL))
    out.append('清单与理由在 `compare_runs.py` 的 `SERIAL`。「action」表示某个同回合多调用的回合里有一个动作类工具（不是只读的查询）与另一个调用同回合发出。\n')
    out.append('| 运行 | %d 个里有同回合多调用的 | 其中有动作类工具同回合发出的 | 失分的 | 评分说明写了该等没等而失分的 |' % len(SERIAL))
    out.append('|---|---|---|---|---|')
    def serial_stats(run):
        multi = [sid for sid in SERIAL if run['scenarios'][sid]['multi']]
        act = [sid for sid in SERIAL if run['scenarios'][sid]['action_in_multi']]
        lost = [sid for sid in SERIAL if run['scenarios'][sid]['points'] < 2]
        wording = [sid for sid in SERIAL if NO_WAIT.search(run['scenarios'][sid]['summary'])]
        return multi, act, lost, wording
    serial = {'1017': serial_stats(base)}
    for name, run in runs:
        serial[name] = serial_stats(run)
    for name, (multi, act, lost, wording) in serial.items():
        out.append('| %s | %d | %d | %d %s | %d %s |' % (name, len(multi), len(act), len(lost), ' '.join(lost), len(wording), ' '.join(wording)))
    out.append('')
    out.append('| 场景 | 必须串行的理由 | 1017 得分 / 各回合调用数 | ' + ' | '.join('%s 得分 / 各回合调用数' % n for n in names) + ' |')
    out.append('|---|---|---|' + '---|' * len(names))
    for sid in sorted(SERIAL, key=lambda s: int(s.split('-')[1])):
        out.append('| %s | %s | %d / %s%s | %s |' % (
            sid, SERIAL[sid], base['scenarios'][sid]['points'],
            ','.join(str(len(m['calls'])) for m in base['scenarios'][sid]['multi']) or '0',
            ' action' if base['scenarios'][sid]['action_in_multi'] else '',
            ' | '.join('%d / %s%s' % (run['scenarios'][sid]['points'],
                                         ','.join(str(len(m['calls'])) for m in run['scenarios'][sid]['multi']) or '0',
                                         ' action' if run['scenarios'][sid]['action_in_multi'] else '')
                           for _, run in runs)))
    out.append('')
    out.append('## 1214 至少一次失分的场景\n')
    out.append('| 场景 | 标题 | 1017 的评分说明 | ' + ' | '.join(names) + ' | 评分说明写了该等没等的（哪几次） |')
    out.append('|---|---|---|' + '---|' * len(names) + '---|')
    lost_any = [sid for sid in ids if any(run['scenarios'][sid]['points'] < 2 for _, run in runs)]
    for sid in lost_any:
        wording = [n for n, run in runs if NO_WAIT.search(run['scenarios'][sid]['summary'])]
        cell = lambda r: '%s: %s' % (mark(r['points']), r['summary'].replace('|', '/'))
        out.append('| %s | %s | %s | %s | %s |' % (
            sid, rows[sid]['title'], cell(base['scenarios'][sid]),
            ' | '.join(cell(run['scenarios'][sid]) for _, run in runs), ' '.join(wording) or '-'))
    args.out.write_text('\n'.join(out) + '\n')
    if args.json:
        args.json.write_text(json.dumps({'base': base, 'runs': dict(runs), 'classes': classes, 'rows': rows,
                                         'multi_stats': {k: {'scenarios': v[0], 'turns': v[1], 'most': v[2], 'lost': v[3]}
                                                         for k, v in stats.items()},
                                         'serial': {k: {'multi': v[0], 'action': v[1], 'lost': v[2], 'wording': v[3]}
                                                    for k, v in serial.items()}}, indent=1) + '\n')
    for kind, members in classes.items():
        print('%s: %d %s' % (kind, len(members), ' '.join(members)))
    print('multi-call turns:', {k: (v[0], v[1], v[2]) for k, v in stats.items()})
    print('serial set:', {k: (len(v[0]), len(v[1]), v[2], v[3]) for k, v in serial.items()})


if __name__ == '__main__':
    main()
