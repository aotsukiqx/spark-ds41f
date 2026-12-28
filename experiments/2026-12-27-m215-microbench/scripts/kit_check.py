#!/usr/bin/env python3
"""Offline checker for the item-160 microbench kit (experiments/2026-12-27-m215-microbench).

Pins -- the executing ones run the line/block they name, on a throwaway repo,
under ssh/scp/sftp/rsync stubs first on PATH (exit 97; the run must leave the
stub log at 0 lines, proven from a Python subprocess); the parsing pins read
values straight out of the named line/loop:

- kit-docker-form: side_container.sh's create/cp/start/wait/logs/cp/rm sequence is
  executed under a docker stub whose commands are simulated on a state object;
  the stub records every docker invocation and the pin asserts: no
  start/kill/rm of spark-ds41f, --gpus/--entrypoint bash present on create
  (the resource VALUES are kit-docker-resource-bounds' job), the script's own
  rm targets $NAME only.
- kit-docker-resource-bounds: the docker create logical line parses to
  --memory=<N>g with N <= 8 and a --cpuset-cpus set (ranges expanded to
  integers, so 0-4,10-14 == 0,1,2,3,4,10,11,12,13,14) whose intersection with
  the serving cores {5..9, 15..19} is empty.
- kit-docker-create-single-line: exactly one `docker create` logical line
  (backslash continuations joined) and every --gpus/--cpuset-cpus/--memory
  occurrence in the script lives on it -- nothing to delete outside the
  parsed line.
- kit-ab-both-orders: the timing loop's `for order in (...)` tuple is exactly
  ("AB", "BA") and the loop body still picks the sequence by
  `if order == "AB" else` (order effect is a paired statistic).
- kit-no-prod-container-verbs: greps the script for production container verbs.
- kit-receipt-paths: every written path literal in side_container.sh and
  ab_interleave.py is /tmp/m215-*, $PROBE_OUT (=/probe/out), $OUT or a bare
  relative name (no ~, no nvmodels, no checkout paths).
- kit-ab-driver-shape: ab_interleave.py parses; MS ladder, >=30 pairs both
  orders, real-routing population (multinomial, not uniform), MemAvailable gate,
  torch.equal reserved for self-stability only, tolerance constants present.
- kit-selfcheck-form: the 00/31 self-check shell script (scripts/precheck.sh)
  runs under a python3-stub node shell: /health + /metrics reachable -> OK;
  /health failing -> exit 3. (Its assertions are executable, so a broken
  precheck fails the kit checker rather than a window.)
- kit-check-inputs-shape: synth_scales' source pins the checkpoint read
  (read_scale_bytes + .view(torch.uint8) -- never .to(torch.int32), which
  truncates e8m0 bytes to 0), the SCALE_TENSORS [w1; w3] map stacking
  2*intermediate rows, and the row-span <= 15 guard -- exercised on an integer
  fixture through the same pure statistic the driver gates on. The real
  encoder is SM121-only: this Mac never imports it; proving prepare_weights
  passes is selftest_scales.py's job in the side container (window step 0).
- kit-check-no-mac-gpu-claim: scans every kit file for claims that the encode
  path (prepare_weights/编码器/逐位/内核) was proven 验证过/真跑过/复刻过 on a
  CPU/Mac -- such a claim is false by construction and FAILs the kit; the
  node-only selftest wording and honest disclaimers stand. (English claims are
  NOT policed by text patterns -- v1's English regex never converged; their
  ownership moved to the v2 fact pins below.)
- kit-selftest-guard-before-tilelang / kit-driver-guard-before-tilelang:
  ast-assert the platform guard (sys.platform not in (linux, linux2) -> rc 3)
  sits on an earlier line than every vllm./spark_ds41. tilelang import in
  selftest_scales.py / ab_interleave.py -- off the node the encode path is
  unreachable in code, so no prose can make it otherwise.
- kit-check-no-encoder-import: ast asserts kit_check.py itself imports no
  scale_codes / prepare_weights / *.tilelang module.
- v3 sidecar mode pins (EXECUTED under the docker stub, per mode):
  kit-sidecar-has-selftest-mode (argv selftest -> the -c string execs
  selftest_scales.py, never ab_interleave.py, and exactly one docker cp
  carries selftest_scales.py), kit-sidecar-ab-mode-unchanged (argv ab and
  no-arg -> the -c string is byte-exact 968b866b9's L46), 
  kit-sidecar-rejects-unknown-mode (argv foo -> rc 2, zero docker calls),
  kit-precheck-is-bash (precheck.sh shebang + README's bash invocation).
- v4 scope pins (ast, item 160 r2 defect, receipts 35ab85c2d8):
  kit-selftest-reads-module-scope (every driver.<attr> the selftest reads or
  writes must be a driver TOP-level def/class/assign/import name; missing
  ones reported with their defining function + line),
  kit-selftest-no-driver-attr-write (the selftest never assigns
  driver.<attr>; offenders printed with their line),
  kit-selftest-checkpoint-one-source (ONE checkpoint path source: the
  M215_CHECKPOINT_DIR env name the driver reads at its top-level
  CHECKPOINT_DIR binding; the selftest's --checkpoint may only bridge
  through that env, exported BEFORE load_module -- never onto the module).
- kit-sidecar-env-crosses-docker (v5 K4, item 160): the -e M215_CHECKPOINT_DIR
  segment lives on side_container.sh's create line, outside every .py the ast
  pins read, so the caller's export reaches the container process only through
  docker create -e. Executed: selftest mode under the docker stub with
  M215_CHECKPOINT_DIR exported by the CALLER; the recorded create argv must
  appear exactly once and carry -e M215_CHECKPOINT_DIR= with the caller's
  non-empty value (mutations: the env renamed to M215_DISABLED, the whole -e
  segment deleted).
- kit-sidecar-hub-bind (v6 K5, item 160 r2b): the create line's -v/--volume
  mount. r2b's FileNotFoundError(2): the side container had ZERO mounts, so
  M215_CHECKPOINT_DIR's /hub/... path was unreachable inside it -- the
  checkpoint behind the production container's Binds is 476 GB, docker cp is
  infeasible, so the only fix is the production bind itself, read-only.
  Executed: selftest AND ab modes under the stub (both share the create line);
  each must record exactly one create call whose -v/--volume values are
  exactly HUB_BIND, byte-for-byte (mutations: :rw, the bind twice, a wrong
  source, the bind moved into a selftest-only branch).
- kit-synth-scales-row-guard (v8 K7, item 160 r3): the synth_scales row guard
  evaluated as an ast expression against an INDEPENDENT n_rows over a
  _ShapeOnly shard stand-in (no torch): the six-row sum-vs-ask table must hold
  (true w13 [2304,2304] vs ask 4608 passes; missing shard / tail truncation /
  extra row / wrong ask each fire). A guard deriving n_rows from the shards is
  a tautology and fails the pin. Built-in mutations: the r3 per-shard any()
  form, a max() collapse, the guard deleted -- each bites this pin alone.
- kit-driver-closure-toplevel (v7 K6, item 160 r2c): pure-ast transitive
  closure over the driver functions the selftest reads (driver.<attr> refs to
  module-level defs). Every name such a function LOADS must resolve at its
  scope: a function local (params incl. *args/**kwargs, assignment targets,
  comprehension targets, except-as, the function's own name for recursion),
  a module-top-level name, or a builtin. Function-local `import` does NOT
  bind into the local set -- a deferred import inside a hoisted function is
  exactly r2c's defect. Roots = the selftest's driver.<attr> reads that are
  module-level defs; callees followed transitively (E is the selftest's real
  surface -- log/sha stay out, see the vararg note below). Failure form
  {func: {name: first_load_line}}. r2c bites: read_scale_bytes loads
  torch (L87-ish, import left inside main()) and safe_open (the
  safetensors import inside the body) -- NameError("name 'torch' is not
  defined") at selftest step 0. r2c-attribution: with *args not registered
  as locals, the same rule reports log: ['a'] (L102's *a parameter) --
  the coordinator's prototype false-positive; E scoping to the selftest's
  real surface (option b) keeps log out of the baseline instead of skipping
  JoinedStr (option a), which would blind K6 to unresolved names inside
  f-string interpolations.
 
No argument: pins + built-in mutations (34, each biting exactly its target pin
via the BITES map -- the parse pins are proven by the value mutations they
own; kit-docker-create-single-line guards the moved-flag shape).
argv[1]: path to a mutated copy of one kit file (side_container.sh,
ab_interleave.py, precheck.sh, selftest_scales.py, kit_check.py or README.md,
recognised by
content): the copy is checked in place of its original, in memory -- no kit
file is touched; rc=1 iff some pin FAILs.
"""
from __future__ import annotations

import ast
import builtins
import hashlib
import difflib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent  # the kit root (README.md lives there; the scripts sit in HERE)
STUB_LOG = Path("/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/m215-ab/local/stub.log")
SSH_STUB_BODY = '#!/bin/sh\necho "%s $*" >> ' + str(STUB_LOG) + "\nexit 97\n"
PROD_NAME = "spark-ds41f"
NAME_AB = "m215-ab"
NAME_SELFTEST = "m215-selftest"
IMAGE_DEFAULT = "spark-ds41f:tilelang-pfp4-A-1"
CKPT_DEFAULT = "/hub/DeepSeek-V4.1-Flash-1214"  # the launch passes it in -e (unchanged rule)
HUB_BIND = "/home/colin/nvmodels:/hub:ro"  # the production container's own read bind (K5, kept)



# ast.TryStar existed 3.10-3.13; 3.14+ folds it into ast.Try. Resolve once so
# the checker runs on any interpreter (the kit's own python version is not
# pinned to the node's 3.12).
TryStar = getattr(ast, "TryStar", ast.Try)

