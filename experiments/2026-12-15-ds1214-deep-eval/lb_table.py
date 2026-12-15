#!/usr/bin/env python3
"""The LongBench v2 full-set tables, 1214 beside 1017, offline.

  lb_table.py --base experiments/2026-12-05-longbench-full/results/summary.json --run longbench/results/summary.json --out longbench/tables.md

Both summaries come from summarize_full.py (the 12-05 one as committed, tonight's as written after the run),
so every row is the same computation on the two receipts files.
"""
import argparse
import json
from pathlib import Path


def pct(correct, n):
    return 100.0 * correct / n


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    base = json.loads(args.base.read_text())['score']
    run = json.loads(args.run.read_text())['score']
    out = []
    out.append('| By domain | Questions | 1017 right | 1017 accuracy | 1214 right | 1214 accuracy | 1214 − 1017 (points) |')
    out.append('|---|---|---|---|---|---|---|')
    order = ['Single-Document QA', 'Multi-Document QA', 'Long In-context Learning', 'Long-dialogue History Understanding',
             'Long Structured Data Understanding', 'Code Repository Understanding']
    for name in order:
        b, r = base['by_domain'][name], run['by_domain'][name]
        out.append('| %s | %d / %d | %d | %.1f %% | %d | %.1f %% | %+.1f |' % (
            name, b['n'], r['n'], b['correct'], pct(b['correct'], b['n']), r['correct'], pct(r['correct'], r['n']),
            pct(r['correct'], r['n']) - pct(b['correct'], b['n'])))
    out.append('| **All** | %d / %d | **%d** | %.1f %% | **%d** | %.1f %% | %+.1f |' % (
        base['answered'], run['answered'], base['correct'], pct(base['correct'], base['answered']), run['correct'], pct(run['correct'], run['answered']),
        pct(run['correct'], run['answered']) - pct(base['correct'], base['answered'])))
    out.append('')
    for key, title, order2 in (('by_difficulty', 'difficulty', ['easy', 'hard']),
                               ('by_length', 'length class', ['short', 'medium', 'long']),
                               ('by_token_bin', 'prompt tokens', None),
                               ('by_split', 'split', ['pilot', 'heldout', 'other'])):
        out.append('| By %s | Questions | 1017 right | 1017 accuracy | 1214 right | 1214 accuracy |' % title)
        out.append('|---|---|---|---|---|---|')
        names = order2 or sorted(set(base[key]) | set(run[key]), key=lambda s: int(''.join(c for c in s if c.isdigit()) or 0))
        for name in names:
            b, r = base[key].get(name), run[key].get(name)
            if not b or not r:
                continue
            out.append('| %s | %d / %d | %d | %.1f %% | %d | %.1f %% |' % (
                name, b['n'], r['n'], b['correct'], pct(b['correct'], b['n']), r['correct'], pct(r['correct'], r['n'])))
        out.append('')
    out.append('| Statuses | 1017 | 1214 |')
    out.append('|---|---|---|')
    for name in sorted(set(base['statuses']) | set(run['statuses'])):
        out.append('| %s | %d | %d |' % (name, base['statuses'].get(name, 0), run['statuses'].get(name, 0)))
    out.append('')
    args.out.write_text('\n'.join(out) + '\n')
    print('\n'.join(out))


if __name__ == '__main__':
    main()
