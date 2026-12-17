# 窗口任务书：预填充第一组筛选（P1a grouped MoE GEMM warp specialization 开关；P2 空闲预填充块 12,288；spark-eb1a；只筛不升）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-17-prefill-p1a-p2-prep/`。模型行：
`--agent omp --model local1api/glm-5.4 --effort high`。结构照 `experiments/2026-12-16-copy31-release/window-brief.md`
（下称切换任务书）：hold、只读预检、取提交打 bundle 都在停产之前；集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**跑什么**：生产现在是 `spark-ds41f:copy31-image-1`（vLLM 0001..0876，748 补丁；1214 权重；`config/cluster.json` 的
`tp4-switched-eb1a`，七个 copy31 开关全开，`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`，阈值 16,288）。本窗口只筛两个候选，
**不做 promotion 提交，不 push，不碰权重**：

| 臂 | 配置文件 | 镜像 | `--long-prefill-token-threshold` | 与谁只差什么 |
| --- | --- | --- | ---: | --- |
| 同日对照 `control` | `experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json` | `spark-ds41f:copy31-image-1` | 16,288 | 此刻生产 + `VLLM_SERVER_DEV_MODE=1`（套件的 engine grid 需要 dev RPC） |
| P1a | `experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a-dev.json` | `spark-ds41f:prefill-p1a-1` | 16,288 | 对对照只差新镜像：vLLM 0877 去掉 `grouped_fp8_fp4_gemm` 的 `TL_DISABLE_WARP_SPECIALIZED`（vLLM 0001..0877，749 补丁） |
| P2 | `experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p2-dev.json` | `spark-ds41f:copy31-image-1` | 12,288 | 对对照只差一个 serve 选项 `--long-prefill-token-threshold 12288`（保留 `--max-num-batched-tokens 16384`、96 行 capture ladder、tier 8,192） |

**套件**：`experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json`（三步，约 16-18 分钟一次）：`grid`
（engine grid，100 replays，decode 步长 20 形状）、`c16`（16 流 closed，60 s 预热 + 300 s 计量，decode 吞吐）、`prefill`
（真实文本冷预填充 32,768 / 131,072 / 262,144，各 3 次重复）。三步的步骤和参数与 `config/suites/release-eb1a.json`
的同名步骤相同，只删了 model / c8 / poisson / stall。每个臂启动两次，每次：启动门 + 六次确定性（11 分钟）+ 套件（16-18 分钟）。

**三道判法**（每道的中间带写死，窗口 worker 不现定）：

1. **启动门**（`scripts/boot-arm.sh` / `boot-gate.sh`）：每次启动四节点必须 `reused_true=8 written_zero=8 written_positive=0
   reused_false=0`（镜像变或配置变、权重不变，`reused=False` 或写了字节都停），模型 `/hub/DeepSeek-V4.1-Flash-1214`，
   镜像 tag 与四节点同一个 image id，profile 标签等于臂路径，命令带该臂的 `--long-prefill-token-threshold` 和
   `--max-num-batched-tokens 16384`，环境带 7 条 copy31 开关、`SPARK_DS41F_PREFILL_CHUNK_TIER=8192` 和 1 条 dev 行。
2. **确定性硬门**：每个臂两次启动各六次（两条 `sonar_determinism.py` 各两次 + 两条 `token_determinism_text.py --tokens 192
   --long-lines 700 --wide`）；同一臂两次启动之间 `det_compare.py` rc=0；**臂与同日对照逐字段相同**（`scripts/det_same.py`
   rc=0：六个 run 的 `identical`、`tokens` 和四个摘要）。P1a 改了 kernel，必须逐位与生产相同；P2 改了块边界，确定性
   工具的最长提示约 10.4K token，在 12,288 阈值下仍是一块，所以摘要也必须与生产相同（若变了，停下报协调员）。
   `det_record.py` 对 12-15 的 12 行记录只是记录项（等于记等于，不等于照常跑）。
3. **筛选门**（`scripts/arm_gate.py screen`，同日对照对臂，两对启动取平均；缺一次启动只按剩下的一对判并写明）：

| 指标 | 过 | 停（报协调员，等裁定） | 不过（回滚） |
| --- | --- | --- | --- |
| c16 `decode tok/s, paired` | ≥ −1.00 % | −2.00 % 到 −1.00 % | < −2.00 % |
| grid `decode geometric mean (20)`（步长，正数是变慢） | ≤ +1.00 % | +1.00 % 到 +2.00 % | > +2.00 % |
| prefill 三档（32,768 / 131,072 / 262,144 tok/s） | 每档 ≥ −2.00 %（正数照报，无上限） | 某档在 −3.00 % 到 −2.00 % | 某档 < −3.00 % |

**出口判据**：全部启动门/镜像门/构建门/确定性硬门过、两个臂的 `arm_gate.py screen` 都打印 `PASS` 并跑完 6 次启动 →
恢复生产（第 6 节）→ 收尾（第 7 节）→ 汇报。`STOP`：停在那一步，用 `escalation` 把整段输出发协调员，保持服务不动等裁定；
不继续下一个臂。`FAIL`、任何硬门失败、任何超时线、`WINDOW_HARD_MIN` 硬线：走第 6 节恢复生产并核对，再汇报。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/prefill-p1a-p2-prep` 已推到 fork，`WINDOW_SHA` 是它的完整
40 位；执行前由协调员确认 hold 在（沿用分支，见 2.2）；业主给定 `WINDOW_HARD_MIN` 与 `HOLD_END`。本窗口**按设计没有
sudo**（第 9 节）；派工没列到的 sudo 一律降级为不带 sudo 并报告。**本窗口不跑发布测试门**：P1a 只改一个 pass 配置，
不加测试文件，`config/release-tests.json` 175 个 gate 文件不变；若业主选中，发布测试门与完整质量评测放到资格窗口。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（hostname
`spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname `spark-141e`，rank 3）。本机片段一律
`ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`。
每个节点的检出在 `~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处，同名不同机：本机 `~/rt1217pp/`（新目录）：每个 `ssh … | tee ~/rt1217pp/N-名字.txt` 的输出，`tee` 在本机执行。
头节点的 `~/rt1217pp/`：构建日志与 rc、镜像标签、启动回执、确定性文件、套件输出目录，都在检出之外。每一步记下起止时间
（片段自带 `date -u`）。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒，之后用
`echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc 送不过去），
远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条
`python3 …`、每条 `bash …/scripts/…`、每条远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否
结束只看它的 `rc=` 行，不看 `pgrep`**：构建三步和套件都是同步命令（`run-step.sh` 包构建三步并 `nohup setsid` 起）。

