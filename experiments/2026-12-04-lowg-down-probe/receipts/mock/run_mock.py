#!/usr/bin/env python3
"""Mock end-to-end run of bundles/lowg-down/lowg_down.py on this Mac: real torch tensors on
CPU, fake CUDA graph/events/streams, fake vLLM plan and kernels, and the REAL plan-table code
(glm5next/nvidia/l2_prefetch.py reconstructed from the production patch chain) with its
is_cuda check lifted. It exercises the bundle's glue: make_point, bits_check, one, timed,
derived, main, the judge. It proves nothing about CUDA or the real kernels.

The bundle's breaker (a ``torch.sum`` of a few bytes of the SwiGLU's output) and its
closing read are graph nodes like the kernels, and every captured graph's kernel order
is checked against its arm's chain: one breaker on each SwiGLU-to-down edge, in (a)'s
graphs too.

Like the deployed kernels, the mock's store only the routes' rows of the used tiles, and the
mock's layout is sized like the deployed ``layout_tiles`` (a tile a route plus a partial one
an expert), so most of the workspace is memory no kernel wrote.

    LOWG_MOCK_EVENTS=on|off      off: an event raises AcceleratorError when it is recorded
                                 inside a captured graph, as the first window's stack did
    LOWG_MOCK_GARBAGE=...        what ``torch.empty`` hands the workspace: ``zero`` (fresh
                                 pages), ``random`` (bytes as freed random tensors leave:
                                 about 0.4 % of the bf16 patterns are NaNs), ``nan`` (all
                                 ones)
"""
import contextlib
import json
import os
import pathlib
import sys
import time
import types

import torch

