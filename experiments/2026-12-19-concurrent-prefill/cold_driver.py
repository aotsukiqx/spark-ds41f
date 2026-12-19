#!/usr/bin/env python3
"""Concurrent cold-prefill driver: N threads fire long-prompt requests at one instant.

Why this exists (round-1's suite cannot measure this): sonar's closed+context run primes every
document SERIALLY in its volley phase (sonar/load.py:131-141, each primed with max_tokens 1 and
the document's ONE stored salt, sonar/load.py:109) and the send phase reuses that salt
(sonar/load.py:66), so every send hits the prefix cache and skips the prefill. Sonar's cold
`prefill` subcommand (sonar/__main__.py:412-419) has no concurrency argument. This driver fires
N requests at one barrier, each with a FRESH cache_salt (sonar/load.py:66's default path:
``body["cache_salt"] = salt or uuid.uuid4().hex`` — salt is never passed here, so every request
misses), collects per-stream TTFT (first - sent from sonar client.stream_chat records) and
usage.prompt_tokens, and reports aggregate = sum(prompt_tokens) / max(TTFT).

Between every repeat and every point the driver POSTs /reset_prefix_cache (same endpoint sonar's
engine grid uses, sonar/engine.py:87). A failed reset is recorded in the run file and the point
is marked reset_ok=false — it is never silently kept as a cold reading.

Matrix (default): N in {1,2,4,8} x 32768, N in {1,2,4} x 131072. N=1 x 131072 is the c1
calibration anchor against the site's recorded 13.4 s (32K: 3.5 s, points n1-ctx32768); a repeat
outside the calibration band does not stop the run, it is flagged in the summary and the window
worker checks the 口径 before trusting the neighbours (brief section 4.3).

usage: python3 cold_driver.py URL --sonar-path PATH --output DIR [--label cold] [--repeats 3]
       [--max-tokens 1] [--points N:CTX,N:CTX] [--model NAME] [--dry-run]

--dry-run sends nothing: it prints and saves the barrier plan, per-slot document sizes, and the
first request's body summary per slot with its fresh cache_salt (proving per-request salts differ)
— the offline evidence that the driver cannot silently hit the prefix cache.
"""
import argparse
import datetime
import json
import sys
import threading
import time
import urllib.request
from pathlib import Path

QUESTION = "Summarize the document above in one sentence."
DEFAULT_MATRIX = ((1, 32768), (2, 32768), (4, 32768), (8, 32768),
                  (1, 131072), (2, 131072), (4, 131072))
CALIBRATION = {(1, 32768): 3.5, (1, 131072): 13.4}  # site-recorded c1 TTFT seconds
CAL_BAND = 0.35  # ±35% around the anchor: outside → flagged, worker checks 口径 first


