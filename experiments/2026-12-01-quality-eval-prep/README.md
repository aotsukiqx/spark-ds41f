# Quality evals for the spark-eb1a site: toolchain prepared, nothing measured

Date: 2026-12-01. Preparation only: no node was reached, no request went to production, no
image was built, nothing was evaluated. The owner's rule is that quality evals follow the
choice of the final production version; this prepares the four the site has never run
(LongBench v2, RULER, EvalPlus HumanEval+, tool-eval-bench) so that, once the version is fixed,
the first results are one window away.

## Why this site has no numbers to compare against

- The site's `1129` differs from its `1128` by construction (upstream #1030 rounds routed MoE
  activations to BF16 before MXFP8) and is bit-identical to upstream's `1120` and `1126`
  ([site-on-main](../2026-11-29-site-on-main/README.md)). The site has no evals of `1128`,
  and upstream recorded no LongBench v2, RULER, EvalPlus or tool-eval-bench run for `1120` or
  `1126` in this repository (candidate-62's and candidate-74's receipts hold none; `1126` has a
  Vision Eval only, 83.59).
- The last upstream release with all five evals is `1107`, on the numerics before #1030. Its
  numbers are the "previous release" column the release notes report against, and the only
  reference there is; they are not a control for `1129`'s text.
- The site's one earlier eval is [tool-eval-bench on r5o](../2026-10-01-tool-eval-independent/README.md)
  (2026-10-01, three nodes, bench `2.6.1`, 88 scenarios): 91/100. A different bench version on
  a different stack, so not a comparison either.

**So the first run here establishes the site's reference values.** Comparisons with `1107` are
release-over-release, in the format of its release notes.

## Inventory

| | LongBench v2 (pilot) | RULER (screen) | EvalPlus HumanEval+ | tool-eval-bench |
| --- | --- | --- | --- | --- |
| Client | `experiments/2026-11-05-answer-quality/evaluate.py` | `experiments/2026-11-05-context-quality/evaluate.py` | `generate_code.py`, then `code_quality.py grade` in a CPU container | `tool-eval-bench run` (`3.0.1.dev10+g1cd7309e5`, the commit `1107` ran) |
| Requests | 12, serial, cold | 26 (13 tasks at 32K and 131K), serial | 164 at concurrency 8, then grading | 104 scenarios (69 standard, 35 hard mode), about 330 turns |
| Settings | T 0, seed 0, thinking on, `reasoning_effort` high, 65,536 max tokens, 1,800 s timeout | same | same | T 0, seed 42, max 8 turns, 120 s timeout, 16,384 max tokens, thinking on |
| Prompts | 16K–256K tokens (median 69K) | 30K–131K | 169 median, 443 max | median 4K, max 56K |
| Output `1107` got | 50K tokens, median 1.5K, max 28K | 52K, median 158, max 35K | 163K, median 562, max 10K | 68K over 331 turns |
| Wall on `1107` tp4-ring | 560 s | 630 s | 592 s (tp3-triangle 1,468 s) | 2,424 s of scenario time at 8 in flight |
| Expected here | about 12 min | about 14 min | about 15 min, plus 2–5 min grading | 7–10 min at `--parallel 8`; 15–20 min at `--parallel 1` |
| Inputs | cache `policy-65536-v1` (24 MB: `selection.json`, `pilot-requests.jsonl`, `heldout-requests.jsonl`, `upstream/`); `data.json` (465 MB) only to rebuild it | cache `pilot/` (`evaluation.json`, `requests.jsonl`, `grader.py`, `receipt.json`) and a frozen set directory (see RULER below) | cache (2.9 MB: dataset gzip, checker source, `requests.jsonl`) | the checkout and its venv |
| Server read | `/v1/chat/completions`, `/metrics` | same | `/v1/chat/completions`, `/metrics` | `/v1/models`, `/v1/chat/completions` (SSE tool calls) |
| Fits this site | yes (256K + 65K < 716,800) | yes; the 524K and 978K tiers do not (below) | yes | yes |
| Service impact | one seat, one 16–256K prefill per request (2–30 s at 8.5–9.7K tok/s), decode between | one seat, 32K or 131K prefill per request (4–15 s) | eight seats, short prompts, decode-bound | eight seats at `--parallel 8`; prompts over 16K tokens prefill in 16,384-token chunks, each holding peer decodes about 2 s |
| Abort when | a request error, a preemption, a GPU at 78 C, `MemAvailable` under 5 GiB | same | same | same, and any scenario `error` |

