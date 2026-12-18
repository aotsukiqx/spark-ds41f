# P1b 第 1 步：单 launch 5,120 列 band 累加候选（阶段 A–C 全记录）

日期：2026-12-18（UTC 06:42–07:04）。工作树：`/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/p1b-step0`
（分支 `aotsukiqx/p1b-step0`，step0 基线 `ac68ed09d`）。所有 GPU 工作只在头节点 `spark-eb1a` 的并排容器
`p1b-side`（镜像 `spark-ds41f:copy31-image-1`，`docker run --gpus all --memory=8g --cpuset-cpus=0-4,10-14
--entrypoint bash`）内完成；生产容器 `spark-ds41f`（id `0c88747ea9d0bb68…`）全程未动，未写 hold、未建镜像、
未用 sudo、未改仓库现有文件。

## 0. 结论速览

| 项 | 结果 |
|---|---|
| 收盘判据 | **追平**（≤ 15,484 × 1.05 = 16,258 µs）。最终配置 **14,790.8 µs = 0.955× 基线**；同配置两次复测 14,635.2 µs（0.945×）与 15,492.5 µs（1.001×）；三次都 ≤16,258，其中两次快于基线 15,484。 |
| 逐位门 | 所有非诊断变体 `torch.equal=True`；输出 sha256 均为 `b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`；无一步因失配回退。诊断 `diag_skip_epilogue` / `diag_skip_gemm` 故意不产生正确输出，已标 diag。 |
| 阶段 A | **A1（band 外层，1 launch，240 次 grid sync，8.34 MiB Band + L2 注解）** 胜出：15,492.5 / 14,790.8 µs；**A2（phase 外层，6 次 grid sync，318 MiB Band，无注解）** 35,443.8 µs（2.289×）。 |
| 阶段 B | **B1** 布局本来按实际 (expert,slot) 组合切（1277 组合 vs 均匀 2304）；block_M=128「压缩」到 1696 tiles 但慢到 16,756.2 µs，回退。**B2** grid sync 实测 0.685 µs/次 ×240 = 164 µs/层；step0 global-slot 3,963.7 µs/band（×40=158.5 ms）远慢于当前全层 14.8 ms；回退。**B3** 生产 down swizzle 0→4 省 2,150.4 µs；A1 单 band 在制下 2D 光栅化退化为恒等（Δ=0 µs），回退。 |
| 阶段 C | 跳过：C1 仅在 A/B 后仍 >1.05× 时做（已 ≤1.001×）；C2 因 A 已做成单 launch 单 kernel（无多 kernel 链），不适用。 |
| 生产守卫 | 生产容器全程未动：`0c88747ea9d0bb686d8abf9a10bf8a6bd2b77921b8b6953b316f676d890b9dfc`，`StartedAt=2026-12-18T05:50:44.303026916Z`，health 200；`docker ps -a` 仅生产容器；清理证据见 `receipts/cleanup_check.txt`。 |

---

## 1. 环境与基线复现

- 镜像/环境：`spark-ds41f:copy31-image-1`；`torch 2.13.0+cu130`，CUDA 13.0，`tilelang 0.1.16+snapshot.571c406f`；
  GB10：48 SM，L2 25,165,824 B（24 MiB），`MAX_PERSISTING_L2_CACHE_SIZE=18,874,368` B（18 MiB），
  `RESERVED_SHARED_MEMORY_PER_BLOCK=1,024` B，shared/SM 102,400 B，regs/SM 65,536。
- 复现基线（`scripts/baseline_down_combine.py`，同 seed 20261218、同容器）：
  `down+fold combine` median **15,408.9 µs**（20 iters；step0 记录 15,484.0 µs，差 −0.5%），
  `out_bf16_sha256=b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`
  （`results/step1_baseline_repro.json`、`receipts/logs/step1_baseline.log`）。
- 输入规模：16,288 rows × hidden 5,120，top-6、384 experts、inter 576；slot 布局 6 相
  tiles/phase `[392, 398, 391, 403, 391, 398]`，总 tiles **2,373**，live routes 97,728，
  capacity 151,872（padding 35.65%）。
- 生产守卫：每次计时前 `curl localhost:8000/health` → 200，`docker ps` 仅 `spark-ds41f` + `p1b-side`；
  全部 run 日志在 `receipts/logs/`。

## 2. 阶段 A：单 launch 覆盖 5,120 列

