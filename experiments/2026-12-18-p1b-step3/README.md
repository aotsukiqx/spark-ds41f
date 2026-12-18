# P1b 第 3 步：基线双峰来源归因（并排容器，生产未动，未锁时钟）

日期：2026-12-18（UTC 07:22–07:56）。工作树 `p1b-step0`（分支 `aotsukiqx/p1b-step0`），GPU 工作在头节点
`sparkeb1a` 的并排容器 `p1b-side`（`spark-ds41f:copy31-image-1`，`--gpus all --memory=8g
--cpuset-cpus=0-4,10-14 --entrypoint bash`）完成。生产容器 `spark-ds41f` 全程未动（证据见 §6）；
未写 hold、未建镜像、未用 sudo、未锁时钟。

## 0. 一句话总判断

**慢峰不是生产流量，也解释不掉候选更慢**：慢/快是逐次调用级、GPU 侧的模式切换（反聚集、时钟恒定 2210 MHz），
在整机空载时照样出现；候选落慢模式的频率约为基线的 2.2 倍（step2 72% vs 33%，60 对口径 43/60 vs 20/60），
这是第 2 步 +449.6 µs 配对差的主要成分（同模式内核差距仅 ±50 µs 量级，见 §2 分解）；
模式归属机制本身未能归因（缺 `ncu`/`nsys` 与锁时钟，见 §2/§7）。

## 1. 五假设结论表（是 / 不是 / 没量出来）

| 假设 | n | 关键数 | 结论 | 证据文件（results/） |
|---|---|---|---|---|
| H1 生产流量抢占 | 60 对（arm1）+ 400 次单臂 + 240 次时钟臂 | 每次计时调用前后 `/metrics` 差分：`iteration_tokens` 增量=0、`num_requests_running/waiting`=0 的对数 **60/60**（arm1）、单臂 **0/400**、时钟臂 0/240；全程生产 `iteration_tokens_total_count` 恒 4.0；并排容器计时窗口内 GPU util 仅来自本容器 | **不是**（生产空载，无一次抢占） | `step3_arm1_interleave_cov.json`、`step3_arm2_*.json`、`../receipts/head_state.txt` |
| H2 时间成簇 | 基线 200、候选 200（arm2） | Wald–Wolfowitz：基线 z=**+5.30**（137 runs vs 期望 100），候选 z=**+3.55**（106 runs vs 期望 85）；P(慢\|上一慢)=0.24（基线）/0.62（候选）vs 基础慢率 0.45/0.70 → 慢事件**反聚集**（一个慢调用之后更可能快），不是环境漂移连成片 | **不是**（成簇被否定；是逐次切换） | `step3_arm2_baseline.json`、`step3_arm2_candidate.json` |
| H3 先后效应 / L2 窗口残留 | step2 60 对 + arm1 60 对 + 单臂 6 进程 | 先后效应：second−first 中位 **+12.6 µs**（31 正/29 负）→ 无（协调员已确认此更正）。残留检验：反序组基线中位 15,090 vs 正序组 14,812（step2，+278）；arm1 同向（15,335 vs 15,077，+258）；但无顺序的单臂基线 6 个进程中位 **15,044–15,653**（跨进程差 609 µs > 位置差 278 µs），位置/漂移在数上分不开 | **不是**（先后效应不是；窗口残留与进程级漂移混淆，量不出独立残留项） | `step2_interleave.json`（step2 目录）、`step3_arm1_interleave_cov.json`、arm2/arm9/arm10/arm11 各 json |
| H4 候选自身两峰 / 落段 | diag 2×60 对 + segments 60 对 + census | 候选慢模式比例 43/60（step2）、65.5%–100%（arm9–11 单臂）——候选确实两峰且慢峰更多。落段：候选 `skip_gemm` 剩 **4,155 µs**（=band 累加段），`skip_epilogue` 剩 **9,150 µs**（=GEMM 段）；基线分段：down **9,457 µs** + fold **5,800 µs**（fold 恒定 5,783–6,003，从不慢）。→ 候选 GEMM 段 ≈ 基线 down 段（9.15 vs 9.46 ms），band 累加段比 fold 快 1.65 ms，但两段删不掉的共用部分（40 相位调度/索引/grid 同步）比基线零 launch 开销重，净效果单 launch 反而整体慢 ~0.3–0.5 ms。census：基线 **2 kernels/call**（down GEMM + combine，非 40 次 launch），候选 **1 kernel/call** | **是**（候选两峰且慢峰更多；差额主体在候选的相位开销与慢模式命中率，不在单段速度） | `step3_arm1_diag_skip_gemm.json`、`step3_arm1_diag_skip_epilogue.json`、`step3_arm7_segments.json`、`step3_arm8_census.json` |
| H5 内存侧 | 980 个协变量样本（arm1+arm2×2） | PSI `some/full avg10` **全 0.00**（980/980）；`MemAvailable` 15.2–15.9 GiB 区间平稳（开工 20.4 GiB，容器内 cgroup 视角较低但无压力事件）；慢调用前后 MemAvailable 变化 ≤ 几 MB（噪声）；无 swap/OOM 痕迹 | **不是**（无内存压力信号） | `step3_arm1_interleave_cov.json`、`step3_arm2_*.json` |

