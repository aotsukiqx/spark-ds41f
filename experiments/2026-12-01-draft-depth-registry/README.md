# 草稿深度 2/3 起不来的原因：冻结的 TileLang 注册表把置信度校准 kernel 钉在深度 5（只读调研，2026-12-01）

状态：**只读调研**，没有改任何源码、配置或节点；本目录只有这一份报告。
基线：`site/on-main` `2c673b4b4`，生产镜像 `spark-ds41f:1129`（`sha256:e77f2d146d5c`），
vLLM 系列是 `experiments/2026-11-29-site-on-main/vllm/series`（include 上游 candidate-77 的
0001..0871，再加 0872；展开后 745 个补丁，全部存在）。失败记录：
`experiments/2026-11-30-step-attribution/README.md:79-96`，日志
`experiments/2026-11-30-step-attribution/receipts/failed-starts-v2-20261130T124708Z/spark-eb1a.log.txt`。

## 结论

深度 2/3 在本站能起，只需改一处：`vllm/models/deepseek_v4_1/tilelang/confidence.py` 的
`TileLangConfidenceHead.declare_kernels()` 声明校准 kernel 时用了 `declare()` 的默认值
`steps=5`，从不读配置的草稿深度，所以 `(5120, 256, 2)`/`(5120, 256, 3)` 从未被 prepare，
冻结后第一次草稿就抛 `KernelNotPreparedError`。改成读 `speculative_config.num_speculative_tokens`
（1 个文件 +9 −1 行，或 2 个文件 +3 −1 行），其余按深度取 key 的 step kernel 已经跟着配置走。
kernel 是 JIT、缓存在节点 `/cache`，不换 TileLang 命名空间，不触发 20 分钟冷编；筛选可用
overlay 挂载这一个文件在 1129 上做，无需建镜像（晋升时才要）。每个深度第一次启动多约 1 分钟
（约 18 个新 kernel 编译 + 一次 warm-index 重建），之后回到 80–90 s。两臂各两 boot、三 suite 的
窗口约 90 分钟。吞吐是否赚取决于草稿迭代占投机路径 62 ms 的份额（c16：深度 3 需 ≥33%，深度 2 需 ≥49%，
不计验证行节省），只有实测能定。

## 1. 冻结注册表是什么、在哪构建

### 机制

- **引入补丁**：`0157-Kernel-preparation-compile-declared-kernels-before-a.patch`
  （`experiments/2026-10-17-r6u/vllm/`，2026-10-17）。它加了
  `vllm/models/deepseek_v4_1/tilelang/prepare.py`（`prepare_declared`、`freeze`）并在
  `gpu_worker.py::_prepare_kernels` 里冻结 TileLang kernel cache：prepare 之后任何未声明的调用
  在每个 rank 上同样地按名字报错，而不是在分布式 forward 里编译。`0158` 加了
  `declare_modules`（遍历已加载模块的 `declare_kernels()`/`declare_layer_kernels()`），
  `0167` 让声明在 `set_current_vllm_config(self.vllm_config)` 下跑，`0168` 加
  `release_host_memory`。之后 `0839`（candidate-64）加内容寻址的 warm index，`0847` 把 step kernel
  也接进 warm index，`0848` 把 654 个声明剪到 513 个。
- **报错点**在 TileLang 自己：`tilelang/jit/__init__.py:842`（日志 `:868-870`），vLLM 的
  `prepare.freeze()`（`prepare.py:593-597`）调用 `tilelang.cache.freeze`。本仓库的 TileLang 系列
  （`patches/tilelang/series`，4 个补丁）不含它，它是上游 TileLang 0.1.16 的 API（锁
  `experiments/2026-11-29-site-on-main/upstreams.lock.json`：tilelang `640fdcae…`）。
