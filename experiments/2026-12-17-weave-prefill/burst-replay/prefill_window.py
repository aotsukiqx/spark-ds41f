import json, sys
def load(d):
    rows = [json.loads(l) for l in open(d + "/prometheus-1s.jsonl") if l.strip().startswith("{")]
    return [r for r in rows if r.get("iteration_tokens_total_count") is not None]
def analyse(d):
    r = load(d)
    t0, t1 = r[0]["t"], r[-1]["t"]
    span = t1 - t0
    # a sample is "under prefill" when more than the 4 decoders are running
    under = [x for x in r if x["num_requests_running"] > 4]
    if len(under) < 2:
        return None
    # tokens generated during those seconds: sum of deltas between consecutive samples taken while under prefill
    gen = 0.0
    for a, b in zip(r, r[1:]):
        if b["num_requests_running"] > 4:
            gen += max(0.0, b["generation_tokens_total"] - a["generation_tokens_total"])
    secs = sum(1 for x in under)
    per_stream = gen / secs / 4 if secs else 0.0
    # worst 10-second window by per-stream tok/s
    worst = None
    for i in range(len(r) - 10):
        a, b = r[i], r[i + 10]
        dt = b["t"] - a["t"]
        if dt <= 0: continue
        v = (b["generation_tokens_total"] - a["generation_tokens_total"]) / dt / 4
        worst = v if worst is None else min(worst, v)
    waiting_secs = sum(1 for x in r if x["num_requests_waiting"] > 0)
    return dict(samples=len(r), span=round(span), under_secs=secs, under_pct=round(100*secs/len(r)),
                per_stream_under=round(per_stream, 1), worst10=round(worst, 1) if worst is not None else None,
                waiting_pct=round(100*waiting_secs/len(r)))
for run, order in (("run-1217", ("base8192","tier4096","tier2048")), ("run-1217-rev", ("tier2048","tier4096","base8192"))):
    print("==", run, "(ran in this order:", " -> ".join(o.replace("base","").replace("tier","") for o in order) + ")")
    print("  %-10s %7s %9s %8s %12s %10s %10s" % ("tier","samples","span_s","under_s","under_%","tok/s/stream","worst_10s"))
    for d in order:
        a = analyse(f"{run}/{d}")
        if a is None:
            print("  %-10s (no samples with running>4)" % d); continue
        print("  %-10s %7d %9d %8d %11d%% %12.1f %10.1f" % (d.replace("base","").replace("tier",""), a["samples"], a["span"], a["under_secs"], a["under_pct"], a["per_stream_under"], a["worst10"]))
    print()