## 0. 硬规则

- 不改补丁、不改仓库里的任何文件、不 `git commit`（节点上没有 git 身份；`build prepare --lock` 若改写了文件就停下，见 4.1）、
  不向 `origin` 或 `fork` push、不 `cluster sync`、不 `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`、不直接
  `docker build`（只用 `build image --apply`）。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停并恢复**（任一条成立：跳到第 6 节恢复生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 构建三步任何一步 rc 不是 0（4.1 的网络重试除外），或 4.1 的 prepare 门、4.4 的镜像门任何一样不过；
  3. 任何一次启动后的启动门（`boot-arm.sh`）退出非 0，或启动日志出现 `KernelNotPreparedError`；
  4. 确定性硬门不过：`det-compare rc` 不是 0、`det-same rc` 不是 0，或六次里有 `identical=False` / `tokens≠192`；
  5. 筛选门打印 `FAIL`（rc=1），或读不出套件记录（rc=2）；
  6. 任何一步超过第 10 节表里的超时线；
  7. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 6 节，就跳到第 6 节；任何一步开始前 `left = WINDOW_HARD_MIN - 已用分钟 < 40`
     就不再发新启动，跳到第 6 节（跳过的启动在汇报里单列）。
- **停在那一步等裁定**（不发新请求，不恢复；用 `escalation` 报协调员）：筛选门打印 `STOP`（rc=3）；套件被热保护中止
  （`HALT:` 行）或 `suite rc` 不是 0。协调员裁定后继续或恢复。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/prefill-p1a-p2-prep 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-300}"
HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后先停心跳再撤除 hold）}"
mkdir -p ~/rt1217pp
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee ~/rt1217pp/0-dispatch.txt
wait_rc() { for i in $(seq 1 "$2"); do out=$(ssh -n sparkeb1a "cat $3 2>/dev/null" </dev/null 2>/dev/null) || out=""
  [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }; sleep 10; done; echo "TIMEOUT: no rc line in $3 after $2 polls"; return 1; }
