"""Fetch the pinned RULER inputs on a CPU with network, verifying every artifact against the lock.

Writes, under --assets: inputs/squad.json, inputs/hotpotqa.json, inputs/PaulGrahamEssays.json and
nltk-data/tokenizers/{punkt,punkt_tab}.zip, each checked against experiments/2026-11-05-context-quality/
ruler.lock.json. The essay corpus is built by the official downloader's parser over the 218 URLs
of its list (paulgraham.com over HTTPS, as the first preparation did). paulgraham.com stamps a
build time into an HTML comment at the end of every page, so a raw page's bytes differ from
fetch to fetch and from the per-URL hashes in runs/assets-01/essays.json; the comment is outside
the <font> tag the parser keeps, so the concatenated corpus is what the lock checks. Pages get
edited (on 2026-12-01 four paulgraham.com essays differ from the recorded byte counts), and a
corpus that does not hash to the lock's exits 1: the frozen RULER prompts cannot be reproduced
from a changed corpus. --accept-corpus-drift keeps such a corpus and exits 0; the RULER cases
generated from it are then frozen as their own set by prepare.sh, never as the committed one.
The corpus is also copied into the RULER checkout, where its generators read it (an untracked
file; the checkout stays clean for git diff).
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import time
import urllib.request

import html2text
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
QUALITY = ROOT / 'experiments/2026-11-05-context-quality'
LOCK = json.loads((QUALITY / 'ruler.lock.json').read_text())
RECORDED = json.loads((QUALITY / 'runs/assets-01/essays.json').read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fetch(url, expected=None, attempts=5):
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'spark-ds41f-quality-eval-prep'})
            with urllib.request.urlopen(request, timeout=120) as response:
                data = response.read()
            if expected and sha(data) != expected:
                raise ValueError(f'{url}: hash mismatch, got {sha(data)}')
            return data
        except Exception as error:  # a reset or a timeout is retried on the same canonical URL
            print(json.dumps({'url': url, 'attempt': attempt + 1, 'error': str(error)[:160]}), flush=True)
            if attempt + 1 == attempts:
                raise
            time.sleep(3 * (attempt + 1))


def artifact(name, data, recorded, accept_drift=False):
    """Write one locked input; a hash the lock does not know is an error unless drift is accepted."""
    expected = LOCK['data_artifacts'][name]
    digest = sha(data)
    passed = digest == expected['sha256'] and len(data) == expected['bytes']
    path = args.assets / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    recorded[name] = {'bytes': len(data), 'sha256': digest, 'lock_sha256': expected['sha256'], 'passed': passed}
    print(json.dumps({'artifact': name, **recorded[name]}), flush=True)
    if not passed and not accept_drift:
        raise ValueError(f'{name}: got {len(data)} bytes {digest}, lock says {expected["bytes"]} {expected["sha256"]}')
    return passed


def essays(recorded):
    """The official download_paulgraham_essay.py with HTTPS for paulgraham.com and a timeout."""
    source = args.source / 'scripts/data/synthetic/json'
    urls = [line.strip() for line in (source / 'PaulGrahamEssays_URLs.txt').read_text().splitlines() if line.strip()]
    known = {row['url']: row for row in RECORDED['downloads']}
    assert len(urls) == len(known), (len(urls), len(known))
    handler = html2text.HTML2Text()
    handler.ignore_images = True
    handler.ignore_tables = True
    handler.escape_all = True
    handler.reference_links = False
    texts = []
    downloads = []
    for index, url in enumerate(urls):
        requested = url.replace('http://www.paulgraham.com', 'https://www.paulgraham.com')
        raw = fetch(requested)
        if '.html' in url:
            content = raw.decode('unicode_escape', 'utf-8')
            parsed = handler.handle(str(BeautifulSoup(content, 'html.parser').find('font')))
        else:
            parsed = raw.decode('utf-8')
        downloads.append({'url': url, 'requested_url': requested, 'bytes': len(raw), 'sha256': sha(raw),
                          'recorded_sha256': known[url]['sha256'], 'bytes_match_record': len(raw) == known[url]['bytes']})
        texts.append(parsed)
        if index % 40 == 39:
            print(json.dumps({'essays': index + 1, 'of': len(urls)}), flush=True)
    recorded['essays'] = {'pages': len(downloads), 'raw_bytes_match_record': sum(d['bytes_match_record'] for d in downloads),
                          'downloads': downloads}
    buffer = io.StringIO()
    json.dump({'text': ''.join(texts)}, buffer)  # the official script's json.dump({"text": text}, f)
    return buffer.getvalue().encode()


def main():
    global args
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True, help='the NVIDIA/RULER checkout at the locked revision')
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--accept-corpus-drift', action='store_true',
                        help='keep a corpus whose hash differs from the lock (exit 0); the RULER cases '
                             'generated from it are frozen as their own set, not as the committed one')
    args = parser.parse_args()
    recorded = {'at': time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime()), 'artifacts': {}, 'errors': []}
    try:
        for name in ('inputs/squad.json', 'inputs/hotpotqa.json', 'nltk-data/tokenizers/punkt.zip',
                     'nltk-data/tokenizers/punkt_tab.zip'):
            artifact(name, fetch(LOCK['data_artifacts'][name]['url']), recorded['artifacts'])
        corpus = essays(recorded)
        recorded['corpus_matches_lock'] = artifact('inputs/PaulGrahamEssays.json', corpus, recorded['artifacts'],
                                                   args.accept_corpus_drift)
        # RULER's generators read their inputs beside their scripts, not from --assets.
        json_dir = args.source / 'scripts/data/synthetic/json'
        for name in ('PaulGrahamEssays.json', 'squad.json', 'hotpotqa.json'):
            shutil.copyfile(args.assets / 'inputs' / name, json_dir / name)
        recorded['checkout_inputs'] = sorted(p.name for p in json_dir.iterdir() if p.suffix == '.json')
        recorded['complete'] = True
    except Exception as error:
        recorded['errors'].append({'type': type(error).__name__, 'message': str(error)[:500]})
        raise
    finally:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(recorded, indent=2) + '\n')


if __name__ == '__main__':
    main()
