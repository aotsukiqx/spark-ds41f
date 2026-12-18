# S1 按层切片：离线设计与可行性研究（item 118，2026-12-18）

离线研究：没有上节点、没有 ssh/scp/sftp/rsync、没有 docker/sudo、没有开窗口、没有碰生产、没有建镜像、没有 push origin、没有建 PR。只用了本机仓库、本机 report 文件和本机 CPU。分支 `aotsukiqx/s1-layer-slice-design`，基于 `fork/site/on-main` = `79bcacbfc6c59f7f27774a30dab8d9dacf708f76`。

锁定 vLLM 树的核对方式（离线、可复现）：从本机 `~/.work` 的外源缓存
`/Volumes/LLM2/Projects/spark-ds41f/.work/upstreams/vllm-dry` 取锁定 commit `19f2c20ed4d64ae22bd009ceacadd85e2a81e354`，按
`releases/spark-ds41f-1214-copy31/upstreams.lock.json` 的 748 个 `patch_series` 顺序 `git am`，得到
`HEAD=dd649ca6acc7312c751d716aa222e3977e7f2baa`、`HEAD^{tree}=a3fc638f0867c49f88a97484b66815d8f4b75126`，
与锁里的 `expected_tree` 完全一致（HEAD 的 commit hash 只因 `git am` 的 committer 身份与 build 不同而不同，tree 相同）。
下文所有 `vllm/...:line` 行号都来自这棵 tree=`a3fc638f0867` 的源码；行号不是照抄 12-17 报告。

---

## 0. 结论摘要（先看）

**判定：推荐继续，但先做 GPU 分片探针和分层计时，再决定最终切点数；不要按「纯调度器 Python 补丁」估工作量。**
S1 的实现面是 Python（无需改 C++/CUDA/TileLang），但需要一路改到 engine core、model runner、`DeepseekV4Model.forward`
和执行状态隔离，不是 `scheduler.py` 一个文件能完成的。最大风险不是 CUDA graph，而是**模型/runner 里一批 step 间共享的持久缓冲**
（`topk_indices_buffer`、候选块表 `_candidates`、CED 元数据、Engram 暂存、输入/注意力元数据缓冲、late-admission 事件）。

本站与该任务书最重要的三个事实差异（均在锁定树与 12-16/17 回执上核对）：

1. **实际 CUDA graph 模式是 `FULL_DECODE_ONLY`，不是 `FULL_AND_PIECEWISE`**。配置里 `cudagraph_mode` 默认是
   `FULL_AND_PIECEWISE`（`scripts/recipe.py:578`），但 DeepSeek V4.1 没有 `@support_torch_compile` 子模块、且
   `VLLM_USE_BREAKABLE_CUDAGRAPH=0`，于是 `piecewise_capture_available=False`；带自适应验证时
   `resolve_adaptive_cudagraph_mode`（`vllm/v1/worker/gpu/spec_decode/adaptive_verification.py:96-105`）选择
   `FULL_DECODE_ONLY`：**decode 走 FULL 图，prefill/mixed 走 eager**。12-16 22:30 启动日志（
   `/Users/colin/.orca/bots/bot-2/reports/2026-12-16-burst-latency/run-1217/base8192/engine.log:99-143`）只有
   `Capturing CUDA graphs (FULL)`，没有 `PIECEWISE` 捕获。这对 S1 是好消息：layer slice 的 prefill 本来就不需要捕获新图。
2. **模型在 20 层处有 CED 边界，长提示词的大部分块根本不跑 20–39 层**。`ced_decoder_start` 找 `kv_source_layer_ids`
   中 ratio=1 且前面有 ratio>1 的层，`model-config.json` 给它 20（`vllm/models/deepseek_v4_1/ced.py:20-30`）。40 层是：
   0–19 编码层（ratio 0 的 0–1、ratio 2 的 2–19；KV/index 源 2/8/14），20 是 ratio-1 边界 + candidate 源，20–39 解码层
   （只保留每请求最近 ≤128 行做 replay，`CED_WINDOW=128`，`ced.py:21`；`model_state.py:343-377` 决定 `encoder_only`）。
   因此：**编码阶段的预填充块（chunk 结束位置 ≤ prompt_end−128）只跑 0–19 层全行前向 + 第 20 层的 global KV 写入，
   然后提前返回零输出**（`vllm/models/deepseek_v4_1/nvidia/model.py:1180-1215`）；只有最后/跨 floor 的块才跑 20–39 层，
   而且解码层只处理 ≤128 行的压缩行域。所谓「10 层一段」如果不料这一层，切在 10/30 会撞上跨层复用的
   `topk_indices_buffer`（32 MiB）和 `_candidates`（最大 16384×2048 int32 = 128 MiB/rank），而切在 **20** 天然避开大部分冲突。
3. **12-17 的 340–351 ms 是解码步之间的平均间隔（≈每个 8192 块 ~4 个解码步），不是 8192 行块的执行时间**。
   从本机回执 `run-1217-rev/base8192` 核：`requests.jsonl` 里 170,087 token 的长提示词 wall 28.09 s → 挤占下预填充约
   6,054 tok/s，一个 8192 块约 **1.35 s**；同一份 `prometheus-1s.jsonl` 在纯解码段（t≈4820–4827）的
   `iteration_tokens_total_count` 增速 ≈22.5/s → **纯解码步 ≈44 ms**（4 路解码，acceptance ~2.35–2.5）。
   因此多插 1 个纯解码步的代价约为块时间的 3.3%，不是 15%；但现有 0751 已按 1.0 s stall 插入 K=2 纯解码步，
   S1 必须和 0751 协调，否则平均出字不一定提升（只有最大间隔/尾延迟必然改善）。详见 §6。

---

## 1. 站点事实与配置（供后面各节引用）

模型（`docs/serving-audit-2026-10-01/model-config.json`、`docs/fundamentals.md`）：

- `num_hidden_layers=40`，`n_routed_experts=384`，`num_experts_per_tok=6`，`hidden_size=5120`，
  64 heads × 512（MLA 共享 512 维 latent，64 维 RoPE），`hc_mult=4`（mHC 4 流残差，20 次 Sinkhorn），`sliding_window=128`。
- `compress_ratios`: 0,0, 2×18（层 2–19）, 1×20（层 20–39）, 0,0,0（3 个草稿层）；`kv_source_layer_ids=[2,8,14,20]`；
  `index_source_layer_ids=[2,8,14,20,24,28,32,36]`；`candidate_source_layer_id=20`；`engram_layer_ids=[1,14]`；
  `dspark_target_layer_ids=[37,38,39]`，`num_nextn_predict_layers=3`，草稿块长 5。
- 生产配置（`releases/spark-ds41f-1214-copy31/cluster.json` 的 `tp4-switched-eb1a` 继承 `tp4-switched`/`tp4-ring`）：
  TP4、PP1、`max_num_seqs=16`、`drafts=5`、`max_num_batched_tokens=16384`、
  `long_prefill_token_threshold = max_num_batched_tokens - 16*(1+5) = 16288`（`scripts/recipe.py:550-585`）、
  `max_cudagraph_capture_size=96`、`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`、`--async-scheduling`、
  `VLLM_LATE_ADMISSION_LAYER=30`、`VLLM_USE_BREAKABLE_CUDAGRAPH=0`；copy31 七开关（MAX_DRAFTS=31 等）。
- 启动日志（`run-1217/base8192/engine.log:40`）：`prefill sequence parallelism from 205 tokens`——与
  `sp_prefill.resolve_min_rows`（`vllm/models/deepseek_v4_1/sp_prefill.py:144-201`）用 2 MiB capacity floor
  （205 是 `rows_above_bytes(2097152, 5120*2, 4)` = 205）一致；8192 行编码前向是 **SP 生效**的。
- 现有预填充/解码交织（0873/0751）：`_context_aware_chunk_threshold`（`scheduler.py:1088-1117`）在可运行 decode >0
  且 `prefill_yield=="short"` 时按 tier 切块；`_aligned_prefill_chunk`（`scheduler.py:1136-1153`）对齐 2048 网格；
  0751 的 stall 估计常量 `_PREFILL_STEP_FIXED_S=0.1517`、`_PREFILL_STEP_MARGINAL_S_PER_TOK=1.969e-4`、
  `_PREFILL_STEP_ATTN_S_PER_TOK2=2.044e-9`（`scheduler.py:182-184`），累计 ≥1.0 s 触发 K=2 纯解码步
  （`scheduler.py:180-181, 1400-1446, 3319-3322`）。S2 的 README 与 12-17 回执是 96 ms/6 ms 目标、8192 档挤占期间
  每路 6.9 tok/s、平均步间隔 p50≈340–351 ms、Mean acceptance≈2.35（`s2-decode-deadline/README.md:92-97`）。

---

## 2. 问题 1：vLLM 侧一个 scheduler step 怎么执行到模型层循环（锁定树 file:line）

### 2.1 调度器 → EngineCore → worker → v2 model_runner

1. EngineCore 调度入口：`vllm/v1/engine/core.py:769-806` 的 `step()`：
   `scheduler.schedule()`（780）→ `_execute_model()`（727-736，`model_executor.execute_model(..., non_block=True)`）→
   `future.result()`（787）→ 若返回 None 再 `model_executor.sample_tokens(grammar_output)`（789）→
   `scheduler.update_from_output`（799）。生产开了 `--async-scheduling`，走 `step_with_batch_queue`
   （`core.py:823-957`）：queue 大小 `max_concurrent_batches`（235-250），`late_admission` 在
   `core.py:106, 250, 853`；`schedule`（867）→ `execute_model`（869）→ `sample_tokens`（883）→ 队列满才阻塞取结果（923）。
2. worker：`vllm/v1/worker/gpu_worker.py:2284-2350` 的 `execute_model` 调
   `self.model_runner.execute_model(scheduler_output, intermediate_tensors)`（2353）；`sample_tokens` 在
   `gpu_worker.py:2079-2087` 调 `model_runner.sample_tokens(grammar_output)`。