```

`PROD_SHA` 在 1.3b 之后设：`PROD_SHA=$(…)`，值是 1.3b 那行 `prod_sha=` 后面的 40 位。`wait_rc 名字 轮次数 头节点文件`：每 10 秒
读一次头节点上的 rc 文件，读到就打印并返回 0；轮询用完打印 `TIMEOUT` 并返回 1（算超线，走第 6 节）。

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1217pp/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1217pp/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/1-precheck.txt
mkdir -p ~/rt1217pp
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls -l --time-style=+%FT%TZ ~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/*.packed 2>&1 | sed "s/^/engram: /"' </dev/null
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
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| Engram 目录 | 每节点恰好两个 `.packed` 文件（每个约 26 GB）：`engram-layer1-tp4-rank<R>.packed`、`engram-layer14-tp4-rank<R>.packed`，R 是该节点的 rank（头 0、a89f 1、2fe7 2、141e 3）。少一个：停下问协调员 |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1217pp/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1217pp/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1217pp/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 "$SHA" </dev/null || { echo "ABORT: production HEAD $SHA does not descend from 79bcacbfc"; exit 5; }
echo "$SHA" > ~/rt1217pp/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，最后一行 `prod_sha=<40 位>`。退出 3/4/5：停，问协调员。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

`pack_window_commit` 从 fork 取分支、核对 tip 与 WINDOW_SHA、确认从 `79bcacbfc6c59f7f27774a30dab8d9dacf708f76` 可达，打包成
`/tmp/prefill-p1a-p2.bundle`，并对 WINDOW_SHA 上的关键文件逐个核对 sha256（空输入 sha256 的守卫先拦）。

```sh
E=experiments/2026-12-17-prefill-p1a-p2-prep
pack_window_commit() {
  git fetch fork +aotsukiqx/prefill-p1a-p2-prep:refs/prefill-p1a-p2/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/prefill-p1a-p2/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/prefill-p1a-p2/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 refs/prefill-p1a-p2/head || { git update-ref -d refs/prefill-p1a-p2/head; echo "the relay tip does not descend from 79bcacbfc"; return 1; }
  echo "commits over 79bcacbfc: $(git rev-list --count 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..refs/prefill-p1a-p2/head)"
  git bundle create /tmp/prefill-p1a-p2.bundle 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..refs/prefill-p1a-p2/head || { git update-ref -d refs/prefill-p1a-p2/head; return 1; }
  git update-ref -d refs/prefill-p1a-p2/head
  bundle_head=$(git bundle list-heads /tmp/prefill-p1a-p2.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_DETSAME=$(git show "$WINDOW_SHA:$E/scripts/det_same.py" | shasum -a 256 | cut -c1-64)
  H_ARMGATE=$(git show "$WINDOW_SHA:$E/scripts/arm_gate.py" | shasum -a 256 | cut -c1-64)
  H_STEP=$(git show "$WINDOW_SHA:$E/scripts/run-step.sh" | shasum -a 256 | cut -c1-64)
  H_LOCK=$(git show "$WINDOW_SHA:$E/upstreams.lock.json" | shasum -a 256 | cut -c1-64)
  H_CTRL=$(git show "$WINDOW_SHA:$E/tp4-switched-control-dev.json" | shasum -a 256 | cut -c1-64)
  H_P1A=$(git show "$WINDOW_SHA:$E/tp4-switched-p1a-dev.json" | shasum -a 256 | cut -c1-64)
  H_P2=$(git show "$WINDOW_SHA:$E/tp4-switched-p2-dev.json" | shasum -a 256 | cut -c1-64)
  H_SRC=$(git show "$WINDOW_SHA:$E/source.json" | shasum -a 256 | cut -c1-64)
  H_PATCH=$(git show "$WINDOW_SHA:$E/vllm/0877-grouped-moe-gemm-warp-specialization.patch" | shasum -a 256 | cut -c1-64)
  H_SERIES=$(git show "$WINDOW_SHA:$E/vllm/series" | shasum -a 256 | cut -c1-64)
  H_SUITE=$(git show "$WINDOW_SHA:$E/suites/screen-prefill-eb1a.json" | shasum -a 256 | cut -c1-64)
  case "$H_BOOT $H_GATE $H_DETSAME $H_ARMGATE $H_STEP $H_LOCK $H_CTRL $H_P1A $H_P2 $H_SRC $H_PATCH $H_SERIES $H_SUITE" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a script is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_BOOT" = 094b02f94548d73893f608577442611b5aa8e424dbe4293e5d0661613f4b532b ] || { echo "boot-arm.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_BOOT)"; return 1; }
  [ "$H_GATE" = 128a33370657263136dfd22df9ec4917240e1abdfec5807e166244ef2c172249 ] || { echo "boot-gate.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_GATE)"; return 1; }
  [ "$H_DETSAME" = dae206e26ebfa8351575f887a53cc0c7a64777ab36c0d84a3f8473eb24932f3f ] || { echo "det_same.py at WINDOW_SHA is not the script this brief checked (sha256 $H_DETSAME)"; return 1; }
  [ "$H_ARMGATE" = f318c3ea9a6547ea79bc630e37ec2c43c977f2accfa25f928b4c7a57d1dfc2fc ] || { echo "arm_gate.py at WINDOW_SHA is not the script this brief checked (sha256 $H_ARMGATE)"; return 1; }
  [ "$H_STEP" = 8f300f45c10063e630fa041189e328821bccced3a36a8cee13bdb4c27f7e0329 ] || { echo "run-step.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_STEP)"; return 1; }
  [ "$H_LOCK" = ccdb710575cecf800a82c90dfe0de29bb0d76e47f859eee1e98a320e69267a36 ] || { echo "upstreams.lock.json at WINDOW_SHA is not the lock this brief checked (sha256 $H_LOCK)"; return 1; }
  [ "$H_CTRL" = a4145690b290445ff88f8c8ba5a33ce2c83069fa294aab92fcbd455811251afa ] || { echo "control arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_CTRL)"; return 1; }
  [ "$H_P1A" = 03fc95eb21e8e747c6bace42f5291afdddbd5bdc9ab855700f73cb1e32dfe4f0 ] || { echo "P1a arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_P1A)"; return 1; }
  [ "$H_P2" = ae9af194cb3bb3f4aa5abc0c23191998bfa013cfc7d576de45065bf718fce605 ] || { echo "P2 arm at WINDOW_SHA is not the arm this brief checked (sha256 $H_P2)"; return 1; }
  [ "$H_SRC" = 6c7f3b829869b248b7c2ac5f1bb04467b4646044d22076cf24a55877cedaf4b1 ] || { echo "source.json at WINDOW_SHA is not the manifest this brief checked (sha256 $H_SRC)"; return 1; }
  [ "$H_PATCH" = e73ade60560294ca9c594816b880578717699888db3b5d4ab88fe56547859492 ] || { echo "0877 patch at WINDOW_SHA is not the patch this brief checked (sha256 $H_PATCH)"; return 1; }
  [ "$H_SERIES" = ed6e4e6c6549325f5f49ebd3367acdbf11252d99cbf49cddcc99c49824612bbe ] || { echo "vllm/series at WINDOW_SHA is not the series this brief checked (sha256 $H_SERIES)"; return 1; }
  [ "$H_SUITE" = 514abd71b2c837a3973b495d1ac4e7f333358465c78efcbac8d3b13200b58f6f ] || { echo "suite at WINDOW_SHA is not the suite this brief checked (sha256 $H_SUITE)"; return 1; }
  { echo "bundle_head=$bundle_head"; echo "H_BOOT=$H_BOOT"; echo "H_GATE=$H_GATE"; echo "H_DETSAME=$H_DETSAME"; echo "H_ARMGATE=$H_ARMGATE"; echo "H_STEP=$H_STEP"; echo "H_LOCK=$H_LOCK"; echo "H_CTRL=$H_CTRL"; echo "H_P1A=$H_P1A"; echo "H_P2=$H_P2"; echo "H_SRC=$H_SRC"; echo "H_PATCH=$H_PATCH"; echo "H_SERIES=$H_SERIES"; echo "H_SUITE=$H_SUITE"; } | tee ~/rt1217pp/1-relay-local.txt
}
pack_window_commit
```

期望：`commits over 79bcacbfc:` 大于等于 1，`bundle_head=$WINDOW_SHA`，十三行 `H_*=…` 与脚本里写死的值相同（`tee` 写入
`1-relay-local.txt`）。返回 1：停，问协调员，不往下走。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1217pp/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/2-hold.txt
set -e
mkdir -p ~/rt1217pp
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the prefill P1a/P2 screening window (image spark-ds41f:prefill-p1a-1, config arm P2 threshold 12,288, 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-17-prefill-p1a-p2-prep/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the prefill P1a/P2 screening window (image spark-ds41f:prefill-p1a-1, config arm P2 threshold 12,288, 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-17-prefill-p1a-p2-prep/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1217pp/hold.py <<'PY'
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
: > ~/rt1217pp/hb.log
nohup python3 ~/rt1217pp/hold.py >> ~/rt1217pp/hb.log 2>&1 </dev/null &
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
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/2-stop.txt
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

四个节点都要检出 `WINDOW_SHA`：臂文件、锁、本窗口的脚本都在它里面。走 git bundle，不走 `git pull`、不走 `cluster sync`。
bundle 已在 1.4 做好（`/tmp/prefill-p1a-p2.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/prefill-p1a-p2.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/prefill-p1a-p2.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/prefill-p1a-p2.bundle sparkeb1a:/tmp/prefill-p1a-p2.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_LOCK=$H_LOCK H_CTRL=$H_CTRL H_P1A=$H_P1A H_P2=$H_P2 bash -s" <<'EOF' | tee ~/rt1217pp/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/prefill-p1a-p2.bundle $n:/tmp/prefill-p1a-p2.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/prefill-p1a-p2.bundle >/dev/null; git fetch -q /tmp/prefill-p1a-p2.bundle '+refs/prefill-p1a-p2/head:refs/heads/site/prefill-p1a-p2'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') lock \$(sha256sum experiments/2026-12-17-prefill-p1a-p2-prep/upstreams.lock.json | cut -c1-64) ctrl \$(sha256sum experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json | cut -c1-64) p1a \$(sha256sum experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a-dev.json | cut -c1-64) p2 \$(sha256sum experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p2-dev.json | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 lock <H_LOCK> ctrl <H_CTRL> p1a <H_P1A> p2 <H_P2>`，四行相同。对不上：停，问协调员
（生产已停，hold 保持；除非协调员让你恢复，不要自己动）。

