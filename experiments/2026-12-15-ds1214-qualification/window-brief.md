# 窗口任务书：「1201 镜像 + 1214 权重」自证（spark-eb1a；窗口待开，拿到即执行）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-15-ds1214-qualification/`。
结构照 `experiments/2026-12-13-copy31-dead-rows-starvation/window-brief.md`，节点侧命令以它和它的回执
（`receipts/window-1213/`）为准；集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**跑什么**：不换镜像、不改代码。用生产镜像 `spark-ds41f:1201` 和生产形状 `tp4-switched-eb1a` 的配置，只把模型换成节点上的
`DeepSeek-V4.1-Flash-1214`。臂文件 `experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json` 与
`config/cluster.json --shape tp4-switched-eb1a` 的渲染只差模型路径一个 token。这是「换权重自证」，不是 A/B：输出与 1017
不同是预期的。判据是：Engram 确实重新打包；同一启动内和两次启动之间确定性一致；吞吐不低于硬线；质量分数作为 1214 在
本站的第一个参考。生产 1017 在窗口末尾恢复。

**Engram 陷阱（整个窗口的关键）**：1017 与 1214 的 Engram 张量同形状、同字节数，本栈的读取器只看「文件存在且字节数等于
预期」（`open_disk_rows`），不看权重版本。所以每次换权重启动之前都要先删旧的 `.packed`：启动 1214 之前删 1017 的，恢复
1017 之前删 1214 的；两次启动都要在日志里看到 `reused=False`、`written_bytes>0`。1214 的第二次启动不删，要看到
`reused=True written_bytes=0`。删除脚本 `scripts/drop-engram-packed.py` 只在引擎停着的时候删。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`
（hostname `spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname `spark-141e`，
rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名
`spark-eb1a spark-141e spark-a89f spark-2fe7`（`bin/spark` 的节点表和 12-13 的回执用的就是它们）。`spark-eb1a` 是主机名，
不是本机别名。每个节点的检出在 `~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处。本机 `~/rt1215/`：每个 `ssh … | tee ~/rt1215/N-名字.txt` 的输出，`tee` 在本机执行。头节点的 `~/rt1215/`：
心跳脚本和日志、六次确定性的输出、套件输出目录、Engram 日志摘录，都在检出之外。每一步记下起止时间（片段自带
`date -u`）。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒，之后用
`echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc 送不过去），
远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条
`python3 …`、每条远端 `ssh -n` 都以 `</dev/null` 结尾，否则它或它拉起的 ssh 子进程会吃掉后面的脚本行（12-04 实测）。
`pgrep`/`pkill` 一律方括号写法（`"[s]onar|[b]in/spark"`）。

## 0. 硬规则

- 不构建镜像、不改补丁、不改生产配置（`config/cluster.json`、`releases/`、锁文件）、不向 `origin` push、不 `cluster sync`、
  不 `--change-shape`、不用 rsync 推脏工作树。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- 窗口里不重建、不下载质量评测的 harness：它不在就记「未跑」。
- 被套件自带的热保护中止**不是**即停条件，按 4.4 处理。
- **即停条件**（任一条成立：跳到第 6 步恢复生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 启动 1214 之后三样核对（4.2）任何一样看不到：容器不是本次新建的、命令行里不是 `DeepSeek-V4.1-Flash-1214`、
     8 行 `Engram packed rows` 不全是 `reused=False` 且 `written_bytes>0`；
  3. `release-eb1a` 的 c8 低于 **187.3** tok/s 或 c16 低于 **247.4** tok/s（比 1017 的参考 208.12 / 274.94 低 10%）；
     其余数字只是记录；
  4. 同一启动内两次重复不一致，或第二次启动的六次与第一次的六次不逐一相同；
  5. 任何一步超过表里的超时线（预计时长的两倍）；
  6. 连续两次启动失败，或启动日志出现 `KernelNotPreparedError`；
  7. 硬线：T+`WINDOW_HARD_MIN`（默认 270 分钟）之前生产必须回来（回滚也算回来）。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位）}"
