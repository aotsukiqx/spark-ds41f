#!/usr/bin/env python3
"""Torch-free shape selfcheck of experiments/2026-12-28-tilelang-packed-fp4/scripts/compile_1bit.py.

The compile probe only runs inside the candidate container (torch + CUDA on SM121), so this
window's checker used to compile it without executing it: the 1228 window's probe died at
`prepare_weights` on its own tensor bug (a 4-D expand to 3 sizes) with zero information about the
candidate stack. This selfcheck executes the probe's scale construction **on the probe's current
text** with a ~30-line PyTorch-shape model (no torch on this Mac, and none needed), so the same
class of bug is caught here, before a window is spent on it.

What it does:
  1. reads scripts/compile_1bit.py and extracts, by regex, the exact lines that build
     `base`/`spike`/`w13_scale` and `base2`/`spike2`/`w2_scale` (the L66-74 family);
  2. executes them in a namespace where `torch.randint`/`torch.rand`/`torch.uint8` map onto the
     model (`torch.device` too, since the probe passes device=dev);
  3. asserts the construction runs, that both scales come out 3-D with the contract shapes
     [384, 4608, 160] and [384, 5120, 72] (E=384, 2*I=4608, H//32=160, H=5120, I//32=72), and
  4. reads the candidate contract itself (candidate-package/.../scale_codes.py) and asserts the
     `if e.ndim != 3:` guard is present, so the shapes this checks stay bound to the candidate;
  5. asserts, on the probe's current text, that `plan.declare_kernels()` appears before
     `plan.prepare_weights(` — compilation must precede the synthetic-weight allocation, or the
     1228c failure mode (probe + resident engine sharing GPU0) returns via the back door.

The scale construction must stay 3-D: a mutation back to the broken
`.unsqueeze(0).expand(E, -1, -1)` form reproduces the window's exact RuntimeError
("the number of sizes provided (3) must be greater or equal to the number of dimensions in the
tensor (4)") and exits 1 — the checker (brief_check.py) runs this file and requires rc 0.

usage: python3 probe_shape_selfcheck.py   (exit 0 pass; 1 fail, prints FAIL <which>)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROBE = HERE / "compile_1bit.py"
SCALE_CODES = HERE.parent / "candidate-package" / "spark_ds41" / "tilelang" / "scale_codes.py"


class _T:
    """Minimal PyTorch-shape model: shape math and the ops the probe's scale lines use."""

    def __init__(self, shape):
        self.shape = tuple(shape)

    # -- op model --------------------------------------------------------
    def __add__(self, other):
        if self.shape != other.shape:
            raise RuntimeError(f"The size of tensor a ({self.shape}) must match the size of tensor b ({other.shape}) at non-singleton dimension 0")
        return _T(self.shape)

    def unsqueeze(self, dim):
        n = len(self.shape)
        d = dim + n + 1 if dim < 0 else dim
        if not 0 <= d <= n:
            raise IndexError(f"Dimension out of range (expected to be in range of [{-n - 1}, {n}], but got {dim})")
        return _T(self.shape[:d] + (1,) + self.shape[d:])

    def expand(self, *sizes):
        n = len(self.shape)
        if len(sizes) < n:
            raise RuntimeError(
                f"expand({self.shape}, size={list(sizes)}): the number of sizes provided ({len(sizes)}) "
                f"must be greater or equal to the number of dimensions in the tensor ({n})")
        out = []
        for s, old in zip(sizes, self.shape):
            if old != 1 and s != old:
                raise RuntimeError(f"expanded size ({s}) must match the existing size ({old}) at non-singleton dimension")
            out.append(s if s != -1 else old)
        if len(sizes) > n:
            raise RuntimeError("expand: the expanded size must not add dimensions")
        return _T(tuple(out))

    def contiguous(self):
        return self  # idempotent for a shape model

    def ndim(self):
        return len(self.shape)

    def __lt__(self, other):
        return _T(self.shape)  # comparison mask: same shape

    def __mul__(self, other):
        return _T(self.shape)  # elementwise mul (scalar or tensor): same shape

    def to(self, dtype=None):
        return self  # dtype cast: shape-preserving


