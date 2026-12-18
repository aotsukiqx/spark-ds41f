# P1b 第 0 步：GB10 单卡微基准（L2 band / 协作启动 / slot 顺序累加 / discard）与逐位门

日期：2026-12-18（UTC 06:05–06:36）。工作树：`/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/p1b-step0`
（分支 `aotsukiqx/p1b-step0`，基线 `96e3ebef9`）。所有 GPU 工作只在头节点 `spark-eb1a` 的并排容器
`p1b-side`（镜像 `spark-ds41f:copy31-image-1`，`docker run --gpus all --memory=8g --cpuset-cpus=0-4,10-14
--entrypoint bash`）内完成；生产容器 `spark-ds41f` 全程未动，未写 hold、未建镜像、未用 sudo、未改仓库现有文件。
新文件只放在 `experiments/2026-12-18-p1b-step0/`（没有用 `benchmarks/kernels/`）。

## 0. 结论速览

| 项 | 结论 |
|---|---|
| (a) 8 MiB band `T.annotate_l2_hit_ratio({Band:1.0})` | **能**。默认 stream 上窗口按 8,339,456 B / hitRatio=1.0 设置；48 MiB 流式读冲刷下 band 读/写估算带宽 830→493 µs（读写 1.68×）、897→371 µs（只读 2.41×）；`cuCtxResetPersistingL2Cache` rc=0，前后 `cuCtxGetLimit` 均为 PyTorch 的 4,718,592 B，普通内核正常。**注意**：生成 wrapper 调用 set 只传 3 参数（stream=nullptr），非默认 stream 上注解不生效；每次 launch 后自动 reset，持久只存在于单次 launch 内。 |
| (b) 48 CTA × 512 线程 + `T.sync_grid()` | **能**。实际调用 `cuLaunchCooperativeKernel`（TVM 驱动 API）；最小 smem 占用 3 blocks/SM（最大协作 grid 144），74,000 B smem 占用 1 block/SM（最大 48）；48 与 46 CTA 都启动并完成全网格计数一致性，49 CTA×74 KB 返回 `CUDA_ERROR_COOPERATIVE_LAUNCH_TOO_LARGE`。 |
| (c) 128 列 band、本站 slot 顺序跨 CTA 累加 | **票+朴素/按 tile 内 slot 升序都会在大规模死锁**（2 token/2 CTA 循环即死锁；16,288 行/48 CTA/1911 tile 在 tile 外层按 slot 升序仍死锁）；**死锁-free 方案**：每 CTA 把 slot 0..5 放在 tile 队列外层（全局 slot 外循环）+ 每 token ticket，验证通过，3,963.7 µs（4.11M tokens/s）；slot-major 六相 + `T.sync_grid()` 验证通过，911.4 µs（17.87M tokens/s）；无序原子加对照 129.9 µs（125.4M tokens/s，有序 ticket 慢 30.5×，phase grid-sync 慢 7.0×）。 |
| (d) `T.import_source` 的 `discard.global.L2` 与 sys-scope release/acquire | **能**。PTX 导出确认 `discard.global.L2`、`fence.acq_rel.sys`、`st.release.sys.global.u32`、`ld.acquire.sys.global.u32` 均在；discard 不改数据，8 MiB first-pass 读 42.26→64.42 µs（1.52×）；两 CTA handshake 得到 flag=1、data=0x12345678。 |
| 逐位门 | **通过**：候选内核单层（16,288×5,120 BF16）与现有 `down → combine` 基线 `torch.equal=True`（0 mismatch），输出 sha256 同为 `b5d84e6d…ced1`；seed 20261218。候选跑 40 个 128 列 band（单 band 中位 723.7 µs，40 band 合计 30,072 µs），是正确性门原型，不是生产性能优化（基线链路 15,484 µs）。 |
| 基线「现状」 | `down` 9,036.7 µs，fold `combine` 5,800.0 µs，`down+combine` 链路 15,484.0 µs（16,288 行，目标规模放得下，profile 峰值 GPU 分配 8,270 MiB）。 |

---

## 1. 第 0 步：只读调查

### 1.1 头节点现状与可用内存（`receipts/step0_head_survey.txt`）

- 生产容器：`0c88747ea9d0`（完整 ID `0c88747ea9d0bb686d8abf9a10bf8a6bd2b77921b8b6953b316f676d890b9dfc`），
  镜像 `spark-ds41f:copy31-image-1`（`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`），
  `StartedAt=2026-12-18T05:50:44.303026916Z`，`running`，health 200。
- 宿主 `free -m`：总 124,608 MiB，used 103,816 MiB，buff/cache 9,369 MiB，**available 20,791 MiB（≈20.3 GiB）**；
  swap 16,383 MiB（used 287）。
