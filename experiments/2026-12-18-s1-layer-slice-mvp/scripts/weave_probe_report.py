#!/usr/bin/env python3
"""Read the S1 prefill-layer-weave probe artifacts and report E1-E4 verdicts.

usage: python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_report.py \
    CONTROL_RESPONSES PROBE_DIR [REPEAT_DIR]

CONTROL_RESPONSES: weave_probe_driver.py JSON from the control boot (tp4-switched-control-dev.json).
PROBE_DIR: directory holding the weave probe boot's copied JSONL files (e1_compare.jsonl,
  e2_buffers.jsonl, e2_decode_substep.jsonl, e3_steps.jsonl, e3_layers.jsonl,
  e3_phases.jsonl, e3_prepare_global_kv.jsonl, e4_slices.jsonl, e4_sequence.jsonl,
  e1_error.jsonl) and responses.json (the driver output of that boot). When the boot ran
  with SPARK_DS41F_WEAVE_PROBE_E1=0, e3_phases.jsonl carries e1_skipped and no
  e1_compare.jsonl exists; the E1 comparison checks are then reported as skipped.
REPEAT_DIR: optional second weave probe boot's copied directory (E2 second launch); its
  responses.json is compared with the probe boot's.

Exit 0 when E1, E2 and E4 checks pass and E3 has data; 1 otherwise; 2 on unreadable input.
E3 timings are informational (printed as segment sums and decode-substep median).
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

FILES = (
    "e1_compare",
    "e1_error",
    "e2_buffers",
    "e2_decode_substep",
    "e3_steps",
    "e3_layers",
    "e3_phases",
    "e3_prepare_global_kv",
    "e4_slices",
    "e4_sequence",
)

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


def compare_responses(label: str, left: dict[str, dict], right: dict[str, dict]) -> None:
    check(bool(left) and bool(right), f"{label}: both response sets are non-empty")
    keys = sorted(set(left) | set(right))
    bad = []
    for key in keys:
        a, b = left.get(key), right.get(key)
        if a is None or b is None:
            bad.append(f"{key}: missing on one side")
            continue
        if not a.get("ok") or not b.get("ok"):
            bad.append(f"{key}: not ok ({a.get('error')} / {b.get('error')})")
            continue
        fields = (
            ("content_sha256", a.get("content_sha256"), b.get("content_sha256")),
            ("content_len", a.get("content_len"), b.get("content_len")),
            (
                "reasoning_sha256",
                a.get("reasoning_sha256"),
                b.get("reasoning_sha256"),
            ),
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
            bad.append(f"{key}: response has neither content nor reasoning text")
    check(not bad, f"{label}: greedy responses identical ({len(keys)} requests)" + (f"; diffs: {bad[:4]}" if bad else ""))


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(__doc__.splitlines()[0])
        return 2
    control_path = Path(argv[1])
    probe_dir = Path(argv[2])
    repeat_dir = Path(argv[3]) if len(argv) == 4 else None
    try:
        control = load_responses(control_path)
        probe = load_jsonl(probe_dir, "e4_sequence")
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}")
        return 2

    e1 = load_jsonl(probe_dir, "e1_compare")
    e1_errors = load_jsonl(probe_dir, "e1_error")
    e2_buffers = load_jsonl(probe_dir, "e2_buffers")
    e2_decode = load_jsonl(probe_dir, "e2_decode_substep")
    e3_steps = load_jsonl(probe_dir, "e3_steps")
    e3_layers = load_jsonl(probe_dir, "e3_layers")
    e3_phases = load_jsonl(probe_dir, "e3_phases")
    e3_pgkv = load_jsonl(probe_dir, "e3_prepare_global_kv")
    e4_slices = load_jsonl(probe_dir, "e4_slices")
    e1_skipped = [row for row in e3_phases if row.get("phase") == "e1_skipped"]

    print("== E1 slice equivalence (full forward vs sliced 0-20 / 20-40)")
    check(not e1_errors, f"no e1_error records ({len(e1_errors)})")
    if e1_skipped and not e1:
        print(f"INFO E1 skipped (SPARK_DS41F_WEAVE_PROBE_E1=0): {len(e1_skipped)} e1_skipped phase records")
        check(True, "E1 reference comparison skipped as configured")
    else:
        by_tag = {row.get("tag"): row for row in e1}
        for tag in ("encoder_only", "final"):
            row = by_tag.get(tag)
            check(
                row is not None and row.get("equal") is True,
                f"E1 {tag}: hidden/aux bitwise equal (record present={row is not None}"
                + (f", equal={row.get('equal')}" if row is not None else "")
                + (f", max_abs={row.get('detail', {}).get('max_abs')}" if row and isinstance(row.get('detail'), dict) and 'max_abs' in row.get('detail', {}) else "")
                + ")",
            )
        for tag, row in by_tag.items():
            detail = row.get("detail") or {}
            items = detail.get("items") if isinstance(detail, dict) else None
            if items:
                print(f"INFO E1 {tag} tensor items equal: {[item.get('equal') for item in items]}")

    print("== E2 decode substep interference")
    sequences = [row for row in probe if isinstance(row.get("events"), list)]
    has_sandwich = any(
        [event.get("kind") for event in row["events"]][:3] == ["slice", "decode", "slice"]
        for row in sequences
    )
    check(has_sandwich, f"weave sequence slice -> decode -> slice observed ({len(sequences)} woven steps)")
    decode_events = [e for row in sequences for e in row["events"] if e.get("kind") == "decode"]
    check(bool(decode_events), f"decode substep events recorded ({len(decode_events)})")
    check(all(e.get("weave_decode_only") is True for e in decode_events), "every decode substep is weave_decode_only")
    check(bool(e2_decode), f"decode substep sampled-token records ({len(e2_decode)})")
    changed = [
        row
        for row in e2_buffers
        if row.get("shared_input_ids_changed")
        or row.get("shared_positions_changed")
        or row.get("shared_slots_changed")
    ]
    check(bool(changed), f"shared buffers were overwritten by decode substep ({len(changed)} of {len(e2_buffers)})")
    check(
        bool(e2_buffers) and all(row.get("private_positions_unchanged") is True for row in e2_buffers),
        "private prefill position clone stayed unchanged across the decode substep",
    )
    compare_responses("E2 control vs weave", control, load_responses(probe_dir / "responses.json"))
    if repeat_dir is not None:
        repeat = load_jsonl(repeat_dir, "e4_sequence")
        repeat_decode = load_jsonl(repeat_dir, "e2_decode_substep")
        check(bool(repeat) and bool(repeat_decode), f"repeat boot recorded weave steps and decode substeps ({len(repeat)}, {len(repeat_decode)})")
        repeat_compare = [row for row in repeat if isinstance(row.get("events"), list)]
        check(
            any([e.get("kind") for e in row["events"]][:3] == ["slice", "decode", "slice"] for row in repeat_compare),
            "repeat boot observed slice -> decode -> slice",
        )
        compare_responses("E2 weave vs repeat", load_responses(probe_dir / "responses.json"), load_responses(repeat_dir / "responses.json"))

    print("== E3 layer timings (informational)")
    if e3_layers:
        sums: dict[str, float] = {}
        layers: list[dict] = []
        for row in e3_layers:
            items = row.get("layers") if isinstance(row.get("layers"), list) else [row]
            for item in items:
                if "layer" not in item:
                    continue
                layer = int(item["layer"])
                bucket = (
                    "0-9" if layer <= 9 else "10-19" if layer <= 19
                    else "20-29" if layer <= 29 else "30-39"
                )
                sums[bucket] = sums.get(bucket, 0.0) + float(item["ms"])
                entry = {"layer": layer, "ms": item["ms"]}
                if "rows" in row:
                    entry["rows"] = row["rows"]
                if "slice" in row:
                    entry["slice"] = row["slice"]
                layers.append(entry)
        print("INFO E3 per-layer record count (ms by layer bucket=" + str(len(layers)) + "): " + json.dumps({k: round(v, 2) for k, v in sorted(sums.items())}))
        print("INFO E3 last layers: " + json.dumps(layers[-40:]))
        check(bool(layers), "E3 per-layer CUDA event records present")
        big_rows = [
            row for row in e3_layers
            if "layer" in row and int(row.get("rows") or 0) >= 8192
        ]
        if big_rows:
            by_slice: dict[str, dict[str, list[float]]] = {}
            for row in big_rows:
                key = "-".join(str(x) for x in row.get("slice", []))
                by_slice.setdefault(key, {}).setdefault(str(row["layer"]), []).append(
                    float(row["ms"])
                )
            medians = {
                key: {layer: round(statistics.median(vals), 2) for layer, vals in sorted(items.items())}
                for key, items in by_slice.items()
            }
            print("INFO E3 8192-row per-layer median ms: " + json.dumps(medians))
            print(
                "INFO E3 8192-row per-layer records: "
                + json.dumps([
                    {k: row.get(k) for k in ("slice", "layer", "ms", "early", "rows")}
                    for row in big_rows[:200]
                ])
            )
            check(True, f"E3 8192-row per-layer records present ({len(big_rows)} layers)")
        elif e1_skipped:
            check(False, "E3 8192-row per-layer records present (E1 off boot needs the 8192-row block)")
    else:
        check(False, "E3 per-layer records present")
        if e1_skipped:
            check(False, "E3 8192-row per-layer records present (E1 off boot needs the 8192-row block)")
    if e3_pgkv:
        rows_8192 = [row for row in e3_pgkv if row.get("rows") == 8192]
        print("INFO E3 prepare_global_kv rows=" + str(sorted({r.get('rows') for r in e3_pgkv})) + " ms(8192)=" + str([r.get("ms") for r in rows_8192]))
        check(bool(rows_8192), f"E3 layer-20 prepare_global_kv measured on 8192 rows ({len(rows_8192)} samples)")
    else:
        check(False, "E3 prepare_global_kv records present")
    if e3_steps:
        slices = [row for row in e3_steps if row.get("kind") == "weave_slice"]
        decodes = [row for row in e3_steps if row.get("kind") == "weave_decode"]
        by_slice: dict[str, list[float]] = {}
        for row in slices:
            key = "-".join(str(x) for x in row.get("slice", []))
            by_slice.setdefault(key, []).append(float(row["ms"]))
        print("INFO E3 weave slice ms by range: " + json.dumps({k: [round(min(v), 2), round(statistics.median(v), 2), round(max(v), 2)] for k, v in by_slice.items()}))
        if decodes:
            print("INFO E3 weave decode substep ms: " + json.dumps({"median": round(statistics.median(float(r["ms"]) for r in decodes), 2), "rows": sorted({r.get("rows") for r in decodes}), "reqs": sorted({r.get("reqs") for r in decodes}), "cg_modes": sorted({str(r.get("cg_mode")) for r in decodes})}))
        else:
            print("INFO E3 no weave_decode step timings recorded")
        if slices:
            rows = sorted({r.get("rows") for r in slices})
            print(f"INFO E3 weave slice rows={rows} slices={len(slices)}")
        check(bool(slices), "E3 weave slice step timings present")
    else:
        check(False, "E3 step timings present")

    print("== E4 CUDA graph compatibility")
    check(bool(e4_slices), f"e4 slice records present ({len(e4_slices)})")
    check(all(str(row.get("cg_mode")) == "NONE" for row in e4_slices), "every weave prefill slice ran eager (cg_mode NONE)")
    ptr_rows = [row for row in e4_slices if row.get("private_input_ids_ptr") is not None]
    check(
        bool(ptr_rows)
        and all(row["private_input_ids_ptr"] != row["shared_input_ids_ptr"] for row in ptr_rows)
        and all(
            row.get("private_positions_ptr") is None
            or row.get("shared_positions_ptr") is None
            or row["private_positions_ptr"] != row["shared_positions_ptr"]
            for row in ptr_rows
        ),
        "private prefill input tensors have distinct addresses from the shared input buffers",
    )
    check(all(row.get("attn_positions_separate") is True for row in ptr_rows), "private attention metadata arrays are distinct from the builder staging arrays")
    check(all(row.get("layer_progress") is not None for row in e4_slices), "late-admission layer_progress presence recorded")
    check(all(row.get("late_admission") is True for row in sequences), "weave steps ran with late admission enabled")
    decode_steps = [
        row
        for row in e3_steps
        if row.get("kind") == "weave_decode"
    ]
    if decode_steps:
        full = [row for row in decode_steps if "FULL" in str(row.get("cg_mode"))]
        check(bool(full), f"decode substeps dispatched FULL CUDA graphs ({len(full)} of {len(decode_steps)})")
    else:
        check(False, "weave decode substep step-timing records with cg_mode present")

    if FAILS:
        print(f"weave probe report: FAIL ({len(FAILS)} checks)")
        return 1
    print("weave probe report: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
