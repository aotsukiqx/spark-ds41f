# 窗口任务书：候选镜像 `spark-ds41f:weave-prefill-1`（vLLM 0877 进栈，默认关；spark-eb1a；拿到即执行）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-17-weave-prefill/`。结构照
`experiments/2026-12-16-copy31-image/window-brief.md`（`site/on-main` @ `79bcacbfc`；下称 12-16 任务书）：hold、只读预检、
取提交打 bundle 都在停产之前；集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。本任务书的 shell 块凡标「照 12-16 任务书」
的，都由 `scripts/reused_blocks.py` 从那个提交 `git show` 取出、按点名的替换改写；离线检查器逐块 `cmp`，所以除了点名的替换之外
逐字节相同。

**跑什么**：生产现在是 1214 权重、`spark-ds41f:copy31-image-1` 镜像（`config/cluster.json`，release `spark-ds41f-1214-copy31`）。
本窗口把 0877（有解码在跑时按时间预算切更小的预填充块，`SPARK_DS41F_PREFILL_WEAVE_MS`，默认关）做成镜像，过镜像门与发布测试门，
再用本站的突发重放比四个臂。**不换权重**：每个节点的 `~/nvmodels/DeepSeek-V4.1-Flash-1214` 和 Engram `.packed` 都不动，所以每次
启动都必须看到 8 行 `reused=True`、`written_bytes=0`。

流程：只读预检 → 取分支打 bundle（停产之前）→ hold 与停产 → 中继四节点 → `build prepare --lock` → `build image --apply` →
`build distribute --apply` → 镜像门 → 发布测试门（175 个文件，四节点分 18 捆）→ 四个臂各一次启动加一次突发重放（对照、候选默认、
weave 2048、weave 4096），对照与 weave 2048 各再启动一次 → 候选默认的确定性对记录 → 代理负载 → 两道门 → 恢复生产 → 收尾。

**四个臂**（都**不设** dev 模式：突发重放直接打 API，不走 Sonar 的引擎网格；每个臂的启动门要求 dev 行数为 0）：

| 臂 | 配置文件 | 与谁只差什么 |
| --- | --- | --- |
| 对照（同日） | `config/cluster.json` | 此刻的生产：镜像 `spark-ds41f:copy31-image-1`，1214 权重，`SPARK_DS41F_PREFILL_CHUNK_TIER=8192` |
| 候选默认 | `experiments/2026-12-17-weave-prefill/tp4-switched.json` | 对对照只差镜像名：`spark-ds41f:weave-prefill-1`，不设 `SPARK_DS41F_PREFILL_WEAVE_MS`（行为必须与生产相同） |
| weave 2048 | `experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json` | 对候选默认只差 `SPARK_DS41F_PREFILL_WEAVE_MS=300`（预算取地板：一块 2,048 token，约 215 ms） |
| weave 4096 | `experiments/2026-12-17-weave-prefill/tp4-switched-weave4096.json` | 对候选默认只差 `SPARK_DS41F_PREFILL_WEAVE_MS=450`（一块 4,096 token，约 431 ms） |

**三道门与各自的判法**（每道的中间带都写死，窗口 worker 不现定）：

1. **候选默认的确定性硬门**：两次启动各跑六次确定性，`det_compare.py` 比两次启动 rc=0；并且 12 行哈希行与 12-15 的记录
   （`experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt`）逐字段相同（`det_record.py` rc=0）。对照和
   weave 2048 的第一次启动各跑六次，与记录比（`det_record.py --one`）。
2. **突发重放的门**（6.9，`burst_gate.py`）：weave 2048 与 weave 4096 各自对同日对照，读数以引擎自己 10 秒一行的日志为准
   （`burst_read.py`）：每路解码的出字速度（预填充在跑的那些窗口里）不低于对照的 +25 %；四条长提示词的耗时之和不高于对照的 +25 %。
   两条都过才过；任一条在中间带（速度 +10 % 到 +25 %，耗时 +25 % 到 +40 %）停下报协调员；速度不到 +10 % 或耗时超过 +40 % 不过。
   **这组带是本任务书定的**（出处：12-17 两次重放里，4,096 档对 8,192 档按引擎行读是速度 +44 %、耗时 +26 %，2,048 档是 +89 %、+60 %：
   固定档位在这道门上一条停一条不过，时间预算要做的正是两头都过），协调员可以改，改在 `scripts/burst_gate.py` 顶部的两个元组。
3. **代理负载的门**（6.10）：候选默认与 weave 2048 各两次对对照两次（`c1-tool-proxy`，12-16 任务书的代理负载，原样复用）：
   候选默认对对照在 ±2 % 内才算「与生产相同」成立；weave 2048 − 候选默认只报，不设线。

**读数的口径（业主 12-17 裁定）**：读数以引擎自己 10 秒一行的日志为准（`Avg generation throughput`，在 `Running > 4` 即四路解码
加至少一条预填充的那些窗口里），Prometheus 采样只作参考（请求阻塞时采样间隔会拉长到 5 到 20 秒）。`scripts/burst_read.py` 两列都
打：引擎行那列是记录，Prometheus 那列是参考。12-17 的两次重放里，同一档位两列差约 15 %（8,192 档：引擎行 8.1 tok/s，Prometheus
6.9；2,048 档：15.4 对 14.4），方向一致；本任务的派工文件引用的 7.0 / 10.5 / 14.5 是 Prometheus 那列。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/weave-prefill-prep` 已推到 fork，`WINDOW_SHA` 是它的完整 40 位；
**执行前由协调员确认 hold 在**（沿用分支，见 2.2）；业主给定 `WINDOW_HARD_MIN` 与 `HOLD_END`（恢复后 hold 保留还是撤除）。本窗口
**按设计没有 sudo**（第 10 节）；派工没列到的 sudo 一律降级为不带 sudo 并报告。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（hostname
`spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname `spark-141e`，rank 3）。本机片段一律
`ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`。
`spark-eb1a` 是主机名，不是本机别名。每个节点的检出在 `~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处，同名不同机：本机 `~/rt1217wp/`（新目录）：每个 `ssh … | tee ~/rt1217wp/N-名字.txt` 的输出，`tee` 在本机执行。
头节点的 `~/rt1217wp/`：构建日志与 rc、发布测试的清单与命令、启动回执、确定性输出、每次重放的目录、代理负载输出，都在检出之外。
每一步记下起止时间（片段自带 `date -u`）。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒，之后用
`echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc 送不过去），
远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条
`python3 …`、每条 `bash …/scripts/…`、每条远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否
结束只看它的 `rc=` 行，不看 `pgrep`**：构建三步和发布测试都是 `nohup setsid` 起的，日志与 rc 行落在头节点 `~/rt1217wp/` 下。

## 0. 硬规则

- 不改补丁、不改仓库里的任何文件、不 `git commit`（节点上没有 git 身份；`build prepare --lock` 若改写了文件就停下，见 4.1）、
  不向 `origin` push、不 `cluster sync`、不 `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停条件**（任一条成立：跳到第 7 节恢复生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 构建三步任何一步的 rc 行不是 `rc=0`，或 4.1 的 prepare 门、4.4 的镜像门、第 5 节的发布测试门任何一样不过；
  3. 任何一次启动后的启动门（`boot-arm.sh`）退出非 0，或启动日志出现 `KernelNotPreparedError`；
  4. 候选默认的确定性硬门（6.3）、对照或 weave 2048 的六次对记录（6.4、6.7）任何一样不过；
  5. 6.9 的突发门或 6.10 的代理门打印 `FAIL`；打印 `STOP` 时**停在那一步，用 `escalation` 报协调员，等裁定**（不恢复，不往下跑）；
  6. 任何一次突发重放里有一条请求失败（`replay.sh` 退出 4）或引擎日志不足 15 行（退出 5）；
  7. 任何一步超过第 11 节表里的超时线；
  8. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 7 节，就跳到第 7 节。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/weave-prefill-prep 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-240}"
HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后撤除）}"
mkdir -p ~/rt1217wp
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee ~/rt1217wp/0-dispatch.txt
wait_rc() { for i in $(seq 1 "$2"); do out=$(ssh -n sparkeb1a "cat $3 2>/dev/null" </dev/null 2>/dev/null) || out=""
  [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }; sleep 10; done; echo "TIMEOUT: no rc line in $3 after $2 polls"; return 1; }
```

