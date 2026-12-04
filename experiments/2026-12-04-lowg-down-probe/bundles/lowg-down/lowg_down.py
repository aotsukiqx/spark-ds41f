#!/usr/bin/env python3
"""The routed experts' down GEMM at low G: cold, and after gate/up.

The routed experts' grouped GEMM streams every live expert's weights once a layer.
At G >= 96 it is within 4-9 % of GB10's measured read rate; at G = 6-36 the down
GEMM reads far below it (75-163 GB/s, the review of spark-ds41f#1354). This bundle
asks whether the state gate/up leaves behind changes the down GEMM's time, at G in
{6, 12, 24, 36, 48, 96} for 16 rows a group (lockstep's layout) and for 2 rows a
group, on the serving plan (TP4 rank shapes, hidden 5,120, 576 expert columns, coded
scales), on cold weights:

- (a) down alone on cold weights: the review's quantity;
- (b) gate/up, the routed SwiGLU, then the stock down.

Each arm runs with the next window's fill off and on. On: a cold 12 MB buffer
(``VLLM_DS41_L2_PREFETCH_NEXT_MB`` of the production recipe) is filled by the
image's own L2 prefetch kernel and plan table (``glm5next/nvidia/l2_prefetch``:
one 64 KiB ``cp.async.bulk.prefetch.L2`` with an evict_last policy a chunk,
``VLLM_L2_PREFETCH_GRID`` issuing CTAs) on a side stream while the chain runs.
Off: nothing is filled. Every chain ends with a plain read of that buffer, whose
time says whether the window's lines survived the chain. No kernel is written.

Per call, a graph of CALLS launches on as many disjoint pools of G experts as
the 384 experts allow, the L2 flushed (two 64 MiB writes) before every replay,
seven replays a graph. One JSON line a point holds every arm's per-launch time:
the graph's replay time a launch, and spans timed by events recorded inside the
graph (gate/up with SwiGLU, down, the closing read).

A breaker stands on every SwiGLU-to-down edge: one small torch kernel on the
stream, launched without the programmatic-dependent-launch attribute, reading
the first bytes of the SwiGLU's output (down's input) into a scratch word. It
makes the edge a full dependency, so (b)'s down no longer reads as the time it
is exposed behind the SwiGLU's epilogue. Arm (a)'s graphs carry the same breaker
before the down (R too), so both arms' down follows it alike. Every difference
of two graphs cancels it but the cold read, R, which holds one breaker launch a
call. The side stream's fill is untouched.

The timing is probed once. When an event does not record inside a captured graph
(an ``AcceleratorError`` on the first window's stack), every reading is the
difference of two graphs' replay times that differ in one kernel, and the
``setup`` line says ``"timing": "replay"`` with the reason. Both give the same
keys. By events each span opens after the breaker; by subtraction the breaker
cancels as above.

judge.py reads two runs of output.txt and applies the record's criteria.
"""
import argparse
import json
import statistics
import sys

import torch

from vllm.config import VllmConfig, set_current_vllm_config
from vllm.models.deepseek_v4_1.tilelang.linear import cast_mxfp8
from vllm.models.deepseek_v4_1.tilelang.moe import (
    MoeExpertsV41Plan,
    _present,
    carve,
    workspace_bytes,
)

E, TOPK, HIDDEN, INTER = 384, 6, 5120, 576
FC2_BYTES = 5120 * 576 // 2 + 5120 * 576 // 64 + 5120  # E2M1, 4-bit scale codes, row bases
NEXT_BYTES = 12_000_000  # VLLM_DS41_L2_PREFETCH_NEXT_MB of the production recipe
REPEATS = 7
SERIES = (16, 2)
GROUPS = (6, 12, 24, 36, 48, 96)
BREAK_BYTES = 16  # what the breaker reads of the SwiGLU's output
# Per arm: the event slots a call records, and the spans read from them. The
# breaker stands outside every span: the span after it opens past it.
SPANS = {
    "R": ([("read", 1, 2)], 3),
    "A": ([("down", 1, 2), ("read", 2, 3)], 4),
    "B": ([("gu", 0, 1), ("down", 2, 3), ("read", 3, 4)], 5),
    "B0": ([("gu", 0, 1), ("read", 2, 3)], 4),
    "B1": ([("gu", 0, 1), ("down", 2, 3)], 4),
}
ARMS = ("R", "A", "B", "B0")
# By subtraction only: (b)'s chain without the closing read. B less B1 is the
# read's time after (b).
REPLAY_ONLY = ("B1",)
DEVICE = "cuda"


