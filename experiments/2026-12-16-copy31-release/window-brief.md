# 窗口任务书：切换到发布 `spark-ds41f-1214-copy31`（候选镜像 + 七个开关进生产形状；spark-eb1a；拿到即执行）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-16-copy31-release/`。结构照
`experiments/2026-12-16-copy31-image/window-brief.md`（下称候选任务书；`site/on-main` @ `4f3a148a4` 上）：hold、只读预检、取提交打 bundle 都在停产之前；
候选任务书的块在这里原样复用，`experiments/2026-12-16-copy31-release/scripts/brief_check.py` 逐块钉住（复用的块只改回执目录名、
bundle 与分支名这些写在检查器里的 token，其余逐字节相同）。集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。
模型行（派工与命令行两处一致）：`--agent omp --model zhipu-coding-plan/glm-5.4 --effort high`。

**跑什么**：生产现在是 1214 权重、`spark-ds41f:1201` 镜像（release `spark-ds41f-1214`，节点在 `ce61e3135`）。本窗口把生产切到
release `spark-ds41f-1214-copy31`：同一个 1214 权重，镜像换成 `spark-ds41f:copy31-image-1`（vLLM 0875 + 0876，`dd2b247861` 的实验目录
在 12-15/16 的候选窗口构建、四节点都在），生产形状 `tp4-switched-eb1a` 的环境块打开七个开关：
`SPARK_DS41F_COPY_MIN_MATCH=16`、`SPARK_DS41F_COPY_MAX_DRAFTS=31`、`SPARK_DS41F_COPY_INITIAL_DRAFTS=8`、`SPARK_DS41F_C1_CONCAVE_COPY=1`、
`SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU=1`、`SPARK_DS41F_MARGINAL_TAU=1`、`SPARK_DS41F_MARGINAL_TAU_CAP=0.25`。**不构建、不换权重、不删不重打
Engram**：每次启动都必须看到 8 行 `reused=True`、`written_bytes=0`、0 行 `reused=False`。

流程：只读预检 → 取分支打 bundle（停产之前）→ hold 与停产 → 中继四节点 → 镜像门 → 生产形状两次启动各六次确定性（硬门一）→
dev 臂启动、release-eb1a 一次对 12-15 的 1214 参考记录（硬门二）→ single-stream、sampled 各一次（只记录）→ 切到生产形状并核对四节点
→ 收尾（先停心跳、再删 hold）。**终点**：新版本在服，大都督核对四节点之后窗口结束。两道硬门任一不过、或任何即停条件成立：第 8 节恢复当前生产（`PROD_SHA` + `spark-ds41f:1201` + 1214），
不切换。

**两个臂，同一个渲染加一个变量**（都从 `WINDOW_SHA` 的检出启动；生产形状就是 release 的冻结配方）：

| 用途 | 配置文件 | 与生产形状的渲染差 |
| --- | --- | --- |
| 确定性两次启动、最终在服 | `config/cluster.json`（站点形状 `tp4-switched-eb1a`；无 dev） | 就是它 |
| 套件（release-eb1a 的引擎网格要 dev 模式） | `experiments/2026-12-16-copy31-release/tp4-switched-dev.json` | 只多 `--env VLLM_SERVER_DEV_MODE=1` 这一对 token |

封存的 `experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json` 在本窗口**起不来**：它把 `upstreams_config` 指到候选锁
（`generated_from_baseline` 是 1214），提升后 `config/cluster.json` 的 `promoted_baseline` 是 copy31，doctor 报
`cluster and upstream locks name different baselines`（rc 1）。它仍是基线 `qualified_arms` 记的臂（测试读它，不启动它）。

**两道硬门与记录项**（数值带写死，窗口 worker 不现定；三条带从封存的 `arm_gate.py` 读，不抄）：

1. **确定性硬门**：生产形状（七个开关全开、无 dev）两次启动各六次，`det_compare.py` 比两次启动，rc=0 才过；不过 → 第 8 节。
   **记录项**：是否等于 12-15 的 12 行记录（`det_record.py`，`2567aa0de3e2`、`c79510cd8176`、`a36a043998d3`、`12c78acb1858`；原件
   `experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt`）。等于记等于；**不等于不停机、不恢复**，照常跑完并把
   输出写进回执，由大都督请业主定。预期等于（候选窗口里 Arm 1 的第一次启动 6 行全等；release 套件每次自带的 256 条贪婪响应与对照全同）。
2. **吞吐门**：release-eb1a 一次，对 12-15 的 1214 参考记录（`manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched`）：
   c16、c8 的 `decode tok/s, paired` 不低于参考的 99 %；poisson 的不低于 0 %；prefill 三档都在 ±2 % 内（5.5 的表）。
   `PASS` 过；`STOP` 停在那一步用 `escalation` 报大都督、等裁定；`FAIL` → 第 8 节。
3. **只记录**：single-stream 一次（新版本参考记录的第三份，`manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream/`
   由本窗口之后的记录提交带上：`c1.json`、`conditions.json`、`suite.json`、`release-table.txt`、`README.md`）、sampled 一次。不设线。

