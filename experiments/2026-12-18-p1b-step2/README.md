# P1b 第 2 步：同进程交错 A/B（候选最终配置 vs 基线 down+fold combine）

日期：2026-12-18（UTC 07:09–07:15）。工作树：`/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/p1b-step0`
（分支 `aotsukiqx/p1b-step0`，HEAD `f18ebcc58917a41c25e187639f1c35e7848d229a`）。GPU 工作只在头节点 `sparkeb1a` 的
并排容器 `p1b-side`（镜像 `spark-ds41f:copy31-image-1`，`docker run --gpus all --memory=8g
--cpuset-cpus=0-4,10-14 --entrypoint bash`）完成；生产容器 `spark-ds41f` 全程未动，未写 hold、未建镜像、
未用 sudo、未改仓库现有文件。

## 0. 结论速览

配对差定义：`diff = 候选（B） − 基线（A）`，单位 µs；负值 = 候选更快，正值 = 候选更慢。
95% 区间方法：配对差中位的 percentile bootstrap，10,000 次重采样，seed 20261218。
倍率 = 候选中位 / 基线中位（配对差为准）。

| 组 | n 对 | 配对差中位 (µs) | 95% 区间 (µs) | 倍率 | 结论 |
|---|---:|---:|---:|---:|---|
| 正序 A→B（基线先、候选后） | 30 | +494.7 | [+12.6, +764.0] | 1.053× | 候选更慢（区间不含 0） |
| 反序 B→A（候选先、基线后） | 30 | +406.8 | [−35.1, +725.2] | 1.034× | 打平（区间含 0） |
| **合并（正序 + 反序）** | **60** | **+449.6** | **[+42.3, +721.9]** | **1.048×** | **候选更慢（区间不含 0）** |

**结论一句话**：在 30 对正序 + 30 对反序（n = 60）的同进程交错下，最终候选配置比基线
`down+fold combine` 的单层配对差中位为 **+449.6 µs（候选更慢）**，95% bootstrap 区间
**[+42.3, +721.9] µs 不含 0**，结论为「**候选更慢**」（约 0.45 ms，倍率 1.048×；基线中位 14,879.2 µs，
候选中位 15,597.7 µs）。两组中位差同为正（方向一致：均指向候选更慢；正序 21/30、反序 20/30 对为正），
但 95% 判据下正序区间不含 0、反序区间含 0（−35.1 µs），两组严格结论不一致，按任务书要求标注
「**顺序效应未排除**」。第 1 步非交错读数 0.955× 不再作为成立结论（见第 1 步 README §5 追加更正）。

## 1. 方法

复现命令（头节点 `sparkeb1a`，从工作树提交复制脚本到容器 `/work/experiments/...` 布局）：

```sh
docker run -d --rm --name p1b-side --gpus all --memory=8g --cpuset-cpus=0-4,10-14 --entrypoint bash \
  -e TILELANG_CACHE_DIR=/tmp/tljit -e XDG_CACHE_HOME=/tmp/xdg spark-ds41f:copy31-image-1 -lc "sleep infinity"
# docker cp / tar: experiments/2026-12-18-p1b-step1/scripts/{common.py,band_down_step1.py}
#                     experiments/2026-12-18-p1b-step2/scripts/interleave_ab.py -> /work/...
docker exec p1b-side bash -lc "cd /work && python3 -u \
  experiments/2026-12-18-p1b-step2/scripts/interleave_ab.py --pairs 30 --warmup 10 --out step2_interleave.json"
```

正式跑之前有一次驱动自检 `--pairs 2 --warmup 2`（只验通输入/门/计时/清理，不纳入统计；正式采样在
运行前固定为每组 30 对，未增减）。

- 输入与权重完全沿用 step0/step1（seed `20261218`，16,288 rows × hidden 5,120，top-6，384 experts，inter 576）：
  同一进程内重建路由、packed E2M1+UE8M0 down 权重、MXFP8 激活与 Shared 张量；A/B 输出都必须 `torch.equal`
  于参考并 sha256 等于 `b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`。