3. v2 model runner `execute_model`：`vllm/v1/worker/gpu/model_runner.py:4176-4752`：
   - 请求状态维护：`finish_requests/free_states/add_requests/update_requests/block_tables.apply_staged_writes`
    （4188-4214）；0 token 提前返回（4215-4220）。
  - `gather_batch_req_state`（4222-4240 + 2396-2447）：按 `sort_batch_req_ids` 排批（`5314`），构造 `BatchReqState`
     （`5299-5311`）；有 drafts 时调 `adaptive_verification.get_num_tokens`（2431-2433）截预算。
   - `dispatch_cg_and_sync_dp`（4264-4284，`dp_utils.py:224-390`）选 `BatchExecutionDescriptor`；
     `prepare_inputs`（4295；实现 2463-2738）准备 `InputBatch`（`input_batch.py:62`）、请求的 `query_start_loc`、
     `positions`、`seq_lens`、`input_ids`、`logits_indices`、`is_padding`、`cu_num_logits` 等；
     `prepare_attn`（4348；实现 2743-2762）由 `BlockTables.gather_block_tables`/`compute_slot_mappings`
     （`block_table.py:201,244`）生成 `block_tables`、`slot_mappings`；`model_state.preprocess_state`（4353）。
   - `attn_metadata = self.model_state.prepare_attn(...)`（4496-4507；实现 `model_state.py:397-441` + `model_states/default.py:171-256`）。
   - 拼 `model_inputs`（4546-4555）：`input_ids`、`positions`、`inputs_embeds`、`intermediate_tensors` +
     `model_state.prepare_inputs`（443-511）。
   - 执行：FULL 模式 `cudagraph_manager.run_fullgraph(batch_desc)`（4632）；否则
     `with set_forward_context(...)`（4647-4671）下 `run_pw_graph`（4677）或 eager `self.model(**model_inputs)`（4682）。
   - 保存 `ExecuteModelState`（4713-4731，定义 `5283-5296`），其中 `num_spec_tokens_to_schedule` 由
     `scheduler_output.resolve_num_spec_tokens_to_schedule(self.num_draft_steps)` 解析（4724-4728；`output.py:547,586-590`）。
4. `sample_tokens`：`model_runner.py:4755-5123`：取回 `ExecuteModelState` → `sample()`（2784-2920）：
   按 `input_batch.num_draft_tokens` 走 `_verify_greedily`/分片验证或 rejection sampler（2870-2915），
   有 drafts 时 `rejection_sampler`（2890-2912）；随后 DSpark/copy drafter 提出下一步草稿（4935-5060），
   并在 `adaptive_verification.record_confidences`（5101）记账。

### 2.2 批形状、CUDA graph 与执行模式

- `CUDAGraphMode`（`vllm/config/compilation.py:48-105`）：`FULL_DECODE_ONLY = (FULL, NONE)`；`decode_mode()`=FULL，
  `mixed_mode()`=NONE，`has_piecewise_cudagraphs()`=False。
- 生产为什么是 `FULL_DECODE_ONLY`：`model_runner.py:968-1000` 里 `piecewise_capture_available` 只看
  `VLLM_USE_BREAKABLE_CUDAGRAPH` 或 `has_compiled_submodule(self.model)`（`cudagraph_utils.py:445-450`）；
  `deepseek_v4_1` 没有 `@support_torch_compile`，且环境 `VLLM_USE_BREAKABLE_CUDAGRAPH=0`。
  `adaptive_verification` 有 `resolve_adaptive_cudagraph_mode`（`adaptive_verification.py:96-105`）在无 piecewise 时降为
  `FULL_DECODE_ONLY`；再经 `resolve_cudagraph_mode_and_sizes(..., piecewise_capture_available=...)`
  （`model_runner.py:973-1000`；`compilation.py:1382-1545`）确认。`DeepseekV41Backend` 的 `_cudagraph_support = ALWAYS`
  （`sparse_mla.py:79`）满足 FULL 捕获条件。
- 捕获：`ModelCudaGraphManager.capture`（`cudagraph_utils.py:1068-1285`）：
  `captures_full_attn_metadata`（1085；见 `can_capture_full_attn_metadata` 1043-1065）；`create_forward_fn`（1140-1284）
  用 `input_buffers.input_ids/positions` 切片 + `model_state.prepare_dummy_inputs`（1167-1175）建 `model_inputs`，
  `prepare_inputs_to_capture`（1195）建 attn metadata/slot mappings；FULL 模式下每次 replay 先跑 `metadata_updates`
  （1210-1235：`model_state.prepare_cudagraph_replay` + 各 attention builder 的 `prepare_cudagraph_replay`），
  再 `model(**model_inputs)`（1272-1274）；`store_capture_output`（1107-1135，1281）把输出拷进持久 buffer，
  或模型用 `_graph_outputs`（`model.py:745-776`，只在 `torch.cuda.is_current_stream_capturing()` 时返回非 None）直接写。
  `run_fullgraph`（`cudagraph_utils.py:981-1000`）replay，`ModelCudaGraphManager.run_fullgraph`（1287-1305）返回持久输出。
  `dispatch`（948-980）按 `(num_tokens, loras)` 选 descriptor，`_is_compatible`（414-444）。
- 注意：**FULL 图复用的是同一组 `input_buffers` 和 attention builder 的持久 staging 数组**；eager prefill 的输入和 metadata
  如果和 decode 交错，必须拥有独立存储或重建，见 §3、§4。

### 2.3 模型前向、层循环与 CED 边界

- 模型 wrapper：`DeepseekV41ForCausalLM`（`vllm/models/deepseek_v4_1/nvidia/vl_model.py:78-365`）的 `forward`（306-321）
  调 `self.language_model(...)`；`DeepseekV41LLMForCausalLM.forward`（`model.py:1838-1854`）调 `DeepseekV4Model.forward`
  （`model.py:956-1393`）；`registry.py` 注册为 `DeepseekV41ForCausalLM`（`registry.py:383-386`）。
- `DeepseekV4Model.forward`（`model.py:956`）：
  - SP：`sp_prefill.plan_rows(positions.shape[0], self.prefill_sp_min_rows, tp, rank, unreduced)`（`model.py:966-983`）；
    `prefill_sp_min_rows` 在构造时 `sp_prefill.resolve_min_rows(vllm_config)`（603；`sp_prefill.py:144-201`）。
  - 输入 embedding：`embed_tokens.forward_reduce_scatter`/`embed_input_ids`（984-1003）；PP 非首 rank 读
    `intermediate_tensors["hidden_states"]/["pre_mix"]`（1004-1011）。
  - Engram：`engram_hashes`/`engram_mask` 准备（1013-1047）；disk Engram 的 `prepared_engram_hashes` 与
    `prepare_disk_engram`（`model.py:798-854`）在 runner `model_state.prepare_inputs`（`model_state.py:443-511`）里提前
    hash/prefetch 好；模型 forward 只取切片（1014-1018）。
  - CED decoder compaction：若本 rank 的 `start_layer > ced_decoder_start` 先 `gather_rows`（`model.py:1050-1082`）；
  - mHC carry：`residual, post_mix, res_mix, pre_mix, hidden_states` 五元组（`model.py:1128-1136`），循环里每层
    `carry = [residual, res_mix, post_mix, pre_mix, hidden_states]`（1134），`layer(...)` 返回五个 carry（1136-1154，
    `DeepseekV4DecoderLayer.forward` 见 `model.py:328-497`：`mhc.pre`→attn→`mhc.post_pre`→ffn→返回
    `x, residual, post_mix, res_mix, ffn_pre`，497 行）。
  - 循环：`for idx, layer in enumerate(islice(self.layers, self.start_layer, self.end_layer), start=...)`（1095-1098）；
    `boundary_indices = ced_indices if idx == self.ced_decoder_start else None`（1099）；
    `boundary_encoder_only = boundary_indices is not None and encoder_only`（1100）。
    层 20 处 `layer.forward` 内先 `attn.prepare_global_kv`（全行压缩 KV/索引写入），再按 `ced_indices` gather 成压缩行域
    （`model.py:414-449`）；返回后模型把 `positions/input_ids` 换成 `ced_positions/ced_input_ids`、`decoder_compacted=True`
    （1216-1219），后续 21–39 层在压缩行域跑。若 `boundary_encoder_only`：层 20 只写 global KV，模型在
    `model.py:1180-1215` 清零 sink 列并返回 `_encoder_only_zeros[:full_num_tokens]`（29 行）与全零 aux。
  - Engram 暂存回调：层循环里遇 `layer.engram` 消费 `_pending_engram_stage` 或 layer_hash_index==1 的
    `_pending_engram_prefetch`（1157-1167）；模型在 setup 时准备这些闭包（`model_state.py:622-684`）。
  - aux hidden states（DSpark 用 target 层 37–39）：在 `idx + 1 in self.aux_hidden_state_layers` 处重建
    （`model.py:1221-1275`），`pending_aux_out` 可延后到下层的 `mhc.pre` 融合（1238-1255）；结束时 `l2_prefetch.join()`
    （1280-1282）；最终 collapse/norm/SP gather/scatter（1303-1393）。`l2_prefetch` 的 issue 点见
    `attention.py:1775-1784`、`l2_prefetch.py:222-234`；`DeepseekV4DecoderLayer.build_l2_prefetch`
    （`model.py:255-325`）。
  - 流同步：`kernels.async_sinkhorn` 包整个循环（`model.py:1088-1094`），mHC pre/post 内部按需 `wait_sinkhorn`。

### 2.4 Attention metadata 与 paged KV 写入

- 元数据对象：`DeepseekV41Metadata`（`vllm/models/deepseek_v4_1/sparse_mla.py:23-45`）持有
  `block_table`、`query_start_loc`、`request_positions`、`live_counts`、`positions`、`req_id_per_token`、`slot_mapping`、
  `cache_lengths`，以及 CED 的 `decoder` 视图、`swa_replay_start`、`routing_mask`、`num_decode_tokens`。
- builder：`DeepseekV41MetadataBuilder`（`sparse_mla.py:74-190`）在构造时分配持久 arrays
  `starts/request_positions/counts/positions/reqs/slots/lengths`（84-98）；`build`（101-110）调 `_build_tilelang`
  （112-122）→ `prepare_cudagraph_replay`（124-158）里的 TileLang `metadata.builder` 原地填这些数组，然后 `_metadata`
  （159-190）返回引用它们的 `DeepseekV41Metadata`。FULL 图 replay 时 `prepare_cudagraph_replay` 也会重写同一组数组。
  每个 KV cache group 有自己的 builder（`build_attn_metadata` 按 group 遍历并缓存同 spec 的 metadata，
  `attn_utils.py:478-620`），层与层共享同一 group 的 metadata 对象（`model.py` 及 attention 都在 `get_forward_context().attn_metadata`
  里按 prefix 取）。