- **启动序列**（`gpu_worker.py::_prepare_kernels`，各 hunk 见 0157/0158/0160/0167/0168/0494；
  1129 里该函数在 `gpu_worker.py:2188` 附近打日志）：

  ```python
  self._set_startup_phase("preparing kernels")
  with set_current_vllm_config(self.vllm_config):
      speculator = getattr(self.model_runner, "speculator", None)
      with registry.activate():
          prepare.declare_modules(self.model_runner.model, getattr(speculator, "model", None))
      tilelang_calls = prepare.prepare_declared(registry)      # 编译/快载全部声明的调用
      with torch.inference_mode():
          prepare.warm_declared(registry)
      ...  # runner 的 step kernel 在这里声明（declare_step_kernels）
      registry.warmup()                                        # Triton + 未 prepare 的 TileLang key
      prepare.release_host_memory()
  if tilelang_calls:
      prepare.freeze("every declared kernel was prepared before memory profiling")
      prepare.bind_declared(registry)
  ```

- **什么时候构建**：全部在 **boot** 时、每个 rank 各自做，在权重加载之后、memory profiling 之前
  （`prepare.py:1-19` 的文档；日志顺序：`Model loading took 71.63 GiB`（`spark-eb1a.log.txt:636`）
  → `TileLang warm index: 323 fast-loaded`（`:641`）→ `156 fast-loaded, 17 compiled/missed in 22.14 s`（`:762`）
  → `Prepared 323 TileLang calls and the registry's other kernels in 24.3 s`（`:796`））。
  镜像里只有 Python 源码和 TileLang 编译器 wheel（`docker/README.md:97-110` 的
  `runtime-tilelang-sparknet` stage），**没有预编译的模型 kernel**；kernel 是 `@tilelang.jit`，
  编译进节点本地的 `TILELANG_CACHE_DIR=/cache/spark-ds41f/jit/tilelang`（日志 `:317`），
  `MAX_JOBS=2`（`:338`）。所以注册表（声明集合）= boot 时由模块枚举；编译 = boot 时 JIT，首次编译后留在节点缓存；
  warm index（`prepare-index-<digest>.json`，`prepare.py:356-367`）= boot 时写、下次直接读。
- **枚举在哪**：没有单一的清单文件。每个拥有者在自己的 `declare_kernels()` 里用
  `prepare.call(kernel, *args)` 声明"调用点会怎么调"（`prepare.py:35-37`），`declare_modules`
  （`prepare.py:140-173`）遍历 `speculator.model.modules()` 收集，`declared_calls`
  （`prepare.py:202-211`）去重，`prepare_declared`（`prepare.py:517-528`）经
  `_prepare_with_warm_index`（`prepare.py:316-514`）编译。行数是 `T.dynamic("rows")`，不进 key。

### 置信度校准 kernel 的形状

`vllm/models/deepseek_v4_1/tilelang/confidence.py`（按系列顺序对 6 个触及它的补丁做 `patch -p1`
重建，行号与 traceback 的 `:271`/`:381`/`:448` 一致）：

- kernel 签名 `dspark_confidence_calibrate_kernel(hidden, rank, steps=5, threads=128)`（`:141-143`）；
  `steps` 是编译期常量：`intercepts: (steps,)`、`features/predictions: (slots, steps)`（`:170-173`），
  `step = m % steps`（`:252`），`intercepts[step]`、`features[slot, step]`（`:253-259`）。每个深度是**另一个 kernel**。
- 启动时 `steps = intercepts.shape[0]`（`:339`），`_calibrate_kernel(width, rank, steps)`（`:381`）
  → `dspark_confidence_calibrate_kernel(hidden, rank, steps)`（`:271`）。`intercepts` 是
  `OnlineAcceptanceEstimator` 的 `(num_speculative_steps,)`（0820 对 `acceptance_estimator.py` 的 hunk），
  `num_speculative_steps` 就是 `num_speculative_tokens`。
- 声明：`declare(hidden, rank, steps=5)`（`:274-283`）声明
  `dspark_confidence_kernel(hidden, rank)` 和 `dspark_confidence_calibrate_kernel(hidden, rank, steps)`；
  head 的 `declare_kernels()` 是 `declare(self.hidden_size, self.markov_rank)`（`:408-409`）——
  **没传 `steps`，恒为 5**。这个默认值来自 0814
  （`experiments/2026-11-16-c60-prefill/vllm/0814-perf-dsv41-optimize-vocab-packing-confidence-head-Mo.patch`，
  patch 行 709-710、828-836），0820 加 margin 时沿用；`kernels.py:184-189`
  `dspark_confidence_head()` 构造 head 时也没有深度可传。单测
  `tests/kernels/test_deepseek_v41_tilelang_confidence.py:210-218`
  `test_declared_as_the_head_calls_it` 把声明钉在 `(HIDDEN, RANK, 5)`。