- **A = 基线**：与 `experiments/2026-12-18-p1b-step0/scripts/baseline_down_combine.py` 相同的生产链路 —
  `MoeExpertsV41Plan`（`swiglu_limit=10.0`、`out_dtype=float32`、`idx_dtypes=(int64,)`）的
  `prefill_down` grouped_fp8_fp4_gemm（block_M=64、block_N=128、3 stages、coded/narrow scales、
  swizzle_panel=4、late trigger）+ `fold_kernels[False]` combine（Shared 在 FP32 加，最后一次 BF16 round）。
  计时调用为 `run_down(); run_fold()`。
- **B = 候选**：第 1 步最终配置 `experiments/2026-12-18-p1b-step1/results/step1_final_a1_best.json` 原样复现，
  驱动内逐项核对一致：`mode=a1`、`annotate_l2=True`、`use_discard=True`、`evict_first=True`、
  `epilogue_split=True`、`threads=256`、`stages=3`、`ctas=48`、`block_m=64`、`annotate_a=False`、
  `combined_l2=False`、`epilogue_shared=False`、三个 diag 全 False、`extra_grid_syncs=0`。
  单次 launch 的 40-band 累加 kernel，输入 tile 布局为 step1 的 slot-major 布局（total_tiles=2,373，
  tiles/phase `[392, 398, 391, 403, 391, 398]`，live rows 97,728）。
- **交错协议**（`scripts/interleave_ab.py`）：
  - 先各做一次并过初始逐位门；然后 warmup 10 次 A + 10 次 B（交替，`torch.cuda.synchronize()`）。
  - 正序组：A B A B … 30 对；反序组：B A B A … 30 对。
  - 每对用 4 个 `torch.cuda.Event(enable_timing=True)` 分别计两次调用；对第一调用 `e0.record(); fn(); e1.record();
    torch.cuda.synchronize()`，对第二调用 `e2.record(); fn(); e3.record(); torch.cuda.synchronize()`；
    两次调用之间只有一个 `torch.cuda.synchronize()`。与第 1 步同口径（µs = `elapsed_time` × 1000）。
  - 每次计时（每对）前执行健康检查，必须 HTTP 200；同时宿主侧每 2 s `curl localhost:8000/health` 监控。
  - 每 5 对（以及组首/组尾）采一次 `nvidia-smi --query-gpu=clocks.sm,temperature.gpu --format=csv,noheader`。
  - **不锁 GPU 时钟**（未用 `nvidia-smi -lgc`、未用 sudo）；用配对差抵消慢漂移，用协变量检查双峰。
  - 在正序和反序的**第一对和最后一对**（外加初始）各做一次 A/B 逐位门。
- 容器内健康检查 URL 为 `http://172.17.0.1:8000/health`（Docker bridge 网关，命中与宿主
  `localhost:8000` 相同的 `0.0.0.0:8000` 生产监听）；宿主侧监控用 literal `localhost:8000/health`。

## 2. 统计与原始数据

- 95% 区间：对每对 `diff_us = b_us − a_us` 做中位数的 percentile bootstrap（10,000 次重采样，seed 20261218）；
  分区间的下/上界取 2.5%/97.5% 分位。倍数同时给出每对 `b_us / a_us` 的中位（正序 1.033×、反序 1.027×、
  合并 1.030×），主结论以配对差与中位倍率为准。
- 原始逐对数据（每对 `a_us`、`b_us`、`diff_us`、`ratio_us`、顺序、pair_index）、逐次门结果、全部健康检查、
  协变量样本均在 `results/step2_interleave.json`；运行 log 在 `receipts/logs/step2_interleave.txt`。

补充分布（µs）：

