# 路由采样 overlay 离线准备（item 111 第二窗口前置，2026-12-17）

离线准备，未接触任何节点、未 ssh/scp/sftp/rsync、未跑 docker、未开窗口、未建镜像、未改生产、未 push。基线分支
`aotsukiqx/routing-sample` @ `52d327cf435bb862c975a1ca45e149fcd25ae772`（父 `79bcacbfc`，1214-copy31 release），
工作分支 `aotsukiqx/routing-overlay-prep`。本目录把 `experiments/2026-12-17-routing-sample/README.md` §3.2–§3.4 的方案
落成可直接交给窗口 worker 的离线套件；窗口是否打开、何时打开由业主/协调员决定。

## 目录内容

| 文件 | 是什么 |
| --- | --- |
| `overlay/model_runner.py` | 生产 vLLM 树的 `vllm/v1/worker/gpu/model_runner.py` 副本 + `RouteStatsSampler` + 两处接线（`initialize_kv_cache` 末尾绑定；`execute_model` forward 之后 `after_step`）。sha256 `087bc178…`，5567 行。 |
| `tp4-switched-route-stats.json` | 窗口 arm：extends `config/cluster.json` 的 `tp4-switched-eb1a`；镜像仍是 `spark-ds41f:copy31-image-1`；`container.mounts` 保留 `/cache` rw 并把 overlay 只读挂到 `/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py`（照 12-13 `screen-1201*.json` 机制）；`set.environment` 顶层加 `SPARK_DS41F_ROUTE_STATS=1`、`SPARK_DS41F_ROUTE_STATS_EVERY=25`、`SPARK_DS41F_ROUTE_STATS_FULL=0`。sha256 `dc5ade1f…`。 |
| `scripts/boot-arm.sh`, `scripts/boot-gate.sh` | 启动臂（`cluster start --replace --apply`）并收集/判启动门：Engram 8/8/0/0、模型 1214、镜像 tag+同一个 image id、profile=臂路径、命令行 threshold 16288/batched 16384、env（dev=0、copy31 7 条、tier8192、route 3 条、无其它 ROUTE_STATS 变量）、overlay 只读挂载、宿主机与容器内 model_runner.py sha256 == overlay、rank 0（头节点）恰好一条 `RouteStatsSampler enabled`、头节点 health/models 200 + root 1214。 |
| `scripts/restore-arm.sh` | 恢复块：停 active-arm、四节点 `containers=0 apps=0`、回到 `PROD_SHA` 干净检出并删 `site/routing-overlay`、从 `config/cluster.json` 启动、四节点核对（HEAD/镜像/profile/模型/无 dev/无 route env/无 overlay bind）、Engram 8/8/0/0、health/models/root、`doctor --live` rc=0。 |
| `scripts/sample-window.sh` | 头节点采样期间每分钟读 `/metrics`（步数、生成 token、Running/Waiting）并增量统计 rank 0 的 `[route_stats]` 行数，写 `~/rt1217rs/sample-metrics.tsv` 并打印 summary。 |
| `scripts/window_summary.py` | 采样结束后算漂移判据（基线 vs 采样中位步频/生成吞吐，`PASS` <1% / `WATCH` 1–2% / `>2%`）与样本充分性（40 层每层 ≥500 样本、`1-16`/`17-32`/`33-96` 桶各 ≥100；`>96` 只报）。 |
| `scripts/brief_check.py` | 本窗口任务书与套件的离线检查器（静态、overlay 静态/语法/env 未设执行、arm render/doctor、boot-gate 21 个模拟、restore 10 个模拟、sample/window_summary 模拟、三处 mutation、boot-arm/boot-gate 环境计数一致性检查）。 |
| `window-brief.md` | 窗口任务书（13 节，23 个 sh 块；约 84 分钟，条件延长 30 分钟后 114 分钟，硬线默认 150 分钟；无 sudo、无镜像构建、无 promotion）。 |
| `receipts/` | 窗口回执：`local/`（本机 `~/rt1217rs/` 小文件）与 `head/`（头节点取回的小文件 + `route-window.txt.gz`、`container.log.gz`）；来源、压缩、覆盖与缺失说明见 `receipts/README.md`。 |

## 生产 `model_runner.py` 的来源与核对

- 本机 `config/cluster.json` 的 `promoted_baseline` 是 `2026-12-16-spark-ds41f-1214-copy31`，vLLM 锁
  `revision=19f2c20ed4d64ae22bd009ceacadd85e2a81e354`，`patch_series=experiments/2026-12-16-copy31-image/vllm/series`
  （748 补丁），`patch_head=27b970e7f23ab3f58664beac5a33866b92ccd416`，`expected_tree=a3fc638f0867c49f88a97484b66815d8f4b75126`。
