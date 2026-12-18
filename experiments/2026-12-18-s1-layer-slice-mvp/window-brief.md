# 窗口任务书：S1 按层切片 GPU 探针（spark-eb1a；overlay，无镜像构建，只探针不升）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-18-s1-layer-slice-mvp/`。模型行：
`--agent omp --model local1api/deepseek-chat --effort high`。结构照 `experiments/2026-12-18-s2-decode-deadline/window-brief.md`。
集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**跑什么**：生产是 `spark-ds41f:copy31-image-1`（vLLM 0001..0876，748 补丁；1214 权重；`config/cluster.json` 的
`tp4-switched-eb1a`，七个 copy31 开关全开，`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`，阈值 16,288）。S1（补丁 0883，默认关）
在切片点 20（CED 解码边界）把 prefill 前向切成 0–20 / 20–40 两片，片间由 engine core 插一个正常 decode 子步。
本窗口**不建镜像、不 promotion、不 push、不碰权重**：用 dev 臂 + bind-mount 把补丁文件挂进生产镜像
（`/opt/spark-ds41f/candidate/vllm` 在镜像 PYTHONPATH 最前），按分支最多在四次启动里跑 E1–E4 探针：

| 臂 | 配置文件 | 镜像 | 只差什么 |
| --- | --- | --- | --- |
| 同日对照 `control` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-control-dev.json` | `spark-ds41f:copy31-image-1` | 生产配方 + `VLLM_SERVER_DEV_MODE=1`；无 overlay、无 weave 变量 |
| 探针 `probe` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-probe-dev.json` | `spark-ds41f:copy31-image-1` | 生产配方 + `VLLM_SERVER_DEV_MODE=1` + 13 个 bind-mount 覆盖文件（`screen/` 8 个 + `probe_screen/` 5 个）+ `SPARK_DS41F_PREFILL_LAYER_SLICES=20` + `SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`；vLLM 0001..0883（749 补丁，patch head `7608d714a267f37c8e32dcfedde28dd8c4e88bc2`，tree `a904dc0174fdd7330db872731d557cb947db6680`） |
| E1 关 `noe1` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-noe1-dev.json` | `spark-ds41f:copy31-image-1` | 继承 `probe` 臂 + `set.environment` 顶层 `SPARK_DS41F_WEAVE_PROBE_E1=0`（不跑 E1 参考前向/磁盘 Engram 重暂存，长提示词走纯 weave）；仅 5.2b/5.4b 用 |
| 诊断 `diag` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-diag-dev.json` | `spark-ds41f:copy31-image-1` | 与 `probe` 逐项相同（同 13 挂载、同 env）+ `CUDA_LAUNCH_BLOCKING=1` + `SPARK_DS41F_WEAVE_PROBE_E1=0`；仅 5.3 诊断启动用 |

`tp4-switched-s1-weave.json` 是候选镜像臂（`spark-ds41f:s1-weave-1`，挂我们自己的锁），本窗口**不构建、不使用**。

**分支与启动**：Boot A = control（对照，采 greedy 输出基线）；Boot B = probe（E1 分片等价、E2 decode 子步干扰、
E3 分层计时/profile、E4 CUDA graph 兼容）。
- **正常分支（5.2 通过，长提示词没崩）**：Boot C = probe 重复（5.4）→ 5.5 报告；跳过 5.2b 和 5.3。
- **E1 崩·B′ 过分支（5.2 长提示词崩 → 5.6 取证 → 5.2b 通过）**：5.2b Boot B′（`noe1` 臂，E1 关）→ 5.4b 用 `noe1` 臂重复一次 →
  5.5 B′ 报告；跳过 5.3。产出 8192 行逐层 `e3_layers` 时间表，报告写「probe-only E1 路径是崩溃因，真实 weave 路径 8192 行跑通」。
- **B′ 也崩分支（5.2b 也崩）**：5.3 诊断启动（`diag` 臂，同样 `SPARK_DS41F_WEAVE_PROBE_E1=0`，让栈落在真实 weave 路径）→
  §5.6 取证 → 第 6 节恢复；跳过 5.4/5.4b/5.5。
每次启动：`boot-arm.sh`（启动门，约 3 分钟）→ 一次 `weave_probe_driver.py`（4 路 greedy 解码 240 token + 1.5 s 后
一条 ~26K token 长提示词；约 10–40 s）→ 强制探针启动门。

**已知情形：长提示词崩在 8192 行块**（第 4 轮窗口）。25633 token 长提示词的第一个 8192 行 encoder-only 块在
`_run_weave_slice(…, 0)` 报 `CUDA error: unspecified launch failure`（四节点同时 Xid 43）：探针已写 `e4_slices`
（slice 0，rows=8192）和一条 `e3_prepare_global_kv`（rows=8192，0.80 ms，来自 E1 参考前向；`e1_compare` 只有 141 行
`final` 一行、`encoder_only` 从未写出），旧的 `e3_layers` 片末才落盘所以丢了；`e3_steps` 也没写出 8192 行 slice 0。
本轮 `e3_layers` 改为**每层 append+flush**（每层一行 `{"slice","layer","ms","early","rows"}`，缺哪层就崩在/前于哪层），
`e3_phases` 记录 E1 参考前向与 slice 前后阶段；`SPARK_DS41F_WEAVE_PROBE_E1=0` 可关掉 E1 参考前向与磁盘 Engram 重暂存
（写 `e1_skipped`）。处置：先跑 §5.6 失败取证（`FAIL_ARM=weaveB`）拿四节点日志，再跑 §5.2b（E1 关）拿纯 weave 的
8192 行逐层时间；若 5.2b 也崩才跑 §5.3 诊断启动，诊断后仍崩按负结果进第 6 节。

**出口判据（按分支）**：
- 正常分支：三次启动门全过、Boot B/C 探针 JSONL 齐全、`weave_probe_report.py` 打印 `weave probe report: PASS`
  （E1 encoder-only 与 final 块逐位相等；E2 slice→decode→slice、共享缓冲被覆盖而私有 clone 不变、control/weave/重复
  三次 greedy 响应逐字段相同；E3 有分层与 prepare_global_kv 计时；E4 切片 eager、decode 子步 FULL、地址分离、
  late admission 开着且无新 CUDA graph 捕获）→ 恢复生产（第 6 节）→ 收尾（第 7 节）→ 汇报。
- E1 崩·B′ 过分支：Boot A/B/B′/C′ 启动门全过，B′/C′ 探针 JSONL 与 `e1_skipped` 齐全（无 `e1_compare`），5.5 B′ 报告
  `weave probe report: PASS`（E1 skipped、E2 响应一致等、E3 8192 行逐层表、E4）→ 报告写「probe-only E1 路径是崩溃因，
  真实 weave 路径 8192 行跑通」+ 逐层时间表 → 恢复生产 → 收尾 → 汇报。
- B′ 也崩分支：5.3 诊断拿到精确到内核的报错 → §5.6 取证 → 第 6 节恢复，按负结果汇报。
**硬门失败/任何超线/报告 rc 非 0**：走第 6 节恢复生产并汇报（探针结果为负也照实报）；
**STOP（不恢复，escalation 等裁定）**：预检任何一项与预期不符或 hold 归属不明；`boot-arm.sh` 报的 ABORT 不是
环境事实而是镜像/配置不一致时；收到配额码 1310/1308（立即停，记录重置时间与已完成步骤）。

**派工前提**（给协调员读；缺一条不派工）：分支 `aotsukiqx/s1-layer-slice-mvp` 已推到 fork，`WINDOW_SHA` 是它的
完整 40 位；执行前由协调员确认 hold 在；业主给定 `WINDOW_HARD_MIN` 与 `HOLD_END`。本窗口**没有 sudo**。

**节点与别名**：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（`spark-a89f`，rank 1）、
`spark2fe7`（`spark-2fe7`，rank 2）、`spark141e`（`spark-141e`，rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`；
头节点循环主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`；每节点检出 `~/nvmodels/spark-ds41f`，容器名
`spark-ds41f`，API 在头节点 8000 端口。

