#!/usr/bin/env python3
"""keyrows.py RUN_DIR [RUN_DIR...] : the rows the README table quotes, from a suite run directory: per step, the
headline metrics (closed loops: output tok/s and the window's means; stalls: worst decode wait, decode step p90 and
mean, prefill tok/s under decode, probe TTFT; prefill: tok/s a size; grid: the decode geometric mean; model:
acceptance and perplexity; single-stream and sampled as the loops). One JSON line a run."""
import json, math, sys
from pathlib import Path


def load(d, name):
    p = Path(d) / name
    return json.loads(p.read_text()) if p.is_file() else None


def geo(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def m(x):
    """A Sonar statistic's mean (its dicts carry mean/sd/ci95); scalars pass."""
    return x.get("mean") if isinstance(x, dict) else x


def rows(d):
    out = {"label": str(d)}
    idx = load(d, "suite.json")
    if idx:
        out["suite"] = (idx.get("suite") or {}).get("name") if isinstance(idx.get("suite"), dict) else idx.get("suite")
        out["suite_sha256"] = str(idx.get("suite_sha256"))[:12]
        out["step_exits"] = {s["id"]: s.get("exit") for s in idx.get("steps", [])}
    for n in ("c16", "c8", "c8-context-131k", "c1"):
        j = load(d, n + ".json")
        if j and "summary" in j:
            s = j["summary"]
            out[n] = {"output_tps": round(m(s["output_tps"]), 2), "ci95_pct": round(s["output_tps"].get("ci95_pct", 0), 2),
                      "requests": (s.get("requests") or {}).get("sent")}
            sb = s.get("server") or {}
            if isinstance(sb, dict):
                for k in ("steps_per_s", "tokens_per_step", "rows_per_step", "accepted_per_draft", "verified_per_draft", "verified_rows_per_step"):
                    if k in sb: out[n][k] = round(m(sb[k]), 3)
    for n in ("stall-3", "stall-11", "stall-15"):
        j = load(d, n + ".json")
        if j and j.get("stall"):
            for e in j["stall"]:
                out[n] = {k: (round(m(e[k]), 4) if isinstance(m(e.get(k)), float) else m(e.get(k))) for k in
                          ("size", "prompt_tokens", "stall_s", "during_mean_s", "during_p90_s", "during_p99_s", "long_share", "admission_s", "tps", "probe_ttft_p50_s", "probe_ttft_max_s", "samples", "failed")}
    j = load(d, "prefill.json")
    if j and j.get("prefill"):
        out["prefill"] = []
        for e in j["prefill"]:
            keys = [k for k in e.keys()]
            out["prefill"].append({"size": e.get("size"), "tps": round(m(e.get("tps")), 1), "ci95_pct": round((e.get("tps") or {}).get("ci95_pct", 0), 2), "repeats": (e.get("tps") or {}).get("n"), "failed": e.get("failed")})
    j = load(d, "grid.json")
    if j and j.get("engine"):
        e = j["engine"]
        if isinstance(e, dict):
            out["grid"] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in e.items() if not isinstance(v, (list, dict))}
            for k, v in e.items():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    out["grid_" + k] = v[:25]
        else:
            out["grid"] = {"shapes": len(e), "decode_geomean_ms": round(geo([m(x["step_ms"]) for x in e]), 4),
                           "per_shape": {x["label"]: round(m(x["step_ms"]), 3) for x in e}}
    j = load(d, "poisson.json")
    if j and "summary" in j:
        s = j["summary"]; out["poisson"] = {"output_tps": round(m(s["output_tps"]), 2), "ci95_pct": round(s["output_tps"].get("ci95_pct", 0), 2), "requests": (s.get("requests") or {}).get("sent")}
    cond = load(d, "conditions.json")
    if cond:
        out["conditions"] = {k: v for k, v in cond.items() if not isinstance(v, (list, dict))}
    return out


for d in sys.argv[1:]:
    print(json.dumps(rows(d)))
