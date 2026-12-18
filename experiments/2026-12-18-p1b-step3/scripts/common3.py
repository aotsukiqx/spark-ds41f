# SPDX-License-Identifier: Apache-2.0
"""Shared setup/timing/gating for P1b step-3 drivers.

build_problem() is copied verbatim from step-2 interleave_ab.py so the
problem construction (routing, weights, layouts, compiled kernels, candidate
config) is byte-identical. The step-3 changes live in the drivers:

  - per-call production /metrics + PSI covariate brackets (covariates.py)
  - arm-level protocol functions with wall-clock per call
  - a torch.profiler per-launch arm (arm8)

Outputs go to P1B_OUT (default /work/out) via write_json.
"""

import argparse
import os
import sys
import time

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
STEP1_SCRIPTS = os.path.normpath(
    os.path.join(HERE, "..", "..", "2026-12-18-p1b-step1", "scripts")
)
if STEP1_SCRIPTS not in sys.path:
    sys.path.insert(0, STEP1_SCRIPTS)

from common import write_json  # noqa: E402
from covariates import now_utc, sample_cov  # noqa: E402
# NOTE: interleave_base is the step-3 copy of the step-2 problem builder; it
# is the one that takes build_problem(diag=...) — do not import interleave_ab
# here (the step-2 original ignores diag and is committed as evidence).
from interleave_base import (  # noqa: E402
    TARGET_SHA,
    build_problem,
    make_gate,
    curl_health,
    nvidia_smi_sample,
)

__all__ = [
    "TARGET_SHA",
    "build_problem",
    "make_gate",
    "curl_health",
    "nvidia_smi_sample",
    "write_json",
    "now_utc",
    "sample_cov",
    "timed_call",
    "add_common_args",
    "start_guard",
]


def timed_call(fn, ev0, ev1):
    """One timed call: bracket events + sync, plus a wall-clock stamp.

    CUDA-event time is the measurement (µs); wall clock records when the
    call happened for the H2 time-clustering analysis. The wall stamp is
    taken after the closing sync, so it can lag the event window by the
    sync wait; the covariate bracket is what ties counters to the window.
    """
    ev0.record()
    fn()
    ev1.record()
    torch.cuda.synchronize()
    return float(ev0.elapsed_time(ev1) * 1000.0), time.time()


def add_common_args(ap: argparse.ArgumentParser) -> argparse.ArgumentParser:
    ap.add_argument("--pairs", type=int, default=30)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--health-url",
        default=os.environ.get("P1B_HEALTH_URL", "http://172.17.0.1:8000/health"),
    )
    ap.add_argument(
        "--metrics-url",
        default=os.environ.get("P1B_METRICS_URL", "http://172.17.0.1:8000/metrics"),
    )
    return ap


def start_guard(url=None):
    """One health check; raises when production is unreachable."""
    h = curl_health(url or os.environ.get("P1B_HEALTH_URL", "http://172.17.0.1:8000/health"))
    if h["returncode"] != 0 or h["http_code"] != "200":
        raise RuntimeError(f"health check failed at start: {h}")
    return h
