"""Probe (not a test): the same cached-prefix prompt under (a) no grid at all, (b) grid = KV block (256).

(a) is what "remove the 2,048 grid" means literally: the chunk is `affordable` tokens, floored at the
block size for the KV manager's sake, with no alignment of where it ends.
"""
import sys

sys.path.insert(0, "tests/v1/core")

import pytest  # noqa: E402

import test_prefill_yield as H  # noqa: E402
from vllm.v1.core.sched import scheduler as sm  # noqa: E402


def _no_grid_share(self, tier):
    """Prototype (a): the affordable count itself, floored at one KV block, capped at the tier."""
    budget_ms = getattr(self, "_prefill_weave_ms", None)
    if budget_ms is None or tier <= 256:
        return tier
    cost_s = getattr(self, "_prefill_weave_s_per_tok", sm.Scheduler._PREFILL_WEAVE_S_PER_TOK)
    return min(tier, max(256, int(budget_ms / 1000.0 / cost_s)))


def _drive(monkeypatch, tmp_path, ms, cached, extra, label):
    utils, scheduler = H._weave_scheduler(monkeypatch, tmp_path, ms=ms, caching=True)
    H._no_interleave(monkeypatch)
    scheduler.add_request(H._tokens(utils, "turn1", [2] * cached, max_tokens=1))
    assert H._steps(scheduler, 1) == [{"turn1": cached}]
    scheduler.finish_requests("turn1", H.RequestStatus.FINISHED_STOPPED)
    H._decode_stream(utils, scheduler)
    scheduler.add_request(H._tokens(utils, "long", [2] * cached + [3] * extra, max_tokens=10))
    hit = scheduler.kv_cache_manager.get_computed_blocks(scheduler.requests["long"])[1]
    seq = []
    for _ in range(64):
        s = H._step_and_advance_decodes(scheduler)
        c = s.get("long")
        if c is None:
            break
        seq.append(c)
        if not scheduler.requests["long"].is_prefill_chunk:
            break
    ends = [hit + sum(seq[: i + 1]) for i in range(len(seq))]
    print(f"\n[{label}] hit={hit} chunks={seq}")
    print(f"[{label}] ends at {ends}")
    print(f"[{label}] ends % 2048 == 0: {[e % 2048 == 0 for e in ends]}   ends % 256 == 0: {[e % 256 == 0 for e in ends]}")
    return hit, seq, ends


@pytest.mark.parametrize("cached", [4096, 4224, 1000])
def test_probe_no_grid(monkeypatch, tmp_path, cached):
    extra = 20000
    # (a) no grid: patch _weave_share on the class for the duration.
    saved = sm.Scheduler._weave_share
    sm.Scheduler._weave_share = _no_grid_share
    try:
        a = _drive(monkeypatch, tmp_path, 300, cached, extra, "a: no grid, ms=300")
    finally:
        sm.Scheduler._weave_share = saved
    # (b) grid = 256 (the KV block size).
    saved = sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID, sm.Scheduler._PREFILL_WEAVE_MIN_SHARE
    sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID = 256
    sm.Scheduler._PREFILL_WEAVE_MIN_SHARE = 256
    try:
        b = _drive(monkeypatch, tmp_path, 300, cached, extra, "b: grid=256, ms=300")
    finally:
        sm.Scheduler._DEEP_CONTEXT_CHUNK_GRID, sm.Scheduler._PREFILL_WEAVE_MIN_SHARE = saved
    # Reference: production (0877 unset).
    p = _drive(monkeypatch, tmp_path, None, cached, extra, "production: 0877 unset")
    # The three rules prefill the same new tokens: the prompt's length less what the prefix
    # cache hit (a hit is a whole number of 256-token blocks, so 1,000 caches 992).
    assert a[0] == b[0] == p[0]
    assert sum(a[1]) == sum(b[1]) == sum(p[1]) == cached + extra - p[0]