- **各维含义**：`hidden` = 5120，草稿 head hidden 宽度（测试文件 `:35` "5120-wide head hidden"）；
  `rank` = 256，Markov embedding 宽度；`steps` = 草稿深度。深度 5 声明并请求 `(5120, 256, 5)`；
  深度 1 请求 `(5120, 256, 1)`（日志 `:870`），只声明了 `(5120, 256, 5)`；深度 2、3 会请求
  `(5120, 256, 2)`、`(5120, 256, 3)`，同样未声明。`dspark_confidence_kernel(5120, 256)`（未校准的那条）无深度维，已声明。

### 对照数字怎么读

- 深度 1 那次 boot：模型侧 323 个调用全部从 warm index 快载（`:641`，index `prepare-index-22a58d7b347b9a6d.json`），
  然后 step kernel 173 个里 **17 个 miss、编译 22 s**（`:762`）。这 17 个就是按配置深度取 key 的
  step kernel（见 §2），说明 **step kernel 的声明跟着深度走、置信度 kernel 的声明不跟**。
- 364 那一行不是深度 5 的对照：V3 开了 `VLLM_DS41_LSA=1`，`_prepare_index_provenance`
  （`prepare.py:231-284`）把所有 `VLLM_DS41_*` 环境变量算进 digest，所以它是另一个命名空间、
  一个新 index，41 个 LSA 专属 kernel 第一次编译（294 s，`receipts/boots/v3-lsa.container.log.txt:156`）。
  深度 5、LSA 关的准备数在本仓库的 receipts 里没有（V1 的 start log 没有这一行）；
  [INFERENCE] 因为声明不读深度，应同为 323。

## 2. 深度 2/3 需要的最小改动

### 只需改声明处，不需枚举所有深度

所有按深度取 key 的 TileLang 声明都已经用配置值：

| 声明 | 取值来源 | 位置 |
| --- | --- | --- |
| 块验证 / 分片块验证 | `num_speculative_steps=self.rejection_sampler.num_speculative_steps`，`step_widths=(num_draft_steps, num_speculative_steps)` | `model_runner.py` 的 0420/0820 hunk；`tilelang_rejection.py::register_block_verification`（1310-1334）、`register_shard_block_verification`（2485-2499） |
| 自适应验证 offsets、draft budget | `adaptive_offsets_calls(width)`、`assign_draft_budget_calls(steps)`，`step_widths=(num_draft_steps, num_speculative_steps)` | `model_runner.py` 的 0435/0592 hunk；`tilelang_inputs.py:1232`、`:1376` |
| CopyDrafter | `copy_calls(min_match, lookahead, num_draft_steps, initial)` | `copy_drafts.py::register_warmups`（0585 hunk） |
| greedy/shard 采样、Markov embed、topk drafting、hidden gather | 无深度参数 | `dspark/speculator.py` 的 0426/0820 hunk，`tilelang_sampling.py` |
| DSpark 上下文输入 / join | `context_inputs_key(width, dtype)`，无深度 | `nvidia/dspark.py` 的 0416/0652 hunk |

唯一钉死的是置信度校准 kernel。另外，`_compute_confidence_probs`（0814 hunk）在动态深度截断时
仍按最大深度 `n_spec` 铺满行再调 kernel（`steps = intercepts.shape[0]` 永远是配置的最大深度），
所以**只需声明配置的那一个深度**，不必像方案"枚举 1–5"那样多编 4 个 kernel——后者也与 0848
"剪掉不可达声明"的方向相反。

### 建议补丁（未应用）

**方案 B（最小，1 个文件，+9 −1 行）**：head 声明时读引擎配置，和 `linear.py::_max_rows`、
`mhc.py` 读 `scheduler_config.max_num_batched_tokens` 的做法一致（`_prepare_kernels` 已在
`set_current_vllm_config` 下）。

