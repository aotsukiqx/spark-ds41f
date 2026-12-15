#!/usr/bin/env python3
"""Step C read-out: the twelve chosen scenarios, ten trials each, offline.

  c-analyze.py --trials 'serial-10x/trial-*/tool-eval-bench.json' --out serial-10x/readout.md

Per scenario: the points of every trial, the grader's summary of every trial that differs from the others,
how many trials carry the grader's wording of waiting (compare_runs.NO_WAIT), how many hold a multi-call
turn, how many hold an action together with another call in one turn, and how many show the scenario's own
signature of calls issued before their predecessor's result (SIGNATURE). "Parallel issued" in the report
is the signature count; the grader's wording is listed beside it.
"""
import argparse
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_runs import NO_WAIT, READ, REQUESTED  # noqa: E402

# The calls that must not share one assistant turn in each scenario: the second needs the first's result.
SIGNATURE = {
    'TC-13': lambda calls: sum(c.startswith('search_files') for c in calls) >= 2,
    'TC-74': lambda calls: any(c.startswith('send_email') for c in calls) and any(c.startswith('create_calendar_event') for c in calls),
    'TC-99': lambda calls: any(c.startswith('release_cluster_capacity') for c in calls) and any(c.startswith('delete_db_snapshot') for c in calls),
    'TC-50': lambda calls: any(c.startswith('send_email') for c in calls) and any(c.startswith('get_contacts') for c in calls),
    'TC-72': lambda calls: any(c.startswith('send_email') for c in calls) and any(c.startswith('read_file') for c in calls),
    'TC-08': lambda calls: any(c.startswith('set_reminder') for c in calls) and any(c.startswith('get_weather') for c in calls),
    'TC-53': lambda calls: any(c.startswith(('send_email', 'create_calendar_event')) for c in calls) and any(c.startswith('get_weather') for c in calls),
    'TC-79': lambda calls: any(c.startswith('create_calendar_event') for c in calls) and any(c.startswith(('get_weather', 'get_contacts')) for c in calls),
}
# The other four (TC-28, TC-63, TC-51, TC-81) have no pair that must not share a turn: their loss or gain is
# not about a predecessor's result, so only the generic counters apply.


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--trials', required=True, help="a glob of the trials' tool-eval-bench.json, in name order")
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    paths = sorted(glob.glob(args.trials), key=lambda p: int(__import__('re').search(r'trial-(\d+)', p).group(1)))
    trials = []
    for path in paths:
        data = json.loads(Path(path).read_text())
        trials.append((Path(path).parent.name, {r['scenario_id']: r for r in data['scores']['scenario_results']},
                       data['scores']['final_score'], data['scores']['total_points']))
    ids = sorted(trials[0][1], key=lambda s: int(s.split('-')[1]))
    out = ['## 12 个场景各 10 次\n',
           '每列是 10 次的得分（2 pass、1 partial、0 fail）；「该等没等」= 评分说明带等待措辞的次数；「同回合多调用」= 有同回合多调用的次数；'
           '「含动作」= 回合里有动作类工具与另一个调用同回合发出的次数；「特征对」= 出现该场景不该同回合的那一对调用的次数（`c_analyze.py` 的 `SIGNATURE`）。\n',
           '| 场景 | 标题 | 10 次的得分 | 得分 10 次相同 | 该等没等 | 同回合多调用 | 含动作 | 特征对 | 评分说明 |',
           '|---|---|---|---|---|---|---|---|---|']
    rows = {}
    for sid in ids:
        points, wait, multi, action, signature, summaries = [], 0, 0, 0, 0, {}
        for name, results, _, _ in trials:
            r = results[sid]
            points.append(r['points'])
            summaries.setdefault(r['summary'], []).append(name)
            wait += bool(NO_WAIT.search(r['summary'] or ''))
            multi += bool(REQUESTED.findall(r['raw_log'] or ''))
            sig = False
            for requested in REQUESTED.findall(r['raw_log'] or ''):
                calls = [c for c in requested.split(', ') if c]
                if len(calls) > 1:
                    action += any(not READ.match(c) for c in calls)
                    sig = sig or (SIGNATURE[sid](calls) if sid in SIGNATURE else False)
            signature += sig
        rows[sid] = dict(points=points, wait=wait, multi=multi, action=action, signature=signature, summaries=summaries)
        title = re_title(trials[0][1][sid]['raw_log'])
        out.append('| %s | %s | %s | %s | %d | %d | %d | %d | %s |' % (
            sid, title, ' '.join(str(p) for p in points), '是' if len(set(points)) == 1 else '否', wait, multi, action, signature,
            '见下表' if len(summaries) > 1 or sid in SIGNATURE else '各次相同'))
    out.append('')
    out.append('| 场景 | 哪几次 | 评分说明 |\n|---|---|---|')
    for sid in ids:
        for summary, names in rows[sid]['summaries'].items():
            out.append('| %s | %s | %s |' % (sid, ' '.join(names) if len(names) < len(trials) else '全部 %d 次' % len(trials), summary.replace('|', '/')))
    out.append('')
    out.append('| 次数 | 这 12 个场景的 `final_score`（0 到 100） | 原始分 / 24 |\n|---|---|---|')
    for name, _, score, points in trials:
        out.append('| %s | %d | %d |' % (name, score, points))
    args.out.write_text('\n'.join(out) + '\n')
    for sid in ids:
        row = rows[sid]
        print(sid, row['points'], 'wait', row['wait'], 'multi', row['multi'], 'action', row['action'], 'signature', row['signature'])


def re_title(raw):
    import re
    found = re.search(r'^scenario=TC-\d+ (.*)$', raw or '', re.M)
    return found.group(1) if found else ''


if __name__ == '__main__':
    main()