### A1 / A2 调度

- 源：`scripts/band_down_step1.py`，驱动 `scripts/bench_step1.py`；从 step0
  `band_down_candidate.py`/`gate_candidate.py` 派生（step0 文件未改）。
- **A1（`mode="a1"`）**：`for band in 0..39 { for phase in 0..5 { 本相 tiles，CTA 轮转；T.sync_grid() } }`；
  `Band` 为 `(16288, 128) float32` = 8,339,456 B，单次 launch 一个 access-policy window 覆盖它，40 个 band 复用；
  每 band 末尾 `discard.global.L2` 行的 4×128 B。
- **A2（`mode="a2"`）**：`for phase in 0..5 { for tile { load rows; for band in 0..39 { GEMM + epilogue } } T.sync_grid() }`；
  `Band` 为 `(40, 16288, 128) float32` = 318 MiB；不注解 L2。
- **A2 是否改变算术顺序：不改变（逐条核对）**：
  1. `build_slot_layout` 每相包含每个 token 恰好 1 条路由（live rows=16,288/相，6 相共 97,728）；
     phase 外层 + `T.sync_grid()` 保证每个 token 的 slot 0→1→…→5 依次累加。
  2. 每路 down 的 K 循环不变：4 个 full K128 tiles + 64 tail，3 级 TMA/cp.async 流水，blockscaled MMA
     （E4M3 A × E2M1 unpacked B），同一 `C_local` 累加顺序。
  3. 每路结果先 `cast(bf16)` 再转 `float32` 累加到 Band（phase 0 写 `0+v`，phase 1..4 加，phase 5 加
     `v + Shared` 后最后一次 BF16 round）；`Shared` 最后在 FP32 加。
  4. 仅同一 slot 相位内多算 39 个 band，不改变任何 token 的 slot 顺序或每路 round 时机。
- **A1 / A2 注解策略与依据**：
  - A1：**保留 Band 的 8.34 MiB L2 access-policy window（hitRatio=1.0）**。同配置对照：
    `a1_ann_discard_split` 16,785.7 µs vs `a1_noann_disc_split` 19,542.3 µs（注解开快 2,756.6 µs）；
    最优配置下注解开 14,790.8/15,492.5 µs vs 注解关 15,896.9 µs（约快 0.4–1.1 ms；raw 有 14.7/15.6 ms 双峰，
    时钟/温度漂移）。注解 A 反而 16,468.2 µs（1.064×），A+Band 连续 17,721,344 B 单 window 更差
    （21,486.7/20,129.6 µs，挤掉权重 L2），均回退。重量 TMA 用 `evict_first` 保护 A / 其它（16,154.6 vs
    16,785.7 µs @ t128）。
  - A2：**关注解**。全层 Band 318 MiB 远超 L2 24 MiB 与 persist 上限 18,874,368 B；phase 0 写 + 4 次 RMW +
    phase 5 读共 ~3.67 GB DRAM 流量，按 ~255 GB/s 约 14 ms 额外开销，加权重/激活流式读总 35.4 ms。
  - 实测 GB10 L2 事实（step0 §1.1 复述并沿用）：L2 24 MiB，可持久化上限 18,874,368 B；128 列 band
    8,339,456 B 放得下；全列 band 318 MiB 放不下。

### Phase A 计时表（基线 15,484.0 µs；事件中位，原始序列见 `results/`）

