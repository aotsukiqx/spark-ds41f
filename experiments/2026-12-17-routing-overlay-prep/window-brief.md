# 窗口任务书：生产路由采样 overlay 窗口（spark-eb1a；真实流量 60–90 分钟；不改镜像/权重；不 promotion）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-17-routing-overlay-prep/`。模型行：
`--agent omp --model local1api/deepseek-chat --effort high`。结构照 `experiments/2026-12-17-prefill-p1a-p2-prep/window-brief.md`
（下称 prefill 任务书）与仓库 `AGENTS.md`「Shared cluster windows」：hold、只读预检、取提交打 bundle 都在停产之前。

**跑什么**：生产现在是 `spark-ds41f:copy31-image-1`（vLLM 0001..0876，748 补丁；1214 权重；`config/cluster.json` 的
`tp4-switched-eb1a`，七个 copy31 开关全开，`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`，阈值 16,288）。本窗口只把
`vllm/v1/worker/gpu/model_runner.py` 的一个 overlay（`RouteStatsSampler`，见
`experiments/2026-12-17-routing-sample/README.md` §3）只读挂进生产容器，**不改镜像、不改权重、不建镜像、不跑套件、
不做 promotion、不 push**，用真实生产流量采样 60 分钟（不足时按第 5 节规则最多延长 30 分钟），然后恢复生产：

| 臂 | 配置文件 | 镜像 | 与生产只差什么 |
| --- | --- | --- | --- |
| overlay 采样臂 | `experiments/2026-12-17-routing-overlay-prep/tp4-switched-route-stats.json` | `spark-ds41f:copy31-image-1` | 只读挂载 `overlay/model_runner.py` 到 `/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py` + 三条环境变量 `SPARK_DS41F_ROUTE_STATS=1`、`SPARK_DS41F_ROUTE_STATS_EVERY=25`、`SPARK_DS41F_ROUTE_STATS_FULL=0` |
| 生产恢复臂 | `config/cluster.json` | `spark-ds41f:copy31-image-1` | 与此刻生产相同：无 overlay 挂载、无 `SPARK_DS41F_ROUTE_STATS*` 环境变量 |

**没有单独对照臂**：本窗口不做性能 A/B。漂移按第 5 节的预检 60 秒生产基线与采样期间每分钟 `/metrics` 对比判定。

**采样器参数与预算**：overlay 内 `RouteStatsSampler` 由 env 门控，未设 env 时零行为变化。本窗口 env 为
`SPARK_DS41F_ROUTE_STATS=1`、`SPARK_DS41F_ROUTE_STATS_EVERY=25`、`SPARK_DS41F_ROUTE_STATS_FULL=0`；其余默认：
`LAYERS=all`（target 40 层，0–39）、`RANK=0`（只 TP rank 0 绑定并打日志）、`MAX_ROWS=96`（只采 `num_toks <= 96`
的 decode 步；prefill/混合大步跳过；padding/dead 行按 `topk_ids >= 0` 排除）。`capture` 在 CUDA graph 内只做
device copy；host 统计和 `[route_stats]` 日志在 forward 之后的 `after_step` 里，异步 pinned D2H 每 25 个 decode 步一次。
按 12-17 生产实测约 14.8 步/s、6.2 请求/min：`EVERY=25` 约 2,100 采样步/h，40 层/步 → 约 85k 行/h，摘要日志约
17 MB/h；60 分钟约 1,250–2,100 采样步（50k–85k 行），90 分钟最多约 3,100 采样步。

**最低样本量（不够就写「未采够」，不假装）**：解析后必须 40 层每层 ≥500 样本（即 ≥500 个采样 decode 步，40 层
全写时 ≥20,000 行 `[route_stats]`），且 `rows` 桶 `1-16` / `17-32` / `33-96` 各 ≥100 样本（`>96` 不要求，采样器跳过）。
样本步数按 `[route_stats]` 行数/40 与唯一 `step=` 数判定，`iteration_tokens_total_count` 增量判生产是否在走步。生产若空载
（步数增量为 0 或很小），照常等到采样窗口结束；不足最低样本量时在汇报里明确写「未采够」及实际样本数、层数、桶数，
不编造、不把不足当通过。若采样开始 10 分钟后 `iteration_tokens_total_count` 增量 > 0 而 `[route_stats]` 行数仍为 0：
采样器没生效，按第 0 节即停并恢复。

**漂移判据（中间带写死）**：预检 1.5 记录生产 60 秒基线的每分钟步数与每分钟生成 token 数（`vllm:iteration_tokens_total_count`
与 `vllm:generation_tokens_total`）；采样期间每分钟记录同两指标与 `Running`/`Waiting`。采样窗口（去掉前 5 分钟预热，
`scripts/window_summary.py` 实现）中位步频与中位生成吞吐对基线：

| 指标 | 过（<1%） | 观察（1–2%） | 异常（>2%） |
| --- | --- | --- | --- |
| 每分钟步数、每分钟生成 token 数 | 两者绝对偏差都 < 1.00 % | 两者都 ≤ 2.00 % 且至少一个 ≥ 1.00 % | 任一 > 2.00 % |