**hold 的处置（业主 12-16 定）：`remove`。** 恢复后直接接流量，没有「等验收」的缓冲：两道硬门是全部的保护，第 6.2 节的四节点核对
一步不省；收尾**先停心跳进程 `hold.py`，再删 `~/spark-hold.json`**，顺序不能反（7.2）。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/ds1214-release-1214-copy31` 已推到 fork，`WINDOW_SHA` 是它的完整 40 位；
**执行前由协调员确认 hold 在**（沿用分支，见 2.2）；业主给定 `WINDOW_HARD_MIN`（时间表见第 11 节：跑完全部最少 125 分钟，默认硬线
200）。本窗口**按设计没有 sudo**（第 10 节）；哪一步看起来绕不开 sudo，停下问。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（hostname
`spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname `spark-141e`，rank 3）。本机片段一律
`ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`。
`spark-eb1a` 是主机名，不是本机别名。每个节点的检出在 `~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处，同名不同机：本机 `~/rt1216sw/`（新目录，不覆盖候选窗口的 `~/rt1216ci/`）：每个 `ssh … | tee ~/rt1216sw/N-名字.txt`
的输出，`tee` 在本机执行。头节点的 `~/rt1216sw/`：启动回执、确定性输出、套件输出目录、核对文件，都在检出之外。每一步记下起止时间
（片段自带 `date -u`）。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒，之后用
`echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc 送不过去），
远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条
`python3 …`、每条 `bash …/scripts/…`、每条远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否
结束只看它的 `rc=` 行，不看 `pgrep`**。本窗口没有后台起的步骤。

## 0. 硬规则

- 不改仓库里的任何文件、不 `git commit`（节点上没有 git 身份）、不向 `origin` push、不 `cluster sync`、不 `--change-shape`、不用 rsync
  推脏工作树、不删任何 `.packed`、不 `docker build`、不跑发布测试（这个镜像的发布测试在候选窗口过了，镜像是同一个 digest）。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停条件**（任一条成立：跳到第 8 节恢复当前生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 4 节的镜像门不过（四节点 tag、image id、vLLM 树标签任一不对）；
  3. 任何一次启动后的启动门（`boot-arm.sh`）退出非 0，或启动日志出现 `KernelNotPreparedError`；
  4. 5.3 的确定性硬门打印 `HARD GATE FAILED`（`det-compare rc` 不是 0）；`det-record rc` 不是 0 **不算**（那是记录项，照常继续）；
  5. 5.5 的吞吐门打印 `FAIL`（或 rc 2，记录读不出）：恢复；打印 `STOP` 时**停在那一步，用 `escalation` 报大都督，等裁定**（不恢复，
     不往下跑）；
  6. 6.2 的四节点核对任何一行 `FAIL` 或退出 6：生产已在 copy31 上但没核对过，**同样走第 8 节恢复当前生产**，把 FAIL 行抄进汇报；
  7. 任何一步超过第 11 节表里的超时线；
  8. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始 6.1，就跳到第 8 节。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/ds1214-release-1214-copy31 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-200}"
mkdir -p ~/rt1216sw
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; } | tee ~/rt1216sw/0-dispatch.txt
```

`PROD_SHA` 在 1.3b 之后设：`PROD_SHA=$(…)`，值是 1.3b 那行 `prod_sha=` 后面的 40 位。`H_CFG`、`H_LOCK`、`H_DEV` 在 1.4 之后由函数设好。

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

（照候选任务书的 1.1，只改 tee 路径。）

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1216sw/1-start.txt
```

### 1.2 四个别名各打到哪个主机

（照候选任务书的 1.2，只改 tee 路径。）

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1216sw/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

（照候选任务书的 1.3，只改 tee 路径。此刻的生产与候选窗口之前相同：1214 权重、`spark-ds41f:1201`、`ce61e3135`。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/1-precheck.txt
mkdir -p ~/rt1216sw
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

逐项对期望值（与候选任务书的表相同）：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 在，holder 以 `大都督` 开头；由协调员确认沿用（2.2）。不在：问协调员后再按 2.2 新建 |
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
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过（12-15、12-16 的窗口都是 `inactive`） |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |
| Engram 目录 | 每节点恰好两个文件 `engram-layer1-tp4-rank<R>.packed`、`engram-layer14-tp4-rank<R>.packed`，R 是该节点的 rank（头 0、a89f 1、2fe7 2、141e 3），各约 26 GB。少一个：停下问协调员 |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

（照候选任务书的 1.3b，只改 tee 路径。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1216sw/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1216sw/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1216sw/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: the four nodes are not on one commit"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor ce61e3135b97e5ea2a198d981b229ef3ae97dc16 "$SHA" || { echo "ABORT: $SHA does not descend from ce61e3135"; exit 5; }
grep -o '"promoted_baseline": "[^"]*"' ~/nvmodels/spark-ds41f/config/cluster.json
echo "$SHA" > ~/rt1216sw/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，`"promoted_baseline": "2026-12-15-spark-ds41f-1214"`，最后一行 `prod_sha=<40 位>`。
把那一行里的 40 位设进你的 shell：`PROD_SHA=<40 位>`，并追加到 `~/rt1216sw/0-dispatch.txt`。退出 3 / 4 / 5：停下问协调员。
`ce61e3135` 是 1214 切换窗口留在节点上的生产提交；它的后代也可以。它和 `site/on-main` 在 `b0bb73b21119` 分叉，所以 bundle 的基点
是 `b0bb73b21119`，两边都有它。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

放在停产之前：取分支要连 github.com，连不上时窗口不开，生产不动。整段放在一个函数里：检查不过时它打印原因并返回，
不关掉你的 shell（`T0`、`PROD_SHA` 后面还要用）。本机，在任意含 `fork` 远端的检出里（当前目录就是它）。

