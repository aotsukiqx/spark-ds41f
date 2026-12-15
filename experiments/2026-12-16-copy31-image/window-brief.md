# 窗口任务书：候选镜像 `spark-ds41f:copy31-image-1`（vLLM 0875 + 0876 进栈，默认关；spark-eb1a；拿到即执行）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-16-copy31-image/`。结构照
`experiments/2026-12-15-ds1214-qualification/switch-brief.md`（`site/on-main` @ `9f1eadec4`；下称切换任务书）：hold、只读预检、
取提交打 bundle 都在停产之前；集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**跑什么**：生产现在是 1214 权重、`spark-ds41f:1201` 镜像（`config/cluster.json`，release `spark-ds41f-1214`）。本窗口把
12-13 筛选过的两个 vLLM 补丁（0875：凹 c1 copy31 + 不加夹的边际 dead-rows tau，七个 `SPARK_DS41F_*` 开关，默认全关；0876：
DeadRows 饥饿逃逸，始终开）做成镜像，过三道门，再和同日对照比。**不换权重**：每个节点的 `~/nvmodels/DeepSeek-V4.1-Flash-1214`
和 Engram `.packed` 都不动，所以每次启动都必须看到 8 行 `reused=True`、`written_bytes=0`。

流程：只读预检 → 取分支打 bundle（停产之前）→ hold 与停产 → 中继四节点 → `build prepare --lock` → `build image --apply` →
`build distribute --apply` → 镜像门 → 发布测试门（175 个文件，四节点分 18 捆）→ 三个臂各两次启动（Arm 0、对照、Arm 1）→
恢复生产 → 收尾。

**三个臂**（都是 dev 臂，`VLLM_SERVER_DEV_MODE=1`，release-eb1a 的引擎网格要用）：

| 臂 | 配置文件 | 与谁只差什么 |
| --- | --- | --- |
| 对照（同日） | `experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json` | 此刻的生产 + dev：镜像 `spark-ds41f:1201`，1214 权重 |
| Arm 0 | `experiments/2026-12-16-copy31-image/tp4-switched-arm0-dev.json` | 对对照只差镜像名：候选镜像 `spark-ds41f:copy31-image-1`，一个 `SPARK_DS41F_*` 开关都不设 |
| Arm 1 | `experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json` | 对 Arm 0 只差七个开关（第 6 节的值） |

**三道门与各自的判法**（每道的中间带都写死，窗口 worker 不现定）：

1. **Arm 0 的确定性硬门**：两次启动各跑六次确定性，`det_compare.py` 比两次启动 rc=0；并且 12 行哈希行与 1214 的记录
   （`experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt`）逐字段相同（`det_record.py` rc=0）。对照和
   Arm 1 的第一次启动各跑六次，与记录比（`det_record.py --one`）。
2. **Arm 1 对同日对照的门**（release-eb1a，两次启动对两次启动）：c16、c8 的 `decode tok/s, paired` 不低于对照的 99 %；poisson 的
   `decode tok/s, paired` 不低于对照的 0 %；prefill 三档都在 ±2 % 内。数值带见 6.9。
3. **代理负载的门**（6.10）：Arm 0 对对照在 ±2 % 内才算 Arm 1 的差可归因于开关；Arm 1 − Arm 0 只报，不设线。

**c1_copy_edit 的口径（业主 12-16 裁定）**：上游记录只有结果数（`256.6`、`+34.4%`，列名 `c1_edit`），负载定义不在任何树里。
本窗口不追那个数，改量一个自己能解释的代理负载（`c1-tool-proxy`，6.10），三个臂各两次。**它不是上游的 c1_edit，与 +34.4 %
不可比。** 上游定义不补：业主 12-16 裁定不补，原因写的是代理负载的结论对本站够用；不向 christopherowen 要定义，不留待办。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/copy31-image-prep` 已推到 fork，`WINDOW_SHA` 是它的完整 40 位；
**执行前由协调员确认 hold 在**（沿用分支，见 2.2）；业主给定 `WINDOW_HARD_MIN` 与 `HOLD_END`（恢复后 hold 保留还是撤除）。本窗口
**按设计没有 sudo**（第 10 节）；派工没列到的 sudo 一律降级为不带 sudo 并报告。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（hostname
`spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname `spark-141e`，rank 3）。本机片段一律
`ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`。
`spark-eb1a` 是主机名，不是本机别名。每个节点的检出在 `~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处，同名不同机：本机 `~/rt1216ci/`（新目录）：每个 `ssh … | tee ~/rt1216ci/N-名字.txt` 的输出，`tee` 在本机执行。
头节点的 `~/rt1216ci/`：构建日志与 rc、发布测试的清单与命令、启动回执、确定性输出、套件输出目录，都在检出之外。每一步记下起止
时间（片段自带 `date -u`）。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒，之后用
`echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc 送不过去），
远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条
`python3 …`、每条 `bash …/scripts/…`、每条远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否
结束只看它的 `rc=` 行，不看 `pgrep`**：构建三步和发布测试都是 `nohup setsid` 起的，日志与 rc 行落在头节点 `~/rt1216ci/` 下。

## 0. 硬规则

- 不改补丁、不改仓库里的任何文件、不 `git commit`（节点上没有 git 身份；`build prepare --lock` 若改写了文件就停下，见 4.1）、
  不向 `origin` push、不 `cluster sync`、不 `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停条件**（任一条成立：跳到第 7 节恢复生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 构建三步任何一步的 rc 行不是 `rc=0`，或 4.1 的 prepare 门、4.4 的镜像门、第 5 节的发布测试门任何一样不过；
  3. 任何一次启动后的启动门（`boot-arm.sh`）退出非 0，或启动日志出现 `KernelNotPreparedError`；
  4. Arm 0 的确定性硬门（6.3）、对照或 Arm 1 的六次对记录（6.4、6.7）任何一样不过；
  5. 6.9 的 Arm 1 门打印 `FAIL`；6.9 或 6.10 打印 `STOP` 时**停在那一步，用 `escalation` 报协调员，等裁定**（不恢复，不往下跑）；
  6. 任何一步超过第 11 节表里的超时线；
  7. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 7 节，就跳到第 7 节。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/copy31-image-prep 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-540}"
HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后撤除）}"
mkdir -p ~/rt1216ci
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee ~/rt1216ci/0-dispatch.txt
wait_rc() { for i in $(seq 1 "$2"); do out=$(ssh -n sparkeb1a "cat $3 2>/dev/null" </dev/null 2>/dev/null) || out=""
  [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }; sleep 10; done; echo "TIMEOUT: no rc line in $3 after $2 polls"; return 1; }
```