`PASS`：记「<1% 漂移通过」；`WATCH`：记「漂移 1–2% 未确认」，在汇报单列（不中断采样）；`>2%`：记异常并在汇报
首段单列（真实流量分布会变化，必须同时报告 `Running` 中位数差异；不重采，恢复照常）。窗口不因漂移自动更换参数。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/routing-overlay-prep` 已推到 fork，`WINDOW_SHA` 是它的完整
40 位；执行前由协调员确认 hold 在（沿用分支，见 2.2）；业主给定 `WINDOW_HARD_MIN`（默认 150）与 `HOLD_END`。本窗口
**按设计没有 sudo**（第 10 节）；释放后无 promotion、无 release 测试门。**不碰 `aotsukiqx/prefill-p1a-p2-prep` 那棵
worktree**（另一窗口正在用）。若同一时刻 P1a+P2 筛选窗口还占着集群：不派工、不动 hold、不开始本窗口。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（hostname
`spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname `spark-141e`，rank 3）。本机片段一律
`ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`。
每个节点的检出在 `~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处，同名不同机：本机 `~/rt1217rs/`（新目录）：每个 `ssh … | tee ~/rt1217rs/N-名字.txt` 的输出，`tee` 在本机执行。
头节点的 `~/rt1217rs/`：基线、每分钟指标、route 日志、启动回执、恢复回执、`scripts/`（中继时从 WINDOW_SHA 的检出复制，
后续检出回 `PROD_SHA` 时脚本仍可用），都在检出之外。每一步记下起止时间（片段自带 `date -u`）。T+0 是你开始第 1 步的
时刻；`T0` 是第 1 步记下的 epoch 秒，之后用 `echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc 送不过去），
远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条
`python3 …`、每条 `bash …/scripts/…`、每条远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否
结束只看它的 `rc=` 行，不看 `pgrep`**。

## 0. 硬规则

- 不改补丁、不改仓库里的任何文件、不 `git commit`（节点上没有 git 身份）、不向 `origin` 或 `fork` push、不 `cluster sync`、
  不 `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`、不直接 `docker build`、不建镜像、不改权重、不改
  serve 参数（除 arm 里的 3 条 `SPARK_DS41F_ROUTE_STATS*` 环境变量外不加任何 env）。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- 预检任何一项与预期不符：停，问协调员，不自行修复（生产还没停，不跑恢复块）。
- **即停并恢复**（任一条成立：先第 6 节存已采到的 receipt，再第 7 节恢复生产，然后汇报）：
  1. 第 4 节 `boot-arm.sh` 退出非 0（启动 rc 非 0 或启动门退出 3–10），或启动日志出现 `KernelNotPreparedError`、
     `RouteStatsSampler` traceback、`model_runner.py` traceback；
  2. 启动后 `/health` 或 `/v1/models` 不是 200，或 `models root` 不是 `/hub/DeepSeek-V4.1-Flash-1214`；
  3. 采样开始 10 分钟后 `iteration_tokens_total_count` 增量 > 0 而 `[route_stats]` 行数仍为 0（采样器未生效）；
  4. 任何一步超过第 11 节表里的超时线；`scripts/window_summary.py` 退出 2（输入文件读不出）——这些情况先走第 6 节存
     已采到的 receipt，再走第 7 节恢复生产；
  5. 硬线：到 T+`WINDOW_HARD_MIN`（默认 150 分钟）仍未开始第 7 节，就跳到第 6→7 节；延长判定只在第 5.1 步结束时做一次
     （见第 5 节），此后不再延长。
- **停在那一步等裁定**（不发新请求，不恢复；用 `escalation` 报协调员）：没有（本窗口没有 STOP 判据）；`WATCH`/`>2%`
  漂移或样本不足都不是即停条件，按正常恢复并在汇报里单列。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/routing-overlay-prep 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-150}"
HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后先停心跳再撤除 hold）}"
mkdir -p ~/rt1217rs
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee ~/rt1217rs/0-dispatch.txt
```

`PROD_SHA` 在 1.3b 之后设：`PROD_SHA=$(…)`，值是 1.3b 那行 `prod_sha=` 后面的 40 位。

## 1. 准备与只读预检（T+0 到 T+6，预计 6 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1217rs/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1217rs/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/1-precheck.txt
mkdir -p ~/rt1217rs
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^SPARK_DS41F_ROUTE_STATS" | sed "s/^/route_env_lines=/"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls -l --time-style=+%FT%TZ ~/nvmodels/DeepSeek-V4.1-Flash-1214/config.json 2>/dev/null || echo "1214 config ABSENT"; find ~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1 -maxdepth 1 -name "engram-layer*-tp4-rank*.packed" | sort | sed "s|.*/||"' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n"
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"'
curl -sf --max-time 10 localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]" || echo "metrics unreadable"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py|[t]oken_determinism_text|[r]elease_test_runner" || echo "$(hostname) no probe process"' </dev/null; done
df -h ~ | tail -1
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 在（沿用分支，由协调员确认）；不在：问协调员后再按 2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`，且等于 `79bcacbfc6c59f7f27774a30dab8d9dacf708f76` 或它的后代（1.3b 判） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:copy31-image-1` |
| 镜像 tag 与 ID | `spark-ds41f:copy31-image-1`，`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`；`running true` |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw`（没有 `model_runner.py` overlay 绑定） |
| `route_env_lines` | 0（生产未带任何 `SPARK_DS41F_ROUTE_STATS*`） |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| Engram 目录 | `~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/` 下每节点恰好两个 `.packed` 文件（每个约 26 GB）：`engram-layer1-tp4-rank<R>.packed`、`engram-layer14-tp4-rank<R>.packed`，R 是该节点的 rank（spark-eb1a 0、spark-141e 3、spark-a89f 1、spark-2fe7 2）。少一个：停下问协调员 |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1217rs/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1217rs/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1217rs/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 "$SHA" </dev/null || { echo "ABORT: production HEAD $SHA does not descend from 79bcacbfc"; exit 5; }
echo "$SHA" > ~/rt1217rs/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，最后一行 `prod_sha=<40 位>`。退出 3/4/5：停，问协调员。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

