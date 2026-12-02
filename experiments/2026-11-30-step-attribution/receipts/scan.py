#!/usr/bin/env python3
"""Step-attribution runs through the pinned Sonar (spark_ds41f/sonar.py), with the 2026-11-30 step-scaling
client arguments (closed loop, temperature 0, 256 output tokens, fresh salt per request). The prompt files are the
previous round's (~/rt1130/runs), so its runs are the control. Usage: scan.py <run> [<run> ...]"""
import subprocess, sys, time, traceback
from pathlib import Path

ROOT = Path.home() / "nvmodels/spark-ds41f"
PROMPTS = Path.home() / "rt1130/runs"
OUT = Path.home() / "rt1130a/runs"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
from spark_ds41f import sonar  # noqa: E402

# name: (concurrency, prompt file, context tokens, warm-up s, window s)
RUNS = {
    "v1-k1": (16, "k1.jsonl", 0, 30, 180),
    "v1-k16": (16, "k16.jsonl", 0, 30, 180),
    "v2-k16": (16, "k16.jsonl", 0, 30, 180),
    "v2-k1": (16, "k1.jsonl", 0, 30, 180),
    "v3-ctx0": (8, "k8.jsonl", 0, 30, 180),
    "v3-ctx131072": (8, "k8.jsonl", 131072, 30, 180),
}
only = sys.argv[1:]
if not only or any(o not in RUNS for o in only):
    sys.exit("usage: scan.py " + " ".join(f"[{n}]" for n in RUNS))
RUNS = [(n, *RUNS[n]) for n in only]


def beat(note):
    subprocess.run(["python3", str(Path.home() / "rt1130a/beat.py"), note], stdin=subprocess.DEVNULL)


def cool(limit=900):
    began = time.monotonic()
    while True:
        temps = []
        for node in ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7"):
            out = subprocess.run(["ssh", "-n", "-o", "BatchMode=yes", node,
                                  "nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits"],
                                 capture_output=True, text=True, stdin=subprocess.DEVNULL)
            try:
                temps.append(int(out.stdout.strip().splitlines()[0]))
            except (ValueError, IndexError):
                pass
        if temps and max(temps) < 60:
            return max(temps)
        if time.monotonic() - began > limit:
            return -max(temps)
        time.sleep(10)


rc_file = OUT / "rc.txt"
for name, conc, prompts, ctx, warm, dur in RUNS:
    beat(f"step-attribution: {name}")
    t = cool()
    with rc_file.open("a") as fh:
        fh.write(f"{name} cool_to={t}C\n")
    began = time.time()
    args = ["http://localhost:8000", "--mode", "closed", "--concurrency", str(conc),
            "--prompts", str(PROMPTS / prompts),
            "--context", str(ctx), "--warmup", str(warm), "--duration", str(dur), "--label", name,
            "--output", str(OUT / f"{name}.json")]
    with (OUT / f"{name}.log").open("w") as log:
        try:
            rc = sonar.exec_command("run", args, reasoning_off=True)
        except Exception:
            traceback.print_exc(file=log)
            rc = 97
    beat(f"step-attribution: {name} done")
    with rc_file.open("a") as fh:
        fh.write(f"{name} start={began:.0f} end={time.time():.0f} rc={rc} "
                 f"{time.strftime('%H:%M:%SZ', time.gmtime())}\n")
with rc_file.open("a") as fh:
    fh.write(f"done {time.strftime('%H:%M:%SZ', time.gmtime())} {only}\n")