def check(skip_exec: frozenset[str] = frozenset(),
          overrides: dict[str, str] | None = None) -> list[tuple[str, str, str]]:
    results: list[tuple[str, str, str]] = []

    def pin(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, "PASS" if ok else "FAIL", detail))

    ov = overrides or {}
    script = ov.get("side_container.sh", (HERE / "side_container.sh").read_text(encoding="utf-8"))
    driver = ov.get("ab_interleave.py", (HERE / "ab_interleave.py").read_text(encoding="utf-8"))
    readme = ov.get("README.md", (KIT / "README.md").read_text(encoding="utf-8"))

    # ---- kit-no-prod-container-verbs: no node-side script may combine a
    # container verb with the production container's name (r5: precheck
    # inspect's the prod container, so the whole combination is policed across
    # the three scripts, not just the launcher).
    prod_verbs = []
    for fname, text in (("side_container.sh", script),
                        ("ab_interleave.py", driver),
                        ("precheck.sh", ov.get("precheck.sh",
                                               (HERE / "precheck.sh").read_text(encoding="utf-8")))):
        for i, l in enumerate(text.splitlines(), 1):
            s = l.strip()
            if s.startswith("#"):
                continue
            if re.search(r"docker\s+(start|kill|rm -f|rm)\b", s) and PROD_NAME in s:
                prod_verbs.append(f"{fname}:L{i}: {s[:60]}")
    pin("kit-no-prod-container-verbs", not prod_verbs, "; ".join(prod_verbs[:2]))

    # ---- the docker stub: records every docker call's argv (run --rm form) ----
    def make_stub_dir() -> tuple[Path, Path]:
        stub = Path(tempfile.mkdtemp(prefix="m215-stub-"))
        for tool in ("ssh", "scp", "sftp", "rsync"):
            (stub / tool).write_text(SSH_STUB_BODY % tool, encoding="utf-8")
            (stub / tool).chmod(0o755)
        (stub / "docker").write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "args = sys.argv[1:]\n"
            "log = open('" + str(stub / 'docker-calls.log') + "', 'a')\n"
            "log.write('\\x1f'.join(args) + '\\n')\n"
            "log.close()\n"
            "sys.exit(0)\n", encoding="utf-8")
        (stub / "docker").chmod(0o755)
        # the staging layout the window brief 3 builds: CAND_DIR names the
        # staged tree whose CHILD is the spark_ds41 package
        # (cand/spark_ds41/tilelang/moe.py -- strip-components=2 form)
        staging = stub / "staging" / "cand" / "spark_ds41" / "tilelang"
        staging.mkdir(parents=True, exist_ok=True)
        (staging / "moe.py").write_text("# candidate\n", encoding="utf-8")
        return stub

    def run_side_container(stub: Path, script_path: Path,
                           argv: tuple[str, ...] = (),
                           extra: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess, list]:
        (stub / "docker-calls.log").write_text("", encoding="utf-8")
        env = {**os.environ,
               "PATH": f"{stub}:{os.environ.get('PATH', '')}",
               "CAND_DIR": str(stub / "staging" / "cand"),
               "OUT": str(stub / "out"),
               "PAIRS": "2",
               "TILELANG_CACHE_DIR": str(stub / "out" / "tlcache")}
        if extra:
            env.update(extra)
        r = subprocess.run(["bash", str(script_path), *argv],
                           env=env, capture_output=True, text=True, timeout=120)
        calls = [l.split("\x1f") for l in
                 (stub / "docker-calls.log").read_text().splitlines() if l]
        return r, calls

    def docker_form(argv: tuple[str, ...] = ()) -> tuple[bool, str, list]:
        """Run side_container.sh under the stub and judge the run --rm FORM:
        exactly one docker call; it is `run --rm`; --entrypoint bash sits
        BEFORE the image tag; the probe image is the tag; no prod verb.
        Returns (ok, detail, calls)."""
        script_path = HERE / "side_container.sh"
        override_dir: Path | None = None
        if "side_container.sh" in ov:
            override_dir = Path(tempfile.mkdtemp(prefix="m215-scov-"))
            script_path = override_dir / "side_container.sh"
            script_path.write_text(ov["side_container.sh"], encoding="utf-8")
        stub = make_stub_dir()
        try:
            r, calls = run_side_container(stub, script_path, argv)
            bad = []
            if r.returncode != 0 and "usage" not in r.stdout:
                bad.append(f"rc={r.returncode}: {(r.stderr or r.stdout).strip()[:120]}")
            runs = [c for c in calls if c and c[0] == "run"]
            if len(calls) != 1 or len(runs) != 1:
                bad.append(f"{len(calls)} docker calls ({[c[:1] for c in calls]}), want exactly 1 run")
            else:
                run_args = runs[0]
                joined = " ".join(run_args)
                if "--rm" not in run_args:
                    bad.append("run lacks --rm (a dead container would hold the GPU)")
                if "--gpus all" not in joined:
                    bad.append("run lacks --gpus all")
                # 1228d D1: --entrypoint bash must precede the image tag, or
                # everything after the tag becomes a vLLM argument
                try:
                    ep_at = run_args.index("--entrypoint")
                    image_at = next(i for i, a in enumerate(run_args) if a == IMAGE_DEFAULT)
                    if ep_at > image_at:
                        bad.append("--entrypoint comes after the image tag (vLLM ENTRYPOINT trap)")
                    if run_args[ep_at + 1] != "bash":
                        bad.append(f"--entrypoint value is {run_args[ep_at + 1]!r}, want bash")
                except (ValueError, IndexError):
                    bad.append("run argv lacks --entrypoint bash or the image tag")
                if IMAGE_DEFAULT not in run_args:
                    bad.append(f"run does not use the probe image {IMAGE_DEFAULT}")
                binds = [run_args[i + 1] for i, a in enumerate(run_args)
                         if a in ("-v", "--volume") and i + 1 < len(run_args)]
                if HUB_BIND not in binds:
                    bad.append(f"binds {binds!r} lack the checkpoint mount {HUB_BIND}")
                envs = [run_args[i + 1] for i, a in enumerate(run_args)
                        if a == "-e" and i + 1 < len(run_args)]
                if not any(e.startswith("M215_CHECKPOINT_DIR=") and e.split("=", 1)[1]
                           for e in envs):
                    bad.append(f"-e values {envs!r} carry no M215_CHECKPOINT_DIR")
            return (not bad), "; ".join(bad[:4]), calls
        finally:
            shutil.rmtree(stub, ignore_errors=True)
            if override_dir is not None:
                shutil.rmtree(override_dir, ignore_errors=True)
    if "kit-docker-form-executed" in skip_exec:
        pin("kit-docker-form-executed", True, "not exercised (not this mutation's target)")
    else:
        ok, detail, _calls = docker_form(("ab",))
        pin("kit-docker-form-executed", ok, detail)

    # ---- kit-cmd-first-word (r5.5, 1228e DEVIATION-4): the same recorded
    # argv, judged standalone: the first element after the image tag must be
    # exactly -c and no element after the tag may equal bash (the entrypoint
    # would execute it as a script file -> rc 126). M-x (the `bash -c` CMD
    # rollback) must bite exactly this pin; M-y (entrypoint dropped) keeps
    # biting kit-docker-form-executed.
    if "kit-cmd-first-word" in skip_exec:
        pin("kit-cmd-first-word", True, "not exercised (not this mutation's target)")
    else:
        # judge ONLY the CMD family off the same recorded argv: the FORM pin
        # stays responsible for the entrypoint, so M-x (the `bash -c` CMD
        # rollback) bites exactly this pin and M-y (entrypoint dropped) keeps
        # biting kit-docker-form-executed alone.
        _ok, _detail, calls = docker_form(("ab",))
        runs = [c for c in calls if c and c[0] == "run"]
        notes = []
        if len(runs) != 1:
            notes.append(f"{len(runs)} runs recorded, want exactly 1")
        else:
            args = runs[0]
            try:
                tag_at = args.index(IMAGE_DEFAULT)
            except ValueError:
                notes.append(f"the stub's argv lacks the image tag {IMAGE_DEFAULT}")
            else:
                after = args[tag_at + 1:]
                if not after:
                    notes.append("run argv carries nothing after the image tag (no CMD)")
                else:
                    if after[0] != "-c":
                        notes.append(f"first CMD element after the image tag is "
                                     f"{after[0]!r}, want '-c' (1228e DEVIATION-4)")
                    if any(a == "bash" for a in after):
                        notes.append("a bare 'bash' element sits after the image tag "
                                     "(the entrypoint executes it as a script file, rc 126)")
        pin("kit-cmd-first-word", not notes, "; ".join(notes[:3]))

    # ---- kit-docker-resource-bounds: the (static) probe limits. The run --rm
    # form carries no --memory/--cpuset (the window owns the whole box); the
    # pin that REMAINS is the retired create-line parser's negation: the script
    # must carry no --memory= / --cpuset-cpus= limits at all (a limit would
    # resurrect the cgroup trap; the whole-node probe needs the whole GPU).
    mem_hits = [l.strip()[:60] for l in script.splitlines()
                if "--memory=" in l or "--cpuset-cpus=" in l]
    if "kit-docker-resource-bounds" in skip_exec:
        pin("kit-docker-resource-bounds", True, "not exercised (not this mutation's target)")
    else:
        pin("kit-docker-resource-bounds", not mem_hits, "; ".join(mem_hits[:2]))

    # ---- kit-receipt-paths ----
    offenders = []
    for fname, text in (("side_container.sh", script), ("ab_interleave.py", driver)):
        for i, l in enumerate(text.splitlines(), 1):
            s = l.strip()
            if s.startswith("#"):
                continue
            if "~/" in s:
                offenders.append(f"{fname}:L{i} ~/ in an executable line")
            if fname == "side_container.sh":
                # v6 K5: the create line's -v /home/colin/nvmodels:... is the
                # production READ mount, not a written receipt path -- nvmodels
                # stays banned everywhere else; the bind's exact bytes are K5's.
                s = re.sub(r"(?:-v|--volume)\s+/home/colin/nvmodels:\S+", "", s)
            if re.search(r"\bnvmodels\b", s) and fname == "side_container.sh":
                offenders.append(f"{fname}:L{i} nvmodels path")
    pin("kit-receipt-paths", not offenders, "; ".join(offenders[:3]))

    # ---- kit-ab-driver-shape ----
    bad = []
    tree = ast.parse(driver)
    src_consts = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)]
    # the r5 ladder: 1,2,3,4,8,15,16,32 (M=3 is the mega variant's upper edge)
    ms_ok = False
    for n in ast.walk(tree):
        if (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                and n.targets[0].id == "MS" and isinstance(n.value, ast.Tuple)):
            ms_ok = [e.value for e in n.value.elts] == [1, 2, 3, 4, 8, 15, 16, 32]
    if not ms_ok:
        bad.append("MS ladder missing or wrong (want 1,2,3,4,8,15,16,32)")
    order_loops = [n for n in ast.walk(tree) if isinstance(n, ast.For)
                   and isinstance(n.target, ast.Name) and n.target.id == "order"]
    if "for pair_idx in range(args.pairs)" not in driver or not order_loops:
        bad.append("interleave loop shape missing")
    if "torch.multinomial" not in driver:
        bad.append("routing is not the histogram population (multinomial)")
    if "mem_available_gib" not in driver or "MEM_MIN_GB" not in driver:
        bad.append("MemAvailable gate missing")
    if 'self_stable' not in driver or "torch.equal(o2, outs[tag])" not in driver:
        bad.append("self-stability torch.equal missing")
    if "rel_p99" not in driver or "rel_max" not in driver:
        bad.append("tolerance constants missing")
    if "has_decode_1bit" not in driver:
        bad.append("candidate 1-bit arm assertion missing")
    pin("kit-ab-driver-shape", not bad, "; ".join(bad[:3]))

    # ---- kit-ab-both-orders: the timing loop carries exactly both orders ----
    orders: list[str] = []
    if len(order_loops) != 1:
        orders.append(f"{len(order_loops)} 'for order' loops, want 1")
    else:
        loop = order_loops[0]
        elts = list(loop.iter.elts) if isinstance(loop.iter, ast.Tuple) else []
        names = [e.value for e in elts
                 if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        if len(elts) != 2 or len(names) != 2 or sorted(names) != ["AB", "BA"]:
            orders.append(f"order tuple is {names!r}, want exactly ('AB', 'BA')")
        holder = ast.Module(body=loop.body, type_ignores=[])
        by_order = [n for n in ast.walk(holder) if isinstance(n, ast.IfExp)
                    and isinstance(n.test, ast.Compare)
                    and isinstance(n.test.left, ast.Name) and n.test.left.id == "order"
                    and any(isinstance(o, ast.Eq) for o in n.test.ops)
                    and len(n.test.comparators) == 1
                    and isinstance(n.test.comparators[0], ast.Constant)
                    and n.test.comparators[0].value == "AB"]
        if not by_order:
            orders.append("loop body no longer branches on if order == 'AB' else")
    pin("kit-ab-both-orders", not orders, "; ".join(orders[:2]))

    # ---- kit-selfcheck-form: run scripts/precheck.sh under docker/nvidia-smi
    # stubs -- the r5 empty-GPU block. Three scenarios must land: clean -> rc 0,
    # a running spark-ds41f -> rc 3, a leftover probe container -> rc 3, a busy
    # GPU -> rc 3.
    pre = HERE / "precheck.sh"
    pre_tmp: Path | None = None
    if "precheck.sh" in ov:
        pre_tmp = Path(tempfile.mkdtemp(prefix="m215-preov-")) / "precheck.sh"
        pre_tmp.write_text(ov["precheck.sh"], encoding="utf-8")
        pre = pre_tmp
    if not pre.is_file():
        if pre_tmp is not None:
            shutil.rmtree(pre_tmp.parent, ignore_errors=True)
        pin("kit-selfcheck-form-executed", False, "scripts/precheck.sh missing")
    else:
        stub = Path(tempfile.mkdtemp(prefix="m215-pre-"))
        for tool in ("ssh", "scp", "sftp", "rsync"):
            (stub / tool).write_text(SSH_STUB_BODY % tool, encoding="utf-8")
            (stub / tool).chmod(0o755)
        # docker stub keyed off PRECHECK_MODE; nvidia-smi likewise
        (stub / "docker").write_text(
            "#!/usr/bin/env python3\n"
            "import os, sys\n"
            "args = ' '.join(sys.argv[1:])\n"
            "mode = os.environ.get('PRECHECK_MODE', 'clean')\n"
            "if 'inspect' in args:\n"
            "    print('false' if mode in ('clean', 'gpu-busy', 'leftover') else 'true')\n"
            "    sys.exit(0)\n"
            "if 'ps' in args.split()[0:1]:\n"
            "    if mode == 'leftover':\n"
            "        print('m215-leftover junk')\n"
            "    sys.exit(0)\n"
            "sys.exit(0)\n", encoding="utf-8")
        (stub / "docker").chmod(0o755)
        (stub / "nvidia-smi").write_text(
            "#!/usr/bin/env python3\n"
            "import os\n"
            "print('1234' if os.environ.get('PRECHECK_MODE') == 'gpu-busy' else '')\n", encoding="utf-8")
        (stub / "nvidia-smi").chmod(0o755)
        notes = []
        for mode, want_rc in (("clean", 0), ("prod-running", 3),
                              ("leftover", 3), ("gpu-busy", 3)):
            env = {**os.environ, "PATH": f"{stub}:{os.environ.get('PATH', '')}",
                   "PRECHECK_MODE": mode}
            r = subprocess.run(["bash", str(pre)], env=env, capture_output=True, text=True, timeout=60)
            if r.returncode != want_rc:
                notes.append(f"mode={mode}: rc={r.returncode} want {want_rc} "
                             f"({(r.stdout + r.stderr).strip()[:80]})")
        shutil.rmtree(stub, ignore_errors=True)
        if pre_tmp is not None:
            shutil.rmtree(pre_tmp.parent, ignore_errors=True)
        pin("kit-selfcheck-form-executed", not notes, "; ".join(notes))

    # ---- README shape (r5 headings: §2 single-source, §5 standalone container) ----
    pin("kit-readme-sections",
        all(k in readme for k in ("## 3. 逐位门设计", "## 2. import 清单与单源判断",
                                  "路径规则", "## 7. 只有窗口能答", "## 5. 独立容器配置")),
        "README must carry the designed sections")

    # ---- kit-check-inputs-shape: the scale INPUT contract, offline ----
    # The old synth_scales manufactured span-26 rows that died in the baseline's
    # prepare_weights (2026-12-27): this pin holds the input contract -- checkpoint
    # read (view(torch.uint8)), [w1; w3] row stacking to 2*intermediate / hidden,
    # and the <= 15 row-span gate on pure integer statistics. The REAL encoder is
    # SM121-only: proving "passes prepare_weights" is selftest_scales.py's job in
    # the side container (window step 0), never this Mac's.
    inp = []
    try:
        block, _shape, guard = synth_scales_src(driver)
        if "read_scale_bytes" not in block or ".view(torch.uint8)" not in driver:
            inp.append("synth_scales no longer reads via read_scale_bytes/"
                       ".view(torch.uint8)")
        if "SCALE_TENSORS" not in block:
            inp.append("synth_scales lost the checkpoint tensor map")
        rows = synth_block_fixture_rows(driver)
        spans, distinct = row_int_stats_offline(rows)
        if not guard.startswith("if max(spans) > 15"):
            inp.append(f"row-span guard moved/changed: {guard[:60]!r}")
        elif rows and max(spans) > 15:
            inp.append(f"fixture row spans {[s for s in spans if s > 15]} violate the guard")
        if rows and max(distinct) > 16:
            inp.append(f"fixture distinct-per-row {max(distinct)} impossible for 4-bit codes")
    except ValueError as e:
        inp.append(str(e))
    pin("kit-check-inputs-shape", not inp, "; ".join(inp[:3]))

    # ---- kit-check-no-mac-gpu-claim: no kit file may claim the encode path was
    # proven on a Mac/CPU. The prepare_weights/scale_codes encoder runs on SM121
    # only; a Mac-side text scan is all this offline checker may do. The pattern
    # is claim-directional (在 CPU/Mac 上验证/真跑/复刻过), so honest disclaimers
    # ("runs on the node only", "NOT re-verified from this Mac") stand.
    claims = []
    scan = (("README.md", readme), ("side_container.sh", script),
            ("ab_interleave.py", driver),
            ("precheck.sh", ov.get("precheck.sh",
                                   (HERE / "precheck.sh").read_text(encoding="utf-8"))),
            ("selftest_scales.py",
             (HERE / "selftest_scales.py").read_text(encoding="utf-8")))
    for fname, text in scan:
        body = re.sub(r"```.*?```", "", text, flags=re.S)  # fenced receipts are evidence, not claims
        body = "\n".join(l for l in body.splitlines()
                         if not l.strip().startswith("#"))
        for m2 in re.finditer(r"(?:CPU|Mac)[^.;\n]{0,12}(?:真跑|验证|复刻)过", body):
            claims.append(f"{fname}: {m2.group(0)[:48]!r}")
    pin("kit-check-no-mac-gpu-claim", not claims, "; ".join(claims[:2]))

    # ---- kit-cand-dir-consistent (r5): CAND_DIR is the staged tree whose CHILD
    # is the spark_ds41 package (the driver sys.path-inserts it; the script's
    # guard tests $CAND_DIR/spark_ds41/tilelang/moe.py). The brief's staging
    # line and the script's :? message must name the same value -- the r5.1
    # defect was the brief's env lines following its stale PROSE (1) instead of
    # its own command (2).
    want = "rtm215e/cand"  # the staged tree; its CHILD is the spark_ds41 package
    mmsg = re.search(r'CAND_DIR="\$\{CAND_DIR:\?([^}]*)\}', script)
    cd = []
    if mmsg is None or want not in mmsg.group(1):
        cd.append(f":? message carries {want!r}: {mmsg is not None}")
    if mmsg is not None and "cand/spark_ds41" in mmsg.group(1):
        cd.append(":? message still points CAND_DIR at the package root itself")
    if "$CAND_DIR/spark_ds41/tilelang/moe.py" not in script:
        cd.append("guard literal $CAND_DIR/spark_ds41/tilelang/moe.py missing")
    if "spark_ds41/tilelang/moe.py" not in script:
        cd.append("the staged-path guard is missing from the script")
    if readme.count("rtm215e/cand") < 2:
        cd.append(f"README names rtm215e/cand {readme.count('rtm215e/cand')}x, want >= 2")
    pin("kit-cand-dir-consistent", not cd, "; ".join(cd[:3]))

    # ---- v2 fact pins: the encode path is unreachable off the node. Ownership
    # of the statement is the code's shape (guard line vs import line; checker
    # imports), never a prose pattern -- v1's English regex was abandoned.
    # ---- kit-sha-view (r5.5, 1228e DEVIATIONS 6+7): the serializer must not
    # call .numpy() on tensors that still carry the fp8/bf16 dtype -- numpy()
    # has no buffer for either (TypeError 'Got unsupported ScalarType ...').
    # Offline the pin can only hold this layer (ast on both files); the REAL
    # fp8/bf16 byte path ran on the node in the 1228e window (sha 0275cb2d /
    # 2238d5a4 x_rows, m2 gate torch_equal with sha equality).
    st_sha = ov.get("selftest_scales.py",
                    (HERE / "selftest_scales.py").read_text(encoding="utf-8"))
    sha_notes = []
    if "view(torch.uint8)" not in driver or "view(torch.uint16)" not in driver:
        sha_notes.append("ab_interleave.py: the serializer lacks the fp8/bf16 "
                         "byte views (view(torch.uint8) / view(torch.uint16))")
    tree = ast.parse(driver)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "sha":
            body = ast.get_source_segment(driver, node) or ""
            if ".numpy()" in body:
                sha_notes.append("ab_interleave.py: sha() body still calls .numpy() directly")
    # the selftest delegates every hash to the driver's ONE serializer; any
    # .numpy() left in it serializes an fp8/bf16 tensor the way DEVIATIONS
    # 6+7 crashed (a def sha() of its own would fork the two implementations)
    if ".numpy()" in st_sha:
        sha_notes.append("selftest_scales.py: still serializes through .numpy() "
                         "(all hash sites must go through driver.sha)")
    if "driver.sha(" not in st_sha:
        sha_notes.append("selftest_scales.py: no driver.sha( call (the "
                         "single-source serializer contract)")
    pin("kit-sha-view", not sha_notes, "; ".join(sha_notes[:3]))

    selftest_text = ov.get("selftest_scales.py",
                           (HERE / "selftest_scales.py").read_text())
    facts = []
    guard, imp = platform_guard_line(selftest_text), first_tilelang_import_line(selftest_text)
    if guard == -1 or imp == -1 or guard >= imp:
        facts.append(f"selftest_scales.py guard@{guard} must precede first "
                     f"tilelang import@{imp}")
    pin("kit-selftest-guard-before-tilelang", not facts, "; ".join(facts[:2]))

    facts = []
    guard, imp = platform_guard_line(driver), first_tilelang_import_line(driver)
    if guard == -1 or imp == -1 or guard >= imp:
        facts.append(f"ab_interleave.py guard@{guard} must precede first "
                     f"tilelang import@{imp}")
    pin("kit-driver-guard-before-tilelang", not facts, "; ".join(facts[:2]))

    # ---- v4 scope pins (item 160 r2, receipts 35ab85c2d8) ----
    # v3 shipped the driver's scale names (CHECKPOINT_DIR / SCALE_TENSORS /
    # read_scale_bytes) as main() locals; the selftest's driver.<attr> reads
    # raised AttributeError (rc 4) before any encoder ran. K1: every attr the
    # selftest reads from (or writes to) the dynamically loaded driver must be
    # a driver TOP-level def/class/assign/import name, reported with where the
    # driver actually defines it. K2: the selftest never assigns driver.<attr>
    # (v3's L54 wrote CHECKPOINT_DIR onto a module nothing read). K3: one
    # checkpoint source -- the M215_CHECKPOINT_DIR env name the driver reads
    # at its top-level binding; the selftest's --checkpoint may only bridge
    # through it, exported BEFORE load_module.
    notes = selftest_scope_notes(selftest_text, driver)
    pin("kit-selftest-reads-module-scope", not notes, "; ".join(notes[:3]))

    notes = selftest_attr_write_notes(selftest_text)
    pin("kit-selftest-no-driver-attr-write", not notes, "; ".join(notes[:3]))

    notes = selftest_checkpoint_source_notes(selftest_text, driver)
    pin("kit-selftest-checkpoint-one-source", not notes, "; ".join(notes[:2]))

    facts = []
    for hit in encoder_import_lines(ov.get("kit_check.py",
                                           (HERE / "kit_check.py").read_text())):
        facts.append(f"kit_check.py imports {hit}")
    pin("kit-check-no-encoder-import", not facts, "; ".join(facts[:2]))

    # ---- r5 container pins. The mode triplet survives in a new form: the
    # script's two modes must launch the RIGHT script (selftest mode never
    # execs the A/B driver), refuse an unknown mode before any docker call,
    # and carry ONE JIT cache env (R5) across the docker boundary. K5's mount
    # byte-exactness also survives (both modes share the run block).

    def sidecar_run(argv: tuple[str, ...], extra: dict[str, str] | None = None):
        stub = make_stub_dir()
        script_path = HERE / "side_container.sh"
        override_dir: Path | None = None
        if "side_container.sh" in ov:
            # an argv[1] copy must be MEASURED, not shadowed by the tree's
            # original: same hosting rule as docker_form above
            override_dir = Path(tempfile.mkdtemp(prefix="m215-scov-"))
            script_path = override_dir / "side_container.sh"
            script_path.write_text(ov["side_container.sh"], encoding="utf-8")
        try:
            return run_side_container(stub, script_path, argv, extra)
        finally:
            shutil.rmtree(stub, ignore_errors=True)
            if override_dir is not None:
                shutil.rmtree(override_dir, ignore_errors=True)

    def run_c_string(calls) -> str | None:
        """The run's trailing bash -c value from the stub's calls log (the
        log joins argv with \\x1f; the -c value is one element)."""
        runs = [c for c in calls if c and c[0] == "run"]
        if not runs:
            return None
        args = runs[0]
        try:
            i = args.index("-c")
            return args[i + 1]
        except (ValueError, IndexError):
            return None

    if "kit-sidecar-has-selftest-mode" in skip_exec:
        pin("kit-sidecar-has-selftest-mode", True, "not exercised (not this mutation's target)")
    else:
        notes = []
        r, calls = sidecar_run(("selftest",))
        c = run_c_string(calls)
        if r.returncode != 0:
            notes.append(f"selftest mode rc={r.returncode}")
        if c is None or "selftest_scales.py" not in c:
            notes.append(f"bash -c lacks the selftest: {str(c)[:60]!r}")
        else:
            # judge the EXEC TARGET, not any mention: since 1228e DEVIATION-5
            # the selftest INNER legitimately COPIES ab_interleave.py beside
            # itself (selftest_scales loads the driver from its own directory)
            # -- only exec'ing it would be the defect.
            m_exec = re.search(r"exec \S+ (\S+cand-kit/\S+?)(?:\s--|\s$|$)", c)
            if m_exec is None:
                notes.append(f"no cand-kit exec target in {str(c)[:60]!r}")
            elif "selftest_scales.py" not in m_exec.group(1):
                notes.append(f"selftest mode execs {m_exec.group(1)!r}, want the selftest")
        pin("kit-sidecar-has-selftest-mode", not notes, "; ".join(notes[:3]))

    if "kit-sidecar-rejects-unknown-mode" in skip_exec:
        pin("kit-sidecar-rejects-unknown-mode", True, "not exercised (not this mutation's target)")
    else:
        notes = []
        r, calls = sidecar_run(("foo",))
        if r.returncode != 2:
            notes.append(f"rc={r.returncode}, want 2")
        if calls:
            notes.append(f"{len(calls)} docker calls before refusal, want 0")
        pin("kit-sidecar-rejects-unknown-mode", not notes, "; ".join(notes[:2]))

    # ---- K4' (r5, replaces kit-sidecar-env-crosses-docker's create form): the
    # run block carries BOTH envs across the docker boundary -- the checkpoint
    # path and ONE JIT cache name that equals the driver's module-top binding.
    if "kit-sidecar-env-crosses-docker" in skip_exec:
        pin("kit-sidecar-env-crosses-docker", True, "not exercised (not this mutation's target)")
    else:
        notes = []
        for caller_value, cache_value in ((CKPT_DEFAULT, "/tmp/m215-stub-cache"),):
            _r, calls = sidecar_run(("selftest",),
                                    extra={"M215_CHECKPOINT_DIR": caller_value,
                                           "TILELANG_CACHE_DIR": cache_value})
            runs = [c for c in calls if c and c[0] == "run"]
            if len(runs) != 1:
                notes.append(f"{len(runs)} runs, want exactly 1")
                continue
            envs = [runs[0][i + 1] for i, t in enumerate(runs[0])
                    if t == "-e" and i + 1 < len(runs[0])]
            ck = [e for e in envs if e.startswith("M215_CHECKPOINT_DIR=")]
            if not ck or ck[0].split("=", 1)[1] != caller_value:
                notes.append(f"-e M215_CHECKPOINT_DIR crosses as {ck!r}, want {caller_value!r}")
            caches = [e for e in envs if e.startswith("TILELANG_CACHE_DIR=")]
            if len(caches) != 1 or caches[0].split("=", 1)[1] != cache_value:
                notes.append(f"-e TILELANG_CACHE_DIR crosses as {caches!r}, want "
                             f"exactly [{cache_value!r}] (R5: one shared cache)")
        driver_cache = re.search(r'TILELANG_CACHE_DIR = os\.environ\.get\("(\w+)"\)', driver)
        if driver_cache is None or driver_cache.group(1) != "TILELANG_CACHE_DIR":
            notes.append("driver's module-top cache binding is not "
                         "os.environ.get(\"TILELANG_CACHE_DIR\")")
        pin("kit-sidecar-env-crosses-docker", not notes, "; ".join(notes[:3]))

    # ---- K5' (r5, replaces the create-form hub-bind): the run block's /hub
    # mount, byte-exact, in BOTH modes -- r2b's /hub FileNotFoundError lesson
    # unchanged (the 476 GB checkpoint cannot be docker cp'd, the bind is the
    # only fix); the :ro read-only form is part of the value.
    if "kit-sidecar-hub-bind" in skip_exec:
        pin("kit-sidecar-hub-bind", True, "not exercised (not this mutation's target)")
    else:
        notes = []
        for mode, mode_argv in (("selftest", ("selftest",)), ("ab", ("ab",))):
            _r, calls = sidecar_run(mode_argv)
            runs = [c for c in calls if c and c[0] == "run"]
            hubs: list[str] = []
            if len(runs) == 1:
                args = runs[0]
                hubs = [args[i + 1] for i, t in enumerate(args)
                        if t in ("-v", "--volume") and i + 1 < len(args)]
            if len(runs) != 1 or not any(h == HUB_BIND for h in hubs):
                notes.append(f"{mode}: runs={len(runs)} hubs={hubs!r} (want one {HUB_BIND})")
        pin("kit-sidecar-hub-bind", not notes, "; ".join(notes))

    # ---- K7 (v8): the synth_scales row-guard, EXECUTED over the guard's own
    # tokens with an INDEPENDENT n_rows. r3's step-0-ok/A/B-death: the guard
    # compared each shard to n_rows while the next line torch.cat's the shards
    # vertically -- w13's two [2304, 160] halves can never each equal 4608.
    # The six-row table exercises the sum-vs-ask semantics (row 1 is the r3
    # abort shape and must PASS); the tautology trap is policed inside k7_test
    # (a guard deriving n_rows from the shards fails the pin outright).
    if "kit-synth-scales-row-guard" in skip_exec:
        pin("kit-synth-scales-row-guard", True,
            "not exercised (not this mutation's target)")
    else:
        ok7, detail7 = k7_test(driver)
        pin("kit-synth-scales-row-guard", ok7, detail7)

    # ---- K6 (v7): the transitive-closure pin, EXECUTED. Verifies the whole
    # free-variable chain of every function the selftest reads, not the last
    # place a run died: every name in the closure must resolve at its scope
    # (function local, module top level, or builtin) -- a deferred import
    # inside a hoisted function does NOT resolve (r2c). E = the selftest's
    # real surface (option b): log/sha stay out (log's *a parameter would
    # false-report as log: ['a'] -- the coordinator's prototype false
    # positive; the *a rule itself is exercised by the convergence-table
    # replay in RESULTS v7, not by a live pin, so the pin keeps zero false
    # bites on the repaired tree). The convergence table's three rows are
    # re-verified by the built-in mutations kit-k6-row1-broken /
    # kit-k6-row3-only-torch: the fixed tree must come out {} (row 2), the
    # exact broken shapes are pinned as the rows demand.
    if "kit-driver-closure-toplevel" in skip_exec:
        pin("kit-driver-closure-toplevel", True, "not exercised (not this mutation's target)")
    else:
        selftest_text = ov.get("selftest_scales.py",
                               (HERE / "selftest_scales.py").read_text())
        report = k6_closure_unresolved(driver, selftest_text)
        fmt = str({f: sorted(d) for f, d in report.items()})
        # the closure probe lands beside the kit as a throwaway receipt of
        # what the pin saw (deleted by the finally below)
        probe_dir = Path(tempfile.mkdtemp(prefix="m215-k6-tl-"))
        try:
            (probe_dir / "probe.py").write_text(
                "# K6 transitive-closure probe (v7, item 160 r2c): pure-ast free-variable\n"
                "# resolution over the functions selftest_scales.py reads off the driver;\n"
                "# nothing here is imported by the kit -- see kit_check.k6_closure_unresolved.\n"
                "# verdict on the served tree: " + fmt + "\n",
                encoding="utf-8")
            pin("kit-driver-closure-toplevel", fmt == "{}",
                f"unresolved free variables {fmt}" + (f" -- probe {probe_dir}" if fmt != "{}" else ""))
        finally:
            shutil.rmtree(probe_dir, ignore_errors=True)

    notes = []
    pre_first = ((HERE / "precheck.sh").read_text()).splitlines()[:1]
    if pre_first != ["#!/bin/bash"]:
        notes.append(f"precheck.sh shebang is {pre_first!r}, want #!/bin/bash")
    pin("kit-precheck-is-bash", not notes, "; ".join(notes[:2]))

    # ---- r5.1 P1: the INNER string is EXECUTED on this Mac, both modes, with
    # /probe mapped onto a temp tree verbatim and the python3.12 exec replaced
    # by an argv-recording stub. The r5.1 defect: the cp's target directory
    # /probe/cand-kit was never created nor mounted -- the launcher's host-side
    # docker argv was correct while the container's first command died. The
    # INNER must run rc 0 and the stub must receive the script path UNDER
    # /probe/cand-kit/ (the defect's rollback mutation bites this pin).
    def inner_exec_notes() -> list[str]:
        notes1: list[str] = []
        stub = Path(tempfile.mkdtemp(prefix="m215-inner-"))
        try:
            probe = stub / "probe"
            (probe / "out").mkdir(parents=True)
            (probe / "kit").mkdir()
            for f in ("ab_interleave.py", "selftest_scales.py"):
                shutil.copy2(HERE / f, probe / "kit" / f)
            # the argv-recording stand-in for /usr/bin/python3.12
            pylog = stub / "py-calls.log"
            fake_py = stub / "fake-python3.12"
            fake_py.write_text(
                "#!/bin/sh\necho \"$*\" >> " + str(pylog) + "\nexit 0\n")
            fake_py.chmod(0o755)
            # both mode lines, in the script's order (selftest, then ab)
            text = ov.get("side_container.sh",
                          (HERE / "side_container.sh").read_text(encoding="utf-8"))
            inners = re.findall(r"INNER='([^']*)'", text)
            if len(inners) != 2:
                notes1.append(f"side_container.sh carries {len(inners)} INNER "
                              "assignments, want exactly 2 (selftest, ab)")
                return notes1
            for mode, raw_inner in zip(("selftest", "ab"), inners):
                # build the INNER exactly as the launcher does: expand it with
                # the launcher's own values
                inner = raw_inner.replace(
                    "$PAIRS", "2").replace("${SKIP_GATE:+ --skip-gate}", "")
                # /probe -> the temp tree; the exec's interpreter -> the stub
                inner = inner.replace("/probe/", str(probe) + "/")
                inner = inner.replace("/usr/bin/python3.12", str(fake_py))
                pylog.write_text("")  # per-mode log: this mode's call only
                r1 = subprocess.run(["bash", "-c", inner], capture_output=True,
                                    text=True, timeout=60,
                                    env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
                if r1.returncode != 0:
                    notes1.append(f"{mode}: INNER rc={r1.returncode} "
                                  f"{(r1.stderr.strip() or r1.stdout.strip()).splitlines()[:1]}")
                calls = pylog.read_text().splitlines() if pylog.exists() else []
                mode_script = "selftest_scales.py" if mode == "selftest" else "ab_interleave.py"
                if not any(mode_script in c and "/cand-kit/" in c for c in calls):
                    notes1.append(f"{mode}: the stub never received {mode_script} under "
                                  f"/cand-kit/ ({calls[:1]})")
        finally:
            shutil.rmtree(stub, ignore_errors=True)
        return notes1

    if "kit-inner-executed" in skip_exec:
        pin("kit-inner-executed", True, "not exercised (not this mutation's target)")
    else:
        notes1 = inner_exec_notes()
        pin("kit-inner-executed", not notes1, "; ".join(notes1[:3]))

    # ---- r5.1 P2: the staged-tree guard is EXECUTED against a stand-in cand/
    # laid out exactly as the brief's tar line builds it (strip-components=2:
    # cand/spark_ds41/tilelang/moe.py, plus the package's __init__.py the
    # driver's import face needs), with CAND_DIR taken from the brief's actual
    # export line (grepped out of the brief text and exec'd) and the docker
    # call stubbed. The guard loop must NOT abort, and the import face must
    # exist at $CAND_DIR/spark_ds41/__init__.py.
    def staged_guard_notes() -> list[str]:
        notes2: list[str] = []
        stub = Path(tempfile.mkdtemp(prefix="m215-guard-"))
        try:
            # the brief's layout: NODE_RT is the run dir, the tar line puts the
            # staged tree at NODE_RT/cand
            node_rt = stub / "rtm215e"
            cand = node_rt / "cand"
            pkg = cand / "spark_ds41" / "tilelang"
            pkg.mkdir(parents=True)
            (pkg / "moe.py").write_text("# candidate stand-in\n", encoding="utf-8")
            (cand / "spark_ds41" / "__init__.py").write_text("", encoding="utf-8")
            kit = stub / "kit"
            kit.mkdir()
            script_path = kit / "side_container.sh"
            text = ov.get("side_container.sh",
                          (HERE / "side_container.sh").read_text(encoding="utf-8"))
            script_path.write_text(text, encoding="utf-8")
            # the launcher's missing-file loop also demands the driver pair
            # beside itself in $HERE
            for f in ("ab_interleave.py", "selftest_scales.py"):
                shutil.copy2(HERE / f, kit / f)
            # a docker stub that answers the guard's probe (exit 0, no output)
            dk = stub / "docker"
            dk.write_text("#!/bin/sh\nexit 0\n")
            dk.chmod(0o755)
            # the brief's ACTUAL export line, grep'd from the brief text
            brief_text = (KIT / "window-brief.md").read_text(encoding="utf-8") \
                if (KIT / "window-brief.md").is_file() else ""
            m_exp = re.search(r"^export (CAND_DIR=\S+)$", brief_text, re.M)
            if m_exp is None:
                notes2.append("the brief carries no export CAND_DIR line")
                return notes2
            node_rt.mkdir(parents=True, exist_ok=True)
            env = {"PATH": f"{stub}:{os.environ.get('PATH', '/usr/bin:/bin')}",
                   "CAND_DIR": "",
                   "OUT": str(stub / "out"),
                   "TILELANG_CACHE_DIR": str(stub / "tlcache"),
                   "NODE_RT": str(node_rt),
                   "IMAGE": IMAGE_DEFAULT,
                   "PAIRS": "2"}
            r2 = subprocess.run(
                ["bash", "-c", f"{m_exp.group(1).replace('$NODE_RT', str(node_rt))}; "
                               f"export CAND_DIR; bash {script_path} selftest"],
                capture_output=True, text=True, timeout=60, env=env)
            if "ABORT" in r2.stdout or r2.returncode == 3:
                notes2.append(f"the guard aborted on the brief's own CAND_DIR layout: "
                              f"{r2.stdout.strip().splitlines()[:1]}")
            if not (cand / "spark_ds41" / "__init__.py").is_file():
                notes2.append("$CAND_DIR/spark_ds41/__init__.py missing (import face)")
        finally:
            shutil.rmtree(stub, ignore_errors=True)
        return notes2

    if "kit-staged-guard-executed" in skip_exec:
        pin("kit-staged-guard-executed", True, "not exercised (not this mutation's target)")
    else:
        notes2 = staged_guard_notes()
        pin("kit-staged-guard-executed", not notes2, "; ".join(notes2[:3]))

    # ---- r5.1 P3: the strip-components count is the SAME in the brief's
    # staging prose and its tar command (the r5.1 defect: prose said 1, the
    # command said 2, the env lines followed the prose).
    p3: list[str] = []
    brief_text = (KIT / "window-brief.md").read_text(encoding="utf-8") \
        if (KIT / "window-brief.md").is_file() else ""
    strip_nums = set(re.findall(r"--strip-components=(\d+)", brief_text))
    if len(strip_nums) > 1:
        p3.append(f"the brief carries {sorted(strip_nums)} strip-components values")
    if not strip_nums:
        p3.append("the brief carries no --strip-components line")
    pin("kit-strip-components-consistent", not p3, "; ".join(p3[:2]))

    # ---- r5.2 P4: the candidate tar is built ON THE MAC -- the head node's
    # checkout (PROD_SHA 5fce41e4) carries NO spark-ds41f-1221 tag (coordinator
    # measured git tag -l -> 0), so a node-side `git archive spark-ds41f-1221`
    # dies with `fatal: not a valid object name` before anything runs. The
    # brief must carry no node-side archive line: the only git archive sits in
    # the Mac-side 3.0 block, the tar crosses by scp, the node compares its
    # sha256 BEFORE extracting, and the extraction precedes the moe.py gate.
    p4: list[str] = []
    # executable lines only (sh-fence bodies, non-# lines): the prose EXPLAINS
    # the tag's absence and names the archive command; a node-side archive
    # would run bare (no `git -C <Mac checkout>`) inside an ssh heredoc
    for body in re.findall(r"```sh\n(.*?)```", brief_text, re.S):
        for line in body.splitlines():
            s = line.strip()
            if s.startswith("#"):
                continue
            if re.search(r"git\s+archive\s+spark-ds41f-1221", s) and "git -C /Volumes/" not in s:
                p4.append(f"node-side archive line: {s[:80]!r}")
    m_sha = re.search(r"H_CAND=\$\(shasum -a 256 \$RCP/cand-1221\.tar", brief_text)
    m_cmp = re.search(r"sha256sum ~/rtm215e/cand-1221\.tar", brief_text)
    m_tar = re.search(r"tar -x --strip-components=2 -C ~/rtm215e/cand -f ~/rtm215e/cand-1221\.tar", brief_text)
    m_gate = re.search(r"test -f ~/rtm215e/cand/spark_ds41/tilelang/moe\.py", brief_text)
    if m_sha is None:
        p4.append("the Mac-side H_CAND sha line is missing")
    if m_cmp is None or m_tar is None or m_gate is None:
        p4.append("the node-side compare/extract/gate chain is incomplete")
    else:
        if not (m_cmp.start() < m_tar.start() < m_gate.start()):
            p4.append("order violated: compare must precede extract must precede the moe.py gate")
    pin("kit-cand-tar-mac-side", not p4, "; ".join(p4[:3]))

    # ---- r5.2 P5: the probe-image gate pins the coordinator-measured id and
    # the two tilelang label keys with their values (the label key names are
    # the tilelang-pfp4 build's: local.spark-ds41f.tilelang.tree / .patch-head,
    # NOT spark-ds41f.tree).
    p5: list[str] = []
    want_id = "sha256:24bf64b3e1ec7b6af556578706ae68c8df40d6eff3dabf14915407cac8941323"
    for needle in (want_id,
                   "local.spark-ds41f.tilelang.tree",
                   "local.spark-ds41f.tilelang.patch-head",
                   "8a2a6bc6baa90703ce70297d3ee3de577a9cb37e",
                   "a68050d3c5ebde2ac4645f637e186323ae8bf781"):
        if needle not in brief_text:
            p5.append(f"the brief lost {needle[:48]!r}")
    if "spark.tilelang-tree" in brief_text:
        p5.append("the brief still names the retired label key spark.tilelang-tree")
    pin("kit-probe-image-gate-values", not p5, "; ".join(p5[:2]))

    # ---- r5.3 P6: the kit's OWN scripts are not in the node checkout either
    # (the head checkout is the production PROD_SHA 5fce41e4; the kit lives only
    # on the fork branch from 2ac1de08) -- r5/r5.1's
    # `cp ~/nvmodels/spark-ds41f/$E/scripts/$f` was four cannot-stat failures
    # under set -e. The brief's sh blocks must not read the node checkout's
    # kit paths; the scripts cross from the Mac by scp (3.1), and the node
    # compares against the Mac-side H_* values carried on the opener.
    p6: list[str] = []
    for body in re.findall(r"```sh\n(.*?)```", brief_text, re.S):
        for line in body.splitlines():
            s = line.strip()
            if s.startswith("#"):
                continue
            if "nvmodels/spark-ds41f/$E" in s:
                p6.append(f"sh block reads the node checkout's kit path: {s[:80]!r}")
    m_fwd = re.search(r"H_AB=\$H_AB H_ST=\$H_ST H_SC=\$H_SC H_PC=\$H_PC", brief_text)
    if m_fwd is None:
        p6.append("the opener carries no H_AB/H_ST/H_SC/H_PC forwarding (the node "
                  "compares against nothing)")
    if "sparkeb1a:rtm215e/kit/" not in brief_text:
        p6.append("the kit scp does not land in rtm215e/kit/")
    pin("kit-scripts-scp-from-mac", not p6, "; ".join(p6[:3]))

    # ---- r5.4 P7: the two 3.1 scp lines are EXECUTED, not read. The r5.3 pin
    # (E's value comes from the brief's 0.1 assignment -- the ONLY one)
    m_e_val = re.search(r"^E=(\S+)$", brief_text, re.M)
    E_NAME = m_e_val.group(1) if m_e_val else E
    # ---- r5.4 P7: the two 3.1 scp lines are EXECUTED, not read. The r5.3 pin
    # checked the wording and missed the behaviour (M-a: a source path that
    # does not exist on the Mac ran rc 0; M-b: the whole kit scp line commented
    # out ran rc 0 -- wording pins accept both). The pin lifts the scp lines
    # from the brief verbatim, replaces scp with a stub that copies each source
    # into a temp node tree (host:path -> TMP/<path>), and asserts: rc 0; every
    # SOURCE path exists on this checkout; every source's sha256 equals the
    # HASHED value it must carry (tar -> H_CAND, scripts -> the r5.1.3 table
    # values the brief itself prints in 3.0); the number of landed files equals
    # the number of sources. M-a and M-b must bite exactly this pin.
    def scp_exec_notes() -> list[str]:
        notes7: list[str] = []
        stub = Path(tempfile.mkdtemp(prefix="m215-scpexec-"))
        try:
            node_tree = stub / "rtm215e"
            # lift the two scp lines verbatim from 3.1 (other blocks carry
            # their own scp receipts lines -- scope to the staging block)
            scps = []
            b31 = re.search(r"### 3\.1 .*?```sh\n(.*?)```", brief_text, re.S)
            if b31 is not None:
                for line in b31.group(1).splitlines():
                    s = line.strip()
                    if s.startswith("scp ") and "sparkeb1a:" in s:
                        scps.append(s)
            if len(scps) != 2:
                notes7.append(f"{len(scps)} scp lines in the brief's sh blocks, want "
                              "exactly 2 (the tar and the four kit scripts) -- a "
                              "commented-out kit scp is M-b's rollback")
                return notes7
            # the H_* values the brief's own 3.0 block computes (execute it)
            relay = stub / "RCP"
            relay.mkdir()
            b30 = re.search(r"### 3\.0 .*?```sh\n(.*?)```", brief_text, re.S)
            if b30 is None:
                notes7.append("the brief lost its 3.0 block (the H_* source)")
                return notes7
            repo_root = KIT.parent.parent
            env30 = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "RCP": str(relay)}
            r30 = subprocess.run(["bash", "-c", b30.group(1)], capture_output=True,
                                 text=True, timeout=120, cwd=str(repo_root), env=env30)
            if r30.returncode != 0:
                notes7.append(f"the brief's 3.0 block failed on this Mac: "
                              f"{(r30.stderr or r30.stdout).strip().splitlines()[:1]}")
                return notes7
            vals = dict(p.split("=", 1) for p in
                        (relay / "3-relay-local.txt").read_text().split())
            # the scp stub: map host:path onto the temp node tree, cp for real
            scp_stub = stub / "scp"
            scp_stub.write_text(
                '#!/bin/sh\n'
                'dst="${@: -1}"\n'
                'for a in "$@"; do\n'
                '  [ "$a" = "$dst" ] && continue\n'
                '  case "$dst" in\n'
                '    sparkeb1a:rtm215e/cand-1221.tar) mkdir -p "$SCP_NODE/rtm215e"; cp "$a" "$SCP_NODE/rtm215e/cand-1221.tar" ;;\n'
                '    sparkeb1a:rtm215e/kit/) mkdir -p "$SCP_NODE/rtm215e/kit"; cp "$a" "$SCP_NODE/rtm215e/kit/" ;;\n'
                '  esac\n'
                'done\nexit 0\n')
            scp_stub.chmod(0o755)
            env = {"PATH": f"{stub}:{os.environ.get('PATH', '/usr/bin:/bin')}",
                   "E": E_NAME, "RCP": str(relay), "SCP_NODE": str(node_tree)}
            e_dir = repo_root / E_NAME / "scripts"
            e_ok = (repo_root / E_NAME).is_dir()
            for s in scps:
                r7 = subprocess.run(["bash", "-c", s], capture_output=True, text=True,
                                    timeout=60, env=env, cwd=str(repo_root))
                if r7.returncode != 0:
                    notes7.append(f"scp line failed: {r7.stderr.strip().splitlines()[:1]}")
            if notes7:
                return notes7
            if not e_ok:
                # E's value is P8's finding (kit-e-value-exists): the executed
                # scp mechanism itself still ran rc 0, so this pin stays green
                # and the M-e mutation bites exactly one pin
                return notes7
            # (2) every SOURCE path exists on the Mac checkout. Tokenise each
            # line: drop flags, the host:path target, redirects and the || row
            # guard; expand $E/$RCP from the environment the pin built.
            for s in scps:
                body = s.split("||", 1)[0]
                toks = body.replace("</dev/null", " ").split()
                for t in toks[1:]:
                    if t.startswith("-") or ":" in t or t == "</dev/null":
                        continue
                    if "$" not in t:
                        notes7.append(f"scp source is not a variable path: {t!r}")
                        continue
                    src = (t.replace("$RCP", str(relay))
                            .replace("$E", E_NAME))
                    if not os.path.isabs(src):
                        src = str(KIT.parent.parent / src)
                    if not os.path.exists(src):
                        notes7.append(f"scp source does not exist on the checkout: "
                                      f"{t!r} -> {src!r}")
            # (3) landed shas == the values 3.0 computed
            landed = {"cand-1221.tar": vals["H_CAND"],
                      "kit/ab_interleave.py": vals["H_AB"],
                      "kit/selftest_scales.py": vals["H_ST"],
                      "kit/side_container.sh": vals["H_SC"],
                      "kit/precheck.sh": vals["H_PC"]}
            for rel, want in landed.items():
                f = node_tree / "rtm215e" / rel
                if not f.is_file():
                    notes7.append(f"the scp stub never landed {rel}")
                    continue
                got = hashlib.sha256(f.read_bytes()).hexdigest()
                if got != want:
                    notes7.append(f"{rel} sha {got[:12]} != the 3.0 value {want[:12]}")
            # (4) landed count == source count (5: tar + 4 scripts)
            got_n = sum(1 for rel in landed
                        if (node_tree / "rtm215e" / rel).is_file())
            if got_n != len(landed):
                notes7.append(f"{got_n} of {len(landed)} expected files landed")
        finally:
            shutil.rmtree(stub, ignore_errors=True)
        return notes7

    if "kit-scp-exec" in skip_exec:
        pin("kit-scp-exec", True, "not exercised (not this mutation's target)")
    else:
        notes7 = scp_exec_notes()
        pin("kit-scp-exec", not notes7, "; ".join(notes7[:3]))

    # ---- r5.4 P8: $E's value is real on this checkout. The 0.1 block's
    # `E=experiments/2026-12-27-m215-microbench` is the ONLY assignment; the
    # opener forwards `E=$E` to every node block, so a stale value silently
    # points every block at a directory that does not exist (M-e's rollback).
    p8: list[str] = []
    m_e = re.search(r"^E=(\S+)$", brief_text, re.M)
    if m_e is None:
        p8.append("the brief carries no E= assignment")
    else:
        e_val = m_e.group(1)
        scripts_dir = KIT.parent.parent / e_val / "scripts"
        if not scripts_dir.is_dir():
            p8.append(f"E={e_val!r} does not exist on this checkout "
                      f"({scripts_dir} missing)")
        else:
            for f in ("ab_interleave.py", "selftest_scales.py",
                      "side_container.sh", "precheck.sh"):
                if not (scripts_dir / f).is_file():
                    p8.append(f"E's scripts dir lacks {f}")
    pin("kit-e-value-exists", not p8, "; ".join(p8[:2]))

    # ---- r5.4 P9: the staging overview paragraph (the first thing the worker
    # reads) must describe the CURRENT 3.0/3.1 flow -- r5.2 changed the command
    # and left the overview saying "archived over ssh to the node". The prose
    # must not carry the retired node-side unpack wording.
    p9: list[str] = []
    overview_at = brief_text.find("候选包与 kit 脚本的 staging")
    overview = brief_text[overview_at:overview_at + 600] if overview_at != -1 else ""
    if not overview:
        p9.append("the staging overview paragraph is missing")
    elif "经 ssh 解包" in overview:
        p9.append("the overview still says the tar is unpacked over ssh on the node")
    pin("kit-staging-overview-current", not p9, "; ".join(p9[:2]))

    # ---- r5 kit-dual-plan-geo: the two plan constructions share one GEO and
    # differ ONLY in narrow_codes (the causal-isolation ruling). ast over the
    # driver: both MoeExpertsV41Plan calls read the same **GEO / **kw sources,
    # and PLAN_KW_FALSE is dict(PLAN_KW_TRUE, narrow_codes=False).
    dtree = ast.parse(driver)
    builds = [n for n in ast.walk(dtree)
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
              and n.func.attr == "MoeExpertsV41Plan"]
    geo_notes = []
    if len(builds) != 2:
        geo_notes.append(f"{len(builds)} MoeExpertsV41Plan constructions, want exactly 2")
    else:
        for b in builds:
            kwnames = sorted(k.arg for k in b.keywords if k.arg)
            star = [k.value.id for k in b.keywords if k.arg is None]
            # both constructions splat the SAME geo literal first (**GEO) and
            # their kw dict second (**kw_t / **kw_f) -- the geo must be shared
            if star and star[0] != "GEO":
                geo_notes.append(f"construction at L{b.lineno} splats {star}, want **GEO **kw")
            if kwnames != []:
                geo_notes.append(f"construction at L{b.lineno} passes extra kwargs {kwnames}")
        # the SECOND splat of each construction is its kw dict (the first is
        # **GEO): the pair must be kw_t then kw_f
        kw_names = [k.value.id for b in builds for k in b.keywords if k.arg is None][1::2]
        if kw_names != ["kw_t", "kw_f"]:
            geo_notes.append(f"kw dicts {kw_names!r} are not the True/False pair (kw_t/kw_f)")
        if "PLAN_KW_FALSE = dict(PLAN_KW_TRUE, narrow_codes=False)" not in driver:
            geo_notes.append("PLAN_KW_FALSE is not dict(PLAN_KW_TRUE, narrow_codes=False)")
        if "plans[\"cand\"].has_decode_1bit" not in driver:
            geo_notes.append("the candidate arming assertion is missing")
        if "plans[\"base\"].has_decode_1bit" not in driver:
            geo_notes.append("the baseline disarm assertion is missing")
    pin("kit-dual-plan-geo", not geo_notes, "; ".join(geo_notes[:3]))

    # ---- r5 kit-shape-selfcheck-executed: run shape_selfcheck.py and require
    # rc 0 (the 14 construction sites execute torch-free and bind to the
    # candidate package's contract lines; r2-r4's four window deaths were all
    # construction-shape defects invisible to py_compile).
    if "kit-shape-selfcheck-executed" in skip_exec:
        pin("kit-shape-selfcheck-executed", True, "not exercised (not this mutation's target)")
    else:
        selfcheck = HERE / "shape_selfcheck.py"
        if not selfcheck.is_file():
            pin("kit-shape-selfcheck-executed", False, "scripts/shape_selfcheck.py missing")
        else:
            r = subprocess.run([sys.executable, str(selfcheck)], capture_output=True,
                               text=True, timeout=120, cwd=str(HERE.parent))
            pin("kit-shape-selfcheck-executed", r.returncode == 0 and not r.stderr.strip(),
                f"rc={r.returncode} {(r.stderr.strip() or r.stdout.strip().splitlines()[:1])[:1]}"
                if r.returncode or r.stderr.strip() else "")

    # ---- r5 kit-no-docker-exec-prod: no kit line combines docker exec with
    # spark-ds41f (the r2-r4 probe was never allowed to exec into the serving
    # container; the run --rm form has no exec at all).
    exec_hits = []
    # the three node-side scripts only (README/brief prose names the ban
    # itself; the executable surfaces must not carry the combination)
    for fname, text in (("side_container.sh", script),
                        ("ab_interleave.py", driver),
                        ("precheck.sh", ov.get("precheck.sh",
                                               (HERE / "precheck.sh").read_text(encoding="utf-8")))):
        for i, l in enumerate(text.splitlines(), 1):
            s = l.strip()
            if s.startswith("#"):
                continue
            if re.search(r"docker\s+exec\b", s) and PROD_NAME in s:
                exec_hits.append(f"{fname}:L{i}")
    pin("kit-no-docker-exec-prod", not exec_hits, "; ".join(exec_hits[:3]))

    # ---- r5 kit-image-tag-single-source: the probe image tag is one value in
    # the script's default and the README (a drift here is a window abort).
    img = []
    m_img = re.search(r'IMAGE="\$\{IMAGE:-(\S+)\}"', script)
    if m_img is None or m_img.group(1) != IMAGE_DEFAULT:
        img.append(f"script IMAGE default is {m_img.group(1) if m_img else '<none>'!r}")
    if IMAGE_DEFAULT not in readme:
        img.append("README never names the probe image")
    pin("kit-image-tag-single-source", not img, "; ".join(img[:2]))
    return results


def match_original(copy_text: str) -> str | None:
    """Which kit file does an argv[1] mutated copy replace? Nearest content wins."""
    best: str | None = None
    best_r = 0.0
    for fname, path in (("side_container.sh", HERE / "side_container.sh"),
                        ("ab_interleave.py", HERE / "ab_interleave.py"),
                        ("precheck.sh", HERE / "precheck.sh"),
                        ("selftest_scales.py", HERE / "selftest_scales.py"),
                        ("kit_check.py", HERE / "kit_check.py"),
                        ("README.md", KIT / "README.md")):
        r = difflib.SequenceMatcher(None, copy_text,
                                    path.read_text(encoding="utf-8")).ratio()
        if r > best_r:
            best, best_r = fname, r
    return best if best is not None and best_r > 0.5 else None


def synth_scales_src(driver_text: str) -> tuple[str, str, str]:
    """synth_scales' whole source block from ab_interleave.py's text, the shape
    line, and the guard line -- a text contract the offline checker can pin
    without importing the driver (torch/GPU stay out of the Mac)."""
    m = re.search(r"    def synth_scales\(n_rows\):\n(?:        .*\n|\n)*", driver_text)
    if m is None:
        return "", "", ""
    block = m.group(0)
    shape = next((l.strip() for l in block.splitlines()
                  if "expand(" in l or "unsqueeze(0).expand" in l), "")
    guard = next((l.strip() for l in block.splitlines() if "if max(spans)" in l), "")
    return block, shape, guard


def row_int_stats_offline(rows: list[list[int]]) -> tuple[list[int], list[int]]:
    """Pure integer twin of ab_interleave.row_int_stats, fed from the checker's
    own fixture -- same statistic the driver gates on, no torch."""
    spans, distinct = [], []
    for r in rows:
        spans.append(max(r) - min(r))
        distinct.append(len(set(r)))
    return spans, distinct


FIXTURE = {  # 6 checkpoint-like rows: [w1 x3][w3 x3]; spans 1..3, distinct 2..3
    "w1": [[120, 121, 120, 120, 122, 120], [119, 119, 121, 119, 120, 119],
           [122, 121, 122, 122, 121, 122]],
    "w3": [[121, 122, 121, 123, 121, 121], [124, 124, 123, 124, 122, 124],
           [120, 120, 120, 121, 120, 120]],
}


def synth_block_fixture_rows(driver_text: str) -> list[list[int]]:
    """Build the checker's fixture rows FROM the pinned source text itself: the
    fixture values only ever enter through SCALE_TENSORS-mapped tensors, the
    [w1; w3] order comes from the driver's own SCALE_TENSORS map (w13[0]=w1,
    w13[1]=w3) feeding the block's torch.cat."""
    i1 = driver_text.find("experts.0.w1.scale")
    i3 = driver_text.find("experts.0.w3.scale")
    if i1 == -1 or i3 == -1 or i1 > i3:
        raise ValueError(f"driver lost the [w1; w3] checkpoint read order: "
                         f"w1@{i1} w3@{i3}")
    return FIXTURE["w1"] + FIXTURE["w3"]


class _ShapeOnly:
    """A minimal stand-in for a checkpoint scale shard: only ``.shape`` -- no
    torch, no bytes. A 1-D shape (length 1) still reads shape[0] correctly for
    a guard that only ever indexes dim 0."""

    def __init__(self, rows: int):
        self.shape = (rows, 160)


def k7_test(driver_text: str) -> tuple[bool, str]:
    """K7 (v8): evaluate synth_scales' row-guard TEST as an ast expression over
    the driver's exact tokens -- ``sum(t.shape[0] ...) != n_rows`` is only
    provable against an INDEPENDENT n_rows, never against a value derived from
    the same shards (the coordinator's first prototype computed n_rows from
    sum(shapes): the guard was a mathematical tautology and all six rows
    passed). Semantics, not a literal pin: the comparison must hold the row
    sources apart. No torch import -- the shards are _ShapeOnly.
    Returns (ok, detail); detail cites the failed table rows."""
    m = re.search(r"    def synth_scales\(n_rows\):\n(?:        .*\n|\n)*", driver_text)
    if m is None:
        return False, "synth_scales block not found in the driver"
    try:
        tree = ast.parse(textwrap.dedent(m.group(0)))
    except SyntaxError as exc:  # noqa: BLE001 - the guard's removal IS the pin's failure
        return False, f"synth_scales block no longer parses: {exc}"
    fn = next((n for n in ast.walk(tree)
               if isinstance(n, ast.FunctionDef) and n.name == "synth_scales"), None)
    if fn is None:
        return False, "synth_scales def not found in the parsed block"

    def _references_n_rows(test: ast.expr) -> bool:
        return any(isinstance(n, ast.Name) and n.id == "n_rows" for n in ast.walk(test))

    # the row guard is THE if-statement referencing n_rows (the span and
    # distinct gates never name it); the deleted-guard mutation leaves none,
    # and a per-shard any(...) form is judged by the six-row TABLE itself
    # (row 1 is r3's real abort shape -- the demonstration the pin exists for)
    row_tests = [n.test for n in ast.walk(fn)
                 if isinstance(n, ast.If) and _references_n_rows(n.test)]
    if len(row_tests) != 1:
        return False, (f"synth_scales body carries {len(row_tests)} if-tests "
                       "referencing n_rows (want exactly 1: the row guard)")
    tests = row_tests
    # the guard must read the row totals as a separate quantity -- any form
    # that derives n_rows from the shards defeats the comparison
    test_src = ast.unparse(tests[0])
    if re.search(r"n_rows\s*=|sum\s*\(\s*\w+\s*\)", test_src):
        return False, f"guard derives n_rows from the shards: {test_src!r}"
    w13_rows, w2_rows = 2304, 5120  # the real checkpoint's per-shard row counts
    # (row 1) w13 true shape [2304, 2304], caller wants the cat's 4608 -> pass;
    # (row 2) w2 true shape [5120], caller wants 5120 -> pass;
    # (row 3) w13 missing a shard [2304] vs 4608 -> raise;
    # (row 4) w13 tail-truncated [2304, 2303] -> raise;
    # (row 5) w13 one row extra [2304, 2305] -> raise;
    # (row 6) caller asks the wrong count [2304, 2304] vs 2304 -> raise.
    cases = [
        ((2304, 2304), 2 * w13_rows, False),
        ((5120,), w2_rows, False),
        ((2304,), 2 * w13_rows, True),
        ((2304, 2303), 2 * w13_rows, True),
        ((2304, 2305), 2 * w13_rows, True),
        ((2304, 2304), 2304, True),
    ]
    # names go into eval's GLOBALS: a generator expression's implicit function
    # scope reads globals/only-builtins from the eval globals dict -- a locals
    # dict would leave sum/any unresolved inside the genexp (NameError) and
    # every row would report as a raising guard
    bad = []
    for shape, ask, should_raise in cases:
        env = {"__builtins__": {},
               "n_rows": ask, "tensors": [_ShapeOnly(r) for r in shape],
               "any": any, "all": all, "max": max, "min": min, "sum": sum,
               "len": len, "tuple": tuple, "list": list}
        try:
            raised = bool(eval(compile(ast.Expression(body=tests[0]),
                                       "<k7>", "eval"), env))
        except Exception as exc:  # noqa: BLE001 - a raising guard test fails the row
            bad.append(f"{shape} vs {ask}: raised {type(exc).__name__} ({should_raise=})")
            continue
        if raised != should_raise:
            bad.append(f"{shape} vs ask={ask}: guard {'fired' if raised else 'passed'}, "
                       f"want {'raise' if should_raise else 'pass'}")
    return (not bad), "; ".join(bad[:3])


def first_tilelang_import_line(text: str) -> int:
    """Earliest line of any vllm./spark_ds41. tilelang import in ``text``'s
    AST (-1 when none)."""
    lines = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        if any(".tilelang" in n or n.startswith("tilelang") for n in names):
            lines.append(node.lineno)
    return min(lines) if lines else -1


def platform_guard_line(text: str) -> int:
    """Line of the platform guard: ``if sys.platform not in ("linux", ...)`` (or
    a name assigned from it) whose body returns 3 -- -1 when absent."""
    tree = ast.parse(text)
    platform_names = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Attribute)
                and node.value.attr == "platform"
                and isinstance(node.value.value, ast.Name)
                and node.value.value.id == "sys"):
            platform_names.add(node.targets[0].id)
    for node in ast.walk(tree):
        if not (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)):
            continue
        left = node.test.left
        is_plat = ((isinstance(left, ast.Attribute) and left.attr == "platform"
                    and isinstance(left.value, ast.Name) and left.value.id == "sys")
                   or (isinstance(left, ast.Name) and left.id in platform_names))
        if not is_plat or not any(isinstance(o, ast.NotIn) for o in node.test.ops):
            continue
        if not any(isinstance(c, (ast.Tuple, ast.List))
                   and any(isinstance(e, ast.Constant) and e.value == "linux"
                           for e in c.elts)
                   for c in node.test.comparators):
            continue
        body_src = ast.unparse(ast.Module(body=node.body, type_ignores=[]))
        if "return 3" in body_src or "sys.exit(3)" in body_src:
            return node.lineno
    return -1


