#!/usr/bin/env python3
"""Round 5 of window B (2026-12-01): the lockstep phase of c16-k1, profiled. Run on the head from any directory.

rounds.py's one_round for the round c16-k1 with the client asked for --max-tokens output tokens per request
instead of Sonar's 256, so every stream's first request (the lockstep phase: sixteen copies of one prompt
generating the same text in the same steps, before the streams' restarts drift them apart) lasts long enough
to fall inside the profiler's window: 1,024 tokens are about 430 steps. The round is the prepared one in
every other respect (cooling, memory floor and early stop, /start_profile once the load decodes steadily,
/stop_profile when the run returns, traces filed under step-attr/c16-k1/); its numbers are not compared
with the 256-token controls but read inside its own trace (steps_by_span.py: steps by their own length)
and against c16-k16. Outputs under ~/rt1201b/k1lockstep. Exit codes are rounds.py's.
usage: k1lockstep.py [--max-tokens 1024] [--warmup 2] [--profiled-duration 35] [--control-duration 10]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path.home() / "nvmodels/spark-ds41f"
spec = importlib.util.spec_from_file_location("rounds", ROOT / "experiments/2026-12-01-profile-prep/scripts/rounds.py")
r = importlib.util.module_from_spec(spec)
sys.modules["rounds"] = r
spec.loader.exec_module(r)

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--max-tokens", type=int, default=1024)
parser.add_argument("--warmup", type=int, default=2)
parser.add_argument("--profiled-duration", type=int, default=35)
parser.add_argument("--control-duration", type=int, default=10)
parser.add_argument("--out", default=str(Path.home() / "rt1201b/k1lockstep"))
a = parser.parse_args()
original = r.sonar_command


def patched(base, round_name, spec_, prompts, warmup, duration, out, label):
    command = original(base, round_name, spec_, prompts, warmup, duration, out, label)
    at = command.index("--duration")
    command[at:at] = ["--max-tokens", str(a.max_tokens)]
    return command


r.sonar_command = patched
args = argparse.Namespace(
    rounds=["c16-k1"], out=a.out, base="http://localhost:8000", prompts_dir=str(Path.home() / "rt1130/runs"),
    control_duration=a.control_duration, profiled_duration=a.profiled_duration, warmup=a.warmup, min_mem_gib=6.0,
    cool_below=60, cool_timeout=900, mem_wait=120, abort_profile_gib=4.0, settle_timeout=300, skip_warmup=True,
    no_profile=False, keep_going=False, dry_run=False)
nodes = r.nodes_from_map() or r.FALLBACK_NODES
out = Path(a.out).expanduser()
(out / "runs").mkdir(parents=True, exist_ok=True)
r.log(f"round c16-k1 lockstep: --max-tokens {a.max_tokens}, warm-up {a.warmup} s, profiled window {a.profiled_duration} s; output {out}")
prompts = r.prompt_file("k1.jsonl", Path(args.prompts_dir))
code = 0
try:
    record = r.one_round("c16-k1", dict(r.ROUNDS["c16-k1"], max_tokens=a.max_tokens), args, nodes, out, args.base, prompts)
except r.Stop as stop:
    code = stop.code
    r.log(f"c16-k1: stopped (rc {stop.code}): {stop}")
    record = stop.record
if record is not None:
    r.print_round(record)
    (out / "rounds.json").write_text(json.dumps({"rounds": [record]}, indent=1) + "\n", encoding="utf-8")
    control, profiled = record["control"], record["profiled"]
    if isinstance(control, dict) and isinstance(profiled, dict):
        with (out / "rc.txt").open("a", encoding="utf-8") as handle:
            handle.write(f"c16-k1-lockstep cool_to={max(record['cool_to_c'].values())}C control rc={control['rc']} "
                         f"step={control.get('step_ms')}ms profiled rc={profiled.get('rc')} step={profiled.get('step_ms')}ms "
                         f"{record['started_utc']} -> {record['ended_utc']}\n")
if code == 0:
    r.beat("profile-prep: lockstep round done")
sys.exit(code)
