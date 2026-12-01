"""Compare a regenerated RULER pilot with the committed one, case by case, by prompt hash.

The committed preparation receipt (experiments/2026-11-05-context-quality/runs/prepare-pilot-01/
receipt.json) keeps every case's prompt_sha256 without the prompt. This writes the same public
fields for a regenerated pilot next to them, so a reader sees which cases reproduce byte for
byte and which differ (the essay-based tasks once a page of the corpus was edited). No prompt
is read or copied.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMITTED = ROOT / 'experiments/2026-11-05-context-quality/runs/prepare-pilot-01/receipt.json'
# scripts/synthetic.yaml's type_haystack: essay; every other task's prompt is built from noise,
# needles, word lists or the QA datasets, none of which changed.
ESSAY_TASKS = ('niah_single_2', 'niah_single_3', 'niah_multikey_1', 'niah_multivalue', 'niah_multiquery')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--cache', type=Path, required=True, help='the regenerated pilot cache')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    mine = json.loads((args.cache / 'receipt.json').read_text())
    theirs = json.loads(COMMITTED.read_text())
    assert mine['complete'] and not mine['errors']
    old = {c['id']: c for c in theirs['cases']}
    rows = []
    for case in mine['cases']:
        prior = old[case['id']]
        rows.append({'id': case['id'], 'task': case['task'], 'generator_length': case['generator_length'],
                     'essay_haystack': case['task'] in ESSAY_TASKS,
                     'prompt_sha256': case['prompt_sha256'], 'committed_prompt_sha256': prior['prompt_sha256'],
                     'identical': case['prompt_sha256'] == prior['prompt_sha256'],
                     'prompt_tokens_untemplated': case['prompt_tokens_untemplated'],
                     'committed_prompt_tokens_untemplated': prior['prompt_tokens_untemplated']})
    identical = [r for r in rows if r['identical']]
    non_essay = [r for r in rows if not r['essay_haystack']]
    essay = [r for r in rows if r['essay_haystack']]
    report = {'regenerated_receipt_sha256': hashlib.sha256((args.cache / 'receipt.json').read_bytes()).hexdigest(),
              'corpus': mine.get('corpus'), 'requests_sha256': mine['requests_sha256'],
              'committed_requests_sha256': theirs['requests_sha256'], 'cases': len(rows),
              'identical_prompts': len(identical), 'different_prompts': len(rows) - len(identical),
              'essay_cases': len(essay), 'essay_identical': sum(r['identical'] for r in essay),
              'identical_ids': [r['id'] for r in identical], 'different_ids': [r['id'] for r in rows if not r['identical']],
              'records': rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    assert not args.out.exists()
    args.out.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('records', 'identical_ids', 'different_ids')}))
    print('identical:', report['identical_ids'])


if __name__ == '__main__':
    main()
