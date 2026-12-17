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
| `scripts/brief_check.py` | 本窗口任务书与套件的离线检查器（静态、overlay 静态/语法/env 未设执行、arm render/doctor、boot-gate 19 个模拟、restore 10 个模拟、sample/window_summary 模拟、三处 mutation）。 |
| `window-brief.md` | 窗口任务书（13 节，23 个 sh 块；约 84 分钟，条件延长 30 分钟后 114 分钟，硬线默认 150 分钟；无 sudo、无镜像构建、无 promotion）。 |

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
- **`scripts/brief_check.py`**（PATH 最前放拒绝 ssh/scp/sftp/rsync 的桩；带节点表运行；用时 ~21 秒）：
  **76 PASS，0 FAIL，末行 `all checks passed`**。覆盖：
  - 23 个 sh 块 + 每个 heredoc body 的 `bash -n`；PY heredoc 编译；naked stdin reader 0；sudo 命令行 0；唯一 `--apply` 是生产
    `cluster stop --apply --parallel`；timetable 8 行从 T+0 链到 T+84、合计 84、硬线 150、条件 114；七处固定 sha256 与文件一致；
  - overlay `py_compile`、`capture` 唯一调用 `copy_`、无 host sync/readback、日志字段==`parse_route_stats.INT_KEYS`、
    `parse_route_stats.py --self-test PASS`、`rank_enabled()` 在 env 未设时返回 False 且不调用 TP rank 查询、env=0/1/rank/all/bad 与
    `_env_int` 默认/非法/clamp、两处接线文本/AST 断言；
  - arm JSON 断言（extends/mounts/env 精确三条/无 dev/serve 选项/镜像不变）、render Counter 差异、doctor；
  - boot-arm+boot-gate 模拟：good 打印 `overlay gate ok` rc=0；last reused=False/wrote bytes →3，wrong model →4，wrong image/two
    ids/wrong profile →5，env dev=1/route_other=1/route missing →6，not running/health 503 →7，wrong threshold →8，mount missing/
    container sha/host sha →9，sampler head missing/worker extra →10，start rc=7 →7；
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