`pack_window_commit` 从 fork 取分支、核对 tip 与 WINDOW_SHA、确认从 `79bcacbfc6c59f7f27774a30dab8d9dacf708f76` 可达，打包成
`/tmp/routing-overlay.bundle`，并对 WINDOW_SHA 上的关键文件逐个核对 sha256（空输入 sha256 的守卫先拦）。

```sh
E=experiments/2026-12-17-routing-overlay-prep
pack_window_commit() {
  git fetch fork +aotsukiqx/routing-overlay-prep:refs/routing-overlay/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/routing-overlay/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/routing-overlay/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 refs/routing-overlay/head || { git update-ref -d refs/routing-overlay/head; echo "the relay tip does not descend from 79bcacbfc"; return 1; }
  echo "commits over 79bcacbfc: $(git rev-list --count 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..refs/routing-overlay/head)"
  git bundle create /tmp/routing-overlay.bundle 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..refs/routing-overlay/head || { git update-ref -d refs/routing-overlay/head; return 1; }
  git update-ref -d refs/routing-overlay/head
  bundle_head=$(git bundle list-heads /tmp/routing-overlay.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_ARM=$(git show "$WINDOW_SHA:$E/tp4-switched-route-stats.json" | shasum -a 256 | cut -c1-64)
  H_OVERLAY=$(git show "$WINDOW_SHA:$E/overlay/model_runner.py" | shasum -a 256 | cut -c1-64)
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_RESTORE=$(git show "$WINDOW_SHA:$E/scripts/restore-arm.sh" | shasum -a 256 | cut -c1-64)
  H_SAMPLE=$(git show "$WINDOW_SHA:$E/scripts/sample-window.sh" | shasum -a 256 | cut -c1-64)
  H_SUMMARY=$(git show "$WINDOW_SHA:$E/scripts/window_summary.py" | shasum -a 256 | cut -c1-64)
  case "$H_ARM $H_OVERLAY $H_BOOT $H_GATE $H_RESTORE $H_SAMPLE $H_SUMMARY" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a script or arm is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_ARM" = dc5ade1ff6584aaf36d07eca22b5b4fdcbe07afd7c5ae280e32b788cfc15298f ] || { echo "arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_ARM)"; return 1; }
  [ "$H_OVERLAY" = 087bc17892b6c11af4e59ad78492512ce93d3b36cdf4defe1cb2434029176494 ] || { echo "overlay at WINDOW_SHA is not the overlay this brief checked (sha256 $H_OVERLAY)"; return 1; }
  [ "$H_BOOT" = ff1d0603f0ba77ce212f30fc027d20fd4266ebebfc495afb2999ba40fd8d16b3 ] || { echo "boot-arm.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_BOOT)"; return 1; }
  [ "$H_GATE" = 87a0b495dc3b24ef9786b291a72d0e53dff1cbe1ba2420071565dc13d1c0fe83 ] || { echo "boot-gate.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_GATE)"; return 1; }
  [ "$H_RESTORE" = 974a0ad0a616867cfa47545988ef2666c296ea5c417426a09ddbcf1440c1f7f0 ] || { echo "restore-arm.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_RESTORE)"; return 1; }
  [ "$H_SAMPLE" = 042d02a705858529e27c4974659a307a1c28223919218567ea469c3f7c194d30 ] || { echo "sample-window.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_SAMPLE)"; return 1; }
  [ "$H_SUMMARY" = 9a2523159905ba8ce872b9b3293bf1c3b58698814fab8de0c1997fc5771fafd2 ] || { echo "window_summary.py at WINDOW_SHA is not the script this brief checked (sha256 $H_SUMMARY)"; return 1; }
  { echo "bundle_head=$bundle_head"; echo "H_ARM=$H_ARM"; echo "H_OVERLAY=$H_OVERLAY"; echo "H_BOOT=$H_BOOT"; echo "H_GATE=$H_GATE"; echo "H_RESTORE=$H_RESTORE"; echo "H_SAMPLE=$H_SAMPLE"; echo "H_SUMMARY=$H_SUMMARY"; } | tee ~/rt1217rs/1-relay-local.txt
}
pack_window_commit
```

期望：`commits over 79bcacbfc:` 大于等于 1，`bundle_head=$WINDOW_SHA`，七行 `H_*=…` 与脚本里写死的值相同（`tee` 写入
`1-relay-local.txt`）。返回 1：停，问协调员，不往下走。