**留痕**两处，同名不同机：本机 `~/rt1218s1/` 接收每个 `ssh … | tee ~/rt1218s1/N-名字.txt`（`tee` 在本机执行）；
头节点 `~/rt1218s1/` 放启动回执、驱动输出、收集的探针 JSONL、报告。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的
epoch 秒。头节点登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`）；远端循环里
的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段里每条 `./bin/spark …`、`python3 …`、`bash …`、远端 `ssh -n` 都以
`</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否结束只看它的 rc 行，不看 pgrep**。

## 0. 硬规则

- 不改补丁、不改节点检出里的任何文件、不 `git commit`、不向 `origin` 或 `fork` push、不 `cluster sync`、
  不 `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`、不直接 `docker build`。
- **绝不探测 `POST /collective_rpc`**；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停（STOP）。
- 只允许清空/重建节点缓存目录 `~/nvmodels/spark-ds41f/cache/weave-probe`（探针 JSONL 输出，git-ignored cache）。
- **取证优先（任何启动/驱动/引擎失败都先做）**：任一条成立时，**在走第 6 节 `cluster stop` 之前**先运行 §5.6
  失败取证（`FAIL_ARM` = 失败那次启动的 label：`controlA` / `weaveB` / `weaveNoE1` / `weaveNoE1C` / `weaveC` / `weaveDiag`），
  四节点容器日志和 `/tmp` 只在容器还存在时可读。之后再进第 6 节。
- **即停并恢复**（任一条成立：先跑 §5.6 失败取证，再跳到第 6 节恢复生产并汇报；**例外**：5.2 长提示词崩溃
  先走 §5.2b（E1 关）；5.2b 通过则 5.4b/5.5，5.2b 也崩则 §5.3 诊断，诊断结束后取证再恢复）：
  1. 预检硬期望不符（先问协调员，不自行修复）——除 hold 归属这类歧义按 STOP 处理；
  2. 任一次 `boot-arm.sh` 退出非 0（启动门失败），或启动日志出现 `KernelNotPreparedError`，或引擎死亡
     （`EngineDeadError`、HTTP 500、`CUDA error`、容器退出）；
  3. `weave_probe_driver.py` rc 非 0，或响应里有 `ok=false`，或长提示词 `prompt_tokens` 不在 16000..40000；
  4. 探针 JSONL 缺失/空（E1 开（5.2/5.4）：`e1_compare`、`e2_buffers`、`e2_decode_substep`、`e3_steps`、`e3_layers`、
     `e3_prepare_global_kv`、`e4_slices`、`e4_sequence` 任一缺失；E1 关（5.2b/5.4b）：上述除 `e1_compare` 外的 7 个
     任一缺失、`e1_compare` 存在或 `e3_phases` 无 `e1_skipped`；两者均要求 `e1_error` 非空即失败）；
  5. `weave_probe_report.py` rc 非 0（含 E1/E2/E4 FAIL）；
  6. 驱动前后 `Capturing CUDA graphs` 计数变化（E4 重捕获）；
  7. 任何一步超过第 10 节表里的超时线；
  8. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 6 节，或任一步开始前 `left = WINDOW_HARD_MIN - 已用分钟 < 25` 就不再发新启动，跳到第 6 节。
- **配额码 1310 / 1308**：立即停，不重试，报告重置时间和已完成步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
export WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/s1-layer-slice-mvp 的 tip}"
export WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-120}"
export HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后先停心跳再撤除 hold）}"
mkdir -p ~/rt1218s1
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; echo "5-2b receipts (only if 5.2 crashes): 5-2b-noe1-boot-b 5-2b-noe1-driver-b; repeat: 5-4b-noe1-boot-c 5-4b-noe1-driver-c"; } | tee ~/rt1218s1/0-dispatch.txt
```

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1218s1/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1218s1/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：STOP，问协调员，不往下走。

### 1.3 头节点上的只读预检

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/1-precheck.txt
mkdir -p ~/rt1218s1
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls -1 ~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/*.packed 2>/dev/null | wc -l | sed "s/^/engram_packed=/"; git -C ~/nvmodels/spark-ds41f status --porcelain | head -3' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n" </dev/null
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n" </dev/null
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"' </dev/null
curl -sf --max-time 10 localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]" || echo "metrics unreadable"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py|[w]eave_probe_driver|[t]oken_determinism_text|[r]elease_test_runner" || echo "$(hostname) no probe process"' </dev/null; done
df -h ~ | tail -1
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 开工前 hold 不在（看到 `NO HOLD` 属预期）；看到 `NO HOLD` 按 §2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD | 四个相同、`dirty=0`，且 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` 是它的祖先（1.3b 判） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:copy31-image-1` |
| 镜像与运行 | `image spark-ds41f:copy31-image-1 sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1 running true`；profile 标签 `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重与 Engram | 四节点都 `1214 weights present`；每节点 `engram_packed=2`（实际路径 `~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/*.packed`，不是 `/hub/DeepSeek-V4.1-Flash-1214/*.packed`） |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）；不为 0 时见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`weave_probe_driver`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许从前窗口留下的那一个 |
| 环境变量 | 七条 copy31 开关、`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`、无 `SPARK_DS41F_PREFILL_LAYER_SLICES`、无 `SPARK_DS41F_WEAVE_PROBE_DIR`、无 `VLLM_SERVER_DEV_MODE` |

任何一项不符：预检事实不符走第 6 节恢复并汇报；hold 归属/无法判定的歧义 STOP 问协调员。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1218s1/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1218s1/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1218s1/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a "$SHA" </dev/null || { echo "ABORT: production HEAD $SHA is not a descendant of 5fce41e4b"; exit 5; }
echo "$SHA" > ~/rt1218s1/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，最后一行 `prod_sha=<40 位>`。退出 3/4/5：停，问协调员。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