- CED 字段在 `model_state.prepare_attn`（`model_state.py:397-441`）里填充：`_stage_ced`（343-377）写
  `ced_state.indices/replay_start/starts/...`；`indices = state.get_indices()`（`ced.py:371-372`）；
  `routing_mask = ced_kernels.routing_mask(indices, input_batch.is_padding)`（432）；遍历 metadata 的
  `DeepseekV41Metadata` 值设置 `value.swa_replay_start`、`value.decoder = state.decoder_metadata(value)`
  （`ced.py:374-402`）与 `value.decoder.routing_mask`（437-440）；`cudagraph_mode != NONE` 且 CED 有 indices 时直接
  `raise RuntimeError("CED decoder routing requires eager execution")`（425-427）。`prepare_attn` 里
  `self._stage_ced` 先于 `super().prepare_attn`（408-414）。
- paged KV 写入（都是 per-layer 在 forward 内按 `slot_mapping` 写）：
  - SWA 记录：`attention._front` 调 `attention_front`（`attention.py:1500-1533`，slot 在 1521；`attention.py:1007-1055`
    的 `_prepare_global_kv` 路径同样写）；SP 前端在 `attention.py:1340-1470` 的 `write_swa_records`（1445、1456）。
  - 压缩主 KV 与 index key：`prepare_global_kv`（`attention.py:1007-1030`）→ `_prepare_global_kv`（1014-1055）：
    `self.compressor(...)` 得到 latent/slots（1039-1054），`_write_compressed_index_keys`（1065-1104）写 index keys 与
    `_write_v41_cache`（1094-1103）；`insert_context_kv`（945-985）用于非融合路径写 528-byte SWA records
    （`attention.py:1620-1632` 在 `_forward` 里按 `front_wrote_kv` 决定是否调用）。
  - slot 来源：`BlockTables.compute_slot_mappings`（`block_table.py:244`），`prepare_attn` 在
    `model_runner.py:2743-2762` 产出，经 `build_slot_mappings_by_layer` 传到 forward context（`model_runner.py:4612-4622`）。

### 2.5 Spec decode（copy31 + DSpark）的验证行拼接

- 配置：`--speculative-config` method `dspark`、`num_speculative_tokens=5`、`enable_adaptive_verification=true`、
  `adaptive_verification_row_cost=0.035`；`drafts=5` → `decode_query_len = num_verification_tokens + num_new_sampled_tokens`
  （`model_runner.py:372-374, 598-605`；copy31 `num_verification_tokens` 最大到 32）。capture 行数 = `max_num_seqs*(1+drafts)=96`
  （`recipe.py:570-580`）、最大 FULL 捕获尺寸 96。
- 调度器给出的 spec 行：`scheduler.py:1940-1986` 把 `request.spec_token_ids` 的前缀放进
  `scheduled_spec_decode_tokens`；async 调度下用 `-1` 占位（`async_scheduler.py:22-65`），真实草稿 token 留在 worker 的
  `req_states.draft_tokens`（`model_runner.py:400-410` 的 `DraftTokensHandler`）；worker `_drafter_spec_tokens`
  （`model_runner.py:4022-4036`）去掉 sink rejection 的 draft zero 后作为草稿长度。
- 验证行准备：`prepare_inputs`（`model_runner.py:2489-2718`）：`num_draft_tokens_per_req` → 算 `total_num_logits`；
  有 adaptive verification 时先 `compact_batch`（2535）再在 GPU 侧 `reallocate_drafts`（2574，`adaptive_verification.py:915`）；
  `combine_sampled_and_draft_tokens`（2646-2655，封装在 `tilelang_inputs`）把本步 input token（最后采样 token + 草稿）
  写进 `input_ids` 并填 `logits_indices`；`dead_row_args`（2589-2591，`adaptive_verification.py:884`）标出死草稿行；
  `num_spec_tokens_to_schedule` 决定下一步 propose 的列数（`4724-4728`）。
- 草稿裁剪：copy31 在 `adaptive_verification.get_num_tokens`（`adaptive_verification.py:616-880`）按
  `MARGINAL_TAU`/`effective_dead_rows_tau`/成本曲线选 draft 行预算；`_MARGINAL_TAU`/`CAP` 见 71-72；
  `compact_batch`/`dead_row_args`/`reallocate_drafts` 见 844/884/915。验证/rejection 在 `sample()`（2784-2920）。
- DSpark 提出：`model_runner.sample_tokens`（`model_runner.py:5031-5060`）调 `DSparkSpeculator.propose`
  （`vllm/v1/worker/gpu/spec_decode/dspark/speculator.py:207 class, 586/812 采样, 933 _generate_draft`），
  它是 `DFlashSpeculator` 子类（`spec_decode/dflash/speculator.py:49`，`uses_target_attn_metadata=False` at 51）。
  propose（608-949）：从 target 的 `aux_hidden_states`（层 37–39）合成 context states（641-699），
  `mask`/CED 时用 `gather_rows(aux, ced_indices)`（675-684）；`precompute_and_store_context_kv`（705-708、846-849；
  实现 `nvidia/dspark.py:474/699`）把草稿层自己窗口 KV 写好（`num_speculative_tokens==0` 时也做，852-854）；
  然后走自己的 query CUDA graph 或 eager 前向（860-949，`_run_model` 511、`_generate_draft` 537）。它用独立的
  `self.input_buffers`、block tables 和 query graph manager（`DFlashCudaGraphManager`），不读 target 的
  `attn_metadata`（`uses_target_attn_metadata=False`），但要读 target `input_batch` 的 `idx_mapping/query_start_loc/
  positions/seq_lens` 和 `req_states` 的采样状态；`prepare_dflash_inputs_kernel`（`tilelang_inputs.py:2302-2480+`）生成
  context/query slots、sample indices/pos、temperature/seeds 等。

### 2.6 调度器 0873/0751 与 async

- `Scheduler.schedule`（`scheduler.py:1310`）先算 `num_runnable_decodes`/`has_eligible_decode`（`_request_is_runnable_decode`
  923-942：`num_computed_tokens >= num_prompt_tokens` 且不在 `_inflight_prefills`）；`prefill_yield` 的 wall/估算 stall
  累积（1400-1446）触发 `_prefill_decode_interleave_remaining = 2`（`_PREFILL_DECODE_INTERLEAVE_STEPS`，180-181）；
  `interleave_decode_due` 使 `yield_long=True`（1446-1472），在 `schedule_running_requests`（1587）与 waiting pass 中
  把长 prefill 让给 decode / 短请求；decode 请求在同一个 running pass 里调度（1940-1986），因此一个 `SchedulerOutput`
  可以是 prefill chunk + decode 行的 mixed batch；`_update_after_schedule`（3253-3325）推进 `num_computed_tokens`、
  维护 `is_prefill_chunk`/`_first_decode_due`/`_inflight_prefills`/stall 计数；`update_from_output`（3722 起）处理
  sampled tokens、草稿回滚、`num_in_flight_tokens` 等。
- async 调度：`AsyncScheduler._update_after_schedule`（`async_scheduler.py:22-65`）给 decode 请求加占位、
  `spec_token_ids = [-1]*K` 占位、`next_decode_eligible_step = current_step + pp_size`；worker 用自己 GPU 上的
  `req_states.draft_tokens` 填入真实草稿。

---

## 3. 问题 2：要「按层段切开」必须动什么？A/B/C 逐项评估

### 选项 A：把一次 prefill 前向拆成多次（层段），段间执行解码步

先区分两个变体：

- **A1（仅 worker 内嵌套，不改调度器/engine core）——不可行/不干净。**
  一个 `SchedulerOutput` 里的解码请求只被调度一次（一组草稿行）；在 worker 里多插几次 decode 意味着
  每次 decode 都要用新 token/接受/拒绝/新草稿重新推进 `req_states` 和 scheduler 占位，还要产出一致的
  `ModelRunnerOutput`（多次 sampled_token_ids 合并）、grammar bitmask、DSpark propose、copy drafter 状态。
  调度器的 `request.spec_token_ids`/占位/`num_output_placeholders`/`decode_enqueued_at` 都不会知道这些内部步，
  会与 S2、copy31、结构化输出、async 调度冲突。因此层间解码步必须由 **engine core + scheduler 重新调度**。
- **A2（推荐的最小路线）：engine core 驱动的「prefill 切片 + 正常 decode 子步」序列。**
  新特性开着且存在可运行 decode 时，把 prefill chunk 调度成 prefill-only 的 `SchedulerOutput`，执行时按配置的
  layer 边界切段；每段执行完，引擎同步插一个正常的 decode-only 调度步（`scheduler.schedule` 变体，只排 running
  解码请求、不排新 prefill），走标准 `execute_model` + `sample_tokens`（FULL graph + DSpark propose），
  `update_from_output` 后再执行下一段；最后一段结束后照常 sample/update prefill 步的输出。

**影响面（文件/类/函数）**

