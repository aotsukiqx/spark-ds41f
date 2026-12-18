# 生产路由分布只读采样：现状、最小采集方案、D1 收益上限框架（2026-12-17）

**结论一句话。** 生产现在**不能**不停机采到「每步不同 expert 数 / 层」：当前 9.1 h 容器日志与 `/metrics` 没有任何路由记录，仓库 748 个补丁里也没有打印路由统计的 env/开关，唯一内置开关 `--enable-return-routed-experts` 未开启、需要重启、且会被生产默认开启的 sink rejection 在启动时直接拒绝（`model_runner.py:3977`），还会分配约 5.28 GB CPU 槽位缓冲并把每请求全 prompt 路由塞进响应；最小可行步骤是**一个 Python-only overlay 采样器 + 一次维护窗口（约 75–105 分钟，其中 60–90 分钟在线采样）**，不需要重建镜像，采样后离线解析脚本已在本目录交付并自测通过。

**硬边界。** 全程只读：只通过 `ssh sparkeb1a` 执行只读的 `docker ps/inspect/logs/exec(ls/cat/grep/sed)`、`curl localhost:8000/metrics`、宿主文件 `ls/find/grep`。**没有**在节点写文件、改配置、占 hold、重启、`docker exec` 写命令或触碰容器进程。读取时 `~/spark-hold.json` 不存在；生产容器全程 `Up 9 hours`、health 200。

---

## 0. 生产现场（2026-12-17 21:05–21:57 CST / 13:05–13:57 UTC）

```sh
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a \
  'docker ps --format "{{.Names}} {{.Status}} {{.Image}}"; \
   docker inspect spark-ds41f --format "LogPath={{.LogPath}} Mounts={{json .Mounts}} Cmd={{json .Config.Cmd}} Image={{.Image}} StartedAt={{.State.StartedAt}}"; \
   curl -s -o /dev/null -w "health:%{http_code}\n" localhost:8000/health; \
   cat ~/spark-hold.json 2>/dev/null || echo no-hold'
```

- 唯一容器：`spark-ds41f Up 9 hours spark-ds41f:copy31-image-1`；镜像基座 `spark-ds41f:1201`；`StartedAt=2026-12-17T04:49:30Z`；health `200`；`no-hold`。
- 挂载：`/hub` ← `/home/colin/nvmodels`（ro），`/cache` ← `/home/colin/nvmodels/spark-ds41f/cache`（rw）。模型 `/hub/DeepSeek-V4.1-Flash-1214`。
- 关键启动参数（`docker inspect .Config.Cmd`）：`--block-size 256`、`--max-model-len 716800`、`--max-num-seqs 16`、`--max-num-batched-tokens 16384`、`--max-cudagraph-capture-size 96`、`--speculative-config {"method":"dspark","num_speculative_tokens":5,...,"enable_adaptive_verification":true}`、`--async-scheduling`、`--prefill-yield short`、`--moe-backend tilelang`。**没有** `--enable-return-routed-experts`。
- 启动日志确认的生产路径：`Using MoEPrepareAndFinalizeNoDPEPModular`（modular，非 monolithic）、`Using TileLangExperts`、`Sink detector: residual column 2455, threshold 85000, rejection on`（`model_runner.py:4013`）、`GPU KV cache size: 9,855,587 tokens`、`kv cache group sizes [128,...,256,64,64,64,128,...]`、`kv lcm block sizes 256`。

---

## 1. 生产现在有没有路由数据？

### 1.1 引擎日志：只有启动行与 10 s 聚合行，无任何 per-step expert/route 记录

日志路径来自 `docker inspect`：`LogPath=/var/lib/docker/containers/a39722425178328f0a2e70841c9d1b79a3e48b3951f4b519700070b46fd998da/a39722425178328f0a2e70841c9d1b79a3e48b3951f4b519700070b46fd998da-json.log`；非 root 直接读该文件 `Permission denied`，用 `docker logs spark-ds41f` 读。挂载里没有单独的 `engine.log`。

```sh
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a '
  docker logs spark-ds41f 2>&1 | wc -l;
  docker logs spark-ds41f 2>&1 | grep -icE "topk_ids|topk_idx|distinct expert|expert_count|route_stats|routing distribution";
  docker logs spark-ds41f 2>&1 | grep -iE "expert|routing|topk|moe" | sort | uniq -c | sort -rn | head -30;
  docker logs spark-ds41f 2>&1 | grep -oE "\[[a-z_]+\.py:[0-9]+\]" | sort | uniq -c | sort -rn | head -30'
```

- 读取期间日志从 11,116 行增长到 11,263 行（生产有实时流量）。目标 grep 计数 **0**。
- `expert|routing|topk|moe` 只命中启动行：`mxfp4.py:2011 Using MoEPrepareAndFinalizeNoDPEPModular`、`mxfp4.py:2012 Using TileLangExperts`、`core.py:146 Initializing a V1 LLM engine ...`、`launcher.py:71 Route: /v1/...`（HTTP 路由，不是 MoE 路由）。
- 日志行类型：`loggers.py:336` 2504 行（10 s 一次的 `Avg prompt/generation throughput, Running: N reqs, GPU KV cache usage, Prefix cache hit rate`）、`metrics.py:136` 2456 行（`SpecDecoding metrics: ...`）、`sink.py:468` 368 行（sink 统计）、`launcher.py:71` 25 行等。样例：

```text
(APIServer pid=1) INFO 12-17 13:48:38 [loggers.py:336] Engine 000: Avg prompt throughput: 175.0 tokens/s, Avg generation throughput: 64.8 tokens/s, Running: 1 reqs, Waiting: 0 reqs, GPU KV cache usage: 1.7%, Prefix cache hit rate: 97.6%
(APIServer pid=1) INFO 12-17 13:48:38 [metrics.py:136] SpecDecoding metrics: Mean acceptance length: 3.86, Mean verification depth: 4.28/31, Accepted throughput: 47.79 tokens/s, ...
```