- 本机对象库 `/Volumes/LLM2/Projects/spark-ds41f/.work/upstreams/vllm-dry` 含 base commit `19f2c20e`；在 `/tmp/vllm-copy31`
  做临时本地 clone（`--shared --no-checkout`，未改源对象库），checkout base 后按 `spark_ds41f/build.py`
  `apply_patch_series` 的同一命令与 committer（`Christopher Owen <3221756+christopherowen@users.noreply.github.com>`、
  `git am --quiet --committer-date-is-author-date`）顺序应用 748 补丁：
  `HEAD=27b970e7f23ab3f58664beac5a33866b92ccd416`，`git rev-parse HEAD^{tree}=a3fc638f0867c49f88a97484b66815d8f4b75126`，
  与锁的 `patch_head`/`expected_tree` 完全一致。
- 取出的生产 `vllm/v1/worker/gpu/model_runner.py`：sha256
  `21361c5cc49e141b24dc0994d9035cbf85ef12ce49c687f3548247d70bbd4ac0`，5326 行（`git show 27b970e7:…` 同值）。
- overlay 文件在它之上只有 4 处改动：`import base64`；模块级 `RouteStatsSampler`（行 264 起，约 202 行）；
  `initialize_kv_cache` 末尾（生产行 1052 后）的 env/rank/is_profiling 门控初始化+`bind_routed_experts_capturer(self.model, sampler)`；
  `execute_model` 的 `routed_experts` 块之后加 `if not dummy_run and (route_stats := getattr(self, "route_stats", None)) is not None: route_stats.after_step(num_toks)`。
  overlay sha256 `087bc17892b6c11af4e59ad78492512ce93d3b36cdf4defe1cb2434029176494`，5567 行，`python3 -m py_compile` 通过。

### 注入点/调用链静态核对（以重建的 748 补丁树为准）

| 项 | README 行号 | 748 补丁树实际 | 结论 |
| --- | --- | --- | --- |
| `BaseRouter._select_experts` | `base_router.py:260` | `base_router.py:260` | 一致 |
| `_compute_routing` 调用 | `:291` | `:291` | 一致 |
| `capture_fn(topk_ids)` 钩子 | `:295-297` | `if self.capture_fn is not None:` `:296`；`self.capture_fn(topk_ids)` `:297` | 一致 |
| `bind_routed_experts_capturer` | `routed_experts_capturer.py:251-305` | `:251` 定义；闭包 `capturer.capture(layer_id, topk_ids)` `:277`；`module.router.set_capture_fn(capture_fn)` `:295`；`num_bound==0` 检查 `:303` | 一致；函数只 duck-type 调 `capturer.capture(layer_id, topk_ids)`，无 `isinstance` 检查，`sampler` 不需要继承 `RoutedExpertsCapturer` |
| 生产 modular 路径 | 启动日志 `Using MoEPrepareAndFinalizeNoDPEPModular` | `TileLangGateRouter(FusedTopKBiasRouter(BaseRouter))` `router.py:1125`；`is_monolithic` 为假时走 `isinstance(module.router, BaseRouter)` 分支 | 40 个 target MoE 层绑定成立（drafter 是独立 3 层模型，不在 `self.model` 里） |
| `initialize_kv_cache` | `model_runner.py:772` | `:772`；`gpu_worker.py:1618` 调用，`gpu_worker.py:1723` 才 `capture_model()` | 绑定在 CUDA graph capture 之前 |
| `init_routed_experts_capturer` / enable 分支 | `:497-504` / `gpu_worker.py:1625` | 一致 | 生产 `enable_return_routed_experts=False`；overlay 也跳过该情形并 warning |
| `execute_model` | `model_runner.py:4176` | `:4176` | 一致 |
| `num_toks` 可用性 | `:4701` 附近 | `:4224` `scheduler_output.total_num_scheduled_tokens`；`:4230` 被 `batch_req_state.num_tokens` 覆盖（含 adaptive verification 行数）；`:4701` `routed_experts = None` 块在 forward 之后、`:4704` 用 `num_toks` | 一致；`after_step(num_toks)` 插在 `:4704` 之后（DSpark/copy31 的 decode 行数 `num_toks<=96` 被采，prefill/混合大步跳过） |
| `_init_sink` sink rejection | `:3950-4005` / `:3977` | `_init_sink` `:3950`；`("routed experts", enable_return_routed_experts)` `:3977` | 一致；采样器不用内置 `--enable-return-routed-experts` |
| 路由 topk 计算 | `router.py:926-1090` / `:1264` / `:1326 左右` | `route_partials` `:926`；`TileLangGateRouter` `:1125`；`topk_ids = torch.empty(rows, self.top_k, dtype=torch.int64, …)` `:1325` | README 的 1326 左右即 `:1325`；`top_k` 由 `model_config.get_num_experts_per_tok()` 得 6 |
| 40 层 / 16 行 tile | `model.py:1793`、`moe.py:1998,2224-2237` | `model.py:1793` `num_moe_layers = config.num_hidden_layers`；`moe.py:1998` `decode_block_M=16`；`:2224` `def tile_height` | 一致 |

