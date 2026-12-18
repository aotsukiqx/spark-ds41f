# P1b 第 1 步：单 launch 5,120 列 band 累加候选（阶段 A）

日期：2026-12-18（UTC 06:42–07:04）。工作树：`/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/p1b-step0`
（分支 `aotsukiqx/p1b-step0`，step0 基线 `ac68ed09d`）。所有 GPU 工作只在头节点 `spark-eb1a` 的并排容器
`p1b-side`（镜像 `spark-ds41f:copy31-image-1`，`docker run --gpus all --memory=8g --cpuset-cpus=0-4,10-14
--entrypoint bash`）内完成；生产容器 `spark-ds41f`（id `0c88747ea9d0bb68…`）全程未动，未写 hold、未建镜像、
未用 sudo、未改仓库现有文件。

## 0. 阶段 A 结论

| 项 | 结果 |
|---|---|
| 单 launch 覆盖 5,120 列 | **A1（band 外层）**：1 次 launch，40 band × 6 slot phase；**A2（band 内层）**：1 次 launch，6 次整层 grid sync，318 MiB Band。取 A1。 |
| A1 注解策略 | **保留 Band 的 8.34 MiB L2 access-policy window（hitRatio=1.0）**。同配置对照：注解开 16,785.7 µs（t128/无 evict）对注解关 19,542.3 µs（−2,756.6 µs）；最优配置下注解开 14,790.8/15,492.5 对注解关 15,896.9 µs。 |
| A2 注解策略 | **关注解**（全层 Band 318 MiB > L2 24 MiB / persist 上限 18,874,368 B）；A2 用完整 40×16,288×128 FP32 Band，靠 slot 相位外循环 + 6 次 `T.sync_grid()`。 |
| 逐位门 | 所有非诊断变体 `torch.equal=True`，输出 sha256 均为 `b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`；未触发过回退。 |
| 阶段 A 最快 | **14,790.8 µs = 0.955× 基线 15,484 µs**（`final_a1_best.json`，10 iters median；raw 14,737–15,682）；同配置前一次 14,635.2 µs（0.945×），再前一次 15,492.5 µs（1.001×）。 |
| 比 step0 候选 | step0 40 次 launch 30,072.4 µs → A1 单 launch（旧 epilogue）24,697.8 µs（−5,374.6 µs）；再改 epilogue 分裂加载/加法/写回后 16,785.7 µs（−7,912.1 µs）。 |

---

## 1. 环境与基线复现

- 镜像/环境：`spark-ds41f:copy31-image-1`；`torch 2.13.0+cu130`，CUDA 13.0，`tilelang 0.1.16+snapshot.571c406f`；
  GB10：48 SM，L2 25,165,824 B（24 MiB），`MAX_PERSISTING_L2_CACHE_SIZE=18,874,368` B（18 MiB），
  `RESERVED_SHARED_MEMORY_PER_BLOCK=1,024` B，shared/SM 102,400 B，regs/SM 65,536。
- 复现基线（`scripts/baseline_down_combine.py`，同 seed 20261218、同容器）：
  `down+fold combine` median **15,408.9 µs**（20 iters，step0 记录 15,484.0 µs，差 −0.5%），
  `out_bf16_sha256=b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`
  （`results/step1_baseline_repro.json`、`receipts/logs/step1_baseline.log`）。
- 输入规模：16,288 rows × hidden 5,120，top-6、384 experts、inter 576；slot 布局 6 相
  tiles/phase `[392, 398, 391, 403, 391, 398]`，总 tiles **2,373**，live routes 97,728，
  capacity 151,872（padding 35.65%）。
- 生产守卫：每次计时前 `curl localhost:8000/health` → 200，`docker ps` 仅 `spark-ds41f` + `p1b-side`；
  全部 run 日志在 `receipts/logs/`。

## 2. 阶段 A：实现与算术核对

### A1 / A2 调度

- 源：`scripts/band_down_step1.py`，驱动 `scripts/bench_step1.py`；两者从 step0
  `band_down_candidate.py`/`gate_candidate.py` 派生，step0 文件未改。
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
- **A1 与 A2 的 Band / L2 差异**：A1 的 8.34 MiB Band 在 8 MiB persist window（驱动取整 9 MiB）内，
  40 band 复用同一块；A2 的 318 MiB Band 放不下 L2，phase 0 写 + 4 次 RMW + phase 5 读共 ~3.67 GB
  DRAM 流量，按 ~255 GB/s 即 ~14 ms 额外开销，另 40×每 work item 的权重/激活流式读导致总 35.4 ms。

### Phase A 计时表（基线：15,484.0 µs；单 GPU 事件中位，原始序列见 results/）