- 历史日志同样没有：宿主 `/tmp/dadudu-20261213/eng.log`（9.7 MB，42,702 行，时间 12-04 17:57Z 到 12-13 02:57Z）grep `expert|routing|topk_idx|distinct expert|route_stats` 也是 **0**；`find /home/colin /tmp -maxdepth 5 -name "engine.log" -o -name "vllm*.log"` 无其它引擎日志（`~/rt*` 下是窗口/构建日志，不是 engine.log）。
- 宿主 `/home/colin/nvmodels/spark-ds41f/cache/profiles/` 只有 9 个 12-01 遗留的 torch profiler trace（`step-attr/*`、`d1107/*`，`.pt.trace.json.gz`），是 kernel 时间线，不含路由 expert id / per-step 分布，且不是当前生产数据。

### 1.2 `/metrics`：151 个指标名，没有任何 expert/routing/moe 指标

```sh
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a '
  curl -s localhost:8000/metrics | grep -iE "expert|rout|moe|topk|group" | head -50;
  curl -s localhost:8000/metrics | grep -vE "^#" | sed "s/{.*//" | sort -u | wc -l;
  curl -s localhost:8000/metrics | grep -vE "^#" | sed "s/{.*//" | sort -u'
```

- 第一条 grep **无输出**；共 151 个 unique metric 名（`vllm:iteration_tokens_total_*`、`generation_tokens_total`、`spec_decode_*`、`sink_*`、`scheduler_*`、`request_*`、`http_*`、`process_*` 等）。
- 累积量（约 9.13 h boot）：`vllm:iteration_tokens_total_count = 485,317`（步数）、`generation_tokens_total = 3,133,876`、`request_success_total{finished_reason="stop"} = 3166`、`length = 209`、`num_preemptions_total = 0`。由 `/v1/models` 与启动日志可见 `max_model_len=716800`。
- `vllm:cache_config_info` 给出 `num_gpu_blocks="43008"`、`block_size="128"`（engine 降到的 scheduler 粒度）、`kv_cache_size_tokens="9855587"`。

### 1.3 其它 exporter / 日志

- `docker ps -a` 只有 `spark-ds41f` 一个容器；`ps aux | grep -iE "exporter|prometheus|grafana|fluent|vector"` 无进程；`ss -ltn` 无相关 exporter 监听（`/metrics` 由 vLLM 自己在 8000 提供）。
- 结论：**生产当前不存在可读的路由分布数据**（无论 per-step 还是聚合）。

---

## 2. 仓库补丁链与路由计算位置

### 2.1 748 个补丁的展开与关键补丁

```sh
python3 - <<'PY'
from pathlib import Path
def expand(series):
    out=[]
    for line in series.read_text().splitlines():
        s=line.strip()
        if not s or s.startswith('#'): continue
        out.extend(expand((series.parent/s.split(None,1)[1].strip()).resolve()) if s.startswith('include ') else [(series.parent/s).resolve()])
    return out
files=expand(Path('experiments/2026-12-16-copy31-image/vllm/series'))
print(len(files), files[0], files[-1], sum(not p.exists() for p in files))
PY
```

结果：`748` 个补丁全部存在；首 `experiments/2026-10-08-lil-rebase/vllm/0001-engram-projection-tp-padding.patch`，末 `experiments/2026-12-16-copy31-image/vllm/0876-break-dead-rows-estimator-starvation-deadlock.patch`。对全部 748 个补丁 grep：`route_stats`/`SPARK_DS41F_ROUTE`/`print.*topk`/`route sampling` 均 0 命中；`enable_return_routed_experts` 只在 `experiments/2026-10-19-sink-rejection-v2/vllm/0221-Sink-detector-and-draft-zero-rejection.patch:3814` 出现（作为 sink rejection 的拒绝项），`RoutedExpertsCapturer` 只在 `experiments/2026-10-17-r6u/vllm/0169-...patch:952` 作为 import 出现。**补丁链没有加任何路由统计日志/开关。**

关键补丁：

| 补丁 | 作用 |
| --- | --- |
| `experiments/2026-10-08-lil-rebase/vllm/0029-deepseek-v41-tilelang-kernels.patch` | 引入 TileLang MoE 家族：dispatch/combine、grouped FP8×FP4 GEMM、MXFP8 激活（摘要 18–31 行；grouped GEMM 1245–1353 行） |
| `experiments/2026-10-08-lil-rebase/vllm/0032-deepseek-v41-tilekernels-router.patch` | 新增 `vllm/models/deepseek_v4_1/tilelang/router.py`，`TileKernelsRouter` 用 TileKernels `moe_topk_gate_forward` |
| `experiments/2026-10-08-lil-rebase/vllm/0034-tilelang-fused-gate-router.patch` | `TileLangGateRouter`：decode split-K gate 归约与 top-k 路由融合为一个 launch |
| `experiments/2026-10-08-lil-rebase/vllm/0035-tilelang-routing-skips-padding.patch` | 路由 mask：CUDA-graph padding 行写 expert `-1`、weight 0 |
| `experiments/2026-10-08-lil-rebase/vllm/0043-tilelang-decode-tiles.patch` | decode tile 家族（后续演化到 16/32/48/128） |
| `experiments/2026-10-26-spark-ds41f-candidate/candidate-37/vllm/0665-perf-dsv41-use-16-row-MoE-decode-tiles-below-1-tile-.patch` | MoE grouped GEMM decode tile 固定 16 行（`decode_block_M=16`，见下） |

生产镜像里实际代码（只读 `docker exec ... cat/sed/grep`，路径均为容器内 `/opt/spark-ds41f/candidate/vllm/`）：