**设计约束逐条**（README §3.2）：`capture` 里只有 `topk_ids.shape`、两个 Python `if` 与 `self.dev[:rows, layer_id, :].copy_(topk_ids[:rows])`
（一个 D2D copy；无 `.cpu()`/`.item()`/`.numpy()`/`unique`/`bincount`/`synchronize`；checker 用 AST 断言 capture 的唯一调用是 `copy_`）；
每 25 个 decode 步在 forward 之后 `after_step` 里异步 pinned D2H（双 host 缓冲 + CUDA event，`event.query()` 非阻塞取走；
无 pinned 环境退化同步仅用于离线测试）；env 未设时 `rank_enabled()` 读 `SPARK_DS41F_ROUTE_STATS` 先返回 False（不调用
`get_tensor_model_parallel_rank`、不分配、不绑定），`execute_model` 的 `getattr(self, "route_stats", None)` 为 None；
默认只 TP rank 0（`SPARK_DS41F_ROUTE_STATS_RANK` 默认 `0`，支持 `all`）；device buffer `(96,40,6) int32 = 92 KB`，
host 双缓冲 2×92 KB；日志字段顺序与 `parse_route_stats.py` 的 `INT_KEYS` 完全一致：
`[route_stats] step= rows= live_rows= layer= distinct= routes= max= tiles16= b17_32= h1= h2= h3_4= h5_8= h9_16= h17_32= h33_64= h65_128= h129p=`
（`FULL=1` 追加 `counts=<base64 little-endian uint16[384]>`；本窗口 `FULL=0`）。

## 离线证据（本机，全部命令的 ssh/scp/sftp/rsync 桩在 PATH 最前）

- **生产树重建**：见上，`HEAD=27b970e7f23a…`，`TREE=a3fc638f087…`，`model_runner.py` sha256 `21361c5c…`（5326 行）。
- **overlay 语法**：`python3 -m py_compile experiments/2026-12-17-routing-overlay-prep/overlay/model_runner.py` rc=0；sha256 `087bc178…`；
  diff 仅上述 4 处。
- **render（token Counter）**：先临时从 `site-on-main` worktree 拷 `config/nodes-switched.local.json`（用完已删）。
  `./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a render spark-eb1a` vs
  `./bin/spark --cluster-config experiments/2026-12-17-routing-overlay-prep/tp4-switched-route-stats.json render spark-eb1a`：
  arm 相对生产只多 `--env`×3、`SPARK_DS41F_ROUTE_STATS=1`、`SPARK_DS41F_ROUTE_STATS_EVERY=25`、`SPARK_DS41F_ROUTE_STATS_FULL=0`、
  `--volume`×1、`/home/colin/nvmodels/spark-ds41f/experiments/2026-12-17-routing-overlay-prep/overlay/model_runner.py:/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py:ro`；
  生产→arm 删除项 `{}`（`/hub` 与 `/cache` 挂载保持）。
- **doctor（离线，带同一节点表）**：arm `configuration OK with 18 warnings`，rc=0。15 条是 overlay arm 丢 shape 名后与
  纯 `tp4-switched` 配方对照的既有 warning（与 prefill 套件同源），另 3 条是新增的 `SPARK_DS41F_ROUTE_STATS*` env drift warning。
- **`scripts/brief_check.py`**（PATH 最前放拒绝 ssh/scp/sftp/rsync 的桩；带节点表运行；用时约 24 秒）：
  **76 PASS，0 FAIL，末行 `all checks passed`**（准备时；窗口后套件修复重跑为 79 PASS，见「窗口结果」）。覆盖：
  - 23 个 sh 块 + 每个 heredoc body 的 `bash -n`；PY heredoc 编译；naked stdin reader 0；sudo 命令行 0；唯一 `--apply` 是生产
    `cluster stop --apply --parallel`；timetable 8 行从 T+0 链到 T+84、合计 84、硬线 150、条件 114；七处固定 sha256 与文件一致；
  - overlay `py_compile`、`capture` 唯一调用 `copy_`、无 host sync/readback、日志字段==`parse_route_stats.INT_KEYS`、
    `parse_route_stats.py --self-test PASS`、`rank_enabled()` 在 env 未设时返回 False 且不调用 TP rank 查询、env=0/1/rank/all/bad 与
    `_env_int` 默认/非法/clamp、两处接线文本/AST 断言；
  - arm JSON 断言（extends/mounts/env 精确三条/无 dev/serve 选项/镜像不变）、render Counter 差异、doctor；
  - boot-arm+boot-gate 模拟：good 打印 `overlay gate ok` rc=0；last reused=False/wrote bytes →3，wrong model →4，wrong image/two
    ids/wrong profile →5，env dev=1/route_other=1/route missing/route_every/route_full not one →6，not running/health 503 →7，
    wrong threshold →8，mount missing/container sha/host sha →9，sampler head missing/worker extra →10，start rc=7 →7；
  - restore-arm 模拟：good `restore verify ok` rc=0；container left →3，checkout sha/dirty →4，start fail →5，doctor/route env/
    overlay bind/engram reused=False/health 503 →6；
  - sample-window.sh 模拟 2 分钟：rc=0、TSV 3 行、`route_total=80 steps_delta=200`；metrics 不可读 rc=2；
    window_summary.py：500 步合成（40 层、三桶 6680/6680/6640）`drift: PASS`、`adequacy: PASS` rc=0；100 步 rc=1
    `adequacy: INSUFFICIENT`；漂移带 990→WATCH、979→`>2%`、1005/6030→PASS；缺 route 文件 rc=2；
  - 三处 mutation（改固定 hash、加 sudo、改解析 receipt 目标）均让静态检查失败；拒绝桩日志 0 次误呼。
