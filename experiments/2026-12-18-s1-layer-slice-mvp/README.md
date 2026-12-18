# S1 按层切片 MVP 离线备件（2026-12-18，item 118 实施）

状态：round-5 results recorded at `497078b37f25c42dbed8e035588a4e095798cfe1`（WINDOW_SHA；见 L.7 与 `receipts/round5/`）。

离线准备，未接触任何节点、未 ssh/scp/sftp/rsync、未跑 docker、未开窗口、未建镜像、未 deploy、未 push origin、未建 PR。
基线分支 `fork/site/on-main` = `79bcacbfc6c59f7f27774a30dab8d9dacf708f76`（release 1214-copy31 的 promotion commit），工作分支
`aotsukiqx/s1-layer-slice-mvp`。生产基座 `spark-ds41f:copy31-image-1`（vLLM 0001..0876，748 补丁；1214 权重）。
设计依据：`experiments/2026-12-18-s1-layer-slice-design/README.md` @ `aotsukiqx/s1-layer-slice-design` `69420cf91e`。
S2 的 0882 **不在** S1 序列里；S1 自己的序列从 copy31 打，只加 0883。

## 目录内容

| 文件 | 是什么 |
| --- | --- |
| `vllm/series`, `vllm/0883-prefill-layer-weave-cut20.patch` | 新 vLLM 系列：`include ../../2026-12-16-copy31-image/vllm/series` + 0883（S1 MVP，默认关）。749 补丁：13 文件 +2202/-5（含 10 个新 CPU 测试，新文件 `prefill_weave.py`）。`git apply --check` 在 0876 head `27b970e7f23a` 上干净通过。 |
| `upstreams.lock.json` | 以 `releases/spark-ds41f-1214-copy31/upstreams.lock.json` 为底，只改 `captured_at`/`updated_at`(2026-12-18)、`source_manifest`、`sources.vllm` 的 `patch_series`/`patch_count`(749)/`patch_head`/`expected_tree`；`generated_from_baseline` 保持 `2026-12-16-spark-ds41f-1214-copy31`。 |
| `source.json` | 候选 source manifest：copy31 清单 + `candidate=s1-layer-slice-mvp`、`added_patches`、`patch_series`/`patch_count`/`patch_head`/`expected_tree`/`patchset_sha256`。 |
| `tp4-switched-s1-weave.json` | 候选镜像臂（**本窗口不建不使用**，留给后续候选窗口）：生产 `tp4-switched-eb1a` 配方，镜像 `spark-ds41f:s1-weave-1`，五棵树 `expected_labels`（vllm=`a904dc0174fd…`），`upstreams_config` 指本目录锁，环境 `SPARK_DS41F_PREFILL_LAYER_SLICES=20`。 |
| `tp4-switched-control-dev.json` | 探针窗口同日对照 dev 臂：生产配方 + `VLLM_SERVER_DEV_MODE=1`；无 overlay、无 weave 变量。 |
| `tp4-switched-s1-weave-dev.json` | overlay 探针臂（**E1–E4 窗口用**）：生产镜像 `spark-ds41f:copy31-image-1` + `screen/` 12 文件 bind-mount 覆盖 `/opt/spark-ds41f/candidate/vllm/`（候选补丁的干净内容）+ `VLLM_SERVER_DEV_MODE=1` + `SPARK_DS41F_PREFILL_LAYER_SLICES=20`。不建镜像。 |
| `tp4-switched-s1-weave-probe-dev.json` | 探针窗口**带探针插桩**的 overlay 臂：13 个 bind-mount（`screen/` 8 个 + `probe_screen/` 5 个）+ 上面两变量 + `SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`。 |
| `tp4-switched-s1-weave-noe1-dev.json` | E1 关 overlay 臂（第 5 轮分支修正新增，仅 5.2 长提示词崩溃分支用）：extends probe 臂，只在 `set.environment` 顶层加 `SPARK_DS41F_WEAVE_PROBE_E1=0`；render 对 probe 只差一个 `--env SPARK_DS41F_WEAVE_PROBE_E1=0`，离线 `doctor` rc=0。用于 5.2b Boot B′ 与 5.4b 重复。 |
| `tp4-switched-s1-weave-diag-dev.json` | 诊断 overlay 臂（第 5 轮新增，仅 5.2b 也崩分支用）：与 probe 臂逐项相同 + `CUDA_LAUNCH_BLOCKING=1` + `SPARK_DS41F_WEAVE_PROBE_E1=0`；render 对 probe 只差这两个 env（1 个 `CUDA_LAUNCH_BLOCKING=1`、1 个 `SPARK_DS41F_WEAVE_PROBE_E1=0`、2 个 `--env`），离线 `doctor` rc=0。 |
| `screen/` | 12 个与锁定树（0001..0883，tree `a904dc0174fdd7330db872731d557cb947db6680`）逐字节相同的挂载副本（`cmp` 通过）。 |
| `probe_screen/` | 探针窗口专用 overlay 变体：`model.py`、`prefill_weave.py`、`model_runner.py`、`core.py`、新 `weave_probe.py`（E1–E4 CUDA event / 参考前向 / 缓冲快照插桩，仅探针臂挂载，**不属于 0883 补丁与锁**）。第 5 轮起 `e3_layers` 每层 append+flush（每行带 `rows`，缺层即崩溃点），并新增 `e3_phases` 阶段标记；`SPARK_DS41F_WEAVE_PROBE_E1=0` 时跳过 E1 参考前向与磁盘 Engram 重暂存，写 `e1_skipped`，`_finish_weave_prefill` 因 `weave.probe_ref is None` 跳过最终 `tensor_compare`。 |
| `scripts/boot-arm.sh`, `scripts/boot-gate.sh` | 启动 + 启动门：Engram 8/8/0/0、1214 模型、镜像 tag/同 ID、profile、复制 31 七开关、tier 8192、dev 行、threshold 16288 / batched 16384、**weave/probe 环境值、overlay bind 数、weave 启动日志行**。 |
| `scripts/weave_probe_driver.py`, `scripts/weave_probe_report.py` | 探针 HTTP 负载驱动（4 路 greedy 240 token 解码 + 1.5 s 后 ~26K token 长提示词）和 E1–E4 报告器（PASS/FAIL + E3 INFO；E1 关时 `e1_skipped` 报 INFO 并跳过 E1 比较，仍要求 E2/E3/E4 与 8192 行逐层 `e3_layers`）。 |
| `scripts/brief_check.py` | 任务书离线检查器：所有 sh 块/heredoc `bash -n`、PY heredoc 编译、stdin 命令 `</dev/null`、20 个 sha256 pin、stop gate 4 例、boot gate 14 例、report 合成 PASS + E1-off PASS + 5 个突变、6 臂 render/doctor、锁/指纹/时间表（124；三分支 72/92/82）、probe_screen 类归属 AST 检查、§6 前失败取证块、5.2b/5.3（含 E1=0 env）/§12 tee/`should_compare` 静态检查。 |
| `window-brief.md` | 探针窗口任务书（只探针不升，无镜像构建；三分支：正常 72 分钟、E1 崩·B′ 过 92 分钟、B′ 也崩 82 分钟，表列合计 124，硬线默认 120 分钟）：§0 硬门/STOP/取证优先、§1 预检、§2 hold/停产、§3 relay、§4 dev 挂载检查、§5 分支启动（5.1 control、5.2 probe B、5.2b E1 关 B′、5.3 诊断、5.4 probe C、5.4b E1 关 C′；5.5 报告按分支）、§5.6 失败取证、§6 恢复、§7 回执。 |

## A. MVP 实现（vLLM 0001..0883 树）

### 1. 开关与语义

- **开关**：`SPARK_DS41F_PREFILL_LAYER_SLICES`（`scheduler.py:193,982-1010`，启动时读一次）。
  - unset / 空 / `"0"` → 关闭，**不打印日志、不改任何调度/执行路径**。
  - `"20"` → 开启，`_weave_slices=((0,20),(20,40))`，启动打一行
    `prefill layer weave: cuts=20 slices=0-20,20-40 (...)`。
  - 其他值（`10`、`20,30`、`abc`）warn 后关闭（MVP 只实现 CED 边界 20）。切点不在
    `(0,num_hidden_layers)`、PP>1、LoRA、DP>1、ubatching/DBO、KV/EC connector、encoder-decoder 也在 init 关闭并 warn；
    v1 model runner 由 `weave_pending_split()` 动态关闭（`create_scheduler` 测试后设 use_v2，故不在 init 判）。
- **调度器**（`scheduler.py`）：
  - `schedule()`（1442-1448）在 weave 开启、未 throttle、`weave_pending_split()` 真时调用
    `_schedule_impl(weave_prefill_only=True)`；否则原参数原路径。
  - `_schedule_impl` 加 keyword-only `weave_prefill_only` / `weave_decode_only`：
    - prefill-only 步的 running pass 跳过 decode（1787-1791），waiting pass 仍只排 prefill；若最终没排到任何 prefill
      则回退正常 decode 调度（2917-2922），不产生空转死锁。0873 的 chunk 边界/对齐不变（decode 仍计入
      `num_runnable_decodes`）。输出写 `weave_slices`、`weave_paused_req_ids` 并设 `_weave_paused_req_ids`
      （3181-3185）；`update_from_output` 处理完该 prefill 步后清空（4530-4533）。
    - `schedule_weave_decode(paused_prefill)`（1450-1463）：置 `_weave_paused_req_ids`，`_schedule_impl(weave_decode_only=True)`：
      running pass 只排非 prefill、非 paused 的请求（1778-1786），waiting admission 关闭（2210-2215），
      输出 `weave_decode_only=True`。paused prefill 即使刚完成 prompt（`is_prefill_chunk=False`）也不会被排。
    - weave 开启时禁用 0751 的 K=2 stall interleave（1591-1613），由切片边界接管插步；
      `_request_is_runnable_decode` 排除 paused；`_preempt_request`/`_free_request` 清 paused。
  - `output.py:571-581` 新增 `SchedulerOutput.weave_slices / weave_paused_req_ids / weave_decode_only`（默认 None/False）。