`PROD_SHA` 在 1.3b 之后设：`PROD_SHA=$(…)`，值是 1.3b 那行 `prod_sha=` 后面的 40 位。`wait_rc 名字 轮次数 头节点文件`：每 10 秒
读一次头节点上的 rc 文件，读到就打印并返回 0；轮询用完打印 `TIMEOUT` 并返回 1（算超线，走第 7 节）。

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1217wp/1-start.txt
```

### 1.2 四个别名各打到哪个主机

（照 12-16 任务书的 1.2，正文相同，只改 tee 路径。）

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1217wp/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

（照 12-16 任务书的预检块，改三处：tee 路径；镜像 tag 与 ID 是本窗口的生产（`spark-ds41f:copy31-image-1`，ID 以 `b159c80f8a3a`
开头）；四节点 HEAD 的祖先是 `5fce41e4bf66`，即 12-16 切换窗口留在节点上的生产提交。预检块里没有 sudo。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/1-precheck.txt
mkdir -p ~/rt1217wp
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls -l --time-style=+%FT%TZ ~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/*.packed 2>&1' </dev/null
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
| `~/spark-hold.json` | 在，holder 以 `大都督` 开头（切换窗口留下的）；由协调员确认沿用（2.2）。不在：问协调员后再按 2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`，且等于 `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` 或它的后代（1.3b 判） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:copy31-image-1` |
| 镜像 tag 与 ID | `spark-ds41f:copy31-image-1`，ID 以 `sha256:b159c80f8a3a` 开头（1.3 的 `docker inspect` 行）；`running true` |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过（12-15、12-16 的窗口都是 `inactive`） |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |
| Engram 目录 | 每节点恰好两个文件 `engram-layer1-tp4-rank<R>.packed`、`engram-layer14-tp4-rank<R>.packed`，R 是该节点的 rank（头 0、a89f 1、2fe7 2、141e 3），各约 26 GB。少一个：停下问协调员（少了的那个 rank 启动时会 `reused=False`） |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1217wp/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1217wp/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1217wp/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: the four nodes are not on one commit"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a "$SHA" || { echo "ABORT: $SHA does not descend from ce61e3135"; exit 5; }
grep -o '"promoted_baseline": "[^"]*"' ~/nvmodels/spark-ds41f/config/cluster.json
echo "$SHA" > ~/rt1217wp/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，`"promoted_baseline": "2026-12-16-spark-ds41f-1214-copy31"`，最后一行 `prod_sha=<40 位>`。
把那一行里的 40 位设进你的 shell：`PROD_SHA=<40 位>`，并追加到 `~/rt1217wp/0-dispatch.txt`。退出 3 / 4 / 5：停下问协调员。
`5fce41e4bf66` 是 12-16 切换窗口留在节点上的生产提交；它的后代也可以（它和 `site/on-main` 在 `79bcacbfc` 相合，所以 bundle 的基点
是 `79bcacbfc`，两边都有它）。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

放在停产之前：取分支要连 github.com，连不上时窗口不开，生产不动。整段放在一个函数里：检查不过时它打印原因并返回，
不关掉你的 shell（`T0`、`PROD_SHA` 后面还要用）。本机，在任意含 `fork` 远端的检出里（当前目录就是它）：

```sh
E=experiments/2026-12-17-weave-prefill
pack_window_commit() {
  git fetch fork +aotsukiqx/weave-prefill-prep:refs/weave-prefill/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/weave-prefill/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/weave-prefill/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 refs/weave-prefill/head || { git update-ref -d refs/weave-prefill/head; echo "the relay tip does not descend from 79bcacbfc6"; return 1; }
  echo "commits over 79bcacbfc6: $(git rev-list --count 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..refs/weave-prefill/head)"
  git bundle create /tmp/weave-prefill.bundle 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..refs/weave-prefill/head || { git update-ref -d refs/weave-prefill/head; return 1; }
  git update-ref -d refs/weave-prefill/head
  bundle_head=$(git bundle list-heads /tmp/weave-prefill.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_REPLAY=$(git show "$WINDOW_SHA:$E/scripts/replay.sh" | shasum -a 256 | cut -c1-64)
  H_BURSTGATE=$(git show "$WINDOW_SHA:$E/scripts/burst_gate.py" | shasum -a 256 | cut -c1-64)
  H_DET=$(git show "$WINDOW_SHA:$E/scripts/det_record.py" | shasum -a 256 | cut -c1-64)
  H_LOCK=$(git show "$WINDOW_SHA:$E/upstreams.lock.json" | shasum -a 256 | cut -c1-64)
  H_CAND=$(git show "$WINDOW_SHA:$E/tp4-switched.json" | shasum -a 256 | cut -c1-64)
  H_W2048=$(git show "$WINDOW_SHA:$E/tp4-switched-weave2048.json" | shasum -a 256 | cut -c1-64)
  H_W4096=$(git show "$WINDOW_SHA:$E/tp4-switched-weave4096.json" | shasum -a 256 | cut -c1-64)
  case "$H_BOOT $H_GATE $H_REPLAY $H_BURSTGATE $H_DET $H_LOCK $H_CAND $H_W2048 $H_W4096" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a script is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_BOOT" = 88d0e543c716af37f8d715e28bd1a5d33e5ba4e67c8aac70ee46c5c3605f2093 ] || { echo "scripts/boot-arm.sh at WINDOW_SHA is not the file this brief checked (sha256 $H_BOOT)"; return 1; }
  [ "$H_GATE" = 35fa47fd8043e973183ca63a3290a0b84b91f3211060e896ccd1af2c50c4e98e ] || { echo "scripts/boot-gate.sh at WINDOW_SHA is not the file this brief checked (sha256 $H_GATE)"; return 1; }
  [ "$H_REPLAY" = d5bb7edfee0ad68133a4a1e5845ec215e5e7dcaeb01f0c4741255c3ba7ff6c6b ] || { echo "scripts/replay.sh at WINDOW_SHA is not the file this brief checked (sha256 $H_REPLAY)"; return 1; }
  [ "$H_BURSTGATE" = 0ea47f713f96613ffebb4e02dc834185879604053e22db1334b26907c994a5a0 ] || { echo "scripts/burst_gate.py at WINDOW_SHA is not the file this brief checked (sha256 $H_BURSTGATE)"; return 1; }
  [ "$H_DET" = cb3d5e6aa074fa07a5326615ae3a0b3e2b5651555dea52b47cbb51c7db3cf8b5 ] || { echo "scripts/det_record.py at WINDOW_SHA is not the file this brief checked (sha256 $H_DET)"; return 1; }
  [ "$H_LOCK" = 6233b51727f383d449db5db5d9b4551d6849a4e3a3bb93cf0e9df8a0a308212c ] || { echo "upstreams.lock.json at WINDOW_SHA is not the file this brief checked (sha256 $H_LOCK)"; return 1; }
  [ "$H_CAND" = 75af47c22924df5a3c006d8cf82d5c99d6240d487769c86f0d58d1de7cc37720 ] || { echo "tp4-switched.json at WINDOW_SHA is not the file this brief checked (sha256 $H_CAND)"; return 1; }
  [ "$H_W2048" = e3b38157fd82389d95d24a62cdd872df420fbef72b20306e7d9cff6805dc3ac9 ] || { echo "tp4-switched-weave2048.json at WINDOW_SHA is not the file this brief checked (sha256 $H_W2048)"; return 1; }
  [ "$H_W4096" = 4eabca2ee7ca40a26055abf4389e1560adbb6e0b333080fb91d430a3c57e5298 ] || { echo "tp4-switched-weave4096.json at WINDOW_SHA is not the file this brief checked (sha256 $H_W4096)"; return 1; }
  echo "bundle_head=$bundle_head commits_over_79bcacbfc6=$(git rev-list --count 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..$WINDOW_SHA) H_BOOT=$H_BOOT H_GATE=$H_GATE H_REPLAY=$H_REPLAY H_BURSTGATE=$H_BURSTGATE H_DET=$H_DET H_LOCK=$H_LOCK H_CAND=$H_CAND H_W2048=$H_W2048 H_W4096=$H_W4096" | tee ~/rt1217wp/1-relay-local.txt
}
pack_window_commit
```

函数照 12-16 任务书的 1.4，改这些：分支名与本地 ref（`aotsukiqx/weave-prefill-prep`、`refs/weave-prefill/head`）；祖先检查只留一条
（`79bcacbfc`，生产提交与 `site/on-main` 的相合点），bundle 以它为基点；九个哈希各与一个字面量核对（本窗口要用的五个脚本、候选锁、
两个 weave 臂与候选臂在 `WINDOW_SHA` 上的 sha256），空输入 sha256 的守卫行照旧。期望：`commits over 79bcacbfc` 大于等于 1（只记录）；
回执一行里 `bundle_head=` 等于 `WINDOW_SHA`。`git fetch` 失败可以隔几秒再试，最多 3 次，都算在第 1 步的超时线之内。检查不过：
预检不过，不开窗。生产此时还在跑，什么都不要动，问协调员。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1217wp/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个（沿用的分支
照 12-16 任务书的 2.2，两个窗口跑过；它保留 `since`，只改写 holder、rule、note）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/2-hold.txt
set -e
mkdir -p ~/rt1217wp
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the weave prefill candidate image window (item 104: image build, release tests, four arms on the 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-17-weave-prefill/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the weave prefill candidate image window (item 104: image build, release tests, four arms on the 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-17-weave-prefill/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1217wp/hold.py <<'PY'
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
: > ~/rt1217wp/hb.log
nohup python3 ~/rt1217wp/hold.py >> ~/rt1217wp/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

期望：`~/spark-hold.json` 的 `holder` 以 `大都督` 开头、`note` 指向本任务书；`pgrep -af "[h]old.py"` 恰好一行（新建心跳时）或沿用
的那一行。

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都按
`unknown` 处理，最多等 2 分钟（12 次），仍不是 0 就以非零退出，**不停产**，立即回报。只有排空到 0 才执行 `cluster stop`。

生产在预检之后、这一步之前已经停了（容器的 `State.Running` 不是 `true`）：不跑在途门，也不跑 `cluster stop`，打印
`production already stopped before 2.3`，用 `task-update` 报告，继续第 3 步。`cluster stop` 可重入。

（2.3 的块照 12-16 任务书的 2.3，正文逐字节相同，只改 tee 路径。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/2-stop.txt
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

## 3. 中继窗口提交到四个节点（T+5 到 T+6，预计 1 分钟）

四个节点都要检出 `WINDOW_SHA`：臂文件、锁、本窗口的脚本、突发重放的四个提示词都在它里面。走 git bundle，不走 `git pull`、不走
`cluster sync`。bundle 已在 1.4 做好（`/tmp/weave-prefill.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

（照 12-16 任务书的 3.1，只改 bundle 名。）

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/weave-prefill.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/weave-prefill.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/weave-prefill.bundle sparkeb1a:/tmp/weave-prefill.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出

（照 12-16 任务书的 3.2，改三处：本地 ref 与节点分支名换成 `weave-prefill`；没有 `cp` 那行，本窗口的脚本都在检出里、恢复是第 7 节
的显式命令，回滚不依赖检出之外的副本；回执末尾核对候选锁与两个 weave 臂在 `WINDOW_SHA` 上的 sha256。）

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_LOCK=$H_LOCK H_W2048=$H_W2048 H_W4096=$H_W4096 bash -s" <<'EOF' | tee ~/rt1217wp/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/weave-prefill.bundle $n:/tmp/weave-prefill.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/weave-prefill.bundle >/dev/null; git fetch -q /tmp/weave-prefill.bundle '+refs/weave-prefill/head:refs/heads/site/weave-prefill'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') lock \$(sha256sum experiments/2026-12-17-weave-prefill/upstreams.lock.json | cut -c1-64) weave2048 \$(sha256sum experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json | cut -c1-64) weave4096 \$(sha256sum experiments/2026-12-17-weave-prefill/tp4-switched-weave4096.json | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 lock <H_LOCK> weave2048 <H_W2048> weave4096 <H_W4096>`，四行相同；`H_LOCK`、
`H_W2048`、`H_W4096` 是 1.4 回执里的值。对不上：停，问协调员（生产已停，hold 保持；除非协调员让你恢复，不要自己动）。

## 4. 构建（T+6 到 T+36，预计 30 分钟）

三步都在头节点的检出里、从候选臂 `experiments/2026-12-17-weave-prefill/tp4-switched.json` 出发，都用 `scripts/run-step.sh`
包起来 `nohup setsid` 起：输出进 `~/rt1217wp/build/logs/<步>.log`，结束时 `~/rt1217wp/build/rc/<步>.txt` 写一行
`rc=N start=<UTC> end=<UTC>`。等那一步只等这一行（本机的 `wait_rc`）。每步的超时线就是它的轮次数 × 10 秒。

### 4.1 `build prepare --lock`（T+6 到 T+18，预计 12 分钟，超时线 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/4-1-prepare.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217wp/build; mkdir -p $R/logs $R/rc
[ -e $R/rc/prepare.txt ] && { echo "ABORT: $R/rc/prepare.txt already exists (an earlier attempt); rename it to prepare.attempt-K.txt only for a network retry under 4.1's rule"; exit 2; }
echo "HEAD $(git rev-parse HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l | tr -d ' ')"
nohup setsid bash experiments/2026-12-17-weave-prefill/scripts/run-step.sh $R prepare ./bin/spark --cluster-config experiments/2026-12-17-weave-prefill/tp4-switched.json build prepare --lock >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc prepare 180 '~/rt1217wp/build/rc/prepare.txt' | tee ~/rt1217wp/4-1-prepare-wait.txt
```

`prepare --lock` 取基座、打 749 个补丁、准备其余源的输入，并把算出的 patch head 与 tree 写回锁、`source.json` 和臂。本分支的锁
离线已经这样算过，所以**期望它什么都不改写**。重试规则只对网络错误：rc 行不是 `rc=0` 且 `logs/prepare.log` 里有
`Could not resolve host`、`unable to access` 或 `GnuTLS`：把 `rc/prepare.txt` 改名为 `rc/prepare.attempt-<K>.txt`（K 从 2 数起），
重跑上面两个块，最多共 3 次，都算在 30 分钟超时线内。别的错误：停下问协调员。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/4-1-prepare-gate.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217wp/build
cat $R/rc/prepare.txt 2>/dev/null || { echo "ABORT: no rc line for prepare"; exit 3; }
tail -6 $R/logs/prepare.log
grep -q '^rc=0 ' $R/rc/prepare.txt || { echo "ABORT: build prepare --lock did not end with rc=0"; exit 3; }
D=$(git status --porcelain </dev/null | wc -l | tr -d ' ')
[ "$D" = 0 ] || { echo "ABORT: prepare rewrote committed files (dirty=$D); a lock commit is not planned"; git status --porcelain </dev/null; exit 4; }
TREE=""
for t in .work/build/vllm-19f2c20ed4d6-*/src/vllm; do [ "$(git -C $t rev-parse 'HEAD^{tree}' </dev/null 2>/dev/null)" = f4b945316108bc601f7be3885cf9759305a6832c ] && TREE=$t; done
[ -n "$TREE" ] || { echo "ABORT: no prepared vLLM tree has the expected tree f4b945316108"; exit 5; }
echo "prepared tree $TREE head $(git -C $TREE rev-parse HEAD </dev/null) tree $(git -C $TREE rev-parse 'HEAD^{tree}' </dev/null)"
echo "$TREE" > ~/rt1217wp/vllm-tree.txt
echo "prepare gate ok"
EOF
```

期望：rc 行 `rc=0 start=… end=…`；日志末尾有 `vllm: prepared 98a6e4a419a1 (tree f4b945316108)` 与 `build inputs ready: .work/build/vllm-…`；
`dirty=0`；`prepared tree … tree f4b945316108bc601f7be3885cf9759305a6832c`；`prepare gate ok`。退出 3（rc 不是 0）、4（锁被改写：
不提交，停下问协调员）、5（没有一棵树的 tree 是 `f4b94531…`）：都走第 7 节。

### 4.2 `build image --apply`（T+18 到 T+28，预计 10 分钟，超时线 25 分钟）

改了 vLLM 的树，这是真构建（12-01 实测 9 分 29 秒）。它拒绝在服务运行时和不干净的检出上构建：生产已停（2.3），检出干净（4.1 门）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/4-2-image.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217wp/build
[ -e $R/rc/image.txt ] && { echo "ABORT: $R/rc/image.txt already exists"; exit 2; }
nohup setsid bash experiments/2026-12-17-weave-prefill/scripts/run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-17-weave-prefill/tp4-switched.json build image --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc image 150 '~/rt1217wp/build/rc/image.txt' | tee ~/rt1217wp/4-2-image-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/4-2-image-gate.txt
R=~/rt1217wp/build
cat $R/rc/image.txt 2>/dev/null || { echo "ABORT: no rc line for image"; exit 3; }
tail -4 $R/logs/image.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/image.txt && echo "image gate ok" || { echo "ABORT: build image --apply did not end with rc=0"; exit 3; }
EOF
```

期望：`rc=0 …`，`image gate ok`。不是 0：走第 7 节。

### 4.3 `build distribute --apply`（T+28 到 T+35，预计 7 分钟，超时线 15 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/4-3-distribute.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217wp/build
[ -e $R/rc/distribute.txt ] && { echo "ABORT: $R/rc/distribute.txt already exists"; exit 2; }
nohup setsid bash experiments/2026-12-17-weave-prefill/scripts/run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-17-weave-prefill/tp4-switched.json build distribute --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc distribute 90 '~/rt1217wp/build/rc/distribute.txt' | tee ~/rt1217wp/4-3-distribute-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/4-3-distribute-gate.txt
R=~/rt1217wp/build
cat $R/rc/distribute.txt 2>/dev/null || { echo "ABORT: no rc line for distribute"; exit 3; }
tail -4 $R/logs/distribute.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/distribute.txt && echo "distribute gate ok" || { echo "ABORT: build distribute --apply did not end with rc=0"; exit 3; }
EOF
```

期望：`rc=0 …`，`distribute gate ok`。不是 0：走第 7 节。

### 4.4 镜像门（T+35 到 T+36，预计 1 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/4-4-image-labels.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) $(docker image inspect spark-ds41f:weave-prefill-1 --format "{{index .Config.Labels \"local.spark-ds41f.vllm.tree\"}} {{.Id}}")"' </dev/null
done | tee ~/rt1217wp/image-labels.txt
TREE=$(awk '{print $2}' ~/rt1217wp/image-labels.txt | sort -u)
ID=$(awk '{print $3}' ~/rt1217wp/image-labels.txt | sort -u)
N=$(grep -c ' f4b945316108bc601f7be3885cf9759305a6832c sha256:' ~/rt1217wp/image-labels.txt)
echo "nodes_with_tree=$N tree=$TREE image_id=$ID"
[ "$N" = 4 ] && [ "$(printf '%s\n' "$ID" | wc -l | tr -d ' ')" = 1 ] && echo "image labels gate ok" || { echo "ABORT: image spark-ds41f:weave-prefill-1 is not the same build with tree f4b945316108 on all four nodes"; exit 3; }
EOF
```

期望：`nodes_with_tree=4 tree=f4b945316108bc601f7be3885cf9759305a6832c`、一个 image id、`image labels gate ok`。退出 3（树不是
`f4b94531…` 或四节点 id 不一）：走第 7 节。

## 5. 发布测试门（T+36 到 T+57，预计 21 分钟）

175 个 gate 文件（0877 不加测试文件，分型与 12-16 相同），四节点分 18 捆，每捆的容器由用户 `colin` 起（没有 sudo）。

### 5.1 分型、分捆、写命令（头节点）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/5-1-rt-bundles.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-17-weave-prefill/scripts/rt_bundles.py "$(cat ~/rt1217wp/vllm-tree.txt)" spark-ds41f:weave-prefill-1 wp1 /hub/DeepSeek-V4.1-Flash-1214 ~/rt1217wp/release-tests </dev/null; echo "bundles rc=$?"
EOF
```

期望：`check: 235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61}; 0 problems (rc=0)`、`gate: 175 gate files (rc=0)`、
`bundles ready: 18 (b00..b17), 175 files; image spark-ds41f:weave-prefill-1; snapshot /hub/DeepSeek-V4.1-Flash-1214`、`bundles rc=0`。

### 5.2 拷到三个 worker

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/5-2-rt-copy.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'mkdir -p ~/rt1217wp/release-tests ~/spark-lab/bundles' </dev/null
  scp -r -q ~/rt1217wp/release-tests/cmds $n:rt1217wp/release-tests/ </dev/null
  scp -r -q ~/spark-lab/bundles/wp1 $n:spark-lab/bundles/ </dev/null
  ssh -n $n 'echo "$(hostname) bundles=$(ls ~/spark-lab/bundles/wp1 | wc -l) cmds=$(ls ~/rt1217wp/release-tests/cmds | wc -l) image=$(docker image inspect spark-ds41f:weave-prefill-1 --format "{{.Id}}")"' </dev/null
done
EOF
```

期望：三行 `<hostname> bundles=18 cmds=18 image=sha256:…`，image id 与 4.4 的相同。

### 5.3 起四节点

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/5-3-rt-launch.txt
S=experiments/2026-12-17-weave-prefill/scripts/rt_run.sh
D=~/rt1217wp/release-tests
echo "launch $(date -u +%FT%TZ)"
nohup setsid bash ~/nvmodels/spark-ds41f/$S wp1 $D 3 b00 b01 b02 b03 b04 >/dev/null 2>&1 </dev/null &
for spec in "spark-141e b05 b06 b07 b08 b09" "spark-a89f b10 b11 b12 b13" "spark-2fe7 b14 b15 b16 b17"; do
  set -- $spec; n=$1; shift
  ssh -n $n "nohup setsid bash ~/nvmodels/spark-ds41f/$S wp1 $D 3 $* >/dev/null 2>&1 </dev/null &" </dev/null
done
sleep 10
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) logs=$(ls ~/rt1217wp/release-tests/results/wp1/*.log 2>/dev/null | wc -l)"' </dev/null
done
EOF
```

### 5.4 等 18 捆

```sh
for i in $(seq 1 90); do
  out=$(ssh -n sparkeb1a 'bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/rt_count.sh' </dev/null 2>&1) || out=""
  echo "$out"
  case "$out" in finished\ 18/18*) break;; esac
  sleep 30
done | tee ~/rt1217wp/5-4-rt-watch.txt
grep -c '^finished 18/18' ~/rt1217wp/5-4-rt-watch.txt
```

期望：最后一行 `finished 18/18 (head 5/5, 141e 5/5, a89f 4/4, 2fe7 4/4) <UTC>`；之后没有 `rc=` 不是 `rc=0` 的行。之后的 `grep -c` 打印 `1`。

### 5.5 收齐与比对

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/5-5-rt-collect.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-17-weave-prefill/scripts/rt_collect.py wp1 ~/rt1217wp/release-tests ~/rt1217wp/release-tests/collected </dev/null; echo "collect rc=$?"
EOF
```

期望：末行 `release-test gate: PASS`、`collect rc=0`。rc=1（`FAIL`：某个文件不是 ok，或计数与 12-01 的基线不同而不在豁免的两个里）：
走第 7 节，把整段输出抄进汇报。

## 6. 四个臂（T+57 起）

每次启动都是三行：`boot-arm.sh 配置 名字 镜像 weave`（启动、收集、启动门一气呵成，`weave` 是 `unset` 或预算的毫秒数）。每次突发
重放也是三行：`replay.sh weave 名字 输出目录`（先核对容器是这个臂，再打突发，再读数）。**先等引擎报就绪**：`cluster start` 返回
后 `/health` 已经 200，但第一次请求仍可能等 JIT 预热；12-16 的重放在启动后约 10 秒发出，四路解码都在前 2 秒内开始。重放本身
约 4 到 5 分钟（四条长提示词最长的一条 88 到 180 秒，四路解码各到 6,000 token 或自然结束）。

### 6.1 对照，第一次启动：启动门、突发重放（T+57 到 T+64，预计 7 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-1-ctrl-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/boot-arm.sh config/cluster.json ctrl-b1 spark-ds41f:copy31-image-1 unset </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-1-ctrl-b1-replay.txt
sleep 10
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/replay.sh unset ctrl-b1 ~/rt1217wp/replay/ctrl-b1 </dev/null; echo "replay rc=$?"
EOF
```

期望：`boot rc=0`（镜像 `spark-ds41f:copy31-image-1`，`reused_true=8 written_zero=8 written_positive=0 reused_false=0`，`dev_mode_lines=1 x0`，
`weave=unset weave_lines_ok x4 weave_line_match x4`）；`replay rc=0`（`decoders ok: 4/4`、`long prompts ok: 4/4`、`errors: []`，读数两行）。
`replay.sh` 退出 3：容器不是这个臂，停下问协调员；退出 4 或 5：即停（硬规则第 6 条）。

### 6.2 候选默认，第一次启动：启动门、突发重放、六次确定性对记录（T+64 到 T+77，预计 13 分钟）

候选镜像是生产的行为这一点，由本步对 6.1 的读数来判：同一引擎行的两列（每路出字速度、最长那条提示词的耗时）在对照的同日读数
的 ±10 % 内。超出：不停（不是硬门），在汇报里单列，由 6.3 的确定性门与 6.10 的代理门继续判。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-2-cand-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched.json cand-b1 spark-ds41f:weave-prefill-1 unset </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-2-cand-b1-replay.txt
sleep 10
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/replay.sh unset cand-b1 ~/rt1217wp/replay/cand-b1 </dev/null; echo "replay rc=$?"
grep -c 'prefill weave beside decode streams' ~/rt1217wp/replay/cand-b1/engine.log || echo "startup weave lines=0 (expected: the default boots without the budget)"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-2-cand-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217wp/cand/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217wp/cand/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217wp/cand/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217wp/cand/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217wp/cand/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217wp/cand/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217wp/cand/det-b1/r6g_txt.txt </dev/null
python3 experiments/2026-12-17-weave-prefill/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1217wp/cand/det-b1 </dev/null; echo "det-record rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（镜像 `spark-ds41f:weave-prefill-1`，同样 `8/8/0/0`、`dev_mode_lines=1 x0`、`weave=unset … x4 x4`）；`replay rc=0`，启动行
`prefill chunks beside decode streams: 8192-token tier …`、**没有** `prefill weave` 行；`det-record rc=0`（末行 `record: 6 of 6 lines equal
the record in fields 2-8; all repeats agree`）。`det-record` 不是 0：即停（硬规则第 4 条），走第 7 节。

### 6.3 候选默认，第二次启动：启动门、六次确定性对记录、突发重放、确定性硬门（T+77 到 T+92，预计 15 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-3-cand-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched.json cand-b2 spark-ds41f:weave-prefill-1 unset </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-3-cand-b2-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217wp/cand/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217wp/cand/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217wp/cand/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217wp/cand/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217wp/cand/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217wp/cand/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217wp/cand/det-b2/r6g_txt.txt </dev/null
python3 experiments/2026-12-17-weave-prefill/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1217wp/cand/det-b2 </dev/null; echo "det-record rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-3-cand-b2-replay.txt
sleep 10
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/replay.sh unset cand-b2 ~/rt1217wp/replay/cand-b2 </dev/null; echo "replay rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-3-cand-det-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1217wp/cand/det-b1 ~/rt1217wp/cand/det-b2 </dev/null; echo "det-compare rc=$?"
python3 experiments/2026-12-17-weave-prefill/scripts/det_record.py experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1217wp/cand/det-b1 ~/rt1217wp/cand/det-b2 </dev/null; echo "det-record rc=$?"
EOF
```

期望：`boot rc=0`；`det-record rc=0`（两次）；`replay rc=0`；6.3 门：`det_compare.py` 十二行 `identical=True tokens=192`、
`across det-b2 and det-b1: every run equals its counterpart`、`det-compare rc=0`；`det_record.py` 末两行 `record: 12 of 12 lines equal the
record in fields 1-8; all repeats agree`、`det-record rc=0`。两个 rc 都是 0 才过。任一不是 0：即停（硬规则第 4 条），把两个脚本的
输出原样抄下，走第 7 节。

### 6.4 weave 2048，第一次启动：启动门、六次确定性对记录、突发重放（T+92 到 T+106，预计 14 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-4-w2048-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json w2048-b1 spark-ds41f:weave-prefill-1 300 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-4-w2048-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217wp/w2048/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217wp/w2048/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217wp/w2048/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217wp/w2048/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217wp/w2048/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217wp/w2048/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217wp/w2048/det-b1/r6g_txt.txt </dev/null
python3 experiments/2026-12-17-weave-prefill/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1217wp/w2048/det-b1 </dev/null; echo "det-record rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-4-w2048-b1-replay.txt
sleep 10
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/replay.sh 300 w2048-b1 ~/rt1217wp/replay/w2048-b1 </dev/null; echo "replay rc=$?"
grep 'prefill weave beside decode streams' ~/rt1217wp/replay/w2048-b1/engine.log | head -1 | cut -c1-300 || echo "no startup weave line"
EOF
```

期望：`boot rc=0`（启动门末尾 `weave=300 weave_lines_ok x4 weave_line_match x4`）；`det-record rc=0`（温度 0 的输出与记录逐字相同：
预算只在有解码在跑时切块，确定性套件的 c8、c16、staggered、mixed 也在解码旁边跑过，所以这一门是真的在测）；`replay rc=0`，启动行
`prefill weave beside decode streams: 300-ms budget at 0.000105 s/token, shares on the 2048-token grid, the smallest 2048 tokens
(SPARK_DS41F_PREFILL_WEAVE_MS=300)`。`det-record` 不是 0：即停，走第 7 节。

### 6.5 weave 2048，第二次启动：启动门、突发重放、代理负载两次（T+106 到 T+123，预计 17 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-5-w2048-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json w2048-b2 spark-ds41f:weave-prefill-1 300 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-5-w2048-b2-replay.txt
sleep 10
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/replay.sh 300 w2048-b2 ~/rt1217wp/replay/w2048-b2 </dev/null; echo "replay rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-5-w2048-proxy.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label w2048-r1 --output ~/rt1217wp/suites/proxy/w2048-r1 </dev/null; echo "proxy rc=$?"
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label w2048-r2 --output ~/rt1217wp/suites/proxy/w2048-r2 </dev/null; echo "proxy rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`；`replay rc=0`；两次 `proxy rc=0`（每次约 6 分钟：预热 60 秒、计量 300 秒）。

### 6.6 weave 4096，第一次启动：启动门、突发重放（T+123 到 T+130，预计 7 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-6-w4096-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched-weave4096.json w4096-b1 spark-ds41f:weave-prefill-1 450 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-6-w4096-b1-replay.txt
sleep 10
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/replay.sh 450 w4096-b1 ~/rt1217wp/replay/w4096-b1 </dev/null; echo "replay rc=$?"
grep 'prefill weave beside decode streams' ~/rt1217wp/replay/w4096-b1/engine.log | head -1 | cut -c1-300 || echo "no startup weave line"
EOF
```

期望：`boot rc=0`（`weave=450 … x4 x4`）；`replay rc=0`，启动行 `450-ms budget …`。

### 6.7 对照，第二次启动：启动门、六次确定性对记录、突发重放、代理负载两次（T+130 到 T+156，预计 26 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-7-ctrl-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/boot-arm.sh config/cluster.json ctrl-b2 spark-ds41f:copy31-image-1 unset </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-7-ctrl-b2-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217wp/ctrl/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217wp/ctrl/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217wp/ctrl/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217wp/ctrl/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217wp/ctrl/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217wp/ctrl/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217wp/ctrl/det-b1/r6g_txt.txt </dev/null
python3 experiments/2026-12-17-weave-prefill/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1217wp/ctrl/det-b1 </dev/null; echo "det-record rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-7-ctrl-b2-replay.txt
sleep 10
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/replay.sh unset ctrl-b2 ~/rt1217wp/replay/ctrl-b2 </dev/null; echo "replay rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-7-ctrl-proxy.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ctrl-r1 --output ~/rt1217wp/suites/proxy/ctrl-r1 </dev/null; echo "proxy rc=$?"
./bin/spark --cluster-config config/cluster.json bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ctrl-r2 --output ~/rt1217wp/suites/proxy/ctrl-r2 </dev/null; echo "proxy rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`；`det-record rc=0`（不是 0：今天的生产自己在温度 0 下就不等于 12-15 的记录，候选的门无从判起：即停）；
`replay rc=0`；两次 `proxy rc=0`。

### 6.8 候选默认，第三次启动：代理负载两次（T+156 到 T+169，预计 13 分钟）

代理门（6.10）要候选默认的两次对对照的两次，所以候选多启动一次（上一臂是对照，这次必须重新从候选启动）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-8-cand-b3-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-weave-prefill/scripts/boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched.json cand-b3 spark-ds41f:weave-prefill-1 unset </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-8-cand-proxy.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-17-weave-prefill/tp4-switched.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand-r1 --output ~/rt1217wp/suites/proxy/cand-r1 </dev/null; echo "proxy rc=$?"
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand-r2 --output ~/rt1217wp/suites/proxy/cand-r2 </dev/null; echo "proxy rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`；两次 `proxy rc=0`。

### 6.9 突发重放的门（item 104 的 done-means）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-9-burst-gate.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217wp/replay
python3 experiments/2026-12-17-weave-prefill/scripts/burst_gate.py $R/ctrl-b1,$R/ctrl-b2 $R/w2048-b1,$R/w2048-b2 $R/w4096-b1 </dev/null; echo "burst gate rc=$?"
EOF
```

`burst_gate.py` 读每个目录的引擎日志与 `requests.jsonl`，用 `burst_read.py` 的读法（引擎行那列），weave 2048 按两次启动的平均、
weave 4096 按一次，各对对照两次的平均：

| 指标 | 过 | 停下报协调员 | 不过 |
| --- | --- | --- | --- |
| 每路解码的出字速度（预填充在跑的窗口） | ≥ 对照的 +25 % | +10 % 到 +25 % | < +10 % |
| 四条长提示词的耗时之和 | ≤ 对照的 +25 % | +25 % 到 +40 % | > +40 % |

期望：每个 weave 臂两行，末行 `burst gate: PASS`，`burst gate rc=0`。rc=3（`STOP`）：**停在这一步，用 `escalation` 把整段输出发给
协调员，等裁定**；服务保持 weave 4096 不动。rc=1（`FAIL`）或 2（读不出某个目录）：走第 7 节。同时把每次重放的 `read-engine.txt`
与 `read-prometheus.txt` 都抄进汇报（引擎行是记录，Prometheus 是参考）。

### 6.10 代理负载的门

代理负载是 12-16 任务书的 `c1-tool-proxy`（一条流、64 条工具调用风格的编辑提示、贪心、思考关、自然长度上限 4,096 token、预热 60 秒、
计量 300 秒；请求不挂 `tools`，调用以文本写出；**它不是上游的 c1_edit，与 +34.4 % 不可比**），原样复用，不另建。六个运行都报，不只报
均值。门只有一条：

| 比较 | 判法 |
| --- | --- |
| weave 2048 − 候选默认 | 报出来（每次一对、两次平均各一行），不设通过线 |
| 候选默认 − 对照（两臂各取两次的平均） | 在 ±2.00 % 内：候选镜像是生产的行为；超出：`STOP`，停下报协调员 |

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217wp/6-10-proxy-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-17-weave-prefill/scripts/arm_gate.py proxy ~/rt1217wp/suites/proxy/ctrl-r1 ~/rt1217wp/suites/proxy/ctrl-r2 ~/rt1217wp/suites/proxy/cand-r1 ~/rt1217wp/suites/proxy/cand-r2 ~/rt1217wp/suites/proxy/w2048-r1 ~/rt1217wp/suites/proxy/w2048-r2 </dev/null; echo "proxy gate rc=$?"
EOF
```

`arm_gate.py proxy` 的六个参数依次是对照两次、Arm 0 两次、Arm 1 两次；本窗口的 Arm 0 是候选默认、Arm 1 是 weave 2048，输出的标签
仍是 `Arm 0`、`Arm 1`。期望：六行每次的 `output tok/s`，`Arm 1 - Arm 0 …% (reported, no line)`，`Arm 0 - control …% -> PASS`，
`proxy gate rc=0`。rc=3（`STOP`）：停下报协调员（服务保持候选默认）；rc=2（某一次的 `c1_tool.json` 读不出）：把那一行抄下，同样停下
报协调员。

## 7. 恢复生产（T+171 到 T+177，预计 6 分钟；硬线见第 11 节）

回到切换前的生产：停掉最后启动的那个臂 → 四节点退回 `PROD_SHA`（1.3b 记下的；`config/cluster.json` 在它是 copy31 的生产配置）→
从它启动 → 核对。**不删任何 `.packed`**：权重没换，启动必须看到 8 行 `reused=True`。即停条件成立时也是这一节。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1217wp/7-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
ACTIVE=$(cat ~/rt1217wp/active-arm.txt 2>/dev/null || echo config/cluster.json)
echo "stopping what was started from $ACTIVE"
./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rt1217wp/restore-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rt1217wp/restore-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach $PROD_SHA </dev/null; git -C ~/nvmodels/spark-ds41f branch -D site/weave-prefill >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rt1217wp/restore-checkouts.txt
[ "$(grep -c " $PROD_SHA dirty=0\$" ~/rt1217wp/restore-checkouts.txt)" = 4 ] || { echo "ABORT: a node is not back at $PROD_SHA clean; nothing started"; exit 4; }
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"
date -u +%FT%TZ
EOF
```

退出码：3 停不下来（什么都不启动，`escalation`）；4 有节点回不到 `PROD_SHA` 或不干净（什么都不启动；把 `restore-checkouts.txt`
抄进 `escalation`）；`restore start rc` 不是 0：`escalation`，不重试超过一次。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1217wp/7-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}' | cut -c8-19) profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=')\"" </dev/null
done | tee ~/rt1217wp/verify-nodes.txt
while read -r line; do
  n=$(printf '%s\n' "$line" | awk '{print $1}')
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n HEAD" "$(f sha)" "$PROD_SHA"
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image tag" "$(f image)" spark-ds41f:copy31-image-1
  need "$n image id" "$(f id)" b159c80f8a3a
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n model paths" "$(f paths)" 1
  need "$n names 1214" "$(f is1214)" 1
  need "$n dev mode lines" "$(f dev)" 0
done < ~/rt1217wp/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1217wp/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rt1217wp/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rt1217wp/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rt1217wp/restore-engram.txt)" 0
need "health" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 $URL/health </dev/null)" 200
need "models" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 $URL/v1/models </dev/null)" 200
need "models root" "$(curl -s --max-time 10 $URL/v1/models </dev/null | grep -o '"root":"[^"]*"' | head -1)" '"root":"/hub/DeepSeek-V4.1-Flash-1214"'
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; need "doctor --live rc" "$?" 0
date -u +%FT%TZ
echo "problems=$PROBLEMS"
[ "$PROBLEMS" = 0 ] || exit 6
echo "restore verify ok"
EOF
```

期望：每行 `PASS`，`problems=0`，`restore verify ok`，`doctor --live` 打印 `configuration OK; live cluster matches with 6 warnings`（那 6 条
是本站的固定建议，12-15、12-16 的窗口都是这样）并 `PASS doctor --live rc = 0`。镜像 tag `spark-ds41f:copy31-image-1`，image id 以
`b159c80f8a3a` 开头（收集行打印 id 的前 12 位）。任何 `FAIL` 行或退出 6：生产已经起来，把 FAIL 行原样抄进 `escalation`，不要自己重启。

## 8. 收尾（T+177 到 T+179，预计 2 分钟）

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：
   `ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. hold 按业主的指示（派工的 `HOLD_END`）：`keep` 是改写 rule 与 note、保留 `holder` 与 `since`、心跳继续；`remove` 是删掉
   `~/spark-hold.json`（`hold.py` 发现文件没了就自己退出）。两种都不启第二个心跳。

```sh
ssh sparkeb1a "HOLD_END=$HOLD_END bash -s" <<'EOF' | tee ~/rt1217wp/8-hold.txt
case "$HOLD_END" in
  keep)
    python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-17-weave-prefill/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the weave prefill candidate image window (item 104); hold kept on the owner's instruction"
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
    pgrep -af "[h]old.py" ;;
  remove)
    rm -f ~/spark-hold.json
    sleep 3
    echo "hold removed; hold.py lines: $(pgrep -af '[h]old.py' | wc -l | tr -d ' ')" ;;
  *) echo "ABORT: HOLD_END is neither keep nor remove: $HOLD_END"; exit 2 ;;