def load_module_binding(stree: ast.Module) -> tuple[str | None, int]:
    """The selftest's dynamically loaded driver module: the (name, line) the
    load_module(...) result is bound to -- (None, -1) when absent."""
    for node in ast.walk(stree):
        if (isinstance(node, ast.Assign) and node.targets
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "load_module"):
            return node.targets[0].id, node.lineno
    return None, -1


def driver_toplevel_names(dtree: ast.Module) -> set[str]:
    """Every name the driver binds at TOP level: def/class/assign/import
    (K1's whitelist). Guarded bodies (if/try/with/for) descend one level --
    a name behind ``if __name__ == "__main__":`` is still module scope."""
    names: set[str] = set()

    def collect(stmt: ast.stmt) -> None:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(stmt.name)
        elif isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                names.update(n.id for n in ast.walk(t) if isinstance(n, ast.Name))
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            names.add(stmt.target.id)
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            for a in stmt.names:
                names.add(a.asname or a.name.split(".")[0])
        elif isinstance(stmt, (ast.If, ast.Try, TryStar, ast.With,
                               ast.For, ast.While)):
            for s in list(stmt.body) + list(getattr(stmt, "orelse", [])) \
                    + list(getattr(stmt, "finalbody", [])):
                collect(s)

    for s in dtree.body:
        collect(s)
    return names


