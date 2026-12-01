"""RULER pilot through the 524K tier: the committed client's protocol on the cases that fit this site's context.

experiments/2026-11-05-context-quality/evaluate.py has no tier filter and its `full` stage runs all 52 pilot
cases, 13 of them at 978,944 tokens (978,944 + 65,536 output + 4,096 template = 1,048,576, which upstream
served and this site's 716,800 context cannot hold). This driver imports that client and repeats its main()
over the cases whose generator_length is at most --max-generator-length (default 524,288: 39 cases, the 32K,
131K and 524K tiers, in the frozen file's order). Payloads, the pinned grader and the before/after /metrics
snapshots are the client's own; nothing else is added to the receipt except the tiers run and skipped.

  run_ruler_upto_524k.py --url http://192.168.2.23:8000 --cache <pilot> --split pilot \
      --set-dir experiments/2026-12-01-quality-eval-prep/ruler-corpus-2026-12-01 --private <dir> --out <ruler.json>
"""
import argparse
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('ruler_evaluate', HERE.parent / '2026-11-05-context-quality' / 'evaluate.py')
evaluate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluate)


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--split', choices=['pilot', 'heldout'], required=True)
    p.add_argument('--private', type=Path, required=True)
    p.add_argument('--set-dir', type=Path, default=evaluate.HERE)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--url', default='http://127.0.0.1:8001')
    p.add_argument('--model', default='deepseek-v4.1-flash')
    p.add_argument('--max-generator-length', type=int, default=524288)
    args = p.parse_args()
    reference, manifest, cases, identity = evaluate.load_inputs(args.cache, args.split, 'full', args.set_dir)
    skipped = [c['id'] for c in cases if c['generator_length'] > args.max_generator_length]
    cases = [c for c in cases if c['generator_length'] <= args.max_generator_length]
    assert cases, 'no case left under the length limit'
    official = importlib.util.spec_from_file_location('pinned_ruler_grader', args.cache / 'grader.py')
    grader = importlib.util.module_from_spec(official)
    official.loader.exec_module(grader)
    assert not args.out.exists()
    args.private.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {'benchmark': 'RULER project protocol', 'complete': False, 'split': args.split, 'stage': 'full',
              'manifest_sha256': identity, 'full_manifest_sha256': reference['evaluation_sha256'],
              'protocol': manifest['protocol'], 'records': [], 'scope': manifest['scope'],
              'max_generator_length': args.max_generator_length,
              'tiers_run': sorted({c['generator_length'] for c in cases}), 'skipped_out_of_context': skipped}
    before = evaluate.snapshot(args.url, args.out.with_name(args.out.stem + '-metrics-before.txt'))
    for case in cases:
        metric = grader.TASKS[case['family']]['metric_fn']
        row = evaluate.one(args.url, args.model, case, manifest['protocol'], metric, args.private)
        assert row['usage']['prompt_tokens'] + manifest['protocol']['max_tokens'] <= 716800
        report['records'].append(row)
        args.out.write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps({k: row[k] for k in ['id', 'score', 'status', 'seconds']}), flush=True)
    rows = report['records']
    report['wall_seconds'] = max(r['finished'] for r in rows) - min(r['started'] for r in rows)
    report['correct'] = sum(r['correct'] for r in rows)
    report['mean_official_score'] = sum(r['score'] for r in rows) / len(rows)
    report['server_metrics'] = evaluate.finish(args.url, before, len(rows),
                                                args.out.with_name(args.out.stem + '-metrics-after.txt'))
    report['complete'] = True
    args.out.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