### 2.2 expert id / topk_idx 在哪算出、在哪消费

- 模型层选路由器：`vllm/models/deepseek_v4_1/nvidia/model.py:142-149` 构造 `DeepseekV4MoE(..., router_cls=kernels.moe_router_class())`；`kernels.py:60-64` 返回 `TileLangGateRouter`。目标模型 40 层（`config.json` `text_config.num_hidden_layers=40`；`model.py:1793 self.num_moe_layers = self.config.num_hidden_layers`）。DSpark drafter 是独立模型类（`vllm/models/deepseek_v4/nvidia/dspark.py:66-113`，`DSparkDeepseekV4Model`，`num_dspark_layers=3`，层前缀 `layers.40..42`），由 `DSparkDeepseekV4ForCausalLM`（同文件 322–341）持有，不与 target `model.layers[0..39]` 混在一起。
- 路由计算：
  - `vllm/models/deepseek_v4_1/tilelang/router.py:926-1090` `route_partials`：decode split-K gate partial 归约 + TileKernels 等价 top-k（sqrtsoftplus + correction bias，6-of-384；drafter 3-of-128），输出 `topk_idx[rows, 6] int64`、`topk_weights`；padding 行写 `-1`/0。
  - `router.py:1125-1264` `TileLangGateRouter`（`routes_hidden_states=True` 1132 行）的 `_compute_routing` 在 1264 行起：行数 ≤ gate split rows 走 `route_partials`（返回前构造 `topk_ids = torch.empty(rows, self.top_k, dtype=torch.int64)`，1326 行左右），更大行数走 gate GEMM + `TileKernelsRouter._compute_routing`（875 行，`_topk_gate`）。
  - 调用链：`vllm/model_executor/layers/fused_moe/runner/moe_runner.py:889` 在 modular 路径调用 `self.router.select_experts(...)`；`vllm/model_executor/layers/fused_moe/router/fused_moe_router.py:49` `select_experts` → `_select_experts`；`router/base_router.py:260-305` `_select_experts` 调用 `_compute_routing`（291 行）→ **已有的 `capture_fn(topk_ids)` 钩子（295–297 行）** → EPLB/dtype。生产启动日志 `Using MoEPrepareAndFinalizeNoDPEPModular` 证明走 modular 分支，因此 `bind_routed_experts_capturer` 的 `isinstance(module.router, BaseRouter)` 分支成立（`routed_experts_capturer.py:251-305`；`TileLangGateRouter` 继承 `TileKernelsRouter(FusedTopKBiasRouter(BaseRouter))`，`router.py:857/1125`，`fused_topk_bias_router.py:361`，`base_router.py:159`）。
- 消费：
  - `vllm/model_executor/layers/fused_moe/tilelang.py:220-231` 构造 `MoeExpertsV41Plan`（`decode_block_M=16` 默认，`moe.py:1998`）。
  - `vllm/models/deepseek_v4_1/tilelang/moe.py:707` `MoeDispatchV41Plan.dispatch` 把 `topk_idx` 变成按 expert 连续的 layout：`order`、`route_pos`、`expert_count`、`expert_offset`、`psum`、`tile_expert`；每个 expert 的路由数向上 pad 到 `block_M` 的倍数（`moe.py:156`：`T.ceildiv(count, block_M) * block_M`；tile 总数 `layout_tiles` `moe.py:566-572`）。
  - `moe.py:2224-2237` `tile_height(rows)`：只有 `rows * topk >= decode_block_M * num_experts = 16 × 384 = 6,144`（即 ≥1024 tokens）才升到 32 行，否则 `decode_block_M`。生产 decode / CUDA graph 上限 96 tokens（96×6=576 routes）永远停在 **16 行 tile**；`moe.py:2400 run_routed` 依次 dispatch → gate_up GEMM → swiglu_cast → down GEMM → combine。
- 其它可用的已有机制：`RoutedExpertsCapturer`（`routed_experts_capturer.py:46`，`capture` 108 行）、`bind_routed_experts_capturer`（251–305 行）、`RoutedExpertsManager`（315 行）、worker 初始化 `gpu_worker.py:1625-1626` 与 V2 runner `gpu/model_runner.py:497-504`、V2 `execute_model` 中 D2H 点 `model_runner.py:4701-4704`、调度器回传 `scheduler.py:635-657, 4024-4062`、API 响应字段 `chat_completion/protocol.py:125-126` 与 `serving.py:1082-1103`、`sampling_params.py:371`。

### 2.3 有没有任何环境变量或开关能打印路由统计？

**没有。** 已在容器内完整 grep：`vllm/envs.py` 与 `vllm/models/deepseek_v4_1/` 中 `VLLM_*`/`SPARK_DS41F_*` 与 routing/expert/route/stat/sample 相关的只有 expert-slot cache/hotlist/prefetch（`VLLM_DS41_EXPERT_*`、`VLLM_DS41_L2_PREFETCH*` 等）和 `VLLM_LOG_STATS_INTERVAL`；`router.py`/`tilelang` 中没有按步打印路由统计的逻辑或 env 开关（`route part`/`mxc` 内核只有 device assert）。

唯一相关内置功能是 **`--enable-return-routed-experts`**（`engine/arg_utils.py:998-999`，`config/model.py:251` 默认 False；**CLI 启动参数，不是 env**；生产 Cmd 未带）：