esac
EOF
```

3. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）。重放的目录里 `engine.log` 每个 100 KB 左右、`prometheus-1s.jsonl`
   每个 50 KB 左右，九个目录不到 2 MB；代理负载的输出目录是 Sonar 的（每个几 MB）：

```sh
mkdir -p ~/rt1217wp/head
scp -r -q sparkeb1a:rt1217wp/build sparkeb1a:rt1217wp/release-tests 'sparkeb1a:rt1217wp/boot-*.txt' sparkeb1a:rt1217wp/arm0 sparkeb1a:rt1217wp/ctrl sparkeb1a:rt1217wp/arm1 sparkeb1a:rt1217wp/suites sparkeb1a:rt1217wp/image-labels.txt sparkeb1a:rt1217wp/restore-*.txt sparkeb1a:rt1217wp/verify-nodes.txt sparkeb1a:rt1217wp/nodes-head.txt sparkeb1a:rt1217wp/prod-sha.txt ~/rt1217wp/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls ~/rt1217wp/head
```

没全拷到：抄那一行，回报里写明缺了什么，不重试超过一次，不往下追。

## 9. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败、一次 `scp` 失败）可以重跑同一步一次；连续两次失败即停。
- 4.1 的 `build prepare --lock` 因网络错误重试，最多共 3 次（4.1 的规则）。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续。
- 套件被热保护中止：记未测、不重跑、不加参数，回报后继续下一步。
- 时间不够：只按第 11 节的规则跳过，跳过的步骤在汇报里单列。
- 不允许：改补丁、仓库文件；`--change-shape`；`cluster sync`；rsync 脏工作树；在节点上 `git commit`；删 `.packed`；重跑失败的
  构建步（除 4.1 的网络重试）或失败的启动超过一次；给套件加 6 节参数之外的任何参数；重跑一次失败的突发重放（它的四条长提示词
  会被前缀缓存命中：一次失败就停下问）。

## 10. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`（权重不换），发布测试的容器由用户 `colin` 起（12-01、12-15、12-16 的发布测试都没有 sudo），Engram
目录只 `ls -l`。任何一步若看起来绕不开 sudo：停下问协调员，不自己加。`grep -n 'sudo'` 在本任务书正文里命中的行都是说明（本节与
硬规则），**命令行 0 条**；离线检查器 `scripts/brief_check.py` 逐块列出并断言这个数。

