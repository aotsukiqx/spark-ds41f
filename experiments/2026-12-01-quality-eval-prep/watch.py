"""Stop a benchmark client when the serving API it is pointed at shows strain.

For the rate-limited production run only (README, "Light run on production"). Polls the
server's /metrics every --interval seconds while the client given after -- runs and, on any
condition below, prints the breach, stops the client (SIGINT, then SIGTERM after 10 s) and
exits 2. A client that ends by itself leaves the watcher at the client's own exit status.

  waiting     vllm:num_requests_waiting above 0 for --waiting-polls consecutive polls: a queue
              is forming behind the benchmark
  preempted  vllm:num_preemptions_total rose since the first poll: KV pressure
  thermal     --command, run every poll, exits non-zero (on the head node: nvidia-smi's hottest
              GPU above a limit)
  ttft       optional (--max-ttft SECONDS, 0 off): mean vllm:time_to_first_token_seconds over the
              window above the limit. Production's own prompts set this (p50 98K tokens, p99 about
              38 s cold on this site), so capture a baseline window with no benchmark running and
              set the limit from it; the default leaves it off.

Request errors are the client's own: tool-eval-bench records them per scenario and the JSON
must show none. The serving configuration is never touched; the client is all this stops.
"""
import argparse
import signal
import subprocess
import sys
import time
import urllib.request


def series(raw):
    values = {}
    for line in raw.splitlines():
        if not line or line.startswith('#'):
            continue
        head, _, value = line.rpartition(' ')
        name = head.partition('{')[0]
        try:
            values[name] = values.get(name, 0.) + float(value)
        except ValueError:
            continue
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--url', required=True, help='the serving API base, http://HOST:8000')
    parser.add_argument('--interval', type=float, default=5.)
    parser.add_argument('--waiting-polls', type=int, default=3)
    parser.add_argument('--max-ttft', type=float, default=0., help='seconds, 0 off')
    parser.add_argument('--command', help='a check to run every poll; a non-zero exit is a breach')
    parser.add_argument('client', nargs=argparse.REMAINDER, help='-- the benchmark command to supervise')
    args = parser.parse_args()
    command = args.client[1:] if args.client[:1] == ['--'] else args.client
    if not command:
        parser.error('no client after --')
    metrics_url = args.url.rstrip('/') + '/metrics'

    def read():
        with urllib.request.urlopen(metrics_url, timeout=10) as response:
            return series(response.read().decode())

    try:
        first = read()  # production is never idle: running requests are expected, a queue is not
    except Exception as error:
        print('metrics unreachable at %s (%s): not starting the client' % (metrics_url, error), flush=True)
        sys.exit(2)
    client = subprocess.Popen(command)
    waiting, previous, breaches = 0, first, []
    print('watching %s while %s runs (pid %d)' % (metrics_url, ' '.join(command), client.pid), flush=True)
    while client.poll() is None:
        time.sleep(args.interval)
        try:
            now = read()
        except Exception as error:  # the server not answering /metrics is itself a breach
            breaches.append('metrics: %s' % error)
            break
        waiting = waiting + 1 if now.get('vllm:num_requests_waiting', 0) > 0 else 0
        if waiting >= args.waiting_polls:
            breaches.append('waiting: vllm:num_requests_waiting above 0 for %d polls (now %s)'
                            % (waiting, now.get('vllm:num_requests_waiting')))
        if now.get('vllm:num_preemptions_total', 0) > first.get('vllm:num_preemptions_total', 0):
            breaches.append('preempted: vllm:num_preemptions_total %s -> %s'
                            % (first.get('vllm:num_preemptions_total'), now.get('vllm:num_preemptions_total')))
        if args.max_ttft:
            count = now.get('vllm:time_to_first_token_seconds_count', 0) - previous.get('vllm:time_to_first_token_seconds_count', 0)
            if count:
                mean = (now.get('vllm:time_to_first_token_seconds_sum', 0) - previous.get('vllm:time_to_first_token_seconds_sum', 0)) / count
                if mean > args.max_ttft:
                    breaches.append('ttft: mean %.1f s over %d requests in the last window (limit %.0f)' % (mean, count, args.max_ttft))
        previous = now
        if args.command and subprocess.run(args.command, shell=True, capture_output=True, text=True).returncode:
            breaches.append('thermal: %s exited non-zero' % args.command)
        if breaches:
            break
    if breaches:
        for breach in breaches:
            print('BREACH ' + breach, flush=True)
        client.send_signal(signal.SIGINT)
        try:
            client.wait(timeout=10)
        except subprocess.TimeoutExpired:
            client.terminate()
            client.wait(timeout=10)
        print('client stopped with exit %d' % client.returncode, flush=True)
        sys.exit(2)
    print('client finished with exit %d, no breach' % client.returncode, flush=True)
    sys.exit(client.returncode)


if __name__ == '__main__':
    main()