def driver_function_binding_sites(dtree: ast.Module) -> dict[str, tuple[str, int]]:
    """name -> (innermost enclosing function, line) for every binding that is
    NOT at module top level -- K1's "where the name actually lives" report."""
    sites: dict[str, tuple[str, int]] = {}
    stack: list[str] = []

    def bind(name: str, lineno: int) -> None:
        if stack:
            sites.setdefault(name, (stack[-1], lineno))

    def target_names(target: ast.expr) -> None:
        for n in ast.walk(target):
            if isinstance(n, ast.Name):
                bind(n.id, getattr(target, "lineno", 0))

    class V(ast.NodeVisitor):
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            bind(node.name, node.lineno)
            stack.append(node.name)
            for s in node.body:
                self.visit(s)
            stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            bind(node.name, node.lineno)
            stack.append(node.name)
            for s in node.body:
                self.visit(s)
            stack.pop()

        def visit_Assign(self, node: ast.Assign) -> None:
            for t in node.targets:
                target_names(t)
            self.generic_visit(node)

        def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
            target_names(node.target)
            self.generic_visit(node)

        def visit_AugAssign(self, node: ast.AugAssign) -> None:
            target_names(node.target)
            self.generic_visit(node)

        def visit_Import(self, node: ast.Import) -> None:
            for a in node.names:
                bind(a.asname or a.name.split(".")[0], node.lineno)

        def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
            for a in node.names:
                bind(a.asname or a.name, node.lineno)

        def visit_For(self, node: ast.For) -> None:
            target_names(node.target)
            self.generic_visit(node)

        def visit_With(self, node: ast.With) -> None:
            for item in node.items:
                if item.optional_vars is not None:
                    target_names(item.optional_vars)
            self.generic_visit(node)

    V().visit(dtree)
    return sites


