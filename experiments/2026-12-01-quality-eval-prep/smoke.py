"""Smoke the four quality-eval harnesses against mock_endpoint.py: request to score, no GPU, no cluster.

Each eval runs its committed client end to end against the loopback mock and the receipt is
checked against what the scripted answers must score. A harness that cannot reach its score, or
a score the script does not explain, exits 1. The run needs the caches that prepare.sh builds
under --work; nothing here opens the serving API.

  longbench   answer-quality/evaluate.py on the pilot split: gold answers score 12/12, a fixed
              non-answer scores 0/12 with every record unparsed-final
  ruler       context-quality/evaluate.py on the screen stage: gold answers score 26/26, a fixed
              non-answer 0/26
  evalplus    generate_code.py on canonical programs, then code_quality.py grade in the CPU
              container: 163/164 (HumanEval/32's own reference fails two of its plus tests); and
              the 1107 receipt's recorded samples grade to exactly the 1107 grade, task by task
  tool-eval   tool-eval-bench run on TC-01 (scripted to pass) and TC-02 (unscripted, so it fails):
              final score 50
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ANSWER = ROOT / 'experiments/2026-11-05-answer-quality'
CONTEXT = ROOT / 'experiments/2026-11-05-context-quality'
RECORDED = ROOT / 'experiments/2026-10-26-spark-ds41f-candidate/1107/receipts/tp4-ring/evals'


class Mock:
    def __init__(self, args, log):
        self.args, self.log = args, log

    def __enter__(self):
        command = [sys.executable, str(HERE / 'mock_endpoint.py'), '--port', str(self.args.port),
                   '--model', 'deepseek-v4.1-flash', '--log', str(self.log)] + self.flags
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        line = self.process.stdout.readline()
        if not line.startswith('{'):
            raise RuntimeError('mock did not start: ' + line + self.process.stdout.read())
        self.url = 'http://127.0.0.1:%d' % self.args.port
        return self

    def __exit__(self, *_):
        self.process.send_signal(signal.SIGINT)
        self.process.wait(timeout=10)


def mock(args, log, flags):
    holder = Mock(args, log)
    holder.flags = flags
    return holder


def run(command, log, env=None):
    with log.open('w') as stream:
        stream.write('$ ' + ' '.join(str(c) for c in command) + '\n')
        stream.flush()
        result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, env=env)
    if result.returncode:
        raise RuntimeError('exit %d, see %s' % (result.returncode, log))


def grade_in_docker(args, samples, results, log):
    """code_quality.py grade in a CPU container: no network, no GPU, read-only inputs, host UID."""
    results.mkdir(parents=True, exist_ok=True)
    command = ['docker', 'run', '--rm', '--user', '%d:%d' % (os.getuid(), os.getgid()), '--network', 'none',
               '--read-only', '--cpus', '2', '--memory', '4g', '--memory-swap', '4g', '--pids-limit', '64',
               '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--tmpfs', '/tmp:rw,nosuid,size=512m',
               '--env', 'NVIDIA_VISIBLE_DEVICES=void', '--env', 'CUDA_VISIBLE_DEVICES=', '--env', 'PYTHONPATH=/site',
               '--env', 'OPENBLAS_NUM_THREADS=1', '--env', 'SPARK_EVALPLUS_ISOLATED=1']
    if args.docker_platform:
        command += ['--platform', args.docker_platform]
    for source, target in ((ANSWER, '/work'), (args.work / 'datasets/evalplus/v0.1.10', '/data'),
                           (args.docker_site, '/site'), (samples.parent, '/samples'), (results, '/results')):
        command += ['--mount', 'type=bind,source=%s,target=%s%s' % (source.resolve(), target, ',readonly' if target != '/results' else '')]
    command += ['--entrypoint', 'python3', args.docker_image, '/work/code_quality.py', 'grade', '--cache', '/data',
                '--samples', '/samples/' + samples.name, '--out', '/results/' + (results / 'grade.json').name]
    run(command, log)
    return json.loads((results / 'grade.json').read_text())


def oracle_and_wrong(args, out, name, client, cache, requests, extra, total, expected_status):
    """One committed client on the same frozen requests twice: gold answers, then a fixed non-answer."""
    results = {}
    for mode, flags, expected in (('oracle', ['--oracle', str(requests)], 1.0), ('wrong', ['--text', '§⊘☃∅'], 0.0)):
        folder = out / name / mode
        folder.mkdir(parents=True)
        with mock(args, folder / 'mock-requests.jsonl', flags + ['--answer-field', 'answer' if name == 'longbench' else 'outputs']):
            run([sys.executable, str(client), '--url', args.url(), '--cache', str(cache), '--split', 'pilot'] + extra
                + ['--private', str(folder / 'private'), '--out', str(folder / (name + '.json'))], folder / 'client.log')
        report = json.loads((folder / (name + '.json')).read_text())
        phase = report['phases'][0] if name == 'longbench' else report
        rows = phase['records']
        statuses = sorted({r['status'] for r in rows})
        assert report['complete'] and phase['correct'] == expected * total and len(rows) == total, (name, mode, phase['correct'])
        assert phase['server_metrics']['deltas']['vllm:request_success_total'] == total, (name, mode, 'request coverage')
        assert statuses == expected_status[mode], (name, mode, statuses)
        results[mode] = {'correct': '%d/%d' % (phase['correct'], total), 'statuses': statuses}
        if name == 'ruler':
            assert report['mean_official_score'] == expected * 100, (name, mode, report['mean_official_score'])
            results[mode]['mean_official_score'] = report['mean_official_score']
    return results


def longbench(args, out, result):
    cache = args.work / 'datasets/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1'
    result.update(oracle_and_wrong(args, out, 'longbench', ANSWER / 'evaluate.py', cache, cache / 'pilot-requests.jsonl', [], 12,
                                  {'oracle': ['complete'], 'wrong': ['unparsed-final']}))


def ruler(args, out, result):
    cache = args.work / 'datasets/ruler/db43f92ff634bbce1c33d1fb15858aec4bba509a/policy-65536-v1/pilot'
    result.update(oracle_and_wrong(args, out, 'ruler', CONTEXT / 'evaluate.py', cache, cache / 'requests.jsonl',
                                  ['--stage', 'screen', '--set-dir', str(args.ruler_set_dir)], 26,
                                  {'oracle': ['complete'], 'wrong': ['complete']}))


def evalplus(args, out, result):
    cache = args.work / 'datasets/evalplus/v0.1.10'
    # 1. The grading path reproduces the 1107 receipt: same samples, same per-task verdicts.
    samples = RECORDED / 'humanevalplus-samples.jsonl'
    replay = grade_in_docker(args, samples, out / 'evalplus/replay-1107', out / 'evalplus/replay-1107.log')
    recorded = json.loads((RECORDED / 'humanevalplus-grade.json').read_text())
    mine = [(r['id'], r['correct']) for r in replay['records']]
    theirs = [(r['id'], r['correct']) for r in recorded['records']]
    assert mine == theirs, 'the container grades the 1107 samples differently from the 1107 receipt'
    correct = sum(r['correct'] for r in replay['records'])
    assert correct == 156 and replay['complete'], correct
    # 2. The generation client, on canonical programs, feeds a grade of 163/164.
    folder = out / 'evalplus/oracle'
    folder.mkdir(parents=True)
    with mock(args, folder / 'mock-requests.jsonl', ['--code-oracle', str(cache / 'dataset_gzip.bin')]):
        run([sys.executable, str(ANSWER / 'generate_code.py'), '--url', args.url(), '--cache', str(cache), '--concurrency', '4',
             '--private', str(folder / 'private'), '--out', str(folder / 'generation.json')], folder / 'client.log')
    generation = json.loads((folder / 'generation.json').read_text())
    assert generation['complete'] and len(generation['records']) == 164 and all(r['status'] == 'complete' for r in generation['records'])
    assert generation['server_metrics']['deltas']['vllm:request_success_total'] == 164, 'request coverage'
    oracle = grade_in_docker(args, folder / 'private/samples.jsonl', out / 'evalplus/oracle-grade', out / 'evalplus/oracle-grade.log')
    wrong = [r['id'] for r in oracle['records'] if not r['correct']]
    # The dataset's own reference for HumanEval/32 fails two of its plus tests; 1107's receipt shows the same.
    assert wrong == ['HumanEval/32'] and oracle['complete'], wrong
    assert all(r['base']['passed'] for r in oracle['records'])
    result.update({'recorded_1107_samples_rescored': '%d/164' % correct, 'canonical_programs': '163/164 (HumanEval/32 plus)',
                   'docker_image': args.docker_image, 'docker_platform': args.docker_platform or 'host default'})


def tool_eval(args, out, result):
    folder = out / 'tool-eval'
    folder.mkdir(parents=True)
    with mock(args, folder / 'mock-requests.jsonl', ['--tool-script', str(HERE / 'tool-script.json'),
                                                     '--text', 'I am not able to look that up.']):
        run([str(args.work / 'tool-eval-bench/.venv/bin/tool-eval-bench'), 'run', '--model', 'deepseek-v4.1-flash', '--backend', 'vllm',
             '--base-url', args.url() + '/v1', '--scenarios', 'TC-01', 'TC-02', '--temperature', '0', '--seed', '42', '--parallel', '1',
             '--timeout', '60', '--max-turns', '8', '--no-warmup', '--no-preflight', '--no-probe-engine', '--no-live',
             '--label', 'quality-eval-prep-smoke', '--json-file', str(folder / 'tool-eval-bench.json'),
             '--output-dir', str(folder)], folder / 'client.log')
    report = json.loads((folder / 'tool-eval-bench.json').read_text())
    results = {r['scenario_id']: r for r in report['scores']['scenario_results']}
    assert results['TC-01']['status'] == 'pass' and results['TC-02']['status'] == 'fail', {k: v['status'] for k, v in results.items()}
    assert report['final_score'] == 50 and report['metadata']['tool_version'] == '3.0.1.dev10+g1cd7309e5', (report['final_score'], report['metadata']['tool_version'])
    result.update({'TC-01': results['TC-01']['status'], 'TC-02': results['TC-02']['status'], 'final_score': report['final_score'],
                   'tool_version': report['metadata']['tool_version'], 'requests': sum(1 for _ in (folder / 'mock-requests.jsonl').open())})


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--work', type=Path, default=ROOT / '.work/quality-eval-prep')
    parser.add_argument('--out', type=Path, default=HERE / 'runs/smoke')
    parser.add_argument('--port', type=int, default=8901)
    parser.add_argument('--evals', default='longbench,ruler,evalplus,tool-eval')
    parser.add_argument('--docker-image', default='python:3.11-slim',
                        help='CPU image for EvalPlus grading; on a node use the serving image, which has numpy and psutil')
    parser.add_argument('--docker-platform', default='linux/arm64', help="'' for the host's default")
    parser.add_argument('--docker-site', type=Path, help='numpy and psutil for the container, on its PYTHONPATH as /site')
    parser.add_argument('--ruler-set-dir', type=Path, help='the frozen set files the RULER screen runs against (prepare.sh writes $WORK/sets)')
    args = parser.parse_args()
    args.url = lambda: 'http://127.0.0.1:%d' % args.port
    args.docker_site = args.docker_site or args.work / 'evalplus-site'
    args.ruler_set_dir = args.ruler_set_dir or args.work / 'sets'
    assert not args.out.exists(), 'smoke receipts are never overwritten: ' + str(args.out)
    args.out.mkdir(parents=True)
    summary = {'python': sys.version.split()[0], 'started': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'evals': {}}
    failures = []
    for name in args.evals.split(','):
        started = time.monotonic()
        summary['evals'][name] = {}
        try:
            globals()[name.replace('-', '_')](args, args.out, summary['evals'][name])
            summary['evals'][name]['seconds'] = round(time.monotonic() - started, 1)
            print(json.dumps({'eval': name, 'ok': True, **summary['evals'][name]}), flush=True)
        except Exception as error:
            failures.append(name)
            summary['evals'][name]['error'] = '%s: %s' % (type(error).__name__, str(error)[:400])
            with (args.out / 'failures.log').open('a') as stream:
                traceback.print_exc(file=stream)
            print(json.dumps({'eval': name, 'ok': False, **summary['evals'][name]}), flush=True)
    summary['complete'] = not failures
    summary['failed'] = failures
    (args.out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({'complete': summary['complete'], 'failed': failures, 'receipts': str(args.out)}), flush=True)
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
