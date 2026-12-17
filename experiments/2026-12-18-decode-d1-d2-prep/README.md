# 解码侧 D1+D2 离线备件（2026-12-18）

离线准备，未接触任何节点、未 ssh/scp/sftp/rsync、未跑 docker、未开窗口、未建镜像、未 deploy、未 push。基线分支
`fork/site/on-main` = `79bcacbfc6c59f7f27774a30dab8d9dacf708f76`（release 1214-copy31 的 promotion commit），工作分支
`aotsukiqx/decode-d1-d2-prep`。生产 `spark-ds41f:copy31-image-1`（vLLM 748 补丁，`27b970e7f23a`/`a3fc638f0867`）。
窗口是否打开、何时打开、promotion 与否由业主/协调员决定。

## 目录内容

| 文件 | 是什么 |
| --- | --- |
| `vllm/series`, `vllm/0880-moe-down-compact-17-32.patch`, `vllm/0881-mhc-post-pre-wait-residual-product.patch` | 新 vLLM 系列：`include ../../2026-12-16-copy31-image/vllm/series` + 0880（D1）+ 0881（D2(b)）。750 补丁。`git am --quiet --committer-date-is-author-date`（同一 committer）结果：`HEAD=f22bb3283acd8c00ac5dc0e2ba7ece7c47ac0bab`，`tree=a3645bac26b9ffc31d7f38a9fff7caaad378a682`。 |
| `upstreams.lock.json` | 以 copy31 锁为底，改 `captured_at`/`updated_at`、`source_manifest`、`sources.vllm` 的 `patch_series`/`patch_count`(750)/`patch_head`/`expected_tree`，以及 `generated_from_baseline = 2026-12-16-spark-ds41f-1214-copy31`（`config/cluster.json` 的 `promoted_baseline`；copy31 锁里写的是 `...-1214`，保留会让 `doctor` 报 `cluster and upstream locks name different baselines`，已实测）。 |
| `source.json` | 候选自己的 source manifest：copy31 的清单 + `patch_series`/`patch_count`/`patch_head`/`expected_tree`/`patchset_sha256=f5b1565719294b1200ef56a44597a8663c4ccd61e93d1ff8abfb3d95c14a70ba` + `candidate=decode-d1-d2` + `added_patches`。 |
| `tp4-switched-d1-d2.json`, `tp4-switched-d1-d2-dev.json` | 候选臂：`config/cluster.json` 的 `tp4-switched-eb1a`，镜像 `spark-ds41f:decode-d1-d2-1`，五棵树 `expected_labels`（vllm=`a3645bac26…`），`upstreams_config` 指本目录锁；`-dev` 加 `VLLM_SERVER_DEV_MODE=1`。 |
| `tp4-switched-control-dev.json` | 同日对照 dev 臂：生产配方 + `VLLM_SERVER_DEV_MODE=1`。 |
| `suites/screen-decode-d1-d2-eb1a.json` | 短筛选套件（同 `release-eb1a` 的 `grid`/`c16`/`prefill` 三步和参数）：engine grid（步长 20 形状）、c16 闭环（16 流）、prefill 32,768 / 131,072 / 262,144 各 3 次。约 16-18 分钟一次。 |
| `scripts/boot-arm.sh`, `boot-gate.sh`, `run-step.sh`, `det_same.py`, `arm_gate.py` | 启动门（Engram 8/8/0/0、镜像 tag/同 ID、profile、1214 模型、七条 copy31 开关、tier 8192、dev 行、命令行 threshold 16288/batched 16384）、构建步包装、跨臂确定性比较、筛选门。 |
| `scripts/brief_check.py` | 任务书与套件离线检查器（静态/哈希/stop gate 4 例/boot gate 5 例/锁与指纹/render/doctor/时间表）。 |
| `window-brief.md` | 候选窗口任务书（只筛不升，无 promotion；约 171 分钟，硬线默认 280 分钟）。 |

## A. D1：17–32 行融合 MoE down + route sum（`0880`，已落补丁）

### 重建树里的位置（748 补丁树，`git show 27b970e7:…`）

- `vllm/models/deepseek_v4_1/tilelang/moe.py`：`LATE_TRIGGER_ROWS = 16` 在 :70；`moe_combine_v41` 在 :497（`pdl.chain()` :535，
  先 wait 后读 `Shared`，即 0799 的修复）；`grouped_fp8_fp4_gemm` 在 :863，`body` 在 :1209（`if gather:` 的 `pdl.wait()`/
  `pdl.chain()` :1229-1233；`if not gather:` 的 down 权重预载、`pdl.wait()`/`pdl.chain()` :1316-1335；`pdl.trigger()` :1393）；
  `MoeExpertsV41Plan.kernels` 在 :2148；`tile_height` 在 :2224（`routes >= block_M*num_experts`→64，`>= decode_block_M*num_experts`→32，
  否则 16）；`_kernels_for` 在 :2248（`rows >= LATE_TRIGGER_ROWS` 返回 `late_gate_up, swiglu, late_down`）；`run` :2351；
  `run_routed` :2400。