`PROD_SHA` 在 1.3b 之后设：`PROD_SHA=$(…)`，值是 1.3b 那行 `prod_sha=` 后面的 40 位。`wait_rc 名字 轮次数 头节点文件`：每 10 秒
读一次头节点上的 rc 文件，读到就打印并返回 0；轮询用完打印 `TIMEOUT` 并返回 1（算超线，走第 7 节）。

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1216ci/1-start.txt
```

### 1.2 四个别名各打到哪个主机

（照切换任务书的 1.2，正文相同，只改 tee 路径。）

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1216ci/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

（照切换任务书的预检块，只改四处：tee 路径；每节点多打印镜像 ID；`1214 weights present` 改成四节点都必须有；Engram 目录
那行不带 sudo 地 `ls -l`，因为本窗口不删它、不算它的哈希。）预检块里没有 sudo。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/1-precheck.txt
mkdir -p ~/rt1216ci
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
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`，且等于 `ce61e3135b97e5ea2a198d981b229ef3ae97dc16` 或它的后代（1.3b 判） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:1201` |
| 镜像 tag 与 ID | `spark-ds41f:1201`，`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`；`running true` |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过（12-15 三个窗口都是 `inactive`） |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |
| Engram 目录 | 每节点恰好两个文件 `engram-layer1-tp4-rank<R>.packed`、`engram-layer14-tp4-rank<R>.packed`，R 是该节点的 rank（头 0、a89f 1、2fe7 2、141e 3），各约 26 GB。少一个：停下问协调员（少了的那个 rank 启动时会 `reused=False`） |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1216ci/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1216ci/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1216ci/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: the four nodes are not on one commit"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor ce61e3135b97e5ea2a198d981b229ef3ae97dc16 "$SHA" || { echo "ABORT: $SHA does not descend from ce61e3135"; exit 5; }
grep -o '"promoted_baseline": "[^"]*"' ~/nvmodels/spark-ds41f/config/cluster.json
echo "$SHA" > ~/rt1216ci/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，`"promoted_baseline": "2026-12-15-spark-ds41f-1214"`，最后一行 `prod_sha=<40 位>`。
把那一行里的 40 位设进你的 shell：`PROD_SHA=<40 位>`，并追加到 `~/rt1216ci/0-dispatch.txt`。退出 3 / 4 / 5：停下问协调员。
`ce61e3135` 是切换窗口留在节点上的生产提交；它的后代也可以（它和 `site/on-main` 在 `b0bb73b21119` 分叉，所以 bundle 的基点
是 `b0bb73b21119`，两边都有它）。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

放在停产之前：取分支要连 github.com，连不上时窗口不开，生产不动。整段放在一个函数里：检查不过时它打印原因并返回，
不关掉你的 shell（`T0`、`PROD_SHA` 后面还要用）。本机，在任意含 `fork` 远端的检出里（当前目录就是它）：

```sh
E=experiments/2026-12-16-copy31-image
pack_window_commit() {
  git fetch fork +aotsukiqx/copy31-image-prep:refs/copy31-image/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/copy31-image/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/copy31-image/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor b0bb73b21119ebb6b238ba7aa4b964c24150ba03 refs/copy31-image/head || { git update-ref -d refs/copy31-image/head; echo "the relay tip does not descend from b0bb73b211"; return 1; }
  echo "commits over b0bb73b211: $(git rev-list --count b0bb73b21119ebb6b238ba7aa4b964c24150ba03..refs/copy31-image/head)"
  git bundle create /tmp/copy31-image.bundle b0bb73b21119ebb6b238ba7aa4b964c24150ba03..refs/copy31-image/head || { git update-ref -d refs/copy31-image/head; return 1; }
  git update-ref -d refs/copy31-image/head
  bundle_head=$(git bundle list-heads /tmp/copy31-image.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_DET=$(git show "$WINDOW_SHA:$E/scripts/det_record.py" | shasum -a 256 | cut -c1-64)
  H_ARMGATE=$(git show "$WINDOW_SHA:$E/scripts/arm_gate.py" | shasum -a 256 | cut -c1-64)
  H_RTB=$(git show "$WINDOW_SHA:$E/scripts/rt_bundles.py" | shasum -a 256 | cut -c1-64)
  H_RTC=$(git show "$WINDOW_SHA:$E/scripts/rt_collect.py" | shasum -a 256 | cut -c1-64)
  H_LOCK=$(git show "$WINDOW_SHA:$E/upstreams.lock.json" | shasum -a 256 | cut -c1-64)
  H_ARM0=$(git show "$WINDOW_SHA:$E/tp4-switched-arm0-dev.json" | shasum -a 256 | cut -c1-64)
  H_ARM1=$(git show "$WINDOW_SHA:$E/tp4-switched-arm1-dev.json" | shasum -a 256 | cut -c1-64)
  case "$H_BOOT $H_GATE $H_DET $H_ARMGATE $H_RTB $H_RTC $H_LOCK $H_ARM0 $H_ARM1" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a script is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_BOOT" = 9889c0a32c580e073c69a4cd7d3fdd901bc3eb22827591b19a643514c2b6f5c6 ] || { echo "boot-arm.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_BOOT)"; return 1; }
  [ "$H_GATE" = c1935d6befc2f76f55b86198ca991e6502ec79e707e73a8ec621d0b9da7273d9 ] || { echo "boot-gate.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_GATE)"; return 1; }
  [ "$H_DET" = cb3d5e6aa074fa07a5326615ae3a0b3e2b5651555dea52b47cbb51c7db3cf8b5 ] || { echo "det_record.py at WINDOW_SHA is not the script this brief checked (sha256 $H_DET)"; return 1; }
  [ "$H_ARMGATE" = c28b40dc7fd86225e240260a0ed73063300e9c0ab8c1ced6725bc21a73900d78 ] || { echo "arm_gate.py at WINDOW_SHA is not the script this brief checked (sha256 $H_ARMGATE)"; return 1; }
  [ "$H_RTB" = e8cc17479c48c5a8220e26056be48e9b94b356e9f9e92095e55507f17025c04c ] || { echo "rt_bundles.py at WINDOW_SHA is not the script this brief checked (sha256 $H_RTB)"; return 1; }
  [ "$H_RTC" = 101ba4715d61f6d678b0337ad8a0c7e57c0024263a4ae24fd2ef2651f72489e6 ] || { echo "rt_collect.py at WINDOW_SHA is not the script this brief checked (sha256 $H_RTC)"; return 1; }
  [ "$H_LOCK" = 5ca360e3270b0c1423508c9d3c0bd5eb8e05cfb5c5be16a00384655a7e54b4f7 ] || { echo "upstreams.lock.json at WINDOW_SHA is not the lock this brief checked (sha256 $H_LOCK)"; return 1; }
  [ "$H_ARM0" = 6963a1e103528c2620c6e29218336fec720e40f125770bddc167ca022dd1c603 ] || { echo "tp4-switched-arm0-dev.json at WINDOW_SHA is not the arm this brief checked (sha256 $H_ARM0)"; return 1; }
  [ "$H_ARM1" = e19d67815f85cb7ffae53a109c52186a57d01619c68286a77dce002280134968 ] || { echo "tp4-switched-arm1-dev.json at WINDOW_SHA is not the arm this brief checked (sha256 $H_ARM1)"; return 1; }
  echo "bundle_head=$bundle_head commits_over_b0bb73b211=$(git rev-list --count b0bb73b21119ebb6b238ba7aa4b964c24150ba03..$WINDOW_SHA) H_BOOT=$H_BOOT H_GATE=$H_GATE H_DET=$H_DET H_ARMGATE=$H_ARMGATE H_RTB=$H_RTB H_RTC=$H_RTC H_LOCK=$H_LOCK H_ARM0=$H_ARM0 H_ARM1=$H_ARM1" | tee ~/rt1216ci/1-relay-local.txt
}
pack_window_commit
```

函数照切换任务书的 1.4，改这些：分支名与本地 ref（`aotsukiqx/copy31-image-prep`、`refs/copy31-image/head`）；祖先检查只留一条
（`b0bb73b211`，生产提交与 `site/on-main` 的共同祖先），bundle 以它为基点；九个哈希各与一个字面量核对（本窗口要用的六个脚本、候选锁、两个臂在
`WINDOW_SHA` 上的 sha256），空输入 sha256 的守卫行照旧。期望：`commits over b0bb73b211` 大于等于 13（只记录）；回执一行里
`bundle_head=` 等于 `WINDOW_SHA`。`git fetch` 失败可以隔几秒再试，最多 3 次，都算在第 1 步的超时线之内。检查不过：预检不过，
不开窗。生产此时还在跑，什么都不要动，问协调员。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1216ci/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个（沿用的分支
照切换任务书的 2.2，两个窗口跑过；它保留 `since`，只改写 holder、rule、note）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/2-hold.txt
set -e
mkdir -p ~/rt1216ci
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the copy31 candidate image window (item 101: image build, release tests, three arms on the 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-16-copy31-image/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the copy31 candidate image window (item 101: image build, release tests, three arms on the 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-16-copy31-image/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1216ci/hold.py <<'PY'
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
: > ~/rt1216ci/hb.log
nohup python3 ~/rt1216ci/hold.py >> ~/rt1216ci/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都按
`unknown` 处理，最多等 2 分钟（12 次），仍不是 0 就以非零退出，**不停产**，立即回报。只有排空到 0 才执行 `cluster stop`。

生产在预检之后、这一步之前已经停了（容器的 `State.Running` 不是 `true`）：不跑在途门，也不跑 `cluster stop`，打印
`production already stopped before 2.3`，用 `task-update` 报告，继续第 3 步。`cluster stop` 可重入。

（2.3 的块照切换任务书的 2.3，正文逐字节相同，只改 tee 路径。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/2-stop.txt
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
`live: running: 4 nodes, TP4, context 716,800, KV … image spark-ds41f:1201, started from config/cluster.json`；四节点
`containers=0 apps=0`。在途门以非零退出（`in_flight` 不是 0，或是 `unknown`）：**不停产**，用 `escalation` 问大都督；
等待的时间不计入下面各步的超时线。

## 3. 中继窗口提交到四个节点（T+5 到 T+6，预计 1 分钟）

四个节点都要检出 `WINDOW_SHA`：臂文件、锁、本窗口的脚本都在它里面。走 git bundle，不走 `git pull`、不走 `cluster sync`。
bundle 已在 1.4 做好（`/tmp/copy31-image.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