def experts(n, k, seed):
    gen = torch.Generator(device=DEVICE).manual_seed(seed)
    packed = torch.randint(0, 256, (E, n, k // 2), generator=gen, device=DEVICE, dtype=torch.uint8)
    exps = torch.randint(118, 122, (E, n, k // 32), generator=gen, device=DEVICE).to(torch.uint8)
    return packed, exps


def routes(pool, rows):
    """rows x TOPK distinct experts per row whose union is exactly ``pool``."""
    n = len(pool)
    assert TOPK <= n <= rows * TOPK
    picks = [[] for _ in range(rows)]
    for i, e in enumerate(pool):  # every expert of the pool reaches some row
        picks[i % rows].append(e)
    j = 0
    for row in picks:
        while len(row) < TOPK:
            e = pool[j % n]
            j += 1
            if e not in row:
                row.append(e)
    return torch.tensor(picks, dtype=torch.int64, device=DEVICE)


def pools(n, count, seed):
    """``count`` pools of n experts, consecutive pools disjoint."""
    gen = torch.Generator().manual_seed(seed)
    out, perm = [], []
    while len(out) < count:
        if len(perm) < n:
            perm = torch.randperm(E, generator=gen).tolist()
        out.append(perm[:n])
        perm = perm[n:]
    return out


def n_calls(n):
    """24 calls when 24 disjoint pools exist; else whole rounds of the E // n pools."""
    per_round = E // n
    return 24 if per_round >= 24 else per_round * max(1, 24 // per_round)


def prefetcher():
    """The image's L2 prefetch kernel and plan table, as serving uses them.

    The kernel is declared as the owner declares it (``kernel_calls``), then
    compiled; ``VLLM_L2_PREFETCH_KERNELS=tilelang`` makes ``_get_launcher`` raise
    when it does not compile, instead of serving on without the prefetch.
    """
    from vllm.models.deepseek_v4_1 import l2_prefetch as owner
    from vllm.models.deepseek_v4_1.tilelang import prepare
    from vllm.models.glm5next.nvidia import l2_prefetch as pf

    declared = True
    try:
        prepare.declare(lambda: owner.kernel_calls())
    except Exception as exc:  # noqa: BLE001 - the launcher compiles the call regardless
        declared = f"{type(exc).__name__}: {exc}"[:300]
    pf._get_launcher()
    return pf, declared


class Side:
    """One prefetch side stream: the fork, the launch and the join of
    ``L2Prefetcher.issue`` and ``join``, without their serving gates."""

    def __init__(self, launch):
        self.launch = launch
        self.stream = torch.cuda.Stream()

    def issue(self, plan):
        self.stream.wait_stream(torch.cuda.current_stream())
        self.launch(plan.segs, self.stream.cuda_stream)

    def join(self):
        torch.cuda.current_stream().wait_stream(self.stream)


class Timer:
    """Event marks inside one graph. ``read()`` sums each span over the graph's calls."""

    def __init__(self, enabled, spans, slots):
        self.enabled = enabled
        self.spans = spans
        self.slots = slots
        self.events = None

    def arm(self, calls):
        """One event a slot a call, created before the capture (a bare record makes it)."""
        self.events = (
            [[torch.cuda.Event(enable_timing=True) for _ in range(self.slots)] for _ in calls]
            if self.enabled
            else None
        )
        for call_events in self.events or []:
            for event in call_events:
                event.record()

    def hit(self, i, k):
        if self.enabled and self.events is not None:  # nothing to mark without events
            self.events[i][k].record()

    def read(self):
        if not self.enabled:
            return {}
        return {
            name: sum(self.events[i][a].elapsed_time(self.events[i][b]) for i in range(len(self.events)))
            for name, a, b in self.spans
        }


def events_supported(flush):
    """Whether an event records inside a captured graph on this stack, and when
    not, the error that says so (the readings then come from the graph times)."""
    try:
        first, last = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        graph = torch.cuda.CUDAGraph()
        probe = torch.empty(4096, dtype=torch.float32, device=DEVICE)
        with torch.cuda.graph(graph):
            first.record()
            probe.zero_()
            last.record()
        flush.zero_()
        graph.replay()
        torch.cuda.synchronize()
        return first.elapsed_time(last) >= 0, None
    except Exception as exc:  # noqa: BLE001 - spans then come from the graph times
        error = f"{type(exc).__name__}: {exc}"[:300]
        print(json.dumps({"case": "note", "what": "events", "timing": "replay", "error": error}),
              flush=True)
        return False, error


def timed(calls, timer, flush):
    """Graph ``calls``; REPEATS replays, the L2 flushed before each. Per launch, the
    median and the minimum over the replays of the graph's time and of each span."""
    warm = torch.cuda.Stream()
    warm.wait_stream(torch.cuda.current_stream())
    with torch.cuda.stream(warm):
        for call in calls[:2]:
            call()
    torch.cuda.current_stream().wait_stream(warm)
    torch.cuda.synchronize()
    graph = torch.cuda.CUDAGraph()
    timer.arm(calls)
    with torch.cuda.graph(graph):
        for call in calls:
            call()
    rows = []
    for _ in range(REPEATS):
        flush.zero_()
        flush.zero_()
        start, end = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        start.record()
        graph.replay()
        end.record()
        torch.cuda.synchronize()
        rows.append({"replay": start.elapsed_time(end) * 1e3, **timer.read()})
    out = {}
    for key in rows[0]:
        out[f"{key}_us"] = round(statistics.median(r[key] for r in rows) / len(calls), 2)
        out[f"{key}_min_us"] = round(min(r[key] for r in rows) / len(calls), 2)
    return out


def breaker(hq, dep):
    """The SwiGLU-to-down edge made a full dependency: one small torch kernel on the
    stream with no programmatic launch attribute, summing the first ``BREAK_BYTES``
    bytes of the SwiGLU's output (down's input) into ``dep``. It reads what the
    SwiGLU wrote, so it waits for the SwiGLU; down, launched behind it, waits for
    it. It writes nothing a kernel reads, and eager torch launches it as it is
    (the closing read's op, which the first window captured)."""
    torch.sum(hq.view(torch.uint8).view(-1)[:BREAK_BYTES], dim=0, out=dep)


class Call:
    """One launch site: a pool's routes, its layout, the three kernels' closures, the
    next window's buffer and its prefetch plan."""

    __slots__ = ("pool", "gu", "mid", "brk", "down", "read", "y", "nplan", "order")


def make_point(plan, gate_up, down, pf, x, rows, n, seed):
    """The calls of one point: ``n_calls(n)`` pools of ``n`` experts at ``rows`` rows."""
    dispatch = plan._dispatch_for(rows, torch.int64)
    gate_up_kernel, swiglu_kernel, down_kernel = plan._kernels_for(rows)
    assert swiglu_kernel is not None, "a decode step's SwiGLU is its own launch"
    specs = plan.workspace_specs(rows, torch.int64)
    count = len(dispatch.workspace_specs(rows))
    tokens = cast_mxfp8(x[:rows].contiguous())
    xq, xw = tokens.values, tokens.scales.view(torch.uint32)
    device = torch.device(DEVICE)
    calls = []
    for i, pool in enumerate(pools(n, n_calls(n), seed)):
        ids = routes(pool, rows)
        weights = torch.full((rows, TOPK), 1.0 / TOPK, device=DEVICE)
        buffers = carve(torch.empty(workspace_bytes(specs), dtype=torch.uint8, device=DEVICE), specs)
        h, hq, h_sf, y = buffers[count:]
        layout = dispatch.dispatch(ids, weights, buffers[:count])
        order, tile_expert, lw = layout["order"], layout["tile_expert"], layout["layout_weights"]
        hw = h_sf.view(torch.uint32)
        c = Call()
        c.pool, c.y, c.order = pool, y, order
        c.gu = lambda a=(order, tile_expert, h): gate_up_kernel(
            xq, xw, *_present(gate_up), a[0], a[1], a[2])
        c.mid = lambda a=(h, hq, h_sf, order, lw, tile_expert): swiglu_kernel(*a)
        c.down = lambda a=(hq, hw, order, tile_expert, y): down_kernel(
            a[0], a[1], *_present(down), a[2], a[3], a[4])
        dep = torch.zeros((), dtype=torch.int64, device=DEVICE)
        c.brk = lambda a=(hq, dep): breaker(a[0], a[1])
        c.gu()
        c.mid()
        # The next window's stand-in: one cold 12 MB weight, filled whole.
        buf = torch.ones(NEXT_BYTES // 4, dtype=torch.float32, device=DEVICE)
        out = torch.empty((), dtype=torch.float32, device=DEVICE)
        c.read = lambda b=buf, o=out: torch.sum(b, dim=0, out=o)
        c.nplan = None
        if pf is not None:
            segment = pf.tensor_segment("next", buf)
            c.nplan, rest = pf.make_plan([segment], NEXT_BYTES, device)
            assert c.nplan is not None and not rest, "the stand-in is one segment inside the budget"
        calls.append(c)
    torch.cuda.synchronize()
    return calls


def one(i, c, arm, on, side, timer):
    """The call ``i`` of arm ``arm``'s graph: the kernels of one pool, the breaker
    before every down, the side stream's fill (``on``) and the event marks of
    ``SPANS[arm]``. In A and B the fill overlaps the GEMM and the chain joins it
    after; in B0 the chain joins it before the read; B1 is B without the closing
    read (subtraction only)."""
    hit = lambda k: timer.hit(i, k)

    def R():
        hit(0)
        c.brk()
        hit(1)
        c.read()
        hit(2)

    def A():
        if on:
            side.issue(c.nplan)
        hit(0)
        c.brk()
        hit(1)
        c.down()
        hit(2)
        if on:
            side.join()
        c.read()
        hit(3)

    def B():
        if on:
            side.issue(c.nplan)
        hit(0)
        c.gu()
        c.mid()
        hit(1)
        c.brk()
        hit(2)
        c.down()
        hit(3)
        if on:
            side.join()
        c.read()
        hit(4)

    def B0():
        if on:
            side.issue(c.nplan)
        hit(0)
        c.gu()
        c.mid()
        hit(1)
        c.brk()
        hit(2)
        if on:
            side.join()
        c.read()
        hit(3)

    def B1():
        if on:
            side.issue(c.nplan)
        hit(0)
        c.gu()
        c.mid()
        hit(1)
        c.brk()
        hit(2)
        c.down()
        hit(3)
        if on:
            side.join()

    return {"R": R, "A": A, "B": B, "B0": B0, "B1": B1}[arm]


def number(value):
    """A float for a JSON line; a NaN or an infinity as its name."""
    value = float(value)
    return value if value == value and abs(value) != float("inf") else str(value)


def compared(y, reference, c):
    """One chain's down output against the stock chain's: the largest absolute
    difference over the routes' rows (0.0 when their bits are equal), the first
    differing element there (None when none is), and the count of differing
    elements outside the routes' rows. The rows are compared as the 16-bit
    patterns they are: ``torch.equal`` on floats calls a NaN unequal to itself."""
    routes = torch.nonzero(c.order >= 0).flatten()
    a, b = y[routes], reference[routes]
    bits_a, bits_b = a.view(torch.int16), b.view(torch.int16)
    delta = (a.float() - b.float()).abs()
    # equal bits are no difference, whatever their floats do when subtracted
    largest = float(torch.where((bits_a == bits_b) & ~torch.isfinite(delta),
                                torch.zeros_like(delta), delta).max())
    unequal = bits_a != bits_b
    first = None
    if bool(unequal.any()):
        r, col = divmod(int(unequal.flatten().nonzero()[0]), y.shape[1])
        row = int(routes[r])
        first = {"row": row, "col": col, "route": int(c.order[row]),
                 "reference": number(b[r, col]), "arm": number(a[r, col]),
                 "reference_bits": hex(int(bits_b[r, col]) & 0xFFFF),
                 "arm_bits": hex(int(bits_a[r, col]) & 0xFFFF),
                 "differing": int(unequal.sum()), "rows": int(unequal.any(dim=1).sum())}
    whole = int((y.view(torch.int16) != reference.view(torch.int16)).sum())
    return largest, first, whole - int(unequal.sum())


def bits_check(calls, side, flush):
    """The down output of each chain against the stock chain's, call by call: the
    stock chain (gate/up, SwiGLU, down) is the reference; ``down`` alone runs on
    what the SwiGLU left, ``filled`` is the stock chain with the fill in flight.

    The gate is the routes' rows (``order >= 0``), bit for bit: the kernels store
    no other row (a tile's padding rows stay untouched, and an unused tile's CTAs
    return), and the layout is sized for a tile a route plus a partial one an
    expert, so most of ``y`` is memory no kernel wrote. Returns the calls whose
    routes' rows differ, and per call and chain the largest absolute difference
    (0.0 when equal) with, on a difference, its first differing element. A
    difference outside the routes' rows is reported and does not stop the run.
    """
    bad, outside, largest, differs = [], [], [], []
    for i, c in enumerate(calls):
        chains = [("down", lambda: c.down())]
        if side is not None:
            def filled():
                side.issue(c.nplan)
                c.gu()
                c.mid()
                c.down()
                side.join()
            chains.append(("filled", filled))
        line, flagged = {"call": i}, False
        for name, chain in chains:
            flush.zero_()
            c.gu()
            c.mid()
            c.down()
            torch.cuda.synchronize()
            reference = c.y.clone()
            flush.zero_()
            chain()
            torch.cuda.synchronize()
            value, first, other = compared(c.y, reference, c)
            line[name] = number(value)
            if first is not None or other:
                differs.append({"call": i, "chain": name, "max_abs_diff": number(value),
                                "first": first, "outside_routes": other})
            if other and i not in outside:
                outside.append(i)
            flagged = flagged or first is not None
        largest.append(line)
        if flagged:
            bad.append(i)
    return bad, {"max_abs_diff": largest, "non_route_differs_at": outside, "differs": differs}


def derived(res, n, events):
    """The readings a point is judged on, per launch: down's time in (a) and (b),
    gate/up with SwiGLU's time in (b), the closing read's rate. By the event spans,
    else by the difference of two graphs' replay times that differ in one kernel:
    A less R is (a)'s down, B less B0 (b)'s, B0 less R gate/up with the SwiGLU and
    B less B1 the read after (b); R is the breaker and the read, the breaker
    cancelling in every difference but that one. Both give the same keys."""
    r, a, b, b0 = res["R"], res["A"], res["B"], res["B0"]
    fc2_mb = n * FC2_BYTES / 1e6
    rate = lambda megabytes, us: round(megabytes / max(us, 0.01) * 1e3, 1)
    if events:
        down_a, down_b, gu_b = a["down_us"], b["down_us"], b["gu_us"]
        read_cold, read_b = r["read_us"], b["read_us"]
    else:
        less = lambda x, y: round(x["replay_us"] - y["replay_us"], 2)
        down_a, down_b, gu_b = less(a, r), less(b, b0), less(b0, r)
        read_cold, read_b = r["replay_us"], less(b, res["B1"])
    return {
        "method": "events" if events else "subtraction",
        "down_a_us": down_a,
        "down_b_us": down_b,
        "down_a_gbs": rate(fc2_mb, down_a),
        "down_b_gbs": rate(fc2_mb, down_b),
        "gu_b_us": gu_b,
        "read_cold_us": read_cold,
        "read_cold_gbs": rate(NEXT_BYTES / 1e6, read_cold),
        "read_b_us": read_b,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--series", default=",".join(map(str, SERIES)),
                        help="rows a group, comma-separated")
    parser.add_argument("--groups", default=",".join(map(str, GROUPS)),
                        help="live experts a point, comma-separated")
    parser.add_argument("--states", default="off,on")
    args = parser.parse_args()
    series = tuple(int(v) for v in args.series.split(",") if v)
    groups = tuple(int(v) for v in args.groups.split(",") if v)
    states = tuple(s for s in args.states.split(",") if s)
    status = 0

    torch.cuda.set_device(0)
    flush = torch.empty(64 << 20, dtype=torch.uint8, device=DEVICE)
    with set_current_vllm_config(VllmConfig()):
        plan = MoeExpertsV41Plan(E, TOPK, HIDDEN, INTER, swiglu_limit=10.0)
        plan.declare_kernels()
        w13, w13_sf = experts(2 * INTER, HIDDEN, 1)
        w2, w2_sf = experts(HIDDEN, INTER, 2)
        gate_up, down = plan.prepare_weights(w13.view(torch.int8), w13_sf, w2.view(torch.int8), w2_sf)
        del w13, w2
        torch.cuda.empty_cache()
        x = (torch.randn((96 * 16 // TOPK, HIDDEN), device=DEVICE) * 0.5).bfloat16()
        events, why = events_supported(flush)
        timing = "events" if events else "replay"
        try:
            pf, declared = prefetcher()
        except Exception as exc:  # noqa: BLE001 - (a) and (b) with the fill off still answer
            pf, declared, states, status = None, None, ("off",), 3
            print(json.dumps({"case": "error", "what": "prefetch",
                              "error": f"{type(exc).__name__}: {exc}"[:400]}), flush=True)
        side = Side(pf._compiled) if pf is not None else None
        properties = torch.cuda.get_device_properties(0)
        print(json.dumps({
            "case": "setup", "device": torch.cuda.get_device_name(0),
            "l2_bytes": getattr(properties, "L2_cache_size", None), "torch": torch.__version__,
            "events": events, "timing": timing, "timing_reason": why, "arms": "ab",
            "states": list(states),
            "prefetch": None if pf is None else {
                "kernels": pf._KERNELS, "grid": pf._GRID, "block": pf._BLOCK,
                "chunk": pf._CHUNK_BYTES, "declared": declared}}), flush=True)

        mismatches, points = 0, 0
        for rows_a_group in series:
            for n in groups:
                rows = n * rows_a_group // TOPK
                assert rows * TOPK == n * rows_a_group, "a point's routes fill its tiles"
                calls = make_point(plan, gate_up, down, pf, x, rows, n, 1000 * rows + n)
                bad, report = bits_check(calls, side, flush)
                mismatches += len(bad)
                print(json.dumps({"case": "bits", "series": rows_a_group, "experts": n,
                                  "differs_at": bad, **report}), flush=True)
                line = {"case": "point", "series": rows_a_group, "rows": rows, "experts": n,
                        "calls": len(calls), "fc2_mb": round(n * FC2_BYTES / 1e6, 2),
                        "timing": timing}
                for state in states:
                    res = {}
                    for arm in ARMS + (() if events else REPLAY_ONLY):
                        spans, slots = SPANS[arm]
                        timer = Timer(events, spans, slots)
                        res[arm] = timed([one(i, c, arm, state == "on", side, timer)
                                          for i, c in enumerate(calls)], timer, flush)
                    line[state] = {"arms": res, "derived": derived(res, n, events)}
                print(json.dumps(line), flush=True)
                points += 1
                del calls
                torch.cuda.empty_cache()
        if mismatches:
            status = 1
        print(json.dumps({"case": "done", "status": status, "points": points,
                          "bit_mismatches": mismatches}), flush=True)
    return status


if __name__ == "__main__":
    sys.exit(main())