```python
# vllm/models/deepseek_v4_1/tilelang/confidence.py
def _configured_steps() -> int:
    """The draft depth every launch asks for: the estimator sizes its intercepts
    with the speculative config's num_speculative_tokens. 5 outside an engine."""
    from vllm.config import get_current_vllm_config

    spec = getattr(get_current_vllm_config(), "speculative_config", None)
    return spec.num_speculative_tokens if spec is not None else 5


class TileLangConfidenceHead(DSparkConfidenceHead):
    ...
    def declare_kernels(self) -> None:
        declare(self.hidden_size, self.markov_rank, _configured_steps())
```

`declare(hidden, rank, steps=5)` 本身不动，kernel 测试仍可显式传深度。

**方案 A（更显式，2 个文件，+3 −1 行）**：在 `nvidia/dspark.py::DSparkDeepseekV4Model.__init__`
构造 head 处（它上面两行已在读 `vllm_config.scheduler_config.max_num_seqs`，0574 hunk）加
`self.confidence_head.num_speculative_steps = vllm_config.speculative_config.num_speculative_tokens`，
`declare_kernels` 改成 `declare(self.hidden_size, self.markov_rank, getattr(self, "num_speculative_steps", 5))`。

补丁放进系列：`experiments/2026-11-29-site-on-main/vllm/series` 在 0872 之后追加
（`aotsukiqx/sched-yield` 分支已用 0873 给 scheduler 补丁命名，晋升时需错开编号）。
`bin/spark doctor`、在新鲜 prepared tree 上应用系列、`git diff --check` 按 AGENTS.md 走。

### 需要重建镜像吗？会拉长冷启动吗？

- **筛选不需要建镜像**：源文件在镜像里 `/opt/spark-ds41f/candidate/vllm/vllm/models/deepseek_v4_1/tilelang/confidence.py`，
  可以 overlay 挂载。先例：0820 的 margin 改动就是 dev arm 挂 `confidence.py` 筛的
  （commit `9649db2dc`，`experiments/2026-11-16-c61-decode/tp4-dev.json` 的 `container.mounts`），
  11-30 的 0873 也是在 1129 上 bind mount `scheduler.py`
  （`experiments/2026-11-30-sched-yield-screen/README.md` "The mount took"）。
  arm 用 `extends` + `set.speculative.num_speculative_tokens`（同
  `experiments/2026-11-30-step-attribution/v2-draft1.json`）加 `set.container.mounts`
  （`spark_ds41f/config.py:247-252` 从 `container.mounts` 渲染 `--volume`）。注意 list 型 `set`
  是整体替换，要把 base arm 自己的 `/cache` 挂载带上（`spark_ds41f/candidate.py:2035-2064`
  `overlay_profiles`/`base_mounts` 就是这么拼的）。按 `docs/lab.md:338-339`，挂载文件的 sha256
  先记进 `overlays-<run>.txt`。
- **晋升要建镜像**：vLLM 树变了，"Build once and distribute the same OCI digest to every rank"。
- **不触发 20 分钟冷编**：冷 JIT 命名空间由 TileLang 版本（cache 目录名）、GPU capability 和
  `TILELANG_*`/`VLLM_DS41_*`/`VLLM_L2_PREFETCH_*`/`SPARK_DS41F_*` 环境变量决定
  （`prepare.py:243-263`），这些都不变；`--speculative-config` 不是环境变量，也不进 digest。
  会变的是 prepare-index 的 digest（它哈希 `deepseek_v4_1/` 下每个 `.py` 的字节，`prepare.py:265-283`），
  所以 overlay 后的**第一次** boot 所有调用走一次 `tilelang.prepare()` 重阐述（磁盘缓存仍命中）：
  tp3 上记录是 model 14.46 s + step 6.66 s（`experiments/2026-11-22-boot-pruning-and-trim/README.md:43`），
  本站 [INFERENCE] 与深度 1 那次 24.3 s 同量级。之后每个深度第一次 boot 编它自己的新 kernel：
  1 个校准 kernel + 约 17 个 step kernel（深度 1 的 17 个用了 22 s）。预计每臂第一次 boot
  ≈ 2–2.5 分钟，第二次起 ≈ 80–90 s（V1 +92.7 s、恢复 +82.0 s）。两臂共用一个 index 和磁盘缓存。
  若选"枚举 1–5"，多 4 个校准 kernel 一次性编译（约 1 分钟内），每次 boot 多快载 4 个（毫秒级）。