## 11. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、只读预检、记生产提交、取分支与打 bundle） | T+0 到 T+4 | 4 min | 10 min | 12-16 任务书实测约 4 分钟；本窗口不算 52 GB × 4 的哈希 |
| 2 hold 与停产 | T+4 到 T+5 | 1 min | 3 min | 12-16 实测：hold 3 秒，停产约 10 秒 |
| 3 中继四节点 | T+5 到 T+6 | 1 min | 3 min | 12-16 实测约 34 秒 |
| 4.1 `build prepare --lock` | T+6 到 T+18 | 12 min | 30 min | 12-01 实测 7 分钟（输入已部分就绪）；取基座与打 749 个补丁留到 12 分钟 |
| 4.2 `build image --apply` | T+18 到 T+28 | 10 min | 25 min | 12-01 实测 9 分 29 秒 |
| 4.3 `build distribute --apply` | T+28 到 T+35 | 7 min | 15 min | 12-01 实测 6 分 16 秒 |
| 4.4 镜像门 | T+35 到 T+36 | 1 min | 2 min | 四条 ssh，秒级 |
| 5.1 到 5.3 分型、分捆、拷贝、起 | T+36 到 T+40 | 4 min | 11 min | 12-01 的准备是脚本化的，秒到分钟级 |
| 5.4 等 18 捆 | T+40 到 T+55 | 15 min | 45 min | 12-01 实测 13 分钟（TileLang 缓存是热的） |
| 5.5 收齐与比对 | T+55 到 T+57 | 2 min | 6 min | 12-01 的 `collect_rt.py` 分钟级 |
| 6.1 对照启动 1（启动门 3、重放 4） | T+57 到 T+64 | 7 min | 15 min | 12-16 实测：启动约 100 秒，重放 3 分半（基座 8,192 档） |
| 6.2 候选启动 1（启动门 3、重放 4、确定性 6） | T+64 到 T+77 | 13 min | 28 min | 同上，加六次确定性约 6 分钟（12-15 实测 11 分钟含长提示） |
| 6.3 候选启动 2（启动门 3、确定性 6、重放 4、硬门 <1） | T+77 到 T+92 | 15 min | 30 min | 同 6.2 |
| 6.4 weave 2048 启动 1（启动门 3、确定性 6、重放 5） | T+92 到 T+106 | 14 min | 30 min | 12-16 实测 2,048 档重放 4 分钟 |
| 6.5 weave 2048 启动 2（启动门 3、重放 5、代理 12） | T+106 到 T+123 | 17 min | 40 min | 代理负载每次按 6 分钟估（预热 60 秒、计量 300 秒） |
| 6.6 weave 4096 启动 1（启动门 3、重放 4） | T+123 到 T+130 | 7 min | 15 min | 12-16 实测 4,096 档重放 3 分 45 秒 |
| 6.7 对照启动 2（启动门 3、确定性 6、重放 4、代理 12） | T+130 到 T+156 | 26 min | 55 min | 同上 |
| 6.8 候选启动 3（启动门 3、代理 12） | T+156 到 T+169 | 13 min | 30 min | 同上 |
| 6.9、6.10 两道门 | T+169 到 T+171 | 2 min | 5 min | 纯读文件 |
| 7 恢复与核对 | T+171 到 T+177 | 6 min | 15 min | 12-13 实测：停与退回 10 秒、启动 80 秒（复用 Engram）、核对 16 秒；留余量 |
| 8 收尾 | T+177 到 T+179 | 2 min | 4 min | 刷新或撤除 hold 与取回证据约 1 分钟 |
| 硬线（默认） | T+240 | | | 派工可以用 `WINDOW_HARD_MIN` 改 |

