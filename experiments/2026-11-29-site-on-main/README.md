# spark-eb1a site arm on upstream main: candidate-77's stack with the site's patches

## Base and single variable

- **Base deployment commit**: `ee4099d60` (`spark-ds41f:1128`, started from
  `experiments/2026-11-12-site-spark-eb1a/profile.json`). Its vLLM series is
  upstream's 1107 series (0001..0761) plus 12 site patches on
  local-inference-lab/vllm `6d66eed3`; production therefore lacks the 102
  upstream patches 0762..0869 that the 1120 and 1126 releases carry.
- **Candidate**: upstream `main` at `f5f3be34d` (the promoted `spark-ds41f-1126`
  plus candidate-77's TileLang 0.1.16 rebase), served from
  `tp4-switched.json` in this directory, image `spark-ds41f:onmain-c77-1`.
- **Intended variable**: the serving stack. vLLM 0001..0871 (the 102 missing
  patches, then TileLang 0.1.16's 0870 and 0871), main's recipe and host
  tooling. Held at the site's values: node-local 1017 weights, sizing (16
  sequences with graphs to 96 rows, context 716,800, KV 10.5 GiB, 16,384
  budget), `NCCL_BUFFSIZE` 2 MiB, full-width one-shot collectives, and the two
  site patches production depends on, carried here as vLLM `0872` (the
  one-shot collective eligibility cap, `SPARK_DS41F_ONESHOT_MAX_BYTES`) and
  sparknet `0001` (captured-against-eager collective ordering).
- **Changed with the stack, following upstream and not overridden**: NCCL
  2.30.7 with upstream's series instead of stock 2.32.6 (the site measured the
  two identical on 1107, `experiments/2026-11-21-a1-stock-nccl`), CUTLASS and
  CuTe DSL 4.7.1 instead of 4.8.1, TileKernels 2.0.0 instead of 2.1.0,
  `PYTORCH_CUDA_ALLOC_CONF` without `expandable_segments` (0832), the recipe's
  L2 prefetch bands (`FFN 12`, `NEXT 12`, `WO 15`, `17-32=10`),
  `--enable-per-request-metrics`, `--renderer-num-workers 8`, and no DRM card
  mount on this shape.

The rendered head command differs from the site's 1128 command in exactly
those environment entries and arguments; every other argument, mount and
variable is identical (`bin/spark --cluster-config <arm> render <node>`).

## Why

- Upstream's recorded tp4-switched comparison, 1107 against candidate-61
  (`manifests/suites/2026-11-20-spark-ds41f-1120-tp4-switched-sampled`):
  sampled output `c1 +11.47%`, `c8 +7.31%`, `c16 +7.32%`, all `better`.
- External receipt #1335, 1126 on tp4-switched with the 1017 weights: prefill
  `9,727` tok/s at 93K and `9,440` at 545K, against this site's `8,580` at 131K
  and `6,887` at 524K (`experiments/2026-11-29-prefix-retention`).
- Counter-evidence #1326: candidate-73 on another switched site read below its
  1120 reference (c16 `-6.06%`), without a same-site control. That is why this
  arm is judged against the site's own recorded 1127 run.

## Plan (an owner window; about 1.5 to 2 hours with production stopped)

1. Publish: relay this branch to the four nodes by bundle and detach each at
   the commit.
2. Hold, then `cluster stop --apply --parallel` from the site profile.
3. `build prepare --lock` (it rewrites the lock, `source.json` and the arm's
   labels; commit that on the head), `build image --apply`, then
   `build distribute --apply`.
4. Boot 1 (a cold JIT namespace): `cluster start --apply --unqualified-shape` with
   the arm. Gates: `doctor --live` against the arm, memory headroom,
   `experiments/2026-10-12-r6g/token_determinism_text.py http://localhost:8000
   --tokens 192 --long-lines 700 --wide` run twice, `scripts/tool_gate.py`, and
   `bench --suites quality,decode,prefill --prefill-sizes 131072 --prefill-repeats 3
   --compare reference-1127-switched.bench.json --allow-mismatch --cool-below 0`
   (this directory's copy of the site's recorded 1127 run, which the main tree
   does not carry).
5. Boot 2 (`cluster start --replace --apply --unqualified-shape`): decode and
   prefill again.
6. Stop, detach every node at the site branch's commit again, restore the site
   profile, `doctor --live`, remove the hold.

The tool-call and reasoning patches in the series (0823, 0824, 0829, 0842,
0851, 0852) change token output on tool and thinking requests, so the
determinism gate compares plain text only; tool calls are judged by the tool
gate.

## Runs

Not run.

## Conclusion

Pending.
