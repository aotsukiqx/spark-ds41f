# Design: prefill chunks beside decode streams paced by milliseconds on the cache block's grid (0878)

Round 2 of item 104. Round 1 (`experiments/2026-12-17-weave-prefill`, PR #24, patch 0877) held a
chunk's token count to the largest multiple of a 2,048-token grid whose cost at a constant per-token
rate fitted a millisecond budget. Its window measured (2026-12-17, `~/rt1217wp/head/replay/<arm>/`):
with four decoding streams beside four prompts of 170K-322K tokens, the 4,096 share raised the streams'
rate during prefill but took 22 % longer on the long prompts, the 2,048 share took 56 % longer, and
the whole-run average per stream fell from 19.5 to 18.3 / 15.8 tok/s. No fixed share is right under
this site's tail traffic.

This round removes the 2,048 grid so a budget can buy any share, and it moves the alignment logic
that a cached prefix relies on. The design answers the dispatch's five questions first; the patch is
written after the coordinator has read this.

Line numbers are those of PR #24's tree, `f4b945316108bc601f7be3885cf9759305a6832c`
(`vllm/v1/core/sched/scheduler.py` unless a file is named). Statements marked *measured* come from
probes that drove the real `Scheduler` of that tree on CPU with the 0877 test file's own helpers
(`tests/v1/core/test_prefill_yield.py`); their output is quoted verbatim.

## 0. What the site runs, and what a chunk costs

From the render of `config/cluster.json` at shape `tp4-switched-eb1a`:

| flag | value | matters because |
| --- | --- | --- |
| `--block-size` | 256 | the KV-cache block; a prefix-cache hit is always a multiple of 256 tokens |
| `--enable-prefix-caching` | on | a follow-up turn starts at its hit, not at 0 |
| `--long-prefill-token-threshold` | 16,288 | the full chunk; 16,288 = 8 x 2,048 = 63 x 256 |
| `--max-num-batched-tokens` | 16,384 | 16,288 + 96 decode rows |
| `--prefill-yield short`, `--prefill-yield-limit-s 10` | | the option every rule below sits under |
| `--async-scheduling` | on | the scheduler's own clock cannot time a chunk (question 3) |
| `SPARK_DS41F_PREFILL_CHUNK_TIER` | 8,192 | production's share beside decode streams |

**A chunk's cost is not proportional to its tokens.** From round 1's receipts, the whole-span prefill
rate beside the decode streams at three shares (`summary.txt`, `prefill N tok/s over the S s span`):

| share (tokens) | prefill tok/s, boot 1 / boot 2 | one chunk, measured |
| --- | --- | --- |
| 8,192 (control and candidate default) | 7,465 / 7,313 (candidate 7,499 / 7,500) | 1,097-1,120 ms |
| 4,096 | 6,164 / 6,118 | 664-669 ms |
| 2,048 | 4,864 / 4,908 | 419-421 ms |

The three points fit `seconds = 0.192 + 111e-6 x tokens` to within 3 % (4,096 predicted 6,350 tok/s
against 6,140 measured): a **fixed cost of about 192 ms per chunk** and a marginal 111 us per token.
0877's constant (105 us per token, no fixed part) undercharges every chunk; at the measured rate
its 450-ms budget bought 4,096 tokens that took about 550 ms, and its 300-ms budget bought 2,048
that took about 420 ms. The fixed part is why smaller shares lose on the whole run: at 256 tokens a
chunk is 220 ms for 1,160 tok/s.

## 1. What the 2,048 grid protects

**The alignment is in `_aligned_prefill_chunk`, not in the grid constant.** The function
(`scheduler.py:1227-1246`) returns

```
min(num_new_tokens, threshold - num_computed_tokens % threshold)      # :1246
```

where `threshold` is whatever `_context_aware_chunk_threshold` resolved (`:1241`) and
`num_computed_tokens` counts the cached prefix. So a chunk always ends at an absolute multiple of the
*active threshold*, counted from the prompt's start. Its docstring (`:1233-1239`) says why: "counting
from the computed tokens (prefix-cache hits included) keeps the boundaries absolute, so they do not
depend on the step's other requests". Commit `33053f304`, which introduced it, names what was at
stake: "where a long prompt splits, which rows each step computes, and DeepSeek V4.1's CED decoder
windows depend on other traffic". `config.py:628-630` turns it on for DeepSeek V4.1 "(
temperature-0 determinism), whatever else the step holds".

**The grid constant does something narrower.** `_DEEP_CONTEXT_CHUNK_GRID = 2048` (`:177`) is read in
exactly one place, `_weave_share` (`:1197, 1205`): it quantises the budget's affordable token count to
a multiple of 2,048 and floors it at one cell. It never touches the alignment arithmetic. 0873's
patch note (lines 57-62) describes the consequence: every legal tier is a multiple of 2,048, so a
prompt's chunk ends at a multiple of 2,048 whatever tier it is under, "a prompt that ran under one
tier continues under another without a transition, and a cached prefix keeps the boundaries it had".

*Measured*, cached prefix 4,096, prompt +20,000 tokens, one decode stream (probe
`probe_no_grid.py`):

```
[production: 0877 unset] hit=4096 chunks=[4096, 8192, 7712]
[production: 0877 unset] ends at [8192, 16384, 24096]
[production: 0877 unset] ends % 2048 == 0: [True, True, False]   ends % 256 == 0: [True, True, False]
[a: no grid, ms=300] hit=4096 chunks=[1602, 2849, 2849, 2849, 2849, 2849, 2849, 1304]
[a: no grid, ms=300] ends at [5698, 8547, 11396, 14245, 17094, 19943, 22792, 24096]
[b: grid=256, ms=300] hit=4096 chunks=[1536, 2816, 2816, 2816, 2816, 2816, 2816, 1568]
[b: grid=256, ms=300] ends at [5632, 8448, 11264, 14080, 16896, 19712, 22528, 24096]
[b: grid=256, ms=300] ends % 2048 == 0: [False, False, False, False, False, False, True, False]   ends % 256 == 0: [True, True, True, True, True, True, True, False]
```

Three things follow.

1. **The grid is not what keeps a cached prefix's boundaries absolute.** Even with no grid (a: the
   affordable count 2,849 taken raw), every chunk but the last ends at a multiple of the share
   (5,698 = 2 x 2,849), because `_aligned_prefill_chunk` still aligns to it. The boundaries stay a
   function of the prompt's position, not of the hit: with the hit at 4,224 instead of 4,096, (a)
   ends at the same 5,698 / 8,547 / ..., with a first chunk of 1,474 instead of 1,602.