- `nvidia-smi --query-gpu=memory.used,memory.total --format=csv` 在 GB10 返回 `[N/A], [N/A]`；
  `nvidia-smi --query-compute-apps=pid,used_memory` 显示生产 `VLLM::Worker_TP0` pid 559204 用 90,811 MiB；
  GPU 与宿主共享 124.6 GB 统一内存（`torch.cuda.get_device_properties`: 48 SM、L2 25,165,824 B、
  `MAX_PERSISTING_L2_CACHE_SIZE=18,874,368` B、`MAX_ACCESS_POLICY_WINDOW_SIZE=134,217,728` B、
  shared/SM 102,400 B、regs/SM 65,536）。
- 并排容器限额 `--memory=8g`；内存红线为宿主 `MemAvailable < 3 GiB` 不开新作业。本次全程宿主 available 约 20 GiB，
  未触红线；容器 cgroup 不把 GPU 统一内存分配计入（`docker stats` 仅 <1 GiB），但每步只保留单层权重与必要缓冲，
  实际 profile 峰值 8,270 MiB（基线）/ 1,460 MiB（gate 脚本）。**目标规模 16,288 行放得下，不需要缩行。**
- 只读调查期间 `~/spark-hold.json` 与 `~/spark-request.json` 都不存在。

### 1.2 down / combine 调用面（锁定的 vLLM 树 `patch_head=27b970e7`，容器内 sha256 与本地对象库一致）

| 符号 | 位置（`vllm/...`） | 关键事实 |
|---|---|---|
| `MoeExpertsV41Plan` | `models/deepseek_v4_1/tilelang/moe.py:1963` | `decode_block_M=16, block_M=32, prefill_block_M=64`（`:2000`）、`prefill_swizzle_panel=4`（`:2001`）、`block_N=128, num_stages=3`；`tile_height` `:2224`；`workspace_specs` `:2331`（down 输出 `y` 在 `:2347`，`((layout_rows, hidden), bfloat16)`）；`run` `:2351`；`run_routed` `:2400`；`_present` `:2461` |
| `TileLangExperts` | `model_executor/layers/fused_moe/tilelang.py:220-231` | 构造 `MoeExpertsV41Plan(..., out_dtype=self.output_dtype, idx_dtypes=...)`；`apply` `:402-468`，`fold_shared/combine_addend/defer_combine` 在 `:437-468`；`output_dtype` `:195` |
| `moe_output_dtype()` | `models/deepseek_v4_1/kernels.py:36-40` | 生产返回 `torch.float32`（combine 输出 FP32 部分和，fold 时加 shared 后一次 round 到 BF16） |
| `MoeDispatchV41Plan` | `moe.py:575` | `layout_tiles` `:566`；`workspace_specs` `:688`；`dispatch` `:707`；`combine` `:750`；`bind` `:678` 绑定 `fused/count/layout/scatter` 与 `combine_kernels/fold_kernels` |
| `moe_dispatch_v41` | `moe.py:204-470` | 输入 `TopkIdx [rows, topk] int64`、`TopkWeights [rows, topk] float32`；输出 `Order[layout_rows] int32`、`LayoutWeights[layout_rows] f32`、`RoutePos[rows, topk] int32`、`TileExpert[tiles] int32`、`ExpertCount/Offset/Psum[E]`、`NumTiles[1]`；`rows*topk>512` 时走 `count/layout/scatter` |
| `grouped_fp8_fp4_gemm`（down） | `moe.py:863` | 默认 `block_M=32, block_N=128, num_stages=3, threads=128, out_dtype=bf16`（`:869-873`）；kernel `T.Kernel(T.ceildiv(N, block_N), tiles, threads=threads)` 在 `:1224`；仅写 live 行 epilogue `:1421-1423`；生产 prefill down 实际参数由 `kernels()` 生成：`(384, 5120, 576, 6, False, 64)` + `num_stages=3, block_N=128, coded_scales=True, narrow_codes=True, swizzle_panel=4, trigger_after_loop=True`（`:2188-2207`） |
| `moe_combine_v41` | `moe.py:497` | doc “FP32 in slot order” `:506-509`；`T.Kernel(hidden//block_D, rows, threads=128)` `:525`；`for k in T.unroll(topk)` 按 `RoutePos[row,k]` 槽序 `:531-554`；shared 最后在 FP32 加并一次 round `:555-561`；`block_D=1024, threads=128` |
| SP 侧 combine 调用 | `models/deepseek_v4_1/sp_prefill.py:558,632,785,818` | `project_reduce_scatter` `:558`、`_project_exchange` `:632`（combine 被 `_project_exchange` 按 4,096 token 切片直接写 `send`/`parts`，交换在 side stream 上藏在 combine 下）、`MOE_SLICE_TOKENS=4096`/`moe_slices` `:785`、`project_reduce_scatter_current` `:818` |

### 1.3 微基准复刻的最小调用序列

所有参数/形状来自 `baseline_down_combine.py` 实际运行日志（`receipts/logs/baseline.log`、`results/baseline.json`）。

