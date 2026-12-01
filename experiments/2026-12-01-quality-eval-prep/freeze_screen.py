"""Freeze the lean RULER screen (13 tasks at 32K and 131K, 26 cases) over a regenerated pilot.

experiments/2026-11-05-context-quality/screen.set.json names the committed pilot's evaluation
hash as its parent. A pilot generated from a corpus the lock does not know (fetch_ruler_assets.py
--accept-corpus-drift) has another hash, so its screen is frozen here: the same 26 ids in the
same order, checked against the regenerated requests, with the committed screen's parent recorded
as the one it replaces. evaluate.py takes the directory holding both set files as --set-dir.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path

sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--cache', type=Path, required=True, help='the regenerated, frozen pilot cache')
    parser.add_argument('--from-screen', type=Path, required=True, help='the committed screen.set.json whose ids are kept')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    parent = json.loads(args.from_screen.read_text())
    manifest = json.loads((args.cache / 'evaluation.json').read_text())
    ids = [json.loads(line)['id'] for line in (args.cache / 'requests.jsonl').read_text().splitlines()]
    assert [i for i in ids if i in set(parent['ids'])] == parent['ids'], 'the regenerated pilot does not carry the screen ids in order'
    assert sha(args.cache / 'grader.py') == parent['grader_sha256'], 'the official grader differs from the committed screen'
    assert sha(args.cache / 'requests.jsonl') == manifest['requests_sha256']
    out = {'split': 'pilot', 'parent_evaluation_sha256': sha(args.cache / 'evaluation.json'),
           'parent_requests_sha256': manifest['requests_sha256'], 'grader_sha256': parent['grader_sha256'],
           'selection': parent['selection'], 'ids': parent['ids'], 'case_count': len(parent['ids']),
           'model_outputs_seen': 0,
           'replaces_parent_evaluation_sha256': parent['parent_evaluation_sha256'],
           'replaces_parent_requests_sha256': parent['parent_requests_sha256'],
           'corpus': manifest.get('corpus', {}),
           'frozen_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'scope': parent['scope'] + '; same ids over a pilot generated from a corpus the lock does not know'}
    assert not args.out.exists()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + '\n')
    print(args.out.read_text())


if __name__ == '__main__':
    main()