- 开启后：`gpu_worker.py:1625-1626` → `model_runner.py:497-504` 构造 `RoutedExpertsCapturer` 并 `bind_routed_experts_capturer(self.model, ...)`；`BaseRouter._select_experts` 的 `capture_fn`（`base_router.py:295-297`）把每层 `topk_ids` 写进 device buffer（`captured` 进 CUDA graph）；`execute_model` 每步 D2H 克隆（`model_runner.py:4701-4704`）；调度器 `RoutedExpertsManager`（`scheduler.py:635-657`）按 KV slot 存；请求完成时把 routing 数组放进响应 `choice.routed_experts`（base64 `.npy`，`protocol.py:125-126`、`serving.py:1082-1103`）。它是「按请求返回原始路由」，不是「按步日志统计」。
- **在本生产栈上不可直接开**：sink rejection 由 `SinkConfig.for_model` 对 `DeepseekV41ForCausalLM` 默认开启（`vllm/v1/sample/sink.py:85-126`；生产日志 `model_runner.py:4013 Sink detector: residual column 2455, threshold 85000, rejection on`）；V2 runner 初始化时 `_init_sink`（`model_runner.py:3950-4005`）在 `config.rejection` 为真时明确把 `("routed experts", self.model_config.enable_return_routed_experts)` 列为 unsupported 并 `raise ValueError`（`model_runner.py:3977`，补丁 `0221:3814` 同源）。要绕开只能设 `VLLM_SINK_REJECTION=0`，那会关掉生产正在用的 sink rejection 行为，不能用于生产采样。
- 即使绕过 sink：`RoutedExpertsManager` CPU 槽位缓冲 = `num_blocks × full-attention block_size × num_layers × topk × 2 B`（`routed_experts_capturer.py:350-375`；`kv_cache_utils.py:763-764` 日志唯一 256 块组 + `attention.py:646-650` `MLAAttentionSpec(block_size=config.cache_config.block_size)`；`num_gpu_blocks=43008`、`num_layers=40`、`topk=6`、384 experts ⇒ `uint16`）：`43008 × 256 × 40 × 6 × 2 = 5,284,823,040 B ≈ 5.28 GB (4.92 GiB)`；device buffer `16384 × 40 × 6 × 4 = 15.0 MiB/worker ×4`。响应体每个 prompt token `40×6×2=480 B`（base64 后 640 B）：100K prompt token 约 48 MB raw / 64 MB base64；生产默认 `routed_experts_prompt_start=0`（`sampling_params.py:371`），客户端不传该参数就会拿到整个 prompt 的路由。**结论：内置开关不适合不停机/生产流量被动采样。**

---

## 3. 最小侵入采样方案（不用内置 capturer）

### 3.1 设计约束（读代码发现，决定方案形状）

1. **不能只改 env/config 生效**：路由路径由启动参数/模型代码决定；Python 模块在 boot 时加载；`enable_return_routed_*` 是 CLI 启动参数；生产现在唯一可用的「不重启」只有 `/metrics` 与 10 s 日志，它们没有路由信息。
2. **不能把 Python 统计/GPU→CPU 同步放进 router forward**：decode 走 CUDA graph，Python 函数只在 capture 时执行一次，replay 不执行 Python；在 capture 内做 `.cpu()`/`.item()` 同步会破坏/非法化 graph。必须像已有 `RoutedExpertsCapturer.capture` 那样：**capture 只记录一个 device copy_ 到预分配 device buffer；在 graph 外、每步结束后由 runner 读取/统计**。
3. **生产 target 40 层是 6-of-384；drafter 是独立 3 层、3-of-128**。`bind_routed_experts_capturer(self.model, ...)` 只遍历 target `self.model`（40 个 `MoERunner`），不会碰独立 `speculator` 的 draft model。采样目标层 0–39 即可；drafter 可另开（不是 D1 down 的主项）。
4. **padding 行**：`VLLM_MOE_SKIP_PADDING` 默认开，路由 mask 给 CUDA graph padding 行写 `-1`（0035；`router.py` route mask），所以按 `topk_ids >= 0` 统计 live rows 即可，`rows` 与实际 token 数分开记。
5. **reuse 现成注入点**：`BaseRouter._select_experts` 在 `_compute_routing` 之后、EPLB/dtype 之前调用 `self.capture_fn(topk_ids)`（`base_router.py:295-297`）；`bind_routed_experts_capturer` 遍历 `MoERunner` 并 `module.router.set_capture_fn(partial(capturer.capture, layer_id))`（`routed_experts_capturer.py:251-305`）。生产 modular 路径满足该绑定条件（启动日志 `Using MoEPrepareAndFinalizeNoDPEPModular`）。**不需要改 router、moe、tilelang kernel 的任何一行。**

### 3.2 最小方案：一个 Python overlay 文件 `vllm/v1/worker/gpu/model_runner.py`

> 临时窗口可用 overlay 挂载，**不需要新镜像**（与 12-13 的 `screen-1201*.json` 同机制：arm config `container.mounts` 把 `{checkout}/.../model_runner.py` 只读绑到容器 `/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py`）。长期做法是在 vLLM 序列加一个 patch，新增 `vllm/models/deepseek_v4_1/route_stats.py` 并在 `gpu_worker.py`/`model_runner.py` 接线（overlay 对新增文件路径有 docker 建目录风险，故窗口版把 ~100 行 sampler 类直接放在被挂载的 `model_runner.py` 里最稳）。

改动点（均在 V2 runner，生产 `VLLM_USE_V2_MODEL_RUNNER=1`）：

