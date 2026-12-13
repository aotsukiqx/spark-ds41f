# Item 87 独立代码审查与单元测试报告（746 → 748）

- **审查对象**：`aotsukiqx/spark-ds41f` draft PR #13，分支 `aotsukiqx/copy31-dead-rows-starvation`，head `8976d58fb407dd9372d2bf4a4482d48de07118cf`（base `site/on-main`）。
- **新增测试分支**：`aotsukiqx/item87-review-tests`（基于 `8976d58fb407dd9372d2bf4a4482d48de07118cf`，仅在 `experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/` 下新增文件，未修改任何冻结对象）。
- **一句话裁定**：**可开窗口**（无 P0 缺陷，无 P1 阻塞；发现 2 条 P2 测试覆盖缺口与 1 条 P2 窗口说明小瑕疵，已在 `review-tests/` 补齐单测验证）。

---

## 一、按严重度排序的问题清单

### P0（不该开窗口）
- 无。

### P1（可以开窗口，晋升前必须修）
- 无。

### P2（记下即可）
1. **0875 补丁自带测试未覆盖 `SPARK_DS41F_MARGINAL_TAU` 与 `SPARK_DS41F_MARGINAL_TAU_CAP`**
   - **位置**：`experiments/2026-12-13-copy31-dead-rows-starvation/vllm/0875-concave-copy31-and-marginal-dead-rows-tau.patch`（`tests/v1/spec_decode/test_concave_copy31_marginal_tau.py:1-88`）；对应实现 `vllm/v1/worker/gpu/spec_decode/adaptive_verification.py:71-72, 760-786`。
   - **现象**：将 `_MARGINAL_TAU_CAP` 破坏为硬编码 `0.99` 后，0875 自带的 3 条测试全部通过（`3 passed`, `rc=0`）。
   - **复现命令**：在 748 树上将 `adaptive_verification.py:72` 改为 `_MARGINAL_TAU_CAP = 0.99` 后运行：
     `PYTHONPATH=.work/shim:.work/shim-tl:.work/vllm-748 VLLM_PLATFORM=cpu .work/venvu/bin/python .work/run_pytest.py .work/vllm-748/tests/v1/spec_decode/test_concave_copy31_marginal_tau.py`（返回 `rc=0`）。
   - **已补测**：`review-tests/test_item87_review.py::test_marginal_tau_pure_decode_multi_req_and_cap`（变异后 `rc=1` 响亮失败）。

2. **0875 补丁自带 `test_copy_drafts_env_override_stays_within_one_warp` 在 746 上仍通过（未测环境变量接线）**
   - **位置**：`tests/v1/spec_decode/test_concave_copy31_marginal_tau.py:80-88`；对应实现 `vllm/config/speculative.py:1839-1849`。
   - **现象**：该测试直接构造 `CopyDraftsConfig(min_match=16, max_drafts=31, initial_drafts=8)`，未验证 `SpeculativeConfig.__post_init__` 读取 `SPARK_DS41F_COPY_MIN_MATCH`/`MAX_DRAFTS`/`INITIAL_DRAFTS` 与 `initial_drafts=min(_c_init, _eff_max)` 钳制，因此在 746 树上 `2 failed, 1 passed`。
   - **复现命令**：
     `PYTHONPATH=.work/shim:.work/shim-tl:.work/build/vllm-19f2c20ed4d6-b45b564c/src/vllm VLLM_PLATFORM=cpu .work/venvu/bin/python .work/run_pytest.py .work/vllm-748/tests/v1/spec_decode/test_concave_copy31_marginal_tau.py`（`FF.`，`test_copy_drafts_env_override_stays_within_one_warp` 通过）。
   - **已补测**：`review-tests/test_item87_review.py::test_speculative_config_copy_drafts_env_wiring`（748 通过，746 `rc=1` 失败）。

3. **Arm 2 名义时间表与条件门槛冲突（已裁定本次窗口跳过）**
   - **位置**：`experiments/2026-12-13-copy31-dead-rows-starvation/window-brief.md:273-275, 417-418`。
   - **现象**：4.3 要求 Arm 1 两次 boot 结束且早于 T+120 才跑 Arm 2，而 4.2 名义结束时间为 T+136。协调员 12-13 已明确本次窗口跳过 Arm 2，不阻塞开窗。

---