- 临时目录与桩已清理（`config/nodes-switched.local.json`、`/tmp/vllm-copy31`、checker 的临时目录、session 桩目录）。

## 未核 / 只有窗口能答

- 未启动过 overlay 容器（硬边界：不 ssh、不 docker、不碰节点）：overlay 在 `spark-ds41f:copy31-image-1` 里的真实导入、启动日志
  `RouteStatsSampler enabled: layers=40/40 every=25 max_rows=96 top_k=6 experts=384 full=False rank=0`、CUDA graph capture 是否接受
  `capture` 的 device copy、无 `KernelNotPreparedError`/traceback，均由窗口的启动门回答。
- 未用真实容器内 `model_runner.py` 对比 sha256（只对重建的 748 补丁树核对；重建树的 `expected_tree` 与 promoted baseline 一致）；
  窗口启动门会在四节点比较宿主机 overlay 与容器内文件的 sha256 == `087bc178…`。
- 真实 `[route_stats]` 日志未产生（解析器只经 `--self-test` 合成行验证；overlay 字段顺序/键与 `INT_KEYS` 逐项静态对齐，
  `FULL=0` 时不含 `counts`）；实际样本量/桶覆盖（生产流量是否达到 500 步、三桶各 100）由窗口回答，不足时任务书要求写「未采够」。
- 漂移 <1% 未实测：`sample-window.sh` 记录每分钟 `/metrics`，`window_summary.py` 按 60 秒预检基线输出 PASS/WATCH/>2%；
  只做过合成模拟（60 秒基线 + 每分钟行），真实流量波动由窗口记录并在汇报里带 `Running` 中位数差异。
- 生产恢复后的四节点状态、`doctor --live`、Engram `reused=True` 8 行由窗口恢复块回答。

## 偏离任务书 / 已知取舍

- **`--cluster-config config/cluster.json` 渲染需要 `--shape tp4-switched-eb1a`**：本 worktree 没有 `config/site.json`，直接
  `render spark-eb1a` 会解析到别的 shape（1017/GLP）；README 的 render 对比用 `--shape tp4-switched-eb1a` 与 arm（extends 了显式
  shape）比较。窗口里的 `cluster start`/`restore`/`doctor` 都带 `--cluster-config <arm>` 或 `config/cluster.json`；生产节点上的
  `config/site.json` 负责 shape 选择（`config/site.json` 是 gitignored、节点本地文件，预检应确认生产容器 profile 是 `config/cluster.json`、
  镜像与 1214 路径符合预期）。
- **解析脚本 JSON 顶层键**：任务书写「overall / by_rows_bucket / by_layer / band_tile_share」，但现有
  `experiments/2026-12-17-routing-sample/scripts/parse_route_stats.py` 实际输出顶层键是 `overall`、`by_rows_bucket`、`by_layer`、
  `step_count`；`band_tile_share_mean` / `band_tile_share_pooled` 在 `overall` 与各分组内（没有顶层 `band_tile_share`）。任务书按实际
  解析器写明了命令与结构并标注这一点（未改解析脚本）。
- **无独立对照臂**：任务书说「生产臂/对照臂（如需要）也写上」。本窗口不做性能 A/B，生产恢复直接用 `config/cluster.json`；漂移用
  预检 60 秒生产基线 + 采样期间每分钟 `/metrics` 判定，故不新增对照臂文件。
- **延长采样**：60 分钟为默认；5.2 只在 60 分钟结束时判一次（`summary rc=1` 且 `left>=30` 时加 30 分钟，最多一次），之后无论结果
  都恢复；这是为把任务书里「60–90 分钟」落成可判定的一次性规则。
