# 预填充第一组离线准备：P1a（grouped MoE GEMM warp specialization 开关）与 P2（空闲预填充块 12,288）

离线准备，未接触任何节点、未跑 docker、未开窗口、未建镜像、未 deploy、未 push。基线 `fork/site/on-main` =
`79bcacbfc6c59f7f27774a30dab8d9dacf708f76`（release 1214-copy31 的 promotion commit），工作位于分支
`aotsukiqx/prefill-p1a-p2-prep`。窗口任务书 `window-brief.md` 只是仓库里的文件；promotion 与否由业主拍板。

## 目录内容

| 文件 | 是什么 |
| --- | --- |
| `vllm/series`, `vllm/0877-grouped-moe-gemm-warp-specialization.patch` | P1a 的 vLLM 系列：`include ../../2026-12-16-copy31-image/vllm/series` + 0877。0877 只改 `vllm/models/deepseek_v4_1/tilelang/moe.py` 的 `grouped_fp8_fp4_gemm` 装饰器：从 `pass_configs` 删掉 `TL_DISABLE_WARP_SPECIALIZED: True`，保留另两项 pass 配置。 |
| `upstreams.lock.json` | 以 release `spark-ds41f-1214-copy31` 的锁为底，只改 `captured_at`/`updated_at`、`source_manifest`、`sources.vllm` 的 `patch_series`/`patch_count`(749)/`patch_head`/`expected_tree`；`generated_from_baseline` 保持 `2026-12-16-spark-ds41f-1214-copy31`（等于 release 的 `promoted_baseline`，否则 `cluster start` 的 doctor 拒绝）。 |
| `source.json` | 候选自己的 source manifest：copy31 的清单加 `0877`，`patch_series`/`patch_count`/`patch_head`/`expected_tree`/`patchset_sha256` 与锁一致。 |
| `tp4-switched-p1a.json`, `tp4-switched-p1a-dev.json` | P1a 候选臂：`config/cluster.json` 的 `tp4-switched-eb1a`，镜像 `spark-ds41f:prefill-p1a-1`，五棵树 `expected_labels`，`upstreams_config` 指本目录锁；`-dev` 加 `VLLM_SERVER_DEV_MODE=1`。 |
| `tp4-switched-control-dev.json` | 同日对照 dev 臂：生产配方 + `VLLM_SERVER_DEV_MODE=1`（engine grid 需要 dev RPC）。 |
| `tp4-switched-p2.json`, `tp4-switched-p2-dev.json` | P2 臂：`config/cluster.json` 的 `tp4-switched-eb1a` + `serve_options: {"--long-prefill-token-threshold": "12288"}`；`-dev` 加 dev 模式；镜像仍是 `spark-ds41f:copy31-image-1`。 |
| `suites/screen-prefill-eb1a.json` | 短筛选套件（同 `release-eb1a` 的 `grid`/`c16`/`prefill` 三步和参数）：engine grid、c16 闭环、prefill 32,768 / 131,072 / 262,144 各 3 次。约 16-18 分钟一次。 |
| `scripts/boot-arm.sh`, `boot-gate.sh`, `run-step.sh`, `det_same.py`, `arm_gate.py`, `brief_check.py` | 启动门（Engram 8/8/0/0、镜像 tag/ID、profile、1214 模型路径、七条 copy31 开关、tier 8192、命令行的 threshold 与 batched 预算）、构建步包装、跨臂确定性比较、筛选门、窗口任务书离线检查器。 |
| `window-brief.md` | 短筛选窗口任务书（只筛不升，无 promotion；约 230 分钟，硬线默认 300 分钟）。 |

## A. P1a：为什么 grouped GEMM 关了 warp specialization

### 查到的事实（引用原文 + 文件:行号 + 日期）

1. **从一落地就关着，仓库里没有记录理由或对比数据**。最早的 vLLM 补丁 `0027-deepseek-v41-tilelang-kernels.patch`
   （commit `f3dac132b`，2026-10-03 18:15 +0200；后来 rebase 成 `2026-10-08-lil-rebase/vllm/0029-...patch`）在
   `grouped_fp8_fp4_gemm` 上直接写着
   `@tilelang.jit(pass_configs={tilelang.PassConfigKey.TL_DISABLE_WARP_SPECIALIZED: True})`（0029 第 4944 行；同文件
   0027 第 4556 行），装饰器旁没有注释。`git log --all -S'TL_DISABLE_WARP_SPECIALIZED'` / `-S'stale scales'` / grep
   全部实验 README 与 commit message，**没有找到**任何针对 grouped expert GEMM 关闭它的基准、失败记录或 issue。
   之后每次触碰该装饰器的补丁（0814，2026-11-16，扩展 `pass_configs` 加 `TL_DISABLE_THREAD_STORAGE_SYNC` 与
   `TL_DISABLE_SAFE_MEMORY_ACCESS`）都原样保留 `TL_DISABLE_WARP_SPECIALIZED: True`，也没有留下重新测过的记录。
2. **仓库里唯一成文的 SM121 warp-specialization 故障是短 tile 的 cp.async scale staging 竞态**，不是 grouped GEMM：
   - `0029` 第 2987-2988 行的注释「On SM121, warp-specialized 32x64 tiles with cp.async scale staging intermittently
     read stale scales.」位于 **`gemm.py` 的 `default_config`**（dense `mxfp8_gemm` 的 tile 选择），不在 `moe.py` 的
     grouped GEMM 上。
   - `experiments/2026-10-05-tilelang-decode-kernels/README.md:22-32`（2026-10-05）：「A race in TileLang's
     warp-specialized pipeline. ... 16-row tiles failed the repeated bit check ... in up to every run of a 16 × 32
     tile, and in 2-7% of runs of 16 × 64 with 128 threads ... The unspecialized pipeline (`TL_DISABLE_WARP_SPECIALIZED`)
     never failed in any configuration and is as fast for decode; prefill keeps warp specialization, which is up to 17%
     faster there (655 against 609 µs for Q-B at 4096 rows). ... **The DS4.1 expert GEMMs already disabled warp
     specialization.**」
   - `docs/babysit.md:55`（计划 issue 表）：「16-row MXFP8 tiles with warp specialization fail the bit check in up to every
     run (300/300 at `block_N=32`, 2 stages, 128 threads), never with it disabled. Scales are staged by `cp.async` from
     only some producer threads, and every producer thread arrives with `cp.async.mbarrier.arrive.noinc` on barriers that
     also carry the TMA transaction count; **failures fall as more producer threads copy scales (none at `block_N=128`)**.
     Not fixed by #3288」。`docs/babysit.md:24` 记录 #3287/#3288 到 2026-10-18 仍 open、并已排除它们是 16-row 竞态的原因。
   - `2026-10-08-lil-rebase/vllm/0043-tilelang-decode-tiles.patch`（2026-10-05）正文：decode 16/32/64 行 tile 用
     unspecialized（`mxfp8_gemm_decode`），prefill（`mxfp8_gemm`）**保留** warp specialization；每块 tile 的 K 累加顺序
     相同，所以位一致。
   - 其他关闭 WS 的 kernel 各有自己的理由，不是同一原因：`0122`（2026-10-11）`fp8w_bf16_gemm` 因为 producer warp 的
     scale store 只经 copy barrier 到达 consumer；`0621`（2026-10-31）`bf16_gemm_partials` 为 PDL 链关闭；`0043` 的
     decode `splitk_reduce` 等是短 kernel。`0034 route_partials`、`0037 project_streams` 只是普通非 TMA GEMM 的设置。