| 层 | 必须改什么 | 位置 |
|---|---|---|
| 调度器 | 1) 新增 weave 开关/配置（如 `SPARK_DS41F_PREFILL_LAYER_SLICES`）；2) `schedule()` 支持「暂停中的 prefill request 不参与 decode 子步调度」「decode-only 子步不 admit 新 prefill / 不排第二个 prefill」；3) 记录/协调 0751 stall interleave 与 weave（避免双重插步）；4) 与 S2 deadline 的锚点/裁剪点协调；5) 调度输出带上 weave 标记/层范围或由 engine 决定。 | `scheduler.py:1310 schedule, 1587 schedule_running_requests, 3253 _update_after_schedule`；`async_scheduler.py:22-65`（占位与 `spec_token_ids`）；`output.py:465-560`（SchedulerOutput 新字段，仿 547 `num_spec_tokens_to_schedule`） |
| EngineCore | weave 驱动器：识别 prefill 步 → 依次 `execute_weave_slice` / decode 子步 / `sample_tokens` / `update_from_output`；期间暂停 batch_queue 并发/或给 weave 专用队列；不把 prefill 步的 `update_from_output` 提前；处理 async 占位与输出排序；late admission 的 `batch_queue[0][2].result()` 不能等一个到不了 layer 30 的切片。 | `core.py:727-736 _execute_model, 769-806 step, 823-990 step_with_batch_queue, 106/853 late admission` |
| Worker/Executor RPC | 新 RPC 或扩展 `execute_model` 参数：`layer_range=(lo,hi)`, `slice_index`, `slice_count`, `resume/state token`；`sample_tokens` 在非终片返回前不应被调用（或返回占位）；decode 子步走原 `execute_model/sample_tokens` 路径。 | `gpu_worker.py:2284-2400, 2079-2087`；`worker_base.py:247/451` |
| Model runner | 新状态槽 `PrefillWeaveState`（不复用 `self.execute_model_state`，否则 decode 子步会覆盖）；首次切片做正常 `prepare_inputs/prepare_attn/model_state.prepare_*`，但把 prefill 需要的输入与 metadata 变成 weave 私有（cloned/owned）；之后切片恢复 context/状态；末片设置 `execute_model_state` 供 `sample_tokens`；`pre_forward/finish_forward` 切到首/末片；`routed_experts_capturer`/`layer_progress`/`step_timing` 处理。 | `model_runner.py:4176-4752, 2463-2762, 4713-4731, 5283-5296`；`forward_context.py:140-205` |
| 模型 | 把 `DeepseekV4Model.forward` 的「setup（embedding/SP/Engram/GLP/aux 准备）」→「layer 循环」→「finalize（final collapse/norm/SP gather/sink columns/aux）」拆成可续跑的切片函数；所有循环内变量（carry 5 元组、`positions`、`input_ids`、`sp`、`decoder_compacted`、`engram_hashes/mask`、`aux_hidden_states`/`pending_aux_out`、`final_aux_recon`、`steer_rows`、`_pending_engram_stage/prefetch`、`l2_prefetch` join、async sinkhorn 同步）随状态保存；层 20 CED 边界允许作为切片边界；encoder_only 提前返回只能在包含层 20 的片发生。 | `model.py:956-1393`，拆点：`966-1030` setup、`1094-1276` 循环、`1280-1393` finalize；`model.py:328-497` 层 forward 不动 |
| Attention metadata/CED | prefill 的 `DeepseekV41Metadata`（每组 builder 共享持久数组）、`swa_replay_start`/`decoder`/`routing_mask`、`ced_indices` 必须变为 weave 私有（克隆或恢复）或在每片前重建；不能与 decode 子步共用 builder 的 staging 数组。 | `sparse_mla.py:84-122, 124-190`；`model_state.py:343-441`；`ced.py:277-402` |
| 配置/发布 | 新开关默认关；只在 `FULL_DECODE_ONLY` + PP=1 + 非 DBO 路径启用；无新镜像补丁依赖（纯 Python 补丁可进 vLLM patch series）；不改内核。 | — |

**CUDA graph 影响**

- **decode 侧**：不需要改捕获。decode 子步仍是标准 `execute_model`/`sample_tokens`，`dispatch_cg_and_sync_dp`
  会选中 FULL graph（adaptive verification + varlen decode 捕获 128 个 FULL 描述符），`run_fullgraph` replay。
  `captures_full_attn_metadata` 在 replay 时用 `metadata_updates` 重写 builder 数组——这正是 prefill weave 元数据
  不能继续指向共享 builder 数组的原因。
- **prefill 切片侧**：生产实际 `mixed_mode()==NONE`，prefill 是 eager（`model_runner.py:4677-4682` 直接 `self.model(**model_inputs)`）；
  S1 切片也走 eager，无需捕获 layer-chunk graph，也**不能**在 CED 有 `ced_indices` 时走 FULL/其他 graph
  （`model_state.py:425-427` 会显式报错）。如果未来把站点改成 `FULL_AND_PIECEWISE`/breakable graph，则切片边界会
  打断 torch.compile/piecewise 分段，要额外处理（MVP 先不支持）。
- **KV cache**：paged KV 按层写入。切片 0 写编码层（SWA + ratio-2 主 KV/index key）到 prefill 请求的块；decode 子步写
  解码请求自己的块/槽（不同 block table 行），不碰 prefill 请求的槽；切片 1 从层 20 继续写压缩主 KV 到同一请求的块。
  KV 块按请求隔离（`block_tables`/`slot_mappings` 每步按 `idx_mapping` 生成），所以 KV cache 本身不需要保存/恢复。
- **中间隐状态**：跨切片保存的是 carry 五元组及循环局部状态（见上表）；分层边界在 20 时，切片 0 的 carry 是
  SP 的 rank-local 行域（`SPRows.local_rows`，`sp_prefill.py:204-243`）的 `x/residual/post_mix/res_mix/ffn_pre`，
  `sp` 对象本身只是 `(num_tokens, world_size, rank, unreduced)` 的不可变 dataclass（`sp_prefill.py:204`），保存它即可；
  层 20 的 `prepare_global_kv`/`gather` 需要这个 SP carry，先 `wait_sinkhorn` 再用。
- **spec decode 影响**：decode 子步是完整一步：草稿验证行由调度器/worker 正常拼（`prepare_inputs` + adaptive
  verification），DSpark propose 也在其 `sample_tokens` 里正常做（使用该子步 target 的 aux hidden states 与
  `ced_indices`，见 `dflash/speculator.py:641-949`）；prefill 切片不做 sample/不改变 decode 的草稿状态。唯一要注意：
  原来一个 mixed step 里 target prefill+decode 同批（decode 行是 batch 前导 `num_decode_tokens`，
  `sparse_mla.py:41, 183-190`；attention `_attend_split` 对 mixed 步按 decode/extend 分两段，
  `attention.py:2000-2010, 2411-2480`）；S1 把 decode 拆成独立步后，其 batch 形状从 8192+24 行变为 ~24 行，
  DSpark 的 `prepare_dflash_inputs` 看到的 target 行数/位置也相应改变——**贪心验证应无损，但批次形状改变对浮点末位和
  copy31 成本模型（`C1_CONCAVE_COPY`/`MARGINAL_TAU` 依赖 batch 大小）有影响**，必须窗口确定性门与 copy31 回放验证。
- **确定性风险**：列成三条：
  (a) 跨切片 carry/状态保存若丢了某个隐状态或顺序（如 `pending_aux_out`、SP unreduced、engram stage）→ 数值不同；
  (b) decode 独立步与 mixed 步的行数不同 → 内核的批量无关性（docs/fundamentals 声称不变，但 0751 的确定性门只在旧
      混合形状上验证过），需要逐位对照；
  (c) 切片的中间 `mhc` async sinkhorn / SP reduce-scatter 侧流若没有 join/wait 就切走，decode 子步会与之竞态。
  窗口确定性门（24 次 + `det_compare`/`det_same`，同 S2 README 的 `det_same.py`）是唯一判据；本机无 GPU 不能证明。

### 选项 B：只改调度器，把混合批次拆成 prefill 段 / decode 段两步

- **能做的**：把 mixed step 拆成 prefill-only 步 + decode-only 步；在 chunk 之间多插纯 decode 步；改 0751 的
  stall 阈值/K 值；或改变 tier。这些都在 `scheduler.py` 里，成本最低（已有 0751 的 K=2 纯解码步、
  `prefill_yield`/`_first_decode_due` 就是同类机制）。
- **做不到的**：每个 vLLM step 仍然一次走完所有层；一个 8192 行 prefill chunk 的前向内部无法插入 decode；
  解码请求等待时间仍至少是一个层循环长度。对 CED 模型更明显：chunk 前向里 0–19 层（8192 行）和第 20 层 KV 写入
  连续执行，调度器看不到「层」这个粒度；也无法把「一个块编码到一半，先解码」。
- **结论**：本身不是 S1（只是现有分块/插步机制的变体），单独做无法达到「层切片」的尾延迟目标；但 S1 的
  engine 驱动层可以直接复用调度器这套解码步调度能力。

### 选项 C：CUDA graph / layer-chunk graph / 借用 pipeline-parallel 层分段

- **PP 机制**：`make_layers` 按 `start_layer/end_layer` 切模型（`model.py:644-658`），PP 用 `IntermediateTensors`
  传 `hidden_states`/`pre_mix`（`model.py:889-913, 1340-1361`），PP rank 间由 `pp_handler`/`gpu_worker.execute_model`
  收发（`gpu_worker.py:2295-2385`；`model_runner.py:4547-4580`）。但 PP 的分段是**跨节点/进程常驻的层切分**，
  不是同一批 GPU 上两段之间的 decode 步；生产 PP=1，改 PP=2 会改变整个部署形状、权重内存/通信/吞吐，且每段
  仍然一次连续前向，不提供「段间插 decode」。不采用。
- **layer-chunk CUDA graph**：生产 prefill 是 eager（FULL_DECODE_ONLY），prefill 形状随 chunk 行数/CED 压缩/SP 变化，
  CED 明确要求 eager（`model_state.py:425-427`）；把每个 layer slice 捕获成 FULL 图需要固定形状、静态 metadata、
  并处理 SP/Engram/CED 的所有分支。收益是省 eager launch，不是 S1 的功能前提；MVP 不应做。decode 已有 128 个 FULL 图，
  不需要为 S1 改图。
- **结论**：选项 C 工程量远大于 A，且不能解决「段间解码」的调度/状态问题；否掉。

### 汇总

| 选项 | 能做到层间解码？ | 改动面 | CUDA graph | 主要风险 | 结论 |
|---|---|---|---|---|---|
| A1 worker 内嵌套 decode | 表面能，实际调度/草稿/采样状态不一致 | model_runner | 图内混合两个 forward 不可行 | 破坏 async/spec/grammar | 否 |
| **A2 engine-core weave + layer-slice forward** | **能** | scheduler + core + worker + model_runner + model.py（全 Python） | prefill 仍 eager；decode 仍 FULL | 共享缓冲/状态保存、async/late-admission、性能权衡 | **推荐先做 MVP** |
| B 只改调度器 | 不能（仅 chunk 间插步，已有 0751） | scheduler.py | 不变 | 不满足层切片目标 | 作为 A2 子能力复用 |
| C PP / layer-chunk CUDA graph | 不能（PP 是层切分不是段间插步） | 大规模部署/编译改动 | 需新捕获 | 复杂、收益不匹配 | 否 |

---

## 4. 问题 3：最小可行实现路径

### 4.1 MVP 范围与切片选择