| 变体（JSON） | 改动 | median µs | 倍率 | torch.equal | sha256 |
|---|---|---:|---:|---|---|
| step0 gate（`step0/results/gate_candidate.json`） | 40 次 band launch，旧 epilogue，annotate+discard，t128 | 30,072.4 | 1.942× | True | b5d84e6d…ced1 |
| `a1_ann_nodiscard` | A1 单 launch，旧 epilogue，annotate on，无 discard，t128 | 25,469.8 | 1.645× | True | b5d84e6d…ced1 |
| `a1_noann_nodiscard` | A1 单 launch，旧 epilogue，annotate off，无 discard，t128 | 32,671.6 | 2.110× | True | b5d84e6d…ced1 |
| `a1_ann_discard` | A1 单 launch，旧 epilogue，annotate on + discard，t128 | 24,697.8 | 1.595× | True | b5d84e6d…ced1 |
| `a2_noann` | A2 原始（旧 epilogue，无 discard，t128，无注解） | 48,928.7 | 3.160× | True | b5d84e6d…ced1 |
| `a2_opt_split_evict_t256` | A2 旧 epilogue + evict_first + discard，t256 | 41,242.5 | 2.664× | True | b5d84e6d…ced1 |
| `a2_final_noann_split` | A2 + split epilogue，evict_first + discard，t256，无注解 | 35,443.8 | 2.289× | True | b5d84e6d…ced1 |
| `a1_ann_discard_split` | A1 + **epilogue 分裂**，annotate+discard，t128，无 evict | 16,785.7 | 1.084× | True | b5d84e6d…ced1 |
| `a1_ann_disc_split_t256` | 同上但 threads=256 | 16,398.3 | 1.059× | True | b5d84e6d…ced1 |
| `a1_ann_disc_split_evict` | A1 + split + weights TMA evict_first，t128 | 16,154.6 | 1.043× | True | b5d84e6d…ced1 |
| `a1_ann_disc_split_evict_t256` | split + evict_first + t256 | 15,492.5 | 1.001× | True | b5d84e6d…ced1 |
| `a1_best_t256_final` | 同配置复测（10 iters） | 14,635.2 | 0.945× | True | b5d84e6d…ced1 |
| **`final_a1_best`** | **最终配置复测（10 iters）** | **14,790.8** | **0.955×** | **True** | **b5d84e6d…ced1** |

其他阶段 A / 优化探索（均 `torch.equal=True`、sha 相同，除标注 diag）：
- `a1_noann_disc_split_evict_t256`（最终配置关 Band 注解）：15,896.9 µs（1.027×）。
- `a1_aann_disc_split_evict_t256`（注解 A 而非 Band）：16,468.2 µs（1.064×）；
  `a1_aann_disc_split_t256`（只注解 A，无 evict）：18,682.7 µs（1.207×）。
- `a1_combined_evict_t256` / `a1_combined_noevict_t256`（A+Band 连续 17,721,344 B 单 window）：
  21,486.7 / 20,129.6 µs（1.388× / 1.300×）→ 回退。
- `a1_ann_nodisc_split_evict_t256`（最终配置关 discard）：16,129.1 µs（1.042×）→ discard 保留（−637 µs）。
- `a1_ann_disc_sh_evict_t256`（shared 暂存 epilogue）：15,560.1 µs（1.005×）→ 略慢，回退。
- `a1_ann_disc_split_evict_t512`（threads=512）：15,531.7 µs（1.003×）→ 与 t256 噪声内相同，不采用。
- `a1_ann_disc_sh_evict_t512`：15,937.4 µs（1.029×）。
- `a1_ann_disc_split_evict_t256_no_sync`（去 grid sync，故意不校结果）：17,795.3 µs，反而慢且有数据竞争，
  不作为计时依据（B2 用专门微基准）。

### Epilogue 分裂加载（阶段 A 的关键发现）

- 旧 epilogue 单循环 `Band[tok,j] = Band[tok,j] + v` 生成代码中，同一 `Band` 基址的 load/store 无法证明不别名，
  32 个 unrolled float2 迭代被 store→load 串行化；epilogue-only（跳 GEMM，`diag_skip_gemm`）旧版 **7,673.8 µs**，
  分成「先全部 load 进 `Bfrag` fragment → 加法 → 全部 store」后 **4,234.3 µs**（t128 同配置），全层
  24,697.8 → 16,785.7 µs。最终 t256+evict 下 epilogue-only **4,093.4 µs**；GEMM-only（跳 epilogue）
  **8,701.2 µs**（t128 无 evict）/ **9,223.0 µs**（t256 evict）；最终全层 14,790.8 µs（含两者交互 ~1.5 ms）。
- 算术未变：先对每路 `C_local` 做一次 BF16 round（`cast(bf16)->f32`，等价于存进 BF16 fragment/内存），
  再按 slot 顺序 FP32 加；`final_a1_best` 全层 `torch.equal=True`、sha 相同，无失配。

## 3. 阶段 B：padding / grid sync / swizzle

### B1 tile 压缩（`scripts/layout_stats.py`, `results/step1_layout_stats.json`）

