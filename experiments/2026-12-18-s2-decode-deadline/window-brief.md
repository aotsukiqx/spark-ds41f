# 窗口任务书：解码侧 S2 DecodeDeadline 候选筛选（spark-eb1a；只筛不升）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-18-s2-decode-deadline/`。模型行：
`--agent omp --model local1api/deepseek-chat --effort high`。结构照 `experiments/2026-12-18-decode-d1-d2-prep/window-brief.md`。
集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**跑什么**：生产现在是 `spark-ds41f:copy31-image-1`（vLLM 0001..0876，748 补丁；1214 权重；`config/cluster.json` 的
`tp4-switched-eb1a`，七个 copy31 开关全开，`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`，阈值 16,288）。本窗口只筛一个候选
（S2 DecodeDeadline 同一镜像），**不做 promotion 提交，不 push，不碰权重**：

| 臂 | 配置文件 | 镜像 | 与谁只差什么 |
| --- | --- | --- | --- |
| 同日对照 `control` | `experiments/2026-12-18-s2-decode-deadline/tp4-switched-control-dev.json` | `spark-ds41f:copy31-image-1` | 此刻生产 + `VLLM_SERVER_DEV_MODE=1`；无 deadline 变量 |
| S2 DecodeDeadline | `experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline-dev.json` | `spark-ds41f:s2-deadline-2` | 对对照只差新镜像和两个环境变量：vLLM 0882（调度器可选 DecodeDeadline：最老可运行解码请求的 slack ≤ 0 时把该 step 的投机草稿行压到零；2026-12-18 修复：裁行改为新建列表 `request.spec_token_ids = request.spec_token_ids[:1]`、不原地改异步共享的占位列表，补 `test_decode_deadline_trim_does_not_rewrite_a_pending_sink_step`），vLLM 0001..0882，749 补丁，patch head `8061a5eecb925457b7ca5fa2c76ba3f58ed5bd96`，tree `fa01b1313804423a701174874db129ac28449f89`；`SPARK_DS41F_DECODE_DEADLINE_MS=96`、`SPARK_DS41F_DECODE_DEADLINE_GUARD_MS=6` |

**突发负载**：`scripts/burst_make_replay.py` 生成四条长提示词（170k / 262k / 322k / 267k token 目标，2026-12-16/17
窗口同形）；`scripts/burst_replay.py` 在头节点对 `127.0.0.1:8000` 起四路解码（每路 `max_tokens=6000`，temperature 0），
8 秒后依次发四条长提示词、间隔 10 秒，全程 1 秒采样 `/metrics`，并取容器 `engine.log` 与 `requests.jsonl`。每个臂启动两次，
每次：启动门 + 六次确定性（11 分钟）+ 一次突发重放（约 4-5 分钟）。

**三道判法**（中间带写死，窗口 worker 不现定）：

1. **启动门**（`scripts/boot-arm.sh` / `boot-gate.sh`）：每次启动四节点必须 `reused_true=8 written_zero=8 written_positive=0
   reused_false=0`，模型 `/hub/DeepSeek-V4.1-Flash-1214`，镜像 tag 与四节点同一个 image id，profile 标签等于臂路径，命令带
   `--long-prefill-token-threshold 16288` 和 `--max-num-batched-tokens 16384`，环境带 7 条 copy31 开关、
   `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`、1 条 dev 行，以及 deadline 值（control 无 deadline/guard 变量，即
   `deadline_env=none guard_env=none`；候选 `deadline_env=96 guard_env=6`）。
2. **确定性硬门**：每个臂两次启动各六次（两条 `sonar_determinism.py` 各两次 + 两条 `token_determinism_text.py --tokens 192
   --long-lines 700 --wide`）；同一臂两次启动之间 `det_compare.py` rc=0；**候选与同日对照逐字段相同**（`scripts/det_same.py`
   rc=0：六个 run 的 `identical`、`tokens` 和四个摘要）。S2 只压草稿行、不改采样路径；deadline 用墙钟判定，草稿行数可能在
   启动间不同，所以确定性门（控制在 T=0 下逐位相同）是这一点的判据。任何 `identical=False` / `tokens≠192` / 摘要不同即停下恢复。
3. **突发门**（`scripts/burst_gate.py`，同日对照对候选，两对启动取平均；缺一次启动只按剩下的一对判并写明）：
   指标从 `prometheus-1s.jsonl`（`num_requests_running > 4` 的挤占期间每路生成 tok/s；全程每路平均）和 `requests.jsonl`
   （最长长提示词墙钟秒）算；`engine.log` 缺失/空或任何请求错误直接 FAIL。

| 指标 | 过 | 停（报协调员，等裁定） | 不过（回滚） |
| --- | --- | --- | --- |
| `under_per_stream`（挤占期间每路出字，tok/s） | ≥ +20.0 % | 0.0 % 到 +20.0 % | < 0.0 % |
| `longest_prompt_s`（最长长提示词耗时，秒） | ≤ +10.0 % | +10.0 % 到 +15.0 % | > +15.0 % |
| `overall_per_stream`（全程每路平均出字，tok/s） | ≥ −2.0 % | −5.0 % 到 −2.0 % | < −5.0 % |

   带的来源（12-17 突发窗口 `run-1217` 与倒序 `run-1217-rev` 的同档位重复差）：同档 8192 两次每路出字 6.88 / 6.93（+0.7 %）、
   最长提示词 105.66 / 105.27 秒（−0.4 %）、全程平均 19.82 / 19.72（−0.5 %）；换档位（4096 / 2048）挤占期间出字
   +49 % / +109 %、最长提示词 +33 % / +71 %。因此 +20 % 的过线明显高于重复噪声、又低于换档位可得的量级；回滚线贴在噪声两侧。
   **预期风险**：12-17 回执里 8192 档挤占期间步长约 340 ms（p50，p90 510 ms），参考目标 96 ms + 6 ms 保护在每一步挤占都会
   过期，所以这一轮测的是「每步都压零草稿」的极端档；若失败，下一轮只换 env 目标值即可（不用重建镜像）。