- `vllm/model_executor/layers/fused_moe/tilelang.py:164-220`：`TileLangExperts` 构造 `MoeExpertsV41Plan`（生产 `slot_map=False`
  → `narrow_codes=True`，`out_dtype` 在 `fold_shared` 时是 `in_dtype`=BF16，`down_num_stages=2` 因为 TP4 的 `intermediate=576`，
  576%128=64）。
- 头标与测试：`tests/kernels/moe/test_deepseek_v41_tilelang_moe.py`（已在 `config/release-tests.json` gate 清单 175 个里）、
  `tests/kernels/deepseek_v41_pdl_sources.py`（`CHAIN` 加 `moe_down_compact`）。

### 17–32 行为什么没有专用路径、现路径怎么走

- `tile_height(17..32)`：`routes = rows*6 = 102..192`，远小于 `16*384=6144`，所以高度恒为 `decode_block_M=16`。
- 布局：`layout_tiles(rows, topk=6, block_M=16, num_experts=384) = min(routes, ceil(routes/16)+384) = routes`
  （102..192 个 tile）；`moe_dispatch_v41` 把每个 expert 的路由连续、padding 到 16 行，17–32 行时几乎每条路由独占一个
  16 行 tile（活跃 expert 约 102..192 个），`layout_rows = tiles*16` 最大 3,072。
- down：`grouped_fp8_fp4_gemm(N=5120, K=576, gather=False, block_M=16, block_N=128, num_stages=2, coded_scales=True,
  narrow_codes=True, trigger_after_loop=True)`，grid `(5120/128=40, tiles)`。每个 CTA 先按 `TileExpert[t]`/`Order`/`SFBase`/
  `Narrow` 预载 stage 0 权重（在 `pdl.wait()` 之前；0525），等 `moe_swiglu_cast`，再逐 K 块跑 coded-scale 流水线，最后只把 live
  行写回全局 `y[layout_rows, 5120]` BF16（每行 128 列）。
- combine：`moe_combine_v41` grid `(hidden/block_D, rows)`，每 token 每列按 **route slot 顺序 0..5** 在 FP32 里累加
  `acc = acc + cast(Y[RoutePos[token,k]], float32)`（`weighted=False`，权重已在 SwiGLU 里乘过），有 shared 时再加
  `cast(Shared, float32)`，最后一次 `bfloat16` 舍入。
- 这就是 17–32 行的全部现状：没有专门内核；`LATE_TRIGGER_ROWS=16` 只改 PDL trigger 位置，不改 tile 高度或布局。copy31
  草稿上限 31 让 17–32 行成为常态（每步 40 层 × 一次 down + 一次 combine，全局 `y` 读写约 `rows*6*5120*2*2` 字节/层）。

### 新内核 `moe_down_compact_v41`（`moe.py`，插在 `grouped_fp8_fp4_gemm` 后，新树 :1611 起）

- 选择：`MoeExpertsV41Plan` 新参数 `compact_down_17_32: bool = True`；`_compact_down_supported()` 要求 `narrow_codes` 且
  `not slot_map`、`out_dtype == torch.bfloat16`、`down_num_stages == 2`、`decode_block_M == 16`、`block_N == 128`、
  `hidden % 128 == 0`、`intermediate % 64 == 0`；`_compact_down_eligible(rows, out)` 再加 `out is not None`、out 是
  `(rows, hidden)` BF16、`17 <= rows <= 32`（`max_rows` 允许）。`run()` 命中时走融合路径（不调用 `dispatch.combine`）；
  `run_routed()`（expert_slots 缓存、deferred combine/SP prefill）保持旧路径。
- 机制：grid 仅 `(N/block_N = 40)`（每个 CTA 负责一个 128 列输出块），按 `NumTiles[0]`（dispatch 写出的 live tile 数，
  升序 expert ID）循环：
  1. 每 tile 用 TMA 载入该 expert 的 `w2` tile 与 coded scale（wide/narrow 共用 `code_base` 逻辑）、用 `cp.async` 载入
     16 行布局激活（`hq/h_words`），复用与 `grouped_fp8_fp4_gemm` 相同的 K 流水线/scale 展开/`T.mma_gemm_blockscaled`
     （K 循环全展开；stages=2，`tail=64` 走 `BT` 尾块；跨 tile 的 mbarrier parity 用 `uses_s = q + (s < r)` 追踪）。
  2. tile 结果按 `C_local -> C_tile(BF16)` 存进 `slots[token, slot, 128]`（`route = Order[t*16+i]`，
     `token = route // topk`，`slot = route % topk`）。每条路由只属于一个 tile，槽位按 `(token, slot)` 不相交。slots 是
     `(32, 6, 128) bfloat16 = 49,152 B` 共享内存。
  3. 全部 tile 后一次 `T.sync_threads()`；每线程负责一列 `tx`（`threads=128=block_N`），对 `row in 0..M-1` 按 slot 0..topk-1
     检查 `RoutePos[row,k] >= 0`，在 FP32 里 `acc = acc + cast(slots[row,k,tx], float32)`（初值 0.0），`shared=True`
     时再加 `cast(Shared[row, bx*128+tx], float32)`，最后 `cast(acc, bfloat16)` 写 `Out`。
  4. 内核开头 `pdl.wait()`，末尾 `pdl.trigger()`（`CHAIN` 要求 wait 在所有 pointer 读之前、trigger 在 wait 之后；中间没有
     任何 global 读）。`shared=False` 时 `Shared` 参数传 `out` 作形状占位、编译期分支不读它。