- **Engine core**（`core.py`）：
  - `step()`（780-790）与 `step_with_batch_queue()`（1005-1019）遇到 `weave_slices` 走 `_run_weave_step`（870-910）：
    `execute_weave_slice(0-20)` →（若 `has_runnable_decodes(excluding=paused)`）一次 `schedule_weave_decode` + 正常
    execute/sample/update 子步 → `execute_weave_slice(20-40,last=True)` → 取 grammar、`sample_tokens` 一次、
    `update_from_output` 一次。每个 slice/decode 子步同步等完再下一步（MVP 先正确后优化）。
  - `step_with_batch_queue` 在 weave 步前 `_drain_batch_queue_for_weave`（911-939）等完已排队的 async 批次，
    合并 `EngineCoreOutputs`（813-837），保证 update 顺序与串行执行顺序一致。
  - `_execute_step_sync`（839-861）是 decode 子步的同步正常路径。
  - executor RPC：`Executor/ MultiprocExecutor/UniProcExecutor.execute_weave_slice`、`Worker/WorkerWrapperBase.execute_weave_slice`
    （worker_base.py、gpu_worker.py、executor/*.py），返回 None，不走 `LayerProgress` 回复（late admission 不悬挂）。
- **Model runner**（`model_runner.py`）：
  - `execute_model` 新参数 `weave_slice=(start,end,index,last)`：slice 0 走原有请求状态更新 / `prepare_inputs` /
    `prepare_attn` / `model_inputs` 构建，在 model 前向处分支到 `_start_weave_slice`（4813-5026）：克隆私有
    `model_inputs`（`input_ids`/`positions`/`lookback_token_ids`/`ced_indices`）、私有 `InputBatch`、私有
    `attn_metadata`（含 CED `decoder`/`swa_replay_start`/`routing_mask`）、私有 `slot_mappings_by_layer` +
    `slot_mappings`，保存 `PrefillWeaveState`，调 `inner.forward_prefill_slice(start=0,end=20,is_last=False)`。
  - slice >0 在函数开头直接走 `_resume_weave_slice`（4931-4969）：恢复 Engram hash 平面快照，用私有 metadata/slot
    mappings 进新 forward context，调 `forward_prefill_slice(state=...)`；末片 `_finish_weave_prefill`（4971-5019）
    恢复 `_step_draft_steps`/`_dead_row_cut`/`_last_batch_cg_mode` 等浅状态并填 `self.execute_model_state`，随后原
    `sample_tokens` 不变。前后片在 CUDA 上 `current_stream().synchronize()`（保证 S2 墙钟语义与片间串行）。
  - weave 要求 eager prefill（`cg_mode == NONE`，即生产 FULL_DECODE_ONLY）、PP=1、`NO_OP_KV_CONNECTOR`、`NO_OP_EC_CONNECTOR`、
    无 ubatch runner/DBO（`validate_weave_runtime` 预检；两个 NO_OP 是实例而非 None）；否则明确 RuntimeError。
  - `model_state.py:319-336` `DeepseekV41ModelState.clone_metadata_for_weave` 做 CED 元数据/槽位的私有克隆（共享引用
    保持共享，节省重复 clone）。
  - `prefill_weave.py`：`PrefillWeaveState`、`clone_tensor_tree`、`clone_input_batch`、`clone_prefill_private`、
    `find_slice_model`、`validate_weave_runtime`。
- **模型**（`model.py:74-103, 1428-2041`）：
  - 原 `forward()` **一字未动**（默认/单次前向保持 copy31 行为）。
  - 新增 `PrefillSliceState` 与 `forward_prefill_slice`：`_prefill_slice_setup`（embedding/SP/Engram hash/GLP/aux setup）→
    `_prefill_slice_layers(start,end)`（逐层 loop 的 CED 边界/encoder_only/aux/Engram 回调/GLP）→ `_prefill_slice_finalize`
    （collapse/norm/SP gather/CED scatter/aux/sink columns）。片尾显式 `wait_sinkhorn`（cuda）+ `l2_prefetch.join()`，
    `kernels.async_sinkhorn` 包每片；`encoder_only` 提前返回只在含层 20 的片发生。
  - 强制切点 20（`ced_decoder_start`）：其他切点 RuntimeError。

### 2. 共享状态逐项隔离（设计 §4.2）

| 状态 | MVP 处理 |
| --- | --- |
| `topk_indices_buffer` [max_tokens,512] int32 | 切点 20 保证编码源/复用（层 2/8/14 与 15–19）全在片 0、解码源/复用（20/24/28/32/36）全在片 1；片间 decode 覆盖前缀行不被后续 prefill 读。模型切片入口强制 `slice_start==20==ced_decoder_start`。 |
| `_candidates` / `_candidate_lens` | candidate 源层 20 与 ratio-1 复用层均同一片 1；片 1 从层 20 开始先写后读，无跨片复用。 |
| CED metadata / `ced_indices` / `swa_replay_start` / `decoder` / `routing_mask` | slice 0 后由 `clone_metadata_for_weave` 克隆 `DeepseekV41Metadata`（嵌套 `decoder` 一起）、`model_inputs["ced_indices"]` 克隆；`encoder_only` 在 setup 时捕获进 `PrefillSliceState`，slice 1 不再读 `model_state.ced_state` 或 `model._ced_encoder_only`；`CEDState.indices`/builder staging arrays 被 decode 子步重写也不影响私有 clone。 |
| Engram 暂存 | `_pending_engram_stage/prefetch` 存入 `PrefillSliceState`，片间清空模型属性、恢复片前恢复；slice 0 后对 `prepared_engram_hashes` 做快照，slice 1 前 `copy_` 恢复（磁盘 Engram 行由 `prepare_disk_engram` 在片前重新 staging 的原路径仍在；默认切点 20 时 Engram 层 1/14 全在片 0 已消费）。 |
| 输入/注意力元数据缓冲 | 私有 clone：`model_inputs` 的 `input_ids`/`positions`/`lookback_token_ids`/`ced_indices`（`inputs_embeds` 只在 slice 0 setup 消费，不克隆，省 80 MiB/块）、`InputBatch` 全部 tensor view 与 host 数组、全部 `attn_metadata`（含 builder 持久数组）、`slot_mappings_by_layer`、`slot_mappings`、`is_padding`、`dp_sync`。decode 子步重写 `self.input_buffers`/builder/`block_tables.slot_mappings` 不影响片 1。 |
| late-admission 事件 | weave slice 的 `execute_weave_slice` 在 worker/model_runner 返回 None，不调用 `layer_progress.reply()`；engine weave driver 同步等每个 RPC，不走 batch_queue 的 `batch_queue[0][2].result()`；decode 子步正常返回（`LayerProgress` 事件照常 record 但不悬挂）。 |
| SP 路径 / mHC async sinkhorn / l2 prefetch | `SPRows` 对象与 rank-local carry 存入 `PrefillSliceState`；片尾 `kernels.wait_sinkhorn`（若 residual CUDA）与 `l2_prefetch.join()`；`kernels.async_sinkhorn(use_async_sinkhorn)` 包每片。 |
| `ExecuteModelState` 单槽 | weave 期间使用独立 `self.prefill_weave_state`；decode 子步正常占用/清空 `execute_model_state`；末片才构造 `execute_model_state` 给 prefill 的 `sample_tokens`。 |
| async 占位 | prefill 步仍走 `AsyncScheduler._update_after_schedule`（末块照常加 placeholder/spec 占位）；decode 子步走 `schedule_weave_decode` 正常占位更新；paused prefill 不在子步 `num_scheduled_tokens` 中，不被更新；prefill `update_from_output` 只一次。 |
| 0751 K=2 interleave / 0873 chunk 网格 | weave 开启时禁用 `_prefill_decode_interleave_remaining` 触发与 `interleave_decode_due`；prefill-only 步仍用原 chunk 边界/对齐（8192 网格）和 `num_runnable_decodes`。 |
| S2 deadline (0882) | 不在本系列；weave decode 子步无 deadline 路径；`SPARK_DS41F_DECODE_DEADLINE_MS=96` 下行为不变（测试钉住）。 |

### 3. 默认关时「行为不变」的论证

- `_weave_enabled` 默认 False：`schedule()` 只多一次 `weave_pending_split()` 调用（立即返回 False）；`_schedule_impl`
  的 `weave_prefill_only/weave_decode_only` 默认 False，所有新分支不进入；`_request_is_runnable_decode` 多查空集合；
  engine/runner 只在 `scheduler_output.weave_slices is not None` / `weave_slice is not None` 时进入新路径；
  `DeepseekV4Model.forward` 未改；`DeepseekV41ModelState` 仅新增未调用方法；output 新字段有默认值；
  `config/release-tests.json` 175 个 gate 文件不变，新测试扩在已在 gate 的 `tests/v1/core/test_prefill_yield.py`。
- 测试钉住：未设/空/`"0"`/`" "` 四种 off 值下同一场景的 mixed 步 `{"dec":6,"long":100}`、`weave_slices is None`，
  并用旧测试 38 例回归。

## B. 补丁与 CPU 状态机测试（E5）

补丁 `vllm/0883-prefill-layer-weave-cut20.patch` 改动文件与行（锁定树 0001..0883 tree `a904dc0174fdd7330db872731d557cb947db6680`）：

| 文件 | 增量 | 内容摘要 |
| --- | ---: | --- |
| `vllm/v1/core/sched/output.py` | +11 | `weave_slices` / `weave_paused_req_ids` / `weave_decode_only` 字段（571-581） |
| `vllm/v1/core/sched/scheduler.py` | +210/-4 | 开关解析/资格检查（193,580-630,982-1010）、`has_runnable_decodes`/`weave_pending_split`（1021-1051）、`schedule`/`schedule_weave_decode`/`_schedule_impl`（1442-1471）、prefill-only/decode-only 过滤、0751 禁用、输出标记、paused 清理 |
| `vllm/v1/engine/core.py` | +154 | `step`/`step_with_batch_queue` weave 分支、`_merge_engine_outputs`、`_execute_step_sync`、`_run_weave_slice`、`_run_weave_step`、`_drain_batch_queue_for_weave` |
| `vllm/v1/executor/abstract.py` | +16 | `Executor.execute_weave_slice` |
| `vllm/v1/executor/multiproc_executor.py` | +19 | `MultiprocExecutor.execute_weave_slice`（unique_reply_rank + timeout + connectors） |
| `vllm/v1/executor/uniproc_executor.py` | +16 | `UniProcExecutor.execute_weave_slice` |
| `vllm/v1/worker/worker_base.py` | +25 | `WorkerBase`/`WorkerWrapperBase.execute_weave_slice`（slice 0 应用 mm cache） |
| `vllm/v1/worker/gpu_worker.py` | +16 | `Worker.execute_weave_slice`（roce guard） |
| `vllm/v1/worker/gpu/model_runner.py` | +296/-1 | `execute_model(weave_slice=)`、`_weave_forward_context`、`_snapshot/_restore_engram_hashes`、`_start_weave_slice`（4814-5026，`validate_weave_runtime` 守卫 4845-4851）、`_resume_weave_slice`、`_finish_weave_prefill`、`execute_weave_slice`；weave 步快照/恢复共享 `_sink_decoding` 掩码 |
| `vllm/models/deepseek_v4_1/prefill_weave.py` | +205（新） | `PrefillWeaveState`（含 `sink_decoding` 与 `capture/restore_sink_decoding`）、`clone_tensor_tree`、`clone_input_batch`、`clone_prefill_private`、`find_slice_model`、`validate_weave_runtime` |
| `vllm/models/deepseek_v4_1/nvidia/model.py` | +642 | `PrefillSliceState`、`_prefill_slice_setup`、`_prefill_slice_layers`、`_prefill_slice_finalize`、`forward_prefill_slice`（原 `forward` 未动） |
| `vllm/models/deepseek_v4_1/nvidia/model_state.py` | +19 | `clone_metadata_for_weave` |
| `tests/v1/core/test_prefill_yield.py` | +574 | 10 个新测试：off 步网格不变、env/资格、prefill-only+暂停末块+decode-only 不 admit、S2 deadline env 无影响、engine weave 序列（fake executor timeline）、metadata clone 共享/私有、`validate_weave_runtime` 预检接受 no-op KV/EC + 无 DBO、拒绝 Active/dummy EC/KV 或 ubatch runner、sink-rejection 下 prompt 完成步的 placeholder 非负（1/4 个 decode 请求参数化） |

CPU 测试（`VLLM_PLATFORM=cpu`，按 skill 建 `.work/venvu` + `.work/shim`，已删）：

```
48 passed, 2 warnings in 6.67s
```

（`tests/v1/core/test_prefill_yield.py tests/v1/core/test_aligned_prefill_chunks.py -q -p no:cacheprovider`；旧 38 + 新 10。）

引擎 weave 序列断言原文（fake executor + 真实 scheduler，`test_weave_engine_drives_slice_decode_slice_sample_then_updates`）：

```
("slice", 0, 20, 0, False, ("long",)),
("execute", ("dec",), True),
("sample", ("dec",)),
("update", ("dec",), True, False),
("slice", 20, 40, 1, True, ("long",)),
("sample", ("long",)),
("update", ("long",), False, True)
```

**咬人证明**：把 12 个改动的 vLLM 文件换回 copy31 head（0876）并删 `prefill_weave.py`、保留新测试，跑
`test_prefill_yield.py`：`10 failed, 30 passed, 2 warnings in 5.25s`（旧 weave 合约缺失 + prefill_weave 模块缺失）。
旧 0883 的 `prefill_weave.py`/`model_runner.py` 换回（其余新树不动）跑新测试：`2 failed`，均为
`vllm/v1/core/sched/async_scheduler.py:100: AssertionError`（`assert request.num_output_placeholders >= 0`）；
新树 48 passed。

`git apply --check` 在 `27b970e7f23a…` 独立 worktree：`applies cleanly after 0876`。

## C. 锁/臂/配置与离线验证

- 锁定树：`bin/spark --cluster-config experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave.json build prepare --lock --only vllm`
  （离线，重锁并准备 prepared 目录）输出：`preparing .work/build/vllm-19f2c20ed4d6-54c7a1fb` /
  `vllm: prepared 7608d714a267 (tree a904dc0174fd)` /
  `partial preparation; run bin/spark build prepare for the complete inputs`，rc=0。
  `HEAD=7608d714a267f37c8e32dcfedde28dd8c4e88bc2`，`HEAD^{tree}=a904dc0174fdd7330db872731d557cb947db6680`，
  `patchset_sha256=4248ac0dde54b9f05412075a20f6b18ae4f4d7ba03327f02d05fe65231402afa`。
- `config/site.json` 与 `config/nodes-switched.local.json` 从本机项目拷贝做离线 render/doctor/prepare，**用完已删**。
- `render spark-eb1a` 对生产 shape（`config/cluster.json --shape tp4-switched-eb1a`）的 token 差：
  - `tp4-switched-control-dev.json`：仅 `VLLM_SERVER_DEV_MODE=1` + 1 个 `--env`。
  - `tp4-switched-s1-weave.json`：仅镜像 `spark-ds41f:copy31-image-1`↔`spark-ds41f:s1-weave-1`、
    `SPARK_DS41F_PREFILL_LAYER_SLICES=20` + 1 个 `--env`。
  - `tp4-switched-s1-weave-dev.json` 对 control-dev：仅 12 个 bind-mount（24 token）+ `SPARK_DS41F_PREFILL_LAYER_SLICES=20` + 1 个 `--env`。
  - `tp4-switched-s1-weave-probe-dev.json` 对 control-dev：仅 13 个 bind-mount（26 token）+ weave/probe 两个 env + 2 个 `--env`。
- `doctor` 离线（PATH 最前 ssh 拒绝桩，attempts=0）：control-dev `configuration OK with 15 warnings`；
  s1-weave-dev `configuration OK with 16 warnings`；s1-weave-probe-dev `configuration OK with 17 warnings`；
  s1-weave `configuration OK`（均 rc=0）。
- `brief_check.py`（含拒绝桩，运行 142 个 PASS）：`all checks passed`，`refusing stubs: 0 calls`。覆盖 20 个 sh 块 +
  heredoc `bash -n` / PY 编译、全 stdin 行 `<dev/null`、3 条 boot-arm / 3 驱动 / 1 报告命令、0 sudo、3 条白名单
  `--apply`、§6 weave-probe 清理块静态检查（宿主 rm + 恢复后容器 docker exec）、18 个 sha256 pin、stop gate 4 例（drained rc0、busy/partial rc2 不停产、stopped 跳过）、boot gate 12 例
  （good control/probe rc0；reused_false rc3；wrong image rc5；missing dev rc6；wrong threshold rc8；wrong weave/probe
  env rc9；wrong binds/probe sources rc10；missing weave log rc11；not running rc7）、report 合成 PASS + 4 突变 FAIL、
  锁差异（仅 7 个预期字段）、`patchset_sha256`、749 补丁以 0883 结束、无 0882、gate 175 文件不变、screen 12 文件与
  锁定树逐字节相同、probe_screen 类归属 AST 检查、render/doctor、时间表 72 分钟/硬线 120。

## D. GPU 探针与窗口任务书（E1–E4）

- 探针**不建镜像**：`tp4-switched-s1-weave-probe-dev.json` 把 `screen/` 8 个文件 + `probe_screen/` 5 个文件挂到
  `/opt/spark-ds41f/candidate/vllm/`（镜像 PYTHONPATH 首项），env 开 weave 与 `SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`。
- `probe_screen` 的插桩（仅探针臂，rank 0 写 JSONL 到 `/cache/weave-probe`）：
  - `weave_probe.py`：`e3_steps`（weave slice / weave_decode / 普通步 CUDA event ms）、`e3_layers`（每层 CUDA ms）、
    `e3_prepare_global_kv`（层 20 全行 KV 投影 ms）、`e1_compare`（单次 `forward` 参考 vs 两片结果逐位比较）、
    `e2_buffers`（decode 子步前后共享 buffer 变化 vs 私有 clone 不变）、`e2_decode_substep`（子步采样 token）、
    `e4_slices`（eager 模式/指针分离/layer_progress）、`e4_sequence`（slice→decode→slice 序列）。
  - E1：首个 encoder-only woven 块与首个 final woven 块在 slice 0 前跑一次单次 `forward`（保存/恢复 Engram 暂存，
    disk Engram 重新 `prepare_disk_engram` staging），末片逐位比较 hidden/aux hidden。
  - E2：Boot B/C 两次 probe 启动在真实 4 路 FULL graph + DSpark decode 子步下重复；`weave_probe_report.py` 比较
    control（Boot A）vs weave（Boot B）vs 重复（Boot C）的 greedy 响应内容哈希/usage，并检查子步缓冲隔离与
    slice→decode→slice 序列。
  - E3：`0-9/10-19/20-29/30-39` 层和、层 20 `prepare_global_kv`(8192) ms、weave slice / weave_decode FULL 子步 ms。
  - E4：slice cg_mode 必须 NONE、decode 子步 FULL、私有/共享指针不相等、`late_admission=True`、驱动前后
    `Capturing CUDA graphs` 计数不变（任务书门）；`LayerProgress` 不回复 slice。
- 任务书 `window-brief.md`：§0 硬门/STOP、§1 预检、§2 hold/停产（在途门 + stop gate 可离线仿真）、§3 bundle relay、
  §4 dev 挂载离线 doctor/render 核对（无构建）、§5 Boot A control → Boot B probe → Boot C 重复 → report、
  §6 恢复生产、§7 收尾/回执。预计 72 分钟，硬线默认 120。

## E. 偏离设计/任务书之处与限制

1. **探针插桩不在 0883 里**：`probe_screen/` 是探针窗口专用 overlay 变体（挂载在 `tp4-switched-s1-weave-probe-dev.json`）；
   候选锁/补丁/screen 只含干净的 0883。这样窗口不需要新镜像，后续候选镜像也不需要探针代码。
2. **只支持切点 20**：设计说切点可配置；MVP 任何非 `20` 的 env 值 warn 关闭（其他切点会跨 decode 子步复用
   `topk_indices_buffer`/`_candidates`/Engram，需要额外 clone/双缓冲，不在 MVP）。`forward_prefill_slice` 亦强制切点 20。
3. **engine 每两个相邻切片间只插一个 decode 子步**（2 片 → 1 个 decode 子步），与设计 §4.3 伪代码一致，不是循环插步。
4. **MVP 串行**：每个 slice 与 decode 子步都等完再继续（runner 在片尾 `current_stream().synchronize()`）；weave 步在
   `step_with_batch_queue` 路径先 drain 现有 batch_queue（放弃 weave 步与前后步的 async 重叠），确保 update 顺序。
   async 占位与 `AsyncScheduler._update_after_schedule` 语义保留（CPU 测试验证）。
5. **原 `forward()` 未重构**：切片路径是新增的 `_prefill_slice_setup/layers/finalize`，与 `forward()` 逻辑并行
   （便于保证关闭时逐字节不变）；后续可合并以减少两份代码漂移，但本次窗口/CPU 测试先钉住 0883 的行为。
6. **S2 0882 不在序列**：S1 从 copy31 打；测试 `SPARK_DS41F_DECODE_DEADLINE_MS=96` 下 weave 子步格不变、无
   `decode_enqueued_at` 属性。若未来合并 S2，需要按设计 §5 改 deadline 锚点到切片开始/解码完成。
7. **限制范围**：仅 PP=1、无 LoRA/DBO/DP/KV-EC connector、v2 runner、eager prefill（生产 FULL_DECODE_ONLY）；模型必须是
   DeepSeek V4.1（否则 weave 开启时首个 prefill 报明确 RuntimeError）。结构化输出没有单独的 weave 门禁/延期采样处理
   （报告器不覆盖；窗口负载是纯文本 greedy）；MM/prompt_embeds 的 `inputs_embeds` 只在 slice 0 setup 消费、未克隆
   （文本路径）。
8. **未跑 GPU/窗口**：E1–E4 的所有 GPU 结论、性能/数值断言、探针 JSONL 都是窗口-only；本机只做了 CPU 调度器/引擎
   状态机测试、补丁/锁/render/doctor/brief_check 离线验证。探针脚本只做过合成数据自测（brief_check）和语法检查。
9. **探针负载规模**：驱动生成约 26K token 长提示词（要求 `prompt_tokens` 16000..40000）以获得 encoder-only 块与
   final 块；不需要 S2 的 170K–322K 突发窗口。探针插桩只写 rank 0（头节点），其他 rank 的数值一致性靠集合同步与
   CPU/窗口日志间接覆盖。
10. **候选镜像臂未建**：`tp4-switched-s1-weave.json`（`spark-ds41f:s1-weave-1`）只用于记录锁/后续候选窗口；
    探针窗口不构建、不使用；即使构建，其 `expected_labels` 里 vllm tree 需与构建出的镜像一致。

## F. 窗口-only 清单

- 四节点检出 `WINDOW_SHA`、overlay 13 个 bind 文件存在且带探针启动日志（`boot-arm.sh` 门）。
- Boot A control / Boot B probe / Boot C probe 三次启动门：Engram 8/8/0/0、1214、镜像同 ID、七开关、tier 8192、
  threshold 16288、batched 16384、dev、weave/probe env、overlay bind 数 13、probe_sources 5、weave 启动日志 1 节点。
- E1：encoder-only 与 final 块 `e1_compare.equal=True`（hidden + aux 逐位），无 `e1_error`；SP T≥205、wait_sinkhorn、
  l2_prefetch 边界。
- E2：slice→decode→slice、`e2_decode_substep` 占位/采样、共享 buffer 改变而私有 clone 不变、control/weave/repeat
  greedy 响应逐字段相同；两次 probe 启动重复。
- E3：分层/`prepare_global_kv`/slice/decode FULL 子步毫秒，供决定后续切点数。
- E4：slice eager（NONE）、decode FULL、地址分离、late admission 开着、无新 CUDA graph 捕获。
- 恢复后四节点 HEAD=`PROD_SHA`、镜像 copy31、Engram reused 8、health/models、doctor --live rc0。

## G. 回滚路径

- 仅本地分支提交/推 fork；未改生产/节点/镜像。丢弃：`git branch -D aotsukiqx/s1-layer-slice-mvp`（协调员确认前保留）。
- 窗口若已运行：第 6 节退回 `PROD_SHA`（1.3b 记录），删 `site/s1-weave` 分支，`cluster start --replace --apply`，
  镜像保持 `copy31-image-1`，不删 `.packed`；核对 Engram 8/8/0/0、health/models 200、`doctor --live` rc=0；
  清理 `~/nvmodels/spark-ds41f/cache/weave-probe`。探针窗口不建镜像，无镜像回滚项。

## H. 清理记录

- `.work/`（venvu、shim、prepared canonical tree、applycheck worktree）已删；拷贝的 `config/site.json` 与
  `config/nodes-switched.local.json` 已删；本分支只新增 `experiments/2026-12-18-s1-layer-slice-mvp/`。CPU 测试/咬人/
  brief_check 输出已抄在本 README（原文可复现：重建 `.work` 后按 B/C 节命令）。

## I. probe overlay bug 修复（2026-12-18 第二轮，窗口 D5 之后）

**窗口事实**：探针窗口 Boot A control 通过（boot rc=0、gate ok、driver rc=0、5/5 ok；`long prompt_tokens=15391`，
所有响应 `content_len=0`、输出全在 reasoning 通道）；Boot B probe 在 CUDA graph capture 阶段启动失败
（`Worker_TP0`：`AttributeError: 'DeepseekV4DecoderLayer' object has no attribute '_probe_prepare_global_kv'`），
Boot C 与 report 未跑。已按窗口报告恢复生产，本轮只修离线套件并重 pin。

**根因（class 归属）**：上一版 `probe_screen/model.py` 把 `_probe_prepare_global_kv` 定义在 `DeepseekV4Model`
（旧 1591 行），但 `DeepseekV4DecoderLayer.forward` 旧 451/457/465 行用 `self._probe_prepare_global_kv(...)` 调用；
`self` 是 decoder layer，不是 model。旧方法体里还调用 `self.attn.prepare_global_kv`，而 `DeepseekV4Model` 没有
`attn` 属性，这个包装本来就属于持有 `self.attn` 的 layer。

**修复**：`probe_screen/model.py:361-374` 在 `DeepseekV4DecoderLayer` 定义 `_probe_prepare_global_kv`（`weave_probe`
关闭时直接走原 `self.attn.prepare_global_kv`；开启时记 `e3_prepare_global_kv` 的 CUDA event ms），调用点在
`probe_screen/model.py:466/472/480`；删除 `DeepseekV4Model` 上的错位方法。`screen/model.py`、`0883` 补丁、锁、
`source.json` 均未改。

**静态审计与咬人**：`scripts/brief_check.py:440` 新增 `audit_probe_hooks`（AST）：遍历 `probe_screen/*.py`，按类
收集方法、类属性与 `self.x =` 写入，解析同文件基类并沿继承链合并，检查每个 `self._probe_*`（正则
`^_*(?:weave_)?probe_`）是否在所属类或本地基类定义；`brief_check.py:523` 新增一条 check。`probe_screen/*` 相对
`screen/*` 新增的 `self.*` 只有这一项（`model_runner.py`/`core.py`/`prefill_weave.py` 无新增 `self` 属性），
没有其他同类 class 归属错误。咬人：把 `git show b93f22b3bd:experiments/.../probe_screen/model.py` 放回临时
`probe_screen/model.py` 调 `audit_probe_hooks`，得到 3 个错误（451/457/465 行
`DeepseekV4DecoderLayer.self._probe_prepare_global_kv is not defined on the class or a local base`）；修复后
`3 accesses in 5 files`、0 错误，`brief_check` 输出 `PASS probe_screen self._probe_* hooks resolve on their class (3 accesses in 5 files)`。

**任务书/驱动小修**：

- a. **长提示词规模 & reasoning 比较**：`scripts/weave_probe_driver.py:37,47` 引入 `CHARS_PER_TOKEN_APPROX=5`
  （原 `* 3`，窗口实测 15,391 token / 78,000 字符 ≈ 5.068 chars/token）；新 `long_prompt()` 130,128 字符，按实测
  比例约 25,676 tokens，落在 16000..40000 门内且超过 3 个 8,192 块。`post()`（`weave_probe_driver.py:87-108`）
  记录 `content` 与 `reasoning`（`reasoning_content` 优先，回退 `reasoning`；非字符串规范化）以及 `content_len/sha256`、
  `reasoning_len/sha256`，summary 也打印两通道长度/sha。`weave_probe_report.py:78-100` 的 greedy 比较加入
  `reasoning_sha256`/`reasoning_len`，并拒绝 content/reasoning 都为空的响应；`brief_check` 合成响应加 reasoning
  字段并新增 mutation 4（仅 reasoning_sha256 变化 → report rc=1）。
- b. **§1.3 Engram 路径**：`window-brief.md:104` 改为实际路径
  `~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/*.packed`；`:127` 期望行注明实际路径（旧
  `/hub/DeepSeek-V4.1-Flash-1214/*.packed` 恒得 0）。
- c. **§4.1 计数期望**：`window-brief.md:368-371` 改为 `probe_render_volumes=13`，并说明「13 overlay + cache + /hub」
  （`grep` 前缀只匹配 experiments 下的 13 条 overlay，cache 与 /hub 不计入）。

**重 pin（18 项）**：仅 3 个脚本 sha256 变化：`H_DRIVER=395f20e2e78d814433a13fff3e6134390dc3ae5a7de6fad0b9d53fcf43db630a`、
`H_REPORT=340fd19329f57edf014b0ea1302df5e6288d8f1c6c746452bf5bb754a56ebfbe`、
`H_PROBE_MODEL=6f01a767c654b8ffb9c4a8051b6b01b1878b5b91dce7ecf6ec574f9c81770c07`；其余 15 项不变（包括
`H_PATCH=a64a775452e35b930f4000c1c7a066ac301d9c640fe6f22f67e1795ebc7b7625`、
`H_SERIES=646a5086706398d9e49177e4df952d47bdafb04bedea42eeb6be54e93d576527`、
`H_LOCK=ad4447b2d5fe0c77d4f5630034e2e9c5c5f2d7cbfb13b04edcc2c23beaba7858`）。`window-brief.md:191,192,201` 已更新；
`brief_check.py` 全部通过：`133 PASS / 0 FAIL`、`all checks passed`、`refusing stubs: 0 calls`。

**未变/未做**：`0883` 补丁哈希、749 补丁序列、`patch_head 9e73a34504bb…` / `expected_tree 4370a150dd92…`、锁、
`source.json`、12 个 `screen/` 副本均未变；未碰节点/生产/其它目录；Boot B/C 的 GPU 探针与 report 仍需协调员用新
`WINDOW_SHA` 重跑窗口验证。

## J. probe overlay 运行守卫修复（2026-12-18 第三轮，窗口第二轮之后）

> I 节是第二轮的记录，其中的哈希、补丁头和树标识已被本轮更新取代；当前标识以目录表、B 节和本节为准。

**窗口事实**：第二轮探针 Boot B 启动门通过（四节点 `weave_env=20`、`overlay_binds=13`、`weave_log=1`），但驱动第一个请求就 HTTP 500：
`EngineCore` 在 `_start_weave_slice` 抛 `RuntimeError: prefill layer weave requires no KV/EC connector and no DBO`
（`model_runner.py:4879/4880`；`screen/model_runner.py:4850` 同处）。窗口已按硬门恢复生产。

**根因（NO_OP EC connector 是实例不是 None）**：`vllm/v1/worker/gpu/ec_connector.py:97-100` 的
`NO_OP_EC_CONNECTOR = ECConnector()` 在 `get_ec_connector()` 的 `not has_ec_transfer() or is_encoder_decoder or encoder_cache is None`
分支返回；生产无多模态 → `encoder_cache is None` → `model_runner.py:372` 的 `self.ec_connector = NO_OP_EC_CONNECTOR`。
旧 0883 的 `_start_weave_slice` 守卫写 `self.ec_connector is not None`（旧 patch 1964 行），恒为真，必然拒绝生产启动。
`kv_connector` 的正确哨兵是 `NO_OP_KV_CONNECTOR`（`kv_connector.py:149`，同样是实例），`ubatch_runner` 的正确判据是 `is not None`。

**修复（文件:行）**：

- `vllm/models/deepseek_v4_1/prefill_weave.py:161-189`：新增纯函数
  `validate_weave_runtime(kv_connector, ec_connector, ubatch_runner, *, noop_kv_connector, noop_ec_connector)`；
  用 `is not` 对两个 NO_OP 哨兵比较、`ubatch_runner is not None`，失败抛
  `RuntimeError("prefill layer weave requires no KV/EC connector and no DBO (...types...)")`。哨兵由 runner 传入，
  模型包不导入 worker 模块。
- `vllm/v1/worker/gpu/model_runner.py:60,163,4845-4851`：导入 `validate_weave_runtime`；ec 导入改为
  `from vllm.v1.worker.gpu.ec_connector import NO_OP_EC_CONNECTOR, get_ec_connector`；`_start_weave_slice` 调用
  `validate_weave_runtime(self.kv_connector, self.ec_connector, self.ubatch_runner, noop_kv_connector=NO_OP_KV_CONNECTOR, noop_ec_connector=NO_OP_EC_CONNECTOR)`。
- `tests/v1/core/test_prefill_yield.py:1016-1069`：新增 2 个 CPU 测试
  `test_weave_runtime_preflight_accepts_noop_connectors_and_no_ubatching`（no-op KV + no-op EC + None ubatch 通过）和
  `test_weave_runtime_preflight_rejects_active_ec_connector_and_ubatch_runner`（`ActiveECConnector` 实例、dummy `object()` EC、
  dummy ubatch runner、`ActiveKVConnector` 实例均报错）。补丁共 8 个 weave 测试。
- `screen/prefill_weave.py`、`screen/model_runner.py` 与 12 个 `screen/` 副本按新锁定树重新生成并 `cmp` 通过；
  `probe_screen/prefill_weave.py:166-194`、`probe_screen/model_runner.py:164,4875-4881` 同步新函数与守卫并保留全部探针插桩；
  `probe_screen/model.py` 的 `DeepseekV4DecoderLayer._probe_prepare_global_kv` 修复保持不动。

**0883 守卫审计（ec_connector / kv_connector / ubatch）**：

- 唯一错误是 `_start_weave_slice` 的 `self.ec_connector is not None`，已修。
- Scheduler 侧 `scheduler.py:605`（patch 1391 行）`if self.connector is not None or self.ec_connector is not None:` 正确：
  `Scheduler.__init__` 把 `self.connector = None`、`self.ec_connector = None` 作为默认，只有配置了
  `kv_transfer_config` / `ec_transfer_config` 才创建（基树 `scheduler.py:272/308`）。
- 其余引用是调用或数据搬运：`self.kv_connector.pre_forward/finish_forward`、`self.ec_connector.maybe_get_output`（NO_OP 方法为空操作）、
  `ec_connector_output` 透传（NO_OP 返回 `None`）、`ubatch_slices=None`；`self.ubatch_runner` 只在旧守卫与既有代码中使用。
  没有第二处把 NO_OP 对象当 `None` 判的守卫。

**CPU 测试（旧/新）**：

- 修好树（`VLLM_PLATFORM=cpu`，`.work/venvu` + `.work/shim`，跑完删除）：
  `46 passed, 2 warnings in 6.44s`（`tests/v1/core/test_prefill_yield.py tests/v1/core/test_aligned_prefill_chunks.py -q -p no:cacheprovider`；旧 38 + 8 weave）。
- 咬人（把 `validate_weave_runtime` 里的判定临时改回旧 0883 语义 `or ec_connector is not None`，跑
  `test_prefill_yield.py`）：`1 failed, 37 passed, 2 warnings in 4.96s`，失败为
  `test_weave_runtime_preflight_accepts_noop_connectors_and_no_ubatching`（`RuntimeError ... (kv_connector=KVConnector, ec_connector=ECConnector, ubatch_runner=None)`）。
  改回后复跑 46 passed。

**重锁与重 pin**：

- `build prepare --lock --only vllm` 离线重锁：749 补丁，`patch_head=a202a32d264e3e990f229338506b4296c76b4f3c`，
  `expected_tree=f3528033e66890effe6ca3d220d0acf4ff302835`，`patchset_sha256=27f5597e58a88c79bad524db59fe2796b87833f3fadd723ec569e24e69f8cae5`；
  新 prepared 树核对 `HEAD=a202a32d264e`、`HEAD^{tree}=f3528033e668`，`tp4-switched-s1-weave.json` 的 vllm tree 标签同步更新。
- `window-brief.md` 的 18 个 pin 中 6 个随内容变化更新：`H_LOCK=74eda77bdfb03dec4418fb12efdc74cd95076b54c69263f63c60eb0d9f8812ae`、
  `H_SRC=f24db366a661df5dea4f247fd7eabd67d33b907e1cac158b75c92b5c1cd3ad60`、
  `H_CAND=3fa764d676e411081d4ebcd4361ab85a27fc5aef497c9c5dc5d8de41ab49b792`、
  `H_PATCH=479c419918a479f71014df47602d82666f9ce30608a3296aa2a0b571a8ce4875`、
  `H_PROBE_RUNNER=69207dd8576d5458a9f8e058bbcb65898910293a9549721524c0f1709835db8e`、
  `H_PROBE_PREFILL=8c0cff7e239035fff4eba21474b5d9c1f6b7a4e280c6f713bd1badbb8d7c990d`；其余 12 项（含 `H_SERIES=646a5086…`、
  `H_PROBE_MODEL=6f01a767…`、`H_SCREEN_SCHED=71d86b23…`）不变。`window-brief.md:16` 的 patch head/tree 也已更新。
- `scripts/brief_check.py` 更新 lock `patch_head`/`expected_tree`、brief needles、prepared tree 路径，并新增补丁符号/测试检查。
- `brief_check.py` 离线全检：`141 PASS / 0 FAIL`、`all checks passed`、`refusing stubs: 0 calls`；关键行：
  `PASS screen copies match the locked canonical tree (12 files)`、
  `PASS probe_screen self._probe_* hooks resolve on their class (3 accesses in 5 files)`、
  `PASS doctor offline s1-weave-probe-dev: rc=0 configuration OK with 17 warnings`。

**未做**：未碰节点/生产/其它目录；Boot B/C 的 GPU 探针与 report 仍需协调员用新 `WINDOW_SHA` 重跑。

## K. 0883 placeholder 断言崩溃修复（2026-12-18 第四轮，窗口第三轮之后）

> I/J 节是前几轮的记录，其中的哈希、补丁头和树标识已被本轮更新取代；当前标识以目录表、B 节和本节为准。

**窗口事实**（探针 Boot B 驱动首个请求）：EngineCore 在 `_run_weave_step` 采样后 `update_from_output(prefill_output, …)`
抛 `AssertionError`，栈：`core.py:962 → scheduler.py:4175 (new_token_ids, stopped = _update_request_with_output(...))
→ async_scheduler.py:100 (assert request.num_output_placeholders >= 0)`。崩溃步 dump：3 个 47-token 新请求
（`num_scheduled_tokens={47,47,47}`, `total=141`, `scheduled_spec_decode_tokens={}`, `num_spec_tokens_to_schedule=5`,
`sink_draft_zero_req_ids=[]`, `weave_slices=[[0,20],[20,40]]`, `weave_paused_req_ids=3 个`）；探针已写出
`e3_steps` slice[0,20] → weave_decode(1 req, 6 rows) → slice[20,40]、`e2_decode_substep`（1 req × 6 调度、采样 5 token）、
`e1_compare.final.equal=true`、`e4_sequence`。

**三候选核验**（旧 0883 树 + 真实 AsyncScheduler CPU 驱动，打印逐请求计数）：

- 候选 1（weave 改 `is_prefill_chunk` / placeholder 被多算）**证伪**：3 个新请求在 `_update_after_schedule` 后
  `is_prefill_chunk=False`、`num_output_placeholders=0`、`num_computed_tokens=47`、`num_in_flight_tokens=47`；
  prefill 步 `scheduled_spec_decode_tokens={}` 所以 sink rejection 加 0 个 placeholder；decode 子步的
  `num_scheduled_tokens` 只含 decode 请求，paused 3 个不在其中。
- 候选 2（prefill 步采样读到错误缓冲）**证实（具体是 sink decoding 掩码，不是 req 顺序/数量）**：
  v2 runner 的 `_sink_decoding`（`model_runner.py:403`）是 runner 级共享每步缓冲，`prepare_inputs` 调
  `_set_sink_decoding`（`:2494`, `:4046-4063`）按本步 batch 的行写 `[0..0]`（prefill）或 `[1..]`（decode）；
  `sample_tokens` 的 `_apply_sink`（`:4108`）读 `self._sink_decoding[:num_reqs]`。weave 的 decode 子步在 slice 0 与
  slice 1 之间跑 `prepare_inputs`，把前缀改写成 1；slice 1 的 `_resume_weave_slice` 不重跑 `prepare_inputs`，prefill
  步的 `sample_tokens` 于是在 sink rejection 下把第一个 prompt 完成行当成 decoding 行：`sink_policy` 在采样 token
  前塞进该行输入 token 作“draft zero”，返回 **2 个 token**。`scheduler.update_from_output` 走
  `new_token_ids = generated_token_ids[:-1]`（长度 1），对 `num_output_placeholders=0` 的请求减 1 → `-1` 断言。
  旧 0883 树换回 `prefill_weave.py`/`model_runner.py` 时新测试精确复现该断言；正确 1-token 行则通过。
- 候选 3（late admission / `_admit_arrivals` 再调度这些请求）**证伪**：`schedule_weave_decode` 的
  `num_scheduled_tokens` 不含 paused 请求；3 个 prefill 请求的 `in_flight=47`（只来自 prefill 步），无第二次调度。

**修复（根因一句话：decode 子步的 `prepare_inputs` 覆写了 runner 共享 `_sink_decoding` 掩码，prefill 步采样读到
decode 掩码而把第一行当 decoding 采样出 2 个 token）**：

- `vllm/models/deepseek_v4_1/prefill_weave.py:56-71`：`PrefillWeaveState` 新增 `sink_decoding` 字段及
  `capture_sink_decoding(sink_decoding, num_reqs)`（clone 本步掩码前缀）/ `restore_sink_decoding(sink_decoding)`（copy_ 回）。
- `vllm/v1/worker/gpu/model_runner.py:4908`：`_start_weave_slice` 构造 weave 后捕获 `_sink_decoding[:input_batch.num_reqs]`；
  `:4950` `_resume_weave_slice` 与 `:5005` `_finish_weave_prefill`（采样前）恢复。`self.sink is None` 时跳过。
- `screen/prefill_weave.py`、`screen/model_runner.py` 与新锁定树逐字节一致；`probe_screen/model_runner.py:4938,5155,5237`、
  `probe_screen/prefill_weave.py:61-76` 同步同一修复并保留全部探针插桩（overlay 绑的数量不变：13）。
- `tests/v1/core/test_prefill_yield.py:1084` 新增 `test_weave_prompt_completing_step_keeps_placeholders_nonnegative`
  （`decode_count` 1/4 参数化；`_weave_scheduler` helper 加 `seqs`/`sink_rejection` 开关，用
  `VLLM_SINK_REJECTION=1` + 列/阈值 env 给 OPT 开 sink rejection）。

**CPU 测试（新树 / 旧树）**：

- 新锁定树（`7608d714a267` / tree `a904dc0174fd`）：
  `48 passed, 2 warnings in 6.67s`（`test_prefill_yield.py` 40 例 + `test_aligned_prefill_chunks.py` 8 例）。
- 旧 0883 咬人（把 `/tmp` 保存的旧 `prefill_weave.py`、`model_runner.py` 放回，跑 `-k keeps_placeholders_nonnegative`）：
  `2 failed`（[1] 与 [4]），均为 `async_scheduler.py:100: AssertionError`；恢复新文件后 48 passed。
- copy31 咬人（12 个源文件退回 `27b970e7f23a` 并删 `prefill_weave.py`，保留新测试）：`10 failed, 30 passed`。
- 复现时打印的计数（旧树）：3 个 prefill 请求均为 `placeholders=0, is_prefill_chunk=False, computed=47, in_flight=47`；
  仅当 prefill 采样行是泄漏掩码产生的 2-token 行时断言触发（`decode_count=1` 对应生产 e2_decode_substep 的 1 req × 6；
  `4` 对应派工书要求的 4 个已在解码请求；实机 dump 的 `num_running_reqs=4` 为 1 decode + 3 新入 prefill）。

**重锁与重 pin**：

- `build prepare --lock --only vllm`：749 补丁，`patch_head=7608d714a267f37c8e32dcfedde28dd8c4e88bc2`，
  `expected_tree=a904dc0174fdd7330db872731d557cb947db6680`，
  `patchset_sha256=4248ac0dde54b9f05412075a20f6b18ae4f4d7ba03327f02d05fe65231402afa`；prepared 目录
  `.work/build/vllm-19f2c20ed4d6-54c7a1fb`，`HEAD=7608d714a267`、`HEAD^{tree}=a904dc0174fd`；候选臂 vllm tree 标签同步更新。
- brief 18 pin 变化 6 项：`H_LOCK=9f64c1fbc1389e40fedc285719b7d0823d40bd5d80c5451b7deebc777f06789e`、
  `H_SRC=98a93ff8eed0fe7fe4ceea963465c7d83ee86a6f2473d49562fdf40799b82d50`、
  `H_CAND=348e0a5ce4ec049042a64f147f1f93498ded96750804e5afc51e858b4f73db38`、
  `H_PATCH=825c49039a57fe8b07df83aa07a40a71c2e3c9bba483be1bdddeaaef85df9237`、
  `H_PROBE_RUNNER=acad0c69019a8e32ccc37e836cf69845de266b28162f381355de38f94109962f`、
  `H_PROBE_PREFILL=d9129b2448c8dc6ddef95a94b0ace4c3202be1ebc69090f7166b8fb0ef6570b0`；其余 12 项不变。
  `window-brief.md:16` patch head/tree 已更新；`brief_check.py` 的 needles/lock 期望/screen canonical 路径已更新，
  并新增补丁 `capture_sink_decoding`/`restore_sink_decoding`/新测试名检查。
- `brief_check.py`：`142 PASS / 0 FAIL`、`all checks passed`、`refusing stubs: 0 calls`；四臂离线 `doctor` rc=0
  （control-dev 15 warnings、s1-weave-dev 16、probe-dev 17、s1-weave 0），no-ssh stub attempts=0。

**任务书修正（同组提交）**：

- a. `window-brief.md` §6 探针缓存清理：说明时序并改成先宿主 `rm -rf`，失败则恢复后运行容器里
  `docker exec spark-ds41f rm -rf /cache/weave-probe`，最后校验宿主路径消失（旧容器已被 stop/rm，exec 只能打恢复后
  新容器；容器内 root 可删 root 属主文件；§8 预先授权已覆盖，不再逐轮授权）。`scripts/brief_check.py:154-164` 新增静态检查
  （清理块存在、在 `cluster start --replace --apply` 之后、含 `docker exec …`）。咬人：临时删掉 docker exec 行 →
  `FAIL restore block cleans weave-probe…`（另 heredoc 空 if 触发 bash -n FAIL）+ `2 FAIL`；恢复后 PASS。
- b. `window-brief.md:120` §1.3 表：`~/spark-hold.json` 改为「开工前 hold 不在（看到 `NO HOLD` 属预期）；看到
  `NO HOLD` 按 §2.2 新建」；`:224` §2.2 同步为开工前 hold 不在、按本节新建。
- c. `window-brief.md:69-71` §0.1 三个变量都加 `export`（`WINDOW_SHA`/`WINDOW_HARD_MIN`/`HOLD_END`），消除
  `relay tip … not WINDOW_SHA` 的自纠。

**偏离清单**：

- 派工书步骤 1 让用 `tp4-switched-s1-weave-probe-dev.json` 做 `build prepare`，但该探针臂不含 `upstreams_config`，
  会读到生产 copy31 锁（`27b970e7f23a` / tree `a3fc638f0867`）；改用含本目录锁的候选臂
  `tp4-switched-s1-weave.json` 才得到 `a202a32d…` 旧树/`7608d714…` 新树与 `54c7a1fb` 目录。
- 派工书称崩溃前有「4 个已在解码的请求」并喂 decode 子步 1 req × 6；实机 dump（`num_running_reqs=4`）与
  `e4_sequence`/`e2_decode_substep` 显示当时是 1 个 decode + 3 个新入 prefill（4 = 1+3）。新测试参数化
  `decode_count=1`（生产形态，子步 1 req × 6）与 `4`（派工书形态，子步 4 req × 6）。
- 纯 scheduler 记账本身在正确 1-token prefill 采样行下旧 0883 也不崩（已用真实 AsyncScheduler 复跑证实）；崩溃必需
  泄漏掩码产生的 2-token 行。回归测试因此用生产 `PrefillWeaveState.capture/restore_sink_decoding` 模拟 runner 共享掩码
  跨 weave 的读写并喂真实 AsyncScheduler：旧文件（无隔离）复现精确断言，新文件恢复掩码后通过。
- probe_screen 只改了 `model_runner.py`/`prefill_weave.py`，`probe_screen/core.py` 等探针文件未动；`screen/` 仅
  `model_runner.py`、`prefill_weave.py` 随锁定树更新（其余 10 个 `cmp` 一致）。

## L. 第 5 轮准备（2026-12-18，8192 行形状崩溃的取证缺口、离线定位与诊断臂）

> K 节是第 4 轮窗口之后的记录；本轮不改 0883/锁/screen，只补任务书、探针 overlay 与诊断臂。

### L.1 取证缺口（任务书 §0/§5.2/§5.3/§5.6/§6/§7）

- **§0** 新增「取证优先」：任何启动门非 0、驱动 rc 非 0/`ok=false`/引擎死亡（`EngineDeadError`/HTTP 500/`CUDA error`/容器退出）
  都**先**跑 §5.6，再进 §6；5.2 长提示词崩溃例外走 §5.3 诊断后再取证恢复。
- **§5.2 驱动块**：`set +e` 保留 `DRIVER_RC`，失败后仍立即 `cp cache/weave-probe/*.jsonl` 到
  `~/rt1218s1/probe/bootB/` 并打印 `e3_layers`/`e3_phases` 行数与末行（旧版 `set -e` 会在 driver 非 0 时直接退出，丢
  掉片内已 flush 的逐层记录）。
- **§5.6 失败取证**（在 §6 之前，可复用块，`FAIL_ARM` 取 `controlA`/`weaveB`/`weaveC`/`weaveDiag`）：
  - 头节点循环四节点 `ssh -n` 各执行 `docker logs spark-ds41f > ~/rt1218s1/failed-<arm>-$(hostname).log 2>&1`
    与 `docker cp spark-ds41f:/tmp ~/rt1218s1/failed-<arm>-tmp-$(hostname)`（容器还在时读，core dump/临时文件一并取）；
  - 头节点用 `scp` 拉回三个 worker 的 `failed-<arm>-*.log` 和 `failed-<arm>-tmp-*`；
  - 逐份日志 `grep -n -m1 -E 'Traceback|CUDA error|Xid'` 取第一处，前后各 40 行写入
    `~/rt1218s1/failed-<arm>-first-error.txt`（无匹配则给最后 80 行；缺/空日志记为 `missing/empty`），终端打印前 200 行；
  - §6 开头要求确认已先跑 §5.6（`cluster stop`/`docker rm -f` 之后旧日志丢失）；§7 恢复后从 Mac
    `scp -r sparkeb1a:rt1218s1/failed-\* ~/rt1218s1/` 取回本机；§8 预先授权与 §12 回执同步补齐。
- **brief_check 静态检查**：`### 5.6` 代码块必须在 `## 6.` 之前，含四节点循环、`docker logs spark-ds41f > ~/rt1218s1/failed-`、
  `docker cp spark-ds41f:/tmp`、`first-error.txt`、`Traceback|CUDA error|Xid`、`first - 40`/`first + 40`；§7 含 `failed-` scp。
  **咬人**：`/tmp/brief-no-forensics.md`（删 §5.6）→ `rc=1`、`FAIL failure forensics block exists before section 6`（1 FAIL）。

### L.2 诊断臂与 §5.3 诊断启动

- 新增 `tp4-switched-s1-weave-diag-dev.json`：与 `tp4-switched-s1-weave-probe-dev.json` 同 14 项 mounts（cache + 13 overlay）、
  同 recipe、同 3 个环境变量，只多 `CUDA_LAUNCH_BLOCKING=1`。`render spark-eb1a` 对 probe 的 token 差恰为
  `CUDA_LAUNCH_BLOCKING=1` + 1 个 `--env`（brief_check 断言计数均为 1）；离线 `doctor` rc=0
  （`configuration OK with 18 warnings`）；`boot-gate.sh` 的 `probe` 模式事实对 diag 臂也 rc=0（新增 good_diag 用例）。
- `window-brief.md` 新增 **5.3 诊断启动（仅当 5.2 的长提示词崩溃时执行）**：Boot C 改为 diag 臂（label `weaveDiag`）
  重复同一驱动；先跑 §5.6 `FAIL_ARM=weaveB`；boot 后核对四节点 `cuda_launch_blocking=1` 与 `weave_probe=1`；驱动块保留
  rc、复制 probe JSONL、打印 `e3_layers`/`e3_phases` 末行；预期拿到精确到内核的 launch 报错，随后 §5.6
  `FAIL_ARM=weaveDiag` → §6 按负结果恢复，跳过 5.4/5.5。原 5.3/5.4 顺延为 **5.4**（probe C 重复）/**5.5**（报告）。
- §10 时间表加 5.3 行 12 分钟：正常分支 72 分钟，崩溃分支 62 分钟（5.3 +12、跳过 5.4/5.5），表列合计 84 分钟（checker 改为 84）。
  §5.2/§5.1/§5.4 失败分支都改为「先 §5.6，再 §6」；已知情形（第 4 轮 8192 行崩溃）写入任务书开头与 §5.2。
  **咬人**：`/tmp/brief-no-diag.md`（删 §5.3 段）→ `rc=1`，5 FAIL（boot/driver 计数、needle、5.3 检查）。

### L.3 探针 overlay 改动（不改 0883/screen/锁）

- `probe_screen/weave_probe.py:85-108` 新增 `record_layer()`：在**每层** `layer(...)` 返回后立即 `event_ms()`（记录 end
  event + `synchronize()`）并 `append("e3_layers", …)`（open+write+flush+close）；`e3_layers` 变为每层一行
  `{"slice":[a,b],"layer":i,"ms":x,"early":bool}`。崩溃在层内核里时 `event_ms` 先抛错，该层无行、之前层已落盘。
- `probe_screen/model.py:1633-1701` 去掉旧 `finish_probe_layers`（片末才写）；改为每层 `record_layer`（`early` 取该层的
  `boundary_encoder_only`）。
- `probe_screen/model_runner.py:4998-5090,5195-5240` 新增 `e3_phases.jsonl` 阶段标记：`e1_reference_start/returned/cloned`、
  `e1_engram_restaged`、`e1_setup_done`、`slice_forward_start/returned`、`slice_resume_start/returned`（每行 flush）。即使
  8192 块在 slice 0 第 0 层之前失败，也能区分 E1 参考前向、磁盘 Engram 重暂存与 slice setup。
- `scripts/weave_probe_report.py:180-200` E3 层汇总兼容逐层行（也兼容旧 `layers` 列表）；`brief_check.py` 合成记录改为
  40 行逐层格式，report 合成 PASS + 4 突变仍通过。
- 探针 overlay 改动不触碰 `screen/` 12 文件（仍与锁定树逐字节一致）、`0883` 补丁、`upstreams.lock.json`、`source.json`。

### L.4 8192 行形状崩溃的离线定位

锁定树：`build prepare --only vllm`（`tp4-switched-s1-weave.json`，临时拷 `config/site.json` +
`config/nodes-switched.local.json`）→ `HEAD=7608d714a267f37c8e32dcfedde28dd8c4e88bc2`，
`HEAD^{tree}=a904dc0174fdd7330db872731d557cb947db6680`，与锁一致。以下 `vllm/...:line` 均指该树（`screen/` 同字节）。

#### L.4.1 复核后的事实（两处对派工书前提的修正）

1. **层 20 在 slice 1，不在 slice 0**。模型配置 `compress_ratios[20]=1`（`docs/serving-audit-2026-10-01/model-config.json:60-104`；
   `kv_source_layer_ids=[2,8,14,20]` :106-111；`candidate_source_layer_id=20` :125），`ced_decoder_start(hf)` 返回 20
   （`vllm/models/deepseek_v4_1/ced.py:25-38`）。`_prefill_slice_layers` 用 `islice(self.layers, slice_start, slice_end)`
   （`vllm/models/deepseek_v4_1/nvidia/model.py:1635-1637`；`forward` 同构 :1135-1139），所以 `slices=((0,20),(20,40))`
   的 slice 0 只跑层 0–19，**层 20（CED 边界、`prepare_global_kv` 与 encoder-only 早返回）在 slice 1（`is_last=True`）**。
   因此「slice 0 含层 20 的 KV 写」不成立；`forward_prefill_slice(slice_start=0, slice_end=20, is_last=False)` 对
   encoder-only 块正确地只跑层 0–19 并返回 `(None, state)`，层 20 的 KV 写/零输出在 slice 1 发生，且 slice 1 是最后一片
   （见 L.4.2 第 2 条）。
2. **第 4 轮 `e3_prepare_global_kv` rows=8192（0.8009 ms）来自探针的 E1 参考前向，不是 slice 0**。探针在
   `_start_weave_slice` 的 slice 0 RPC 内、调用 `inner.forward_prefill_slice` 之前，对首个 `encoder_only` 块先跑一次完整
   `inner(...)` 参考前向（`probe_screen/model_runner.py:4998-5022`；`probe_screen/model.py:360-374` 的
   `_probe_prepare_global_kv` 在 `DeepseekV4DecoderLayer.forward` 的层 20 调用，`vllm/.../model.py:450-452,457,465`），
   其中的 `event_ms` 会 `synchronize()`（`probe_screen/weave_probe.py:76-82`）。该记录写入证明：**8192 行时完整参考前向
   已跑完层 0–19 和层 20 `prepare_global_kv` 且 CUDA event 同步干净**（含 SP 与私有 metadata clone）。随后才进入
   probe 的重暂存与 slice 0；crash 发生在 `e4_slices`(8192, slice 0) 之后、`e3_steps`(8192, slice 0) 之前，旧 `e3_layers`
   片末才写所以丢失。
3. **8192 是首个走 SP 的 woven 块**：SP 阈值由 `sp_prefill.resolve_min_rows` 按 one-shot RoCE capacity 计算
   （`vllm/models/deepseek_v4_1/sp_prefill.py:144-198`），第 4 轮 Boot B 日志第 40 行实证
   `DeepSeek V4.1 prefill sequence parallelism from 205 tokens (capacity floor=2097152 bytes)`；141 行 E1 final 块
   141<205 不触发 SP（且 E1 `equal=true` 通过），8192≥205 触发 SP（`plan_rows` `sp_prefill.py:907-919`）。
   站点其他事实：`max_num_batched_tokens=16384`、`max_num_seqs=16`、`engram_on_disk=true`、`glp:false`、
   `moe_backend=tilelang`（`_b12x_a4_prefill_enabled=False`，`vllm/v1/worker/gpu/model_runner.py:299-303`）、
   `kv_sharing_fast_prefill` 未开（serve_args 无 `--enable-kv-sharing-fast-prefill`）、PP=DP=1；初始
   `free_memory=20.21 GiB`（`~/rt1218s1/5-2-engine-full.log:102`），probe 额外 ~240 MiB 不会 OOM。
4. 141 vs 8192 的规模差：磁盘 Engram 每步 `tokens*24` 次查表（`engram.py:849-862,699`）：141 行 = 3,384 次/层，
   8192 行 = 196,608 次/层（58×）；SP 路径只在 8192 开启；`_encoder_only_zeros` 首次在 8192 encoder-only 块分配
   （`model.py:1707-1733`，cap `max_num_batched_tokens=16384` × hidden 5120 × bf16 = 160 MiB）。

#### L.4.2 缓冲 / staging 覆盖表（字段级）

符号：`P`=`clone_prefill_private`（`vllm/models/deepseek_v4_1/prefill_weave.py:148-158`）；`B`=`clone_input_batch`
（`:124-146`）；`M`=`clone_metadata_for_weave` → `clone_tensor_tree`（`model_state.py:319-336`；`prefill_weave.py:74-121`）；
`memo` 在 `model_runner.py:4856-4869` 横跨 P/B/M/slot_mappings 共享。坐标均指锁定树。

| 字段 / 缓冲 | 形状随 rows? | 私有 clone 覆盖 | 解码子步改写? | slice 1 读哪个 | 风险 |
| --- | --- | --- | --- | --- | --- |
| `InputBuffers.input_ids`（`input_batch.py:30`） | 是（前缀 `num_tokens_after_padding`） | `P`（`model_inputs["input_ids"]`）+ `B`（`InputBatch.input_ids` 同对象 memo 共享） | 是（decode `prepare_prefill_inputs`/`combine_sampled_and_draft_tokens`，`model_runner.py:2471-2749`） | 私有 clone | 低 |
| `InputBuffers.positions`（:31） | 是 | `P` 的 `positions` + `B`（同对象 memo） | 是（`prepare_pos_seq_lens`） | 私有 clone | 低 |
| `InputBuffers.is_padding`（:32） | 是 | `B`（`weave.is_padding` 即私有副本，`:4887`） | 是（`padding_rows`，`model_runner.py:2478-2481`） | 私有 clone（forward context + routing_mask 均已私有） | 低 |
| `InputBuffers.logits_indices`（:33-35） | `total_num_logits` 随 reqs | `B` | 是（`combine_sampled_and_draft_tokens` out） | 私有（`execute_model_state.input_batch`，采样用） | 低 |
| `InputBuffers.expanded_idx_mapping/expanded_local_pos`（:36-41） | 随 draft tokens | `B`（memo；无 draft 时别名 `idx_mapping`/常量 slice） | 是（decode drafts） | 私有 | 低 |
| `InputBuffers.query_start_loc`（:42-44） | `num_reqs+1` | `B`（view 被 clone） | 是（`async_tensor_h2d`） | 私有（InputBatch、metadata、moe metadata 均为私有） | 低 |
| `InputBuffers.seq_lens`（:45） | `num_reqs` | `B` | 是（`prepare_pos_seq_lens`） | 私有 | 低 |
| `InputBuffers.one_logit_cu/zero_local_pos`（:49-55） | 常量 | `B` clone/memo | 否 | 私有/常量 | 低 |
| `InputBuffers.dcp_local_seq_lens`（:56-58） | 随 reqs | `B`（若张量） | 仅在 DCP>1；站点 DCP=1 | 私有 | 低 |
| `InputBatch` host numpy：`idx_mapping_np`、`num_scheduled_tokens`、`query_start_loc_np`、`seq_lens_cpu_upper_bound`、`num_computed_tokens_np`、`prefill_len_np`、`num_computed_prefill_tokens_np`、`is_prefilling_np`、`cu_num_logits_np`（`input_batch.py:62-160`） | 是 | `B` 对 ndarray `.copy()`（`prefill_weave.py:136-141`，`ndarray.copy`） | 是（decode 新 batch 数组；`req_states.num_computed_tokens_np` 拷贝） | 私有 | 低 |
| `InputBatch` 标量/其它张量：`num_reqs/num_tokens/num_tokens_after_padding/num_draft_tokens/num_draft_tokens_per_req/max_query_len/has_prefill/...`、`idx_mapping`、`seq_lens_cpu_upper_bound`、`cu_num_logits`、`prompt_lens`、`query_start_loc`、`seq_lens`（:64-133） | 是 | `B`（张量 clone、标量 copy） | 是（decode 重新构造；`prompt_lens` 每步 gather） | 私有 | 低 |
| `InputBatch.fast_prefill`（`attn_utils.py:73-129`） | 是 | **未覆盖**：`clone_input_batch` 只处理 Tensor/`.copy`/list/dict，非张量对象浅共享；其 `logits_indices_padded` 是 `FastPrefillHelper.logits_indices_buf`（`attn_utils.py:89,107-113`）的 view | 若启用：decode `prepare_inputs` 写 `logits_indices_buf` | 若启用：共享原件 | 站点关闭（serve_args 无 `--enable-kv-sharing-fast-prefill`）；启用后为真实缺口 |
| `InputBatch._logits_rows`（:150-165） | 是 | `B` 显式置 `None`（`prefill_weave.py:143`） | n/a | 私有按需重算 | 低 |
| `DeepseekV41Metadata` 标量：`num_actual_tokens/num_reqs/max_query_len/block_size/max_seq_len/is_decode/num_decode_tokens`（`sparse_mla.py:23-45`） | 随 batch/rows | `M`（dataclass.replace，仅张量变化时替换） | decode 新建 metadata | 私有 metadata | 低 |
| `DeepseekV41Metadata` 张量：`block_table/query_start_loc/request_positions/live_counts/positions/req_id_per_token/slot_mapping/cache_lengths`（:28-35） | 是（builder `starts/request_positions/counts/positions/reqs/slots/lengths`，`sparse_mla.py:87-93`；`block_table` 来自 `BlockTables.input_block_tables` `block_table.py:92,201-233`） | `M` 逐字段 clone（dataclass init fields；memo 使同组层共享） | 是（builder kernel 每步重写持久 staging；`gather_block_tables` 重写 `input_block_tables`） | 私有 clone | 低 |
| `DeepseekV41Metadata.decoder` 嵌套（`model_state.py:449-453` → `ced.py:374-403`）：`query_start_loc=starts`、`request_positions`、`live_counts=counts`、`positions/req_id_per_token/slot_mapping/cache_lengths`（`token_metadata` 新张量）、`swa_replay_start=replay_start`、`decoder=None`、`routing_mask`（`model_state.py:442-443`） | 是（`plan.num_tokens` 压缩行） | `M` 递归 dataclass clone（`clone_tensor_tree:107-121`），嵌套字段全为 init fields | 是（decode `_stage_ced` 写 CEDState.* 并生成新 decoder metadata） | 私有 nested clone | 低 |
| `DeepseekV41Metadata.swa_replay_start` 外层、`routing_mask` 外层 | replay `[max_reqs]`、mask `[tokens]` | `M`（与 decoder 内复用 memo） | 是（`_stage_ced`/`routing_mask` kernel） | 私有 | 低 |
| `slot_mappings_by_layer`（dict，view of `BlockTables.slot_mappings`，`block_table.py:96,244-275`；`attn_utils.py:467-475`）与基张量 `slot_mappings` | 是（`num_tokens_padded`） | `M` + `_start_weave_slice:4869`（memo 对每组共享） | 是（decode `compute_slot_mappings` 重写共享） | 私有（`_weave_forward_context` `slot_mapping=`，`:4800`） | 低 |
| `BlockTables.block_tables` StagedWriteTensor / `num_blocks` UVA（`block_table.py:70-89,180-199`） | 每 req 块表 | 不在 weave clone 中；仅 `input_block_tables` 的 metadata view 被 clone | 是（decode `apply_staged_writes`） | 私有 metadata.block_table 副本；不在 forward 走原表 | 低 |
| `CEDState.indices`（`ced.py:180,277-370`） | 是（`plan.capacity/num_tokens`） | `model_inputs["ced_indices"]`（`get_indices()` slice）由 `P` clone | 是（decode `stage` 写共享 indices/plan） | 私有 `ced_indices`（`model_runner.py:4965-4973` 传 `model_inputs.get("ced_indices")`） | 低 |
| `CEDState.starts/request_positions/replay_start/counts`（`ced.py:181-186`） | 是（reqs） | `M` 通过 decoder metadata 字段 clone（memo） | 是（decode `stage`/`prepare_cudagraph_replay`） | 私有 metadata 副本 | 低 |
| `CEDState.limits/floors`、pin rings `_limits_host_ring/_floors_host_ring`、`_staged_floors`、`plan`、`encoder_only`、`_ced_batch`（`ced.py:187-195,277-370`） | reqs | 未 clone（host staging） | 是（decode `_stage_ced` 重写） | slice 1 不读这些；`encoder_only` 在 slice 0 setup 捕获进 `PrefillSliceState`（`model.py:1550-1588`） | 低（若未来 slice1 读 CEDState 则高风险） |
| `model._ced_encoder_only`（`model.py:755`；`model_state.py:380-388`） | bool | 捕获进 `PrefillSliceState.encoder_only`（`model.py:1550-1588`） | 是（decode `_stage_ced` 覆盖） | slice 1 读 `state.encoder_only`（`model.py:1615`）不读属性 | 低（已验证） |
| `prepared_engram_hashes`（`model.py:809-829,831-887`） | `[max_tokens,2,24]` int64 | slice 0 后全量 `clone()` 快照（`model_runner.py:4803-4813,4929`），slice 1 前 `copy_` 恢复（`:4951`，`:4809-4813`） | 是（decode `run_native` 重写前缀） | 恢复后的共享 buffer；cut20 下 slice 1 无 Engram 层（层 1/14 在 slice 0） | 低（cut20） |
| `EngramDiskRows` 控制块/mapped host `ids/weights/scales`、reader 序列/队列（`engram.py:699,724-742`；`engram_rows/rows.py:204-341`） | 查表数 `rows*24`；8192→196,608 | 不 clone（单引擎 reader） | 是（decode `prepare_disk_engram` 提交新 job、推进 `_sequence`/`ids_seq`/`control`） | slice 1 无 Engram 层（cut20） | cut20 低；**探针 E1 双暂存时高（见 L.4.4 #1）** |
| `engram.staged_rows`、`hashes` view、`num_tokens`、`_disk_prepared/_disk_prepared_tokens`（`engram.py:849-865,1081-1103,1136`） | 是（tokens） | 未 clone | 是（decode `prepare_embeddings`/`gather_rows` 覆盖） | slice 1 无 Engram 层 | cut20 低；改切点需重暂存/换缓冲 |
| `_pending_engram_stage/_pending_engram_prefetch`（`model.py:756-757`；`model_state.py:477-486`） | 回调 | 存入 `PrefillSliceState`（`model.py:1582-1583,1818-1819`） | 是（decode `prepare_disk_engram` 重设） | cut20 下在 slice 0 层 1/14 已消费，slice 1 不用 | cut20 低；探针 E1 恢复旧回调触发重暂存（L.4.4 #1） |
| `lookback_token_ids`（`model_state.py:118-123,465-476,527-528`） | `[max_reqs,3]` | `P`（`model_inputs["lookback_token_ids"]`） | 是（decode `gather_lookback`） | slice 1 不读（仅 `_prefill_slice_setup` 的 Engram hash 用，slice 0） | 低 |
| `_sink_decoding`（`model_runner.py:403-405,4046-4063,4108`） | `[max_reqs]` int8 | `capture_sink_decoding`/`restore_sink_decoding`（`prefill_weave.py:62-71`；`model_runner.py:4908,4950,5005`） | 是（decode `_set_sink_decoding` 写前缀） | 恢复后的共享 buffer（slice 1 前 + prefill 采样前） | 第 4 轮已修；低 |
| `_sink_columns`（`model.py:748-754,1703-1706,1920-1929`） | `[max_tokens,hc_mult]` f32 | 未 clone | 是（decode finalize 写前缀） | slice 1 finalize 重写 `[:full_num_tokens]`（或 encoder-only 清零）后才轮到 prefill 采样读 | 低（依赖 finalize→采样顺序） |
| `_encoder_only_zeros`（`model.py:758,1701-1733`） | `[16384,5120]` bf16 | 持久 cache | 否 | slice 1 encoder-only 复用/分配 | 低 |
| `topk_indices_buffer`（`model.py:657-661`） | `[16384,512]` int32 | **未 clone** | 是（decode attention 写 `[:decode_rows]`，`attention.py:2170-2319`） | slice 1 每个 attention 先写本层 `selected`/copy 再读（`attention.py:2220-2319,2471`）；切点 20 把 encoder 源 2/8/14 与 decoder 源 20/24/28/32/36 分到两片 | cut20 低；改切点/不连续行复用 medium |
| `_candidates` / `_candidate_lens`（layer 20，`attention.py:726-733`） | `[16384,2048]` int32 = 128 MiB / `[16384]` int32 | **未 clone** | 是（decode 层 20 写 `[:decode_rows]`） | slice 1 层 20 先写 `[row:row_end]`（`attention.py:2142-2145`），层 >20 再读同区间（`:2149-2153`），与 decode 写的 `[:≤24]` 重叠但被层 20 全覆盖 | cut20 安全（设计 §4.2）；改切点 >20 会读到 decode 覆盖的旧行 |
| `_index_pages` / `_short_index_pages` / `_active`（每 attention 层，`attention.py:703-744,2040-2058,2122`） | 固定 capacity 的 staging，按 row 切片 | **未 clone** | 是（decode 的 `pages`/`select` kernel 写其 decode 行） | slice 1 每次 `pages` 先写后读；`ForwardContext.__dict__` 的 `_ds41_index_pages` 缓存随每片新 context 清空（`:2122`；`model_runner.py:4783-4802`） | 低/中（依赖新 context；`_short_index_pages` 仅层 <20，slice1 全 `is_ced_decoder` 无此 shape，`attention.py:476,737-744`） |
| `moe_prefill_metadata`（`model_runner.py:2457-2469,4892-4896`；`utils/b12x.py:267-291`） | immutable（`num_tokens`+ranges） | 用 `private_input_batch` 重建（`:4893`） | decode 在其自身 context 重建；不共享 | 私有 immutable | 站点关闭（moe_backend=tilelang → `_b12x_a4_prefill_enabled=False`，`model_runner.py:299-303`）；低 |
| `dp_sync`（`model_runner.py:4783-4802,4890`） | DP=1 为 None | 存引用（不 clone） | 若 DP>1 为共享；scheduler 拒绝 DP>1（`scheduler.py:602-605`） | n/a（站点 DP=1） | 低 |
| `_step_draft_steps` / `_dead_row_cut` / `_last_batch_cg_mode` / `_pending_post_prefill_cache_flush`（`model_runner.py:4901-4904,4988-5004`） | 标量/small tensor | 存入 `PrefillWeaveState` | 是（decode 覆盖 runner 属性） | `_finish_weave_prefill` 在 prefill 采样前恢复 | 低 |
| `execute_model_state` / `prefill_weave_state`（`model_runner.py:4197,4852-4855,4975-5032`） | 单槽 | weave 独立槽 `prefill_weave_state` | decode 用 `execute_model_state`；slice 1 入口 `weave_slice[2]>0` 直接 `_resume_weave_slice`（:4197） | 末片 `_finish_weave_prefill` 填 `execute_model_state` 给 prefill `sample_tokens` | 低 |
| `req_states`（`states.py:36-90`：`all_token_ids/prompt_len/prefill_len/total_len/num_computed_tokens/num_computed_tokens_np/last_sampled_tokens/draft_tokens/next_prefill_tokens/max_seq_len`） | 每请求 | 不 clone（共享请求状态） | 是（decode `update_requests`/`postprocess_sampled` 改 decode 请求行；paused prefill 不在 decode batch） | slice 1 不跑 `prepare_inputs`；prefill 采样用私有 `input_batch.idx_mapping` 读/更共享 req_states 的 prefill 行 | 低/中；靠 E2 逐字段响应验证 |
| `glp steering.rows`（`model_state.py:492-526`；`model.py:1517-1519,1541-1543,1561-1588` 等） | `[max_tokens]` marks | **未 clone**；slice 0 `state.steer_rows` 持共享 view | 若启用：decode `prepare_inputs` `mark_rows`/`zero_` 重写 | slice 1 读共享 view | **站点 `glp:false` 关闭**；启用后是真实跨片缺口 |
| `l2_prefetch` plan/prefetcher 侧流（`l2_prefetch.py:222-234`；`model.py:2028`） | 权重 plan | 静态 plan | decode 用同一 prefetcher issue/join；每片边界 `l2_prefetch.join()`（`model.py:2028`） | slice 1 用静态 plan，片界已 join | 低 |
| `sp_prefill` `SPRows`/`_ROWS`/`_SIDE_STREAMS`/`_GATHER_EVENTS`（`sp_prefill.py:204,337-370,558-747,907-937`） | 205 行起 `SPRows(T,4,rank,unreduced)`；141 行不触发 | `state.sp` 存 SPRows；carry（hidden/residual/mixes 等局部行）在 `PrefillSliceState` | decode ≤24 行 <205 不触发 SP；`_ROWS` contextvar reset（`:931-937`）；侧流 finally `main.wait_stream(side)`（`:558-747`）；async gather 每层 `wait_fn` 被等待（`attention.py:2213-2246`） | slice 1 用 `state.sp`/carry；片界 `wait_sinkhorn`+`l2_prefetch.join`（`model.py:2027-2028`） | medium：8192 首个 SP 跨片路径未实测；窗口 E1/E2 验证 |
| `ForwardContext.__dict__` 缓存 `_ds41_index_pages`/`_ds41_split_metadata`（`attention.py:2122,2420-2478`） | 每 forward | 每片新建 context（`_weave_forward_context` `model_runner.py:4783-4802`） | decode 有独立 context | slice 1 新 context | 低 |
| workspace arena / `_SINKHORN_SCRATCH`（`workspace.py`；`attention.py:2280-2300`；`mhc.py:1311,1487-1490`） | scratch | 每回 `get_simultaneous` 切片 | decode 复用同 lane；async sinkhorn 仅 ≤128 行走 persistent scratch（8192 走同步路径） | slice 1 先写后读；mHC 每层/边界 wait | 低 |

#### L.4.3 8192 行专属路径发现（逐条带 file:line）

1. **encoder-only 早返回在切片语义下正确（且不在 slice 0）**：`ced_decoder_start=20`（`ced.py:25-38`；config
   `compress_ratios[20]=1`），slice 0=层 0–19，slice 1=层 20–39（`model.py:1635-1637`）；层 20 的
   `boundary_encoder_only = boundary_indices is not None and encoder_only`（`model.py:1623`）在 slice 1 触发，执行
   `self.attn.prepare_global_kv(positions, x, sp_rows=sp)`（`model.py:450-452`）后早返回零输出（`model.py:1213-1245` /
   `1701-1733`）。slice 1 是 `is_last=True`，`forward_prefill_slice` 返回 `(early, None)`（`model.py:2018-2024`），
   `_resume_weave_slice` 接受 `slice_state=None`（只有末片会返回 None）并走 `_finish_weave_prefill`（`model_runner.py:4933-4973,
   4975-5032`）。`encoder_only` 在 slice 0 setup 捕获进 `PrefillSliceState`（`model.py:1550-1588`），decode 子步的
   `_stage_ced` 覆盖 `model._ced_encoder_only`（`model_state.py:362-407`）不影响 slice 1（`model.py:1615`）。**无 bug**；
   唯一前提是切点固定 20 且恰两片：若未来切点让含层 20 的片不是最后一片，早返回会丢后续片（MVP 的 `forward_prefill_slice`
   已强制切点 20，`model.py:1983-2008`）。
2. **SP 轨迹**：`resolve_min_rows`（`sp_prefill.py:144-198`）在本站点给 205 行（Boot B 日志 :40），141 行 round4 E1 final
   不触发 SP，8192 触发；`_prefill_slice_setup` `plan_rows`（`model.py:1452-1465`），`PrefillSliceState.sp` 跨片保存
   （`model.py:1561-1588` 等、`1591+`）；片界 `wait_sinkhorn` + `l2_prefetch.join()`（`model.py:2027-2028`）。`SPRows` 侧流
   `_SIDE_STREAMS`/`_GATHER_EVENTS`/`gather_many_async` 在每层用 `wait_fn` 收尾（`attention.py:2213-2246`），
   `project_reduce_scatter`/`_project_exchange` 的 side stream 在 `finally: main.wait_stream(side)`（`sp_prefill.py:558-747`）。
   decode 子步 ≤24 行 <205 不进入 SP（`plan_rows` `:907-919`），`_ROWS` ContextVar 也按层 reset（`:931-937`）。**结论**：SP
   carry 设计上自洽；8192 是首个真实跨片 SP 路径（第 4 轮没走到 decode 子步/slice 1），需窗口 E1/E2 验证。
3. **`_candidates`（层 20，16384×2048 int32=128 MiB）与 `topk_indices_buffer`（16384×512 int32=32 MiB）**：都不在 weave
   clone 里（`model.py:657-661`；`attention.py:726-733`）。切点 20 把写/读分区：encoder 源 2/8/14 与复用层 0–19 全在 slice 0；
   decoder 源 20/24/28/32/36 与复用层 20–39 全在 slice 1；`forward_mqa` 的行号在 CED decoder 里走 `metadata.decoder`
   （`attention.py:973-976`，compacted rows 从 0 开始），层 20 写 `_candidates[row:row_end]`
   （`attention.py:2142-2145`）早于层 24/28/32/36 的读（`:2149-2153`）；`topk_indices_buffer` 也是每源层写后同层/后续层读
   （`:2170-2319,2471`）。decode 子步写的 `[:decode_rows]`（≤24）被 slice 1 源层 20 的同一前缀写覆盖。**结论**：cut20 安全；
   若切点 >20 或行域不连续会读到 decode 覆盖值（设计 §4.2 已列）。**不是 slice 0 崩溃的候选**（slice 0 未用 `_candidates`，
   也不经 decode 子步）。
4. **探针 E1 参考前向对磁盘 Engram 的重复暂存（8192 专属，高度可疑；见 L.4.4 #1）**：`probe_screen/model_runner.py:4998-5056`
   在 `probe_tag`（首个 encoder_only/final 块）时先跑 `inner(...)` 完整前向，再调
   `inner.prepare_disk_engram(..., None)`（`:5030-5045`，`early=None` 会把两个 Engram 层都 stage 一遍，GPU hash ids 拷贝 +
   新序列），然后**又**把参考前向前的 `saved_pending`（含 `_pending_engram_stage`/`_pending_engram_prefetch`）恢复
   （`:5049-5051`）；于是 slice 0 层 1 的循环（`probe_screen/model.py:1702-1713`）再次调用 stage 回调，把层 14 第三次
   stage。`EngramDiskRows.stage` 每次提交 `tokens*24` 查表 job 并推进序列（`engram_rows/rows.py:282-327`）；8192 行 =
   196,608 次/层/job（141 行仅 3,384），层 14 reader 队列排 2 个满量 job。层前向 `Engram.forward` 调 `gather_rows`
   （`engram.py:1136`）→ `engram_rows_gather` 的等待内核（`tilelang/engram_rows.py:126-160,223+`），超时/reader 失败执行
   `trap;`（`:120`；`rows_timeout_s` 默认 10s，`common/engram.py:164-166`、`engram_rows/rows.py:205,232`）。`trap` 在 CUDA
   报 `unspecified launch failure` 并伴随四节点 Xid 43；四节点各自 reader 同样重复，时间点吻合（长提示词 ~03:44:38 →
   Xid 03:44:50，约 12 s；旧 `e3_layers` 片末写所以丢；`e3_prepare_global_kv` 8192 已写说明参考前向的层 0–19/20 已过）。
5. **内存/首次分配**：`_encoder_only_zeros` 16384×5120 bf16 = 160 MiB（`model.py:1707-1733`）+ E1 `ref_out.clone()` 80 MiB
   （`probe_screen/model_runner.py:5014` 后 `clone_tensor_tree`）+ metadata clones 数 MiB；初始 `free_memory=20.21 GiB`
   （Boot B 日志 :102），OOM 不成立。

#### L.4.4 候选根因清单（按可能性排序）+ 窗口内验证手段

| # | 候选根因 | 证据 | 窗口验证手段（本轮已备） |
| ---: | --- | --- | --- |
| 1 | **探针 E1 对磁盘 Engram 的双/三重暂存 → GPU wait 超 10s `trap;` → CUDA 719 + Xid 43（probe-only）** | probe-only 路径（`probe_screen/model_runner.py:4998-5056`）；仅 8192 行查表量 196,608 撞超时（141 行 3,384 已过）；参考前向层 0–19+层 20 已同步通过（e3_prepare_global_kv 8192）；`trap;` 精确对应 `unspecified launch failure`+Xid 43；时间线 ~12s；四节点同时 trap 因四节点各自重复 job | ① `e3_layers` 每层 flush：缺行应在层 1 或 14（Engram 层；层 1 是首个 Engram 层，层 14 是 `layer_hash_index=1`）；若层 0…13 在、层 14 缺 → 锁定层 14。② `e3_phases`：应有 `slice_forward_start`，可能无 `returned` 或 returned 后 `e3_steps` 缺；`e1_*` 全有 → 参考前向/重暂存已走完，死在内核同步。③ §5.3 `CUDA_LAUNCH_BLOCKING=1` + §5.6 四节点日志：Worker Python 栈应落在 `engram_rows_gather` 的 launch（`engram.py:1136`→`rows.py:337`→`tilelang/engram_rows.py:465+`）。④ 下一轮验证/修法：把 probe E1 重暂存改成单次（`prepare_disk_engram(..., None)` 已 stage 两层，只恢复 `_pending_engram_prefetch`、不恢复 `_pending_engram_stage`），或对 `encoder_only` 块跳过 E1 参考前向；也可用已有干净 overlay 臂 `tp4-switched-s1-weave-dev.json`（无 probe/E1）跑同一长提示词区分 probe-only vs 0883。 |
| 2 | **真实 0883 weave/SP 在 8192 行 slice 0 的私有 clone 或内核错误** | 反向证据：同一 private clones + SP 的完整参考前向已过层 0–19 与层 20 `prepare_global_kv` 同步；`forward` 与 `_prefill_slice_layers` 逐行等价（仅 state 保存）；未发现 `InputBuffers`/metadata/CED 字段漏 clone（表 L.4.2）。若存在，可能是双层执行后 KV/scratch 二次写、某 TileLang kernel 对 8192 行边界、或 SP 异步 event 复用的时序问题 | ① `e3_layers` 缺行在非 Engram 层（如 0–13 恰某层）→ 该层内核；② §5.3 `CUDA_LAUNCH_BLOCKING=1` 的四节点 Worker Python 栈直接指出 launch 行；③ 若栈在某 kernel，下一轮加 `TORCH_USE_CUDA_DSA=1` 取 device assert；④ 镜像内是否有 `compute-sanitizer` 离线无法确认（无 docker），窗口可先 `docker exec spark-ds41f which compute-sanitizer`（只读，不在本任务书动作内；有则可下一轮）；⑤ 切换 `tp4-switched-s1-weave-dev.json` 干净 weave（无 probe）对照。 |
| 3 | **探针 E1 参考前向尾部/克隆/首次分配（probe-only）** | `_encoder_only_zeros` 160 MiB + `ref_out` clone 80 MiB 首次在 8192 encoder-only；`columns_mod.zero_`/`torch.zeros`/`clone` 异步；但初始 free 20.21 GiB，OOM 不成立，概率低 | `e3_phases` 停在 `e1_reference_start` 且无 `e1_reference_returned`（死在参考前向）或 `e1_reference_cloned`/`e1_engram_restaged` 之间；`CUDA_LAUNCH_BLOCKING=1` 栈指向对应 torch kernel；全量日志已由 §5.6 取回。 |
| 4 | **encoder-only 切片语义 bug（设计 §6.2 中风险）** | 离线核对：层 20 在 slice 1（最后一片），`state.encoder_only` 捕获，早返回后 `(early, None)` 处理正确，`forward` 与 slice 路径等价；第 4 轮崩溃在 slice 0 前，未到层 20 slice 1；**未发现 bug** | 若 5.2 跑通：E1 `encoder_only` 比较逐位相等 + `e3_layers` 含 slice [20,40] 层 20；若 slice 1 才崩：`e3_layers` 缺行在层 20，`e3_phases` 有 `slice_resume_start`；`CUDA_LAUNCH_BLOCKING=1` 栈定位。 |
| 5 | **`_candidates`/`topk_indices_buffer` 跨片/跨 decode 复用** | 代码核对 cut20 安全：写者先于读者，decode 前缀被 slice 1 源层覆盖（L.4.3 #3）；slice 0 不涉及；未发现 bug | 若 5.2 跑通：E1 final 块 `equal=true` + E2 响应一致；若 slice 1 出数值差/非法访存，`e3_layers` 定位层 20–39，`CUDA_LAUNCH_BLOCKING=1` 栈，再对比 reference full forward。 |
| 6 | **SP carry/侧流跨片（设计 §4.2）** | `state.sp`/局部行 carry 随 `PrefillSliceState`；片界 `wait_sinkhorn`+`l2_prefetch.join`；decode <205 不触发 SP；但 8192 首个 SP 跨片未实测（round4 死在 slice 0） | 若 5.2 跑通：E1 encoder_only/final 逐位、E2 响应一致；若 slice 1 层 20 出错：`e3_layers` 缺层 20/21，`e3_phases` 有 resume_start；`CUDA_LAUNCH_BLOCKING=1` 栈指向 `prepare_global_kv`/`gather_sp_rows`/SP collective。 |
| 7 | **未 clone 的站点关闭字段（`glp`/`fast_prefill`）与共享 req_states** | `glp:false`、无 `--enable-kv-sharing-fast-prefill` → 均未启用；req_states decode 只改 decode 请求行；均不是 slice 0 崩溃路径 | 本轮无需验证；若未来启用 GLP/fast-prefill，先补 clone（`glp.steering.rows` / `FastPrefillBatchMetadata`）再跑 weave。 |

> 说明：`compute-sanitizer` 是否在 `spark-ds41f:copy31-image-1` 镜像内离线无法确认（不 docker）；只列验证手段，不改镜像。

### L.5 第 5 轮任务书的分支修正

第 4 轮长提示词崩溃后，任务书改为先跑 E1 关的 5.2b（`tp4-switched-s1-weave-noe1-dev.json`，`SPARK_DS41F_WEAVE_PROBE_E1=0`），
把 probe-only E1 路径与真实 weave 8192 行路径分开验证。四条证据：`e1_compare.jsonl` 只有 1 行 141-row `final`（`encoder_only` 未写出）；
`e3_prepare_global_kv` 的 8192 行 0.8009 ms 行来自 E1 参考前向；`e1_compare` 只在 slice 完成后（`_finish_weave_prefill`，`probe_ref is not None`）
才写，崩溃位于 `e1_reference_returned` → `prepare_disk_engram` 重暂存 → `e1_setup_done` → slice 0 逐层记录之间；`should_compare` 每 tag
只返回一次 True，8192 行 `encoder_only` 的 E1 一定已跑过。三分支产出：正常（5.2 过）→ E1–E4 报告；E1 崩·B′ 过 → 8192 行 `e3_layers`
逐层表 + 「probe-only E1 路径是崩溃因，真实 weave 路径 8192 行跑通」+ 5.4b 重复；B′ 也崩 → 5.3 diag 栈（也带 E1=0）→ 5.6 取证 → §6 恢复。

### L.6 自检与重 pin

- `test_prefill_yield.py` + `test_aligned_prefill_chunks.py`（`VLLM_PLATFORM=cpu`，`.work/venvu` + `.work/shim`，锁定树
  `7608d714a267`）：上一轮 `48 passed, 2 warnings in 7.45s`。本轮未改 0883/`screen/`/锁（只改 probe overlay、臂、报告与任务书），
  0883 仍是 `7608d714a267f37c8e32dcfedde28dd8c4e88bc2` / tree `a904dc0174fdd7330db872731d557cb947db6680` / patch_count 749。
- E1 关实现：`probe_screen/weave_probe.py` 新增 `e1_enabled()`（仅值 `"0"` 关闭）；`model_runner.py` 的 `if probe:` 在 E1 关时
  不跑参考前向/`prepare_disk_engram` 重暂存、不设 `weave.probe_ref/probe_tag`，仍写 `e4_slices`，并写 `e3_phases`
  `{"phase":"e1_skipped","tag":…,"rows":…}`；`_finish_weave_prefill` 的 `if weave_probe.enabled() and weave.probe_ref is not None`
  在 `probe_ref is None` 时跳过最终 `tensor_compare`（`probe_ref` 默认 None）；`record_layer` 每行带 `rows`，`weave_probe_report.py`
  在 E1 关时按 `e1_skipped` 报 INFO 并跳过 E1 比较，要求 8192 行逐层 `e3_layers`。
- `scripts/brief_check.py`：`209 PASS / 0 FAIL`、`all checks passed`、`refusing stubs: 0 calls`；新增 5.2b 段/`SPARK_DS41F_WEAVE_PROBE_E1=0`/
  `e1_skipped` 检查、5.3 diag 启动块 E1=0 env 检查、5.2b tee 命中 §12 检查、`should_compare` 定义逐字未变检查；noe1 render 对 probe
  只差 `['--env', 'SPARK_DS41F_WEAVE_PROBE_E1=0']`（各 1），diag render 对 probe 只差 `CUDA_LAUNCH_BLOCKING=1` +
  `SPARK_DS41F_WEAVE_PROBE_E1=0` + 2 个 `--env`；6 臂离线 doctor 全 rc=0；report 合成正常 PASS + E1-off PASS + 5 个突变；时间表合计 124，
  三分支 72/92/82。
- 三处咬人：删 §5.2b 段 → `rc=1`、`5 FAIL`（boot/driver 计数、labels、5.2b 段检查、§12 tee）；5.3 diag 启动行 `SPARK_DS41F_WEAVE_PROBE_E1=0`
  改成 `=1` → `rc=1`、`1 FAIL`（5.3 诊断段检查）；把 `should_compare` 改成恒 `True` → `rc=1`、`2 FAIL`（定义未变检查 + `H_PROBE_WEAVE` pin），
  恢复后 sha256 `66e5448d…` 一致。
- 本轮变化 pin（旧→新）：`H_PROBE_MODEL` `6b1bc3a4…` → `dbb895e3f6d0411599b491bea451b39b5f0379a1ec19100423333c4fc8a974ce`；
  `H_PROBE_RUNNER` `a50d4103…` → `efb446a21597313b7d21027f6a1a5efdf36745b2dd2d30a1a108b942e2243554`；
  `H_PROBE_WEAVE` `c3ed6d8a…` → `66e5448d9d68f68bd5716e90879fa728670718971baabd89084f43324fca98e7`；
  `H_REPORT` `915e6e29…` → `035c86ff7df7ba4708fe7148216c8e52c1e68846f43cdee6916aa7bc3806f2f4`；
  `H_DIAG` `c2848908…` → `67b20327b002d77cde01269503736aa57ca317cae89c166fa38d3353355c25e4`；
  `H_NOE1` 新增 `342813b90e082c79912a2b43605849aa69b9f83082639b2271443783f5f82c66`；其余 14 项（含 `H_PATCH=825c4903…`、
  `H_LOCK=9f64c1fb…`、`H_SRC=98a93ff8…`、`H_CAND=348e0a5c…`）不变。
- 清理：跑完最终自检后删 `.work/`（prepared tree）、临时 `config/site.json`、`config/nodes-switched.local.json`；
  `git status --porcelain` 为空。

## L.7 第 5 轮窗口结果（2026-12-18，item 119；E1 崩·B′ 过分支）

回执入仓：`receipts/round5/`（73 个回执文件，610310 字节；来源、筛选、改名、未收清单见 `receipts/round5/README.md`）。
本节数字从回执抄录，来源文件写在每条旁；仅 L.7.5 的三块均值与 L.7.11 的协调员算例是明确标注的派生值，worker 报告独有的数字
（回执文件里没有的）单独标注「worker 报告」。

### L.7.1 分支与用时

- 分支：**E1 崩·B′ 过分支**（§5.2 长提示词崩 → §5.6 取证 → §5.2b B′ 通过 → §5.4b C′ → §5.5 B′ 报告 PASS → §6 恢复 → §7 收尾）。
- 窗口提交 `WINDOW_SHA=497078b37f25c42dbed8e035588a4e095798cfe1`（`receipts/round5/local/0-dispatch.txt` 第 1 行；四节点 `3-relay.txt`）；
  生产提交 `PROD_SHA=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`（`1-prod-sha.txt` 末行；`6-restore.txt`）。
- T0=`2026-12-18T04:26:00Z`（`receipts/round5/local/1-start.txt` 第 1 行；`vars.sh` 的 `T0=1797567960`）。
- 本机回执最晚时间戳 `2026-12-18T04:39:34Z`（`7-final-state.txt` 第 1 行），距 T0 13 分 34 秒。worker_done 报告的收尾
  `2026-12-18T04:40:13Z` 是 worker `date -u`（无对应本机回执文件），距 T0 **14 分 13 秒**（14.2 min）。
  硬线 120 分钟（`0-dispatch.txt` `WINDOW_HARD_MIN=120`）。

### L.7.2 Boot A（controlA）

来源：`receipts/round5/local/5-1-control-boot.txt`、`5-1-control-driver.txt`、`receipts/round5/head-probe/control/responses.json`。

- 启动：`start rc=0`；`API ready at +80.5s`；`cluster ready; memory guards are active on all nodes (+80.9s)`；
  `boot gate ok (controlA)`，`boot rc=0`（文件首行 `2026-12-18T04:27:33Z`）。
- 启动门统计行：
  `reused_true=8 written_zero=8 written_positive=0 reused_false=0 running=4 image_ids=1 image=spark-ds41f:copy31-image-1 x4 profile_ok=4 cmd_1214=4 other_model_lines=0 dev_mode_lines=1 x4 dev_mode_lines=0 x0 switch_lines=7 x4 tier8192=4 threshold=16288 x4 batched=16384 x4 weave_env=none x4 probe_env=none x4 overlay_binds=0 x4 probe_sources=0 x4 weave_log_nodes=0`。
- 驱动：`driver rc=0`；`responses_ok=True bad=[] long_prompt_tokens=25633`；`control gate ok`（`5-1-control-driver.txt` 第 2、6 行）。
- greedy 基线：`head-probe/control/responses.json` 共 **5 条结果**（`decoder-0`..`decoder-3` + `long`），文件 **187 行**，5 条均 `ok=true`。

### L.7.3 Boot B（weaveB，E1 开）崩溃

来源：`receipts/round5/local/5-2-probe-boot-b.txt`、`5-2-probe-driver-b.txt`、`5-6-failed-weaveB.txt`、
`receipts/round5/head-probe/bootB/`、`receipts/round5/failed/failed-weaveB-first-error.txt` 与四节点日志。

- 启动：`start rc=0`；`API ready at +108.3s`；`cluster ready; memory guards are active on all nodes (+108.6s)`；
  `boot gate ok (weaveB)`，`boot rc=0`（文件首行 `2026-12-18T04:29:18Z`）。
- 启动门统计行：
  `reused_true=8 written_zero=8 written_positive=0 reused_false=0 running=4 image_ids=1 image=spark-ds41f:copy31-image-1 x4 profile_ok=4 cmd_1214=4 other_model_lines=0 dev_mode_lines=1 x4 dev_mode_lines=0 x0 switch_lines=7 x4 tier8192=4 threshold=16288 x4 batched=16384 x4 weave_env=20 x4 probe_env=/cache/weave-probe x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`。
- E1 141 行 `equal=true`：`receipts/round5/head-probe/bootB/e1_compare.jsonl` 仅 1 行（`tag=final`、`rows=141`、`reqs=3`、
  `equal=true`；detail 内 tuple len 2：hidden `[141,5120]` bf16 `equal=true` + list len 3 的 3 个 `[141,5120]` bf16 `equal=true`）。
  原文：
  ```json
  {"detail": {"equal": true, "items": [{"dtype": "torch.bfloat16", "equal": true, "kind": "tensor", "shape": [141, 5120], "shape_got": [141, 5120]}, {"equal": true, "items": [{"dtype": "torch.bfloat16", "equal": true, "kind": "tensor", "shape": [141, 5120], "shape_got": [141, 5120]}, {"dtype": "torch.bfloat16", "equal": true, "kind": "tensor", "shape": [141, 5120], "shape_got": [141, 5120]}, {"dtype": "torch.bfloat16", "equal": true, "kind": "tensor", "shape": [141, 5120], "shape_got": [141, 5120]}], "kind": "list", "len": 3}], "kind": "tuple", "len": 2}, "equal": true, "name": "e1_compare", "req_ids": ["chatcmpl-b4f81b8a42b78dd1-8e24a353", "chatcmpl-a35180ba68cff84b-a27bf5d8", "chatcmpl-80f63a392d560626-9b998804"], "reqs": 3, "rows": 141, "tag": "final"}
  ```
- 长提示词崩：`5-2-probe-driver-b.txt`：`driver rc=1`；`capture_before=1 capture_after=1`；
  `e3_layers lines=54 last={"early": false, "layer": 13, "ms": 41.5725, "name": "e3_layers", "rows": 8192, "slice": [0, 20]}`；
  `e3_phases lines=15 last={"index": 0, "name": "e3_phases", "phase": "slice_forward_start", "slice": [0, 20]}`；
  `ABORT: driver rc=1`。`head-probe/bootB/responses.json` 5 条全部 `ok=false`（`error="HTTPError: HTTP Error 500: Internal Server Error"`，
  `secs` 16.793 / 16.793 / 16.792 / 16.792 / 15.289），长请求的 `prompt_token_ids_len=25633`
  （`failed/failed-weaveB-spark-eb1a.log.txt:39`）。`e3_layers` 54 行 = 141-row 块 40 行 + 8192-row 块 L0..L13 共 14 行，
  无 L14 行（崩在记录下一层时）。
- 第一处报错原文（`failed/failed-weaveB-first-error.txt` 第 149–164 行；`spark-141e`/`spark-a89f`/`spark-2fe7` 首处
  Traceback 均在各自日志行 82，栈尾相同）：
  ```text
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]   File "/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py", line 5078, in _start_weave_slice
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]     model_output, slice_state = inner.forward_prefill_slice(
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]                                 ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]   File "/opt/spark-ds41f/candidate/vllm/vllm/models/deepseek_v4_1/nvidia/model.py", line 2043, in forward_prefill_slice
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]     early = self._prefill_slice_layers(state, slice_start, slice_end, ced_indices)
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]   File "/opt/spark-ds41f/candidate/vllm/vllm/models/deepseek_v4_1/nvidia/model.py", line 1696, in _prefill_slice_layers
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]     weave_probe.record_layer(
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]   File "/opt/spark-ds41f/candidate/vllm/vllm/models/deepseek_v4_1/weave_probe.py", line 111, in record_layer
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]     "ms": round(event_ms(start), 4),
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]                 ^^^^^^^^^^^^^^^
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]   File "/opt/spark-ds41f/candidate/vllm/vllm/models/deepseek_v4_1/weave_probe.py", line 88, in event_ms
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]     end.synchronize()
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]   File "/usr/local/lib/python3.12/dist-packages/torch/cuda/streams.py", line 254, in synchronize
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263]     super().synchronize()
  (Worker_TP3 pid=1) ERROR 12-18 04:31:40 [multiproc_executor.py:1263] torch.AcceleratorError: CUDA error: unspecified launch failure
  ```
- 头节点 `EngineCore` 侧（`failed/failed-weaveB-first-error.txt` 第 41–61 行；日志 `failed-weaveB-spark-eb1a.log.txt:177..`）：
  `[core.py:1866] EngineCore encountered a fatal error.` / `Traceback (most recent call last):` →
  `core.py:1850 run_engine_core` → `core.py:1915 run_busy_loop` → `core.py:1976 _process_engine_step` →
  `core.py:1073 step_with_batch_queue` → `core.py:921 _run_weave_step` → `core.py:891 _run_weave_slice` →
  `multiproc_executor.py:558 execute_weave_slice`。`failed-weaveB-spark-eb1a.log.txt:220`：
  `(EngineCore pid=100) ERROR 12-18 04:31:40 [core.py:1866] RuntimeError: Worker 2 failed with error 'CUDA error: unspecified launch failure`；
  `:1053`：`(Worker_TP0 pid=136) ERROR 12-18 04:31:40 [multiproc_executor.py:1263] torch.AcceleratorError: CUDA error: unspecified launch failure`。
- 四节点日志大小（`5-6-failed-weaveB.txt`；入仓改名 `.log.txt`）：`failed-weaveB-spark-eb1a.log` **171938** B、
  `failed-weaveB-spark-2fe7.log` **37639** B、`failed-weaveB-spark-141e.log` **35313** B、`failed-weaveB-spark-a89f.log` **35312** B；
  `failed-weaveB-first-error.txt` **63418** B。

### L.7.4 Boot B′（weaveNoE1，E1 关）

来源：`receipts/round5/local/5-2b-noe1-boot-b.txt`、`5-2b-noe1-driver-b.txt`、`receipts/round5/head-probe/bootB2/`。

- 启动：`start rc=0`；`API ready at +102.4s`；`cluster ready; memory guards are active on all nodes (+102.7s)`；
  `boot gate ok (weaveNoE1)`，`boot rc=0`（文件首行 `2026-12-18T04:32:05Z`）。统计行与 L.7.3 同值：
  `weave_env=20 x4 probe_env=/cache/weave-probe x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`，
  另有 `reused_true=8 written_zero=8 written_positive=0 reused_false=0 running=4 image_ids=1 image=spark-ds41f:copy31-image-1 x4 profile_ok=4 cmd_1214=4 other_model_lines=0 dev_mode_lines=1 x4 dev_mode_lines=0 x0 switch_lines=7 x4 tier8192=4 threshold=16288 x4 batched=16384 x4`。
- 环境门：四节点 `probe_e1=1`（spark-eb1a / spark-141e / spark-a89f / spark-2fe7），`probe E1 env gate ok`（`5-2b-noe1-boot-b.txt` 末 5 行）。
- 驱动：`driver rc=0`；`capture_before=1 capture_after=1`；`responses_ok=True bad=[] long_prompt_tokens=25633`；
  JSONL 行数 `e2_buffers=5`、`e2_decode_substep=5`、`e3_steps=133`、`e3_layers=143`、`e3_prepare_global_kv=4`、
  `e4_slices=10`、`e4_sequence=5`；`probe E1-off phase gate ok`；`e3_layers total=143 rows>=8192=63`；
  `probe B-prime gate ok (8192-row per-layer records complete for slice 0 and layer 20)`（`5-2b-noe1-driver-b.txt` 第 2–15、79 行）。
  目录中无 `e1_compare.jsonl`、`e1_error.jsonl`（`head-probe/bootB2/` 文件清单）。
- `e1_skipped` **5 条**（`head-probe/bootB2/e3_phases.jsonl`；`bootC2` 同 5 条：141 final / 8192 encoder_only ×3 / 1057 final）：
  ```json
  {"name": "e3_phases", "phase": "e1_skipped", "rows": 141, "tag": "final"}
  {"name": "e3_phases", "phase": "e1_skipped", "rows": 8192, "tag": "encoder_only"}
  {"name": "e3_phases", "phase": "e1_skipped", "rows": 8192, "tag": "encoder_only"}
  {"name": "e3_phases", "phase": "e1_skipped", "rows": 8192, "tag": "encoder_only"}
  {"name": "e3_phases", "phase": "e1_skipped", "rows": 1057, "tag": "final"}
  ```

### L.7.5 8192 行逐层时间表

来源：`receipts/round5/head-probe/bootB2/e3_layers.jsonl` 与 `bootC2/e3_layers.jsonl`（各 143 行，其中 `rows=8192` 各 63 行 =
3 块 × 21 行：L0–L19 `slice [0,20]`，L20 `slice [20,40]`）。ms 原样照抄（layer 20 三行在 JSONL 中 `early=true`，其余 `early=false`）。
块序号 1–3 按 JSONL 出现顺序（每块 21 行）分组。

| 块 | slice | layer | B′ ms | C′ ms |
| --- | --- | --- | ---: | ---: |
| 1 | [0, 20] | 0 | 44.2912 | 43.2909 |
| 1 | [0, 20] | 1 | 48.355 | 48.7194 |
| 1 | [0, 20] | 2 | 44.0451 | 44.1613 |
| 1 | [0, 20] | 3 | 43.1569 | 43.7525 |
| 1 | [0, 20] | 4 | 41.9529 | 40.6774 |
| 1 | [0, 20] | 5 | 40.1859 | 40.0708 |
| 1 | [0, 20] | 6 | 40.2862 | 40.22 |
| 1 | [0, 20] | 7 | 40.5803 | 40.3971 |
| 1 | [0, 20] | 8 | 42.9845 | 43.2443 |
| 1 | [0, 20] | 9 | 40.5231 | 40.6347 |
| 1 | [0, 20] | 10 | 40.5442 | 39.9836 |
| 1 | [0, 20] | 11 | 41.4355 | 40.7531 |
| 1 | [0, 20] | 12 | 40.3649 | 40.3015 |
| 1 | [0, 20] | 13 | 40.7539 | 40.642 |
| 1 | [0, 20] | 14 | 50.5863 | 50.4383 |
| 1 | [0, 20] | 15 | 42.1505 | 42.5137 |
| 1 | [0, 20] | 16 | 41.0095 | 40.8157 |
| 1 | [0, 20] | 17 | 41.4383 | 41.1119 |
| 1 | [0, 20] | 18 | 40.6144 | 40.7762 |
| 1 | [0, 20] | 19 | 41.7961 | 41.762 |
| 1 | [20, 40] | 20 | 9.1236 | 9.7177 |
| 2 | [0, 20] | 0 | 34.5756 | 34.4702 |
| 2 | [0, 20] | 1 | 41.8574 | 41.7827 |
| 2 | [0, 20] | 2 | 44.7709 | 44.55 |
| 2 | [0, 20] | 3 | 39.5596 | 39.9413 |
| 2 | [0, 20] | 4 | 39.6547 | 39.7712 |
| 2 | [0, 20] | 5 | 39.6308 | 39.5706 |
| 2 | [0, 20] | 6 | 39.4816 | 39.5837 |
| 2 | [0, 20] | 7 | 40.3488 | 40.4136 |
| 2 | [0, 20] | 8 | 43.265 | 43.6916 |
| 2 | [0, 20] | 9 | 39.9396 | 40.0226 |
| 2 | [0, 20] | 10 | 39.8099 | 40.0976 |
| 2 | [0, 20] | 11 | 40.2098 | 40.5927 |
| 2 | [0, 20] | 12 | 40.462 | 41.1111 |
| 2 | [0, 20] | 13 | 41.2239 | 40.4606 |
| 2 | [0, 20] | 14 | 50.6073 | 50.9972 |
| 2 | [0, 20] | 15 | 41.439 | 41.2886 |
| 2 | [0, 20] | 16 | 40.2635 | 40.5368 |
| 2 | [0, 20] | 17 | 41.0268 | 41.0498 |
| 2 | [0, 20] | 18 | 40.7439 | 40.6695 |
| 2 | [0, 20] | 19 | 41.3525 | 41.4643 |
| 2 | [20, 40] | 20 | 6.6128 | 6.9289 |
| 3 | [0, 20] | 0 | 33.3477 | 34.5445 |
| 3 | [0, 20] | 1 | 43.3819 | 43.5618 |
| 3 | [0, 20] | 2 | 44.2403 | 44.2687 |
| 3 | [0, 20] | 3 | 39.9943 | 39.5297 |
| 3 | [0, 20] | 4 | 39.9549 | 39.7897 |
| 3 | [0, 20] | 5 | 39.9678 | 39.6579 |
| 3 | [0, 20] | 6 | 42.4941 | 43.2044 |
| 3 | [0, 20] | 7 | 40.8908 | 40.0513 |
| 3 | [0, 20] | 8 | 43.9681 | 43.7553 |
| 3 | [0, 20] | 9 | 40.4463 | 40.1856 |
| 3 | [0, 20] | 10 | 40.1553 | 40.0737 |
| 3 | [0, 20] | 11 | 40.4663 | 40.5084 |
| 3 | [0, 20] | 12 | 40.4201 | 41.0632 |
| 3 | [0, 20] | 13 | 40.6194 | 40.8378 |
| 3 | [0, 20] | 14 | 51.5191 | 51.7023 |
| 3 | [0, 20] | 15 | 41.2021 | 40.6732 |
| 3 | [0, 20] | 16 | 40.2409 | 40.0209 |
| 3 | [0, 20] | 17 | 41.1084 | 40.8831 |
| 3 | [0, 20] | 18 | 41.4292 | 41.4424 |
| 3 | [0, 20] | 19 | 41.479 | 41.3729 |
| 3 | [20, 40] | 20 | 7.1307 | 6.7643 |

每层在 3 个块上的均值（派生值：上面 3 个原始 ms 的算术平均，显示 4 位小数）：

| slice | layer | B′ 3 块均值 ms | C′ 3 块均值 ms |
| --- | --- | ---: | ---: |
| [0, 20] | 0 | 37.4048 | 37.4352 |
| [0, 20] | 1 | 44.5314 | 44.6880 |
| [0, 20] | 2 | 44.3521 | 44.3267 |
| [0, 20] | 3 | 40.9036 | 41.0745 |
| [0, 20] | 4 | 40.5208 | 40.0794 |
| [0, 20] | 5 | 39.9282 | 39.7664 |
| [0, 20] | 6 | 40.7540 | 41.0027 |
| [0, 20] | 7 | 40.6066 | 40.2873 |
| [0, 20] | 8 | 43.4059 | 43.5637 |
| [0, 20] | 9 | 40.3030 | 40.2810 |
| [0, 20] | 10 | 40.1698 | 40.0516 |
| [0, 20] | 11 | 40.7039 | 40.6181 |
| [0, 20] | 12 | 40.4157 | 40.8253 |
| [0, 20] | 13 | 40.8657 | 40.6468 |
| [0, 20] | 14 | 50.9042 | 51.0459 |
| [0, 20] | 15 | 41.5972 | 41.4918 |
| [0, 20] | 16 | 40.5046 | 40.4578 |
| [0, 20] | 17 | 41.1912 | 41.0149 |
| [0, 20] | 18 | 40.9292 | 40.9627 |
| [0, 20] | 19 | 41.5425 | 41.5331 |
| [20, 40] | 20 | 7.6224 | 7.8036 |

### L.7.6 片级与子步时间

**`e3_steps` 中 `kind=weave_slice` 的全部行**（来源 `head-probe/bootB2/e3_steps.jsonl` 10 行 + `bootC2/e3_steps.jsonl` 10 行；
均 `cg_mode=NONE`、`cudagraph_runtime_mode=null`）：

| boot | index | slice | rows | reqs | cg_mode | ms |
| --- | ---: | --- | ---: | ---: | --- | ---: |
| B′ | 0 | [0, 20] | 141 | 3 | NONE | 71.857 |
| B′ | 1 | [20, 40] | 141 | 3 | NONE | 76.0204 |
| B′ | 0 | [0, 20] | 8192 | 1 | NONE | 854.2027 |
| B′ | 1 | [20, 40] | 8192 | 1 | NONE | 15.5535 |
| B′ | 0 | [0, 20] | 8192 | 1 | NONE | 825.6707 |
| B′ | 1 | [20, 40] | 8192 | 1 | NONE | 6.8379 |
| B′ | 0 | [0, 20] | 8192 | 1 | NONE | 830.3957 |
| B′ | 1 | [20, 40] | 8192 | 1 | NONE | 7.348 |
| B′ | 0 | [0, 20] | 1057 | 1 | NONE | 186.513 |
| B′ | 1 | [20, 40] | 1057 | 1 | NONE | 81.3155 |
| C′ | 0 | [0, 20] | 141 | 3 | NONE | 72.4543 |
| C′ | 1 | [20, 40] | 141 | 3 | NONE | 76.1705 |
| C′ | 0 | [0, 20] | 8192 | 1 | NONE | 851.4105 |
| C′ | 1 | [20, 40] | 8192 | 1 | NONE | 16.1444 |
| C′ | 0 | [0, 20] | 8192 | 1 | NONE | 827.816 |
| C′ | 1 | [20, 40] | 8192 | 1 | NONE | 7.1592 |
| C′ | 0 | [0, 20] | 8192 | 1 | NONE | 830.3331 |
| C′ | 1 | [20, 40] | 8192 | 1 | NONE | 6.977 |
| C′ | 0 | [0, 20] | 1057 | 1 | NONE | 186.3903 |
| C′ | 1 | [20, 40] | 1057 | 1 | NONE | 81.4633 |

**`e3_prepare_global_kv`**（B′ 驱动 4 行 + C′ 驱动 4 行；C′ boot 期 4 行 warmup 单独列出）：

`head-probe/bootB2/e3_prepare_global_kv.jsonl`（4 行，驱动期间）：
```json
{"ms": 4.1732, "name": "e3_prepare_global_kv", "rows": 8192}
{"ms": 1.3833, "name": "e3_prepare_global_kv", "rows": 8192}
{"ms": 2.2003, "name": "e3_prepare_global_kv", "rows": 8192}
{"ms": 1.3026, "name": "e3_prepare_global_kv", "rows": 1057}
```

`head-probe/bootC2/e3_prepare_global_kv.jsonl`（8 行）：前 4 行为 boot 期 warmup（非驱动），后 4 行为驱动期间：
```json
{"ms": 0.4819, "name": "e3_prepare_global_kv", "rows": 3904}   # warmup
{"ms": 0.8726, "name": "e3_prepare_global_kv", "rows": 7808}   # warmup
{"ms": 1.1423, "name": "e3_prepare_global_kv", "rows": 15616}  # warmup
{"ms": 1.2091, "name": "e3_prepare_global_kv", "rows": 16410}  # warmup
{"ms": 4.7758, "name": "e3_prepare_global_kv", "rows": 8192}
{"ms": 2.056, "name": "e3_prepare_global_kv", "rows": 8192}
{"ms": 1.8215, "name": "e3_prepare_global_kv", "rows": 8192}
{"ms": 1.4388, "name": "e3_prepare_global_kv", "rows": 1057}
```
（`# warmup` 标注是本 README 加的；原 JSONL 行无注释。Boot B 的 `head-probe/bootB/e3_prepare_global_kv.jsonl` 有 5 行：
warmup `rows=3904/7808/15616/16410` 的 0.482/0.8751/1.7262/1.6003 ms，加 E1 参考前向的 `rows=8192` 0.8486 ms。）

**解码子步**（`5-5-report-noe1.txt` 第 28 行；B′ 原始 `e3_steps` 的 `weave_decode` 5 行 ms 为
22.0835、42.1283、43.1722、34.3334、38.0646，中位 38.0646 ms）：
`INFO E3 weave decode substep ms: {"median": 38.06, "rows": [6, 8, 12], "reqs": [1, 4], "cg_modes": ["FULL"]}`。

### L.7.7 §5.5 报告结论

`receipts/round5/local/5-5-report-noe1.txt`（`weave_probe_report.py` 对 control + bootB2 + bootC2）原文 PASS/INFO 行如下；
第 20 行 `INFO E3 last layers:` 与第 23 行 `INFO E3 8192-row per-layer records:` 是超长 JSON 数组，原文见回执文件第 20、23 行
（8192 行数据已整理为 L.7.5 两张表）：

```text
== E1 slice equivalence (full forward vs sliced 0-20 / 20-40)
PASS no e1_error records (0)
INFO E1 skipped (SPARK_DS41F_WEAVE_PROBE_E1=0): 5 e1_skipped phase records
PASS E1 reference comparison skipped as configured
== E2 decode substep interference
PASS weave sequence slice -> decode -> slice observed (5 woven steps)
PASS decode substep events recorded (5)
PASS every decode substep is weave_decode_only
PASS decode substep sampled-token records (5)
PASS shared buffers were overwritten by decode substep (5 of 5)
PASS private prefill position clone stayed unchanged across the decode substep
PASS E2 control vs weave: both response sets are non-empty
PASS E2 control vs weave: greedy responses identical (5 requests)
PASS repeat boot recorded weave steps and decode substeps (5, 5)
PASS repeat boot observed slice -> decode -> slice
PASS E2 weave vs repeat: both response sets are non-empty
PASS E2 weave vs repeat: greedy responses identical (5 requests)
== E3 layer timings (informational)
INFO E3 per-layer record count (ms by layer bucket=143): {"0-9": 1366.79, "10-19": 1382.73, "20-29": 102.49, "30-39": 73.77}
PASS E3 per-layer CUDA event records present
INFO E3 8192-row per-layer median ms: {"0-20": {"0": 34.58, "1": 43.38, "10": 40.16, "11": 40.47, "12": 40.42, "13": 40.75, "14": 50.61, "15": 41.44, "16": 40.26, "17": 41.11, "18": 40.74, "19": 41.48, "2": 44.24, "3": 39.99, "4": 39.95, "5": 39.97, "6": 40.29, "7": 40.58, "8": 43.27, "9": 40.45}, "20-40": {"20": 7.13}}
PASS E3 8192-row per-layer records present (63 layers)
INFO E3 prepare_global_kv rows=[1057, 8192] ms(8192)=[4.1732, 1.3833, 2.2003]
PASS E3 layer-20 prepare_global_kv measured on 8192 rows (3 samples)
INFO E3 weave slice ms by range: {"0-20": [71.86, 825.67, 854.2], "20-40": [6.84, 15.55, 81.32]}
INFO E3 weave decode substep ms: {"median": 38.06, "rows": [6, 8, 12], "reqs": [1, 4], "cg_modes": ["FULL"]}
INFO E3 weave slice rows=[141, 1057, 8192] slices=10
PASS E3 weave slice step timings present
== E4 CUDA graph compatibility
PASS e4 slice records present (10)
PASS every weave prefill slice ran eager (cg_mode NONE)
PASS private prefill input tensors have distinct addresses from the shared input buffers
PASS private attention metadata arrays are distinct from the builder staging arrays
PASS late-admission layer_progress presence recorded
PASS weave steps ran with late admission enabled
PASS decode substeps dispatched FULL CUDA graphs (5 of 5)
weave probe report: PASS
report rc=0
```

（共 25 条 `PASS`、0 条 `FAIL`；其中 `weave slice ms by range` 与 `weave decode substep ms` 是报告脚本以 B′ 目录为 probe_dir
计算的，见 `scripts/weave_probe_report.py`。）

### L.7.8 第一因判断

回执支持的范围：E1 开（weaveB）时长提示词 8192 行块在 slice [0,20] 记录 layer 13 后崩（首错在 `weave_probe.py:88`
`end.synchronize()` 报 `CUDA error: unspecified launch failure`，`head-probe/bootB/e3_layers.jsonl` 54 行止于 layer 13）；
E1 关（weaveNoE1，`SPARK_DS41F_WEAVE_PROBE_E1=0`）后同一 25633 token 长提示词在 B′ 与 C′ 两次完整跑通（3 个 8192 行块 + 1057 行块，
`head-probe/bootB2/e3_layers.jsonl` 与 `bootC2/e3_layers.jsonl` 各 143 行；`5-2b-noe1-driver-b.txt`、`5-4b-noe1-driver-c.txt` 均 `driver rc=0`）。
因此崩溃落在 probe-only 的 E1 参考前向 + 磁盘 Engram 重暂存路径（`SPARK_DS41F_WEAVE_PROBE_E1=0` 会跳过它，且该路径只存在于
`probe_screen/`，不在 0883 补丁里）。

边界：**具体触发内核未定位**（本轮未开 `CUDA_LAUNCH_BLOCKING`，按分支跳过 5.3 诊断启动；只能确认首错在 `record_layer` 的 event
synchronize 处暴露，`head-probe/bootB/e3_phases.jsonl` 显示 8192 行 encoder_only 的 `e1_reference_start/returned/cloned/engram_restaged/setup_done`
走完后进入 `slice_forward_start`）。**不能写成「已证明是 Engram 超时」**：L.4.4 #1 的 10 s `trap;` 机制仍是假设，回执没有测到它。

### L.7.9 恢复与收尾

来源：`receipts/round5/local/6-restore.txt`、`7-final-state.txt`、`7-hold-removal.txt`（其余标注处除外）。

- 恢复：`stop rc=0`；四节点检出回 PROD_SHA=`5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` `dirty=0`；`cluster start --replace --apply`
  `start rc=0`；`API ready at +81.8s`；`cluster ready; memory guards are active on all nodes (+82.0s)`；
  `doctor-live rc=0`（`configuration OK; live cluster matches with 6 warnings`）。
- 四节点状态（`6-restore.txt` 与 `7-final-state.txt`）：每节点 `head=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a dirty=0`、
  `image=spark-ds41f:copy31-image-1 sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`、
  `profile=config/cluster.json`、`running=true`；`engram reused_true=2 written_zero=2 wovenv=0` 每节点 2 行 → 四节点共
  **8 行** `reused=True`、`written_bytes=0`；`health 200`；`"root":"/hub/DeepSeek-V4.1-Flash-1214"`；
  `vllm:num_requests_running… 0.0`、`vllm:num_requests_waiting… 0.0`；四节点均 `no probe process`。
- 收尾状态（`7-final-state.txt`）：`hold_exists=no request_exists=no`、`heartbeat=none`、`watchdog=inactive`；
  `head weave-probe absent`；`head_rt_files=24`、`head_rt_probe_files=32`。
- hold 撤除（`7-hold-removal.txt`）：`hold_pid_before=396938`、`waited=1s alive_after=no`、`hold_file_exists=no`、
  `heartbeat_after=none`、`watchdog=inactive`。
- weave-probe 清除：宿主 `rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe` 因 root 属主失败（worker 报告偏离 5），改用
  `docker exec spark-ds41f rm -rf /cache/weave-probe`；`6-restore.txt` 末行 `weave-probe removed`、`7-final-state.txt`
  `head weave-probe absent`。

### L.7.10 偏离清单（8 条，任务书原文 → 实际 → 为什么）

1. **§1.3 hold 预期与 `/v1/models` 行**：任务书 §1.3 表「开工前 hold 不在（看到 NO HOLD 属预期）；§2.2 新建」并要
   `/v1/models | grep -o '"root"'`；实际 `NO HOLD`/`NO REQUEST` 后按 §2.2 新建 hold（holder=`大都督 (Orca bot, on the owner's behalf) via worker ctx_d13c4e16f834`，
   `since=2026-12-18T04:26:50Z`）；`1-precheck.txt` 只打印 `health 200`/`models 200`，`/v1/models | grep …` 行未打印（同第 4 轮），
   另做只读直查确认 `root=/hub/DeepSeek-V4.1-Flash-1214` 及容器 env 无 weave/probe/dev 变量（后者仅见 worker 报告，无独立回执文件）。
   为什么：按预裁定 1.3；grep 行未打印属任务书命令问题，只补证。来源：`receipts/round5/local/1-precheck.txt`、`2-hold.txt`。
2. **§1.3b 生产提交祖先要求**：任务书 §1.3b 要求生产 HEAD 是 79bc 的后代；实际四节点 HEAD=`5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`
   且 `dirty=0`（是 79bc 的祖先，不是后代）；为什么：按预裁定 1.3b 放行并记 `PROD_SHA`。来源：`1-precheck.txt`、`1-prod-sha.txt`。
3. **§1.4 取窗口提交**：任务书/预裁定 1.4 给出 fork fetch 失败时用本地 HEAD 打 bundle 的备选；实际 `git fetch fork` 成功，
   未用备选；`1-relay-local.txt` 记 `bundle_head=497078b37f25c42dbed8e035588a4e095798cfe1` 与 20 个 `H_*` sha256，`3-relay.txt`
   四节点哈希一致（worker 报告另记 `commits over 5fce=9`，本机回执无此计数）。为什么：正常路径成功。来源：`0-dispatch.txt`、
   `1-relay-local.txt`、`3-relay.txt`。
4. **§5.2 崩溃后的分支**：任务书/预裁定 5.2「长提示词崩 → 先 §5.6 FAIL_ARM=weaveB → 5.2b B′ 过 → 跳过 5.3、5.4，走 5.4b/5.5 B′」；
   实际照此执行，Boot C（weaveC）与 weaveDiag 未跑。为什么：任务书分支规定 + 预裁定 5.2。来源：`5-2-probe-driver-b.txt`、
   `5-6-failed-weaveB.txt`、`5-2b-noe1-driver-b.txt`、`5-4b-noe1-driver-c.txt`、`5-5-report-noe1.txt`。
5. **§5.2b/§5.4b 块首宿主 rm**：任务书块首 `rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe` 因 Boot B 探针文件 root 属主报
   `Permission denied`（块无 `set -e` 继续）；实际改用 `docker exec spark-ds41f rm -rf /cache/weave-probe` 并校验宿主路径消失。
   B′ 在 boot 后清（`bootB2` 仅驱动产物）；C′ 在 boot 前清，boot 期 warmup 向 `bootC2` 写入 4 条 `e3_prepare_global_kv`
   （rows 3904/7808/15616/16410）与 16 条 `e3_steps`，`e3_layers` 仍 143 行，报告用 bootB2 的 3 个 8192 样本仍 PASS。
   为什么：§8 预授权清空/重建该 cache 目录，任务书只在 §6 写了容器内 rm 回退。来源：`head-probe/bootB2/`、`head-probe/bootC2/`、
   `5-5-report-noe1.txt`；宿主 rm 失败细节仅见 worker 报告。
6. **§5.6 first-error.txt 截取**：任务书 §5.6 按首处 Traceback/CUDA/Xid 前后各 40 行截取；实际 `failed-weaveB-first-error.txt`
   的 `spark-eb1a` 段（第 1–82 行）只截到 `_check_response`，最终 `RuntimeError: Worker 2 failed…` 在日志行 220、
   `Worker_TP0` `AcceleratorError` 在行 1053，均在 40 行之外；其余三节点段含完整栈到尾行。为什么：块按 ±40 行原样实现未改块。
   来源：`failed/failed-weaveB-first-error.txt`、`failed/failed-weaveB-spark-eb1a.log.txt:220,1053`。
7. **§7 取回 head probe 的落点**：任务书 §7 取回 head probe；实际放进本机 `~/rt1218s1/head-probe-round5/` 而未覆盖本机旧轮的
   `~/rt1218s1/probe/`；`failed-*` scp 到 `~/rt1218s1/`；`5-5-report-noe1.txt` 仅本机 tee（§5.5 块未在 head tee）。
   为什么：避免覆盖旧轮副本并保留本轮原件。来源：`head-probe/`、`failed/`、`local/5-5-report-noe1.txt`（worker 报告）。
8. **§2.3 在途门**：任务书/预裁定允许在途 120 秒排不空时继续停产；实际 `poll 1: in_flight=0` 直接停产，未触发预裁定 2.3。
   为什么：门一次排空。来源：`receipts/round5/local/2-stop.txt`。

### L.7.11 S1 成本/收益（协调员的算，协调员结论）

以下算式是协调员结论，不是新测量；输入全部来自 L.7.5/L.7.6（并注明来源）。

- 切点 20 把 8192 行块切成两片：slice [0,20] 为 20 层主片，slice [20,40] 为 layer 20 一行（`early=true`，L.7.5）。
  `e3_steps` 的 `weave_slice` rows=8192 ms（L.7.6）：
  [0,20] B′ 854.2027 / 825.6707 / 830.3957，C′ 851.4105 / 827.816 / 830.3331 → **~830 ms 主片**；
  [20,40] B′ 15.5535 / 6.8379 / 7.348，C′ 16.1444 / 7.1592 / 6.977 → **7–16 ms 尾片**。
  （L.7.5 的 layer 20 ms 6.6128–9.7177 与之同量级。）
- 解码子步只能插在两片之间。目标形状延迟改善上限 ≈ 尾片 / (主片 + 尾片)：
  `(7–16) / (830 + 7–16) = 7/846.8 … 16/846.1 = 0.83% … 1.89%` ≈ **1–2%**
  （等价于 `(7–16) / ~840`）。
- 代价：每块多一个解码子步（中位 **38.06 ms**，`5-5-report-noe1.txt` 第 28 行）与两片各一次的固定开销（每块 2 条
  `weave_slice`，`e3_steps` 记录；切片边界固定开销未单独量化，未核）。
- 设计里 N=6/8 的收益要编码**层内多切点**：当前只在层 20 边界切，8192 行块的尾片只有 layer 20 一行（7–16 ms）；只在层边界
  继续切分拿不到 N=6/8 的均衡切片，必须把切点放进层内（编码层内多切点）。

### L.7.12 任务书待修（只记不改）

- (a) §5.2b/§5.4b 块首的宿主 `rm -rf cache/weave-probe` 遇 root 属主失败：应改成容器内 rm，或 `|| true` 后走容器内
  `docker exec`（参照 §6 已有回退）。
- (b) §5.6 头节点段只截到 API 侧首处 Traceback（±40 行），`RuntimeError: Worker 2 failed…` 原文在 40 行之外：窗口应多抓，
  或按 `CUDA error|AcceleratorError|RuntimeError: Worker` 多模式各截一段。
- (c) §1.3 的 `/v1/models | grep '"root"'` 行不打印（连续几轮）：换成直查（例如直接对 `/v1/models` 输出取 root 字段）。
- (d) 探针 E1 参考前向在 8192 行崩：E1 开的臂不应再用于长提示词，或 E1 需要另一条不重暂存 Engram 的对照路径。

### L.7.13 自检

**数字复算**（从 `receipts/round5/` 一条命令；在仓库根目录运行）：

```sh
python3 - <<'PY'
import json, re, statistics
from pathlib import Path
R = Path("experiments/2026-12-18-s1-layer-slice-mvp/receipts/round5")
def raw(p): return [l for l in p.read_text().splitlines() if l.strip()]
def rows(p): return [json.loads(l) for l in raw(p)]
def ms(l): return re.search(r'"ms": ([0-9.]+)', l).group(1)
print("WINDOW_SHA:", (R/"local/0-dispatch.txt").read_text().splitlines()[0])
print("T0:", (R/"local/1-start.txt").read_text().strip(), "| final-state:", (R/"local/7-final-state.txt").read_text().splitlines()[0])
for f in ["5-1-control-driver.txt","5-2-probe-driver-b.txt","5-2b-noe1-driver-b.txt","5-4b-noe1-driver-c.txt"]:
    t=(R/"local"/f).read_text()
    rc=re.search(r"driver rc=(\d+)", t)
    lp=re.search(r"long_prompt_tokens=(\d+)", t)
    print(f, "driver_rc="+rc.group(1) if rc else "driver_rc=?", "long_prompt_tokens="+lp.group(1) if lp else "(none)")
for f in ["5-1-control-boot.txt","5-2-probe-boot-b.txt","5-2b-noe1-boot-b.txt","5-4b-noe1-boot-c.txt"]:
    t=(R/"local"/f).read_text()
    print(f, re.search(r"API ready at \+\d+\.\d+s", t).group(0), re.search(r"boot gate ok \([^)]+\)", t).group(0), re.search(r"boot rc=\d+", t).group(0))
ec=rows(R/"head-probe/bootB/e1_compare.jsonl")
print("bootB e1_compare rows:", len(ec), "equal=true rows:", sum(r.get("equal") is True for r in ec), [(r["tag"],r["rows"],r["reqs"]) for r in ec])
bl=raw(R/"head-probe/bootB/e3_layers.jsonl"); bp=raw(R/"head-probe/bootB/e3_phases.jsonl")
print("bootB e3_layers lines:", len(bl), "| last:", bl[-1])
print("bootB e3_phases lines:", len(bp), "| last:", bp[-1])
for sub in ["bootB2","bootC2"]:
    ph=rows(R/f"head-probe/{sub}/e3_phases.jsonl")
    sk=[r for r in ph if r.get("phase")=="e1_skipped"]
    print(sub, "e1_skipped:", len(sk), [(r["rows"],r["tag"]) for r in sk])
for sl in ([0,20],[20,40]):
    vals=[]
    for sub in ["bootB2","bootC2"]:
        for l in raw(R/f"head-probe/{sub}/e3_steps.jsonl"):
            r=json.loads(l)
            if r.get("kind")=="weave_slice" and r.get("rows")==8192 and r.get("slice")==sl:
                vals.append(ms(l))
    print("weave_slice rows=8192 slice", sl, "n=%d"%len(vals), vals)
for sub in ["bootB2","bootC2"]:
    L=[json.loads(l) for l in raw(R/f"head-probe/{sub}/e3_layers.jsonl")]
    big=[r for r in L if r.get("rows")==8192]
    l20=[ms(l) for l in raw(R/f"head-probe/{sub}/e3_layers.jsonl") if json.loads(l).get("layer")==20 and json.loads(l).get("rows")==8192]
    print(sub, "e3_layers total=%d rows8192=%d layer20_ms=%s" % (len(L), len(big), l20))
wd=[ms(l) for l in raw(R/"head-probe/bootB2/e3_steps.jsonl") if json.loads(l).get("kind")=="weave_decode"]
print("bootB2 weave_decode ms:", wd, "median:", statistics.median(float(x) for x in wd))
rep=(R/"local/5-5-report-noe1.txt").read_text()
for pat in [r"^INFO E3 weave slice ms by range: .*", r"^INFO E3 weave decode substep ms: .*", r"^weave probe report: PASS$", r"^report rc=\d+$"]:
    m=re.search(pat, rep, re.M); print(m.group(0) if m else "MISSING "+pat)
print("report PASS lines:", len(re.findall(r"^PASS ", rep, re.M)), "FAIL lines:", len(re.findall(r"^FAIL ", rep, re.M)))
print("bootB2 prepare:", raw(R/"head-probe/bootB2/e3_prepare_global_kv.jsonl"))
print("bootC2 prepare:", raw(R/"head-probe/bootC2/e3_prepare_global_kv.jsonl"))
PY
```

输出：

```text
WINDOW_SHA: WINDOW_SHA=497078b37f25c42dbed8e035588a4e095798cfe1
T0: T0=2026-12-18T04:26:00Z | final-state: 2026-12-18T04:39:34Z
5-1-control-driver.txt driver_rc=0 long_prompt_tokens=25633
5-2-probe-driver-b.txt driver_rc=1 (none)
5-2b-noe1-driver-b.txt driver_rc=0 long_prompt_tokens=25633
5-4b-noe1-driver-c.txt driver_rc=0 long_prompt_tokens=25633
5-1-control-boot.txt API ready at +80.5s boot gate ok (controlA) boot rc=0
5-2-probe-boot-b.txt API ready at +108.3s boot gate ok (weaveB) boot rc=0
5-2b-noe1-boot-b.txt API ready at +102.4s boot gate ok (weaveNoE1) boot rc=0
5-4b-noe1-boot-c.txt API ready at +88.8s boot gate ok (weaveNoE1C) boot rc=0
bootB e1_compare rows: 1 equal=true rows: 1 [('final', 141, 3)]
bootB e3_layers lines: 54 | last: {"early": false, "layer": 13, "ms": 41.5725, "name": "e3_layers", "rows": 8192, "slice": [0, 20]}
bootB e3_phases lines: 15 | last: {"index": 0, "name": "e3_phases", "phase": "slice_forward_start", "slice": [0, 20]}
bootB2 e1_skipped: 5 [(141, 'final'), (8192, 'encoder_only'), (8192, 'encoder_only'), (8192, 'encoder_only'), (1057, 'final')]
bootC2 e1_skipped: 5 [(141, 'final'), (8192, 'encoder_only'), (8192, 'encoder_only'), (8192, 'encoder_only'), (1057, 'final')]
weave_slice rows=8192 slice [0, 20] n=6 ['854.2027', '825.6707', '830.3957', '851.4105', '827.816', '830.3331']
weave_slice rows=8192 slice [20, 40] n=6 ['15.5535', '6.8379', '7.348', '16.1444', '7.1592', '6.977']
bootB2 e3_layers total=143 rows8192=63 layer20_ms=['9.1236', '6.6128', '7.1307']
bootC2 e3_layers total=143 rows8192=63 layer20_ms=['9.7177', '6.9289', '6.7643']
bootB2 weave_decode ms: ['22.0835', '42.1283', '43.1722', '34.3334', '38.0646'] median: 38.0646
INFO E3 weave slice ms by range: {"0-20": [71.86, 825.67, 854.2], "20-40": [6.84, 15.55, 81.32]}
INFO E3 weave decode substep ms: {"median": 38.06, "rows": [6, 8, 12], "reqs": [1, 4], "cg_modes": ["FULL"]}
weave probe report: PASS
report rc=0
report PASS lines: 25 FAIL lines: 0
bootB2 prepare: ['{"ms": 4.1732, "name": "e3_prepare_global_kv", "rows": 8192}', '{"ms": 1.3833, "name": "e3_prepare_global_kv", "rows": 8192}', '{"ms": 2.2003, "name": "e3_prepare_global_kv", "rows": 8192}', '{"ms": 1.3026, "name": "e3_prepare_global_kv", "rows": 1057}']
bootC2 prepare: ['{"ms": 0.4819, "name": "e3_prepare_global_kv", "rows": 3904}', '{"ms": 0.8726, "name": "e3_prepare_global_kv", "rows": 7808}', '{"ms": 1.1423, "name": "e3_prepare_global_kv", "rows": 15616}', '{"ms": 1.2091, "name": "e3_prepare_global_kv", "rows": 16410}', '{"ms": 4.7758, "name": "e3_prepare_global_kv", "rows": 8192}', '{"ms": 2.056, "name": "e3_prepare_global_kv", "rows": 8192}', '{"ms": 1.8215, "name": "e3_prepare_global_kv", "rows": 8192}', '{"ms": 1.4388, "name": "e3_prepare_global_kv", "rows": 1057}']
```

**任务书检查**（未改 `window-brief.md`）：在 `experiments/2026-12-18-s1-layer-slice-mvp/` 下运行
`python3 scripts/brief_check.py window-brief.md` → `197 PASS / 0 FAIL`、`refusing stubs: 0 calls`、`all checks passed`、`rc=0`
（本机无 `config/nodes-switched.local.json`，render/doctor 检查按脚本输出跳过）。

**凭据扫描**：对入仓文件跑宽匹配（回执 73 文件 0 命中；含本 README 与 `receipts/round5/README.md` 共 75 文件时，命中 1 行，
即下面这条扫描命令的模式行自身——命令文本，不是凭据）：

```sh
grep -rInE 'api[_-]?key|token\s*[:=]|secret|password|BEGIN (RSA|OPENSSH) PRIVATE|ghp_|sk-[A-Za-z0-9]{20}' experiments/2026-12-18-s1-layer-slice-mvp/receipts/round5 experiments/2026-12-18-s1-layer-slice-mvp/README.md
```

注：探针回执里的 `chatcmpl-…` 是请求 id，不是凭据。

## M. 编码层内多切点（0884，2026-12-18，item 119）

> M 节是第 6 轮（多切点）准备记录；窗口结果未跑。0883 补丁字节不变（sha256 `825c49039a57fe8b07df83aa07a40a71c2e3c9bba483be1bdddeaaef85df9237`），新补丁 `vllm/0884-prefill-layer-weave-cuts.patch` 叠在 0883 后（系列 750 个）。

### M.1 0884 的语义与切点校验

- **env**：`SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS`，逗号分隔的切点边界列表（`11` / `6,11,15` / `4,7,11,14,17` / `3,6,8,11,13,15,18`）。语义与 0883 的 cut 20 一致：
  边界 `(0, c1), (c1, c2), ..., (ck, num_layers)`，即 `11` 表示切片 `0-11 / 11-40`（层 0–10 / 11–39，与
  L.7.5 的层均值算出的 453/379 ms 对应）；`6,11,15` 表示 `0-6 / 6-11 / 11-15 / 15-40`。N 片 → engine 在每两片之间
  插一个正常 decode 子步（N−1 个子步；`core.py::_run_weave_step` 已按 `len(slices)` 循环，无须改 core/executor）。
- **主开关**：`SPARK_DS41F_PREFILL_LAYER_SLICES` 保持 0883 语义：unset / 空 / `"0"` 关闭（静默）；其他值仍只接受
  `"20"`，否则 warn 关闭。`WEAVE_CUTS` 只在主开关打开时生效；未设/空 = 0883 行为（切点 `(20,)`）。
- **校验**（`scheduler.py::_resolve_prefill_layer_cuts`）：逗号列表每项必须是非空整数、严格递增且都在 `[1, 39]`；
  任一项不合法 → 打一行 `logger.warning` 并按「未设」处理（回退 0883 默认切点 20）。解码侧切点（>20）本期拒绝：
  也走同一 warn + 回退默认切点 20（原因见 M.6 #1）。
- **模型**（`model.py::forward_prefill_slice`）：支持任意连续切片；`state.layers_completed` 校验下一片 `slice_start`
  接续上一片 `slice_end`；`slice_start > ced_decoder_start` 明确报错；`encoder_only` 早返回只允许在最后一片（编码层内切点
  `≤20` 保证含层 20 的最后一片是最后一片）。日志行：`prefill layer weave: cuts=<cuts> slices=<ranges> (SPARK_DS41F_PREFILL_LAYER_SLICES=20); ...`。
- **状态保存**（按设计 §4.1 逐项）：
  1. `topk_indices_buffer`：选**保存/恢复**（非双缓冲）。每片结束（非末片）`capture_slice_shared_buffers` 把
     `topk_indices_buffer[:full_num_tokens]` 拷进私有快照；下一片开始前 `restore_slice_shared_buffers` 拷回。理由：attention
     在构造时持有该 buffer 引用（`attention.py:640`），decode 的 FULL CUDA graph 捕获时也绑定原 buffer 地址；交换整个
     buffer 需要改所有层引用并可能破坏已捕获图，保存/恢复只多 16 MiB 快照（8192 行）且不影响图。
  2. Engram：`PrefillSliceState` 在 slice 0 setup 时 `capture_engram_state` 快照 `prepared_engram_hashes[:rows]`
     与 `engram_hash.num_tokens`；下一片若包含 Engram 层（层 1 或 14），`restore_resumed_slice_state` 恢复两者，并对该片内的
     Engram 层重新执行 `engram.stage_rows(rows, current_stream(), None)`（磁盘表，从恢复后的 hash 平面重排 reader 行）或
     `engram.prepare_embeddings(...)`（常驻表）；同时清掉旧的 `pending_engram_stage`，保留 `pending_engram_prefetch`。
     0883 在 runner 里的 `_snapshot_engram_hashes/_restore_engram_hashes` 已移入 model（见 M.6 #10）。
  3. 其余共享状态按 0883 的 clone/私有方案（M.2 表逐项列出）；`sp`/carry、mHC `wait_sinkhorn`、`l2_prefetch.join()` 在每个
     非末片边界执行。

### M.2 字段级覆盖表（编码层内切点版）

符号：`P`=`clone_prefill_private`、`B`=`clone_input_batch`、`M`=`clone_metadata_for_weave`（见 L.4.2）；新文件/新代码行号指
锁定树 `47280da827d7`（tree `20bd0ac478d8`）。

| 字段 / 缓冲 | 按 rows 写/读？ | 解码子步会改它吗？ | 下一片读哪个 | 0884 处理 / 风险 |
| --- | --- | --- | --- | --- |
| `topk_indices_buffer` `[16384,512]` int32（`model.py:657-661`；`attention.py:2170-2319,2471`） | 是（prefill 全行 `[:rows]`；decoder 压缩行 ≤128/请求） | 是：index source 层 2/8/14/20/24/28/32/36 写 `[:decode_rows]` | 恢复后的共享 buffer 前缀 | **保存/恢复**：`capture_slice_shared_buffers` / `restore_slice_shared_buffers`；每片边界拷 `[:full_num_tokens]`（16 MiB @8192）。CPU 咬人测试覆盖；GPU 跨片 SP 路径未实测（未核） |
| `_candidates` / `_candidate_lens`（层 20，`attention.py:726-733`） | 压缩行域（≤128/请求） | 是（decode 层 20 写 `[:decode_rows]`） | 层 24/28/32/36 读 source 的压缩行 | 切点 `≤20` 时层 20 与所有 decoder 层都在最后一片，无跨片复用，未克隆；>20 切点在 scheduler 校验拒绝（M.6 #1） |
| `prepared_engram_hashes` `[max_tokens,2,24]` int64（`model.py:809-829`） | 是 | 是：decode `prepare_disk_engram`（`model_state.py:477-486`）与 `forward` 写 `[:decode_tokens]` | 恢复后的共享 buffer | `capture_engram_state` 快照 `[:rows]`；含 Engram 层的切片前 `restore_engram_state` 拷回。CPU 测试覆盖；GPU 未实测（未核） |
| `engram_hash.num_tokens`（`[1]` int32，`common/engram.py:282-300`） | 每步 token 数 | 是：decode `run_native` 写 decode 行数 | `gather_rows` 的 owned 判定 | 与 hash 平面一起快照/恢复（`engram_num_tokens_snapshot`） |
| Engram stage rows：`engram.staged_rows`（磁盘表跨层共享 `layout._shared_disk_staged_rows`）、`_disk_prepared_tokens`、`EngramDiskRows.ids`/reader 序列（`common/engram.py:849-865,952-980,1081-1103`） | 查表数 `rows*24`（8192=196,608/层） | 是：decode `prepare_disk_engram` 改写 `_disk_prepared*`、重新 stage decode 行、reader 队列推进 | 下一片 Engram 层 `forward` 的 `gather_rows` | 0884 在含 Engram 层的恢复切片前用恢复后的 hash 平面重新 `stage_rows(rows, current_stream(), None)`（磁盘表；常驻表重跑 `prepare_embeddings`）；`staged_rows` 本身不克隆，由该层 `gather_rows` 覆盖前缀。代价：N=2/4 每块多一次层 14 stage（196,608 查表 @8192）。CPU fake 覆盖；**真实 reader/GPU 行为未核** |
| `_pending_engram_stage` / `_pending_engram_prefetch`（`model.py:756-757,1190-1199`） | 回调 | 是：decode `prepare_inputs` 把 prefetch 置 None/重设；stage 由 decode 自己的 prepare 管理 | 只有下个含 Engram 层切片之前 | 状态存 `PrefillSliceState`；恢复切片重排 stage 后清掉旧的 `pending_engram_stage`，保留 `pending_engram_prefetch`（下块预取） |
| `InputBuffers.input_ids/positions/is_padding/logits_indices/query_start_loc/seq_lens/expanded_*`（`input_batch.py:19-61`） | 是 | 是（decode `prepare_inputs` 原地写） | 私有 clone（`P`+`B`） | 0883 私有 clone，不变；CPU 测试与 probe E2 覆盖 |
| `InputBatch` 标量/host numpy 数组（`input_batch.py:62-165`） | 是 | 是（decode 重新构造） | 私有 clone | 0883 `clone_input_batch`；`fast_prefill` 站点关闭（同 L.4.2） |
| `DeepseekV41Metadata` 张量/scalars、`decoder` 嵌套、`swa_replay_start`、`routing_mask`（`sparse_mla.py:23-45,84-190`；`ced.py:374-403`） | 是 | 是（builder staging 与 decode `_stage_ced` 重写） | 私有 metadata clone（新 forward context） | 0883 `clone_metadata_for_weave`，不变 |
| CED `indices` / `CEDState.*` / `_ced_encoder_only`（`ced.py:180-195,277-370`；`model_state.py:343-407`） | 是 | 是（decode `_stage_ced`） | 私有 `ced_indices` clone + `state.encoder_only` | 0883 方案，不变；切片内 CED 字段继续存在 `PrefillSliceState` |
| `slot_mappings_by_layer` / `slot_mappings` / `is_padding` | 是 | 是（decode `compute_slot_mappings` / padding_rows） | 私有 clone | 0883 `_weave_forward_context` |
| `lookback_token_ids`（`model_state.py:118-123,465-476,527-528`） | `[max_reqs,3]` | 是（decode gather_lookback） | 私有 `P` clone；Engram setup 后不再读（切点 ≤20 时 slice 0 已 setup） | 0883 方案；resumed slice 使用恢复后的 hash 快照，不重跑 hash |
| `state.sp` / SPRows / SP carry / mHC async sinkhorn / `l2_prefetch` | 是（SP 只在 ≥205 行） | decode ≤24 行不触发 SP（`sp_prefill.plan_rows`）；decode 用自己的 prefetch/sinkhorn | `PrefillSliceState.sp` 与 carry；每片边界 `wait_sinkhorn` + `l2_prefetch.join()` | 0883 方案扩展到每个切点；8192 行 SP 跨编码切点未实测（未核） |
| `_sink_columns` `[max_tokens,hc_mult]` f32 | 是 | 是（decode finalize 写前缀） | 末片 finalize/encoder-only 清零重写 `[:full_num_tokens]` 后采样 | 不克隆；依赖 finalize→采样顺序（同 L.4.2，低风险） |
| `_sink_decoding` `[max_reqs]` int8 | 是 | 是（decode `_set_sink_decoding` 写前缀） | 恢复后的共享掩码 | 0883 第 4 轮修复：每片恢复 + 采样前恢复（`capture/restore_sink_decoding`），不变 |
| `_encoder_only_zeros` | 持久 cache | 否 | slice 1/末片复用 | 持久 cache，不变 |
| `execute_model_state` / `prefill_weave_state` 单槽 | n/a | decode 用 `execute_model_state`；slice 用 `prefill_weave_state` | 末片转 `execute_model_state` | 0883 方案，不变 |
| `req_states` / `block_tables` / KV cache / paused prefill 请求 | 每请求 | decode 只排非 paused decode 请求（`schedule_weave_decode`）；KV 块按请求隔离 | 被 paused 的 prefill 请求不参与 decode 子步 | 0883 方案；CPU 状态机测试覆盖 placeholder 平衡 |
| `_index_pages` / `_short_index_pages` / `_active`（每 attention 层 scratch，`attention.py:703-744,2040-2070`） | 按行 staging | 是（decode 写自己的行） | 每片新 ForwardContext；每次 attention `select_rows` 先写 pages 再读 | 不显式快照；依赖每层调用先写后读。GPU 跨切点未独立验证（未核） |
| `glp` steering rows（`glp_rows.py`；`model_state.py:492-526`） | `[max_tokens]` marks | 若启用，decode `mark_rows/zero_` 重写 | slice 1 读共享 view | 站点 `glp:false` 关闭；启用后是真实跨片缺口（同 L.4.2，不在本期） |
| `model.py` 切片 carry：hidden/residual/post_mix/res_mix/pre_mix/positions/input_ids/engine mask/aux/`pending_aux_out`/`final_aux_recon` | 是 | decode 不读 `PrefillSliceState` | `PrefillSliceState` 字段逐片写回 | 0883 方案；`layers_completed` 校验连续性；aux 层 37–39 总在最后一片（切点 ≤20） |
| `late_admission` `layer_progress` / `routed_experts_capturer` / `step_timing` | n/a | decode 子步正常 record | weave slice RPC 返回 None；末片 finish | 0883 方案，不变 |
| `ForwardContext.__dict__` 缓存 | 每 forward | decode 独立 context | 每片新 context | 0883 方案，不变 |

### M.3 CPU 测试、咬人与自检

- **测试命令**（`VLLM_PLATFORM=cpu`，`.work/venvu` + `.work/shim`，按 skill `spark-ds41f-local-vllm-scheduler-tests`）：
  ```
  CD=<locked tree .work/build/vllm-19f2c20ed4d6-e1e2a07a/src/vllm>
  PYTHONPATH=<repo>/.work/shim:$CD VLLM_PLATFORM=cpu <repo>/.work/venvu/bin/python -m pytest \
    tests/v1/core/test_prefill_yield.py tests/v1/core/test_aligned_prefill_chunks.py -q -p no:cacheprovider
  ```
  结果：`55 passed, 2 warnings in 7.56s`（旧 48 + 新 7：`test_prefill_weave_cuts_env_and_slices` 1；
  `test_weave_multicut_engine_sequence_and_placeholder_ledger` 参数化 4（cuts `11` / `6,11,15` / `4,7,11,14,17` /
  `3,6,8,11,13,15,18`）；`test_weave_slice_state_topk_save_restores_after_decode` 1；
  `test_weave_slice_state_engram_save_restores_and_restages_after_decode` 1）。
- **测试断言**：每条多切点测试用真实 `AsyncScheduler` + fake executor 跑 `EngineCore._run_weave_step`，断言
  slice(index 0..N−1, last 标记, 层范围) 与 decode 子步严格交替、N−1 次 decode 执行、`update_from_output` 顺序、
  placeholder 平衡（`num_output_placeholders==0`、`num_in_flight_tokens==0`、paused 集合清空）。默认关：旧 48 例照跑
  （含 `test_prefill_weave_off_by_default...` 与 0883 的 cut20 调用序测试）。
- **咬人（保存逻辑去掉 → FAIL）**：把 `capture_slice_shared_buffers` 的私有快照改为 `snapshot = buffer[:count]` 视图、
  `capture_engram_state` 的 `hashes[:count].clone()` 改为 `snapshot = hashes[:count]` 视图（即去掉拷贝保存逻辑），
  解码子步改写前缀后快照被同步改写，两条咬人测试都失败（实际输出）：
  ```
  FF                                                                       [100%]
  FAILED tests/v1/core/test_prefill_yield.py::test_weave_slice_state_topk_save_restores_after_decode - AssertionError: assert False
   +  where False = <built-in method equal ...>(tensor([[-77, -77, -77, -77],
          [-77, -77, -77, -77], ...], dtype=torch.int32), tensor([[ 0,  1,  2,  3], ...], dtype=torch.int32))
  FAILED tests/v1/core/test_prefill_yield.py::test_weave_slice_state_engram_save_restores_and_restages_after_decode - AssertionError: assert False
   +  where False = <built-in method equal ...>(tensor([[[-55, -55, ...]]]), tensor([[[  0,   1, ...]]]))
  2 failed, 45 deselected, 2 warnings in 0.81s
  ```
  恢复 `prefill_weave.py` 后复跑：`55 passed`。
- **任务书检查**：
  - 旧任务书（未改 `window-brief.md`）：`python3 scripts/brief_check.py window-brief.md` →
    `209 PASS / 0 FAIL`、`refusing stubs: 0 calls`、`all checks passed`、`rc=0`（历史 pin 对 `b9498c392` 的
    冻结文件核对；见 M.6 #4）。
  - 新任务书：`python3 scripts/brief_check_multicut.py` → `161 PASS / 0 FAIL`、`0 FAIL`、`all checks passed`、`rc=0`；
    含静态/时间表（行合计 61、正常 53、失败 51）、stop gate 4 例、boot-gate-multicut 16 例、multicut 报告合成 PASS +
    3 突变、咬人 1 条、`refusing stubs: 0 calls`。
  - 清理 `.work/` 与拷贝的 `config/site.json`/`config/nodes-switched.local.json` 后复跑：旧 `197 PASS / 0 FAIL`、新
    `155 PASS / 0 FAIL`，均 `all checks passed`、`refusing stubs: 0 calls`（只跳过依赖本机 config/.work 的 render/doctor/
    screen canonical 检查，其余静态/仿真/报告/咬人检查全跑）。
- **6/11 臂 doctor**：离线 `bin/spark --cluster-config <arm> doctor`（ssh/scp/sftp/rsync 拒绝桩, 调用 0）：
  `control-dev 15 warnings rc=0`、`probe-dev 17 rc=0`、`noe1 18 rc=0`、`diag 19 rc=0`、`weave-dev 16 rc=0`、
  `s1-weave 0 rc=0`、新 `control-probe 17 rc=0`、`cuts-n2 19 rc=0`、`cuts-n4 19 rc=0`、`cuts-n6 19 rc=0`、
  `cuts-n8 19 rc=0`（全部 rc=0）。
- **render 差异**：`cuts-n2` 对 `noe1` 只多 `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=11` + 1 个 `--env`；`cuts-n4` 只多
  `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=6,11,15` + 1 个 `--env`；`control-probe` 对 `control-dev` 只多 13 个 bind-mount
  （26 token）+ `SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe` + `SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1`（2 env 对=4 token），
  共 30 token 差异。

### M.4 锁标识（新旧对照）

| 项 | 旧（0883） | 新（0884，750 补丁） |
| --- | --- | --- |
| `patch_head` | `7608d714a267f37c8e32dcfedde28dd8c4e88bc2` | `47280da827d7f51eb547c054f79830818dd37c1a` |
| `expected_tree` | `a904dc0174fdd7330db872731d557cb947db6680` | `20bd0ac478d831fdeda51dddae2f733663e162a6` |
| `patchset_sha256` | `4248ac0dde54b9f05412075a20f6b18ae4f4d7ba03327f02d05fe65231402afa` | `f71628c59deccf03256daa43251fc31adfb7ce1b55fb1af0043a8fbfb462ab62` |
| `patch_count` | 749 | 750（`upstreams.lock.json` 的 `patch_count` 手改为 750；`build prepare --lock` 只自动改 head/tree/patchset/source） |
| 0883 补丁 | sha256 `825c49039a57fe8b07df83aa07a40a71c2e3c9bba483be1bdddeaaef85df9237` | 字节未改（同左） |
| 0884 补丁 | — | `vllm/0884-prefill-layer-weave-cuts.patch`，sha256 `15bfc5372e1394e001523afef0485511e8692e64258581c02fbf1855e5c87c7e` |

重锁命令：`PATH=$PWD/.work/nossh:$PATH bin/spark --cluster-config experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave.json build prepare --lock --only vllm </dev/null`（离线，prepared 目录 `.work/build/vllm-19f2c20ed4d6-e1e2a07a`，`HEAD=47280da827d7`、`HEAD^{tree}=20bd0ac478d8`，拒绝桩调用 0）。
新臂（都 extends `tp4-switched-s1-weave-noe1-dev.json`，继承 E1=0/13 挂载/weave env）：
`tp4-switched-s1-weave-cuts-n2-dev.json`（`..._WEAVE_CUTS=11`）、`cuts-n4`（`6,11,15`）、`cuts-n6`（`4,7,11,14,17`）、
`cuts-n8`（`3,6,8,11,13,15,18`）；对照臂 `tp4-switched-control-probe-dev.json`（extends control-dev：13 挂载 +
`WEAVE_PROBE_DIR` + `SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1`，无 weave 变量）。

### M.5 协调员的 N 估算表（引用，含限定原文）

协调员估算（来源：派工 §1，输入只有两项实测：每层时间与 38 ms 解码子步）：

| N | 切点（层号之后） | 各片 ms | 最长片 | 多插解码子步 | 块变慢 |
|---|---|---|---|---|---|
| 2 | 11 | 453 / 379 | 453 | 38 ms | +4.6% |
| 4 | 6, 11, 15 | 248 / 205 / 173 / 206 | 248 | 114 ms | +13.7% |
| 6 | 4, 7, 11, 14, 17 | 167 / 121 / 164 / 122 / 133 / 124 | 167 | 190 ms | +22.9% |
| 8 | 3, 6, 8, 11, 13, 15, 18 | 126 / 121 / 81 / 124 / 81 / 92 / 123 / 82 | 126 | 266 ms | +32.0% |

**限定原文（必须随表引用）**：「这是**协调员的估算**，输入只有两项实测（每层时间、解码子步 38 ms），**没有**算：
(a) 每片一次的固定开销（私有 clone 的建立/恢复、两次 host 往返——141 行时它让总时间 +30%，8192 行时占比待量）；
(b) 解码子步在更多解码请求时的耗时（38 ms 是 1–4 请求的中位）；(c) 与 0751 的 K=2 插步叠加。所以真实开销比表里大。」

本实现还增加三项表里未计的成本：(i) 每块首片 setup 快照 `prepared_engram_hashes`（约 3 MiB）+ 每次片边界
`topk_indices_buffer[:rows]` 保存/恢复（16 MiB×2 @8192）；(ii) N=2/4 每块一次额外的层 14 磁盘 Engram 重 stage
（196,608 查表/块，若 cut ≤14）；(iii) 每片边界 `current_stream().synchronize()` / `wait_sinkhorn` / `l2_prefetch.join()`。
真实数值只能由新窗口测（`window-brief-multicut.md`）。

### M.6 偏离清单（每条带复现/证据）

1. **拒绝 >20 的解码侧切点**：任务书允许「做不干净就在校验里拒绝 >20 的切点并写明」。`_resolve_prefill_layer_cuts`
   对 `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS` 中任何 `>20` 的项打一行 warn 并按未设处理（回退默认切点 20）；原因：
   `encoder_only` 在层 20 早返回，切在 20 之后会让非末片早返回/丢后续片，且 `_candidates`/`_candidate_lens`（128 MiB）
   的跨子步保存会进入本期未覆盖的压缩行域。复现：`test_prefill_weave_cuts_env_and_slices` 的 invalid 列表含 `"24"`、
   `"11,24"`；`scheduler.py:1055-1064`。
2. **Engram stage rows 用「恢复 hash + 重 stage」而非拷贝 100 MiB `staged_rows`**：判别层 14 落在后片时 decode 的
   `prepare_inputs` 已把 `_disk_prepared_tokens` 改成 decode 行数并重排 reader，故恢复切片前对片内 Engram 层调用
   `stage_rows(rows, current_stream(), None)`（磁盘表）或 `prepare_embeddings`（常驻表）。代价是每块多一次层 14 查表
   （M.5 (ii)）。复现：`prefill_weave.py::restore_resumed_slice_state`；CPU 测试
   `test_weave_slice_state_engram_save_restores_and_restages_after_decode` 的 fake `stage_rows`/`prepare_embeddings` 断言。
3. **`topk_indices_buffer` 选保存/恢复而非双缓冲**：理由见 M.1；复现：`prefill_weave.py::capture_slice_shared_buffers`
   / `restore_slice_shared_buffers`；咬人输出见 M.3。
4. **`screen/` 12 副本更新到 0884 锁定树**（任务书可写范围列表未列 `screen/`，但探针/对照臂的 13 个 bind-mount 直接挂它；
   不更新则窗口跑的是 0883 代码，新 env 不生效）。`screen/scheduler.py`、`model.py`、`model_runner.py`、`prefill_weave.py`
   随新锁定树重生成；旧 0883 补丁与锁未变。复现：`cmp screen/<f>` 对 `.work/build/vllm-19f2c20ed4d6-e1e2a07a`（M.3 已跑 12/12 一致）。
5. **旧任务书冻结但 pin 校验需历史基线**：`window-brief.md` 未改；它写死的旧 H_* pin 对应 round5 提交
   `b9498c392`。`scripts/brief_check.py` 对当前文件不匹配的 pin 用 `git show b9498c392:...` 复核（输出标注
   `historical pin at b9498c392; file changed by 0884`），并把当前锁/series 事实更新为 750/0884。复现：`brief_check.py window-brief.md`
   的 `H_LOCK`/`H_SRC`/`H_CAND`/`H_SERIES`/`H_PROBE_*`/`H_SCREEN_SCHED` 行。
6. **新增对照探针臂 `tp4-switched-control-probe-dev.json` + 只读 wall 钩子**：生产镜像 `copy31-image-1` 没有
   `prefill_weave.py`，`probe_screen/model_runner.py` 顶层 import 它，故对照臂也挂同 13 个 overlay 文件（0884 代码加载但
   weave 关：无 SLICES/CUTS），用 `SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1` 单独开钩子；钩子只在
   `weave_slice is None && !weave_decode_only && has_prefill` 时 `torch.cuda.synchronize()` + `perf_counter` 包住 eager
   prefill forward，写 `e3_prefill_wall.jsonl`，不改任何模型输入/输出（仅时间戳）。复现：`probe_screen/model_runner.py:4639-4651,4733-4746`；
   `weave_probe.py::prefill_wall_enabled`；render 差异 M.3。
7. **新增 `scripts/boot-arm-multicut.sh`、`boot-gate-multicut.sh`、`weave_multicut_report.py`，未改旧脚本**：旧任务书 pin 住
   `boot-arm.sh`/`boot-gate.sh`/`weave_probe_report.py`；新任务书沿用同一逻辑但增加可选 `CUTS` 参数、`weave_cuts`/`wall_env`
   容器 env 门、`controlprobe` 模式和 per-N 报告（最长片/各片/解码子步数与总 ms/块 wall vs Boot A）。复现：M.3 的 16 例
   boot-gate 仿真与 3 例报告突变。
8. **`upstreams.lock.json` 的 `patch_count` 手改 750**：`bin/spark build prepare --lock --only vllm` 只同步
   `patch_head`/`expected_tree`/`patchset_sha256`（source）与 `patch_series`（lock），不写 lock 的 `patch_count`
   （`spark_ds41f/build.py:784-800`）。复现：`jq .sources.vllm.patch_count upstreams.lock.json`。
9. **Engram 快照从 runner 移入 `PrefillSliceState`**：0883 在 `model_runner.py::_snapshot_engram_hashes/_restore_engram_hashes`
   里快照/恢复；0884 为在恢复切片前重 stage Engram 并把 `engram_hash.num_tokens` 一并纳入，删掉 runner 两个方法与
   `PrefillWeaveState.engram_snapshot/engram_num_tokens` 字段，改由 `model.py::_prefill_slice_setup` 快照到
   `PrefillSliceState`（`engram_snapshot`/`engram_num_tokens_snapshot`），恢复由 `restore_resumed_slice_state` 完成。
   复现：`git grep engram_snapshot`（旧字段只在 git 历史）；补丁 0884 hunk。
10. **E1 未跑 / 8192 行逐位对照本期做不了**：所有 weave 臂继承 `SPARK_DS41F_WEAVE_PROBE_E1=0`（第 5 轮已证 E1 参考前向在
    8192 行块崩，探针自身问题）；本窗口只做 greedy 输出硬门 + 性能；E1 逐位等价仍需后续窗口。复现：noe1 臂 json；
    旧任务书 L.7.12(d)。
11. **N=6/N=8 臂只建不跑**：`cuts-n6`/`cuts-n8` 臂与 doctor rc=0 已备；`window-brief-multicut.md` 只跑 N=2 与 N=4
    （任务书要求）；未核 GPU 行为。
12. **未核清单**：Engram 层 1/14 重 stage 的真实 GPU reader 队列/`staged_rows` 共享缓冲行为只做了 CPU fake 断言与静态核对
    （离线无法确认层 1 与 14 两个 source 的真实 reader 序列在 8192 行下无竞态）；`topk_indices_buffer` 恢复在 8192 行 SP +
    多切点下的真实 GPU 结果未实测；切点 >14 无 Engram 后片的 CPU 分支也未单独测试 GPU；探针 hook 的 wall/片 ms、greedy
    硬门、恢复三节点状态全部是窗口-only，本机只做了离线测试/检查（55 passed、两份 brief_check、doctor/render）。

## N. 档位 2048 + 切点 20 组合窗口准备（2026-12-18，item 119）

> N 节是第 7 轮（组合窗口）离线准备记录；窗口结果见 N.5（2026-12-18 已跑完四臂）。0883/0884 补丁、锁、`source.json`、`window-brief.md`、
> `window-brief-multicut.md`、`probe_screen/`、`screen/` 均未改动；未重锁。

### N.1 这个窗口回答什么

依据重估报告 `2026-12-18-reassessment/reassessment.md` §3 第 1 条（协调员已定，不重估）：在多切点窗口之前，先量
「调度器档位 2048 + 现有 0883 切点 20」的组合。理由：切点 20 把块切成主片 + 尾片，解码子步插在两片之间；块越小主片越短——
2048 档时主片估算 ~200 ms、尾片 ~10 ms，最长等待与多切点 N=4（248 ms）相当，但不需要编码层内切点的状态保存
（0883 已在真实 weave 路径跑通 8192 行，第 5 轮）。

**这是协调员的估算，没有实测**：2048 行的块时间只有 12-17 突发窗口的墙钟口径（那个窗口没有 weave）。本窗口把两件事分开量：
- **(A) weave 的收益**：同档位下切点 20 的 weave 开/关，解码请求的最长等待差多少；
- **(B) 档位的代价**：2048 vs 8192 的整块 wall 与最长提示词 wall 差多少（12-17 量过：最长提示词 +55%，但那是无 weave 的档位 A/B）。

窗口任务书：`window-brief-tier2048-weave20.md`。四个 boot 顺序：`tier8192-noweave` → `tier8192-weave20` →
`tier2048-noweave` → `tier2048-weave20`（同档位开/关相邻，档位间从生产值 8192 开始）。

### N.2 四个臂与 render 差表

四个新臂都继承 `tp4-switched-s1-weave-noe1-dev.json`（13 个 overlay bind-mount、`SPARK_DS41F_PREFILL_LAYER_SLICES=20`、
`SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`、`SPARK_DS41F_WEAVE_PROBE_E1=0`、`VLLM_SERVER_DEV_MODE=1`），环境变量都在
`set.environment` 顶层，并显式加 `SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1` 与 `SPARK_DS41F_PREFILL_CHUNK_TIER`：

| 臂文件 | tier | weave | 实现方式 |
| --- | ---: | --- | --- |
| `tp4-switched-tier8192-noweave-dev.json` | 8192 | 关 | `set` TIER=8192 + WALL=1；`unset: ["environment.SPARK_DS41F_PREFILL_LAYER_SLICES"]` |
| `tp4-switched-tier8192-weave20-dev.json` | 8192 | 开 | `set` TIER=8192 + WALL=1；继承 SLICES=20，无 CUTS |
| `tp4-switched-tier2048-noweave-dev.json` | 2048 | 关 | `set` TIER=2048 + WALL=1；`unset` SLICES |
| `tp4-switched-tier2048-weave20-dev.json` | 2048 | 开 | `set` TIER=2048 + WALL=1；继承 SLICES=20，无 CUTS |

- **weave 开关**：0883/0884 主开关是 `SPARK_DS41F_PREFILL_LAYER_SLICES`（README A.1「开关与语义」：unset/空/`"0"` → 关且静默；
  `"20"` → 开，默认切点 20）。weave 关臂用 `unset` 删除继承的 SLICES，容器 env 中不存在该变量；`_resolve_prefill_layer_cuts`
  （`screen/scheduler.py`）返回空 cuts，`_weave_enabled` 保持 False，0883 路径不触发。四个臂都不设
  `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS`（未设 = 0883 默认切点 20）。E1 一律关（`SPARK_DS41F_WEAVE_PROBE_E1=0`）。
- **档位合法性**：`evidence-sched.md`（0873 `_resolve_decode_paced_chunk_tier`）写明 tier 合法值是 2,048 的正整数倍且不超过阈值；
  站点阈值 16,288 的合法集合是 {2048, 4096, 6144, 8192, 10240, 12288, 14336}（16,288 本身不合法）。2048 合法。
- **离线 doctor**（拷贝 `config/nodes-switched.local.json` 后运行，`ssh/scp/sftp/rsync` 拒绝桩 0 调用，用完已删）：
  `tp4-switched-tier8192-noweave` rc=0（18 warnings）、`tier8192-weave20` rc=0（19）、`tier2048-noweave` rc=0（18）、
  `tier2048-weave20` rc=0（19）；基臂 `tp4-switched-s1-weave-noe1-dev.json` rc=0（18）。
- **render `spark-eb1a` 对基臂 `tp4-switched-s1-weave-noe1-dev.json` 的 token Counter 差**（`bin/spark --cluster-config <arm> render spark-eb1a`）：

| 臂 | token Counter 差（相对 noe1） | 说明 |
| --- | --- | --- |
| `tier8192-noweave` | `SPARK_DS41F_PREFILL_LAYER_SLICES=20: -1`；`SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1: +1` | TIER=8192 与生产 shape 同值，token 无差；`--env` 一减一加净 0；无 SLICES（weave 关） |
| `tier8192-weave20` | `--env: +1`；`SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1: +1` | 继承 SLICES=20；TIER=8192 同值无差 |
| `tier2048-noweave` | `SPARK_DS41F_PREFILL_CHUNK_TIER=8192: -1`；`SPARK_DS41F_PREFILL_CHUNK_TIER=2048: +1`；`SPARK_DS41F_PREFILL_LAYER_SLICES=20: -1`；`SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1: +1` | 档位改 2048、去掉 SLICES、加 WALL |
| `tier2048-weave20` | `--env: +1`；`SPARK_DS41F_PREFILL_CHUNK_TIER=8192: -1`；`SPARK_DS41F_PREFILL_CHUNK_TIER=2048: +1`；`SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1: +1` | 档位改 2048、加 WALL；SLICES=20 不变 |

四臂最终环境行（render 输出 grep）：`SPARK_DS41F_PREFILL_CHUNK_TIER=8192|2048`、`SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`、
`SPARK_DS41F_WEAVE_PROBE_E1=0`、`SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1`、`VLLM_SERVER_DEV_MODE=1`，weave 臂另有
`SPARK_DS41F_PREFILL_LAYER_SLICES=20`，noweave 臂无该行；四臂都无 `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS`。

### N.3 任务书与检查结果（含咬人输出）

新任务书 `window-brief-tier2048-weave20.md` 由 `window-brief-multicut.md` 派生（同样节号与硬规则）：四个 boot 的
`boot-arm-tier.sh` 启动门（新增容器 env `PREFILL_CHUNK_TIER` 与 `PREFILL_LAYER_SLICES` 两条检查，分别 exit 12 / 9）、同一驱动、
每个 weave boot 的硬门 greedy 比较、§5.6 `weave_tier_report.py` 四行表与 decoder 端到端计时、§5.5 失败取证、§6 恢复、
§8 在途门继续停产与 boot 崩 STOP-AND-ASK、§10 时间表（正常分支 61 分钟；失败分支首个 boot 崩 43 分钟，每多完成一个 boot
加 8 分钟、最坏第 4 个崩 67 分钟；表列合计 69；硬线默认 120）。

新增脚本：`scripts/weave_tier_driver.py`（decoder 流式计时 first_token_s / max_token_gap_ms，long 保持非流式；同一提示词集）、
`scripts/weave_tier_report.py`（四档表 + greedy 硬门 + 端到端表）、`scripts/boot-arm-tier.sh` / `boot-gate-tier.sh`
（派生的 boot 脚本；node 循环 ssh 去掉 `-n`）、`scripts/brief_check_tier2048.py`（新检查清单）。旧脚本未改。

- 新任务书检查（`python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/brief_check_tier2048.py`）：
  - 有 `config/nodes-switched.local.json`（临时拷贝，含 doctor/render）：`213 PASS / 0 FAIL`、`all checks passed`、`refusing stubs: 0 calls`、rc=0。
  - 仓库交付态（无 `config/nodes-switched.local.json`）：`201 PASS / 0 FAIL`、`all checks passed`、`refusing stubs: 0 calls`、rc=0。
  - 覆盖：全部 sh 块与 heredoc `bash -n`、PY heredoc 编译、stdin 行 `</dev/null`、4 boot 行/4 驱动/1 报告、每个 weave boot 的
    greedy 比较、0 sudo、3 条白名单 `--apply`、§12 tee 目标、26 个 sha256 pin + `H_MANIFEST`/3.2 哈希顺序、时间表 69/61/43/67/120、
    stop gate 4 例（drained/busy/partial/stopped）、boot-gate-tier 20 例（四臂 good 4 例；`wrong_tier_env rc=12`、`wrong_weave_env rc=9`、
    Engram rc3、镜像 rc5、dev rc6、threshold rc8、cuts/probe/wall rc9、binds/probe_sources rc10、weave log rc11、not_running rc7、
    参数非法 rc2）、report 合成 PASS + 7 突变 FAIL + 未知 label rc2、driver 对本地 SSE 服务器 5 请求 PASS、四臂 arm JSON 实测
    env/mount 与 §5 期望一致、render/doctor（有节点配置时）。
- 旧任务书两份仍通过（证明未误伤；同样在仓库交付态、拒绝桩 0 调用）：
  - `python3 scripts/brief_check.py window-brief.md`：`197 PASS / 0 FAIL`、`all checks passed`、rc=0（有节点配置时 208 PASS）。
  - `python3 scripts/brief_check_multicut.py`：`155 PASS / 0 FAIL`、`all checks passed`、rc=0（有节点配置时 160 PASS）。
- **启动门新增两条检查的咬人**（checker 输出原文）：
  ```
  PASS boot gate tier good_tier8192-noweave: rc=0 (0), ok=True
  PASS boot gate tier good_tier8192-weave20: rc=0 (0), ok=True
  PASS boot gate tier good_tier2048-noweave: rc=0 (0), ok=True
  PASS boot gate tier good_tier2048-weave20: rc=0 (0), ok=True
  PASS boot gate tier wrong_tier_env: rc=12 (12), ok=False
  PASS boot gate tier wrong_weave_env: rc=9 (9), ok=False
  ```
- **任务要求的三个外部咬人**（每次改完即恢复；臂文件恢复后 sha256 仍为
  `2f8c124378b9f72558129537c6a21cd8ac618feb481fa5f245a36e53ad459f8d`）：
  1. 改掉一个臂的 TIER 值（`tp4-switched-tier2048-weave20-dev.json` 的 `SPARK_DS41F_PREFILL_CHUNK_TIER` 2048→8192）：
     ```
     bite_tier rc=1
     FAIL brief pins H_A2048W = sha256(tp4-switched-tier2048-weave20-dev.json)
     FAIL tp4-switched-tier2048-weave20-dev.json: effective env TIER=2048 WEAVE=on, 13 overlay binds, 5 probe sources
     199 PASS / 2 FAIL
     ```
  2. 删掉一个 boot 的 greedy 比较（临时副本删 Boot 4 的 `5.4` greedy 比较代码与期望句）：
     ```
     bite_greedy rc=1
     FAIL structural content checks; errors: ['Boot 4 (tier2048-weave20) lacks the greedy comparison against tier2048-noweave']
     FAIL the brief carries: greedy responses identical to tier2048-noweave
     199 PASS / 2 FAIL
     ```
  3. sudo 加一行（临时副本在 §2.3 块加 `sudo true`）：
     ```
     bite_sudo rc=1
     FAIL structural content checks; errors: ["sudo command lines in the sh blocks: ['sudo true']"]
     FAIL sudo command lines in the sh blocks: 0; found: ['sudo true']
     195 PASS / 6 FAIL
     ```
     （另 4 条 FAIL 是 stop gate 仿真因 `sudo true` 起不来；主因是 sudo 行检测。）

### N.4 偏离清单（每条带复现）

1. **`e3_prefill_wall` 钩子只在 weave 关时触发，weave 臂块 wall 用 `e3_steps` 求和**：四个臂都按派工设了
   `SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1`，但 `probe_screen/model_runner.py` 的 wall 钩子条件在 `weave_slice is None` 才置
   `prefill_wall_start`（4639-4651），weave 臂在 4653 先 `return self._start_weave_slice(...)`，到不了 4733 的
   `weave_probe.append("e3_prefill_wall", ...)`；`probe_screen/` 不许改，所以 weave 臂无法产生档位行数的 `e3_prefill_wall`。
   报告对 noweave 臂读 `e3_prefill_wall`，对 weave 臂用 `e3_steps` 的 slice+decode 求和作为块 wall，并在输出 NOTE 写清两种口径。
   复现：`sed -n '4639,4653p;4733,4747p' probe_screen/model_runner.py`；`scripts/weave_tier_report.py::noweave_stats/weave_stats`。
2. **新增流式 driver `weave_tier_driver.py`（不改旧 driver）**：为拿端到端「decoder 首个 token 延迟 + 相邻 token 最大间隔」，
   4 路 decoder 用 SSE `stream=true` + `include_usage`，long 请求保持非流式；提示词集（同一 4 条 decoder prompt 与
   `long_prompt()` 文本）、temperature 0、max_tokens、1.5 s 间隔与 `weave_probe_driver.py` 逐字一致。旧 `weave_probe_driver.py`
   未改。复现：`scripts/weave_tier_driver.py` docstring；checker 的 `simulate_driver` 对本地 SSE 服务器 5 请求通过
   （`driver against local SSE server rc=0` 等 5 条 PASS）。
3. **新增 `boot-arm-tier.sh`/`boot-gate-tier.sh` 且 ssh 去 `-n`**：派生自 multicut 的 boot 脚本，node 循环改成
   `ssh $n "..." </dev/null`（参考 12-18 路由 overlay 的 `ssh -n` 吃 heredoc 坑；本命令单行且带 `</dev/null`）；启动门新增
   TIER env（exit 12）与 WEAVE env（exit 9，含 `weave_env`/`weave_cuts`/`probe`/`wall`）检查、`weave_log` 改按 on/off 期望；
   旧 `boot-arm.sh`/`boot-arm-multicut.sh` 不改。复现：`grep -n 'ssh ' scripts/boot-arm-tier.sh`；checker 的 20 例 boot gate 仿真。
4. **留痕目录与分支名改新**：本轮用本机/头节点 `~/rt1218t/`、bundle `/tmp/s1-tier2048.bundle`、远端临时分支
   `site/s1-tier2048`（§6 删除），避免覆盖前几轮 `~/rt1218s1/` 回执与 `site/s1-weave`；其余流程同 multicut。复现：`grep -n 'rt1218t' window-brief-tier2048-weave20.md | head`。
5. **§2.3 在途门语义按 §8 预先授权改变**：multicut 是在途门排不空则非零退出、不停产；本任务书按派工写「120 秒排不空 →
   继续停产（记数）」，信号是 `in_flight=<值> after 120s; continuing stop per pre-authorization (recorded)`。checker 的 stop gate
   仿真覆盖 drained/busy/partial/stopped 四例全 PASS。复现：`grep -n 'continuing stop per pre-authorization' window-brief-tier2048-weave20.md`。
6. **boot 崩分支是 STOP-AND-ASK**：任一 boot 启动门/驱动/引擎失败或探针 JSONL 缺失 → 先 §5.5 四节点取证 → escalation 让协调员裁定
   「按顺序继续后续 boot 还是直接 §6 恢复」；四臂全跑完但 §5.6 报告硬门 FAIL 属负结果，直接 §6 恢复并汇报。复现：§0 分支与 §8。
7. **报告统计口径与「解码请求最长等待（估）」定义**：块 wall 表用均值/最大（noweave=`e3_prefill_wall` 档位行；weave=`e3_steps`
   每块 slice+decode 求和）；主片/尾片/解码子步用各块中位数，子步次数列每块计数集合；最长等待（估）取每块最大值
   （weave = 主片 ms + 该块解码子步 ms；noweave = 块 wall），输出 NOTE 明确这是从片级时间推的、不是端到端量的；端到端量单独用
   driver 表（decoder `first_token_s` / `max_token_gap_ms`）。复现：`scripts/weave_tier_report.py` 头部说明与 NOTE 行。
8. **render/doctor 检查依赖本机 `config/nodes-switched.local.json`**：该文件 git-ignored，交付态不存在；检查器在有节点配置时
   运行 doctor/render（213 PASS），交付态跳过并打印 `config/nodes-switched.local.json absent: render/doctor checks skipped`
   （201 PASS）。本机自检时从 `../site-on-main/config/nodes-switched.local.json` 临时拷贝，用完已删（`git status` 无该文件）。
   复现：`ls config/nodes-switched.local.json`；分别按 N.3 两条命令运行 checker。
9. **tier8192 臂显式写 TIER=8192 但 render 不显示差**：任务书要求生产值显式写出；由于基臂继承的生产 shape 已设
   `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`，Counter 差表里 TIER 项抵消为 0；arm JSON 的 `set.environment` 仍有该项，checker
   的 arm 实测 env 检查钉住。复现：`jq .set.environment tp4-switched-tier8192-weave20-dev.json`。
10. **weave 关臂用 `unset` 而非 `SLICES=0`**：README A.1 说 unset/空/`"0"` 都静默关；选 `unset` 让容器 env 与生产一样不存在该
    变量，render 差只有该项移除（见 N.2）。复现：`jq .unset tp4-switched-tier2048-noweave-dev.json`。
11. **新 checker 文件 `brief_check_tier2048.py` 而非改旧 checker**：可写范围禁止改旧脚本；新文件独立包含新任务书的全部静态项、
    仿真与咬人。复现：`diff <(git show HEAD:experiments/2026-12-18-s1-layer-slice-mvp/scripts/brief_check_multicut.py) experiments/2026-12-18-s1-layer-slice-mvp/scripts/brief_check_multicut.py`（空）。
12. **未核清单**：2048 行块在 weave 路径上没跑过 GPU（E1 已关所以不触发 E1 类问题，但 0883/0884 对 2048 行块的
    `encoder_only`/`final` 判定是否与 8192 一致未实测）；`prepare_global_kv` 在 2048 行的耗时未核；`e3_prefill_wall` 钩子在
    weave 臂不产生档位行数记录（N.4 #1）；流式 decoder 与非流式旧 driver 的调度是否完全同形未在 GPU 上对比（提示词与请求参数
    相同，但传输方式不同）；窗口内四个臂的 greedy 硬门、块/片 ms、decoder 首 token 与相邻 token 最大间隔、恢复状态全部是
    window-only；本机离线只做了任务书/脚本/Docker-free 检查（201/213 PASS、两个旧 checker、咬人 rc=1）。

## N.5 窗口结果（2026-12-18，item 119：档位 2048 + 切点 20 四臂）

窗口任务书 `window-brief-tier2048-weave20.md`；`WINDOW_SHA=985105f61e437bee1a2e9992148fe684518c462c`
（`receipts-tier2048/local/0-dispatch.txt`），`T0=2026-12-18T05:38:32Z`（`local/1-start.txt`），
恢复完成 `2026-12-18T05:53:14Z`（`local/7-final-state.txt`），hold holder `ctx_8c766e1395b7`
（`local/2-hold.txt`，`since=2026-12-18T05:39:04Z`），硬线 120 分钟，`HOLD_END=remove`。

回执入仓：`receipts-tier2048/`（70 个回执文件，521735 字节；来源、改名、未收与 `SHA256SUMS` 见
`receipts-tier2048/README.md`）。本节所有数字由 `scripts/extract_receipts_tier.py` 从回执目录抽取，不手抄：

```sh
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/extract_receipts_tier.py --format markdown
```

### N.5.1 四臂门、greedy 硬门与恢复

- 四臂全部 `boot gate ok (<arm>)`、`boot rc=0`、`driver rc=0`、`responses_ok=True bad=[] long_prompt_tokens=25633 timing_ok=True`；
  启动门统计行共有 `overlay_binds=13`、`probe_sources=5`、`wall_env=1`、`reused_true=8`、`written_zero=8`、`reused_false=0`、
  `running=4`、`image_ids=1`、`image=spark-ds41f:copy31-image-1`、`profile_ok=4`、`threshold=16288`、`batched=16384`：
  - `tier8192-noweave`（5.1）：`tier_env=8192 weave_env=none weave_cuts=none weave_log_nodes=0`；`e3_prefill_wall_lines=9`；gate 行未打印（驱动内联断言中止，见 N.5.6 #6）。
  - `tier8192-weave20`（5.2）：`tier_env=8192 weave_env=20 weave_cuts=none weave_log_nodes=1`；`e3_steps=146 e3_layers=143 e3_phases=25 e4_sequence=5 e2_decode_substep=5`；greedy `identical=True`（5 requests）；`gate_ok=True`。
  - `tier2048-noweave`（5.3）：`tier_env=2048 weave_env=none weave_cuts=none weave_log_nodes=0`；`e3_prefill_wall_lines=18`；gate 行未打印（同 #6）。
  - `tier2048-weave20`（5.4）：`tier_env=2048 weave_env=20 weave_cuts=none weave_log_nodes=1`；`e3_steps=171 e3_layers=332 e3_phases=70 e4_sequence=14 e2_decode_substep=14`；greedy `identical=True`（5 requests）；`gate_ok=True`。
- greedy 硬门：8192 与 2048 各自 weave20 vs 同档位 noweave 均 5/5 请求逐字段一致（content/reasoning sha256 与长度、prompt/completion tokens、ok）；四臂互比也 5/5 一致（`probe/<arm>/responses.json`）。
- 报告：原样 `scripts/weave_tier_report.py` 输出 `5-6-report.txt` = `weave tier report: FAIL (3 checks)`（rc=1，PASS 26 / FAIL 3），
  仅两条 noweave 的 `e3_prefill_wall has {tier}-row eager prefill blocks` FAIL 及其导致的 missing statistics；
  /tmp 副本仅改过滤口径为 `tier <= rows <= tier+64` 后 `5-6-report-adjusted.txt` = `weave tier report: PASS`（rc=0，PASS 28 / FAIL 0）。
  仓库脚本未改；逐块明细 `5-6-report-detail.txt`（113 行，6207 字节）。
- 恢复（`local/6-restore.txt`、`local/7-final-state.txt`、`local/7-hold-removal.txt`）：四节点 HEAD
  `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`、`dirty=0`；容器 image `spark-ds41f:copy31-image-1` id
  `sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`（四节点同一 id）、profile `config/cluster.json`、
  `running=true`；`health 200`、`models_root=/hub/DeepSeek-V4.1-Flash-1214`、`weave_probe_cache=absent` ×4、`watchdog=inactive` ×4、
  `hold=absent`（`hold removed`）。

### N.5.2 结果表

| 档位 | weave | 块 wall ms（均值/最大） | 主片 ms（中位） | 尾片 ms（中位） | 解码子步 ms（中位）× 每块次数 | 解码请求最长等待 ms（估，max） |
| --- | --- | --- | --- | --- | --- | --- |
| 8192 | off | 879.21 / 885.78 (n=3) | — | — | — | 885.78 |
| 8192 | on | 886.55 / 905.08 (n=3) | 833.52 | 7.82 | 37.79 × 1 | 888.97 |
| 2048 | off | 305.19 / 350.68 (n=12) | — | — | — | 350.68 |
| 2048 | on | 313.06 / 363.67 (n=12) | 267.83 | 2.25 | 38.50 × 1 | 354.49 |

| 档位 | weave | decoder 首个 token 延迟 ms（4 路） | 相邻 token 最大间隔 ms（4 路） |
| --- | --- | --- | --- |
| 8192 | off | 494.0, 460.2, 493.1, 493.2 | 922.1, 921.3, 922.0, 921.3 |
| 8192 | on | 498.8, 552.2, 551.7, 551.2 | 1008.7, 1008.2, 1008.4, 1008.4 |
| 2048 | off | 452.3, 451.4, 450.8, 412.3 | 770.1, 767.6, 769.0, 769.6 |
| 2048 | on | 536.1, 486.5, 534.7, 533.6 | 723.3, 724.5, 724.9, 723.0 |

### N.5.3 逐块明细（脚本抽取）

noweave 逐块（`e3_prefill_wall`，`tier <= rows <= tier+64`）与长提示词尾块：

- `tier8192-noweave`: n=3 rows=[8202, 8203, 8200] ms=[885.783, 877.8862, 873.9458]; 尾块 rows=1067 reqs=5 ms=273.3068; 总预填充 2910.9218 ms
- `tier2048-noweave`: n=12 rows=[2060, 2058, 2060, 2058, 2059, 2060, 2058, 2060, 2060, 2056, 2056, 2060]
  ms=[350.6789, 296.2272, 300.2754, 296.6469, 304.6483, 299.5714, 300.2084, 300.7254, 302.5663, 300.2583, 303.8345, 306.6853];
  尾块 rows=1069 reqs=5 ms=271.0536; 总预填充 3933.3799 ms

weave 逐块（`e3_steps`：主片 `[0,20]` → 解码子步 → 尾片 `[20,40]`）：

- `tier8192-weave20`: n=3 块（完整 8192 行，`[0,20]`/`[20,40]`，每块 1 个解码子步）
  - block 1: main=852.4995 decode=36.4674 (rows=10, reqs=4) tail=16.1084 block_wall=905.0753 longest_wait=888.9669
  - block 2: main=827.3699 decode=37.7946 (rows=10, reqs=4) tail=7.3808 block_wall=872.5453 longest_wait=865.1645
  - block 3: main=833.5156 decode=40.6983 (rows=11, reqs=4) tail=7.8225 block_wall=882.0364 longest_wait=874.2139
  - 尾块 rows=1057: main=187.2155 decode=37.3932 tail=83.2631 block_wall=307.8718
  - 证据：`e3_layers` tier 行 63（每块 21 层，early 层 20）；`e4_slices` tier 记录 6（index_0=3，index_1=3）；`e2_decode_substep` 5 行；
    `e3_phases`: `e1_skipped:encoder_only`=3、`e1_skipped:final`=2、`slice_forward_start`/`slice_forward_returned`/`slice_resume_start`/`slice_resume_returned` 各 5。
- `tier2048-weave20`: n=12 块（完整 2048 行，`[0,20]`/`[20,40]`，每块 1 个解码子步）
  - block 1: main=316.0453 decode=38.4414 (rows=12, reqs=4) tail=9.1872 block_wall=363.6739 longest_wait=354.4867
  - block 2: main=265.7061 decode=34.7166 (rows=11, reqs=4) tail=2.3409 block_wall=302.7636 longest_wait=300.4227
  - block 3: main=267.1388 decode=33.4079 (rows=8, reqs=4) tail=2.2612 block_wall=302.8079 longest_wait=300.5467
  - block 4: main=267.4238 decode=39.0172 (rows=12, reqs=4) tail=2.1684 block_wall=308.6094 longest_wait=306.441
  - block 5: main=265.9449 decode=40.1181 (rows=10, reqs=4) tail=2.2313 block_wall=308.2943 longest_wait=306.063
  - block 6: main=265.6729 decode=34.6571 (rows=11, reqs=4) tail=2.0991 block_wall=302.4291 longest_wait=300.33
  - block 7: main=268.2303 decode=36.6718 (rows=8, reqs=4) tail=2.2051 block_wall=307.1072 longest_wait=304.9021
  - block 8: main=265.4229 decode=41.4595 (rows=12, reqs=4) tail=2.2826 block_wall=309.165 longest_wait=306.8824
  - block 9: main=271.7535 decode=40.0279 (rows=11, reqs=4) tail=2.0126 block_wall=313.794 longest_wait=311.7814
  - block 10: main=270.2737 decode=38.5569 (rows=11, reqs=4) tail=2.0925 block_wall=310.9231 longest_wait=308.8306
  - block 11: main=272.6337 decode=37.1288 (rows=8, reqs=4) tail=2.3113 block_wall=312.0738 longest_wait=309.7625
  - block 12: main=272.9845 decode=39.8452 (rows=11, reqs=4) tail=2.278 block_wall=315.1077 longest_wait=312.8297
  - 尾块 rows=1057: main=185.7421 decode=38.9765 tail=81.7751 block_wall=306.4937
  - 证据：`e3_layers` tier 行 252（每块 21 层，early 层 20）；`e4_slices` tier 记录 24（index_0=12，index_1=12）；`e2_decode_substep` 14 行；
    `e3_phases`: `e1_skipped:encoder_only`=12、`e1_skipped:final`=2、`slice_forward_start`/`slice_forward_returned`/`slice_resume_start`/`slice_resume_returned` 各 14。

### N.5.4 口径说明

- **noweave 块 wall**：读 `probe/<arm>/e3_prefill_wall.jsonl`，取 `tier <= rows <= tier+64` 的行（协调员裁定口径）。
  `rows` 比档位高 2–4 行：4 路并发 decoder 与 5 请求 prefill 同批（8192 档 rows 8202/8203/8200；2048 档 rows 2056..2060）。
  原任务书驱动内联断言 `rows == tier` 因此在两条 noweave 臂失败（N.5.6 #4）。
- **长提示词尾块**：`e3_prefill_wall` 中 `rows > 1000` 且不在档位区间的行（8192 档 rows=1067 ms=273.3068；2048 档
  rows=1069 ms=271.0536），单独列出、不混入档位块；**总预填充** = 档位块 ms 之和 + 尾块 ms。
- **weave 块与片**：读 `probe/<arm>/e3_steps.jsonl`，按 `weave_slice index 0 [0,20]` → `weave_decode` →
  `weave_slice index 1 [20,40]` 组块；完整块要求两片 rows 都等于档位（8192 档 3 块、2048 档 12 块），每块恰 1 个解码子步
  （`e2_decode_substep` 行数 5/14）。`block wall = main + tail + decode`；「解码请求最长等待（估）」weave 臂取
  `main + decode`，noweave 臂取 `block wall`——这是从片级时间推导的估计，**不是**端到端测量；主片/尾片/解码子步取中位数，
  与 `scripts/weave_tier_report.py` 一致。
- **端到端**：`probe/<arm>/responses.json` 的 `decoder-0..3` 的 `first_token_s`（×1000 ms）与 `max_token_gap_ms`（驱动计时），
  是用户可见计时口径。
- **结论 (B) 的两个百分比**：最长等待 −16.5% 用端到端 4 路最大 `max_token_gap_ms`（922.06→770.10 ms，−151.96 ms，−16.48%）；
  预填充时间 +35.1% 用总预填充（2910.9218→3933.3799 ms，+1022.4581 ms，+35.12%）。两项均为 noweave 臂口径；
  weave20 臂同口径数字见表。
- **口径限制**：每臂一次启动、一个相位（四臂顺序各启动一次、只测一个相位，无重复、无置信区间）；**±45 ms 接近单次启动差异**。
  因此小于或接近该量级的差（例如 weave20 在 2048 档的端到端 −45.19 ms、片级 +3.1839/+3.8078 ms）不能当稳定效应；
  (B) 的 −16.5% / +35.1% 虽大于该量级，也仍只有一次启动、一个相位支撑。
- **§5.5 `failed-*` 取证**：`failed-tier8192-noweave-*` 是 §5.1 驱动内联断言 `rows == 8192` 失败（实际 rows 8202/8203/8200）后
  按 §5.5 取的四节点日志与首错；`failed-tier2048-weave20-*` 是 §5.5 首次执行时远端 `FAIL_ARM` 默认值命中 tier2048-weave20、
  且 worker 无 `~/rt1218t` 只抓到 head 日志产生的标签噪声。两者都**不是引擎崩溃**，也不是 Boot 4 失败；四臂 boot gate 全 ok、
  driver rc=0、响应与计时全 ok。
- **报告口径**：原样 `5-6-report.txt` 因 noweave 的 `rows == tier` 断言 FAIL（留档）；`5-6-report-adjusted.txt` 用 /tmp 副本仅把
  过滤改为 `tier <= rows <= tier+64` 后 PASS，未改仓库脚本（N.5.6 #5）。

### N.5.5 结论（只写回执支持的）

**(A) 切点 20（同档位 weave20 vs noweave）：**

- **8192 档：不缩短最长等待、多付一个解码子步。** 片级「最长等待（估）」885.783→888.9669 ms（+3.1839 ms，+0.36%）；
  端到端 4 路最大 `max_token_gap_ms` 922.06→1008.73 ms（+86.67 ms，+9.40%），四路各自 +86.42..+87.09 ms；块 wall 均值
  879.205→886.5523 ms（+0.84%）；3 个完整 8192 行 woven 块每块 1 个解码子步（中位 37.79 ms；`e3_layers` tier 63 条 = 每块 21 层、
  early 层 20；`e4_slices` tier 6 条 = index_0 3 + index_1 3；`e2_decode_substep` 5 行）。first token ms 范围
  460.2–494.0→498.8–552.2。
- **2048 档：切得进去。** 12 个完整 2048 行 woven 块，每块 `[0,20]`/`[20,40]` 两片 + 1 个解码子步；`e3_layers` tier 行 252 条
  （每块 21 层、early 层 20）、`e4_slices` tier 记录 24（index_0=12，index_1=12）、`e2_decode_substep` 14 行。
  片级最长等待（估）350.6789→354.4867 ms（+3.8078 ms，+1.09%）；块 wall 均值 305.1939→313.0624 ms（+2.58%）；解码子步中位
  38.50 ms。端到端 4 路最大 gap 770.1→724.91 ms（−45.19 ms，−5.87%，四路 −43.13..−46.78 ms）；first token ms 范围
  412.3–452.3→486.5–536.1。即 2048 档 weave 机制真实生效；端到端 −5.87% 与 ±45 ms 单次启动差异同量级，不能单独当稳定收益。

**(B) 档位 2048 vs 8192（noweave 臂）：**

- **最长等待 −16.5%**：端到端 4 路最大 `max_token_gap_ms` 922.06→770.10 ms（−151.96 ms，−16.48% ≈ −16.5%），四路各
  −151.67..−153.70 ms（−16.46%..−16.68%）。
- **预填充时间 +35.1%**：总预填充（tier 块 + 尾块）2910.9218→3933.3799 ms（+1022.4581 ms，+35.12% ≈ +35.1%）；
  其中仅 tier 块合计 2637.615→3662.3263 ms（+38.85%），长提示词尾块 273.3068→271.0536 ms（−0.82%）。块 wall 均值
  879.205→305.1939 ms（−574.0111 ms，−65.29%），块 wall 最大 885.783→350.6789 ms（−60.41%）。
- **口径限制**：每臂一次启动、一个相位；**±45 ms 接近单次启动差异**。上述两数来自四臂各一次顺序启动，无重复、无置信区间。

### N.5.6 偏离清单（照搬 `receipts-tier2048/local/SUMMARY.md` §8）

1. 派工书里曾有一个未量过的 dispatch id 占位串 `ctx_b1f2a4e6d7c0`（「协调员给定值」，未实际使用）；协调员开工前发现后更正，
   hold 实际用的是 `ctx_8c766e1395b7`（`local/2-hold.txt` 的 holder）。
2. 头节点 `~/rt1218t` 在 §1.3b 前预建（1.3b 的 `tee ~/rt1218t/nodes-head.txt` 需要它；任务书到 §2.2 才 mkdir）。
3. §5.5 首次执行时远端 `FAIL_ARM` 默认值生效（`tier2048-weave20`）且 worker 无 `~/rt1218t`，只抓到 head 日志；随即在四节点
   mkdir 后以 `FAIL_ARM=tier8192-noweave` 重跑取证。因此头/本机留有 `failed-tier2048-weave20-*` 噪声文件（非 Boot 4 失败）。
4. §5.1、§5.3 驱动块内联断言 `rows == tier` 失败（rows = 档位 + 4 路 decoder 并发行：8192 臂 8202/8203/8200，2048 臂
   2056..2060）；协调员裁定 A 继续，记为「断言口径偏离」；口径改为 `tier <= rows <= tier+64`，逐块列出 rows/reqs。
5. 原样 `weave_tier_report.py` 因此仅在 noweave rows==tier 行 FAIL（rc=1）；用 /tmp 副本改过滤口径后 PASS（未改仓库脚本）。
6. §5.1 驱动块因断言中止未打印末行 `tier8192-noweave gate ok`；driver rc=0、响应与计时均 ok，按裁定算 Boot 1 通过。
   §5.3 同理未打印 `tier2048-noweave gate ok`。
7. 本机 tee 的 `5-6-report*.txt` 只在 Mac 本机存在（§7 从 head scp 这三个文件时报 No such file；probe 目录与 `failed-*` 已取回）。
8. §2.1 watchdog 停止命令报 `Unit dsv41-watchdog.service not loaded`（预检已为 inactive）。

### N.5.7 自检

- `python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/extract_receipts_tier.py` 退出 0；`--format markdown` 的四行表与
  端到端表同 `local/5-6-report-adjusted.txt` 的数据行一致（表头措辞不同）。
- `cd experiments/2026-12-18-s1-layer-slice-mvp/receipts-tier2048 && shasum -a 256 -c SHA256SUMS`：71 个文件全部 `OK`
  （70 个回执 + `README.md`）。
- 凭据宽匹配扫描：70 个回执文件 0 命中（见 `receipts-tier2048/README.md`）。
- 与协调员复算对照值一致；仅 3 位小数展示差 <0.001 ms：8192 第 3 块原始值 `873.9458`（对照值写 `873.945`），
  2048 第 11 块原始值 `303.8345`（对照值写 `303.835`）。
- `git diff --check` 干净。