全程预计 **179 分钟（2 小时 59 分）**。硬线默认 **T+240（4 小时）**：到线仍未开始第 7 节就跳到第 7 节。

**跳过规则（只在这里写一次）**。每一步开始之前算 `left = WINDOW_HARD_MIN - 已用分钟`。按预计时长，全程需要 179 分钟，留 61 分钟
余量。时间不够时按这个顺序跳，条件不满足的那一份跳过，其余不跳；被跳过的步骤不补跑，在汇报里单列：

| 要开始的步 | 条件 | 依据（它之后必须做的最坏时长） |
| --- | --- | --- |
| 6.7 对照的代理负载 | `left >= 103` | 代理 12 + 候选启动 3 的 13 + 门 5 + 恢复 15 + 收尾 4 |
| 6.8 候选启动 3（代理两次） | `left >= 91` | 13 + 门 5 + 恢复 15 + 收尾 4（跳过它，6.10 的门按候选的一次启动判，汇报里写明） |
| 6.7 对照的六次确定性 | `left >= 70` | 确定性 6 + 重放 4 + 门 5 + 恢复 15 + 收尾 4 |
| 6.7 对照的突发重放 | `left >= 66` | 重放 4 + 门 5 + 恢复 15 + 收尾 4（跳过它，6.9 的门按对照的一次判） |
| 6.6 weave 4096 | `left >= 62` | 7 + 对照启动 2 的必须部分 31（启动 3、重放 4、代理 12 的一半…）+ 门 5 + 恢复 15 + 收尾 4 |
| 6.4、6.5 weave 2048 | 总是跑 | 它是本窗口的主臂 |
| 7 恢复 | 总是在 `left >= 19` 时开始 | 恢复 15 + 收尾 4 |