## 4. 构建 P1a 候选镜像（T+6 到 T+38，预计 32 分钟）

三步都在头节点的检出里、从候选臂 `experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a.json` 出发，都用本实验的
`scripts/run-step.sh` 包起来 `nohup setsid` 起：输出进 `~/rt1217pp/build/logs/<步>.log`，结束时 `~/rt1217pp/build/rc/<步>.txt`
写一行 `rc=N start=<UTC> end=<UTC>`。等那一步只等这一行（本机的 `wait_rc`）。每步的超时线就是它的轮次数 × 10 秒。

### 4.1 `build prepare --lock`（T+6 到 T+18，预计 12 分钟，超时线 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/4-1-prepare.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217pp/build; mkdir -p $R/logs $R/rc
[ -e $R/rc/prepare.txt ] && { echo "ABORT: $R/rc/prepare.txt already exists (an earlier attempt); rename it to prepare.attempt-K.txt only for a network retry under 4.1's rule"; exit 2; }
echo "HEAD $(git rev-parse HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l | tr -d ' ')"
nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R prepare ./bin/spark --cluster-config experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a.json build prepare --lock >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc prepare 180 '~/rt1217pp/build/rc/prepare.txt' | tee ~/rt1217pp/4-1-prepare-wait.txt
```

`prepare --lock` 取基座、打 749 个补丁、准备其余源的输入，并把算出的 patch head 与 tree 写回锁、`source.json` 和臂。本分支的锁
离线已经这样算过，所以**期望它什么都不改写**。重试规则只对网络错误：rc 行不是 `rc=0` 且 `logs/prepare.log` 里有
`Could not resolve host`、`unable to access` 或 `GnuTLS`：把 `rc/prepare.txt` 改名为 `rc/prepare.attempt-<K>.txt`（K 从 2 数起），
重跑上面两个块，最多共 3 次，都算在 30 分钟超时线内。别的错误：停下问协调员。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/4-1-prepare-gate.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217pp/build
cat $R/rc/prepare.txt 2>/dev/null || { echo "ABORT: no rc line for prepare"; exit 3; }
tail -6 $R/logs/prepare.log
grep -q '^rc=0 ' $R/rc/prepare.txt || { echo "ABORT: build prepare --lock did not end with rc=0"; exit 3; }
D=$(git status --porcelain </dev/null | wc -l | tr -d ' ')
[ "$D" = 0 ] || { echo "ABORT: prepare rewrote committed files (dirty=$D); a lock commit is not planned"; git status --porcelain </dev/null; exit 4; }
TREE=""
for t in .work/build/vllm-19f2c20ed4d6-*/src/vllm; do [ "$(git -C $t rev-parse 'HEAD^{tree}' </dev/null 2>/dev/null)" = 657e89c50f61cd478e17fccce4e1b18176943198 ] && TREE=$t; done
[ -n "$TREE" ] || { echo "ABORT: no prepared vLLM tree has the expected tree 657e89c50f61"; exit 5; }
echo "prepared tree $TREE head $(git -C $TREE rev-parse HEAD </dev/null) tree $(git -C $TREE rev-parse 'HEAD^{tree}' </dev/null)"
echo "$TREE" > ~/rt1217pp/vllm-tree.txt
echo "prepare gate ok"
EOF
```

期望：rc 行 `rc=0 start=… end=…`；日志末尾有 `vllm: prepared b1650520dc20 (tree 657e89c50f61)` 与
`build inputs ready: .work/build/vllm-…`；`dirty=0`；`prepared tree … tree 657e89c50f61cd478e17fccce4e1b18176943198`；`prepare gate ok`。退出 3（rc 不是 0）、
4（锁被改写：不提交，停下问协调员）、5（没有一棵树的 tree 是 `657e89c50f61`）：都走第 6 节。

### 4.2 `build image --apply`（T+18 到 T+30，预计 12 分钟，超时线 25 分钟）

改了 vLLM 的树，这是真构建（12-01 实测 9 分 29 秒，12-16 实测 12 分钟）。它拒绝在服务运行时和不干净的检出上构建：生产已停
（2.3），检出干净（4.1 门）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/4-2-image.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217pp/build
[ -e $R/rc/image.txt ] && { echo "ABORT: $R/rc/image.txt already exists"; exit 2; }
nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a.json build image --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc image 150 '~/rt1217pp/build/rc/image.txt' | tee ~/rt1217pp/4-2-image-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/4-2-image-gate.txt
R=~/rt1217pp/build
cat $R/rc/image.txt 2>/dev/null || { echo "ABORT: no rc line for image"; exit 3; }
tail -4 $R/logs/image.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/image.txt && echo "image gate ok" || { echo "ABORT: build image --apply did not end with rc=0"; exit 3; }
EOF
```

期望：`rc=0 …`，`image gate ok`。不是 0：走第 6 节。

### 4.3 `build distribute --apply`（T+30 到 T+37，预计 7 分钟，超时线 15 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/4-3-distribute.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1217pp/build
[ -e $R/rc/distribute.txt ] && { echo "ABORT: $R/rc/distribute.txt already exists"; exit 2; }
nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a.json build distribute --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc distribute 90 '~/rt1217pp/build/rc/distribute.txt' | tee ~/rt1217pp/4-3-distribute-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/4-3-distribute-gate.txt
R=~/rt1217pp/build
cat $R/rc/distribute.txt 2>/dev/null || { echo "ABORT: no rc line for distribute"; exit 3; }
tail -4 $R/logs/distribute.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/distribute.txt && echo "distribute gate ok" || { echo "ABORT: build distribute --apply did not end with rc=0"; exit 3; }
EOF
```