## 3. 风险

- **确定性**：校准 kernel 一行一个 block，求和顺序固定，`steps` 只改 `m % steps` 的索引和
  `intercepts`/`features` 的步长（`confidence.py:176-259`），每个深度各编一份，无运行期分支；
  wrapper 要求 `rows % steps == 0`（`:358`），`rows = num_reqs × n_spec` 恒成立。贪心 + 块验证下
  草稿深度只改速度不改输出；仍按惯例做 greedy diff 探针（boot-pruning 记录的 "Greedy diffs 0/4"）。
- **在线校准的 warm prior**：`_WARM_MARGIN_CONFIDENCE_INTERCEPTS = (-1.41, -1.79, -2.25, -2.25, -2.23)`
  按位置 0..4 拟合，`reset_for_confidence_head` 取 `priors[i] if i < len(priors) else priors[-1]`，
  深度 2/3 用前 2/3 个，位置 k 的接受率不依赖最大深度，prior 仍适用；但先验曲率是
  `_WARM_PRIOR_CURVATURE * 4.0 / num_speculative_steps`（深度 5 为 32，深度 3 为 53，深度 2 为 80），
  浅深度下在线 IRLS 从 prior 出发更慢。不是正确性问题，记下。
- **内存**：每个深度多 1 个小 kernel 驻留；step kernel 是替换不是叠加，总数不变。编译在
  memory profiling 之前、`MAX_JOBS=2` 下进行，之后 `release_host_memory()`；深度 1 那次就是在
  同一 boot 内编了 17 个后到达 warm-up，没有内存事件。草稿行更少，CUDA graph 只会变小。
  头节点 MemAvailable 下限 18.88 GiB（`experiments/2026-11-30-step-attribution/README.md:119`），
  守卫 5/3 GiB，预计不触；第一次 boot 照常记最低值。
- **自适应验证与 CopyDrafter**：两者按配置深度声明（§2 表），测试
  `tests/v1/spec_decode/test_adaptive_verification.py` 有 steps=1/3/4/5 的用例（没有 2），
  `test_margin_confidence.py`、`test_tilelang_rejection.py`、`test_greedy_verification.py` 只在 5。
  CopyDrafts 约束是 `copy_drafts.max_drafts >= num_speculative_tokens`（0583 hunk），默认 16，
  深度变小只会更松；`num_verification_tokens = max(num_speculative_tokens, 16)` 仍是 16，
  验证块大小不变。**但**深度 1 的 boot 在第一次草稿就死了，深度 ≠ 5 的 warm-up 后半段
  （验证、自适应、copy、graph 捕获）从未跑过；声明都按配置取 key，预期不再报
  `KernelNotPreparedError`，这是 [INFERENCE]，要靠第一次 boot 验证。
- **验证行数可能不随深度降**：自适应验证按存活率剪行，c16 k16 实测只验证 2.28 行、c8 2.44 行
  （`experiments/2026-11-30-step-scaling/README.md:50-61`），已经少于 3；深度 3 省的主要是草稿迭代，
  不是验证行。有 copy 命中的流量上，省下的 DSpark 行可能被 copy 行填回预算，agent 流量
  （接受 1.89/验证 3.40）与 bench 不同。
- **`dspark/speculator.py` 的固定最大深度 reshape**：1107 那个坑（`base_logits.view(num_reqs, n_spec, vocab_size)`，
  `experiments/2026-11-21-draft-depth/README.md`，在分支 `site/spark-eb1a` 的 `db6905668`，不在
  `site/on-main`）在本线已被 0814 处理：`_resolve_active_spec_steps` + `_select_sample_hidden`，
  顺序路径删掉了那行 view，topk 路径改为 `view(num_reqs, active_steps, -1)`
  （`experiments/2026-11-15-dspark-markov-trunc/README.md`，100% bit-exact）。静态
  `num_speculative_tokens: 2` 时 `active_steps == n_spec == 2`，走的就是生产现在的未截断路径。
  那个坑针对的是 `num_speculative_tokens_per_batch_size` 的动态深度；动态路线在本线不建议：
  它保留最大深度 5，校准 kernel 仍是已声明的那条，但 step kernel 只声明了 `num_speculative_steps`
  和 `num_draft_steps` 两个宽度（0592 hunk），宽度 2/3 未声明 [INFERENCE]，且校准 head 仍按 5 行铺满。