| 步骤 | 函数与参数 | 张量形状 / dtype | 来源 |
|---|---|---|---|
| 1. dispatch | `MoeDispatchV41Plan(384, 6, block_M=64, hidden=5120, idx_dtype=int64, out_dtype=float32)`，`dispatch(topk_idx, topk_weights, workspace)` | `topk_idx [16288,6] int64`；`topk_weights [16288,6] float32`；输出 `order [122304] i32`, `layout_weights [122304] f32`, `route_pos [16288,6] i32`, `tile_expert [1911] i32`，`expert_count/offset/psum [384] i32`, `num_tiles [1] i32`，`chunk_count [191,384] i32`, `rank [97728] i32`；`tiles=1911`, `layout_rows=122304`，live tiles=1683 | `moe.py:566,575,688,707`；log |
| 2. down | `grouped_fp8_fp4_gemm(384, 5120, 576, 6, False, 64, num_stages=3, block_N=128, coded_scales=True, narrow_codes=True, swizzle_panel=4, trigger_after_loop=True)`；kernel 变体 `tail and coded_scales and narrow_codes` | `A [122304,576] float8_e4m3fn`；`SFA [122304,5] uint32`；`B` tile-major `(61440,128,64) int8`（kernel 视图 `float4_e2m1fn (61440,128,128)`）；`BT (15360,128,32) uint8`；`SFB codes (77000,64) uint16`、`SFB8 (77000,128) uint8`、`Narrow (384,) uint16`、`SFBase (384,5120) uint8`；`Order [122304] i32`、`TileExpert [1911] i32`；输出 `y [122304,5120] bf16` | `moe.py:863-873,1224,1421,1506-1524,2188-2207`；kernel 签名见 `moe.py:1506-1524` |
| 3. combine（fold） | `moe_combine_v41(hidden=5120, topk=6, shared=True, weighted=False, block_D=1024, threads=128, out_dtype=T.bfloat16)`（`plan.fold_kernels[False]`, 因 plan `out_dtype=float32` 而输出 BF16 走 fold） | `Y=y [122304,5120] bf16`；`RoutePos [16288,6] i32`；`Weights [16288,6] f32`（weighted=False 不用）；`Shared [16288,5120] bf16`；`Out [16288,5120] bf16` | `moe.py:497-563,672-677,750-786` |

### 1.4 输入规模与路由分布

- 规模：**16,288 rows**（目标值），top-6、384 experts、hidden 5120、每 rank `moe_intermediate=576`（2304/4）。
  权重 `w2_packed (384,5120,288) uint8` / `w2_sf (384,5120,18) uint8`；`x (16288,576) bf16` 经 `cast_mxfp8`
  → `A (16288,576) e4m3`、`SFA (16288,5) uint32`（候选直接 token 序；基线 gather 到 layout 行）；`shared (16288,5120) bf16`。
- **路由分布说明（重要）**：12-18 的采样（`experiments/2026-12-17-routing-overlay-prep/receipts/head/route-summary.json`）
  是 decode 规模：`rows p50=15`、`routes p50=78`、`distinct p50=48/384`、expert 行数直方图 pooled
  `h1=61.887% h2=20.299% h3_4=12.098% h5_8=4.440% h9_16=1.089% h17_32=0.180% h33_64=0.0075%`。
  在 16,288 行 × top-6 = 97,728 条路由、384 experts 下平均 254.5 行/expert，**该 decode 规模直方图与
  distinct p50=48 不可能字面成立**（至少 384 experts 中绝大部分会被命中）。本实验用固定的
  `Dirichlet(α=0.14)` 每层 expert popularity 拟合该解码采样（`common.py:52-68`），再按 top-6 Gumbel 无放回采样
  16,288 行（seed 20261218，pop seed 20261219）。同分布解码规模校验（300 次 × 15 行）：distinct p50 **52**
  (mean 52.46, max/expert p50 6)，h1 60.65%、h2 21.77%、h3-4 13.83%、h5+ 3.76%（目标 61.89/20.30/12.10/4.44、
  distinct 48）。放大到 16,288 行后的实际统计：distinct 251、每 expert min/median/mean/max =
  0 / 7 / 254.5 / 5,506，active expert 直方图 h1 6.4%、h2 4.4%、h3-4 7.2%、h5-8 8.4%、h9-16 6.8%、
  h17-32 4.8%、h33+ 62.2%。**这是拟合外推，不是 prefill 实测路由**，见「没核的」。

### 1.5 基线与「现状」µs（`results/baseline.json`）

| 路径 | median µs | mean µs | min / p10 / p90 µs | 备注 |
|---|---:|---:|---:|---|
| `prefill_down`（现有 `grouped_fp8_fp4_gemm`） | **9,036.7** | 9,242.5 | 9,003.7 / 9,014.4 / 9,828.6 | 20 iters，3 warmup，CUDA events |
| fold `combine`（shared + slot 顺序 FP32 → BF16） | **5,800.0** | 5,821.0 | 5,735.1 / 5,750.2 / 5,924.1 | `moe_combine_v41` out_dtype=bf16 shared=True |
| FP32 combine（无 shared，SP 部分和路径参考） | 5,946.1 | 5,976.5 | 5,899.4 / 5,901.8 / 6,086.9 | 非逐位门参照 |
| `down + fold combine` 链路 | **15,484.0** | 15,298.9 | 14,756.9 / 14,756.9 / 15,659.3 | 基线现状 |