附加探针（超出任务书五条，为闭合 H2 机制做的排除）：

- **GC 排除**（arm9）：`gc.disable()` 后慢率不变（基线 44.5% off vs 42.5% on；候选 65.5% off vs 70% on）
  → Python GC 停顿不是慢峰来源。`--gc log` 臂因驱动自身的 hook 注销 bug（lambda vs bound method）
  会计数失败（collections=0、收尾 ValueError），该臂 JSON 未产出，属驱动缺陷不是测量缺陷；
  off/on 两臂已覆盖该问题。
- **DVFS 排除**（arm10/arm11）：每次调用后即时采样 SM 时钟，慢/快两模式均恒 **2210 MHz**（arm10 基线
  89 慢 + 31 快全 2210；候选 109 慢 + 11 快全 2210）；温度 53–57 °C，无降频。`clocks.mem` 在 GB10 上
  读回 `[N/A]`（驱动限制），mem-clock DVFS **没量出来**。

## 2. 慢模式的新画像（第 3 步的主要产出）

step2 只知道「双峰 + 时钟温度解释不了」。第 3 步加了三条性质：

1. **逐次切换、反聚集**：z=+3.5~+5.3（越多 runs 越随机），慢调用后下一次反而倾向快
   （P(慢|慢) < 基础慢率）。这不是热/内存/外部负载造成的连片漂移，更像每次 launch 撞上
   GPU 侧某种状态（调度/电源模式）的伯努利事件。
2. **与生产无关**：全程生产空载（H1），慢模式照常出现——第 2 步的交错结果**不受生产负载污染**，
   +449.6 µs 的配对差可以在「整机无其他请求」的条件下复现（本步 arm1 复测 diff 中位 +211 µs，
   区间 [+144, +421]，仍不含 0；绝对值比 step2 小是因为本进程基线慢率更高）。
3. **两侧命中率不同 + 会话间漂移**：同一内核慢率在进程间大幅漂移——基线 45%→42.5%→44.5%→74%→77%，
   候选 70%→65.5%→91%→100%（按运行时刻排序）。候选在 5 个会话里慢率一致地高于同会话基线
   （arm1 43/60 vs 31/60；arm2 70% vs 45%；arm10 91% vs 74%；arm11 100% vs 77%）。
   「模式归属概率」本身是被什么驱动的（驱动调度状态？内核形状与 SM 分配的交互？）**未能归因**。

### step2 配对差的构成分解（用第 3 步的画像拆 step2 原始数据）

step2 60 对按两侧模式拆（以 15,200 µs 为界）：双慢 11（配对差中位 **+42.3 µs**）、慢A+快B 9（**−641.0**）、
快A+慢B 32（**+791.8**）、双快 8（**−55.9**）。
即 +449.6 µs 的中位由「快A+慢B」32/60 的 +792 主导，被「慢A+快B」9/60 的 −641 抵消一部分；
同模式对里双快候选反而快 56 µs、双慢候选慢 42 µs——**模式内的核本身差距很小（±50 µs 量级），
第 2 步的 +449.6 µs 主体是候选更高的慢模式命中率（72% vs 33%），不是模式内的固定开销差。**

## 3. H4 落段细节（µs，中位）

| 段 | 基线 | 候选 | 来源 |
|---|---:|---:|---|
| GEMM 段 | 9,457（down，2 kernel 之一） | 9,150（skip_epilogue 残留） | arm7 / diag |
| 归约/累加段 | 5,800（fold，波动 ≤220，从不慢） | 4,155（skip_gemm 残留） | arm7 / diag |
| 两段删不掉的共用部分 | ≈0（链外无） | ≈2,400（15,700 全核 − 9,150 − 4,155） | 推算 |
| 全路径 | 15,249 | 15,720（arm7 同进程 B−A=+471） | arm7 |

census（torch.profiler，只数 launch，不作为计时证据）：基线 2 kernels/call
（`moe_grouped_fp8_fp4_gemm_kernel` + `moe_combine_kernel`），候选 1 kernel/call（`main_kernel`）。
任务书里「基线是 40 次 launch」不成立——生产 down 本来就是单 launch grouped GEMM；census 在慢时段跑，
设备时间绝对值（9.6+5.8 vs 17.4 ms）含漂移，只取占比与个数。

## 4. 对第 2 步结论的影响

