# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: Copyright contributors to the vLLM project
"""State isolation helpers for the opt-in prefill layer weave (S1 MVP).

A woven prefill step splits one prefill forward at the CED decoder boundary
(layer 20) and lets the engine run normal decode-only substeps between the two
slices. A decode substep rewrites the v2 runner's shared per-step buffers
(InputBuffers, the attention builders' metadata arrays, block-table slot
mappings), so the woven prefill step owns private clones of everything its
second slice reads. Nothing here runs unless SPARK_DS41F_PREFILL_LAYER_SLICES
enabled the weave at scheduler start-up.
"""

from __future__ import annotations

import copy
import dataclasses
from dataclasses import dataclass
from typing import Any

import torch


@dataclass
class PrefillWeaveState:
    """What one woven prefill step carries across its slices and decode substeps."""

    # Private clones of the prefill step's inputs, metadata and slot mappings.
    model_inputs: dict[str, Any]
    input_batch: Any
    attn_metadata: dict[str, Any] | None
    slot_mappings_by_layer: dict[str, torch.Tensor] | None
    slot_mappings: torch.Tensor | None
    is_padding: torch.Tensor | None
    num_tokens_after_padding: int
    batch_descriptor: Any
    dp_sync: Any
    skip_compiled: bool
    moe_prefill_metadata: Any
    # Runner bookkeeping deferred from execute_model to the last slice.
    scheduler_output: Any
    finished_req_ids: set[str]
    ec_connector_output: Any
    cudagraph_stats: Any
    last_batch_cg_mode: Any
    pending_post_prefill_cache_flush: bool
    step_draft_steps: int | None
    dead_row_cut: Any
    # The model-side slice state between two slices.
    slice_state: Any = None
    slices_done: int = 0
    # Probe-only (probe_screen variant): full-forward reference for E1/E2,
    # its tag (encoder_only/final) and the shared-buffer snapshots for E2(c).
    probe_ref: Any = None
    probe_tag: str | None = None
    probe_e2: Any = None
    # The v2 runner's per-batch sink decoding mask (``_sink_decoding``, written
    # by prepare_inputs): a decode substep between slices rewrites its prefix,
    # so the woven prefill step keeps its own mask and restores it before the
    # resumed slice and the prefill step's sampling read it.
    sink_decoding: torch.Tensor | None = None

    def capture_sink_decoding(
        self, sink_decoding: torch.Tensor | None, num_reqs: int
    ) -> None:
        if sink_decoding is not None:
            self.sink_decoding = sink_decoding[:num_reqs].clone()

    def restore_sink_decoding(self, sink_decoding: torch.Tensor | None) -> None:
        saved = self.sink_decoding
        if sink_decoding is not None and saved is not None:
            sink_decoding[: saved.shape[0]].copy_(saved)


def capture_slice_shared_buffers(
    buffer: torch.Tensor | None,
    rows: int,
    snapshot: torch.Tensor | None = None,
) -> torch.Tensor | None:
    """Save the shared topk_indices_buffer rows a prefill slice wrote.

    A decode substep between two slices runs the indexer layers on its own rows
    and overwrites the buffer's prefix. The slice's rows are copied out before
    the substep and restored before the next slice reads them.
    """
    if buffer is None or rows <= 0:
        return snapshot
    count = min(int(rows), int(buffer.shape[0]))
    width = int(buffer.shape[1])
    if (
        snapshot is None
        or snapshot.shape[0] < count
        or snapshot.shape[1] != width
        or snapshot.dtype != buffer.dtype
        or snapshot.device != buffer.device
    ):
        snapshot = torch.empty(
            (count, width), dtype=buffer.dtype, device=buffer.device
        )
    snapshot[:count].copy_(buffer[:count])
    return snapshot


def restore_slice_shared_buffers(
    buffer: torch.Tensor | None,
    snapshot: torch.Tensor | None,
    rows: int,
) -> None:
    """Restore the topk_indices_buffer rows captured by the previous slice."""
    if buffer is None or snapshot is None or rows <= 0:
        return
    count = min(int(rows), int(snapshot.shape[0]), int(buffer.shape[0]))
    if count > 0:
        buffer[:count].copy_(snapshot[:count])