（照切换任务书的 3.1，只改 bundle 名。）

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/copy31-image.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/copy31-image.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/copy31-image.bundle sparkeb1a:/tmp/copy31-image.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出

（照切换任务书的 3.2，改三处：本地 ref 与节点分支名换成 `copy31-image`；没有 `cp` 那行，本窗口的脚本都在检出里、恢复是第 7 节
的显式命令，回滚不依赖检出之外的副本；回执末尾核对候选锁与臂在 `WINDOW_SHA` 上的 sha256。）

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_LOCK=$H_LOCK H_ARM0=$H_ARM0 H_ARM1=$H_ARM1 bash -s" <<'EOF' | tee ~/rt1216ci/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/copy31-image.bundle $n:/tmp/copy31-image.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/copy31-image.bundle >/dev/null; git fetch -q /tmp/copy31-image.bundle '+refs/copy31-image/head:refs/heads/site/copy31-image'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') lock \$(sha256sum experiments/2026-12-16-copy31-image/upstreams.lock.json | cut -c1-64) arm0 \$(sha256sum experiments/2026-12-16-copy31-image/tp4-switched-arm0-dev.json | cut -c1-64) arm1 \$(sha256sum experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 lock <H_LOCK> arm0 <H_ARM0> arm1 <H_ARM1>`，四行相同；`H_LOCK`、`H_ARM0`、`H_ARM1`
是 1.4 回执里的值。对不上：停，问协调员（生产已停，hold 保持；除非协调员让你恢复，不要自己动）。

## 4. 构建（T+6 到 T+36，预计 30 分钟）

三步都在头节点的检出里、从候选臂 `experiments/2026-12-16-copy31-image/tp4-switched.json` 出发，都用 `scripts/run-step.sh`
包起来 `nohup setsid` 起：输出进 `~/rt1216ci/build/logs/<步>.log`，结束时 `~/rt1216ci/build/rc/<步>.txt` 写一行
`rc=N start=<UTC> end=<UTC>`。等那一步只等这一行（本机的 `wait_rc`）。每步的超时线就是它的轮次数 × 10 秒。

### 4.1 `build prepare --lock`（T+6 到 T+18，预计 12 分钟，超时线 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/4-1-prepare.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1216ci/build; mkdir -p $R/logs $R/rc
[ -e $R/rc/prepare.txt ] && { echo "ABORT: $R/rc/prepare.txt already exists (an earlier attempt); rename it to prepare.attempt-K.txt only for a network retry under 4.1's rule"; exit 2; }
echo "HEAD $(git rev-parse HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l | tr -d ' ')"
nohup setsid bash experiments/2026-12-16-copy31-image/scripts/run-step.sh $R prepare ./bin/spark --cluster-config experiments/2026-12-16-copy31-image/tp4-switched.json build prepare --lock >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc prepare 180 '~/rt1216ci/build/rc/prepare.txt' | tee ~/rt1216ci/4-1-prepare-wait.txt
```

`prepare --lock` 取基座、打 748 个补丁、准备其余源的输入，并把算出的 patch head 与 tree 写回锁、`source.json` 和臂。本分支的锁
离线已经这样算过，所以**期望它什么都不改写**。重试规则只对网络错误：rc 行不是 `rc=0` 且 `logs/prepare.log` 里有
`Could not resolve host`、`unable to access` 或 `GnuTLS`：把 `rc/prepare.txt` 改名为 `rc/prepare.attempt-<K>.txt`（K 从 2 数起），
重跑上面两个块，最多共 3 次，都算在 30 分钟超时线内。别的错误：停下问协调员。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/4-1-prepare-gate.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1216ci/build
cat $R/rc/prepare.txt 2>/dev/null || { echo "ABORT: no rc line for prepare"; exit 3; }
tail -6 $R/logs/prepare.log
grep -q '^rc=0 ' $R/rc/prepare.txt || { echo "ABORT: build prepare --lock did not end with rc=0"; exit 3; }
D=$(git status --porcelain </dev/null | wc -l | tr -d ' ')
[ "$D" = 0 ] || { echo "ABORT: prepare rewrote committed files (dirty=$D); a lock commit is not planned"; git status --porcelain </dev/null; exit 4; }
TREE=""
for t in .work/build/vllm-19f2c20ed4d6-*/src/vllm; do [ "$(git -C $t rev-parse 'HEAD^{tree}' </dev/null 2>/dev/null)" = a3fc638f0867c49f88a97484b66815d8f4b75126 ] && TREE=$t; done
[ -n "$TREE" ] || { echo "ABORT: no prepared vLLM tree has the expected tree a3fc638f0867"; exit 5; }
echo "prepared tree $TREE head $(git -C $TREE rev-parse HEAD </dev/null) tree $(git -C $TREE rev-parse 'HEAD^{tree}' </dev/null)"
echo "$TREE" > ~/rt1216ci/vllm-tree.txt
echo "prepare gate ok"
EOF
```

期望：rc 行 `rc=0 start=… end=…`；日志末尾有 `vllm: prepared 27b970e7f23a (tree a3fc638f0867)` 与 `build inputs ready: .work/build/vllm-…`；
`dirty=0`；`prepared tree … tree a3fc638f0867c49f88a97484b66815d8f4b75126`；`prepare gate ok`。退出 3（rc 不是 0）、4（锁被改写：
不提交，停下问协调员）、5（没有一棵树的 tree 是 `a3fc638f…`）：都走第 7 节。

### 4.2 `build image --apply`（T+18 到 T+28，预计 10 分钟，超时线 25 分钟）