- **新增辅助脚本**：`sample-window.sh`、`window_summary.py`、`boot-arm.sh`/`boot-gate.sh`/`restore-arm.sh`、`brief_check.py`
  是把任务书里要求的采样记录、漂移判据、启动门、恢复门和离线检查做成可执行文件（参考
  `experiments/2026-12-17-prefill-p1a-p2-prep/` 的套件格式）；overlay 的 `enable_return_routed_experts` 冲突分支是一条 warning
  保护（生产为 False，不触发）。
- **权限**：overlay 挂载是 `ro`；`/cache` 保持 `rw`；本窗口无 sudo（任务书第 10 节，checker 断言命令行 0 条）。
- **脚本目录**：relay 时把实验脚本复制到头节点 `~/rt1217rs/scripts/`，因为恢复块会把节点检出 checkout 回 `PROD_SHA`
  （届时 WINDOW_SHA 里的实验目录不在检出里）；`boot-arm.sh` 用自身目录定位 `boot-gate.sh`。

## 回滚路径

- 仅本地分支提交，未 push、未改任何生产/节点/镜像。丢弃本次准备：`git branch -D aotsukiqx/routing-overlay-prep` 或回退到
  `52d327cf4`（基线）。窗口若已运行：任务书第 7 节 `restore-arm.sh` 会停 overlay 臂、四节点回 `PROD_SHA`、从 `config/cluster.json`
  启动并核对；第 8 节按 `HOLD_END` 处置 hold。仓库内无持久运行时改动，回滚不涉及镜像/权重。

## 协调者可删/可调的内容

- `scripts/window_summary.py`、`scripts/sample-window.sh`：漂移与样本充分性的窗口判定助手（窗口可只靠 `/metrics` 手算；删掉时
  同步删 brief 里的调用、5.2/5.3 判定与 `H_SUMMARY`/`H_SAMPLE` 固定 hash 并重跑 `brief_check.py`）。
- `scripts/brief_check.py`：离线检查器，非窗口运行时依赖。
- `overlay/model_runner.py` 的 `elif ... enable_return_routed_experts ... logger.warning` 分支：生产为 False，仅为守卫；删除需同步
  更新 overlay sha 与 brief/checker 的固定 hash。
- 本 README 的「未核/偏离/回滚」章节可按协调员汇报需要裁剪；`window-brief.md` 的 `H_*` 固定 hash 若上游脚本改动必须同步重算
  （`brief_check.py` 会拦住旧 hash）。

## 窗口结果（2026-12-17，两次尝试）

**结论一句话。** 60 分钟真实生产流量采到 79,800 行 `[route_stats]`、1,995 个唯一 `step=`、40 层全写、adequacy PASS；
每 expert 17–32 行只有 0.1799% 的 expert 实例（7,504 / 4,171,699），占 16 行 tile 工作量的 0.3591%（pooled；mean 0.2172%）
→ D1 收益上限≈0，与受控筛选窗口 D1+D2 的 c16 配对均值 −0.03% 的无收益结果一致（PR `aotsukiqx/spark-ds41f#26`，
分支 `aotsukiqx/decode-d1-d2-prep` `9a35dd478` 的 `experiments/2026-12-18-decode-d1-d2-prep/README.md:323`）。

**采样期漂移 >2%（必须同时看这一条）。** 5.2 判定 `drift: >2%`：步频中位 257.00→797.00 步/min（+210.12%），
生成吞吐中位 7,971.00→10,895.50 tok/min（+36.69%），`Running` 中位 8.00→4.50（去掉前 5 个预热区间后的 54 个区间；
`receipts/local/5-summary-60.txt:3`）。采样期流量形态与预检 60 秒基线不同；下面分布只代表这 60 分钟的流量形态，
本窗口不做性能 A/B，也不能把漂移归因于采样器开销。

### 两次尝试

- **第 1 次（worker `ctx_b79feabe4003`，WINDOW_SHA `b9b7f1adb`）**：停在 §4 启动门 rc=3。当次 `scripts/boot-arm.sh:22`
  的节点循环为 `ssh -n "$n" "NODE=$n bash -s" <<'NODE'`：`-n` 把 stdin 指向 `/dev/null`，heredoc 到不了远端，节点读数全 0，
  门误报 `Engram not reused on every rank`。按 §0 即停规则存 receipt、§7 恢复生产；§5 采样未跑。修复提交 `e4931a24d3`
  去掉 `-n` 并重钉 `H_BOOT`。第 1 次报告见 `receipts/local/report-attempt1.md:1-3`；第 2 次覆盖了其余同名回执，只有
  `report-attempt1.md`、`t0-attempt1.epoch`（第 1 次 T0=22:07:19Z）和 `1-wait-traffic.txt`（第 1 次 22:10:20–22:16:55Z）
  是第 1 次残留（见 `receipts/README.md`）。