```sh
E=experiments/2026-12-16-copy31-release
pack_window_commit() {
  git fetch fork +aotsukiqx/ds1214-release-1214-copy31:refs/copy31-release/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/copy31-release/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/copy31-release/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor b0bb73b21119ebb6b238ba7aa4b964c24150ba03 refs/copy31-release/head || { git update-ref -d refs/copy31-release/head; echo "the relay tip does not descend from b0bb73b211"; return 1; }
  echo "commits over b0bb73b211: $(git rev-list --count b0bb73b21119ebb6b238ba7aa4b964c24150ba03..refs/copy31-release/head)"
  git bundle create /tmp/copy31-release.bundle b0bb73b21119ebb6b238ba7aa4b964c24150ba03..refs/copy31-release/head || { git update-ref -d refs/copy31-release/head; return 1; }
  git update-ref -d refs/copy31-release/head
  bundle_head=$(git bundle list-heads /tmp/copy31-release.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_BOOT=$(git show "$WINDOW_SHA:experiments/2026-12-16-copy31-release/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:experiments/2026-12-16-copy31-release/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_REFGATE=$(git show "$WINDOW_SHA:experiments/2026-12-16-copy31-release/scripts/ref_gate.py" | shasum -a 256 | cut -c1-64)
  H_DEV=$(git show "$WINDOW_SHA:experiments/2026-12-16-copy31-release/tp4-switched-dev.json" | shasum -a 256 | cut -c1-64)
  H_CFG=$(git show "$WINDOW_SHA:config/cluster.json" | shasum -a 256 | cut -c1-64)
  H_RECIPE=$(git show "$WINDOW_SHA:releases/spark-ds41f-1214-copy31/cluster.json" | shasum -a 256 | cut -c1-64)
  H_LOCK=$(git show "$WINDOW_SHA:releases/spark-ds41f-1214-copy31/upstreams.lock.json" | shasum -a 256 | cut -c1-64)
  H_DET=$(git show "$WINDOW_SHA:experiments/2026-12-16-copy31-image/scripts/det_record.py" | shasum -a 256 | cut -c1-64)
  H_CMP=$(git show "$WINDOW_SHA:experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py" | shasum -a 256 | cut -c1-64)
  H_ARMGATE=$(git show "$WINDOW_SHA:experiments/2026-12-16-copy31-image/scripts/arm_gate.py" | shasum -a 256 | cut -c1-64)
  case "$H_BOOT $H_GATE $H_REFGATE $H_DEV $H_CFG $H_RECIPE $H_LOCK $H_DET $H_CMP $H_ARMGATE" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_BOOT" = 759f8c9f2d871fd864bde891f54eb997c6d3cef9088f80ed419851701463d350 ] || { echo "boot-arm.sh at WINDOW_SHA is not the file this brief checked (sha256 $H_BOOT)"; return 1; }
  [ "$H_GATE" = d987eb1af0ff3471d237248c498cc6beac3635e731b0cea1c20836604d4b5bc9 ] || { echo "boot-gate.sh at WINDOW_SHA is not the file this brief checked (sha256 $H_GATE)"; return 1; }
  [ "$H_REFGATE" = 5cffebd2d242ed60001bd9954e3c664fc229d733f84a80a2d9586e7d75f3a33e ] || { echo "ref_gate.py at WINDOW_SHA is not the file this brief checked (sha256 $H_REFGATE)"; return 1; }
  [ "$H_DEV" = 0dcff5e8e5ec731973a1bf5b326738965dd70d45de6b189741d5b304cbbe4a84 ] || { echo "tp4-switched-dev.json at WINDOW_SHA is not the file this brief checked (sha256 $H_DEV)"; return 1; }
  [ "$H_CFG" = cf6480fc9f643c2740897ef0f7cafbf70cf48af58d1d7dced73595810c3f5366 ] || { echo "cluster.json at WINDOW_SHA is not the file this brief checked (sha256 $H_CFG)"; return 1; }
  [ "$H_RECIPE" = dbfd46a8bfec29e2d9c7b8764c33f0fb31ea63e63f09dd6e2b5cf2f7994d8a28 ] || { echo "cluster.json at WINDOW_SHA is not the file this brief checked (sha256 $H_RECIPE)"; return 1; }
  [ "$H_LOCK" = 47a630a14225342318108004a2c9cbfca10aecbb907ff1f5e0f5a7c84e6b6ae9 ] || { echo "upstreams.lock.json at WINDOW_SHA is not the file this brief checked (sha256 $H_LOCK)"; return 1; }
  [ "$H_DET" = cb3d5e6aa074fa07a5326615ae3a0b3e2b5651555dea52b47cbb51c7db3cf8b5 ] || { echo "det_record.py at WINDOW_SHA is not the file this brief checked (sha256 $H_DET)"; return 1; }
  [ "$H_CMP" = d09d809fbd9316fdb99d88b2169bfdf444bbbe98b827d0c0f13ce61ec36c7571 ] || { echo "det_compare.py at WINDOW_SHA is not the file this brief checked (sha256 $H_CMP)"; return 1; }
  [ "$H_ARMGATE" = c28b40dc7fd86225e240260a0ed73063300e9c0ab8c1ced6725bc21a73900d78 ] || { echo "arm_gate.py at WINDOW_SHA is not the file this brief checked (sha256 $H_ARMGATE)"; return 1; }
  echo "bundle_head=$bundle_head commits_over_b0bb73b211=$(git rev-list --count b0bb73b21119ebb6b238ba7aa4b964c24150ba03..$WINDOW_SHA) H_BOOT=$H_BOOT H_GATE=$H_GATE H_REFGATE=$H_REFGATE H_DEV=$H_DEV H_CFG=$H_CFG H_RECIPE=$H_RECIPE H_LOCK=$H_LOCK H_DET=$H_DET H_CMP=$H_CMP H_ARMGATE=$H_ARMGATE" | tee ~/rt1216sw/1-relay-local.txt
}
pack_window_commit
```

函数照候选任务书的 1.4，改这些：分支名与本地 ref（`aotsukiqx/ds1214-release-1214-copy31`、`refs/copy31-release/head`）、bundle 名；祖先
检查只留一条（`b0bb73b21119`）；**十个哈希各与一个字面量核对**（本窗口要用的五个文件——两个启动脚本、`ref_gate.py`、dev 臂、
`config/cluster.json`——与 release 的冻结配方和锁，加三个封存脚本 `det_record.py`、`det_compare.py`、`arm_gate.py`——在 `WINDOW_SHA`
上的 sha256），空输入 sha256 的守卫行照旧。期望：回执一行里 `bundle_head=` 等于 `WINDOW_SHA`。`git fetch` 失败可以隔几秒再试，
最多 3 次，都算在第 1 步的超时线之内。检查不过：预检不过，不开窗。生产此时还在跑，什么都不要动，问协调员。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

