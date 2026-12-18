# SPDX-License-Identifier: Apache-2.0
"""P1b step-3 analyzer: turns the arm JSONs into the five-hypothesis table.

Run on the Mac after fetching results/:
    python3 analyze_step3.py --results experiments/2026-12-18-p1b-step3/results

Reads:
  step2_interleave.json            (repo, step-2 record — recomputed here)
  arm1_interleave_cov.json         (H1/H5/H3 fresh interleaved reference)
  arm2_baseline.json arm2_candidate.json  (H2 time clustering)
  arm1_diag_skip_gemm.json arm1_diag_skip_epilogue.json  (H4 placement)
  arm7_segments.json               (H4 baseline segments)
  arm8_census.json                 (H4 launch counts)

Writes analysis_summary.json next to the inputs and prints the table.
Every conclusion is one of 是 / 不是 / 没量出来 with its numbers.
"""

import argparse
import json
import os

SLOW_US = 15200.0


def med(xs):
    s = sorted(xs)
    n = len(s)
    return float(s[n // 2]) if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def boot_ci_med(xs, iters=10000, seed=20261218):
    import random

    rng = random.Random(seed)
    n = len(xs)
    if n == 0:
        return None, None
    meds = []
    for _ in range(iters):
        meds.append(med([xs[rng.randrange(n)] for _ in range(n)]))
    meds.sort()
    return meds[int(0.025 * iters)], meds[int(0.975 * iters) - 1]


def boot_ci_med_diff(xs, ys, iters=10000, seed=20261218):
    import random

    rng = random.Random(seed)
    nx, ny = len(xs), len(ys)
    ds = []
    for _ in range(iters):
        mx = med([xs[rng.randrange(nx)] for _ in range(nx)])
        my = med([ys[rng.randrange(ny)] for _ in range(ny)])
        ds.append(mx - my)
    ds.sort()
    return ds[int(0.025 * iters)], ds[int(0.975 * iters) - 1]


def load(path):
    with open(path) as f:
        return json.load(f)


def tok_delta(d):
    return d.get("delta_iteration_tokens_total_count", 0.0) or 0.0


def prod_active(pair):
    """Production served steps during this pair's bracket (H1 classifier)."""
    dp = pair.get("delta_pair", {})
    tok = tok_delta(dp)
    running = dp.get("running_max", 0.0) or 0.0
    waiting = dp.get("waiting_max", 0.0) or 0.0
    return tok > 0 or running > 0 or waiting > 0


def slow_rate(calls):
    return sum(1 for c in calls if c["slow"]) / len(calls) if calls else float("nan")


def runs_test(slow_seq):
    """Wald–Wolfowitz runs test on a boolean sequence."""
    n = len(slow_seq)
    n1 = sum(slow_seq)
    n2 = n - n1
    if n1 == 0 or n2 == 0:
        return {"runs": None, "note": "degenerate (single class)"}
    runs = 1 + sum(1 for i in range(1, n) if slow_seq[i] != slow_seq[i - 1])
    mu = 2.0 * n1 * n2 / n + 1.0
    var = 2.0 * n1 * n2 * (2.0 * n1 * n2 - n) / (n * n * (n - 1.0))
    z = (runs - mu) / (var ** 0.5) if var > 0 else 0.0
    return {
        "runs": runs,
        "expected_runs": mu,
        "z": z,
        "n_slow": n1,
        "n_fast": n2,
        "note": "z << 0 means slow events cluster in time more than chance",
    }


def lag1(seq):
    n1 = sum(1 for i in range(1, len(seq)) if seq[i] and seq[i - 1])
    prev_slow = sum(1 for i in range(1, len(seq)) if seq[i - 1])
    base = sum(seq) / len(seq) if seq else float("nan")
    cond = n1 / prev_slow if prev_slow else float("nan")
    return {"p_slow_given_prev_slow": cond, "base_slow_rate": base}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="experiments/2026-12-18-p1b-step3/results")
    args = ap.parse_args()
    R = args.results
    out = {}

    def p(name):
        return os.path.join(R, name)

    def have(name):
        return os.path.exists(p(name))

    # ---------- step-2 recomputation (sanity vs coordinator's table) ----------
    step2_json = os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "..", "..", "2026-12-18-p1b-step2",
                     "results", "step2_interleave.json")
    )
    s2 = load(step2_json)
    pairs2 = s2["combined"]["pairs"]
    a2 = [q["a_us"] for q in pairs2]
    b2 = [q["b_us"] for q in pairs2]
    diffs2 = [q["diff_us"] for q in pairs2]
    fwd2 = [q for q in pairs2 if q["order"] == "AB"]
    rev2 = [q for q in pairs2 if q["order"] == "BA"]
    out["step2_recompute"] = {
        "n": len(pairs2),
        "baseline_med": med(a2),
        "candidate_med": med(b2),
        "diff_med": med(diffs2),
        "diff_ci": boot_ci_med(diffs2),
        "baseline_slow": sum(1 for v in a2 if v >= SLOW_US),
        "candidate_slow": sum(1 for v in b2 if v >= SLOW_US),
        "fwd_A_med": med([q["a_us"] for q in fwd2]),
        "rev_A_med": med([q["a_us"] for q in rev2]),
        "fwd_B_med": med([q["b_us"] for q in fwd2]),
        "rev_B_med": med([q["b_us"] for q in rev2]),
        "both_slow_pairs_gt15350": sum(
            1 for q in pairs2 if q["a_us"] > 15350 and q["b_us"] > 15350
        ),
        "second_minus_first_med": med(
            [
                (q["b_us"] - q["a_us"]) if q["first_call"] == "A_baseline"
                else (q["a_us"] - q["b_us"])
                for q in pairs2
            ]
        ),
    }

    # ---------- H3 on step-2 data: baseline call vs previous call identity ----
    # Call sequence across the whole run: ABAB... then BABA...
    calls2 = []
    for q in pairs2:
        if q["order"] == "AB":
            calls2.append(("A", q["a_us"]))
            calls2.append(("B", q["b_us"]))
        else:
            calls2.append(("B", q["b_us"]))
            calls2.append(("A", q["a_us"]))
    a_after_b = [v for i, (s, v) in enumerate(calls2) if s == "A" and i > 0 and calls2[i - 1][0] == "B"]
    a_after_a = [v for i, (s, v) in enumerate(calls2) if s == "A" and i > 0 and calls2[i - 1][0] == "A"]
    # a_after_a only exists at forward-group boundaries? ABAB gives A always after B
    # except pair 0 of the reverse group: ...AB | BA... -> first call B of reverse
    # follows A; A of reverse pair k>0 follows B. So a_after_a is empty by
    # construction; record that.
    out["h3_step2"] = {
        "a_after_b": {"n": len(a_after_b), "med": med(a_after_b),
                      "slow": sum(1 for v in a_after_b if v >= SLOW_US)},
        "a_after_a": {"n": len(a_after_a), "med": med(a_after_a) if a_after_a else None},
        "note": "in the interleaved design every A except run start follows a B; residue test needs the forward/reverse group split instead",
        "fwd_A_med": med([q["a_us"] for q in fwd2]),
        "rev_A_med": med([q["a_us"] for q in rev2]),
        "rev_minus_fwd_A_med": med([q["a_us"] for q in rev2]) - med([q["a_us"] for q in fwd2]),
    }

    # ---------- arm1 ----------
    if have("step3_arm1_interleave_cov.json"):
        r1 = load(p("step3_arm1_interleave_cov.json"))
        pairs1 = r1["forward_AB"]["pairs"] + r1["reverse_BA"]["pairs"]
        act = [q for q in pairs1 if prod_active(q)]
        inact = [q for q in pairs1 if not prod_active(q)]
        toks = [tok_delta(q["delta_pair"]) for q in pairs1]
        n_prod_steps = sum(1 for q in pairs1 if tok_delta(q["delta_pair"]) > 0)
        slow_act = [q["b_us"] for q in act] + [q["a_us"] for q in act]
        slow_inact = [q["b_us"] for q in inact] + [q["a_us"] for q in inact]
        d1 = [q["diff_us"] for q in pairs1]
        # H3 grouping on fresh run: A after B vs A in forward group
        fwd1 = r1["forward_AB"]["pairs"]
        rev1 = r1["reverse_BA"]["pairs"]
        out["arm1"] = {
            "n_pairs": len(pairs1),
            "baseline_med": med([q["a_us"] for q in pairs1]),
            "candidate_med": med([q["b_us"] for q in pairs1]),
            "diff_med": med(d1),
            "diff_ci": boot_ci_med(d1),
            "prod_pairs_active": len(act),
            "prod_steps_total_delta_tokens": sum(toks),
            "active_side_med": med(slow_act) if act else None,
            "inactive_side_med": med(slow_inact) if inact else None,
            "active_slow_frac": slow_rate(
                [{"slow": v >= SLOW_US} for v in slow_act]
            ) if act else None,
            "inactive_slow_frac": slow_rate(
                [{"slow": v >= SLOW_US} for v in slow_inact]
            ) if inact else None,
            "fwd_A_med": med([q["a_us"] for q in fwd1]),
            "rev_A_med": med([q["a_us"] for q in rev1]),
            "mem_deltas_slow": [
                (q["cov_post"].get("mem_available_kb", 0) - q["cov_pre"].get("mem_available_kb", 0))
                for q in pairs1 if q["a_us"] >= SLOW_US
            ],
            "psi_avg10_gt0_samples": sum(
                1 for q in pairs1
                for c in (q["cov_pre"], q["cov_mid"], q["cov_post"])
                if (c.get("psi_some_avg10") or 0) > 0 or (c.get("psi_full_avg10") or 0) > 0
            ),
            "mem_available_min_kb": min(
                c.get("mem_available_kb", 1 << 60)
                for q in pairs1 for c in (q["cov_pre"], q["cov_mid"], q["cov_post"])
            ),
        }

    # ---------- H2: single-arm clustering ----------
    for side in ("baseline", "candidate"):
        fn = f"step3_arm2_{side}.json"
        if not have(fn):
            continue
        r = load(p(fn))
        seq = [c["slow"] for c in r["calls"]]
        us = [c["us"] for c in r["calls"]]
        walls = [c["wall"] for c in r["calls"]]
        gaps = [walls[i] - walls[i - 1] for i in range(1, len(walls))]
        key = "vllm:iteration_tokens_total_count"
        dtok = [
            c["cov_post"].get(key, 0.0) - c["cov_pre"].get(key, 0.0)
            for c in r["calls"]
        ]
        out[f"h2_{side}"] = {
            "n": len(seq),
            "med_us": med(us),
            "p10_us": sorted(us)[len(us) // 10],
            "p90_us": sorted(us)[len(us) - len(us) // 10 - 1],
            "min_us": min(us),
            "max_us": max(us),
            "slow_rate": sum(seq) / len(seq),
            "runs_test": runs_test(seq),
            "lag1": lag1(seq),
            "wall_span_s": walls[-1] - walls[0],
            "gap_med_s": med(gaps),
            "prod_steps_during": sum(1 for d in dtok if d > 0),
            # slow positions in call index (for time-clustering eyeball)
            "slow_positions": [i for i, s in enumerate(seq) if s],
        }

    # ---------- H4: diag arms ----------
    for diag in ("skip_gemm", "skip_epilogue"):
        fn = f"step3_arm1_diag_{diag}.json"
        if not have(fn):
            continue
        r = load(p(fn))
        pairs = r["forward_AB"]["pairs"] + r["reverse_BA"]["pairs"]
        bvals = [q["b_us"] for q in pairs]
        avals = [q["a_us"] for q in pairs]
        out[f"h4_{diag}"] = {
            "n_pairs": len(pairs),
            "candidate_med": med(bvals),
            "candidate_min": min(bvals),
            "candidate_max": max(bvals),
            "candidate_slow": sum(1 for v in bvals if v >= SLOW_US),
            "baseline_med_same_run": med(avals),
            "candidate_minus_baseline_med": med(bvals) - med(avals),
        }

    if have("step3_arm7_segments.json"):
        r7 = load(p("step3_arm7_segments.json"))
        pairs7 = r7["forward_AB"]["pairs"] + r7["reverse_BA"]["pairs"]
        down = [q["down_us"] for q in pairs7]
        fold = [q["fold_us"] for q in pairs7]
        av = [q["a_us"] for q in pairs7]
        bv = [q["b_us"] for q in pairs7]
        out["h4_segments"] = {
            "n_pairs": len(pairs7),
            "down_med": med(down),
            "fold_med": med(fold),
            "A_med": med(av),
            "B_med": med(bv),
            "B_minus_A_med": med(bv) - med(av),
            "down_slow_frac": sum(1 for v in down if v >= SLOW_US) / len(down),
            "fold_slow_frac": sum(1 for v in fold if v >= SLOW_US * 0.5) / len(fold),
        }

    if have("step3_arm8_census.json"):
        r8 = load(p("step3_arm8_census.json"))
        out["h4_census"] = {
            "baseline_launches_per_call": r8["baseline"]["total_launches_per_call"],
            "candidate_launches_per_call": r8["candidate"]["total_launches_per_call"],
            "baseline_top10": r8["baseline"]["rows_per_call"][:10],
            "candidate_top10": r8["candidate"]["rows_per_call"][:10],
        }
    for tag in ("baseline_gc_off", "candidate_gc_off", "baseline_gc_log", "baseline_gc_on"):
        fn = f"step3_arm9_{tag}.json"
        if not have(fn):
            continue
        r = load(p(fn))
        seq = [c["slow"] for c in r["calls"]]
        us = [c["us"] for c in r["calls"]]
        out[f"h2_arm9_{tag}"] = {
            "side": r["side"],
            "gc_mode": r["gc_mode"],
            "n": len(seq),
            "med_us": med(us),
            "min_us": min(us),
            "max_us": max(us),
            "slow_rate": sum(seq) / len(seq),
            **r.get("gc_summary", {}),
        }

    with open(os.path.join(R, "analysis_summary.json"), "w") as f:
        json.dump(out, f, indent=2, sort_keys=True)
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