改了 vLLM 的树，这是真构建（12-01 实测 9 分 29 秒）。它拒绝在服务运行时和不干净的检出上构建：生产已停（2.3），检出干净（4.1 门）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/4-2-image.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1216ci/build
[ -e $R/rc/image.txt ] && { echo "ABORT: $R/rc/image.txt already exists"; exit 2; }
nohup setsid bash experiments/2026-12-16-copy31-image/scripts/run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-16-copy31-image/tp4-switched.json build image --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc image 150 '~/rt1216ci/build/rc/image.txt' | tee ~/rt1216ci/4-2-image-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/4-2-image-gate.txt
R=~/rt1216ci/build
cat $R/rc/image.txt 2>/dev/null || { echo "ABORT: no rc line for image"; exit 3; }
tail -4 $R/logs/image.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/image.txt && echo "image gate ok" || { echo "ABORT: build image --apply did not end with rc=0"; exit 3; }
EOF
```

期望：`rc=0 …`，`image gate ok`。不是 0：走第 7 节。

### 4.3 `build distribute --apply`（T+28 到 T+35，预计 7 分钟，超时线 15 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/4-3-distribute.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1216ci/build
[ -e $R/rc/distribute.txt ] && { echo "ABORT: $R/rc/distribute.txt already exists"; exit 2; }
nohup setsid bash experiments/2026-12-16-copy31-image/scripts/run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-16-copy31-image/tp4-switched.json build distribute --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc distribute 90 '~/rt1216ci/build/rc/distribute.txt' | tee ~/rt1216ci/4-3-distribute-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/4-3-distribute-gate.txt
R=~/rt1216ci/build
cat $R/rc/distribute.txt 2>/dev/null || { echo "ABORT: no rc line for distribute"; exit 3; }
tail -4 $R/logs/distribute.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/distribute.txt && echo "distribute gate ok" || { echo "ABORT: build distribute --apply did not end with rc=0"; exit 3; }
EOF
```

### 4.4 镜像门（T+35 到 T+36，预计 1 分钟）

四节点都要有 `spark-ds41f:copy31-image-1`，同一个镜像 ID，vLLM 树标签是 `a3fc638f…`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/4-4-image-labels.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) $(docker image inspect spark-ds41f:copy31-image-1 --format "{{index .Config.Labels \"local.spark-ds41f.vllm.tree\"}} {{.Id}}")"' </dev/null
done | tee ~/rt1216ci/image-labels.txt
TREE=$(awk '{print $2}' ~/rt1216ci/image-labels.txt | sort -u)
ID=$(awk '{print $3}' ~/rt1216ci/image-labels.txt | sort -u)
N=$(grep -c ' a3fc638f0867c49f88a97484b66815d8f4b75126 sha256:' ~/rt1216ci/image-labels.txt)
echo "nodes_with_tree=$N tree=$TREE image_id=$ID"
[ "$N" = 4 ] && [ "$(printf '%s\n' "$ID" | wc -l | tr -d ' ')" = 1 ] && echo "image labels gate ok" || { echo "ABORT: image spark-ds41f:copy31-image-1 is not the same build with tree a3fc638f0867 on all four nodes"; exit 3; }
EOF
```

期望：四行 `<hostname> a3fc638f0867c49f88a97484b66815d8f4b75126 sha256:…`，ID 四行相同，`nodes_with_tree=4`，`image labels gate ok`。

## 5. 发布测试门（T+36 到 T+57，预计 21 分钟）

门的来源：`scripts/release_tests.py` 的四个子命令（`select` / `check` / `gate` / `bundle`，说明见它的 docstring）。基线是 1201 的
那次（`experiments/2026-12-01-sched-yield-qual/receipts/release-tests/results.jsonl`：174 个文件，每个 `status: ok`，带
`passed`/`failed`/`error`/`skipped`）。0875 带来一个新测试文件 `tests/v1/spec_decode/test_concave_copy31_marginal_tau.py`，本分支已把它
分类进 `config/release-tests.json` 的 `gate`（同类 10 个都是 gate），所以这次是 235 个选中、175 个 gate 文件、18 捆。

### 5.1 分型、gate 清单、18 捆、每捆的 docker 命令（T+36 到 T+37）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/5-1-rt-bundles.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-16-copy31-image/scripts/rt_bundles.py "$(cat ~/rt1216ci/vllm-tree.txt)" spark-ds41f:copy31-image-1 c31i /hub/DeepSeek-V4.1-Flash-1214 ~/rt1216ci/release-tests </dev/null; echo "bundles rc=$?"
EOF
```

`rt_bundles.py TREE IMAGE LABEL MODEL_SNAPSHOT OUTDIR`：`check`（期望那行 `235 selected test files: {'gate': 174, 'periodic': 0,
'excluded': 61}; 0 problems`）、`gate`（`175 gate files`）、再按每捆至多 10 个文件分成 `b00` 到 `b17`（做法同 12-01 的
`prepare_bundles.py`，`experiments/2026-12-01-sched-yield-qual/receipts/scripts/`：bundle 在 `~/spark-lab/bundles/c31i/bNN`，每捆的
`candidate.json` 把模型挂载和 `DS41F_SNAPSHOT` 指向本站的 1214，命令是 `scripts/lab.py kernel-local <捆> --dry-run` 的输出，存
`~/rt1216ci/release-tests/cmds/bNN.cmd`）。期望：`bundles rc=0`，最后一行 `bundles ready: 18 (b00..b17), 175 files`。rc 是 1
（分型或 gate 的数不是期望的）或 2（某捆做不出来）：走第 7 节。

### 5.2 把命令与捆拷到三个 worker（T+37 到 T+39）

命令里写死的是 `/home/colin/spark-lab/bundles/c31i/bNN/…`，四个节点同一个路径。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/5-2-rt-copy.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'mkdir -p ~/rt1216ci/release-tests ~/spark-lab/bundles' </dev/null
  scp -r -q ~/rt1216ci/release-tests/cmds $n:rt1216ci/release-tests/ </dev/null
  scp -r -q ~/spark-lab/bundles/c31i $n:spark-lab/bundles/ </dev/null
  ssh -n $n 'echo "$(hostname) bundles=$(ls ~/spark-lab/bundles/c31i | wc -l) cmds=$(ls ~/rt1216ci/release-tests/cmds | wc -l) image=$(docker image inspect spark-ds41f:copy31-image-1 --format "{{.Id}}")"' </dev/null
done
EOF
```

期望：三行 `<hostname> bundles=18 cmds=18 image=sha256:…`，镜像 ID 与 4.4 相同。`scp` 失败：重跑这一步一次；再失败走第 7 节。

### 5.3 四节点起 18 捆（T+39 到 T+40）

头节点 `b00` 到 `b04`，`spark-141e` `b05` 到 `b09`，`spark-a89f` `b10` 到 `b13`，`spark-2fe7` `b14` 到 `b17`，每节点至多 3 捆同时跑
（`scripts/rt_run.sh`，做法同 12-01 的 `launch_rt.sh`）。此时生产停着，GPU 是空的。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/5-3-rt-launch.txt
S=experiments/2026-12-16-copy31-image/scripts/rt_run.sh
D=~/rt1216ci/release-tests
echo "launch $(date -u +%FT%TZ)"
nohup setsid bash ~/nvmodels/spark-ds41f/$S c31i $D 3 b00 b01 b02 b03 b04 >/dev/null 2>&1 </dev/null &
for spec in "spark-141e b05 b06 b07 b08 b09" "spark-a89f b10 b11 b12 b13" "spark-2fe7 b14 b15 b16 b17"; do
  set -- $spec; n=$1; shift
  ssh -n $n "nohup setsid bash ~/nvmodels/spark-ds41f/$S c31i $D 3 $* >/dev/null 2>&1 </dev/null &" </dev/null
done
sleep 10
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) logs=$(ls ~/rt1216ci/release-tests/results/c31i/*.log 2>/dev/null | wc -l)"' </dev/null
done
EOF
```

期望：四行 `containers=` 不大于 3、`logs=` 与它相同或略多。四节点都是 `containers=0 logs=0`：起失败了，抄 5.4 的输出，走第 7 节。

### 5.4 等 18 捆结束（T+40 到 T+55，预计 15 分钟，超时线 45 分钟）

```sh
for i in $(seq 1 90); do
  out=$(ssh -n sparkeb1a 'bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-image/scripts/rt_count.sh' </dev/null 2>&1) || out=""
  echo "$out"
  case "$out" in finished\ 18/18*) break;; esac
  sleep 30
done | tee ~/rt1216ci/5-4-rt-watch.txt
grep -c '^finished 18/18' ~/rt1216ci/5-4-rt-watch.txt
```