1. **新增 `RouteStatsSampler` 类**（放在 `model_runner.py` 顶部或 `init_routed_experts_capturer` 附近；只用 `os`、`torch`、`numpy`、`logger`、`base64`）。
2. **初始化/绑定**：`initialize_kv_cache(...)`（`model_runner.py:772`）末尾、`set_current_vllm_config` 内且在图捕获 `capture_model`（`model_runner.py:2119`）之前：
   ```python
   if os.getenv("SPARK_DS41F_ROUTE_STATS", "0") == "1" and get_tensor_model_parallel_rank() == 0:
       self.route_stats = RouteStatsSampler(self.vllm_config, self.max_num_tokens)
       bind_routed_experts_capturer(self.model, self.route_stats)  # duck-typed: capture(layer_id, topk_ids)
   ```
   （`gpu_worker.py:1618` 先调用 `initialize_kv_cache`，随后 `compile_or_warm_up_model` 在 1723 行调用 `model_runner.capture_model()`，所以绑定发生在 CUDA graph capture 之前；若改在 `gpu_worker.py:1625` 的 `if enable_return_routed_experts ... elif os.getenv(...)` 分支调用，也同样在 capture 前。）
   （或者加一个 `init_route_stats_sampler()` 方法并在 `gpu_worker.py:1625` 的 `if enable_return_routed_experts ... elif os.getenv(...)` 分支调用；只多挂载一个 `gpu_worker.py`。TP4 各 rank 路由相同，默认只在 TP rank 0 绑定+打日志，避免 4 份重复日志和额外 overhead [推断：TP 路由 gate 在各 rank 上复制且同一输入/权重，解码行路由一致；如担心数值差异可设 `..._RANK=all` 让 4 rank 都记 rank 字段]。）
3. **`capture(self, layer_id, topk_ids)`**（在 CUDA graph capture 时被调用一次，之后由被捕获的 copy 内核每次 replay 执行）：
   ```python
   if layer_id not in self.layers: return
   rows = topk_ids.shape[0]
   if rows > self.max_rows: return          # 跳过 prefill/混合大行数步
   self.dev[:rows, self.layer_idx[layer_id], :].copy_(topk_ids[:rows])  # int32 buffer, 无同步
   ```
   `self.dev` 形状 `(max_rows, n_selected_layers, 6) int32`，`max_rows=96` 时全 40 层仅 `96×40×6×4 = 92 KB`（单 worker）。这里只做 device-to-device copy；不能出现 `.cpu()`、`.item()`、`torch.unique`、`bincount` 等任何 host sync。
4. **每步结束 flush**：在 `execute_model`（`model_runner.py:4176`）模型 forward 之后、现有 `routed_experts = None` 块附近（`model_runner.py:4701`，`num_toks` 变量就在上下文中）：
   ```python
   if not dummy_run and getattr(self, "route_stats", None) is not None:
       self.route_stats.after_step(num_toks)
   ```
   `after_step`：只在 `num_toks <= max_rows` 的 decode 步计数（`decode_step += 1`）；每 `EVERY` 个 decode 步采样一次。用双缓冲 pinned host tensor + `copy_(non_blocking=True)` + CUDA event（或每 N 步在 graph 外做一次 `dev[:num_toks].to('cpu')`，每 N 步一次的同步 ≈ 一个 step 的 pipeline 排空；推荐 pinned+event 异步）；在 CPU 用 numpy 计算并写日志。**不分配 slot buffer、不修改响应、不创建 scheduler manager。**
5. **日志格式**（每采样步每层一行，`logger.info`，parser 见下）：
   ```text
   [route_stats] step=12345 rows=96 live_rows=96 layer=0 distinct=52 routes=576 max=9 tiles16=61 b17_32=3 h1=22 h2=12 h3_4=9 h5_8=6 h9_16=2 h17_32=3 h33_64=0 h65_128=0 h129p=0
   ```
   可选 `SPARK_DS41F_ROUTE_STATS_FULL=1` 追加 `counts=<base64 little-endian uint16[384]>`（精确每 expert 计数）。字段：
   - `step`：decode 步计数；`rows`：本步调度 token 行数（`num_toks`）；`live_rows`：`topk_ids >= 0` 的 token 行数；`layer`：0–39；`distinct`：本层被命中的 expert 数；`routes`：有效路由数（≤ live_rows×6）；`max`：单 expert 最大路由数；
   - `tiles16 = Σ_e ceil(c_e/16)`：当前 16 行 grouped-GEMM tile 总工作量（gate_up 与 down 同 layout 同 tile 数）；`b17_32 = #{e: 17 ≤ c_e ≤ 32}`：D1 目标带 expert 数（这些 expert 当前各占 2 个 16 行 tile）；
   - `h1..h129p`：按每 expert 路由数分桶的 expert 计数（用于分布/偏斜度）；`counts` 可选精确数组。

### 3.3 环境变量表

| env | 默认 | 说明 |
| --- | --- | --- |
| `SPARK_DS41F_ROUTE_STATS` | `0` | `1` 开启；未设/0 时零行为变化 |
| `SPARK_DS41F_ROUTE_STATS_EVERY` | `100` (`25` 短窗口推荐) | 每 N 个 decode 步采样一次；预填充/混合大步不占计数 |
| `SPARK_DS41F_ROUTE_STATS_LAYERS` | `all`（0–39） | 可写 `all` 或 `0,5,10,15,20,25,30,35,39`（少层降拷贝开销/日志；D1 需层加权时用 all） |
| `SPARK_DS41F_ROUTE_STATS_MAX_ROWS` | `96` | 只采 `num_toks <=` 该值的 decode 步（CUDA graph 上限 96；prefill 8192/16384 跳过） |
| `SPARK_DS41F_ROUTE_STATS_RANK` | `0` | 只在 TP rank 0 绑定/记录；`all` 记录全部 rank |
| `SPARK_DS41F_ROUTE_STATS_FULL` | `0` | `1` 时附加每层 384 个 uint16 counts base64（日志 +~1 KB/层/样本） |

### 3.4 开销估计（[推断] 基于代码与已有硬件事实；窗口里需实测 step time 前后对比）