def selftest_scope_notes(selftest_text: str, driver_text: str) -> list[str]:
    """K1 kit-selftest-reads-module-scope: every driver.<attr> the selftest
    touches (read or write) must be a name the driver binds at TOP level;
    missing names are reported with the function and line where the driver
    actually defines them."""
    stree, dtree = ast.parse(selftest_text), ast.parse(driver_text)
    binding, _line = load_module_binding(stree)
    if binding is None:
        return ["selftest never binds a load_module(...) result -- the driver module"]
    top = driver_toplevel_names(dtree)
    sites = driver_function_binding_sites(dtree)
    uses: dict[str, int] = {}
    for node in ast.walk(stree):
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == binding):
            uses.setdefault(node.attr, node.lineno)
    notes: list[str] = []
    for name, _ln in sorted(uses.items(), key=lambda kv: kv[1]):
        if name in top:
            continue
        if name in sites:
            fn, dline = sites[name]
            notes.append(f"{name} -> inside {fn}() L{dline}")
        else:
            notes.append(f"{name} -> not defined in the driver at all")
    return notes


def selftest_attr_write_notes(selftest_text: str) -> list[str]:
    """K2 kit-selftest-no-driver-attr-write: the selftest may never assign an
    attribute on the dynamically loaded driver module (v3's L54 wrote
    driver.CHECKPOINT_DIR -- a fresh module attr no driver code reads)."""
    stree = ast.parse(selftest_text)
    binding, _line = load_module_binding(stree)
    if binding is None:
        return ["selftest never binds a load_module(...) result -- the driver module"]
    notes: list[str] = []
    for node in ast.walk(stree):
        if not isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for t in targets:
            if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                    and t.value.id == binding):
                notes.append(f"selftest_scales.py L{node.lineno}: writes driver.{t.attr}")
    return notes