`pack_window_commit` 从 fork 取分支、核对 tip 与 WINDOW_SHA、确认从 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` 可达，
打包成 `/tmp/s1-layer-slice-mvp.bundle`，并对 WINDOW_SHA 上的关键文件逐个核对 sha256（空输入 sha256 守卫先拦）。

```sh
E=experiments/2026-12-18-s1-layer-slice-mvp
pack_window_commit() {
  git fetch fork +aotsukiqx/s1-layer-slice-mvp:refs/s1-weave/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/s1-weave/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/s1-weave/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a refs/s1-weave/head || { git update-ref -d refs/s1-weave/head; echo "the relay tip does not descend from 5fce41e4b"; return 1; }
  echo "commits over 5fce41e4b: $(git rev-list --count 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/s1-weave/head)"
  git bundle create /tmp/s1-layer-slice-mvp.bundle 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/s1-weave/head || { git update-ref -d refs/s1-weave/head; return 1; }
  git update-ref -d refs/s1-weave/head
  bundle_head=$(git bundle list-heads /tmp/s1-layer-slice-mvp.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_DRIVER=$(git show "$WINDOW_SHA:$E/scripts/weave_probe_driver.py" | shasum -a 256 | cut -c1-64)
  H_REPORT=$(git show "$WINDOW_SHA:$E/scripts/weave_probe_report.py" | shasum -a 256 | cut -c1-64)
  H_LOCK=$(git show "$WINDOW_SHA:$E/upstreams.lock.json" | shasum -a 256 | cut -c1-64)
  H_SRC=$(git show "$WINDOW_SHA:$E/source.json" | shasum -a 256 | cut -c1-64)
  H_CTRL=$(git show "$WINDOW_SHA:$E/tp4-switched-control-dev.json" | shasum -a 256 | cut -c1-64)
  H_PROBE=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave-probe-dev.json" | shasum -a 256 | cut -c1-64)
  H_OVERLAY=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave-dev.json" | shasum -a 256 | cut -c1-64)
  H_CAND=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave.json" | shasum -a 256 | cut -c1-64)
  H_PATCH=$(git show "$WINDOW_SHA:$E/vllm/0883-prefill-layer-weave-cut20.patch" | shasum -a 256 | cut -c1-64)
  H_SERIES=$(git show "$WINDOW_SHA:$E/vllm/series" | shasum -a 256 | cut -c1-64)
  H_PROBE_MODEL=$(git show "$WINDOW_SHA:$E/probe_screen/model.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_RUNNER=$(git show "$WINDOW_SHA:$E/probe_screen/model_runner.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_CORE=$(git show "$WINDOW_SHA:$E/probe_screen/core.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_PREFILL=$(git show "$WINDOW_SHA:$E/probe_screen/prefill_weave.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_WEAVE=$(git show "$WINDOW_SHA:$E/probe_screen/weave_probe.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_SCHED=$(git show "$WINDOW_SHA:$E/screen/scheduler.py" | shasum -a 256 | cut -c1-64)
  H_DIAG=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave-diag-dev.json" | shasum -a 256 | cut -c1-64)
  H_NOE1=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave-noe1-dev.json" | shasum -a 256 | cut -c1-64)
  case "$H_BOOT $H_GATE $H_DRIVER $H_REPORT $H_LOCK $H_SRC $H_CTRL $H_PROBE $H_OVERLAY $H_CAND $H_PATCH $H_SERIES $H_PROBE_MODEL $H_PROBE_RUNNER $H_PROBE_CORE $H_PROBE_PREFILL $H_PROBE_WEAVE $H_SCREEN_SCHED $H_DIAG $H_NOE1" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_BOOT" = bd1b05a0eb1c8239f1ce4d45675915e6ea2cbc3cd16ebdd62f43cdffbe698948 ] || { echo "boot-arm.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_BOOT)"; return 1; }
  [ "$H_GATE" = 726a6ed7cf4d28b1e7fcc63eb54ca924dd0f3e1594cf1f8d9a67cf5f603d7f9a ] || { echo "boot-gate.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_GATE)"; return 1; }
  [ "$H_DRIVER" = 395f20e2e78d814433a13fff3e6134390dc3ae5a7de6fad0b9d53fcf43db630a ] || { echo "weave_probe_driver.py at WINDOW_SHA is not the script this brief checked (sha256 $H_DRIVER)"; return 1; }
  [ "$H_REPORT" = 035c86ff7df7ba4708fe7148216c8e52c1e68846f43cdee6916aa7bc3806f2f4 ] || { echo "weave_probe_report.py at WINDOW_SHA is not the script this brief checked (sha256 $H_REPORT)"; return 1; }
  [ "$H_LOCK" = 9f64c1fbc1389e40fedc285719b7d0823d40bd5d80c5451b7deebc777f06789e ] || { echo "upstreams.lock.json at WINDOW_SHA is not the lock this brief checked (sha256 $H_LOCK)"; return 1; }
  [ "$H_SRC" = 98a93ff8eed0fe7fe4ceea963465c7d83ee86a6f2473d49562fdf40799b82d50 ] || { echo "source.json at WINDOW_SHA is not the manifest this brief checked (sha256 $H_SRC)"; return 1; }
  [ "$H_CTRL" = f52f29ece3bafacd445447583f9f1d224774bda9a3dd64a600641593efd733da ] || { echo "control arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_CTRL)"; return 1; }
  [ "$H_PROBE" = f40775e6c221b273a5cd3cc68ea9a78abe3d4a89ca6c620608f8339c9512a370 ] || { echo "probe arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_PROBE)"; return 1; }
  [ "$H_OVERLAY" = 36ecd64ff405ba0014f75ac0ac4f9c1553bce54be4c47634d374f7098cdfe979 ] || { echo "weave-dev arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_OVERLAY)"; return 1; }
  [ "$H_CAND" = 348e0a5ce4ec049042a64f147f1f93498ded96750804e5afc51e858b4f73db38 ] || { echo "candidate arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_CAND)"; return 1; }
  [ "$H_PATCH" = 825c49039a57fe8b07df83aa07a40a71c2e3c9bba483be1bdddeaaef85df9237 ] || { echo "0883 patch at WINDOW_SHA is not the patch this brief checked (sha256 $H_PATCH)"; return 1; }
  [ "$H_SERIES" = 646a5086706398d9e49177e4df952d47bdafb04bedea42eeb6be54e93d576527 ] || { echo "vllm/series at WINDOW_SHA is not the series this brief checked (sha256 $H_SERIES)"; return 1; }
  [ "$H_PROBE_MODEL" = dbb895e3f6d0411599b491bea451b39b5f0379a1ec19100423333c4fc8a974ce ] || { echo "probe_screen/model.py at WINDOW_SHA is not the probe file this brief checked (sha256 $H_PROBE_MODEL)"; return 1; }
  [ "$H_PROBE_RUNNER" = efb446a21597313b7d21027f6a1a5efdf36745b2dd2d30a1a108b942e2243554 ] || { echo "probe_screen/model_runner.py at WINDOW_SHA is not the probe file this brief checked (sha256 $H_PROBE_RUNNER)"; return 1; }
  [ "$H_PROBE_CORE" = 979783c9f5281155ca7700f2766a7dd91c83af608382ec2807e1336ebf0173ec ] || { echo "probe_screen/core.py at WINDOW_SHA is not the probe file this brief checked (sha256 $H_PROBE_CORE)"; return 1; }
  [ "$H_PROBE_PREFILL" = d9129b2448c8dc6ddef95a94b0ace4c3202be1ebc69090f7166b8fb0ef6570b0 ] || { echo "probe_screen/prefill_weave.py at WINDOW_SHA is not the probe file this brief checked (sha256 $H_PROBE_PREFILL)"; return 1; }
  [ "$H_PROBE_WEAVE" = 66e5448d9d68f68bd5716e90879fa728670718971baabd89084f43324fca98e7 ] || { echo "probe_screen/weave_probe.py at WINDOW_SHA is not the probe file this brief checked (sha256 $H_PROBE_WEAVE)"; return 1; }
  [ "$H_SCREEN_SCHED" = 71d86b2349e53583346ed447aed851ecef267512a3df9773b8cdc4d3c6d9fb92 ] || { echo "screen/scheduler.py at WINDOW_SHA is not the overlay file this brief checked (sha256 $H_SCREEN_SCHED)"; return 1; }
  [ "$H_DIAG" = 67b20327b002d77cde01269503736aa57ca317cae89c166fa38d3353355c25e4 ] || { echo "diag arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_DIAG)"; return 1; }
  [ "$H_NOE1" = 342813b90e082c79912a2b43605849aa69b9f83082639b2271443783f5f82c66 ] || { echo "noe1 arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_NOE1)"; return 1; }
  { echo "bundle_head=$bundle_head"; echo "H_BOOT=$H_BOOT"; echo "H_GATE=$H_GATE"; echo "H_DRIVER=$H_DRIVER"; echo "H_REPORT=$H_REPORT"; echo "H_LOCK=$H_LOCK"; echo "H_SRC=$H_SRC"; echo "H_CTRL=$H_CTRL"; echo "H_PROBE=$H_PROBE"; echo "H_OVERLAY=$H_OVERLAY"; echo "H_CAND=$H_CAND"; echo "H_PATCH=$H_PATCH"; echo "H_SERIES=$H_SERIES"; echo "H_PROBE_MODEL=$H_PROBE_MODEL"; echo "H_PROBE_RUNNER=$H_PROBE_RUNNER"; echo "H_PROBE_CORE=$H_PROBE_CORE"; echo "H_PROBE_PREFILL=$H_PROBE_PREFILL"; echo "H_PROBE_WEAVE=$H_PROBE_WEAVE"; echo "H_SCREEN_SCHED=$H_SCREEN_SCHED"; echo "H_DIAG=$H_DIAG"; echo "H_NOE1=$H_NOE1"; } | tee ~/rt1218s1/1-relay-local.txt
}
pack_window_commit
```

期望：`bundle_head=$WINDOW_SHA`，二十行 `H_*=…` 与写死的值相同。返回 1：停，问协调员，不往下走。

## 2. hold 与停产（T+4 到 T+6，预计 2 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1218s1/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**开工前 hold 不在（派工预裁定）；看到 `NO HOLD` 属预期，按本节新建 hold。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/2-hold.txt
set -e
mkdir -p ~/rt1218s1
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the S1 prefill-layer-weave GPU probe window (overlay on image spark-ds41f:copy31-image-1, arms experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-{control,s1-weave-probe}-dev.json, 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-18-s1-layer-slice-mvp/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the S1 prefill-layer-weave GPU probe window (overlay on image spark-ds41f:copy31-image-1, arms experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-{control,s1-weave-probe}-dev.json, 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-18-s1-layer-slice-mvp/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1218s1/hold.py <<'PY'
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
: > ~/rt1218s1/hb.log
nohup python3 ~/rt1218s1/hold.py >> ~/rt1218s1/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都按
`unknown` 处理，最多等 2 分钟（12 次），仍不是 0 就以非零退出，**不停产**，立即回报。生产在预检之后、这一步之前已经停了：
不跑在途门，也不跑 `cluster stop`，打印 `production already stopped before 2.3`，用 `task-update` 报告，继续第 3 步。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/2-stop.txt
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

期望：`poll 1: in_flight=0`，`stop rc=0`；四节点 `containers=0 apps=0`。在途门非零退出：**不停产**，用 `escalation`
问协调员；等待时间不计入后面各步超时线。

## 3. 中继窗口提交到四个节点（T+6 到 T+8，预计 2 分钟）

bundle 已在 1.4 做好（`/tmp/s1-layer-slice-mvp.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/s1-layer-slice-mvp.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/s1-layer-slice-mvp.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/s1-layer-slice-mvp.bundle sparkeb1a:/tmp/s1-layer-slice-mvp.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

### 3.2 头节点分发、四节点检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_LOCK=$H_LOCK H_CTRL=$H_CTRL H_PROBE=$H_PROBE H_OVERLAY=$H_OVERLAY H_PATCH=$H_PATCH H_SERIES=$H_SERIES H_PROBE_MODEL=$H_PROBE_MODEL H_PROBE_RUNNER=$H_PROBE_RUNNER H_PROBE_CORE=$H_PROBE_CORE H_PROBE_PREFILL=$H_PROBE_PREFILL H_PROBE_WEAVE=$H_PROBE_WEAVE H_SCREEN_SCHED=$H_SCREEN_SCHED H_DIAG=$H_DIAG H_NOE1=$H_NOE1 bash -s" <<'EOF' | tee ~/rt1218s1/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/s1-layer-slice-mvp.bundle $n:/tmp/s1-layer-slice-mvp.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/s1-layer-slice-mvp.bundle >/dev/null; git fetch -q /tmp/s1-layer-slice-mvp.bundle '+refs/s1-weave/head:refs/heads/site/s1-weave'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') lock \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/upstreams.lock.json | cut -c1-64) ctrl \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-control-dev.json | cut -c1-64) probe \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-probe-dev.json | cut -c1-64) overlay \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-dev.json | cut -c1-64) patch \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/vllm/0883-prefill-layer-weave-cut20.patch | cut -c1-64) series \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/vllm/series | cut -c1-64) p_model \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/probe_screen/model.py | cut -c1-64) p_runner \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/probe_screen/model_runner.py | cut -c1-64) p_core \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/probe_screen/core.py | cut -c1-64) p_prefill \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/probe_screen/prefill_weave.py | cut -c1-64) p_weave \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/probe_screen/weave_probe.py | cut -c1-64) s_sched \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/screen/scheduler.py | cut -c1-64) diag \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-diag-dev.json | cut -c1-64) noe1 \$(sha256sum experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-noe1-dev.json | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 lock <H_LOCK> ctrl <H_CTRL> probe <H_PROBE> overlay <H_OVERLAY> patch <H_PATCH> series <H_SERIES> p_model <H_PROBE_MODEL> p_runner <H_PROBE_RUNNER> p_core <H_PROBE_CORE> p_prefill <H_PROBE_PREFILL> p_weave <H_PROBE_WEAVE> s_sched <H_SCREEN_SCHED> diag <H_DIAG> noe1 <H_NOE1>`，四行相同。对不上：停，问协调员。

## 4. dev 挂载（无镜像构建；T+8 到 T+10，预计 2 分钟）

本窗口不建镜像（`tp4-switched-s1-weave.json` 只作记录）：探针臂用 `container.mounts` 把 13 个文件 bind-mount 到
`/opt/spark-ds41f/candidate/vllm/`（镜像 PYTHONPATH 第一项），生产镜像 `spark-ds41f:copy31-image-1` 不变。

### 4.1 头节点：离线 doctor 与 render 核对（不改节点）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/4-mount-check.txt
set -e
cd ~/nvmodels/spark-ds41f
E=experiments/2026-12-18-s1-layer-slice-mvp
python3 bin/spark --cluster-config $E/tp4-switched-control-dev.json doctor </dev/null; echo "doctor_control rc=$?"
python3 bin/spark --cluster-config $E/tp4-switched-s1-weave-probe-dev.json doctor </dev/null; echo "doctor_probe rc=$?"
python3 bin/spark --cluster-config $E/tp4-switched-s1-weave-noe1-dev.json doctor </dev/null; echo "doctor_noe1 rc=$?"
python3 bin/spark --cluster-config $E/tp4-switched-s1-weave-diag-dev.json doctor </dev/null; echo "doctor_diag rc=$?"
python3 bin/spark --cluster-config $E/tp4-switched-s1-weave-probe-dev.json render spark-eb1a </dev/null > /tmp/s1-probe-render.txt
python3 bin/spark --cluster-config $E/tp4-switched-s1-weave-noe1-dev.json render spark-eb1a </dev/null > /tmp/s1-noe1-render.txt
python3 bin/spark --cluster-config $E/tp4-switched-s1-weave-diag-dev.json render spark-eb1a </dev/null > /tmp/s1-diag-render.txt
echo "probe_render_volumes=$(tr ' ' '\n' < /tmp/s1-probe-render.txt | grep -c '^/home/colin/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/')"
tr ' ' '\n' < /tmp/s1-probe-render.txt | grep -c ':/opt/spark-ds41f/candidate/vllm/' | sed 's/^/probe_render_overlay_binds=/'
tr ' ' '\n' < /tmp/s1-probe-render.txt | grep -c 'probe_screen/' | sed 's/^/probe_render_probe_sources=/'
tr ' ' '\n' < /tmp/s1-probe-render.txt | grep -E 'SPARK_DS41F_PREFILL_LAYER_SLICES|SPARK_DS41F_WEAVE_PROBE_DIR|VLLM_SERVER_DEV_MODE' | sort
echo "noe1_render_probe_e1=$(tr ' ' '\n' < /tmp/s1-noe1-render.txt | grep -c '^SPARK_DS41F_WEAVE_PROBE_E1=0$')"
echo "noe1_render_probe_sources=$(tr ' ' '\n' < /tmp/s1-noe1-render.txt | grep -c 'probe_screen/')"
echo "diag_render_cuda_blocking=$(tr ' ' '\n' < /tmp/s1-diag-render.txt | grep -c '^CUDA_LAUNCH_BLOCKING=1$')"
echo "diag_render_probe_e1=$(tr ' ' '\n' < /tmp/s1-diag-render.txt | grep -c '^SPARK_DS41F_WEAVE_PROBE_E1=0$')"
echo "diag_render_probe_sources=$(tr ' ' '\n' < /tmp/s1-diag-render.txt | grep -c 'probe_screen/')"
echo "no_image_built=1"
EOF
```

期望：四次 doctor rc=0（control/probe/noe1/diag）；`probe_render_volumes=13`（13 overlay + cache + /hub；cache 绑定
`/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` 与 `/hub:ro` 不在该 experiments 前缀下），`probe_render_overlay_binds=13`，
`probe_render_probe_sources=5`，三行环境变量 `SPARK_DS41F_PREFILL_LAYER_SLICES=20`、
`SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`、`VLLM_SERVER_DEV_MODE=1`；`noe1_render_probe_e1=1`、
`noe1_render_probe_sources=5`；`diag_render_cuda_blocking=1`、`diag_render_probe_e1=1`、`diag_render_probe_sources=5`。
不符：走第 6 节。

## 5. 探针（T+10 到 T+65，预计 55 分钟）

每次启动固定：`boot-arm.sh`（启动门，约 3 分钟）→ `weave_probe_driver.py` → 强制探针门。驱动在头节点运行，约 10–40 s。

### 5.1 Boot A：同日对照（greedy 输出基线）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-1-control-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-control-dev.json controlA spark-ds41f:copy31-image-1 7 16288 1 control </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；末行 `boot gate ok (controlA)`；统计行含 `weave_env=none x4 probe_env=none x4 overlay_binds=0 x4 probe_sources=0 x4 weave_log_nodes=0`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-1-control-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/control
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/control/responses.json </dev/null; echo "driver rc=$?"
python3 - <<'PY'
import json
doc = json.load(open("/home/colin/rt1218s1/probe/control/responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
PY
echo "control gate ok"
EOF
```

期望：`driver rc=0`，`responses_ok=True bad=[]`，`long_prompt_tokens` 在 16000..40000，`control gate ok`。
任一不符：先跑 §5.6 失败取证（`FAIL_ARM=controlA`），再走第 6 节。

### 5.2 Boot B：探针第一次启动（E1/E2/E3/E4）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-2-probe-boot-b.txt
rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-probe-dev.json weaveB spark-ds41f:copy31-image-1 7 16288 1 probe </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；`boot gate ok (weaveB)`；统计行 `weave_env=20 x4 probe_env=/cache/weave-probe x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-2-probe-driver-b.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/bootB
BEFORE=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/bootB/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
AFTER=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
echo "capture_before=$BEFORE capture_after=$AFTER"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/bootB/ 2>/dev/null || true
for f in e3_layers e3_phases; do
  p=~/rt1218s1/probe/bootB/$f.jsonl
  if [ -s "$p" ]; then echo "$f lines=$(wc -l < $p | tr -d ' ') last=$(tail -n 1 $p)"; else echo "$f missing"; fi
done
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
[ "$BEFORE" = "$AFTER" ] || { echo "ABORT: CUDA graphs recaptured during the probe"; exit 6; }
python3 - <<'PY'
import json
doc = json.load(open("/home/colin/rt1218s1/probe/bootB/responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
PY
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/bootB/
for f in e1_compare e2_buffers e2_decode_substep e3_steps e3_layers e3_prepare_global_kv e4_slices e4_sequence; do
  p=~/rt1218s1/probe/bootB/$f.jsonl
  [ -s "$p" ] || { echo "ABORT: missing or empty probe record $f"; exit 4; }
  echo "$f lines=$(wc -l < $p | tr -d ' ')"
done
[ ! -s ~/rt1218s1/probe/bootB/e1_error.jsonl ] || { echo "ABORT: e1_error present"; cat ~/rt1218s1/probe/bootB/e1_error.jsonl; exit 4; }
echo "probe B gate ok"
EOF
```

期望：`driver rc=0`，`capture_before == capture_after`，`responses_ok=True`，八个 JSONL 行数均 >0，无 `e1_error`，
`probe B gate ok`。任一不符：先跑 §5.6 失败取证（`FAIL_ARM=weaveB`）；若失败是长提示词崩溃（`responses.json` 的
`long.ok=false`、driver rc 非 0、日志有 `CUDA error`/`EngineDeadError`），取证后走 §5.2b（E1 关的 Boot B′），
不走 §5.3；其他失败直接进第 6 节。

### 5.2b Boot B′：E1 关的探针启动（长提示词走纯 weave，仅 5.2 长提示词崩溃时执行）

仅当 5.2 在长提示词处崩溃（driver rc 非 0、`responses.json` 的 `long.ok=false`、日志出现 `CUDA error`/`EngineDeadError`
或引擎死亡）时执行；先完成 §5.6 `FAIL_ARM=weaveB` 取证。臂 `tp4-switched-s1-weave-noe1-dev.json` 继承 probe 臂，只在
`set.environment` 顶层加 `SPARK_DS41F_WEAVE_PROBE_E1=0`：探针不跑 E1 参考前向、不跑磁盘 Engram 重暂存、不设
`weave.probe_ref/tag`（`e4_slices` 照写，`e3_phases` 记 `e1_skipped`，`e3_layers` 每层照常 flush）。预期 26K token 长提示词的
8192 行 encoder-only 块在真实 weave 路径跑通并写出逐层 `e3_layers`（带 rows=8192）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-2b-noe1-boot-b.txt
rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-noe1-dev.json weaveNoE1 spark-ds41f:copy31-image-1 7 16288 1 probe </dev/null; echo "boot rc=$?"
COUNT=0
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  c=$(ssh -n $n 'docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^SPARK_DS41F_WEAVE_PROBE_E1=0"' </dev/null || true)
  c=${c:-0}
  echo "$n probe_e1=$c"
  COUNT=$(( COUNT + c ))
done
if [ "$COUNT" = 4 ]; then echo "probe E1 env gate ok"; else echo "ABORT: probe_e1 env on $COUNT of 4 nodes"; exit 9; fi
EOF
```

期望：`boot rc=0`、`boot gate ok (weaveNoE1)`、统计行同 5.2（`weave_env=20 x4 probe_env=/cache/weave-probe x4
overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`），四行 `<hostname> probe_e1=1`，末行 `probe E1 env gate ok`。
boot 失败或 env gate 失败：先跑 §5.6 失败取证（`FAIL_ARM=weaveNoE1`），再进第 6 节（不走 5.3）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-2b-noe1-driver-b.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/bootB2
BEFORE=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/bootB2/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
AFTER=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
echo "capture_before=$BEFORE capture_after=$AFTER"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/bootB2/ 2>/dev/null || true
for f in e3_layers e3_phases; do
  p=~/rt1218s1/probe/bootB2/$f.jsonl
  if [ -s "$p" ]; then echo "$f lines=$(wc -l < $p | tr -d ' ') last=$(tail -n 1 $p)"; else echo "$f missing"; fi
done
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
[ "$BEFORE" = "$AFTER" ] || { echo "ABORT: CUDA graphs recaptured during the probe"; exit 6; }
python3 - <<'PY'
import json
doc = json.load(open("/home/colin/rt1218s1/probe/bootB2/responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
PY
for f in e2_buffers e2_decode_substep e3_steps e3_layers e3_prepare_global_kv e4_slices e4_sequence; do
  p=~/rt1218s1/probe/bootB2/$f.jsonl
  [ -s "$p" ] || { echo "ABORT: missing or empty probe record $f"; exit 4; }
  echo "$f lines=$(wc -l < $p | tr -d ' ')"
done
[ ! -e ~/rt1218s1/probe/bootB2/e1_compare.jsonl ] || { echo "ABORT: e1_compare present with E1 off"; exit 4; }
[ ! -s ~/rt1218s1/probe/bootB2/e1_error.jsonl ] || { echo "ABORT: e1_error present"; cat ~/rt1218s1/probe/bootB2/e1_error.jsonl; exit 4; }
grep -q '"phase": "e1_skipped"' ~/rt1218s1/probe/bootB2/e3_phases.jsonl || { echo "ABORT: e1_skipped phase missing"; exit 4; }
echo "probe E1-off phase gate ok"
python3 - <<'PY'
import json
rows = [json.loads(line) for line in open("/home/colin/rt1218s1/probe/bootB2/e3_layers.jsonl") if line.strip()]
big = [r for r in rows if int(r.get("rows") or 0) >= 8192]
print(f"e3_layers total={len(rows)} rows>=8192={len(big)}")
for r in big:
    print(f"e3_layers 8192 slice={r.get('slice')} layer={r.get('layer')} ms={r.get('ms')} early={r.get('early')}")
by_slice = {}
for r in big:
    by_slice.setdefault(tuple(r.get("slice", [])), set()).add(int(r["layer"]))
assert by_slice, "no 8192-row e3_layers records"
assert set(range(0, 20)) <= by_slice.get((0, 20), set()), sorted(by_slice.get((0, 20), set()))
assert 20 in by_slice.get((20, 40), set()), sorted(by_slice.get((20, 40), set()))
print("probe B-prime gate ok (8192-row per-layer records complete for slice 0 and layer 20)")
PY
EOF
```

期望：`driver rc=0`，`capture_before == capture_after`，`responses_ok=True`，7 个 JSONL 行数均 >0（无 `e1_compare`），
无 `e1_error`，`e1_skipped` 在 `e3_phases.jsonl` 且 `probe E1-off phase gate ok`；`e3_layers` 里有 rows=8192 的逐层记录
（`[0,20]` 层 0–19 齐全 + `[20,40]` 层 20），打印 `probe B-prime gate ok (8192-row per-layer records complete for slice 0 and layer 20)`。
任一不符：先跑 §5.6 失败取证（`FAIL_ARM=weaveNoE1`）；若失败是长提示词崩溃（`responses.json` 的 `long.ok=false`、driver rc 非 0、
日志有 `CUDA error`/`EngineDeadError`），取证后走 §5.3 诊断启动（diag 臂也带 `SPARK_DS41F_WEAVE_PROBE_E1=0`），跳过 5.4b/5.5；
其他失败直接进第 6 节。**5.2b 通过**：拿打印出的 8192 行逐层 `e3_layers` 时间表，报告写「probe-only E1 路径是崩溃因，
真实 weave 路径 8192 行跑通」+ 逐层时间表；跳过 5.3，走 §5.4b（B′ 臂重复一次）→ §5.5 B′ 分支。

### 5.3 诊断启动（仅当 5.2b 也崩时执行）

仅当 5.2b（E1 关）仍在长提示词处崩溃（driver rc 非 0、`responses.json` 的 `long.ok=false`、日志出现 `CUDA error`/
`EngineDeadError` 或引擎死亡）时执行；先完成 §5.6 `FAIL_ARM=weaveNoE1` 取证。Boot C 改为诊断臂（`diag` 配置，label
`weaveDiag`，已带 `SPARK_DS41F_WEAVE_PROBE_E1=0` 让栈落在真实 weave 路径而不是 E1）重复同一驱动：`CUDA_LAUNCH_BLOCKING=1`
让失败报在具体内核的 launch 上，预期拿到精确到内核的报错；拿到后用 §5.6 `FAIL_ARM=weaveDiag` 取证，再按负结果进第 6 节
恢复（跳过 §5.4/§5.4b/§5.5）。时间盒 +12 分钟。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-3-diag-boot.txt
rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-diag-dev.json weaveDiag spark-ds41f:copy31-image-1 7 16288 1 probe </dev/null; echo "boot rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) cuda_launch_blocking=$(docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^CUDA_LAUNCH_BLOCKING=1") probe_e1=$(docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^SPARK_DS41F_WEAVE_PROBE_E1=0") weave_probe=$(docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe")"' </dev/null
done
EOF
```

期望：`boot rc=0`、`boot gate ok (weaveDiag)`、统计行同 5.2（`weave_env=20 x4 probe_env=/cache/weave-probe x4
overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`），四行 `<hostname> cuda_launch_blocking=1 probe_e1=1 weave_probe=1`。
boot 失败：先跑 §5.6 失败取证（`FAIL_ARM=weaveDiag`），再进第 6 节，不再启动。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-3-diag-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/diag
BEFORE=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/diag/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
AFTER=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
echo "capture_before=$BEFORE capture_after=$AFTER"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/diag/ 2>/dev/null || true
for f in e3_layers e3_phases; do
  p=~/rt1218s1/probe/diag/$f.jsonl
  if [ -s "$p" ]; then echo "$f lines=$(wc -l < $p | tr -d ' ') last=$(tail -n 1 $p)"; else echo "$f missing"; fi
done
echo "diag done rc=$DRIVER_RC (expected non-zero with the kernel that failed)"
EOF
```

期望：重复同一崩溃，但 `CUDA_LAUNCH_BLOCKING=1` 把报错对到具体内核的 launch（worker 日志 Python 栈 + `first-error`
取证）；记录 `driver rc`、`e3_layers` 行数/末行（缺哪层）、`e3_phases` 末行与四节点容器日志。跑完先做 §5.6
`FAIL_ARM=weaveDiag`，再进第 6 节恢复并汇报；若驱动意外 rc=0，也记录结果后进第 6 节按未解决/异常汇报
（不伪造 report PASS）。不在本分支跑 §5.4/§5.4b/§5.5。

### 5.4 Boot C：探针第二次启动（E2 重复，仅 5.2 通过时）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-4-probe-boot-c.txt
rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-probe-dev.json weaveC spark-ds41f:copy31-image-1 7 16288 1 probe </dev/null; echo "boot rc=$?"
EOF
```

期望：同 5.2；`boot gate ok (weaveC)`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-4-probe-driver-c.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/bootC
BEFORE=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/bootC/responses.json </dev/null; echo "driver rc=$?"
AFTER=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
echo "capture_before=$BEFORE capture_after=$AFTER"
[ "$BEFORE" = "$AFTER" ] || { echo "ABORT: CUDA graphs recaptured during the repeat probe"; exit 6; }
python3 - <<'PY'
import json
doc = json.load(open("/home/colin/rt1218s1/probe/bootC/responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
PY
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/bootC/
for f in e1_compare e2_buffers e2_decode_substep e3_steps e3_layers e3_prepare_global_kv e4_slices e4_sequence; do
  p=~/rt1218s1/probe/bootC/$f.jsonl
  [ -s "$p" ] || { echo "ABORT: missing or empty probe record $f"; exit 4; }
  echo "$f lines=$(wc -l < $p | tr -d ' ')"
done
[ ! -s ~/rt1218s1/probe/bootC/e1_error.jsonl ] || { echo "ABORT: e1_error present"; cat ~/rt1218s1/probe/bootC/e1_error.jsonl; exit 4; }
echo "probe C gate ok"
EOF
```

期望：同 5.2；`probe C gate ok`。任一不符：先跑 §5.6 失败取证（`FAIL_ARM=weaveC`），再走第 6 节。

### 5.4b Boot C′：E1 关探针第二次启动（B′ 分支重复，仅 5.2b 通过时执行）

仅在 5.2b 通过（E1 崩·B′ 过分支）时执行；用 `noe1` 臂重复一次，验证 E1 关的纯 weave 路径与 E2 可重复。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-4b-noe1-boot-c.txt
rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-noe1-dev.json weaveNoE1C spark-ds41f:copy31-image-1 7 16288 1 probe </dev/null; echo "boot rc=$?"
COUNT=0
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  c=$(ssh -n $n 'docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^SPARK_DS41F_WEAVE_PROBE_E1=0"' </dev/null || true)
  c=${c:-0}
  echo "$n probe_e1=$c"
  COUNT=$(( COUNT + c ))
done
if [ "$COUNT" = 4 ]; then echo "probe E1 env gate ok"; else echo "ABORT: probe_e1 env on $COUNT of 4 nodes"; exit 9; fi
EOF
```

期望：同 5.2b；`boot gate ok (weaveNoE1C)`，四行 `probe_e1=1`，`probe E1 env gate ok`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-4b-noe1-driver-c.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/bootC2
BEFORE=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/bootC2/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
AFTER=$(docker logs spark-ds41f 2>&1 | grep -c 'Capturing CUDA graphs' || true)
echo "capture_before=$BEFORE capture_after=$AFTER"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/bootC2/ 2>/dev/null || true
for f in e3_layers e3_phases; do
  p=~/rt1218s1/probe/bootC2/$f.jsonl
  if [ -s "$p" ]; then echo "$f lines=$(wc -l < $p | tr -d ' ') last=$(tail -n 1 $p)"; else echo "$f missing"; fi
done
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
[ "$BEFORE" = "$AFTER" ] || { echo "ABORT: CUDA graphs recaptured during the probe"; exit 6; }
python3 - <<'PY'
import json
doc = json.load(open("/home/colin/rt1218s1/probe/bootC2/responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
PY
for f in e2_buffers e2_decode_substep e3_steps e3_layers e3_prepare_global_kv e4_slices e4_sequence; do
  p=~/rt1218s1/probe/bootC2/$f.jsonl
  [ -s "$p" ] || { echo "ABORT: missing or empty probe record $f"; exit 4; }
  echo "$f lines=$(wc -l < $p | tr -d ' ')"
done
[ ! -e ~/rt1218s1/probe/bootC2/e1_compare.jsonl ] || { echo "ABORT: e1_compare present with E1 off"; exit 4; }
[ ! -s ~/rt1218s1/probe/bootC2/e1_error.jsonl ] || { echo "ABORT: e1_error present"; cat ~/rt1218s1/probe/bootC2/e1_error.jsonl; exit 4; }
grep -q '"phase": "e1_skipped"' ~/rt1218s1/probe/bootC2/e3_phases.jsonl || { echo "ABORT: e1_skipped phase missing"; exit 4; }
echo "probe C-prime gate ok"
EOF
```

期望：同 5.2b（7 个 JSONL、无 `e1_compare`、无 `e1_error`、`e1_skipped`），末行 `probe C-prime gate ok`。
任一不符：先跑 §5.6 失败取证（`FAIL_ARM=weaveNoE1C`），再走第 6 节。

### 5.5 探针报告（E1–E4，按分支）

**正常分支（5.2 通过）**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-5-report.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_report.py ~/rt1218s1/probe/control/responses.json ~/rt1218s1/probe/bootB ~/rt1218s1/probe/bootC </dev/null; echo "report rc=$?"
EOF
```

期望：`report rc=0`，末行 `weave probe report: PASS`；输出含 E1 `encoder_only` 与 `final` 的 PASS、E2 的
`slice -> decode -> slice` / 共享缓冲覆盖 / 私有 clone 不变 / control vs weave / weave vs repeat 响应相同、
E3 的每层汇总 / `prepare_global_kv`(8192) / weave slice 与 weave decode 子步毫秒、E4 的 eager 切片 / 地址分离 /
FULL decode 子步。`report rc` 非 0：走第 6 节恢复并汇报（把 `5-5-report.txt` 全部抄进汇报）。

**B′ 分支（5.2b 通过，E1 关）**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-5-report-noe1.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_report.py ~/rt1218s1/probe/control/responses.json ~/rt1218s1/probe/bootB2 ~/rt1218s1/probe/bootC2 </dev/null; echo "report rc=$?"
EOF
```

期望：`report rc=0`，末行 `weave probe report: PASS`；输出含 `INFO E1 skipped (SPARK_DS41F_WEAVE_PROBE_E1=0)`、
E2 的 `slice -> decode -> slice` / 共享缓冲覆盖 / 私有 clone 不变 / control vs weave / weave vs repeat 响应相同、
E3 的 `INFO E3 8192-row per-layer ...` 逐层毫秒表与 `prepare_global_kv`(8192)、E4 的 eager 切片 / 地址分离 /
FULL decode 子步。**最终汇报与回执必须写**「probe-only E1 路径是崩溃因，真实 weave 路径 8192 行跑通」并附 8192 行
逐层毫秒表。`report rc` 非 0：走第 6 节恢复并汇报（把 `5-5-report-noe1.txt` 全部抄进汇报）。

### 5.6 失败取证（任何启动门/驱动/引擎失败，先进这里，再进第 6 节）

把下面 `FAIL_ARM=weaveB` 换成失败那次启动的 label（`controlA` / `weaveB` / `weaveNoE1` / `weaveNoE1C` / `weaveC` /
`weaveDiag`；5.2b 用 `weaveNoE1`）。**必须在第 6 节
`cluster stop` / `docker rm -f` 之前运行**：旧容器还在，四节点 `docker logs spark-ds41f` 可读；`§6` 之后旧日志丢失。
四节点各写 `~/rt1218s1/failed-<arm>-$(hostname).log` 并 `docker cp spark-ds41f:/tmp`（若有 core dump/临时文件一并取），
再在头节点汇总四份日志，从每份日志抽第一处 `Traceback`/`CUDA error`/`Xid` 前后各 40 行到
`~/rt1218s1/failed-<arm>-first-error.txt`。§6 恢复完成后再按 §7 把 `failed-*` scp 回本机。

```sh
FAIL_ARM=weaveB
ssh sparkeb1a "FAIL_ARM=$FAIL_ARM bash -s" <<'EOF' | tee ~/rt1218s1/5-6-failed-$FAIL_ARM.txt
set -u
mkdir -p ~/rt1218s1
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n "$n" "FAIL_ARM=$FAIL_ARM bash -c 'mkdir -p ~/rt1218s1; H=\$(hostname); docker logs spark-ds41f > ~/rt1218s1/failed-\$FAIL_ARM-\$H.log 2>&1 || true; docker cp spark-ds41f:/tmp ~/rt1218s1/failed-\$FAIL_ARM-tmp-\$H >/dev/null 2>&1 || true; ls -l ~/rt1218s1/failed-\$FAIL_ARM-* 2>/dev/null || true'" </dev/null
done
for n in spark-141e spark-a89f spark-2fe7; do
  H=$(ssh -n "$n" hostname </dev/null)
  scp -q "$n:rt1218s1/failed-$FAIL_ARM-$H.log" ~/rt1218s1/ </dev/null || true
  scp -r -q "$n:rt1218s1/failed-$FAIL_ARM-tmp-$H" ~/rt1218s1/ </dev/null || true
done
: > ~/rt1218s1/failed-$FAIL_ARM-first-error.txt
for h in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  f=~/rt1218s1/failed-$FAIL_ARM-$h.log
  if [ ! -s "$f" ]; then
    echo "===== $h missing/empty =====" >> ~/rt1218s1/failed-$FAIL_ARM-first-error.txt
    continue
  fi
  first=$(grep -n -m1 -E 'Traceback|CUDA error|Xid' "$f" | cut -d: -f1 || true)
  echo "===== $h lines=$(wc -l < "$f") first=${first:-none} =====" >> ~/rt1218s1/failed-$FAIL_ARM-first-error.txt
  if [ -n "${first:-}" ]; then
    lo=$(( first > 40 ? first - 40 : 1 ))
    hi=$(( first + 40 ))
    sed -n "${lo},${hi}p" "$f" >> ~/rt1218s1/failed-$FAIL_ARM-first-error.txt
  else
    tail -80 "$f" >> ~/rt1218s1/failed-$FAIL_ARM-first-error.txt
  fi
done
ls -l ~/rt1218s1/failed-$FAIL_ARM-* 2>/dev/null || true
sed -n '1,200p' ~/rt1218s1/failed-$FAIL_ARM-first-error.txt
EOF
```

期望：四节点各一行 `failed-<arm>-<hostname>.log`（可能还有 `failed-<arm>-tmp-<hostname>/`），头节点
`failed-<arm>-first-error.txt` 每个节点一段（`first=<line>`；没有关键行则给该节点最后 80 行），终端打印前 200 行。
取证失败/某节点容器已不存在：照实记录 `missing/empty`，不要为了取证重启或修复节点，继续第 6 节。

## 6. 恢复生产（硬门失败/超线/窗口结束都走这里）

若本次由启动门/驱动/引擎死亡触发：**确认已先跑 §5.6 失败取证**（`FAIL_ARM=<失败标签>`）；未跑先回去跑完再执行本节
（`cluster stop` 会停掉旧容器）。把四节点检出回到 `PROD_SHA`（`~/rt1218s1/prod-sha.txt`），从 `config/cluster.json` 启动，核对四节点一致。窗口臂的
实验目录在 `PROD_SHA` 里不存在，所以恢复命令全部内联。探针输出是容器内 root 写的，宿主 `rm -rf` 对 root 属主文件会
失败；旧容器已被 `cluster stop` 停掉、又被 `docker rm -f` 删除，`docker exec` 只能打在恢复后正在运行的新容器（同一
`/cache:rw` 挂载，容器内 root 可删），所以清理固定放在 `cluster start` 与 `doctor --live` 之后：先宿主 `rm -rf`，
失败则容器内 `rm -rf`，最后校验宿主路径已消失。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/6-restore.txt
set -e
PROD_SHA=$(cat ~/rt1218s1/prod-sha.txt)
cd ~/nvmodels/spark-ds41f
ACTIVE=$(cat ~/rt1218s1/active-arm.txt 2>/dev/null || echo "")
[ -n "$ACTIVE" ] && ./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git checkout -q --detach $PROD_SHA; git branch -D site/s1-weave >/dev/null 2>&1 || true; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'docker rm -f spark-ds41f >/dev/null 2>&1 || true' </dev/null
done
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "start rc=$?"
sleep 45
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) image=$(docker inspect spark-ds41f --format "{{.Config.Image}} {{.Image}}" 2>/dev/null) profile=$(docker inspect spark-ds41f --format "{{index .Config.Labels \"spark.cluster-config\"}}" 2>/dev/null) running=$(docker inspect spark-ds41f --format "{{.State.Running}}" 2>/dev/null)"; docker logs spark-ds41f 2>&1 | grep -c "reused=True"' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"'
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; echo "doctor-live rc=$?"
if ! rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe; then
  docker exec spark-ds41f rm -rf /cache/weave-probe
fi
test ! -e ~/nvmodels/spark-ds41f/cache/weave-probe && echo "weave-probe removed" || { echo "ABORT: weave-probe remains"; exit 6; }
EOF
```

期望：四节点 HEAD=`PROD_SHA`、`dirty=0`；容器镜像 `spark-ds41f:copy31-image-1` 且四节点同一个 image id；profile
`config/cluster.json`；`running=true`；Engram `reused=True` 8 行、`written_bytes=0`；health 200、root 1214；
`doctor-live rc=0`。任何一项不符：escalation 报协调员，不自行改。

## 7. 收尾（恢复之后）

- hold：`HOLD_END=keep` 时改写 `~/spark-hold.json` 的 rule/note 说明生产已恢复、窗口关闭（保留心跳进程）；`HOLD_END=remove`
  时先停 `hold.py`（按 PID `kill`，不用 `pkill -f` 匹配 ssh 自身），再删除 `~/spark-hold.json`。
- 取回证据到本机（只在恢复后）：本机 `~/rt1218s1/` 已有各 `ssh … | tee` 回执；再从 head 取回
  `~/rt1218s1/probe/`（control/bootB/bootB2/bootC/bootC2/diag 的 responses 与 JSONL）与 `5-5-report.txt` / `5-5-report-noe1.txt`
  （如未 tee 在本机则由协调员决定哪些进仓库）。
  若跑过失败取证，再执行 `scp -r sparkeb1a:rt1218s1/failed-\* ~/rt1218s1/ </dev/null`（§6 之后；取回四节点容器日志、
  `failed-<arm>-tmp-*` 与 `failed-<arm>-first-error.txt`）。
- 记下 `dsv41-watchdog.service` 状态，汇报里带四节点的最终状态。

## 8. 预先授权（哪些不需要中途停下）

- 第 1 节全部只读预检、1.4 打 bundle、2.2 写 hold、3.x 经 git bundle 中继并检出 `WINDOW_SHA`。
- 4.1 节点上离线doctor/render（只读）；5.1–5.4（含 5.2b/5.4b 的 E1 关分支与 5.3 崩溃分支诊断启动）最多四次 `cluster start --replace --apply`、驱动 HTTP 请求、收集探针
  JSONL；§5.6 失败取证（四节点 `docker logs spark-ds41f` 重定向、`docker cp spark-ds41f:/tmp`、`scp` 回收到头节点）；
  清空/重建 `~/nvmodels/spark-ds41f/cache/weave-probe`；第 6 节恢复生产与清理该探针缓存目录（含在恢复后的运行容器里 `docker exec spark-ds41f rm -rf /cache/weave-probe` 删 root 属主文件，无需逐轮再授权）；第 7 节收尾（按 `HOLD_END`）与 `failed-*` scp 回本机。
- 未列出的写操作（改文件、commit、push、sync、删 `.packed`、改配置）都不授权；遇到一律停下问协调员。

## 9. sudo 表

本窗口**没有 sudo 命令**。若某个需 sudo 的动作被派工提到，降级为不带 sudo 并报告；若工具因权限失败，停下问协调员，
不自行加 sudo。

## 10. 时间表（分钟；硬线默认 `WINDOW_HARD_MIN=120`，可调）

| 节 | 步骤 | 预计分钟 | 超时线（轮次 × 10 s） | 累计 |
| --- | --- | ---: | --- | ---: |
| 1 | 预检与打包 | 4 | — | 4 |
| 2 | hold 与停产 | 2 | 12 轮在途门 | 6 |
| 3 | 中继与检出 | 2 | — | 8 |
| 4 | dev 挂载医生/render 核对 | 2 | — | 10 |
| 5.1 | control 启动 + 驱动 | 10 | — | 20 |
| 5.2 | probe B 启动 + 驱动 + 收集 | 20 | — | 40 |
| 5.2b | E1 关 probe B′ 启动 + 驱动 + 收集（仅 5.2 长提示词崩时；抄 5.2） | 20 | — | 60（B′ 分支） |
| 5.3 | 诊断启动（仅当 5.2b 也崩时执行；跳过 5.4/5.4b/5.5） | 12 | — | 72（B′ 也崩分支） |
| 5.4 | probe C 启动 + 驱动 + 收集（5.2 通过时；抄 5.2） | 20 | — | 60（正常分支） |
| 5.4b | E1 关 probe C′ 启动 + 驱动 + 收集（5.2b 通过时；抄 5.2b） | 20 | — | 80（B′ 分支） |
| 5.5 | 探针报告（正常或 B′ 分支） | 2 | — | 62（正常）/ 82（B′ 分支） |
| 6-7 | 恢复生产与收尾 | 10 | — | 72（正常）/ 92（B′ 分支）/ 82（B′ 也崩分支） |

预计全程：正常分支（5.2 通过，5.4+5.5）72 分钟（1h12m）；E1 崩·B′ 过分支（5.2+5.2b+5.4b+5.5，跳过 5.3/5.4）92 分钟；
B′ 也崩分支（5.2+5.2b+5.3 诊断，跳过 5.4/5.4b/5.5）82 分钟；表列分钟合计 124（各分支按行取用）。
硬线 120 分钟。到硬线或任一 "开始前 left<25" 规则触发，跳到第 6 节。

## 11. 只有窗口能答

- E1：真实 8192 行 encoder-only 块与 final 块（CED 压缩 + aux 层 37–39）上，单次 `forward` 与切点 20 两片
  `forward_prefill_slice` 的 hidden states/aux 是否逐位相同（`e1_compare`）；SP（T≥205）、`wait_sinkhorn`、l2_prefetch 边界是否安全。
- E2：片间插入真实 4 路 FULL graph + DSpark decode 子步后，prefill 输出仍逐位相同且 greedy 响应与同日对照/重复启动一致；
  共享 `InputBuffers`/builder 元数据/`slot_mappings` 被 decode 覆盖而私有 clone 不变；探针 `e2_decode_substep` 的
  采样 token 与占位是否按序。
- E3：0–9 / 10–19 / 20–29 / 30–39 每层 CUDA 毫秒、层 20 `prepare_global_kv`(8192 行) 毫秒、weave slice 与 weave decode
  （FULL）子步毫秒，用于选后续切点数。
- E1 关（5.2b）：8192 行 encoder-only 块在纯 weave 路径（无 E1 参考前向/磁盘 Engram 重暂存）是否跑通，`e3_layers` 每层
  （rows=8192）毫秒与 `e3_phases` 的 `e1_skipped`；据此判定 probe-only E1 路径是崩溃因还是 weave 自身也崩。
- E4：weave slice 是否 eager（NONE）、decode 子步是否 FULL、全程 `Capturing CUDA graphs` 计数不变（无重捕获）、
  `layer_progress` 存在且不悬挂、`late_admission=True` 下 weave 序列完整。
- 恢复后四节点状态、Engram `reused=True` 8 行、health/models、`doctor --live`。

## 12. 回执落盘

- 本机 `~/rt1218s1/`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、`2-watchdog`、
  `2-hold`、`2-stop`、`3-relay`、`4-mount-check`、`5-1-control-boot`、`5-1-control-driver`、`5-2-probe-boot-b`、
  `5-2-probe-driver-b`、`5-2b-noe1-boot-b`（崩溃分支）、`5-2b-noe1-driver-b`（崩溃分支）、`5-3-diag-boot`（5.2b 也崩分支）、
  `5-3-diag-driver`（5.2b 也崩分支）、`5-4-probe-boot-c`（正常分支）、`5-4-probe-driver-c`（正常分支）、
  `5-4b-noe1-boot-c`（B′ 分支）、`5-4b-noe1-driver-c`（B′ 分支）、`5-5-report`（正常分支）、
  `5-5-report-noe1`（B′ 分支）、`5-6-failed-<arm>`（若失败）、`6-restore`。
- 头节点 `~/rt1218s1/`：`active-arm.txt`、`prod-sha.txt`、`nodes-head.txt`、`hold.py`、`boot-controlA.txt`、
  `boot-weaveB.txt`、`boot-weaveNoE1.txt`、`boot-weaveNoE1C.txt`、`boot-weaveC.txt`、`boot-weaveDiag.txt`、
  `probe/control/responses.json`、`probe/bootB/{responses.json,*.jsonl}`、`probe/bootB2/{responses.json,*.jsonl}`、
  `probe/bootC/{responses.json,*.jsonl}`、`probe/bootC2/{responses.json,*.jsonl}`、`probe/diag/{responses.json,*.jsonl}`、
  `failed-<arm>-spark-*.log`、`failed-<arm>-first-error.txt`（若失败取证）。