期望：`rc=0 …`，`distribute gate ok`。

### 4.4 镜像门（T+37 到 T+38，预计 1 分钟）

四节点都要有 `spark-ds41f:prefill-p1a-1`，同一个镜像 ID，vLLM 树标签是新的 `657e89c50f61`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/4-4-image-labels.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) $(docker image inspect spark-ds41f:prefill-p1a-1 --format "{{index .Config.Labels \"local.spark-ds41f.vllm.tree\"}} {{.Id}}")"' </dev/null
done | tee ~/rt1217pp/image-labels.txt
TREE=$(awk '{print $2}' ~/rt1217pp/image-labels.txt | sort -u)
ID=$(awk '{print $3}' ~/rt1217pp/image-labels.txt | sort -u)
N=$(grep -c ' 657e89c50f61cd478e17fccce4e1b18176943198 sha256:' ~/rt1217pp/image-labels.txt)
echo "nodes_with_tree=$N tree=$TREE image_id=$ID"
[ "$N" = 4 ] && [ "$(printf '%s\n' "$ID" | wc -l | tr -d ' ')" = 1 ] && echo "image labels gate ok" || { echo "ABORT: image spark-ds41f:prefill-p1a-1 is not the same build with tree 657e89c50f61 on all four nodes"; exit 3; }
EOF
```

期望：四行 `<hostname> 657e89c50f61cd478e17fccce4e1b18176943198 sha256:…`，ID 四行相同，`nodes_with_tree=4`，`image labels gate ok`。

## 5. 三个臂各两次启动（T+38 到 T+221，预计 183 分钟）

**臂**（都是 dev 臂，套件的 engine grid 需要 `VLLM_SERVER_DEV_MODE=1`）：

| 臂 | 配置文件 | 镜像 | 命令 `boot-arm.sh` 参数（ARM NAME IMAGE SWITCHES THRESHOLD DEV） |
| --- | --- | --- | --- |
| 对照 | `experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json` | `spark-ds41f:copy31-image-1` | `…tp4-switched-control-dev.json control-b1 spark-ds41f:copy31-image-1 7 16288 1` |
| P1a | `experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a-dev.json` | `spark-ds41f:prefill-p1a-1` | `…tp4-switched-p1a-dev.json p1a-b1 spark-ds41f:prefill-p1a-1 7 16288 1` |
| P2 | `experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p2-dev.json` | `spark-ds41f:copy31-image-1` | `…tp4-switched-p2-dev.json p2-b1 spark-ds41f:copy31-image-1 7 12288 1` |

**每次启动的固定流程**（下面 5.1-5.8 每节三个块）：`boot-arm.sh`（启动门，约 3 分钟）→ 六次确定性（11 分钟）→ 套件
（16-18 分钟）。套件命令参数照 12-15/12-16 窗口：
`--suite experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json --compare none --allow-mismatch
--cool-below 60 --cool-timeout 900 --label <标签> --output ~/rt1217pp/suites/<标签>`。**热保护**：bench 自带的守卫在任一节点 GPU
离降频线 5 °C 以内时中止整个套件。套件被中止：抄 `HALT:` 那一行，按第 0 节「停在那一步等裁定」处理，不重跑、不加参数。

### 5.1 对照，第一次启动（T+38 到 T+68，预计 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-1-control-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json control-b1 spark-ds41f:copy31-image-1 7 16288 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-1-control-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217pp/det/control/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/control/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/control/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/control/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/control/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217pp/det/control/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217pp/det/control/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-1-control-b1-suite.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label control-b1 --output ~/rt1217pp/suites/control-b1 </dev/null; echo "suite rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（启动门末行 `boot gate ok (control-b1)`，之前 `reused_true=8 written_zero=8 written_positive=0 reused_false=0`，
`dev_mode_lines=1 x4 dev_mode_lines=0 x0 switch_lines=7 x4 tier8192=4 threshold=16288 x4 batched=16384 x4`）；六次确定性各写了
文件；`suite rc=0`，`~/rt1217pp/suites/control-b1/` 有 `grid.json`、`c16.json`、`prefill.json`、`suite.json`、`conditions.json`。

### 5.2 对照，第二次启动（T+68 到 T+98，预计 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-2-control-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json control-b2 spark-ds41f:copy31-image-1 7 16288 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-2-control-b2-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217pp/det/control/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/control/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/control/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/control/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/control/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217pp/det/control/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217pp/det/control/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-2-control-b2-suite.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-control-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label control-b2 --output ~/rt1217pp/suites/control-b2 </dev/null; echo "suite rc=$?"
date -u +%FT%TZ
EOF
```

期望：同 5.1（`boot gate ok (control-b2)`，`suite rc=0`）。

