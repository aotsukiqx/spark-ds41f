#!/usr/bin/env python3
"""Analyze a concurrent-prefill suite run (experiments/2026-12-19-concurrent-prefill/suites/concurrent-prefill.json).

usage: python3 experiments/2026-12-19-concurrent-prefill/analyze.py RUN_DIR [RUN_DIR...] [--reference PATH]

RUN_DIR is a suite run directory (suite.json + one <step-id>.json per step, as `bin/spark bench --suite`
writes it, on the head node under ~/rt1219/suites/<label>/ or copied back to the Mac). Every field read
below was verified against a real receipt on 2026-12-19:
  experiments/2026-12-15-ds1214-qualification/receipts/04-4-suite-b1/1214-b1/c8.json      (closed, no context)
  experiments/2026-12-01-sched-yield-qual/receipts/suites/sched-yield-qual-context-step/cand-context/c8-context-131k.json
  .../1214-b1/prefill.json, .../1214-b1/conditions.json, .../1214-b1/suite.json
Nothing here is invented: a field the receipts do not carry is reported under 缺, not approximated.

口径 (fixed here, not decided per run):
1. summary.output_tps.mean is the whole measurement window's aggregate output tokens/second
   (10 batches, field `batches`). With warmup 0 the window contains the concurrent document
   prefill, so these numbers are NOT comparable to a warmup-60 run's output_tps (the reference
   c8-context-131k ran warmup 60). The like-for-like comparison is the volley-excluded latency
   of 口径 3.
2. The concurrent prefill volley is each slot's first in-window request (group request_table.rows
   by column 2 = slot, take the minimum column 3 = sent). Its per-stream prefill time is
   first - sent (columns 4 - 3); per-stream prefill rate = prompt_tokens (column 7) / that time;
   the volley's aggregate prefill rate = sum(prompt_tokens of volley rows) divided by
   (max(first) - min(sent)) over the volley rows. These are the only prefill-throughput fields
   the receipts carry; there is no server-side prefill counter in a receipt (see 缺 1).
3. Steady-state latency (comparable to the warmup-60 reference) = request_table rows minus the
   volley rows: latency.ttft_s / tpot_ms / per_user_tps recomputed from the per-request columns
   (first - sent; (last - first) / (completion_tokens - 1) * 1000; completion_tokens / (end - first)),
   matching the window definition the reference's summary used (window [60, 360] on it).
4. Document identity (sonar/load.py documents(): seed = seed*1000 + slot, source_text(context, seed)):
   at a fixed context every step reuses the same per-slot documents, so only the FIRST step at each
   context level (c1-ctx-32768, then c2-ctx-131072) carries a true cold volley; later steps' volley
   rows should show small first - sent (prefix hits). 口径 2 prints their times either way, so a
   leaked cold prefill is visible, not hidden.
5. The warmup-60 reference numbers are read from --reference (default the committed 12-01 receipt),
   never hard-coded here.

缺 (fields the receipts do not carry; reported per run, not approximated):
1. No server-side prefill observation: a receipt stores no /metrics snapshot and no engine-side
   batch composition, so packed-prefill behaviour inside the engine is not readable from the run;
   it needs the engine log or a dev-mode engine grid step (neither is expressible as suite args).
2. No per-request cached-token count: request_table's columns are index, prompt, slot, sent, first,
   last, end, prompt_tokens, completion_tokens, first_tokens, chunks, error — prefix-cache hits are
   inferred from first - sent, never measured.
3. No explicit volley boundary field: the volley is derived per 口径 2; a stream that fails its first
   request (error non-null) removes that slot from the volley and is reported.
"""
import argparse
import json
import sys
from pathlib import Path

COLS = ["index", "prompt", "slot", "sent", "first", "last", "end", "prompt_tokens",
        "completion_tokens", "first_tokens", "chunks", "error"]
VOLLEY_IDS = {"c1-ctx-32768": "cold volley (32K, first step at this context)",
              "c2-ctx-131072": "cold volley (131K, first step at this context)"}
EXPECTED_IDS = ["c1-ctx-32768", "c2-ctx-32768", "c4-ctx-32768", "c8-ctx-32768",
                "c2-ctx-131072", "c4-ctx-131072"]