（照候选任务书的 2.1。）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1216sw/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个（沿用的分支
照候选任务书的 2.2；它保留 `since`，只改写 holder、rule、note）。

（照候选任务书的 2.2，只改两处文字：rule 里本窗口是什么、note 里的任务书路径。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/2-hold.txt
set -e
mkdir -p ~/rt1216sw
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the switch to the release spark-ds41f-1214-copy31 (item 101: the copy31 image with its seven switches on, the 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-16-copy31-release/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the switch to the release spark-ds41f-1214-copy31 (item 101: the copy31 image with its seven switches on, the 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-16-copy31-release/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1216sw/hold.py <<'PY'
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
: > ~/rt1216sw/hb.log
nohup python3 ~/rt1216sw/hold.py >> ~/rt1216sw/hb.log 2>&1 </dev/null &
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

（照候选任务书的 2.3，正文逐字节相同，只改 tee 路径。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/2-stop.txt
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

四个节点都要检出 `WINDOW_SHA`：release 的冻结配方、`config/cluster.json`、本窗口的脚本与臂都在它里面。走 git bundle，不走
`git pull`、不走 `cluster sync`。bundle 已在 1.4 做好（`/tmp/copy31-release.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

（照候选任务书的 3.1，只改 bundle 名。）

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/copy31-release.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/copy31-release.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/copy31-release.bundle sparkeb1a:/tmp/copy31-release.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出

（照候选任务书的 3.2，改这些：本地 ref 与节点分支名换成 `copy31-release`；回执末尾核对 `config/cluster.json`、release 的锁、
dev 臂在 `WINDOW_SHA` 上的 sha256；回执目录。）

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_CFG=$H_CFG H_LOCK=$H_LOCK H_DEV=$H_DEV bash -s" <<'EOF' | tee ~/rt1216sw/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/copy31-release.bundle $n:/tmp/copy31-release.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/copy31-release.bundle >/dev/null; git fetch -q /tmp/copy31-release.bundle '+refs/copy31-release/head:refs/heads/site/copy31-release'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') cfg \$(sha256sum config/cluster.json | cut -c1-64) lock \$(sha256sum releases/spark-ds41f-1214-copy31/upstreams.lock.json | cut -c1-64) dev \$(sha256sum experiments/2026-12-16-copy31-release/tp4-switched-dev.json | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 cfg <H_CFG> lock <H_LOCK> dev <H_DEV>`，四行相同；`H_CFG`、`H_LOCK`、`H_DEV`
是 1.4 回执里的值。对不上：停，问协调员（生产已停，hold 保持；除非协调员让你恢复，不要自己动）。

## 4. 镜像门（T+6 到 T+7，预计 1 分钟）

镜像已在四个节点上（候选窗口 4.3 分发，`spark-ds41f:copy31-image-1`，`sha256:b159c80f…`）。不构建、不跑发布测试。四节点都要有
这个 tag、同一个 image id（等于资格窗口量的那个）、vLLM 树标签是 `a3fc638f…`。

（照候选任务书的 4.4，多一行：image id 必须等于 `b159c80f…`；回执目录。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/4-4-image-labels.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) $(docker image inspect spark-ds41f:copy31-image-1 --format "{{index .Config.Labels \"local.spark-ds41f.vllm.tree\"}} {{.Id}}")"' </dev/null
done | tee ~/rt1216sw/image-labels.txt
TREE=$(awk '{print $2}' ~/rt1216sw/image-labels.txt | sort -u)
ID=$(awk '{print $3}' ~/rt1216sw/image-labels.txt | sort -u)
N=$(grep -c ' a3fc638f0867c49f88a97484b66815d8f4b75126 sha256:' ~/rt1216sw/image-labels.txt)
echo "nodes_with_tree=$N tree=$TREE image_id=$ID"
[ "$N" = 4 ] && [ "$(printf '%s\n' "$ID" | wc -l | tr -d ' ')" = 1 ] && echo "image labels gate ok" || { echo "ABORT: image spark-ds41f:copy31-image-1 is not the same build with tree a3fc638f0867 on all four nodes"; exit 3; }
[ "$ID" = sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1 ] && echo "image id gate ok" || { echo "ABORT: image id $ID is not the qualified build sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1"; exit 4; }
EOF
```

期望：四行 `<hostname> a3fc638f0867c49f88a97484b66815d8f4b75126 sha256:b159c80f…bcd1`，ID 四行相同，`nodes_with_tree=4`，`image labels gate ok`，
`image id gate ok`。退出 3 或 4：走第 8 节。

## 5. 两道硬门与三个套件（T+7 到 T+119，预计 112 分钟）

每次启动都是同一段：`experiments/2026-12-16-copy31-release/scripts/boot-arm.sh ARM 回执名 镜像 开关行数 dev行数`：`cluster start --replace --apply`，
四节点容器事实与 Engram 行写 `~/rt1216sw/boot-<回执名>.txt`，打印 `reused_true=… written_zero=… written_positive=… reused_false=…`，再跑
`boot-gate.sh`（**复用方向：`reused_true=8`、`written_zero=8`、`written_positive=0`、`reused_false=0`**；12-15 的重打方向
`reused_true=0 written_positive=8` 在这里必退出 3；另外核命令行里是 1214、镜像 tag 与 ID 四节点一致、profile 标签、`switch_lines=7`、
dev 行数——生产形状 0、dev 臂 1）。退出码：2 文件缺，3 Engram，4 命令行，5 镜像或 profile，6 环境，7 没在跑。`boot rc=0` 才往下。
启动门与候选任务书的 `boot-arm.sh`/`boot-gate.sh` 是同一套检查加了 dev 行数参数；封存的两个脚本不复制、不改。

六次确定性的命令原样用（出处：`experiments/2026-12-15-ds1214-qualification/window-brief.md` 第 449–454 行；`--tokens 192 --long-lines 700 --wide`
三个参数只属于 r6g 那个工具，`sonar_determinism.py` 不带）。套件命令的参数照候选任务书的 6.4、6.7：
`--compare none --allow-mismatch --cool-below 60 --cool-timeout 900`。**热保护**：bench 自带的守卫在任一节点 GPU 离降频线 5 °C 以内时中止
整个套件。套件被中止：被中止的行记为**未测**，不重跑，不加任何参数，抄 `HALT:` 那一行，用 `escalation` 回报，最多等 10 分钟裁定；
release-eb1a 被中止即吞吐门无从判起，按硬门不过走第 8 节；single-stream、sampled 被中止只记录。

时间不够时的跳过规则只在第 11 节写一次。

### 5.1 生产形状，启动 1：启动门、六次确定性（T+7 到 T+21，预计 14 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-1-prod-b1-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-release/scripts/boot-arm.sh config/cluster.json prod-b1 spark-ds41f:copy31-image-1 7 0 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-1-prod-b1-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1216sw/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1216sw/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1216sw/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216sw/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216sw/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1216sw/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1216sw/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

期望：`boot rc=0`（末行 `boot gate ok (prod-b1)`，之前一行 `reused_true=8 written_zero=8 written_positive=0 reused_false=0`，
`dev_mode_lines=1 x0 dev_mode_lines=0 x4 switch_lines=7 x4`）；六次都生成了文件。

### 5.2 生产形状，启动 2：启动门、六次确定性（T+21 到 T+35，预计 14 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-2-prod-b2-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-release/scripts/boot-arm.sh config/cluster.json prod-b2 spark-ds41f:copy31-image-1 7 0 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-2-prod-b2-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1216sw/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1216sw/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1216sw/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216sw/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1216sw/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1216sw/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1216sw/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

期望：同 5.1（`boot gate ok (prod-b2)`）。

### 5.3 确定性硬门与记录项（T+35，不到 1 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-3-det-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1216sw/det-b1 ~/rt1216sw/det-b2 </dev/null > ~/rt1216sw/det-compare.txt; DET=$?
cat ~/rt1216sw/det-compare.txt; echo "det-compare rc=$DET"
python3 experiments/2026-12-16-copy31-image/scripts/det_record.py experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1216sw/det-b1 ~/rt1216sw/det-b2 </dev/null; echo "det-record rc=$?"
[ "$DET" = 0 ] && echo "determinism hard gate ok" || { echo "HARD GATE FAILED: the two production-shape boots are not identical (det-compare rc=$DET); go to section 8"; exit 3; }
EOF
```

期望：`det_compare.py` 十二行 `identical=True tokens=192`、`across det-b2 and det-b1: every run equals its counterpart`、
`det-compare rc=0`，末行 `determinism hard gate ok`。**硬门是 `det-compare rc=0`**：不是 0，片段自己以 3 退出并打印
`HARD GATE FAILED`（硬规则第 4 条），把 `det-compare.txt` 原样抄下，走第 8 节。`det_record.py` 的两行是**记录项**：末行
`record: 12 of 12 lines equal the record in fields 1-8; all repeats agree`、`det-record rc=0` 就记等于；出现 `DIFF` 行、`det-record rc=1`
就记不等于并把那几行抄进汇报，**不停机、不恢复、照常往下**。两个脚本都从封存目录原样调用，不复制、不改。

### 5.4 dev 臂启动、release-eb1a 一次（T+35 到 T+87，预计 52 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-4-dev-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-release/scripts/boot-arm.sh experiments/2026-12-16-copy31-release/tp4-switched-dev.json dev-b1 spark-ds41f:copy31-image-1 7 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-4-dev-rel.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-release/tp4-switched-dev.json
mkdir -p ~/rt1216sw/suites/release-eb1a
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite release-eb1a --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label copy31-b1 --output ~/rt1216sw/suites/release-eb1a/copy31-b1 </dev/null; echo "suite rc=$?"
date -u +%FT\TZ
EOF
```

期望：`boot rc=0`（`dev_mode_lines=1 x4 dev_mode_lines=0 x0 switch_lines=7 x4`，同样 8/8/0/0）；`suite rc=0`，
`~/rt1216sw/suites/release-eb1a/copy31-b1/` 下十步的文件都在（`model.json.gz`、`grid.json`、`c16.json`、`c8.json`、`poisson.json`、
`stall-3.json`、`stall-11.json`、`stall-15.json`、`prefill.json`、`conditions.json`、`suite.json`）。输出目录名就是套件名，7 节的表按它找。

### 5.5 吞吐门（T+87，不到 1 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-5-gate.txt
cd ~/nvmodels/spark-ds41f
python3 experiments/2026-12-16-copy31-release/scripts/ref_gate.py manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched ~/rt1216sw/suites/release-eb1a/copy31-b1 </dev/null > ~/rt1216sw/ref-gate.txt; GATE=$?
cat ~/rt1216sw/ref-gate.txt; echo "ref-gate rc=$GATE"
[ "$GATE" = 0 ] && echo "throughput gate ok" || { echo "THROUGHPUT GATE NOT PASSED: ref-gate rc=$GATE (1 FAIL or 2 unreadable: go to section 8; 3 STOP: escalate and wait here)"; exit "$GATE"; }
EOF
```

`ref_gate.py 参考目录 候选目录`：Sonar 自己的比较（`compare_results`，封存 `arm_gate.py` 的同一个调用），一对（参考记录对候选这
一次启动）出一个数，按单对判；带从 `arm_gate.py` 读：

| 指标 | 过 | 停下报大都督 | 不过 |
| --- | --- | --- | --- |
| c16、c8 的 `decode tok/s, paired` | ≥ −1.00 % | −2.00 % 到 −1.00 % | < −2.00 % |
| poisson 的 `decode tok/s, paired` | ≥ 0.00 % | −1.50 % 到 0.00 % | < −1.50 % |
| prefill 三档（32,768 / 131,072 / 262,144 tok/s） | 每档都在 −2.00 % 到 +2.00 % | 某档在 −3.00 % 到 −2.00 %，或高于 +2.00 % | 某档 < −3.00 % |

参考是 12-15 的 1214 记录（`manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched`，在检出里）；候选是 5.4 的那一次。这三条与派工
要求的线是同一组数（c16、c8 不低于参考的 99 %；poisson 配对不低于 0；prefill 在 ±2 % 内）。期望：末两行 `release gate: PASS`、
`throughput gate ok`。rc=3（末行 `STOP: …`）：**停在这一步，用 `escalation` 把整段输出发大都督，等裁定**；rc=1（`FAIL`）或 2（记录
读不出）：走第 8 节。

### 5.6 single-stream 一次，只记录（T+87 到 T+95，预计 8 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-6-single.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-release/tp4-switched-dev.json
mkdir -p ~/rt1216sw/suites/single-stream
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite single-stream --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label copy31 --output ~/rt1216sw/suites/single-stream/copy31 </dev/null; echo "suite rc=$?"
date -u +%FT\TZ
EOF
```

新版本参考记录的第三份：`~/rt1216sw/suites/single-stream/copy31/` 的 `c1.json`、`conditions.json`、`suite.json`，取回后由记录提交带进
`manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream/`（照 1214 的同名目录：加 `release-table.txt` 与 `README.md`）。
不设线。期望 `suite rc=0`。

### 5.7 sampled 一次，只记录（T+95 到 T+119，预计 24 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/5-7-sampled.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-16-copy31-release/tp4-switched-dev.json
mkdir -p ~/rt1216sw/suites/sampled
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite sampled --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label copy31 --output ~/rt1216sw/suites/sampled/copy31 </dev/null; echo "suite rc=$?"
date -u +%FT\TZ
EOF
```

只记录（c1、c8、c16 各一步）。对照是今天参考记录 `manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-sampled`（Arm 1 的那一次）。
期望 `sampled rc=0`。

## 6. 切到生产形状并核对（T+119 到 T+123，预计 4 分钟）

最后在服的必须是生产形状（无 dev）。5.7 之后服务还在 dev 臂上，所以这里再从 `config/cluster.json` 启动一次，然后核对四节点。

### 6.1 生产形状启动（T+119 到 T+122，预计 3 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/6-1-switch-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-16-copy31-release/scripts/boot-arm.sh config/cluster.json prod-final spark-ds41f:copy31-image-1 7 0 </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`（`boot gate ok (prod-final)`，`dev_mode_lines=1 x0 dev_mode_lines=0 x4 switch_lines=7 x4`，8/8/0/0）。

### 6.2 四节点核对（T+122 到 T+123，预计 1 分钟）

（照候选任务书 7 节的核对块，改期望值：HEAD 等于 `WINDOW_SHA`、镜像 `spark-ds41f:copy31-image-1`、image id `b159c80f…`、dev 行数 0、
开关行数 7、回执名。）

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA bash -s" <<'EOF' | tee ~/rt1216sw/6-2-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=') switch=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -cE '^SPARK_DS41F_(COPY_|C1_CONCAVE|UNCLAMP_DEAD|MARGINAL_TAU)')\"" </dev/null
done | tee ~/rt1216sw/switch-nodes.txt
while read -r line; do
  n=$(printf '%s\n' "$line" | awk '{print $1}')
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n HEAD" "$(f sha)" "$WINDOW_SHA"
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image tag" "$(f image)" spark-ds41f:copy31-image-1
  need "$n image id" "$(f id)" sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1
  need "$n switch lines" "$(f switch)" 7
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n model paths" "$(f paths)" 1
  need "$n names 1214" "$(f is1214)" 1
  need "$n dev mode lines" "$(f dev)" 0
done < ~/rt1216sw/switch-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1216sw/switch-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rt1216sw/switch-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rt1216sw/switch-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rt1216sw/switch-engram.txt)" 0
need "health" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 $URL/health </dev/null)" 200
need "models" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 $URL/v1/models </dev/null)" 200
need "models root" "$(curl -s --max-time 10 $URL/v1/models </dev/null | grep -o '"root":"[^"]*"' | head -1)" '"root":"/hub/DeepSeek-V4.1-Flash-1214"'
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; need "doctor --live rc" "$?" 0
date -u +%FT%TZ
echo "problems=$PROBLEMS"
[ "$PROBLEMS" = 0 ] || exit 6
echo "switch verify ok"
EOF
```

期望：每行 `PASS`，`problems=0`，`switch verify ok`，`doctor --live` 打印 `configuration OK; live cluster matches with 6 warnings`（那 6 条
是本站的固定建议）并 `PASS doctor --live rc = 0`。任何 `FAIL` 行或退出 6：走第 8 节恢复当前生产，把 FAIL 行原样抄进汇报。
**这一步不省**：hold 的处置是 `remove`，恢复后直接接流量，这道核对是恢复前最后一道保护。

## 7. 收尾（T+123 到 T+125，预计 2 分钟）

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：

```sh
ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null | tee ~/rt1216sw/7-1-watchdog.txt
```

2. hold 按业主的指示 `remove`：**先停心跳进程，再删文件**，顺序不能反（先删文件，`hold.py` 60 秒内自己退出，但那段时间里心跳还在
   写一个已经不存在的 hold 的名字；先停进程，文件才是一个 nobody 刷新的定稿）。两种都不启第二个心跳。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1216sw/7-2-hold.txt
pkill -f '[h]old.py'; sleep 2
LEFT=$(pgrep -af '[h]old.py' | wc -l | tr -d ' ')
echo "hold.py processes after pkill: $LEFT"
[ "$LEFT" = 0 ] || { echo "ABORT: hold.py still runs; ~/spark-hold.json left in place"; exit 3; }
rm -f ~/spark-hold.json
[ ! -e ~/spark-hold.json ] || { echo "ABORT: ~/spark-hold.json still exists"; exit 4; }
echo "hold removed after the heartbeat stopped"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
EOF
```

期望：`hold.py processes after pkill: 0`，`hold removed after the heartbeat stopped`。退出 3（`hold.py` 还在，文件没删）或 4（文件还在）：
用 `escalation` 报大都督，不重试超过一次。

3. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
mkdir -p ~/rt1216sw/head
scp -r -q sparkeb1a:rt1216sw/boot-*.txt sparkeb1a:rt1216sw/det-b1 sparkeb1a:rt1216sw/det-b2 sparkeb1a:rt1216sw/det-compare.txt sparkeb1a:rt1216sw/ref-gate.txt sparkeb1a:rt1216sw/suites sparkeb1a:rt1216sw/image-labels.txt sparkeb1a:rt1216sw/switch-nodes.txt sparkeb1a:rt1216sw/switch-engram.txt sparkeb1a:rt1216sw/nodes-head.txt sparkeb1a:rt1216sw/prod-sha.txt sparkeb1a:rt1216sw/restore-*.txt sparkeb1a:rt1216sw/verify-nodes.txt sparkeb1a:rt1216sw/active-arm.txt ~/rt1216sw/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls ~/rt1216sw/head
```

没全拷到：抄那一行，回报里写明缺了什么，不重试超过一次，不往下追。

## 8. 恢复当前生产（只在硬门不过、核对不过或超线时；预计 6 分钟，超时线 15 分钟）

回到切换前的生产：停掉最后启动的那个臂 → 四节点退回 `PROD_SHA`（1.3b 记下的；`config/cluster.json` 在它是 1214 的生产配置）→
从它启动 → 核对。**不删任何 `.packed`**：权重没换，启动必须看到 8 行 `reused=True`。即停条件成立时也是这一节。

（照候选任务书 7 节的恢复块与核对块，只改回执目录、bundle 与分支名；期望值不变：`PROD_SHA`、`spark-ds41f:1201`、`c289f4fe…`。）

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1216sw/7-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
ACTIVE=$(cat ~/rt1216sw/active-arm.txt 2>/dev/null || echo config/cluster.json)
echo "stopping what was started from $ACTIVE"
./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rt1216sw/restore-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rt1216sw/restore-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach $PROD_SHA </dev/null; git -C ~/nvmodels/spark-ds41f branch -D site/copy31-release >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rt1216sw/restore-checkouts.txt
[ "$(grep -c " $PROD_SHA dirty=0\$" ~/rt1216sw/restore-checkouts.txt)" = 4 ] || { echo "ABORT: a node is not back at $PROD_SHA clean; nothing started"; exit 4; }
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"
date -u +%FT%TZ
EOF
```

退出码：3 停不下来（什么都不启动，`escalation`）；4 有节点回不到 `PROD_SHA` 或不干净（什么都不启动；把 `restore-checkouts.txt`
抄进 `escalation`）；`restore start rc` 不是 0：`escalation`，不重试超过一次。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1216sw/7-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=')\"" </dev/null
done | tee ~/rt1216sw/verify-nodes.txt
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
done < ~/rt1216sw/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1216sw/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rt1216sw/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rt1216sw/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rt1216sw/restore-engram.txt)" 0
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

