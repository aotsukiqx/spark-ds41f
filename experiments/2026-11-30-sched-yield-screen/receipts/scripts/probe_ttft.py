#!/usr/bin/env python3
"""Long-prompt time to first token under a Poisson stream of short requests.

usage: probe_ttft.py OUT_DIR LABEL [--rate R] [--duration S] [--warmup S] [--sizes N,N]
                         [--repeats K] [--delay S] [--max-tokens N] [--url URL] [--checkout DIR]

Two of the pinned Sonar's commands beside each other against the live service (spark_ds41f/
sonar.py runs them as `python3 -m sonar` with the deployment's environment):

- `sonar run --mode poisson`: the suite's poisson step's arguments otherwise (max_tokens
  --max-tokens, 256 as the suite's; slo_ttft 2 s, slo_tpot 100 ms, thinking off), --duration
  seconds after --warmup; its TTFT rows are the short turns' own. It exits 1 when requests
  not its own finished during the run ("N foreign requests finished during the run"): here
  those are the long prompts, so that exit is expected and recorded as poisson.foreign_requests;
- `sonar prefill --sizes ... --repeats ...`: cold real-text documents with max_tokens 1,
  started --delay seconds into the run; each document's time to first token is a long
  prompt's TTFT while short turns arrive.

Writes OUT_DIR/LABEL-poisson.json, LABEL-prefill.json, both commands' logs, and LABEL.json:
the timing, the long prompts' TTFTs and the run's summary. Exit 1 when the prefill failed
or the run failed for another reason than its foreign requests.

A short stream's load is rate x max_tokens a second (256 tokens a request at 0.7 a second
asks 179 tok/s, about what the 16-stream site sustains; 128 at 0.35 asks 45): a stream over
the site's capacity queues short turns in front of the long prompt, and the long prompt's
TTFT then measures that queue, not the scheduler's yield.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out")
    parser.add_argument("label")
    parser.add_argument("--rate", type=float, default=0.7)
    parser.add_argument("--duration", type=float, default=120.0)
    parser.add_argument("--warmup", type=float, default=10.0)
    parser.add_argument("--sizes", default="131072")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--delay", type=float, default=12.0)
    parser.add_argument("--url", default="http://192.168.2.23:8000")
    parser.add_argument("--checkout", default=str(Path.home() / "nvmodels" / "spark-ds41f"))
    args = parser.parse_args(sys.argv[1:])
    os.chdir(args.checkout)
    sys.path.insert(0, args.checkout)
    from spark_ds41f import sonar

    env = sonar.environment()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sizes = [int(size) for size in args.sizes.split(",")]
    poisson_json, prefill_json = out / f"{args.label}-poisson.json", out / f"{args.label}-prefill.json"
    poisson_log, prefill_log_path = out / f"{args.label}-poisson.log", out / f"{args.label}-prefill.log"
    poisson = [sys.executable, "-m", "sonar", "run", args.url, "--mode", "poisson", "--rate", str(args.rate),
               "--warmup", str(args.warmup), "--duration", str(args.duration),
               "--max-tokens", str(args.max_tokens), "--slo-ttft", "2", "--slo-tpot", "100",
               "--extra-body", json.dumps({"chat_template_kwargs": {"thinking": False}}, sort_keys=True),
               "--label", f"{args.label}-poisson", "--output", str(poisson_json)]
    prefill = [sys.executable, "-m", "sonar", "prefill", args.url, "--sizes", args.sizes,
               "--repeats", str(args.repeats), "--label", f"{args.label}-prefill", "--output", str(prefill_json)]
    began = time.time()
    with open(poisson_log, "w") as log:
        run = subprocess.Popen(poisson, env=env, cwd=args.checkout, stdin=subprocess.DEVNULL, stdout=log,
                               stderr=subprocess.STDOUT)
        time.sleep(args.delay)
        documents_began = time.time() - began
        with open(prefill_log_path, "w") as prefill_log:
            prefill_rc = subprocess.call(prefill, env=env, cwd=args.checkout, stdin=subprocess.DEVNULL,
                                         stdout=prefill_log, stderr=subprocess.STDOUT)
        documents_ended = time.time() - began
        run_rc = run.wait()
    ended = time.time() - began
    foreign = re.search(r"(\d+) foreign requests finished during the run", poisson_log.read_text())
    foreign_requests = int(foreign.group(1)) if foreign else 0
    summary = {"label": args.label, "rate_per_s": args.rate, "max_tokens": args.max_tokens,
               "duration_s": args.duration, "warmup_s": args.warmup,
               "sizes": sizes, "repeats": args.repeats,
               "poisson": {"rc": run_rc, "seconds": ended, "foreign_requests": foreign_requests},
               "prefill": {"rc": prefill_rc, "started_after_s": documents_began,
                           "seconds": documents_ended - documents_began}}
    if prefill_json.is_file():
        result = json.loads(prefill_json.read_text())
        summary["long_prompt_ttft_s"] = [{"size": s["size"], "repeat": s["repeat"], "prompt_tokens": s["prompt_tokens"],
                                          "ttft_s": s["ttft_s"], "error": s["error"]} for s in result["samples"]]
        summary["long_prompt"] = result["prefill"]
    if poisson_json.is_file():
        result = json.loads(poisson_json.read_text())
        summary["poisson_summary"] = result.get("summary")
    (out / f"{args.label}.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    run_ok = run_rc == 0 or foreign_requests == args.repeats * len(sizes)
    return 1 if (prefill_rc or not run_ok) else 0


if __name__ == "__main__":
    sys.exit(main())