def capture_engram_state(
    hashes: torch.Tensor | None,
    num_tokens: torch.Tensor | None,
    rows: int,
) -> tuple[torch.Tensor | None, torch.Tensor | None]:
    """Snapshot prepared_engram_hashes rows and the live token counter.

    A decode substep's prepare_inputs (or forward) rewrites both through the
    Engram hash; a resumed slice whose layers include an Engram layer restores
    them and re-stages that layer's rows.
    """
    if hashes is None or rows <= 0:
        return None, None
    count = min(int(rows), int(hashes.shape[0]))
    snapshot = hashes[:count].clone()
    tokens = num_tokens.clone() if isinstance(num_tokens, torch.Tensor) else None
    return snapshot, tokens


def restore_engram_state(
    hashes: torch.Tensor | None,
    num_tokens: torch.Tensor | None,
    snapshot: torch.Tensor | None,
    tokens_snapshot: torch.Tensor | None,
) -> None:
    if hashes is not None and snapshot is not None:
        count = min(int(snapshot.shape[0]), int(hashes.shape[0]))
        if count > 0:
            hashes[:count].copy_(snapshot[:count])
    if isinstance(num_tokens, torch.Tensor) and tokens_snapshot is not None:
        num_tokens.copy_(tokens_snapshot)


def restore_resumed_slice_state(
    model: Any,
    state: Any,
    slice_start: int,
    slice_end: int,
    *,
    stream: Any = None,
) -> None:
    """Restore shared state a decode substep could overwrite, before a slice.

    Called by ``DeepseekV4Model.forward_prefill_slice`` for every slice after
    slice 0. Restores the saved topk_indices_buffer prefix; when the slice holds
    an Engram layer, restores prepared_engram_hashes and the live token count
    from the state's snapshots and re-stages (disk) or re-prepares (resident)
    that layer's rows, because the decode substep's prepare_inputs re-staged
    its own tokens over them.
    """
    restore_slice_shared_buffers(
        getattr(model, "topk_indices_buffer", None),
        getattr(state, "topk_snapshot", None),
        getattr(state, "full_num_tokens", 0),
    )
    snapshot = getattr(state, "engram_snapshot", None)
    if snapshot is None:
        return
    model_layers = getattr(model, "layers", None)
    if model_layers is None:
        return
    start = max(0, int(slice_start))
    end = min(int(slice_end), len(model_layers))
    engrams = []
    for index in range(start, end):
        engram = getattr(model_layers[index], "engram", None)
        if engram is not None:
            engrams.append(engram)
    if not engrams:
        return
    hashes = getattr(model, "prepared_engram_hashes", None)
    engram_hash = getattr(model, "engram_hash", None)
    num_tokens = getattr(engram_hash, "num_tokens", None)
    restore_engram_state(
        hashes,
        num_tokens,
        snapshot,
        getattr(state, "engram_num_tokens_snapshot", None),
    )
    rows = int(snapshot.shape[0])
    engram_hashes = getattr(state, "engram_hashes", None)
    if engram_hashes is None and hashes is not None:
        engram_hashes = hashes[:rows]
    for engram in engrams:
        embed_tokens = getattr(engram, "embed_tokens", None)
        if getattr(embed_tokens, "table_memory", None) == "disk":
            if stream is None:
                stream = torch.cuda.current_stream()
            engram.stage_rows(rows, stream, None)
        elif engram_hashes is not None:
            engram.prepare_embeddings(
                engram_hashes[:, int(engram.layer_hash_index)]
            )
    if getattr(state, "pending_engram_stage", None) is not None:
        state.pending_engram_stage = None