期望：每行 `PASS`，`problems=0`，`restore verify ok`，`doctor --live` 打印 `configuration OK; live cluster matches with 6 warnings`。任何 `FAIL`
行或退出 6：生产已经起来，把 FAIL 行原样抄进 `escalation`，不要自己重启。恢复并核对过之后，收尾照第 7 节（含先停心跳再删 hold）。

## 9. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败、一次 `scp` 失败）可以重跑同一步一次；连续两次失败即停。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续。
- 套件被热保护中止：记未测、不重跑、不加参数，回报后按 5 节的规则继续（release-eb1a 被中止即硬门不过）。
- 时间不够：只按第 11 节的规则跳过，跳过的步骤在汇报里单列。
- 不允许：改仓库文件；`--change-shape`；`cluster sync`；rsync 脏工作树；在节点上 `git commit`；删 `.packed`；`docker build`；重跑失败的
  启动超过一次；给套件加 5 节参数之外的任何参数；省掉 6.2 的四节点核对；先删 hold 文件再停 `hold.py`。

## 10. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`（权重不换），不构建，发布测试不在本窗口跑，Engram 目录只 `ls -l`。任何一步若看起来绕不开 sudo：
停下问协调员，不自己加。`grep -n 'sudo'` 在本任务书正文里命中的行都是说明（本节与硬规则），**命令行 0 条**；离线检查器
`experiments/2026-12-16-copy31-release/scripts/brief_check.py` 逐块列出并断言这个数。