3. **TileLang 版本与上游状态（2026-10-17 检查）**：10 月 3 日的 TileLang 是 `0.1.15`（`b95ee4ff`，
   `experiments/2026-10-03-tilelang-kernels/README.md:97`）；0871（2026-11-27）把 `requirements/cuda.txt` 钉到
   `0.1.16`，release 锁 pin `tile-ai/tilelang` `640fdcae3cd9`。production 的 tilelang series（`candidate-77/tilelang/series`，
   13 个补丁，source.json `patch_count: 13`）带 0006 `async-waits`（上游 PR #3568：去掉把同 stage 所需 async-copy 组留在
   空中的 wait relaxation）、0008 `producer-stores`（PR #3661：发布 producer 同步 store）、0009 `consumer-fences`
   （PR #3537：consumer 释放 stage 前 fence generic-proxy 读）、0013 `rendezvous-multi-warp-tma-producers`（多 warp
   TMA producer 会合）。另有一个平行分支 `ce9ddc3c2`（2026-12-01，`experiments/2026-12-01-canonical-vllm-opt/`）带
   `0013-avoid-ws-cp-async-mbarrier-double-arrive.patch`，记录 0.1.16 上 WS cp.async producer 的 mbarrier double-arrive，
   **该补丁不在 production 的 13 补丁 series 里**。GitHub API 2026-12-17 实查：tile-ai/tilelang #3287 open、#3288 open、
   #3568 open、#3537 open；#3661 已于 2026-11-05 关闭（合并）。
4. **grouped GEMM 现在的形状**（重建自 748 补丁的 `moe.py`，并在 prepare 树上核对）：`grouped_fp8_fp4_gemm` 的 K 流水线
   是**手写循环**（`T.unroll`/`T.serial` + 显式 `T.tma_copy(..., barrier=loaded[s])` + `cp.async` +
   `cp_async_barrier_noinc(loaded[s])` + `barrier_wait`），没有 `T.Pipelined` 循环。TileLang 0.1.16 的
   `ProducerConsumerWarpSpecialized` pass（`src/cuda/transform/producer_consumer_ws.cc`，`tilelang-640fdcae/src/...:1028-1053`）
   寻找带 `num_stages` 注解的 pipeline For 循环；没有该注解就原样返回。因此**删掉 `TL_DISABLE_WARP_SPECIALIZED` 很可能
   不改变生成的代码**（离线静态判断，属推断，窗口实测回答）。

### 结论：值不值得试、风险点

- **值得做一次短筛选，但预期可能是否定结果（no-op）**。理由：该开关自 2026-10-03 从未在 grouped expert GEMM 上测过；
  prefill 64 行 tile 路径（0504 起）是 MoE 的主要代价之一，而 10-05 的 17% prefill 收益是 dense MXFP8 GEMM 的数字，不能
  直接搬到 grouped GEMM；同时由于 kernel 没有 `T.Pipelined`，TileLang 很可能根本不改写它——窗口的 prefill/c16/grid 数据
  与是否变快（以及生成的 kernel 是否改写）直接给出阴性/阳性结论。
- **风险点**：
  1. stale-scale 竞态在 `block_N=128` 的 census 中没出现过（`docs/babysit.md:55`），但 grouped GEMM 有 16/32 行 decode
     tile（0665）与 64 行 prefill tile（0504），block_N 固定 128；短 tile 的 `block_M=16` 仍有 `T.sync_warp()` 分支。
     因此硬门要求 **六次确定性 × 两次启动 × 六个场景（含约 10.4K token 长提示）与同日生产逐字段相同**，并且 0877 不允许
     任何 `identical=False` 或非 192 token。
  2. 若 pass 真改写了手写 TMA+cp.async producer，0.1.16 上存在 canonical 分支记录过的 double-arrive 同步 bug（production
     series 未带该修复）；这一点只能靠窗口的确定性门与套件检验。
  3. 收益上限未知：如果 pass 不改写，预期 prefill/c16/grid 全在噪声内；若改写，按 dense GEMM 的 17%（4096 行 Q-B）只能
     作为量级参考，不是承诺。
- **哪些 kernel 仍开着 warp specialization**：`mxfp8_gemm` 的 prefill tile（`gemm.py`：`mxfp8_gemm = tilelang.jit(_mxfp8_gemm)`，
  而 `mxfp8_gemm_decode`/`mxfp8_gemm_partials` 显式关闭）；`bf16_gemm`、`bf16_gemm_two`（`tests/kernels/deepseek_v41_pdl_sources.py`
  的 `WARP_SPECIALIZED = {"gemm_bf16", "gemm_bf16_two"}`，0621 已删掉 `bf16_gemm_partials`，0614 新增的 `bf16_gemm_decode`
  关闭）。其余本仓库的 TileLang kernel 都显式写了 `TL_DISABLE_WARP_SPECIALIZED: True`。

### P1a 候选臂

- 新补丁 `0877` 追加在 copy31 序列后（不改 0029 正文）：`vllm/0877-grouped-moe-gemm-warp-specialization.patch`
  （sha256 `e73ade60560294ca9c594816b880578717699888db3b5d4ab88fe56547859492`），只删 `grouped_fp8_fp4_gemm` 装饰器里的 `TL_DISABLE_WARP_SPECIALIZED: True` 一行。
- 锁/source/臂字段：`top-level captured_at/updated_at/source_manifest；vllm 的 patch_series/patch_count 749/patch_head b1650520dc204940033040ea28b92192d3003305/expected_tree 657e89c50f61cd478e17fccce4e1b18176943198；generated_from_baseline 保持 `2026-12-16-spark-ds41f-1214-copy31`；source.json 的 patchset_sha256 与新 series 一致`。
- `build prepare --lock --only vllm`（本机，GitHub 可达）：`官方 `build prepare --lock --only vllm` 在本机因 GitHub 拉取慢（约 80 KB/s，超时）被打断；随后在它留下的 base 检出上按 `apply_patch_series` 的同一命令（`git am --quiet --committer-date-is-author-date`、同一 committer）应用 749 补丁：HEAD `b1650520dc204940033040ea28b92192d3003305`（父提交 `27b970e7f23ab3f58664beac5a33866b92ccd416` 与 production 748 补丁头一致），tree `657e89c50f61cd478e17fccce4e1b18176943198`，`git diff --check 27b970e7 HEAD` 空，`moe.py` 与离线重建逐字节相同（`cmp` 通过）。锁/source/臂已按此写入；节点上 `build prepare --lock`的闸门期望 `vllm: prepared b1650520dc20 (tree 657e89c50f61)` 且不改写文件，若不匹配即停。`。
- `config/release-tests.json`：**不动**。0877 不新增测试文件；已有 `tests/kernels/moe/test_deepseek_v41_tilelang_moe.py`
  仍在 gate 里，gate 文件数保持 175。