- **老结论**（2026-09，更早的栈，trace replay 而非 boot 深度）：`experiments/2026-09-27-dspark-depth5/README.md:65-86`
  记"深度 5 对 code +11-12%，对 reasoning/prose −2-6%；剪行不划算"；`experiments/2026-09-26-dspark-policy/README.md:84-96`
  记深度 5 每步 3.26 token 对深度 3 的 2.72。那是 DSpark 上下文 drafter 之前的数据，只作方向参考。

## 4. 测试与筛选计划

### 单元测试（随补丁）

1. 改 `tests/kernels/test_deepseek_v41_tilelang_confidence.py::test_declared_as_the_head_calls_it`：
   在 `set_current_vllm_config` 下给 `speculative_config.num_speculative_tokens` ∈ {1, 2, 3, 5}
   参数化，断言 `prepare.declared_calls(registry)` 含
   `(dspark_confidence_calibrate_kernel, (HIDDEN, RANK, k), {})`；无配置时仍是 5。
   这个断言不需要 GPU 编译（`declared_calls` 只列 key）。
2. 新增同文件一条：深度 3 下 `prepare_declared` → `freeze()` 后 `_calibrate_kernel(HIDDEN, RANK, 3)`
   可绑定，`(HIDDEN, RANK, 5)` 抛 `KernelNotPreparedError`（镜像
   `experiments/2026-11-21-boot-prepare-warm-index/test_prepare_index.py:83-92` 的写法；SM121）。
3. 回归：`tests/models/test_deepseek_v4_1_prepare.py`（8 条）、
   `tests/v1/worker/test_prepare_kernels.py`（8 条，含
   `test_adaptive_verification_kernels_are_declared_before_the_manager_exists`，`:127-178`）。
   0820 头部的命令：`pytest -q -p deepseek_models tests/kernels/test_deepseek_v41_tilelang_confidence.py
   tests/v1/spec_decode/test_adaptive_verification.py tests/v1/spec_decode/test_margin_confidence.py`。
   在 1129 + overlay 的 side container 里跑（`spark-ds41f-side-container-kernel-screen` 的路子），
   约 2–3 分钟，不动产线。

### 窗口内筛选

- **臂**：`d2.json`、`d3.json`，各 `extends` `experiments/2026-11-29-site-on-main/tp4-switched-dev.json`，
  `set.speculative.num_speculative_tokens` 2 / 3，加 overlay 挂载补丁后的 `confidence.py`；
  其它（`enable_adaptive_verification`、`adaptive_verification_row_cost 0.035`、
  `SPARK_DS41F_DSPARK_DEAD_ROWS_TAU=0.2`、graph ladder 96 行）与 dev arm 一致；
  `bin/spark --cluster-config <arm> render spark-eb1a` 与 dev arm 逐 token 对比，
  差异只能是那两个键（同 `receipts/render-check.txt`）。
- **对照**：dev arm 的已有运行，不重跑（`experiments/2026-11-30-step-scaling/README.md:50-61`；
  `experiments/2026-11-29-site-on-main/README.md:189` 的 single-stream）。无投机底线 V1：
  c16 k16 70.5 ms / 226 tok/s，c16 k1 29.2 ms。
- **运行**：每 boot 三个：c16 k=16（`k16.jsonl`）、c8 k=8（`k8.jsonl`）、single-stream c1
  （`config/suites/single-stream.json`）；Sonar `closed`、temperature 0、256 输出 token、
  新 salt、warm-up 30 s、window 180 s，GPU <60 °C；记录 step ms、tok/step、accepted/verified、TTFT、最低 MemAvailable。