- `torch.save` 输出：`/work/out/baseline.pt`（并排容器内，已随容器删除；含 `out_bf16 (16288,5120) bf16`、
  `route_pos`、`layout_weights`、`topk_ids`、`route_weights`、`seed`、`out_sha256`；`receipts/logs/baseline.log`
  记录 `saved /work/out/baseline.pt`）。输出哈希：`out_bf16_sha256 = b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`；
  `y_sha256 = 2a02cab5c96559b11ed749d4be49a562d98cba6c19e104011c785b3de14b4170`；
  `out_fp32_sha256 = 9b9b29b7fce42b1158a3700eacbb50121a8585157209fa655cb9e2d6630ea1a2`。
- 峰值 GPU 分配：8,269.99 MiB；输入/权重/输出都在单个 8 GiB 预算内跑完。

---

## 2. 四个问题各自的最小内核（互相独立；`scripts/probe_[a-d]_*.py`）

### (a) 8 MiB 静态 band + `T.annotate_l2_hit_ratio`（`scripts/probe_a_l2_band.py`，`results/probe_a.json`）

设置：Band = `16,288×128 float32 = 8,339,456 B`；Stream = 48 MiB（大于 24 MiB L2）；grid 48×512 线程；
每个 kernel 内 16 轮 band 读/读+写，每轮后可选读 48 MiB stream（冲刷普通 L2 行）。`band_kernel` 在 `T.Kernel`
内 `T.annotate_l2_hit_ratio({Band: 1.0})`（`probe_a_l2_band.py:42-80`），生成 host source 证实：
set 调用 3 参数（`stream=nullptr`、`num_bytes=8339456`、`hitRatio=1.0`）、reset 调用 0 参数（`host_source` 字段）。

| 变体（默认 stream） | unannotated median µs | annotated median µs | 总时间比 unannot/annot | 扣掉 stream-only 的 band 估算（unannot→annot） |
|---|---:|---:|---:|---|
| band-only 读+写 | 308.67 | 317.38 | 0.973（annot 慢 2.7%） | — |
| band-only 只读 | 151.20 | 197.68 | 0.765（annot 慢 23.5%） | — |
| band+stream 读+写 | 3,989.38 | 3,652.27 | **1.092**（annot 快 9.2%） | 829.78 → 492.67 µs（**1.684×**） |
| band+stream 只读 | 4,056.50 | 3,531.04 | **1.149**（annot 快 14.9%） | 896.90 → 371.44 µs（**2.415×**） |

`stream_only` median 3,159.60 µs（16×48 MiB / 3.16 ms ≈ 255 GB/s）。band-only 的差异含 host 侧
set/reset 调用空隙（事件单次发射、GPU 有空闲；读写/只读分别 +8.7/+46.5 µs 事件时间）。API 调用日志
`receipts/probe_a_api_calls.txt`（由 `interpose_cuda.c` 拦截）显示默认 stream 上：
`cuCtxSetLimit(limit=6, value=8339456)` → `cuStreamSetAttribute stream=(nil) num_bytes=8339456 hitRatio=1.0
hitProp=2(Persisting) missProp=1(Streaming)` → `cuLaunchKernel ... stream=(nil)` → 清 window num_bytes=0 →
`cuCtxResetPersistingL2Cache` → `cuCtxSetLimit(6, 4718592)`（恢复 PyTorch 启动默认的 4.5 MiB limit）。
驱动把 8,339,456 B 请求取整到 9,437,184 B（9 MiB，直接 ctypes 验证 `want 8339456 -> get 9437184`）。

**复位安全**：`cuCtxGetLimit` 在每次 annotated 调用前后均为 4,718,592 B；显式 `cuCtxResetPersistingL2Cache()`
rc=0；同一进程随后跑普通 add-one 内核 `torch.equal(out, a+1)=True`（median 46.0 µs）；reset 后再跑 annotated 与
plain 内核都 finite。**限制**：在 `torch.cuda.Stream()`（非默认 stream，handle 976143456）上，wrapper 仍把 window
设在 `stream=(nil)`，而 kernel 在 `stream=0x1a118fd0` 发射（`probe_a_api_calls.txt` 后半），所以注解不生效：
side stream 上 unannotated 4,068.0 vs annotated 3,988.4 µs（仅 2.0%，与默认 stream 的 9.2% 不同）。并且
TileLang runtime 在每次 launch 后 `cuCtxResetPersistingL2Cache()`，**跨 launch 不能保持驻留**——这正是候选把
六个 slot 相位放在同一次 launch 里的原因。

### (b) 48/46 CTA × 512 线程 + `T.sync_grid()`（`scripts/probe_b_coop_launch.py`，`results/probe_b.json`）