- **device copy**：每个选中层每步 1 个 tiny D2D copy（≤96×6×8 B = 4.6 KB）；40 层 40 个内核/步，CUDA graph 内 launch ~1–3 µs → 约 **0.04–0.12 ms/步**；9 层子集约 0.01–0.03 ms/步。相对 ~100 ms 多请求步 <0.2%，相对单流 ~27 ms 步 <0.5%（[推断]，可用 `vllm:iteration_tokens_total_count` 步频前后对比验证）。
- **D2H + CPU**：每采样步 ≤`96×40×6×4=92 KB`；pinned 异步 copy + event 不阻塞图；numpy bincount 40 层 × 576 值 <1 ms；每 `EVERY` 步一次。默认 `EVERY=100` 时按当前生产 53,156 步/h（14.8 步/s，见 §4.1）≈ 532 样本/h（每 6.8 s 一次），CPU 平均 <0.02%。`EVERY=25` ≈ 2,126 样本/h（每 1.7 s 一次）。
- **日志量**（按 40 层、每行 ~200 B 摘要）：`EVERY=100` ≈ 4.3 MB/h；`EVERY=25` ≈ 17 MB/h；开 `FULL=1` 约 ×6（106 MB/h at EVERY=25，窗口内不建议长期开，可只短时开）。
- **部分层/按 N 步**均可：`LAYERS` 只绑定选中层的 copy；`EVERY` 控制采样频率；两者互相独立。若担心 overhead，推荐窗口用 9 层（0,5,10,...,39）+ `EVERY=20` 或 all 40 层 + `EVERY=50/100`，实测 step 频率无漂移再决定。

### 3.5 离线解析脚本

已交付：`experiments/2026-12-17-routing-sample/scripts/parse_route_stats.py`（可执行，无第三方依赖）。

```sh
python3 experiments/2026-12-17-routing-sample/scripts/parse_route_stats.py --self-test
# -> self-test PASS
# 从日志文件或 stdin 解析，输出 JSON（逐层 + 按 rows 桶 + 总体）：
docker logs spark-ds41f 2>&1 > /tmp/route-window.log   # 窗口后在 Mac/head 收集
python3 experiments/2026-12-17-routing-sample/scripts/parse_route_stats.py /tmp/route-window.log --json /tmp/route-summary.json
```

输出：`overall`、`by_rows_bucket`（1–16 / 17–32 / 33–96 / >96）、`by_layer`（0–39），含 `distinct` mean/p50/p90、`tiles16`、`b17_32`、`band_tile_share_mean/pooled`（`2*b17_32/tiles16`）与 pooled expert histogram。自测覆盖：padding 行（`rows=6, live_rows=5`）、17–32 band、>64 高桶、可选 `counts` base64 校验、畸形行丢弃、按 rows 分桶聚合。

---

## 4. 需要什么才能采 & D1 收益上限框架

### 4.1 采集条件、时长与窗口

- **不能只改 env/config 不重启**：没有可动态打开的开关；内置 `--enable-return-routed-experts` 既需重启又与生产 sink rejection 冲突（§2.3）。必须**新代码**；窗口版可只挂 `model_runner.py` overlay（无镜像构建），或把 patch 进入下一次镜像构建（更晚）。
- **窗口最小步骤**（由集群研发/worker 执行，owner 批准 hold/window；需重启生产，所以必须窗口）：
  1. 离线（本机，约 1–2 h）：写 overlay `model_runner.py`（加 `RouteStatsSampler` + 两处接线）、arm config（`extends` 生产 `tp4-switched`，mounts 1 个 overlay 文件 + env `SPARK_DS41F_ROUTE_STATS=1`, `EVERY=25/50`, `FULL=0`）、brief/checker（复用 `experiments/2026-12-16-copy31-release` 的 stop/boot/restore 块）；用 `parse_route_stats.py` 自测、静态 `py_compile`/AST 检查“env 未设无副作用”。
  2. 窗口（约 75–105 min）：hold → drain/stop 生产（12-16 实测 13 s）→ overlay arm 启动 + boot gate（12-16 窗口实测生产形状启动 **1 分 47 秒–2 分 03 秒**，含 gate）→ **serve 真实生产流量 60–90 min**（同一 IP/端口，无需改客户端）→ `docker logs spark-ds41f` 存 receipt → 停 arm → `config/cluster.json` 恢复生产（~2–3 min）→ health/doctor/四节点核对（~5 min）→ 删 hold。
  3. 若 owner 不允许用 overlay 服务真实流量：改为在维护窗口用 dev arm 重放/合成工作负载（不是真实流量，但可量 c1/c8/c16 distinct 分布），或把 patch 合入下一次镜像，再在之后的窗口采样。
- **采样多久够**（基于当前 boot 实测）：
  - 9.13 h 生产：`iteration_tokens_total_count=485,317` → **53,156 步/h（14.8 步/s）**；成功请求 3,375（stop 3166 + length 209）→ **6.2 请求/min**；生成 token 3,133,876。请求数到步数里的 prefill chunk 也计入 step，采样器只在 `num_toks<=96` 的 decode 步计数（prefill 大块被 `MAX_ROWS` 跳过）。
  - 2,504 条 10 s `loggers.py:336` 行里的 `Running` 分布：`0:111, 1:582, 2:590, 3:472, 4:333, 5:202, 6:112, 7:51, 8:21, 9:14, 10:10, 11:8, 12:3, 13:2`（≥8 共 58 行 = 2.3%，≥5 共 423 = 16.9%）。当前生产绝大多数步在并发 1–4，8+ 是稀疏尾部。
  - 推荐：**60–90 min 窗口**，`EVERY=25`（≈1,600–2,100 样本，每样本 40 层 → 64k–85k layer-样本；摘要日志 ~17 MB/h），覆盖并发 1–4 充足；但 8+ 在 60 min 内约只有 ~0.8–1.5 min 时间窗，样本量可能仅几十——若 D1 重点看高并发（16 路），把窗口延到 **2–4 h** 或对高并发段把 `EVERY` 降到 `10`（不增加并发出现率，只增采样密度；日志 ~43 MB/h 摘要），并在同一窗口可选加一段**受控合成 c8/c16 distinct-prompt 负载**作对照（单独标注，不算生产流量）。每层每步 40 层都要，层间差异与 D1 层加权都需要。
  - 最少验收：每层 ≥500 样本（当前 60 min `EVERY=25` 满足）；每个 rows 桶（1–16、17–32、33–96）≥100 样本，否则延长窗口/降 EVERY；`counts` 仅在需要精确分位数/复算时短时开 `FULL=1`。
