#!/usr/bin/env python3
"""Decode step-scaling scan: distinct prompts x context, through the pinned Sonar (spark_ds41f/sonar.py)."""
import json, subprocess, sys, time, traceback
from pathlib import Path

ROOT = Path.home() / "nvmodels/spark-ds41f"
OUT = Path.home() / "rt1130/runs"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
from spark_ds41f import sonar  # noqa: E402

default = sonar.module("prompts").default_prompts()
for k in (1, 2, 4, 8, 16, 32, 64):
    (OUT / f"k{k}.jsonl").write_text("".join(json.dumps(p) + "\n" for p in default[:k]))
(OUT / "k256.jsonl").write_text("".join(json.dumps(p) + "\n" for p in default))

A = [(f"a-k{k}", 16, f"k{k}.jsonl", 0, 30, 180) for k in (1, 2, 4, 8, 16, 32, 64, 256)]
B = [(f"b-ctx{c}", 8, "k8.jsonl", c, 30, 180) for c in (0, 32768, 131072)]
C = [("c-c16", 16, "default", 0, 60, 300)]
RUNS = A + C + B
only = sys.argv[1:]
if only:
    RUNS = [r for r in RUNS if r[0] in set(only)]
if len(RUNS) != len(only):
    sys.exit("unknown run name")


def beat(note):
    subprocess.run(["python3", str(Path.home() / "rt1129/beat.py"), note], stdin=subprocess.DEVNULL)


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
    beat(f"step-scaling: {name}")
    t = cool()
    with rc_file.open("a") as fh:
        fh.write(f"{name} cool_to={t}C\n")
    began = time.time()
    args = ["http://localhost:8000", "--mode", "closed", "--concurrency", str(conc),
            "--prompts", prompts if prompts == "default" else str(OUT / prompts),
            "--context", str(ctx), "--warmup", str(warm), "--duration", str(dur), "--label", name,
            "--output", str(OUT / f"{name}.json")]
    with (OUT / f"{name}.log").open("w") as log:
        try:
            rc = sonar.exec_command("run", args, reasoning_off=True)
        except Exception:
            traceback.print_exc(file=log)
            rc = 97
    beat(f"step-scaling: {name} done")
    with rc_file.open("a") as fh:
        fh.write(f"{name} start={began:.0f} end={time.time():.0f} rc={rc} "
                 f"{time.strftime('%H:%M:%SZ', time.gmtime())}\n")
with rc_file.open("a") as fh:
    fh.write("done\n")