### 5.3 对照的确定性门（T+98 到 T+99，预计 1 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-3-control-det-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1217pp/det/control/det-b1 ~/rt1217pp/det/control/det-b2 </dev/null; echo "det-compare rc=$?"
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1217pp/det/control/det-b1 </dev/null; echo "det-record rc=$?"
EOF
```

期望：`det-compare rc=0`（十二行 `identical=True tokens=192`，`across det-b2 and det-b1: every run equals its counterpart`）。
`det-record rc=0`（等于 12-15 记录）就记等于；`det-record rc=1`（出现 `DIFF` 行）**不停机、不恢复**，把那几行抄进汇报，照常往下
（记录项）。`det-compare rc` 不是 0：即停并恢复（第 6 节）。

### 5.4 P1a，第一次启动（T+99 到 T+129，预计 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-4-p1a-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a-dev.json p1a-b1 spark-ds41f:prefill-p1a-1 7 16288 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-4-p1a-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217pp/det/p1a/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/p1a/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/p1a/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/p1a/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/p1a/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217pp/det/p1a/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217pp/det/p1a/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-4-p1a-b1-suite.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label p1a-b1 --output ~/rt1217pp/suites/p1a-b1 </dev/null; echo "suite rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（`boot gate ok (p1a-b1)`，`reused_true=8 written_zero=8 written_positive=0 reused_false=0`，
`image=spark-ds41f:prefill-p1a-1`，`threshold=16288 x4`）；`suite rc=0`。

### 5.5 P1a，第二次启动（T+129 到 T+159，预计 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-5-p1a-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a-dev.json p1a-b2 spark-ds41f:prefill-p1a-1 7 16288 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-5-p1a-b2-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217pp/det/p1a/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/p1a/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/p1a/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/p1a/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/p1a/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217pp/det/p1a/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217pp/det/p1a/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-5-p1a-b2-suite.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label p1a-b2 --output ~/rt1217pp/suites/p1a-b2 </dev/null; echo "suite rc=$?"
date -u +%FT%TZ
EOF
```

期望：同 5.4（`boot gate ok (p1a-b2)`，`suite rc=0`）。

### 5.6 P1a 的确定性硬门与筛选门（T+159 到 T+160，预计 1 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-6-p1a-gates.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1217pp/det/p1a/det-b1 ~/rt1217pp/det/p1a/det-b2 </dev/null; echo "det-compare rc=$?"
python3 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/det_same.py ~/rt1217pp/det/control/det-b1 ~/rt1217pp/det/p1a/det-b1 </dev/null; echo "det-same rc=$?"
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1217pp/det/p1a/det-b1 </dev/null; echo "det-record rc=$?"
python3 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/arm_gate.py screen ~/rt1217pp/suites/control-b1 ~/rt1217pp/suites/control-b2 ~/rt1217pp/suites/p1a-b1 ~/rt1217pp/suites/p1a-b2 </dev/null; echo "arm-gate rc=$?"
python3 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/arm_gate.py record ~/rt1217pp/suites/p1a-b1 manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched </dev/null; echo "record-rc=$?"
EOF
```

期望：`det-compare rc=0`，`det-same rc=0`（末行 `same-boot determinism: 6 runs, all equal in 1-8`），`arm-gate rc=0`
（末行 `screen gate: PASS`；三档 prefill 与 c16/grid 的每个数与均值都打印）；`record-rc=0`（对照生产记录，只报）。`arm-gate rc=3`
（`STOP: …`）：**停在这一步，用 `escalation` 把整段输出发协调员，等裁定**；服务保持 P1a 不动。`arm-gate rc=1`（`FAIL`）、
任何非 0 的 `det-compare` / `det-same`、或 `det-record` 之外读不出记录（rc=2）：即停并恢复（第 6 节）。`det-record rc=1` 只记录，
不停车。

### 5.7 P2，第一次启动（T+160 到 T+190，预计 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-7-p2-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p2-dev.json p2-b1 spark-ds41f:copy31-image-1 7 12288 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-7-p2-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217pp/det/p2/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/p2/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/p2/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/p2/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/p2/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217pp/det/p2/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217pp/det/p2/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-7-p2-b1-suite.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p2-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label p2-b1 --output ~/rt1217pp/suites/p2-b1 </dev/null; echo "suite rc=$?"
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（`boot gate ok (p2-b1)`，`reused_true=8 written_zero=8 written_positive=0 reused_false=0`，
`image=spark-ds41f:copy31-image-1`，`threshold=12288 x4`，`batched=16384 x4`，`tier8192=4`）；`suite rc=0`。

### 5.8 P2，第二次启动（T+190 到 T+220，预计 30 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-8-p2-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p2-dev.json p2-b2 spark-ds41f:copy31-image-1 7 12288 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-8-p2-b2-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1217pp/det/p2/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/p2/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1217pp/det/p2/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/p2/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1217pp/det/p2/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1217pp/det/p2/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1217pp/det/p2/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-8-p2-b2-suite.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p2-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label p2-b2 --output ~/rt1217pp/suites/p2-b2 </dev/null; echo "suite rc=$?"
date -u +%FT%TZ
EOF
```

期望：同 5.7（`boot gate ok (p2-b2)`，`suite rc=0`）。

### 5.9 P2 的确定性硬门与筛选门（T+220 到 T+221，预计 1 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217pp/5-9-p2-gates.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1217pp/det/p2/det-b1 ~/rt1217pp/det/p2/det-b2 </dev/null; echo "det-compare rc=$?"
python3 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/det_same.py ~/rt1217pp/det/control/det-b1 ~/rt1217pp/det/p2/det-b1 </dev/null; echo "det-same rc=$?"
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py --one experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1217pp/det/p2/det-b1 </dev/null; echo "det-record rc=$?"
python3 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/arm_gate.py screen ~/rt1217pp/suites/control-b1 ~/rt1217pp/suites/control-b2 ~/rt1217pp/suites/p2-b1 ~/rt1217pp/suites/p2-b2 </dev/null; echo "arm-gate rc=$?"
python3 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/arm_gate.py record ~/rt1217pp/suites/p2-b1 manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched </dev/null; echo "record-rc=$?"
EOF
```

期望：同 5.6（`det-compare rc=0`，`det-same rc=0`，`arm-gate rc=0` 末行 `screen gate: PASS`，`record-rc=0`）。`arm-gate rc=3`：
停在这一步，`escalation` 报协调员等裁定（服务保持 P2）；rc=1 或任何 det 硬门不过：走第 6 节。

## 6. 恢复生产并核对（T+221 到 T+227，预计 6 分钟；任何即停条件成立时也是这一节）

回到生产：停掉最后启动的那个臂 → 四节点退回 `PROD_SHA`（1.3b 记下的；`config/cluster.json` 在它是 copy31 生产配置）→
用 `boot-arm.sh` 从 `config/cluster.json` 启动并过启动门 → 四节点核对。**不删任何 `.packed`**：权重没换，启动必须看到 8 行
`reused=True`。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1217pp/6-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
ACTIVE=$(cat ~/rt1217pp/active-arm.txt 2>/dev/null || echo config/cluster.json)
echo "stopping what was started from $ACTIVE"
./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rt1217pp/restore-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rt1217pp/restore-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach $PROD_SHA </dev/null; git -C ~/nvmodels/spark-ds41f branch -D site/prefill-p1a-p2 >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rt1217pp/restore-checkouts.txt
[ "$(grep -c " $PROD_SHA dirty=0\$" ~/rt1217pp/restore-checkouts.txt)" = 4 ] || { echo "ABORT: a node is not back at $PROD_SHA clean; nothing started"; exit 4; }
bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/boot-arm.sh config/cluster.json restored spark-ds41f:copy31-image-1 7 16288 0 </dev/null; echo "restore boot rc=$?"
date -u +%FT%TZ
EOF
```