**出口判据**：全部启动门/镜像门/构建门/确定性硬门过、`burst_gate.py` 打印 `PASS` 并跑完 4 次启动（两臂各两次）→
恢复生产（第 6 节）→ 收尾（第 7 节）→ 汇报。`STOP`：停在那一步，用 `escalation` 把整段输出发协调员，保持服务不动等裁定；
不继续。`FAIL`、任何硬门失败、任何超时线、`WINDOW_HARD_MIN` 硬线：走第 6 节恢复生产并核对，再汇报。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/s2-decode-deadline-prep` 已推到 fork，`WINDOW_SHA` 是它的完整
40 位；执行前由协调员确认 hold 在；业主给定 `WINDOW_HARD_MIN` 与 `HOLD_END`。本窗口**按设计没有 sudo**（第 9 节）；派工
没列到的 sudo 一律降级为不带 sudo 并报告。本窗口**不跑发布测试门**：没有新增测试文件，`config/release-tests.json` 175 个
gate 文件不变（新调度器测试加在 `tests/v1/core/test_prefill_yield.py`，已在 gate 里）。

**节点与别名**。四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（`spark-a89f`，rank 1）、
`spark2fe7`（`spark-2fe7`，rank 2）、`spark141e`（`spark-141e`，rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`。
头节点上循环用主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`；每个节点检出 `~/nvmodels/spark-ds41f`，容器名
`spark-ds41f`，API 在头节点 8000 端口。

**留痕**分两处，同名不同机：本机 `~/rt1218s2/`（新目录）：每个 `ssh … | tee ~/rt1218s2/N-名字.txt` 的输出，`tee` 在本机执行。
头节点的 `~/rt1218s2/`：构建日志与 rc、镜像标签、启动回执、确定性文件、突发重放目录，都在检出之外。T+0 是你开始第 1 步的
时刻；`T0` 是第 1 步记下的 epoch 秒。

头节点登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`）；远端循环里的 ssh 加
`-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、`python3 …`、`bash …`、
远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否结束只看它的 `rc=` 行，不看 `pgrep`**。

## 0. 硬规则

- 不改补丁、不改仓库里的任何文件、不 `git commit`（`build prepare --lock` 若改写了文件就停下，见 4.1）、不向 `origin`
  或 `fork` push、不 `cluster sync`、不 `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`、不直接 `docker build`
  （只用 `build image --apply`）。
- **绝不探测 `POST /collective_rpc`**；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停并恢复**（任一条成立：跳到第 6 节恢复生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 构建三步任何一步 rc 不是 0（4.1 的网络重试除外），或 4.1 的 prepare 门、4.4 的镜像门任何一样不过；
  3. 任何一次启动后的启动门（`boot-arm.sh`）退出非 0，或启动日志出现 `KernelNotPreparedError`；
  4. 确定性硬门不过：`det-compare rc` 不是 0、`det-same rc` 不是 0，或六次里有 `identical=False` / `tokens≠192`；
  5. 突发重放 rc 不是 0（请求错误/不完整），或突发门打印 `FAIL`（rc=1），或读不出重放记录（rc=2）；
  6. 任何一步超过第 10 节表里的超时线；
  7. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 6 节，就跳到第 6 节；任何一步开始前 `left = WINDOW_HARD_MIN - 已用分钟 < 40`
     就不再发新启动，跳到第 6 节（跳过的启动在汇报里单列）。
- **停在那一步等裁定**（不发新请求，不恢复；用 `escalation` 报协调员）：突发门打印 `STOP`（rc=3）；协调员裁定后继续或恢复。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/s2-decode-deadline-prep 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-240}"
HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后先停心跳再撤除 hold）}"
mkdir -p ~/rt1218s2
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee ~/rt1218s2/0-dispatch.txt
wait_rc() { for i in $(seq 1 "$2"); do out=$(ssh -n sparkeb1a "cat $3 2>/dev/null" </dev/null 2>/dev/null) || out=""
  [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }; sleep 10; done; echo "TIMEOUT: no rc line in $3 after $2 polls"; return 1; }
```

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1218s2/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1218s2/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/1-precheck.txt
mkdir -p ~/rt1218s2
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls -l --time-style=+%FT%TZ ~/nvmodels/DeepSeek-V4.1-Flash-1214/engram-layer*-tp4-rank*.packed 2>/dev/null | wc -l; docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -E "^SPARK_DS41F_(COPY_|C1_CONCAVE|UNCLAMP_DEAD|MARGINAL_TAU|PREFILL_CHUNK_TIER)|^SPARK_DS41F_DECODE_DEADLINE|^VLLM_SERVER_DEV_MODE" | sort | tr "\n" " "; echo' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n" </dev/null
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n" </dev/null
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"' </dev/null
curl -sf --max-time 10 localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]" || echo "metrics unreadable"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py|[t]oken_determinism_text|[r]elease_test_runner" || echo "$(hostname) no probe process"' </dev/null; done
df -h ~ | tail -1
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 在（由协调员确认）；不在：问协调员后再按 2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`，且 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` 是它的祖先（1.3b 判） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:copy31-image-1` |
| 镜像 tag 与 ID | `spark-ds41f:copy31-image-1`，`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`；`running true` |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| Engram 目录 | 每节点恰好两个 `.packed` 文件（layer 1/14 × 该节点 rank） |
| 环境变量 | 七条 copy31 开关、`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`、无 `SPARK_DS41F_DECODE_DEADLINE_*`、无 `VLLM_SERVER_DEV_MODE` |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1218s2/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1218s2/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1218s2/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a "$SHA" </dev/null || { echo "ABORT: production HEAD $SHA is not a descendant of 5fce41e4b"; exit 5; }
echo "$SHA" > ~/rt1218s2/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，最后一行 `prod_sha=<40 位>`。退出 3/4/5：停，问协调员。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

`pack_window_commit` 从 fork 取分支、核对 tip 与 WINDOW_SHA、确认从 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` 可达，打包成
`/tmp/s2-decode-deadline.bundle`，并对 WINDOW_SHA 上的关键文件逐个核对 sha256（空输入 sha256 的守卫先拦）。

