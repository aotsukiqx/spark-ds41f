"""Build this site's full LongBench v2 request file from the pinned dataset, with its scope record.

  build_full.py --cache CACHE --data data.json --out .work/longbench-full/full-requests.jsonl \
                --record experiments/2026-12-05-longbench-full/selection-full.json

The 12-01 run answered the frozen pilot of 12 questions. This renders every question of the pinned
dataset (503; `data.json` at the sha256 in sources.lock.json) with the same pinned 0-shot template and
keeps the ones this site's context holds untruncated: the catalog's token count of the rendered prompt,
plus the chat template's --template-tokens, plus the protocol's 65,536 max tokens, within
--max-model-len. The others are listed as out of scope with their token counts. The order is the
dataset's own. Every rendered prompt is checked against the catalog's hash, and the 57 questions the
frozen pilot and held-out files hold are checked byte for byte against those files, so the full set
carries the 12-01 prompts unchanged.

The request file is large and stays out of Git; the record names it by sha256 and lists every question
in scope with its metadata, so run_full.py verifies what it sends.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/2026-11-05-answer-quality'))
from prepare import LOCK, digest, prompt, template  # noqa: E402

FIELDS = ('id', 'domain', 'difficulty', 'benchmark_length', 'prompt_tokens_untemplated', 'prompt_sha256', 'context_sha256')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--cache', type=Path, required=True, help='the frozen policy-65536-v1 cache directory')
    parser.add_argument('--data', type=Path, required=True, help="the dataset's data.json")
    parser.add_argument('--out', type=Path, required=True, help='the request file to write')
    parser.add_argument('--record', type=Path, required=True, help='the scope record to write')
    parser.add_argument('--max-model-len', type=int, default=716800, help="the serving API's context, tokens")
    parser.add_argument('--template-tokens', type=int, default=30,
                        help='tokens the chat template adds around the prompt (12-01: usage.prompt_tokens '
                             'minus prompt_tokens_untemplated is 30 on all twelve receipts)')
    args = parser.parse_args()

    assert digest(args.data) == LOCK['dataset']['sha256'], 'data.json is not the pinned dataset'
    assert digest(args.cache / 'selection.json') == LOCK['selection_sha256'], 'selection differs from the lock'
    selection = json.loads((args.cache / 'selection.json').read_text())
    catalog = json.loads((args.cache / 'catalog.json').read_text())
    assert hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest() == selection['catalog_sha256'], \
        'catalog differs from the frozen selection'
    frozen = {}
    for split in ('pilot', 'heldout'):
        path = args.cache / (split + '-requests.jsonl')
        assert digest(path) == selection['artifact_sha256'][path.name], str(path)
        for line in path.read_text().splitlines():
            row = json.loads(line)
            frozen[row['id']] = (split, row['prompt'])
    assert set(frozen) == set(selection['pilot']) | set(selection['heldout'])

    spec = LOCK['protocol']
    bound = args.max_model_len - spec['max_tokens'] - args.template_tokens
    data = {item['_id']: item for item in json.loads(args.data.read_text())}
    assert set(data) == {row['id'] for row in catalog} and len(catalog) == 503, 'dataset and catalog differ'
    text = template(args.cache)

    questions, excluded, sha = [], [], hashlib.sha256()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('wb') as out:
        for row in catalog:
            rendered = prompt(data[row['id']], text)
            assert hashlib.sha256(rendered.encode()).hexdigest() == row['prompt_sha256'], row['id']
            if row['id'] in frozen:
                assert rendered == frozen[row['id']][1], row['id'] + ' differs from the frozen request file'
            entry = {key: row[key] for key in FIELDS}
            if row['prompt_tokens_untemplated'] > bound:
                excluded.append(entry)
                continue
            entry['split'] = frozen[row['id']][0] if row['id'] in frozen else 'other'
            questions.append(entry)
            line = json.dumps(dict(row, prompt=rendered, answer=data[row['id']]['answer'])) + '\n'
            out.write(line.encode())
            sha.update(line.encode())

    record = {
        'benchmark': 'LongBench v2', 'dataset_sha256': LOCK['dataset']['sha256'], 'dataset_revision': LOCK['dataset']['revision'],
        'source_revision': LOCK['revision'], 'template_sha256': LOCK['files']['prompts/0shot.txt'],
        'frozen_selection_sha256': LOCK['selection_sha256'], 'catalog_sha256': selection['catalog_sha256'],
        'protocol': spec,
        'max_model_len': args.max_model_len, 'template_tokens': args.template_tokens, 'prompt_tokens_bound': bound,
        'scope': 'every question of the dataset whose rendered prompt, the chat template and the protocol\'s max '
                 'tokens fit max_model_len; no truncation; the dataset\'s own order',
        'counts': {'dataset': len(catalog), 'in_scope': len(questions), 'out_of_scope': len(excluded),
                   **Counter(q['split'] for q in questions)},
        'artifact': {'path': str(args.out.relative_to(ROOT)) if args.out.is_relative_to(ROOT) else str(args.out),
                     'sha256': sha.hexdigest(), 'bytes': args.out.stat().st_size, 'rows': len(questions)},
        'questions': questions, 'out_of_scope': excluded}
    args.record.parent.mkdir(parents=True, exist_ok=True)
    args.record.write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({'counts': record['counts'], 'artifact': record['artifact'], 'prompt_tokens_bound': bound,
                      'in_scope_prompt_tokens': sum(q['prompt_tokens_untemplated'] for q in questions),
                      'out_of_scope_prompt_tokens': sum(q['prompt_tokens_untemplated'] for q in excluded)}))


if __name__ == '__main__':
    main()