内核 `coop_kernel`（`:28-43`）在 `T.Kernel(ctas, threads=512)` 内 `T.sync_grid()`，原子计数前后写入
`Seen[bx] = old*1000+after`；验证 `Counter==ctas`、`after` 全为 ctas、`old` 是 0..ctas-1 的排列。LD_PRELOAD
拦截驱动 API `cuLaunchCooperativeKernel` 并调用 `cuOccupancyMaxActiveBlocksPerMultiprocessor`（
`scripts/interpose_cuda.c`，日志 `receipts/probe_b_launch_log.txt`）：

| case | grid×block | 动态 smem | `blocks_per_sm` | `max_coop_grid` | 启动/一致性 | median µs |
|---|---|---:|---:|---:|---|---:|
| min_46 | 46×512 | 0 B | 3 | 144 | ok，counter=46，seen_old 0..45 | 73.0 |
| min_48 | 48×512 | 0 B | 3 | 144 | ok，counter=48，seen_old 0..47 | 73.7 |
| smem74k_46 | 46×512 | 74,000 B | 1 | 48 | ok，counter=46，留 2 SM | 73.9 |
| smem74k_48 | 48×512 | 74,000 B | 1 | 48 | ok，counter=48，占满 48 SM | 72.8 |
| smem74k_49 | 49×512 | 74,000 B | 1 | 48 | **拒绝**：`CUDA_ERROR_COOPERATIVE_LAUNCH_TOO_LARGE`（子进程捕获） | — |

- 实际调用路径：TVM CUDA runtime 对 `use_cooperative_groups` 走 `cuLaunchCooperativeKernel`
  （`tilelang/3rdparty/tvm/src/runtime/cuda/cuda_module.cc:341-347`）；TileLang wrapper.py 的另一条后端路径也生成
  `cudaLaunchCooperativeKernel`（`tilelang/jit/adapter/wrapper.py:387-399`）。设备源码含
  `cooperative_groups::this_grid().sync()`（`results/probe_b.json` 的 `kernel_source_has_cooperative_groups=true`），
  `__launch_bounds__(512, 1)`。
- 结论：48 CTA×512 可在 GB10（48 SM）启动；74 KB smem 时 occupancy=1 CTA/SM，所以 48 是协作上限，46 正好留
  2 个 SM 给 side stream。候选内核用 128 线程、76,288 B smem 也是 1 CTA/SM、max_coop_grid=48（见逐位门 API 日志）。

### (c) 128 列 band、本站 slot 顺序跨 CTA 累加（`scripts/probe_c_slot_order.py`，`results/probe_c.json`）

本站 combine 顺序是每 token 的 `RoutePos[row, k]`（k=0..5 top-k 槽序，`moe.py:531-554`），**不是** Mia-Lab 的
expert-id 升序。原型用 16,288×128 FP32 band（8 MiB）、tickets[row] 期望 k+1；slot k>0 等 ticket ≥ k（
`T.atomic_load(..., "acquire")`），写完 `__threadfence()` + `T.sync_threads()` 后
`T.atomic_store(..., "release")`（`probe_c_slot_order.py:39-125`）；超时用有界自旋 `max_polls` 并写 `TimedOut`。

| 场景 | 行数 | tile/CTA | 顺序保证 | 结果 | 吞吐 |
|---|---:|---|---|---|---|
| 小型循环依赖（2 token, 2 CTA, 2 slot；tile0=[tok1 s1, tok0 s0], tile1=[tok0 s1, tok1 s0]） | 2 | 2 tile/CTA | 按存储顺序 + tickets | **死锁**：`timed_out=True`，elapsed 0.643 s，tickets=[0,0]，band 和 0 | — |
| 同上 | 2 | 2 | tile 内 slot 升序 | 通过：tickets=[2,2]，band 全 2.0 | — |
| 小规模随机 64 行、8 CTA、8 tile | 64 | 1 tile/CTA | tile 内 slot 升序 | 通过：tickets 全 6，band 全 6.0 | — |
| 大规模生产形状专家 tile（1911 tiles, block_M=64） | 16,288 | 48 CTA | 存储顺序 + tickets | **死锁**：`timed_out=True`，tickets_done=0 | — |
| 同上 | 16,288 | 48 CTA | tile 内 slot 升序（tile 外层，slot 内层） | **仍死锁**：`timed_out=True`，tickets_done=0 | — |
| 同上 | 16,288 | 48 CTA | **每 CTA slot 0..5 外循环（跨全部 tile 队列）+ tickets** | **通过**：timed_out=False，tickets=16,288 个全 ≥6，band 全 6.0 | median **3,963.68 µs** = 4.11M tokens/s / 24.66M routes/s |
| 无序对照（同布局，`T.atomic_add` 直接加，无 ticket） | 16,288 | 48 CTA | 无 | 通过 band 全 6.0 | median **129.92 µs** = 125.37M tokens/s / 752.22M routes/s（比 global-slot ticket 快 **30.5×**） |
| slot-major 6 相 + `T.sync_grid()`（tiles/phase=[392,398,391,403,391,398], 总 2373） | 16,288 | 48 CTA | 6 相 barrier，相内无依赖 | 通过 band 全 6.0 | median **911.38 µs** = 17.87M tokens/s / 107.23M routes/s（比无序原子慢 7.0×，比 global-slot ticket 快 4.35×） |