```sh
E=experiments/2026-12-18-s2-decode-deadline
pack_window_commit() {
  git fetch fork +aotsukiqx/s2-decode-deadline-prep:refs/s2-deadline/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/s2-deadline/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/s2-deadline/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a refs/s2-deadline/head || { git update-ref -d refs/s2-deadline/head; echo "the relay tip does not descend from 5fce41e4b"; return 1; }
  echo "commits over 5fce41e4b: $(git rev-list --count 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/s2-deadline/head)"
  git bundle create /tmp/s2-decode-deadline.bundle 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/s2-deadline/head || { git update-ref -d refs/s2-deadline/head; return 1; }
  git update-ref -d refs/s2-deadline/head
  bundle_head=$(git bundle list-heads /tmp/s2-decode-deadline.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_DETSAME=$(git show "$WINDOW_SHA:$E/scripts/det_same.py" | shasum -a 256 | cut -c1-64)
  H_BURSTGATE=$(git show "$WINDOW_SHA:$E/scripts/burst_gate.py" | shasum -a 256 | cut -c1-64)
  H_BURSTMAKE=$(git show "$WINDOW_SHA:$E/scripts/burst_make_replay.py" | shasum -a 256 | cut -c1-64)
  H_BURSTREPLAY=$(git show "$WINDOW_SHA:$E/scripts/burst_replay.py" | shasum -a 256 | cut -c1-64)
  H_STEP=$(git show "$WINDOW_SHA:$E/scripts/run-step.sh" | shasum -a 256 | cut -c1-64)
  H_LOCK=$(git show "$WINDOW_SHA:$E/upstreams.lock.json" | shasum -a 256 | cut -c1-64)
  H_CTRL=$(git show "$WINDOW_SHA:$E/tp4-switched-control-dev.json" | shasum -a 256 | cut -c1-64)
  H_ARM=$(git show "$WINDOW_SHA:$E/tp4-switched-s2-deadline-dev.json" | shasum -a 256 | cut -c1-64)
  H_ARM0=$(git show "$WINDOW_SHA:$E/tp4-switched-s2-deadline.json" | shasum -a 256 | cut -c1-64)
  H_SRC=$(git show "$WINDOW_SHA:$E/source.json" | shasum -a 256 | cut -c1-64)
  H_PATCH=$(git show "$WINDOW_SHA:$E/vllm/0882-decode-deadline-cap-draft-rows.patch" | shasum -a 256 | cut -c1-64)
  H_SERIES=$(git show "$WINDOW_SHA:$E/vllm/series" | shasum -a 256 | cut -c1-64)
  case "$H_BOOT $H_GATE $H_DETSAME $H_BURSTGATE $H_BURSTMAKE $H_BURSTREPLAY $H_STEP $H_LOCK $H_CTRL $H_ARM $H_ARM0 $H_SRC $H_PATCH $H_SERIES" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_BOOT" = 599c30cbb21d4714fda90a4c574b968c82f1846c2e452604e78ccfdcd3584ab3 ] || { echo "boot-arm.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_BOOT)"; return 1; }
  [ "$H_GATE" = 44e7ff5bfed0c84cdb74bd55f9e6fb8008703d033d437d9dbb03607860a45d34 ] || { echo "boot-gate.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_GATE)"; return 1; }
  [ "$H_DETSAME" = 7d8e4a8fc475b36d008457fded8ab0e71aa9d1fcd3d36a312da0f07f8be92d64 ] || { echo "det_same.py at WINDOW_SHA is not the script this brief checked (sha256 $H_DETSAME)"; return 1; }
  [ "$H_BURSTGATE" = 57fd37dd3c534adefa65283c95fdff5dfa9f533bf2e2b11b1b37b9569753d8da ] || { echo "burst_gate.py at WINDOW_SHA is not the script this brief checked (sha256 $H_BURSTGATE)"; return 1; }
  [ "$H_BURSTMAKE" = d694345739d4ba15372155d56bda864df73136a193ba2d6434ffb9cea2aeff68 ] || { echo "burst_make_replay.py at WINDOW_SHA is not the script this brief checked (sha256 $H_BURSTMAKE)"; return 1; }
  [ "$H_BURSTREPLAY" = b90f5b854d0fb26300a1f557dad70826077b5b363bc3c93119553b746a719b73 ] || { echo "burst_replay.py at WINDOW_SHA is not the script this brief checked (sha256 $H_BURSTREPLAY)"; return 1; }
  [ "$H_STEP" = 8f300f45c10063e630fa041189e328821bccced3a36a8cee13bdb4c27f7e0329 ] || { echo "run-step.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_STEP)"; return 1; }
  [ "$H_LOCK" = 74b6e05fb4b57e5772aadcb226290c9a952047daa2f84b41a5cbb7bf1fa2384a ] || { echo "upstreams.lock.json at WINDOW_SHA is not the lock this brief checked (sha256 $H_LOCK)"; return 1; }
  [ "$H_CTRL" = ee012cd041f3ed09a13484ef5009f483c9e088a81d8e3550f2818a294cb80914 ] || { echo "control arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_CTRL)"; return 1; }
  [ "$H_ARM" = ea78620c82f1e67763599e19f6c36246c185c30d120ead787ce58782fb627018 ] || { echo "candidate dev arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_ARM)"; return 1; }
  [ "$H_ARM0" = 7bea5438acee2c37f56a34f72b20810b54294ceace7bc3e73a5aa821edb69643 ] || { echo "candidate arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_ARM0)"; return 1; }
  [ "$H_SRC" = 72484f98ae53507c6835ec64d558124c1ea510f988827a889030d9c15d6ecc07 ] || { echo "source.json at WINDOW_SHA is not the manifest this brief checked (sha256 $H_SRC)"; return 1; }
  [ "$H_PATCH" = a9e0f67d6e8f3e716cce4e8a3402c8d513b51110cb92930cc945a9695ed23bfb ] || { echo "0882 patch at WINDOW_SHA is not the patch this brief checked (sha256 $H_PATCH)"; return 1; }
  [ "$H_SERIES" = 66321d2d255153aac4afd7fd033bb098014b825a0a4c9bac5c1660c2f992309b ] || { echo "vllm/series at WINDOW_SHA is not the series this brief checked (sha256 $H_SERIES)"; return 1; }
  { echo "bundle_head=$bundle_head"; echo "H_BOOT=$H_BOOT"; echo "H_GATE=$H_GATE"; echo "H_DETSAME=$H_DETSAME"; echo "H_BURSTGATE=$H_BURSTGATE"; echo "H_BURSTMAKE=$H_BURSTMAKE"; echo "H_BURSTREPLAY=$H_BURSTREPLAY"; echo "H_STEP=$H_STEP"; echo "H_LOCK=$H_LOCK"; echo "H_CTRL=$H_CTRL"; echo "H_ARM=$H_ARM"; echo "H_ARM0=$H_ARM0"; echo "H_SRC=$H_SRC"; echo "H_PATCH=$H_PATCH"; echo "H_SERIES=$H_SERIES"; } | tee ~/rt1218s2/1-relay-local.txt
}
pack_window_commit
```