- **第 2 次（worker `ctx_e33b9eb58122`，WINDOW_SHA `e4931a24d3`，PROD_SHA `5fce41e4b`）**：跑完全程：预检 → 停产 →
  启动 overlay 臂（§4 门 rc=6 后协调员裁定继续）→ 60 分钟采样（adequacy PASS，未触发 30 分钟延长）→ 存日志 receipt →
  恢复生产并四节点核对。

### 第 2 次偏离清单

| # | 偏离 | 出处 |
| --- | --- | --- |
| 1 | 1.3 Engram 路径：brief 的 `find ~/nvmodels/spark-ds41f -maxdepth 1` 到不了 `cache/` 下的 `.packed`；实际在 `~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/`（每节点 2 个；rank：spark-eb1a 0 / spark-141e 3 / spark-a89f 1 / spark-2fe7 2）。已在本提交把 brief 1.3 路径改到实际目录。 | `receipts/local/1-precheck.txt` 无 engram 行（旧命令落空）；路径与 rank 见 `receipts/local/4-boot.txt:43-44,52-53,61-62,70-71`、`receipts/head/restore-engram.txt:1-8` |
| 2 | 1.3b 祖先门 exit 5：生产 HEAD `5fce41e4b` 是 `79bcacbfc` 的祖先而非后代，brief 的 `merge-base --is-ancestor 79bcacbfc $SHA` 退出 5；协调员预裁定 `PROD_SHA=5fce41e4b`。 | `receipts/local/1-prod-sha.txt:5`；`receipts/head/prod-sha.txt:1` |
| 3 | 1.3 预检无 hold（`NO HOLD`）；按派工在 2.2 新建 hold（holder via worker `ctx_e33b9eb58122`）。 | `receipts/local/1-precheck.txt:2`；`receipts/local/2-hold.txt:2-10` |
| 4 | 2.3 在途门 120 s 未排空：12 次 poll `in_flight` 5–8（末次 6），脚本按设计 `ABORT` 不停产；协调员裁定停产，`cluster stop rc=0`；协调员记录约 6 条在途请求丢失。 | `receipts/local/2-stop.txt:2-14,15-26` |
| 5 | §4 启动门 rc=6：`boot-arm.sh` 打印 env 计数 `route=1 route_every=1 route_full=1`，`boot-gate.sh` 却要求字面 `route_every=25 route_full=0`，`env_ok=0`；协调员亲核四节点 env/日志/`route_stats` 正常后裁定继续采样。已在本提交把两处修成计数形式。 | `receipts/local/4-boot.txt:35,40,49,58,67,74-77` |
| 6 | §5.1 第一次 nohup-ssh 启动被工具 deadline 杀掉；kill 远端 pid 后改为 head-detached 重跑。 | 第 2 次 worker（`ctx_e33b9eb58122`）的 Orca item 112 报告；回执里只有重跑后的 `receipts/local/5-sample-60.txt` |
| 7 | 漂移 >2%：`drift: >2% step_pct=210.12 gen_pct=36.69`（见上）；不是即停条件，照常恢复并单列。 | `receipts/local/5-summary-60.txt:3` |
| 8 | 5.3 条件延长跳过：5.2 `summary rc=0` 且 adequacy PASS，不需要加 30 分钟。 | `receipts/local/5-summary-60.txt:4-5` |
| 9 | 8.1 跳过：`dsv41-watchdog.service` 预检即 `inactive`，2.1 未停，无需恢复。 | `receipts/local/1-precheck.txt:49` |

### 采样结果（第 2 次）

- **采样窗口**：`sample-window.sh 60` 从 `2026-12-17T22:33:55Z` 到分钟 60 的 `23:34:03Z`，共 60 行分钟记录，
  `steps_delta=48728 gen_delta=661427 route_total=76880`，`sample rc=0`（`receipts/local/5-sample-60.txt:1,2-61,62-63`）。
- **5.2 判定**（23:34:54Z，`route-progress.txt` 快照 79,640 行）：
  `drift: >2% ...` 与
  `adequacy: PASS layer_samples_min=1991 steps=1991 layers=40 bucket_1_16=44280 bucket_17_32=25320 bucket_33_96=10040 bucket_over_96=0`，
  `summary rc=0`（`receipts/local/5-summary-60.txt:1-5`）。
- **6 收尾**（23:34:57Z）：`container.log` 与过滤后的 `route-window.txt`：`route_lines=79800`，sha256 `58d9d15f…` /
  `4848590b…`（`receipts/local/6-receipt.txt:2-4`）；首行 `step=25` 22:33:10Z、末行 `step=49875` 23:34:57Z
  （`receipts/local/6-receipt.txt:5-7`）。`route-progress.txt` 是 `route-window.txt` 的前缀（18,741,604 B vs 18,778,824 B，
  本地 `cmp` 证实；不提交）；5.2 的 79,640 行快照比最终少 160 行 = 4 个采样步（3 秒内又写出 4 步）。