`rt_count.sh` 数四节点 `~/rt1216ci/release-tests/results/c31i/*.log` 里带 `rc=` 行的捆，每行 `finished N/18 (head a/5, 141e b/5,
a89f c/4, 2fe7 d/4)`，并列出不是 `rc=0` 的捆。期望：最后一行 `finished 18/18`，最后那个数是 1。90 轮（45 分钟）到了还不是
18/18：抄最后一行，走第 7 节（不自己杀容器；恢复块会核对 `containers=0`，不成立就停在那里报告）。

### 5.5 收齐并与基线逐文件比（T+55 到 T+57）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/5-5-rt-collect.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-16-copy31-image/scripts/rt_collect.py c31i ~/rt1216ci/release-tests ~/rt1216ci/release-tests/collected </dev/null; echo "collect rc=$?"
EOF
```

`rt_collect.py` 读四节点 `~/.cache/spark-lab/compile/release-tests/c31i-bNN/results.jsonl`，写
`~/rt1216ci/release-tests/collected/results.jsonl`，再与基线逐文件比：每个文件 `status: ok`、无失败；基线 174 个都测了；每捆的
日志以 `rc=0` 结尾；逐文件的 `passed/failed/error/skipped` 与基线相同，**除了系列改动的两个文件对应的测试**
（`tests/v1/spec_decode/test_adaptive_verification.py`，0876 自己改了它，加了一个测试；`tests/v1/structured_output/test_copy_draft_bitmask_rows.py`，
它读 0875 改动的 copy-draft 配置字段），其余 172 个必须一致；新文件测了且 `ok`。期望：`collect rc=0`，`release-test gate: PASS`。
rc 是 1（哪一条不过，行都打印了）或 2（某节点读不到）：走第 7 节。只在并发下失败的捆（12-01 的 b12 先例）不重跑，照实报告。

## 6. 三个臂（T+57 到 T+395，预计 338 分钟）

每个臂的启动都是同一段：`scripts/boot-arm.sh ARM 回执名 镜像 开关行数`：`cluster start --replace --apply`，四节点容器事实与
Engram 行写 `~/rt1216ci/boot-<回执名>.txt`，打印 `reused_true=… written_zero=… written_positive=… reused_false=…`，再跑
`scripts/boot-gate.sh`（**本窗口的三个数是翻过来的：`reused_true=8`、`written_positive=0`、`reused_false=0`**；另外核命令行里是
1214、镜像 tag 与 ID、profile 标签、dev 模式 1 行、开关行数）。退出码：2 文件缺，3 Engram，4 命令行，5 镜像或 profile，6 环境，
7 没在跑。`boot rc=0` 才往下。

Arm 1 的七个开关（`tp4-switched-arm1-dev.json`，与 12-13 的 `screen-1201-arm1-dev.json` 逐字相同）：
`SPARK_DS41F_C1_CONCAVE_COPY=1`、`SPARK_DS41F_COPY_INITIAL_DRAFTS=8`、`SPARK_DS41F_COPY_MAX_DRAFTS=31`、`SPARK_DS41F_COPY_MIN_MATCH=16`、
`SPARK_DS41F_MARGINAL_TAU=1`、`SPARK_DS41F_MARGINAL_TAU_CAP=0.25`、`SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU=1`。对照臂和 Arm 0 一个都不设。

六次确定性的命令原样用（出处：`experiments/2026-12-15-ds1214-qualification/window-brief.md` 第 449–454 行，在 `site/on-main` 上；
`--tokens 192 --long-lines 700 --wide` 三个参数只属于 r6g 那个工具，`sonar_determinism.py` 不带）。套件命令的参数照
`suites-window-brief.md`（`a495e833a200`）的 4.3、4.4：`--compare none --allow-mismatch --cool-below 60 --cool-timeout 900`；只换 arm
路径、套件、label、output。**热保护**：bench 自带的守卫在任一节点 GPU 离降频线 5 °C 以内时中止整个套件（不受 `--cool-below`
控制；12-13 在 141e 上 83 °C 中止过一次）。套件被中止：被中止的行记为**未测**，不重跑，不加任何参数，抄 `HALT:` 那一行，
用 `escalation` 回报，最多等 10 分钟裁定；没有裁定就按本任务书继续下一步。

时间不够时的跳过规则只在第 11 节写一次。

### 6.1 Arm 0，第一次启动：启动门、六次确定性、代理负载（T+57 到 T+79，预计 22 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-1-arm0-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-image/scripts/boot-arm.sh experiments/2026-12-16-copy31-image/tp4-switched-arm0-dev.json arm0-b1 spark-ds41f:copy31-image-1 0 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-1-arm0-b1-det.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-image/tp4-switched-arm0-dev.json
URL=http://127.0.0.1:8000
mkdir -p ~/rt1216ci/arm0/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1216ci/arm0/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1216ci/arm0/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216ci/arm0/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216ci/arm0/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1216ci/arm0/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1216ci/arm0/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label arm0-r1 --output ~/rt1216ci/suites/proxy/arm0-r1 </dev/null; echo "proxy rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（末行 `boot gate ok (arm0-b1)`，之前一行 `reused_true=8 written_zero=8 written_positive=0 reused_false=0`）；六次
都生成了文件；`proxy rc=0`。

### 6.2 Arm 0，第二次启动：启动门、六次确定性、硬门、代理负载（T+79 到 T+102，预计 23 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-2-arm0-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-image/scripts/boot-arm.sh experiments/2026-12-16-copy31-image/tp4-switched-arm0-dev.json arm0-b2 spark-ds41f:copy31-image-1 0 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-2-arm0-b2-det.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-image/tp4-switched-arm0-dev.json
URL=http://127.0.0.1:8000
mkdir -p ~/rt1216ci/arm0/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1216ci/arm0/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1216ci/arm0/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216ci/arm0/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216ci/arm0/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1216ci/arm0/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1216ci/arm0/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label arm0-r2 --output ~/rt1216ci/suites/proxy/arm0-r2 </dev/null; echo "proxy rc=$?"
date -u +%FT%TZ
EOF
```

### 6.3 Arm 0 的确定性硬门（T+102，预计 1 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-3-arm0-det-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1216ci/arm0/det-b1 ~/rt1216ci/arm0/det-b2 </dev/null; echo "det-compare rc=$?"
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1216ci/arm0/det-b1 ~/rt1216ci/arm0/det-b2 </dev/null; echo "det-record rc=$?"
EOF
```

期望：`det_compare.py` 十二行 `identical=True tokens=192`、`across det-b2 and det-b1: every run equals its counterpart`、
`det-compare rc=0`；`det_record.py` 末两行 `across det-b2 and det-b1: every run equals its counterpart`、`record: 12 of 12 lines equal the
record in fields 1-8; all repeats agree`、`det-record rc=0`。两个 rc 都是 0 才过。任一不是 0：即停（硬规则第 4 条），把两个脚本的
输出原样抄下，走第 7 节。`det_record.py` 的 12 行是：两种启动各 6 行，每行 8 个字段与记录里同启动、同那次运行的 8 个字段逐字
相同；记录是 12-15 的 `4-det2.txt`（`site/on-main` 上，来自 `e6e05d786`）。

### 6.4 对照臂，第一次启动：启动门、六次确定性对记录、release-eb1a（T+102 到 T+163，预计 61 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-4-ctrl-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-image/scripts/boot-arm.sh experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json ctrl-b1 spark-ds41f:1201 0 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-4-ctrl-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1216ci/ctrl/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1216ci/ctrl/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1216ci/ctrl/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216ci/ctrl/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216ci/ctrl/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1216ci/ctrl/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1216ci/ctrl/det-b1/r6g_txt.txt </dev/null
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1216ci/ctrl/det-b1 </dev/null; echo "det-record rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（镜像 `spark-ds41f:1201`，同样 `reused_true=8 written_zero=8 written_positive=0 reused_false=0`）；
`det-record rc=0`（末行 `record: 6 of 6 lines equal the record in fields 2-8; all repeats agree`）。不是 0：说明今天的生产自己在温度 0
下就不等于 12-15 的记录，Arm 0 的硬门无从判起：即停，走第 7 节。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-4-ctrl-b1-rel.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json
mkdir -p ~/rt1216ci/suites/rel
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite release-eb1a --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ctrl-b1 --output ~/rt1216ci/suites/rel/ctrl-b1 </dev/null; echo "rel rc=$?"
date -u +%FT%TZ
EOF
```