退出码：3 停不下来（什么都不启动，`escalation`）；4 有节点回不到 `PROD_SHA` 或不干净（什么都不启动；把 `restore-checkouts.txt`
抄进 `escalation`）；`restore boot rc` 不是 0：`escalation`，不重试超过一次。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1217pp/6-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | tr -d ' ')\"" </dev/null
done | tee ~/rt1217pp/verify-nodes.txt
while read -r line; do
  n=$(printf '%s\n' "$line" | awk '{print $1}')
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n HEAD" "$(f sha)" "$PROD_SHA"
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image tag" "$(f image)" spark-ds41f:copy31-image-1
  need "$n image id" "$(f id)" sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n model paths" "$(f paths)" 1
  need "$n names 1214" "$(f is1214)" 1
  need "$n dev mode lines" "$(f dev)" 0
done < ~/rt1217pp/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1217pp/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rt1217pp/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rt1217pp/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rt1217pp/restore-engram.txt)" 0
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

期望：每行 `PASS`，`problems=0`，`restore verify ok`，`doctor --live` 打印 `configuration OK; live cluster matches with 6 warnings`
（那 6 条是本站的固定建议）并 `PASS doctor --live rc = 0`。任何 `FAIL` 行或退出 6：生产已经起来，把 FAIL 行原样抄进
`escalation`，不要自己重启。

## 7. 收尾（T+227 到 T+230，预计 3 分钟）

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：

```sh
ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null | tee ~/rt1217pp/7-watchdog.txt
```

2. hold 按派工的 `HOLD_END`（`keep` 改写 rule 与 note、保留 `holder` 与 `since`，心跳继续；`remove` **先停心跳进程再删文件**，
顺序不能反）：

```sh
ssh sparkeb1a "HOLD_END=$HOLD_END bash -s" <<'EOF' | tee ~/rt1217pp/7-hold.txt
case "$HOLD_END" in
  keep)
    python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-17-prefill-p1a-p2-prep/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the prefill P1a/P2 screening window; hold kept on the owner's instruction"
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

3. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
mkdir -p ~/rt1217pp/head
scp -r -q sparkeb1a:rt1217pp/build sparkeb1a:rt1217pp/boot-*.txt sparkeb1a:rt1217pp/det sparkeb1a:rt1217pp/suites sparkeb1a:rt1217pp/image-labels.txt sparkeb1a:rt1217pp/vllm-tree.txt sparkeb1a:rt1217pp/restore-stopped.txt sparkeb1a:rt1217pp/restore-checkouts.txt sparkeb1a:rt1217pp/restore-engram.txt sparkeb1a:rt1217pp/verify-nodes.txt sparkeb1a:rt1217pp/nodes-head.txt sparkeb1a:rt1217pp/prod-sha.txt sparkeb1a:rt1217pp/active-arm.txt ~/rt1217pp/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls ~/rt1217pp/head
```

没全拷到：抄那一行，回报里写明缺了什么，不重试超过一次，不往下追。

## 8. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败、一次 `scp` 失败）可以重跑同一步一次；连续两次失败即停。
- 4.1 的 `build prepare --lock` 因网络错误重试，最多共 3 次（4.1 的规则）。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续。
- 套件被热保护中止：记未测、不重跑、不加参数，按第 0 节停在那一步等裁定。
- 时间不够：只按第 0 节硬线规则（`left < 40` 不再发新启动，跳第 6 节），跳过的步骤在汇报里单列。
- 不允许：改补丁、改仓库文件；`--change-shape`；`cluster sync`；rsync 脏工作树；在节点上 `git commit`；删 `.packed`；
  直接 `docker build`；重跑失败的构建步（除 4.1 的网络重试）或失败的启动超过一次；给套件加 5 节参数之外的任何参数；
  省掉第 6 节的四节点核对；先删 hold 文件再停 `hold.py`。

## 9. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`（权重不换），容器由用户 `colin` 起，`doctor`/`build` 都在用户目录运行。任何一步若看起来
绕不开 sudo：停下问协调员，不自己加。`grep -n 'sudo'` 在本任务书正文里命中的行都是说明（本节、硬规则与偏离清单），
**命令行 0 条**；离线检查器 `scripts/brief_check.py` 逐块列出并断言这个数。