- 共享内存估算（`block_N=128, stages=2`）：`B_shared` 2×128×128×1B=32,768 + `A_shared` 4,096 + scales ~2,000 +
  `C_tile` 4,096 + `slots` 49,152 + rows 192 + barrier ≈ 92 KB < 99 KiB 上限（GB10 每 block 99 KiB，`docs/fundamentals.md:82`）。
- 为什么逐位：
  - 每个路由的 down 结果在 `C_tile` 里仍先舍入到 BF16（与旧内核写 `C[...]` BF16 相同，MMA 累加在 FP32 内同序同块）。
  - 折叠在 FP32 里按 route slot 顺序 0..5 做 `acc = acc + cast(bf16)`，初值 0.0，跳过 `RoutePos < 0`；shared expert 在
    路由和之后以 FP32 加数加入，最后一次 BF16 舍入——与 `moe_combine_v41(weighted=False)` 逐条相同。没有任何 FMA 重排。
  - **与计划措辞的偏离（重要）**：`plan.md` 要求「折叠顺序保持 expert-ID 升序、共享专家最后」。重建树里生产参考
    `moe_combine_v41`（:497）折叠的是 **route slot 升序**（`route_partials` 按 score 降序选 topk，slot 顺序不是 expert-ID
    顺序），`shared` 最后。折叠顺序若改成 expert-ID 升序，FP32 加法结合顺序变化，随机路由下就会与旧路径不逐位相同。
    本补丁保持 **写入按 expert-ID 升序的 dispatch tile 遍历、槽位按 (row, slot) 不相交、折叠按 slot 升序**，以满足验收
    「对旧路径逐位相同（M=17、24、31、32）」。计划那句适用于 ds41-fast 自己的累加参考，不适用于本站 slot-order 参考。
- 风险 / 没核：
  - **离线没有 TileLang/GPU**（本机无 torch/tilelang/nvcc；`python3 -m py_compile` 只过 Python 语法）：内核 TIR 是否能
    在 TileLang 0.1.16 正确 trace/编译（动态 `NumTiles[0]` 作循环界、跨 tile mbarrier parity 表达式、`T.Parallel` 写
    `C_tile`、`slots[row, k, tx]` 动态共享索引）只有窗口能答。
  - 40 个 CTA（5120/128）在 48 SM 上只有 40 SM 忙、每 CTA 串行循环 102..192 个 tile；可能带宽喂不满或延迟暴露，收益可能
    低于计划的 5–10%（本移植只省全局 y 往返与 combine launch；权重流量不变）。
  - 生产 `fold_shared` 路径下 `shared` 是 callable（aux stream 的共享专家）：`run()` 在发射融合内核前调用 `shared()`，
    其 event wait 会插在融合内核之前（旧路径是 down 之后、combine 之前），可能损失共享专家 down 与 routed down 的重叠。
    窗口的 c16 步长会直接量到净效果。
  - 窗口测试：`test_moe_experts_compact_down_matches_old_path` 比较旧/新 plan 的 `torch.equal(..., view(torch.int16))`
    （M=8、17、24、31、32，有/无 shared）；`test_moe_experts_compact_down_selection` 断言 8/16/33 行与 FP32 输出不选融合
    路径、`compact_down_17_32=False` 时无融合内核；`deepseek_v41_pdl_sources` 的 CHAIN/源码检查。
  - 没有新增测试文件（改的是已在 gate 的 `test_deepseek_v41_tilelang_moe.py`），`config/release-tests.json` 保持 175。

## B. D2：把计算挪进等待窗口

### D2(a) router gate 权重第二批加载提前到 PDL wait 之前（状态：**仅设计，未落补丁**）

- 重建树位置：生产 decode 行的 router gate 走 `TileLangGateRouter._compute_routing`（`router.py:1264`）→
  `_partial_specs(gate, rows)`（`linear.py:229`；gate 形状 (384, 5120)，`bf16_shards`=`gemm.py:2630` 给 8 shards，
  `BF16_SPLIT_ROWS[(384,5120)]=256`）→ `partials_kernel(gate, rows)`（`linear.py:221`，`PARTIAL_ROW_TILES` 选最小的 ≥ rows 的
  block_M；17–32 行选 32）→ `bf16_gemm_partials`（`gemm.py:1369`，`pdl.chain()` 在 :1395，随后
  `for kb in T.Pipelined(shard_blocks=10, num_stages=3)`，grid `(6, 8, 1)=48` CTAs）。它也是其它 BF16 投影的 decode split-K
  内核。
- 机制：`B` 是模型权重，与上一个内核（mHC finalize）输出无关；把 `T.Pipelined` 的前 2 个 stage 中权重 tile（“第二批”）
  在 `pdl.wait()` 前发出，`A`（hidden states）仍只在 wait 后读。需要把 `T.Pipelined` 改写成显式两阶段预取（像
  `grouped_fp8_fp4_gemm` 的 TMA/cp.async 流水线）或新增专用 gate 内核；`T.Pipelined` 循环里加条件 copy 会被 TileLang 的
  multi-version buffer pass 重写，风险高。