期望：`rel rc=0`，`~/rt1216ci/suites/rel/ctrl-b1/` 下九步的文件都在（`model.json.gz`、`grid.json`、`c16.json`、`c8.json`、`poisson.json`、
`stall-3.json`、`stall-11.json`、`stall-15.json`、`prefill.json`、`suite.json`）。

### 6.5 对照臂，第二次启动：启动门、release-eb1a、代理负载两次、sampled（T+163 到 T+248，预计 85 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-5-ctrl-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-image/scripts/boot-arm.sh experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json ctrl-b2 spark-ds41f:1201 0 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-5-ctrl-b2-rel.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite release-eb1a --corpus ~/rt1216ci/suites/rel/ctrl-b1/model.json.gz --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ctrl-b2 --output ~/rt1216ci/suites/rel/ctrl-b2 </dev/null; echo "rel rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-5-ctrl-proxy.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ctrl-r1 --output ~/rt1216ci/suites/proxy/ctrl-r1 </dev/null; echo "proxy rc=$?"
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ctrl-r2 --output ~/rt1216ci/suites/proxy/ctrl-r2 </dev/null; echo "proxy rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-5-ctrl-sampled.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json
mkdir -p ~/rt1216ci/suites/sampled
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite sampled --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ctrl --output ~/rt1216ci/suites/sampled/ctrl </dev/null; echo "sampled rc=$?"
date -u +%FT%TZ
EOF
```

sampled 只记录（c1、c8、c16 各一步，对照与 Arm 1 各一次，6.8 出表）；它不在 item 101 的门里：Arm 1 对对照的任一步低于
−2.5 % 时在汇报里单列，不停车。`rel`、两次 `proxy` 的期望都是 `rc=0`。

### 6.6 Arm 1，第一次启动：启动门、六次确定性对记录、release-eb1a（T+248 到 T+309，预计 61 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-6-arm1-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-image/scripts/boot-arm.sh experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json arm1-b1 spark-ds41f:copy31-image-1 7 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-6-arm1-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1216ci/arm1/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1216ci/arm1/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1216ci/arm1/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216ci/arm1/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216ci/arm1/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1216ci/arm1/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1216ci/arm1/det-b1/r6g_txt.txt </dev/null
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1216ci/arm1/det-b1 </dev/null; echo "det-record rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（启动门那行的末尾 `switch_lines=7 x4`，`reused_true=8 written_zero=8 written_positive=0 reused_false=0`）；
`det-record rc=0`。开关全开时温度 0 的输出仍须与记录逐字相同（12-13 的 Arm 1 也是这样过的）；不是 0：即停，走第 7 节。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-6-arm1-b1-rel.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite release-eb1a --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label arm1-b1 --output ~/rt1216ci/suites/rel/arm1-b1 </dev/null; echo "rel rc=$?"
date -u +%FT%TZ
EOF
```

### 6.7 Arm 1，第二次启动：启动门、release-eb1a、代理负载两次、sampled（T+309 到 T+393，预计 84 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-7-arm1-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-image/scripts/boot-arm.sh experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json arm1-b2 spark-ds41f:copy31-image-1 7 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-7-arm1-b2-rel.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite release-eb1a --corpus ~/rt1216ci/suites/rel/arm1-b1/model.json.gz --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label arm1-b2 --output ~/rt1216ci/suites/rel/arm1-b2 </dev/null; echo "rel rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-7-arm1-proxy.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label arm1-r1 --output ~/rt1216ci/suites/proxy/arm1-r1 </dev/null; echo "proxy rc=$?"
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label arm1-r2 --output ~/rt1216ci/suites/proxy/arm1-r2 </dev/null; echo "proxy rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-7-arm1-sampled.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite sampled --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label arm1 --output ~/rt1216ci/suites/sampled/arm1 </dev/null; echo "sampled rc=$?"
date -u +%FT%TZ
EOF
```

### 6.8 表（纯 Python，不占 GPU；恢复之后也可以跑，`|| true`：它只是记录）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-8-tables.txt
cd ~/nvmodels/spark-ds41f
python3 scripts/sonar_table.py --suites-dir ~/rt1216ci/suites --reference-repeat ctrl-b2 release-eb1a arm1-b1 ctrl-b1 ctrl-b2 arm1-b2 </dev/null || true
python3 scripts/sonar_table.py --suites-dir ~/rt1216ci/suites --reference-repeat ctrl-r2 c1-tool-proxy arm1-r1 ctrl-r1 ctrl-r2 arm1-r2 </dev/null || true
python3 scripts/sonar_table.py --suites-dir ~/rt1216ci/suites --reference-repeat ctrl-r2 c1-tool-proxy arm0-r1 ctrl-r1 ctrl-r2 arm0-r2 </dev/null || true
python3 scripts/sonar_table.py --suites-dir ~/rt1216ci/suites sampled arm1 ctrl </dev/null || true
EOF
```