- **解析**（`parse_route_stats.py` 跑在 `route-window.txt` 上 → `receipts/head/route-summary.json`）：`step_count=1995`、
  `overall.samples=79800`、`overall.steps=1995`，`by_layer` 40 层每层 `samples=1995`（`receipts/head/route-summary.json:3781-3782,3790`；
  逐层 `samples` 全部 1995，40 个层键齐全）。

### 分布数字

**overall**（`receipts/head/route-summary.json`）：

| 量 | p50 | mean | p90 | max | 出处 |
| --- | --- | --- | --- | --- | --- |
| rows | 15 | 18.413 | 35 | 90 | `route-summary.json:3775-3779` |
| live_rows | 13 | 16.116 | 31 | 90 | `route-summary.json:3757-3761` |
| routes | 78 | 96.695 | 186 | 540 | `route-summary.json:3769-3773` |
| distinct | 48 | 52.277 | 88 | 224 | `route-summary.json:3713-3717` |
| max_per_expert | 6 | 7.53 | 14 | 68 | `route-summary.json:3763-3767` |
| tiles16 | 48 | 52.379 | 89 | 224 | `route-summary.json:3783-3787` |
| band_experts_17_32 | 0 | 0.094 | 0 | 8 | `route-summary.json:3705-3709` |

`band_tile_share_mean=0.002172`、`band_tile_share_pooled=0.003591`（0.3591%）（`route-summary.json:3711-3712`）。

**pooled expert 行数直方图**（`overall.expert_hist_pooled`，总计 4,171,699 个 expert 实例 = 各桶 experts 之和）：

| 桶 | expert 实例 | share | 百分比 | 出处 |
| --- | --- | --- | --- | --- |
| h1（1 行） | 2,581,750 | 0.618873 | 61.8873% | `route-summary.json:3720-3722` |
| h2（2 行） | 846,798 | 0.202986 | 20.2986% | `route-summary.json:3732-3734` |
| h3_4（3–4 行） | 504,688 | 0.120979 | 12.0979% | `route-summary.json:3740-3742` |
| h5_8（5–8 行） | 185,228 | 0.044401 | 4.4401% | `route-summary.json:3744-3746` |
| h9_16（9–16 行） | 45,419 | 0.010887 | 1.0887% | `route-summary.json:3752-3754` |
| h17_32（17–32 行） | 7,504 | 0.001799 | 0.1799% | `route-summary.json:3728-3730` |
| h33_64（33–64 行） | 311 | 7.5e-05 | 0.0075% | `route-summary.json:3736-3738` |
| h65_128（65–128 行） | 1 | 0.0（6 位舍入；1/4,171,699=0.000024%） | 0.000024% | `route-summary.json:3748-3750` |
| h129p（≥129 行） | 0 | 0.0 | 0% | `route-summary.json:3724-3726` |

**按 rows 桶**（`by_rows_bucket`；`>96` 桶为空：采样器跳过 `rows>96`，`5-summary-60.txt:4` 记 `bucket_over_96=0`，JSON 无该键）：

| rows 桶 | samples | steps | rows p50 | distinct p50 | tiles16 mean | band_experts_17_32 mean/max | band_tile_share_pooled | h17_32 share | 出处 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1-16 | 44,440 | 1,111 | 9 | 34 | 34.458 | 0 / 0 | 0.0 | 0.0 | `route-summary.json:3522-3523,3519,3457,3526,3447-3449,3453,3470-3471` |
| 17-32 | 25,320 | 633 | 22 | 66 | 66.659 | 0.075 / 5 | 0.002247 | 0.001125（1,896） | `route-summary.json:3608-3609,3605,3543,3612,3533-3534,3539,3556-3557` |
| 33-96 | 10,040 | 251 | 40 | 92 | 95.692 | 0.559 / 8 | 0.011674 | 0.005875（5,608） | `route-summary.json:3694-3695,3691,3629,3698,3619-3620,3625,3642-3643` |

层间（`by_layer`，40 层各 1,995 样本）：`band_tile_share_pooled` 0.000244（layer 19）到 0.015216（layer 20）；
`distinct` p50 40（layer 24）到 61（layer 0）——由 `route-summary.json` `by_layer` 复核。

### 解读