QUALITY_HARNESS="${QUALITY_HARNESS:-}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-270}"
mkdir -p ~/rt1215
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "QUALITY_HARNESS=${QUALITY_HARNESS:-<unset>}"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; } | tee ~/rt1215/0-dispatch.txt
```

`WINDOW_SHA` 是窗口分支 `aotsukiqx/ds1214-qualification-window` 上那个提交的完整 SHA（`3b6d47277` 加三个提交：备件，对任务书的一处修正，把打包挪到预检）。
`QUALITY_HARNESS` 是含 `.work/quality-eval-prep` 的本机检出路径，没有就留空。`WINDOW_HARD_MIN` 是生产必须回来的硬线（分钟）。

## 1. 准备与只读预检（T+0 到 T+8，预计 8 分钟）

### 1.1 本机：开始时刻、harness 在不在（停产之前做）

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1215/1-start.txt
if [ -n "$QUALITY_HARNESS" ] && [ -d "$QUALITY_HARNESS/.work/quality-eval-prep" ]; then
  echo "harness present at $QUALITY_HARNESS" | tee ~/rt1215/1-harness.txt
  "$QUALITY_HARNESS/.work/quality-eval-prep/tool-eval-bench/.venv/bin/tool-eval-bench" --version </dev/null | tee -a ~/rt1215/1-harness.txt
  shasum -a 256 "$QUALITY_HARNESS/.work/quality-eval-prep/datasets/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1/selection.json" </dev/null | tee -a ~/rt1215/1-harness.txt
else
  echo "QUALITY_HARNESS=${QUALITY_HARNESS:-<unset>}: harness absent; quality step = 未跑（harness 不在）" | tee ~/rt1215/1-harness.txt
fi
```

