#!/usr/bin/env python3
"""Read the S1 tier x weave probe artifacts and print the four-row comparison.

usage: python3 weave_tier_report.py BOOT_DIR [BOOT_DIR ...]

Each BOOT_DIR's basename must be one of the four window labels:
  tier8192-noweave, tier8192-weave20, tier2048-noweave, tier2048-weave20
Each directory holds responses.json (weave_tier_driver.py) and the copied probe
JSONL files of that boot.

Gates:
- every response ok; the long prompt token count is in 16000..40000; every
  decoder request carries first_token_s and max_token_gap_ms;
- greedy hard gate: the weave20 response of each tier is identical request by
  request to its same-tier noweave response (content/reasoning hashes and
  lengths, prompt/completion tokens);
- noweave boots: e3_prefill_wall.jsonl has full-tier eager prefill blocks and
  e3_steps.jsonl has no weave_slice rows (the 0883 path did not trigger);
- weave20 boots: e3_steps.jsonl has complete [0,20]/[20,40] full-tier woven
  blocks with a decode substep, e3_layers.jsonl is present and e3_phases.jsonl
  records e1_skipped (E1 is off in every arm).

Outputs the four-row table:
  档位 | weave | 块 wall ms（均值/最大） | 主片 ms | 尾片 ms |
  解码子步 ms × 次数 | 解码请求最长等待 ms（估）
and the end-to-end decoder table (first token latency and largest inter-token
gap per decoder request, timed by the driver in all four boots).

Definitions (all from probe JSONL timings unless stated):
- noweave block wall: e3_prefill_wall rows with rows == tier (ms);
  mean/max over those blocks; longest decode wait estimate = max block wall.
- weave block wall: per full-tier block, sum of weave_slice ms + weave_decode
  ms from e3_steps; mean/max over blocks; main = slice [0,20] median ms,
  tail = slice [20,40] median ms, decode substep = median weave_decode ms and
  per-block count; longest decode wait estimate = max over blocks of
  main slice ms + that block's decode substep ms. It is derived from the
  per-slice timings, not measured end to end (the end-to-end numbers are the
  driver's first_token_s / max_token_gap_ms).

Exit 0 when gates and artifacts pass; 1 otherwise; 2 on unreadable input.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

LABELS = {
    "tier8192-noweave": (8192, "off"),
    "tier8192-weave20": (8192, "on"),
    "tier2048-noweave": (2048, "off"),
    "tier2048-weave20": (2048, "on"),
}
FAILS: list[str] = []


def check(ok: bool, message: str) -> None:
    print(("PASS " if ok else "FAIL ") + message)
    if not ok:
        FAILS.append(message)


def load_jsonl(directory: Path, name: str) -> list[dict]:
    path = directory / f"{name}.jsonl"
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            rows.append({"_bad": line[:200]})
    return rows


def load_responses(path: Path) -> dict[str, dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: item for item in doc.get("results", [])}


def compare_responses(
    label: str, control: dict[str, dict], probe: dict[str, dict]
) -> bool:
    before = len(FAILS)
    check(bool(control) and bool(probe), f"{label}: both response sets are non-empty")
    keys = sorted(set(control) | set(probe))
    bad = []
    for key in keys:
        a, b = control.get(key), probe.get(key)
        if a is None or b is None:
            bad.append(f"{key}: missing on one side")
            continue
        if not a.get("ok") or not b.get("ok"):
            bad.append(f"{key}: not ok ({a.get('error')} / {b.get('error')})")
            continue
        fields = (
            ("content_sha256", a.get("content_sha256"), b.get("content_sha256")),
            ("content_len", a.get("content_len"), b.get("content_len")),
            ("reasoning_sha256", a.get("reasoning_sha256"), b.get("reasoning_sha256")),
            ("reasoning_len", a.get("reasoning_len"), b.get("reasoning_len")),
            (
                "prompt_tokens",
                (a.get("usage") or {}).get("prompt_tokens"),
                (b.get("usage") or {}).get("prompt_tokens"),
            ),
            (
                "completion_tokens",
                (a.get("usage") or {}).get("completion_tokens"),
                (b.get("usage") or {}).get("completion_tokens"),
            ),
        )
        for name, x, y in fields:
            if x != y:
                bad.append(f"{key} {name}: {x} != {y}")
        if not (a.get("content_len") or 0) and not (a.get("reasoning_len") or 0):
            bad.append(f"{key}: control response has neither content nor reasoning text")
    check(
        not bad,
        f"{label}: greedy responses identical to same-tier noweave ({len(keys)} requests)"
        + (f"; diffs: {bad[:6]}" if bad else ""),
    )
    return len(FAILS) == before


def parse_weave_blocks(e3_steps: list[dict], tier: int) -> list[dict]:
    """Group e3_steps rows into woven blocks whose slices carry ``tier`` rows."""
    blocks: list[dict] = []
    current: dict | None = None

    def flush() -> None:
        nonlocal current
        if current is not None and current["slices"]:
            blocks.append(current)
        current = None

    for row in e3_steps:
        kind = row.get("kind")
        if kind == "weave_slice":
            index = int(row.get("index", 0))
            if index == 0:
                flush()
                current = {"slices": [], "decodes": []}
            if current is None:
                current = {"slices": [], "decodes": []}
            current["slices"].append(row)
            if index == 1:
                flush()
        elif kind == "weave_decode" and current is not None:
            current["decodes"].append(row)
    flush()
    return [
        block
        for block in blocks
        if block["slices"]
        and all(int(s.get("rows") or 0) == tier for s in block["slices"])
    ]


def noweave_stats(directory: Path, tier: int) -> dict | None:
    walls = [
        float(row["ms"])
        for row in load_jsonl(directory, "e3_prefill_wall")
        if int(row.get("rows") or 0) == tier and isinstance(row.get("ms"), (int, float))
    ]
    if not walls:
        return None
    return {
        "blocks": walls,
        "count": len(walls),
        "mean": statistics.mean(walls),
        "max": max(walls),
        "main": None,
        "tail": None,
        "substep_ms": None,
        "substep_counts": [],
        "longest_wait": max(walls),
    }


def weave_stats(directory: Path, tier: int) -> tuple[dict | None, str | None]:
    e3_steps = load_jsonl(directory, "e3_steps")
    blocks = parse_weave_blocks(e3_steps, tier)
    if not blocks:
        return None, "no full-tier woven blocks in e3_steps.jsonl"
    bad_shape = []
    for block in blocks:
        slices = block["slices"]
        if len(slices) != 2:
            bad_shape.append(f"{len(slices)} slices")
            continue
        ranges = [list(s.get("slice") or []) for s in slices]
        if ranges != [[0, 20], [20, 40]]:
            bad_shape.append(f"ranges {ranges}")
        if [int(s.get("index", -1)) for s in slices] != [0, 1]:
            bad_shape.append("slice indexes not [0,1]")
    if bad_shape:
        return None, f"unexpected woven block shape: {bad_shape[:3]}"
    block_walls = []
    mains = []
    tails = []
    substep_values: list[float] = []
    counts: list[int] = []
    waits = []
    for block in blocks:
        main_ms = float(block["slices"][0]["ms"])
        tail_ms = float(block["slices"][1]["ms"])
        decode_ms = [float(row["ms"]) for row in block["decodes"]]
        mains.append(main_ms)
        tails.append(tail_ms)
        substep_values.extend(decode_ms)
        counts.append(len(decode_ms))
        block_walls.append(main_ms + tail_ms + sum(decode_ms))
        waits.append(main_ms + sum(decode_ms))
    return (
        {
            "blocks": block_walls,
            "count": len(block_walls),
            "mean": statistics.mean(block_walls),
            "max": max(block_walls),
            "main": statistics.median(mains),
            "tail": statistics.median(tails),
            "substep_ms": statistics.median(substep_values) if substep_values else None,
            "substep_counts": counts,
            "longest_wait": max(waits),
        },
        None,
    )


def decoder_timing(responses: dict[str, dict]) -> tuple[list[float], list[float]]:
    firsts = []
    gaps = []
    for name in sorted(responses):
        if not name.startswith("decoder-"):
            continue
        row = responses[name]
        firsts.append(float(row["first_token_s"]) * 1000.0)
        gaps.append(float(row["max_token_gap_ms"]))
    return firsts, gaps


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__.splitlines()[0])
        return 2
    dirs: dict[str, Path] = {}
    for raw in argv[1:]:
        path = Path(raw)
        label = path.name
        if label not in LABELS:
            print(f"ERROR: boot directory label {label!r} is not one of {sorted(LABELS)}")
            return 2
        if label in dirs:
            print(f"ERROR: boot directory label {label!r} given twice")
            return 2
        dirs[label] = path
    missing = [label for label in LABELS if label not in dirs]
    if missing:
        print(f"ERROR: missing boot directories: {missing}")
        return 2

    loaded: dict[str, dict] = {}
    for label, path in sorted(dirs.items()):
        tier, weave = LABELS[label]
        try:
            responses = load_responses(path / "responses.json")
        except (OSError, ValueError) as error:
            print(f"ERROR: {label}: responses.json unreadable ({error})")
            return 2
        loaded[label] = {"tier": tier, "weave": weave, "path": path, "responses": responses}

    # Response integrity + driver timing fields.
    for label, item in sorted(loaded.items()):
        responses = item["responses"]
        bad = [name for name, row in responses.items() if not row.get("ok")]
        check(bool(responses) and not bad, f"{label}: responses ok ({len(responses)} requests)" + (f"; bad: {bad}" if bad else ""))
        long_row = responses.get("long") or {}
        tokens = (long_row.get("usage") or {}).get("prompt_tokens")
        check(
            isinstance(tokens, int) and 16000 <= tokens <= 40000,
            f"{label}: long prompt_tokens {tokens} in 16000..40000",
        )
        missing_timing = []
        for name, row in sorted(responses.items()):
            if not name.startswith("decoder-"):
                continue
            if not isinstance(row.get("first_token_s"), (int, float)) or not isinstance(
                row.get("max_token_gap_ms"), (int, float)
            ):
                missing_timing.append(name)
        decoders = [name for name in responses if name.startswith("decoder-")]
        check(
            len(decoders) == 4 and not missing_timing,
            f"{label}: four decoder requests carry first_token_s and max_token_gap_ms"
            + (f"; missing: {missing_timing}" if missing_timing else ""),
        )

    # Greedy hard gate: weave vs same-tier noweave.
    for tier in (8192, 2048):
        noweave = loaded[f"tier{tier}-noweave"]["responses"]
        weave = loaded[f"tier{tier}-weave20"]["responses"]
        compare_responses(f"tier{tier}-weave20 vs tier{tier}-noweave", noweave, weave)

    # Artifacts + block statistics.
    stats: dict[str, dict] = {}
    for label, item in sorted(loaded.items()):
        tier, weave, path = item["tier"], item["weave"], item["path"]
        if weave == "off":
            e3_steps = load_jsonl(path, "e3_steps")
            weave_rows = [
                row for row in e3_steps if row.get("kind") in ("weave_slice", "weave_decode")
            ]
            check(
                not weave_rows,
                f"{label}: weave off: e3_steps has no weave_slice/weave_decode rows ({len(weave_rows)})",
            )
            info = noweave_stats(path, tier)
            check(
                info is not None,
                f"{label}: e3_prefill_wall has {tier}-row eager prefill blocks"
                + (f" ({info['count']})" if info else ""),
            )
            if info is not None:
                stats[label] = info
        else:
            e3_layers = load_jsonl(path, "e3_layers")
            phases = load_jsonl(path, "e3_phases")
            check(bool(e3_layers), f"{label}: e3_layers records present ({len(e3_layers)})")
            check(
                any(row.get("phase") == "e1_skipped" for row in phases),
                f"{label}: e3_phases records e1_skipped (E1 off)",
            )
            info, problem = weave_stats(path, tier)
            check(info is not None, f"{label}: complete {tier}-row woven blocks in e3_steps" + (f" ({problem})" if problem else ""))
            if info is not None:
                check(
                    any(count >= 1 for count in info["substep_counts"]),
                    f"{label}: woven blocks include a decode substep (counts {info['substep_counts']})",
                )
                stats[label] = info

    if FAILS or len(stats) != 4:
        if len(stats) != 4:
            print(f"FAIL missing block statistics for {sorted(set(LABELS) - set(stats))}")
            FAILS.append("missing block statistics")
        print(f"weave tier report: FAIL ({len(FAILS)} checks)")
        return 1

    order = ("tier8192-noweave", "tier8192-weave20", "tier2048-noweave", "tier2048-weave20")
    print()
    print("| 档位 | weave | 块 wall ms（均值/最大） | 主片 ms | 尾片 ms | 解码子步 ms × 次数 | 解码请求最长等待 ms（估） |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for label in order:
        tier, weave = LABELS[label]
        s = stats[label]
        wall = f"{s['mean']:.2f} / {s['max']:.2f} (n={s['count']})"
        if weave == "off":
            main = tail = sub = "—"
        else:
            main = f"{s['main']:.2f}"
            tail = f"{s['tail']:.2f}"
            counts = sorted(set(s["substep_counts"]))
            count_text = str(counts[0]) if len(counts) == 1 else str(counts)
            sub = (
                f"{s['substep_ms']:.2f} × {count_text}"
                if s["substep_ms"] is not None
                else f"— × {count_text}"
            )
        print(
            f"| {tier} | {weave} | {wall} | {main} | {tail} | {sub} | {s['longest_wait']:.2f} |"
        )

    print()
    print("| 档位 | weave | decoder 首个 token 延迟 ms（4 路） | 相邻 token 最大间隔 ms（4 路） |")
    print("| --- | --- | --- | --- |")
    for label in order:
        tier, weave = LABELS[label]
        firsts, gaps = decoder_timing(loaded[label]["responses"])
        fmt_first = ", ".join(f"{value:.1f}" for value in firsts)
        fmt_gap = ", ".join(f"{value:.1f}" for value in gaps)
        print(f"| {tier} | {weave} | {fmt_first} | {fmt_gap} |")
    print()
    print(
        "NOTE: 块 wall/主片/尾片/解码子步 come from probe JSONL timings "
        "(noweave=e3_prefill_wall, weave=e3_steps); 解码请求最长等待 is derived "
        "per block (weave=main slice + decode substep; noweave=block wall), "
        "not measured end to end. End-to-end user-visible numbers are the "
        "driver's decoder first-token latency and max inter-token gap above."
    )
    print("weave tier report: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