2. **The first chunk already differs between a hit and a cold run, by design.** Production gives a
   cold prompt an 8,192 first chunk and a prompt with a 4,096 hit a 4,096 one; both end at 8,192.
   That is the invariant (`:1246`), unchanged since `33053f304`: ends coincide, the first chunk
   absorbs the hit.

3. **What the grid does protect is composability between thresholds.** With 2,048 as the unit, every
   tier 0873 accepts (2,048 ... 14,336) and the 2,048 tier from 512K (`:179`) share their
   boundaries: a prompt crossing 512K under the 8,192 tier lands on a multiple of 2,048 and continues
   without a transition chunk. Under a share that is not a multiple of 2,048, the crossing needs one
   transition chunk of `2048 - position % 2048` tokens. 0873's own test already describes that shape
   for a solo prompt that ran 44 x 6,096 chunks and meets decode peers (transition of 2,112 tokens);
   it is not new, but it becomes the rule rather than the exception.

**The CED decoder does not depend on where chunks end.** `replay_rows`
(`vllm/models/deepseek_v4_1/ced.py:127-147`) anchors the replay floor at the prompt's end, not at a
chunk boundary: `floor = max(prefix, prompt_end - CED_WINDOW)` (`:160`), and says so ("Wherever the
prompt's chunks end, each replayed row then sees the same decoder rows", `:138`). The record holds
across 8,192, 4,096 and 2,048 chunkings for this reason. The protected property is the one in
`33053f304`: which rows a step computes and where a prompt splits must follow from the prompt, not
from what else the step holds.

**Does a hit cut different chunks than a miss?** Yes, in the first chunk only, today and after this
round: the ends are the prompt's absolute multiples of the active threshold either way. Removing the
grid changes *which* multiples (of the share instead of of 2,048), not whether they are absolute.

## 2. What replaces the grid

Three candidates, as the dispatch lists them.

**(a) End each chunk at a prefix-cache block boundary.** The block is 256 tokens (`--block-size
256`). Ending at a multiple of 256 keeps `_aligned_prefill_chunk`'s arithmetic valid with
`threshold = share`, where the share is any multiple of 256. A prompt's ends then stay a function of
its position.

**(b) Keep the alignment, lower the grid from 2,048 to the block size.** This is (a) stated from the
share's side: the share is quantised to the block, so the ends are block multiples by construction.
There is no third behaviour between them; the design below is (a) = (b).

**(c) No alignment, but one share per prompt from its first chunk to its last.** Without the `%` in
`:1246`, a chunk is `min(share, remaining)` and the prompt's ends are `hit + k x share`. The hit
enters the boundary. A prompt served cold (ends at k x share) and the same prompt served on a 700-token
hit (ends at 700 + k x share) would split at different rows. `33053f304` exists to prevent exactly
that ("prefix-cache hits counted"), and 0063's rationale states the case: "a prefix-cache hit of
1536 tokens: the first chunk ends at 8096, as in a cold run". Pinning the share per prompt removes
one source of variation and keeps the one the determinism record is written against. Rejected.

**Chosen: (a) = (b).** The share is the largest multiple of the block (256) at most the tier whose
modelled cost fits the budget; `_aligned_prefill_chunk` is untouched and keeps ending chunks at the
share's absolute multiples.

Two things the block grid exposes that the 2,048 grid hid, both *measured*, and the rules they force:

**The first chunk can be cut to one block.** With a share of 2,816 and a cached prefix of 16,384
(the site's full chunk), the first chunk is `2816 - 16384 % 2816 = 512` tokens; with a prefix of
15,872 it would be 256. On the 2,048 grid every share divided every legal tier, so a prompt that had
run under production's 8,192 always started a share on a cell boundary. *Measured* (probe
`probe_follow_up.py`, prefix 16,384, decode stream running, follow-up delta 700):

```
[production      ] hit=16384 delta=700 chunks=[700] n=1 first_step=True
[0877 ms=300     ] hit=16384 delta=700 chunks=[700] n=1 first_step=True
[proto grid=256  ] hit=16384 delta=700 chunks=[512, 188] n=2 first_step=True
```

A 700-token turn becomes a 512-token chunk (about 250 ms, nearly all fixed cost) and a 188-token
one. Rule, as the coordinator ruled it on 2026-12-17: **the share applies to a prompt only when its
new tokens exceed one full chunk**; a prompt whose new tokens fit one `long_prefill_token_threshold`
is not paced by the budget and takes production's unpaced threshold, **capped at the tier** (8,192
on the site), not the full 16,288. 0873 already names such a prompt short and admits it ahead of
long chunks (`_prefill_fits_one_chunk`, `:1279-1304`, and `_short_inflight_prefills`). The cap is
what the ruling adds: a turn is then chunk for chunk what production gives it (a 12,000-token
delta is `[8192, 3808]`, never one 12,000-token chunk that would hold the decode streams for
about 2.0 s), and a turn that fits one tier takes one chunk under any budget. *Measured* with the
capped rule (probe `probe_short_cap.py`, 300-ms budget, block grid):