def _env_key(node: ast.AST) -> str | None:
    """Literal key of os.environ["K"] / os.environ.get("K") / os.getenv("K")."""
    if isinstance(node, ast.Subscript):
        v, s = node.value, node.slice
        if (isinstance(v, ast.Attribute) and v.attr == "environ"
                and isinstance(v.value, ast.Name) and v.value.id == "os"
                and isinstance(s, ast.Constant)):
            return s.value
        return None
    if isinstance(node, ast.Call):
        f = node.func
        if (isinstance(f, ast.Name) and f.id == "getenv"
                and node.args and isinstance(node.args[0], ast.Constant)):
            return node.args[0].value
        if (isinstance(f, ast.Attribute) and f.attr == "get"
                and isinstance(f.value, ast.Attribute) and f.value.attr == "environ"
                and isinstance(f.value.value, ast.Name) and f.value.value.id == "os"
                and node.args and isinstance(node.args[0], ast.Constant)):
            return node.args[0].value
    return None


def selftest_checkpoint_source_notes(selftest_text: str,
                                     driver_text: str) -> list[str]:
    """K3 kit-selftest-checkpoint-one-source: exactly ONE checkpoint path
    source may exist across the pair -- the M215_CHECKPOINT_DIR env name the
    driver reads at its top-level CHECKPOINT_DIR binding. The selftest's
    --checkpoint survives only as a bridge (export the env BEFORE
    load_module); a --checkpoint that never reaches that env is v3's second
    truth again."""
    stree, dtree = ast.parse(selftest_text), ast.parse(driver_text)
    notes: list[str] = []
    driver_envs: set[str] = set()
    for node in dtree.body:
        if (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "CHECKPOINT_DIR"
                        for t in node.targets)):
            for sub in ast.walk(node.value):
                k = _env_key(sub)
                if isinstance(k, str):
                    driver_envs.add(k)
    if not driver_envs:
        notes.append("driver CHECKPOINT_DIR binds no os.environ source -- "
                     "nothing the selftest exports reaches it")
    env_sets: list[tuple[str, int]] = []
    for node in ast.walk(stree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                k = _env_key(t)
                if isinstance(k, str):
                    env_sets.append((k, node.lineno))
    env_gets = {k for k in (_env_key(n) for n in ast.walk(stree))
                if isinstance(k, str)}
    _binding, load_line = load_module_binding(stree)
    args_refs = any(isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                    and n.value.id == "args" and n.attr == "checkpoint"
                    for n in ast.walk(stree))
    names = driver_envs \
        | {k for k, _ln in env_sets if "CHECKPOINT" in k} \
        | {k for k in env_gets if "CHECKPOINT" in k}
    if len(names) > 1:
        notes.append(f"two checkpoint env sources: {sorted(names)} -- one name only")
    bridged = any(k in driver_envs and ln < load_line for k, ln in env_sets)
    if args_refs and not bridged:
        notes.append(f"--checkpoint never reaches {sorted(driver_envs) or 'the driver'} "
                     f"before load_module (L{load_line}) -- a second truth")
    return notes


def encoder_import_lines(text: str) -> list[str]:
    """Imported modules touching the encoder: scale_codes, prepare_weights, or
    any module path ending in .tilelang (v2 fact F-c)."""
    hits = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] + [a.name for a in node.names]
        else:
            continue
        hits.extend(n for n in names
                    if "scale_codes" in n or "prepare_weights" in n
                    or n.endswith(".tilelang"))
    return hits


def _k6_toplevel_names(dtree: ast.Module) -> set[str]:
    names: set[str] = set()

    def collect(stmt: ast.stmt) -> None:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(stmt.name)
        elif isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                names.update(n.id for n in ast.walk(t) if isinstance(n, ast.Name))
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            names.add(stmt.target.id)
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            for a in stmt.names:
                names.add(a.asname or a.name.split(".")[0])
        elif isinstance(stmt, (ast.If, ast.Try, TryStar, ast.With,
                               ast.For, ast.While)):
            for s in list(stmt.body) + list(getattr(stmt, "orelse", [])) \
                    + list(getattr(stmt, "finalbody", [])):
                collect(s)

    for s in dtree.body:
        collect(s)
    return names