- Render（token Counter）与离线 doctor：`  * `./bin/spark --cluster-config experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json render spark-eb1a`
    对 `tp4-switched-p1a-dev.json`：token Counter 只差 `spark-ds41f:copy31-image-1`（1）→ `spark-ds41f:prefill-p1a-1`（1）；
    对 `tp4-switched-p2-dev.json`：只差 `16288`（1）→ `12288`（1）；`tp4-switched-p2.json` 自己的 render 稳定。
  * `./bin/spark --cluster-config <arm> doctor`（离线，带 `config/nodes-switched.local.json`）：`tp4-switched-p1a.json` 与
    `tp4-switched-p1a-dev.json` → `configuration OK`（0 warning）；`tp4-switched-p2.json`、`tp4-switched-p2-dev.json`、
    `tp4-switched-control-dev.json` → `configuration OK with 15 warnings`（与 `2026-12-16-copy31-release/tp4-switched-dev.json`
    同样的 overlay shape-name 参考警告：overlay 丢 `shape` 名，doctor 拿纯 `tp4-switched` 配方对照；非本次改动引入）。`。

## B. P2：空闲预填充块 12,288

### 16,288 的来历

- `config/cluster.json`（与 `releases/spark-ds41f-1214-copy31/cluster.json` 相同）：`tp4-switched-eb1a` extends
  `tp4-switched` extends `tp4-ring`；`tp4-ring.sizing.max_num_batched_tokens = 16384`、`max_num_seqs = 32`、
  `drafts = 5`；`tp4-switched-eb1a.sizing` 覆盖 `max_num_seqs = 16`、`max_model_len = 716800`、
  `kv_cache_memory_bytes = 11274289152`。
- `scripts/recipe.py:579`：`"long_prefill_token_threshold": int(sizing["max_num_batched_tokens"]) - rows`，其中
  `rows = sizing["max_num_seqs"] * (1 + recipe["drafts"]) = 16 * 6 = 96`；`16384 - 96 = 16288`。
  `scripts/recipe.py:319-320` 在 `_recompute_draft_derived_args` 里用同一个规则重写 `--long-prefill-token-threshold`。
  `render_docs.py:724` 也读这两个值。
- 0873（`experiments/2026-11-30-sched-yield/vllm/0873-...patch:15-16`）：`SPARK_DS41F_PREFILL_CHUNK_TIER` 的合法档位是
  2,048 的倍数且 ≤ `long_prefill_token_threshold`；站点 `tp4-switched-eb1a.environment` 设的是 `8192`（有解码流时的档）；
  `resolve()` 在该阈值下接受 2,048..14,336 中 2,048 的倍数（**12,288 合法**，16,288 只是阈值不是档位）。
- `--prefill-yield short` + 无解码流时 `_context_aware_chunk_threshold` 返回完整阈值（16,288），即空闲预填充块。

### 候选做法（1–3）与副作用

| 做法 | 怎么改 | 结果与副作用 |
| --- | --- | --- |
| **A（推荐，臂 `tp4-switched-p2.json`）** | `serve_options: {"--long-prefill-token-threshold": "12288"}`（`recipe.overlay` 支持的臂机制，替换 `serve_args` 中该 flag 的一个值） | 空闲/solo 块变成 12,288（分块按绝对 12,288 网格）；`--max-num-batched-tokens` 保持 16,384；CUDA graph capture ladder（16 streams × (1+5)=96 行，`capture_sizes`）不变；KV 池大小不变；`_check_aligned_prefill_chunks` 要求 `threshold + decode_rows ≤ max_num_scheduled_tokens`：`12288+96=12384 ≤ 16384` 通过；`SPARK_DS41F_PREFILL_CHUNK_TIER=8192` 保持且合法（8192 ≤ 12288，`_resolve_decode_paced_chunk_tier` 照旧返回 8192；≥512K 仍是 2,048）；`_estimate_prefill_step_s` 只在 `threshold < 2048` 缩放，无影响；`_prefill_fits_one_chunk` 的「短请求」上限从 16,288 变成 12,288（解码并存时 12,288–16,288 的 delta 不再算短，属调度小副作用）；`kv_capacity.py` 按阈值算的瞬态窗口块从 **3,810 → 2,880**（`threshold` 只进 `prompt_span`：16,288 时 `(127+2×16288+5)/128` → 3,810 块；12,288 时 2,880 块），`contexts` **16.05 → 16.37**，`every_sequence_tokens` 仍 716,800，`vllm_capacity_tokens` 11,494,707（16.04 contexts）、`reported_tokens` 5,316,956 均不变。不用新镜像。doctor 离线 `configuration OK`（15 条 warning，与 copy31-release 的 `tp4-switched-dev.json` 同因：overlay 丢了 shape 名，doctor 拿纯 `tp4-switched` 配方对照）。 |
| B | 同时 `serve_options` 改 `--max-num-batched-tokens: "12384"` 与 `--long-prefill-token-threshold: "12288"`（保持 `budget - rows = threshold` 的配方关系；仓库先例 `experiments/2026-10-26-spark-ds41f-candidate/rc-tp4-12288.json` 同时改两 flag，值为 12288 / 12192） | 同样得到空闲块 12,288，但还改了 step token 预算（`max_num_scheduled_tokens`）、`kv_capacity.py` 的 `shared` 项与 `reported` 启动行（budget 12384 时 `reported_tokens` 5,316,956 → 6,178,264，`vllm_capacity_tokens` 11,494,707 → 11,730,807），并且与 baseline/suite 描述里的 `max_num_batched_tokens: 16384` 不一致；不是最小改动。若 A 被检查出预算耦合问题才考虑。 |
| C | `set.environment.SPARK_DS41F_PREFILL_CHUNK_TIER=12288`（0873 的合法档） | **改的是有解码流时的混合块档**（<512K 从 8,192 → 12,288，换更小 decode 等待 vs 更慢 prefill 的取舍），空闲块仍是 16,288；不是 P2 的目标。仅作为独立杠杆备查。 |
| D | 改 recipe 的 `sizing.max_num_batched_tokens`（15384?）或加新 vLLM 补丁给 solo 块单独的 env | 前者要让 `config/cluster.json` 的 `tp4-switched-eb1a` 或整表改，臂 overlay 没有 `sizing` 键，且 `tests/test_recipe.py` 钉住 `16384/16288`，会动生产配方；后者要新镜像。都不是最小配置改动。 |

