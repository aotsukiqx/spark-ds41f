#!/usr/bin/env python3
"""Sample the engine's iteration counter and token sum every interval: a step's time series.

usage: sample.py OUT [--url URL] [--interval 0.25] [--stop FILE] [--max-s 900]

One line a sample: unix time, vllm:iteration_tokens_total_count, its _sum, requests running,
requests waiting. A line's count less the previous line's is the iterations in that interval
and the token sum's difference what they scheduled, so a sample longer than the interval
shows one step's tokens. Stops when FILE exists or after --max-s seconds.
"""
import argparse
import json
import sys
import time
import urllib.request

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out")
    parser.add_argument("--url", default="http://127.0.0.1:8000/metrics")
    parser.add_argument("--interval", type=float, default=0.25)
    parser.add_argument("--stop")
    parser.add_argument("--max-s", type=float, default=900.0)
    args = parser.parse_args(sys.argv[1:])
    began = time.time()
    with open(args.out, "w") as stream:
        stream.write("# unix_time count sum running waiting\n")
        while True:
            now = time.time()
            if now - began > args.max_s or (args.stop and __import__("os").path.exists(args.stop)):
                return 0
            try:
                text = urllib.request.urlopen(args.url, timeout=max(5.0, args.interval * 4)).read().decode()
            except OSError as error:
                stream.write(f"{now:.3f} error {error}\n")
                stream.flush()
                time.sleep(args.interval)
                continue
            values = {}
            for line in text.splitlines():
                head, _, value = line.rpartition(" ")
                name = head.partition("{")[0]
                if name in ("vllm:iteration_tokens_total_count", "vllm:iteration_tokens_total_sum",
                            "vllm:num_requests_running", "vllm:num_requests_waiting"):
                    values[name] = float(value)
            stream.write(f"{now:.3f} {values.get('vllm:iteration_tokens_total_count', -1):.0f} "
                         f"{values.get('vllm:iteration_tokens_total_sum', -1):.0f} "
                         f"{values.get('vllm:num_requests_running', -1):.0f} "
                         f"{values.get('vllm:num_requests_waiting', -1):.0f}\n")
            stream.flush()
            time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