按默认硬线 240 分钟和预计时长，各步开始时的 `left` 是：6.7 的代理 110、6.8 的 84、6.7 的确定性 110、6.7 的重放 110、6.6 的 117：
**6.8 候选启动 3 的 `left` 是 84，小于 91，按默认硬线就跳过**，6.10 的门按候选的一次启动判。硬线取 270 分钟时它跑，约 T+179 恢复。
协调员派工时按要跑的步骤定 `WINDOW_HARD_MIN`。

## 12. 回执落盘与带回证据

- 本机 `~/rt1217wp/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、`2-watchdog`（若做了）、
  `2-hold`、`2-stop`、`3-relay`、`4-1-prepare`、`4-1-prepare-wait`、`4-1-prepare-gate`、`4-2-image`、`4-2-image-wait`、`4-2-image-gate`、
  `4-3-distribute`、`4-3-distribute-wait`、`4-3-distribute-gate`、`4-4-image-labels`、`5-1-rt-bundles`、`5-2-rt-copy`、`5-3-rt-launch`、
  `5-4-rt-watch`、`5-5-rt-collect`、`6-1-ctrl-b1-boot`、`6-1-ctrl-b1-replay`、`6-2-cand-b1-boot`、`6-2-cand-b1-replay`、`6-2-cand-b1-det`、
  `6-3-cand-b2-boot`、`6-3-cand-b2-det`、`6-3-cand-b2-replay`、`6-3-cand-det-gate`、`6-4-w2048-b1-boot`、`6-4-w2048-b1-det`、
  `6-4-w2048-b1-replay`、`6-5-w2048-b2-boot`、`6-5-w2048-b2-replay`、`6-5-w2048-proxy`、`6-6-w4096-b1-boot`、`6-6-w4096-b1-replay`、
  `6-7-ctrl-b2-boot`、`6-7-ctrl-b2-det`、`6-7-ctrl-b2-replay`、`6-7-ctrl-proxy`、`6-8-cand-b3-boot`、`6-8-cand-proxy`、`6-9-burst-gate`、
  `6-10-proxy-gate`、`7-restore`、`7-verify`、`8-hold`；`head/`（取回的回执）。
- 头节点 `~/rt1217wp/`：`build/`（`logs/`、`rc/`）、`vllm-tree.txt`、`release-tests/`（`manifests/`、`cmds/`、`results/wp1/`、
  `collected/results.jsonl`）、`image-labels.txt`、`nodes-head.txt`、`prod-sha.txt`、`active-arm.txt`、`boot-*.txt`、`cand/det-b1/`、
  `cand/det-b2/`、`w2048/det-b1/`、`ctrl/det-b1/`、`replay/<臂>-<启动>/`（每个：`summary.txt`、`requests.jsonl`、`prometheus-1s.jsonl`、
  `engine.log`、`read-engine.txt`、`read-prometheus.txt`）、`suites/proxy/`、`restore-stopped.txt`、`restore-checkouts.txt`、
  `restore-engram.txt`、`verify-nodes.txt`、`hb.log`（新建心跳时）。
- 汇报里照抄：四节点别名核对；预检表每项的实际值；1.3b 的 `prod_sha=`；停产前后四节点 `containers=` 与在途读数；中继的四行；构建
  三步的 rc 行与 prepare 门的输出；镜像门的四行；发布测试的 `check` 行、`bundles ready` 行与 `release-test gate` 行；每次启动的
  `reused_true=…` 行与 `boot gate ok`；九次重放的 `read-engine.txt` 与 `read-prometheus.txt`（引擎行是记录）与启动行
  （`prefill weave …` 或 `prefill chunks beside …`）；三次六次确定性的 `det-… rc=` 与 6.3 的整段；6.9、6.10 两个门的整段输出；7 节的
  `restore verify ok` 与 Engram 三行；hold 的最终文本；每一步的起止时间与 rc；偏离、跳过和没做的步骤。
