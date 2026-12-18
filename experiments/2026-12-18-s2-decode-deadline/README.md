# 解码侧 S2 DecodeDeadline 离线备件（2026-12-18；窗口崩溃后修复轮）

离线准备，未接触任何节点、未 ssh/scp/sftp/rsync、未跑 docker、未开窗口、未建镜像、未 deploy、未 push。基线分支
`fork/site/on-main` = `79bcacbfc6c59f7f27774a30dab8d9dacf708f76`（release 1214-copy31 的 promotion commit），工作分支
`aotsukiqx/s2-decode-deadline-prep`。生产停的提交是 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`（`79bcacbfc` 的祖先，差
docs/receipts）。生产 `spark-ds41f:copy31-image-1`（vLLM 0001..0876，748 补丁，`27b970e7f23a`/`a3fc638f0867`）。
窗口是否打开、何时打开、promotion 与否由业主/协调员决定。

**2026-12-18 修复轮**：首个候选窗口（worker ctx_4f9c8b2f666f）在 s2deadline-b1 第一个确定性请求上崩溃（`update_from_output`
的 `assert 0 <= num_draft_tokens <= num_drafter_tokens`，旧 0882 树 `scheduler.py:4009`；窗口已按硬门恢复生产）。本轮
修复 0882（`_trim_decode_drafts` 改 rebind，不原地改共享占位列表）、补回归测试、重锁并把镜像 tag 升为
`spark-ds41f:s2-deadline-2`（`s2-deadline-1` 仍在四节点上，`build image` 拒绝覆盖已有 tag）。证据与根因见 A2 节。

## 目录内容

| 文件 | 是什么 |
| --- | --- |
| `vllm/series`, `vllm/0882-decode-deadline-cap-draft-rows.patch` | 新 vLLM 系列：`include ../../2026-12-16-copy31-image/vllm/series` + 0882（S2 DecodeDeadline，含 2026-12-18 修复与回归测试）。749 补丁。`build prepare --lock --only vllm` 结果：`HEAD=8061a5eecb925457b7ca5fa2c76ba3f58ed5bd96`，`tree=fa01b1313804423a701174874db129ac28449f89`，`patchset_sha256=be3b6d47cdf6fbb68461726992868328bf713d7dac5c0057c551fa0dc15f38bf`；patch sha256 `a9e0f67d6e8f3e716cce4e8a3402c8d513b51110cb92930cc945a9695ed23bfb`（旧窗口版 0882：head `861056c18457`、tree `d4aa5244fe16`、patchset `d9bdb19c709e`、patch sha `87762020c412`）。 |
| `upstreams.lock.json` | 以 `releases/spark-ds41f-1214-copy31/upstreams.lock.json` 为底，改 `captured_at`/`updated_at`（2026-12-18）、`source_manifest`、`sources.vllm` 的 `patch_series`/`patch_count`(749)/`patch_head`/`expected_tree`；`generated_from_baseline` 保持 `2026-12-16-spark-ds41f-1214-copy31`。 |
| `source.json` | 候选自己的 source manifest：copy31 的清单 + `candidate=s2-decode-deadline`、`added_patches`、`patch_series`/`patch_count`/`patch_head`/`expected_tree`/`patchset_sha256`。 |
| `tp4-switched-s2-deadline.json`, `tp4-switched-s2-deadline-dev.json` | 候选臂：`config/cluster.json` 的 `tp4-switched-eb1a`，镜像 `spark-ds41f:s2-deadline-2`（已从 `-1` 升级，理由见 A2），五棵树 `expected_labels`（vllm=`fa01b1313804…`），`upstreams_config` 指本目录锁，环境加 `SPARK_DS41F_DECODE_DEADLINE_MS=96` / `SPARK_DS41F_DECODE_DEADLINE_GUARD_MS=6`；`-dev` 再加 `VLLM_SERVER_DEV_MODE=1`。 |
| `tp4-switched-control-dev.json` | 同日对照 dev 臂：生产配方（copy31 镜像、七条 copy31 开关、tier 8192）+ `VLLM_SERVER_DEV_MODE=1`，无 deadline 变量。 |
| `scripts/boot-arm.sh`, `boot-gate.sh`, `run-step.sh`, `det_same.py` | 启动门（Engram 8/8/0/0、镜像 tag/同 ID、profile、1214 模型、七条 copy31 开关、tier 8192、dev 行、threshold 16288/batched 16384、**deadline/guard 环境值**）、构建步包装、跨臂确定性比较。 |
| `scripts/burst_make_replay.py`, `burst_replay.py`, `burst_gate.py` | 突发重放负载生成（4 条长提示词，与 12-16/17 窗口同形）、头节点重放（4 路 6,000 token 解码 + 8/18/28/38 秒到达的长提示词，1 秒采样 `/metrics`，取 `engine.log`）和突发门（三指标带）。 |
| `scripts/brief_check.py` | 任务书离线检查器（静态/哈希/stop gate 4 例/boot gate 8 例/burst gate 5 例/锁与指纹/render/doctor/时间表）。 |
| `window-brief.md` | 候选窗口任务书（只筛不升，无 promotion；约 138 分钟，硬线默认 240 分钟）。 |

## A. S2 的设计（本站版，不照搬 A 的层切片）

### 1. 语义与代码位置（vLLM 0001..0882 树）

**开关**（`vllm/v1/core/sched/scheduler.py:1147-1190` `_resolve_decode_deadline`，启动时读一次，`__init__` 561-577）：

- `SPARK_DS41F_DECODE_DEADLINE_MS`：目标 `T`（毫秒，float），unset/空/0/负数/非有限/非数字 → **关闭**（`T=0.0`，不发 log、不写时间戳、不改任何调度路径）。
- `SPARK_DS41F_DECODE_DEADLINE_GUARD_MS`：保护 `G`（毫秒，默认 `6.0`）；非法值 warning 后回落到 6.0。
- 开启时只打一条 `decode deadline: target … guard …` 日志。

**最老解码请求的入队时刻**（`vllm/v1/request.py:214` 新字段 `Request.decode_enqueued_at: float | None`）：

- 每个 `schedule()` 开始时（`scheduler.py:1414-1434`）若开启，用 `time.monotonic()` 扫 `self.running`
  里 `_request_is_runnable_decode` 的请求，取 `decode_enqueued_at` 的最小值（`_oldest_decode_enqueue_time`，946-962）；
  刚变成可运行解码且还没时间戳的请求以 `now` 入队。
- `decode_enqueued_at` 在步骤调度完之后更新（`scheduler.py:3143-3151`）：本 step 调度到且是解码/刚结束预填充的请求
  记为本 step 的 `now`（它的下一轮解码从此刻起算），被跳过/没排上的解码请求保留旧时间戳（等待继续累积）。
- `_free_request`（`scheduler.py:4878`）与 `_preempt_request`（`scheduler.py:3361`）把它清成 `None`；因此完成/抢占
  的请求不会留住最小值，新请求的较晚时间戳也不会清掉更老的那个。
- 异步调度（生产 `--async-scheduling`，`AsyncScheduler` 提前 1 步排程）下，时间戳是「该请求上一次被排进 step 的
  `schedule()` 墙钟时刻」；提前排的下一步 elapsed 接近 0，前一步执行完后那一轮 `schedule()` 才看到它的实际步长。
  这是单步 lookahead，写在这里不改调度器原有的异步行为。

**slack 与压零**：

- `elapsed_ms = (now - oldest) * 1000`；`slack_ms = T - G - elapsed_ms`；`slack_ms <= 0` 即过期（`scheduler.py:1420-1427`）。
- 过期时在 running pass 之前把 decoding 请求的 `request.spec_token_ids` 裁掉（`_trim_decode_drafts`，964-979：
  无 sink rejection 直接清空；有 sink rejection 只保留第 1 个 token，即 draft zero——上一 step 暂存的采样 token，
  不是投机草稿，且调度器 `sink_draft_zero_req_ids` 的断言要求解码 step 至少有它，见 `scheduler.py:2966-2975`）；
  跳过 waiting pass 的 `pad_spec_decode`（`scheduler.py:2510-2521`）和 copy 占位扩宽 `_widen_copy_placeholders`
  （`scheduler.py:1857-1860`）。
- 过期时 `SchedulerOutput.num_spec_tokens_to_schedule = 0`（`scheduler.py:3024-3028`）。worker 侧
  `model_runner.py:4724-4728` 据此把 `num_spec_tokens_to_schedule` 置 0：DSpark 的 propose 结果被截成 0 列
  （`model_runner.py:5049-5053`），copy drafter 因 `num_spec_tokens_to_schedule > 0` 不跑（4989、5059），
  `get_num_tokens` 因 `draft_tokens` 为空不被调用（2430-2433）；`AsyncScheduler._update_after_schedule`
  （`async_scheduler.py:27-29,59`）用 `resolve_num_spec_tokens_to_schedule` 给下一 step 铺 0 个占位
  （sink rejection 下 1 个 draft-zero 占位）。
- **在 vLLM 里「草稿行压到零」的代码语义**：每个解码请求仍调度 1 个 bonus token（`num_scheduled_tokens` 至少 1），
  不排任何 drafter 投机 token（`scheduled_spec_decode_tokens` 为空；sink rejection 下只有 1 个 draft zero，且
  `_drafter_spec_tokens` 会把它剔除，见 `model_runner.py:4022-4034`）。不是 `num_spec_tokens` 全局清零，而是
  本 step 的 per-request spec 行清零 + 下一 step 的解析值清零。
- **恢复**：过期 step 的 `num_spec_tokens_to_schedule=0` 使下一 step 的占位为 0；若下一 step 的 elapsed < T-G，
  它自己会把 `num_spec_tokens_to_schedule` 设回 5 并在之后提出草稿，再下一 step 恢复完整草稿行（测试里是 0→0→5）。
- 不丢请求、不重切、不阻塞：没有草稿行仍每 step 采样一个 token，不会死锁；`adaptive_verification` 的
  `_steps_without_drafts` 只在有草稿的 step 调用，deadline 长期过期时草稿关闭但 token 仍前进；恢复后 copy31 的逻辑重新接管。

**和 copy31 的关系**：

- copy31 的 `MARGINAL_TAU`/`DEAD_ROWS_TAU`/`C1_CONCAVE_COPY` 在 worker host 的
  `vllm/v1/worker/gpu/spec_decode/adaptive_verification.py`：`get_num_tokens`（616-880）、`effective_dead_rows_tau`
  （604-614）、`_MARGINAL_TAU`/`_MARGINAL_TAU_CAP`（71-72，0875 改 767-789 的 marginal_s 与 step_cap）；
  它按期望收益与生存率裁「投机草稿行」，上限来自 copy31 的 31。
- S2 在调度器层：slack > 0 时它**完全不动** `request.spec_token_ids` 与 `num_spec_tokens_to_schedule`，worker 里
  copy31 的按收益裁行照旧（今天的行为）；slack ≤ 0 时调度器先做时间硬上限（把 drafter 行压到 0），worker 收到的
  drafter 草稿为空，copy31 无法再补行。顺序是：时间硬上限（scheduler） > 期望收益/DedRows（worker copy31） >
  copy31 max 31（Config）。
- 现有调度顺序（本树 `scheduler.py`）：prefill_yield 的 stall 估计累计 ≥ 1.0 s 插 K=2 纯解码步
  （`_PREFILL_DECODE_INTERLEAVE_STEPS=2` / `_PREFILL_DECODE_STALL_THRESHOLD_S=1.0`，180-181，调度处 1535-1557）；
  `_context_aware_chunk_threshold`（1192-1219）在有解码时按 tier/2048 网格切块；`_aligned_prefill_chunk`（1240）
  对齐块边界；deadline 计算在 `schedule()` 最前，早于 running/waiting pass 的一切草稿决策。

### 2. 风险分析

- **确定性**：确定性六行是 temperature 0（`scripts/sonar_determinism.py` `reasoning_off=True`；
  `token_determinism_text.py` temperature 0，见文件 7、89 行）。贪心投机验证是 lossless 的：接受的草稿必须等于
  目标 argmax，没有草稿时 bonus token 是同一 argmax；所以压草稿行不改 token 序列。**但 deadline 用墙钟**，候选在相同
  提示词下每步草稿行数会随启动时间不同而变，目标前向的批次形状会不同；如果某个内核的规约顺序对行数/批次形状敏感，
  浮点 logits 可能有末位差异。本机无 GPU，无法证明位级一致；窗口的确定性硬门（24 次 + `det_compare` +
  `det_same`）是判据。另：对非贪心采样，草稿宽度会改变 RNG 消耗，token 序列可能不同；确定性门只覆盖 T=0。
- **预填充速度 / 突发吞吐**：12-17 窗口 3 的回执里 8192 档挤占期间步长 p50 ≈ 340-351 ms（p90 ≈ 510 ms），
  每路每步约 2.35 token/step（`Mean acceptance length` 2.36），每路 6.9 tok/s。参考目标 96 ms + guard 6 ms
  在每一步挤占都会过期：草稿行压零后每步 1 token/step，预计挤占期间每路出字明显下降（除非 step 时长也随行数
  同等下降，但 8192 行预填充面前几十行解码占比很小），最长提示词只会因少数解码行变少而略快。**因此本轮候选
  臂设参考值 96/6 是硬上限的极端档；pass 带要求每路出字 ≥ +20%，若 FAIL 属预期结果之一，下一轮只改 env 目标值
  （如接近 p90 步长的 500 ms 档）即可，无需重建镜像。**
- **死锁 / 饥饿**：无新等待条件；过期只减少投机行，每 step 仍前进 1 token；sink rejection 下 draft zero 必须保留
  （否则调度器自己的断言失败或丢暂存 token），测试钉住。
- **不变默认**：`SPARK_DS41F_DECODE_DEADLINE_MS` 未设或 0 时 `_decode_deadline_enabled=False`，不调用
  `time.monotonic` 做截止期、不写 `decode_enqueued_at`、不改 spec 行、不改 `num_spec_tokens_to_schedule`、不打日志；
  同一实例 6 步网格测试钉住（见 B）。

## A2. 2026-12-18 窗口崩溃与根因 / 修复

**崩溃事实**（`/Users/colin/rt1218s2/s2deadline-b1-engine-crash.log`，2643 行）：s2deadline-b1 启动门通过，但第一个确定性
请求期间 EngineCore 在 01:00:46Z 致命退出，栈顶 `scheduler.py:4009 update_from_output` 的
`assert 0 <= num_draft_tokens <= num_drafter_tokens`。之前日志有 `decode deadline: target 96.0 ms, guard 6.0 ms` 和请求
`chatcmpl-bc4f29…` 在 output position 61/62 的 `draft_zero row rejected, 0 drafter row(s) flagged`。

**根因（旧 0882 树 `vllm/v1/core/sched/scheduler.py`）**：

1. 异步调度给同一 step 调度的**所有 decode 请求**分配同一个占位列表对象：
   `AsyncScheduler._update_after_schedule`（`vllm/v1/core/sched/async_scheduler.py:27,59`）每次 `schedule()` 新建
   `self._spec_token_placeholders = [-1] * (resolve + sink_rejection)`，然后对所有 scheduled decode 请求做
   `request.spec_token_ids = self._spec_token_placeholders`（共享同一 list）。
2. 运行 pass 把这个 list 对象直接放进 `scheduled_spec_decode_tokens[req_id]`（新树 `scheduler.py:2104-2117`；旧 0882 树同段
   2096-2109），并 `rebind` `request.spec_token_ids = []`；step 末 `_update_after_schedule` 再给已调度请求换新 list。
   **没被本 step 调度的 decode 请求仍持有上一 step 的旧 list**。
3. 旧 `_trim_decode_drafts`（旧树 `scheduler.py:964-980`）在 deadline 过期时对 `request.spec_token_ids` 做**原地**
   `del request.spec_token_ids[1:]`（旧树 `scheduler.py:977`）。若某个 running decode 请求在上一步被跳过（例如
   max_tokens 边界守卫，新树 `scheduler.py:1765-1779` / 旧树 1757-1771），它仍持有该旧 list；下一次 `schedule()` 的 trim 就把**仍在 flight 的
   上一步 `scheduler_output.scheduled_spec_decode_tokens[other_req]`**（同一 list 对象）从 6 行改成 1 行。worker 已按
   6 行验证了 5 个 drafter token（`num_verified_draft_tokens=5`），`update_from_output` 重算时看到
   `num_scheduled_draft_tokens=1`、`draft_zero=1` → `num_drafter_tokens=0`，而 `num_draft_tokens=5` →
   `assert 0 <= num_draft_tokens <= num_drafter_tokens`（旧 0882 树 `scheduler.py:4009`；0876 基线 `scheduler.py:3870`）失败。
4. **为什么 sink draft_zero rejection 触发**：请求在 max_tokens 边界被跳过（不再调度）但有 in-flight 行；若其
   draft zero 被 sink detector 拒绝（`Sink: … draft_zero row rejected, 0 drafter row(s) flagged`），该步
   `generated_token_ids` 只有替换 token，`new_token_ids=[]`，提交 0 个 token，请求**不会**在随后的
   `update_from_output` 完成、仍留在 `running`；若 draft zero 被接受并提交到 max_tokens，请求会被移出 `running`，
   旧 list 不再被 trim 碰到。候选臂 96/6 在慢 step 上频繁过期，第一次撞上该状态即崩。
5. 为什么 control 臂不崩：deadline 关闭时 `_trim_decode_drafts` 从不执行，共享 list 从不被原地改写。

**修复（新 0882 树 `scheduler.py:964-987`）**：`_trim_decode_drafts` 在 sink rejection 分支改为
`request.spec_token_ids = request.spec_token_ids[:1]`（新建 1 元素 list），非 sink 分支仍是 `request.spec_token_ids = []`；
绝不原地改共享占位列表。语义不变：slack ≤ 0 草稿行压到 0（sink 只留 draft zero）、`num_spec_tokens_to_schedule=0`；
slack > 0 与 deadline 关时行为不变。回归测试：
`tests/v1/core/test_prefill_yield.py::test_decode_deadline_trim_does_not_rewrite_a_pending_sink_step`（960 行起），
复现「a 在 max_tokens 边界被跳过且 sink draft_zero 被拒（0 token 提交，仍 RUNNING）→ b 的 pending step 持有共享 list →
下一步 deadline 过期 trim」；断言更新 b 的 `num_verified_draft_tokens=[5]` 不触发 4009 断言，且 pending 输出 6 行不被改写。

**旧/新树结果**：旧 0882 树（`git show 719cd5c55:…/0882…patch` 应用到 `27b970e7`，配新测试文件）单跑该测试：
`1 failed`，`vllm/v1/core/sched/scheduler.py:4009: AssertionError`（`assert 0 <= num_draft_tokens <= num_drafter_tokens`）；
修好的树：`1 passed`。整套 `test_prefill_yield.py` 在 0876 旧树：`9 failed, 31 passed`（含新回归测试的
`AttributeError: '_decode_deadline_enabled'`）。

## B. 补丁与 CPU 调度器测试

- 补丁 `vllm/0882-decode-deadline-cap-draft-rows.patch`：`vllm/v1/core/sched/scheduler.py`（+149/-1）、
  `vllm/v1/request.py`（+5）、`tests/v1/core/test_prefill_yield.py`（+355，扩现有 gate 文件，不新增文件，
  `config/release-tests.json` 175 个 gate 文件不变）。整个补丁 509 insertions, 1 deletion。
- 测试（`tests/v1/core/test_prefill_yield.py` 新增 7 个函数 / 10 个参数化实例）：
  1. `test_decode_deadline_off_keeps_the_step_grid_unchanged`（3 参数：未设/空/"0"）：同一实例 6 步网格，200 ms 时钟
     步长下草稿行保持 5，`num_spec_tokens_to_schedule=5`，`decode_enqueued_at is None`。
  2. `test_decode_deadline_expired_caps_draft_rows_to_zero_and_recovers`：96/6，0→0→50→150→0→0 ms 的同一实例序列，
     spec 行长度 `[0,5,5,0,0,5]`、resolve `[5,5,5,0,5,5]`；slack ≤ 0 压零、slack > 0 照旧、恢复两步。
  3. `test_decode_deadline_keeps_sink_draft_zero_as_the_only_spec_row`（50 ms / 150 ms 两参数）：sink rejection 下
     正常 6 行（draft zero + 5 draft），过期只留 `[7]` 一行 draft zero 且 `sink_draft_zero_req_ids` 仍含请求、
     resolve 0。
  4. `test_decode_enqueue_time_is_the_oldest_and_clears_when_finished`：多请求取最老；新请求的晚时间戳不清老的最小值；
     `finish_requests` 后字段清空且最小值切到下一个、最后变 None。
  5. `test_decode_deadline_decision_uses_the_oldest_decode_request`：old=100.0、new=100.05，在 100.1 只 old 过期
     （100 ms > 90 ms），调度输出 resolve 0。
  6. `test_decode_deadline_env_values`：env 解析表（unset/空/0/负/nan/inf/abc → 关闭；96/4.5；坏 guard 回 6.0）。
  7. `test_decode_deadline_trim_does_not_rewrite_a_pending_sink_step`：见 A2（2026-12-18 崩溃回归）。
- 旧树咬人：把 `scheduler.py`/`request.py` 换回前一个 head（`27b970e7`）保留新测试，跑 `test_prefill_yield.py`：
  `9 failed, 31 passed`，失败包括 `AttributeError: '_decode_deadline_enabled'`、`assert 6 == 1`（sink 行数）、
  `AttributeError: 'Request' object has no attribute 'decode_enqueued_at'`、`assert 5 == 0`（最老请求决策）、
  `AttributeError: type object 'Scheduler' has no attribute '_resolve_decode_deadline'` 及新回归测试的
  `AttributeError: '_decode_deadline_enabled'`。旧 0882 树咬人见 A2（4009 断言）。恢复后干净。

## C. 验证输出（本机，无节点操作）

- 环境（无 GPU，不下载 torch）：`~/miniforge3/envs/vllm` + `uv venv --system-site-packages .work/venvu` +
  `.work/shim/sitecustomize.py`（float4/float8 shim、fresh_cache nullcontext、accelerator no-op）。
- 锁定树（`.work/build/vllm-19f2c20ed4d6-3561ea81/src/vllm`）：
  `HEAD=8061a5eecb925457b7ca5fa2c76ba3f58ed5bd96`、`HEAD^{tree}=fa01b1313804423a701174874db129ac28449f89`。
- `git apply --check` 在 `27b970e7`（0876 head）的独立 worktree 上：`applies cleanly after 0876`。
- `python3 -m pytest tests/v1/core/test_prefill_yield.py tests/v1/core/test_aligned_prefill_chunks.py -q -p no:cacheprovider`：
  `48 passed, 2 warnings in 6.07s`。
- 连同 `tests/v1/core/test_copy_drafts_scheduler.py tests/v1/core/test_sink_draft_zero.py`：
  `3 failed, 127 passed, 2 warnings in 15.77s`；3 个失败全是环境原有的 `RuntimeError: Failed to infer device type`
  （`test_copy_drafts_widen_the_budget_and_graphs_to_the_envelope[8-...]`、`[16-...]`、`test_copy_drafts_off_without_async_scheduling`），
  打补丁前同一集合也是这 3 个失败（79 passed）。
- 回归测试旧 0882 树 vs 新树：旧树 `1 failed`，`scheduler.py:4009: AssertionError`（与窗口崩溃同一断言）；新树 `1 passed`。
- `brief_check.py`（本机，含 refusing stubs）：`all checks passed`，167 PASS，0 FAIL，`refusing stubs: 0 calls`；覆盖
  `bash -n` 所有 sh 块、24 条确定性命令顺序、4 条 burst_replay 标签/期望值、14 个 sha256、stop gate 4 例、boot gate 8 例
  （含 wrong_deadline/wrong_guard rc=9）、burst gate PASS/STOP/FAIL/不完整 rc=0/3/1/2、锁差异与指纹、render/doctor、时间表 138。
- `./bin/spark --cluster-config experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline-dev.json render spark-eb1a`
  对 control-dev 的 token 差：只差镜像（`spark-ds41f:copy31-image-1` ↔ `spark-ds41f:s2-deadline-2`）、两个 `--env` 与
  `SPARK_DS41F_DECODE_DEADLINE_MS=96` / `SPARK_DS41F_DECODE_DEADLINE_GUARD_MS=6`。
- `doctor` 离线：control-dev `rc=0 configuration OK with 15 warnings`（overlay 既有警告）；s2-deadline-dev `rc=0
  configuration OK`；s2-deadline `rc=0 configuration OK`。
- `build prepare --lock --only vllm` 输出：`locked build identifiers in experiments/2026-12-18-s2-decode-deadline/source.json,
  experiments/2026-12-18-s2-decode-deadline/upstreams.lock.json, .../tp4-switched-s2-deadline.json`；`vllm: prepared
  8061a5eecb92 (tree fa01b1313804)`；`partial preparation; run bin/spark build prepare for the complete inputs`（--only vllm）。
  `source.json` patchset_sha256=`be3b6d47cdf6fbb68461726992868328bf713d7dac5c0057c551fa0dc15f38bf`，等于
  `patchset_sha256(lock)`。

## D. 限制 / 偏离 / 未做

- **镜像 tag 升为 `spark-ds41f:s2-deadline-2`（对原任务书 `-1` 的修正）**：中止窗口已把 `s2-deadline-1` 建在头节点并
  分发到四节点（`4-3-distribute-gate.txt` 显示四节点已有/loaded）；`build image` 对已存在 tag 直接退出（
  `spark_ds41f/build.py:1654-1655`，repo 规则也禁止覆盖 tag）。新镜像内容不同，故臂、任务书、检查器全部改用
  `s2-deadline-2`；四节点上旧 `s2-deadline-1` 无需清理。
- **偏离任务书的「只动调度器」范围？** 补丁只动调度器 `scheduler.py` + `Request` 一个字段 + 同文件测试；未动 worker
  `adaptive_verification.py`、未动配置/清单/release/bin。S2 的草稿行裁剪通过调度器已有的
  `spec_token_ids`/`num_spec_tokens_to_schedule` 接口生效。
- 任务书提到「screen 副本」：本实验没有 `screen/` overlay 文件（补丁是镜像级 0882，不是单文件 bind-mount），无
  需 `cmp` 的副本；锁/source/臂逐字节以 `sha256` 写入任务书并由 `brief_check.py` 逐项核对。
- 没有跑 GPU/TileLang 测试；没有跑窗口；没有测实际突发效果；没有证明批次形状变化不影响浮点末位（窗口确定性门回答）。
- 候选臂采用参考目标 96 ms + guard 6 ms；按 12-17 回执的 8192 挤占步长（p50 ~340-351 ms），这是极端档（每步都可能过期）；
  若窗口 FAIL，下一轮建议只换 env 目标值（如 500 ms）重跑，不需要新补丁/镜像。
- 突发门指标定义与 12-17 分析一致：`under_per_stream` 用 `num_requests_running > 4` 采样段，`longest_prompt_s` 取
  `requests.jsonl` 长提示词最大 `secs`，`overall_per_stream` 取四路 decoder `completion_tokens/secs` 均值；
  `worst10_per_stream` 只报告；带的依据见 `window-brief.md` 与 `scripts/burst_gate.py` docstring。
- 未建 `receipts/`（窗口前没有回执）；窗口后由记录轮放 `receipts/` 并开 PR。
- `build prepare --lock --only vllm` 只准备 vllm 部分；完整构建输入留在窗口 4.1 在头节点准备。

## E. 窗口-only 清单

- 749 补丁在节点上 `build prepare --lock` 复现 `patch_head 8061a5eecb92` / `tree fa01b1313804`；`spark-ds41f:s2-deadline-2`
  镜像构建、四节点同 ID、五棵树标签。
- 启动门：两臂各两次启动的 Engram 8/8/0/0、镜像/profile/1214 模型/threshold 16288/batched 16384/七条 copy31 开关/
  tier 8192/dev 行/deadline 值（control none，候选 96+6）。
- 确定性硬门（24 次 + `det_compare`/`det_same`/`det_record`）：死期按墙钟压行是否仍与对照逐位相同；若不逐位，定位场景。
- 突发门：`under_per_stream` ≥ +20%、`longest_prompt_s` ≤ +10%、`overall_per_stream` ≥ −2% 的 PASS/STOP/FAIL；
  以及 `worst10_per_stream`、长期挤占每步都过期的影响。
- 恢复后四节点状态、Engram 复用、health/models、`doctor --live`。

## F. 回滚路径

- 仅本地分支提交/推 fork；未改生产/节点/镜像。丢弃：`git branch -D aotsukiqx/s2-decode-deadline-prep`。
- 窗口若已运行：第 6 节把四节点 checkout 退回 `PROD_SHA`（`5fce41e4…` 或 1.3b 记下的值），`config/cluster.json`
  `cluster start --replace --apply`，镜像保持 `copy31-image-1`，不删 `.packed`；核对 Engram 8/8/0/0、health/models 200、
  `doctor --live` rc 0。新镜像 `spark-ds41f:s2-deadline-2` 可留节点。

## 窗口结果（2026-12-18）

两次窗口都只筛不升、无 promotion；第二次窗口突发门 FAIL，**96/6 档不采用**。回执全部在 `receipts/`（第一次
`receipts/run1/` 33 文件，第二次 `receipts/run2/` 94 文件；来源、改名/gzip、逐文件 sha256 与凭据扫描见
`receipts/README.md`）。下表数字均由 `scripts/extract_receipts.py` 从回执抽取（命令与输出见 `receipts/extract.txt`），
每项注来源回执 `文件:行`；突发门原始指标已从 `head/burst/*/{prometheus-1s.jsonl,requests.jsonl}` 重算并与
`5-6-gates.txt:52-64` 逐项核对。

### 第一次窗口（`ctx_4f9c8b2f666f`，`WINDOW_SHA=719cd5c559ca946a54e983868696bb3c4de362b9`；00:00:11Z 起，01:04:01Z 收尾，63.83 分钟）

| 门 | 结果 | 来源回执 |
| --- | --- | --- |
| 启动门 | control-b1/b2 与候选 s2deadline-b1 全部 `boot gate ok`、`boot rc=0`；三次启动 Engram 均 `reused_true=8 written_zero=8 written_positive=0 reused_false=0`；候选臂 `deadline_env=96 guard_env=6`，镜像 `spark-ds41f:s2-deadline-1` | `receipts/run1/local/5-1-control-b1-boot.txt:2,80-83`、`5-2-control-b2-boot.txt:2,80-83`、`5-4-s2deadline-b1-boot.txt:2,80-83` |
| 确定性 | control：`det-compare rc=0`、`det-record rc=0`；候选 det-b1 01:00:06Z→01:00:46Z，六个摘要文件全 0 字节；01:00:46Z EngineCore fatal：`scheduler.py:4009 update_from_output` 的 `assert 0 <= num_draft_tokens <= num_drafter_tokens`，日志 9 条 HTTP 500（首条在 `:464`） | `receipts/run1/local/5-3-control-det-gate.txt:13-14,21-22`、`5-4-s2deadline-b1-det.txt:1-2`、`5-4-crash-facts.txt:3,17-18,36-41`、`s2deadline-b1-engine-crash.log.gz:109,216,230-231,243,464` |
| 突发门 | 未跑（候选臂在确定性阶段崩溃，窗口按硬门提前结束） | `receipts/run1/local/5-4-crash-facts.txt:3,36-41` |
| worst10_per_stream | 无（未跑突发重放） | — |

窗口提交是旧 0882 树（prepare：vLLM `head 861056c184576651ea07ff891c601b0dbd17cca0` / `tree d4aa5244fe16418fae9a6d3b208a80f850c67014`，
`receipts/run1/local/4-1-prepare-gate.txt:1,8-9`）；镜像 `spark-ds41f:s2-deadline-1` 四节点同 ID
`sha256:9518763139948030ccc3ad74d2f9b0ad4848fe08931793e84bacfcb664539d73`（`receipts/run1/local/4-3-distribute-gate.txt:1-6`、
`4-4-image-labels.txt:1-5`）。control 两轮 burst 均 `burst rc=0`、`errors: []`（`receipts/run1/local/5-1-control-b1-burst.txt:6-7`、
`5-2-control-b2-burst.txt:6-7`）。崩溃根因与修复见上文 A2；恢复记录：`stop rc=0`、四节点 HEAD
`5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` `dirty=0`、`start rc=0`（API `+76.4s`）、`health 200`、`doctor-live rc=0`
（6 warnings），watchdog `inactive`，hold 已撤（`receipts/run1/local/6-restore.txt:6-10,32,38,47,55-56`、`7-wrap.txt:1,28,31,33-35`）。

### 第二次窗口（`ctx_871d0f45c816`，`WINDOW_SHA=e7ebbbc8c4f70b285868a4ab245b64687f5c0c34`；T0=01:33:04Z，收尾 03:01:23Z，88.32 分钟）

| 门 | 结果 | 来源回执 |
| --- | --- | --- |
| 启动门 | 4/4 `boot gate ok`、`boot rc=0`：control-b1/b2（`spark-ds41f:copy31-image-1`，`deadline_env=none guard_env=none`），s2deadline-b1/b2（`spark-ds41f:s2-deadline-2`，`deadline_env=96 guard_env=6`）；每次启动 8 行 Engram 全 `reused=True written_bytes=0`，门值 `reused_true=8 written_zero=8 written_positive=0 reused_false=0`；四节点同树 `fa01b1313804423a701174874db129ac28449f89`、同镜像 ID `sha256:7f29eb3c4371e762d939fde26e750b0940d71f37364144b0170faf5680aac70a`；突发容器内 env：control `unset`/`unset`，候选 `96`/`6`，候选 engine log 有 `decode deadline: target 96.0 ms, guard 6.0 ms`（control 0 行） | `receipts/run2/local/5-1-control-b1-boot.txt:2,45-46,56-57,67-68,78-79,80-83`、`5-2-control-b2-boot.txt:2,45-46,56-57,67-68,78-79,80-83`、`5-4-s2deadline-b1-boot.txt:2,45-46,56-57,67-68,78-79,80-83`、`5-5-s2deadline-b2-boot.txt:2,45-46,56-57,67-68,78-79,80-83`、`4-4-image-labels.txt:5-6`、`receipts/run2/head/image-labels.txt:1-4`、`receipts/run2/local/5-*-burst.txt:10-11`、`receipts/run2/head/burst/s2deadline-b1/engine.log.txt:100`、`s2deadline-b2/engine.log.txt:100`、`receipts/extract.txt:183-184` |
| 确定性 | 24 次运行（4 次启动 × 6 场景）全 `identical=True tokens=192`；lp 摘要 `2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858`，r6g_lp 摘要 `2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b`；四启动摘要一致；`det-compare rc=0`、`det-same-b1 rc=0`、`det-same-b2 rc=0`、`det-record rc=0`（`record: 6 of 6 lines equal the record in fields 2-8; all repeats agree`） | `receipts/run2/head/det/{control,s2deadline}/det-b{1,2}/*.txt`（例 `control/det-b1/lp1.txt:6`、`r6g_lp.txt:7`）、`receipts/run2/local/5-6-gates.txt:1-14,27-28,41-42,49-50`、`5-3-control-det-gate.txt:13-14,21-22` |
| 突发门 | **FAIL**（`burst gate rc=1`）。`under_per_stream` 6.808→4.804（−29.44%）/ 6.966→4.696（−32.59%），均值 −31.02%（门 ≥+20%，判 fail）；`longest_prompt_s` 106.450→101.470（−4.68%）/ 106.240→101.700（−4.27%），均值 −4.48%（门 ≤+10%，pass）；`overall_per_stream` 19.567→19.644（+0.39%）/ 19.613→19.455（−0.81%），均值 −0.21%（门 ≥−2%，pass） | `receipts/run2/local/5-6-gates.txt:52-60,63-64`；原始重算 `receipts/extract.txt:185-209`、`receipts/run2/head/burst/*/requests.jsonl:8` |
| worst10_per_stream | control-b1 5.36 → s2deadline-b1 3.70；control-b2 5.36 → s2deadline-b2 3.77（仅报告） | `receipts/run2/local/5-6-gates.txt:61-62` |

**构建**：`build prepare --lock` rc=0，01:33:51→01:38:28，vLLM `head 8061a5eecb925457b7ca5fa2c76ba3f58ed5bd96` / `tree fa01b1313804423a701174874db129ac28449f89`（`receipts/run2/local/4-1-prepare-gate.txt:1,6,8-9`、`receipts/run2/head/build/rc/prepare.txt:1`、`head/build/logs/prepare.log.txt:5,36`）；`build image --apply` rc=0，01:38:38→01:47:02，构建 `spark-ds41f:s2-deadline-2` `sha256:7f29eb3c4371e762d939fde26e750b0940d71f37364144b0170faf5680aac70a`（485 s，最低 MemAvailable 82.0 GiB；`receipts/run2/local/4-2-image-gate.txt:1,6`、`receipts/run2/head/build/logs/image.log.gz:1,4903`）；`build distribute --apply` rc=0，01:47:10→01:53:16，四节点同镜像 ID/树（`receipts/run2/local/4-3-distribute-gate.txt:1-6`、`receipts/run2/head/image-labels.txt:1-4`）。

**恢复**（`receipts/run2/local/6-restore.txt`、`7-closeout.txt`）：`stop rc=0`（`:6`）；四节点 HEAD
`5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` `dirty=0`（`:7-10`）；`start rc=0`（`:38`，API `+78.7s`，`:32`）；
四节点镜像 `spark-ds41f:copy31-image-1` `sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`
`running=true`（`:39,41,43,45`）；`health 200`（`:47`）、root 1214（`:48`）；`doctor-live rc=0`（`:56`，
`configuration OK; live cluster matches with 6 warnings`，`:55`）。恢复后用 `grep -c reused=True` 每节点记 2 行
（共 8 行；`6-restore.txt:40,42,44,46`；`7-closeout.txt:8-11` `engram_reused=2`）；恢复回执没有单列
`written_bytes=0`，四次启动回执则均为 `8/8/0/0`。收尾：hold PID `129040`、`hold_file_exists=no`、
`hold_pid_alive=no`、`request_file_exists=no`、`watchdog=inactive`、`health 200`（`7-closeout.txt:1-14`）。协调员
11:02 CST 独立复核记与回执一致（非回执行）。

### 结论与下一步

- **不采用 96/6**：突发门 `under_per_stream` 均值 −31.02%（两轮 −29.44% / −32.59%，门 ≥+20%）判 FAIL；挤占期每步
  都把草稿行压到零，导致挤占期间每路出字下降约三成。`longest_prompt_s` −4.48% 与 `overall_per_stream` −0.21% 在各自带内
  （均判 pass），`worst10_per_stream` 也从 5.36 降到 3.70/3.77（仅报告）。这与 A 节写明的设计风险一致：96 ms 目标在挤占
  步长 p50 ~340–351 ms（12-17 回执）下每步都过期。
- **S2 机制本身工作正常**：崩溃修复后的第二次窗口确定性 24/24 全 `identical=True tokens=192`，未再触发
  `scheduler.py:4009` 断言；deadline 环境值在启动门（`deadline_env=96 guard_env=6`）与候选 engine log
  `decode deadline: target 96.0 ms, guard 6.0 ms` 生效（control 无该行）；四节点构建/分发/恢复/收尾全部通过。
- **下一步：目标值档位待业主定**（例如 500 ms 档，仅改 env 目标值，无需重建镜像）；无 promotion，未动
  `config/`、`manifests/`、`releases/`、补丁、锁、臂或任务书。
- 记录差异：派工所给结束时间 `03:01:47Z` 不在回执里（回执最后时间戳是 `7-closeout.txt:14` 的 `03:01:23Z`，T0
  `1-start.txt:1` `01:33:04Z`，合计 88.32 分钟）；恢复回执无 `written_bytes=0` 单列（见上）；`head/hold.py` 未在取回的
  `head/` 目录（见 `receipts/README.md`）。
- 本记录只新增/更新 `experiments/2026-12-18-s2-decode-deadline/` 下的 README、`receipts/` 与
  `scripts/extract_receipts.py`；生产已恢复并撤 hold。