**是否需要新镜像**：不需要。P2 只用现有 `spark-ds41f:copy31-image-1` + 现有 `serve_options` 机制；窗口里 P2 臂启动门会核对容器
命令行确实带 `--long-prefill-token-threshold 12288`（`boot-arm.sh`/`boot-gate.sh`）。

## C. 窗口任务书

`window-brief.md`（参照 `2026-12-16-copy31-image/window-brief.md` 与 `spark-ds41f-site-candidate-window`）：
只读预检 → 本机打包 bundle（停产前）→ hold 与在途门/停产 → 四节点 relay → `build prepare --lock` → `build image --apply`
→ `build distribute --apply` → 镜像门（新树标签）→ 三个臂（同日对照、P1a、P2）各两次启动：启动门 + 六次确定性 + `screen-prefill-eb1a`
套件 → 每次启动后 `det_compare.py` / `det_same.py` 硬门与 `arm_gate.py screen` 门 + `arm_gate.py record` 对照生产记录 →
恢复生产 `config/cluster.json`（`cluster start --replace --apply` 经 `boot-arm.sh`）→ 四节点核对（HEAD/镜像 ID/Engram/health/doctor
`--live`）→ 收尾（watchdog、hold、取回证据）。

- **套件**：`experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json`；命令写死为
  `./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json
  --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label <label> --output ~/rt1217pp/suites/<label>`
  （每臂两次启动，共 6 次）。其中 prefill 用 `config/suites/release-eb1a.json` 同款三档 32,768 / 131,072 / 262,144、各 3 次重复。
- **确定性门**：每次启动六条命令（`scripts/sonar_determinism.py` 不带 r6g flags 的两条 ×2，及
  `python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide [--no-logprobs] $URL`
  两条）；同一臂两次启动 `det_compare.py` rc 0；臂对同日对照 `scripts/det_same.py` rc 0（六个 run 四摘要一致；P1a 必须逐位同生产，
  P2 的确定性提示短于 12,288 阈值故也应同生产）；`det_record.py` 对 12-15 的 12 行只是记录项。
- **对照生产的步长/吞吐**：`arm_gate.py screen` 读 Sonar `compare_results`：c16 `decode tok/s, paired`（pass ≥ −1%，stop
  −2%..−1%，fail < −2%）、engine grid `decode geometric mean (20)` 步长（正数是变慢；pass ≤ +1%，stop +1..+2%，fail > +2%）、
  prefill 三档 tok/s（pass ≥ −2%，stop −3..−2%，fail < −3%，正数照报）；`arm_gate.py record` 额外对录制的生产 record
  `manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched` 打印同一组差值（只报）。
- **时间**：预计全程 230 分钟（3h50m），硬线默认 300 分钟；分步表在第 10 节（构建 32 分钟；三个臂各两次启动，每次 30 分钟）。
- **出口判据**：通过 = 全部门过且 `arm_gate.py screen` PASS → 恢复生产并收尾；停 = `arm_gate.py` STOP 或套件 `HALT`/rc≠0 →
  停在那一步 escalation 等裁定；回滚 = 启动/镜像/构建/确定性硬门失败或 FAIL 或超线 → 第 6 节恢复生产并核对。
- **本窗口不做**：promotion 提交、发布测试门（P1a 不加测试文件，`config/release-tests.json` 仍 175）、完整质量评测、push。
- **只有窗口能答**：见 `window-brief.md` 第 11 节（构建/四节点镜像同 ID；P1a 是否真的被 TileLang 改写及实测差；P2 命令行与
  分块效果；套件热/内存；若选中后的发布测试与资格窗口）。

## 交付四附件

1. **改动清单**：分支 `aotsukiqx/prefill-p1a-p2-prep`（基于 `79bcacbfc6c59f7f27774a30dab8d9dacf708f76`，未 push）；首个提交
   `fda1b2486e7a542213e35edbd05dca6a664d6b17` 加入本目录全部 18 个文件（`README.md`、`window-brief.md`、
   `upstreams.lock.json`、`source.json`、`vllm/series`、`vllm/0877-grouped-moe-gemm-warp-specialization.patch`、
   `tp4-switched-control-dev.json`、`tp4-switched-p1a.json`、`tp4-switched-p1a-dev.json`、`tp4-switched-p2.json`、
   `tp4-switched-p2-dev.json`、`suites/screen-prefill-eb1a.json`、`scripts/{boot-arm.sh,boot-gate.sh,run-step.sh,det_same.py,arm_gate.py,brief_check.py}`）；
   紧随的第二个提交补全本 README 的自检证据与检查器修正。未改 `config/`、`scripts/`、release、根 `upstreams.lock.json` 或上游锁。
2. **自检证据**：见下方 D 节（命令 + 输出；`brief_check.py` 207 PASS / 0 FAIL，51 个仓库测试 OK，255 个扩展测试仅 2 个 macOS
   平台预存错误，render/doctor、`git diff --check`、`release_tests.py check`）。
3. **回滚路径**：见下方「回滚路径与交接」（本分支丢弃即可；窗口恢复用 `PROD_SHA=79bcacbfc…` + `config/cluster.json` +
   `cluster start --replace --apply`，镜像保持 `spark-ds41f:copy31-image-1`，不删 `.packed`）。
4. **window-only 清单**：见 `window-brief.md` 第 11 节（四节点 build/image/distribute 与镜像同 ID/树标签；P1a 是否真被改写及
   确定性逐位相同与 prefill/c16/步长差；P2 命令行进容器与分块吞吐差；套件热/内存；选中后的发布测试/质量/资格窗口）。

## D. 自检证据（本机，无节点操作）

- 拒绝 `ssh`/`scp`/`sftp`/`rsync` 桩在 PATH 最前；每条检查命令带桩运行，桩日志 `检查器自带拒绝桩 `prefill-p1a-p2-stubs-*` 的 `refused.log` 为空（0 次调用）；手动自测桩目录 `/tmp/p1a_stub_dir` 只在建立时自测了 ssh/scp/rsync 各一次（返回 97），未用于任何节点操作`。
- 仓库测试：`python3 -m unittest tests.test_recipe tests.test_kv_capacity tests.test_releases` → ``Ran 51 tests in 1.313s` / `OK``。
  `tests.test_doctor tests.test_build tests.test_kernel_backend tests.test_candidate_cli` → ``Ran 255 tests in 12.681s` / `FAILED (errors=2)`：`tests.test_build.BuildResourcePolicyTest.test_actual_build_argv_receipt_and_smoke_bind_effective_cap` 与 `test_cap_preserves_cpu_sizing_and_memory_floor` 在 macOS 上因 `os.sched_getaffinity` 不存在报错（平台预存，与改动无关）；其余 253 通过`（2 个 macOS
  `os.sched_getaffinity` 缺失导致的预存平台错误，与本次改动无关）。