- **切片边界默认放在 20**：`slices = ((0,20), (20,40))`（层 0–19 编码；层 20 边界 + 21–39 解码）。
  理由：
  1. 20 正是 CED 边界（`ced.py:25-30`）：切片 1 从层 20 开始，20 的 `prepare_global_kv` 在压缩前对全行写 KV、随后
     `gather_rows` 进入压缩行域都发生在切片 1 内，不需要跨切片保存压缩后的行域；
  2. 编码侧的 index source 2/8/14 与复用层 15–19 都在切片 0 内；解码侧 candidate/index source 20/24/28/32/36 及
     其复用层都在切片 1 内。**切在 20 不会把 `topk_indices_buffer`/`_candidates` 的跨层复用拆到 decode 子步两边**
     （切在 10 或 30 会：`model.py:624` 的 32 MiB topk buffer 与 `attention.py:730` 的 128 MiB `_candidates` 会被
     中间的 decode 子步覆盖前几行，导致 prefill 后续层读到错数据）；
  3. 编码层的 Engram 1/14 都在切片 0 内，避免 Engram hash/stage 被 decode 重写后还要恢复。
- 如果后续要更细切点（如 encoder 10、decoder 30），必须：
  - 切在 encoder（<20）：保存/双缓冲 `topk_indices_buffer` 与（若切到 >20）`_candidates`；保存 Engram 14 的
    `prepared_engram_hashes` + stage rows（或重跑 `prepare_disk_engram`）；
  - 切在 decoder（>20）：压缩行数 ≤128/请求（除非 prompt logprobs 的 `keep_full`，`ced.py:104-119` 里 `KEEP_ALL`），
    要保存这些少量行的 `topk_indices_buffer[:rows]` 与 `_candidates[:rows]`、`_candidate_lens`（每请求 ≤128，代价小）；
  - 切在 20 之前/之后：`ced_indices`/`swa_replay_start`/`decoder` metadata/`routing_mask` 只对切片 1 有意义，可延后到
    切片 1 重建，或 slice 0 时连同 metadata 一起克隆。
- MVP 启用条件（默认关闭）：env 开关（例如 `SPARK_DS41F_PREFILL_LAYER_WEAVE=1` + 可选切点列表）；
  仅当 (a) `cudagraph_mode == FULL_DECODE_ONLY`（或等价地无 piecewise/breakable），(b) PP=1、DBO off、LoRA off、
  (c) 有至少一个可运行 decode 且当前步是含 prefill chunk 的步，(d) 提示词为文本（`inputs_embeds` 可克隆时先支持，
  MM 图片输入的 `inputs_embeds` 也克隆即可，先标为未充分验证）；否则走原路径，逐 step 不变。

### 4.2 跨切片必须保存/隔离的状态（逐项）

| 状态/缓冲 | 现状（锁定树） | 为什么会被 decode 子步破坏 | MVP 处理 |
|---|---|---|---|
| `InputBuffers`（input_ids/positions/seq_lens/query_start_loc/logits_indices/is_padding/expanded_*） | `input_batch.py:19-61`；`model_runner.prepare_inputs` 每步原地写 | decode 子步 `prepare_inputs` 重写同数组 | 切片 0 后把 prefill 需要的切片 **clone 成 weave 私有**（或重算），切片 1 用私有 tensors；`input_batch` 中 host np 数组只需保存引用/拷贝 |
| attention metadata（每组 builder 的 `starts/positions/reqs/slots/lengths/request_positions/counts`） | `sparse_mla.py:84-98, 112-122`；`DeepseekV41Metadata` 持有这些数组引用（23-45） | decode 子步 `prepare_attn`/FULL replay `prepare_cudagraph_replay` 原地覆盖 | 切片 0 构建后，把每个 metadata 对象的 tensor 字段 **clone**（`routing_mask`、`decoder` 视图、`swa_replay_start` 也克隆；数量：每 group 数组 ≤16384 元素 × 若干，几十 MiB 级）到私有 metadata dict；或改写 builder 支持双缓冲。首版 clone 最安全 |
| `ForwardContext` 与其 `__dict__` 缓存 | `forward_context.py:140-205`（全局 `_forward_context` 206-219）；attention `_shared_decode_metadata`/`_attend_split` 把缓存挂在 context 的 `__dict__`（`attention.py:2372-2480`） | 每个 forward 重建/覆盖全局 context；decode 子步会替换 | 每片 `with override_forward_context(prefill_ctx):` 重新进入切片 0 保存的私有 context（或每片新 context + 私有 metadata），不要在 decode 子步期间保持 prefill context 为活动态 |
| CED 状态：`ced_indices`、`swa_replay_start`、`value.decoder`、`routing_mask`、`_ced_encoder_only` | `model_state.py:343-441`；`ced.py:371-402`；`model.forward` 用 `ced_indices`（`model.py:1099`） | decode 子步 `_stage_ced`/`prepare_attn` 重写 `CEDState.indices/replay_start/starts`、metadata 和 `_ced_encoder_only` | 切片 0 保存 `ced_indices.clone()`、私有 metadata 里已包含 `decoder`/`swa_replay_start`/`routing_mask`；模型输入 `ced_indices` 传私有 tensor；切片 1 不再读 `model_state.ced_state`（只读传入的 metadata/输入） |
| Engram（`prepared_engram_hashes`、staged rows、`_pending_engram_stage/prefetch`） | `model.py:723-724, 795-854, 1157-1167`；`model_state.py:512-684` | decode `prepare_inputs` 会 `prepare_disk_engram` 重写 hash 平面和 staged rows；`_pending_*` 是模型属性单例 | 切点 20 时 Engram 1/14 都在切片 0 消费完，无跨步需求；若切点 <14，必须保存/重放 hash 平面与 stage rows，并把 `_pending_*` 放进 weave 状态 |
| `topk_indices_buffer`（[max_tokens,512] int32，32 MiB） | `model.py:624-631`；attention 写/读（`attention.py:2170, 2185-2246, 2319`） | decode 子步的 indexer 写前若干行；后续 prefill 复用层读同一 buffer | 切点 20：编码源/复用均在切片 0，解码源/复用均在切片 1，**安全**。切点 10/30：对预填充行做 clone/restore，或双缓冲（改 attention 选择 buffer） |
| `_candidates` / `_candidate_lens`（层 20 的候选块表，最大 16384×2048 int32=128 MiB/rank） | `attention.py:726-733`，写/读 2181-2204、2142-2155 | decode 子步层 20 写自己的前几行；之后 prefill 解码层 24/28/32/36 读 `source._candidates[row:row_end]` | 切点 20：切片 1 从层 20 开始先写本片压缩行（≤128/请求），后续同片读取 → 安全。切点 30：保存/恢复前 ≤128 行的 `_candidates`/`_candidate_lens`；切点 10 不涉及（层 20 在切片 1） |
| `_sink_columns`（[max_tokens,hc_mult] float32） | `model.py:717-722, 1286-1293, 1376`；sampler sink 读取 | decode FULL 写自己的前缀；prefill finalize 写整段 | prefill 在切片 1 末尾才写 `_sink_columns[:full_tokens]`，decode 子步已采样完；时序上安全，但要保证 prefill 的 `sample_tokens` 在 decode 后仍读到自己的行（若 sampler 用 `input_batch.idx_mapping` 与 `_sink_columns`，需检查 sink 路径；站点默认 `VLLM_SINK_REJECTION` 未设） |
| SP（`SPRows`、`sp_prefill.activate`、unreduced RankOrderParts、side stream） | `sp_prefill.py:204-243, 907-945`；`model.py:966-983, 450-496` | carry 是 rank-local 行域；decode 子步 SP 关闭（≤96 行 <205） | 保存 `sp` 对象 + carry；切片边界前 `kernels.wait_sinkhorn`（及必要的 SP 侧流事件/流序）；切片 1 继续用同 `sp` 进入层 20，之后边界设 `sp=None`（与现逻辑一致） |
| mHC async sinkhorn | `model.py:1088-1094`；层内 `kernels.wait_sinkhorn`（`model.py:382, 426, 1112, 1217`） | 切片结束时 side-stream 可能在写 carry 的 residual | 切片边界前显式 `wait_sinkhorn`（或同步侧流），需要 GPU 验证 |
| L2 prefetch | `l2_prefetch.py:73-80, 222-234`；每层 `l2_prefetch.issue`（`attention.py:1775-1782`），forward 结束 `join`（`model.py:1282`） | 片尾不 join 会在 decode 期间与侧流冲突/状态悬空 | 每片结束 `l2_prefetch.join()`；层 20 前后 prefetch 计划是静态的（`build_l2_prefetch_plans` 首次 eager 建立，`model.py:500-519`），重进可复用 |
| `ExecuteModelState` 单槽 | `model_runner.py:474, 4713-4731, 4755-4780` | decode 子步 `execute_model`/`sample_tokens` 会占用并清空同一槽 | 新增 `PrefillWeaveState` 私有槽；decode 子步用正常 `execute_model_state`；末片再把 prefill 状态转成 `execute_model_state` 给 `sample_tokens` |
| `LayerProgress`（late admission） | `late_admission.py:56-99`；`model_runner.py:4748-4750` 从 `execute_model` 返回 `reply()`（等待层 30 事件） | 若切片 0 在层 30 前结束却返回 reply，engine 的 `late_admission` 等 `batch_queue[0][2].result()` 会等一个永远不会 record 的事件；若切片 1 越过层 30 又会触发一次 | weave 步禁用 late admission（返回 None，engine 用同步路径等该步完全结束）；或在 weave 外层只对完整 prefill 步处理 admission。需要测试 |
| `routed_experts_capturer` / `step_timing` / EC/KV connector | `model_runner.py:4614, 4702-4709, 4713`；`core.py` | 多次 partial forward 会重复/漏记 timing 或调用 connector 两次 | 首片 `pre_forward`、末片 `finish_forward`；routed experts 只在末片/完整输入上采集；把 weave 子步从 iteration metrics 单列 |
| async 调度占位与 batch_queue | `async_scheduler.py:22-65`；`core.py:823-990` | 暂停的 prefill request 仍在 `running`，`num_computed_tokens` 已被推进、`num_in_flight_tokens>0`；decode 子步的 schedule 若把它当可调度对象会重复调度；`num_output_placeholders` 与输出时序 | `schedule_weave_decode(paused=...)` 过滤 paused prefill；weave 期间引擎按序 wait 每个子步（放弃 batch_queue 的跨步重叠，或做专门的串行队列）；`update_from_output` 顺序严格 |

### 4.3 MVP 调用序与函数签名（伪代码）