## 10. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、只读预检、记生产提交、取分支与打 bundle） | T+0 到 T+4 | 4 min | 10 min | 切换任务书实测约 4 分钟 |
| 2 hold 与停产 | T+4 到 T+5 | 1 min | 3 min | 切换任务书实测：hold 3 秒，停产约 10 秒 |
| 3 中继四节点 | T+5 到 T+6 | 1 min | 3 min | 切换任务书实测约 34 秒 |
| 4.1 `build prepare --lock` | T+6 到 T+18 | 12 min | 30 min | 12-01 实测 7 分钟；首次取基座与打 749 个补丁留到 12 分钟 |
| 4.2 `build image --apply` | T+18 到 T+30 | 12 min | 25 min | 12-01 实测 9 分 29 秒，12-16 实测 12 分钟 |
| 4.3 `build distribute --apply` | T+30 到 T+37 | 7 min | 15 min | 12-01 实测 6 分 16 秒，12-16 约 6 分钟 |
| 4.4 镜像门 | T+37 到 T+38 | 1 min | 2 min | 四条 ssh，秒级 |
| 5.1 对照启动 1（启动门 3、确定性 11、套件 16-18） | T+38 到 T+68 | 30 min | 45 min | 12-15 实测定性约 11 分钟、启动约 3 分钟；套件三步从 copy31 记录的 84/370/506 秒加冷却 |
| 5.2 对照启动 2（同 5.1） | T+68 到 T+98 | 30 min | 45 min | 同 5.1 |
| 5.3 对照确定性门 | T+98 到 T+99 | 1 min | 3 min | 纯读文件 |
| 5.4 P1a 启动 1 | T+99 到 T+129 | 30 min | 45 min | 同 5.1 |
| 5.5 P1a 启动 2 | T+129 到 T+159 | 30 min | 45 min | 同 5.1 |
| 5.6 P1a 确定性硬门与筛选门 | T+159 到 T+160 | 1 min | 5 min | 纯读文件 |
| 5.7 P2 启动 1 | T+160 到 T+190 | 30 min | 45 min | 同 5.1 |
| 5.8 P2 启动 2 | T+190 到 T+220 | 30 min | 45 min | 同 5.1 |
| 5.9 P2 确定性硬门与筛选门 | T+220 到 T+221 | 1 min | 5 min | 纯读文件 |
| 6 恢复与核对 | T+221 到 T+227 | 6 min | 15 min | 12-13 实测：停与退回 10 秒、启动 80 秒（复用 Engram）、核对 16 秒；留余量 |
| 7 收尾 | T+227 到 T+230 | 3 min | 5 min | 刷新或撤除 hold 与取回证据约 1 分钟 |

全程预计 **230 分钟（3 小时 50 分）**。硬线默认 **T+300（5 小时）**：到线仍未开始第 6 节就跳到第 6 节；任何一步开始前
`left = WINDOW_HARD_MIN - 已用分钟 < 40` 就不再发新启动，跳到第 6 节，跳过的启动在汇报里单列。若第二个启动被跳过，筛选门
按剩下的一对启动判（`arm_gate.py screen` 会打印 `left out`，按它打印的均值判定），确定性跨启动对比只报能比的。

## 11. 只有窗口能答的清单

- 节点的 `build prepare --lock` 是否网络可达、`build image --apply` 与 `distribute --apply` 是否在线上通过，四节点镜像
  `spark-ds41f:prefill-p1a-1` 是否同一个 image id、vLLM 树标签是否等于新 `expected_tree`。
- P1a 打开 `grouped_fp8_fp4_gemm` 的 warp specialization 后：能否启动、生成的 kernel 是否真的被 TileLang 改写成
  warp-specialized（离线静态看该 kernel 用手写循环、没有 `T.Pipelined`，pass 可能不改写；窗口的性能与编译结果回答它是否
  有效）、六次确定性与生产**逐位相同**、prefill 三档 / c16 / 步长的实测差。
- P2 的 `--long-prefill-token-threshold 12288` 是否真的进到容器命令行并按 12,288 分块（启动门检查命令行；分块效果由
  prefill 三档实测差回答），以及 12,288 块相对生产 16,288 块的吞吐差；12,288 的确定性摘要是否仍与生产逐位相同。
- 套件在四节点上的热与内存表现（`conditions.json`：最低 `MemAvailable`、热降频、是否有 `HALT:`）。
- 两个候选若被业主选中：发布测试门（175 文件）、完整质量评测、与生产记录的正式对比，以及 promotion 提交——都不在本窗口。

## 12. 回执落盘与带回证据

- 本机 `~/rt1217pp/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、`2-watchdog`（若做了）、
  `2-hold`、`2-stop`、`3-relay`、`4-1-prepare`、`4-1-prepare-wait`、`4-1-prepare-gate`、`4-2-image`、`4-2-image-wait`、
  `4-2-image-gate`、`4-3-distribute`、`4-3-distribute-wait`、`4-3-distribute-gate`、`4-4-image-labels`、`5-1-control-b1-boot`、
  `5-1-control-b1-det`、`5-1-control-b1-suite`、`5-2-control-b2-boot`、`5-2-control-b2-det`、`5-2-control-b2-suite`、
  `5-3-control-det-gate`、`5-4-p1a-b1-boot`、`5-4-p1a-b1-det`、`5-4-p1a-b1-suite`、`5-5-p1a-b2-boot`、`5-5-p1a-b2-det`、
  `5-5-p1a-b2-suite`、`5-6-p1a-gates`、`5-7-p2-b1-boot`、`5-7-p2-b1-det`、`5-7-p2-b1-suite`、`5-8-p2-b2-boot`、
  `5-8-p2-b2-det`、`5-8-p2-b2-suite`、`5-9-p2-gates`、`6-restore`、`6-verify`、`7-watchdog`、`7-hold`；`head/`（取回的回执）。
- 头节点 `~/rt1217pp/`：`build/`（`logs/`、`rc/`）、`vllm-tree.txt`、`image-labels.txt`、`nodes-head.txt`、`prod-sha.txt`、
  `active-arm.txt`、`boot-*.txt`、`det/{control,p1a,p2}/det-b1/`、`det/{control,p1a,p2}/det-b2/`、`suites/{control-b1,control-b2,p1a-b1,p1a-b2,p2-b1,p2-b2}/`、
  `restore-stopped.txt`、`restore-checkouts.txt`、`restore-engram.txt`、`verify-nodes.txt`、`hb.log`（新建心跳时）。
- 汇报里照抄：四节点别名核对；预检表每项的实际值；1.3b 的 `prod_sha=`；停产前后四节点 `containers=` 与在途读数；中继的四行；
  构建三步的 rc 行与 prepare 门的输出；镜像门的四行；每次启动的 `reused_true=…` 行与 `boot gate ok`；六次确定性的三段输出与
  三个 `det-… rc=`（每个臂：`det-compare`、`det-same`、`det-record`）；5.6、5.9 两个门的整段输出与 `record-rc`；6 节的
  `restore verify ok` 与 Engram 三行；hold 的最终文本；每一步的起止时间与 rc；偏离、跳过和没做的步骤。