## 11. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、只读预检、记生产提交、取分支与打 bundle） | T+0 到 T+4 | 4 min | 10 min | 12-16 候选窗口实测：T0 23:03:49 到 1.4 回执 23:04:48，约 1 分钟；留余量 |
| 2 hold 与停产 | T+4 到 T+5 | 1 min | 3 min | 12-16 实测：hold 23:05:03、停产 23:05:09 到 23:05:16，13 秒 |
| 3 中继四节点 | T+5 到 T+6 | 1 min | 3 min | 12-16 实测 23:05:26 到 23:05:33，7 秒 |
| 4 镜像门 | T+6 到 T+7 | 1 min | 2 min | 12-16 实测 23:30:55，四条 ssh，秒级 |
| 5.1 生产形状启动 1（启动门、六次确定性） | T+7 到 T+21 | 14 min | 30 min | 12-16 实测 6.6：启动 02:54:48 到 02:56:35（1 分 47 秒），六次确定性 02:56:35 到 03:07:27（10 分 52 秒） |
| 5.2 生产形状启动 2（同上） | T+21 到 T+35 | 14 min | 30 min | 同 5.1；12-15 两次启动的确定性各约 11 分钟（实测） |
| 5.3 确定性硬门与记录项 | T+35 | <1 min | 1 min | 纯读文件；12-16 实测 6.3 秒级（00:26:51） |
| 5.4 dev 臂启动、release-eb1a 一次 | T+35 到 T+87 | 52 min | 95 min | 12-16 实测 6.6 的 release-eb1a 03:07:27 到 03:57:27（49 分 59 秒），加启动约 2 分钟；12-15 实测约 46 分钟 |
| 5.5 吞吐门 | T+87 | <1 min | 1 min | 纯读文件 |
| 5.6 single-stream 一次 | T+87 到 T+95 | 8 min | 15 min | 12-15 窗口 2 实测 6 分钟（11:20:48 到 11:26:49），加冷却留余量 |
| 5.7 sampled 一次 | T+95 到 T+119 | 24 min | 45 min | 12-16 实测 6.7 的 sampled 05:03:32 到 05:27:10（23 分 38 秒） |
| 6.1 生产形状启动（启动门） | T+119 到 T+122 | 3 min | 10 min | 12-16 实测 7 节的停与启动 05:27:41 到 05:29:44（2 分 03 秒，含退回提交） |
| 6.2 四节点核对 | T+122 到 T+123 | 1 min | 5 min | 12-16 实测核对 16 秒 |
| 7 收尾（watchdog、停心跳、删 hold、取回证据） | T+123 到 T+125 | 2 min | 4 min | 12-16 实测收尾 05:29:56 到 05:31:38（1 分 42 秒） |
| 硬线（默认） | T+200 | | | 派工可以用 `WINDOW_HARD_MIN` 改 |