- 逐位：只改 load 顺序，不改 K 块累加顺序（仍是 shard s 内 kb 0..9 顺序，splitk 加法不变）；`EARLY_PARAMETERS` 需在
  `deepseek_v41_pdl_sources.py` 给 `gemm_bf16_partials` 加 `B`，源码检查再断言 weight 读在 wait 前、A/Out 在 wait 后。
- 未做原因/时间盒：显式流水线重写无法离线编译验证，预算优先保证 D1 内核+测试+锁/臂/任务书/检查器完整；窗口前可由后续
  离线轮补上，或窗口里先不测 D2(a)。

### D2(b) mHC 残差首积挪到 PDL wait 之前（`0881`，**部分**：仅 `mhc_post`/`post_streams`）

- 重建树位置：`mhc.py:672 post_streams`（world=1 的 `pdl.chain()` 在 :725，world>1 的在 :774）；`post_streams` 在 chain 之前
  已经加载 `post/comb/residual`（`EARLY_PARAMETERS["mhc_post"]={"comb","post","residual"}` 现有允许项）。`mhc_post` 的输出 `x`
  是前一个内核（全归约/combine）写的，必须在 wait 之后读。
- 改动：在 `pdl.chain()` 之前计算并保存 `base[n*VEC+v] = cm[n] * float32(rv[v])`（4 流 × 8 列 = 32 个 FP32 local）；
  wait 后 `acc = base[...]`，再 `T.fma(pm[n], float32(xv), acc)`、再 `m=1..3` 的 `T.fma(cm[m*MULT+n], rv[m*VEC+v], acc)`，
  最后 `bfloat16`。指令序列与原代码逐项相同（mul → fma(x) → fma(streams 1..3)），只把第一条 mul 挪到 wait 前；没有新增
  wait 前的 global 读（仍是已允许的 post/comb/residual），`x` 仍在 wait 后读。world=1 与 world>1 两处都改。
- 为什么逐位：同一 FP32 乘法结果存到 local（FP32 不截断），后续 FMA 顺序不变；无 NaN/符号零差异。现有
  `tests/kernels/test_deepseek_v41_tilelang_mhc.py::test_post_bits_match_tile_kernels`（world 1/2）与 PDL source 插件覆盖。
- **没挪的同类位置（0799 风险）**：
  - 解码主路径的 `mhc.post_pre` 走 `project_streams(mode="post_pre")`（`mhc.py:89`，`_project_body` :154 的 `pdl.chain()`
    在 :157 是第一条）；其 predecessor 是 attention/MoE 的 all-reduce，而 `post/comb`/`pre_in` 可能由上一子层入口的
    `mhc_finalize_sinkhorn` 在 sinkhorn aux stream 上写出，经 `wait_sinkhorn` 的 event wait 汇入；0799 已证明 programmatic
    edge 只约束 wait 之后，把 `post/comb` 的 load/算术挪到 wait 前会读旧值。要做需先证明/改写 sinkhorn 的流顺序。
  - `post_collapse_streams`（:803，chain 在 :826/:880）与 `post_collapse_norm_streams`（:935，`_post_collapse_norm_row` :957，
    chain 在 :960）同样 chain 在最前；其 `post/comb/mix` 也可由 sinkhorn aux stream 写，未动。
  - 任务书原话「mHC 的 post_streams/collapse_streams 之后单独内核」在本树对应 `mhc_post` 与 `mhc_post_collapse`；
    本补丁只覆盖没有 aux-stream 输入风险的 `post_streams`。
- 验收：逐位（现有 mhc tests + 窗口确定性六行）；单路步长（毫秒级，可能噪声内）。D2(b) 与 D1 同镜像同窗口。

## C. 锁、来源、臂、测试

- 750 补丁顺序应用结果（`git worktree add --detach /tmp/vllm-d1d2-check 27b970e7` 后 `git -c ... am --quiet --committer-date-is-author-date 0880 0881`）：
  `HEAD=f22bb3283acd8c00ac5dc0e2ba7ece7c47ac0bab`，`tree=a3645bac26b9ffc31d7f38a9fff7caaad378a682`；
  应用树与 `/tmp/vllm-copy31` 的 `moe.py`/`mhc.py`/测试逐字节相同；`python3 -m py_compile` 过；`git diff --check 27b970e7 HEAD` 空。
- `patchset_sha256(lock["sources"]["vllm"]) = f5b1565719294b1200ef56a44597a8663c4ccd61e93d1ff8abfb3d95c14a70ba`
  与 `source.json.vllm.patchset_sha256` 相等。
- `scripts/release_tests.py check /tmp/vllm-d1d2-check 19f2c20ed4d6… f22bb3283a`：`235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61}; 0 problems`；
  `config/release-tests.json` gate 清单 175 个文件，`tests/kernels/moe/test_deepseek_v41_tilelang_moe.py` 已在里面。
- 没有跑 `build prepare --lock`（非硬要求；该命令在节点上会按锁校验同一 patch head/tree；本机 748 树手工 `git am` 复现）。

## D. 窗口任务书与离线检查器

