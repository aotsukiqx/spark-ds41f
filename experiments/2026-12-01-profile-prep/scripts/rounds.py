#!/usr/bin/env python3
"""The four profiled rounds of the 2026-12-01 step-attribution profile, on the head node.

usage: rounds.py [--rounds c16-k1,c16-k16,c8-ctx0,c8-ctx32K] [--out ~/rt1201] [--control-duration 180]
                 [--profiled-duration 20] [--warmup 30] [--min-mem-gib 6] [--cool-below 60]
                 [--cool-timeout 900] [--mem-wait 120] [--abort-profile-gib 4] [--settle-timeout 300]
                 [--skip-warmup] [--no-profile] [--keep-going] [--dry-run | --self-check]

Runs from the site's checkout (~/nvmodels/spark-ds41f) against the profiled arm
(experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json; the 1129 dev arm plus
--profiler-config, traces under /cache/profiles/step-attr). For every round, in order:

1. wait until the hottest thermal zone of each of the four nodes is below --cool-below (60 C), and
   read MemAvailable on every node: below --min-mem-gib (6 GiB) on any node, wait up to --mem-wait
   and then stop (rc 5): nothing starts;
2. warm-up: a short Sonar run of the round's own load (15 s), not profiled;
3. control: the 2026-11-30 scan's own Sonar call (sonar run --mode closed, temperature 0, 256 output
   tokens, fresh salt per request, --warmup 30, --duration 180, the same prompt file and context),
   not profiled: this is the number compared with the recorded step (69.7 / 132.7 / 88.9 / 102.4 ms);
4. cool and check memory again;
5. POST /start_profile once the load is decoding steadily and the Sonar warm-up is over, let the
   same Sonar call run for --profiled-duration seconds, POST /stop_profile when it returns, wait for
   every rank's trace to settle, move the new traces into step-attr/<round>/ on every node;
6. print the round: every rc, steps and step ms of the control and of the profiled run, MemAvailable
   and temperatures of the four nodes, and rank 0's trace path.

The hold file (~/spark-hold.json) gets a heartbeat at every phase when it exists; it is never
written otherwise. Everything is appended to <out>/rounds.json and <out>/rc.txt.

Exit codes: 0 all rounds done; 2 cannot start (checkout, prompt files, API); 3 prompt files differ
from the recorded ones; 4 cooling timed out; 5 memory below the floor; 6 the profiler refused;
7 a Sonar run failed (the remaining rounds are skipped unless --keep-going).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ARM = "experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json"
TRACES = "cache/profiles/step-attr"  # on every node, under the checkout (the rw /cache mount)
TRACES_IN_CONTAINER = "/cache/profiles/step-attr"  # the same directory as the engine sees it
CONTAINER = "spark-ds41f"
# name: concurrency, prompt file, context tokens per stream
ROUNDS = {
    "c16-k1": {"concurrency": 16, "prompts": "k1.jsonl", "context": 0},
    "c16-k16": {"concurrency": 16, "prompts": "k16.jsonl", "context": 0},
    "c8-ctx0": {"concurrency": 8, "prompts": "k8.jsonl", "context": 0},
    "c8-ctx32K": {"concurrency": 8, "prompts": "k8.jsonl", "context": 32768},
}
# The 2026-11-30 step-scaling scan's recorded step ms (experiments/2026-11-30-step-scaling/README.md),
# printed beside this boot's control.
RECORDED_STEP_MS = {"c16-k1": 69.7, "c16-k16": 132.7, "c8-ctx0": 88.9, "c8-ctx32K": 102.4}
# sha256 of the scan's prompt files, as committed in experiments/2026-11-30-step-scaling/receipts/runs/.
PROMPT_SHA256 = {
    "k1.jsonl": "a2f65a92ff0da1309d1d380f7a7c24ec7215f6c95933af2c44f301af3e3e6c76",
    "k16.jsonl": "0d15d4423d9aee4141bfd62c228450d459ad673986e512ff1f77116c7728cb98",
    "k8.jsonl": "e8b02e96cb4308991b7a0388befe6653dcba3e8b14f933938f5ed4994f73f432",
}
FALLBACK_PROMPTS = ROOT / "experiments/2026-11-30-step-scaling/receipts/runs"
# The site's nodes when the checkout carries no node map: head (local), then the workers by the
# management addresses the 2026-11-30 receipts use.
FALLBACK_NODES = [("spark-eb1a", None), ("spark-141e", "192.168.2.20"), ("spark-a89f", "192.168.2.21"), ("spark-2fe7", "192.168.2.22")]
REASONING_OFF = json.dumps({"chat_template_kwargs": {"thinking": False}})  # spark_ds41f.sonar.REASONING_OFF_JSON
RUNNING = re.compile(r"^vllm:num_requests_running(?:\{[^}]*\})? ([0-9]+)(?:\.0+)?$", re.M)  # Prometheus prints 16.0
COUNTER = "^{name}(?:\\{{[^}}]*\\}})? ([0-9.e+]+)$"


def utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Stop(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.record: dict | None = None  # what the round recorded before it stopped


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%SZ', time.gmtime())}] {message}", flush=True)


# --- nodes -----------------------------------------------------------------------------

def nodes_from_map() -> list[tuple[str, str | None]] | None:
    """(name, management address or None for the head) from config/nodes-switched.local.json."""
    path = ROOT / "config/nodes-switched.local.json"
    if not path.is_file():
        return None
    try:
        nodes = json.loads(path.read_text(encoding="utf-8"))["nodes"]
        return [(node["name"], None if node.get("head") else node["management_ip"]) for node in nodes]
    except (KeyError, TypeError, ValueError):
        return None


def node_command(node: tuple[str, str | None], command: list[str]) -> list[str]:
    """A command to run on a node: as is on the head, over batch-mode ssh on a worker."""
    if node[1] is None:
        return command
    return ["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", node[1], shlex.join(command)]


def run(node: tuple[str, str | None], command: list[str], timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(node_command(node, command), capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          timeout=timeout, check=False)


def read_mem_gib(node: tuple[str, str | None]) -> float | None:
    result = run(node, ["awk", "/^MemAvailable:/{print $2}", "/proc/meminfo"])
    try:
        return int(result.stdout.strip().splitlines()[0]) / 1048576
    except (ValueError, IndexError):
        return None


def read_temp_c(node: tuple[str, str | None]) -> int | None:
    """The hottest thermal zone, in C; none when it cannot be read."""
    result = run(node, ["bash", "-c", "cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1"])
    try:
        return int(int(result.stdout.strip().splitlines()[0]) / 1000)
    except (ValueError, IndexError):
        return None


def readings(nodes, reader) -> dict[str, float | None]:
    return {node[0]: reader(node) for node in nodes}


def wait_cool(nodes, below: int, timeout: int, poll: int = 10) -> dict[str, int]:
    """Wait until every node's hottest zone is below ``below`` C; the last readings come back, or
    Stop(4) at the timeout."""
    began = time.monotonic()
    while True:
        temps = {node[0]: read_temp_c(node) for node in nodes}
        known = [value for value in temps.values() if value is not None]
        if known and len(known) == len(nodes) and max(known) < below:
            return temps
        if time.monotonic() - began > timeout:
            raise Stop(4, f"cooling timed out after {timeout} s below {below} C: {temps}")
        log(f"cooling: {temps} (target below {below} C, {int(time.monotonic() - began)} s)")
        time.sleep(poll)


def check_memory(nodes, floor: float, wait: int) -> dict[str, float | None]:
    """MemAvailable on every node; wait up to ``wait`` s for the lowest to reach the floor, else Stop(5)."""
    began = time.monotonic()
    while True:
        memory = readings(nodes, read_mem_gib)
        known = [value for value in memory.values() if value is not None]
        if len(known) == len(nodes) and min(known) >= floor:
            return memory
        if time.monotonic() - began > wait:
            raise Stop(5, f"MemAvailable below {floor} GiB on a node after {wait} s: {memory}")
        log(f"memory: {memory} (floor {floor} GiB)")
        time.sleep(5)


# --- hold ------------------------------------------------------------------------------

def beat(current: str) -> None:
    """Refresh the maintenance hold's heartbeat and current line when the hold file exists."""
    path = Path.home() / "spark-hold.json"
    if not path.is_file():
        return
    try:
        hold = json.loads(path.read_text(encoding="utf-8"))
        hold["heartbeat"] = utc()
        hold["current"] = current
        path.write_text(json.dumps(hold, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError):
        return


# --- API -------------------------------------------------------------------------------

def get_metrics(base: str, timeout: int = 10) -> str:
    with urllib.request.urlopen(base + "/metrics", timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def post(base: str, path: str, timeout: int = 900) -> tuple[int, str]:
    request = urllib.request.Request(base + path, data=b"{}", headers={"Content-Type": "application/json"},
                                     method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")[:300]
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")[:300]
    except (urllib.error.URLError, OSError) as error:
        return 0, repr(error)[:300]


def counter(metrics: str, name: str) -> float | None:
    """A vLLM counter summed over its label sets."""
    values = re.findall(COUNTER.format(name=re.escape(name)), metrics, re.M)
    return sum(float(value) for value in values) if values else None


def running_requests(metrics: str) -> int | None:
    found = RUNNING.findall(metrics)
    return sum(int(value) for value in found) if found else None


class Steady:
    """Decide when the load decodes steadily: generation tokens grow and prompt tokens stand still
    over the last ``need`` polls, a second apart."""

    def __init__(self, need: int = 3) -> None:
        self.need = need
        self.previous: tuple[float, float] | None = None
        self.streak = 0

    def feed(self, metrics: str) -> bool:
        generation, prompt = counter(metrics, "vllm:generation_tokens_total"), counter(metrics, "vllm:prompt_tokens_total")
        if generation is None or prompt is None or self.previous is None:
            self.previous = None if generation is None or prompt is None else (generation, prompt)
            self.streak = 0
            return False
        grew = generation > self.previous[0] and prompt == self.previous[1]
        self.previous = (generation, prompt)
        self.streak = self.streak + 1 if grew else 0
        return self.streak >= self.need


# --- Sonar ------------------------------------------------------------------------------

def prompt_file(name: str, directory: Path) -> Path:
    """The scan's prompt file: ~/rt1130/runs/<name> when it is the recorded one, else the copy
    committed in the repository; Stop(3) when neither carries the recorded bytes."""
    candidates = [directory / name, FALLBACK_PROMPTS / name]
    import hashlib
    for candidate in candidates:
        if candidate.is_file() and hashlib.sha256(candidate.read_bytes()).hexdigest() == PROMPT_SHA256[name]:
            return candidate
    raise Stop(3, f"{name} is missing or differs from the recorded prompt file (sha256 {PROMPT_SHA256[name][:12]}): "
                  f"checked {', '.join(str(c) for c in candidates)}")


def sonar_command(base: str, round_name: str, spec: dict, prompts: Path, warmup: int, duration: int, out: Path, label: str) -> list[str]:
    """The scan's call through the pinned client (scripts/sonar_run.py runs sonar.exec_command('run', ...));
    --extra-body is the reasoning switch the scan passed with reasoning_off=True."""
    return [sys.executable, str(ROOT / "scripts/sonar_run.py"), base, "--mode", "closed",
            "--concurrency", str(spec["concurrency"]), "--prompts", str(prompts), "--context", str(spec["context"]),
            "--warmup", str(warmup), "--duration", str(duration), "--label", label, "--output", str(out),
            "--extra-body", REASONING_OFF]


def sonar_result(path: Path) -> dict:
    """What the round prints from a Sonar result: step ms (1000 / engine steps per second over the
    window), its interval, steps in the window, output tok/s, requests."""
    if not path.is_file():
        return {"error": "no result file"}
    document = json.loads(path.read_text(encoding="utf-8"))
    summary, workload = document["summary"], document["workload"]
    steps = summary["server"]["steps_per_s"]
    window_steps = steps["mean"] * workload["duration_s"]
    return {
        "step_ms": round(1000 / steps["mean"], 2), "step_ci_pct": steps.get("ci95_pct"),
        "steps_per_s": round(steps["mean"], 3), "window_steps": round(window_steps, 1),
        "out_tps": round(summary["output_tps"]["mean"], 1),
        "requests": summary["requests"]["sent"], "failed": summary["requests"]["failed"],
        "foreign": summary["requests"]["foreign"], "prompts_sha256": workload.get("prompts_sha256"),
        "context_tokens": workload.get("context_tokens"),
        "documents": [item["tokens"] for item in document.get("documents", [])] or None,
    }


def run_sonar(command: list[str], log_path: Path) -> int:
    with log_path.open("w", encoding="utf-8") as handle:
        result = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=False)
    return result.returncode


# --- traces -----------------------------------------------------------------------------

def in_container(node, script: str) -> subprocess.CompletedProcess:
    return run(node, ["docker", "exec", CONTAINER, "sh", "-c", script], timeout=120)


def trace_listing(node) -> dict[str, int]:
    """The trace files (name, bytes) in the trace directory on a node."""
    result = in_container(node, f"cd {TRACES_IN_CONTAINER} 2>/dev/null || exit 3; for f in *rank*.json.gz; do "
                                f"[ -e \"$f\" ] && stat -c '%n %s' \"$f\"; done; true")
    listing = {}
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].isdigit():
            listing[parts[0]] = int(parts[1])
    return listing


def prepare_traces(nodes) -> dict[str, dict[str, int]]:
    """mkdir the trace directory on every node and list what is already there."""
    before = {}
    for node in nodes:
        in_container(node, f"mkdir -p {TRACES_IN_CONTAINER}")
        before[node[0]] = trace_listing(node)
    return before


def wait_traces(nodes, before: dict, timeout: int, poll: int = 5) -> dict[str, dict[str, int]]:
    """Wait until every node holds new trace files and their sizes stopped growing; the new files
    (name, bytes) per node come back."""
    previous: dict | None = None
    began = time.monotonic()
    while True:
        current = {node[0]: {name: size for name, size in trace_listing(node).items()
                             if name not in before[node[0]]} for node in nodes}
        if all(current[node[0]] for node in nodes) and current == previous:
            return current
        if time.monotonic() - began > timeout:
            raise Stop(6, f"traces did not settle on every node within {timeout} s: {current}")
        previous = current
        time.sleep(poll)


def file_traces(nodes, round_name: str) -> dict[str, list[str]]:
    """Move the round's trace files into step-attr/<round>/ on every node; the file names per node."""
    moved = {}
    for node in nodes:
        in_container(node, f"cd {TRACES_IN_CONTAINER} && mkdir -p {round_name} && mv *rank*.json.gz {round_name}/ 2>/dev/null; "
                           f"ls {round_name}")
        moved[node[0]] = [name for name in in_container(node, f"ls {TRACES_IN_CONTAINER}/{round_name}").stdout.split()
                          if "rank" in name]
    return moved


# --- rounds -----------------------------------------------------------------------------

def one_round(name: str, spec: dict, args, nodes, out: Path, base: str, prompts: Path) -> dict:
    began = time.monotonic()
    record: dict = {"round": name, **spec, "prompts_file": str(prompts), "started_utc": utc()}
    beat(f"profile-prep: {name} cooling")
    record["cool_to_c"] = wait_cool(nodes, args.cool_below, args.cool_timeout)
    record["mem_before_gib"] = check_memory(nodes, args.min_mem_gib, args.mem_wait)
    log(f"{name}: cooled to {record['cool_to_c']}; MemAvailable GiB {record['mem_before_gib']}")
    runs = out / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    state = {"control": "pending", "profiled": "pending"}
    try:
        if not args.skip_warmup:
            beat(f"profile-prep: {name} warm-up")
            label = f"{name}-warmup"
            log(f"{name}: warm-up run (15 s)")
            code = run_sonar(sonar_command(base, name, spec, prompts, 5, 15, runs / f"{label}.json", label), runs / f"{label}.log")
            record["warmup"] = {"label": label, "rc": code, "seconds": round(time.monotonic() - began, 1)}
            if code:
                raise Stop(7, f"{label}: sonar rc={code} (see {runs / (label + '.log')})")
        beat(f"profile-prep: {name} control")
        label = f"{name}-control"
        log(f"{name}: control run, not profiled (warm-up {args.warmup} s, window {args.control_duration} s)")
        started = time.monotonic()
        code = run_sonar(sonar_command(base, name, spec, prompts, args.warmup, args.control_duration, runs / f"{label}.json", label),
                         runs / f"{label}.log")
        record["control"] = {"label": label, "rc": code, "seconds": round(time.monotonic() - started, 1),
                             "recorded_step_ms": RECORDED_STEP_MS[name], **sonar_result(runs / f"{label}.json")}
        state["control"] = "done"
        log(f"{name}: control rc={code} step {record['control'].get('step_ms')} ms "
            f"(recorded {RECORDED_STEP_MS[name]} ms)")
        if code or record["control"].get("failed"):
            raise Stop(7, f"{label}: sonar rc={code}, {record['control'].get('failed')} failed requests "
                           f"(see {runs / (label + '.log')})")
        if args.no_profile:
            record["profiled"] = {"skipped": "--no-profile"}
            return record
        beat(f"profile-prep: {name} cooling before the profiled run")
        record["cool_before_profiled_c"] = wait_cool(nodes, args.cool_below, args.cool_timeout)
        record["mem_before_profiled_gib"] = check_memory(nodes, args.min_mem_gib, args.mem_wait)
        beat(f"profile-prep: {name} profiled run")
        label = f"{name}-profiled"
        before = prepare_traces(nodes)
        command = sonar_command(base, name, spec, prompts, args.warmup, args.profiled_duration, runs / f"{label}.json", label)
        log(f"{name}: profiled run: {shlex.join(command[2:])}")
        started = time.monotonic()
        steady = Steady()
        profiled: dict = {"label": label, "duration_s": args.profiled_duration, "min_mem_gib": None}
        low_memory = []
        with (runs / f"{label}.log").open("w", encoding="utf-8") as handle:
            process = subprocess.Popen(command, stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            try:
                steady_at = None
                last_memory = 0.0
                while process.poll() is None:
                    elapsed = time.monotonic() - started
                    try:
                        metrics = get_metrics(base, timeout=5)
                    except (urllib.error.URLError, OSError, TimeoutError):
                        metrics = ""
                    if steady_at is None and metrics and steady.feed(metrics):
                        steady_at = elapsed
                        profiled["steady_s"] = round(elapsed, 1)
                        log(f"{name}: decoding steadily at {elapsed:.1f} s; profiler starts at "
                            f"{elapsed + args.warmup:.1f} s")
                    if steady_at is not None and "started_s" not in profiled and elapsed >= steady_at + args.warmup:
                        status, text = post(base, "/start_profile", timeout=300)
                        profiled["start_profile"] = {"http": status, "body": text}
                        if status != 200:
                            raise Stop(6, f"/start_profile answered {status}: {text}")
                        profiled["started_s"] = round(elapsed, 1)
                        log(f"{name}: profiler started at {elapsed:.1f} s")
                    if "started_s" in profiled and elapsed - last_memory >= 2:
                        last_memory = elapsed
                        memory = readings(nodes, read_mem_gib)
                        known = [value for value in memory.values() if value is not None]
                        if known:
                            low_memory.append(min(known))
                        if known and min(known) < args.abort_profile_gib:
                            profiled["stopped_early"] = {"at_s": round(elapsed, 1), "mem_gib": memory}
                            log(f"{name}: MemAvailable {min(known):.2f} GiB below {args.abort_profile_gib} GiB: "
                                f"stopping the profiler early")
                            status, text = post(base, "/stop_profile", timeout=300)
                            profiled["stop_profile"] = {"http": status, "body": text, "early": True}
                            break
                    time.sleep(1)
            finally:
                if process.poll() is None:
                    process.wait()
        profiled["rc"] = process.returncode
        profiled["seconds"] = round(time.monotonic() - started, 1)
        profiled["min_mem_gib_while_profiling"] = round(min(low_memory), 2) if low_memory else None
        if "started_s" not in profiled:
            raise Stop(6, f"{label}: the load never decoded steadily; no profile was taken (see {runs / (label + '.log')})")
        if "stop_profile" not in profiled:
            status, text = post(base, "/stop_profile", timeout=600)
            profiled["stop_profile"] = {"http": status, "body": text}
            if status != 200:
                raise Stop(6, f"/stop_profile answered {status}: {text}")
        profiled.update(sonar_result(runs / f"{label}.json"))
        record["profiled"] = profiled
        state["profiled"] = "done"
        log(f"{name}: profiled rc={profiled['rc']} step {profiled.get('step_ms')} ms; waiting for the traces")
        record["traces"] = wait_traces(nodes, before, args.settle_timeout)
        record["trace_files"] = file_traces(nodes, name)
        rank0 = [name_ for name_ in record["trace_files"].get(nodes[0][0], []) if "rank0" in name_]
        record["rank0_trace"] = f"~/nvmodels/spark-ds41f/{TRACES}/{name}/{rank0[0]}" if rank0 else None
    except Stop as stop:
        stop.record = record
        raise
    finally:
        record["state"] = state
        record["mem_after_gib"] = readings(nodes, read_mem_gib)
        record["temps_after_c"] = readings(nodes, read_temp_c)
        record["elapsed_s"] = round(time.monotonic() - began, 1)
        record["ended_utc"] = utc()
    return record


def print_round(record: dict) -> None:
    control, profiled = record.get("control", {}), record.get("profiled", {})
    print(f"== {record['round']}: streams {record['concurrency']}, {record['prompts']}, context {record['context']}, "
          f"{record['elapsed_s']} s, {record['started_utc']} -> {record['ended_utc']}")
    if isinstance(control, dict) and "step_ms" in control:
        print(f"   control  rc={control['rc']}  steps {control['window_steps']}  step {control['step_ms']} ms "
              f"(±{control['step_ci_pct']} %)  {control['out_tps']} tok/s  recorded {control['recorded_step_ms']} ms  "
              f"{control['seconds']} s")
    elif isinstance(control, dict):
        print(f"   control  {control}")
    if isinstance(profiled, dict) and "step_ms" in profiled:
        print(f"   profiled rc={profiled['rc']}  steps {profiled['window_steps']}  step {profiled['step_ms']} ms "
              f"(±{profiled['step_ci_pct']} %)  {profiled['out_tps']} tok/s  window {profiled['duration_s']} s, "
              f"profiler from {profiled['started_s']} s" + ("  STOPPED EARLY" if profiled.get("stopped_early") else ""))
        print(f"   MemAvailable GiB before {record.get('mem_before_gib')}")
        print(f"   MemAvailable GiB after  {record.get('mem_after_gib')}; lowest while profiling "
              f"{profiled.get('min_mem_gib_while_profiling')} GiB")
        print(f"   temperatures after C {record.get('temps_after_c')}")
        for node, files in record.get("trace_files", {}).items():
            print(f"   trace {node}: " + ", ".join(f"~/nvmodels/spark-ds41f/{TRACES}/{record['round']}/{name}" for name in files))
        print(f"   rank 0 trace: {record.get('rank0_trace')}")
    elif isinstance(profiled, dict):
        print(f"   profiled {profiled}")


def self_check() -> int:
    """The pieces that need no node: the metrics parser, the steady decoder, the Sonar result reader,
    the prompt files' digests against the committed copies and the rendered commands."""
    good = True
    metrics = ('# HELP vllm:num_requests_running Number of requests currently running on GPU.\n'
               '# TYPE vllm:num_requests_running gauge\n'
               'vllm:num_requests_running{engine_index="0",model_name="deepseek-v4.1-flash"} 16.0\n'
               'vllm:generation_tokens_total{engine_index="0"} 1000.0\n'
               'vllm:prompt_tokens_total{engine_index="0"} 500.0\n')
    good &= running_requests(metrics) == 16 and counter(metrics, "vllm:generation_tokens_total") == 1000.0
    good &= counter(metrics, "vllm:spec_decode_num_drafts_total") is None
    steady = Steady(need=3)
    path = [False, False, False, True]
    seen = []
    for index, expected in enumerate(path):
        text = metrics.replace("1000.0", f"{1000 + index}.0")
        seen.append(steady.feed(text) == expected)
    good &= all(seen)
    steady = Steady(need=3)
    for _ in range(5):
        steady.feed(metrics)
    good &= not steady.feed(metrics.replace("500.0", "501.0"))  # a prefill chunk ends the streak
    good &= not steady.feed("")  # no counters: no decision
    print(f"  {'ok ' if good else 'BAD'} metrics parsing and steady detection")
    for name in ("a-k1", "a-k16", "b-ctx0", "b-ctx32768"):
        result = sonar_result(FALLBACK_PROMPTS / f"{name}.json")
        expected = {"a-k1": 69.7, "a-k16": 132.7, "b-ctx0": 88.9, "b-ctx32768": 102.4}[name]
        ok = abs(result["step_ms"] - expected) < 0.05 and result["failed"] == 0
        good &= ok
        print(f"  {'ok ' if ok else 'BAD'} sonar_result {name}: step {result['step_ms']} ms, {result['window_steps']} steps, "
              f"{result['out_tps']} tok/s, failed {result['failed']}")
    for name in PROMPT_SHA256:
        try:
            path_ = prompt_file(name, Path("/nonexistent"))
        except Stop as error:
            good = False
            print(f"  BAD prompt file {name}: {error}")
            continue
        same = path_ == FALLBACK_PROMPTS / name
        good &= same
        print(f"  {'ok ' if same else 'BAD'} prompt file {name}: {path_}")
    return 0 if good else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rounds", default=",".join(ROUNDS), help="rounds to run, in order (default: all four)")
    parser.add_argument("--out", default=str(Path.home() / "rt1201"), help="where the runs, logs and rounds.json go")
    parser.add_argument("--base", default="http://localhost:8000", help="the engine's API on the head")
    parser.add_argument("--prompts-dir", default=str(Path.home() / "rt1130/runs"),
                        help="the scan's prompt files (default ~/rt1130/runs; the committed copies are the fallback)")
    parser.add_argument("--control-duration", type=int, default=180, help="control window, seconds (the scan's 180)")
    parser.add_argument("--profiled-duration", type=int, default=20,
                        help="profiled window, seconds (default 20: enough steps for per-step means and a trace the "
                             "profiler's buffers keep small; the scan's 180 would risk the memory guard)")
    parser.add_argument("--warmup", type=int, default=30, help="Sonar warm-up before every measured window (the scan's 30)")
    parser.add_argument("--min-mem-gib", type=float, default=6.0, help="no run starts below this MemAvailable on any node")
    parser.add_argument("--cool-below", type=int, default=60, help="hottest thermal zone below this, C, before every run")
    parser.add_argument("--cool-timeout", type=int, default=900, help="seconds to wait for cooling before giving up")
    parser.add_argument("--mem-wait", type=int, default=120, help="seconds to wait for memory to come back")
    parser.add_argument("--abort-profile-gib", type=float, default=4.0,
                        help="stop the profiler early when a node's MemAvailable drops below this (the steady guard kills at 3)")
    parser.add_argument("--settle-timeout", type=int, default=300, help="seconds to wait for every rank's trace")
    parser.add_argument("--skip-warmup", action="store_true", help="no warm-up run before the control")
    parser.add_argument("--no-profile", action="store_true", help="controls only (a server without --profiler-config)")
    parser.add_argument("--keep-going", action="store_true", help="go on to the next round after a failed Sonar run")
    parser.add_argument("--dry-run", action="store_true", help="print the plan and exit: no node, no API, no Sonar")
    parser.add_argument("--self-check", action="store_true", help="check the parts that need no node and exit")
    args = parser.parse_args(argv)
    if args.self_check:
        return self_check()
    names = [name for name in args.rounds.split(",") if name]
    unknown = [name for name in names if name not in ROUNDS]
    if unknown or not names:
        parser.error("rounds are " + ", ".join(ROUNDS) + f"; not {', '.join(unknown) or '(none)'}")
    args.rounds = names
    if args.dry_run:
        nodes = nodes_from_map() or FALLBACK_NODES
        print(f"arm {ARM}\ntraces {TRACES} on every node (~/nvmodels/spark-ds41f/{TRACES} on the host)\nnodes {nodes}")
        print(f"guards: hottest zone below {args.cool_below} C (timeout {args.cool_timeout} s); MemAvailable at least "
              f"{args.min_mem_gib} GiB on every node (wait {args.mem_wait} s); profiler stopped early below "
              f"{args.abort_profile_gib} GiB")
        for name in names:
            spec = ROUNDS[name]
            prompts = prompt_file(spec["prompts"], Path("/nonexistent"))
            print(f"round {name}: streams {spec['concurrency']}, {spec['prompts']}, context {spec['context']}; "
                  f"recorded step {RECORDED_STEP_MS[name]} ms")
            for label, warmup, duration in ((f"{name}-warmup", 5, 15), (f"{name}-control", args.warmup, args.control_duration),
                                            (f"{name}-profiled", args.warmup, args.profiled_duration)):
                command = sonar_command(args.base, name, spec, prompts, warmup, duration, Path(args.out) / "runs" / f"{label}.json", label)
                print(f"  {label}: {shlex.join(command)}")
        print("then: POST /start_profile once the load decodes steadily and the warm-up is over, "
              "POST /stop_profile when the profiled run returns, wait for the traces, move them into step-attr/<round>/")
        return 0
    out = Path(args.out).expanduser()
    (out / "runs").mkdir(parents=True, exist_ok=True)
    nodes = nodes_from_map() or FALLBACK_NODES
    base = args.base.rstrip("/")
    rc_file = out / "rc.txt"
    summary_path = out / "rounds.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {"rounds": []}
    try:
        with urllib.request.urlopen(base + "/v1/models", timeout=10) as response:
            models = json.load(response)
        log(f"API {base}: {', '.join(item['id'] for item in models['data'])}")
    except (urllib.error.URLError, OSError, ValueError) as error:
        log(f"the API at {base} does not answer: {error!r}")
        return 2
    prompts = {spec["prompts"]: prompt_file(spec["prompts"], Path(args.prompts_dir).expanduser())
               for spec in (ROUNDS[name] for name in names)}
    log(f"nodes {nodes}; prompts {prompts}; output {out}")
    code = 0
    for name in names:
        try:
            record = one_round(name, ROUNDS[name], args, nodes, out, base, prompts[ROUNDS[name]["prompts"]])
        except Stop as stop:
            code = stop.code
            log(f"{name}: stopped (rc {stop.code}): {stop}")
            with rc_file.open("a", encoding="utf-8") as handle:
                handle.write(f"{name} rc={stop.code} {utc()} {stop}\n")
            if stop.record is not None:  # a round that stopped after it began keeps what it recorded
                print_round(stop.record)
                summary["rounds"].append(stop.record)
                summary_path.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
            if stop.code in (4, 5, 6) or not args.keep_going:
                break
            continue
        print_round(record)
        summary["rounds"].append(record)
        summary_path.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
        with rc_file.open("a", encoding="utf-8") as handle:
            control, profiled = record["control"], record["profiled"]
            handle.write(f"{name} cool_to={max(record['cool_to_c'].values())}C control rc={control['rc']} "
                         f"step={control.get('step_ms')}ms profiled rc={profiled.get('rc')} step={profiled.get('step_ms')}ms "
                         f"{record['started_utc']} -> {record['ended_utc']}\n")
    if code == 0:
        beat("profile-prep: rounds done")
        with rc_file.open("a", encoding="utf-8") as handle:
            handle.write(f"done {utc()} {names}\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
