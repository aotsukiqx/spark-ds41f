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

## Runs (2026-11-29; the window ran 06:07:55 to 07:51:39 UTC)

Build on the head, from `14de86c4f` (this arm after `build prepare --lock`;
`runs/build/`). Prepare took 06:08 to 06:17 UTC: the first three attempts
stopped at a GitHub TLS failure on the TileLang fetch, the fourth completed.
`spark-ds41f:onmain-c77-1` is `sha256:e77f2d146d5c`, 27.2 GB, built in 1,441 s
with a lowest MemAvailable of 80.6 GiB; the GPU, TileLang
(0.1.16+snapshot.571c406f) and sparknet (proxy ABI 10) import smokes passed, and
the image reached the three workers in 7 min. Labels: vLLM tree `e7ee039308cc`,
sparknet `984254146ae2` (production 1128's own sparknet tree), TileLang
`16c9ce75cead`.

| Measure | 1127 reference (`1126-sparknet-060-cap`) | Boot 1 (cold JIT) | Boot 2 |
| --- | ---: | ---: | ---: |
| API ready | | +1,166.7 s | +95.0 s |
| Quality LRU | 5/5 | 5/5 | 5/5 |
| `prose-c1` (tok/s) | 72.7 | 82.4 ± 2.9% (+13.3%, faster) | 82.8 ± 3.9% (+13.9%, faster) |
| `prose-c2` | 132.9 | 147.8 ± 0.8% (+11.2%, faster) | 147.5 ± 1.8% (+11.0%, faster) |
| `prose-c4` | 221.3 | 275.4 ± 1.2% (+24.4%, faster) | 274.2 ± 1.6% (+23.9%, faster) |
| `prose-c8` | 407.1 | 397.2 ± 19.8% (-2.4%, same) | 396.4 ± 20.0% (-2.6%, same) |
| `prose-c16` | 630.3 | 677.0 ± 11.2% (+7.4%, same) | 689.9 ± 13.6% (+9.4%, same) |
| `code-c1` | 94.2 | 103.0 ± 0.9% (+9.3%, faster) | 102.8 ± 1.7% (+9.1%, faster) |
| `code-c2` | 149.9 | 158.7 ± 16.3% (+5.9%, same) | 164.4 ± 19.5% (+9.7%, same) |
| `code-c4` | 262.0 | 313.1 ± 0.9% (+19.5%, faster) | 319.4 ± 4.1% (+21.9%, faster) |
| `code-c8` | 476.4 | 500.6 ± 16.9% (+5.1%, same) | 494.3 ± 21.8% (+3.8%, same) |
| `code-c16` | 624.4 | 841.0 ± 1.2% (+34.7%, faster) | 843.9 ± 0.3% (+35.1%, faster) |
| Prefill 131K (tok/s) | 8,461.1 | 9,921.6 ± 3.2% (+17.3%, faster) | 9,975.1 ± 0.4% (+17.9%, faster) |
| Step ms, `prose-c1` / `code-c16` | 27.48 / 63.65 | 26.09 / 46.95 | 26.13 / 46.86 |
| Text determinism (`--wide`, 192 tokens), two runs | | identical, 0 token and 0 logprob diffs | identical, 0 token and 0 logprob diffs |
| Tool gate, stock, 0.0 and 0.3 | | strict 20/20 at both, 0 derailments | strict 20/20 at both, 0 derailments |
| `doctor --live` against the arm | | configuration OK, 7 site warnings | configuration OK, 7 site warnings |
| Lowest MemAvailable, head / workers | 20.35 / 22.24-22.45 GiB | 18.78 / 20.35-20.37 GiB | 19.02 / 20.60-20.64 GiB |
| GPU max, hottest node | 76 C | 74 C | 73 C |

- The reference is the site's recorded run of the stack 1128 was promoted
  from (`experiments/2026-11-26-sparknet-060-cap`), measured by the earlier
  built-in bench; the candidate was measured by Sonar's matrix. Both reports
  are schema 1 with the same cases, concurrencies, prefill size, sample bounds
  and precision.
- The determinism outputs are also identical between the two boots (text,
  logprobs), not only within each.
- Boot 1's first bench stopped before measuring: main's bench checks Sonar out
  on first use and that GitHub fetch failed. It was rerun once the checkout
  was in place (`runs/boot1/bench.txt`).
- Production came back from the site profile at +136.4 s: `doctor --live`
  reports the seven site warnings, `/health` 200, image `spark-ds41f:1128`.

Not run: Sonar's release, single-stream and sampled suites; the 524K prefill
point (the bench's thermal guard on spark-141e stops it, see
`experiments/2026-11-29-prefix-retention`); greedy text parity against 1128 on
the same prompts; an agent replay.

## Release qualification (2026-11-29; the window opened 08:06 UTC)

The site's owner asked for promotion the same day, as `spark-ds41f-1129`, in one
window: the release tests, the determinism gate and the release, single-stream
and sampled suites on this arm (`cand`, a third boot), then on the site's
`1128` started from this branch (`ref-1128`), then on the arm again
(`cand-again`), then the switch. The suites are the site's copies of upstream's
(`config/suites/release-eb1a.json`: upstream's `release` steps with the prefill
ladder topping out at 700K, the longest prompt a 716,800 context admits; the
companions unchanged). Scripts, logs and raw runs are in `~/rt1129` on the
head; `receipts/` keeps the tables and the per-boot logs.

**Release tests** (the in-image gate, `receipts/release-tests/`): `12,082
passed, 356 skipped, 0 failed` over `174` files, 09:08 to 09:19 UTC.

**Determinism gate.** Temperature-0 outputs are identical between the gate's two
runs (with and without logprobs; 192 tokens over 6 scenarios, `0` token and `0`
logprob diffs), with hashes `18d61961` / `d6568649` (logprobs) and `0a2dacdd` /
`12fd8257` (text). These are upstream's golden hashes for its `1120` and `1126`
releases. They are not the site's `1128` hashes (`8e46794a` / `11ec073c`,
`8b549cc4` / `12fd8257`): the output changes by construction, because the stack
carries upstream #1030, which rounds routed MoE activations to BF16 before MXFP8
quantization, and the site's `1128` never took it. By `docs/release-benchmark.md`
that fails the gate against the previous release and calls for correctness
evidence of its own, and none was measured here: this site has run no LongBench,
RULER, EvalPlus or tool-eval-bench. The site's owner accepted upstream's
evidence for the same outputs, and the promotion on that basis. The closed-loop
decode comparisons below are therefore between two builds whose generated text
differs; the grid, the prefill points and the model step's teacher-forced
statistics do not depend on it.