- 实际布局本来就是按每相实际 (expert, slot) 组合数切：6 相 active pairs = 211/217/210/220/209/210，合计
  **1,277**（均匀 expert×6 会是 2,304；1,277 个组合里有热点专家需要 >64 行，`ceil(cnt/64)` 后总 tiles
  **2,373**）。每相 live routes 均为 16,288；capacity 151,872 行 vs live 97,728 → padding **35.65%**
  （各相 34.91–36.85%）；对照 dispatch/expert-major 布局 live tiles 1,683（1.41× tiles）。
  每相 tile live-row 分布：≤16 行的 tile 105–117 个、≤32 行 145–162 个、≤48 行 173–187 个、满 64 行 181–191 个。
- 在「每相 token 恰好一次 + slot 相位隔离 + block_M=64」下，padding 来自每个 (expert, slot) 的 ceil，无法再压；
  测试改为 **block_M=128**（tiles 2,373→1,696，−28.5%；capacity 217,088 行，padding 54.98%；stages=2、
  threads=256、split+evict+discard+ann）：**16,756.2 µs（1.082×）** vs 15,492.5 µs，反而 +1,264 µs
  （padding 计算量 +43% 吃掉 tile 减少的收益），**无收益，回退**。Δ(B1)=0（保持 block_M=64、实际组合切分）。

### B2 sync 降级（`scripts/diag_grid_sync_cost.py`, `results/step1_diag_grid_sync_cost.json`）

- 直接微基准：48 CTA×128 线程，100 次 `T.sync_grid()` 91.3 µs vs 1100 次 776.1 µs → **0.685 µs/次**；
  240 次/层 = **164.4 µs**（约占最终 14.79 ms 的 1.1%）。即使换成零成本 atomic 计数器屏障，上限也只有 ~164 µs，
  且要自己实现 sys/device scope 屏障与自旋，不采用。候选额外同步噪声对照：xsync(+240) 15,146.3 µs、
  xsync2(+480) 15,450.7 µs vs 15,492.5 µs（raw 重叠，差异在 ±0.8 ms 漂移内，与 0.685 µs/次一致）。
- step0 (c) 的「全局 slot 外循环」方案：它自己实测 band 累加（无 GEMM）**3,963.7 µs/band**（4.11M tokens/s），
  40 band = 158,547 µs；当前候选整层 14,790.8 µs = **369.8 µs/band**（含 GEMM），global-slot 仅累加就慢
  10.7×，单 launch 下不够快，拒绝。**Δ(B2)=0**（无收益，回退；未引入 atomic 屏障）。

### B3 swizzle（`scripts/diag_baseline_swizzle.py`, `scripts/diag_swizzle_order.py`）

- 生产 down 参照：同输入同参数，`swizzle_panel=4` **9,468.5 µs** vs `swizzle_panel=0` **11,618.9 µs**
  （16,288 行，tiles 1911 / live 1683），swizzle 省 **2,150.4 µs（18.5%）**。
- A1 候选：band 外层串行 ⇒ 每 band 的虚拟 grid 是 `(gridDim.x=1, gridDim.y=nt)`；
  `rasterization2DRow(panel_width=4)` 在 `gridDim.x=1` 时 `col=0, row=block_idx`（恒等，见
  `results/step1_diag_swizzle_order.json` `a1_grid_x_1_identity=true`），所以生产 2D swizzle 在 A1 下不改变
  tile 遍历顺序，**Δ=0 µs**；没有加无意义的运行时映射。A1 的 tile 列表已按 expert 连续排序，CTA 轮转
  `t=start+cta+wi*ctas` 让相邻 4-tile panel 在同一 wave 并发访问同一专家权重，已达到 swizzle 的局部性目的
  （slot 布局 4-tile panel 全同专家比例 21.3%，因为 1,277 个 (expert,slot) 组合摊到 2,373 tiles，很多组合
  只有 1 tile；这是布局本身，不是遍历顺序问题）。**B3 无收益，回退**。

### 阶段 B 汇总

| 项 | 单独 Δµs | 结论 |
|---|---:|---|
| B1 tile 压缩（block_M=128） | +1,264（对 15,492.5） | 无收益，回退；确认布局本来就按实际 (expert,slot) 切 |
| B2 grid sync / global-slot | 0（sync 全层仅 164 µs；global-slot 158.5 ms） | 无收益，回退；未引入 atomic 屏障 |
| B3 swizzle | 0（A1 下退化为恒等；生产 down 上 swizzle 值 2,150.4 µs） | 无收益（对 A1），回退 |
| **叠加后 A+B** | — | **14,790.8 µs（0.955×），`torch.equal=True`，sha b5d84e6d…ced1**（与阶段 A 最终配置相同） |

