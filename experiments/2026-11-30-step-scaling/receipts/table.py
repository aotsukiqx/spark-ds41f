#!/usr/bin/env python3
"""Table of the step-scaling runs: python3 table.py <runs dir>"""
import json, sys
from pathlib import Path

rows = []
for path in sorted(Path(sys.argv[1]).glob("*.json")):
    r = json.loads(path.read_text())
    s, w = r["summary"], r["workload"]
    srv, lat = s["server"], s["latency"]
    steps = srv["steps_per_s"]["mean"]
    rows.append({
        "run": path.stem, "streams": w["concurrency"], "k": w["prompt_count"], "context": w["context_tokens"],
        "step_ms": round(1000 / steps, 1), "step_ci": srv["steps_per_s"].get("ci95_pct"),
        "tok_step": round(srv["output_tokens_per_step"]["mean"], 2),
        "tok_stream_step": round(srv["output_tokens_per_step"]["mean"] / w["concurrency"], 2),
        "out_tps": round(s["output_tps"]["mean"], 1), "out_tps_ci": s["output_tps"].get("ci95_pct"),
        "per_stream_tps": round(s["latency"]["per_user_tps"]["mean"], 2),
        "ttft_p50_ms": round(lat["ttft_s"]["p50"] * 1000), "ttft_p99_ms": round(lat["ttft_s"]["p99"] * 1000),
        "accepted_per_draft": round(srv["accepted_per_draft"]["mean"], 3),
        "verified_per_draft": round(srv["draft_tokens_per_draft"]["mean"], 3),
        "requests": s["requests"]["sent"], "failed": s["requests"]["failed"], "foreign": s["requests"]["foreign"],
        "prefix_hit": srv.get("prefix_cache_hit_rate", {}).get("mean"),
        "docs": [d["tokens"] for d in r.get("documents", [])] or None,
    })
print(json.dumps(rows, indent=1))
if rows:
    h = list(rows[0])
    h = [x for x in h if x != "docs"]
    print("| " + " | ".join(h) + " |")
    print("|" + "---|" * len(h))
    for r in rows:
        print("| " + " | ".join(str(r[x]) for x in h) + " |")