def _randint(a, b, shape, dtype=None, device=None):
    return _T(tuple(shape))


def _rand(shape, device=None):
    return _T(tuple(shape))


class _dt:
    def __init__(self, name):
        self.name = name


def fail(which: str, detail: str = "") -> int:
    print(f"FAIL {which}" + (f": {detail}" if detail else ""))
    return 1


def main() -> int:
    try:
        probe_text = PROBE.read_text()
    except OSError as e:
        return fail("read probe", str(e))

    # the exact statement names the probe uses for its two scale tensors, plus their feeders
    # (the geo literal, the E/I/H unpack it feeds, and the device binding). Since probe v3 the
    # construction lives in Stage 2 (after declare_kernels); the exec still checks its shape math.
    names = ("geo", "E, I, H", "dev", "base", "spike", "w13_scale", "base2", "spike2", "w2_scale")
    lines = []
    for raw in probe_text.splitlines():
        s = raw.strip()
        if re.match(r"(geo|E, I, H|dev|base2?|spike2?|w13_scale|w2_scale)\s*=", s):
            lines.append(raw)
    if len(lines) != 9:
        return fail("extract", f"expected 9 geo/scale-construction lines in {PROBE.name}, found {len(lines)}")
    for n in names:
        if not any(l.strip().startswith(n) for l in lines):
            return fail("extract", f"no line assigns {n}")
    # the lines live on two indent levels since probe v3 (geo/E,I,H/dev at 8, Stage-2 tensors
    # at 12): take each line's stripped text so the exec body stays a flat statement list —
    # every extracted line is a whole simple assignment, so no statement structure is lost
    body = "\n".join(l.strip() for l in lines)

    # torch-free namespace mirroring what the probe's lines touch
    ns = {"torch": type("m", (), {"randint": staticmethod(_randint),
                                  "rand": staticmethod(_rand),
                                  "uint8": _dt("uint8"),
                                  "manual_seed": staticmethod(lambda s: None),
                                  "device": staticmethod(lambda *a, **k: None)})()}
    try:
        exec(compile(body, f"<{PROBE.name}:scale construction>", "exec"), ns)  # noqa: S102 - the checked artifact itself
    except Exception as e:  # the window's exact failure mode: construction must not raise
        return fail("construct", f"{type(e).__name__}: {e}")

    w13, w2 = ns.get("w13_scale"), ns.get("w2_scale")
    if w13 is None or w2 is None:
        return fail("construct", "w13_scale/w2_scale were not assigned")
    if w13.shape != (384, 4608, 160):
        return fail("shape", f"w13_scale.shape={w13.shape}, expected (384, 4608, 160)")
    if w2.shape != (384, 5120, 72):
        return fail("shape", f"w2_scale.shape={w2.shape}, expected (384, 5120, 72)")
    if w13.ndim() != 3 or w2.ndim() != 3:
        return fail("ndim", f"w13 ndim={w13.ndim()}, w2 ndim={w2.ndim()}, contract is 3")

    try:
        contract = SCALE_CODES.read_text()
    except OSError as e:
        return fail("read contract", str(e))
    if "if e.ndim != 3:" not in contract or "[experts, rows, K / 32]" not in contract:
        return fail("contract", f"{SCALE_CODES.name} lost the ndim==3 guard this selfcheck is bound to")

    dk = probe_text.find("plan.declare_kernels()")
    pw = probe_text.find("plan.prepare_weights(")
    if dk == -1 or pw == -1:
        return fail("order", f"probe text lacks plan.declare_kernels() ({dk}) or plan.prepare_weights( ({pw})")
    if dk > pw:
        return fail("order", f"plan.declare_kernels() at char {dk} must precede plan.prepare_weights( at char {pw}")

    print(f"w13_scale {w13.shape} w2_scale {w2.shape} ndim=3 "
          f"({PROBE.name} scale construction executes; contract guard read from "
          f"{SCALE_CODES.relative_to(HERE.parent)})")
    print("order: declare_kernels < prepare_weights "
          f"(chars {dk} < {pw} on the probe's current text)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
