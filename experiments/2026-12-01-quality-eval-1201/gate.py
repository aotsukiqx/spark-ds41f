"""Wait until the serving API shows no request in flight, then print its counters as one JSON line.

  gate.py --url http://192.168.2.23:8000 [--wait 300] [--expect-preemptions 0]

Exit 0 when the API is idle and the preemption, error and abort counters are where the run left them; exit 1
when one of those counters moved (the run stops: README, "Abort when"); exit 2 when still busy after --wait
seconds (a real user is being served: the phase waits). Reads /metrics only.
"""
import argparse
import json
import sys
import time
import urllib.request

sys.path.insert(0, __file__.rsplit('/', 1)[0])
from sample_metrics import counters  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--url', required=True)
    parser.add_argument('--wait', type=float, default=0., help='seconds to wait for an idle API')
    parser.add_argument('--interval', type=float, default=5.)
    parser.add_argument('--expect-preemptions', type=float, default=0.)
    args = parser.parse_args()
    url = args.url.rstrip('/') + '/metrics'
    deadline = time.monotonic() + args.wait
    while True:
        with urllib.request.urlopen(url, timeout=10) as response:
            now = counters(response.read().decode())
        running, waiting = now.get('vllm:num_requests_running', 0), now.get('vllm:num_requests_waiting', 0)
        if not running and not waiting:
            break
        if time.monotonic() >= deadline:
            print(json.dumps(dict(now, verdict='busy', running=running, waiting=waiting)))
            sys.exit(2)
        time.sleep(args.interval)
    moved = now.get('vllm:num_preemptions_total', 0) != args.expect_preemptions \
        or now.get('vllm:request_success_total:error', 0) or now.get('vllm:request_success_total:abort', 0)
    print(json.dumps(dict(now, verdict='counters moved' if moved else 'idle and untouched')))
    sys.exit(1 if moved else 0)


if __name__ == '__main__':
    main()