全程预计 **125 分钟（2 小时 5 分）**，跑完全部的最少 125 分钟；硬线默认 **T+200（3 小时 20 分）**：到线仍未开始 6.1 就跳到第 8 节。

**跳过规则（只在这里写一次）**。每一步开始之前算 `left = WINDOW_HARD_MIN - 已用分钟`。时间不够时按这个顺序跳，条件不满足的那一份
跳过，其余不跳；两道硬门、6.1、6.2、7 节永远不跳；被跳过的套件不补跑，在汇报里单列：

| 要开始的步 | 条件 | 依据（它之后必须做的最坏时长） |
| --- | --- | --- |
| 5.7 sampled | `left >= 64` | sampled 的超时线 45 + 之后必须做的 6.1 的 10、6.2 的 5、收尾 4（到线则改成第 8 节的 15 加收尾 4，同是 19） |
| 5.6 single-stream | `left >= 79` | single-stream 的超时线 15 + 上一行 sampled 的 64 |

5.4 的 release-eb1a 不跳：它是硬门。按默认硬线 200 分钟和预计时长，各步开始时的 `left` 是：5.4 的 release 165、5.6 的
single-stream 113、5.7 的 sampled 105，都在条件之上，三份都跑。硬线取 130 分钟时：5.6 开始时 `left` 是 43，小于 79，single-stream
与 sampled 都跳过，约 T+91 切到生产形状。大都督定 `WINDOW_HARD_MIN` 时按这张表。