- 渲染与 doctor：`  * `./bin/spark --cluster-config experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json render spark-eb1a`
    对 `tp4-switched-p1a-dev.json`：token Counter 只差 `spark-ds41f:copy31-image-1`（1）→ `spark-ds41f:prefill-p1a-1`（1）；
    对 `tp4-switched-p2-dev.json`：只差 `16288`（1）→ `12288`（1）；`tp4-switched-p2.json` 自己的 render 稳定。
  * `./bin/spark --cluster-config <arm> doctor`（离线，带 `config/nodes-switched.local.json`）：`tp4-switched-p1a.json` 与
    `tp4-switched-p1a-dev.json` → `configuration OK`（0 warning）；`tp4-switched-p2.json`、`tp4-switched-p2-dev.json`、
    `tp4-switched-control-dev.json` → `configuration OK with 15 warnings`（与 `2026-12-16-copy31-release/tp4-switched-dev.json`
    同样的 overlay shape-name 参考警告：overlay 丢 `shape` 名，doctor 拿纯 `tp4-switched` 配方对照；非本次改动引入）。`。
- `python3 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/brief_check.py`：``207 PASS / 0 FAIL`，`all checks passed`，rc=0（含 47 个 sh 块与全部 heredoc `bash -n`、36 条确定性命令逐字核对、6 条套件命令与标签、stop gate 6 例、boot gate 15 例、relay 打包/拒绝 6 例、真实 receipt 上的 arm_gate/det_same、lock/patch/render/doctor/release-tests/timetable 事实、3 个静态变异）`。
- 离线模拟：stop gate（6 例：不可达/缺行/在途 3 不停产；排空 0、三次 busy 后 0 停产；生产已停跳过）、boot gate（15 例：
  control/P1a/P2 好启动通过；reused=False、写字节、模型路径、镜像 tag、两个镜像 ID、dev 缺失、开关 6 行、tier 缺失、P2 阈值
  仍是 16288、batched 被改、容器未运行、start 失败分别 rc 3/3/4/5/5/6/6/6/8/8/7/1）、relay（占位 fork 打包 + scp 一次 +
  错误 SHA/缺 remote/不在基线上/缺脚本拒绝）、`arm_gate.py` 与 `det_same.py` 在真实 12-15/12-16 receipt 上、静态变异（删
  determinism flag、加 sudo、删 suite flag 均失败）。
- `git diff --check`：``git diff --check 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 fda1b2486e` 无输出，rc=0（`git -C .work/.../src/.vllm... diff --check 27b970e7 HEAD` 也空）`。

## 回滚路径与交接

- 本分支改动只在 `experiments/2026-12-17-prefill-p1a-p2-prep/`（未改 `config/`、`scripts/`、release 或上游锁）。回滚本分支：
  `git checkout -- .` 或丢弃提交；生产未动（未 deploy/push）。
- 窗口若已开：第 6 节把四节点 checkout 退回 `PROD_SHA`（`79bcacbfc6c59f7f27774a30dab8d9dacf708f76`）并用
  `config/cluster.json` `cluster start --replace --apply`，镜像仍是 `spark-ds41f:copy31-image-1`（ID `b159c80f…`），权重/Engram
  `.packed` 不删；核对块要求 8/8/0/0、health/models 200、`doctor --live` rc 0。
- 新镜像 `spark-ds41f:prefill-p1a-1` 若已构建：不影响回滚，节点可保留镜像（rollback 只切换 config/容器）。

### 偏离任务书之处 + 复现

- `- 本地 `build prepare --lock --only vllm` 被 280 s 时间盒打断（GitHub 拉取约 80 KB/s，base 检出 225 MB 拉不完）；转而在它留下的 base 检出上按 `apply_patch_series` 的同一条命令（`git -c user.name='Christopher Owen' -c user.email='3221756+christopherowen@users.noreply.github.com' am --quiet --committer-date-is-author-date <749 个补丁>`）应用完整系列，得到 `HEAD b1650520dc204940033040ea28b92192d3003305`（父 `27b970e7f23ab3f58664beac5a33866b92ccd416`）、`tree 657e89c50f61cd478e17fccce4e1b18176943198`，`moe.py` 与离线重建 `cmp` 一致。复现：任何能拉取 `19f2c20ed4d64ae22bd009ceacadd85e2a81e354` 的机器上 `git -C <tree> am ... $(展开 series)`，或节点上 `build prepare --lock`（门期望 `vllm: prepared b1650520dc20 (tree 657e89c50f61)` 且不改写文件）。
- 没有跑 21 分钟的发布测试门：P1a 不新增测试文件，`config/release-tests.json` 未改；离线 `scripts/release_tests.py check` 打印 `235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61}; 0 problems`（与 copy31 一致，gate 清单 175 文件），完整门留到资格窗口。
- 套件自建 `screen-prefill-eb1a.json`（取 `release-eb1a` 的 grid/c16/prefill 三步与参数，去掉 model/c8/poisson/stall，约 16-18 分钟/次）；没有用现成 `screen.json`（prefill 只有 32K/256K 两档，不满足至少三档）。
- 三个臂都用了 dev 模式（同日对照也建了 `tp4-switched-control-dev.json`）：engine grid 步骤需要 dev RPC；确定性在 dev 臂上跑与 copy31 候选窗口一致。
- 跨臂确定性比较新增 `scripts/det_same.py`（`det_compare.py` 以目录名作键，只适合同臂 det-b1/det-b2）。
- P2 只改 `--long-prefill-token-threshold`（方案 A）；同时改 `--max-num-batched-tokens` 的方案 B 和只改 tier 的方案 C 写在 B 节，未做成臂。
- 窗口任务书的 `sudo` 说明保留但命令行 0 条；`hold` 沿用 copy31 的「已有 hold.py 就改写、没有就新建并起心跳」逻辑。`

### 协调者可删的新增内容

- `scripts/brief_check.py`（离线检查器）与 `suites/screen-prefill-eb1a.json`（筛选套件）是窗口便利件；删掉后窗口仍可用
  `release-eb1a`/`screen` 手工筛选，但需自己写门。`tp4-switched-p1a.json`、`tp4-switched-p2.json`（非 dev）只是备用参考，
  窗口只用 `-p1a-dev`、`-p2-dev`、`control-dev`；可删。`source.json`/`upstreams.lock.json`/`vllm/` 是 P1a 架构必需的，不能删。

## 窗口结果

2026-12-17/18 夜跑完预填充第一组筛选窗口（P1a warp specialization、P2 空闲预填充块 12,288、同日对照；三次臂各两次启动，仅筛选，未 promotion）。窗口回执在 `receipts/`（`receipts/local/` 44 个本机文件、`receipts/head/` 87 个头节点文件，共 131 个文件、2.4 MB；头节点的三份构建日志因仓库忽略 `*.log` 改名为 `*.log.txt`，其余原样）。下文未写目录的回执文件名位于 `receipts/local/`，`head/` 指 `receipts/head/`。

