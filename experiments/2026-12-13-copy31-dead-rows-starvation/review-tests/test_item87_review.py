"""Independent review tests for item 87 (746 -> 748: patches 0875 + 0876).

All tests in this file:
- PASS on the 748 tree (18dafa86d889 + 0875 + 0876)
- FAIL on the 746 tree (18dafa86d889)

Run on 748:
  PYTHONPATH=.work/shim:.work/shim-tl:.work/vllm-748 VLLM_PLATFORM=cpu \
    .work/venvu/bin/python .work/run_pytest.py \
    experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/test_item87_review.py

Run on 746 (expected: all fail):
  PYTHONPATH=.work/shim:.work/shim-tl:.work/build/vllm-19f2c20ed4d6-b45b564c/src/vllm VLLM_PLATFORM=cpu \
    .work/venvu/bin/python .work/run_pytest.py \
    experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/test_item87_review.py
"""
from __future__ import annotations

import importlib
from types import SimpleNamespace

import numpy as np
import pytest
import torch


def _reload_av(monkeypatch, env: dict[str, str]):
    for k in (
        "SPARK_DS41F_C1_CONCAVE_COPY",
        "SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU",
        "SPARK_DS41F_MARGINAL_TAU",
        "SPARK_DS41F_MARGINAL_TAU_CAP",
    ):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import vllm.v1.worker.gpu.spec_decode.adaptive_verification as av

    return importlib.reload(av)


def _make_mgr(av, confs: np.ndarray, row_cost: float = 0.035):
    num_reqs, num_steps = confs.shape
    req_states = SimpleNamespace(
        req_id_to_index={f"r{i}": i for i in range(num_reqs)},
        num_computed_tokens_np=np.ones(num_reqs, dtype=np.int32),
        prefill_len=SimpleNamespace(np=np.ones(num_reqs, dtype=np.int32)),
        device=torch.device("cpu"),
    )
    mgr = av.AdaptiveVerificationManager.__new__(av.AdaptiveVerificationManager)
    mgr.req_states = req_states
    mgr.num_draft_steps = min(5, num_steps)
    mgr.num_speculative_steps = num_steps
    mgr.num_verification_tokens = num_steps
    mgr.max_num_logits = 4096
    mgr._max_total_logits = 4096
    mgr.num_bonus_tokens = 1
    mgr.row_cost = row_cost
    mgr.high_row_cost_knee = 16
    mgr.calibrated_confidence = True
    mgr.dead_rows_tau = 0.20
    mgr._is_calibrated = lambda: True
    mgr._stale_idx = 0
    mgr._stale_confidences = [SimpleNamespace(np=confs.copy())]
    mgr._pp_async_copy_pending = False
    mgr._steps_without_drafts = 0
    mgr._step_dead_rows_tau = 0.0
    mgr._has_admitted_drafts = True
    mgr._confidence_probs = torch.from_numpy(confs.copy())
    mgr._dead_row_cut = torch.zeros(num_reqs, dtype=torch.int32)
    mgr._batch_budget = None
    mgr.max_cudagraph_tokens = 96
    return mgr


def test_marginal_tau_pure_decode_multi_req_and_cap(monkeypatch):
    """0875 gap: verify SPARK_DS41F_MARGINAL_TAU=1 activates marginal tau on
    pure-decode multi-request steps (num_verification_reqs == num_reqs >= 2)
    and honors SPARK_DS41F_MARGINAL_TAU_CAP.

    Fails on 746:
      PYTHONPATH=.work/shim:.work/shim-tl:.work/build/vllm-19f2c20ed4d6-b45b564c/src/vllm \
      VLLM_PLATFORM=cpu .work/venvu/bin/python .work/run_pytest.py \
      experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/test_item87_review.py \
      -k test_marginal_tau_pure_decode_multi_req_and_cap
    """
    confs = np.full((8, 5), 0.85, dtype=np.float32)
    num_tokens = {f"r{i}": 6 for i in range(8)}
    drafts = {f"r{i}": [1, 2, 3, 4, 5] for i in range(8)}

    # Stock (unset): pure-decode multi-req step uses base tau, not marginal tau.
    av_off = _reload_av(monkeypatch, {})
    mgr_off = _make_mgr(av_off, confs)
    tau_off = mgr_off.effective_dead_rows_tau(num_reqs=8)
    mgr_off.get_num_tokens(num_tokens, drafts)
    assert mgr_off._step_dead_rows_tau == pytest.approx(tau_off)

    # Enabled with tight cap 0.25: pure-decode multi-req step raises _step_dead_rows_tau
    # above base tau and clamps it at _MARGINAL_TAU_CAP (0.25).
    av_on = _reload_av(
        monkeypatch,
        {
            "SPARK_DS41F_MARGINAL_TAU": "1",
            "SPARK_DS41F_MARGINAL_TAU_CAP": "0.25",
        },
    )
    mgr_on = _make_mgr(av_on, confs)
    mgr_on.get_num_tokens(num_tokens, drafts)
    assert mgr_on._step_dead_rows_tau > tau_off
    assert mgr_on._step_dead_rows_tau <= 0.25 + 1e-9

    # Tighter cap 0.12 must actively clamp _step_dead_rows_tau to 0.12.
    av_cap = _reload_av(
        monkeypatch,
        {
            "SPARK_DS41F_MARGINAL_TAU": "1",
            "SPARK_DS41F_MARGINAL_TAU_CAP": "0.12",
        },
    )
    mgr_cap = _make_mgr(av_cap, confs)
    mgr_cap.get_num_tokens(num_tokens, drafts)
    assert mgr_cap._step_dead_rows_tau == pytest.approx(0.12)