```python
# scheduler.py（新，默认关；名字只作设计示意）
class Scheduler:
    def schedule_weave_prefill(self, ...) -> SchedulerOutput:
        # 同 schedule()，但在有可运行 decode 且 weave 开启时：
        # - 只排当前 prefill chunk（不含 decode tokens；原有 mixed 路径关闭）
        # - 记录 weave token / 暂停的 prefill req_id
        # - 不改变 0873 的 chunk 边界/对齐（仍是 8192 网格）
    def schedule_weave_decode(self, paused_prefill: set[str]) -> SchedulerOutput:
        # 只排 running 中可运行的 decode 请求（正常 spec_token_ids/placeholders、
        # S2 deadline 裁剪、875/876 copy31 预算、async 占位）
        # 不 admit waiting、不排其他 prefill；跳过 paused_prefill；
        # 走完 _update_after_schedule（更新 decode_enqueued_at / placeholders）
        # 返回的 SchedulerOutput 带 weave_decode=True

# core.py
def _run_weave_step(self, prefill_output: SchedulerOutput, slices: tuple[tuple[int,int], ...]):
    # 1) 切片 0：不调用 sample_tokens
    fut = self.model_executor.execute_weave_slice(
        prefill_output, layer_range=slices[0], slice_index=0, last=False)
    fut.result()                       # 同步：保证 device 顺序与 S2 时钟准确；MVP 先不做跨步重叠
    for i in range(1, len(slices)):
        if self.scheduler.has_runnable_decodes(excluding=prefill_output.paused_req_ids):
            dec_out = self.scheduler.schedule_weave_decode(prefill_output.paused_req_ids)
            dfut, timing = self._execute_model(dec_out)
            dout = dfut.result()
            if dout is None:
                dout = self.model_executor.sample_tokens(None).result()
            outs = self.scheduler.update_from_output(dec_out, dout)
            self._emit(outs)           # decode 子步输出立即交付
        # 2) 下一片（末片 finalize 后填 execute_model_state，供 prefill 的 sample_tokens 使用）
        fut = self.model_executor.execute_weave_slice(
            prefill_output, layer_range=slices[i], slice_index=i,
            last=(i == len(slices) - 1))
        fut.result()
    # 3) 完整 prefill 的采样与更新（非终块无输出；终块产出首 token/释放 first_decode_due）
    grammar = self.scheduler.get_grammar_bitmask(prefill_output)
    out = self.model_executor.sample_tokens(grammar).result()
    self._emit(self.scheduler.update_from_output(prefill_output, out))

# gpu_worker.py / model_runner.py
def execute_weave_slice(self, scheduler_output, layer_range, slice_index, last):
    if slice_index == 0:
        self._weave = self.model_runner.begin_prefill_weave(scheduler_output, layer_range)
    return self.model_runner.run_prefill_slice(self._weave, layer_range, slice_index, last)

# model.py
class DeepseekV4Model:
    def forward_prefill_slice(self, input_ids, positions, inputs_embeds,
                              intermediate_tensors, lookback_token_ids, ced_indices,
                              slice_start, slice_end, *, state=None) -> tuple[torch.Tensor|None, PSliceState]:
        # slice_start==0（setup）:
        #   embedding / SP plan_rows / engram hash+mask / glp steer_rows / aux setup  (对应 model.py:956-1094)
        #   执行 self.layers[slice_start:slice_end]，保存 PSliceState
        # slice_start>0（resume）:
        #   恢复 carry=(hidden_states,residual,post_mix,res_mix,pre_mix), positions, input_ids,
        #   sp, decoder_compacted, engram_hashes/mask, aux_hidden_states, pending_aux_out,
        #   final_aux_recon, _pending_engram_*, l2_prefetch 状态
        #   继续执行 layers[slice_start:slice_end]（含 idx==20 的 boundary 逻辑，model.py:1099-1219）
        # 若 slice_end == 20 且 encoder_only：在层 20 的 prepare_global_kv 后走 model.py:1180-1215 的零输出分支
        # 若 slice_end == end_layer：执行 finalize（model.py:1280-1393）并返回完整输出
```

`PSliceState`（最小字段）：
`carry(hidden_states, residual, post_mix, res_mix, pre_mix)`、（SP 时 `sp: SPRows`）、`positions`、`input_ids`、
`steer_rows`、`decoder_compacted`、`engram_hashes`、`engram_mask`、`aux_hidden_states`、`pending_aux_out`、
`final_aux_recon`、`_pending_engram_stage/prefetch`（仅当切点 <14 时需要，默认 20 不需要）、`use_async_sinkhorn`。
`PrefillWeaveState`（runner 侧）：`input_batch`（含私有 input tensors）、`attn_metadata`（私有克隆）、
`slot_mappings_by_layer`、`forward_context` 模板、`ced_indices`、`scheduler_output`、`grammar 相关 host 状态`、
`prefill_req_ids`、`finished_req_ids`、`dp_sync`、`ec_connector_output`、`num_spec_tokens_to_schedule`、
`model_inputs` 的私有 tensor 副本、`routed_experts`/timing 记录。

### 4.4 必须先验证的实验（离线/窗口探针）

1. **E1（GPU 单机/四节点短窗口，最高优先）分片等价性探针**：在固定 8192 行 prefill batch 上比较
   单次 `model(**inputs)` vs 在层 20 切开、中间插入空转（先不插 decode，只把两片放两个 call）的最终 hidden states/logits
   是否逐位一致。它先区分「切片状态保存本身」与「decode 子步干扰」两类问题；覆盖 encoder-only 块与最后一块
   （CED 压缩 + aux 层 37–39）两种形状；检查 SP 路径（T=8192）与 `wait_sinkhorn`/l2_prefetch 边界。
2. **E2（GPU）并发缓冲干扰探针**：切片 0 → 一个真实 decode-only 子步（4 路解码，FULL graph + DSpark propose）→ 切片 1；
   验证：(a) prefill 输出与单 forward 逐位相同；(b) decode 子步输出与单独 decode 步相同；(c) 检查 `topk_indices_buffer`、
   `_candidates`、CED metadata、Engram、`_sink_columns` 在切片 1 前后是否被覆盖；(d) 重复至少 2 次启动。
3. **E3（GPU）分层计时/profile**：measure 每层/每段的 GPU 时间：0–9、10–19、层 20 的 `prepare_global_kv`（8192 行）、
   层 20 到 39（压缩行）、以及 4 路纯 decode 子步（44–50 ms 估算）。用 torch profiler 或 CUDA event；
   目的：确认 8192 块 ~1.35s 与各段占比，选择 N 个切点（例如 3–4 段）而非盲切 10 层一段。
4. **E4（GPU）CUDA graph 兼容性**：确认 decode 子步仍走 128 个 FULL 描述符之一（看 `_last_batch_cg_mode`/cudagraph_stats），
   无重新捕获；prefill 切片为 `CUDAGraphMode.NONE`（eager）；CUDA graph 捕获的静态输入 buffer 与 prefill 私有 clone
   不共享地址；late admission 事件不悬挂。
5. **E5（CPU，可提前做）调度器/EngineCore 状态机测试**：用 fake executor 验证 weave 序列：paused prefill 在
   `schedule_weave_decode` 中不会被排；decode 子步按顺序 `update_from_output`；prefill 只在末片后 update 一次；
   async 占位不丢；S2 deadline 在切片间隔下按预期触发（见 §5）；可仿照 S2 的 `tests/v1/core/test_prefill_yield.py`
   用 `VLLM_PLATFORM=cpu` 跑（不改生产臂）。

### 4.5 离线工作量（估）

- MVP（切点 20 两片、默认关、同步 engine 驱动、无 MM/LoRA/PP、CPU 状态机测试）：**约 4–6 天**（~800–1200 行 Python：
  scheduler 150–250、core 150–250、worker/model_runner 250–400、model/model_state 200–300、tests 150–250）。
- 可配置多切点（10/20/30）+ 缓冲双缓冲/快照 + async 流水优化 + S2 集成：**约 2–3 周**（plan 里 1–2 周偏乐观，
  主要被共享缓冲隔离、async/late-admission、确定性验证吃掉）。
- 窗口：一次探针窗口（同 S2 流程，四节点，只跑短负载 + profiler/探针）约 1–1.5 h；一次候选窗口（构建镜像 + boot gate +
  确定性 + 突发重放 + 恢复）约 2–2.5 h，另加构建/节点准备。不需要新内核/驱动。

---

## 5. 问题 4：与 S2（DecodeDeadline，补丁 0882）的关系

S2 已离线备在 `experiments/2026-12-18-s2-decode-deadline/`（分支 `aotsukiqx/s2-decode-deadline-prep`，补丁
`vllm/0882-decode-deadline-cap-draft-rows.patch`）。它在锁定树 0876 之上改：

- `request.py:214` 新字段 `Request.decode_enqueued_at: float|None`；
- `scheduler.py`：`_resolve_decode_deadline`（env `SPARK_DS41F_DECODE_DEADLINE_MS`/`_GUARD_MS`，默认 96/6；非法值关闭/回落）、
  `_oldest_decode_enqueue_time`（扫 `running` 中可运行 decode 取最小时间戳；刚变 decode 的以 `now` 入队）、
  `schedule()` 开头算 `slack_ms = T - G - (now - oldest)*1000`，≤0 时对 `running` 非 prefill 请求
  `_trim_decode_drafts`（清空 `spec_token_ids`，sink rejection 保留 draft zero），跳过 `pad_spec_decode` 与
  copy 占位扩宽，令 `SchedulerOutput.num_spec_tokens_to_schedule=0`；`_update_after_schedule` 末尾对已调度
  decode 请求写 `decode_enqueued_at = now`；`_free_request`/`_preempt_request` 清 None；`AsyncScheduler`
  `resolve_num_spec_tokens_to_schedule` 用 0 铺占位；
- 测试：`tests/v1/core/test_prefill_yield.py` 新增 9 个。

**S1 可直接复用的部分**：

1. `Request.decode_enqueued_at` 字段、`_oldest_decode_enqueue_time`、`_trim_decode_drafts`、`_resolve_decode_deadline`
   及其 env 解析逻辑（S1 的 decode 子步调度同样需要「按墙钟把草稿行压 0」）。
2. `SchedulerOutput.num_spec_tokens_to_schedule=0` 接口与 async 占位连锁（`async_scheduler.py`）；
3. S2 的 CPU 测试结构与突发门/重放脚本（`scripts/burst_make_replay.py`, `burst_replay.py`, `burst_gate.py`, `det_same.py`）。
4. S2 的 `Request` 字段清理点（finish/preempt）在 S1 的 paused prefill 流程里仍然成立：paused prefill 请求不是
   runnable decode，不会污染最老时间戳。