### 6.9 Arm 1 对同日对照的门（item 101 的 done-means）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-9-arm1-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-16-copy31-image/scripts/arm_gate.py release ~/rt1216ci/suites/rel/ctrl-b1 ~/rt1216ci/suites/rel/ctrl-b2 ~/rt1216ci/suites/rel/arm1-b1 ~/rt1216ci/suites/rel/arm1-b2 </dev/null; echo "arm1 gate rc=$?"
EOF
```

`arm_gate.py release` 用 Sonar 自己的比较（`compare`，与 `sonar_table.py` 同一个函数），一对启动一个数（对照 b1 对 Arm 1 b1、对照 b2
对 Arm 1 b2；缺一次的启动对就不算，并打印 `left out`），门判两对的平均：

| 指标 | 过 | 停下报协调员 | 不过 |
| --- | --- | --- | --- |
| c16、c8 的 `decode tok/s, paired` | ≥ −1.00 % | −2.00 % 到 −1.00 % | < −2.00 % |
| poisson 的 `decode tok/s, paired` | ≥ 0.00 % | −1.50 % 到 0.00 % | < −1.50 % |
| prefill 三档（32,768 / 131,072 / 262,144 tok/s） | 每档都在 −2.00 % 到 +2.00 % | 某档在 −3.00 % 到 −2.00 %，或高于 +2.00 % | 某档 < −3.00 % |

期望：末行 `release gate: PASS`，`arm1 gate rc=0`。rc=3（末行 `STOP: …`）：**停在这一步，用 `escalation` 把整段输出发给协调员，
等裁定**；服务保持 Arm 1 不动。rc=1（`FAIL`）或 2（读不出记录）：走第 7 节。两次 Arm 1 的 release-eb1a 只跑了一次（按第 11 节跳过
了 6.7 的那一份）时，门按一对判，汇报里写明「一次启动」。

### 6.10 代理负载 c1_copy_edit 的门

**这个负载是什么**：`experiments/2026-12-16-copy31-image/c1-tool-proxy/suite.json`，一步的套件（格式同 `config/suites/*.json`）：
一条流（c1），64 条工具调用风格的编辑提示（`c1-tool-proxy/prompts.jsonl`，由 `scripts/make_c1_tool_prompts.py` 确定性地生成：
每条是一份约 500 词、含六个拼错词的文件，要求只回答一个 JSON 工具调用 `apply_edit`，`new_text` 里给出改好的全文），贪心、思考关、
自然长度（上限 4,096 token），预热 60 秒、计量 300 秒。请求不挂 `tools`：调用以文本写出，因为 Sonar 的流计数只在块里有文本或
token id 时才算输出，工具调用增量是否带 token id 没有离线验证过。**它不是上游的 c1_edit，与 +34.4 % 不可比**：上游记录
（`git show 0e9623b89:experiments/2026-12-04-concave-copy31-marginal-tau/README.md`）只有结果表——第 30 行 `stock-1126` 的 `c1_edit`
列是 `256.6`，第 41 行 `2-Boot Mean` 的 `c1_edit` 列是 `+34.4%`——它说评估器是 `speed_suite.py`，那个脚本不在任何树里。上游定义
**业主 12-16 裁定不补**（原因：代理负载的结论对本站够用），不向 christopherowen 要定义，不留待办。

**怎么读**：三个臂各两次（6.1、6.2 的 Arm 0；6.5 的对照；6.7 的 Arm 1），每次的值都报，不只报均值。要回答的只有一个问题：同一个
代理负载上 Arm 1 对 Arm 0 差多少。门只有一条：

| 比较 | 判法 |
| --- | --- |
| Arm 1 − Arm 0 | 报出来（每次一对、两次平均各一行），不设通过线 |
| Arm 0 − 对照（两臂各取两次的平均） | 在 ±2.00 % 内：Arm 1 的差可归因于开关；超出：`STOP`，停下报协调员 |

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216ci/6-10-proxy-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-16-copy31-image/scripts/arm_gate.py proxy ~/rt1216ci/suites/proxy/ctrl-r1 ~/rt1216ci/suites/proxy/ctrl-r2 ~/rt1216ci/suites/proxy/arm0-r1 ~/rt1216ci/suites/proxy/arm0-r2 ~/rt1216ci/suites/proxy/arm1-r1 ~/rt1216ci/suites/proxy/arm1-r2 </dev/null; echo "proxy gate rc=$?"
EOF
```

期望：六行每次的 `output tok/s`，`Arm 1 - Arm 0 …% (reported, no line)`，`Arm 0 - control …% -> PASS`，`proxy gate rc=0`。
rc=3（`STOP`）：停下报协调员（服务保持 Arm 1）；rc=2（某一次的 `c1_tool.json` 读不出）：把那一行抄下，同样停下报协调员。

## 7. 恢复生产（T+395 到 T+401，预计 6 分钟；硬线见第 11 节）

回到切换前的生产：停掉最后启动的那个臂 → 四节点退回 `PROD_SHA`（1.3b 记下的；`config/cluster.json` 在它是 1214 的生产配置）→
从它启动 → 核对。**不删任何 `.packed`**：权重没换，启动必须看到 8 行 `reused=True`。即停条件成立时也是这一节。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1216ci/7-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
ACTIVE=$(cat ~/rt1216ci/active-arm.txt 2>/dev/null || echo config/cluster.json)
echo "stopping what was started from $ACTIVE"
./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rt1216ci/restore-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rt1216ci/restore-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach $PROD_SHA </dev/null; git -C ~/nvmodels/spark-ds41f branch -D site/copy31-image >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rt1216ci/restore-checkouts.txt
[ "$(grep -c " $PROD_SHA dirty=0\$" ~/rt1216ci/restore-checkouts.txt)" = 4 ] || { echo "ABORT: a node is not back at $PROD_SHA clean; nothing started"; exit 4; }
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"
date -u +%FT%TZ
EOF
```

退出码：3 停不下来（什么都不启动，`escalation`）；4 有节点回不到 `PROD_SHA` 或不干净（什么都不启动；把 `restore-checkouts.txt`
抄进 `escalation`）；`restore start rc` 不是 0：`escalation`，不重试超过一次。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1216ci/7-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=')\"" </dev/null
done | tee ~/rt1216ci/verify-nodes.txt
while read -r line; do
  n=$(printf '%s\n' "$line" | awk '{print $1}')
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n HEAD" "$(f sha)" "$PROD_SHA"
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image tag" "$(f image)" spark-ds41f:1201
  need "$n image id" "$(f id)" sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n model paths" "$(f paths)" 1
  need "$n names 1214" "$(f is1214)" 1
  need "$n dev mode lines" "$(f dev)" 0
done < ~/rt1216ci/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1216ci/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rt1216ci/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rt1216ci/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rt1216ci/restore-engram.txt)" 0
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
是本站的固定建议，12-15 的三个窗口都是这样）并 `PASS doctor --live rc = 0`。任何 `FAIL` 行或退出 6：生产已经起来，把 FAIL 行原样
抄进 `escalation`，不要自己重启。

## 8. 收尾（T+401 到 T+403，预计 2 分钟）

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：
   `ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. hold 按业主的指示（派工的 `HOLD_END`）：`keep` 是改写 rule 与 note、保留 `holder` 与 `since`、心跳继续；`remove` 是删掉
   `~/spark-hold.json`（`hold.py` 发现文件没了就自己退出）。两种都不启第二个心跳。

```sh
ssh sparkeb1a "HOLD_END=$HOLD_END bash -s" <<'EOF' | tee ~/rt1216ci/8-hold.txt
case "$HOLD_END" in
  keep)
    python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-16-copy31-image/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the copy31 candidate image window (item 101); hold kept on the owner's instruction"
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

3. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
mkdir -p ~/rt1216ci/head
scp -r -q sparkeb1a:rt1216ci/build sparkeb1a:rt1216ci/release-tests 'sparkeb1a:rt1216ci/boot-*.txt' sparkeb1a:rt1216ci/arm0 sparkeb1a:rt1216ci/ctrl sparkeb1a:rt1216ci/arm1 sparkeb1a:rt1216ci/suites sparkeb1a:rt1216ci/image-labels.txt sparkeb1a:rt1216ci/restore-*.txt sparkeb1a:rt1216ci/verify-nodes.txt sparkeb1a:rt1216ci/nodes-head.txt sparkeb1a:rt1216ci/prod-sha.txt ~/rt1216ci/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls ~/rt1216ci/head
```

没全拷到：抄那一行，回报里写明缺了什么，不重试超过一次，不往下追。

## 9. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败、一次 `scp` 失败）可以重跑同一步一次；连续两次失败即停。
- 4.1 的 `build prepare --lock` 因网络错误重试，最多共 3 次（4.1 的规则）。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续。
- 套件被热保护中止：记未测、不重跑、不加参数，回报后继续下一步。
- 时间不够：只按第 11 节的规则跳过，跳过的步骤在汇报里单列。
- 不允许：改补丁、仓库文件；`--change-shape`；`cluster sync`；rsync 脏工作树；在节点上 `git commit`；删 `.packed`；重跑失败的
  构建步（除 4.1 的网络重试）或失败的启动超过一次；给套件加 6 节参数之外的任何参数。

## 10. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`（权重不换），发布测试的容器由用户 `colin` 起（12-01、12-15 的发布测试都没有 sudo），Engram 目录
只 `ls -l`。任何一步若看起来绕不开 sudo：停下问协调员，不自己加。`grep -n 'sudo'` 在本任务书正文里命中的行都是说明（本节与
硬规则），**命令行 0 条**；离线检查器 `scripts/brief_check.py` 逐块列出并断言这个数。

## 11. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、只读预检、记生产提交、取分支与打 bundle） | T+0 到 T+4 | 4 min | 10 min | 切换任务书实测约 4 分钟；本窗口不算 52 GB × 4 的哈希，加一次 1.3b |
| 2 hold 与停产 | T+4 到 T+5 | 1 min | 3 min | 切换任务书实测：hold 3 秒，停产约 10 秒 |
| 3 中继四节点 | T+5 到 T+6 | 1 min | 3 min | 切换任务书实测约 34 秒 |
| 4.1 `build prepare --lock` | T+6 到 T+18 | 12 min | 30 min | 12-01 实测 7 分钟（输入已部分就绪）；首次取基座与打 748 个补丁留到 12 分钟 |
| 4.2 `build image --apply` | T+18 到 T+28 | 10 min | 25 min | 12-01 实测 9 分 29 秒 |
| 4.3 `build distribute --apply` | T+28 到 T+35 | 7 min | 15 min | 12-01 实测 6 分 16 秒 |
| 4.4 镜像门 | T+35 到 T+36 | 1 min | 2 min | 四条 ssh，秒级 |
| 5.1 到 5.3 分型、分捆、拷贝、起 | T+36 到 T+40 | 4 min | 11 min | 12-01 的准备是脚本化的，秒到分钟级 |
| 5.4 等 18 捆 | T+40 到 T+55 | 15 min | 45 min | 12-01 实测 13 分钟（TileLang 缓存是热的） |
| 5.5 收齐与比对 | T+55 到 T+57 | 2 min | 6 min | 12-01 的 `collect_rt.py` 分钟级 |
| 6.1 Arm 0 启动 1（启动门 3、确定性 12、代理 7） | T+57 到 T+79 | 22 min | 40 min | 12-15 实测：启动约 3 分钟，六次确定性约 11 分钟；代理负载未实测，按 6 分钟估 |
| 6.2 Arm 0 启动 2（同上，加硬门 1） | T+79 到 T+102 | 23 min | 42 min | 同 6.1 |
| 6.3 Arm 0 确定性硬门 | T+102 | <1 min | 1 min | 纯读文件 |
| 6.4 对照启动 1（启动门 3、确定性 12、release-eb1a 46） | T+102 到 T+163 | 61 min | 95 min | 12-15 实测：release-eb1a 约 46 分钟 |
| 6.5 对照启动 2（启动门 3、release-eb1a 46、代理 14、sampled 22） | T+163 到 T+248 | 85 min | 140 min | 12-15 实测：sampled 约 22 分钟 |
| 6.6 Arm 1 启动 1 | T+248 到 T+309 | 61 min | 95 min | 同 6.4 |
| 6.7 Arm 1 启动 2 | T+309 到 T+393 | 84 min | 135 min | 同 6.5 |
| 6.8 到 6.10 表与两道门 | T+393 到 T+395 | 2 min | 5 min | 纯读文件 |
| 7 恢复与核对 | T+395 到 T+401 | 6 min | 15 min | 12-13 实测：停与退回 10 秒、启动 80 秒（复用 Engram）、核对 16 秒；留余量 |
| 8 收尾 | T+401 到 T+403 | 2 min | 4 min | 刷新或撤除 hold 与取回证据约 1 分钟 |
| 硬线（默认） | T+540 | | | 派工可以用 `WINDOW_HARD_MIN` 改 |

全程预计 **403 分钟（6 小时 43 分）**。硬线默认 **T+540（9 小时）**：到线仍未开始第 7 节就跳到第 7 节。

**跳过规则（只在这里写一次）**。每一步开始之前算 `left = WINDOW_HARD_MIN - 已用分钟`。按预计时长，全程需要 403 分钟，留 77 分钟
余量。时间不够时按这个顺序跳，条件不满足的那一份跳过，其余不跳；被跳过的套件不补跑，在汇报里单列：

| 要开始的步 | 条件 | 依据（它之后必须做的最坏时长） |
| --- | --- | --- |
| 6.5 对照的 `sampled` | `left >= 287` | sampled 46 + Arm 1 启动 1 的 105（启动 6、确定性 24、release 75）+ Arm 1 启动 2 的必须部分 111（启动 6、release 75、代理 30）+ 门 5 + 恢复 15 + 收尾 4 |
| 6.5 对照的 release-eb1a | `left >= 315` | release 75 + Arm 1 两次启动的必须部分 105 + 111 + 门 5 + 恢复 15 + 收尾 4 |
| 6.7 Arm 1 的 `sampled` | `left >= 70` | sampled 46 + 门 5 + 恢复 15 + 收尾 4 |
| 6.7 Arm 1 的 release-eb1a | `left >= 134` | release 75 + 代理 30 + 门 5 + 恢复 15 + 收尾 4 |
| 6.6、6.7 的代理负载（每臂两次） | 总是跑 | 每次 15 |
| 7 恢复 | 总是在 `left >= 19` 时开始 | 恢复 15 + 收尾 4 |

按默认硬线 540 分钟和预计时长，各步开始时的 `left` 是：6.5 的 release 374、6.5 的 sampled 314、6.7 的 release 228、6.7 的
sampled 168，都在条件之上。硬线取 480 分钟时：6.5 的 `sampled` 开始时 `left` 是 254，小于 287，**跳过**（它只是记录项，Arm 1 的
两次 release 才是门）；其余三份都跑，约 T+381 恢复。

## 12. 回执落盘与带回证据

- 本机 `~/rt1216ci/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、`2-watchdog`（若做了）、
  `2-hold`、`2-stop`、`3-relay`、`4-1-prepare`、`4-1-prepare-wait`、`4-1-prepare-gate`、`4-2-image`、`4-2-image-wait`、
  `4-2-image-gate`、`4-3-distribute`、`4-3-distribute-wait`、`4-3-distribute-gate`、`4-4-image-labels`、`5-1-rt-bundles`、`5-2-rt-copy`、
  `5-3-rt-launch`、`5-4-rt-watch`、`5-5-rt-collect`、`6-1-arm0-b1-boot`、`6-1-arm0-b1-det`、`6-2-arm0-b2-boot`、`6-2-arm0-b2-det`、
  `6-3-arm0-det-gate`、`6-4-ctrl-b1-boot`、`6-4-ctrl-b1-det`、`6-4-ctrl-b1-rel`、`6-5-ctrl-b2-boot`、`6-5-ctrl-b2-rel`、
  `6-5-ctrl-proxy`、`6-5-ctrl-sampled`、`6-6-arm1-b1-boot`、`6-6-arm1-b1-det`、`6-6-arm1-b1-rel`、`6-7-arm1-b2-boot`、
  `6-7-arm1-b2-rel`、`6-7-arm1-proxy`、`6-7-arm1-sampled`、`6-8-tables`、`6-9-arm1-gate`、`6-10-proxy-gate`、`7-restore`、`7-verify`、
  `8-hold`；`head/`（取回的回执）。
- 头节点 `~/rt1216ci/`：`build/`（`logs/`、`rc/`）、`vllm-tree.txt`、`release-tests/`（`manifests/`、`cmds/`、`results/c31i/`、
  `collected/results.jsonl`）、`image-labels.txt`、`nodes-head.txt`、`prod-sha.txt`、`active-arm.txt`、`boot-*.txt`、`arm0/det-b1/`、
  `arm0/det-b2/`、`ctrl/det-b1/`、`arm1/det-b1/`、`suites/rel/`、`suites/proxy/`、`suites/sampled/`、`restore-stopped.txt`、
  `restore-checkouts.txt`、`restore-engram.txt`、`verify-nodes.txt`、`hb.log`（新建心跳时）。
- 汇报里照抄：四节点别名核对；预检表每项的实际值；1.3b 的 `prod_sha=`；停产前后四节点 `containers=` 与在途读数；中继的四行；构建
  三步的 rc 行与 prepare 门的输出；镜像门的四行；发布测试的 `check` 行、`bundles ready` 行与 `release-test gate` 行；每次启动的
  `reused_true=…` 行与 `boot gate ok`；六次确定性的三段输出与三个 `det-… rc=`；6.9、6.10 两个门的整段输出；6.8 的表；7 节的
  `restore verify ok` 与 Engram 三行；hold 的最终文本；每一步的起止时间与 rc；偏离、跳过和没做的步骤。