## 二、五件事逐项结论

### 1. 移植保真（0875 vs PR #1361 `0e9623b895`；0876 vs PR #1396 `3163bd638`）
- **0875 对上游 PR #1361（`0e9623b895`）**：
  - `vllm/config/speculative.py:1839-1849` 与 `vllm/v1/worker/gpu/spec_decode/adaptive_verification.py:67-72, 510-535, 610-611, 763-785` 与上游 `experiments/2026-12-04-concave-copy31-marginal-tau/vllm/0001-concave-copy31-and-marginal-dead-rows-tau.patch` **逐字节一致**。
  - `tests/v1/spec_decode/test_concave_copy31_marginal_tau.py` 与上游 `0e9623b895:experiments/2026-12-04-concave-copy31-marginal-tau/test_concave_copy31_marginal_tau.py` `diff -u` 无差异（仅路径归入 `tests/v1/spec_decode/`）。
  - 在 746 树（`18dafa86d889`）上 `git am` 后 `HEAD^{tree} = a3fc638f0867c49f88a97484b66815d8f4b75126`，与锁文件完全一致；`cmp` 两个 `screen/` 副本均 `rc=0`。
- **0876 对上游 PR #1396（`3163bd638`）**：
  - **路径适配**：上游位于 `packages/spark_ds41/spark_ds41/spec_decode/adaptive_verification.py`，我方 746 树位于 `vllm/v1/worker/gpu/spec_decode/adaptive_verification.py`（安全）。
  - **省略 `_step_dead_rows_rc` 与 utility 分支**：`grep -n "utility_dead_rows\|_step_dead_rows_rc"` 在 746 树 `adaptive_verification.py` 返回空（不存在该机制）。省略 `step_rc`、`dead_rows_strict_gt`、`self._step_dead_rows_rc = None` 仅保留 `step_tau` 路径（`adaptive_verification.py:797-810`）在 746 树上**安全**。
  - **`_pp_async_copy_pending` 同步前移至 c1 分支之前**：位于 `adaptive_verification.py:692-698`，**与上游 PR #1396（`3163bd638` L838-844）完全一致**，并非移植改写。前移原因：c1 校准分支结束后仍需读取 `stale_confidences[dspark_verifying, 0]`（L809）判断 `dead_rows_starved`；在 TP4（`pp_size=1`）下 `_pp_async_copy_pending` 恒为 `False`，在 PP>1 下前移同步是保证读到已落地 D2H 数据的必要前提，**安全**。
  - **测试改写**：上游 `test_utility_dead_rows_starvation_explores_without_dead_rows` 替换为适配 tau-only 的 `test_step_dead_rows_tau_boundary_starvation_explores_without_dead_rows`，并新增 2 条边界测试（`test_calibrated_c2_starvation_idle_threshold_boundary`、`test_calibrated_c1_starvation_keeps_budget_until_explore`），均安全有效。

### 2. 环境变量不设时的行为边界与 `tp4-switched-eb1a` 可达性
- **独立验证 README 声明**：
  - 补丁 1（0875）的 7 个环境变量全部默认关闭/原值，不设时行为与 746 完全一致。
  - 补丁 2（0876）常开：在 `test_calibrated_c2_starvation_idle_threshold_boundary` 中独立复现校准态两请求边界——`k=0, 1` 时 746 与 748 均返回 `61`，`k=2, 3` 时 746 返回 `61`、748 返回 `59`（746 失败 `assert 61 == 59`，748 通过）。