Expected durations are `1107`'s token counts over this site's measured rates: prefill
8.5–9.7K tok/s at 131K, 87–88 output tok/s at one stream, about 200–208 at eight, from the
`1129` baseline and [TODO.md](../../TODO.md). Output lengths on the `1129` numerics may differ.

### RULER: the essay corpus moved, so the committed set cannot be regenerated here

The committed `pilot.set.json` and `screen.set.json` freeze prompts generated on 2026-11-05
from `PaulGrahamEssays.json` (sha256 `8d31e1b6…`). Built again on 2026-12-01 from the same 218
URLs with the official parser, the corpus has the same length (3,108,621 bytes) and another
hash (`04ece971…`): pages were edited. The exact prompts exist only in upstream's caches
(`~/spark-lab/datasets/ruler/` on dgx4 and sp1, 82 MB), which this site cannot reach.

What is prepared instead: the 52 pilot cases regenerated from today's corpus and frozen as
their own set, `ruler-corpus-2026-12-01/{pilot,screen}.set.json` (`evaluation_sha256`
`429f71e8…`, `requests_sha256` `051d0211…`, the grader `6740467c…` as committed), with the
corpus hash in the manifest and the committed screen's parent recorded as replaced. Same
seeds, templates, lengths and ids. `compare_ruler.py` checks every case against the committed
preparation receipt's prompt hashes (`runs/ruler-regenerated-01/comparison.json`): 32 of 52
prompts are byte-identical, and the 20 that differ are exactly the five tasks whose haystack
is the essay corpus (`niah_single_2`, `niah_single_3`, `niah_multikey_1`, `niah_multivalue`,
`niah_multiquery`, at all four lengths), by 2 to 641 tokens. So the generators, tokenizer and
seeds reproduce upstream's preparation; only the corpus moved. In the screen, 16 of the 26
cases are the committed prompts and 10 differ. `evaluate.py --set-dir` selects the set; the
comparison with `1107`'s 26/26 is at the task level.

If the owner obtains upstream's cache, the committed sets run unchanged and the comparison is
exact; nothing here needs to change for that.

Two preparation facts the committed harness does not record, which `prepare.sh` handles: RULER
keeps its `*.json` on Git LFS, and its generators read `english_words.json`, `squad.json`,
`hotpotqa.json` and `PaulGrahamEssays.json` from `scripts/data/synthetic/json/` beside
themselves, not from the `--assets` directory `prepare.py` verifies. A regeneration therefore
needs git-lfs (the word file hashes to its pointer, `affcd6d4…`) and the verified inputs copied
into the checkout. `prepare.py` and `freeze.py` refuse a corpus the lock does not know unless
given `--accept-corpus-drift`, which records the drift in the receipt and the manifest.

### The harnesses did not import on this branch

`api_metrics.py` imported `parse_metric_series` from `spark_ds41f.bench`, which commit
`b7a003934` (the Sonar migration, 2026-11-11) removed. All three upstream clients
(`answer-quality/evaluate.py`, `context-quality/evaluate.py`, `generate_code.py`) failed at
import on `main` and on `site/on-main`. The parser now lives in `api_metrics.py` itself; the
harness files are otherwise unchanged since `79b5e11f4f`, the commit the `1107` numbers were
produced at.

## What was prepared

Everything under one work directory (`.work/quality-eval-prep/`, git-ignored), built by
`prepare.sh` on a CPU with network; every artifact is checked against its lock:

| Artifact | Identity | Verified |
| --- | --- | --- |
| `venv-ruler` | Python 3.12.16 + `requirements/ruler-generation.txt` (`--require-hashes`) | numpy 2.5.4, transformers 5.20.2, tokenizers 0.23.3, nltk 3.9.2 |
| `tool-eval-bench/` + `.venv` | `SeraphimSerapis/tool-eval-bench` at `1cd7309e5bf0`, Python 3.13, `requirements-tool-eval-bench.txt` | `tool-eval-bench --version` = `3.0.1.dev10+g1cd7309e5`; `--dry-run` lists 104 scenarios |
| `datasets/longbench-v2/…/policy-65536-v1` | `zai-org/LongBench-v2@ac35867b` `data.json` (465 MB), THUDM/LongBench `pred.py`, `prompts/0shot.txt`, `LICENSE` at `2e00731f` | `data.json` sha256 `15d61c22…`; `selection.json` sha256 `6b5f2108…` = `sources.lock.json`; `pilot-requests.jsonl` `4e777e0a…`, `heldout-requests.jsonl` `f76e7fe5…`; 12 pilot, 45 held-out |
| `datasets/evalplus/v0.1.10` | `HumanEvalPlus.jsonl.gz`, evalplus source at `26d6d00b` | `272720b9…`, `a0bba19b…`; 164 prompts, `requests_sha256` `63e8326f…` |
| `tokenizer/` | `deepseek-ai/DeepSeek-V4.1-Flash-1017@1bae0e10` `tokenizer.json`, `tokenizer_config.json`, `config.json` | the three hashes in `ruler.lock.json` |
| `assets/` | SQuAD dev-v2.0, HotpotQA dev distractors, NLTK `punkt` and `punkt_tab` | the four hashes in `ruler.lock.json`; the essay corpus `04ece971…` (lock: `8d31e1b6…`) |
| `ruler/` + `datasets/ruler/…/pilot` + `sets/` | NVIDIA/RULER at `db43f92f` with its LFS `english_words.json` (`affcd6d4…`); the 52 pilot cases regenerated, frozen | `grader.py` `6740467c…` as committed; `evaluation.json` `429f71e8…`, `requests.jsonl` (85 MB) `051d0211…`; 32 prompts byte-identical to the committed ones
| `evalplus-site*/` | numpy 2.4.6 and psutil 7.2.2 for the Linux grading container on this Mac | not needed on a node: the serving image has both |

Network: huggingface.co, raw.githubusercontent.com, codeload.github.com, github.com,
rajpurkar.github.io and paulgraham.com were reachable from this Mac on 2026-12-01, with
intermittent TLS resets and read timeouts (the two tokenizer files, the LongBench data file and
`punkt_tab` each failed once and succeeded on a retry of the same URL; a few essay pages too).
The Docker Hub pull of the arm64 `python:3.11-slim` failed (`EOF` from the registry); the smoke
graded in the amd64 image under emulation. No proxy or mirror was used.

The nodes need only the run-time inputs, about 131 MB: the LongBench files (24 MB), the EvalPlus
cache (2.8 MB), the RULER `pilot/` files (`requests.jsonl` 85 MB, `evaluation.json`,
`grader.py`, `receipt.json`) with the set directory, and the tool-eval-bench checkout (19 MB;
its venv is built on the node from PyPI). `data.json` (465 MB) and the per-case RULER folders
are only needed to rebuild. `prepare.sh` rebuilds everything on a node with network and
git-lfs in about 40 minutes; the clients themselves need only Python 3.11 or newer.

## Smoke: every harness from request to score, against a loopback mock

`mock_endpoint.py` stands in for the serving API on 127.0.0.1 (`/v1/models`,
`/v1/chat/completions` in JSON and SSE with tool-call deltas, `/metrics` with the speculation
counters `api_metrics.py` requires). It answers from a script, never a model: gold answers keyed
by prompt, canonical programs, a per-scenario tool script, or a fixed non-answer.
`smoke.py` runs each committed client end to end and checks the score the script must produce.

```
.work/quality-eval-prep/venv-ruler/bin/python experiments/2026-12-01-quality-eval-prep/smoke.py \
  --docker-platform '' --docker-site .work/quality-eval-prep/evalplus-site-amd64   # 2 minutes, exit 0
```

