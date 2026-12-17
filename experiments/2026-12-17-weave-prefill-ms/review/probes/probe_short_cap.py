"""Probe (not a test): the coordinator's cap on the short-prompt rule (ruling of 2026-12-17).

Rule (coordinator, 2026-12-17): a prompt whose new tokens fit one full chunk (16,288) is not paced by
the millisecond share; its threshold is production's unpaced one, the tier (8,192) — capped at the tier,
not the full threshold. So such a turn is chunk for chunk what production gives it (a 12,000-token
delta is [8192, 3808], not [12000]), and a turn that fits one tier takes one chunk under any budget,
where the block grid alone cut it into pieces. A prompt over one full chunk takes the budget share.

Prototype: the scheduler's threshold is the tier (no budget) while the request's new tokens are at
most the tier; the budget applies otherwise.
"""
import sys

sys.path.insert(0, "tests/v1/core")

import pytest  # noqa: E402

import test_prefill_yield as H  # noqa: E402
from vllm.v1.core.sched import scheduler as sm  # noqa: E402

TIER = 8192


def _install_cap():
    saved = sm.Scheduler._context_aware_chunk_threshold

    def threshold(self, num_computed_tokens, num_runnable_decodes=0):
        if getattr(self, "_ms_exempt_active", False):
            # The capped short prompt: 0877's unset threshold (the tier), not the full threshold.
            full = self.scheduler_config.long_prefill_token_threshold
            if (
                full <= sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID
                or not getattr(self, "prefill_yield", False)
                or num_runnable_decodes <= 0
            ):
                return full
            if num_computed_tokens >= sm.Scheduler._ULTRA_DEEP_CONTEXT_THRESHOLD_TOKENS:
                return min(full, sm.Scheduler._ULTRA_DEEP_CONTEXT_CHUNK_TIER)
            tier = getattr(self, "_decode_paced_chunk_tier", sm.Scheduler._DEEP_CONTEXT_CHUNK_TIER)
            return min(full, tier)
        return saved(self, num_computed_tokens, num_runnable_decodes)

    sm.Scheduler._context_aware_chunk_threshold = threshold
    return saved


def _follow_up(monkeypatch, tmp_path, ms, grid, cached, delta, label, cap):
    sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID = grid
    sm.Scheduler._PREFILL_WEAVE_MIN_SHARE = grid
    saved = _install_cap() if cap else None
    try:
        utils, scheduler = H._weave_scheduler(monkeypatch, tmp_path, ms=ms, caching=True, tier=str(TIER))
        H._no_interleave(monkeypatch)
        scheduler.add_request(H._tokens(utils, "turn1", [2] * cached, max_tokens=1))
        H._steps(scheduler, 4)
        scheduler.finish_requests("turn1", H.RequestStatus.FINISHED_STOPPED)
        H._decode_stream(utils, scheduler)
        req = H._tokens(utils, "turn2", [2] * cached + [3] * delta, max_tokens=10)
        scheduler.add_request(req)
        hit = scheduler.kv_cache_manager.get_computed_blocks(req)[1]
        new = req.num_tokens - hit
        scheduler._ms_exempt_active = new <= scheduler.scheduler_config.long_prefill_token_threshold
        seq = []
        for _ in range(64):
            s = H._step_and_advance_decodes(scheduler)
            if s.get("turn2") is not None:
                seq.append(s["turn2"])
            if not req.is_prefill_chunk:
                break
        print(f"[{label}] hit={hit} new={new} one_chunk={new <= 16288} chunks={seq} n={len(seq)}")
        return seq
    finally:
        if saved:
            sm.Scheduler._context_aware_chunk_threshold = saved
        sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID = 2048
        sm.Scheduler._PREFILL_WEAVE_MIN_SHARE = 2048


@pytest.mark.parametrize(
    "cached,delta",
    [(16384, 700), (16384, 1700), (16384, 3500), (16384, 7200), (16384, 8192), (16384, 9000), (16384, 12000), (8192, 20000)],
)
def test_probe_short_cap(monkeypatch, tmp_path, cached, delta):
    p = _follow_up(monkeypatch, tmp_path, None, 2048, cached, delta, "production        ", False)
    c = _follow_up(monkeypatch, tmp_path, 300, 256, cached, delta, "0878 proto capped", True)
    # Ruling: a turn within one full chunk is production's, chunk for chunk (so within one tier it is
    # one chunk); a turn over one full chunk takes the budget share.
    if delta <= 16288:
        assert c == p, (p, c)
    else:
        assert c != p and sum(c) == sum(p), (p, c)