## 12. 回执落盘与带回证据

- 本机 `~/rt1216sw/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、`2-watchdog`（若做了）、
  `2-hold`、`2-stop`、`3-relay`、`4-4-image-labels`、`5-1-prod-b1-boot`、`5-1-prod-b1-det`、`5-2-prod-b2-boot`、`5-2-prod-b2-det`、
  `5-3-det-gate`、`5-4-dev-boot`、`5-4-dev-rel`、`5-5-gate`、`5-6-single`、`5-7-sampled`、`6-1-switch-boot`、`6-2-verify`、
  `7-1-watchdog`（若做了）、`7-2-hold`；只在恢复时：`7-restore`、`7-verify`；`head/`（取回的回执）。
- 头节点 `~/rt1216sw/`：`boot-*.txt`、`active-arm.txt`、`image-labels.txt`、`nodes-head.txt`、`prod-sha.txt`、`det-b1/`、`det-b2/`、
  `det-compare.txt`、`ref-gate.txt`、`suites/release-eb1a/copy31-b1/`、`suites/single-stream/copy31/`、`suites/sampled/copy31/`、
  `switch-nodes.txt`、`switch-engram.txt`；只在恢复时：`restore-stopped.txt`、`restore-checkouts.txt`、`restore-engram.txt`、`verify-nodes.txt`。
- 汇报里照抄：四节点别名核对；预检表每项的实际值；1.3b 的 `prod_sha=`；停产前后四节点 `containers=` 与在途读数；中继的四行；镜像门的
  四行与两个 `gate ok`；每次启动的 `reused_true=…` 行与 `boot gate ok`；六次确定性的起止时间、5.3 的 `det-compare.txt` 全文与两个
  `rc=`；5.4 的 `suite rc=`、5.5 的 `ref-gate.txt` 全文；5.6、5.7 的 `suite rc=`；6.2 的每行 `PASS`/`FAIL`、`switch verify ok`、Engram
  三行；7.2 的两行；每一步的起止时间与 rc；偏离、跳过和没做的步骤。
- **终点**：6.2 核对过、7 节做完之后，新版本在服。把 6.2 的每行 `PASS`/`FAIL`、`switch verify ok` 与 7.2 的两行原样抄进汇报，
  大都督核对四节点之后窗口结束；汇报发出后不要再动集群。