| 组 | 基线中位 | 候选中位 | 基线范围 | 候选范围 | 负/正配对差对数 | 配对差均值 |
|---|---:|---:|---:|---:|---:|---:|
| 正序 A→B | 14,812.0 | 15,593.8 | 14,745.5–15,647.5 | 14,719.0–15,855.1 | 9 / 21 | +403.4 |
| 反序 B→A | 15,089.6 | 15,603.0 | 14,751.5–16,276.8 | 14,784.4–15,714.2 | 10 / 20 | +189.7 |
| 合并 | 14,879.2 | 15,597.7 | 14,745.5–16,276.8 | 14,719.0–15,855.1 | 19 / 41 | +296.6 |

- 合并后候选最坏单次 15,855.1 µs vs 基线中位 14,879.2 µs = 1.066×；基线最坏单次 16,276.8 µs
  （反序组第 1 对）是孤立的慢异常值。配对差范围：合并 −1,345.7 至 +986.0 µs。

## 3. 快慢双峰与协变量

- 原始读数清晰双峰：快峰约 14.75–14.90 ms，慢峰约 15.5–15.8 ms（以 15,200 µs 为界分类；
  少数 15.0–15.5 ms 过渡值）。**两峰在 A 与 B 两侧都出现**：合并 60 对中基线快/慢 = 40/20，
  候选快/慢 = 17/43；分顺序看，正序 A 慢 7/30、B 慢 23/30；反序 A 慢 13/30、B 慢 20/30。
  因此不是某一侧单独出现某个峰，但**两峰出现频率不对称**：候选落在慢峰的比例在两种顺序下都明显更高
  （正序 23/30 vs 7/30，反序 20/30 vs 13/30），这解释了同峰内配对差多在 ±100 µs 内、而跨峰配对差
  约 ±800 µs，并推高整体配对差中位。
- 协变量（13 个采样）：`clocks.sm` 在 2197–2210 MHz 间两档，`temperature.gpu` 在 50–56 °C 间；
  正序/反序两组都经历这两档。每个采样到的时钟/温度状态下都能看到快、慢两峰同时出现（例如正序
  2210 MHz / 55 °C 区间内 pair 10–24 同时含双方快峰与慢峰），**采样到的时钟/温度不能解释双峰的
  不对称出现比例**；生产 serving 同时占用同一 GPU，可能是额外干扰源，但本步未隔离测量（见 §6）。

## 4. 逐位门、健康与生产守卫

- **逐位门**：5 次（`initial_after_build`、`forward_pair_0`、`forward_pair_29`、`reverse_pair_0`、
  `reverse_pair_29`）全部 `ok=true`；每次基线与候选输出均 `torch_equal_ref=true`、sha256
  `b5d84e6df0adf9cefc764796106e2dabce36222c30f51b0579f8fce30d31ced1`（`results/step2_interleave.json`
  `gates`）。无失配，无计时作废。
- **健康检查**：脚本内 64 次（start、after_warmup、正序 30 对前 + 组尾、反序 30 对前 + 组尾）全部
  `http_code=200`、`returncode=0`；宿主侧每 2 s 监控 16/16 次 200（`receipts/logs/host_health_monitor.txt`）。
- **生产容器**：始终 `0c88747ea9d0bb686d8abf9a10bf8a6bd2b77921b8b6953b316f676d890b9dfc`，
  `StartedAt=2026-12-18T05:50:44.303026916Z`，`STATUS=running`，`curl localhost:8000/health` → 200；
  开工/运行前/运行后/清理后一致（`receipts/head_state.txt`、`receipts/cleanup_check.txt`）。
- **并排容器与清理**：`p1b-side`（id `4fa13f7a9b37…`）已于 2026-12-18T07:14:58Z `docker rm -f` 删除；
  `docker ps -a` 仅剩 `0c88747ea9d0 spark-ds41f`；`~/spark-hold.json` 不存在；宿主 `/tmp/tljit`、
  `/tmp/xdg`、`/tmp/p1b*` 与 `/out/tlnew` 均不存在（`receipts/cleanup_check.txt`）。未用 sudo，无需 sudo 清理项。
