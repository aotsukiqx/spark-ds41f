#!/usr/bin/env python3
"""Replay the burst load on the head node and record what the serving arm does.

Shape (from the 2026-12-16/17 burst windows): four decoders running through the
burst (6,000 output tokens each) and four long prompts (p1..p4) arriving at 8,
18, 28 and 38 seconds, so the decoders stay in contention through every prefill.
Run on the head node against the dev arm that is up:
    burst_replay.py LABEL EXPECTED_DEADLINE REPLAY_DIR OUT_DIR
EXPECTED_DEADLINE is the SPARK_DS41F_DECODE_DEADLINE_MS value of the arm ("unset"
for the control, "96" for the candidate). Writes prometheus-1s.jsonl, requests.jsonl,
engine.log and summary.txt in OUT_DIR. Exit 0 when all 4 decoders and 4 long
prompts succeeded with no errors; 3 when the container is not the expected arm;
1 on a failed run.
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

label, expected_deadline, RDIR, OUT = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
BASE = os.environ.get("S2_BASE_URL", "http://127.0.0.1:8000")
MODEL = "deepseek-v4.1-flash"
os.makedirs(OUT, exist_ok=True)


def post(path, body, timeout):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp), time.time() - t, None
    except Exception as exc:  # noqa: BLE001 - recorded per request
        return None, time.time() - t, f"{type(exc).__name__}: {str(exc)[:120]}"


# ---- 0. the arm that is up (docker on the head node; brief already booted and gated it)
env = subprocess.run(
    ["docker", "inspect", "spark-ds41f", "--format", "{{range .Config.Env}}{{println .}}{{end}}"],
    capture_output=True,
    text=True,
).stdout.splitlines()


def env_value(name):
    prefix = name + "="
    for line in env:
        if line.startswith(prefix):
            return line[len(prefix) :]
    return None


deadline_now = env_value("SPARK_DS41F_DECODE_DEADLINE_MS") or "unset"
guard_now = env_value("SPARK_DS41F_DECODE_DEADLINE_GUARD_MS") or "unset"
tier_now = env_value("SPARK_DS41F_PREFILL_CHUNK_TIER") or "unset"
dev = env_value("VLLM_SERVER_DEV_MODE") == "1"
with open(os.path.join(OUT, "summary.txt"), "w") as handle:
    handle.write(
        f"label={label}\n"
        f"deadline_expected={expected_deadline}\n"
        f"deadline_in_container={deadline_now}\n"
        f"guard_in_container={guard_now}\n"
        f"tier_expected=8192\n"
        f"tier_in_container={tier_now}\n"
        f"dev_mode={'yes' if dev else 'no'}\n"
    )
if deadline_now != expected_deadline or tier_now != "8192" or not dev:
    print(
        "STOP: the container is not the arm I was told to measure. "
        f"deadline={deadline_now} (want {expected_deadline}), tier={tier_now} (want 8192), dev={dev}"
    )
    sys.exit(3)

# ---- health first
try:
    with urllib.request.urlopen(BASE + "/health", timeout=10) as resp:
        health = resp.status
except Exception as exc:  # noqa: BLE001
    print(f"STOP: /health failed: {exc}")
    sys.exit(1)
if health != 200:
    print(f"STOP: /health returned {health}")
    sys.exit(1)

# ---- 1. sampler: /metrics every second
stop = threading.Event()


def sample():
    names = (
        "vllm:num_requests_running",
        "vllm:num_requests_waiting",
        "vllm:iteration_tokens_total_count",
        "vllm:generation_tokens_total",
        "vllm:spec_decode_num_accepted_tokens_total",
    )
    with open(os.path.join(OUT, "prometheus-1s.jsonl"), "w") as handle:
        while not stop.is_set():
            try:
                txt = urllib.request.urlopen(BASE + "/metrics", timeout=5).read().decode()
                values = {}
                for line in txt.splitlines():
                    for name in names:
                        if line.startswith(name + "{"):
                            try:
                                values[name.split(":")[1]] = float(line.rsplit(" ", 1)[1])
                            except ValueError:
                                pass
                values["t"] = round(time.time(), 3)
                handle.write(json.dumps(values) + "\n")
            except Exception as exc:  # noqa: BLE001
                handle.write(json.dumps({"t": round(time.time(), 3), "err": str(exc)[:80]}) + "\n")
            stop.wait(1.0)


thread = threading.Thread(target=sample, daemon=True)
thread.start()

# ---- 2. four decoders, 6,000 output tokens each (outlast the four prefills)
reqs = []
lock = threading.Lock()


def decoder(index):
    t0 = time.time()
    data, secs, err = post(
        "/v1/chat/completions",
        {
            "model": MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Write a long, plain explanation of how a library catalog is "
                        f"organised, section by section. Part {index}."
                    ),
                }
            ],
            "max_tokens": 6000,
            "temperature": 0.0,
            "stream": False,
        },
        900,
    )
    with lock:
        reqs.append(
            {
                "kind": "decoder",
                "i": index,
                "rc": "ok" if data else "err",
                "secs": round(secs, 2),
                "prompt_tokens": (data or {}).get("usage", {}).get("prompt_tokens"),
                "completion_tokens": (data or {}).get("usage", {}).get("completion_tokens"),
                "err": err,
                "t_start": round(t0, 3),
                "t_done": round(time.time(), 3),
            }
        )


threads = [threading.Thread(target=decoder, args=(i,), daemon=True) for i in range(4)]
for t in threads:
    t.start()
time.sleep(8)

# ---- 3. the four long prompts, 10 s apart
long_done = []


def long_prompt(name):
    text = open(os.path.join(RDIR, name + ".txt")).read()
    t0 = time.time()
    data, secs, err = post(
        "/v1/chat/completions",
        {
            "model": MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": text
                    + "\n\nIn one short sentence, what is the text above about?",
                }
            ],
            "max_tokens": 40,
            "temperature": 0.0,
            "stream": False,
        },
        900,
    )
    with lock:
        long_done.append(
            {
                "kind": "long",
                "name": name,
                "rc": "ok" if data else "err",
                "secs": round(secs, 2),
                "ttft_approx_s": round(secs - 0.04 * 0.03, 1),
                "prompt_tokens": (data or {}).get("usage", {}).get("prompt_tokens"),
                "err": err,
                "t_start": round(t0, 3),
                "t_done": round(time.time(), 3),
            }
        )


for name in ("p1", "p2", "p3", "p4"):
    threading.Thread(target=long_prompt, args=(name,), daemon=True).start()
    time.sleep(10)

# ---- 4. wait for everything, stop sampling
for t in threads:
    t.join(timeout=900)
deadline = time.time() + 600
while len(long_done) < 4 and time.time() < deadline:
    time.sleep(2)
stop.set()
thread.join(timeout=5)

with open(os.path.join(OUT, "requests.jsonl"), "w") as handle:
    for item in sorted(reqs + long_done, key=lambda r: r.get("t_start", r.get("t_done", 0))):
        handle.write(json.dumps(item) + "\n")

# ---- 5. the engine log for this container
log = subprocess.run(["docker", "logs", "spark-ds41f"], capture_output=True, text=True)
with open(os.path.join(OUT, "engine.log"), "w") as handle:
    handle.write(log.stdout + log.stderr)

# ---- 6. summary
dec = [r for r in reqs if r["rc"] == "ok"]
lg = [r for r in long_done if r["rc"] == "ok"]
tok_ps = sorted(r["completion_tokens"] / r["secs"] for r in dec)
lines = [
    f"decoders ok: {len(dec)}/4   per-decoder tok/s: {[round(x, 1) for x in tok_ps]}",
    f"long prompts ok: {sum(1 for r in lg if r['rc'] == 'ok')}/4   prompt_tokens: {[r.get('prompt_tokens') for r in sorted(lg, key=lambda r: r['name'])]}",
    f"long prompt wall seconds (pre fill + 40 tokens): {sorted(round(r['secs'], 1) for r in lg)}",
    f"longest_prompt_s={max((r['secs'] for r in lg), default=0.0):.2f}",
    f"errors: {[r['err'] for r in reqs + long_done if r['err']]}",
]
with open(os.path.join(OUT, "summary.txt"), "a") as handle:
    handle.write("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(0 if len(dec) == 4 and len(lg) == 4 and not any(r["err"] for r in reqs + long_done) else 1)
