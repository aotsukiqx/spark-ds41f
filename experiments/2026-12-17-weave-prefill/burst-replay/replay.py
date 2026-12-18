#!/usr/bin/env python3
"""item 104: replay the burst against the running service and read what it does.

Shape (from the production log, 2026-12-16 13:20 to 13:27 UTC): four long prompts of
167k, 262k, 322k and 267k tokens completing their prefill within about 130 s while a
few streams were decoding.

Sends requests. Only run inside the window, against the arm that is up.
  replay.py <label> <tier expected> <replay dir> <out dir>
Writes: <out dir>/prometheus-1s.jsonl, requests.jsonl, engine.log, summary.txt
"""
import json, os, sys, threading, time, urllib.request, subprocess

label, tier, RDIR, OUT = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
BASE = "http://192.168.2.23:8000"
MODEL = "deepseek-v4.1-flash"
os.makedirs(OUT, exist_ok=True)

def post(path, body, timeout):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
        return d, time.time() - t, None
    except Exception as e:
        return None, time.time() - t, f"{type(e).__name__}: {str(e)[:120]}"

# ---- 0. the arm that is up
env = subprocess.run(["/usr/bin/ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "sparkeb1a",
                      "docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}'"],
                     capture_output=True, text=True).stdout
tier_now = [l for l in env.splitlines() if l.startswith("SPARK_DS41F_PREFILL_CHUNK_TIER=")]
tier_now = tier_now[0].split("=")[1] if tier_now else "(unset)"
dev = "VLLM_SERVER_DEV_MODE" in env
with open(os.path.join(OUT, "summary.txt"), "w") as f:
    f.write(f"label={label}\ntier_expected={tier}\ntier_in_container={tier_now}\ndev_mode={'yes' if dev else 'no'}\n")
if tier_now != tier or dev:
    print(f"STOP: the container is not the arm I was told to measure. tier={tier_now} dev={dev}")
    sys.exit(3)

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
                            try: v[n.split(":")[1]] = float(line.rsplit(" ", 1)[1])
                            except ValueError: pass
                v["t"] = round(time.time(), 3)
                f.write(json.dumps(v) + "\n")
            except Exception as e:
                f.write(json.dumps({"t": round(time.time(), 3), "err": str(e)[:80]}) + "\n")
            stop.wait(1.0)
th = threading.Thread(target=sample, daemon=True); th.start()

# ---- 2. four decoders that keep decoding through the burst (about 6000 output tokens each, so they outlast the four prefills)
reqs = []
lock = threading.Lock()
def decoder(i):
    d, dt, err = post("/v1/chat/completions", {"model": MODEL, "messages": [{"role": "user", "content": f"Write a long, plain explanation of how a library catalog is organised, section by section. Part {i}."}], "max_tokens": 6000, "temperature": 0.0, "stream": False}, 900)
    with lock:
        reqs.append({"kind": "decoder", "i": i, "rc": "ok" if d else "err", "secs": round(dt, 2), "prompt_tokens": (d or {}).get("usage", {}).get("prompt_tokens"), "completion_tokens": (d or {}).get("usage", {}).get("completion_tokens"), "err": err, "t_done": round(time.time(), 3)})
ths = [threading.Thread(target=decoder, args=(i,), daemon=True) for i in range(4)]
for t in ths: t.start()
time.sleep(8)                      # into steady decode, then the burst at once: the decoders must still be running through every prefill

# ---- 3. the four long prompts, 10 s apart
long_done = []
def long(name):
    text = open(os.path.join(RDIR, name + ".txt")).read()
    t0 = time.time()
    d, dt, err = post("/v1/chat/completions", {"model": MODEL, "messages": [{"role": "user", "content": text + "\n\nIn one short sentence, what is the text above about?"}], "max_tokens": 40, "temperature": 0.0, "stream": False}, 900)
    with lock:
        long_done.append({"kind": "long", "name": name, "rc": "ok" if d else "err", "secs": round(dt, 2), "ttft_approx_s": round(dt - 0.04 * 0.03, 1), "prompt_tokens": (d or {}).get("usage", {}).get("prompt_tokens"), "err": err, "t_start": round(t0, 3), "t_done": round(time.time(), 3)})
t0 = time.time()
for name in ("p1", "p2", "p3", "p4"):
    threading.Thread(target=long, args=(name,), daemon=True).start()
    time.sleep(10)

# ---- 4. wait for everything, stop sampling
for t in ths: t.join(timeout=900)
deadline = time.time() + 600
while len(long_done) < 4 and time.time() < deadline:
    time.sleep(2)
stop.set(); th.join(timeout=5)

with open(os.path.join(OUT, "requests.jsonl"), "w") as f:
    for r in sorted(reqs + long_done, key=lambda r: r.get("t_start", r.get("t_done", 0))):
        f.write(json.dumps(r) + "\n")

# ---- 5. the engine log for this container
log = subprocess.run(["/usr/bin/ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "sparkeb1a", "docker logs spark-ds41f 2>&1"],
                     capture_output=True, text=True).stdout
open(os.path.join(OUT, "engine.log"), "w").write(log)

# ---- 6. summary
dec = [r for r in reqs if r["rc"] == "ok"]
lg = [r for r in long_done]
tok_ps = sorted(r["completion_tokens"] / r["secs"] for r in dec) if dec else []
lines = [
    f"decoders ok: {len(dec)}/4   per-decoder tok/s: {[round(x, 1) for x in tok_ps]}",
    f"long prompts ok: {sum(1 for r in lg if r['rc'] == 'ok')}/4   prompt_tokens: {[r.get('prompt_tokens') for r in sorted(lg, key=lambda r: r['name'])]}",
    f"long prompt wall seconds (pre fill + 40 tokens): {sorted(round(r['secs'], 1) for r in lg)}",
    f"errors: {[r['err'] for r in reqs + lg if r['err']]}",
]
open(os.path.join(OUT, "summary.txt"), "a").write("\n".join(lines) + "\n")
print("\n".join(lines))