- 环境：头节点 `MemAvailable` 开工 `21,335,036 kB`（约 20.35 GiB，>16 GiB 门槛）、运行前 `20,469,920 kB`
  （约 19.52 GiB）、运行后 `20,616,768 kB`；容器内 GPU 峰值 `torch.cuda.max_memory_allocated = 2,607.9 MiB`
  （远低于第 1 步最终配置单跑 1,442 MiB 加上基线 y/out/共享权重后的合计）。运行耗时 15.7 s。

## 5. 文件清单

- `scripts/interleave_ab.py`：同进程 A/B 构建、交错驱动、逐位门、健康检查、nvidia-smi 协变量、bootstrap 统计与 JSON 落盘。
- `results/step2_interleave.json`：逐对原始数据（正序 30 对 + 反序 30 对）、两组与合并统计、5 次门结果、64 次健康检查、
  13 次 GPU 协变量、配置 meta。
- `receipts/head_state.txt`：开工/运行前后头节点状态与生产容器证据。
- `receipts/logs/step2_interleave.txt`：容器内完整运行 log。
- `receipts/logs/host_health_monitor.txt`：运行期间宿主每 2 s 健康检查（16 次全 200）。
- `receipts/cleanup_check.txt`：并排容器删除、生产容器核对、/tmp 清理与宿主状态。
- 沿用（未改动）：`experiments/2026-12-18-p1b-step1/scripts/{common.py,band_down_step1.py}`；
  step1 README §5 只追加一行指向本步的交错更正。

## 6. 没核的 / 限制

1. **时钟未锁**：无 sudo、未执行 `nvidia-smi -lgc`；协变量每 5 对才采一次，不是逐对采样，也未采功耗/显存频率。
2. **顺序效应未排除**：正序 95% 区间不含 0（候选更慢），反序含 0（打平）；两组正负方向一致（中位差均为正），
   但按 95% 判据结论不一致。仅一轮 30+30 对，未做第二个独立会话复查。
3. **共享权重缓冲**：本进程里 A 和 B 复用 `prepare_weight` 返回的同一份 `tiles/tails`（与 step1 候选用
   `tile_expert_weights` 独立生成的副本值逐位相同），未测独立地址副本对 L2/缓存交互的影响；也未单独隔离
   `T.annotate_l2_hit_ratio` 的 persistence 设置对后续基线 launch 的潜在残留影响。
4. **生产干扰未归因**：同一 GPU 上生产 serving 持续运行；快慢双峰虽不能由采样到的 clocks/temp 解释，
   但镜像内没有 `ncu`/`nsys`，也未记录生产请求负载/GPU 占用，无法区分生产抢占、驱动状态或 kernel 内在因素。
5. **路由分布仍是拟合外推**：沿用 step0/step1 的 Dirichlet(α=0.14) + top-6 Gumbel 采样，不是 16K 真实 prefill 路由回放。
6. **未接入生产**：未改 `moe.py`/锁/release/SP exchange/CUDA graph/多 rank；本步只回答单 GPU side container 的配对耗时。
7. **健康检查位置**：容器内用 bridge 网关 `172.17.0.1:8000/health` 访问与宿主 `localhost:8000` 相同的
   `0.0.0.0:8000` 监听；容器内 literal `localhost:8000` 因 netns 隔离不可达，宿主侧监控用 literal `localhost:8000`。
8. **未重跑 step1 变体矩阵**：只逐项核对了候选配置与 `step1_final_a1_best.json` 一致并复验逐位门。
9. **第 3 步归因结论**：2026-12-18 下午的第 3 步（`../2026-12-18-p1b-step3/README.md`）已归因本步的
   双峰：慢峰不是生产抢占（全程空载）、不是时间成簇（反聚集 z=+3.5~+5.3）、不是 GC、不是内存压力、
   不是 DVFS（SM 恒 2210 MHz）；+449.6 µs 配对差的主体是「候选落慢模式命中率约为基线两倍」
   （43/60 vs 20/60），同模式固定差仅 +30~52 µs。本步交错结论不受生产负载污染，维持成立。