def reset_prefix_cache(base_url: str, timeout: float = 120.0) -> bool:
    request = urllib.request.Request(base_url.rstrip("/") + "/reset_prefix_cache",
                                     data=b"null", method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= response.status < 300
    except Exception as error:  # recorded, never silent: a failed reset reads warm
        print(f"reset_prefix_cache failed: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        return False


def first_model(base_url: str) -> str:
    with urllib.request.urlopen(base_url.rstrip("/") + "/v1/models", timeout=30) as response:
        return json.load(response)["data"][0]["id"]


def run_point(url: str, model: str, n: int, context: int, repeat: int, docs: list,
              load, payload, client, output: Path, label: str) -> dict:
    """One barrier-synchronised volley of n cold requests. Returns the point-repeat record."""
    barrier = threading.Barrier(n)
    records: list = [None] * n

    def fire(slot: int):
        body = payload(model, {"id": f"cold-{label}-n{n}-ctx{context}-r{repeat}-s{slot}", "text": QUESTION},
                       load, vllm=True, extra_body={}, document=docs[slot]["text"], salt=None)
        salt = body["cache_salt"]
        barrier.wait()
        record = client.stream_chat(url, body, continuous_usage=True,
                                    timeout=max(900.0, context / 500.0), clock=time.monotonic)
        ttft = (record["first"] - record["sent"]) if record["first"] is not None else None
        records[slot] = {"slot": slot, "salt": salt, "ttft_s": ttft,
                         "prompt_tokens": record["prompt_tokens"],
                         "completion_tokens": record["completion_tokens"],
                         "error": record["error"], "sent": record["sent"], "first": record["first"]}

    threads = [threading.Thread(target=fire, args=(slot,)) for slot in range(n)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    sents = [r["sent"] for r in records if r]
    tts = [r["ttft_s"] for r in records if r and r["ttft_s"] is not None]
    toks = [r["prompt_tokens"] or 0 for r in records if r]
    failed = [r["slot"] for r in records if r and r["error"] is not None]
    max_ttft = max(tts) if tts else None
    aggregate = (sum(toks) / max_ttft) if (max_ttft and sum(toks)) else None
    skew = (max(sents) - min(sents)) if len(sents) > 1 else 0.0
    result = {"label": label, "point": {"n": n, "context": context}, "repeat": repeat,
              "started_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "model": model, "max_tokens_cap": load.max_tokens,
              "barrier_skew_s": round(skew, 4), "max_ttft_s": max_ttft,
              "sum_prompt_tokens": sum(toks), "aggregate_tps": aggregate,
              "per_stream_ttft_s": [round(r["ttft_s"], 3) if r and r["ttft_s"] is not None else None
                                     for r in records],
              "per_stream_salt_head": [r["salt"][:8] if r else None for r in records],
              "failed_slots": failed,
              "calibration_anchor_s": CALIBRATION.get((n, context)),
              "records": records}
    path = output / f"cold-n{n}-ctx{context}-r{repeat}.json"
    path.write_text(json.dumps(result, indent=1) + "\n")
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url", nargs="?", default="http://127.0.0.1:8000")
    ap.add_argument("--sonar-path", required=True, help="the Sonar checkout to import (read-only)")
    ap.add_argument("--output", required=True)
    ap.add_argument("--label", default="cold")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--max-tokens", type=int, default=1)
    ap.add_argument("--points", help="comma list N:CTX (default the full matrix)")
    ap.add_argument("--model", help="model id (default: the server's first)")
    ap.add_argument("--dry-run", action="store_true", help="no requests: print the plan and salt proof")
    args = ap.parse_args(argv)
    sys.path.insert(0, args.sonar_path)
    from sonar import client
    from sonar.load import Load, payload, documents
    from sonar.prompts import source_text

    points = args.points and [tuple(int(x) for x in p.split(":")) for p in args.points.split(",")] \
        or list(DEFAULT_MATRIX)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    summary = {"label": args.label, "url": args.url, "dry_run": args.dry_run,
               "started_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "repeats": args.repeats, "matrix": [list(p) for p in points], "points": []}
    model = args.model or ("dry-run-model" if args.dry_run else first_model(args.url))
    resets_planned = len(points) * args.repeats

    if args.dry_run:
        print(f"DRY-RUN {args.label}: url={args.url} model={model} repeats={args.repeats} "
              f"max_tokens={args.max_tokens} resets_planned={resets_planned}")
        for n, context in points:
            load = Load(mode="closed", concurrency=n, max_tokens=args.max_tokens, context_tokens=context)
            docs = [{"slot": s, "text": source_text(context, load.seed * 1000 + s),
                     "tokens": None, "salt": "UNUSED-STORED-SALT-IGNORED"} for s in range(n)]
            bodies = [payload(model, {"id": "dry", "text": QUESTION}, load, vllm=True,
                              extra_body={}, document=docs[s]["text"], salt=None) for s in range(n)]
            heads = [b["cache_salt"][:8] for b in bodies]
            print(f"point N={n} ctx={context}: {n} threads on one Barrier, request timeout "
                  f"max(900, {context}/500)={max(900.0, context / 500.0):.0f} s, "
                  f"docs chars={[len(d['text']) for d in docs]}")
            print(f"  fresh salt per request (first 8 hex, {n} distinct: "
                  f"{len(set(heads)) == n}): {heads}  (documents()' stored salt is never passed: "
                  "payload(salt=None) -> uuid4 inside sonar/load.py:66)")
            print(f"  body: max_tokens={bodies[0]['max_tokens']} ignore_eos={bodies[0].get('ignore_eos')} "
                  f"min_tokens={bodies[0].get('min_tokens')} temperature={bodies[0]['temperature']} "
                  f"messages=1 chars={len(bodies[0]['messages'][0]['content'])}")
            summary["points"].append({"n": n, "context": context, "dry_run": True,
                                      "salt_heads": heads})
        (output / "cold-driver-dryrun.json").write_text(json.dumps(summary, indent=1) + "\n")
        print("dry-run plan saved; no request was sent")
        return 0

    reset_ok_first = reset_prefix_cache(args.url)
    if not reset_ok_first:
        print("ABORT: the first /reset_prefix_cache failed; the server may not expose it", file=sys.stderr)
        return 2
    for n, context in points:
        load = Load(mode="closed", concurrency=n, max_tokens=args.max_tokens, context_tokens=context)
        docs = documents(args.url, model, load, vllm=True)  # sizes/tokens only; docs' salt is ignored
        point = {"n": n, "context": context, "doc_tokens": [d["tokens"] for d in docs],
                 "reset_ok": [], "repeats": [], "aggregate_tps": []}
        for repeat in range(args.repeats):
            ok = reset_prefix_cache(args.url)
            point["reset_ok"].append(ok)
            result = run_point(args.url, model, n, context, repeat, docs, load, payload,
                               client, output, args.label)
            point["repeats"].append(result)
            point["aggregate_tps"].append(result["aggregate_tps"])
            print(f"n={n} ctx={context} r{repeat + 1}/{args.repeats}: max_ttft="
                  f"{result['max_ttft_s'] and round(result['max_ttft_s'], 2)} s "
                  f"aggregate={result['aggregate_tps'] and round(result['aggregate_tps'])} tps "
                  f"skew={result['barrier_skew_s']} s reset_ok={ok} failed={result['failed_slots']}",
                  flush=True)
        anchor = CALIBRATION.get((n, context))
        c1_ttfts = [r["max_ttft_s"] for r in point["repeats"] if r["max_ttft_s"]]
        if anchor:
            if not c1_ttfts:
                point["calibration"] = {"anchor_s": anchor, "measured_s": None, "in_band": False,
                                        "note": "every repeat failed its TTFT; calibration not measurable"}
                print(f"calibration N=1 ctx={context}: anchor {anchor} s, no successful TTFT "
                      "(see failed_slots and per-record errors)", file=sys.stderr, flush=True)
            else:
                point["calibration"] = {"anchor_s": anchor, "measured_s": round(sum(c1_ttfts) / len(c1_ttfts), 2),
                                        "in_band": all(abs(t - anchor) / anchor <= CAL_BAND for t in c1_ttfts)}
                print(f"calibration N=1 ctx={context}: anchor {anchor} s, measured "
                      f"{point['calibration']['measured_s']} s, in_band={point['calibration']['in_band']}",
                      flush=True)
        if not all(point["reset_ok"]):
            print(f"WARNING: point n={n} ctx={context} had a failed reset; its readings are warm-contaminated",
                  file=sys.stderr, flush=True)
        summary["points"].append(point)
    summary["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (output / "driver-summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(f"driver summary saved to {output / 'driver-summary.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