### 结论

- **P1a：门 PASS，无收益。** `arm_gate.py screen` 输出 `screen gate: PASS` / `arm-gate rc=0`（`receipts/local/5-6-p1a-gates.txt:53-54`）：c16 均值 +0.06%，grid 步长均值 −0.24%，prefill 32,768 / 131,072 / 262,144 均值 −0.79% / −0.72% / −0.18%，五项全在 pass 带内、没有正收益，与离线预判（TileLang 的 warp-specialization pass 不改写 `grouped_fp8_fp4_gemm` 的手写流水线，no-op）一致；只筛不升，未 promotion。
- **P2：门 STOP，不采用，生产维持 16,288。** `screen gate: STOP: report these lines to the coordinator` / `arm-gate rc=3`（`receipts/local/5-9-p2-gates.txt:53-54`）：prefill 32,768 均值 −2.08% 落在停带（−3% < x < −2%），三档 prefill 均值一致略负（−2.08% / −1.87% / −1.82%）；c16 +0.03%、grid −0.15%。协调员裁定不采用；`config/cluster.json` 的 `--long-prefill-token-threshold` 保持 16,288。
- **确定性：两臂全 rc=0。** control、P1a、P2 三个 gate 文件开头的各 12 行（det-b1 / det-b2 各 6 行）全部 `identical=True tokens=192`；`det_compare` rc=0；P1a、P2 的 `det_same`（control det-b1 对 arm det-b1）rc=0（`same-boot determinism: 6 runs, all equal in 1-8`）；对 12-15 record 6/6（`record: 6 of 6 lines equal the record in fields 2-8; all repeats agree`、`det_record rc=0`）。回执：`receipts/local/5-3-control-det-gate.txt`、`5-6-p1a-gates.txt`、`5-9-p2-gates.txt`。

### 窗口时间与构建步骤

T0 `2026-12-17T14:22:08Z`（`receipts/local/1-start.txt`）；hold 写入 `14:23:12Z`（`2-hold.txt`）；停产 `14:23:16Z`，`stop rc=0`，四节点 `containers=0 apps=0`（`2-stop.txt`）。恢复核对完成 `19:15:56Z`（`6-verify.txt`），在延长后的硬线 `20:52:08Z` 之前（`0-dispatch.txt:2,5`）。

| 步骤 | rc 行（start → end） | 用时 | 关键输出（回执） |
| --- | --- | --- | --- |
| 4.1 `build prepare --lock` | `rc=0 start=2026-12-17T14:23:35Z end=2026-12-17T15:48:03Z`（`4-1-prepare-gate.txt:1`） | 84m28s | `cuda-toolkit debs: 23 downloaded, 0 reused, all verified against the lock`（`:6`）；`prepared tree … head b1650520dc204940033040ea28b92192d3003305 tree 657e89c50f61cd478e17fccce4e1b18176943198`（`:8`）；`prepare gate ok`（`:9`） |
| 4.2 `build image --apply` | `rc=0 start=2026-12-17T15:48:35Z end=2026-12-17T15:58:41Z`（`4-2-image-gate.txt:1`） | 10m06s | `TileLang import smoke passed`、`sparknet proxy ABI 10`、`image gate ok`（`:2-6`）；镜像 `spark-ds41f:prefill-p1a-1` `sha256:3c54ed6114185d13ef1a5be3a969c465065284020066b083b0db8a86ea4bd256`（`head/build/logs/image.log.txt:4909` `built … in 586s; lowest MemAvailable 82.1 GiB`） |
| 4.3 `build distribute --apply` | `rc=0 start=2026-12-17T15:58:52Z end=2026-12-17T16:04:53Z`（`4-3-distribute-gate.txt:1`） | 6m01s | 四节点均有 `spark-ds41f:prefill-p1a-1`：eb1a already present，另三节点 loaded（`:2-5`）；`distribute gate ok`（`:6`） |
| 4.4 镜像标签门 | — | — | `nodes_with_tree=4 tree=657e89c50f61cd478e17fccce4e1b18176943198 image_id=sha256:3c54ed6114185d13ef1a5be3a969c465065284020066b083b0db8a86ea4bd256`（`4-4-image-labels.txt:5`）；`image labels gate ok`（`:6`） |

### 启动门（六次启动）

覆盖：`tp4-switched-control-dev.json`（control-b1/control-b2）、`tp4-switched-p1a-dev.json`（p1a-b1/p1a-b2）、`tp4-switched-p2-dev.json`（p2-b1/p2-b2）。每次：`start rc=0`、`reused_true=8 written_zero=8 written_positive=0 reused_false=0`、`switch_lines=7`、`tier8192=4`、`cmd_1214=4 other_model_lines=0`、`boot gate ok (<name>)`、`boot rc=0`（`receipts/local/5-1…5-8-*-boot.txt` 各自最后三行及 `:72-73`）。

| 启动 | 臂文件 | 镜像（id） | threshold / batched | dev lines | API ready | boot 门（文件:行） |
| --- | --- | --- | --- | --- | --- | --- |
| control-b1 | `tp4-switched-control-dev.json` | `spark-ds41f:copy31-image-1`（`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`） | 16288 / 16384 | 1 | +83.6s | `boot gate ok (control-b1)`（`5-1-control-b1-boot.txt:74`），`boot rc=0`（`:75`） |
| control-b2 | 同上 | 同上（`sha256:b159c80f…bcd1`） | 16288 / 16384 | 1 | +90.5s | `boot gate ok (control-b2)`（`5-2-control-b2-boot.txt:74`），`boot rc=0`（`:75`） |
| p1a-b1 | `tp4-switched-p1a-dev.json` | `spark-ds41f:prefill-p1a-1`（`sha256:3c54ed6114185d13ef1a5be3a969c465065284020066b083b0db8a86ea4bd256`） | 16288 / 16384 | 1 | +119.2s | `boot gate ok (p1a-b1)`（`5-4-p1a-b1-boot.txt:74`），`boot rc=0`（`:75`） |
| p1a-b2 | 同上 | 同上（`sha256:3c54ed61…4bd256`） | 16288 / 16384 | 1 | +85.9s | `boot gate ok (p1a-b2)`（`5-5-p1a-b2-boot.txt:74`），`boot rc=0`（`:75`） |
| p2-b1 | `tp4-switched-p2-dev.json` | `spark-ds41f:copy31-image-1`（`sha256:b159c80f…bcd1`） | 12288 / 16384 | 1 | +87.6s | `boot gate ok (p2-b1)`（`5-7-p2-b1-boot.txt:74`），`boot rc=0`（`:75`） |
| p2-b2 | 同上 | 同上（`sha256:b159c80f…bcd1`） | 12288 / 16384 | 1 | +86.3s | `boot gate ok (p2-b2)`（`5-8-p2-b2-boot.txt:74`），`boot rc=0`（`:75`） |