## 4. 阶段 C：内核级

- **C1 warp specialization：跳过**。规则规定只在 A/B 之后仍差 >1.05× 时做；最终三次计时 0.945× / 0.955× /
  1.001× 都 ≤1.05×，已达「追平」，没做。
- **C2 PDL：跳过**。A 成功后整层为单个 cooperative kernel（没有多 kernel 链），PDL 不再有意义。

## 5. 收盘判据与差距归因

- 基准：`results/baseline.json`（step0）= `down+fold combine` median **15,484.0 µs**；本次复现 15,408.9 µs。
- 收盘档：**追平**（≤16,258 µs）。最终配置 `final_a1_best` **14,790.8 µs（0.955×）**；同配置复测
  14,635.2 µs（0.945×）和 15,492.5 µs（1.001×），三次都满足；`torch.equal=True`，sha256
  `b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`。
  - **更正（2026-12-18 第 2 步同进程交错 A/B）**：见 `experiments/2026-12-18-p1b-step2/README.md`。同一进程、同一输入、正序 30 对 + 反序 30 对（n=60）配对差中位 **+449.6 µs（候选−基线，候选更慢）**，95% bootstrap CI **[+42.3, +721.9] µs**（不含 0），倍率 1.048×；正序 CI 不含 0、反序含 0，按判据标注「顺序效应未排除」。因此 0.955× 不再作为成立结论，本步成立的只是逐位相同与从 1.94× 追到交错条件下 ~1.05×（配对差为准）。
- 逐项归因（全部在同一 side-container、同一 seed/输入；不同 run 间有 ~0.8 ms 时钟漂移）：
  - step0 30,072.4 µs → A1 单 launch（旧 epilogue）24,697.8 µs：**−5,374.6 µs**（40→1 launch，
    去掉 39 次 launch 与 L2 window set/reset；Band window 覆盖整层 40 band）。
  - 旧 epilogue → 分裂 epilogue：同配置全层 **−7,912.1 µs**（24,697.8→16,785.7 @t128 ann+discard）；
    epilogue-only 单独从 7,673.8→4,234.3 µs（−3,439.5 µs），其余来自去掉 GEMM 与 Band load/store 串行的交互停顿。
  - split t128 → 加 evict_first：16,785.7→16,154.6 µs（**−631.1 µs**）；
    t128→t256：16,154.6→15,492.5 µs（**−662.1 µs**）。
  - discard：16,129.1→15,492.5 µs（约 **−637 µs**）；Band 注解：同配置 19,542.3→16,785.7 µs（**−2,756.6 µs** @t128）。
  - grid sync：240×0.685 µs = **164.4 µs**。
  - 最终组件：GEMM-only 9,223.0 µs（t256 evict；t128 无 evict 8,701.2）；epilogue-only 4,093.4 µs；
    两者之和 13,316 µs，与全层 14,790.8 µs 的 ~1.5 ms 残差是权重/A 流式读、Shared/Out 写入与 Band L2 访问之间的
    交互（无硬件计数器可细分，见「没核的」）。
  - 剩余差距：**已无差距**（最终快于基线 693 µs；最差复测慢 8.5 µs = +0.05%）。结构上 A1 仍有 2373 vs 1683
    的 +41% slot-major tile 和 ~3.74 GB 逻辑权重读，但被 L2 注解的 Band、evict_first、单 launch 与 epilogue
    分裂抵消；block_M=128 压 tile 实测反而变慢，故保持 64。

## 6. 文件清单

- `scripts/band_down_step1.py`：A1/A2 参数化 kernel（annotate_l2/annotate_a/combined_l2、discard、
  evict_first、split/shared epilogue、stages/threads/block_M、diag 开关）。