为什么死锁 / 为什么 global-slot 不死锁：
- 站点 slot 序下，依赖边是 tile(T)→tile(U)（token 的 slot k 等 slot k−1 所属 expert tile）。任意 expert tile
  依赖图可成环（2-token 循环即最小例）。tile 外层时 CTA 持有当前 tile 等待，而它的后续队列里可能有别人需要的
  低 slot route；静态多 tile/CTA 队列下所有 CTA 同时阻塞在等待未领取/后置 tile 即死锁（大规模两种 tile 顺序都实测
  超时）。
- **global-slot 外循环**：每个 CTA 先扫完自己全部 tile 的 slot 0 路由，再做全部 slot 1，…，slot 5。槽 0 从不等待；
  任何等待槽 k 的边指向槽 k−1，而拥有该前驱的 CTA 只有在完成它全部槽 ≤k−1 路由后才会进入槽 k；沿等待链严格降槽，
  终止于从不等待的槽 0，所以无环、无死锁。实测 16,288 行/48 CTA 通过。
- slot-major 六相 + `T.sync_grid()` 是另一种保证（按构造无相内跨 CTA 依赖），且吞吐比 global-slot tickets 更快；
  候选逐位门采用这一方案。
- 站点与 Mia-Lab 的差异：Mia-Lab 先按 expert-id 升序重排每 token 6 路，ticket 顺序与 tile 顺序单调；站点若按
  expert-id 排序会改 FP32 加法顺序、破坏确定性门，所以这里必须按站点 slot 序并解决跨 expert tile 依赖。

### (d) `T.import_source` 的 `discard.global.L2` 与 sys-scope release/acquire（`scripts/probe_d_discard.py`，`results/probe_d.json`，`receipts/probe_d_ptx_snippets.txt`）

- `PTX_HELPERS`（`probe_d_discard.py:39-78`）：`p1b_discard_l2(float*)` 内联
  `cvta.to.global.u64` + `discard.global.L2 [g], 128;`；`p1b_fence_sys` 为 `fence.acq_rel.sys`；
  `p1b_st_release_sys` 为 `st.release.sys.global.u32`；`p1b_ld_acquire_sys` 为 `ld.acquire.sys.global.u32`；
  `p1b_sys_publish` / `p1b_sys_wait_read` 组合成 2-CTA handshake。用 `T.import_source` + `T.call_extern` 调用。
- 编译/运行：三个内核 TileLang JIT 编译成功、运行无报错。`export_ptx` 确认 PTX 含
  `discard.global.L2`（`probe_d.ptx` 3 处）与 `fence.acq_rel.sys` 1 处、`st.release.sys.global.u32` 1 处、
  `ld.acquire.sys.global.u32` 64 处（自旋 unroll）。
- `discard` 效果：8 MiB band 一次读 kernel（48×512 线程）event-timed：**warm median 42.256 µs
  （197.4 GB/s）→ 全 128 B 行 discard 后 cold median 64.416 µs（129.5 GB/s），1.524× 延迟**；
  `discard_preserves_values=True`，discard 后重读有限。
- sys-scope handshake：flag=1，data=305419896（0x12345678），Out=[1, 305419896]，`ok=True`。
- 注意：GB10 事件单 pass 8 MiB 含 kernel 固定开销，因此绝对值 GB/s 低于稳态；1.52× 是有效延迟差。

---

## 3. 逐位门：band 累加版 down epilogue 候选（`scripts/band_down_candidate.py`, `scripts/gate_candidate.py`）

组合决定：四件事全部进入候选——(a) `Band (16,288×128 fp32 = 8,339,456 B)` 注解 hitRatio=1.0；
(b) `T.Kernel(48, threads=128)` + `T.sync_grid()` 协作启动（sharedMem=76,288 B → occupancy 1/SM，48 恰好上界）；
(c) 6 个 slot 相位，slot-major 专家 tile（每相 tiles 392/398/391/403/391/398，总 2,373），相位间
`T.sync_grid()` 保证槽序 0..5；每路 down 结果先 round 到 BF16 再 FP32 累加（槽 0 写 Band，1..4 加，槽 5 加
本路 v 与 Shared 后 round BF16 写 Out）；(d) 每相末 phase 5 后对 Band 行 4×128 B 做 `discard.global.L2`
（`use_discard=True`）。候选按 128 列 band 逐 band 发射 40 次（单层 full hidden=5120 覆盖全部 40 band）。
无编码 scale 路径的 `SFB = expand_scale_codes(pack_scale_codes(w2_sf_band))` 与生产 coded/narrow 解码后的
uint32 scale words 逐位相同（辅助检查 `diag_band`：用生产 `grouped_fp8_fp4_gemm(N=128, coded_scales=False)` +
同一 sliced band 权重对基线 band0 y 做 `torch.equal=True`；`pack_scale_codes` 切片与全层 expand 相等）。

