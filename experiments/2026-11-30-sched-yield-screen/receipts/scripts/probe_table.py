#!/usr/bin/env python3
"""A long-prompt TTFT probe's rows: the long prompts' TTFTs, and the short turns' TTFT beside
them, split by whether a long prompt was prefilling when the turn was sent.

usage: probe_table.py LABEL.json [LABEL.json ...]

LABEL.json is probe_ttft.py's summary; the run's per-request table beside it
(LABEL-poisson.json) gives every short turn's send time and time to first token, relative to
the run's start. The long prompts went one after another from --delay seconds in, each
finishing at its first token, so their windows follow from their TTFTs. A short turn sent in
one of those windows waited beside a long prefill; one sent outside waited on other short
turns only. Quantiles are over the turns of the run; each run is one draw.
"""
import json
import sys


def quantile(values, q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return float("nan")
    at = (len(ordered) - 1) * q
    low, high = int(at), min(int(at) + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (at - low)


def rows(path: str) -> dict:
    summary = json.load(open(path))
    table = json.load(open(path.replace(".json", "-poisson.json")))["request_table"]
    columns, sent_at, first_at = table["columns"], table["columns"].index("sent"), table["columns"].index("first")
    ttfts = [s["ttft_s"] for s in summary["long_prompt_ttft_s"]]
    windows, start = [], summary["prefill"]["started_after_s"]
    for ttft in ttfts:
        windows.append((start, start + ttft))
        start += ttft
    during, outside, inflight = [], [], []
    for row in table["rows"]:
        if row[first_at] is None or row[sent_at] is None:
            continue
        ttft = row[first_at] - row[sent_at]
        (during if any(a <= row[sent_at] < b for a, b in windows) else outside).append(ttft)
    during, outside, inflight, during_tpot = [], [], [], []
    last_at, end_at, tokens_at = table["columns"].index("last"), table["columns"].index("end"), table["columns"].index("completion_tokens")
    for row in table["rows"]:
        if row[first_at] is None or row[sent_at] is None:
            continue
        ttft = row[first_at] - row[sent_at]
        beside = any(a <= row[sent_at] < b for a, b in windows)
        (during if beside else outside).append(ttft)
        if beside and row[last_at] is not None and row[tokens_at] and row[tokens_at] > 1:
            during_tpot.append((row[last_at] - row[first_at]) / (row[tokens_at] - 1) * 1000)
        inflight.append(sum(1 for other in table["rows"]
                            if other[sent_at] is not None and other[sent_at] <= row[sent_at]
                            and other[end_at] is not None and other[end_at] > row[sent_at]))
    return {"label": summary["label"], "rate": summary["rate_per_s"], "tokens": summary.get("max_tokens", 256),
            "long": ttfts, "during": during, "outside": outside, "during_tpot": during_tpot,
            "inflight": max(inflight or [0]), "sent": table["rows"], "run_s": summary["poisson"]["seconds"]}

def fmt(values, q) -> str:
    return f"{quantile(values, q):6.2f}" if values else "   -  "


def main() -> int:
    for path in sys.argv[1:]:
        r = rows(path)
        print(f"== {r['label']}: short stream {r['rate']} req/s x {r['tokens']} tokens; {len(r['sent'])} short turns, "
              f"up to {r['inflight']} in flight")
        for name, values in (("sent while a long prompt prefilled", r["during"]), ("sent otherwise", r["outside"]),
                             ("every short turn", r["during"] + r["outside"])):
            print(f"   short TTFT {name:36s} n={len(values):3d}  p50 {fmt(values, .5)}  p90 {fmt(values, .9)}"
                  f"  p99 {fmt(values, .99)}  max {fmt(values, 1)}")
        if r["during_tpot"]:
            print(f"   short TPOT, a turn beside a long prompt (ms)    n={len(r['during_tpot']):3d}"
                  f"  p50 {fmt(r['during_tpot'], .5)}  p90 {fmt(r['during_tpot'], .9)}")


if __name__ == "__main__":
    sys.exit(main())