def clone_tensor_tree(obj: Any, memo: dict[int, Any] | None = None) -> Any:
    """Deep-copy the tensors reachable from a metadata/input structure.

    Shared references stay shared in the copy (a builder's metadata object or
    slot-mapping tensor is cloned once), and non-tensor values are reused.
    Dataclasses are rebuilt with ``dataclasses.replace`` on their init fields.
    """
    if memo is None:
        memo = {}
    if isinstance(obj, torch.Tensor):
        key = id(obj)
        cloned = memo.get(key)
        if cloned is None:
            cloned = obj.clone()
            memo[key] = cloned
        return cloned
    if obj is None or isinstance(obj, (str, bytes, int, float, bool)):
        return obj
    key = id(obj)
    if key in memo:
        return memo[key]
    if isinstance(obj, dict):
        result = {k: clone_tensor_tree(v, memo) for k, v in obj.items()}
        memo[key] = result
        return result
    if isinstance(obj, list):
        result = [clone_tensor_tree(v, memo) for v in obj]
        memo[key] = result
        return result
    if isinstance(obj, tuple):
        result = tuple(clone_tensor_tree(v, memo) for v in obj)
        memo[key] = result
        return result
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        changes = {}
        for field in dataclasses.fields(obj):
            if not field.init:
                continue
            value = getattr(obj, field.name)
            cloned = clone_tensor_tree(value, memo)
            if cloned is not value:
                changes[field.name] = cloned
        if not changes:
            return obj
        result = dataclasses.replace(obj, **changes)
        memo[key] = result
        return result
    return obj


def clone_input_batch(input_batch: Any, memo: dict[int, Any] | None = None) -> Any:
    """Clone an InputBatch's tensor views and host arrays for a private copy."""
    if memo is None:
        memo = {}
    cloned = copy.copy(input_batch)
    for field in dataclasses.fields(input_batch):
        if not field.init:
            continue
        value = getattr(input_batch, field.name)
        if isinstance(value, torch.Tensor):
            setattr(cloned, field.name, clone_tensor_tree(value, memo))
        elif hasattr(value, "copy") and callable(value.copy) and not isinstance(
            value, (str, bytes, dict)
        ):
            setattr(cloned, field.name, value.copy())
        elif isinstance(value, list):
            setattr(cloned, field.name, list(value))
        elif isinstance(value, dict):
            setattr(cloned, field.name, dict(value))
    # The cached logits-row views point into the original shared buffers.
    cloned._logits_rows = None
    return cloned


def clone_prefill_private(model_inputs: dict[str, Any], memo: dict[int, Any]) -> dict:
    """Clone the model inputs a later slice can still read.

    ``inputs_embeds`` is consumed in slice 0's setup (embedding) and is not
    read by a resumed slice, so it stays the shared buffer (avoids an 80 MiB
    copy per 8,192-row chunk).
    """
    private = dict(model_inputs)
    for key in ("input_ids", "positions", "lookback_token_ids", "ced_indices"):
        value = model_inputs.get(key)
        if isinstance(value, torch.Tensor):
            private[key] = clone_tensor_tree(value, memo)
    return private


def find_slice_model(model: Any) -> Any:
    """The DeepseekV4Model that implements forward_prefill_slice, if any."""
    candidates = (
        model,
        getattr(model, "language_model", None),
        getattr(model, "model", None),
        getattr(getattr(model, "language_model", None), "model", None),
    )
    for candidate in candidates:
        if candidate is not None and hasattr(candidate, "forward_prefill_slice"):
            return candidate
    return None


def validate_weave_runtime(
    kv_connector: Any,
    ec_connector: Any,
    ubatch_runner: Any,
    *,
    noop_kv_connector: Any,
    noop_ec_connector: Any,
) -> None:
    """Reject runtime features a woven prefill forward cannot drive (S1).

    ``NO_OP_KV_CONNECTOR`` and ``NO_OP_EC_CONNECTOR`` are sentinel instances,
    not ``None``: identity against those sentinels is the only way to tell a
    no-op connector from an active one. The runner passes its sentinels so this
    stays a pure helper without importing worker modules from the model package.
    """
    if (
        kv_connector is not noop_kv_connector
        or ec_connector is not noop_ec_connector
        or ubatch_runner is not None
    ):
        ubatch_name = (
            None if ubatch_runner is None else type(ubatch_runner).__name__
        )
        raise RuntimeError(
            "prefill layer weave requires no KV/EC connector and no DBO "
            f"(kv_connector={type(kv_connector).__name__}, "
            f"ec_connector={type(ec_connector).__name__}, "
            f"ubatch_runner={ubatch_name})"
        )
