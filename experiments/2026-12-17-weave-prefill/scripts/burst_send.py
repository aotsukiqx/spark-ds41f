#!/usr/bin/env python3
"""The burst replay on the head node: sends the requests, samples /metrics every second, writes the
per-request record. The arm check and the engine log are replay.sh's.

usage: burst_send.py PROMPTS_DIR OUT_DIR

Shape (the production burst of 2026-12-16 13:20-13:27 UTC, four long prompts of 170K, 262K, 322K and 267K
tokens completing their prefill within about 130 s while a few streams decoded): four decoders that keep
decoding through the burst (max_tokens 6,000 each, so they outlast the four prefills), then from the 8th
second the four long prompts 10 s apart, each asking for 40 tokens. Byte-for-byte the coordinator's
2026-12-16-burst-replay.py in what it sends; this copy runs where the server is (no ssh), and takes its
directories as arguments.

Writes OUT_DIR/prometheus-1s.jsonl and OUT_DIR/requests.jsonl. Exit 0 when every request completed, 1 when
one failed (the failing ones are in requests.jsonl).
"""
import json
import os
import sys
import threading
import time
import urllib.request

BASE = "http://127.0.0.1:8000"
MODEL = "deepseek-v4.1-flash"
PDIR, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)


def post(path, body, timeout):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
        return d, time.time() - t, None
    except Exception as e:  # noqa: BLE001 - the error is the record
        return None, time.time() - t, f"{type(e).__name__}: {str(e)[:120]}"


# ---- 1. sampler: /metrics every second
stop = threading.Event()


def sample():
    names = ("vllm:num_requests_running", "vllm:num_requests_waiting", "vllm:iteration_tokens_total_count",
             "vllm:generation_tokens_total", "vllm:spec_decode_num_accepted_tokens_total")
    with open(os.path.join(OUT, "prometheus-1s.jsonl"), "w") as f:
        while not stop.is_set():
            try:
                txt = urllib.request.urlopen(BASE + "/metrics", timeout=5).read().decode()
                v = {}
                for line in txt.splitlines():
                    for n in names:
                        if line.startswith(n + "{"):
                            try:
                                v[n.split(":")[1]] = float(line.rsplit(" ", 1)[1])
                            except ValueError:
                                pass
                v["t"] = round(time.time(), 3)
                f.write(json.dumps(v) + "\n")
            except Exception as e:  # noqa: BLE001
                f.write(json.dumps({"t": round(time.time(), 3), "err": str(e)[:80]}) + "\n")
            stop.wait(1.0)


th = threading.Thread(target=sample, daemon=True)
th.start()

# ---- 2. four decoders that keep decoding through the burst
reqs = []
lock = threading.Lock()


def decoder(i):
    d, dt, err = post("/v1/chat/completions", {"model": MODEL, "messages": [{"role": "user", "content": f"Write a long, plain explanation of how a library catalog is organised, section by section. Part {i}."}], "max_tokens": 6000, "temperature": 0.0, "stream": False}, 900)
    with lock:
        reqs.append({"kind": "decoder", "i": i, "rc": "ok" if d else "err", "secs": round(dt, 2), "prompt_tokens": (d or {}).get("usage", {}).get("prompt_tokens"), "completion_tokens": (d or {}).get("usage", {}).get("completion_tokens"), "err": err, "t_done": round(time.time(), 3)})


ths = [threading.Thread(target=decoder, args=(i,), daemon=True) for i in range(4)]
for t in ths:
    t.start()
time.sleep(8)  # into steady decode, then the burst at once

# ---- 3. the four long prompts, 10 s apart
long_done = []


def long(name):
    text = open(os.path.join(PDIR, name + ".txt")).read()
    t0 = time.time()
    d, dt, err = post("/v1/chat/completions", {"model": MODEL, "messages": [{"role": "user", "content": text + "\n\nIn one short sentence, what is the text above about?"}], "max_tokens": 40, "temperature": 0.0, "stream": False}, 900)
    with lock:
        long_done.append({"kind": "long", "name": name, "rc": "ok" if d else "err", "secs": round(dt, 2), "prompt_tokens": (d or {}).get("usage", {}).get("prompt_tokens"), "err": err, "t_start": round(t0, 3), "t_done": round(time.time(), 3)})


for name in ("p1", "p2", "p3", "p4"):
    threading.Thread(target=long, args=(name,), daemon=True).start()
    time.sleep(10)

# ---- 4. wait for everything, stop sampling
for t in ths:
    t.join(timeout=900)
deadline = time.time() + 600
while len(long_done) < 4 and time.time() < deadline:
    time.sleep(2)
stop.set()
th.join(timeout=5)

with open(os.path.join(OUT, "requests.jsonl"), "w") as f:
    for r in sorted(reqs + long_done, key=lambda r: r.get("t_start", r.get("t_done", 0))):
        f.write(json.dumps(r) + "\n")

# ---- 5. summary
dec = [r for r in reqs if r["rc"] == "ok"]
lg = [r for r in long_done]
tok_ps = sorted(r["completion_tokens"] / r["secs"] for r in dec) if dec else []
lines = [
    f"decoders ok: {len(dec)}/4   per-decoder tok/s: {[round(x, 1) for x in tok_ps]}",
    f"long prompts ok: {sum(1 for r in lg if r['rc'] == 'ok')}/4   prompt_tokens: {[r.get('prompt_tokens') for r in sorted(lg, key=lambda r: r['name'])]}",
    f"long prompt wall seconds (pre fill + 40 tokens): {sorted(round(r['secs'], 1) for r in lg)}",
    f"errors: {[r['err'] for r in reqs + lg if r['err']]}",
]
with open(os.path.join(OUT, "summary.txt"), "a") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(0 if len(dec) == 4 and sum(1 for r in lg if r["rc"] == "ok") == 4 else 1)