**The release suite halted once on the bench's thermal guard, and its prefill ladder
was shortened.** The first run on this boot (`cand-v3-halted`, kept on the head)
completed the model step, the grid, `c16`, `c8`, `poisson` and the three stall steps,
then stopped at 131K repeat 1: `HALT: spark-141e: GPU at 79 C is within 5 C of its
thermal slowdown limit`. The run had `--cool-below 0`, which turns off the wait before
each step and prefill sample, so prefill began right after the stall steps on a hot
node. 524K is out of reach on this site: spark-141e reached 78-82 C on a single
524K prefill in `experiments/2026-11-29-prefix-retention` too, and its fan curve is
the firmware's (NVIDIA locks it). Suite v4 therefore stops its prefill
ladder at 262K. A probe on this boot (`bench --suites prefill --prefill-sizes
131072,262144 --prefill-repeats 3 --cool-below 60`), every sample from below 60 C,
passed: 131K 10,048 ± 0.6% tok/s and 262K 9,972 ± 0.2% tok/s, spark-141e's GPU at
most 74 C (14 C from its limit). Every later
run waits for each node's hottest zone to fall below 60 C before each step and
prefill sample (passively: the fan curve is the firmware's here), and the
release suite ran again on this same boot; its single-stream and sampled suites are
from before the halt and unchanged.

**Suites.** Three arms: this image on boot 1 (`cand`; its release suite is the run
after the halt) and boot 2 (`cand-again`), and the site's `1128` started from this
branch (`ref-1128`: the site profile's dev variant at the site commit `4f974ab48`,
measured once, because the site has no recorded Sonar runs of it). Every step exited
`0` on every arm (`receipts/suites/rc/`). The tables are in `receipts/suites/tables/`
and, for boot 1, in the release's `manifests/suites/` directories.

| Measure | `1128` | 1129, boot 1 | 1129, boot 2 | Boot 1 against `1128` (±95%, repeat) |
| --- | ---: | ---: | ---: | --- |
| Release `c16`: decode tok/s, paired; output tok/s | 15.95; 253.5 | 16.52; 264.2 | 16.42; 264.0 | `+3.96%` ±1.01% (−0.07%), `better`; output `+4.21%` ±1.16%, `better` |
| Release `c8`: paired; output | 25.30; 200.7 | 26.01; 207.3 | 26.05; 207.6 | `+3.24%` ±1.05% (−0.02%), `better`; output `+3.30%` ±1.42%, `better` |
| `poisson`: output tok/s | 180.4 | 180.4 | 180.4 | `−0.02%` ±18.22%, `same` |
| Prefill 131K under 3 / 11 / 15 decode streams (tok/s) | 6,466 / 6,059 / 6,537 | 7,506 / 6,907 / 7,476 | 7,491 / 6,931 / 7,486 | `+16.09%` / `+13.99%` / `+14.37%`, all `better` |
| Worst decode wait during that prefill, 3 / 11 / 15 streams (s) | 2.22 / 2.33 / 2.36 | 1.83 / 1.98 / 1.97 | 1.81 / 2.03 / 1.98 | `−17.6%` / `−15.2%` / `−16.5%` |
| Prefill 32K / 131K / 262K (tok/s) | 8,244 / 8,172 / 7,644 | 9,255 / 9,697 / 9,669 | 9,263 / 9,729 / 9,698 | `+12.26%` / `+18.66%` / `+26.50%`, all `better` |
| Engine decode grid, geometric mean of 20 shapes | | `−6.66%` | `−6.93%` | `−6.80%` ±0.11% (−0.29%), `better` |
| `single-stream` `c1`: paired; output tok/s | 81.9; 81.3 | 88.8; 87.1 | 87.1; 85.8 | `+5.99%` ±2.03% (−0.69%), `better`; output `+7.04%` ±4.64%, `better` |
| `sampled` `c16`: paired; output | 15.60; 249.8 | 16.07; 259.2 | 16.19; 259.3 | `+3.26%` ±1.26%, `better`; output `+3.76%` ±1.04%, `better` |
| `sampled` `c8`: paired; output | 24.69; 197.5 | 25.84; 204.0 | 25.66; 203.2 | `+3.27%` ±1.65%, `better`; output `+3.29%` ±1.38%, `better` |
| `sampled` `c1`: paired; output | 79.69; 79.4 | 87.54; 86.1 | 88.22; 86.0 | `+7.94%` ±1.20%, `better`; output `+8.41%` ±3.57%, `better` |
| Model step: acceptance length; rank-1 fraction; perplexity | 2.318; 1.0; 1.3079 | 2.362; 1.0; 1.3126 | 2.356; 1.0; 1.3126 | greedy responses identical to `1128`'s: `0` of 256 (they diverge at token 5 / 25 / 50) |
| Distinct prompts, `c16` / `c8` / `c4` (tok/s) | not run | 263.9 / 202.5 / 157.7 | 265.1 / 202.5 / 156.5 | |
| Determinism gate, two runs per boot | `8e46794a` (its record) | identical, upstream's four hashes | identical, the same four | |
| Lowest MemAvailable, head / workers (GiB), release suite | not recorded | 18.59 / 20.37–20.43 | 18.88 / 20.44–20.47 | `0.0 GiB` swap growth |
| Hottest GPU, release suite | | 80 C (`spark-141e`, 10 C from its limit) | 77 C | no thermal slowdown |
| Warm boot to API ready | +134 s | +98 s | +99 s | |

- The release suite's 12 verdict rows: `11 better`, `1 same`, `0 worse`; boot 2
  against `1128` reads the same way. Two detail rows read `worse` on both boots: in
  the 11-stream stall the share of decode steps a prefill chunk held is `+3.49%
  ±2.63%` and `+4.64% ±2.88%`, while the worst wait in that prefill fell 13–15% and
  the prefill itself ran 14% faster.
- The closed-loop rows compare two builds whose generated text differs (`0` of 256
  greedy responses identical). On the same prompts the candidate accepts 2–4% more
  tokens per draft at `c16` and `c8` (`same` within ±6%), so some of the decode gain
  is acceptance; engine steps per second are `+0.86% ±2.24%` at `c16` and `+4.64%
  ±2.11%` at `c8`. The grid, the prefill points and the prefill-under-decode rows do
  not depend on the text.
- The model step scores each build's own generations. With the outputs changed, its
  teacher-forced comparison has no common sequences (`256 skipped`), and the two
  perplexities are over different texts.
- The `1128` boot ran the suites through the raw `sonar suite` client (the bench
  refuses a server that is not its `--cluster-config`), so it has no `conditions.json`
  and ran no determinism gate or distinct-prompt streams.
- The candidate's two boots agree within their floors (`cand` against `cand-again`:
  grid `−0.29%`, `c16 −0.07%`, `c8 −0.02%`, sampled `c1 +0.06%`; `single-stream c1
  −0.69% ±0.94%` is the one repeat larger than its floor, `0.60%`).