`window-brief.md`：只读预检 → 本机包 bundle（停产前）→ hold/在途门/停产 → bundle 中继 → `build prepare --lock` →
`build image --apply` → `build distribute --apply` → 镜像树标签门 → 两臂（同日对照 dev、D1+D2 dev）各两次启动：启动门 +
六次确定性 + `screen-decode-d1-d2-eb1a` 套件 → 确定性硬门（`det_compare` 同臂两次、`det_same` 臂对对照两对接）与筛选门
（`arm_gate.py screen`：c16 步长 ≥ −1% 过、< −2% 不过；grid 步长 ≤ +1% 过、> +2% 不过；prefill 三档 ≥ −2% 过、< −3% 不过）
→ 恢复生产（`PROD_SHA` + `config/cluster.json`）→ 收尾（hold 按 `HOLD_END`）。只筛不升，无 promotion，无 push，无 sudo。

`scripts/brief_check.py`（PATH 最前放拒绝 ssh/scp/sftp/rsync 桩）运行：
`python3 experiments/2026-12-18-decode-d1-d2-prep/scripts/brief_check.py`，159 个 PASS 行、0 FAIL，末行 `all checks passed`，rc=0。输出节选：

```
PASS 5 --apply lines, each one of the five the brief means
PASS brief pins H_BOOT = sha256(scripts/boot-arm.sh)
...
PASS brief pins H_SUITE = sha256(suites/screen-decode-d1-d2-eb1a.json)
PASS stop gate drained: rc=0 (0), marker 'stop rc=0', stopped=True
PASS stop gate busy: rc=2 (2), marker 'ABORT: in_flight=3', stopped=False
PASS stop gate partial: rc=2 (2), marker 'ABORT: in_flight=unknown', stopped=False
PASS stop gate stopped: rc=0 (0), marker 'production already stopped before 2.3', stopped=False
PASS boot gate good: rc=0 (0), ok=True
PASS boot gate reused_false: rc=3 (3), ok=False
PASS boot gate wrong_image: rc=5 (5), ok=False
PASS boot gate missing_dev: rc=6 (6), ok=False
PASS boot gate wrong_threshold: rc=8 (8), ok=False
PASS lock diff vs copy31 lock: ['captured_at', 'generated_from_baseline', 'source_manifest', 'sources.vllm.expected_tree', 'sources.vllm.patch_count', 'sources.vllm.patch_head', 'sources.vllm.patch_series', 'updated_at']
PASS source patchset_sha256 == patchset_sha256(lock)
PASS series expands to 750 patches ending with 0880/0881 (got 750)
PASS 0880 patch adds compact down kernel, selection and tests
PASS 0881 patch moves the mhc_post residual product before the wait
PASS config/release-tests.json gate files: 175 (175 expected, moe test in gate)
PASS render token difference only image/profile tokens: ['spark-ds41f:copy31-image-1', 'spark-ds41f:decode-d1-d2-1']
PASS doctor offline control-dev: rc=0 configuration OK with 15 warnings
PASS doctor offline d1-d2-dev: rc=0 configuration OK
PASS doctor offline d1-d2: rc=0 configuration OK
PASS timetable rows sum to 171 (171 expected)
PASS hard line defaults to 280
refusing stubs: 0 calls
all checks passed
```

（完整输出 159 行：除上面这些外，其余为 36 个 sh 块与全部 heredoc 的 `bash -n`、PY heredoc 编译、stdin `</dev/null`、
24 条确定性命令、8 条 `token_determinism_text.py` 行、4 条套件命令与标签、14 个固定哈希、brief 固定句检查等，全部 PASS。）

## E. 自检命令与输出（本机，无节点操作）

- `python3 -m py_compile experiments/2026-12-18-decode-d1-d2-prep/scripts/{brief_check.py,det_same.py,arm_gate.py}` → rc=0。
- 应用树 `python3 -m py_compile vllm/models/deepseek_v4_1/tilelang/{moe.py,mhc.py} tests/kernels/moe/test_deepseek_v41_tilelang_moe.py tests/kernels/deepseek_v41_pdl_sources.py` → rc=0。
- `python3 -m unittest tests.test_recipe tests.test_kv_capacity tests.test_releases` → `Ran 51 tests in 1.211s` / `OK`。
- `scripts/release_tests.py check /tmp/vllm-d1d2-check 19f2c20ed4d64ae22bd009ceacadd85e2a81e354 f22bb3283acd8c00ac5dc0e2ba7ece7c47ac0bab` → `235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61}; 0 problems`。
- Render（先临时从 `site-on-main` worktree 拷 `config/nodes-switched.local.json`，用完删）：
  `./bin/spark --cluster-config experiments/2026-12-18-decode-d1-d2-prep/tp4-switched-control-dev.json render spark-eb1a` vs
  `./bin/spark --cluster-config experiments/2026-12-18-decode-d1-d2-prep/tp4-switched-d1-d2-dev.json render spark-eb1a`：
  token Counter 只差 `spark-ds41f:decode-d1-d2-1`(1) ↔ `spark-ds41f:copy31-image-1`(1)。
