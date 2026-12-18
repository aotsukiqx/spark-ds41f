#!/usr/bin/env python3
"""Read one burst replay from the engine's own 10-second line, the Prometheus reading beside it.

usage: burst_read.py OUT_DIR [LABEL]

The owner ruled (2026-12-17): the engine's 10-second line is the record; Prometheus samples, whose
interval stretches to 5-20 s while requests block, are the reference. The line
(vllm/v1/metrics/loggers.py, "Avg prompt throughput"): ``Avg prompt throughput: X tokens/s, Avg generation
throughput: Y tokens/s, Running: N reqs, Waiting: M reqs[, Deferred: D reqs], ...``, one every 10 s of
busy engine. A window is "under prefill" when ``Running > 4``: the four decoders and at least one prefill.
Over those windows the four streams' per-stream rate is the mean of ``Y / 4``; the worst 10 s is the
minimum of ``Y / 4``. The prompt tokens the line reports are a prompt's tokens in the window it ended in
(not a step rate), so the prefill rate is taken from requests.jsonl: the four prompts' tokens over the
span from the first start to the last done.

Reads OUT_DIR/engine.log, requests.jsonl and prometheus-1s.jsonl. Exit 0 when both readings were made,
2 when the engine log has no 10-second line under prefill, 3 when requests.jsonl lacks a long prompt.
"""
import json
import re
import sys
from pathlib import Path

LINE = re.compile(
    r"Avg prompt throughput: ([\d.]+) tokens/s, Avg generation throughput: ([\d.]+) tokens/s, "
    r"Running: (\d+) reqs, Waiting: (\d+) reqs(?:, Deferred: (\d+) reqs)?"
)
DECODERS = 4


def engine_rows(log: str):
    """(prompt tok/s, generation tok/s, running, waiting, deferred) per 10-second line, in order."""
    rows = []
    for raw in log.splitlines():
        m = LINE.search(raw)
        if m:
            deferred = int(m.group(5)) if m.group(5) is not None else 0
            rows.append((float(m.group(1)), float(m.group(2)), int(m.group(3)), int(m.group(4)), deferred))
    return rows


def read_engine(rows):
    under = [r for r in rows if r[2] > DECODERS]
    if not under:
        return None
    per_stream = [r[1] / DECODERS for r in under]
    waiting = sum(1 for r in under if r[3] > 0)
    return {
        "windows": len(under),
        "under_s": 10 * len(under),
        "per_stream": sum(per_stream) / len(per_stream),
        "worst_10s": min(per_stream),
        "gen_min": min(r[1] for r in under),
        "waiting_pct": 100.0 * waiting / len(under),
        "deferred_max": max(r[4] for r in under),
    }


def read_requests(directory: Path):
    path = directory / "requests.jsonl"
    if not path.is_file():
        return None
    longs = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    longs = [r for r in longs if r.get("kind") == "long"]
    if len(longs) != 4:
        return None
    longs.sort(key=lambda r: r["name"])
    tokens = sum(r["prompt_tokens"] for r in longs if r.get("prompt_tokens"))
    span = max(r["t_done"] for r in longs) - min(r["t_start"] for r in longs)
    return {
        "names": [r["name"] for r in longs],
        "ok": sum(1 for r in longs if r["rc"] == "ok"),
        "prompt_tokens": [r.get("prompt_tokens") for r in longs],
        "wall_s": [round(r["secs"], 1) for r in longs],
        "prefill_tok_s": tokens / span if span > 0 else 0.0,
        "span_s": round(span, 1),
    }


def prometheus(directory: Path):
    """The 2026-12-16 reading (prefill_window.py's), on the samples, for the reference column."""
    path = directory / "prometheus-1s.jsonl"
    if not path.is_file():
        return None
    r = [json.loads(l) for l in path.read_text().splitlines() if l.strip().startswith("{")]
    r = [x for x in r if x.get("iteration_tokens_total_count") is not None]
    under = [x for x in r if x["num_requests_running"] > DECODERS]
    if len(under) < 2:
        return None
    gen = 0.0
    secs = 0.0
    for a, b in zip(r, r[1:]):
        if b["num_requests_running"] > DECODERS:
            gen += max(0.0, b["generation_tokens_total"] - a["generation_tokens_total"])
            secs += b["t"] - a["t"]
    per_stream = gen / secs / DECODERS if secs else 0.0
    worst = None
    for i in range(len(r) - 10):
        a, b = r[i], r[i + 10]
        dt = b["t"] - a["t"]
        if dt <= 0:
            continue
        v = (b["generation_tokens_total"] - a["generation_tokens_total"]) / dt / DECODERS
        worst = v if worst is None else min(worst, v)
    return {"under_s": round(secs), "per_stream": per_stream, "worst_10s": worst}


def main(argv):
    if len(argv) < 2:
        print(__doc__.splitlines()[0])
        return 2
    directory = Path(argv[1])
    label = argv[2] if len(argv) > 2 else directory.name
    log = (directory / "engine.log").read_text() if (directory / "engine.log").is_file() else ""
    engine = read_engine(engine_rows(log))
    requests = read_requests(directory)
    if engine is None or requests is None:
        print(f"{label}: engine rows under prefill={engine} requests={requests is not None}")
        return 2 if engine is None else 3
    prom = prometheus(directory)
    startup = [l for l in log.splitlines() if "prefill weave beside decode streams" in l or "prefill chunks beside decode streams" in l]
    print(f"== {label}")
    for line in startup[:2]:
        print("  startup: " + line.split("] ", 1)[-1][:260])
    print(f"  engine line (the record): {engine['windows']} windows under prefill ({engine['under_s']} s), "
          f"per-stream decode {engine['per_stream']:.1f} tok/s, worst 10 s {engine['worst_10s']:.1f} tok/s "
          f"(generation {engine['gen_min']:.1f} tok/s over four streams), waiting>0 in {engine['waiting_pct']:.0f}% of them, "
          f"deferred max {engine['deferred_max']}")
    print(f"  long prompts: {requests['ok']}/4 ok, prompt_tokens {requests['prompt_tokens']}, "
          f"wall s {requests['wall_s']}, prefill {requests['prefill_tok_s']:.0f} tok/s over the {requests['span_s']} s span")
    if prom is not None:
        print(f"  prometheus (reference): under prefill {prom['under_s']} s, per-stream {prom['per_stream']:.1f} tok/s, "
              f"worst 10 s {prom['worst_10s']:.1f} tok/s")
    else:
        print("  prometheus (reference): no samples under prefill")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