def _k6_module_functions(dtree: ast.Module) -> dict[str, ast.AST]:
    return {n.name: n for n in dtree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _k6_function_locals(fnode: ast.AST, fname: str) -> set[str]:
    """Params (incl. *args/**kwargs -- log's `a` is *a, the r2c-attribution),
    assignment/comprehension targets, except-as, nested def/class names, and
    the function's own name (recursion). Deliberately NOT function-local
    `import`s: a deferred import inside a hoisted function is exactly what
    r2c died on."""
    loc = {fname}

    def add_args(a: ast.arguments) -> None:
        for x in list(a.posonlyargs) + list(a.args) + list(a.kwonlyargs):
            loc.add(x.arg)
        if a.vararg is not None:
            loc.add(a.vararg.arg)
        if a.kwarg is not None:
            loc.add(a.kwarg.arg)

    for n in ast.walk(fnode):
        a = None
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            loc.add(n.name)
            a = n.args
        elif isinstance(n, ast.Lambda):
            a = n.args
        if a is not None:
            add_args(a)
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            loc.add(n.id)
        elif isinstance(n, ast.comprehension):
            for t in ast.walk(n.target):
                if isinstance(t, ast.Name):
                    loc.add(t.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            loc.add(n.name)
    return loc


def k6_closure_unresolved(driver_text: str, selftest_text: str) -> dict[str, dict[str, int]]:
    """K6: for every driver function the selftest reads (transitive closure
    over module-level callee calls), each Name load must resolve at its
    scope: function local (K6 locals, no deferred imports), module top
    level, or builtin. Returns {func: {unresolved_name: first_load_line}}."""
    dtree, stree = ast.parse(driver_text), ast.parse(selftest_text)
    top = _k6_toplevel_names(dtree)
    funcs = _k6_module_functions(dtree)
    binding = None
    for node in ast.walk(stree):
        if (isinstance(node, ast.Assign) and node.targets
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "load_module"):
            binding = node.targets[0].id
            break
    roots: set[str] = set()
    if binding is not None:
        for n in ast.walk(stree):
            if (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                    and n.value.id == binding and n.attr in funcs):
                roots.add(n.attr)
    seen: set[str] = set()
    frontier = sorted(roots)
    while frontier:
        fname = frontier.pop()
        if fname in seen:
            continue
        seen.add(fname)
        for n in ast.walk(funcs[fname]):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id in funcs and n.func.id not in seen):
                frontier.append(n.func.id)
    builtins_set = set(dir(builtins)) | {"__name__", "__file__", "__doc__",
                                         "__package__", "__spec__",
                                         "__loader__", "__builtins__"}
    report: dict[str, dict[str, int]] = {}
    for fname in sorted(seen):
        loc = _k6_function_locals(funcs[fname], fname)
        first: dict[str, int] = {}
        for n in ast.walk(funcs[fname]):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                if n.id not in loc and n.id not in top and n.id not in builtins_set:
                    first.setdefault(n.id, n.lineno)
        if first:
            report[fname] = first
    return report


def k6_transitive_closure_lines(driver_text: str) -> dict[str, dict[str, int]]:
    """Row 1's load lines for RESULTS/README quoting (L84 safe_open,
    L87 torch at the pinned tree 595acb835a)."""
    dtree = ast.parse(driver_text)
    funcs = _k6_module_functions(dtree)
    top = _k6_toplevel_names(dtree)
    builtins_set = set(dir(builtins))
    out: dict[str, dict[str, int]] = {}
    loc = _k6_function_locals(funcs["read_scale_bytes"], "read_scale_bytes")
    first: dict[str, int] = {}
    for n in ast.walk(funcs["read_scale_bytes"]):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            if n.id not in loc and n.id not in top and n.id not in builtins_set:
                first.setdefault(n.id, n.lineno)
    if first:
        out["read_scale_bytes"] = first
    return out


def hoist_imports(text: str, which: frozenset[str]) -> str:
    """Synthetic fix for the convergence table: move the named function-local
    imports (torch from main(), safetensors.safe_open from read_scale_bytes)
    to module top. Statement ranges come from the AST (lineno/end_lineno),
    never text slicing (§2.4)."""
    tree = ast.parse(text)
    lines = text.splitlines()
    ins_at = 1 + max(n.end_lineno for n in tree.body
                     if isinstance(n, (ast.Import, ast.ImportFrom)))
    cuts: set[int] = set()
    ins: list[str] = []
    for n in ast.walk(tree):
        if n.col_offset == 0:
            continue  # already at module top
        if isinstance(n, ast.Import):
            if "torch" in which and any(a.name == "torch" and not a.asname
                                        for a in n.names):
                cuts.update(range(n.lineno, n.end_lineno + 1))
                ins.append("import torch")
        elif isinstance(n, ast.ImportFrom):
            if "safe_open" in which and n.module == "safetensors" \
                    and any(a.name == "safe_open" for a in n.names):
                cuts.update(range(n.lineno, n.end_lineno + 1))
                ins.append("from safetensors import safe_open")
    if not cuts:
        return text
    out: list[str] = []
    for i, l in enumerate(lines, 1):
        if i == ins_at:
            out.extend(ins)
        if i not in cuts:
            out.append(l)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def main() -> int:
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    status_before = subprocess.run(
        ["git", "-C", str(KIT.parent.parent), "status", "--porcelain"],
        capture_output=True, text=True).stdout
    if arg:
        text = Path(arg).read_text(encoding="utf-8")
        target = match_original(text)
        if target is None:
            print(f"FAIL argv[1] {arg}: copy resembles no kit file")
            return 2
        results = check(overrides={target: text})
        problems = 0
        for name, status, detail in results:
            print(f"{status} {name}" + (f" ({detail})" if status == "FAIL" else ""))
            if status == "FAIL":
                problems += 1
        return 1 if problems else 0
    results = check()
    problems = 0
    for name, status, detail in results:
        print(f"{status} {name}" + (f" ({detail})" if status == "FAIL" else ""))
        if status == "FAIL":
            problems += 1
    print(f"-- baseline: {len(results) - problems} PASS, {problems} FAIL --")
    for name in MUTATIONS:
        died, line = run_mutation(name)
        print(f"MUTATION {'PASS' if died else 'FAIL'} {name}: {line}")
        if not died:
            problems += 1
    # the checker itself must leave no debris in the repo (the r5.4 incident:
    # a scenario scp stub mapped host:path onto the CWD and wrote
    # `sparkeb1a:rtm215e/kit/*` into the repo root) -- diff against the snapshot
    # taken before the run, so pre-existing edits are not counted
    dirty = subprocess.run(["git", "-C", str(KIT.parent.parent), "status", "--porcelain"],
                           capture_output=True, text=True).stdout.splitlines()
    before = set(status_before.splitlines())
    added = [l for l in dirty if l not in before]
    print(f"-- git status after the run: {len(added)} new entr"
          f"{'ies' if len(added) != 1 else 'y'}"
          f"{'' if not added else ': ' + '; '.join(a[:70] for a in added[:3])} --")
    if added:
        problems += 1
    print(f"-- total: {problems} problems --")
    return 1 if problems else 0


MUTATIONS = {
    # r5: prod_identity was the side-by-side form's guard; the new script has
    # no prod identity lines -- the prod-verb mutation lands on the precheck's
    # final echo (a verb + prod name on an executable line, judged by
    # kit-no-prod-container-verbs; the docker-call behaviour and every rc are
    # untouched, so it bites exactly that pin).
    "kit-no-prod-container-verbs": ('echo "precheck OK"',
                                    'echo "precheck OK"; docker kill spark-ds41f'),
    "kit-docker-entrypoint-dropped": ('--entrypoint bash -w /probe \\', '"$IMAGE" -w /probe \\'),
    # M-x: the 1228e DEVIATION-4 rollback -- the CMD goes back to `bash -c`.
    # The script stays syntactically valid; only the argv form changes, so
    # this must bite exactly kit-cmd-first-word.
    "kit-cmd-bash-word-restored": ('  "$IMAGE" -c "$INNER"', '  "$IMAGE" bash -c "$INNER"'),
    # M-view: the DEVIATION-6 rollback -- sha() reads the bytes through
    # numpy() directly again (the fp8/bf16 crash the 1228e window hit).
    "kit-sha-view-numpy-rollback": ('''def sha(t) -> str:
    return hashlib.sha256(_bytes_for_sha(t)).hexdigest()''',
                                    '''def sha(t) -> str:
    return hashlib.sha256(t.cpu().numpy().tobytes()).hexdigest()'''),
    # r5: the no-exec pin's own escape lives in precheck.sh -- on an echo line
    # (the no-exec pin scans it; the docker-call behaviour and the precheck rc
    # are untouched, so this bites exactly the no-exec pin).
    "kit-docker-rm-to-exec": ('echo "prod container running=$RUNNING"',
                              'echo "prod container running=$RUNNING"; docker exec spark-ds41f true'),
    "kit-docker-rm-flag-dropped": ('docker run --rm --name "$NAME"', 'docker run --name "$NAME"'),
    "kit-receipt-paths": ('OUT="${OUT:-/tmp/m215-ab}"', 'OUT="${OUT:-~/m215-ab}"'),
    "kit-ab-driver-shape": ("MS = (1, 2, 3, 4, 8, 15, 16, 32)", "MS = (1, 2, 4, 8, 15, 16, 32)"),
    "kit-ab-single-order": ('for order in ("AB", "BA"):', 'for order in ("AB",):'),
    "kit-ab-same-order-twice": ('for order in ("AB", "BA"):', 'for order in ("AB", "AB"):'),
    # r5: precheck is the empty-GPU block; the mutation turns its compute-apps
    # gate off (the dirty-GPU trap returns through the front door).
    "kit-selfcheck-form-executed": ('[ "$APPS" = "0" ] || { echo "ABORT: $APPS GPU compute app(s) alive; not firing the probe"; exit 3; }',
                                    '[ "$APPS" = "0" ] || { echo "ABORT: $APPS GPU compute app(s) alive; not firing the probe"; exit 0; }'),
    "kit-readme-sections": ("## 3. 逐位门设计", "## 3. （删除）"),
    "kit-check-inputs-shape-guard-off": (
        "        if max(spans) > 15:", "        if False and max(spans) > 15:"),
    "kit-check-no-mac-gpu-claim": (
        "- **路径规则**：Mac 侧 tee 落项目",
        "- 编码器逐位一致性已在 Mac 上验证过。\n- **路径规则**：Mac 侧 tee 落项目"),
    # r5: the CAND_DIR drift mutation moves to the script's :? message (the
    # brief's staging line names rtm215e/cand/spark_ds41; a message naming
    # anything else is the 2026-12-27 abort again).
    "kit-cand-dir-comment-only": (
        "then point CAND_DIR at rtm215e/cand}",
        "then point CAND_DIR at rtm215e/cand/spark_ds41}"),
    # r5: the driver's import block is now the single candidate-package import;
    # the mutation deletes the guard and re-inserts it AFTER that import (the
    # darwin trap -- a guard behind the import never runs).
    "kit-driver-guard-after-tilelang": (
        (
            ("    # Platform guard BEFORE any tilelang import (v2 fact pin\n"
             "    # kit-driver-guard-before-tilelang): the TileLang kernels run on the SM121\n"
             "    # node only; anywhere else this aborts cleanly (rc 3, receipt 00-abort.json)\n"
             "    # instead of dying inside the import. torch/safetensors themselves are\n"
             "    # module-top imports (v7) and load fine off the node -- the guard stays\n"
             "    # ahead of the tilelang imports only.\n"
             "    if sys.platform not in (\"linux\", \"linux2\"):\n"
             "        log(f\"ABORT: not a Linux side container (platform={sys.platform}); \"\n"
             "            \"the TileLang kernels run on the node only\")\n"
             "        try:\n"
             "            abort_out = Path(args.out)\n"
             "            abort_out.mkdir(parents=True, exist_ok=True)\n"
             "            (abort_out / \"00-abort.json\").write_text(json.dumps(\n"
             "                {\"reason\": \"not a Linux side container\", \"platform\": sys.platform},\n"
             "                indent=1, ensure_ascii=False), encoding=\"utf-8\")\n"
             "        except OSError as exc:\n"
             "            log(f\"00-abort.json not writable ({exc}); aborting without receipt\")\n"
             "        return 3\n"),
            "",
        ),
        (
            ("    log(\"PACKAGE IMPORT OK\", cmoe.__file__, f\"{time.time() - t0:.1f}s\")\n"),
            ("    log(\"PACKAGE IMPORT OK\", cmoe.__file__, f\"{time.time() - t0:.1f}s\")\n\n"
             "    if sys.platform not in (\"linux\", \"linux2\"):\n"
             "        log(f\"ABORT: not a Linux side container (platform={sys.platform}); \"\n"
             "            \"the TileLang kernels run on the node only\")\n"
             "        return 3\n"),
        ),
    ),
    "kit-selftest-guard-deleted": (
        "    plat = sys.platform\n"
        "    if plat not in (\"linux\", \"linux2\"):\n"
        "        print(f\"selftest skipped: not a Linux side container (platform={plat}); \"\n"
        "              \"TileLang prepare_weights runs on the node only\")\n"
        "        return 3",
        "    # platform guard deleted (mutation: tilelang would import on darwin)"),
    "kit-check-encoder-import-added": (
        "import tempfile\nimport textwrap\nfrom pathlib import Path",
        "import tempfile\nimport textwrap\nfrom pathlib import Path\n"
        "from vllm.models.deepseek_v4_1.tilelang import scale_codes  # noqa"),
    # r5: no docker cp any more (the run block binds the kit read-only); the
    # mode-validation mutation keeps its form against the new usage string.
    "kit-sidecar-mode-validation-removed": (
        "MODE=\"${1:-ab}\"\n"
        "if [ \"$MODE\" != ab ] && [ \"$MODE\" != selftest ]; then\n"
        "  echo \"usage: side_container.sh [ab|selftest] (default ab; got: $MODE)\"\n"
        "  exit 2\n"
        "fi\n",
        "MODE=\"${1:-ab}\"\n"
    ),
    # v5 K4 (r5 form): the coordinator's two documented escapes at the
    # container boundary -- the env renamed on the run block
    # (-e M215_DISABLED=...), and the whole -e segment deleted. Each must bite
    # kit-sidecar-env-crosses-docker and nothing else.
    "kit-sidecar-env-renamed-to-disabled": (
        '-e M215_CHECKPOINT_DIR="${M215_CHECKPOINT_DIR:-/hub/DeepSeek-V4.1-Flash-1214}"',
        '-e M215_DISABLED="${M215_CHECKPOINT_DIR:-/hub/DeepSeek-V4.1-Flash-1214}"',
    ),
    "kit-sidecar-env-deleted": (
        '  -e M215_CHECKPOINT_DIR="${M215_CHECKPOINT_DIR:-/hub/DeepSeek-V4.1-Flash-1214}" \\\n',
        "",
    ),
    # v6 K5 (r5 form): the run block's bind escapes -- :rw instead of the
    # production :ro, a wrong source path, the bind deleted (the r2b
    # FileNotFoundError), and the cache mount renamed (the R5 fork).
    "kit-sidecar-hub-bind-rw": (
        "  -v /home/colin/nvmodels:/hub:ro \\",
        "  -v /home/colin/nvmodels:/hub:rw \\",
    ),
    "kit-sidecar-hub-bind-wrong-source": (
        "  -v /home/colin/nvmodels:/hub:ro \\",
        "  -v /home/colin/other:/hub:ro \\",
    ),
    "kit-sidecar-hub-bind-deleted": (
        "  -v /home/colin/nvmodels:/hub:ro \\\n",
        "",
    ),
    "kit-sidecar-cache-env-renamed": (
        '  -e TILELANG_CACHE_DIR="$TILELANG_CACHE_DIR" \\',
        '  -e TILELANG_CACHE_DISABLED="$TILELANG_CACHE_DIR" \\',
    ),
    # v4: the current defect rebuilt exactly (two ordered replace pairs): the
    # top-level def is REMOVED from the module and re-inserted INSIDE main()
    # (v3's shape), so K1 must report read_scale_bytes as a main() local with
    # the def's line.
    # v7 K6 row 1: the current tree at the pinned commit 595acb835a (r2c
    # defect shape) -- both imports back inside their functions, produced by
    # the hoist machinery in reverse. Expected verdict: the row-1 literal.
    # v8 K7 (this round): the three documented escapes of the synth_scales row
    # guard -- back to the r3 per-shard any(), a max() collapsing the shards,
    # the guard deleted. Each must bite kit-synth-scales-row-guard and nothing
    # else (k7_test() serves the mutated copy to the pin).
    "kit-synth-guard-back-to-any": (
        "        if sum(t.shape[0] for t in tensors) != n_rows:",
        "        if any(t.shape[0] != n_rows for t in tensors):",
    ),
    "kit-synth-guard-max-collapse": (
        "        if sum(t.shape[0] for t in tensors) != n_rows:",
        "        if max(t.shape[0] for t in tensors) != n_rows:",
    ),
    "kit-synth-guard-deleted": (
        "        if sum(t.shape[0] for t in tensors) != n_rows:",
        "        if True:  # mutation: the row guard is deleted (always raises)",
    ),
    # v7 K6 rows 1 and 3 (r5 anchors: the module-top import lines carry the
    # "(v7, r2c)" comment of the current tree). Row 1: both imports back inside
    # their bodies -> {'read_scale_bytes': ['safe_open', 'torch']}. Row 3: only
    # torch hoisted -> {'read_scale_bytes': ['safe_open']}.
    "kit-k6-row1-broken": (
        (
            "from safetensors import safe_open  # module top (v7, r2c): the hoisted read_scale_bytes body needs it\n"
            "import torch  # module top (v7, r2c)\n",
            "",
        ),
        (
            "\"\"\"\n    import json\n",
            "\"\"\"\n    import json\n    from safetensors import safe_open\n",
        ),
        (
            "    log(\"PACKAGE IMPORT OK\", cmoe.__file__, f\"{time.time() - t0:.1f}s\")\n",
            "    log(\"PACKAGE IMPORT OK\", cmoe.__file__, f\"{time.time() - t0:.1f}s\")\n"
            "    import torch  # noqa: E402\n",
        ),
    ),
    "kit-k6-row3-only-torch": (
        (
            "from safetensors import safe_open  # module top (v7, r2c): the hoisted read_scale_bytes body needs it\n"
            "import torch  # module top (v7, r2c)\n",
            "import torch  # row-3 replay: only torch hoisted\n",
        ),
        (
            "\"\"\"\n    import json\n",
            "\"\"\"\n    import json\n    from safetensors import safe_open\n",
        ),
        (
            "    log(\"PACKAGE IMPORT OK\", cmoe.__file__, f\"{time.time() - t0:.1f}s\")\n",
            "    log(\"PACKAGE IMPORT OK\", cmoe.__file__, f\"{time.time() - t0:.1f}s\")\n"
            "    import torch  # noqa: E402\n",
        ),
    ),
    # v4 (r5 anchors: the docstring of the current tree). The current defect
    # rebuilt exactly (two ordered replace pairs): the top-level def is REMOVED
    # from the module and re-inserted INSIDE main() (v3's shape), so K1 must
    # report read_scale_bytes as a main() local with the def's line.
    "kit-scope-read-scale-bytes-into-main": (
        (
            "def read_scale_bytes(name):\n"
            "    \"\"\"One checkpoint scale tensor as raw uint8 bytes (CPU, no whole-layer\n"
            "    load). float8_e8m0fnu .to(torch.int32) converts through float and\n"
            "    truncates to 0 -- the 2026-12-27 misread; .view(torch.uint8) is the raw\n"
            "    bytes. Both torch and safe_open bind at module top (v7, r2c).\"\"\"\n"
            "    import json\n"
            "    with open(os.path.join(CHECKPOINT_DIR, \"model.safetensors.index.json\")) as f:\n"
            "        index = json.load(f)\n"
            "    shard = index[\"weight_map\"].get(name)\n"
            "    if shard is None:\n"
            "        raise RuntimeError(f\"checkpoint index has no tensor {name!r}\")\n"
            "    with safe_open(os.path.join(CHECKPOINT_DIR, shard), framework=\"pt\", device=\"cpu\") as f:\n"
            "        if name not in f.keys():\n"
            "            raise RuntimeError(f\"shard {shard} has no tensor {name!r}\")\n"
            "        return f.get_tensor(name).view(torch.uint8).cpu().contiguous()\n"
            "\n"
            "\n",
            "",
        ),
        (
            "def main() -> int:\n"
            "    ap = argparse.ArgumentParser()",
            "def main() -> int:\n"
            "    def read_scale_bytes(name):\n"
            "        \"\"\"r2's defect shape: the def moved inside main(), so the selftest's\n"
            "        driver.<attr> reads raise AttributeError at step 0.\"\"\"\n"
            "        import json\n"
            "        from safetensors import safe_open\n"
            "        return None\n"
            "\n"
            "    ap = argparse.ArgumentParser()",
        ),
    ),
    # v4: the second half of the same defect -- the selftest writing a
    # driver.<attr> (v3's L54) must be caught by K2 with its line number.
    "kit-selftest-driver-attr-write-added": (
        "        driver = load_module(\"m215_ab_interleave\",\n"
        "                             os.path.join(here, \"ab_interleave.py\"))",
        "        driver = load_module(\"m215_ab_interleave\",\n"
        "                             os.path.join(here, \"ab_interleave.py\"))\n"
        "        driver.CHECKPOINT_DIR = \"/x\""),
}

# which pin each built-in mutation must bite, exactly (default: its own name)
BITES = {
    "kit-docker-entrypoint-dropped": "kit-docker-form-executed",
    "kit-cmd-bash-word-restored": "kit-cmd-first-word",
    "kit-sha-view-numpy-rollback": "kit-sha-view",
    "kit-docker-rm-to-exec": "kit-no-docker-exec-prod",
    "kit-docker-rm-flag-dropped": "kit-docker-form-executed",
    "kit-ab-single-order": "kit-ab-both-orders",
    "kit-ab-same-order-twice": "kit-ab-both-orders",
    "kit-check-inputs-shape-guard-off": "kit-check-inputs-shape",
    "kit-check-no-mac-gpu-claim": "kit-check-no-mac-gpu-claim",
    "kit-cand-dir-comment-only": "kit-cand-dir-consistent",
    "kit-driver-guard-after-tilelang": "kit-driver-guard-before-tilelang",
    "kit-selftest-guard-deleted": "kit-selftest-guard-before-tilelang",
    "kit-check-encoder-import-added": "kit-check-no-encoder-import",
    "kit-sidecar-mode-validation-removed": "kit-sidecar-rejects-unknown-mode",
    "kit-scope-read-scale-bytes-into-main": "kit-selftest-reads-module-scope",
    "kit-selftest-driver-attr-write-added": "kit-selftest-no-driver-attr-write",
    "kit-k6-row1-broken": "kit-driver-closure-toplevel",
    "kit-k6-row3-only-torch": "kit-driver-closure-toplevel",
    "kit-sidecar-env-renamed-to-disabled": "kit-sidecar-env-crosses-docker",
    "kit-sidecar-env-deleted": "kit-sidecar-env-crosses-docker",
    "kit-sidecar-hub-bind-rw": "kit-sidecar-hub-bind",
    "kit-sidecar-hub-bind-wrong-source": "kit-sidecar-hub-bind",
    "kit-sidecar-hub-bind-deleted": "kit-sidecar-hub-bind",
    "kit-sidecar-cache-env-renamed": "kit-sidecar-env-crosses-docker",
    "kit-synth-guard-back-to-any": "kit-synth-scales-row-guard",
    "kit-synth-guard-max-collapse": "kit-synth-scales-row-guard",
    "kit-synth-guard-deleted": "kit-synth-scales-row-guard",
    # the dual-plan r5 pins: kw switch dead / shape check silent / tag drift
    "kit-dual-plan-kw-same": "kit-dual-plan-geo",
    "kit-shape-selfcheck-broken": "kit-shape-selfcheck-executed",
    "kit-image-tag-drift": "kit-image-tag-single-source",
    "kit-ab-driver-shape": "kit-ab-driver-shape",
    # the r5.1 rollback mutations (each must bite exactly its executed pin)
    "kit-inner-cand-kit-mkdir-dropped": "kit-inner-executed",
    "kit-brief-cand-dir-back-to-pkg-root": "kit-staged-guard-executed",
    "kit-strip-components-drift": "kit-strip-components-consistent",
    # the r5.2 rollback: the archive back on the node
    "kit-cand-tar-back-to-node-side": "kit-cand-tar-mac-side",
    # the r5.3 rollback: the four scripts back from the node checkout (the
    # cannot-stat defect, rebuilt ahead of the sha gates exactly where r5 had it)
    "kit-kit-scripts-back-from-node-checkout": "kit-scripts-scp-from-mac",
    # the r5.4 rollbacks: M-a (a scp source that does not exist on the
    # checkout), M-b (the whole kit scp line commented out -- the pin lifts TWO
    # scp lines and fails when one is gone), M-e (a stale E= pointing nowhere)
    "kit-scp-source-nonexistent": "kit-scp-exec",
    "kit-scp-kit-line-commented": "kit-scp-exec",
    "kit-e-value-stale": "kit-e-value-exists",
}

# extra mutation entries that only exist to bite the r5 pins (defined after
# BITES so their names resolve inside run_mutation's target mapping)
MUTATIONS_R5 = {
    # the kw switch dies: PLAN_KW_FALSE re-arms narrow_codes=True -- the A/B
    # would measure the same path twice and every gate would look green
    "kit-dual-plan-kw-same": (
        "PLAN_KW_FALSE = dict(PLAN_KW_TRUE, narrow_codes=False)",
        "PLAN_KW_FALSE = dict(PLAN_KW_TRUE, narrow_codes=True)",
    ),
    # the shape selfcheck is neutered: its contract table loses the w2_u8
    # entry -- a construction defect in that shape would then pass silently
    # (the r2-r4 killer class).
    "kit-shape-selfcheck-broken": (
        '("w2_u8", (E, H, I // 2)',
        '("w2_u8_MUTATED_AWAY", (E, H, I // 2)'),
    # the probe image tag drifts in the script's default (a window abort)
    "kit-image-tag-drift": (
        'IMAGE="${IMAGE:-spark-ds41f:tilelang-pfp4-A-1}"',
        'IMAGE="${IMAGE:-spark-ds41f:tilelang-pfp4-B-1}"',
    ),
    # r5.1 defect 1's rollback: the INNER stops creating /probe/cand-kit (both
    # mode lines, two ordered pairs), so the cp dies exactly as it did in the
    # coordinator's Mac replay
    "kit-inner-cand-kit-mkdir-dropped": (
        (
            "INNER='mkdir -p /probe/out /probe/cand-kit && cp /probe/kit/selftest_scales.py",
            "INNER='mkdir -p /probe/out && cp /probe/kit/selftest_scales.py",
        ),
        (
            "INNER='mkdir -p /probe/out /probe/cand-kit && cp /probe/kit/ab_interleave.py",
            "INNER='mkdir -p /probe/out && cp /probe/kit/ab_interleave.py",
        ),
    ),
    # r5.1 defect 2's rollback: the brief's export goes back to the package
    # root in all three blocks (the guard then aborts on the real layout)
    "kit-brief-cand-dir-back-to-pkg-root": (
        ("export CAND_DIR=$NODE_RT/cand",
         "export CAND_DIR=$NODE_RT/cand/spark_ds41", 3),
    ),
    # r5.1 defect 2's prose rollback: the brief's staging prose drifts back to
    # --strip-components=1 while the command stays 2
    "kit-strip-components-drift": (
        "`tar -x --strip-components=2 -f` 解包",
        "`tar -x --strip-components=1 -f` 解包",
    ),
    # r5.2 defect's rollback: the archive moves back onto the node (the head
    # checkout has no spark-ds41f-1221 tag -- `fatal: not a valid object name`
    # before anything runs; inserted ahead of the compare, inside the ssh
    # block, exactly where the r5 staging had it)
    "kit-cand-tar-back-to-node-side": (
        (
            "date -u +%FT%TZ\nGOT=$(sha256sum ~/rtm215e/cand-1221.tar | cut -c1-64)",
            "date -u +%FT%TZ\ngit archive spark-ds41f-1221 packages/spark_ds41 > /dev/null\n"
            "GOT=$(sha256sum ~/rtm215e/cand-1221.tar | cut -c1-64)",
        ),
    ),
    # r5.3 defect's rollback: the four scripts back from the node checkout --
    # the r5 `cp ~/nvmodels/spark-ds41f/$E/...` loop rebuilt ahead of the sha
    # gates exactly where it stood (four cannot-stat failures under set -e)
    "kit-kit-scripts-back-from-node-checkout": (
        (
            "kit_sha() { sha256sum ~/rtm215e/kit/$1 | cut -c1-64; }",
            "for f in ab_interleave.py selftest_scales.py side_container.sh precheck.sh; do\n"
            "  cp ~/nvmodels/spark-ds41f/$E/scripts/$f ~/rtm215e/kit/$f\ndone\n"
            "kit_sha() { sha256sum ~/rtm215e/kit/$1 | cut -c1-64; }",
        ),
    ),
    # r5.4 M-a: the kit scp's source paths point at a directory that does not
    # exist on the Mac checkout (the coordinator's replay: rc 0 under the
    # wording pin) -- the executed pin's existence check must fire
    "kit-scp-source-nonexistent": (
        "scp -q $E/scripts/ab_interleave.py",
        "scp -q /nonexistent/scripts/ab_interleave.py",
    ),
    # r5.4 M-b: the whole kit scp line commented out (also rc 0 under the
    # wording pin) -- the executed pin then lifts only ONE scp line and fails
    "kit-scp-kit-line-commented": (
        "scp -q $E/scripts/ab_interleave.py $E/scripts/selftest_scales.py",
        "# scp -q $E/scripts/ab_interleave.py $E/scripts/selftest_scales.py",
    ),
    # r5.4 M-e: the brief's E= assignment points at a directory that does not
    # exist (every node block inherits it through E=$E)
    "kit-e-value-stale": (
        ("E=experiments/2026-12-27-m215-microbench",
         "E=experiments/1900-01-01-not-a-thing", 2),
    ),
}
MUTATIONS.update(MUTATIONS_R5)


DRIVER_MUTATIONS = ("kit-ab-driver-shape", "kit-ab-single-order", "kit-ab-same-order-twice",
                    "kit-check-inputs-shape-guard-off", "kit-driver-guard-after-tilelang",
                    "kit-scope-read-scale-bytes-into-main", "kit-sha-view-numpy-rollback",
                    "kit-k6-row1-broken", "kit-k6-row3-only-torch",
                    "kit-synth-guard-back-to-any", "kit-synth-guard-max-collapse",
                    "kit-synth-guard-deleted", "kit-dual-plan-kw-same")
# mutations whose target file is the window brief (the pins they bite read it)
BRIEF_MUTATIONS = ("kit-brief-cand-dir-back-to-pkg-root", "kit-strip-components-drift",
                   "kit-cand-tar-back-to-node-side",
                   "kit-kit-scripts-back-from-node-checkout",
                   "kit-scp-source-nonexistent", "kit-scp-kit-line-commented",
                   "kit-e-value-stale")
# every executed pin, for the skip sets below; a mutation's own target is
# never skipped (driver-mutation copies are hosted at the real path, so the
# exec pin they must bite would otherwise measure nothing)
EXEC_PINS = {"kit-docker-form-executed", "kit-sidecar-has-selftest-mode",
             "kit-sidecar-rejects-unknown-mode", "kit-sidecar-env-crosses-docker",
             "kit-sidecar-hub-bind", "kit-synth-scales-row-guard",
             "kit-selfcheck-form-executed", "kit-shape-selfcheck-executed",
             "kit-inner-executed", "kit-staged-guard-executed",
             # r5.5: judged off the same recorded argv as the form pin, so it
             # skips under the same rule (M-y's argv carries a drifted tag and
             # the tag lookup must not run there; M-x is the one mutation that
             # keeps it live)
             "kit-cmd-first-word"}


def run_mutation(name: str) -> tuple[bool, str]:
    expected = BITES.get(name, name)
    entry = MUTATIONS[name]
    target = HERE / "side_container.sh"
    if name in DRIVER_MUTATIONS:
        target = HERE / "ab_interleave.py"
    elif name in ("kit-readme-sections", "kit-check-no-mac-gpu-claim"):
        target = KIT / "README.md"
    elif name in BRIEF_MUTATIONS:
        target = KIT / "window-brief.md"
    elif name in ("kit-selfcheck-form-executed", "kit-no-prod-container-verbs",
                  "kit-docker-rm-to-exec"):
        target = HERE / "precheck.sh"
    elif name == "kit-shape-selfcheck-broken":
        target = HERE / "shape_selfcheck.py"
    elif name in ("kit-selftest-guard-deleted", "kit-selftest-driver-attr-write-added"):
        target = HERE / "selftest_scales.py"
    elif name == "kit-check-encoder-import-added":
        target = HERE / "kit_check.py"
    original = target.read_text(encoding="utf-8")
    pairs = entry if isinstance(entry[0], tuple) else (entry,)
    text = original
    for pair in pairs:
        # a pair may carry a third element: the exact occurrence count the
        # mutation replaces (all of them) -- the brief's three identical export
        # lines mutate together or not at all
        old, new = pair[0], pair[1]
        want_count = pair[2] if len(pair) > 2 else 1
        got = text.count(old)
        if got != want_count:
            return False, (f"mutation target occurs {got} times, "
                           f"want {want_count}")
        text = text.replace(old, new)
    side = target.with_name(f"{target.stem}.{name}.mutation-copy{target.suffix}")
    side.write_text(text, encoding="utf-8")
    try:
        if name in DRIVER_MUTATIONS:
            # mutate the driver: the copy is read in place of the original
            shutil.copy2(target, target.with_suffix(".py.bak"))
            target.write_text(side.read_text(encoding="utf-8"), encoding="utf-8")
            try:
                got = check(EXEC_PINS - {expected})
            finally:
                shutil.move(str(target.with_suffix(".py.bak")), str(target))
        elif name == "kit-shape-selfcheck-broken":
            # mutate the selfcheck: it is EXECUTED by the pin it must bite
            shutil.copy2(target, target.with_suffix(".py.bak"))
            target.write_text(side.read_text(encoding="utf-8"), encoding="utf-8")
            try:
                got = check(EXEC_PINS - {expected})
            finally:
                shutil.move(str(target.with_suffix(".py.bak")), str(target))
        else:
            got = check_with_override(name, side)
        fails = [r for r in got if r[1] == "FAIL"]
        died = len(fails) == 1 and fails[0][0] == expected
        line = f"FAIL {fails[0][0]}" if fails else "FAIL <nothing>"
        return died, line
    finally:
        side.unlink(missing_ok=True)


def check_with_override(name: str, side: Path) -> list[tuple[str, str, str]]:
    """check() reads modules by fixed paths; for a mutated side_container.sh /
    README.md / precheck.sh, run check() with HERE temporarily hosting the copy."""
    saved = {}
    real = HERE / "side_container.sh"
    if name in ("kit-readme-sections", "kit-check-no-mac-gpu-claim"):
        real = KIT / "README.md"
    elif name in BRIEF_MUTATIONS:
        real = KIT / "window-brief.md"
    elif name in ("kit-selfcheck-form-executed", "kit-no-prod-container-verbs",
                  "kit-docker-rm-to-exec"):
        real = HERE / "precheck.sh"
    elif name in ("kit-selftest-guard-deleted", "kit-selftest-driver-attr-write-added"):
        real = HERE / "selftest_scales.py"
    elif name == "kit-check-encoder-import-added":
        real = HERE / "kit_check.py"
    saved[name] = real.read_bytes()
    real.write_bytes(side.read_bytes())
    try:
        # The exec pins see the hosted copy only when they run. All of them are
        # skipped EXCEPT the one this mutation must bite: a sidecar mutation's
        # name is not a pin name, so the exempt pin comes from BITES -- its own
        # mutation proves it, the other exec runs would double-bite or measure
        # the wrong pin.
        expected = BITES.get(name, name)
        skip = EXEC_PINS - {expected}
        return check(frozenset(skip))
    finally:
        real.write_bytes(saved[name])
        del saved[name]


if __name__ == "__main__":
    sys.exit(main())
