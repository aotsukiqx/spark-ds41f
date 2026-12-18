# SPDX-License-Identifier: Apache-2.0
"""Covariate samplers for P1b step 3: production /metrics counters, host
/proc/meminfo MemAvailable and /proc/pressure/memory PSI.

All read-only. The /metrics scrape goes to the production listener the same
way the step-2 health check did (inside the side container: the Docker bridge
gateway 172.17.0.1:8000; from the host monitor: localhost:8000).
"""

import subprocess
import time

METRIC_KEYS = (
    "vllm:num_requests_running",
    "vllm:num_requests_waiting",
    "vllm:iteration_tokens_total_count",
    "vllm:prompt_tokens_total",
    "vllm:generation_tokens_total",
)


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def scrape_metrics(url: str) -> dict:
    """One /metrics scrape; returns the parsed vllm counters we track.

    Counter values are cumulative since engine start; hypotheses use first
    differences across a call's bracketing scrapes, not the sample instants.
    """
    cp = subprocess.run(["curl", "-s", "-m", "5", url], capture_output=True, text=True)
    out = {"ts_utc": now_utc(), "returncode": cp.returncode}
    if cp.returncode != 0:
        out["error"] = cp.stderr.strip()[:200]
        return out
    found = {}
    for line in cp.stdout.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        key = line.split(" ", 1)[0]
        base = key.split("{", 1)[0]
        if base in METRIC_KEYS:
            try:
                found[base] = float(line.rsplit(" ", 1)[1])
            except ValueError:
                pass
    out.update(found)
    out["missing_keys"] = [k for k in METRIC_KEYS if k not in found]
    return out


def read_meminfo() -> dict:
    out = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    out["mem_available_kb"] = int(line.split()[1])
                elif line.startswith("MemTotal:"):
                    out["mem_total_kb"] = int(line.split()[1])
    except OSError as e:
        out["error"] = str(e)
    return out


def read_psi() -> dict:
    """PSI memory pressures; None entries when the host has no PSI."""
    out = {}
    try:
        with open("/proc/pressure/memory") as f:
            for line in f:
                parts = line.split()
                name = parts[0]
                kv = dict(p.split("=", 1) for p in parts[1:])
                out[f"psi_{name}_avg10"] = float(kv.get("avg10", "nan"))
                out[f"psi_{name}_avg60"] = float(kv.get("avg60", "nan"))
                out[f"psi_{name}_avg300"] = float(kv.get("avg300", "nan"))
                out[f"psi_{name}_total"] = float(kv.get("total", "nan"))
    except OSError as e:
        out["error"] = str(e)
    return out


def sample_cov(url: str) -> dict:
    """Metrics + meminfo + PSI in one sample (metrics scrape dominates cost)."""
    out = {"ts_utc": now_utc()}
    out.update(scrape_metrics(url))
    out.update(read_meminfo())
    out.update(read_psi())
    return out


def metrics_delta(pre: dict, post: dict) -> dict:
    """First differences of the counters across one call's bracketing samples."""
    delta = {}
    for k in METRIC_KEYS:
        if k in pre and k in post:
            delta[f"delta_{k.split(':')[1]}"] = post[k] - pre[k]
    if "num_requests_running" in pre:
        delta["running_max"] = max(
            pre.get("num_requests_running", 0.0), post.get("num_requests_running", 0.0)
        )
    if "num_requests_waiting" in pre:
        delta["waiting_max"] = max(
            pre.get("num_requests_waiting", 0.0), post.get("num_requests_waiting", 0.0)
        )
    return delta