- `./bin/spark --cluster-config experiments/2026-12-18-decode-d1-d2-prep/tp4-switched-d1-d2.json doctor` → `configuration OK`（rc=0）；`-dev` 同样 `configuration OK`；control-dev `configuration OK with 15 warnings`（overlay shape 名既有警告）。
- `git diff --check 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 <commit>`（提交后运行）→ 空，rc=0。
- 清理：`config/nodes-switched.local.json`、`/tmp/vllm-copy31`、`/tmp/vllm-d1d2-check`、`/tmp/brief_check.out` 等临时物用完删除。

## F. 偏离任务书 / 未做 / 可删

- **D1 折叠顺序**：保持 route-slot 升序（不是 expert-ID 升序），理由见 A 节；逐位测试以此为准。
- **D2(a)**：仅设计，未落补丁（`bf16_gemm_partials` 的 `T.Pipelined` 重写无法离线编译验证）。
- **D2(b)**：只改了 `post_streams/mhc_post`；`project_streams`、`post_collapse_streams`、`post_collapse_norm_streams`
  因 sinkhorn aux stream 的 0799 风险保留 wait 在前，未动。
- **D1 融合内核的共享专家重叠**：`shared()` 在融合内核发射前解析，可能把 aux stream 共享专家串行到内核前；风险已写进
  任务书与 README，由窗口 c16 步长判定。
- **`generated_from_baseline`**：copy31 实验锁写 `2026-12-15-spark-ds41f-1214`，与 `config/cluster.json` 的
  `promoted_baseline`（`2026-12-16-spark-ds41f-1214-copy31`）不一致；本候选锁写成后者（否则 `doctor` 报
  `cluster and upstream locks name different baselines`，已实测），并在 checker 里记录该差异。
- **任务书/脚本复用**：`boot-arm.sh`/`boot-gate.sh`/`run-step.sh`/`det_same.py`/`arm_gate.py` 由上一窗口（prefill p1a/p2）
  拷贝并改路径/接收目录；`det_same.py` 的 `det_compare.py` 路径改为 `parents[2]/2026-12-15-ds1214-qualification/...`。
- **未跑本地 `build prepare --lock`**（依赖网络/节点；用同一 apply 命令在 `/tmp` 复现了 head/tree）。
- **协调者可删**：`scripts/brief_check.py`（离线检查器）、`tp4-switched-d1-d2.json`（非 dev，仅备用）、本 README 的
  自检章节；不可删 `vllm/`、`upstreams.lock.json`、`source.json`、臂（dev/control）、`window-brief.md`。

## G. 回滚路径

- 仅本地分支提交，未 push、未改生产/节点/镜像。丢弃：`git branch -D aotsukiqx/decode-d1-d2-prep`（或 `git reset --hard 79bcacbfc`）。
- 窗口若已运行：第 6 节把四节点 checkout 退回 `PROD_SHA`（`79bcacbfc…` 或 1.3b 记录的值），`config/cluster.json`
  `cluster start --replace --apply`，镜像保持 `copy31-image-1`，不删 `.packed`；核对 8/8/0/0、health/models 200、
  `doctor --live` rc 0。新镜像 `spark-ds41f:decode-d1-d2-1` 可留节点，不影响回滚。
- 新补丁只在 `experiments/2026-12-18-decode-d1-d2-prep/`；没有改 `config/`、根 `upstreams.lock.json`、release 或其它实验。

## H. 只有窗口能答（window-only 清单）

- 750 补丁在节点上的 `build prepare --lock` 是否复现 `patch_head f22bb3283a` / `tree a3645bac26`；镜像构建/四节点同 ID/树标签。
- `moe_down_compact_v41` 在 TileLang 0.1.16 下是否 trace/编译正确（TMA/barrier parity/动态共享 slots）、GPU 逐位测试
  （`test_moe_experts_compact_down_matches_old_path` M=8/17/24/31/32，有/无 shared；selection 测试）与 PDL 源码检查是否全过。
- c16 步长实际收益/回归（40 CTA 是否喂饱带宽、共享专家重叠是否受影响）；prefill 三档无回归；单路步长 D2(b) 效果。
- 确定性六行 × 四次启动、`det_compare`/`det_same` 与 12-15 记录对比、`arm_gate.py screen` 的 PASS/STOP/FAIL 及 step rows/yield。
- 恢复后四节点状态、Engram `reused=True` 8 行、health/models、`doctor --live`。

## 窗口结果（2026-12-17/18 夜）

只筛不升：筛选门 PASS，**无收益**（各档都在噪声内），**不采用，无 promotion**；生产已恢复。回执全部在
`receipts/`（`local/` 本机 36 文件 + `head/` 头节点 61 文件，布局与改名见 `receipts/README.md`）。以下数字逐项取自
回执。窗口提交 `9811ab79913329458cd4d68ae4f7eb83ce9317e7`（分支 `aotsukiqx/decode-d1-d2-prep`）；2026-12-17T19:35:30Z
开始（`receipts/local/1-start.txt`），2026-12-17T22:06:24Z 收尾（`receipts/local/7-close.txt`）。

### 构建与启动