- **D1 收益上限≈0。** 17–32 行 band 的 expert 实例占比 0.1799%（7,504 / 4,171,699），占 16 行 tile 工作量的 pooled
  比例 `f_band=0.3591%`（mean 0.2172%）；按 `experiments/2026-12-17-routing-sample/README.md:254,259-263` 的公式
  `Δstep/step ≤ S_down × f_band × (2−α)/2`，用 12-01 c16 distinct profile 推出的 `S_down ≤ 36.0%`（[推断]）和理想 α=1
  估算整步上限 ≈ 0.36 × 0.3591% × 0.5 ≈ 0.065%（最高 rows 桶 33–96 的 `f_band=1.1674%` → ≈0.21%），都远低于该节
  1% 步时间的立项门槛。与受控筛选窗口 D1+D2 的 c16 配对均值 −0.03% 一致（PR #26 / `decode-d1-d2-prep`）。
- **distinct experts p50 48/384 的含义（只写可核的）。** 典型采样步-层（p50 `live_rows=13`、`routes=78`、`rows=15`）
  命中 48 个不同 expert（均值 52.277，p90 88，最大 224）；每 expert 路由数中位 6（p90 14，最大 68），
  行数直方图里 99.8126% 的 expert 实例 ≤16 行（h1–h9_16）→ 绝大多数 active expert 只占 1 个 16 行 tile
  （`tiles16` p50 48、mean 52.379，与 distinct mean 52.277 接近）。随 rows 增大，distinct 与 band 都升高
  （1-16 桶 distinct p50 34、band share 0；17-32 桶 66、0.22%；33-96 桶 92、1.17%），但最高桶的 band tile share
  仍只有 1.17%。
- **恢复**（`receipts/local/7-restore.txt`、`receipts/local/8-hold.txt`）：四节点回到 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`
  `dirty=0`、从 `config/cluster.json` 启动、镜像 `spark-ds41f:copy31-image-1`（id `sha256:b159c80f…`）、health 200、root
  `/hub/DeepSeek-V4.1-Flash-1214`、`doctor --live rc=0`（`7-restore.txt:14-17,54-119`）；Engram `reused=True` 8 行、
  `written_bytes=0` 8 行、`reused=False` 0 行（`7-restore.txt:106-108`）；`problems=0`、`restore verify ok`、
  `restore rc=0`（`7-restore.txt:121-123`）；hold 已撤（`8-hold.txt:1-3`）。

### 限制（这些数字不能回答什么）

- **drift >2%**：采样期步频/生成吞吐与预检 60 秒基线相差 +210.12% / +36.69%，`Running` 中位 8.0→4.5；这是流量形态
  变化，不是采样器开销的干净测量，不能当性能 A/B，也不能把分布外推到基线流量或其它并发形态。
- **只有一段 60 分钟**（22:33:55–23:34:03Z；采样器每 25 个合格 decode 步采一次、只采 TP rank 0、40 层 target、
  `num_toks<=96` 的 decode 步；prefill/大 mixed 步跳过；`FULL=0` 无每 expert 完整 counts 数组）。
- **真实流量不可控**：没有按请求/并发受控的重复；`Running` 只有分钟级记录，样本分层只有 `rows` 桶；
  高并发与稀有尾部可能采样不足（33-96 桶仅 251 步）。
- **专家分布只属于那 60 分钟**：不回答其它权重/镜像/上下文/工作负载下的分布；by_layer 的层间差异也只是这 1,995 步。
- **对 S1/S2 参考意义有限**：本采样只回答 40 层 target decode 的 top-k 路由计数；不含 drafter 3 层、prefill/mixed 大步、
  gate_up/down 时间拆分、调度/KV/缓存行为，也不是 kernel 计时。

### 套件修复（本提交）

- `scripts/boot-gate.sh`：环境期望由字面值 `route_every=25 route_full=0` 改为 `boot-arm.sh` 实际打印的计数
  `route_every=1 route_full=1`（`dev`/`switch`/`tier8192`/`route`/`route_every`/`route_full`/`route_other` 全是
  `grep -c` 匹配期望 env 行的计数）；`window-brief.md` 第 4 节同步说明，重算 `H_BOOT`/`H_GATE` 并重钉（`H_BOOT` 未变，
  `H_GATE` = `87a0b495dc3b24ef9786b291a72d0e53dff1cbe1ba2420071565dc13d1c0fe83`）；`brief_check.py` 的模拟输出、mutation
  与 boot-arm/boot-gate 一致性检查同步。
- `window-brief.md` 1.3：Engram 预检路径改为 `~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/`，期望表写明每节点
  2 个 `.packed` 与 rank 对应（spark-eb1a 0 / spark-141e 3 / spark-a89f 1 / spark-2fe7 2）。
- 改完在干净临时 worktree（`git worktree add --detach`，拷入 gitignored `config/nodes-switched.local.json`）跑
  `python3 experiments/2026-12-17-routing-overlay-prep/scripts/brief_check.py`：**`all checks passed`**（0 failures）。
- 回执：`receipts/local/` 与 `receipts/head/`，布局、压缩、覆盖与缺失说明见 `receipts/README.md`。