## Conclusion of the first window (superseded by the release below)

**Qualified on this site, both boots: faster on 7 of the 10 decode points and
on prefill, `same` on the other 3.** Against the site's own recorded run:
`prose-c1 +13.3%` and `+13.9%`, `code-c1 +9.3%` and `+9.1%`, `c4 +19.5%` to
+24.4%, `code-c16 +34.7%` and `+35.1%`, 131K prefill `+17.3%` and `+17.9%`.
The three `same` points carry ±11-22% intervals that cannot resolve a few
percent; `prose-c8` reads 2.4-2.6% below the reference on both boots and is the
point to watch. Correctness gates passed on both boots (LRU 5/5, text
determinism identical within and across boots, tool gate 20/20 at two
temperatures). Memory headroom is 1.5-1.9 GiB below 1128's on every node; the
hottest GPU ran 2-3 C cooler. The #1326 result (candidate-73 below its 1120
reference on another switched site) does not reproduce here with a same-site
control.

Not promoted. Promotion is the owner's decision and, by this repository's
rules, one commit that also moves the configuration, the documentation and a
new baseline; before it, the release suites, the 524K point and greedy parity
against 1128 should be measured on this image.

## Release conclusion

**Promoted as `spark-ds41f-1129` on 2026-11-29**
([baseline](../../manifests/baselines/2026-11-29-spark-ds41f-1129.json),
[frozen recipe](../../releases/spark-ds41f-1129/cluster.json)) on the shape
`tp4-switched-eb1a`. Against the site's `1128` on this site, the release suite's 12
verdict rows are `11 better`, `1 same`, `0 worse` on boot 1, and the same on boot 2:
engine decode grid `−6.80% ±0.11%`, paired `c16 +3.96% ±1.01%`, `c8 +3.24% ±1.05%`,
prefill `32K / 131K / 262K` `+12.26% / +18.66% / +26.50%`, prefill under decode
`+14.0%..+16.1%`; `single-stream c1 +5.99% ±2.03%`; sampled `c16 +3.26% ±1.26%`,
`c8 +3.27% ±1.65%`, `c1 +7.94% ±1.20%`. Release tests `12,082 passed, 0 failed`;
temperature-0 outputs identical within and across both boots and bit-identical to
upstream's `1120` and `1126`, different from the site's `1128` by upstream #1030,
which the site's owner accepted on upstream's evidence; no quality eval was run here.
Lowest `MemAvailable` `18.59 GiB` on the head (`1128`'s record: `20.35 GiB`), `0.0
GiB` swap growth, the hottest GPU 80 C on `spark-141e`, no thermal slowdown, warm
boot `+98 s`.

Open after this release: quality evals on the `1129` numerics; the release suite's
prefill ladder stops at 262K (`spark-141e` runs hot and its fan curve is the
firmware's); the two local patches (vLLM `0872`, sparknet `0001`) are contribution
candidates for upstream.