| 变体（JSON） | 改动 | median µs | 倍率 | torch.equal | sha256 |
|---|---|---:|---:|---|---|
| step0 gate（`step0/results/gate_candidate.json`） | 40 次 band launch，旧 epilogue，annotate+discard，t128 | 30,072.4 | 1.942× | True | b5d84e6d…ced1 |
| `a1_ann_nodiscard` | A1 单 launch，旧 epilogue，annotate on，无 discard，t128 | 25,469.8 | 1.645× | True | b5d84e6d…ced1 |
| `a1_noann_nodiscard` | A1 单 launch，旧 epilogue，annotate off，无 discard，t128 | 32,671.6 | 2.110× | True | b5d84e6d…ced1 |
| `a1_ann_discard` | A1 单 launch，旧 epilogue，annotate on + discard，t128 | 24,697.8 | 1.595× | True | b5d84e6d…ced1 |
| `a2_noann` | A2 原始（旧 epilogue，无 discard，t128，无注解） | 48,928.7 | 3.160× | True | b5d84e6d…ced1 |
| `a2_final_noann_split` | A2 优化（split epilogue，evict_first，discard，t256，无注解） | 35,443.8 | 2.289× | True | b5d84e6d…ced1 |
| `a1_ann_discard_split` | A1 + **epilogue 分裂**（见下），annotate+discard，t128，无 evict | 16,785.7 | 1.084× | True | b5d84e6d…ced1 |
| `a1_ann_disc_split_t256` | 同上但 threads=256 | 16,398.3 | 1.059× | True | b5d84e6d…ced1 |
| `a1_ann_disc_split_evict` | A1 + split + **weights TMA evict_first**，t128 | 16,154.6 | 1.043× | True | b5d84e6d…ced1 |
| `a1_ann_disc_split_evict_t256` | split + evict_first + t256 | 15,492.5 | 1.001× | True | b5d84e6d…ced1 |
| `a1_best_t256_final` | 同配置复测（10 iters） | 14,635.2 | 0.945× | True | b5d84e6d…ced1 |
| **`final_a1_best`** | **最终配置复测（10 iters）** | **14,790.8** | **0.955×** | **True** | **b5d84e6d…ced1** |

其他阶段 A 探索（均 `torch.equal=True`、sha 相同）：
- `a1_noann_disc_split_evict_t256`（最终配置关 Band 注解）：15,896.9 µs（1.027×）→ 注解保留。
- `a1_aann_disc_split_evict_t256`（注解 A 而不是 Band）：16,468.2 µs（1.064×）→ 不如注解 Band。
- `a1_aann_disc_split_t256`（只注解 A，无 evict）：18,682.7 µs（1.207×）。
- `a1_combined_evict_t256` / `a1_combined_noevict_t256`（A+Band 连续 buffer 17,721,344 B 单 window）：
  21,486.7 / 20,129.6 µs（1.388× / 1.300×）→ 太大挤掉权重 L2，回退。
- `a1_ann_nodisc_split_evict_t256`（最终配置关 discard）：16,129.1 µs（1.042×）→ discard 保留（−637 µs）。
- `a1_ann_disc_sh_evict_t256`（shared 暂存 epilogue）：15,560.1 µs（1.005×）→ 无收益/略慢，回退。
- `a1_ann_disc_split_evict_t512`（threads=512）：15,531.7 µs（1.003×）→ 与 t256 噪声内相同，不采用。
- `a1_ann_disc_sh_evict_t512`：15,937.4 µs（1.029×）。
- 变体 `a1_ann_disc_split_evict_t256_no_sync`（去 grid sync，故意不校结果）：17,795.3 µs，反而变慢且有数据竞争，
  不作为计时依据（B2 用专门微基准）。

### Epilogue 分裂加载（阶段 A 的关键发现）

- 旧 epilogue 单循环 `Band[tok,j] = Band[tok,j] + v` 生成代码中，同一 `Band` 基址的 load/store 无法证明不别名，
  32 个 unrolled float2 迭代被 store→load 串行化；epilogue-only（跳 GEMM，`diag_skip_gemm`）旧版 **7,673.8 µs**，
  分成「先全部 load 进 `Bfrag` fragment → 加法 → 全部 store」后 **4,234.3 µs**（t128 同配置），全层
  24,697.8 → 16,785.7 µs。最终 t256+evict 下 epilogue-only **4,093.4 µs**；GEMM-only（跳 epilogue）
  **8,701.2 µs**（t128 无 evict）/ **9,223.0 µs**（t256 evict）；最终全层 14,790.8 µs（含两者交互 ~1.5 ms）。
- 算术未变：先对每路 `C_local` 做一次 BF16 round（`cast(bf16)->f32`，等价于存进 BF16 fragment/内存），
  再按 slot 顺序 FP32 加；`final_a1_best` 全层 `torch.equal=True`、sha 相同，无失配。
