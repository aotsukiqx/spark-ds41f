"""Probe (not a test): the common cached-hit path — a short follow-up turn beside decode streams.

A first turn leaves a prefix; a decode stream runs; a follow-up turn with a short uncached delta arrives.
How many chunks does the follow-up take, and does it get the step, under three rules?
  production   : 0877 unset (tier 8,192 on the 2,048 grid)
  0877 ms=300  : share 2,048 (one grid cell)
  proto grid256: share = floor(300ms-cost / 256) * 256 = 2,816 on a 256 grid
"""
import sys

sys.path.insert(0, "tests/v1/core")

import pytest  # noqa: E402

import test_prefill_yield as H  # noqa: E402
from vllm.v1.core.sched import scheduler as sm  # noqa: E402


def _follow_up(monkeypatch, tmp_path, ms, grid, cached, delta, label):
    if grid != 2048:
        sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID = grid
        sm.Scheduler._PREFILL_WEAVE_MIN_SHARE = grid
    try:
        utils, scheduler = H._weave_scheduler(monkeypatch, tmp_path, ms=ms, caching=True)
        H._no_interleave(monkeypatch)
        scheduler.add_request(H._tokens(utils, "turn1", [2] * cached, max_tokens=1))
        H._steps(scheduler, 4)
        scheduler.finish_requests("turn1", H.RequestStatus.FINISHED_STOPPED)
        H._decode_stream(utils, scheduler)
        scheduler.add_request(
            H._tokens(utils, "turn2", [2] * cached + [3] * delta, max_tokens=10)
        )
        hit = scheduler.kv_cache_manager.get_computed_blocks(scheduler.requests["turn2"])[1]
        seq, first_step_had_turn2 = [], None
        for _ in range(64):
            s = H._step_and_advance_decodes(scheduler)
            c = s.get("turn2")
            if first_step_had_turn2 is None:
                first_step_had_turn2 = c is not None
            if c is not None:
                seq.append(c)
            if not scheduler.requests["turn2"].is_prefill_chunk:
                break
        print(f"[{label}] hit={hit} delta={delta} chunks={seq} n={len(seq)} first_step={first_step_had_turn2}")
        return seq, first_step_had_turn2
    finally:
        sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID = 2048
        sm.Scheduler._PREFILL_WEAVE_MIN_SHARE = 2048


@pytest.mark.parametrize("delta", [700, 1700, 3500, 7200, 9000, 12000])
def test_probe_follow_up(monkeypatch, tmp_path, delta):
    cached = 16384
    _follow_up(monkeypatch, tmp_path, None, 2048, cached, delta, "production      ")
    _follow_up(monkeypatch, tmp_path, 300, 2048, cached, delta, "0877 ms=300     ")
    _follow_up(monkeypatch, tmp_path, 300, 256, cached, delta, "proto grid=256  ")