- **预期**（位置存活率 0.715/0.385/0.191/0.096/0.054 之和 1.441；深度 3 保留 2.291/2.441 = 93.9%，
  深度 2 保留 2.100/2.441 = 86.0%）：

  | 运行 | 对照 step / tok·stream⁻¹·step⁻¹ / tok/s | 深度 3 预期 tok·stream⁻¹·step⁻¹ | 深度 3 盈亏平衡 step | 深度 2 预期 | 深度 2 盈亏平衡 step |
  | --- | --- | ---: | ---: | ---: | ---: |
  | c16 k16 | 132.7 ms / 2.24 / 270 | 2.10 | ≤ 124.6 ms（−8.1） | 1.93 | ≤ 114.1 ms（−18.6） |
  | c16 k1 | 69.7 ms / 2.40 / 549 | 2.25 | ≤ 65.4 ms（−4.3） | 2.06 | ≤ 59.9 ms（−9.8） |
  | c8 k8 | 88.9 ms / 2.33 / 210 | 2.19 | ≤ 83.5 ms（−5.4） | 2.00 | ≤ 76.5 ms（−12.4） |
  | c1 | single-stream 87 tok/s（≈2.27 tok/step）；`prose-c1` 26.1 ms | 2.13 | ≤ 24.5 ms（−6.1%） | 1.95 | ≤ 22.4 ms（−14.0%） |

  tok/s = 对照 tok/s × 保留率 × 对照 step / 实测 step。草稿迭代从每步 4.6 降到 ≤3（≈2.8）和 ≤2（≈1.8）；
  验证行从 2.28 降到 ≈2.2 和 ≈1.9。c16 k16 的投机路径成本 62.2 ms（132.7 − 70.5），设草稿迭代占比 f：
  深度 3 省 ≈ 62.2 × f × 0.39，要 ≥ 8.1 ms 需 **f ≥ 0.33**；深度 2 省 ≈ 62.2 × f × 0.61（验证行
  再省不到 1 ms），需 **f ≥ 0.49**。c1 是最可能回归的点（老栈上单流一次草稿迭代约 0.9 ms、一验证行约 6.5 ms），
  深度 3 大致持平、深度 2 偏负；c1 不得回归是硬条件。
- **判定**：c16/c8 tok/s 相对对照区间（c16 平台的 run-to-run 散布 128–133 ms）两 boot 同向，c1 不降，
  greedy diff 0，accepted 按位置的分布符合上表。两臂与对照一起可解
  `step(d) = fixed + D × iters(d) + R × rows(d)`，直接回答 11-30 没分出来的"草稿行 vs 固定部分"。
- **时长**：每臂第一次 boot ≈ 2.5 分钟（index 重建 + 新 kernel），第二次 ≈ 1.5 分钟；每 boot 三运行
  ≈ 13–15 分钟（11-30 两次运行 8–10 分钟）。两臂 × 两 boot ≈ 68 分钟，加 bundle 发布 5、单测 3、
  恢复 3、余量 10：**窗口约 90 分钟**。单 boot 粗筛约 45 分钟。AGENTS.md 要求至少两 boot。

## 方法与局限

- 本机没有 vLLM 源码树；`confidence.py`、`prepare.py`、`kernels.py`、`tilelang_inputs.py`、
  `tilelang_rejection.py`、`tilelang_copy.py`、`tilelang_controls.py`、`vocab.py`、
  `tilelang_sampling.py`、`dspark_context.py`、`columns.py` 和三份测试是用系列里触及该文件的全部
  补丁按顺序 `patch -p1` 重建的（全部 hunk 干净应用，这同时证明序列完整）；上游基线自带的文件
  （`gpu_worker.py`、`model_runner.py`、`speculator.py`、`nvidia/dspark.py`、`acceptance_estimator.py`、
  `adaptive_verification.py`）只读了 hunk，行号以补丁上下文为准。
- 没有 boot、没有 GPU、没有 ssh；"修好后 warm-up 能走完"和"第一次 boot 的时间"是推断，已标 [INFERENCE]。
- 深度 5、LSA 关的准备数、TileLang 单个 kernel 的编译时间没有本站记录。