BUNDLE = pathlib.Path(sys.argv[1]).resolve()
REAL_PF = pathlib.Path(sys.argv[2]).resolve()  # reconstructed vllm/models/glm5next/nvidia/l2_prefetch.py
OUT = pathlib.Path(sys.argv[3]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
sys.argv = [str(BUNDLE / "lowg_down.py"), "--series", "16,2", "--groups", "6,12"]
EVENTS = os.environ.get("LOWG_MOCK_EVENTS", "on") != "off"
GARBAGE = os.environ.get("LOWG_MOCK_GARBAGE", "random")

LAUNCHES = {"prefetch": 0, "kernels": 0, "breaker": 0, "read": 0}
GRAPHS = {}  # the graphs whose kernel order was checked, by arm
CAPTURE = {"arm": None, "on": False, "breaker": False}  # of the graph being captured


class FakeStream:
    def __init__(self, device=None, **_):
        self.cuda_stream = 4242

    def wait_stream(self, other):
        pass


class FakeEvent:
    def __init__(self, enable_timing=False, **_):
        self.t = None

    def record(self, stream=None):
        if Graph.current is None:
            self._mark()
        elif EVENTS:
            Graph.current.calls.append(self._mark)
        else:
            raise torch.AcceleratorError(
                "CUDA error: invalid argument (mock: an event does not record inside a "
                "captured graph)")

    def _mark(self):
        self.t = time.perf_counter_ns()

    def elapsed_time(self, other):
        assert self.t is not None and other.t is not None, "an event read before it fired"
        return max(0.0, (other.t - self.t) / 1e6)


class Graph:
    current = None

    def __init__(self):
        self.calls = []
        self.trace = []  # its kernels in launch order, by name

    def replay(self):
        for call in self.calls:
            call()


class graph_capture:
    def __init__(self, graph, *args, **kwargs):
        assert isinstance(graph, Graph), graph
        self.graph = graph

    def __enter__(self):
        assert Graph.current is None, "nested capture"
        Graph.current = self.graph

    def __exit__(self, *exc):
        Graph.current = None
        check(self.graph)


def launch_later(function, name):
    """A kernel: recorded while a graph captures (its name into the graph's trace), run
    at its replay, else run now."""

    def wrapper(*args, **kwargs):
        LAUNCHES["kernels"] += 1
        if Graph.current is None:
            return function(*args, **kwargs)
        Graph.current.calls.append(lambda: function(*args, **kwargs))
        Graph.current.trace.append(name)

    return wrapper


real_sum = torch.sum


def traced_sum(tensor, *args, **kwargs):
    """``torch.sum`` with an ``out``: the bundle's breaker (a few bytes of the SwiGLU's
    output, uint8) and its closing read (the stand-in, float32). Like a kernel: run at
    the graph's replay while a graph captures, else now. Any other sum is torch's."""

    def run():
        return real_sum(tensor, *args, **kwargs)

    name = {torch.uint8: "breaker", torch.float32: "read"}.get(tensor.dtype) if "out" in kwargs else None
    if name is None or Graph.current is None:
        return run()
    LAUNCHES[name] += 1
    Graph.current.calls.append(run)
    Graph.current.trace.append(name)
    return kwargs["out"]


torch.sum = traced_sum

# A call's kernels in launch order by arm, the breaker on every SwiGLU-to-down edge and in
# (a)'s graphs too: R is A without the down, B0 is B without it, B1 is B without the read.
CHAIN = {"R": ["breaker", "read"], "A": ["breaker", "down", "read"],
         "B": ["gu", "mid", "breaker", "down", "read"], "B0": ["gu", "mid", "breaker", "read"],
         "B1": ["gu", "mid", "breaker", "down"]}


def check(graph):
    """A captured graph of arm ``CAPTURE["arm"]`` is its chain a call, the fill's launch
    first when on. So no SwiGLU is followed by a down directly: a breaker stands between
    them, and (a)'s graphs carry it before the down (R: once a call)."""
    arm = CAPTURE["arm"]
    if arm is None or not CAPTURE["breaker"]:
        return
    chain = (["prefetch"] if CAPTURE["on"] and arm != "R" else []) + CHAIN[arm]
    trace = graph.trace
    assert len(trace) % len(chain) == 0 and trace == chain * (len(trace) // len(chain)), \
        (arm, CAPTURE["on"], trace[:16])
    GRAPHS[arm] = GRAPHS.get(arm, 0) + 1


cuda = torch.cuda
cuda.set_device = lambda index: None
cuda.synchronize = lambda *args, **kwargs: None
cuda.Stream = FakeStream
cuda.ExternalStream = FakeStream
cuda.current_stream = lambda *args, **kwargs: FakeStream()
cuda.stream = lambda stream: contextlib.nullcontext()
cuda.Event = FakeEvent
cuda.CUDAGraph = Graph
cuda.graph = graph_capture
cuda.get_device_name = lambda index: "mock"
cuda.get_device_properties = lambda index: types.SimpleNamespace(L2_cache_size=25_165_824)

E, TOPK, HIDDEN, INTER, BLOCK = 384, 6, 64, 16, 16


def stored_rows(order, tile_expert):
    """The rows the deployed kernels store: the routes' rows of the used tiles (an unused
    tile's CTA returns at ``expert < 0``; "only real rows are stored")."""
    used = int((tile_expert >= 0).sum())
    return torch.arange(used * BLOCK)[order[: used * BLOCK] >= 0]


def kernel_gate_up(xq, xw, *args):
    *weights, order, tile_expert, h = args
    assert len(weights) == 6, len(weights)
    rows = stored_rows(order, tile_expert)
    tokens = (order[rows] // TOPK).clamp(max=xq.shape[0] - 1)
    h[rows, :] = ((order[rows].view(-1, 1) % 7 - 3) * (xq[tokens, :1].to(torch.int32) % 3 + 1)).to(h.dtype)


def kernel_swiglu(h, hq, h_sf, order, lw, tile_expert):
    rows = stored_rows(order, tile_expert)
    hq.view(torch.uint8)[rows] = (h[rows, :INTER] * lw[rows, None]).to(hq.dtype).view(torch.uint8)
    h_sf[rows].fill_(1)


def kernel_down(hq, hw, *args):
    *weights, order, tile_expert, y = args
    assert len(weights) == 6, len(weights)
    rows = stored_rows(order, tile_expert)
    # The output reads the activation, the scale words and a weight: a misplumbed
    # argument changes it.
    scale = hw[rows, :1].to(y.dtype).clamp(1, 3)
    y[rows, :INTER] = hq.view(torch.uint8)[rows].to(y.dtype) * scale * weights[5][0, 0].to(y.dtype)
    y[rows, INTER:] = 0


class Dispatch:
    """The deployed layout at ``block_M`` rows a tile: ``layout_tiles`` tiles, the routes of
    each live expert consecutive and padded, ``-1`` past the last used tile."""

    block_M = BLOCK

    def __init__(self, experts):
        self.experts = experts

    def tiles(self, rows):
        routes = rows * TOPK
        return min(routes, (routes + BLOCK - 1) // BLOCK + self.experts)

    def workspace_specs(self, rows):
        tiles = self.tiles(rows)
        return (((tiles * BLOCK,), torch.int32), ((tiles * BLOCK,), torch.float32), ((tiles,), torch.int32))

    def dispatch(self, ids, weights, buffers):
        order, lw, tile_expert = buffers
        order.fill_(-1)
        lw.zero_()
        tile_expert.fill_(-1)
        used = 0
        for e in range(self.experts):
            where = torch.nonzero(ids == e)
            routes = where[:, 0] * TOPK + where[:, 1]  # a route is row * topk + slot
            if not len(routes):
                continue
            start = used * BLOCK
            order[start:start + len(routes)] = routes
            lw[start:start + len(routes)] = weights[routes // TOPK, (routes % TOPK).tolist()]
            tile_expert[used] = e
            used += 1
        return {"order": order, "tile_expert": tile_expert, "layout_weights": lw}


class Plan:
    def __init__(self, experts, topk, hidden, inter, **kwargs):
        assert (experts, topk, hidden, inter) == (E, TOPK, HIDDEN, INTER), (experts, topk, hidden, inter)
        self.experts, self.topk, self.hidden, self.inter = experts, topk, hidden, inter

    def declare_kernels(self):
        pass

    def _dispatch_for(self, rows, dtype):
        return Dispatch(self.experts)

    def _kernels_for(self, rows):
        return (launch_later(kernel_gate_up, "gu"), launch_later(kernel_swiglu, "mid"),
                launch_later(kernel_down, "down"))

    def workspace_specs(self, rows, idx_dtype=torch.int64):
        d = self._dispatch_for(rows, idx_dtype)
        n = d.tiles(rows) * d.block_M
        return (*d.workspace_specs(rows), ((n, 2 * self.inter), torch.bfloat16), ((n, self.inter), torch.float8_e4m3fn),
                ((n, 16), torch.uint8), ((n, self.hidden), torch.bfloat16))

    def prepare_weights(self, w13, w13_sf, w2, w2_sf):
        # (tiles, tails, codes, codes_2bit, narrow, base) as prepare_weights documents them
        def gemm(n_out, k):
            n_blocks, k_full = n_out // 128, k // 128
            tiles = torch.zeros((E * n_blocks * max(k_full, 1), 128, 64), dtype=torch.uint8)
            tails = torch.zeros((E * n_blocks, 128, 32), dtype=torch.uint8)
            units = 3 * E  # three units an expert: narrow ones take one, wide ones two
            compact = torch.zeros((units * (n_blocks * (max(k_full, 1) + 1)), 128), dtype=torch.uint8)
            narrow = torch.zeros((E,), dtype=torch.uint16)
            gen = torch.Generator().manual_seed(7)
            narrow.copy_(torch.randint(0, 2, (E,), generator=gen).to(torch.uint16))
            base_units = torch.zeros((E,), dtype=torch.int64)
            used = 0
            for e in range(E):
                base_units[e] = used
                used += 1 if int(narrow[e]) & 1 else 2
            assert used <= units, used
            narrow = ((base_units << 1) | narrow.to(torch.int64)).to(torch.uint16)
            base = torch.zeros((E, n_out), dtype=torch.uint8)
            return tiles, tails, compact.view(torch.uint16), compact, narrow, base

        down_n_blocks, down_k = HIDDEN // 128 or 1, INTER
        return gemm(256, HIDDEN), gemm(max(HIDDEN, 128), INTER)


def carve(scratch, specs):
    """The workspace out of one ``torch.empty`` buffer, holding what ``LOWG_MOCK_GARBAGE``
    says before any kernel writes."""
    {"random": lambda: scratch.random_(0, 256), "nan": lambda: scratch.fill_(255)}.get(
        GARBAGE, lambda: None)()
    offset, out = 0, []
    for shape, dtype in specs:
        n = dtype.itemsize
        for dim in shape:
            n *= dim
        out.append(scratch[offset:offset + n].view(dtype).view(*shape))
        offset += (n + 255) // 256 * 256
    return out


def workspace_bytes(specs):
    total = 0
    for shape, dtype in specs:
        n = dtype.itemsize
        for dim in shape:
            n *= dim
        total += (n + 255) // 256 * 256
    return total


def _present(weights):
    return tuple(w for w in weights if w is not None)


class Tokens(types.SimpleNamespace):
    pass


def cast_mxfp8(x):
    return Tokens(values=x.to(torch.int8), scales=torch.zeros((x.shape[0], 32), dtype=torch.uint8))


def modules():
    vllm = types.ModuleType("vllm")
    config = types.ModuleType("vllm.config")
    config.VllmConfig = lambda *a, **k: None
    config.set_current_vllm_config = lambda cfg, *a, **k: contextlib.nullcontext()
    logger = types.ModuleType("vllm.logger")
    logger.init_logger = lambda name: types.SimpleNamespace(info=print, warning=print)
    models = types.ModuleType("vllm.models")
    glm = types.ModuleType("vllm.models.glm5next")
    nvidia = types.ModuleType("vllm.models.glm5next.nvidia")
    ds = types.ModuleType("vllm.models.deepseek_v4_1")
    tilelang_pkg = types.ModuleType("vllm.models.deepseek_v4_1.tilelang")
    linear = types.ModuleType("vllm.models.deepseek_v4_1.tilelang.linear")
    moe = types.ModuleType("vllm.models.deepseek_v4_1.tilelang.moe")
    owner = types.ModuleType("vllm.models.deepseek_v4_1.l2_prefetch")
    prepare = types.ModuleType("vllm.models.deepseek_v4_1.tilelang.prepare")
    owner.kernel_calls = lambda: []
    prepared = []
    prepare.declare = lambda calls: prepared.append(list(calls()))
    prepare.prepared = prepared
    linear.cast_mxfp8 = cast_mxfp8
    moe.MoeExpertsV41Plan = Plan
    moe._present, moe.carve, moe.workspace_bytes = _present, carve, workspace_bytes
    tl = types.ModuleType("vllm.models.glm5next.nvidia.tilelang")
    tl_l2 = types.ModuleType("vllm.models.glm5next.nvidia.tilelang.l2_prefetch")
    tl_l2.compile_launcher = lambda grid, block, chunk: None
    sys.modules.update({
        "vllm": vllm, "vllm.config": config, "vllm.logger": logger, "vllm.models": models,
        "vllm.models.glm5next": glm, "vllm.models.glm5next.nvidia": nvidia,
        "vllm.models.deepseek_v4_1": ds, "vllm.models.deepseek_v4_1.tilelang": tilelang_pkg,
        "vllm.models.deepseek_v4_1.tilelang.linear": linear,
        "vllm.models.deepseek_v4_1.tilelang.moe": moe,
        "vllm.models.deepseek_v4_1.l2_prefetch": owner,
        "vllm.models.deepseek_v4_1.tilelang.prepare": prepare,
        "vllm.models.glm5next.nvidia.tilelang": tl,
        "vllm.models.glm5next.nvidia.tilelang.l2_prefetch": tl_l2,
    })
    source = REAL_PF.read_text().replace("tensor.is_cuda", "True")
    pf = types.ModuleType("vllm.models.glm5next.nvidia.l2_prefetch")
    assert 'raw != "0"' in source and "def make_plan" in source
    exec(compile(source, str(REAL_PF), "exec"), pf.__dict__)

    def get_launcher():
        def launch(segs, stream_handle):
            LAUNCHES["prefetch"] += 1
            assert segs.dtype == torch.int64 and segs.dim() == 1 and segs.numel() % 2 == 0, segs
            pairs = segs.view(-1, 2).tolist()
            assert all(ptr % 16 == 0 and nbytes >= 16 for ptr, nbytes in pairs), pairs[:4]
            if Graph.current is not None:
                Graph.current.calls.append(lambda: None)
                Graph.current.trace.append("prefetch")

        pf._compiled = launch
        return launch

    pf._get_launcher = get_launcher
    sys.modules["vllm.models.glm5next.nvidia.l2_prefetch"] = pf
    return pf, prepare


def main():
    os.environ["VLLM_L2_PREFETCH_KERNELS"] = "tilelang"
    os.environ["VLLM_L2_PREFETCH_GRID"] = "2"
    pf, prepare = modules()
    source = (BUNDLE / "lowg_down.py").read_text()
    for old, new in (('DEVICE = "cuda"', 'DEVICE = "cpu"'),
                     ("E, TOPK, HIDDEN, INTER = 384, 6, 5120, 576", f"E, TOPK, HIDDEN, INTER = {E}, {TOPK}, {HIDDEN}, {INTER}"),
                     ("NEXT_BYTES = 12_000_000", "NEXT_BYTES = 12_000")):
        assert old in source, old
        source = source.replace(old, new)
    namespace = {"__name__": "lowg_down", "__file__": str(BUNDLE / "lowg_down.py")}
    exec(compile(source, str(BUNDLE / "lowg_down.py"), "exec"), namespace)
    # The breaker is a graph node like the kernels (``traced_sum``); each captured graph's
    # kernel order is then checked against its arm's chain when the bundle has one (the
    # first window's bundle has none).
    CAPTURE["breaker"] = "BREAK_BYTES" in namespace
    real_one = namespace["one"]

    def one(i, c, arm, on, side, timer):
        CAPTURE["arm"], CAPTURE["on"] = arm, on
        return real_one(i, c, arm, on, side, timer)

    namespace["one"] = one
    out_path = OUT / "output.txt"
    sys.stdout = open(out_path, "w")
    try:
        status = namespace["main"]()
    finally:
        sys.stdout.close()
        sys.stdout = sys.__stdout__
    print("status", status, "events", EVENTS, "garbage", GARBAGE, "launches", LAUNCHES,
          "prefetch declared calls", len(prepare.prepared), "graphs checked", GRAPHS,
          "breaker in the bundle", CAPTURE["breaker"])
    return status


if __name__ == "__main__":
    sys.exit(main())