关键实现点：
- `band_down_candidate.py:51-328`：48 CTA × 128 线程；`T.annotate_l2_hit_ratio({Band: 1.0})` `:186`；
  `T.import_source(DISCARD_HELPER)` `:184`；`T.call_extern(... "p1b_discard_l2_row")` `:320`；
  `T.sync_grid()` `:326`；K=576 拆 4×128 + 64 tail，3 级 TMA/cp.async 流水与 blockscaled MMA 复刻
  `grouped_fp8_fp4_gemm` 的 per-route 算术；复用的 `loaded` barrier 按 `tile_counter` 维护阶段 parity
  （每 tile 各 stage 等待次数 stage0/1/2 = 2/2/1）。
- API 拦截日志 `receipts/gate_candidate_api_calls.txt` 显示候选每次 launch：
  `cuCtxSetLimit(6, 8339456)`；`cuStreamSetAttribute stream=nil num_bytes=8339456 hitRatio=1.0
  hitProp=2 missProp=1`；`cuLaunchCooperativeKernel grid=48,1,1 block=128,1,1 sharedMem=76288
  blocks_per_sm=1 sms=48 max_coop_grid=48`；随后清 window、`cuCtxResetPersistingL2Cache`、
  `cuCtxSetLimit(6, 4718592)`。

逐位结果（`results/gate_candidate.json`）：

| 项 | 值 |
|---|---|
| 输入规模 | 16,288 tokens × hidden 5,120，top-6、384 experts、inter 576；seed 20261218 |
| 基线输出 | `torch.save` `/work/out/baseline.pt`（容器内，已删）；sha256 `b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1` |
| 候选输出 | 40 band 拼成 `(16288,5120) bf16`；sha256 **同** `b5d84e6d…ced1` |
| `torch.equal` | **True**（full layer；mismatches=0；band0 也 True） |
| 候选耗时 | 单 band median 723.744 µs（mean 751.809，min 714.080，max 1067.392）；40 band 合计 30,072.35 µs |
| 与基线对比 | 基线 down+fold 链路 median 15,484.0 µs；候选原型慢 ~1.94×（原因：40 次 launch、slot-major padding 2373 vs 1683 live tiles、每 band 6 次 grid sync、无 swizzle/PDL/WS、48 个常驻 CTA 串行 6 相） |

**门结论**：`torch.equal=True`。候选的算术与舍入路径逐位一致：每路 down 的 K 累加顺序/MMA 不变；每路先 BF16
round 再 FP32 按站点 slot 0..5 累加；shared 最后在 FP32 加；末次 BF16 round。首次实现发现 phase5 漏加本路
`v`（导致 band 只有 0..4 和）；修正后 `band0` 与全层均 `torch.equal=True`（此为调试记录，不改基线）。
候选性能尚未优化，不能当作 P1b 生产收益数据；它只证明「一次发射内 L2 band + 协作网格 + slot 相位累加 + discard」
的逐位可行性。

---

## 4. 环境与证据

- 镜像：`spark-ds41f:copy31-image-1`；`torch 2.13.0+cu130`、CUDA 13.0、`tilelang 0.1.16+snapshot.571c406f`；
  驱动 580.178.04；GPU NVIDIA GB10（SM121，48 SM，L2 24 MiB，`MAX_PERSISTING_L2_CACHE_SIZE=18,874,368` B）。
- 所有 TileLang JIT 在容器内 `TILELANG_CACHE_DIR=/tmp/tljit`、`XDG_CACHE_HOME=/tmp/xdg`；长作业用
  `nohup setsid` 起并写日志。命令模式（在 `spark-eb1a` 上）：
  `docker run -d --rm --name p1b-side --gpus all --memory=8g --cpuset-cpus=0-4,10-14 --entrypoint bash
  -e TILELANG_CACHE_DIR=/tmp/tljit -e XDG_CACHE_HOME=/tmp/xdg spark-ds41f:copy31-image-1 -lc "sleep infinity"`，
  脚本用 `docker cp` 放入，`docker exec ... python3 -u /work/scripts/<probe>.py` 运行。
- 文件清单（全部新文件，位于 `experiments/2026-12-18-p1b-step0/`）：
  - `scripts/common.py`：路由生成（Dirichlet 拟合）、统计、计时、GPU 属性。
  - `scripts/baseline_down_combine.py`：现有 down→combine 基线 + `torch.save`。
  - `scripts/probe_a_l2_band.py`、`probe_b_coop_launch.py`、`probe_c_slot_order.py`、`probe_d_discard.py`、
    `interpose_cuda.c`（LD_PRELOAD 拦截 `cuLaunchKernel`/`cuLaunchCooperativeKernel`/`cuStreamSetAttribute`/
    `cuCtxSetLimit`/`cuCtxResetPersistingL2Cache`）。
  - `scripts/band_down_candidate.py`、`scripts/gate_candidate.py`：候选内核与逐位门。
  - `results/{baseline,probe_a,probe_b,probe_c,probe_d,gate_candidate}.json`：原始结果。
  - `receipts/step0_head_survey.txt`、`final_cleanup_check.txt`、`probe_a_api_calls.txt`、
    `probe_b_launch_log.txt`、`probe_d_ptx_snippets.txt`、`gate_candidate_api_calls.txt`、`logs/*.txt`。