期望：`bundle_head=$WINDOW_SHA`，十四行 `H_*=…` 与写死的值相同。返回 1：停，问协调员，不往下走。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1218s2/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/2-hold.txt
set -e
mkdir -p ~/rt1218s2
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the S2 DecodeDeadline screening window (image spark-ds41f:s2-deadline-2, config arm experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline-dev.json, 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-18-s2-decode-deadline/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the S2 DecodeDeadline screening window (image spark-ds41f:s2-deadline-2, config arm experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline-dev.json, 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-18-s2-decode-deadline/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1218s2/hold.py <<'PY'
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
: > ~/rt1218s2/hb.log
nohup python3 ~/rt1218s2/hold.py >> ~/rt1218s2/hb.log 2>&1 </dev/null &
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
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/2-stop.txt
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

## 3. 中继窗口提交到四个节点（T+5 到 T+6，预计 1 分钟）

bundle 已在 1.4 做好（`/tmp/s2-decode-deadline.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/s2-decode-deadline.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/s2-decode-deadline.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/s2-decode-deadline.bundle sparkeb1a:/tmp/s2-decode-deadline.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

### 3.2 头节点分发、四节点检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_LOCK=$H_LOCK H_CTRL=$H_CTRL H_ARM=$H_ARM H_ARM0=$H_ARM0 H_PATCH=$H_PATCH H_SERIES=$H_SERIES H_SRC=$H_SRC bash -s" <<'EOF' | tee ~/rt1218s2/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/s2-decode-deadline.bundle $n:/tmp/s2-decode-deadline.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/s2-decode-deadline.bundle >/dev/null; git fetch -q /tmp/s2-decode-deadline.bundle '+refs/s2-deadline/head:refs/heads/site/s2-deadline'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') lock \$(sha256sum experiments/2026-12-18-s2-decode-deadline/upstreams.lock.json | cut -c1-64) ctrl \$(sha256sum experiments/2026-12-18-s2-decode-deadline/tp4-switched-control-dev.json | cut -c1-64) arm \$(sha256sum experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline-dev.json | cut -c1-64) arm0 \$(sha256sum experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline.json | cut -c1-64) patch \$(sha256sum experiments/2026-12-18-s2-decode-deadline/vllm/0882-decode-deadline-cap-draft-rows.patch | cut -c1-64) series \$(sha256sum experiments/2026-12-18-s2-decode-deadline/vllm/series | cut -c1-64) src \$(sha256sum experiments/2026-12-18-s2-decode-deadline/source.json | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 lock <H_LOCK> ctrl <H_CTRL> arm <H_ARM> arm0 <H_ARM0> patch <H_PATCH> series <H_SERIES> src <H_SRC>`，四行相同。对不上：停，问协调员。

## 4. 构建 S2 候选镜像（T+6 到 T+38，预计 32 分钟）

三步都在头节点的检出里、从候选臂 `experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline.json` 出发，都用本实验的
`scripts/run-step.sh` 包起来 `nohup setsid` 起。

### 4.1 `build prepare --lock`（T+6 到 T+18，预计 12 分钟，超时线 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/4-1-prepare.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1218s2/build; mkdir -p $R/logs $R/rc
[ -e $R/rc/prepare.txt ] && { echo "ABORT: $R/rc/prepare.txt already exists; rename it only for a network retry under 4.1's rule"; exit 2; }
echo "HEAD $(git rev-parse HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l | tr -d ' ')"
nohup setsid bash experiments/2026-12-18-s2-decode-deadline/scripts/run-step.sh $R prepare ./bin/spark --cluster-config experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline.json build prepare --lock >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc prepare 180 '~/rt1218s2/build/rc/prepare.txt' | tee ~/rt1218s2/4-1-prepare-wait.txt
```

`prepare --lock` 取基座、打 749 个补丁，并把算出的 patch head 与 tree 写回锁、`source.json` 和臂。本分支的锁离线已经
这样算过，所以**期望它什么都不改写**。重试规则只对网络错误：rc 行不是 `rc=0` 且 `logs/prepare.log` 里有
`Could not resolve host`、`unable to access` 或 `GnuTLS`：把 `rc/prepare.txt` 改名为 `rc/prepare.attempt-<K>.txt`（K 从 2 数起），
重跑，最多共 3 次，都算在 30 分钟超时线内。别的错误：停下问协调员。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/4-1-prepare-gate.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1218s2/build
cat $R/rc/prepare.txt 2>/dev/null || { echo "ABORT: no rc line for prepare"; exit 3; }
tail -6 $R/logs/prepare.log
grep -q '^rc=0 ' $R/rc/prepare.txt || { echo "ABORT: build prepare --lock did not end with rc=0"; exit 3; }
D=$(git status --porcelain </dev/null | wc -l | tr -d ' ')
[ "$D" = 0 ] || { echo "ABORT: prepare rewrote committed files (dirty=$D); a lock commit is not planned"; git status --porcelain </dev/null; exit 4; }
TREE=""
for t in .work/build/vllm-19f2c20ed4d6-*/src/vllm; do [ "$(git -C $t rev-parse 'HEAD^{tree}' </dev/null 2>/dev/null)" = fa01b1313804423a701174874db129ac28449f89 ] && TREE=$t; done
[ -n "$TREE" ] || { echo "ABORT: no prepared vLLM tree has the expected tree fa01b1313804"; exit 5; }
echo "prepared tree $TREE head $(git -C $TREE rev-parse HEAD </dev/null) tree $(git -C $TREE rev-parse 'HEAD^{tree}' </dev/null)"
echo "$TREE" > ~/rt1218s2/vllm-tree.txt
echo "prepare gate ok"
EOF
```

期望：rc 行 `rc=0 start=… end=…`；日志末尾有 `vllm: prepared 8061a5eecb92 (tree fa01b1313804)` 与
`build inputs ready`；`dirty=0`；`prepared tree … tree fa01b1313804423a701174874db129ac28449f89`；`prepare gate ok`。
退出 3/4/5：都走第 6 节。

### 4.2 `build image --apply`（T+18 到 T+30，预计 12 分钟，超时线 25 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/4-2-image.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1218s2/build
[ -e $R/rc/image.txt ] && { echo "ABORT: $R/rc/image.txt already exists"; exit 2; }
nohup setsid bash experiments/2026-12-18-s2-decode-deadline/scripts/run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline.json build image --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc image 150 '~/rt1218s2/build/rc/image.txt' | tee ~/rt1218s2/4-2-image-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/4-2-image-gate.txt
R=~/rt1218s2/build
cat $R/rc/image.txt 2>/dev/null || { echo "ABORT: no rc line for image"; exit 3; }
tail -4 $R/logs/image.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/image.txt && echo "image gate ok" || { echo "ABORT: build image --apply did not end with rc=0"; exit 3; }
EOF
```

期望：`rc=0 …`，`image gate ok`。不是 0：走第 6 节。

### 4.3 `build distribute --apply`（T+30 到 T+37，预计 7 分钟，超时线 15 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/4-3-distribute.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1218s2/build
[ -e $R/rc/distribute.txt ] && { echo "ABORT: $R/rc/distribute.txt already exists"; exit 2; }
nohup setsid bash experiments/2026-12-18-s2-decode-deadline/scripts/run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline.json build distribute --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc distribute 90 '~/rt1218s2/build/rc/distribute.txt' | tee ~/rt1218s2/4-3-distribute-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/4-3-distribute-gate.txt
R=~/rt1218s2/build
cat $R/rc/distribute.txt 2>/dev/null || { echo "ABORT: no rc line for distribute"; exit 3; }
tail -4 $R/logs/distribute.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/distribute.txt && echo "distribute gate ok" || { echo "ABORT: build distribute --apply did not end with rc=0"; exit 3; }
EOF
```

期望：`rc=0 …`，`distribute gate ok`。

### 4.4 镜像门（T+37 到 T+38，预计 1 分钟）

四节点都要有 `spark-ds41f:s2-deadline-2`，同一个镜像 ID，vLLM 树标签是新的 `fa01b1313804`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/4-4-image-labels.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) $(docker image inspect spark-ds41f:s2-deadline-2 --format "{{index .Config.Labels \"local.spark-ds41f.vllm.tree\"}} {{.Id}}")"' </dev/null
done | tee ~/rt1218s2/image-labels.txt
TREE=$(awk '{print $2}' ~/rt1218s2/image-labels.txt | sort -u)
ID=$(awk '{print $3}' ~/rt1218s2/image-labels.txt | sort -u)
N=$(grep -c ' fa01b1313804423a701174874db129ac28449f89 sha256:' ~/rt1218s2/image-labels.txt)
echo "nodes_with_tree=$N tree=$TREE image_id=$ID"
[ "$N" = 4 ] && [ "$(printf '%s\n' "$ID" | wc -l | tr -d ' ')" = 1 ] && echo "image labels gate ok" || { echo "ABORT: image spark-ds41f:s2-deadline-2 is not the same build with tree fa01b1313804 on all four nodes"; exit 3; }
EOF
```

期望：四行 `<hostname> fa01b1313804423a701174874db129ac28449f89 sha256:…`，ID 四行相同，`nodes_with_tree=4`，
`image labels gate ok`。

## 5. 两个臂各两次启动（T+38 到 T+126，预计 88 分钟）

**臂**（都是 dev 臂；`burst_replay.py` 与启动门要求 dev 行）：

| 臂 | 配置文件 | 镜像 | 启动门参数 `(ARM NAME IMAGE SWITCHES THRESHOLD DEV DEADLINE GUARD)` |
| --- | --- | --- | --- |
| 对照 | `experiments/2026-12-18-s2-decode-deadline/tp4-switched-control-dev.json` | `spark-ds41f:copy31-image-1` | `…tp4-switched-control-dev.json control-b1 spark-ds41f:copy31-image-1 7 16288 1 none none` |
| S2 DecodeDeadline | `experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline-dev.json` | `spark-ds41f:s2-deadline-2` | `…tp4-switched-s2-deadline-dev.json s2deadline-b1 spark-ds41f:s2-deadline-2 7 16288 1 96 6` |

**每次启动的固定流程**：`boot-arm.sh`（启动门，约 3 分钟）→ 六次确定性（11 分钟）→ 一次突发重放（约 4-5 分钟）。
第一次启动（5.1）先在本机/头节点生成一次重放提示词（5 秒）。突发重放命令：
`python3 experiments/2026-12-18-s2-decode-deadline/scripts/burst_replay.py <标签> <期望 deadline> ~/rt1218s2/replay ~/rt1218s2/burst/<标签>`；
期望 deadline 对对照是 `unset`、对候选是 `96`。重放不读 stdin；任何 `STOP: the container is not the arm` 都是硬失败。

### 5.1 对照，第一次启动（T+38 到 T+60，预计 22 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-1-control-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s2-decode-deadline/scripts/boot-arm.sh experiments/2026-12-18-s2-decode-deadline/tp4-switched-control-dev.json control-b1 spark-ds41f:copy31-image-1 7 16288 1 none none </dev/null; echo "boot rc=$?"
python3 ~/nvmodels/spark-ds41f/experiments/2026-12-18-s2-decode-deadline/scripts/burst_make_replay.py ~/rt1218s2/replay </dev/null; echo "replay-load rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-1-control-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1218s2/det/control/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1218s2/det/control/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1218s2/det/control/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1218s2/det/control/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1218s2/det/control/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1218s2/det/control/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1218s2/det/control/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-1-control-b1-burst.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 experiments/2026-12-18-s2-decode-deadline/scripts/burst_replay.py control-b1 unset ~/rt1218s2/replay ~/rt1218s2/burst/control-b1 </dev/null; echo "burst rc=$?"
cat ~/rt1218s2/burst/control-b1/summary.txt
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（末行 `boot gate ok (control-b1)`，`reused_true=8 written_zero=8 written_positive=0 reused_false=0`，
`dev_mode_lines=1 x4 dev_mode_lines=0 x0 switch_lines=7 x4 tier8192=4 threshold=16288 x4 batched=16384 x4
deadline_env=none x4 guard_env=none x4`）；`replay-load rc=0` 写 `manifest:`；六次确定性各写了文件；`burst rc=0`，
`decoders ok: 4/4`，`long prompts ok: 4/4`，`errors: []`，`deadline_in_container=unset`。

### 5.2 对照，第二次启动（T+60 到 T+82，预计 22 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-2-control-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s2-decode-deadline/scripts/boot-arm.sh experiments/2026-12-18-s2-decode-deadline/tp4-switched-control-dev.json control-b2 spark-ds41f:copy31-image-1 7 16288 1 none none </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-2-control-b2-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1218s2/det/control/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1218s2/det/control/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1218s2/det/control/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1218s2/det/control/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1218s2/det/control/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1218s2/det/control/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1218s2/det/control/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-2-control-b2-burst.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 experiments/2026-12-18-s2-decode-deadline/scripts/burst_replay.py control-b2 unset ~/rt1218s2/replay ~/rt1218s2/burst/control-b2 </dev/null; echo "burst rc=$?"
cat ~/rt1218s2/burst/control-b2/summary.txt
date -u +%FT%TZ
EOF
```

期望：同 5.1（`boot gate ok (control-b2)`，`burst rc=0`）。

### 5.3 对照的确定性门（T+82 到 T+83，预计 1 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-3-control-det-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1218s2/det/control/det-b1 ~/rt1218s2/det/control/det-b2 </dev/null; echo "det-compare rc=$?"
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1218s2/det/control/det-b1 </dev/null; echo "det-record rc=$?"
EOF
```

期望：`det-compare rc=0`；`det-record rc=0` 记等于，rc=1 只抄 DIFF 行进汇报（记录项，不停机）。

### 5.4 S2 DecodeDeadline，第一次启动（T+83 到 T+105，预计 22 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-4-s2deadline-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s2-decode-deadline/scripts/boot-arm.sh experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline-dev.json s2deadline-b1 spark-ds41f:s2-deadline-2 7 16288 1 96 6 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-4-s2deadline-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1218s2/det/s2deadline/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1218s2/det/s2deadline/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1218s2/det/s2deadline/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1218s2/det/s2deadline/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1218s2/det/s2deadline/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1218s2/det/s2deadline/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1218s2/det/s2deadline/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-4-s2deadline-b1-burst.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 experiments/2026-12-18-s2-decode-deadline/scripts/burst_replay.py s2deadline-b1 96 ~/rt1218s2/replay ~/rt1218s2/burst/s2deadline-b1 </dev/null; echo "burst rc=$?"
cat ~/rt1218s2/burst/s2deadline-b1/summary.txt
date -u +%FT%TZ
EOF
```

期望：`boot gate ok (s2deadline-b1)`，`dev_mode_lines=1 x4 switch_lines=7 x4 tier8192=4 threshold=16288 x4 batched=16384 x4
deadline_env=96 x4 guard_env=6 x4`；`burst rc=0`，`decoders ok: 4/4`，`long prompts ok: 4/4`，`errors: []`，
`deadline_in_container=96`，`guard_in_container=6`。

### 5.5 S2 DecodeDeadline，第二次启动（T+105 到 T+127，预计 22 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-5-s2deadline-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s2-decode-deadline/scripts/boot-arm.sh experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline-dev.json s2deadline-b2 spark-ds41f:s2-deadline-2 7 16288 1 96 6 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-5-s2deadline-b2-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1218s2/det/s2deadline/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1218s2/det/s2deadline/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1218s2/det/s2deadline/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1218s2/det/s2deadline/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1218s2/det/s2deadline/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1218s2/det/s2deadline/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1218s2/det/s2deadline/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-5-s2deadline-b2-burst.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 experiments/2026-12-18-s2-decode-deadline/scripts/burst_replay.py s2deadline-b2 96 ~/rt1218s2/replay ~/rt1218s2/burst/s2deadline-b2 </dev/null; echo "burst rc=$?"
cat ~/rt1218s2/burst/s2deadline-b2/summary.txt
date -u +%FT%TZ
EOF
```

期望：同 5.4（`boot gate ok (s2deadline-b2)`，`burst rc=0`）。

### 5.6 确定性硬门与突发门（T+127 到 T+128，预计 1-2 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/5-6-gates.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1218s2/det/s2deadline/det-b1 ~/rt1218s2/det/s2deadline/det-b2 </dev/null; echo "det-compare rc=$?"
python3 experiments/2026-12-18-s2-decode-deadline/scripts/det_same.py ~/rt1218s2/det/control/det-b1 ~/rt1218s2/det/s2deadline/det-b1 </dev/null; echo "det-same-b1 rc=$?"
python3 experiments/2026-12-18-s2-decode-deadline/scripts/det_same.py ~/rt1218s2/det/control/det-b2 ~/rt1218s2/det/s2deadline/det-b2 </dev/null; echo "det-same-b2 rc=$?"
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1218s2/det/s2deadline/det-b1 </dev/null; echo "det-record rc=$?"
python3 experiments/2026-12-18-s2-decode-deadline/scripts/burst_gate.py ~/rt1218s2/burst/control-b1 ~/rt1218s2/burst/control-b2 ~/rt1218s2/burst/s2deadline-b1 ~/rt1218s2/burst/s2deadline-b2 </dev/null; echo "burst gate rc=$?"
EOF
```

期望：`det-compare rc=0`；`det-same-b1 rc=0`、`det-same-b2 rc=0`；`burst gate rc=0` 且最后一行 `burst gate: PASS`
（三行指标全部 `pass`；同时把 `under_per_stream`/`longest_prompt_s`/`overall_per_stream`/`worst10_per_stream` 抄进汇报看机制是否动了）。
`det-same` 非 0 或 `det-compare` 非 0：第 6 节恢复。`burst gate: STOP`（rc=3）：停下等协调员。`FAIL`（rc=1）：第 6 节恢复。

## 6. 恢复生产（硬门失败/FAIL/超线/窗口结束都走这里）

把四节点检出回到 `PROD_SHA`（`~/rt1218s2/prod-sha.txt`），从 `config/cluster.json` 启动，核对四节点一致。实验目录在
`PROD_SHA` 检出里不存在（节点 checkout 会切回生产 commit），所以恢复脚本从 `~/rt1218s2/scripts/` 取（第 3 节后若还没有
就从 `WINDOW_SHA` `git show` 复制一份；本节命令全部内联，不依赖实验目录脚本）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s2/6-restore.txt
set -e
PROD_SHA=$(cat ~/rt1218s2/prod-sha.txt)
cd ~/nvmodels/spark-ds41f
ACTIVE=$(cat ~/rt1218s2/active-arm.txt 2>/dev/null || echo "")
[ -n "$ACTIVE" ] && ./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git checkout -q --detach $PROD_SHA; rm -rf site/s2-deadline; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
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
EOF
```

期望：四节点 HEAD=`PROD_SHA`、`dirty=0`；容器镜像 `spark-ds41f:copy31-image-1` 且四节点同一个 image id；profile
`config/cluster.json`；`running=true`；Engram `reused=True` 8 行、`written_bytes=0`；health 200、root 1214；`doctor-live rc=0`。
任何一项不符：escalation 报协调员，不自行改。

## 7. 收尾（恢复之后）

- hold：`HOLD_END=keep` 时改写 `~/spark-hold.json` 的 rule/note 说明生产已恢复、窗口关闭（保留心跳进程）；`HOLD_END=remove`
  时先停 `hold.py`（按 PID `kill`，不用 `pkill -f` 匹配 ssh 自身），再删除 `~/spark-hold.json`。
- 取回证据到本机（只在恢复后）：`scp -r sparkeb1a:~/rt1218s2/new-receipts ~/rt1218s2/` 由协调员决定哪些进仓库
  （receipts 放 `experiments/2026-12-18-s2-decode-deadline/receipts/`，`.log` 改名 `.log.txt`）。
- 记下 `dsv41-watchdog.service` 状态，汇报里带四节点的最终状态。

## 8. 预先授权（哪些不需要中途停下）

- 第 1 节全部只读预检、1.4 打 bundle、2.2 写 hold、3.x 经 git bundle 中继并检出 `WINDOW_SHA`。
- 第 4 节 `prepare --lock` 的网络错误按 4.1 重试（最多 3 次），以及 `build image --apply`、`build distribute --apply`。
- 第 5 节两臂各两次启动、确定性六次、突发重放；第 6 节恢复生产；第 7 节收尾（按 `HOLD_END`）。
- 未列出的写操作（改文件、commit、push、sync、删 `.packed`、改配置）都不授权；遇到一律停下问协调员。

## 9. sudo 表

本窗口**没有 sudo 命令**。若某个需 sudo 的动作被派工提到，降级为不带 sudo 并报告；若工具因权限失败，停下问协调员，
不自行加 sudo。

## 10. 时间表（分钟；硬线默认 `WINDOW_HARD_MIN=240`，可调）

| 节 | 步骤 | 预计分钟 | 超时线（轮次 × 10 s） | 累计 |
| --- | --- | ---: | --- | ---: |
| 1 | 预检与打包 | 4 | — | 4 |
| 2 | hold 与停产 | 1 | 12 轮在途门 | 5 |
| 3 | 中继与检出 | 1 | — | 6 |
| 4.1 | build prepare --lock | 12 | 180 轮 | 18 |
| 4.2 | build image --apply | 12 | 150 轮 | 30 |
| 4.3-4.4 | distribute 与镜像门 | 8 | 90 轮 | 38 |
| 5.1 | control b1（启动 3 + 确定性 11 + 突发 5 + 缓冲 3） | 22 | — | 60 |
| 5.2 | control b2 | 22 | — | 82 |
| 5.3 | control 确定性门 | 1 | — | 83 |
| 5.4 | s2deadline b1 | 22 | — | 105 |
| 5.5 | s2deadline b2 | 22 | — | 127 |
| 5.6 | 确定性硬门与突发门 | 1 | — | 128 |
| 6-7 | 恢复生产与收尾 | 10 | — | 138 |

预计全程 138 分钟（2h18m）；硬线 240 分钟。到硬线或任一 "开始前 left<40" 规则触发，跳到第 6 节。

## 11. 只有窗口能答

- 749 补丁在节点上的 `build prepare --lock` 是否复现 `patch_head 8061a5eecb92` / `tree fa01b1313804`；镜像构建是否通过。
- `Request.decode_enqueued_at` 的最老解码请求追踪在真实异步调度下是否按预期更新/清理，`_trim_decode_drafts` 在 sink rejection 下只留 draft zero。
- `SPARK_DS41F_DECODE_DEADLINE_MS=96` / guard 6 在真实负载下是否按契约触发：挤占期间每路出字是否提升（≥ +20%）、
  最长长提示词耗时是否不差于 +10%、全程平均是否不差于 −2%；还是像离线预测的那样因为每步都过期而把草稿全部压零。
- 确定性门：deadline 按墙钟压草稿行，候选六次与对照六次是否逐位相同（`identical=True tokens=192`，四摘要一致）；
  若不逐位，差异出现在哪个场景（c1 还是 c8/staggered/mixed）。
- 压草稿行对预填充步长的实际影响；`worst10_per_stream` 与 `under_per_stream` 是否一同改善。
- 恢复后四节点状态、Engram `reused=True` 8 行、health/models、`doctor --live`。

## 12. 回执落盘

- 本机 `~/rt1218s2/`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、
`2-watchdog`、`2-hold`、`2-stop`、`3-relay`、`4-1-prepare`、`4-1-prepare-wait`、`4-1-prepare-gate`、`4-2-image`、
  `4-2-image-wait`、`4-2-image-gate`、`4-3-distribute`、`4-3-distribute-wait`、`4-3-distribute-gate`、`4-4-image-labels`、
  `5-1-control-b1-boot`、`5-1-control-b1-det`、`5-1-control-b1-burst`、`5-2-control-b2-boot`、`5-2-control-b2-det`、
  `5-2-control-b2-burst`、`5-3-control-det-gate`、`5-4-s2deadline-b1-boot`、`5-4-s2deadline-b1-det`、
  `5-4-s2deadline-b1-burst`、`5-5-s2deadline-b2-boot`、`5-5-s2deadline-b2-det`、`5-5-s2deadline-b2-burst`、`5-6-gates`、`6-restore`。
- 头节点 `~/rt1218s2/`：`active-arm.txt`、`prod-sha.txt`、`nodes-head.txt`、`hold.py`、`build/logs/*.log`、
  `build/rc/*.txt`、`image-labels.txt`、`replay/`、`burst/{control-b1,control-b2,s2deadline-b1,s2deadline-b2}/`、
  `det/control/det-b{1,2}/*`、`det/s2deadline/det-b{1,2}/*`、`vllm-tree.txt`。
