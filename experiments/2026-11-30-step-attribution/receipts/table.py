#!/usr/bin/env python3
"""Table of the step-attribution runs against the 2026-11-30 step-scaling controls.

python3 table.py <this round's runs dir> <step-scaling runs dir> [prefill bench.json ...]
"""
import json, sys
from pathlib import Path

CONTROL = {"v1-k1": "a-k1", "v1-k16": "a-k16", "v2-k1": "a-k1", "v2-k16": "a-k16",
           "v3-ctx0": "b-ctx0", "v3-ctx131072": "b-ctx131072"}
ORDER = ["v1-k1", "v1-k16", "v2-k16", "v2-k1", "v3-ctx0", "v3-ctx131072"]


def row(path):
    r = json.loads(path.read_text())
    s, w = r["summary"], r["workload"]
    srv, lat, req = s["server"], s["latency"], s["requests"]
    steps = srv["steps_per_s"]
    step_ci = steps.get("ci95_pct")

    def stat(name, scale=1, digits=2):
        v = srv.get(name)
        return None if not v or v.get("mean") is None else round(v["mean"] * scale, digits)

    return {
        "run": path.stem, "streams": w["concurrency"], "k": w["prompt_count"], "context": w["context_tokens"],
        "prompts_sha256": w["prompts_sha256"][:12],
        "step_ms": round(1000 / steps["mean"], 1), "step_ci_pct": None if step_ci is None else round(step_ci, 1),
        "tok_step": stat("output_tokens_per_step"),
        "tok_stream_step": (round(stat("output_tokens_per_step") / w["concurrency"], 2)
                            if stat("output_tokens_per_step") is not None else None),
        "sched_tok_step": stat("scheduled_tokens_per_step"),
        "out_tps": round(s["output_tps"]["mean"], 1),
        "out_tps_ci_pct": round(s["output_tps"]["ci95_pct"], 1),
        "per_stream_tps": round(lat["per_user_tps"]["mean"], 2),
        "ttft_p50_ms": round(lat["ttft_s"]["p50"] * 1000), "ttft_p99_ms": round(lat["ttft_s"]["p99"] * 1000),
        "tpot_p50_ms": round(lat["tpot_ms"]["p50"], 1),
        "accepted_per_draft": stat("accepted_per_draft", 1, 3),
        "verified_per_draft": stat("draft_tokens_per_draft", 1, 3),
        "requests": req["sent"], "failed": req["failed"], "foreign": req["foreign"],
        "preemptions": stat("preemptions", 1, 2),
        "prefix_hit": (round(srv["prefix_cache_hit_rate"]["mean"], 3)
                       if srv.get("prefix_cache_hit_rate") and srv["prefix_cache_hit_rate"].get("mean") is not None
                       else None),
        "docs": [d["tokens"] for d in r.get("documents", [])] or None,
        "started_utc": r.get("started_utc"),
    }


runs, control = Path(sys.argv[1]), Path(sys.argv[2])
rows = {}
for path in sorted(runs.glob("*.json")):
    if path.stem in CONTROL:
        rows[path.stem] = row(path)
ctrl = {}
for name in sorted(set(CONTROL.values())):
    p = control / f"{name}.json"
    if p.is_file():
        ctrl[name] = row(p)
for name in ORDER:
    if name in rows and CONTROL[name] in ctrl:
        a, b = rows[name], ctrl[CONTROL[name]]
        assert a["prompts_sha256"] == b["prompts_sha256"], (name, a["prompts_sha256"], b["prompts_sha256"])
        a["control"] = CONTROL[name]
        a["d_step_ms"] = round(a["step_ms"] - b["step_ms"], 1)
        a["d_out_tps_pct"] = round(100 * (a["out_tps"] / b["out_tps"] - 1), 1)
        a["control_step_ms"] = b["step_ms"]
        a["control_out_tps"] = b["out_tps"]
out = [rows[n] for n in ORDER if n in rows]
Path(runs, "table.json").write_text(json.dumps({"runs": out, "controls": ctrl}, indent=1) + "\n")
print(json.dumps(out, indent=1))
for extra in sys.argv[3:]:
    print("==", extra)
    print(Path(extra).read_text()[:4000])