- **0876 在环境变量不设时还会改变行为的 3 条路径及 `tp4-switched-eb1a` 可达性**：
  - 生产配置证据（`releases/spark-ds41f-1201/cluster.json`）：
    - `serve_args`（L180）：`--speculative-config {"method":"dspark","num_speculative_tokens":5,...,"enable_adaptive_verification":true,"adaptive_verification_row_cost":0.035}`（DSpark + 自适应验证开启，且 `SpeculativeConfig.__post_init__` 对 `dspark` 自动启用 `CopyDraftsConfig`）。
    - `shapes.tp4-ring.environment`（L278，被 `tp4-switched` → `tp4-switched-eb1a` 继承）：`SPARK_DS41F_DSPARK_DEAD_ROWS_TAU="0.2"`。
    - `shapes.tp4-switched-eb1a.sizing`（L324）：`max_num_seqs: 16`。
  - **路径 A：多请求纯 decode 步**（`adaptive_verification.py:713` `and idle < 2`）：
    - **可达**。`max_num_seqs=16` 且 `dead_rows_tau=0.2`、`enable_adaptive_verification=true`，并发 ≥ 2 请求且连续 ≥ 2 步 `raw_p0 < dead_cutoff` 时触发，跳过陈旧首草稿 shrink，主机预算提前降为 0。
  - **路径 B：CopyDrafter 与 DSpark 混合步**（`adaptive_verification.py:817-823`）：
    - **可达**。`dspark` 自动开启 CopyDrafter；当请求 A 命中 CopyDrafter（`eligible_drafts > 5`）而请求 B 的 DSpark 持续饥饿达 32 步时，第 32 步探索会将 `draft_budget` 抬升至至少 `min(copy_drafts + count(dspark_verifying), max_draft_budget)` 并置 `_step_dead_rows_tau = 0.0`。
  - **路径 C：第 32 步探索步**（`adaptive_verification.py:814-825`，含 c1 与 c2+）：
    - **可达**。任何 `dead_cutoff > 0` 且 DSpark 连续 32 步 `raw_p0 < dead_cutoff`（或 `draft_budget == 0`）时，第 32 步强制 `_step_dead_rows_tau = 0.0` 以允许估计器重新观测。

### 3. 测试咬合（补丁 10 条 + 新增 4 条 + 2 条违规变异）
- **重跑补丁自带 10 条测试**：
  - 748 树：
    - `test_adaptive_verification.py -k 'starvation or starved or recovers_after_zero_acceptance'`：**7 passed**（`rc=0`）
    - `test_concave_copy31_marginal_tau.py`：**3 passed**（`rc=0`）
  - 746 树（测试文件取自 748）：
    - `test_adaptive_verification.py -k 'starvation or starved or recovers_after_zero_acceptance'`：**7 failed**（`rc=1`）
    - `test_concave_copy31_marginal_tau.py`：**2 failed, 1 passed**（`rc=1`，`test_copy_drafts_env_override_stays_within_one_warp` 未测环境变量接线而在 746 上通过）
- **新增 4 条独立审查测试（`review-tests/test_item87_review.py`）**：
  - 748 树：**4 passed**（`rc=0`）
  - 746 树：**4 failed**（`rc=1`）
- **2 条违规变异注入（748 树临时注入并已 `git checkout --` 还原）**：
  1. **变异 A**：将 `adaptive_verification.py:72` 的 `_MARGINAL_TAU_CAP` 硬编码为 `0.99`（忽略 `SPARK_DS41F_MARGINAL_TAU_CAP`）。
     - 补丁自带 `test_concave_copy31_marginal_tau.py`：**3 passed（`rc=0`，漏抓）**。
     - 新增 `test_marginal_tau_pure_decode_multi_req_and_cap`：**1 failed（`rc=1`，`assert 0.17300235290132776 == 0.12`，响亮抓住）**。
  2. **变异 B**：删除 `adaptive_verification.py:713` 的 `and idle < 2` 门控条件。
     - 新增 `test_unset_env_c2_starvation_idle_lt_2_gate`：**1 failed（`rc=1`，`assert [2, 2] == [0, 0]`，响亮抓住）**。

### 4. Arm 1 无损性与确定性门「数值噪声 vs 缺陷」判别
- **读码确认**：
  - `vllm/v1/worker/gpu/spec_decode/rejection_sampler.py:110` 设置 `self.use_block_verification = True`，`rejection_sampler_utils.py:1239-1305` 在 `draft_logits is None and use_block_verification ...` 时走 TileLang `verify_and_resample`。
  - 温度 0 下，每个草稿位与 `argmax(target_logits)` 逐位比对，首个拒绝位或 bonus 位输出 `argmax(target_logits)`，**算法上对草稿数严格无损**；但 `max_drafts` 16→31 或 unclamped/marginal `dead_rows_tau` 改变批内验证行数后，GEMM/MoE 归约次序可能出现 1 ULP 浮点差异并翻转接近平局的 `argmax`。
