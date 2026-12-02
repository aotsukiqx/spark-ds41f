#!/usr/bin/env python3
"""Draft-depth screening runs (window B, 2026-12-01), on the head, against the running arm.

usage: depth_runs.py PREFIX [k16,k8,c1] [--cool-below 60] [--cool-timeout 600] [--min-mem-gib 6]

The 2026-11-30 scan's client arguments through the pinned Sonar (scripts/sonar_run.py's module):
closed loop, temperature 0, 256 output tokens, fresh salt per request, thinking off.
  k16: 16 streams, ~/rt1130/runs/k16.jsonl, context 0, warm-up 30 s, window 180 s
  k8:   8 streams, ~/rt1130/runs/k8.jsonl,  context 0, warm-up 30 s, window 180 s
  c1:   1 stream,  the default prompt set (the single-stream suite's c1 step), warm-up 60 s, window 300 s
Before every run: the hottest thermal zone of each node below --cool-below (the suite's cooling
wait; at --cool-timeout the run starts anyway and the readings are recorded: temperature is not an
abort condition in this window), and MemAvailable at least --min-mem-gib on every node (the memory
guard stands: rc 5, nothing starts). Temperatures are sampled every 10 s during a run; the maximum
per node is recorded. The hold's heartbeat is refreshed at every phase while ~/spark-hold.json
exists. Outputs under ~/rt1201b/depth: runs/<PREFIX>-<name>.{json,log}, rc.txt, results-<PREFIX>.json.
Exit 0 done; 2 cannot start; 5 memory; 7 a Sonar run failed (the remaining runs are skipped).
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shlex
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path.home() / "nvmodels/spark-ds41f"
OUT = Path.home() / "rt1201b/depth"
PROMPTS = Path.home() / "rt1130/runs"
BASE = "http://localhost:8000"
NODES = [("spark-eb1a", None), ("spark-141e", "192.168.2.20"), ("spark-a89f", "192.168.2.21"), ("spark-2fe7", "192.168.2.22")]
PROMPT_SHA256 = {"k16.jsonl": "0d15d4423d9aee4141bfd62c228450d459ad673986e512ff1f77116c7728cb98",
                 "k8.jsonl": "e8b02e96cb4308991b7a0388befe6653dcba3e8b14f933938f5ed4994f73f432"}
# name, concurrency, prompt file (None: the default set), context, warm-up s, window s
RUNS = {"k16": (16, "k16.jsonl", 0, 30, 180), "k8": (8, "k8.jsonl", 0, 30, 180), "c1": (1, None, 0, 60, 300)}
sys.path.insert(0, str(ROOT))
from spark_ds41f import sonar  # noqa: E402


def utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%SZ', time.gmtime())}] {message}", flush=True)


def node_command(node, command: list[str]) -> list[str]:
    if node[1] is None:
        return command
    return ["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", node[1], shlex.join(command)]


def read(node, script: str) -> float | None:
    result = subprocess.run(node_command(node, ["bash", "-c", script]), capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=60, check=False)
    try:
        return float(result.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def mem_gib(node) -> float | None:
    return read(node, "awk '/^MemAvailable:/{print $2/1048576}' /proc/meminfo")


def temp_c(node) -> float | None:
    return read(node, "cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1 | awk '{print $1/1000}'")


def gpu_c(node) -> float | None:
    return read(node, "nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits | head -1")


def readings(reader) -> dict:
    return {node[0]: reader(node) for node in NODES}


def beat(current: str) -> None:
    path = Path.home() / "spark-hold.json"
    if not path.is_file():
        return
    try:
        hold = json.loads(path.read_text(encoding="utf-8"))
        hold["heartbeat"], hold["current"] = utc(), current
        path.write_text(json.dumps(hold, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError):
        pass


def wait_cool(below: float, timeout: int) -> tuple[dict, int, bool]:
    began = time.monotonic()
    while True:
        temps = readings(temp_c)
        known = [v for v in temps.values() if v is not None]
        if known and len(known) == len(NODES) and max(known) < below:
            return temps, int(time.monotonic() - began), True
        if time.monotonic() - began > timeout:
            log(f"cooling timed out after {timeout} s below {below} C: {temps}; starting anyway (temperature is not an abort condition)")
            return temps, int(time.monotonic() - began), False
        if int(time.monotonic() - began) % 60 < 10:
            log(f"cooling: {temps} (target below {below} C, {int(time.monotonic() - began)} s)")
        time.sleep(10)


def check_memory(floor: float, wait: int = 120) -> dict:
    began = time.monotonic()
    while True:
        memory = readings(mem_gib)
        known = [v for v in memory.values() if v is not None]
        if len(known) == len(NODES) and min(known) >= floor:
            return memory
        if time.monotonic() - began > wait:
            raise _stop(5, f"MemAvailable below {floor} GiB on a node after {wait} s: {memory}")
        log(f"memory: {memory} (floor {floor} GiB)")
        time.sleep(5)


class Stop(Exception):
    code = 7


def _stop(code: int, message: str):
    error = Stop(message)
    error.code = code
    return error


class Sampler(threading.Thread):
    """Hottest zone and GPU temperature on every node every 10 s; keeps the maximum per node."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.max_zone: dict = {}
        self.max_gpu: dict = {}
        self.stop_event = threading.Event()

    def run(self) -> None:
        while not self.stop_event.is_set():
            for node in NODES:
                for reader, store in ((temp_c, self.max_zone), (gpu_c, self.max_gpu)):
                    value = reader(node)
                    if value is not None and (node[0] not in store or value > store[node[0]]):
                        store[node[0]] = value
            self.stop_event.wait(10)


