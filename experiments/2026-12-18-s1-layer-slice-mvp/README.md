# S1 按层切片 MVP 离线备件（2026-12-18，item 118 实施）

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
| `screen/` | 12 个与锁定树（0001..0883，tree `a904dc0174fdd7330db872731d557cb947db6680`）逐字节相同的挂载副本（`cmp` 通过）。 |
| `probe_screen/` | 探针窗口专用 overlay 变体：`model.py`、`prefill_weave.py`、`model_runner.py`、`core.py`、新 `weave_probe.py`（E1–E4 CUDA event / 参考前向 / 缓冲快照插桩，仅探针臂挂载，**不属于 0883 补丁与锁**）。 |
| `scripts/boot-arm.sh`, `scripts/boot-gate.sh` | 启动 + 启动门：Engram 8/8/0/0、1214 模型、镜像 tag/同 ID、profile、复制 31 七开关、tier 8192、dev 行、threshold 16288 / batched 16384、**weave/probe 环境值、overlay bind 数、weave 启动日志行**。 |
| `scripts/weave_probe_driver.py`, `scripts/weave_probe_report.py` | 探针 HTTP 负载驱动（4 路 greedy 240 token 解码 + 1.5 s 后 ~26K token 长提示词）和 E1–E4 报告器（PASS/FAIL + E3 INFO）。 |
| `scripts/brief_check.py` | 任务书离线检查器：所有 sh 块/heredoc `bash -n`、PY heredoc 编译、stdin 命令 `</dev/null`、18 个 sha256 pin、stop gate 4 例、boot gate 12 例、report 合成 PASS + 4 个突变、锁/指纹/render/doctor/时间表、probe_screen 类归属 AST 检查。 |
| `window-brief.md` | 探针窗口任务书（只探针不升，无镜像构建；约 72 分钟，硬线默认 120 分钟）：§0 硬门/STOP、§1 预检、§2 hold/停产、§3 relay、§4 dev 挂载检查、§5 三个启动与报告、§6 恢复、§7 回执。 |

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