- +449.6 µs（CI [+42.3, +721.9]）**维持**：本步证明它不是生产抢占或环境漂移假象（H1/H2/H5 全否定，
  空载复测仍候选慢），且画像表明主要由候选更高的慢模式命中率贡献。
- **不建议**再跑一轮交错来「坐实」：慢率会话间漂移 45%→100%，新一轮只会重新抽一次命中率；
  arm1（+211，CI [+144, +421]）已经是一次独立复现。
- 若协调员想归因慢模式机制本身：需要 (a) 停产窗口 + 锁时钟（`nvidia-smi -lgc`，需 sudo + 窗口授权）
  排除 GB10 集成 GPU 电源/调度共享；(b) 镜像内加 `ncu`/`nsys`（或宿主侧 profiling）看慢调用的
  SM 占用/occupancy 差异。两者都超出本步授权。

## 5. 逐位门

- 非诊断变体：arm1/2/7/9/10/11 全部 gate `ok=true`，sha256 = `b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`
  （各 json `gates` 字段；arm7 的 gate 记录只在 runner log——驱动没把 gate 写进 json，见 §7-4）。
- 诊断变体（skip_gemm / skip_epilogue）：基线侧 sha 恒等（5/5 点），候选侧按设计
  `torch_equal=false`，未作计时依据（只用于落段归因）。

## 6. 生产未动证据

- 容器 id `0c88747ea9d0bb686d8abf9a10bf8a6bd2b77921b8b6953b316f676d890b9dfc`，
  `StartedAt=2026-12-18T05:50:44.303026916Z`，`status=running`，开工/收尾一致
  （`receipts/head_state.txt`）。
- health：宿主 `localhost:8000/health` 200（开工、监控 208 次、收尾）；桥接路径 200（收尾，
  经生产容器内只读 `docker exec curl` —— 这是本步唯一一次 exec 进生产容器，只读、无状态变更）。
- `vllm:iteration_tokens_total_count` 开工 4.0 → 收尾 4.0（全程无请求服务）。
- 无 hold（`~/spark-hold.json` 不存在，开工/收尾）；无 sudo（`sudo -n` 失败，从未成功）。
- 并排容器已 `docker rm -f`；`/tmp/tljit`、`/tmp/xdg`、`/tmp/p1b*`（宿主）无残留。

## 7. 没核的 / 驱动瑕疵

1. **慢模式机制本身未归因**：无 ncu/nsys、未锁时钟、GB10 读不到 mem-clock/功耗细粒度；
   「逐次反聚集的 GPU 侧模式」只到排除法为止（§2）。
2. `arm9 --gc log` 臂崩溃（hook 注销 bug），无 JSON；off/on 臂已覆盖 GC 假设。
3. arm11 的 `clocks.mem` 采样在容器内正则没匹配上（宿主显示 `[N/A]`），落盘为 None；SM 时钟有效。
4. arm7 的 gate 结果只存在于 `receipts/logs/step3_runner.txt` 的 GATE 行（5 点全过），未进 JSON。
5. arm8 census 的设备时间取自慢时段会话，绝对值不可比，只用作 launch 计数与段占比。
6. 交错臂的协变量采样（每对 3 次 curl）在两臂对称施加，未单独测其开销；arm10 说明它不改变双峰形态。
7. 第二个并排容器会话（arm9–11，id `9092e7fa0002`）第一次投递时丢了 step1 脚本树，重投后成功；
   投递过程产生过一次容器内 `/` 解压错位，已 `mv` 修正，无测量影响。
8. Orca 后台任务名 `git-add` 实际承载的是 arm10 patch 的 commit，仅为任务名，非 git 状态异常。

## 8. 文件清单

- `scripts/`：`covariates.py`（/metrics+PSI+meminfo 采样）、`common3.py`、`interleave_base.py`
  （step2 复制品 + diag 钩子 + 分段 runner）、`arm1_interleave_cov.py`（交错+逐调用协变量，
  兼 diag 模式）、`arm2_single_arm.py`（单臂长跑）、`arm7_segments.py`（基线分段）、
  `arm8_census.py`（profiler 计数）、`arm9_gc.py`（GC 对照）、`arm10_clock.py`（逐调用即时时钟）、
  `analyze_step3.py`（Mac 端汇总，产 `results/analysis_summary.json`）。
- `results/`：arm1/arm2×2/arm7/arm8/arm9×3/arm10×2/arm11×2 JSON + `analysis_summary.json`。
- `receipts/logs/`：`step3_runner.txt`（主 runner 全 log，含 arm7 gate 行）、`step3_runner9/10/11.txt`、
  `host_monitor.txt`（2 s health + 60 s mem/gpu/docker stats 快照）。
- `receipts/head_state.txt`：收尾生产状态快照。
- 沿用（未改动）：step1 `common.py`/`band_down_step1.py`、step2 `interleave_ab.py`（原文件未动，
  复制为本步 `interleave_base.py` 加 diag 钩子）。