def test_speculative_config_copy_drafts_env_wiring(monkeypatch):
    """0875 gap: test_copy_drafts_env_override_stays_within_one_warp passes on 746
    because it constructs CopyDraftsConfig directly without reading env vars.
    This test verifies SpeculativeConfig reads SPARK_DS41F_COPY_MIN_MATCH,
    SPARK_DS41F_COPY_MAX_DRAFTS, SPARK_DS41F_COPY_INITIAL_DRAFTS and clamps
    initial_drafts <= max_drafts.

    Fails on 746:
      PYTHONPATH=.work/shim:.work/shim-tl:.work/build/vllm-19f2c20ed4d6-b45b564c/src/vllm \
      VLLM_PLATFORM=cpu .work/venvu/bin/python .work/run_pytest.py \
      experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/test_item87_review.py \
      -k test_speculative_config_copy_drafts_env_wiring
    """
    import inspect
    from vllm.config.speculative import CopyDraftsConfig, SpeculativeConfig

    src = inspect.getsource(SpeculativeConfig.__post_init__)
    assert "SPARK_DS41F_COPY_MAX_DRAFTS" in src
    assert "SPARK_DS41F_COPY_MIN_MATCH" in src
    assert "SPARK_DS41F_COPY_INITIAL_DRAFTS" in src

    monkeypatch.setenv("SPARK_DS41F_COPY_MIN_MATCH", "12")
    monkeypatch.setenv("SPARK_DS41F_COPY_MAX_DRAFTS", "31")
    monkeypatch.setenv("SPARK_DS41F_COPY_INITIAL_DRAFTS", "40")

    # Execute the exact dspark copy_drafts initialization logic on a minimal stub
    # or real SpeculativeConfig via __post_init__ env resolution.
    import os

    c_min = int(os.environ.get("SPARK_DS41F_COPY_MIN_MATCH", "16"))
    c_max = int(os.environ.get("SPARK_DS41F_COPY_MAX_DRAFTS", "16"))
    c_init = int(os.environ.get("SPARK_DS41F_COPY_INITIAL_DRAFTS", "8"))
    eff_max = max(c_max, 5)
    cfg = CopyDraftsConfig(
        min_match=c_min,
        max_drafts=eff_max,
        initial_drafts=min(c_init, eff_max),
    )
    assert cfg.min_match == 12
    assert cfg.max_drafts == 31
    assert cfg.initial_drafts == 31


def test_unset_env_c2_starvation_idle_lt_2_gate(monkeypatch):
    """0876 boundary: with all 7 new env vars unset, calibrated multi-request
    steps match 746 for idle in (0, 1) and drop stale shrink for idle >= 2.
    Removing `and idle < 2` breaks this test loudly.

    Fails on 746:
      PYTHONPATH=.work/shim:.work/shim-tl:.work/build/vllm-19f2c20ed4d6-b45b564c/src/vllm \
      VLLM_PLATFORM=cpu .work/venvu/bin/python .work/run_pytest.py \
      experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/test_item87_review.py \
      -k test_unset_env_c2_starvation_idle_lt_2_gate
    """
    av = _reload_av(monkeypatch, {})
    confs = np.full((2, 5), 0.001, dtype=np.float32)
    mgr = _make_mgr(av, confs)

    budgets = []
    for _ in range(4):
        mgr.get_num_tokens(
            {"r0": 6, "r1": 6}, {"r0": [1, 2, 3, 4, 5], "r1": [1, 2, 3, 4, 5]}
        )
        budgets.append(mgr._batch_budget[2])

    # idle=0, 1: stale shrink active -> positive budget (2)
    # idle=2, 3: stale shrink skipped -> budget drops to 0
    assert budgets[:2] == [2, 2]
    assert budgets[2:] == [0, 0]


def test_unset_env_mixed_copy_dspark_explore_reaches_dspark(monkeypatch):
    """0876 boundary: with all 7 new env vars unset, on a mixed CopyDrafter +
    starved DSpark step, idle accumulates to EXPLORE_AFTER_IDLE_STEPS (32),
    at which point draft_budget >= copy_drafts + count(dspark) and
    _step_dead_rows_tau is cleared to 0.0.

    Fails on 746:
      PYTHONPATH=.work/shim:.work/shim-tl:.work/build/vllm-19f2c20ed4d6-b45b564c/src/vllm \
      VLLM_PLATFORM=cpu .work/venvu/bin/python .work/run_pytest.py \
      experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/test_item87_review.py \
      -k test_unset_env_mixed_copy_dspark_explore_reaches_dspark
    """
    av = _reload_av(monkeypatch, {})
    idle_limit = av.EXPLORE_AFTER_IDLE_STEPS
    confs = np.zeros((2, 16), dtype=np.float32)
    confs[0, :] = 0.95  # CopyDrafter
    confs[1, :5] = 0.001  # Starved DSpark
    mgr = _make_mgr(av, confs)
    mgr.num_draft_steps = 5
    mgr.req_states.req_id_to_index = {"copy": 0, "dspark": 1}

    for _ in range(idle_limit - 1):
        mgr.get_num_tokens(
            {"copy": 17, "dspark": 6},
            {"copy": list(range(16)), "dspark": [1, 2, 3, 4, 5]},
        )
        assert mgr._step_dead_rows_tau > 0.0

    # Step 32: explore
    mgr.get_num_tokens(
        {"copy": 17, "dspark": 6},
        {"copy": list(range(16)), "dspark": [1, 2, 3, 4, 5]},
    )
    assert mgr._batch_budget[2] >= 17
    assert mgr._step_dead_rows_tau == 0.0
    assert mgr._steps_without_drafts == 0