| Eval | Scripted answers | Score | Checks |
| --- | --- | --- | --- |
| LongBench v2 | gold choice, then "§⊘☃∅" | 12/12 `complete`, then 0/12 all `unparsed-final` | request coverage 12 on `/metrics`, the official extractor, `complete: true` |
| RULER screen | gold strings, then "§⊘☃∅" | 26/26 (mean 100), then 0/26 (mean 0) | the pinned grader, `--set-dir` |
| EvalPlus | canonical programs through `generate_code.py` at 4, graded in the container; and the `1107` receipt's recorded samples graded again | 163/164 (HumanEval/32's own reference fails two of its plus tests); the `1107` samples grade 156/164, task for task as recorded | the container path (`--network none`, read-only, `SPARK_EVALPLUS_ISOLATED=1`), request coverage 164 |
| tool-eval-bench | TC-01 scripted to call `get_weather(Berlin)` then answer; TC-02 unscripted | TC-01 `pass`, TC-02 `fail`, final 50 | SSE tool-call parsing with 12 tools, the version string |

Receipts: `runs/smoke/` (`summary.json`, each client's JSON and log, the mock's request log with
payload and reply hashes, the two grade files). HumanEval/32's reference failing its plus tests
is a property of the pinned dataset: `1107`'s grade records the same for its own samples. Two
earlier runs failed on RULER and are kept as their summaries: `runs/smoke-01-harness-bug/`
(the `--set-dir` edit had dropped `evaluate.py`'s `--out` argument) and
`runs/smoke-02-set-keys/` (`freeze_screen.py` named the parent hash differently from
`evaluate.py`); both fixed, the smoke is what caught them.

The smoke proves the chain (client, cache, scorer, container), not the server's behaviour on
these prompts; the gates of step 3 of runbook A are the first contact with a real arm.

## Runbook A: the heavy evals on a dev arm (an owner window, about 1.5 to 2 hours)

Production stops for this window. Everything runs from the head node against the arm.

1. **Before the window.** Publish this branch; `prepare.sh` on the head node (or copy the
   work directory's `datasets/`, `sets/` and `tool-eval-bench/` over and build only the
   tool-eval venv there). Check each input is present:
   `ls` the four caches; `tool-eval-bench --version` reads `3.0.1.dev10+g1cd7309e5`.
2. **Window.** Read `~/spark-hold.json`; take the hold; `cluster stop --apply` from the site
   profile; `cluster start --apply` with the arm's profile. A new image's first boot compiles
   its kernels (up to 20 minutes); a warm boot is about 100 s to the API.
3. **Gates first.** `bin/spark doctor --live` against the arm, `/health` 200, `/metrics`
   readable, `MemAvailable` above the 5 GiB floor on every node. A gate that fails ends the
   window before any eval.
4. **Evals, in this order** (cheapest and most informative first; each writes its own
   receipts, so a stop loses only the eval in flight). Run each from the repository root with
   the cores the recipe does not pin (`bin/spark --cluster-config <arm> render <node>` shows
   them), `OUT` a fresh directory per boot:

   ```sh
   W=~/spark-lab/datasets; MODEL=deepseek-v4.1-flash; URL=http://localhost:8000
   # 1. LongBench v2, pilot, serial cold (about 12 min)
   python3 experiments/2026-11-05-answer-quality/evaluate.py --url $URL --cache \
     $W/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1 \
     --split pilot --private $OUT/longbench/private --out $OUT/longbench/longbench-v2.json
   # 2. RULER, screen (about 14 min); --set-dir only for the regenerated set
   python3 experiments/2026-11-05-context-quality/evaluate.py --url $URL --cache \
     $W/ruler/db43f92ff634bbce1c33d1fb15858aec4bba509a/policy-65536-v1/pilot \
     --split pilot --stage screen --set-dir experiments/2026-12-01-quality-eval-prep/ruler-corpus-2026-12-01 \
     --private $OUT/ruler/private --out $OUT/ruler/ruler.json
   # 3. EvalPlus: generate at 8 (about 15 min), then grade in the serving image (2-5 min)
   python3 experiments/2026-11-05-answer-quality/generate_code.py --url $URL \
     --cache $W/evalplus/v0.1.10 --concurrency 8 --private $OUT/humanevalplus/private \
     --out $OUT/humanevalplus/generation.json
   docker run --rm --user "$(id -u):$(id -g)" --runtime=runc --network none --read-only \
     --cpus 2 --memory 4g --memory-swap 4g --pids-limit 64 --cap-drop ALL --security-opt no-new-privileges \
     --env NVIDIA_VISIBLE_DEVICES=void --env CUDA_VISIBLE_DEVICES= --env SPARK_EVALPLUS_ISOLATED=1 \
     --env OPENBLAS_NUM_THREADS=1 --tmpfs /tmp:rw,nosuid,size=128m \
     --mount type=bind,source=$PWD/experiments/2026-11-05-answer-quality,target=/work,readonly \
     --mount type=bind,source=$W/evalplus/v0.1.10,target=/data,readonly \
     --mount type=bind,source=$OUT/humanevalplus/private,target=/samples,readonly \
     --mount type=bind,source=$OUT/humanevalplus,target=/results \
     --entrypoint python3 spark-ds41f:<arm tag> /work/code_quality.py grade \
     --cache /data --samples /samples/samples.jsonl --out /results/humanevalplus-grade.json
   # 4. tool-eval-bench at 8 (about 10 min)
   ~/spark-lab/tool-eval-bench/.venv/bin/tool-eval-bench --base-url $URL/v1 --model $MODEL \
     --hardmode --temperature 0 --seed 42 --parallel 8 --json-file $OUT/tool-eval-bench.json \
     --output-dir $OUT/tool-eval-bench
   ```

   `--parallel 8` is what `1107` ran. `1107` left the reference date at the bench's default
   (today); so does this.
5. **Close.** `cluster stop --apply`, restore the site profile, `doctor --live`, release the
   hold. Keep `$OUT` and the per-eval `-metrics-before/after.txt` with the run.

**Memory and KV.** The pool is 10.5 GiB per rank, 11.5M tokens, 16 seats. Serial evals hold one
seat and at most 322K tokens (2.8%); HumanEval+ at 8 holds eight seats under 10K tokens each;
tool-eval-bench at 8 at most 450K tokens (4%). `vllm:num_preemptions_total` must not move: the
clients record it in `server_metrics.deltas`. The clients themselves are standard-library
Python holding at most the 24 MB of prompts. `/metrics` must show no running request before
each phase (`api_metrics.snapshot` refuses otherwise), so nothing else may share the arm.

**Thermal.** LongBench's twelve prefills run one at a time with 30 s or more of decode between
them, as the `1129` release probe did at 262K (74 C from below 60 C). The clients have no
thermal guard of their own: watch the hottest GPU (`nvidia-smi` on spark-141e) and pause
between evals until every node is under 60 C.

**Abort when:** `doctor --live` fails; a client exits non-zero (`request-error` is a serving
fault, not a score: the partial receipt stays and the eval is rerun after the arm is
replaced); a preemption; any GPU at 78 C or within 5 C of its slowdown limit (the release
suite halted at 79 C); `MemAvailable` under 5 GiB on any node; another holder's request file.

**Reading the results.** Compare with `1107` tp4-ring as the release notes do: LongBench v2
`8/12`, RULER screen `26/26`, HumanEval+ base `164/164` and plus `156/164`, tool-eval-bench
`91/100` (90 pass, 10 partial, 4 fail). Record the site's numbers as its reference, whatever
they are. A second boot on the same image gives the repeat the methodology asks for.

## Runbook B: the light run on production (tool-eval-bench), with the owner's consent

Only tool-eval-bench is light enough: about 330 short-prompt requests, 68K output tokens, no
prompt over 56K. The others prefill 16K–256K prompts and would hold production's decodes for
tens of seconds at a time; they belong to a window.

**Caps.** `--parallel 1`: one request in flight at all times, so at most 0.1–0.3 requests per
second (one per turn latency) and one seat of sixteen. `--timeout 120`, `--max-turns 8`,
16,384 max tokens. Never `--parallel` above 1 on production. Expected wall time 15–20 minutes.

**Before.** The owner's explicit yes for this run and this hour. `doctor --live` passes on
production. `~/spark-hold.json` absent or yours. A ten-minute `/metrics` baseline with no
benchmark running, saved to a file (`num_requests_running`, `time_to_first_token_seconds` sum
and count, `num_preemptions_total`), so the run's effect is read against it.

**During.** `watch.py` polls `/metrics` every 5 s and stops the client on the conditions below;
`--command` adds a thermal check (run it on the head node):

```sh
python3 experiments/2026-12-01-quality-eval-prep/watch.py --url http://localhost:8000 \
  --waiting-polls 3 --max-ttft <baseline mean + 15> \
  --command "nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits | awk '\$1>78{exit 1}'" \
  -- ~/spark-lab/tool-eval-bench/.venv/bin/tool-eval-bench --base-url http://localhost:8000/v1 \
     --model deepseek-v4.1-flash --hardmode --temperature 0 --seed 42 --parallel 1 --timeout 120 \
     --max-turns 8 --no-live --json-file $OUT/tool-eval-bench.json --output-dir $OUT/tool-eval-bench
```

**Stop when:** `vllm:num_requests_waiting` above 0 for three polls (a queue is forming);
`vllm:num_preemptions_total` moves; the window's mean TTFT exceeds the baseline by 15 s; any GPU
above 78 C; any scenario ends in `error` (read the JSON; the bench continues past errors, the
score does not count with one); a `spark-request.json` appears; a production user reports
latency. The watcher exits 2 and the JSON says which scenarios completed.

**What production sees.** Median prompt 4K tokens (under half a second of prefill); the few
prompts over 16K tokens prefill in 16,384-token chunks, each holding peer decodes about 2 s
(`1129`'s measured worst wait beside a 131K prefill: 1.8–2.0 s), so at most about 7 s extra
latency on a handful of requests over the whole run. Nothing is restarted or reconfigured.

**After.** `doctor --live` unchanged; `/metrics` back to the baseline shape. The JSON must show
0 errors and 104 scenarios; report standard (TC-01..69) and hard mode (TC-70..104) separately,
as `1107` did (126/138 and 64/70 on tp4-ring).

## After the version is fixed: time to the first result

- **Tool-eval-bench on production:** 20 minutes of run plus 10 of baseline, no window needed,
  with the owner's consent.
- **All four on a dev arm:** one window of about 1.5 hours (2 with a cold JIT cache), of which
  about 55–65 minutes are the evals themselves; the numbers are in the receipts as each client
  finishes, so LongBench v2 and RULER (the long-context ones) read about 30 minutes after the
  arm is up.
- A repeat boot doubles the eval time if the owner wants two boots.

## What cannot run here, and why

- **RULER's 524K tier (13 cases)** fits the context (524,288 + 65,536 + 4,096 = 593,920 under
  716,800) but a single 524K prefill took spark-141e to 78–82 C on this site and its fan curve
  is the firmware's; the release ladder stops at 262K for that reason. The owner's call.
- **RULER's 978K tier (13 cases)** cannot run: 978,944 + 65,536 + 4,096 = 1,048,576, and this
  site's context is 716,800.
- **The 960K needle** of `docs/release-benchmark.md` cannot run for the same reason.
- **Vision Eval** (the fifth eval of the release notes) was not in this preparation's scope;
  its data is 630 MB and 2,283 items (`experiments/2026-10-25-vision-eval/`), upstream `1107`
  83.25%, `1126` 83.59%.
- **The committed RULER set** cannot be regenerated here (above); the regenerated set is what
  the runbook uses until upstream's cache is copied over.

## Decisions for the owner

1. RULER: run the regenerated set now (task-level comparison), or ask upstream for the frozen
   cache (`~/spark-lab/datasets/ruler/` on dgx4 or sp1) for an exact-prompt comparison.
2. Whether the production light run may happen, and in which low-peak hour.
3. Whether the 524K RULER tier is worth spark-141e's thermals.
4. Whether Vision Eval joins the first window.

## Files

| | |
| --- | --- |
| `prepare.sh` | builds the work directory: venvs, checkouts, caches, hashes; `--ruler-pilot`, `--accept-corpus-drift` |
| `fetch_ruler_assets.py` | the five RULER inputs against the lock; the essay corpus by the official parser |
| `freeze_screen.py`, `compare_ruler.py` | the screen set over a regenerated pilot; its cases against the committed prompt hashes
| `mock_endpoint.py`, `smoke.py`, `tool-script.json` | the smoke |
| `watch.py` | the production-run supervisor |
| `requirements-tool-eval-bench.txt` | the bench's dependencies as pinned |
| `ruler-corpus-2026-12-01/` | the regenerated RULER set files |
| `runs/` | `assets-01/` (the strict fetch's receipt; its one error is the corpus hash), `ruler-regenerated-01/` (the regenerated receipt and the case-by-case comparison), `smoke/`, `smoke-01-harness-bug/`, `smoke-02-set-keys/` |