| 步 | rc / 起止 (UTC) | 核对 | 回执 |
| --- | --- | --- | --- |
| `build prepare --lock` | rc=0，19:36:44 → 19:44:00 | prepared tree `f22bb3283acd8c00ac5dc0e2ba7ece7c47ac0bab`（tree `a3645bac26b9ffc31d7f38a9fff7caaad378a682`）；tile_kernels `edfa64d018bc`、sparknet `f684d710ef99`、cutlass v4.7.1；`cuda-toolkit debs: reusing 23 verified packages`；`prepare gate ok` | `receipts/local/4-1-prepare*.txt`、`receipts/head/build/rc/prepare.txt`、`receipts/head/build/logs/prepare.log.txt` |
| `build image --apply` | rc=0，19:44:09 → 19:53:41 | 构建 `spark-ds41f:decode-d1-d2-1` `sha256:8def8931b63f0dc368defe271a1cf0b90adcee046dfd76a0612c8981c6adfeee`（554 s，最低 MemAvailable 81.8 GiB）；TileLang 0.1.16+snapshot.571c406f6a04…、SparkNet proxy ABI 10、TileLang/SparkNet import smoke、`B12X is not installed; the 70 DS4.1 modules import without it`；`image gate ok` | `receipts/local/4-2-image*.txt`、`receipts/head/build/rc/image.txt`、`receipts/head/build/logs/image.log.txt` |
| `build distribute --apply` | rc=0，19:53:54 → 19:59:53 | eb1a 已有，其余三节点 loaded；四节点树 `a3645bac26b9ffc31d7f38a9fff7caaad378a682`、同一 image id `sha256:8def8931b63f…`；`image labels gate ok` | `receipts/local/4-3-distribute*.txt`、`receipts/local/4-4-image-labels.txt`、`receipts/head/build/rc/distribute.txt`、`receipts/head/image-labels.txt` |

四次启动（`receipts/head/boot-*.txt`、`receipts/local/5-*-boot.txt`）：control-b1 / control-b2 用
`spark-ds41f:copy31-image-1`（`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`）+
`tp4-switched-control-dev.json`；d1d2-b1 / d1d2-b2 用 `spark-ds41f:decode-d1-d2-1`
（`sha256:8def8931b63f0dc368defe271a1cf0b90adcee046dfd76a0612c8981c6adfeee`）+ `tp4-switched-d1-d2-dev.json`。
四次全部 `boot gate ok`；每个 boot 文件四节点各有 `threshold=16288`、`batched=16384`、`dev_mode_lines=1`、
`switch_lines=7`、`tier8192=1`、`/hub/DeepSeek-V4.1-Flash-1214`；Engram 每次 8 行（4 节点 × layer 1/14）全部
`reused=True`、`written_bytes=0`、`reused=False` 0 行，rank 0/3/1/2 对应 `spark-eb1a`/`spark-141e`/`spark-a89f`/`spark-2fe7`。
四次套件均 `suite rc=0`、`failed: []`、`suite_sha256: 59aade204848`（`receipts/local/5-*-suite.txt`）。

### 门输出（`receipts/local/5-6-gates.txt` 全段）

```text
det-b1 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b1 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
det-b2 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b2 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b2 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b2 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b2 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b2 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
across det-b1 and det-b2: every run equals its counterpart
det-compare rc=0
det-b1 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b1 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
det-b1 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b1 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
same-boot determinism: 6 runs, all equal in 1-8
det-same-b1 rc=0
det-b2 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b2 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b2 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b2 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b2 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b2 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
det-b2 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b2 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b2 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b2 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b2 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b2 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
same-boot determinism: 6 runs, all equal in 1-8
det-same-b2 rc=0
det-b1 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b1 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
record: 6 of 6 lines equal the record in fields 2-8; all repeats agree
det-record rc=0
2 boot pair(s): /home/colin/rt1218d1d2/suites/control-b1 -> /home/colin/rt1218d1d2/suites/d1d2-b1, /home/colin/rt1218d1d2/suites/control-b2 -> /home/colin/rt1218d1d2/suites/d1d2-b2
c16     decode tok/s, paired      suites/control-b1 -> suites/d1d2-b1  +0.06%  ±0.24%
c16     decode tok/s, paired      suites/control-b2 -> suites/d1d2-b2  -0.13%  ±0.26%
c16     decode tok/s, paired      mean of 2  -0.03%  -> pass (pass >= -1.00%, fail < -2.00%, stop between)
grid    decode geometric mean (20) suites/control-b1 -> suites/d1d2-b1  -0.06%  ±0.09%
grid    decode geometric mean (20) suites/control-b2 -> suites/d1d2-b2  -0.24%  ±0.10%
grid    decode geometric mean (20) mean of 2  -0.15%  -> pass (pass <= +1.00% slower, fail > +2.00%, stop between (step_ms))
prefill 32,768 tok/s           suites/control-b1 -> suites/d1d2-b1  +0.33%  ±0.78%
prefill 32,768 tok/s           suites/control-b2 -> suites/d1d2-b2  +0.56%  ±0.79%
prefill 32,768 tok/s           mean of 2  +0.44%  -> pass (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
prefill 131,072 tok/s          suites/control-b1 -> suites/d1d2-b1  +0.51%  ±0.57%
prefill 131,072 tok/s          suites/control-b2 -> suites/d1d2-b2  +0.47%  ±0.60%
prefill 131,072 tok/s          mean of 2  +0.49%  -> pass (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
prefill 262,144 tok/s          suites/control-b1 -> suites/d1d2-b1  +0.46%  ±0.13%
prefill 262,144 tok/s          suites/control-b2 -> suites/d1d2-b2  +0.45%  ±0.27%
prefill 262,144 tok/s          mean of 2  +0.45%  -> pass (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
screen gate: PASS
screen gate rc=0
c16     decode tok/s, paired      record -> boot  -0.01%  ±0.16%
grid    decode geometric mean (20) record -> boot  -0.06%  ±0.09%
prefill 32,768 tok/s           record -> boot  -0.35%  ±0.64%
prefill 131,072 tok/s          record -> boot  +0.07%  ±0.60%
prefill 262,144 tok/s          record -> boot  +0.08%  ±0.41%
record comparison: /home/colin/rt1218d1d2/suites/d1d2-b1 against manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched (no gate)
record rc=0
```

