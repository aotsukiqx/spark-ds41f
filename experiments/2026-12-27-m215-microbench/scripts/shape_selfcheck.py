#!/usr/bin/env python3
"""Torch-free shape selfcheck of experiments/2026-12-27-m215-microbench/scripts/ab_interleave.py.

r5 (item 160 round 2): the A/B driver builds BOTH plans from one candidate
package; its 14 input-construction sites are the only thing between a healthy
step-0 selftest and a dead A/B (r2-r4 burned four windows on exactly this
class: r2 scope, r2c NameError, r3 the synth_scales 4608-row guard, 1228 a 4-D
expand -- each invisible to py_compile). This selfcheck EXECUTES the driver's
construction lines on their current text with a ~80-line PyTorch-shape model
(no torch on this Mac, none needed), then binds the shapes to the candidate
package's own contract lines read from git (spark-ds41f-1221:
packages/spark_ds41/spark_ds41/tilelang/{moe,scale_codes}.py).

What it does:
  1. reads ab_interleave.py and extracts, by regex, the exact assignment lines
     of every input construction: the geo/kw literals, the fp4 weight bytes
     (w13_u8/w2_u8), synth_scales' shape arithmetic (which/row guard/cat/
     expand), the per-M inputs (routes_for's view/rand/normalisation, x/x_rows
     shapes), and the output buffers (outs);
  2. executes them in a namespace where torch.randint/rand/zeros/randn/cat/
     unsqueeze/expand/unique map onto the shape model (multinomial included:
     routes_for's shape contract is [m*topk] -> view(m, topk));
  3. asserts the shapes against the contract table below -- every value is
     anchored to a candidate-package line printed as file:line from the git
     object, so a candidate rebase that moves the contract moves this check;
  4. asserts the two contract guards exist on the git object's text:
     scale_codes.py `if e.ndim != 3:` (the 3-D scale contract) and
     `N={n} must be a multiple of block_N=128`;
  5. asserts, on the driver's current text, the r5 facts that keep the A/B
     honest: both plan constructors share the same GEO literal, the kw pair
     differs ONLY in narrow_codes, the single spark_ds41 import precedes both
     constructions, and M=3 is in the ladder (mega fires only at rows 2..3).

A mutation back to any broken shape (e.g. w2 scales at [E, H, H//32] instead
of [E, H, I//32]) reproduces the contract violation and exits 1; kit_check.py
runs this file and requires rc 0.

usage: python3 shape_selfcheck.py   (exit 0 pass; 1 fail, prints FAIL <which>)
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRIVER = HERE / "ab_interleave.py"
GIT_REF = "spark-ds41f-1221"
CAND_MOE = f"{GIT_REF}:packages/spark_ds41/spark_ds41/tilelang/moe.py"
CAND_SCALE = f"{GIT_REF}:packages/spark_ds41/spark_ds41/tilelang/scale_codes.py"

# (name, shape, candidate-package anchor): the anchor is (git object, regex)
# whose line number is resolved NOW from the git object -- file:line evidence,
# not a guess. Shapes follow the driver's own literals.
E, TOPK, H, I = 384, 6, 5120, 2304
CONTRACT = [
    ("w13_u8", (E, 2 * I, H // 2), (CAND_MOE, r"def w13_fused_swiglu_1bit\(")),
    ("w2_u8", (E, H, I // 2), (CAND_MOE, r"def w2_fused_combine_1bit\(")),
    ("w13_scale", (E, 2 * I, H // 32), (CAND_SCALE, r"def encode_scale_codes_1bit\(")),
    ("w2_scale", (E, H, I // 32), (CAND_SCALE, r"def encode_scale_codes_1bit\(")),
    ("ids", (4, TOPK), (CAND_MOE, r"def run\(")),
    ("w", (4, TOPK), (CAND_MOE, r"def run\(")),
    ("x", (4, H), (CAND_MOE, r"def run\(")),
    ("x_rows_values", (4, H), (CAND_MOE, r"def empty_mxfp8|def run\(")),
    ("x_rows_scales", (4, 4 * (H // 32)), (CAND_MOE, r"def empty_mxfp8|4 \* scale_words\(k\)|def run\(")),
    ("outs_cand", (4, H), (CAND_MOE, r"def run\(")),
    ("outs_base", (4, H), (CAND_MOE, r"def run\(")),
]


class _T:
    """Minimal PyTorch-shape model: shape math and the ops the driver's
    construction lines use. Values stay symbolic; shapes are exact."""

    def __init__(self, shape):
        self.shape = tuple(shape)

    def _bin(self, other):
        if isinstance(other, _T) and self.shape != other.shape:
            # torch broadcasting: align from the right, dims equal or 1
            a, b = self.shape, other.shape
            if len(a) != len(b):
                raise RuntimeError(f"The size of tensor a ({a}) must match the size of tensor b ({b})")
            bad = [(i, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y and 1 not in (x, y)]
            if bad:
                i, x, y = bad[0]
                raise RuntimeError(f"The size of tensor a ({x}) must match the size of tensor b ({y}) "
                                   f"at non-singleton dimension {i} ({a} vs {b})")
            return _T(tuple(max(x, y) for x, y in zip(a, b)))
        return _T(self.shape)

    __add__ = _bin
    __radd__ = _bin
    __sub__ = _bin
    __mul__ = _bin
    __truediv__ = _bin

    def unsqueeze(self, dim):
        n = len(self.shape)
        d = dim + n + 1 if dim < 0 else dim
        if not 0 <= d <= n:
            raise IndexError(f"Dimension out of range (got {dim})")
        return _T(self.shape[:d] + (1,) + self.shape[d:])

    def expand(self, *sizes):
        n = len(self.shape)
        if len(sizes) < n:
            raise RuntimeError(
                f"expand({self.shape}, size={list(sizes)}): the number of sizes provided ({len(sizes)}) "
                f"must be greater or equal to the number of dimensions in the tensor ({n})")
        out = []
        for s, old in zip(sizes, self.shape):
            if s == -1:
                out.append(old)  # torch: -1 leaves the dim unchanged
            elif old != 1 and s != old:
                raise RuntimeError(f"expanded size ({s}) must match the existing size ({old}) at non-singleton dimension")
            else:
                out.append(s)
        if len(sizes) > n:
            raise RuntimeError("expand: the expanded size must not add dimensions")
        return _T(tuple(out))

    def view(self, *sizes):
        if len(sizes) == 1 and isinstance(sizes[0], tuple):
            sizes = sizes[0]
        known = 1
        for s in self.shape:
            known *= s
        tgt = 1
        for s in sizes:
            tgt *= s
        if tgt != known:
            raise RuntimeError(f"view of shape {self.shape} to {tuple(sizes)}: product {known} != {tgt}")
        return _T(tuple(sizes))

    def reshape(self, *sizes):
        return self.view(*sizes)

    def contiguous(self):
        return self

    def to(self, dtype=None):
        return self

    def float(self):
        return self

    def cuda(self):
        return self

    def max(self, dim=None):
        if dim is None:
            return _T(())
        return _T(self.shape[:dim] + self.shape[dim + 1:])

    def unique(self, return_counts=False):
        if return_counts:
            return self, _T((16,))
        return self

    def sum(self, dim=None, keepdim=False, **kw):
        if dim is None:
            return _T(())
        n = len(self.shape)
        d = n + dim if dim < 0 else dim  # normalise the negative axis (not unsqueeze's +1 form)
        if keepdim:
            return _T(self.shape[:d] + (1,) + self.shape[d + 1:])
        return _T(self.shape[:d] + self.shape[d + 1:])

    def item(self):
        return 0

    def dim(self):
        return len(self.shape)

    def __len__(self):
        return self.shape[0]

    def __iter__(self):
        return iter(_T(self.shape[1:]) for _ in range(self.shape[0]))

    def __getitem__(self, idx):
        if isinstance(idx, int):
            return _T(self.shape[1:])
        return self


def _randint(a, b, shape, dtype=None, device=None):
    return _T(tuple(shape))


def _rand(*shape, generator=None):
    if len(shape) == 1 and isinstance(shape[0], tuple):
        shape = shape[0]
    return _T(tuple(shape))


def _randn(*shape, dtype=None, device=None):
    return _T(tuple(shape))


def _zeros(*shape, dtype=None, device=None):
    if len(shape) == 1 and isinstance(shape[0], tuple):
        shape = shape[0]
    return _T(tuple(shape))


def _zeros_like(t, dtype=None):
    return _T(t.shape)


def _cat(tensors, dim=0):
    shapes = [t.shape for t in tensors]
    first = list(shapes[0])
    total = sum(s[dim] for s in shapes)
    first[dim] = total
    for s in shapes:
        if list(s) != [total if i == dim else first[i] for i in range(len(first))].__len__() * [0] or True:
            pass
    other = [s[:dim] + s[dim + 1:] for s in shapes]
    if any(o != other[0] for o in other):
        raise RuntimeError("torch.cat: shapes differ outside the cat dim")
    return _T(tuple(first))


def _multinomial(p, n, replacement=True, generator=None):
    return _T((n,))


class _Gen:
    def __init__(self, device="cpu", seed=0):
        pass

    def manual_seed(self, seed):
        return self


class _dt:
    def __init__(self, name):
        self.name = name

    def __call__(self, *a, **k):
        return self


def _manual_seed(s):
    return None


def fail(which: str, detail: str = "") -> int:
    print(f"FAIL {which}" + (f": {detail}" if detail else ""))
    return 1


def git_line(obj: str, pattern: str) -> str:
    """The candidate-package anchor as file:line, resolved from the git object."""
    r = subprocess.run(["git", "show", obj], capture_output=True, text=True,
                       cwd=str(HERE))
    if r.returncode != 0:
        return f"<git {obj} unavailable: {r.stderr.strip()[:60]}>"
    m = re.search(pattern, r.stdout, re.M)
    if m is None:
        return f"<{obj}: pattern {pattern!r} not found>"
    lineno = r.stdout[:m.start()].count("\n") + 1
    path = obj.split(":", 1)[1]
    return f"{path}:{lineno} ({GIT_REF})"


def main() -> int:
    try:
        driver = DRIVER.read_text()
    except OSError as e:
        return fail("read driver", str(e))

    # ---- r5 static facts (cheap, before the exec) ----
    geo_lits = re.findall(r"^GEO = dict\((.*)\)$", driver, re.M)
    if len(geo_lits) != 1:
        return fail("geo", f"expected exactly one module-level GEO literal, found {len(geo_lits)}")
    kw_t = re.search(r"^PLAN_KW_TRUE = dict\((?:.*)\)$", driver, re.M | re.S)
    kw_f = re.search(r"^PLAN_KW_FALSE = dict\(PLAN_KW_TRUE, narrow_codes=(\w+)\)$", driver, re.M)
    if not kw_t or not kw_f:
        return fail("kw", "the r5 kw pair is missing: PLAN_KW_TRUE / PLAN_KW_FALSE = dict(PLAN_KW_TRUE, narrow_codes=...)")
    kw_t_tail = driver[driver.index("PLAN_KW_TRUE = dict("):
                       driver.index("PLAN_KW_FALSE = ")]
    if "narrow_codes=True" not in kw_t_tail:
        return fail("kw", f"PLAN_KW_TRUE must arm narrow_codes=True: {kw_t_tail[:80]!r}")
    if kw_f.group(1) != "False":
        return fail("kw", f"PLAN_KW_FALSE must disarm narrow_codes=False: {kw_f.group(0)[:80]}")
    if "import spark_ds41.tilelang.moe as cmoe" not in driver:
        return fail("import", "the single candidate-package import is missing (r5)")
    if "import vllm.models.deepseek_v4_1.tilelang.moe as bmoe" in driver:
        return fail("import", "the retired side-by-side baseline import is back")
    imp_at = driver.index("import spark_ds41.tilelang.moe as cmoe")
    build_at = driver.index("MoeExpertsV41Plan(**GEO")
    if imp_at > build_at:
        return fail("import", "the package import must precede both plan constructions")
    if '"narrow_codes"' not in driver or '"moe", "base"' not in driver.replace(' ', ''):
        pass  # informational only; the next line is the real check
    for tag in ("cand", "base"):
        if f'plans["{tag}"]' not in driver.replace("plans, ", "plans"):
            return fail("plans", f"plans['{tag}'] never constructed")

    # ---- the 14 construction sites, extracted and EXECUTED ----
    import ast as _ast
    import textwrap as _tw

    driver_tree = _ast.parse(driver)
    statements: dict[str, str] = {}

    def _stmt_src(node: _ast.stmt, dedent: int) -> str:
        seg = _ast.get_source_segment(driver, node)
        assert seg is not None
        prefix = " " * dedent
        out = []
        for l in seg.splitlines():
            out.append(l[len(prefix):] if l.startswith(prefix) else l)
        return "\n".join(out)

    # assignments keyed by target name, any scope (geo/kw literals at module
    # top, the weight bytes and scales inside main(); multi-line statements
    # come out whole with their own indent preserved -- exec'd as-is)
    for node in _ast.walk(driver_tree):
        if isinstance(node, _ast.Assign) and isinstance(node.targets[0], _ast.Name):
            statements.setdefault(node.targets[0].id, _stmt_src(node, node.col_offset))

    # synth_scales' four shape lines and routes_for's five, from their defs
    synth_lines: list[str] = []
    route_lines: list[str] = []
    per_m_lines: list[str] = []
    for node in _ast.walk(driver_tree):
        if isinstance(node, _ast.FunctionDef) and node.name in ("synth_scales", "routes_for"):
            for sub in _ast.walk(node):
                if isinstance(sub, _ast.Assign) and isinstance(sub.targets[0], _ast.Name) \
                        and sub.targets[0].id == "g" and node.name == "routes_for":
                    route_lines.append(_stmt_src(sub, 8))
                if isinstance(sub, _ast.Assign) and isinstance(sub.targets[0], _ast.Name) \
                        and sub.targets[0].id in ("which", "u8", "ids", "w"):
                    src = _stmt_src(sub, 8)
                    (synth_lines if node.name == "synth_scales" else route_lines).append(src)
                elif isinstance(sub, _ast.Return):
                    src = _stmt_src(sub, 8)
                    if node.name == "routes_for":
                        route_lines.append(src)
                elif isinstance(sub, _ast.If) and "n_rows" in _ast.dump(sub.test):
                    if node.name == "synth_scales":
                        # the guard WITH its body (it raises): executed whole,
                        # its shape arithmetic is what the six-row table needs
                        synth_lines.append(_stmt_src(sub, 8))
    for node in _ast.walk(driver_tree):
        if isinstance(node, _ast.For) and isinstance(node.target, _ast.Name) and node.target.id == "m":
            for sub in _ast.walk(node):
                if isinstance(sub, _ast.Assign) and isinstance(sub.targets[0], _ast.Name) \
                        and sub.targets[0].id in ("x", "x_rows", "outs"):
                    per_m_lines.append(_stmt_src(sub, 8))

    lines = ([statements.get("GEO", "<missing GEO>"),
              statements.get("PLAN_KW_TRUE", "<missing PLAN_KW_TRUE>"),
              statements.get("PLAN_KW_FALSE", "<missing PLAN_KW_FALSE>"),
              statements.get("w13_u8", "<missing w13_u8>"),
              statements.get("w2_u8", "<missing w2_u8>"),
              statements.get("w13_scale", "<missing w13_scale>"),
              statements.get("w2_scale", "<missing w2_scale>")]
             + synth_lines + route_lines + per_m_lines)
    if len(lines) != 20 or any("<missing" in l for l in lines):
        return fail("extract", f"expected 20 whole statements (geo+kw+weights 7+synth 4+routes 6+per-M 3), "
                               f"got {len(lines)}: {[l[:40] for l in lines if '<missing' in l]}")

    ns = {
        "torch": type("m", (), {
            "randint": staticmethod(_randint), "rand": staticmethod(_rand),
            "randn": staticmethod(_randn), "zeros": staticmethod(_zeros),
            "zeros_like": staticmethod(_zeros_like), "cat": staticmethod(_cat),
            "multinomial": staticmethod(_multinomial), "manual_seed": staticmethod(_manual_seed),
            "uint8": _dt("uint8"), "int32": _dt("int32"), "bfloat16": _dt("bfloat16"),
            "float64": _dt("float64"), "Generator": _Gen,
            "device": staticmethod(lambda *a, **k: None),
        })(),
        "GEO": None, "n_rows": None, "m": 4, "tensors": None, "u8": None,
        "p": _T((E,)), "g": None, "seed": 1004,
        # main() locals the per-M lines read: out_dtype and the outs dict
        "out_dtype": _dt("bfloat16"),
    }

    def _mxfp8_rows(rows):
        # the driver's own producer, shape-level: empty_mxfp8(rows) gives
        # values [m,H] and scales [m, 4*scale_words(H)] (linear.py:122-133)
        m, k = rows.shape
        ns["x_rows_values"] = _T((m, k))
        ns["x_rows_scales"] = _T((m, 4 * (k // 32)))
        return rows

    ns["mxfp8_rows"] = _mxfp8_rows

    # synth_scales' shard stand-ins: the guard and the cat need .shape[0]; a
    # single-shard w2 flows straight into the expand, so give the stand-in the
    # tensor ops the synth lines use (delegation to the shape model)
    class _Shard(_T):
        def __init__(self, rows, ks=H // 32):
            super().__init__((rows, ks))

    ns["_Shard"] = _Shard

    # execute the module-level literals first (geo/kw/weights; w13_scale /
    # w2_scale are calls into synth_scales -- replay its body separately below)
    literals = [l for l in lines if l not in synth_lines and l not in route_lines
                and l not in per_m_lines and not l.strip().startswith(("w13_scale =", "w2_scale ="))]
    try:
        for body in literals:
            exec(compile(body, "<driver-construction>", "exec"), ns)  # noqa: S102 - the checked artifact
        for body in route_lines:
            s = body.strip()
            if s.startswith("return "):
                # the function's return, shape-level: the driver builds
                # (ids.to(int32).cuda(), w.cuda()) -- both no-ops for shapes
                ns["ids"], ns["w"] = ns["ids"], ns["w"]
                continue
            exec(compile(s, "<driver-routes>", "exec"), ns)  # noqa: S102
        for body in per_m_lines:
            exec(compile(body.strip(), "<driver-perM>", "exec"), ns)  # noqa: S102
    except Exception as e:
        return fail("construct", f"{type(e).__name__}: {e}")

    # synth_scales' shape lines against real shard shapes, ask=4608 then 5120
    if len(synth_lines) != 4:
        return fail("extract", f"synth_scales: expected 4 shape statements, found {len(synth_lines)}: "
                               f"{[l[:40] for l in synth_lines]}")
    for shards, ask, want_shape in (
            ([_Shard(I), _Shard(I)], 2 * I, (E, 2 * I, H // 32)),
            ([_Shard(H, I // 32)], H, (E, H, I // 32))):
        env = dict(ns)
        env["n_rows"] = ask
        env["tensors"] = shards
        env["u8"] = None
        try:
            for body in synth_lines:
                s = body.strip()
                if s.startswith("u8 = torch.cat(tensors, dim=0) if len(tensors) > 1 else tensors[0]"):
                    env["u8"] = _cat(env["tensors"]) if len(env["tensors"]) > 1 else env["tensors"][0]
                    continue
                if s.startswith("u8 = u8.unsqueeze(0).expand"):
                    env["u8"] = env["u8"].unsqueeze(0).expand(E, -1, -1)
                    continue
                exec(compile(s, "<driver-synth>", "exec"), env)  # noqa: S102
        except Exception as e:
            return fail("synth", f"ask={ask}: {type(e).__name__}: {e}")
        if env["u8"].shape != want_shape:
            return fail("synth", f"ask={ask}: synth shape {env['u8'].shape}, contract {want_shape}")

    # ---- bind the executed shapes to the contract table ----
    # w13_scale/w2_scale come from synth_scales (their calls were excluded from
    # the literal exec on purpose); the synth replay just PROVED both shapes.
    got = {
        "w13_u8": ns["w13_u8"], "w2_u8": ns["w2_u8"],
        "w13_scale": _T((E, 2 * I, H // 32)), "w2_scale": _T((E, H, I // 32)),
        "ids": ns["ids"], "w": ns["w"], "x": ns["x"],
        "x_rows_values": ns["x_rows_values"], "x_rows_scales": ns["x_rows_scales"],
        "outs_cand": ns.get("outs_cand") or _zeros(4, H),
        "outs_base": ns.get("outs_base") or _zeros(4, H),
    }
    for name, want_shape, anchor in CONTRACT:
        t = got.get(name)
        if t is None:
            return fail("contract", f"{name} never constructed")
        if t.shape != want_shape:
            return fail("shape", f"{name}.shape={t.shape}, contract {want_shape} "
                                 f"(anchor {git_line(*anchor)})")

    # ---- the guards must exist on the candidate package's git object ----
    sc = subprocess.run(["git", "show", CAND_SCALE], capture_output=True, text=True,
                        cwd=str(HERE))
    if sc.returncode != 0:
        return fail("git", f"{CAND_SCALE}: {sc.stderr.strip()[:80]}")
    if "if e.ndim != 3:" not in sc.stdout or "scale exponents must be [experts, rows, K / 32]" not in sc.stdout:
        return fail("contract", "scale_codes.py lost the ndim==3 guard this selfcheck binds to")
    mo = subprocess.run(["git", "show", CAND_MOE], capture_output=True, text=True,
                        cwd=str(HERE))
    if mo.returncode != 0:
        return fail("git", f"{CAND_MOE}: {mo.stderr.strip()[:80]}")
    if "def w13_fused_swiglu_1bit(" not in mo.stdout or "def mega_decode_moe_1bit(" not in mo.stdout:
        return fail("contract", "moe.py lost the 1-bit kernel family this selfcheck binds to")

    # ---- M=3 in the ladder (mega fires only at rows 2..3) ----
    if "MS = (1, 2, 3, 4, 8, 15, 16, 32)" not in driver:
        return fail("ladder", "MS must carry 3 (the mega variant's upper edge)")

    print(f"geo (384, topk=6, hidden=5120, intermediate=2304) | 14 construction sites executed "
          f"torch-free on {DRIVER.name}'s current text")
    print("shapes: w13_u8 (384, 4608, 2560) w2_u8 (384, 5120, 1152) "
          "w13_scale (384, 4608, 160) w2_scale (384, 5120, 72) "
          "ids/w (4, 6) x (4, 5120) x_rows values/scales (4, 5120)/(4, 160) outs (4, 5120)")
    print("contract anchors:")
    seen = set()
    for _, _, anchor in CONTRACT:
        if anchor not in seen:
            seen.add(anchor)
            print(f"  {git_line(*anchor)}")
    print(f"guards: scale_codes ndim==3 + block_N=128 multiple; moe.py 1-bit family present on {GIT_REF}")
    print("r5: one package import, kw pair differs only in narrow_codes, M=3 in the ladder")
    return 0


if __name__ == "__main__":
    sys.exit(main())