**S1 下必须改/注意的 S2 语义**：

1. **锚点/检查时机变了**：S2 现在在每次 `schedule()` 开头检查 slack，锚点是「上次该 decode 请求被排进 step 的
   schedule 墙钟时刻」。在 S1 里，decode 步之间的间隔是**层切片 + decode 子步**；如果引擎同步等切片完成后再
   `schedule_weave_decode`，`now - decode_enqueued_at` 就近似等于上一 decode 步 + 切片时间，语义还算合理；
   但若要保留 async 流水（不等 GPU 完成就排下一子步），主机的 `now` 不含上一 decode 的真实执行时间，slack 会低估。
   因此 S1 必须二选一：MVP 同步等每片（同时给 S2 准确墙钟），或在每个切片开始时由引擎显式调用
   `scheduler.note_weave_slice_start(oldest_decode_enqueue_at)` 之类的锚点（S2 需加一个 hook）。
2. **裁的是 decode 子步，不是 prefill 步**：S1 的 prefill-only 步里没有 decode 行，S2 在它的 `schedule()` 里跑
   `_trim_decode_drafts`/`num_spec_tokens_to_schedule=0` 没有对象（循环只动 `not is_prefill_chunk`）；应在
   `schedule_weave_decode` 的 `schedule()` 开头做同样的裁剪，且 `skip_drafts`/copy widening 的跳过逻辑仍正确。
3. **96/6 目标与 S1 切片时长的关系**：803/8192 块的执行时间约 1.35 s，若切成 2 片每片约 0.67 s；只要切片
   >90 ms，S2 的 96/6 deadline 在每个 decode 子步都会判过期并把草稿压零，decode 每步只出 1 token，反而低于
   12-17 的 6.9 tok/s（除非 decode 步数大幅增加）。参考实现的目标 96 ms 是「slice + decode 步」级别的预算，
   不是「整块」级别；本站若同时开 S1+S2，应把 `SPARK_DS41F_DECODE_DEADLINE_MS` 设到切片+decode 估计附近
   （或让 S1 的切片时长按 deadline 选择），并且 S2 的「只有 0 或 copy31 自适应预算」需要一个按 slack 选草稿宽度的
   中间档（参考的 `batch_cost.h` 成本表），否则只有「压零/不压」两档。**首轮 S1 窗口应不带 S2（或把 S2 关闭），
   把 S1 的层切片收益与 S2 的草稿裁剪分开测**；两者同开需要额外的 S1.5 设计。
4. S2 的 `num_spec_tokens_to_schedule=0` 恢复逻辑（过期后下一 step 恢复 5）在 S1 的多次 decode 子步里仍适用，
   但测试要改成 weave 序列（prefill slice→decode→prefill slice→decode），验证草稿行 `[0,5...]` 与
   `decode_enqueued_at` 更新不跨 prefill-only 步误清。

---

## 6. 问题 5：可行性结论、量化权衡、风险清单、窗口-only 清单与估算

### 6.1 可行性结论

**推荐继续**，但先做 E1–E4 探针/分层计时，按「配置化切片数」做窗口，不要一上来固定 10 层一段。
理由：

- 实现面全在 Python（调度器 + engine core + worker/model_runner + `DeepseekV4Model.forward` 拆分），不需要
  C++/CUDA/TileLang 改动，复用现有 FULL decode graph、KV cache 和 DSpark 路径；
- 生产实际是 FULL_DECODE_ONLY（prefill eager），没有「prefill 捕获新 CUDA graph」的障碍；
- 收益与代价可算：以 12-17 `run-1217-rev/base8192` 回执为基（8192 块 ~1.35 s；纯 decode 步 4 路 ~44 ms；
  挤占期间每路 6.9 tok/s、平均 decode 步间隔 ~340 ms ≈ 每块 ~4 个 decode 步）：
  - 不做 S1：每 1.35 s 块内平均 4 个 decode 步（其中 mixed 1 + 0751 纯步），最坏 decode 间隔约整块 1.35 s；
  - S1 切成 N 片（每片后 1 个 decode 纯步）代替 0751 的 K=2 机制：总时间 ≈ 1.35 s + N×0.044 s；
    decode 步/块 = N；平均每路出字 ≈ N×2.35 / (1.35+0.044N)；
    N=4：≈ 6.4 tok/s（与基线持平）但最大间隔从 1.35 s 降到 ~0.38 s（尾延迟大幅改善）；
    N=6：≈ 8.5 tok/s（+23%），块时间 +7%，最长提示词约 +7%；
    N=8：≈ 10.2 tok/s（+48%），块时间 +10%，最长提示词约 +10%。
    这些是**基于 12-17 回执的估算，不是实测**；它表明：「尾延迟改善」是 N=2–4 也能拿到的确定收益，
    「平均出字提升」需要 N 足够大（超过 0751 现有的 ~4 步/块）且与 longest prompt 的 +10% 门限冲突，窗口要先测 E3。
  - 若保留 0751 的 K=2 额外纯步，S1 的增量步数还会叠加；所以 S1 必须显式接管/关闭 0751 的 stall interleave，
    否则两套机制重复插步、把 longest prompt 推过门。
- 风险集中在共享缓冲/状态隔离和 async/late-admission 交互，这些都有明确的隔离方案（§4.2）和可先在 CPU/GPU 探针
  验证的清单（§4.4）；不是不可逾越的障碍。

### 6.2 风险清单（按严重度）

| 风险 | 严重度 | 证据/触发点 | 缓解 |
|---|---|---|---|
| 共享持久缓冲被 decode 子步覆盖：`topk_indices_buffer`、`_candidates`、builder metadata、CED state、Engram hash/stage、sink columns | 高 | §4.2；`sparse_mla.py:84-122`、`attention.py:726-733`、`model_state.py:343-441`、`model.py:624` | 切点默认 20 避开跨步复用；metadata/输入 clone；切点 10/30 时快照或双缓冲；E1/E2 探针 |
| async 调度/占位：paused prefill 仍在 running，decode 子步若重复调度 prefill 或占位错位 → 输出重复/丢失/断言 | 高 | `async_scheduler.py:22-65`；`scheduler.py:3253-3325, 3722` | `schedule_weave_decode` 显式 paused 集合 + decode-only；MVP 同步等子步；CPU 状态机测试（E5） |
| late admission 事件悬挂/重复 | 高 | `late_admission.py:56-99`，`model_runner.py:4748-4750`，`core.py:853` | weave 步禁用 late admission/不走 `layer_progress.reply()`；或只在完整步回复；窗口验证 |
| SP 侧流 / async sinkhorn 未 join → 与 decode 子步竞态，数值漂移 | 高 | `model.py:1088-1094, 1106`；`sp_prefill.py:299-370` | 切片边界 `wait_sinkhorn` + 侧流同步；E1 逐位对比；必要时 MVP 在切片边界 `torch.cuda.current_stream().synchronize()`（先慢后优） |
| decode 独立步行数从 mixed（8192+24）变 ~24，浮点/成本模型差异 | 中高 | `sparse_mla.py:41, 183-190`；`attention.py:2000-2010`；`adaptive_verification.py:616-880`；文档声称批量无关但未覆盖此形状 | 窗口逐位确定性门（24 次+`det_compare`/`det_same`）；copy31 参数对照；E2 比较 decode 输出 |
| 0751 stall interleave 与 S1 双重插步，longest prompt 超门 | 中高 | `scheduler.py:180-181, 1400-1446, 3319-3322` | S1 开启时接管/关闭 0751 的 K=2 插入；在 brief/开关里明确 |
| S2 与 S1 同开时 96/6 target 在每个 decode 子步过期，草稿压零，出字反降 | 中高 | `s2/README.md:92-97`；S2 补丁 `scheduler.py` | 首轮分开测；S2 锚点改为切片开始/解码完成；S2 中间档按 slack 选宽度（后续） |
| SP carry/秩布局 / unreduced parts 跨切片保存出错 | 中 | `sp_prefill.py:204-243, 811-830`；`model.py:1050-1082` | 保存 `SPRows` + carry；E1 覆盖 SP T≥205；必要时 MVP 禁用 SP（先正确后性能） |
| CED 边界/encoder-only 返回零分支处理错（切片 0 也在层 20 前，但 encoder_only 需执行层 20 的 KV 写） | 中 | `model.py:1180-1215`；`model_state.py:360-376` | 切片含层 20；E1 覆盖 encoder-only chunk 与终 chunk 两种形状 |
| 异步 token 输出顺序/采样延迟：等每个子步 GPU 完成会降低流水，或不等会破坏 S2 时钟 | 中 | `core.py:823-990`；`model_executor.sample_tokens` | 先同步 MVP 正确性；再做 GPU 序列化但不阻塞 host 的优化（需显式 S2 锚点） |
| MM 图片/多模态输入、LoRA、PP、COW/prefix-cache 边界 | 低中 | `model_runner.py:4533-4550`；生产有 vision 上限 67 图、无 LoRA、PP=1 | MVP 限于 text/克隆 inputs_embeds；对 `scheduled_encoder_inputs`/`prompt_embeds` 报错回退默认路径 |
| 度量/可观测性被 slice 子步污染（10s throughput 行、iteration details） | 低 | `core.py` iteration metrics / `loggers.py` | weave 子步单独计数或仅完整 prefill 步计 prompt throughput；window 判据用 `requests.jsonl` + prometheus（S2 脚本） |

### 6.3 窗口-only 验证项与估算

**必须先过的探针（可在一个短窗口完成，不进候选臂）**：

1. 重建/确证四节点树与镜像（或 dev 容器直接挂补丁文件）——`build prepare --lock --only vllm` 复现 tree；
2. E1 逐位分片等价（encoder-only 与终块两种输入、SP T=8192、CED 压缩）；
3. E2 decode 子步干扰 & 两次启动；E4 CUDA graph dispatch/无重捕获；
4. E3 分层 profile（各层段 GPU ms、纯 decode 步 4 路 ms、host IPC 一次 execute/sample 往返 ms）。

**候选窗口（若探针通过）**：

- 启动门：同 S2 的 boot gate（Engram 8/8/0/0、镜像 ID、模型 1214、copy31 七开关、tier 8192、threshold 16288、
  batched 16384、dev 行），加 weave 开关值/切片列表在启动日志里；四节点同 ID；
