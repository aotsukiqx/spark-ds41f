#!/usr/bin/env python3
"""Read the S1 multicut probe artifacts and report per-N slice/decode timings.

usage: python3 weave_multicut_report.py CONTROL_RESPONSES CONTROL_DIR BOOT_DIR [BOOT_DIR ...]

CONTROL_RESPONSES: weave_probe_driver.py JSON of the Boot A control probe arm
  (tp4-switched-control-probe-dev.json).
CONTROL_DIR: copied probe JSONL directory of Boot A (needs e3_prefill_wall.jsonl with
  the 8192-row eager prefill block wall recordings).
BOOT_DIR: one directory per N boot (responses.json plus copied e3_steps.jsonl,
  e3_layers.jsonl, e4_sequence.jsonl).

Hard gate: every N boot's greedy responses must match the control request by request
(content/reasoning hashes and lengths, prompt/completion tokens). Report items: for
each N, slice count N, the N-1 decode substeps per block, per-slice ms (medians over
8192-row blocks), longest slice ms, decode substep count and total ms, and the block
wall (sum of its slices + decode substeps) against the control 8192-row prefill wall.

Exit 0 when the greedy gate and artifact checks pass; 1 otherwise; 2 on unreadable
input. Timings are informational.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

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
        if line:
            rows.append(json.loads(line))
    return rows


def load_responses(path: Path) -> dict[str, dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: item for item in doc.get("results", [])}


def compare_responses(label: str, control: dict[str, dict], probe: dict[str, dict]) -> bool:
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
        f"{label}: greedy responses identical to control ({len(keys)} requests)"
        + (f"; diffs: {bad[:6]}" if bad else ""),
    )
    return len(FAILS) == before


def parse_blocks(e3_steps: list[dict], n_slices: int) -> list[dict]:
    blocks: list[dict] = []
    current: dict | None = None
    for row in e3_steps:
        kind = row.get("kind")
        if kind == "weave_slice":
            index = int(row.get("index", 0))
            if index == 0 or current is None:
                if current is not None and (current["slices"] or current["decodes"]):
                    blocks.append(current)
                current = {"slices": [], "decodes": []}
            current["slices"].append(row)
            if index == n_slices - 1:
                blocks.append(current)
                current = None
        elif kind == "weave_decode" and current is not None:
            current["decodes"].append(row)
    if current is not None and (current["slices"] or current["decodes"]):
        blocks.append(current)
    return blocks


def main(argv: list[str]) -> int:
    if len(argv) < 4:
        print(__doc__.splitlines()[0])
        return 2
    control_responses_path = Path(argv[1])
    control_dir = Path(argv[2])
    boot_dirs = [Path(raw) for raw in argv[3:]]
    try:
        control = load_responses(control_responses_path)
        control_walls = [
            row
            for row in load_jsonl(control_dir, "e3_prefill_wall")
            if int(row.get("rows") or 0) == 8192
        ]
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}")
        return 2

    check(
        bool(control_walls),
        f"control 8192-row eager prefill wall records present ({len(control_walls)})",
    )
    control_wall_ms = (
        statistics.median(float(row["ms"]) for row in control_walls)
        if control_walls
        else None
    )
    if control_wall_ms is not None:
        print(
            "INFO control 8192-row prefill wall ms: "
            + json.dumps(
                {
                    "median": round(control_wall_ms, 2),
                    "samples": [round(float(row["ms"]), 2) for row in control_walls],
                }
            )
        )

    for boot_dir in boot_dirs:
        label = boot_dir.name
        e4_sequence = load_jsonl(boot_dir, "e4_sequence")
        e3_layers = load_jsonl(boot_dir, "e3_layers")
        e3_steps = load_jsonl(boot_dir, "e3_steps")
        try:
            responses = load_responses(boot_dir / "responses.json")
        except (OSError, ValueError) as error:
            check(False, f"{label}: responses.json readable ({error})")
            continue
        compare_responses(label, control, responses)
        check(bool(e3_layers), f"{label}: e3_layers records present ({len(e3_layers)})")
        check(bool(e4_sequence), f"{label}: e4_sequence records present ({len(e4_sequence)})")
        slices_list = [
            row.get("slices")
            for row in e4_sequence
            if isinstance(row.get("slices"), list) and row.get("slices")
        ]
        if not slices_list:
            check(False, f"{label}: woven step slice lists recorded")
            continue
        n_slices = max(len(slices) for slices in slices_list)
        normalized = [
            [[int(part[0]), int(part[1])] for part in slices]
            for slices in slices_list
        ]
        expected_slices = normalized[0]
        check(
            len(expected_slices) == n_slices
            and all(slices == expected_slices for slices in normalized)
            and n_slices >= 2
            and expected_slices[0][0] == 0
            and expected_slices[-1][1] == 40
            and all(
                expected_slices[i][1] == expected_slices[i + 1][0]
                for i in range(n_slices - 1)
            ),
            f"{label}: {n_slices} contiguous slices cover 0-40: "
            + ",".join(f"{a}-{b}" for a, b in expected_slices),
        )
        event_shapes = []
        for row in e4_sequence:
            events = row.get("events")
            if not isinstance(events, list):
                continue
            kinds = [event.get("kind") for event in events]
            event_shapes.append(
                len(kinds) == 2 * n_slices - 1
                and kinds[0] == "slice"
                and all(
                    kinds[2 * i - 1] == "decode" and kinds[2 * i] == "slice"
                    for i in range(1, n_slices)
                )
            )
        check(
            bool(event_shapes) and all(event_shapes),
            f"{label}: every woven step records {n_slices - 1} slice->decode transitions",
        )
        blocks = parse_blocks(e3_steps, n_slices)
        big_blocks = [
            block
            for block in blocks
            if block["slices"]
            and int(block["slices"][0].get("rows") or 0) == 8192
        ]
        check(bool(big_blocks), f"{label}: 8192-row woven blocks recorded ({len(big_blocks)})")
        if not big_blocks:
            continue
        shape_ok = all(
            len(block["slices"]) == n_slices
            and len(block["decodes"]) == n_slices - 1
            and [int(row["index"]) for row in block["slices"]] == list(range(n_slices))
            for block in big_blocks
        )
        check(
            shape_ok,
            f"{label}: each 8192-row block has {n_slices} slices and {n_slices - 1} decode substeps",
        )
        by_range: dict[str, list[float]] = {}
        block_walls: list[float] = []
        block_decode_ms: list[float] = []
        block_decode_counts: list[int] = []
        for block in big_blocks:
            slice_sum = 0.0
            for row in block["slices"]:
                key = "-".join(str(x) for x in row.get("slice", []))
                value = float(row["ms"])
                by_range.setdefault(key, []).append(value)
                slice_sum += value
            decode_sum = sum(float(row["ms"]) for row in block["decodes"])
            block_decode_ms.append(decode_sum)
            block_decode_counts.append(len(block["decodes"]))
            block_walls.append(slice_sum + decode_sum)
        slice_medians = {
            key: round(statistics.median(values), 2)
            for key, values in sorted(by_range.items(), key=lambda kv: tuple(int(x) for x in kv[0].split("-")))
        }
        longest_slice_ms = max(slice_medians.values()) if slice_medians else 0.0
        block_wall_ms = statistics.median(block_walls)
        print(
            f"INFO {label} N={n_slices} "
            f"slices={'/'.join(f'{a}-{b}' for a, b in expected_slices)} "
            f"slice_ms={json.dumps(slice_medians)} longest_slice_ms={longest_slice_ms} "
            f"decode_substeps_per_block={sorted(set(block_decode_counts))} "
            f"decode_total_ms={round(statistics.median(block_decode_ms), 2)} "
            f"block_wall_ms={round(block_wall_ms, 2)}"
            + (
                f" control_block_wall_ms={round(control_wall_ms, 2)} "
                f"wall_delta_pct={round((block_wall_ms / control_wall_ms - 1.0) * 100.0, 2)}"
                if control_wall_ms
                else ""
            )
        )

    if FAILS:
        print(f"weave multicut report: FAIL ({len(FAILS)} checks)")
        return 1
    print("weave multicut report: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