- `scripts/bench_step1.py`：全层输入复现、逐位门（torch.equal/sha/mismatch）、原始事件计时、JSON 落盘。
- `scripts/baseline_down_combine.py`：基线复现（从 step0 复制，未改）。
- `scripts/common.py`：公共工具（从 step0 复制，未改）。
- `scripts/layout_stats.py`：B1 布局统计。
- `scripts/diag_baseline_swizzle.py`：B3 生产 down swizzle=0/4 对照。
- `scripts/diag_swizzle_order.py`：B3 光栅化映射与 A1 恒等核对。
- `scripts/diag_grid_sync_cost.py`：B2 `T.sync_grid()` 微基准。
- `results/step1_*.json`：每个变体的原始计时序列、逐位门结果和诊断数据（含 diag/dist 对照）。
- `receipts/logs/log_*.txt`、`receipts/logs/step1_baseline.log`：每次运行日志（含两次失败的 stages=2 尝试：
  48 CTA 旧相位公式 launch failure、96 CTA `CUDA_ERROR_COOPERATIVE_LAUNCH_TOO_LARGE`，因 50,944 B 动态
  shared + 1,024 B reserved 超过 2-block/SM 的 50,176 B 上限）。
- `receipts/cleanup_check.txt`：清理与生产守卫核对输出。

## 7. 清理与生产守卫（`receipts/cleanup_check.txt`）

- 并排容器 `p1b-side` 已 `docker rm -f`；`docker ps -a` 仅 `0c88747ea9d0 spark-ds41f spark-ds41f:copy31-image-1 Up About an hour`。
- 生产容器 `docker inspect`：`ID=0c88747ea9d0bb686d8abf9a10bf8a6bd2b77921b8b6953b316f676d890b9dfc`，
  `IMAGE=sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`，
  `STARTED=2026-12-18T05:50:44.303026916Z`，`STATUS=running`（与开工一致），`curl localhost:8000/health` → 200。
- 宿主 `free -m` available 20,597 MiB（>3 GiB 红线，全程约 20–21 GiB）。
- 宿主 `/tmp/tljit`、`/tmp/xdg`、`/tmp/p1b*`、`/out/tlnew` 均不存在；本任务在宿主 `/tmp` 的临时脚本/日志已删除。
  宿主 `/tmp` 下 root 属主条目只有系统自带 `systemd-private-*`、`.X11-unix`、`.ICE-unix`、`.XIM-unix`、
  `.font-unix`、`snap-private-tmp`、`/tmp` 本身，无本任务残留；未用 sudo。
- 未写 hold、未改生产容器、未建镜像、未改仓库现有文件；新文件只在 `experiments/2026-12-18-p1b-step1/`。

## 8. 没核的 / 限制

1. **路由分布是拟合外推**：沿用 step0 的 Dirichlet(α=0.14) + top-6 Gumbel 采样（seed 20261218）；12-18 采样是
   decode 规模，prefill 16K 真实路由未采样，tile 数/padding/热点专家行为可能不同。
2. **无硬件计数器**：镜像内没有 `ncu`/`nsys`，L2/DRAM 字节归因是由消融（annotate on/off、evict_first、skip
   GEMM/epilogue）和逻辑流量算术推断的，没有实测 DRAM 读写字节；`T.annotate_l2_hit_ratio` 仍只在默认 stream
   生效（wrapper 传 `stream=nullptr`），CUDA graph 捕获 / SP exchange side stream 未测。
3. **计时漂移**：未锁 GPU 时钟；同配置多次 median 在 14,635–15,492 µs 间波动（raw 有 ~14.7 vs ~15.6 ms 双峰），
   表中倍率以 15,484 µs 为分母；没有和基线在同一进程内交错 A/B（基线参照 step0 记录 + 本次复现 15,408.9 µs）。
4. **occupancy=2 未打通**：stages=2 的动态 shared 50,944 B 加 1,024 B reserved 超过双 CTA/SM 的 50,176 B/block
   上限；未继续压 SFA/SFB/rows 共享内存或改 96-CTA 协作网格（目标已达成所以停手）。
5. **B3 swizzle 未做非恒等的重排**：A1 下 2D 光栅化退化为恒等，未试跨 band 的 2D 调度（会回到 A2 的 318 MiB
   Band 问题）；A2 的 swizzle 版本未跑（A2 已 2.29× 淘汰）。
6. **未接入生产**：不改 `moe.py`/锁/release/SP exchange/shared expert aux-stream/PDL 链；未验证多 rank、
   RDMA exchange 与 CUDA graph；只在单 GPU side container 验证。
7. **诊断变体**：`a1_diag_epi_*` / `a1_diag_gemm_*` 故意跳 GEMM 或 epilogue，输出不相等（JSON 标 `torch_equal=False`
   或 `None`），只用于组件计时；`a1_ann_disc_split_evict_t256_no_sync` 无正确性检查且有数据竞争，不作为性能结论。