```
[production        ] hit=16384 new=700 one_chunk=True chunks=[700] n=1
[0878 proto capped] hit=16384 new=700 one_chunk=True chunks=[700] n=1
[production        ] hit=16384 new=7200 one_chunk=True chunks=[7200] n=1
[0878 proto capped] hit=16384 new=7200 one_chunk=True chunks=[7200] n=1
[production        ] hit=16384 new=12000 one_chunk=True chunks=[8192, 3808] n=2
[0878 proto capped] hit=16384 new=12000 one_chunk=True chunks=[8192, 3808] n=2
[production        ] hit=8192 new=20000 one_chunk=False chunks=[8192, 8192, 3616] n=3
[0878 proto capped] hit=8192 new=20000 one_chunk=False chunks=[256, 2816, 2816, 2816, 2816, 2816, 2816, 2816, 32] n=9
```

Every turn within one full chunk is now production's, chunk for chunk: a 7,200-token delta takes one
chunk under any budget, a 12,000-token one `[8192, 3808]` exactly as in production (the first
design gave `[12000]`; the cap removes that). A turn over one full chunk takes the budget share
(the 20,000-token line), and on the block grid that pays the price at both ends described next.

**The long prompt pays the block grid's price at both ends.** The last two lines above are the long
prompt the short-prompt rule does not cover: on the block grid its first chunk is
`2816 - 8192 % 2816 = 256`, one block, and its last is 32 tokens (20,000 - 256 - 7 x 2,816),
because neither the prefix nor the length is a multiple of the share. Both are cheap in tokens and
dear in fixed cost (256 tokens about 220 ms, 32 about 196 ms: 416 ms of the 20,000 tokens' 2.4 s).
0878 takes the remainder in the prompt's last chunk as every version has (`min(num_new_tokens,
...)`, `:1246`); it does not merge a one-block first chunk into the next one, because the merge
would end that chunk off the share's grid, and the grid is the invariant. This is the price of a
share that does not divide the site's cached prefixes; the short-prompt rule keeps it off the
common path, where it would be paid on every follow-up turn, and on a long prompt it is under a
fifth of one chunk in two.

**The floor.** A budget small enough to buy one block would make 256-token chunks at 1,160 tok/s.
The floor is a share of 1,024 tokens (four blocks; about 306 ms by the model) and the start-up line
names it. Below the floor the share is the floor, as 0877's was one cell.

## 3. What the millisecond budget measures

**The budget is spent on a modelled chunk cost, and the model has a fixed part.** 0877 spent its
budget at `tokens x s_per_token`. The site's three shares say the cost is `F + M x tokens` with
`F = 0.192 s` and `M = 111e-6 s`. 0878 solves `F + M x share <= budget` for the share:
`share = floor((budget/1000 - F) / (M x 256)) x 256`, capped by the tier and floored as above. Both
constants are environment-settable as 0877's were; the defaults are the fit above, taken from the
eight replays of round 1 at the three shares. A budget that does not cover the floor's cost
(`F + 1024 M = 306 ms`) reads the floor, with one warning naming both.

The fit against the three measured shares (model tok/s against measured, both boots):

| share | model | measured |
| --- | --- | --- |
| 8,192 | 7,438 | 7,313-7,500 |
| 4,096 | 6,334 | 6,118-6,164 |
| 2,048 | 4,884 | 4,864-4,908 |

and the model's prefill-time ratio against the measured one (sum of the four prompts' walls against
the control's of the same boot): 4,096 +17.5 % modelled against +21.6 / +19.9 % measured, 2,048
+52.4 % against +57.5 / +52.5 %.

**What the budget buys, so the window is read against a prediction and not surprised by one.**
Modelled on the four prompts of the burst (1,020,922 tokens), share by budget, time against the
8,192 share:

| budget (ms) | share | one chunk (ms) | four prompts against production |
| --- | --- | --- | --- |
| 300 | 1,024 (the floor) | 306 | +122 % |
| 450 | 2,304 | 448 | +44 % |
| 500 | 2,560 | 476 | +38 % |
| 550 | 3,072 | 533 | +29 % |
| 600 | 3,584 | 590 | +22.5 % |
| 619 | 3,840 | 618 | +19.8 % (the smallest budget inside the gate's +20 %) |
| 700 | 4,352 | 675 | +15.5 % |
| 800 | 5,376 | 789 | +9.1 % |
| 1,000 | 7,168 | 988 | +2.5 % |
| 1,100 | 7,936 | 1,073 | +0.7 % |

The fixed cost, not the grid, decided round 1: every 8,192-token step of prefill is two 4,096 steps
that each pay 192 ms, so a share that halves the chunk adds about a fifth to the prefill. A finer
grid lets the budget land between 2,048 and 4,096; it does not make a short chunk cheap. The
dispatch's target (a stream's rate during prefill up, the long prompts' time within +20 %) is
reached only at 619 ms and above, where the share is 3,840-8,192 and one chunk is 618-1,100 ms.
The window's arms are chosen from this table (section 9), and a reading that disagrees with the
model's share, not just with its time, is the signal that the model is wrong on the site.

**Why a modelled cost and not the last chunk's measured time.** The scheduler has no clock for a
chunk. It reads `time.monotonic()` when it schedules a prefill chunk (`:3405`) and again at the next
`schedule()` (`:1497`), and its own comment (`:1498-1505`, from 0837) says why that is not the
chunk's duration: under `--async-scheduling` "the next schedule() runs as soon as the preceding step
... finishes, while this prefill chunk is still in flight on the GPU", so it falls back to an
estimate for the stall accumulator. The one moment the engine learns a chunk is done is
`update_from_output` (`:3830-3835`), which carries no timestamp, so a measured design would time
*output N-1 to output N*, which includes the queue. Prometheus at 1 s holds counters only
(`iteration_tokens_total_count`, `num_requests_running`, ...; no step duration), and the engine's
10-second line is a request-completion rate (17,008 tok/s for the first prompt's 170,087 tokens in
its finishing window against 5,990 tok/s of wall).

A measured design would also have the two problems the dispatch names. It has no first reading, so
it starts on a constant anyway. And one slow chunk (a prefill that landed beside a large decode
batch, a thermal step) would shrink the next share; a smaller share is a *worse* rate because of F,
so the next chunk is slower per token, and the loop runs down to the floor: positive feedback. It
could be damped (an exponential mean bounded to [0.5x, 2x] of the model, shrinking only, never
growing on a measurement), but that is a controller with state, and the fixed-cost model already
reproduces the site's three shares to 3 %. The window of this round measures whether the model's
shares land where it predicts (the start-up line names the share; the engine line and the replay
give each chunk's wall); a measured controller is the round after, if the model misses.

**A share is fixed for the prompt.** Resolved once, when the prompt's first chunk is scheduled,
from the budget and the model; it does not change while the prompt prefills. Decodes arriving or
leaving change nothing for a prompt already prefilling. This is (c)'s good half, taken without
dropping the alignment.

## 4. The last chunk

**Not split.** Mia-Lab splits a final CED chunk over 512 rows because their replay costs about 75 ms
on top of a chunk and scales with its rows. Here the replay is bounded in rows: `CED_WINDOW = 128`
(`ced.py:20`); `replay_rows` sets the floor at the prompt's end less 128 (`ced.py:160`) and keeps
`min(limit, CED_WINDOW)` rows on the last chunk, one row on every chunk before it (`ced.py:136-138`).
The last chunk costs its share plus at most 128 rows, about 14 ms at M. Splitting it would add one
chunk per prompt, then one fixed cost F (192 ms) and one more boundary, to save at most 14 ms.

Chunk counts per prompt on the site's burst (1,020,922 tokens in four prompts), whole prompt
prefilled, no cached prefix:

| share | 170,087 | 261,996 | 321,825 | 267,014 | chunks in all |
| --- | --- | --- | --- | --- | --- |
| 8,192 (production) | 21 | 32 | 40 | 33 | 126 |
| 4,096 | 42 | 64 | 79 | 66 | 251 |
| 2,816 | 61 | 94 | 115 | 95 | 365 |
| 2,048 | 84 | 128 | 158 | 131 | 501 |
| 1,024 (the floor) | 167 | 256 | 314 | 261 | 998 |

Splitting the last would add 4. The counts are what the gate's time band sees: each chunk costs F, so
8,192 -> 2,816 adds 239 x 192 ms = 45.9 s of fixed cost to 137 s of prefill, and 8,192 -> 4,096 adds
125 x 192 ms = 24.0 s, which is the model's +17.5 % against the +22 % the 4,096 share measured.

## 5. 0751

0751 did two things: it gated the 2,048 step-down to contexts from 256K, and it interleaved K = 2
decode steps once the accumulated prefill stall reached 1.0 s.

- **The 256K gate is already gone.** 0873 removed the `num_computed_tokens < 262144` early return
  from `_context_aware_chunk_threshold`; the function (`:1153-1183`) now paces at every context below
  512K. Nothing of it is left to move.
- **The interleave stays as it is.** `_PREFILL_DECODE_STALL_THRESHOLD_S = 1.0` and
  `_PREFILL_DECODE_INTERLEAVE_STEPS = 2` (`:180-181`), armed at `:1521-1524`. It is why a decoding
  stream reads about 6 tok/s beside an 8,192 chunk instead of 2: per 1.0 s of stall it gets two pure
  decode steps. 0878 changes neither constant nor the accumulator.

**0878 touches neither.** The patch lowers what `_context_aware_chunk_threshold` returns on the
decode-paced path below 512K, as 0877 did, and leaves the stall accounting, the K = 2 interleave,
the 2,048 tier from 512K and the yield limit alone. From 512K a prompt's share is 2,048 whatever the
budget, as under 0877 (`test_from_512k_the_tier_is_2048_whatever_the_budget`).

## 6. Does this round make the common cached-hit path worse?

**With the variable unset: no.** The threshold is the tier, step for step, and the share never
resolves. The tests of 0877's `test_without_a_budget_the_threshold_is_the_tier_step_for_step` and
`test_the_budget_leaves_a_solo_prompt_and_a_disabled_option_alone` keep holding on the new tree, and
the candidate default arm's render differs from production's in the image name only.

**With a budget set: not where 0873 already calls the prompt short, and yes elsewhere, by a
computable amount.**

- **A follow-up turn whose new tokens fit one full chunk (the site's p50 700-1,700 and p90
  3,500-7,200 uncached tokens, 0873's rationale): not worse.** Measured above: with the short-prompt
  rule the turn takes one chunk under any budget, as in production. Without the rule the 256 grid
  made it two (`[512, 188]` for 700 tokens). The rule is what keeps the common path whole, and the
  patch's tests pin it.
- **0877 already made this path worse, unmeasured.** On the 2,048 grid with a 300-ms budget a 3,500
  token turn took two chunks and a 7,200 one took four (`[2048, 2048, 2048, 1056]`), where production
  takes one. Round 1's replay had only long prompts, so its window could not see it. 0878's
  short-prompt rule repairs that for 0878; 0877 stays as delivered.
- **A long prompt (over one full chunk of new tokens): yes, by its chunk count.** It takes
  `ceil(new / share)` chunks against `ceil(new / 8,192)`, each with the fixed cost F, and beside
  decode streams its streams run faster while its own prefill runs slower. That is the trade the
  gate reads (section 7), and section 3's table is the prediction: a 300-ms budget is the floor
  (1,024) and about +122 % on the four prompts; no budget below 619 ms is inside the gate's +20 %
  line; from 619 ms the share is 3,840 or above and the gain for the decoding streams is a fifth or
  less off the chunk's time.

## 7. How the burst gate reads

Carried from the dispatch, for the brief:

- every arm at least two boots; the gate reads the mean of an arm's two boots against the mean of
  the control's two;
- the judged number is the whole-run average per stream; the rate during prefill is reported, not
  judged;
- pass: whole-run average >= 90 % of the control's and the four long prompts' walls <= +20 %; stop
  between; fail below / above.

Round 1's readings, same load, two boots each (`summary.txt`): control 19.5 / 19.4 tok/s and 278 /
284 s; candidate default 19.8 / 19.8 and 277 / 277; 4,096 share 18.5 / 18.2 and 339 / 341 (+22 %);
2,048 share 17.9 / 17.8 and 439 / 433 (+56 %). Boot-to-boot differences are within 2 %, so two boots
pair.

## 8. What the patch will do, in one list

Ruled by the coordinator on 2026-12-17: items 4 and the two arms of section 9. Awaiting the owner:
whether this round is made to the table's expectation or measures the fixed cost first (section 9).

1. Grid = the KV block (256); alignment untouched (`_aligned_prefill_chunk` ends chunks at the
   share's absolute multiples).
2. Cost model `F + M x tokens`, defaults `F = 0.192 s`, `M = 111e-6 s`. The variables are 0877's
   two, with their names and meanings unchanged: `SPARK_DS41F_PREFILL_WEAVE_MS` (the budget) and
   `SPARK_DS41F_PREFILL_S_PER_TOK` (M). F is a class constant
   (`Scheduler._PREFILL_WEAVE_S_PER_CHUNK`), not a variable: the dispatch asks for no new name, and
   the window is not there to tune F. Unset or empty: the schedule is 0877-unset's, which is
   production's, step for step.
3. Floor 1,024 tokens; tier the ceiling; 2,048 from 512K unchanged.
4. A prompt whose new tokens fit one full chunk is not paced by the budget; its threshold is
   production's unpaced one, **capped at the tier** (ruled: yes, with the cap). A prompt over one
   full chunk behaves as this design's long prompt (the budget share). Two tests pin the two ends
   of the rule, beside a decode stream, on a cached prefix, with a budget that would otherwise cut
   the turn into pieces (300 ms on the block grid, share 2,816):
   - a 7,200-token delta is one chunk, `[7200]`;
   - a 12,000-token delta is `[8192, 3808]`, chunk for chunk production's (the first design's rule
     gave `[12000]`; the cap removes that).
   A third pins the rule's far side, so that the budget's effect on a long prompt is on record as
   intended and is not later mended as a bug: a 20,000-token delta on an 8,192 prefix (over one full
   chunk) takes the share, nine chunks under the 300-ms budget on the block grid, the first 256
   tokens, where production takes `[8192, 8192, 3616]`. Such a prompt is the last turn of a very
   long conversation; its uncached delta is over one full chunk, it is paced by design, and what
   the rule protects is every turn of 16,288 tokens or less.
   All three are measured on the prototype (`probe_short_cap.py`, section 2); the patch's test file
   carries them as its own.
5. One share per prompt, resolved at its first chunk.
6. No tail split; 0751's interleave untouched.

## 9. The window's arms, from the table

The gate's two bands leave one useful span of budget (section 3): 619 ms to 1,100 ms. Inside it the
share moves 3,840 -> 7,936 in steps the 2,048 grid could not express, which is the only thing this
round adds over 0877. The arms, each one variable over the candidate default and each with at least
two boots:

| arm | `SPARK_DS41F_PREFILL_WEAVE_MS` | model share | model time against production |
| --- | --- | --- | --- |
| candidate default | unset | 8,192 (the tier) | 0 |
| ms-a | 650 | 4,096 | +17.5 % (the edge of the band) |
| ms-b | 800 | 5,376 | +9.1 % |

Ruled on 2026-12-17: two arms at 650 and 800 ms, as in the table.

Two arms and not one, because the table is a prediction: if the site's fixed cost is higher than
0.192 s the band's floor moves up, and a second point tells the difference between "the model's F is
low" and "the share did not take". A third arm below 619 ms (the floor, at 300 ms) is the
control for the prediction and not a candidate for promotion: the brief may carry it if time
allows, marked so.

**Awaiting the owner's choice** (the coordinator has put it to him; no code until he answers):

- **(甲) Make the round to the table's expectation.** The fixed cost bounds what any budget can
  gain; the expected result is "the decoding streams gain under a fifth of the chunk's time, the
  long prompts take 9 % to 17.5 % longer", and the window measures that expectation in.
- **(乙) Measure the fixed cost first.** Add an arm at 16,288 (the solo chunk size) beside decode
  streams, read whether F is real and how large, and decide afterwards whether a budget is built
  around it.

If the owner chooses (乙), the coordinator sends that arm's requirements and they are added here
before the patch is written.
