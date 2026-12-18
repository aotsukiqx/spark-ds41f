#!/usr/bin/env python3
"""Extract the tier 8192/2048 x weave-20 window numbers from receipts-tier2048/.

usage: python3 extract_receipts_tier.py [--receipts DIR]

Reads only files under the receipts directory (default: ../receipts-tier2048)
and prints one JSON object. Every number in the README N.5 section comes from
this output; nothing is hand-copied.

Definitions:
- noweave block wall: e3_prefill_wall rows with tier <= rows <= tier + 64
  (the four concurrent decoder requests add 2..4 rows to the 5-request prefill
  block; see README N.5.3). The long-prompt tail block is the non-block row
  with rows > 1000 (1067 at tier 8192, 1069 at tier 2048).
- total prefill time (long prompt): sum of the tier blocks plus the tail block.
- weave blocks: e3_steps rows grouped by weave_slice index 0 -> weave_decode ->
  weave_slice index 1; full-tier blocks are those with both slices at rows ==
  tier and slice ranges [0,20] / [20,40]. block_wall = main + tail + decode;
  longest_wait = main + decode (the decode substep is inserted between the two
  slices). Median main/tail/substep follow scripts/weave_tier_report.py.
- end-to-end: decoder-0..3 responses.json (weave_tier_driver.py): first_token_s
  and max_token_gap_ms.
- greedy hard gate: same-tier weave20 vs noweave responses equal request by
  request (content/reasoning sha256 and lengths, prompt/completion tokens, ok).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RECEIPTS = ROOT / "receipts-tier2048"

# label, tier, weave, boot ordinal (5-<n>-<label>-{boot,driver}.txt)
ARMS = (
    ("tier8192-noweave", 8192, "off", 1),
    ("tier8192-weave20", 8192, "on", 2),
    ("tier2048-noweave", 2048, "off", 3),
    ("tier2048-weave20", 2048, "on", 4),
)
LABELS = [arm[0] for arm in ARMS]


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def load_responses(path: Path) -> dict[str, dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: item for item in doc.get("results", [])}


def response_signature(row: dict) -> dict:
    usage = row.get("usage") or {}
    return {
        "ok": row.get("ok"),
        "content_sha256": row.get("content_sha256"),
        "content_len": row.get("content_len"),
        "reasoning_sha256": row.get("reasoning_sha256"),
        "reasoning_len": row.get("reasoning_len"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
    }


def compare_responses(control: dict[str, dict], probe: dict[str, dict]) -> dict:
    keys = sorted(set(control) | set(probe))
    diffs = []
    for key in keys:
        a, b = control.get(key), probe.get(key)
        if a is None or b is None:
            diffs.append(f"{key}: missing on one side")
            continue
        sa, sb = response_signature(a), response_signature(b)
        for field in sa:
            if sa[field] != sb[field]:
                diffs.append(f"{key}.{field}: {sa[field]!r} != {sb[field]!r}")
    return {"requests": len(keys), "identical": not diffs, "diffs": diffs}


def parse_boot(path: Path, label: str) -> dict:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    stats_line = next(
        (line for line in lines if "weave_env=" in line and "overlay_binds=" in line), ""
    )
    kv: dict[str, str] = {}
    for key, value in re.findall(r"([A-Za-z0-9_]+)=(\S+)", stats_line):
        kv.setdefault(key, value)
    keep = (
        "tier_env", "threshold", "batched", "weave_env", "weave_cuts",
        "probe_env", "wall_env", "overlay_binds", "probe_sources",
        "weave_log_nodes", "reused_true", "written_zero", "reused_false",
        "running", "image_ids", "image", "profile_ok",
    )
    rc_match = re.search(r"^boot rc=(\d+)$", text, re.MULTILINE)
    return {
        "file": path.name,
        "timestamp": lines[0] if lines else None,
        "gate_ok": f"boot gate ok ({label})" in text,
        "rc": int(rc_match.group(1)) if rc_match else None,
        "stats": {key: kv[key] for key in keep if key in kv},
    }


def parse_kv_line(line: str) -> dict:
    out: dict = {}
    for key, value in re.findall(r"([A-Za-z0-9_]+)=(\S+)", line):
        if value == "True":
            parsed: object = True
        elif value == "False":
            parsed = False
        elif re.fullmatch(r"-?\d+", value):
            parsed = int(value)
        else:
            parsed = value
        out[key] = parsed
    return out


def parse_driver(path: Path, label: str) -> dict:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    rc_match = re.search(r"^driver rc=(\d+)$", text, re.MULTILINE)
    kv_line = next((line for line in lines if line.startswith("responses_ok=")), "")
    counts: dict[str, int] = {}
    for name, count in re.findall(r"^([a-z0-9_]+) lines=(\d+)$", text, re.MULTILINE):
        counts[name] = int(count)
    greedy_match = re.search(
        r"^greedy responses identical to (\S+) \((\d+) requests\)$", text, re.MULTILINE
    )
    return {
        "file": path.name,
        "rc": int(rc_match.group(1)) if rc_match else None,
        "kv": parse_kv_line(kv_line),
        "counts": counts,
        "greedy": (
            {"target": greedy_match.group(1), "requests": int(greedy_match.group(2))}
            if greedy_match
            else None
        ),
        "gate_ok": f"{label} gate ok" in text,
    }


def parse_decoder_responses(responses: dict[str, dict]) -> dict:
    decoders = {}
    for name in sorted(responses):
        if not name.startswith("decoder-"):
            continue
        row = responses[name]
        usage = row.get("usage") or {}
        decoders[name] = {
            "ok": row.get("ok"),
            "first_token_ms": round(float(row["first_token_s"]) * 1000.0, 4),
            "max_token_gap_ms": float(row["max_token_gap_ms"]),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }
    long_row = responses.get("long") or {}
    long_usage = long_row.get("usage") or {}
    return {
        "ok": all(bool(row.get("ok")) for row in responses.values()),
        "requests": len(responses),
        "long_prompt_tokens": long_usage.get("prompt_tokens"),
        "long_ok": long_row.get("ok"),
        "decoders": decoders,
    }


def noweave_stats(probe_dir: Path, tier: int) -> dict:
    rows = load_jsonl(probe_dir / "e3_prefill_wall.jsonl")
    blocks = [
        row for row in rows
        if tier <= int(row.get("rows") or 0) <= tier + 64
        and isinstance(row.get("ms"), (int, float))
    ]
    others = [row for row in rows if row not in blocks]
    tail_candidates = [row for row in others if int(row.get("rows") or 0) > 1000]
    tail = max(tail_candidates, key=lambda row: int(row["rows"]))
    block_ms = [float(row["ms"]) for row in blocks]
    return {
        "e3_prefill_wall_lines": len(rows),
        "blocks": [
            {"rows": int(row["rows"]), "reqs": int(row["reqs"]), "ms": float(row["ms"])}
            for row in blocks
        ],
        "count": len(blocks),
        "mean_ms": statistics.mean(block_ms),
        "max_ms": max(block_ms),
        "blocks_sum_ms": sum(block_ms),
        "tail": {"rows": int(tail["rows"]), "reqs": int(tail["reqs"]), "ms": float(tail["ms"])},
        "total_prefill_ms": sum(block_ms) + float(tail["ms"]),
        "other_rows": [
            {"rows": int(row["rows"]), "reqs": int(row["reqs"]), "ms": float(row["ms"])}
            for row in others
            if row is not tail
        ],
        "derived_longest_wait_ms": max(block_ms),
    }


def parse_weave_blocks(e3_steps: list[dict]) -> list[dict]:
    """Group weave_slice index 0 -> weave_decode -> weave_slice index 1."""
    blocks: list[dict] = []
    current: dict | None = None
    for row in e3_steps:
        kind = row.get("kind")
        if kind == "weave_slice":
            index = int(row.get("index", -1))
            if index == 0:
                if current is not None and current["slices"]:
                    blocks.append(current)
                current = {"slices": [], "decodes": []}
            elif current is None:
                current = {"slices": [], "decodes": []}
            current["slices"].append(row)
            if index == 1:
                if current["slices"]:
                    blocks.append(current)
                current = None
        elif kind == "weave_decode" and current is not None:
            current["decodes"].append(row)
    if current is not None and current["slices"]:
        blocks.append(current)
    return blocks


def block_info(block: dict) -> dict:
    slices = block["slices"]
    main_ms = float(slices[0]["ms"]) if slices else None
    tail_ms = float(slices[1]["ms"]) if len(slices) > 1 else None
    decode_ms = [float(row["ms"]) for row in block["decodes"]]
    return {
        "slice_indexes": [int(row.get("index", -1)) for row in slices],
        "slice_ranges": [list(row.get("slice") or []) for row in slices],
        "slice_rows": [int(row.get("rows") or 0) for row in slices],
        "slice_reqs": [int(row.get("reqs") or 0) for row in slices],
        "main_ms": main_ms,
        "tail_ms": tail_ms,
        "decode_count": len(decode_ms),
        "decode_ms": decode_ms,
        "decode_rows": [int(row.get("rows") or 0) for row in block["decodes"]],
        "decode_reqs": [int(row.get("reqs") or 0) for row in block["decodes"]],
        "block_wall_ms": (main_ms or 0.0) + (tail_ms or 0.0) + sum(decode_ms),
        "longest_wait_ms": (main_ms or 0.0) + sum(decode_ms),
    }


def weave_stats(probe_dir: Path, tier: int) -> dict:
    e3_steps = load_jsonl(probe_dir / "e3_steps.jsonl")
    raw_blocks = parse_weave_blocks(e3_steps)
    infos = [block_info(block) for block in raw_blocks]
    full = [
        info for info in infos
        if len(info["slice_rows"]) == 2
        and all(rows == tier for rows in info["slice_rows"])
        and info["slice_ranges"] == [[0, 20], [20, 40]]
        and info["slice_indexes"] == [0, 1]
    ]
    non_full = [info for info in infos if info not in full]
    tail_candidates = [info for info in non_full if max(info["slice_rows"]) > 1000]
    tail = max(tail_candidates, key=lambda info: max(info["slice_rows"]))
    block_walls = [info["block_wall_ms"] for info in full]
    mains = [info["main_ms"] for info in full]
    tails = [info["tail_ms"] for info in full]
    substeps = [ms for info in full for ms in info["decode_ms"]]
    decode_rows_total = sum(1 for row in e3_steps if row.get("kind") == "weave_decode")

    layers = load_jsonl(probe_dir / "e3_layers.jsonl")
    tier_layers = [row for row in layers if int(row.get("rows") or 0) == tier]
    early = [row for row in tier_layers if row.get("early")]
    early_layers = sorted({int(row["layer"]) for row in early})

    phases = load_jsonl(probe_dir / "e3_phases.jsonl")
    phase_counts: dict[str, int] = {}
    for row in phases:
        phase = str(row.get("phase"))
        tag = row.get("tag")
        key = f"{phase}:{tag}" if tag else phase
        phase_counts[key] = phase_counts.get(key, 0) + 1

    slices = load_jsonl(probe_dir / "e4_slices.jsonl")
    slice_records = [
        {
            "index": int(row.get("index", -1)),
            "slice": list(row.get("slice") or []),
            "rows": int(row.get("rows") or 0),
        }
        for row in slices
    ]
    tier_slice_records = [row for row in slice_records if row["rows"] == tier]
    decode_substeps = load_jsonl(probe_dir / "e2_decode_substep.jsonl")

    return {
        "e3_steps_lines": len(e3_steps),
        "woven_blocks_total": len(infos),
        "blocks": full,
        "count": len(full),
        "mean_ms": statistics.mean(block_walls),
        "max_ms": max(block_walls),
        "sum_ms": sum(block_walls),
        "main_ms_median": statistics.median(mains),
        "tail_ms_median": statistics.median(tails),
        "substep_ms_median": statistics.median(substeps) if substeps else None,
        "substep_counts": [info["decode_count"] for info in full],
        "derived_longest_wait_ms": max(info["longest_wait_ms"] for info in full),
        "tail_block": tail,
        "other_blocks": [info for info in non_full if info is not tail],
        "weave_decode_rows_in_steps": decode_rows_total,
        "weave_decode_rows_attached": sum(info["decode_count"] for info in infos),
        "e3_layers_total": len(layers),
        "e3_layers_tier_records": len(tier_layers),
        "layers_per_block": len(tier_layers) / len(full) if full else None,
        "early_layer_numbers": early_layers,
        "early_records_per_block": len(early) / len(full) if full else None,
        "e3_phases_counts": phase_counts,
        "e4_slices_total": len(slice_records),
        "e4_slices_tier_records": len(tier_slice_records),
        "e4_slices_tier_index_counts": {
            "index_0": sum(1 for row in tier_slice_records if row["index"] == 0),
            "index_1": sum(1 for row in tier_slice_records if row["index"] == 1),
        },
        "e2_decode_substep_lines": len(decode_substeps),
    }


def parse_report_file(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    pass_lines = [line for line in lines if line.startswith("PASS ")]
    fail_lines = [line for line in lines if line.startswith("FAIL ")]
    verdict = next((line for line in lines if line.startswith("weave tier report:")), None)
    rc_match = re.search(r"^(?:adjusted )?report rc=(\d+)$", text, re.MULTILINE)
    return {
        "file": path.name,
        "pass_count": len(pass_lines),
        "fail_count": len(fail_lines),
        "fail_lines": fail_lines,
        "verdict": verdict,
        "rc": int(rc_match.group(1)) if rc_match else None,
    }


def parse_window(local: Path) -> dict:
    dispatch = dict(
        line.split("=", 1)
        for line in (local / "0-dispatch.txt").read_text(encoding="utf-8").splitlines()
        if "=" in line
    )
    start = (local / "1-start.txt").read_text(encoding="utf-8").splitlines()
    hold_text = (local / "2-hold.txt").read_text(encoding="utf-8")
    hold_json = json.loads(hold_text[hold_text.index("{"):])
    holder_match = re.search(r"ctx_[0-9a-f]+", hold_json.get("holder", ""))
    final_text = (local / "7-final-state.txt").read_text(encoding="utf-8")
    nodes = [
        {"node": match.group(1), "head": match.group(2), "dirty": int(match.group(3))}
        for match in re.finditer(r"^(\S+) ([0-9a-f]{40}) dirty=(\d+)$", final_text, re.MULTILINE)
    ]
    images = [
        {
            "image": match.group(1), "id": match.group(2),
            "profile": match.group(3), "running": match.group(4) == "true",
        }
        for match in re.finditer(
            r"^image (\S+) id (\S+) profile (\S+) running (true|false)$", final_text, re.MULTILINE
        )
    ]
    return {
        "window_sha": dispatch.get("WINDOW_SHA"),
        "window_hard_min": int(dispatch["WINDOW_HARD_MIN"]) if "WINDOW_HARD_MIN" in dispatch else None,
        "hold_end": dispatch.get("HOLD_END"),
        "t0": start[0].split("=", 1)[1] if start and "=" in start[0] else (start[0] if start else None),
        "hold_holder": hold_json.get("holder"),
        "hold_holder_ctx": holder_match.group(0) if holder_match else None,
        "hold_since": hold_json.get("since"),
        "recovery_utc": final_text.splitlines()[0] if final_text else None,
        "hold_absent_final": "hold=absent" in final_text,
        "health_200": "health 200" in final_text,
        "models_root": next(
            (line.split("=", 1)[1] for line in final_text.splitlines() if line.startswith("models_root=")),
            None,
        ),
        "weave_probe_cache_absent_nodes": final_text.count("weave_probe_cache=absent"),
        "watchdog_inactive_nodes": final_text.count("watchdog=inactive"),
        "nodes": nodes,
        "images": images,
        "hold_removed_receipt": (local / "7-hold-removal.txt").read_text(encoding="utf-8").strip().splitlines(),
    }


def fmt(value: float, digits: int = 4) -> str:
    return f"{value:.{digits}f}".rstrip("0").rstrip(".")


def markdown_report(output: dict) -> str:
    """Render the result tables, per-block detail and derived comparisons."""
    out = []
    out.append("四臂启动门与驱动：")
    for label, tier, weave, _ in ARMS:
        item = output["arms"][label]
        stats = item["boot"]["stats"]
        stat_text = " ".join(
            f"{key}={stats[key]}" for key in (
                "tier_env", "weave_env", "weave_cuts", "probe_env", "wall_env",
                "overlay_binds", "probe_sources", "weave_log_nodes", "reused_true",
                "written_zero", "reused_false", "running", "image_ids", "image",
                "profile_ok",
            ) if key in stats
        )
        kv = item["driver"]["kv"]
        counts = item["driver"]["counts"]
        greedy = item["driver"]["greedy"]
        driver_text = (
            f"driver rc={item['driver']['rc']} responses_ok={kv.get('responses_ok')} "
            f"bad={kv.get('bad')} long_prompt_tokens={kv.get('long_prompt_tokens')} "
            f"timing_ok={kv.get('timing_ok')}"
        )
        if counts:
            driver_text += f" counts={counts}"
        else:
            driver_text += f" e3_prefill_wall_lines={kv.get('e3_prefill_wall_lines')}"
        if greedy:
            driver_text += f" greedy={greedy}"
        if item["driver"]["gate_ok"]:
            driver_text += " gate_ok=True"
        else:
            driver_text += " gate 行未打印"
        out.append(
            f"- {label}: boot gate_ok={item['boot']['gate_ok']} rc={item['boot']['rc']} "
            f"({stat_text}); {driver_text}"
        )
    out.append("")
    out.append("报告与硬门：")
    for name, report in output["reports"].items():
        if "verdict" in report:
            out.append(
                f"- {name}: {report['verdict']} (rc={report['rc']}, PASS {report['pass_count']}, "
                f"FAIL {report['fail_count']})"
                + (f"; FAIL 行: {report['fail_lines']}" if report["fail_lines"] else "")
            )
        else:
            out.append(f"- {name}: {report['lines']} 行, {report['bytes']} 字节")
    for tier, gate in output["gates"]["greedy_same_tier"].items():
        out.append(
            f"- greedy 硬门 {tier}: {gate['probe']} vs {gate['control']} identical={gate['identical']} "
            f"({gate['requests']} requests, diffs={len(gate['diffs'])})"
        )
    cross = output["gates"]["all_arms_identical"]
    out.append(
        f"- 四臂互比: identical={cross['identical']} ({cross['requests']} requests, diffs={len(cross['diffs'])})"
    )
    out.append("")
    out.append("| 档位 | weave | 块 wall ms（均值/最大） | 主片 ms（中位） | 尾片 ms（中位） | 解码子步 ms（中位）× 每块次数 | 解码请求最长等待 ms（估，max） |")
    out.append("| --- | --- | --- | --- | --- | --- | --- |")
    for label, tier, weave, _ in ARMS:
        s = output["arms"][label]["stats"]
        wall = f"{s['mean_ms']:.2f} / {s['max_ms']:.2f} (n={s['count']})"
        if weave == "off":
            main = tail = sub = "—"
        else:
            main = f"{s['main_ms_median']:.2f}"
            tail = f"{s['tail_ms_median']:.2f}"
            counts = sorted(set(s["substep_counts"]))
            count_text = str(counts[0]) if len(counts) == 1 else str(counts)
            sub = f"{s['substep_ms_median']:.2f} × {count_text}"
        out.append(
            f"| {tier} | {weave} | {wall} | {main} | {tail} | {sub} | "
            f"{s['derived_longest_wait_ms']:.2f} |"
        )
    out.append("")
    out.append("| 档位 | weave | decoder 首个 token 延迟 ms（4 路） | 相邻 token 最大间隔 ms（4 路） |")
    out.append("| --- | --- | --- | --- |")
    for label, tier, weave, _ in ARMS:
        dec = output["arms"][label]["responses"]["decoders"]
        firsts = ", ".join(f"{dec[key]['first_token_ms']:.1f}" for key in sorted(dec))
        gaps = ", ".join(f"{dec[key]['max_token_gap_ms']:.1f}" for key in sorted(dec))
        out.append(f"| {tier} | {weave} | {firsts} | {gaps} |")

    out.append("")
    out.append("noweave 逐块（e3_prefill_wall，tier <= rows <= tier+64）与长提示词尾块：")
    for label, tier, weave, _ in ARMS:
        if weave != "off":
            continue
        s = output["arms"][label]["stats"]
        rows = [b["rows"] for b in s["blocks"]]
        ms = "[" + ", ".join(fmt(b["ms"]) for b in s["blocks"]) + "]"
        out.append(
            f"- {label}: n={s['count']} rows={rows} ms={ms}; "
            f"尾块 rows={s['tail']['rows']} reqs={s['tail']['reqs']} ms={fmt(s['tail']['ms'])}; "
            f"总预填充 {fmt(s['total_prefill_ms'])} ms"
        )

    out.append("")
    out.append("weave 逐块（e3_steps：主片 [0,20] → 解码子步 → 尾片 [20,40]）：")
    for label, tier, weave, _ in ARMS:
        if weave != "on":
            continue
        s = output["arms"][label]["stats"]
        out.append(f"- {label}: n={s['count']} 块（完整 {tier} 行，[0,20]/[20,40]，每块 1 个解码子步）")
        for idx, block in enumerate(s["blocks"], 1):
            out.append(
                f"  - block {idx}: main={fmt(block['main_ms'])} decode={fmt(block['decode_ms'][0])} "
                f"(rows={block['decode_rows'][0]}, reqs={block['decode_reqs'][0]}) "
                f"tail={fmt(block['tail_ms'])} block_wall={fmt(block['block_wall_ms'])} "
                f"longest_wait={fmt(block['longest_wait_ms'])}"
            )
        tb = s["tail_block"]
        out.append(
            f"  - 尾块 rows={tb['slice_rows'][0]}: main={fmt(tb['main_ms'])} "
            f"decode={fmt(tb['decode_ms'][0])} tail={fmt(tb['tail_ms'])} "
            f"block_wall={fmt(tb['block_wall_ms'])}"
        )
        out.append(
            f"  - 证据：e3_layers tier 行 {s['e3_layers_tier_records']}（每块 "
            f"{fmt(s['layers_per_block'] or 0, 1)} 层，early 层 {s['early_layer_numbers']}）；"
            f"e4_slices tier 记录 {s['e4_slices_tier_records']} "
            f"{s['e4_slices_tier_index_counts']}；e2_decode_substep {s['e2_decode_substep_lines']} 行；"
            f"e3_phases {s['e3_phases_counts']}"
        )

    out.append("")
    out.append("(A) 同档位 weave20 vs noweave：")
    for tier in ("8192", "2048"):
        item = output["weave_effect"][tier]
        lw = item["derived_longest_wait_ms"]
        gap = item["end_to_end_max_token_gap_ms"]
        out.append(
            f"- {tier}: 片级最长等待（估）{fmt(lw['noweave'])} → {fmt(lw['weave20'])} ms "
            f"(+{fmt(lw['delta_ms'])} ms, {lw['delta_pct']:+.2f}%)；"
            f"块 wall 均值 {fmt(item['block_wall_mean_ms']['noweave'])} → "
            f"{fmt(item['block_wall_mean_ms']['weave20'])} ms ({item['block_wall_mean_ms']['delta_pct']:+.2f}%)；"
            f"端到端相邻 token 最大间隔（4 路最大）{fmt(gap['noweave_max'], 2)} → "
            f"{fmt(gap['weave20_max'], 2)} ms ({gap['delta_ms']:+.2f} ms, {gap['delta_pct']:+.2f}%)；"
            f"每路 delta ms {json.dumps({k: round(v, 2) for k, v in gap['per_decoder_delta_ms'].items()})}；"
            f"first token ms 范围 noweave {item['first_token_ms_range']['noweave']} → "
            f"weave20 {item['first_token_ms_range']['weave20']}"
        )

    out.append("")
    out.append("(B) 2048 vs 8192（noweave）：")
    item = output["tier_effect_noweave"]
    tp = item["total_prefill_ms"]
    gap = item["end_to_end_max_token_gap_ms"]
    out.append(
        f"- 总预填充（tier 块 + 长提示词尾块）{fmt(tp['tier8192'])} → {fmt(tp['tier2048'])} ms "
        f"({tp['delta_ms']:+.4f} ms, {tp['delta_pct']:+.2f}%)；"
        f"仅 tier 块合计 {fmt(item['blocks_sum_ms']['tier8192'])} → "
        f"{fmt(item['blocks_sum_ms']['tier2048'])} ms ({item['blocks_sum_ms']['delta_pct']:+.2f}%)"
    )
    out.append(
        f"- 块 wall 均值 {fmt(item['block_wall_mean_ms']['tier8192'])} → "
        f"{fmt(item['block_wall_mean_ms']['tier2048'])} ms "
        f"({item['block_wall_mean_ms']['delta_ms']:+.4f} ms, {item['block_wall_mean_ms']['delta_pct']:+.2f}%)；"
        f"块 wall 最大 {fmt(item['block_wall_max_ms']['tier8192'])} → "
        f"{fmt(item['block_wall_max_ms']['tier2048'])} ms ({item['block_wall_max_ms']['delta_pct']:+.2f}%)；"
        f"片级最长等待（估）{fmt(item['derived_longest_wait_ms']['tier8192'])} → "
        f"{fmt(item['derived_longest_wait_ms']['tier2048'])} ms "
        f"({item['derived_longest_wait_ms']['delta_pct']:+.2f}%)"
    )
    out.append(
        f"- 端到端相邻 token 最大间隔（4 路最大）{fmt(gap['tier8192_max'], 2)} → "
        f"{fmt(gap['tier2048_max'], 2)} ms ({gap['delta_ms']:+.2f} ms, {gap['delta_pct']:+.2f}%)；"
        f"每路 delta ms {json.dumps({k: round(v, 2) for k, v in gap['per_decoder_delta_ms'].items()})}；"
        f"每路 delta pct {json.dumps({k: round(v, 2) for k, v in gap['per_decoder_delta_pct'].items()})}；"
        f"长提示词尾块 {fmt(item['tail_block_ms']['tier8192'])} → "
        f"{fmt(item['tail_block_ms']['tier2048'])} ms ({item['tail_block_ms']['delta_pct']:+.2f}%)"
    )
    return "\n".join(out)


def build(receipts: Path) -> dict:
    local = receipts / "local"
    receipt_files = [
        path
        for sub in ("local", "probe", "failed")
        for path in (receipts / sub).rglob("*")
        if path.is_file()
    ]
    output: dict = {
        "receipts_dir": receipts.name,
        "receipt_files": {
            "count": len(receipt_files),
            "bytes": sum(path.stat().st_size for path in receipt_files),
        },
        "window": parse_window(local),
    }

    output["arms"] = {}
    responses_by_arm: dict[str, dict[str, dict]] = {}
    for label, tier, weave, ordinal in ARMS:
        probe_dir = receipts / "probe" / label
        boot = parse_boot(local / f"5-{ordinal}-{label}-boot.txt", label)
        driver = parse_driver(local / f"5-{ordinal}-{label}-driver.txt", label)
        responses = load_responses(probe_dir / "responses.json")
        responses_by_arm[label] = responses
        item = {
            "tier": tier,
            "weave": weave,
            "boot": boot,
            "driver": driver,
            "responses": parse_decoder_responses(responses),
        }
        if weave == "off":
            item["stats"] = noweave_stats(probe_dir, tier)
        else:
            item["stats"] = weave_stats(probe_dir, tier)
        output["arms"][label] = item

    gates = {"greedy_same_tier": {}}
    for tier in (8192, 2048):
        control = responses_by_arm[f"tier{tier}-noweave"]
        probe = responses_by_arm[f"tier{tier}-weave20"]
        result = compare_responses(control, probe)
        result["control"] = f"tier{tier}-noweave"
        result["probe"] = f"tier{tier}-weave20"
        gates["greedy_same_tier"][str(tier)] = result
    base = responses_by_arm[LABELS[0]]
    cross = {"arms": list(LABELS), "requests": len(base), "identical": True, "diffs": []}
    for label in LABELS[1:]:
        cmp = compare_responses(base, responses_by_arm[label])
        if not cmp["identical"]:
            cross["identical"] = False
            cross["diffs"].extend(f"{label}: {diff}" for diff in cmp["diffs"])
    gates["all_arms_identical"] = cross
    output["gates"] = gates

    reports = {}
    for name in ("5-6-report.txt", "5-6-report-adjusted.txt", "5-6-report-detail.txt"):
        path = local / name
        if path.is_file():
            reports[name] = parse_report_file(path) if "detail" not in name else {
                "file": name,
                "bytes": path.stat().st_size,
                "lines": len(path.read_text(encoding="utf-8").splitlines()),
            }
    output["reports"] = reports

    def pct(new: float, old: float) -> float:
        return (new - old) / old * 100.0

    # A: weave20 vs noweave at each tier.
    weave_effect = {}
    for tier in (8192, 2048):
        off = output["arms"][f"tier{tier}-noweave"]
        on = output["arms"][f"tier{tier}-weave20"]
        off_gaps = {k: v["max_token_gap_ms"] for k, v in off["responses"]["decoders"].items()}
        on_gaps = {k: v["max_token_gap_ms"] for k, v in on["responses"]["decoders"].items()}
        off_longest = off["stats"]["derived_longest_wait_ms"]
        on_longest = on["stats"]["derived_longest_wait_ms"]
        off_gap_max = max(off_gaps.values())
        on_gap_max = max(on_gaps.values())
        weave_effect[str(tier)] = {
            "derived_longest_wait_ms": {
                "noweave": off_longest, "weave20": on_longest,
                "delta_ms": on_longest - off_longest,
                "delta_pct": pct(on_longest, off_longest),
            },
            "block_wall_mean_ms": {
                "noweave": off["stats"]["mean_ms"], "weave20": on["stats"]["mean_ms"],
                "delta_pct": pct(on["stats"]["mean_ms"], off["stats"]["mean_ms"]),
            },
            "end_to_end_max_token_gap_ms": {
                "noweave_max": off_gap_max, "weave20_max": on_gap_max,
                "delta_ms": on_gap_max - off_gap_max,
                "delta_pct": pct(on_gap_max, off_gap_max),
                "per_decoder_delta_ms": {
                    key: on_gaps[key] - off_gaps[key] for key in sorted(off_gaps)
                },
                "per_decoder_delta_pct": {
                    key: pct(on_gaps[key], off_gaps[key]) for key in sorted(off_gaps)
                },
            },
            "first_token_ms_range": {
                "noweave": [
                    min(v["first_token_ms"] for v in off["responses"]["decoders"].values()),
                    max(v["first_token_ms"] for v in off["responses"]["decoders"].values()),
                ],
                "weave20": [
                    min(v["first_token_ms"] for v in on["responses"]["decoders"].values()),
                    max(v["first_token_ms"] for v in on["responses"]["decoders"].values()),
                ],
            },
        }
    output["weave_effect"] = weave_effect

    # B: tier 2048 vs 8192 (noweave).
    off_8192 = output["arms"]["tier8192-noweave"]
    off_2048 = output["arms"]["tier2048-noweave"]
    gaps_8192 = {k: v["max_token_gap_ms"] for k, v in off_8192["responses"]["decoders"].items()}
    gaps_2048 = {k: v["max_token_gap_ms"] for k, v in off_2048["responses"]["decoders"].items()}
    max_8192, max_2048 = max(gaps_8192.values()), max(gaps_2048.values())
    output["tier_effect_noweave"] = {
        "total_prefill_ms": {
            "tier8192": off_8192["stats"]["total_prefill_ms"],
            "tier2048": off_2048["stats"]["total_prefill_ms"],
            "delta_ms": off_2048["stats"]["total_prefill_ms"] - off_8192["stats"]["total_prefill_ms"],
            "delta_pct": pct(off_2048["stats"]["total_prefill_ms"], off_8192["stats"]["total_prefill_ms"]),
            "definition": "sum(tier blocks) + long-prompt tail block (e3_prefill_wall rows in tier..tier+64, plus rows>1000 tail)",
        },
        "blocks_sum_ms": {
            "tier8192": off_8192["stats"]["blocks_sum_ms"],
            "tier2048": off_2048["stats"]["blocks_sum_ms"],
            "delta_pct": pct(off_2048["stats"]["blocks_sum_ms"], off_8192["stats"]["blocks_sum_ms"]),
        },
        "block_wall_mean_ms": {
            "tier8192": off_8192["stats"]["mean_ms"],
            "tier2048": off_2048["stats"]["mean_ms"],
            "delta_ms": off_2048["stats"]["mean_ms"] - off_8192["stats"]["mean_ms"],
            "delta_pct": pct(off_2048["stats"]["mean_ms"], off_8192["stats"]["mean_ms"]),
        },
        "block_wall_max_ms": {
            "tier8192": off_8192["stats"]["max_ms"],
            "tier2048": off_2048["stats"]["max_ms"],
            "delta_ms": off_2048["stats"]["max_ms"] - off_8192["stats"]["max_ms"],
            "delta_pct": pct(off_2048["stats"]["max_ms"], off_8192["stats"]["max_ms"]),
        },
        "derived_longest_wait_ms": {
            "tier8192": off_8192["stats"]["derived_longest_wait_ms"],
            "tier2048": off_2048["stats"]["derived_longest_wait_ms"],
            "delta_pct": pct(
                off_2048["stats"]["derived_longest_wait_ms"],
                off_8192["stats"]["derived_longest_wait_ms"],
            ),
        },
        "end_to_end_max_token_gap_ms": {
            "tier8192_max": max_8192,
            "tier2048_max": max_2048,
            "delta_ms": max_2048 - max_8192,
            "delta_pct": pct(max_2048, max_8192),
            "per_decoder_delta_ms": {
                key: gaps_2048[key] - gaps_8192[key] for key in sorted(gaps_8192)
            },
            "per_decoder_delta_pct": {
                key: pct(gaps_2048[key], gaps_8192[key]) for key in sorted(gaps_8192)
            },
        },
        "tail_block_ms": {
            "tier8192": off_8192["stats"]["tail"]["ms"],
            "tier2048": off_2048["stats"]["tail"]["ms"],
            "delta_pct": pct(off_2048["stats"]["tail"]["ms"], off_8192["stats"]["tail"]["ms"]),
        },
    }
    return output


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--receipts", type=Path, default=DEFAULT_RECEIPTS)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args(argv[1:])
    receipts = args.receipts.resolve()
    if not receipts.is_dir():
        print(f"ERROR: receipts directory not found: {receipts}", file=sys.stderr)
        return 2
    output = build(receipts)
    if args.format == "markdown":
        print(markdown_report(output))
    else:
        print(json.dumps(output, indent=2, ensure_ascii=False, sort_keys=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