## 5. 清理与生产守卫

- 并排容器 `p1b-side`（`e146e7a44666`）以 `docker rm -f p1b-side` 删除（创建时 `--rm`）；其内部 `/tmp/tljit`
  （8.2 MiB，root 属主，仅容器内）随容器一起消失；`/tmp/xdg` 与 `/out/tlnew` 在容器内不存在。宿主上
  `/tmp/tljit`、`/tmp/xdg`、`/out/tlnew`、`/tmp/p1b` 均不存在；宿主 `/tmp` 的 root 属主条目只有系统自带
  `systemd-private-*`、`.X11-unix` 等，无本任务残留；**不需要 sudo**。
- 生产容器最后核对（`receipts/final_cleanup_check.txt`，2026-12-18 06:35:44 UTC）：
  `docker ps` 仅 `0c88747ea9d0 spark-ds41f spark-ds41f:copy31-image-1 Up 45 minutes`；
  `docker ps -a` 仅这一个容器；`docker inspect` ID 仍为
  `0c88747ea9d0bb686d8abf9a10bf8a6bd2b77921b8b6953b316f676d890b9dfc`，StartedAt 仍
  `2026-12-18T05:50:44.303026916Z`，**与开工时同一个 container id / 启动时间**；`curl localhost:8000/health`
  → `health:200`。宿主 `MemAvailable` 20,832 MiB（>3 GiB）。未写 hold、未改生产容器、未建镜像、未改仓库现有文件。
- 没有使用任何 sudo；没有残留需要协调员清理的 root 属主路径。

## 6. 没核的 / 限制

1. **prefill 规模的真实路由分布未采样**：12-18 `route-summary.json` 是 decode 规模（rows p50=15，distinct p50=48），
   16,288 行下无法满足该直方图；本实验用 Dirichlet(α=0.14) 拟合 pop 并放大，prefill 路由形状（distinct 251、
   热点专家 5,506 行、31% 专家未命中）是拟合外推。真实 prefill 16K 路由可能不同（影响 tile 数、并发/热专家行为）。
2. **候选未做成单 launch 覆盖 5,120 列**：当前按 128 列 band 发射 40 次（每次内部 6 相 grid sync），并且
   1.94× 慢于基线链路；没有测试单 kernel 内循环 band 的调度、swizzle、PDL、warp specialization 或
   5120 列一次 launch 的 band 窗口复用；这也未测生产 down 的 3-stage 尾块性能调优。
3. **L2 注解只在默认 stream 生效**：wrapper 传 stream=nullptr；非默认 stream（SP exchange side stream、CUDA graph
   捕获 stream 等）上注解不生效（API 日志与 timing 已证实）；跨 kernel launch 被 reset，无法跨 launch 保持。
   没有测试 CUDA graph 捕获下 `T.annotate_l2_hit_ratio` 的行为。
4. **协作启动/occupancy 只在探针与候选上验证**：512 线程 74 KB、128 线程 76,288 B 的 occupancy=1 已实测；
   没有测生产 `grouped_fp8_fp4_gemm` 原版（threads=128, 完整模板）的 occupancy/cooperative 兼容性，也没有用
   其它 74 KB 以上 shared 变体。
5. **discard 只测了单次 8 MiB 读延迟**：无 DRAM 字节计数器；1.52× 是含 kernel 固定开销的 event 时间；没有测
   dirty/persisting 行在真实多 band 流水里的 DRAM 流量收益，也没有把 discard 与 L2 注解在同一微基准里做完整
   带宽账本（候选里两者一起跑通，但未做候选性能归因）。
6. **sys-scope 只做了单卡 2 CTA 握手**：没有接 sparknet/PyNCCL 多 rank exchange、没有测试跨进程/RDMA flag 等待，
   也没有验证 `fence.acq_rel.sys` 与真实 remote write 的可见性时序。
7. **没有生产接入**：不改 `moe.py`/锁/release/SP exchange；shared expert aux-stream 依赖、SP exchange 4,096-token
   切片重叠、PDL 链等生产整合风险未在本次门内验证（调研 §5 已列）。

（若需要复核原始 JSON：`results/*.json` 内是完整字段与时间序列；`receipts/logs/*.txt` 是每步原始 stdout；
`receipts/*_api_calls.txt` / `probe_b_launch_log.txt` 是 LD_PRELOAD 拦截的驱动调用日志。）