def metrics(base: str) -> str:
    with urllib.request.urlopen(base + "/metrics", timeout=10) as response:
        return response.read().decode("utf-8", "replace")


COUNTER = re.compile(r"^(vllm:spec_decode_[a-z_]+_total)(?:\{[^}]*\})? ([0-9.e+]+)$", re.M)
HIST = re.compile(r'^(vllm:spec_decode_(?:drafts_per_step|num_drafts_per_step|num_accepted_tokens_per_step|num_draft_tokens_per_step)_bucket\{[^}]*le="([^"]+)"[^}]*\}) ([0-9.e+]+)$', re.M)


def spec_counters(text: str) -> dict:
    found = {}
    for name, value in COUNTER.findall(text):
        found[name] = found.get(name, 0.0) + float(value)
    return found


def spec_histograms(text: str) -> dict:
    """The spec-decode step histograms' buckets, as {metric: {le: count}} (cumulative)."""
    found: dict = {}
    for labels, le, value in HIST.findall(text):
        name = labels.split("{")[0].replace("_bucket", "")
        found.setdefault(name, {})[le] = found.get(name, {}).get(le, 0) + float(value)
    return found


def result(path: Path) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    summary, workload = document["summary"], document["workload"]
    server, latency = summary["server"], summary["latency"]
    mean = lambda block, key="mean": round(block[key], 3) if isinstance(block, dict) and block.get(key) is not None else None
    out = {
        "step_ms": round(1000 / server["steps_per_s"]["mean"], 2), "step_ci_pct": server["steps_per_s"].get("ci95_pct"),
        "steps_per_s": round(server["steps_per_s"]["mean"], 3), "window_steps": round(server["steps_per_s"]["mean"] * workload["duration_s"], 1),
        "out_tps": mean(summary["output_tps"]), "out_tps_ci_pct": summary["output_tps"].get("ci95_pct"),
        "tok_per_step": mean(server["output_tokens_per_step"]), "tok_per_stream_per_step": round(server["output_tokens_per_step"]["mean"] / workload["concurrency"], 3),
        "scheduled_tokens_per_step": mean(server["scheduled_tokens_per_step"]),
        "accepted_per_draft": mean(server["accepted_per_draft"]), "accepted_per_draft_ci_pct": server["accepted_per_draft"].get("ci95_pct"),
        "draft_tokens_per_draft": mean(server["draft_tokens_per_draft"]),
        "survival": [mean(server.get(f"survival_at_{k}")) for k in range(5)],
        "coverage": [mean(server.get(f"coverage_at_{k}")) for k in range(5)],
        "preemptions": mean(server["preemptions"]), "prefix_cache_hit_rate": mean(server["prefix_cache_hit_rate"]),
        "ttft_p50_ms": round(latency["ttft_s"]["p50"] * 1000, 1), "ttft_p99_ms": round(latency["ttft_s"]["p99"] * 1000, 1),
        "tpot_p50_ms": round(latency["tpot_ms"]["p50"], 2), "per_stream_tps": mean(latency["per_user_tps"]),
        "requests": summary["requests"]["sent"], "failed": summary["requests"]["failed"], "foreign": summary["requests"]["foreign"],
        "prompts": workload.get("prompts"), "prompts_sha256": workload.get("prompts_sha256"), "prompt_count": workload.get("prompt_count"),
        "context_tokens": workload.get("context_tokens"), "warmup_s": workload.get("warmup_s"), "duration_s": workload.get("duration_s"),
        "max_tokens": workload.get("max_tokens"), "extra_body": workload.get("extra_body"),
        "documents": [item["tokens"] for item in document.get("documents", [])] or None,
        "started_utc": document.get("started_utc"), "label": document.get("label"),
    }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("prefix", help="labels the runs: <prefix>-k16, <prefix>-k8, <prefix>-c1")
    parser.add_argument("runs", nargs="?", default="k16,k8,c1")
    parser.add_argument("--cool-below", type=float, default=60.0)
    parser.add_argument("--cool-timeout", type=int, default=600)
    parser.add_argument("--min-mem-gib", type=float, default=6.0)
    args = parser.parse_args()
    names = [n for n in args.runs.split(",") if n]
    unknown = [n for n in names if n not in RUNS]
    if unknown or not names:
        parser.error("runs are k16,k8,c1")
    (OUT / "runs").mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(BASE + "/v1/models", timeout=10) as response:
            models = json.load(response)
    except (OSError, ValueError) as error:
        log(f"the API does not answer: {error!r}")
        return 2
    log(f"API {BASE}: {', '.join(item['id'] for item in models['data'])}")
    rc_file, results_path = OUT / "rc.txt", OUT / f"results-{args.prefix}.json"
    results = json.loads(results_path.read_text(encoding="utf-8")) if results_path.is_file() else {"prefix": args.prefix, "runs": {}}
    code = 0
    for name in names:
        conc, prompt_file, context, warm, duration = RUNS[name]
        label = f"{args.prefix}-{name}"
        began = time.monotonic()
        beat(f"draft-depth screen: {label} cooling")
        try:
            temps, waited, cooled = wait_cool(args.cool_below, args.cool_timeout)
            memory = check_memory(args.min_mem_gib)
        except Stop as stop:
            code = stop.code
            with rc_file.open("a") as fh:
                fh.write(f"{label} rc={stop.code} {utc()} {stop}\n")
            log(f"{label}: stopped (rc {stop.code}): {stop}")
            break
        prompt_path = None
        if prompt_file:
            import hashlib
            prompt_path = PROMPTS / prompt_file
            digest = hashlib.sha256(prompt_path.read_bytes()).hexdigest()
            if digest != PROMPT_SHA256[prompt_file]:
                log(f"{label}: {prompt_path} differs from the recorded file ({digest[:12]})")
                code = 3
                break
        run_args = [BASE, "--mode", "closed", "--concurrency", str(conc), "--context", str(context),
                    "--warmup", str(warm), "--duration", str(duration), "--label", label, "--output", str(OUT / "runs" / f"{label}.json")]
        if prompt_path:
            run_args += ["--prompts", str(prompt_path)]
        before = spec_counters(metrics(BASE))
        beat(f"draft-depth screen: {label} running")
        log(f"{label}: {shlex.join(run_args)}")
        sampler = Sampler()
        sampler.start()
        rc = 97
        with (OUT / "runs" / f"{label}.log").open("w") as handle:
            try:
                rc = sonar.exec_command("run", run_args, reasoning_off=True)
            except Exception:
                import traceback
                traceback.print_exc(file=handle)
        sampler.stop_event.set()
        sampler.join()
        seconds = round(time.monotonic() - began, 1)
        text = metrics(BASE)
        after, after_hist = spec_counters(text), spec_histograms(text)
        entry = {"label": label, "rc": rc, "seconds": seconds, "cooled": cooled, "cool_wait_s": waited, "temp_before_c": temps,
                 "max_zone_c_during": sampler.max_zone, "max_gpu_c_during": sampler.max_gpu, "mem_before_gib": memory,
                 "mem_after_gib": readings(mem_gib), "ended_utc": utc(),
                 "command": shlex.join(run_args), "spec_counters_delta": {k: round(after.get(k, 0) - before.get(k, 0), 3) for k in sorted(set(before) | set(after))},
                 "spec_hist_delta": {k: {le: round(after_hist.get(k, {}).get(le, 0) - before_hist.get(k, {}).get(le, 0), 3) for le in after_hist.get(k, {})} for k in after_hist}}
        path = OUT / "runs" / f"{label}.json"
        if path.is_file():
            entry.update(result(path))
        beat(f"draft-depth screen: {label} done")
        with rc_file.open("a") as fh:
            fh.write(f"{label} cool_to={max(v for v in temps.values() if v is not None)}C cooled={cooled} rc={rc} step={entry.get('step_ms')}ms "
                     f"tok/s={entry.get('out_tps')} maxGPU={max(sampler.max_gpu.values()) if sampler.max_gpu else None}C {entry['ended_utc']}\n")
        log(f"{label}: rc={rc} step {entry.get('step_ms')} ms (±{entry.get('step_ci_pct')} %) {entry.get('out_tps')} tok/s "
            f"tok/step {entry.get('tok_per_step')} accepted/draft {entry.get('accepted_per_draft')} draft tok/draft {entry.get('draft_tokens_per_draft')} "
            f"survival {entry.get('survival')} max GPU {sampler.max_gpu} C, zone {sampler.max_zone} C, {seconds} s")
        results["runs"][label] = entry
        results_path.write_text(json.dumps(results, indent=1) + "\n")
        if rc or entry.get("failed"):
            code = 7
            log(f"{label}: sonar rc={rc}, failed={entry.get('failed')}; the remaining runs are skipped")
            break
    if code == 0:
        with rc_file.open("a") as fh:
            fh.write(f"done {utc()} {args.prefix} {names}\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