### 1.5 头节点：生产 60 秒步频/吞吐基线（停产之前做）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/1-baseline.txt
mkdir -p ~/rt1217rs
date -u +%FT%TZ
read_metrics() {
  curl -sf --max-time 10 http://localhost:8000/metrics </dev/null | awk '
    /^vllm:iteration_tokens_total_count([{ ]|$)/ {s=$NF}
    /^vllm:generation_tokens_total([{ ]|$)/ {g=$NF}
    /^vllm:num_requests_running([{ ]|$)/ {r=$NF}
    /^vllm:num_requests_waiting([{ ]|$)/ {w=$NF}
    END {
      if (s=="" || g=="") { print "unknown unknown na na"; exit }
      printf "%d %d %s %s\n", int(s+0), int(g+0), (r==""?"na":int(r+0)), (w==""?"na":int(w+0))
    }'
}
read -r s0 g0 r0 w0 <<<"$(read_metrics)"
t0=$(date -u +%Y-%m-%dT%H:%M:%SZ)
[ "$s0" != "unknown" ] || { echo "ABORT: metrics unreadable before stop"; exit 2; }
sleep 60
read -r s1 g1 r1 w1 <<<"$(read_metrics)"
t1=$(date -u +%Y-%m-%dT%H:%M:%SZ)
[ "$s1" != "unknown" ] || { echo "ABORT: metrics unreadable at second baseline read"; exit 2; }
printf 't_start\tt_end\tsteps_start\tsteps_end\tsteps_delta\tgen_start\tgen_end\tgen_delta\trunning_start\trunning_end\twaiting_start\twaiting_end\n' > ~/rt1217rs/baseline.tsv
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$t0" "$t1" "$s0" "$s1" "$((s1 - s0))" "$g0" "$g1" "$((g1 - g0))" "$r0" "$r1" "$w0" "$w1" >> ~/rt1217rs/baseline.tsv
cat ~/rt1217rs/baseline.tsv
date -u +%FT%TZ
EOF
```

期望：`baseline.tsv` 两行（表头 + 一行数值），`steps_delta` 与 `gen_delta` 为正的整数，`running_*` / `waiting_*` 是
数字或 `na`；`ABORT` 退出 2：停，问协调员（生产仍在跑，未停产）。

## 2. hold 与停产（T+6 到 T+7，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1217rs/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/2-hold.txt
set -e
mkdir -p ~/rt1217rs
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the routing-sample overlay window (arm experiments/2026-12-17-routing-overlay-prep/tp4-switched-route-stats.json, model_runner.py overlay, 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-17-routing-overlay-prep/window-brief.md; owner opened the window"
hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
path.write_text(json.dumps(hold, indent=2) + "\n")
PY
  cat ~/spark-hold.json
  exit 0
fi
cat > ~/spark-hold.json <<JSON
{
  "holder": "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>",
  "since": "$(date -u +%FT%TZ)",
  "expected_end": null,
  "heartbeat": "$(date -u +%FT%TZ)",
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the routing-sample overlay window (arm experiments/2026-12-17-routing-overlay-prep/tp4-switched-route-stats.json, model_runner.py overlay, 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-17-routing-overlay-prep/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1217rs/hold.py <<'PY'
import datetime, json, pathlib, time
path = pathlib.Path.home() / "spark-hold.json"
while path.exists():
    hold = json.loads(path.read_text())
    if not hold.get("holder", "").startswith("大都督"):
        break
    hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.write_text(json.dumps(hold, indent=2) + "\n")
    time.sleep(60)
PY
: > ~/rt1217rs/hb.log
nohup python3 ~/rt1217rs/hold.py >> ~/rt1217rs/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都按
`unknown` 处理，最多等 2 分钟（12 次），仍不是 0 就以非零退出，**不停产**，立即回报。只有排空到 0 才执行 `cluster stop`。
生产在预检之后、这一步之前已经停了：不跑在途门，也不跑 `cluster stop`，打印 `production already stopped before 2.3`，用
`task-update` 报告，继续第 3 步。`cluster stop` 可重入。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/2-stop.txt
set -e
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
RUNNING=$(docker inspect spark-ds41f --format '{{.State.Running}}' 2>/dev/null || echo false)
if [ "$RUNNING" != "true" ]; then
  echo "production already stopped before 2.3: no drain, no cluster stop"
  exit 0
fi
INFLIGHT=unknown
for i in $(seq 1 12); do
  METRICS=$(curl -sf --max-time 10 localhost:8000/metrics) || { echo "poll $i: metrics unreachable (curl rc=$?)"; METRICS=""; }
  INFLIGHT=$(printf '%s\n' "$METRICS" | awk '/^vllm:num_requests_(running|waiting)[{ ]/ {n++; s+=$NF} END {print (n >= 2) ? int(s+0) : "unknown"}')
  echo "poll $i: in_flight=$INFLIGHT"
  if [ "$INFLIGHT" = "0" ]; then break; fi
  sleep 10
done
if [ "$INFLIGHT" != "0" ]; then
  echo "ABORT: in_flight=$INFLIGHT after 120s; do not stop production"
  exit 2
fi
./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done
EOF
```

期望：`poll 1: in_flight=0`，`stop rc=0`；`cluster stop` 的第一行是
`live: running: 4 nodes, TP4, context 716,800, KV … image spark-ds41f:copy31-image-1, started from config/cluster.json`；四节点
`containers=0 apps=0`。在途门以非零退出（`in_flight` 不是 0，或是 `unknown`）：**不停产**，用 `escalation` 问大都督；
等待的时间不计入下面各步的超时线。

## 3. 中继窗口提交到四个节点（T+7 到 T+8，预计 1 分钟）

四个节点都要检出 `WINDOW_SHA`：臂文件、overlay 与脚本都在它里面。走 git bundle，不走 `git pull`、不走 `cluster sync`。
bundle 已在 1.4 做好（`/tmp/routing-overlay.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/routing-overlay.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/routing-overlay.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/routing-overlay.bundle sparkeb1a:/tmp/routing-overlay.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出并复制脚本到 `~/rt1217rs/scripts`

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_ARM=$H_ARM H_OVERLAY=$H_OVERLAY H_BOOT=$H_BOOT H_GATE=$H_GATE H_RESTORE=$H_RESTORE H_SAMPLE=$H_SAMPLE H_SUMMARY=$H_SUMMARY bash -s" <<'EOF' | tee ~/rt1217rs/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/routing-overlay.bundle $n:/tmp/routing-overlay.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n "$n" "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/routing-overlay.bundle >/dev/null </dev/null; git fetch -q /tmp/routing-overlay.bundle '+refs/routing-overlay/head:refs/heads/site/routing-overlay' </dev/null; git checkout -q --detach $WINDOW_SHA </dev/null; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') arm \$(sha256sum experiments/2026-12-17-routing-overlay-prep/tp4-switched-route-stats.json | cut -c1-64) overlay \$(sha256sum experiments/2026-12-17-routing-overlay-prep/overlay/model_runner.py | cut -c1-64) boot \$(sha256sum experiments/2026-12-17-routing-overlay-prep/scripts/boot-arm.sh | cut -c1-64) gate \$(sha256sum experiments/2026-12-17-routing-overlay-prep/scripts/boot-gate.sh | cut -c1-64) restore \$(sha256sum experiments/2026-12-17-routing-overlay-prep/scripts/restore-arm.sh | cut -c1-64) sample \$(sha256sum experiments/2026-12-17-routing-overlay-prep/scripts/sample-window.sh | cut -c1-64) summary \$(sha256sum experiments/2026-12-17-routing-overlay-prep/scripts/window_summary.py | cut -c1-64)\"" </dev/null
done
mkdir -p ~/rt1217rs/scripts
cp ~/nvmodels/spark-ds41f/experiments/2026-12-17-routing-overlay-prep/scripts/*.sh ~/nvmodels/spark-ds41f/experiments/2026-12-17-routing-overlay-prep/scripts/window_summary.py ~/rt1217rs/scripts/
[ "$(sha256sum ~/rt1217rs/scripts/boot-arm.sh | cut -c1-64)" = "$H_BOOT" ] || { echo "ABORT: copied boot-arm.sh sha differs"; exit 4; }
[ "$(sha256sum ~/rt1217rs/scripts/window_summary.py | cut -c1-64)" = "$H_SUMMARY" ] || { echo "ABORT: copied window_summary.py sha differs"; exit 4; }
echo "scripts copied to ~/rt1217rs/scripts"
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 arm <H_ARM> overlay <H_OVERLAY> boot <H_BOOT> gate <H_GATE> restore <H_RESTORE> sample <H_SAMPLE> summary <H_SUMMARY>`，
四行相同；最后 `scripts copied to ~/rt1217rs/scripts`。对不上：停，问协调员（生产已停，hold 保持；除非协调员让你恢复，不要自己动）。

## 4. overlay 臂启动与启动门（T+8 到 T+11，预计 3 分钟）

`boot-arm.sh` 从 overlay 臂执行 `cluster start --replace --apply`，收集四节点事实到 `~/rt1217rs/boot-route-b1.txt`，
`boot-gate.sh` 判：Engram `reused_true=8 written_zero=8 written_positive=0 reused_false=0`；四节点模型
`/hub/DeepSeek-V4.1-Flash-1214`；镜像 tag 与四节点同一个 image id、profile 标签等于臂路径；命令行仍是
`--long-prefill-token-threshold 16288 --max-num-batched-tokens 16384`；环境计数行 `dev=0 switch=7 tier8192=1
route=1 route_every=1 route_full=1 route_other=0`（各字段是 `boot-arm.sh` 对期望 env 行做 `grep -c` 的计数：
`route`/`route_every`/`route_full` 分别数 `SPARK_DS41F_ROUTE_STATS=1` / `SPARK_DS41F_ROUTE_STATS_EVERY=25` /
`SPARK_DS41F_ROUTE_STATS_FULL=0` 行，恰好各一行时为 1；`route_other` 数
`SPARK_DS41F_ROUTE_STATS_(LAYERS|RANK|MAX_ROWS)=` 行为 0）；每节点 overlay 只读挂载恰好 1 条、宿主机 overlay 与容器内
`/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py` 的 sha256 都等于 `$H_OVERLAY`；rank 0（头节点）
日志有恰好一条 `RouteStatsSampler enabled`（其他 rank 0 条）；头节点 `/health` 与 `/v1/models` 200、`models root` 为
`/hub/DeepSeek-V4.1-Flash-1214`。

```sh
ssh sparkeb1a "OVERLAY_SHA=$H_OVERLAY bash -s" <<'EOF' | tee ~/rt1217rs/4-boot.txt
date -u +%FT%TZ
bash ~/rt1217rs/scripts/boot-arm.sh experiments/2026-12-17-routing-overlay-prep/tp4-switched-route-stats.json route-b1 spark-ds41f:copy31-image-1 "$OVERLAY_SHA" </dev/null; echo "boot rc=$?"
date -u +%FT%TZ
EOF
```

期望：`start rc=0`；计数行 `reused_true=8 written_zero=8 written_positive=0 reused_false=0`；门摘要末行
`overlay gate ok (route-b1)`；`boot rc=0`。`boot rc` 不是 0：**不重试**，跳到第 7 节恢复生产并汇报。

## 5. 真实生产流量采样（T+11 到 T+71，预计 60 分钟；条件延长最多 30 分钟）

不向生产发任何合成负载；同一 IP/端口继续服务真实流量。`sample-window.sh 60` 每分钟读 `/metrics` 并统计 rank 0 新增
`[route_stats]` 行数，追加到 `~/rt1217rs/sample-metrics.tsv` 并实时打印。运行前确认 `~/spark-hold.json` 仍是你的 hold。

### 5.1 第一个 60 分钟

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/5-sample-60.txt
date -u +%FT%TZ
bash ~/rt1217rs/scripts/sample-window.sh 60 </dev/null; echo "sample rc=$?"
date -u +%FT%TZ
EOF
```

期望：60 行 `minute i/60 …`，末行 `summary minutes=60 … steps_delta=… gen_delta=… route_total=…`；`sample rc=0`。
`sample rc` 非 0 或中途中断：按第 0 节即停并恢复（有数据仍先按第 6 节存 receipt），汇报缺失。运行中若 10 分钟后
样本文件 `~/rt1217rs/route_total.txt` 仍为 0 且生产在走步，按第 0 节第 4 条处理。

### 5.2 60 分钟后的判定（只判一次）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/5-summary-60.txt
date -u +%FT%TZ
docker logs spark-ds41f 2>&1 | grep '\[route_stats\]' > ~/rt1217rs/route-progress.txt || true
echo "route_lines=$(wc -l < ~/rt1217rs/route-progress.txt)"
python3 ~/rt1217rs/scripts/window_summary.py ~/rt1217rs/baseline.tsv ~/rt1217rs/sample-metrics.tsv ~/rt1217rs/route-progress.txt </dev/null; echo "summary rc=$?"
date -u +%FT%TZ
EOF
```

输出两行：`drift: <PASS|WATCH|>2%|unknown> …` 与 `adequacy: <PASS|INSUFFICIENT> layer_samples_min=… steps=… layers=…
bucket_1_16=… bucket_17_32=… bucket_33_96=… bucket_over_96=…`；末行 `summary rc=0`（够）或 `summary rc=1`（不够）。

延长规则（只在这次判定，最多一次）：`summary rc=1` 且 `left = WINDOW_HARD_MIN - 已用分钟 >= 30` → 跑 5.3 的 30 分钟；
否则（`summary rc=0`、或 `rc=1` 但 `left < 30`、或 `rc=2` 输入读不出）跳过 5.3，直接第 6 节。`summary rc=2` 时在汇报里
写明读不出的输入并把这次当「未采够」。

### 5.3 条件延长 30 分钟（仅当 5.2 判定满足）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/5-sample-90.txt
date -u +%FT%TZ
bash ~/rt1217rs/scripts/sample-window.sh 30 </dev/null; echo "sample rc=$?"
docker logs spark-ds41f 2>&1 | grep '\[route_stats\]' > ~/rt1217rs/route-progress.txt || true
echo "route_lines=$(wc -l < ~/rt1217rs/route-progress.txt)"
python3 ~/rt1217rs/scripts/window_summary.py ~/rt1217rs/baseline.tsv ~/rt1217rs/sample-metrics.tsv ~/rt1217rs/route-progress.txt </dev/null; echo "summary rc=$?"
date -u +%FT%TZ
EOF
```

期望：追加 30 行 `minute i/30 …`，重新打印 `drift:` 与 `adequacy:` 两行；`sample rc=0`。之后无论 `summary rc` 是 0 还是 1
都进入第 6 节，不再延长。最终 `adequacy: INSUFFICIENT` 必须在汇报里写「未采够」并列出实际 `layer_samples_min`、`steps`、
三个桶样本数；`drift: WATCH` 或 `>2%` 照第 0 节记录单列。

## 6. 采样收尾：存 `[route_stats]` 日志 receipt（T+71 到 T+73，预计 2 分钟）

在恢复生产（停掉 overlay 容器）**之前**抓取完整容器日志与过滤后的 `[route_stats]` 行，并核对行数与 sha256。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/6-receipt.txt
mkdir -p ~/rt1217rs
date -u +%FT%TZ
docker logs spark-ds41f > ~/rt1217rs/container.log 2>&1 || true
grep '\[route_stats\]' ~/rt1217rs/container.log > ~/rt1217rs/route-window.txt || true
LINES=$(wc -l < ~/rt1217rs/route-window.txt)
echo "route_lines=$LINES"
sha256sum ~/rt1217rs/route-window.txt ~/rt1217rs/container.log
head -2 ~/rt1217rs/route-window.txt || true
tail -1 ~/rt1217rs/route-window.txt || true
date -u +%FT%TZ
EOF
```

```sh
mkdir -p ~/rt1217rs/head
scp -q sparkeb1a:rt1217rs/route-window.txt sparkeb1a:rt1217rs/container.log sparkeb1a:rt1217rs/baseline.tsv sparkeb1a:rt1217rs/sample-metrics.tsv sparkeb1a:rt1217rs/route-progress.txt sparkeb1a:rt1217rs/boot-route-b1.txt ~/rt1217rs/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls -lh ~/rt1217rs/head
```

期望：`route_lines=N` 与 `route-progress.txt` 行数一致（若 5.3 跑过，以 5.3 快照为准，`route-window.txt` 行数应 ≥ 它）；
sha256 记录两行；前两行与最后一行是 `[route_stats] step=…` 格式（若 `route_lines=0`，`head`/`tail` 无输出，照常继续并在
汇报写「未采够」）。scp 没全拷到：抄那一行，回报写明缺了什么，不重试超过一次，不往下追。

## 7. 恢复生产并四节点核对（T+73 到 T+81，预计 8 分钟；任何即停条件成立时也是这一节）

`restore-arm.sh` 做：停掉 `active-arm.txt` 记下的 overlay 臂 → 四节点 `containers=0 apps=0` → 四节点 checkout 回 `PROD_SHA`
并删 `site/routing-overlay` 分支、`dirty=0` → 从 `config/cluster.json` 启动生产 → 四节点核对（HEAD/dirty/running/镜像
tag 与 id/profile 等于 `config/cluster.json`/模型路径 1214 唯一/dev=0/route env 行数=0/overlay 绑定行数=0）→ Engram
`reused=True` 8 行且 `written_bytes=0` 8 行、`reused=False` 0 行 → `/health` 200、`/v1/models` 200 且 root 1214 →
`doctor --live` rc=0。**不删任何 `.packed`**：权重没换，启动必须看到 8 行 `reused=True`。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1217rs/7-restore.txt
date -u +%FT%TZ
bash ~/rt1217rs/scripts/restore-arm.sh "$PROD_SHA" </dev/null; echo "restore rc=$?"
date -u +%FT%TZ
EOF
```

期望：`restore start rc=0`，每行 `PASS`，`problems=0`，`restore verify ok`，`restore rc=0`。`restore rc=3`（有节点停不
下来）、`4`（有节点回不到 `PROD_SHA` 或不干净）：什么都没启动，把 `restore-stopped.txt`/`restore-checkouts.txt` 抄进
`escalation`；`restore rc=5`（生产启动失败）：`escalation`，不重试超过一次；`restore rc=6`（生产已起来但有 FAIL 行）：
把 FAIL 行原样抄进 `escalation`，不要自己重启。

## 8. 收尾与解析产物（T+81 到 T+84，预计 3 分钟）

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：

```sh
ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null | tee ~/rt1217rs/8-watchdog.txt
```

2. hold 按派工的 `HOLD_END`（`keep` 改写 rule 与 note、保留 `holder` 与 `since`，心跳继续；`remove` **先停心跳进程再删文件**，
顺序不能反）：

```sh
ssh sparkeb1a "HOLD_END=$HOLD_END bash -s" <<'EOF' | tee ~/rt1217rs/8-hold.txt
case "$HOLD_END" in
  keep)
    python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-17-routing-overlay-prep/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the routing-sample overlay window; hold kept on the owner's instruction"
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
    pgrep -af "[h]old.py" ;;
  remove)
    pkill -f '[h]old.py'; sleep 2
    LEFT=$(pgrep -af '[h]old.py' | wc -l | tr -d ' ')
    echo "hold.py processes after pkill: $LEFT"
    [ "$LEFT" = 0 ] || { echo "ABORT: hold.py still runs; ~/spark-hold.json left in place"; exit 3; }
    rm -f ~/spark-hold.json
    [ ! -e ~/spark-hold.json ] || { echo "ABORT: ~/spark-hold.json still exists"; exit 4; }
    echo "hold removed after the heartbeat stopped"
    cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST" ;;
  *) echo "ABORT: HOLD_END is neither keep nor remove: $HOLD_END"; exit 2 ;;
esac
EOF
```

3. 取回剩余证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
scp -q sparkeb1a:rt1217rs/restore-stopped.txt sparkeb1a:rt1217rs/restore-checkouts.txt sparkeb1a:rt1217rs/restore-engram.txt sparkeb1a:rt1217rs/verify-nodes.txt sparkeb1a:rt1217rs/nodes-head.txt sparkeb1a:rt1217rs/prod-sha.txt sparkeb1a:rt1217rs/active-arm.txt ~/rt1217rs/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls ~/rt1217rs/head
```

4. 本机解析产物（路由样本分布；解析脚本在 WINDOW_SHA 的检出里）：

```sh
python3 experiments/2026-12-17-routing-sample/scripts/parse_route_stats.py ~/rt1217rs/head/route-window.txt --json ~/rt1217rs/head/route-summary.json </dev/null; echo "parse rc=$?"
python3 - <<'PY'
import json, pathlib
path = pathlib.Path.home() / "rt1217rs/head/route-summary.json"
data = json.loads(path.read_text())
print("keys", sorted(data))
print("overall.samples", data["overall"]["samples"], "step_count", data["step_count"], "layers", len(data["by_layer"]))
print("buckets", {k: v.get("samples", 0) for k, v in data["by_rows_bucket"].items()})
print("band_tile_share_mean", data["overall"]["band_tile_share_mean"], "band_tile_share_pooled", data["overall"]["band_tile_share_pooled"])
for layer in ("0", "19", "39"):
    row = data["by_layer"].get(layer)
    if row:
        print("layer", layer, "samples", row["samples"], "distinct_p50", row["distinct"]["p50"], "tiles16_p50", row["tiles16"]["p50"], "band_tile_share_pooled", row["band_tile_share_pooled"])
PY
```

`parse_route_stats.py` 的 JSON 顶层键是 **`overall`、`by_rows_bucket`、`by_layer`、`step_count`**（不是顶层
`band_tile_share`：`band_tile_share_mean` 与 `band_tile_share_pooled` 在 `overall`、每个 `by_rows_bucket` 组和每个
`by_layer` 组里面，另有 `expert_hist_pooled`、`rows`/`live_rows`/`distinct`/`tiles16`/`band_experts_17_32` 的分位数）。
`by_rows_bucket` 的键是 `1-16`、`17-32`、`33-96`，某桶无样本时该组只有 `{"samples": 0}`。若 `route_lines=0`，解析器打印
`no [route_stats] lines found` 并以 rc=1 退出：照实写「未采够 / 0 样本」，不要伪造 JSON。

## 9. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败、一次 `scp` 失败）可以重跑同一步一次；连续两次失败即停。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续第 3 步。
- 时间不够：只按第 0 节硬线规则（延长判定只在 5.2 做一次；`left < 30` 不延长；到 `WINDOW_HARD_MIN` 仍未开始第 7 节就跳
  第 6→7 节），跳过或缩短的步骤在汇报里单列。
- 采样不足、漂移 `WATCH`/`>2%`：都不是即停条件，正常恢复并照实汇报。
- 不允许：改仓库文件；`--change-shape`；`cluster sync`；rsync 脏工作树；在节点上 `git commit`；删 `.packed`；直接
  `docker build`；重跑失败的启动超过一次；给 arm 加第 4 条 env 或改 serve 参数；省掉第 7 节四节点核对；先删 hold 文件再停
  `hold.py`；在 P1a+P2 窗口仍占集群时开始本窗口。

## 10. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`（权重不换），容器由用户 `colin` 起，`doctor`/`cluster`/`docker exec sha256sum` 都在
用户目录或只读执行。任何一步若看起来绕不开 sudo：停下问协调员，不自己加。`grep -n 'sudo'` 在本任务书正文里命中的行都是
说明（本节与偏离清单），**命令行 0 条**；离线检查器 `scripts/brief_check.py` 逐块列出并断言这个数。

## 11. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、只读预检、记生产提交、取分支与打 bundle、60 秒基线） | T+0 到 T+6 | 6 min | 12 min | 切换/prefill 任务书实测预检约 4 分钟；基线 60 秒加一次读写 |
| 2 hold 与停产 | T+6 到 T+7 | 1 min | 3 min | 12-16 实测停产约 13 秒；hold 秒级 |
| 3 中继四节点 | T+7 到 T+8 | 1 min | 3 min | 12-17 实测中继约 34 秒 |
| 4 overlay 臂启动与启动门 | T+8 到 T+11 | 3 min | 10 min | 12-16 实测生产形状启动 1 分 47 秒到 2 分 03 秒；收集与门秒级 |
| 5 真实流量采样 60 分钟 | T+11 到 T+71 | 60 min | 70 min | 第 5.1 步 `sample-window.sh 60` 固定 60×60 秒 |
| 6 采样收尾与日志 receipt | T+71 到 T+73 | 2 min | 5 min | `docker logs` 约 20–40 MB 过滤加 scp，分钟级 |
| 7 恢复生产与四节点核对 | T+73 到 T+81 | 8 min | 15 min | prefill 任务书实测恢复约 2–3 分钟、核对约 1 分钟；留余量 |
| 8 收尾与解析产物 | T+81 到 T+84 | 3 min | 5 min | 刷新或撤除 hold、取回证据与解析约 1–2 分钟 |

全程预计 **84 分钟**。条件延长：5.2 判定需要且 `left >= 30` 时，第 5 步后加 30 分钟采样（T+71 到 T+101），总预计
**114 分钟**；只延长一次。硬线默认 **T+150（2 小时 30 分）**：到线仍未开始第 7 节就跳到第 6→7 节。

## 12. 只有窗口能答的清单

- overlay 文件在 `spark-ds41f:copy31-image-1` 里能否导入并启动：`model_runner.py` 与同树其它模块的兼容、启动日志是否
  出现 `RouteStatsSampler enabled: layers=40/40 every=25 max_rows=96 top_k=6 experts=384 full=False rank=0`、CUDA graph
  capture 是否接受 `capture` 里的 device copy 且无 `KernelNotPreparedError`/traceback。
- 容器内 `model_runner.py` sha256 是否等于 overlay（挂载生效），三条 `SPARK_DS41F_ROUTE_STATS*` env 是否可见。
- 生产真实流量下 60–90 分钟能采到多少 `[route_stats]` 行/采样步、每层与每个 rows 桶样本量是否达到最低门槛；
  `[route_stats]` 行格式是否与 `parse_route_stats.py` 对得上（`counts` 只在 `FULL=1` 时出现，本窗口不采）。
- 采样器开销：步频/生成吞吐相对预检 60 秒基线的 `drift:` 判据（<1% / 1–2% / >2%），以及 `Running` 分布差异。
- 恢复后生产是否回到 `config/cluster.json`：四节点 HEAD/镜像/挂载/env 与 Engram `reused=True` 8 行。

## 13. 回执落盘与带回证据

- 本机 `~/rt1217rs/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、`1-baseline`、
  `2-watchdog`（若做了）、`2-hold`、`2-stop`、`3-relay`、`4-boot`、`5-sample-60`、`5-summary-60`、`5-sample-90`（若做了）、
  `6-receipt`、`7-restore`、`8-watchdog`、`8-hold`；`head/`（取回的回执与 `route-summary.json`）。
- 头节点 `~/rt1217rs/`：`scripts/`（复制的 4 个 .sh + window_summary.py）、`baseline.tsv`、`sample-metrics.tsv`、
  `route_total.txt`、`route-progress.txt`、`route-window.txt`、`container.log`、`boot-route-b1.txt`、`nodes-head.txt`、
  `prod-sha.txt`、`active-arm.txt`、`restore-stopped.txt`、`restore-checkouts.txt`、`restore-engram.txt`、`verify-nodes.txt`、
  `hb.log`（新建心跳时）。
- 汇报里照抄：四节点别名核对；预检表每项的实际值；1.3b 的 `prod_sha=`；1.5 的 `baseline.tsv` 两行；停产前后四节点
  `containers=` 与在途读数；3.2 的中继四行；4 节的 `reused_true=…` 行、`overlay gate ok (route-b1)` 与 `boot rc`；
  5.2（和 5.3）的 `drift:`、`adequacy:` 与 `summary rc`；6 节的 `route_lines` 与两行 sha256；7 节的 `restore verify ok`、
  `problems=0` 与 `restore rc`；8 节的解析输出（`keys`、`overall.samples`、`step_count`、`layers`、桶样本数、
  `band_tile_share_*`）；hold 的最终文本；每一步的起止时间与 rc；偏离、跳过、未采够与没做的步骤。
