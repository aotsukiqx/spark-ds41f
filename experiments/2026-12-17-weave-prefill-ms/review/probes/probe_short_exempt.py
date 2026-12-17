"""Probe (not a test): does exempting a short prompt from the millisecond share restore production's
chunk count on the cached-hit path?

Prototype rule for 0878 (short prompts take the full threshold, not the share):
  a prompt whose new tokens (num_tokens - num_computed_tokens) fit one full
  long_prefill_token_threshold is not paced by the budget.
Implemented here by giving the scheduler a per-request view: the share applies only when
request.num_tokens - request.num_computed_tokens > long_prefill_token_threshold at the first chunk.
The prototype stores that decision in a set (like _short_inflight_prefills) keyed by request id.
"""
import sys

sys.path.insert(0, "tests/v1/core")

import pytest  # noqa: E402

import test_prefill_yield as H  # noqa: E402
from vllm.v1.core.sched import scheduler as sm  # noqa: E402


def _install_short_exempt(grid, ms):
    """Prototype: _weave_share returns the tier (no budget) for a request in the exempt set."""
    saved_share = sm.Scheduler._weave_share
    saved_threshold = sm.Scheduler._context_aware_chunk_threshold

    def threshold(self, num_computed_tokens, num_runnable_decodes=0):
        base = saved_threshold(self, num_computed_tokens, 0)  # full threshold, no pacing
        if base <= 0 or not getattr(self, "prefill_yield", False) or num_runnable_decodes <= 0:
            return base
        if getattr(self, "_ms_exempt_active", False):
            return base
        return saved_threshold(self, num_computed_tokens, num_runnable_decodes)

    sm.Scheduler._context_aware_chunk_threshold = threshold
    return saved_share, saved_threshold


def _follow_up(monkeypatch, tmp_path, ms, grid, cached, delta, label, exempt):
    sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID = grid
    sm.Scheduler._PREFILL_WEAVE_MIN_SHARE = grid
    saved = _install_short_exempt(grid, ms) if exempt else None
    try:
        utils, scheduler = H._weave_scheduler(monkeypatch, tmp_path, ms=ms, caching=True)
        H._no_interleave(monkeypatch)
        scheduler.add_request(H._tokens(utils, "turn1", [2] * cached, max_tokens=1))
        H._steps(scheduler, 4)
        scheduler.finish_requests("turn1", H.RequestStatus.FINISHED_STOPPED)
        H._decode_stream(utils, scheduler)
        req = H._tokens(utils, "turn2", [2] * cached + [3] * delta, max_tokens=10)
        scheduler.add_request(req)
        hit = scheduler.kv_cache_manager.get_computed_blocks(req)[1]
        # The prototype's decision, made once: short = new tokens fit one full threshold.
        short = req.num_tokens - hit <= scheduler.scheduler_config.long_prefill_token_threshold
        scheduler._ms_exempt_active = short
        seq = []
        for _ in range(64):
            s = H._step_and_advance_decodes(scheduler)
            if s.get("turn2") is not None:
                seq.append(s["turn2"])
            if not req.is_prefill_chunk:
                break
        print(f"[{label}] hit={hit} delta={delta} short={short} chunks={seq} n={len(seq)}")
        return seq
    finally:
        if saved:
            sm.Scheduler._weave_share, sm.Scheduler._context_aware_chunk_threshold = saved
        sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID = 2048
        sm.Scheduler._PREFILL_WEAVE_MIN_SHARE = 2048


@pytest.mark.parametrize("cached,delta", [(16384, 700), (16384, 1700), (16384, 3500), (16384, 7200), (16384, 9000), (16384, 12000), (8192, 20000)])
def test_probe_short_exempt(monkeypatch, tmp_path, cached, delta):
    # The harness caps a prompt at max_model_len = 32,768, so a long prompt pairs a smaller prefix.
    p = _follow_up(monkeypatch, tmp_path, None, 2048, cached, delta, "production           ", False)
    e = _follow_up(monkeypatch, tmp_path, 300, 256, cached, delta, "0878 proto short-exempt", True)
    # A short prompt takes one chunk under the prototype, whatever production takes.
    if delta <= 16288:
        assert len(e) == 1, e
    assert sum(e) == delta
