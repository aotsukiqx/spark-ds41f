# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: Copyright contributors to the vLLM project
"""GPU probe instrumentation for the S1 prefill-layer-weave window (E1-E4).

Mounted only in the probe arm (tp4-switched-s1-weave-probe-dev.json) together
with the probe variants of model.py, prefill_weave.py, model_runner.py and
core.py. It is never part of the 0883 candidate patch or its lock.

Records are JSON lines under $SPARK_DS41F_WEAVE_PROBE_DIR, written by rank 0:
  e3_steps.jsonl             one line per measured forward (weave slice or decode substep)
  e3_prefill_wall.jsonl      control-arm hook (SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1):
                             wall ms per eager prefill block, read-only timestamps
  e3_layers.jsonl            one line per layer inside each weave prefill slice,
                             appended and flushed right after that layer (a crash
                             leaves the completed layers on disk and no line for
                             the crashing layer); includes the slice row count
  e3_phases.jsonl            phase markers around the E1 reference forward, the
                             disk-Engram restage and each slice forward start/return;
                             with SPARK_DS41F_WEAVE_PROBE_E1=0 it records e1_skipped
                             instead of running the reference forward
  e3_prepare_global_kv.jsonl layer 20's prepare_global_kv CUDA event ms
  e1_compare.jsonl           full forward vs sliced hidden/aux hidden comparison
  e2_buffers.jsonl           shared-buffer overwrite vs private-clone isolation
  e2_decode_substep.jsonl    decode substep sampled tokens inside a weave step
  e4_slices.jsonl            slice cg_mode / pointer separation / late-admission state
  e4_sequence.jsonl          one line per woven step: slice/decode substep order
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

import torch

_LOCK = threading.Lock()
_SEEN_COMPARE: set[str] = set()


def directory() -> Path | None:
    raw = os.environ.get("SPARK_DS41F_WEAVE_PROBE_DIR", "").strip()
    return Path(raw) if raw else None


def enabled() -> bool:
    return bool(directory())


def e1_enabled() -> bool:
    """Whether the E1 reference full forward runs; only the value "0" disables it."""
    return os.environ.get("SPARK_DS41F_WEAVE_PROBE_E1", "1") != "0"


def prefill_wall_enabled() -> bool:
    """Control-arm only: record each eager prefill block's wall ms.

    Off unless SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1; the hook only reads
    timestamps around the model forward and never changes its output.
    """
    return (
        os.environ.get("SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL", "0").strip() == "1"
    )


def rank_zero() -> bool:
    try:
        import torch.distributed as dist

        if dist.is_available() and dist.is_initialized():
            return dist.get_rank() == 0
    except Exception:
        pass
    return True


def append(name: str, record: dict[str, Any]) -> None:
    if not enabled() or not rank_zero():
        return
    path_dir = directory()
    assert path_dir is not None
    line = json.dumps({"name": name, **record}, sort_keys=True, default=str)
    with _LOCK:
        path_dir.mkdir(parents=True, exist_ok=True)
        with open(path_dir / f"{name}.jsonl", "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()


def event() -> torch.cuda.Event:
    ev = torch.cuda.Event(enable_timing=True)
    ev.record()
    return ev


def event_ms(start: torch.cuda.Event) -> float:
    end = torch.cuda.Event(enable_timing=True)
    end.record()
    end.synchronize()
    return start.elapsed_time(end)


def record_layer(
    slice_range: tuple[int, int] | list[int],
    layer: int,
    start: torch.cuda.Event | None,
    *,
    early: bool = False,
    rows: int | None = None,
) -> None:
    """Append one layer's CUDA ms and flush it before the next layer starts.

    ``event_ms`` records the end event after the layer's kernels and synchronizes
    it, so a failing kernel raises here: the layer gets no line and the earlier
    layers are already durable on disk.
    """
    if start is None:
        return
    record = {
        "slice": [int(slice_range[0]), int(slice_range[1])],
        "layer": int(layer),
        "ms": round(event_ms(start), 4),
        "early": bool(early),
    }
    if rows is not None:
        record["rows"] = int(rows)
    append("e3_layers", record)


def should_compare(tag: str) -> bool:
    if tag in _SEEN_COMPARE:
        return False
    _SEEN_COMPARE.add(tag)
    return True


def tensor_compare(ref: Any, got: Any) -> dict[str, Any]:
    """Bitwise comparison of hidden-state tensors (or tuples/lists of them)."""
    if isinstance(ref, tuple) and isinstance(got, tuple):
        items = [tensor_compare(a, b) for a, b in zip(ref, got)]
        return {
            "kind": "tuple",
            "len": len(ref),
            "equal": len(ref) == len(got) and all(item.get("equal", False) for item in items),
            "items": items,
        }
    if isinstance(ref, list) and isinstance(got, list):
        items = [tensor_compare(a, b) for a, b in zip(ref, got)]
        return {
            "kind": "list",
            "len": len(ref),
            "equal": len(ref) == len(got) and all(item.get("equal", False) for item in items),
            "items": items,
        }
    if isinstance(ref, torch.Tensor) and isinstance(got, torch.Tensor):
        equal = bool(torch.equal(ref, got))
        record: dict[str, Any] = {
            "kind": "tensor",
            "equal": equal,
            "shape": list(ref.shape),
            "shape_got": list(got.shape),
            "dtype": str(ref.dtype),
        }
        if not equal and ref.shape == got.shape:
            diff = (ref.float() - got.float()).abs()
            record["max_abs"] = float(diff.max().item()) if diff.numel() else 0.0
            record["nonzero"] = int((diff != 0).sum().item())
        return record
    return {"kind": type(ref).__name__, "equal": ref == got}