def load(path: Path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return None


def fmt(value, digits=2):
    if value is None:
        return "-"
    return f"{value:.{digits}f}"


def step_table(run: Path, step_id: str):
    """One line block per step: identity, aggregate, volley, steady state. Returns (text, missing)."""
    doc = load(run / f"{step_id}.json")
    if doc is None:
        return [f"  {step_id}: 缺 {step_id}.json (step did not run or was not copied back)"], [f"{step_id}.json"]
    w, s = doc.get("workload", {}), doc.get("summary", {})
    ctx = w.get("context_tokens", 0)
    n = w.get("concurrency")
    lines = [f"  {step_id}: mode={w.get('mode')} N={n} ctx={ctx} warmup={w.get('warmup_s')} "
             f"duration={w.get('duration_s')}"]
    if w.get("mode") != "closed" or not ctx:
        lines.append(f"    缺: not a closed context run (mode={w.get('mode')}, context_tokens={ctx}); "
                     "the matrix's 口径 does not apply")
        return lines, []
    tps = s.get("output_tps") or {}
    lines.append(f"    aggregate output_tps mean={fmt((tps.get('mean')))} tok/s "
                 f"ci95=±{fmt(tps.get('ci95'))} over {tps.get('n')} batches "
                 f"(口径 1: includes the volley, not comparable to a warmup-60 run)")
    table = doc.get("request_table") or {}
    cols, rows = table.get("columns"), table.get("rows") or []
    if cols != COLS:
        lines.append(f"    缺: request_table columns are {cols}; expected {COLS} — volley math not applied")
        return lines, [f"{step_id}: request_table.columns"]
    if not rows:
        lines.append("    缺: request_table.rows is empty (no in-window requests)")
        return lines, [f"{step_id}: request_table.rows"]
    idx = {name: i for i, name in enumerate(cols)}
    by_slot = {}
    for row in rows:
        by_slot.setdefault(row[idx["slot"]], []).append(row)
    volley, failed_slots = [], []
    for slot, slot_rows in sorted(by_slot.items()):
        first_row = min(slot_rows, key=lambda r: r[idx["sent"]])
        if first_row[idx["error"]] is not None:
            failed_slots.append(slot)
            continue
        volley.append(first_row)
    if failed_slots:
        lines.append(f"    volley: slots {failed_slots} failed their first request (error non-null); excluded")
    if not volley:
        lines.append("    缺: no successful volley row")
        return lines, [f"{step_id}: volley rows"]
    pre = [(r[idx["first"]] - r[idx["sent"]]) for r in volley]
    toks = [r[idx["prompt_tokens"]] for r in volley]
    rates = [t / d for t, d in zip(toks, pre) if d > 0]
    span = max(r[idx["first"]] for r in volley) - min(r[idx["sent"]] for r in volley)
    kind = VOLLEY_IDS.get(step_id, "warm volley (documents cached by an earlier step; 口径 4)")
    lines.append(f"    volley ({kind}): slots={len(volley)} per-slot prefill s "
                 f"[{', '.join(fmt(p) for p in pre)}], per-stream rates tok/s "
                 f"[{', '.join(fmt(r, 0) for r in rates)}], aggregate="
                 f"{fmt(sum(toks) / span, 0) if span > 0 else '-'} tok/s over {fmt(span)} s")
    steady = [r for r in rows if r not in volley]
    ttft = sorted(r[idx["first"]] - r[idx["sent"]] for r in steady)
    tpot = sorted((r[idx["last"]] - r[idx["first"]]) / (r[idx["completion_tokens"]] - 1) * 1000.0
                  for r in steady if r[idx["completion_tokens"]] > 1)
    putes = sorted(r[idx["completion_tokens"]] / (r[idx["end"]] - r[idx["first"]])
                   for r in steady if r[idx["end"]] > r[idx["first"]])

    def pct(series, q):
        return series[min(len(series) - 1, int(q / 100 * len(series)))] if series else None
    lines.append(f"    steady (口径 3, volley excluded; n={len(steady)}): ttft p50/p90="
                 f"{fmt(pct(ttft, 50))}/{fmt(pct(ttft, 90))} s, tpot p50={fmt(pct(tpot, 50))} ms, "
                 f"per-user tps p50={fmt(pct(putes, 50))}")
    return lines, []


def reference_lines(path: Path):
    doc = load(path)
    if doc is None:
        return [f"  reference: 缺 {path} (committed receipt not found)"], [str(path)]
    w, s = doc.get("workload", {}), doc.get("summary", {})
    tps = s.get("output_tps") or {}
    lat = (s.get("latency") or {}).get("per_user_tps") or {}
    ttft = (s.get("latency") or {}).get("ttft_s") or {}
    lines = [f"  reference {path.name}: warmup={w.get('warmup_s')} N={w.get('concurrency')} "
             f"ctx={w.get('context_tokens')}",
             f"    aggregate output_tps mean={fmt(tps.get('mean'))} tok/s ci95=±{fmt(tps.get('ci95'))} "
             "(口径 1: its window is [warmup, warmup+duration], steady only)",
             f"    steady per-user tps p50={fmt(lat.get('p50'))}, ttft p50={fmt((ttft.get('p50')))} s "
             "(口径 3 compares our volley-excluded rows against these)"]
    return lines, []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+", help="suite run directories (containing suite.json)")
    ap.add_argument("--reference",
                    default="experiments/2026-12-01-sched-yield-qual/receipts/suites/"
                            "sched-yield-qual-context-step/cand-context/c8-context-131k.json",
                    help="the warmup-60 c8-context-131k receipt the matrix is judged against")
    args = ap.parse_args(argv)
    missing = []
    for run in args.runs:
        run = Path(run)
        suite_doc = load(run / "suite.json")
        print(f"== {run}")
        if suite_doc is None:
            print("  缺 suite.json (not a suite run directory)")
            missing.append(f"{run}/suite.json")
            continue
        steps = suite_doc.get("steps") or []
        ran = {step.get("id") for step in steps if step.get("exit") == 0}
        for step_id in EXPECTED_IDS:
            text, miss = step_table(run, step_id)
            print("\n".join(text))
            missing.extend(miss)
        skipped = [step["id"] for step in steps if step.get("id") in EXPECTED_IDS and step["id"] not in ran]
        if skipped:
            print(f"  steps exited non-zero (suite.json steps[].exit): {skipped}")
        cond = load(run / "conditions.json")
        if cond is None:
            print("  缺 conditions.json (cooling/thermal/memory not recorded)")
            missing.append(f"{run}/conditions.json")
        else:
            thermal = cond.get("thermal") or {}
            memory = cond.get("memory") or {}
            print(f"  conditions: halted={cond.get('halted')} thermal_keys={sorted(thermal)[:4]} "
                  f"memory_keys={sorted(memory)[:4]} (fields as in the 12-15 receipt)")
    print("== reference (口径 5: read, not hard-coded)")
    text, miss = reference_lines(Path(args.reference))
    print("\n".join(text))
    missing.extend(miss)
    if missing:
        print("== 缺, needs adding before these readings are trusted:")
        for item in missing:
            print(f"  - {item}")
        return 2
    print("== every field the 口径 reads was present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