六次套件运行均 `suite rc=0`，套件 `screen-prefill-eb1a` sha256 `3e241d9e0b09`，`failed: []`（`5-1…5-8-*-suite.txt` 末尾）。六份 `head/suites/*/conditions.json` 均 `halted: null`、`thermal_slowdown_ms: 0.0`、`power_cap_ms: 0.0`、`swap_growth_gib: 0.0`。

### 确定性回执（control；arm 段见下方整段照抄）

`receipts/local/5-3-control-det-gate.txt`：12 行 `identical=True tokens=192`，`across det-b1 and det-b2: every run equals its counterpart`（`:13`），`det-compare rc=0`（`:14`），`record: 6 of 6 lines equal the record in fields 2-8; all repeats agree`（`:21`），`det-record rc=0`（`:22`）。

### P1a 门输出（`receipts/local/5-6-p1a-gates.txt` 整段照抄）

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
det-same rc=0
det-b1 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b1 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
record: 6 of 6 lines equal the record in fields 2-8; all repeats agree
det-record rc=0
2 boot pair(s): /home/colin/rt1217pp/suites/control-b1 -> /home/colin/rt1217pp/suites/p1a-b1, /home/colin/rt1217pp/suites/control-b2 -> /home/colin/rt1217pp/suites/p1a-b2
c16     decode tok/s, paired      suites/control-b1 -> suites/p1a-b1  +0.02%  ±0.37%
c16     decode tok/s, paired      suites/control-b2 -> suites/p1a-b2  +0.11%  ±0.26%
c16     decode tok/s, paired      mean of 2  +0.06%  -> pass (pass >= -1.00%, fail < -2.00%, stop between)
grid    decode geometric mean (20) suites/control-b1 -> suites/p1a-b1  -0.53%  ±0.10%
grid    decode geometric mean (20) suites/control-b2 -> suites/p1a-b2  +0.06%  ±0.09%
grid    decode geometric mean (20) mean of 2  -0.24%  -> pass (pass <= +1.00% slower, fail > +2.00%, stop between (step_ms))
prefill 32,768 tok/s           suites/control-b1 -> suites/p1a-b1  -0.93%  ±2.40%
prefill 32,768 tok/s           suites/control-b2 -> suites/p1a-b2  -0.65%  ±0.98%
prefill 32,768 tok/s           mean of 2  -0.79%  -> pass (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
prefill 131,072 tok/s          suites/control-b1 -> suites/p1a-b1  -1.20%  ±4.44%
prefill 131,072 tok/s          suites/control-b2 -> suites/p1a-b2  -0.24%  ±0.55%
prefill 131,072 tok/s          mean of 2  -0.72%  -> pass (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
prefill 262,144 tok/s          suites/control-b1 -> suites/p1a-b1  -0.12%  ±0.30%
prefill 262,144 tok/s          suites/control-b2 -> suites/p1a-b2  -0.25%  ±0.14%
prefill 262,144 tok/s          mean of 2  -0.18%  -> pass (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
screen gate: PASS
arm-gate rc=0
c16     decode tok/s, paired      record -> boot  +0.10%  ±0.20%
grid    decode geometric mean (20) record -> boot  -0.22%  ±0.09%
prefill 32,768 tok/s           record -> boot  -0.89%  ±2.73%
prefill 131,072 tok/s          record -> boot  -0.90%  ±4.52%
prefill 262,144 tok/s          record -> boot  +0.21%  ±0.37%
record comparison: /home/colin/rt1217pp/suites/p1a-b1 against manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched (no gate)
record-rc=0
```

### P2 门输出（`receipts/local/5-9-p2-gates.txt` 整段照抄）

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
det-same rc=0
det-b1 lp1     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 lp2     identical=True tokens=192 2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858
det-b1 txt1    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 txt2    identical=True tokens=192 a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858
det-b1 r6g_lp  identical=True tokens=192 2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b
det-b1 r6g_txt identical=True tokens=192 a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b
record: 6 of 6 lines equal the record in fields 2-8; all repeats agree
det-record rc=0
2 boot pair(s): /home/colin/rt1217pp/suites/control-b1 -> /home/colin/rt1217pp/suites/p2-b1, /home/colin/rt1217pp/suites/control-b2 -> /home/colin/rt1217pp/suites/p2-b2
c16     decode tok/s, paired      suites/control-b1 -> suites/p2-b1  +0.09%  ±0.27%
c16     decode tok/s, paired      suites/control-b2 -> suites/p2-b2  -0.04%  ±0.31%
c16     decode tok/s, paired      mean of 2  +0.03%  -> pass (pass >= -1.00%, fail < -2.00%, stop between)
grid    decode geometric mean (20) suites/control-b1 -> suites/p2-b1  -0.32%  ±0.10%
grid    decode geometric mean (20) suites/control-b2 -> suites/p2-b2  +0.02%  ±0.10%
grid    decode geometric mean (20) mean of 2  -0.15%  -> pass (pass <= +1.00% slower, fail > +2.00%, stop between (step_ms))
prefill 32,768 tok/s           suites/control-b1 -> suites/p2-b1  -3.10%  ±6.23%
prefill 32,768 tok/s           suites/control-b2 -> suites/p2-b2  -1.07%  ±1.16%
prefill 32,768 tok/s           mean of 2  -2.08%  -> stop (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
prefill 131,072 tok/s          suites/control-b1 -> suites/p2-b1  -2.30%  ±2.39%
prefill 131,072 tok/s          suites/control-b2 -> suites/p2-b2  -1.44%  ±0.53%
prefill 131,072 tok/s          mean of 2  -1.87%  -> pass (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
prefill 262,144 tok/s          suites/control-b1 -> suites/p2-b1  -1.98%  ±0.32%
prefill 262,144 tok/s          suites/control-b2 -> suites/p2-b2  -1.66%  ±0.26%
prefill 262,144 tok/s          mean of 2  -1.82%  -> pass (pass >= -2.00%, fail < -3.00%, stop between; positive reported)
screen gate: STOP: report these lines to the coordinator
arm-gate rc=3
c16     decode tok/s, paired      record -> boot  +0.03%  ±0.19%
grid    decode geometric mean (20) record -> boot  -0.01%  ±0.09%
prefill 32,768 tok/s           record -> boot  -3.05%  ±6.42%
prefill 131,072 tok/s          record -> boot  -2.00%  ±2.50%
prefill 262,144 tok/s          record -> boot  -1.66%  ±0.42%
record comparison: /home/colin/rt1217pp/suites/p2-b1 against manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched (no gate)
record-rc=0
```

### 恢复生产核对

- 停产与退回 `PROD_SHA`：`6-restore.txt:8` `stop rc=0`；四节点 `containers=0 apps=0`（`6-restore.txt:9-12`）；四节点 HEAD `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` `dirty=0`（`:13-16`）；`restore boot rc=127`（`:17`，见偏离表）。
- 修复后启动：`boot gate ok (restored)`、`restore boot rc=0`（`6-restore-boot.txt:87-88`）。四节点运行镜像 `spark-ds41f:copy31-image-1`（`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`），profile `config/cluster.json`，`threshold=16288`、`batched=16384`、`dev_mode_lines=0`、`switch_lines=7`、`tier8192=1`（`6-restore-boot.txt:51-55,86`）。
- 四节点核对：`head/verify-nodes.txt` 与 `6-verify.txt:2-5` 四行均为 `sha=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a dirty=0 running=true image=spark-ds41f:copy31-image-1 id=sha256:b159c80f…bcd1 profile=config/cluster.json paths=1 is1214=1 dev=0`；`head/restore-checkouts.txt` 四行 `5fce… dirty=0`。
- Engram：`PASS reused=True lines = 8`、`PASS reused=True with written_bytes=0 = 8`、`PASS reused=False lines = 0`（`6-verify.txt:50-52`）；`health = 200`、`models = 200`、models root `/hub/DeepSeek-V4.1-Flash-1214`（`:53-55`）；`doctor --live rc = 0`，`configuration OK; live cluster matches with 6 warnings`（`:56-63`）；`problems=0`、`restore verify ok`（`:65-66`），结束 `2026-12-17T19:15:56Z`（`:64`）。
- hold：`hold.py processes after pkill: 0`、`hold removed after the heartbeat stopped`、`NO REQUEST`（`7-hold.txt`）。

### 偏离任务书（窗口）

| # | 偏离 | 证据 / 原因 |
| --- | --- | --- |
| 1 | 1.3b 生产 HEAD `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` 是 `79bcacbfc6c59f7f27774a30dab8d9dacf708f76` 的祖先（任务书要求生产 HEAD 是 `79bcacbfc` 的后代，ancestry 检查失败）；协调员把 `PROD_SHA` 定为 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` | `1-prod-sha.txt:5` `ABORT: production HEAD 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a does not descend from 79bcacbfc`；`0-dispatch.txt:4` `PROD_SHA=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`。两提交的运行时代价：`git diff --stat 5fce41e4 79bcacbf` 只差 `docs/index.html` 和 single-stream 记录（`manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream/{README.md,c1.json,conditions.json,release-table.txt,suite.json}`）；`config/cluster.json` 的 blob 相同，均为 `615bcc49a237bd4cfdf356699c0fd1b15c6fdfb5` |
| 2 | 4.1 `build prepare --lock` 用时 84m28s，超过任务书 30 分钟等待线；30 分钟线后协调员两度裁定继续等 | `4-1-prepare-wait.txt:1` / `4-1-prepare-gate.txt:1` `rc=0 start=2026-12-17T14:23:35Z end=2026-12-17T15:48:03Z`（84m28s）；`4-1-prepare-gate.txt:6` `cuda-toolkit debs: 23 downloaded, 0 reused, all verified against the lock`（冷下载 23 个 CUDA debs） |
| 3 | 硬线由 300 分钟延长到 390 分钟（协调员裁定） | `0-dispatch.txt:2` `WINDOW_HARD_MIN=390`，`:5` `NOTE: 协调员 23:2xZ 裁定 WINDOW_HARD_MIN 由 300 延到 390（T0=14:22:08Z → 硬线 20:52:08Z）`；实际 `restore verify ok` 在 `19:15:56Z`（`6-verify.txt`） |
| 4 | §6 restore 的 `bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh …` 在 `PROD_SHA` 不存在（该路径属于窗口分支），首跑 `restore boot rc=127`；改从 `WINDOW_SHA` `git show` 取 `boot-arm.sh`/`boot-gate.sh` 到 `~/rt1217pp/scripts/`（sha256 `094b02f94548d73893f608577442611b5aa8e424dbe4293e5d0661613f4b532b` / `128a33370657263136dfd22df9ec4917240e1abdfec5807e166244ef2c172249`），仅把 `boot-arm.sh` 的 `S=` 一行改为 `/home/colin/rt1217pp/scripts`，重跑后 `boot gate ok (restored)`、`restore boot rc=0` | `6-restore.txt:17` `restore boot rc=127`；`6-restore-boot.txt:1-2` sha256、`:4-10` 一行 diff、`:87-88` `boot gate ok (restored)` / `restore boot rc=0`。`git cat-file -e 5fce41e4…:experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh` 失败（rc 128），在 `WINDOW_SHA` `ede9ee3e0ede806457f50c2f57ca1de7705de68a` 存在且 sha256 与上相同 |
| 5 | `~/rt1217pp/prod-sha.txt` 未生成：1.3b 停在 ancestry 检查处（ABORT），未写文件；`PROD_SHA` 来自协调员派工记录 `0-dispatch.txt`，恢复时已核对四节点 HEAD | `1-prod-sha.txt:5` ABORT；`0-dispatch.txt:4` `PROD_SHA=…`；`head/nodes-head.txt` 与 `head/restore-checkouts.txt` 四行均为 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a dirty=0` |

### 回执

- `receipts/local/`：44 个本机回执文件（`0-dispatch.txt` … `7-hold.txt`），含两次启动的 boot/det/suite 输出与三个 gate 文件（`5-3-control-det-gate.txt`、`5-6-p1a-gates.txt`、`5-9-p2-gates.txt`）、构建四步与恢复/核对。
- `receipts/head/`：87 个头节点回执文件：`boot-*.txt`、`build/{rc,logs}/`、`det/{control,p1a,p2}/det-b{1,2}/`（36 个确定性 run 文件）、`suites/{control,p1a,p2}-b{1,2}/`（30 个套件 JSON，含 `conditions.json`）、`image-labels.txt`、`nodes-head.txt`、`restore-{stopped,checkouts,engram}.txt`、`verify-nodes.txt`、`vllm-tree.txt`、`active-arm.txt`。
- 清单与改名（`head/build/logs/*.log` → `*.log.txt`，仓库忽略 `*.log`）、凭据扫描结果见 `receipts/README.md`。未压缩、未空文件、未省略文件。

### What these results cannot show

- 只筛不升：没有 promotion、没有 release 测试门（P1a 未新增测试文件，`config/release-tests.json` 未动）、没有质量评测。
- P2 的 STOP 只说明 12,288 没有收益且略负，不是对更小空闲块或其它配置的最终结论。
- 窗口只测了 dev 臂（`VLLM_SERVER_DEV_MODE=1`）的 `screen-prefill-eb1a` 套件（grid / c16 / prefill 三档；不含 model、c8、poisson、stall，也不含生产非 dev 臂）。

### Rollback

无。本次记录提交只把回执和结果写进 `experiments/2026-12-17-prefill-p1a-p2-prep/`，不改代码、补丁、`config/`、`manifests/` 或 `releases/`；生产已恢复到 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`（镜像 `spark-ds41f:copy31-image-1`，id `sha256:b159c80f…bcd1`，四节点健康，无 hold）。不需要回滚；丢弃本分支/PR 即可撤销记录。