### 结论

- 筛选门 PASS：control vs d1d2 的配对均值都在噪声内，**无收益**——c16 −0.03%（+0.06% / −0.13%，±0.24/0.26%）、
  grid 几何均值 −0.15%（−0.06% / −0.24%，±0.09/0.10%）、prefill 32K/131K/262K +0.44/+0.49/+0.45%（各 boot 配对与均值见上段）。
  与 copy31 suite record 的对比（只报，`record rc=0`）：c16 −0.01%、grid −0.06%、prefill 32K −0.35% / 131K +0.07% /
  262K +0.08%。
- 确定性：4 次启动 × 6 次 = 24 次全部 `identical=True tokens=192`（`receipts/head/det/`）；`det-compare`、
  `det-same-b1`、`det-same-b2`、`det-record` 全部 rc=0（`receipts/local/5-3-control-det-gate.txt`、
  `receipts/local/5-6-gates.txt`）；`record: 6 of 6 lines equal the record in fields 2-8; all repeats agree`。
- 不采用，无 promotion；没有改 `config/`、`manifests/`、`releases/`；没有 release 测试门与质量评测。
- 生产已恢复（`receipts/local/6-restore.txt`、`receipts/local/7-close.txt`）：停服 `stop rc=0`；四节点 checkout
  `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` `dirty=0`；从 `config/cluster.json` 启动 `start rc=0`；四节点镜像
  `spark-ds41f:copy31-image-1` `sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`
  `running=true`、profile `config/cluster.json`、root `/hub/DeepSeek-V4.1-Flash-1214`；`health 200`；
  `doctor-live rc=0`（`configuration OK; live cluster matches with 6 warnings`）；恢复后四节点各 2 行 Engram 均
  `reused=True`、`written_bytes=0`（`reused_true=2 written_zero=2 written_positive=0 reused_false=0`）；hold 已撤
  （`hold.py` pids before 3756764 → alive after 0，`/home/colin/spark-hold.json` removed），`dsv41-watchdog.service`
  仍 `inactive`。候选镜像 `spark-ds41f:decode-d1-d2-1` 留在节点，不影响回滚（见上文 G 节）。

### 偏离表（相对 `window-brief.md`）

| # | 偏离 | 回执 |
| --- | --- | --- |
| 1 | 1.3 的 Engram `.packed` 检查路径 `~/nvmodels/DeepSeek-V4.1-Flash-1214/engram-layer*-tp4-rank*.packed` 不匹配（`wc -l` 得 0）；实际文件在 `~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/`（容器内 `/cache/spark-ds41f/engram-264-v1/`），每节点 2 个、rank 正确（layer 1/14 × rank 0/3/1/2）。 | `receipts/local/1-precheck.txt`（第 12 行 `0`）；`receipts/head/boot-*.txt` |
| 2 | 一次本地 `wait_rc` 等待触到 300 s 工具超时；远端 prepare/image/distribute 为 detached 运行，不受影响，三步各自 rc=0。 | `receipts/head/build/rc/{prepare,image,distribute}.txt`；`receipts/local/4-{1,2,3}-*-wait.txt`（均 rc=0） |
| 3 | 预填的 23 个 cuda debs 被 prepare 复用，没有重新下载。 | `receipts/local/4-1-preseed.txt`（`preseeded 23 debs`）；`receipts/local/4-1-prepare-gate.txt`（`cuda-toolkit debs: reusing 23 verified packages`） |

### What these results cannot show

- 只筛不升：无 promotion、无 release 测试门、无质量评测。
- 只测了 dev 臂（`VLLM_SERVER_DEV_MODE=1`）的 `screen-decode-d1-d2-eb1a` 套件（grid、c16、prefill 三档），不含
  `release-eb1a` 的 model、c8、poisson、stalls 等步骤。
- c16 步长在噪声内，不代表 D1/D2(b) 对所有并发、上下文或非 dev 模式无影响；prefill 的 +0.44/+0.49/+0.45% 同样在噪声内，
  不代表收益。
- `D2(a)` 未落补丁（仅设计，见上文 B 节），窗口没有测它。

### Rollback

无仓库侧回滚：本记录只新增/更新 `experiments/2026-12-18-decode-d1-d2-prep/` 下的文档与回执，不改 `config/`、
`manifests/`、`releases/`、补丁、脚本或臂文件；生产已恢复（`5fce41e4bf66`、`spark-ds41f:copy31-image-1`、hold 已撤）。