- **结合确定性门结构（`experiments/2026-10-12-r6g/token_determinism_text.py:170-206`）区分数值噪声与缺陷**：
  - 4 个记录哈希（`18d619615e51` / `d65686498eb8` / `0a2dacdde6ff` / `12fd825767d2`）来自**单请求 solo 参考运行**（L170-171）；同一次运行还执行 `c8`、`staggered`、`mixed`、`mixed15`（L174-183）并要求与 solo 参考逐 token、逐 logprob 一致，汇总为 `identical`（L186-206）。
  - **判别规则**：
    1. **Control 先行排雷**：若 Control（纯 1201 + 档位 8192）的 4 个哈希就偏离记录值（尤其是 `long_sha256`），属于 `PREFILL_CHUNK_TIER=8192` 档位/当天数值差异，按任务书立即停下回报。
    2. **仅 `identical=False` 而 4 个 solo 哈希全匹配**：问题明确落在**多请求路径**（Arm 0 上指向 0876 的 `idle < 2`；Arm 1 上指向 `MARGINAL_TAU`/`UNCLAMP_DEAD_ROWS_TAU` 改变多请求有效行数）。检查 `token_determinism_text.py` 输出的 `first_token_diff` 与对应位置 top-2 logprobs 差值：若差异点为极窄平局（`Δlogprob ~ 1e-3` 级）且后续无结构性乱码，为批大小变化引起的归约噪声；若在大幅领先的 argmax 上偏离或出现非法 token/截断，则为**缺陷**。
    3. **Arm 1 的 solo 哈希偏离但 Control/Arm 0 全匹配**：指向 c1 路径（`COPY_MAX_DRAFTS=31` / `C1_CONCAVE_COPY=1` / `UNCLAMP_DEAD_ROWS_TAU=1`）。同样对照 `first_token_diff` 处的 top-2 logprob 间隔与 `quality` 门（`ok=true`, 0 errors）判断，且无论归因为何，硬门不放宽（偏离即触发即停条件 1）。

### 5. `window-brief.md` 对照实现与离线语法检查
- **语法检查**：15 个 `sh` 块 `bash -n` 全过（`fail=0`），13 个 `EOF` heredoc 体 `bash -n` 全过（`fail=0`），2 个 `PY` heredoc 体 `py_compile` 全过（`fail=0`），1 个 `JSON` heredoc `json.loads` 通过。
- **门禁与实现一致性**：
  - 硬门定义（`window-brief.md:27, 343-347`）已正确包含两部分（4 个哈希 + 6 次 `identical == True`），与 `token_determinism_text.py` 一致。
  - 2.3 停产前在途门（`window-brief.md:130-149`）使用 `curl -sf --max-time 10` 且要求 `n >= 2` 才输出数值否则 `unknown`，并以 `[ "$INFLIGHT" = "0" ]` 严格字符串判等，不会在 `curl` 不可达时 fail-open。
  - 6.1/6.3 恢复校验均使用完整 40 位 SHA `3b6d4727775487669019d6c3d74c008cd61b75c0`，且 6.1 校验失败不阻断 6.2 启动生产。
  - Arm 2（4.3）已裁定本次窗口跳过，未纳入阻塞项。

---

## 三、测试统计

- **新增测试文件**：`experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/test_item87_review.py`（共 4 条）
- **运行命令（748）**：
  `PYTHONPATH=.work/shim:.work/shim-tl:.work/vllm-748 VLLM_PLATFORM=cpu .work/venvu/bin/python .work/run_pytest.py experiments/2026-12-13-copy31-dead-rows-starvation/review-tests/test_item87_review.py`
- **结果汇总**：
  - 补丁自带 10 条：748 上 **10 passed**（7 + 3，`rc=0`）；746 上 **9 failed, 1 passed**（7 failed + 2 failed / 1 passed，`rc=1`）。
  - 新增审查 4 条：748 上 **4 passed**（`rc=0`）；746 上 **4 failed**（`rc=1`）。
  - 两条违规变异：
    - 变异 A（`_MARGINAL_TAU_CAP` 硬编码 `0.99`）→ 被 `test_marginal_tau_pure_decode_multi_req_and_cap` 抓住（`rc=1`）；
    - 变异 B（删除 `and idle < 2`）→ 被 `test_unset_env_c2_starvation_idle_lt_2_gate` 抓住（`rc=1`）。
- **SSH 拒绝桩核查**：全程 `PATH` 前置拒绝桩，日志为空（0 次 SSH 尝试）。