- 确定性硬门：24 次 + S2 的 `det_compare`/`det_same`/`det_record`（验证切片前后及 decode 独立步下 token 逐位一致）；
  至少覆盖一次「有并发解码时 prefill 切片」与一次「SP 触发（≥205 tokens）」「encoder-only chunk」「终 chunk」；
- 突发门：复用 S2 `scripts/burst_make_replay.py`/`burst_replay.py`/`burst_gate.py`（4 路 6000 token 解码 + 8/18/28/38 s
  到达的 170K/262K/322K/267K 长提示词），看 `under_per_stream`、`longest_prompt_s`、`overall_per_stream`、
  `worst10_per_stream`（以及新增的 slice 后 decode 间隔直方图/成功率）。门的建议：
  - 目的若含「同时改善两头」：`under_per_stream ≥ +20%`、`longest_prompt_s ≤ +10%`、`overall_per_stream ≥ −2%`（同 S2）；
  - 但按 §6.1 估算，N=6–8 的 longest 可能落在 +7–10% 边缘，窗口应至少做 2 个 N 臂（如 N=4 与 N=6）或先用 E3
    实测再定臂；若只做 N=4 很可能 only worst10/tail 改善、平均持平，需要在任务书里先约定判据。
- 恢复：同 S2 窗口第 6 节：退回 `PROD_SHA`、`cluster start --replace --apply`、镜像回 `copy31-image-1`、
  不删 `.packed` 若权重未变、核对 Engram 8/8/0/0/health/doctor。

**估算**：离线 MVP 4–6 天（含 CPU 测试）；探针窗口 1–1.5 h；候选窗口 ~2–2.5 h（约 138–180 分钟，含构建与恢复，
参考 S2 brief 的 138 分钟基线）。若切点 10/30 + 双缓冲 + S2 集成，另加 1–2 周。

---

## 7. 问题 6（可选加分）：最小原型骨架（只到骨架/未落地，未验证）

没有为 S1 硬造可运行假实现：本机无 GPU、也没有 S1 补丁链。下面给的是可落成补丁的最小骨架清单，明确标为**未实现**：

1. `vllm/v1/core/sched/scheduler.py`：
   - 类常量/初始化读 `SPARK_DS41F_PREFILL_LAYER_SLICES`（如 `"20"` 表示边界 20；默认空=关），打印启动日志；
   - `schedule()` 新增 keyword-only `weave_paused: frozenset[str] = frozenset()`、`weave_decode_only: bool = False`
     或单独 `schedule_weave_decode(...)`：复用现有 `schedule()` 主体，在 running/waiting pass 开头过滤
     `request.request_id in weave_paused`，`weave_decode_only` 时令 `admit_prefill=False`/`_short_prefill_waiting=False`，
     并禁止排起 prefill chunk 的请求；
   - S1 开启时禁用 0751 的 `_prefill_decode_interleave_remaining` 触发（改由 weave 边界插步）。
2. `vllm/v1/engine/core.py`：`_run_weave(prefill_output, slices)`（§4.3）；在 `step()`/`step_with_batch_queue` 里检测
   `scheduler_output.weave_slices`（SchedulerOutput 新字段，默认 None）分支；weave 期间强制串行等待每个子步；
   不调用 `late_admission` 的 `batch_queue[0][2].result()` 路径。
3. `vllm/v1/worker/gpu_worker.py` + `model_runner.py`：
   - worker RPC `execute_weave_slice`（或给 `execute_model` 加 weave 参数），调
     `model_runner.begin_prefill_weave(...)` / `run_prefill_slice(...)`；
   - `PrefillWeaveState` 数据类、`self._weave` 槽；`_clone_prefill_metadata()` 克隆每个 `DeepseekV41Metadata`
     tensor 字段与 `ForwardContext` 所需字段；`prepare_inputs/prepare_attn` 结果私有化；
   - 末片构建 `ExecuteModelState` 并置 `self.execute_model_state`，令原 `sample_tokens` 不变。
4. `vllm/models/deepseek_v4_1/nvidia/model.py`：
   - 抽出 `_forward_setup`、`_forward_layer_range`、`_forward_finalize`；`forward()` 默认路径拼接三者为原逻辑；
   - slice 路径：状态 dataclass；边界前 `kernels.wait_sinkhorn` + `l2_prefetch.join()`；层 20 的 CED 分支保持在
     `_forward_layer_range` 内；`encoder_only` 零返回只允许在含 20 的片发生。
5. `vllm/models/deepseek_v4_1/nvidia/model_state.py`：提供 CED metadata 快照/恢复工具（或在 `model_runner`
   克隆 metadata 后不再触碰 `_stage_ced` 的持久数组）。
6. CPU 测试骨架（仿 S2 的 `tests/v1/core/test_prefill_yield.py`）：
   - fake executor 记录调用序：`slice(0,20) → decode → slice(20,40) → sample(prefill) → update(prefill)`；
   - 不变量：paused prefill id 不在 decode 子步 `num_scheduled_tokens`；decode 子步 `update_from_output` 先于下一片；
     prefill 只在末片后 update 一次；async 占位与 S2 deadline 在 weave 序列下行为；
   - **未运行**：本机本次没有搭 CPU scheduler 环境（S2 README 描述需 `~/miniforge3/envs/vllm` + venv/shim），
     也没有写/应用任何 S1 补丁，因此这些测试仅为设计清单，不是已验证结果。

---

## 8. 未决清单、与任务书冲突/需注意的事实

**未决（需要 GPU 窗口或后续实现才能定）**

1. E1/E2 逐位等价是否成立（尤其 SP、async sinkhorn 侧流、CED 压缩、decode 独立步的 batch 形状变化）。
2. 8192 块下各层段实际 GPU 时间分布（决定切点，不一定按 10 层均分；层 20 的 `prepare_global_kv` 在全行上可能很重）。
3. 与 0751 K=2 的净关系：S1 开启时关闭 0751 后，decode 步/块与 under_per_stream 的实测变化；窗口需要的 N 臂。
4. async 调度 + late admission（`VLLM_LATE_ADMISSION_LAYER=30`）在 S1 下的完整交互；MVP 串行化后的 host/IPC 开销。
5. MM/图片输入（`uses_inputs_embeds`）、prefix-cache COW、复制/流式请求、`keep_full` prompt logprobs 等边界；
   MVP 计划先只允许文本、无 COW 边界的步启用，其余退回原路径。
6. S2+S1 同开时的 deadline 语义与草稿宽度中间档（S2 目前仅 0/copy31 自适应两档）。
7. 真实的 12-17 收据 p50 计算方式（S2 README 的 340–351 ms 是 1 s Prometheus 采样导出的平均迭代间距；与
   12-16 生产日志的 712–1153 ms 单步、solo 预填充推算的 ~860 ms/块不同口径）；窗口应用逐次迭代日志/事件来
   直接量 `slice` 与 `decode` 时间，不能只靠 1 s 采样。

**与任务书/已有文档不一致或需补充的事实**

- 任务书说「模型 40 层…MLA 注意力（以你读到的为准）」——补上 CED 压缩边界（层 20）、ratio 2/1、4 流 mHC、
  Engram 层 1/14、DSpark 草稿层 3 个（target aux 37–39）；本报告所有涉及层切片的判断都基于这棵树的实际结构。
- 任务书/计划把 S1 预期写成「唯一同时改善两头的做法」；按本站 12-17 数据，S1 的**尾延迟（最大间隔/worst10）**
  在 N=2–4 时明确改善，但**平均每路出字**的提升取决于每块 decode 步数超过现有 0751 的 ~4 步/块，且受
  longest prompt +10% 门约束；因此窗口应先量 E3 并设置 N 臂，不能只承诺「两头都改善」。
- 任务书提到生产补丁 head `27b970e7f23a` / tree `a3fc638f0867`：本地离线重建得到同一 tree，HEAD 因 committer 不同
  为 `dd649ca6acc7312c751d716aa222e3977e7f2baa`（tree 完全一致，行号以该 tree 为准）。
- 任务书说「12-17 窗口里 8192 档挤占期间步长 p50 ~340–351 ms」：核对为每秒采样得到的平均迭代/解码步间隔；
  单个 8192 行块的实际执行约 1.35 s（170,087 token / 28.09 s 的回执推算），不要把 340 ms 当作块前向耗时。
- S2 已在独立分支备好 0882 补丁与窗口 brief；本报告没有应用/修改 S2 分支，也没有改任何 `config/`、`manifests/`、
  `releases/`、`bin/`、`spark_ds41f/`、`scripts/` 顶层，只新增了本目录的 README。

**可复查的来源**

- 锁定树源码：`vllm/v1/engine/core.py`、`vllm/v1/worker/gpu_worker.py`、`vllm/v1/worker/gpu/model_runner.py`、
  `vllm/v1/worker/gpu/cudagraph_utils.py`、`vllm/v1/worker/gpu/dp_utils.py`、`vllm/v1/worker/gpu/input_batch.py`、
  `vllm/v1/worker/gpu/block_table.py`、`vllm/v1/worker/gpu/attn_utils.py`、`vllm/v1/worker/gpu/late_admission.py`、
  `vllm/v1/worker/gpu/model_states/default.py`、`vllm/v1/worker/gpu/spec_decode/{adaptive_verification,speculator}.py`、
  `vllm/v1/worker/gpu/spec_decode/{dflash,dspark}/speculator.py`、`vllm/v1/worker/gpu/tilelang_inputs.py`、
  `vllm/v1/core/sched/{scheduler,async_scheduler,output}.py`、`vllm/v1/request.py`、`vllm/forward_context.py`、
  `vllm/models/deepseek_v4_1/{ced,attention,sparse_mla,sp_prefill,l2_prefetch}.py`、
  `vllm/models/deepseek_v4_1/nvidia/{model,model_state,dspark,vl_model}.py`、`vllm/config/compilation.py`。
- 站点/配置：`releases/spark-ds41f-1214-copy31/{cluster.json,upstreams.lock.json}`、`scripts/recipe.py`、
  `docs/serving-audit-2026-10-01/model-config.json`、`docs/fundamentals.md`。
- 12-16/17 回执与报告（本机只读）：
  `/Users/colin/.orca/bots/bot-2/reports/2026-12-16-burst-latency/{2026-12-17-window2-result.md,2026-12-17-window3-result.md,2026-12-17-miaai-weave-comparison.md,run-1217-rev/base8192/*}`；
  `s2-decode-deadline-prep/experiments/2026-12-18-s2-decode-deadline/{README.md,vllm/0882-decode-deadline-cap-draft-rows.patch}`。