- **验证**：窗口 arm 上对比采样前后 10 s 日志的 `Running`/`Avg generation throughput` 与 `vllm:iteration_tokens_total_count` 步频，确认 <1% 漂移；采集日志只含 `[route_stats]` 行与正常日志，无异常报错；恢复后 `doctor --live` + health 200 + 四节点一致。

### 4.2 D1（17–32 行 MoE down 专用内核）收益上限推断框架

**已核事实（出处）：**

| 事实 | 出处 |
| --- | --- |
| 11-30 步长扫描（1129 dev arm，16 路）：同 1 条 prompt 69.7 ms；k2 115.0、k4 127.5、k8 130.1、k16 132.7 ms；4 条不同 prompt 后饱和；8 路 context 32K 仅 +12–14 ms | `experiments/2026-11-30-step-scaling/README.md:1-12, 52-68`（表格行 `a-k1` 等） |
| 12-01 profile：MoE grouped GEMM 每步 **86 次 launch**（43 个 MoE 层 × gate_up+down 两个 GEMM；40 target + 3 draft），c16 不同 prompt 101.096 ms/步，step 130.52 ms；lockstep 18.43 ms（step 47.3 ms）；drift 45.38–55 ms（step 81.4 ms）；其余 kernel 家族变化 <0.6 ms | `experiments/2026-12-01-profile/README.md:12-21, 119-137, 160-176` |
| 16 行 MoE decode tile 固定：`decode_block_M=16`；只有 `rows*topk >= 16*384=6144`（rows≥1024）才升 32 行；每个 expert 的路由 pad 到 16 的倍数，tile 数 = `Σ ceil(c_e/16)`；decode/CUDA graph ≤96 rows 永远 16 行 | `0665` patch；容器 `moe.py:156, 566-572, 1998, 2224-2237` |
| 生产参数：40 个 target MoE 层（`num_hidden_layers=40`），drafter 3 层独立 128 专家 3-of-128；max_cudagraph_capture_size 96；`max_num_seqs 16`；DSpark + adaptive verification + copy31 `max_drafts=31`（单请求验证行可达 32 行） | `/hub/DeepSeek-V4.1-Flash-1214/config.json`（`text_config.num_hidden_layers=40`, `dspark_n_routed_experts=128`, `dspark_num_experts_per_tok=3`, `num_nextn_predict_layers=3`）；`docker inspect spark-ds41f .Config.Cmd`；`experiments/2026-12-13-copy31-dead-rows-starvation/README.md`；`dspark.py:66-113` |

**要采的量（按层、按 decode 步、按 rows/并发分层）：**

1. `rows`、`live_rows`（区分 padding；DSpark/copy31 下从 1 到 96 行分桶），以及每步层数 40（target）与可选 drafter 3；
2. 每层每步 `distinct`（命中 expert 数）—— group GEMM 成本随不同 expert 组数增长（profile 的 18→45→101 ms 是「token 多样性/每层 expert 组数」的旁证，但未直接量过路由，[推断]）；
3. 每 expert 路由数分布 `c_e`（直方图 + 可选全 384 数组）与偏斜度（max、p90、top1 share、Gini/CV）；
4. 由分布直接导出的 **D1 目标带**：
   - `T16 = Σ_e ceil(c_e/16)`（当前 16 行 tile 工作量；gate_up 与 down 同 layout）；
   - `B = #{e: 17 ≤ c_e ≤ 32}`（当前各占 2 个 16 行 tile）；
   - `band_route_share = Σ_{e∈band} c_e / total_routes`；
   - 按 layer、按 rows 桶、按实际并发时间段汇总，并给出层间差异。

**上限公式。** 设某步某层（target down）当前 16 行 tile 总时间为 `T_down`，band expert 的 tile 占比 `f_band = 2B / T16`（因为每个 band expert 当前是 2 个 16 行 tile；非 band expert 的 tile 数也计入分母）。D1 若让 17–32 行专家用一个 32 行专用内核替代 2 个 16 行 tile，设 32 行内核与 16 行 tile 的时间比为 `α`（由 kernel microbench 测；理想 α→1，若 α≥2 则无收益，通常 α 应有 1<α<2），则该层 down GEMM 节省比例 ≤ `f_band × (2−α)/2`。整步收益上限：

```
Δstep/step ≤ S_down × f_band × (2−α)/2
```

其中 `S_down` = target MoE down 在步时间中的占比，`f_band` 由采样器测，`α` 由 kernel lab 测。注意：

- **`S_down` 的已知上界：** 当前 profile 只把 86 次 `moe_grouped_fp8_fp4_gemm_kernel` 合计成家族时间（101.1 ms@c16、18.43@lockstep、45.38@drift），没拆分 gate_up/down。86 = 43 层 ×2 GEMM；target down 是其中 40 次（40/86 = 46.5% launches），gate_up 40 次不受 D1 影响，drafter 6 次（3 层×2）也不受影响。若各 launch 时间近似相等，`S_down ≤ (40/86) × grouped_GMM_share` [推断；实际 gate_up N=2×intermediate 与 down N=hidden 的 launch 时间不同，**可用已有 12-01 trace 的 kernel 参数/shape 离线拆分，或 kernel lab 测**]。
  - 用已核事实的代数值：c16 distinct step 130.52 ms 中 grouped GEMM 101.096 ms（77.5%）→ 若按 launch 均分，`S_down ≤ 0.465 × 0.775 = 36.0%`；lockstep step 47.3 ms 中 18.43 ms（39.0%）→ `S_down ≤ 18.1%`；drift 81.4 ms 中 45.38 ms（55.7%）→ `S_down ≤ 25.9%`（全部 [推断]，仅给量级）。
  - 于是若实测 `f_band` 为 10%：c16 distinct 步的理想上限 ≈ `36%×10%×0.5 = 1.8%`（α=1）或 `0.9%`（α=1.5）；若 `f_band=30%` 则 ≈ 5.4% / 2.7%。若实测 `f_band≈0`（路由均匀分散在数百 expert、每 expert 1–16 行），D1 天花板 ≈0：当前 16 行 tile 已经最优。