期望：harness 在时，版本串是 `3.0.1.dev10+g1cd7309e5`，`selection.json` 的 sha256 是
`6b5f2108068004401ad18c7514d1e524b9198a73a175089b82dfb1f2b85815b2`（12-01 的记录：
`experiments/2026-12-01-quality-eval-1201/results/tool-eval/tool-eval-bench.json` 的 `tool_eval_bench_version`、
`results/longbench/longbench-v2.json` 的 `selection_sha256`）。两者任一不符：质量一步不跑，记下实际值，照常往下走，汇报里
写明。harness 不在：记「未跑（harness 不在）」，写明变量取值、这段命令和输出。两种情况都不是即停条件。

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1215/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/1-precheck.txt
mkdir -p ~/rt1215
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; sudo -n ls -ld ~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n"
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"'
curl -sf --max-time 10 localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]" || echo "metrics unreadable"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py|[t]oken_determinism_text" || echo "$(hostname) no probe process"' </dev/null; done
df -h ~ | tail -1
EOF
```

1017 的 `.packed`（每节点两个，root 属主；四个节点并行算哈希前缀，每节点读 52 GB，约 1 到 3 分钟）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/1-precheck-engram.txt
d=$HOME/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  (ssh -n $n "sudo -n sh -c 'cd $d && ls -l --time-style=+%FT%TZ *.packed; sha256sum *.packed' | sed 's/^/$n: /'" </dev/null > ~/rt1215/engram-before.$n.txt 2>&1) &
done
wait
cat ~/rt1215/engram-before.spark-eb1a.txt ~/rt1215/engram-before.spark-a89f.txt ~/rt1215/engram-before.spark-2fe7.txt ~/rt1215/engram-before.spark-141e.txt
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 不存在。存在且 holder 不是你：停下问协调员；若是从前窗口留下的 `production restored` hold 且 `hold.py` 还在跑，问过后改写 holder、不启第二个心跳 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | `3b6d4727775487669019d6c3d74c008cd61b75c0`，`dirty=0` |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:1201` |
| 镜像 tag 与 ID | `spark-ds41f:1201`，`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`；`running true` |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1017`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1017` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过（12-13 是 `inactive`） |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`；`hold.py` 只允许是从前窗口留下的那一个 |
| Engram 目录 | 存在；每节点恰好两个文件 `engram-layer1-tp4-rank<R>.packed`、`engram-layer14-tp4-rank<R>.packed`，R 是该节点的 rank（头 0、a89f 1、2fe7 2、141e 3），各约 26 GB；把 `ls -l` 的大小和 `sha256sum` 的前 16 位抄进汇报 |

任何一项不符：停下问协调员，不即兴处理。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

第 3 步要送到头节点的 bundle 在这里做好。放在停产之前：取分支要连 github.com，连不上时窗口不开，生产不动。
整段放在一个函数里：检查不过时它打印原因并返回，不关掉你的 shell（`T0`、`H_DROP`、`H_RESTORE` 后面还要用）。

本机，在任意含 `fork` 远端的检出里（当前目录就是它）：

```sh
S=experiments/2026-12-15-ds1214-qualification/scripts
pack_window_commit() {
  git fetch fork +aotsukiqx/ds1214-qualification-window:refs/ds1214-window/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/ds1214-window/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/ds1214-window/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 3b6d4727775487669019d6c3d74c008cd61b75c0 refs/ds1214-window/head || { git update-ref -d refs/ds1214-window/head; echo "the relay tip does not descend from 3b6d47277"; return 1; }
  echo "commits over 3b6d47277: $(git rev-list --count 3b6d4727775487669019d6c3d74c008cd61b75c0..refs/ds1214-window/head)"
  git bundle create /tmp/ds1214.bundle 3b6d4727775487669019d6c3d74c008cd61b75c0..refs/ds1214-window/head || { git update-ref -d refs/ds1214-window/head; return 1; }
  git update-ref -d refs/ds1214-window/head
  bundle_head=$(git bundle list-heads /tmp/ds1214.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_DROP=$(git show "$WINDOW_SHA:$S/drop-engram-packed.py" | shasum -a 256 | cut -c1-64)
  H_RESTORE=$(git show "$WINDOW_SHA:$S/restore.sh" | shasum -a 256 | cut -c1-64)
  case "$H_DROP $H_RESTORE" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a script is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  echo "bundle_head=$bundle_head commits_over_3b6d47277=$(git rev-list --count 3b6d4727775487669019d6c3d74c008cd61b75c0..$WINDOW_SHA) H_DROP=$H_DROP H_RESTORE=$H_RESTORE" | tee ~/rt1215/1-relay-local.txt
}
pack_window_commit
```

期望：`commits over 3b6d47277: 3`；回执一行里 `bundle_head=` 等于 `WINDOW_SHA`。两个哈希取自提交本身（`git show`），不依赖工作树。
取不到脚本时哈希会是空输入的 sha256，函数会停下。
`git fetch` 失败可以隔几秒再试，最多 3 次，都算在第 1 步的超时线之内。
检查不过（函数打印原因、返回 1）：预检不过，不开窗。生产此时还在跑，什么都不要动，问协调员。

## 2. hold 与停产（T+8 到 T+11，预计 3 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1215/2-watchdog.txt
```

### 2.2 写 hold 与心跳

把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/2-hold.txt
set -e
mkdir -p ~/rt1215
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: keeping ~/spark-hold.json unchanged and not starting a second heartbeat"
  cat ~/spark-hold.json
  exit 0
fi
cat > ~/spark-hold.json <<JSON
{
  "holder": "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>",
  "since": "$(date -u +%FT%TZ)",
  "expected_end": null,
  "heartbeat": "$(date -u +%FT%TZ)",
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the 1214-weights qualification on the 1201 image (item 100); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-15-ds1214-qualification/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1215/hold.py <<'PY'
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
: > ~/rt1215/hb.log
nohup python3 ~/rt1215/hold.py >> ~/rt1215/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都按
`unknown` 处理，最多等 2 分钟（12 次），仍不是 0 就以非零退出，**不停产**，立即回报。只有排空到 0 才执行 `cluster stop`。

生产在预检之后、这一步之前已经停了（容器的 `State.Running` 不是 `true`）：不跑在途门（没有东西可排空），也不跑
`cluster stop`，打印 `production already stopped before 2.3`，用 `task-update` 报告，继续第 3 步。`cluster stop` 本身可重入：
容器不在时它对每个节点打印 `is already absent` 并返回 0。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/2-stop.txt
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

## 3. 中继窗口提交到四个节点（T+11 到 T+14，预计 3 分钟）

四个节点都要检出窗口提交：臂文件和两个脚本都在它里面。走 git bundle，不走 `git pull`、不走 `cluster sync`。
bundle 已在 1.4 节做好（`/tmp/ds1214.bundle`），这一节本机只做一件事：把它送给头节点。本机在这一步共发出两条对外命令：3.1 代码块里那条 `scp`，和 3.2 外层那条 `ssh`；本机的代码块里只有这一条 `scp`，没有 `git fetch`。

### 3.1 本机到头节点（本机唯一一条对外命令）

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/ds1214.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/ds1214.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/ds1214.bundle sparkeb1a:/tmp/ds1214.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出、两个脚本拷到检出之外（恢复时检出已经退回，检出里的副本就没了）

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_DROP=$H_DROP H_RESTORE=$H_RESTORE bash -s" <<'EOF' | tee ~/rt1215/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/ds1214.bundle $n:/tmp/ds1214.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/ds1214.bundle >/dev/null; git fetch -q /tmp/ds1214.bundle '+refs/ds1214-window/head:refs/heads/site/ds1214-window'; git checkout -q --detach $WINDOW_SHA; mkdir -p ~/rt1215; cp experiments/2026-12-15-ds1214-qualification/scripts/drop-engram-packed.py experiments/2026-12-15-ds1214-qualification/scripts/restore.sh ~/rt1215/; cd ~/rt1215; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l) drop \$(sha256sum drop-engram-packed.py | cut -c1-64) restore \$(sha256sum restore.sh | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 drop <H_DROP> restore <H_RESTORE>`，四行相同。对不上：停，问协调员
（生产已停，hold 保持；除非协调员让你恢复，不要自己动）。

## 4. 1214：删 Engram、两次启动、确定性、套件（T+14 到 T+140）

时间不够时的跳过规则只在第 8 节写一次。

### 4.1 删 1017 的 Engram（T+14 到 T+19，预计 5 分钟）

引擎已停（2.3 之后四节点 `containers=0`）。每个节点删它自己的两个文件：脚本先证明引擎已停，再打印每个文件的大小和
sha256 前 16 位，然后删，最后确认目录里没有 `.packed`。四节点并行，每节点读 52 GB。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/4-drop-1017.txt
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  (ssh -n $n 'sudo -n python3 ~/rt1215/drop-engram-packed.py --apply' </dev/null > ~/rt1215/drop-1017.$n.txt 2>&1; echo "rc=$?" >> ~/rt1215/drop-1017.$n.txt) &
done
wait
cat ~/rt1215/drop-1017.spark-eb1a.txt ~/rt1215/drop-1017.spark-a89f.txt ~/rt1215/drop-1017.spark-2fe7.txt ~/rt1215/drop-1017.spark-141e.txt
if grep -L '^rc=0$' ~/rt1215/drop-1017.*.txt; then echo "ABORT: a node did not remove its files"; exit 3; fi
echo "drop-1017 ok"
EOF
```

期望：每个节点 `mode=apply`、`spark-ds41f container: absent`、两行 `packed engram-layer… bytes=… sha256=…`（哈希前缀与 1.3
记的一致）、两行 `removed`、`directory holds no *.packed file`、`rc=0`；最后 `drop-1017 ok`。任何节点非 0：停，走第 6 步
（恢复 1017 时脚本会再删一次，1017 自己重打包）。

### 4.2 启动 1214（第一次）与三样核对（T+19 到 T+24，预计 5 分钟）

`--replace` 对已停的旧容器是 stop、改名为备份、用本 profile 渲染的命令新建；成功后删备份，所以每个节点只剩一个本次新建的
`spark-ds41f`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/4-boot1.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM cluster start --replace --apply --unqualified-shape </dev/null; echo "b1 start rc=$?"
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort | uniq -c; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1215/boot1-engram.txt
echo "reused_false=$(grep -c 'reused=False' ~/rt1215/boot1-engram.txt) written_positive=$(grep 'reused=False' ~/rt1215/boot1-engram.txt | grep -vc 'written_bytes=0 ') reused_true=$(grep -c 'reused=True' ~/rt1215/boot1-engram.txt)"
printf 'pack_s: '; grep -o 'pack_s=[0-9.]*' ~/rt1215/boot1-engram.txt | tr '\n' ' '; echo
EOF
```

期望（三样核对；**任何一样看不到就停，走第 6 步**）：
1. `b1 start rc=0`；四节点 `created` 的时间晚于片段开头的 `date -u`（是本次新建的容器），`running true`，
   `image spark-ds41f:1201`，`profile` 是臂文件路径。
2. 四节点的命令行里只有一行：`1 /hub/DeepSeek-V4.1-Flash-1214`。
3. `reused_false=8 written_positive=8 reused_true=0`；`pack_s:` 后面 8 个数。

把这行和 8 个 `pack_s` 抄进汇报，用 `task-update` 报告：**这是整个窗口的第一件事实**（Engram 是重新打包的，以及每层
用了多少秒）。

### 4.3 确定性：六条命令（第一次启动，T+24 到 T+36，预计 12 分钟）

命令原样用。12-13 那次任务书漏了 r6g 工具的三个参数（它默认 `--long-lines 400`、不带 `--wide`），这次三个参数必须在。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/4-det1.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1215/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1215/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1215/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1215/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1215/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1215/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1215/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1215/det-b1 </dev/null; echo "det-b1 rc=$?"
EOF
```

期望：六行 `identical=True tokens=192`，`within b1: both repeats equal`，`det-b1 rc=0`。**判据与以往不同**：换了权重，输出
理应不同，不与 1017 的四个哈希比。判据是：第一次启动内两次重复一致，且第二次启动的六次与第一次的六次逐个相同（4.6）。
`rc` 不是 0：即停，走第 6 步。

### 4.4 release-eb1a（第一次，T+36 到 T+82，预计 46 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/4-suite1.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json
mkdir -p ~/rt1215/suites/1214
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite release-eb1a --compare none --allow-mismatch --cool-below 60 --label 1214-b1 --output ~/rt1215/suites/1214/1214-b1 </dev/null; echo "b1 suite rc=$?"
date -u +%FT%TZ
python3 experiments/2026-12-15-ds1214-qualification/scripts/suite_lines.py ~/rt1215/suites/1214/1214-b1 </dev/null; echo "lines rc=$?"
EOF
```

参数与 12-01 的 1201-8192 参考逐字相同，只改 arm 路径、label、output（出处
`experiments/2026-12-01-1201-switch/receipts/bench.sh`）。**这是记录，不是「必须相同」的门**：换权重后生成内容和接受率会变，
吞吐自然有差异；其余逐行记下，作为 1214 自己的参考。硬线只有一条：`lines rc=0`，且 c8 不低于 **187.3**、c16 不低于
**247.4**（参考是 `manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched` 的 `c8.json`、`c16.json` 里的
`summary.output_tps.mean`：208.12、274.94）。`lines rc=1`（低于硬线）：不再跑第二次套件，跳到第 6 步恢复，回报。
`lines rc=3`（c8 或 c16 未测）或 `rc=2`（套件摘要不符、文件读不出）：记下，回报，按下面热保护的规则处理。

**热保护**：bench 自带的守卫在任一节点 GPU 离降频线 5 °C 以内时中止整个套件（12-13 在 141e 上 83 °C 中止过一次，那次
`thermal_slowdown_ms` 是 0.0），它不受 `--cool-below` 控制；`--cool-below 60` 只是每步之前把每个节点最热区降到 60 °C 以下的
等待。套件被中止时：被中止的行记为**未测**，不重跑，不自行加任何参数（包括 `--cool-timeout`；12-13 带 `--cool-timeout 60`
是中止之后的有意偏离，不是参考的参数），把 `HALT:` 那一行抄下来，用 `escalation` 回报，最多等 10 分钟裁定；没有裁定就按
本任务书继续下一步。

### 4.5 第二次启动 1214（T+82 到 T+85，预计 3 分钟）

**这次不删 Engram**：期望 8 行都是 `reused=True written_bytes=0`，证明文件在的时候复用判据照常工作。容器同样是本次新建。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/4-boot2.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM cluster start --replace --apply --unqualified-shape </dev/null; echo "b2 start rc=$?"
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort | uniq -c; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1215/boot2-engram.txt
echo "reused_true=$(grep -c 'reused=True' ~/rt1215/boot2-engram.txt) written_zero=$(grep 'reused=True' ~/rt1215/boot2-engram.txt | grep -c 'written_bytes=0 ') reused_false=$(grep -c 'reused=False' ~/rt1215/boot2-engram.txt)"
EOF
```

期望：`b2 start rc=0`；四节点 `created` 晚于片段开头的 `date -u`；命令行里只有一行 `1 /hub/DeepSeek-V4.1-Flash-1214`；
`reused_true=8 written_zero=8 reused_false=0`。对不上：记下并继续（这一步不是即停条件；恢复时脚本会删掉这些文件）。

### 4.6 确定性：六条命令（第二次启动）与跨启动比对（T+85 到 T+97，预计 12 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/4-det2.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p ~/rt1215/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rt1215/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rt1215/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1215/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rt1215/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rt1215/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rt1215/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1215/det-b1 ~/rt1215/det-b2 </dev/null; echo "det-b2 rc=$?"
EOF
```

期望：十二行 `identical=True tokens=192`，`within b1: both repeats equal`，`within b2: both repeats equal`，
`across b1 and b2: every run equals its counterpart`，`det-b2 rc=0`。这是确定性判据的后半（两次启动的六次逐个相同）。
`rc` 不是 0：即停，跳过第二次套件，走第 6 步。

### 4.7 release-eb1a（第二次，T+97 到 T+143，预计 46 分钟）

与第一次同一组参数，只改 label 和 output。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/4-suite2.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite release-eb1a --compare none --allow-mismatch --cool-below 60 --label 1214-b2 --output ~/rt1215/suites/1214/1214-b2 </dev/null; echo "b2 suite rc=$?"
date -u +%FT%TZ
python3 experiments/2026-12-15-ds1214-qualification/scripts/suite_lines.py ~/rt1215/suites/1214/1214-b2 </dev/null; echo "lines rc=$?"
EOF
```

判读同 4.4（硬线、热保护）。两次都测了的话，两次之间的差就是启动之间的离散度，照抄。

## 5. 质量：tool-eval-bench 与 LongBench 12 题（本机，T+143 到 T+183，预计 40 分钟）

harness 在且身份相符（1.1 的两个期望值都在 `1-harness.txt` 里）才跑；否则记「未跑」，跳到第 6 步。harness 在 Mac 上，
对头节点的 API 走 HTTP：并发 1，tool-eval-bench 经 `pace_proxy.py`（推理请求至少间隔 3.5 秒，即不超过 0.3 req/s），
LongBench 一次一个请求。harness 的脚本从它自己所在的检出取 venv 和数据集（`chain.sh` 写死 `.work/quality-eval-prep/`），
所以 `OUT` 指到 `~/rt1215/`，不写进那个检出。10 分钟的空载基线不取：API 是这个启动之后第一次被用，TTFT 上限用 Runbook B
的默认 15 秒（`MAX_TTFT=15`，与 12-01 相同）。

```sh
if grep -q '3.0.1.dev10+g1cd7309e5' ~/rt1215/1-harness.txt && grep -q '6b5f2108068004401ad18c7514d1e524b9198a73a175089b82dfb1f2b85815b2' ~/rt1215/1-harness.txt; then
  Q=$QUALITY_HARNESS; X=$Q/experiments/2026-12-01-quality-eval-1201; OUT=$HOME/rt1215/quality/results; URL=http://192.168.2.23:8000
  mkdir -p $OUT/tool-eval $OUT/longbench
  date -u +%FT%TZ
  python3 $X/sample_metrics.py --url $URL --interval 5 --out $OUT/metrics.jsonl </dev/null > $OUT/sampler.log 2>&1 &
  echo $! > $OUT/sampler.pid
  python3 $X/pace_proxy.py --listen 127.0.0.1:8902 --upstream 192.168.2.23:8000 --min-interval 3.5 --interval-file $OUT/tool-eval/pace.interval --log $OUT/tool-eval/proxy.jsonl </dev/null > $OUT/proxy.log 2>&1 &
  echo $! > $OUT/proxy.pid
  python3 $X/traffic_watch.py --metrics $OUT/metrics.jsonl --interval-file $OUT/tool-eval/pace.interval --log $OUT/traffic.log </dev/null > $OUT/traffic-watch.log 2>&1 &
  echo $! > $OUT/traffic-watch.pid
  sleep 5
  URL=$URL OUT=$OUT MAX_TTFT=15 bash $X/chain.sh tool-eval longbench </dev/null > $HOME/rt1215/quality/chain.out 2>&1
  echo "quality chain rc=$?"
  kill $(cat $OUT/sampler.pid $OUT/proxy.pid $OUT/traffic-watch.pid) 2>/dev/null
  echo "helpers stopped"
  date -u +%FT%TZ
  python3 $X/summarize.py --results $OUT </dev/null | tee $HOME/rt1215/quality/summary.md
  grep -o '"tool_eval_bench_version": "[^"]*"\|"final_score": [0-9.]*\|"rating": "[^"]*"\|"total_scenarios": [0-9]*' $OUT/tool-eval/tool-eval-bench.json
  grep -o '"accuracy": [0-9.]*' $OUT/longbench/longbench-v2.json | head -1
  grep -rn -i "parallel\|multiple tool\|two tool" $OUT/tool-eval/reports | head -5 || echo "no parallel-tool line in the reports"
  ls -la $OUT/tool-eval/data 2>/dev/null || echo "no bench data directory"
else
  echo "quality: 未跑（harness 不在或身份不符）"
  cat ~/rt1215/1-harness.txt
fi | tee ~/rt1215/5-quality.txt
```

判读：这是 1214 在本站的第一个分数，与 1017 的 92/100（tool-eval-bench，104 个场景）和 9/12（LongBench 12 题）并列，不作硬门。
`chain.sh` 在每个阶段之前等 API 空闲并要求抢占、错误、中止计数为 0（`gate.py`），阶段中 `watch.py` 发现排队、抢占或 TTFT
超限就停客户端（退出 2）。任何一种失败：记下阶段、退出码和 `chain.out` 的末 20 行，不重试，继续第 6 步。重点看并行工具
调用是否被正确解析（1214 比上一版更倾向于一次发多个工具调用）：抄下 `reports` 里与并行调用有关的行；没有这样的行就照实
写「报告里没有」；`data/` 下的 bench SQLite 留在本机（每轮的工具调用在里头，供事后离线取），只记路径。

## 6. 恢复生产 1017（T+183 到 T+193，预计 10 分钟；硬线见第 8 节）

### 6.1 跑恢复脚本

`~/rt1215/restore.sh` 是 3 步拷到每个节点检出之外的副本，可单独执行、被打断后能重入：生产已经在跑就只核对；1214 还在跑
就停；节点不在 `3b6d47277` 就退回去并比较完整 SHA；有 `.packed` 就调删除脚本（1017 必须重打包）；检出里有失败启动留下
的日志目录就先挪到 `~/rt1215/failed-starts/`；然后 `config/cluster.json cluster start --apply --replace`，核对 8 行
`reused=False`，再做 6.2 的全部核对。退出码：0 恢复并核对通过；2 不能在这里跑；3 节点回不到生产提交（什么都没启动）；
4 `.packed` 删不掉（什么都没启动）；5 启动失败；6 生产已起但核对有 FAIL；7 生产已起但 Engram 被复用。

```sh
ssh sparkeb1a 'bash ~/rt1215/restore.sh </dev/null 2>&1; echo "restore rc=$?"' </dev/null | tee ~/rt1215/6-restore.txt
```

即停条件成立时也是这一段：直接来这里，不删 Engram（脚本自己删）。
`restore rc=3` 或 `4`：生产没起来，`escalation`，照脚本打印的修复办法等协调员裁定。
`restore rc=5`（启动失败）：立即回滚：四节点 `git -C ~/nvmodels/spark-ds41f checkout -q --detach dcebc4d5bcc8004636b488cc7339afe180eaf484`（1129，镜像在四个节点上都在），再跑
`./bin/spark --cluster-config config/cluster.json cluster start --apply --replace </dev/null`，汇报里写明回滚已做、原因和证据。
`restore rc=6` 或 `7`：生产已起，把 FAIL 行原样回报，不要自己重启。

### 6.2 收尾

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：`ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. **hold 保留心跳**：刷新 `note`，不删 `~/spark-hold.json`，不停 `hold.py`，等协调员核实恢复后再指示撤除：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215/6-hold.txt
python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["note"] = "production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + "; awaiting coordinator confirmation"
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
pgrep -af "[h]old.py"
EOF
```

3. 对照表（纯 Python，不占 GPU，恢复之后在头节点跑；`|| true`：它只是记录）：

```sh
ssh sparkeb1a 'cd ~/nvmodels/spark-ds41f && python3 scripts/sonar_table.py --suites-dir ~/rt1215/suites 1214 1214-b1 manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched 1214-b2 </dev/null' </dev/null | tee ~/rt1215/6-tables.txt
```

（第二次套件没跑时去掉最后的 `1214-b2`。）`worker_done` 里照抄：6.1 的核对输出、8 个 `pack_s`、两次 `det_compare` 的输出、
两次 `suite_lines` 的输出、质量摘要或「未跑」的原因、每步起止时间与 rc、偏离和没做的步骤。

## 7. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败）可以重跑同一步一次；连续两次失败即停。
- 套件被热保护中止：记未测、不重跑、不加参数，回报后按 4.4 继续。
- 质量一步：harness 不在、身份不符、`gate.py` 拒绝、`watch.py` 停客户端，都只记录，不重试，不重建，不下载。
- 时间不够：只按第 8 节的一条规则跳过，跳过的步骤在汇报里单列。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续。
- 不允许：改镜像、补丁、生产配置；`--change-shape`；`cluster sync`；rsync 脏工作树；对生产容器发任何请求（恢复之后也不发）；
  未确认删 hold；窗口里重建 harness；给套件加 `--cool-timeout` 或别的参数；重跑被中止或低于硬线的套件。

## 8. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 准备与预检（含 52 GB × 4 的哈希） | T+0 到 T+8 | 8 min | 16 min | 12-13 预检 3 秒（无哈希）；sha256 读 52 GB 按 1 到 3 分钟估；含取分支与打 bundle（12-15 上一版任务书里本机一次真实 fetch 1.1 秒；这一版打包没有实测用时） |
| 2 hold 与停产 | T+8 到 T+11 | 3 min | 6 min | 12-13：hold 2 秒、停产 9 秒 |
| 3 中继四节点 | T+11 到 T+14 | 3 min | 6 min | 本机发出一条 scp 和一条 ssh；12-13：5 秒 |
| 4.1 删 1017 的 Engram | T+14 到 T+19 | 5 min | 10 min | 每节点再读 52 GB 算哈希后删 |
| 4.2 启动 1214 与核对 | T+19 到 T+24 | 5 min | 10 min | 12-01 就绪 +78 秒（复用）；11-14 记录重打包每层约 13.5 秒，整次启动 +221.6 秒 |
| 4.3 确定性六次 | T+24 到 T+36 | 12 min | 24 min | 12-13：Control 启动后到 single-stream 之前约 11 分钟 |
| 4.4 release-eb1a 第一次 | T+36 到 T+82 | 46 min | 70 min | 12-01 的参考 09:51:14 到 10:36:57（45 分 43 秒）；12-13 第二次 45.5 分钟 |
| 4.5 第二次启动 | T+82 到 T+85 | 3 min | 6 min | 同 4.2，复用时 +80 到 88 秒（12-13） |
| 4.6 确定性六次与比对 | T+85 到 T+97 | 12 min | 24 min | 同 4.3 |
| 4.7 release-eb1a 第二次 | T+97 到 T+143 | 46 min | 70 min | 同 4.4 |
| 5 质量（本机） | T+143 到 T+183 | 40 min | 60 min | 12-01：tool-eval 1,320 秒、LongBench 593 秒，加间隔 |
| 6.1 恢复（含删 1214 的 Engram、重打包、核对） | T+183 到 T+193 | 10 min | 15 min | 12-13：停与退回 10 秒、启动 80 秒、核对 16 秒；加重打包与哈希 |
| 6.2 收尾 | T+193 到 T+195 | 2 min | 4 min | 12-13：刷新 hold 与对照表 1 分钟 |

全程预计 **3 小时 15 分**；硬线默认 **T+270（4 小时 30 分）生产必须回来**，派工可以用 `WINDOW_HARD_MIN` 改。

**跳过规则（只在这里写一次）**。每一步开始之前算 `left = WINDOW_HARD_MIN - 已用分钟`。按预计时长，全程需要 195 分钟，
留 75 分钟余量。时间不够时按这个顺序跳：先跳第二次套件，再跳第一次套件，再跳第二次启动的六次确定性；质量不跳，除非
`left` 已经容不下它。每一步的最坏时长（超时线）之后还要留出它后面必须做的事，所以：

| 要开始的步 | 条件 | 依据（它之后的最坏时长） |
| --- | --- | --- |
| 4.4 第一次套件 | `left >= 175` | 套件 70 + 第二次启动 6 + 确定性 24 + 质量 60 + 恢复 15 |
| 4.6 第二次六次确定性 | `left >= 100` | 确定性 24 + 质量 60 + 恢复 15 |
| 4.7 第二次套件 | `left >= 150` | 套件 70 + 质量 60 + 恢复 15 |
| 5 质量 | `left >= 80` | 质量 60 + 恢复 15 |
| 6 恢复 | 总是在 `left >= 15` 时开始 | 恢复 15 |

按预计时长，各步开始时的 `left` 是：4.4 为 237、4.6 为 188、4.7 为 176、5 为 130、6 为 90，都在条件之上。硬线取 150 分钟
（只做启动、两次确定性和质量）时：4.4 的 `left` 是 117，跳过；4.6 是 114，跑；4.7 是 102，跳过；5 是 102，跑；约 T+98 恢复。
硬线取 90 分钟时：只做第一次启动和它的六次确定性，约 T+45 恢复。跳过的步骤在汇报里单列，被跳过的套件不补跑。

## 9. 回执落盘与带回证据

- 本机 `~/rt1215/*.txt`：`0-dispatch`、`1-start`、`1-harness`、`1-aliases`、`1-precheck`、`1-precheck-engram`、`2-watchdog`
  （若做了）、`2-hold`、`2-stop`、`3-relay`、`1-relay-local`、`4-drop-1017`、`4-boot1`、`4-det1`、`4-suite1`、`4-boot2`、
  `4-det2`、`4-suite2`、`5-quality`、`6-restore`、`6-hold`、`6-tables`；`quality/`（`chain.out`、`summary.md`、`results/`）。
- 头节点 `~/rt1215/`：`hb.log`、`engram-before.*.txt`、`drop-1017.*.txt`、`boot1-engram.txt`、`boot2-engram.txt`、`det-b1/`、
  `det-b2/`、`suites/1214/1214-b1/`、`suites/1214/1214-b2/`、`failed-starts/`（若有）。
- 汇报里照抄：四节点别名核对；预检表每项的实际值；停产前后四节点 `containers=` 与在途读数；中继的四行；4.1 每节点的两行
  `packed`；4.2 的三样核对与 8 个 `pack_s`；4.5 的 `reused_true=` 行；两次 `det_compare` 的输出；两次 `suite_lines` 的输出和
  对照表；质量分数或「未跑」的变量取值、命令和输出；6.1 的核对输出；每一步的起止时间与 rc；偏离、跳过和没做的步骤。