- **必须按生产实际分布加权，而不是只看 c16：** lockstep（少量 expert 各 16/32 行，band 可能大）与 16 条不同 prompt（大量 expert 各 1–16 行，band 小）是两个极端；生产中 1–4 并发为主、copy31 单请求可到 17–32 验证行、长上下文，可能落在中间。采样器同时记录 `rows` 与 `b17_32/tiles16` 正是为了按并发/行数分层外推。
- **其它未包含的收益/损失**：若新 32 行内核同时改善 >32 行或 gate_up（超出 D1 范围）另算；若 32 行内核增加权重重复读取/寄存器压力导致 >16 行非 band 情形变慢，则要扣回。判定规则建议：仅当实测 `f_band × S_down × (2−α)/2` 的保守下限超过项目最小 CI 门槛（例如 1% 步时间）才投入 D1；否则把预算移到更高的 MoE 因子（路由分布告诉我们没有 17–32 行瓶颈）。

---

## 5. 结论与最小可行步骤

1. **现在不能不停机采到。** 生产日志/`/metrics`/缓存里无路由数据；代码与 748 补丁里无路由统计 env/开关；唯一内置 `--enable-return-routed-experts` 需要重启、与生产 sink rejection 冲突且内存/响应代价巨大（§1、§2）。
2. **最小可行步骤**：离线写 1 个 `model_runner.py` overlay 采样器（§3.2–3.3，复用 `BaseRouter.capture_fn`，设备 buffer 92 KB + graph 外每 N 步 D2H 统计；解析脚本已备好并自测）→ 一次维护窗口（**约 75–105 min**：2 min 切 arm + 60–90 min 真实生产流量采样，推荐 `EVERY=25–50`、40 层、`FULL=0`，2–4 h 更利于 8+ 并发尾部）→ 2–3 min 恢复生产 + 核验。**不需要新镜像**（overlay）；若要走正式镜像则在下次镜像构建窗口。
3. **谁做**：集群研发/worker 按标准 brief 执行，owner 批准 hold/窗口；本报告仅只读调查与离线脚本，未改生产、未合并、未 push。

---

## 附录：主要只读命令（可复现）

```sh
# 现场/挂载/日志路径/开关
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a 'docker ps --format "{{.Names}} {{.Status}} {{.Image}}"; docker inspect spark-ds41f --format "LogPath={{.LogPath}} Mounts={{json .Mounts}} Cmd={{json .Config.Cmd}} Image={{.Image}} StartedAt={{.State.StartedAt}}"; cat ~/spark-hold.json 2>/dev/null || echo no-hold'
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a 'docker logs spark-ds41f 2>&1 | wc -l; docker logs spark-ds41f 2>&1 | grep -icE "topk_ids|topk_idx|distinct expert|expert_count|route_stats|routing distribution"; docker logs spark-ds41f 2>&1 | grep -oE "\[[a-z_]+\.py:[0-9]+\]" | sort | uniq -c | sort -rn | head -30'
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a 'docker logs spark-ds41f 2>&1 | grep -E "Using MoEPrepare|Using TileLang|GPU KV cache size|kv cache group sizes|Sink detector:" | cut -c1-400'
# /metrics
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a 'curl -s localhost:8000/metrics | grep -iE "expert|rout|moe|topk|group" | head -50; curl -s localhost:8000/metrics | grep -vE "^#" | sed "s/{.*//" | sort -u | wc -l; curl -s localhost:8000/metrics | grep -E "^vllm:(iteration_tokens_total_count|generation_tokens_total|request_success_total|num_preemptions_total)"'
# 生产镜像内只读查代码
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a 'docker exec spark-ds41f grep -rn "enable_return_routed_experts\|RoutedExpertsCapturer\|route_partials\|TileLangGateRouter" /opt/spark-ds41f/candidate/vllm/vllm/ 2>/dev/null | head -60'
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a 'docker exec spark-ds41f sed -n "3950,4010p" /opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py'
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a 'docker exec spark-ds41f sed -n "1975,2005p;2224,2237p" /opt/spark-ds41f/candidate/vllm/vllm/models/deepseek_v4_1/tilelang/moe.py'
# 历史日志/缓存
/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=10 sparkeb1a 'ls -lh /tmp/dadudu-20261213/eng.log; grep -icE "expert|routing|topk_idx|distinct expert|route_stats" /tmp/dadudu-20261213/eng.log; find /home/colin /tmp -maxdepth 5 -type f \( -name "engine.log" -o -name "vllm*.log" -o -name "*engine*.log" \) 2>/dev/null | head -20'
# 本地解析脚本自测
python3 experiments/2026-12-17-routing-sample/scripts/parse_route_stats.py --self-test
```

**未完成/仍缺：** 真实路由分布本身（需要 owner 批窗口后按 §3 执行）；overlay 代码与 arm config 尚未写入/未 boot（按任务硬边界只能出方案与报告）；`S_down` 的 gate_up/down 时间拆分尚未从既有 trace/kernel lab 量出（可在窗口外离线读 12-01 trace 参数或 kernel lab 补测）；parser 只经合成日志自测，未经过真实 `[route_stats]` 日志（该格式尚未有生产实例）。
