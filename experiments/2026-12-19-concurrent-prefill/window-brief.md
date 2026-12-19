# 窗口任务书：并发预填测量（concurrent-prefill 套件；spark-eb1a；只测不升）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-19-concurrent-prefill/`。模型行：
`--agent omp --model local1api/glm-5.3-flash --effort high`。结构照 `experiments/2026-12-17-prefill-p1a-p2-prep/window-brief.md`
（下称 12-17 任务书）：hold、只读预检、scp 套件都在停产之前；集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**跑什么**：`experiments/2026-12-19-concurrent-prefill/suites/concurrent-prefill.json`（六步 run，全部 closed + context，
warmup 0，约 40.5 分钟计量）：N=1/2/4/8 各带自己的缓存 ~32,768 token 文档，N=2/4 各带 ~131,072 token 文档。动机是
inspiration 清单外的 `NVIDIA/hyperflare-inference` `docs/packed-prefill-design.md` 第 24-28 行的表（GB10、DSv4.1-Flash layer 3
TP4：64 行 3,947 µs/层＝61.7 µs/token，512 行 6,619 µs/层＝12.9 µs/token，1,024 行 7,625 µs/层＝7.45 µs/token——每层 FFN
在 ≤512-1,024 token 是读专家权重主导，packed 并发预填宣称 8.3× 的每层收益）；本站自己的 c1 预填是 32K=9,322 t/s
（3.5 s/次）、131K=9,789 t/s（13.4 s/次），两文档并发冷预填的实测答案只能来自本站。该文件本仓库 `docs/inspiration.md`
**没有条目**（已报协调员；本窗口不改 docs/）。对照对象是 `config/suites/release-eb1a-context.json` 内嵌的
`c8-context-131k` 步（warmup 60，12-01 实录 aggregate 183.68 tok/s、per-user p50 23.71 tok/s）与本站 c1 预填率。
`analyze.py`（同目录）把六个回执按写死的口径读出（口径与缺字段见该文件头注释，不改现场判断）。

**窗口形态**：一次启动、一次套件、核对、收尾。套件是纯 `run` 步（`needs_dev_rpc=False`，Sonar `suite.py` 实证：六步都是
`run`），**不需要 dev 臂**——cand 直接从生产配置 `config/cluster.json` 启动（生产镜像 `spark-ds41f:copy31-image-1`，
`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`，1214 权重，阈值 16,288）。唯一启动就是生产配置，
所以**成功路径的恢复＝核对，不重启**（4.1 的启动就是生产启动；第 5 节核对它）。失败路径才有第 5.2 节的
stop → `--replace` 重启。不构建任何镜像，不改补丁，不碰权重，**不切节点检出**（节点 checkout 全程停在原提交）。

**一次启动，不做第二次测量启动**：套件六步各自带 ≥10 个 batch 的 ci95（`summary.output_tps.ci95`，10 batches），
逐点区间自带；第二次启动的 boot 间方差对 0 求和的 warmup-0 矩阵不增加可判的量（判断口径是 volley 分离与逐点 ci95，
不是跨 boot 均值），省下的 30 分钟是硬线余量。若协调员要第二次启动，另派一轮，同套件同命令只换 `--label`。

**判法**（窗口不现定，全部写死）：
1. 启动门（4.1c）：四节点 `running true`、`image spark-ds41f:copy31-image-1`、同一 image id（上面那串 sha256）、
   `profile config/cluster.json`、模型路径 `/hub/DeepSeek-V4.1-Flash-1214`、`dev=0`；Engram 八行 `reused=True` 且
   `written_bytes=0`，零行 `reused=False`。任何一条不过：即停并恢复（第 5.2 节），报协调员。
2. 套件门（4.2c）：`rc=0`；六步 `<id>.json` + `suite.json` + `conditions.json` 落盘。`HALT:` 行（热保护中止）：
   **停在那一步等裁定**，不重跑、不加参数。`rc≠0` 无 `HALT:`：先 4.4 抓四节点容器日志尾部，再第 5.2 节恢复。
3. 读数口径（4.3 `analyze.py`）：volley（每槽首条在窗请求）分离开 concurrent 冷预填与稳态；`rc=2` 的缺清单**原样汇报**，
   不是停车条件（缺字段是记录，不是故障）。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/concurrent-prefill-measure` 已推 fork，`WINDOW_SHA` 是它的
完整 40 位；执行前由协调员确认 hold 在（沿用分支，见 2.2）；业主给定 `WINDOW_HARD_MIN`（本窗口默认 81＝套件 40.5 分钟×2
取整）与 `HOLD_END=remove`（派工已定）。**本窗口没有 sudo**（第 8 节）。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（hostname
`spark-a89f`）、`spark2fe7`（hostname `spark-2fe7`）、`spark141e`（hostname `spark-141e`）。本机片段一律
`ssh sparkeb1a 'bash -s' <<'EOF'`。头节点登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`，外层 ssh
**不加 `-n`**（`-n` 把 stdin 指到 /dev/null，heredoc 送不过去，远端什么都没跑）；远端循环里的 ssh 加 `-n` 并以
`</dev/null` 结尾。**heredoc 三坑**（12 月实测过三次的）：`-n` 吃掉正文；`</dev/null` 放在结尾定界符 `EOF` 之后等于先把
stdin 关了（正文送不过去）——它只放在**正文里**每条读 stdin 的命令后面；嵌套 heredoc（`python3 - <<'PY'` 在外层
`<<'EOF'` 里）的定界符必须不同名，且 Python 正文不得在行首出现外层定界符。`bash -s` 片段的 stdin 就是脚本本身：片段里
每条 `./bin/spark …`、每条 `python3 …`、每条远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。
**判断一步是否结束只看它的 `rc=` 行**：4.1/4.2 都是 `run-step.sh` 包着 `nohup setsid` 起的同步命令，等它的 rc 文件
（本机 `wait_rc`），**不看 `pgrep`**。

**留痕**分两处，同名不同机：本机 `~/rt1219/`（新目录）：每个 `ssh … | tee ~/rt1219/N-名字.txt` 的输出，`tee` 在本机执行。
头节点的 `~/rt1219/`：`cand-boot.sh`、`boot-cand.txt`、`logs/`、`rc/`、`suites/cand/`、`prod-sha.txt`、`nodes-head.txt`、
`hb.log`，都在检出之外。每一步记下起止时间（片段自带 `date -u`）。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的
epoch 秒，之后用 `echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

## 0. 硬规则

- 不改仓库里的任何文件、节点上不 `git commit`、不向 `origin` 或 `fork` push、不 `cluster sync`、不 `--change-shape`、
  不用 rsync 推任何树、不删任何 `.packed`、不直接 `docker build`（本窗口根本不构建）。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。套件自己的请求在 hold 建立并核对启动门之后才发。
- **即停并恢复**（任一条成立：跳到第 5.2 节恢复生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 启动门（4.1c）任何一条不过，或启动日志出现 `KernelNotPreparedError`；
  3. 套件 `rc≠0` 且无 `HALT:` 行（先做 4.4 抓日志，再恢复）；
  4. 任何一步超过第 9 节表里的超时线；
  5. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 5 节，就跳到第 5 节；任何**测量**步骤（4.1/4.2）开始前
     `left = WINDOW_HARD_MIN - 已用分钟 < 40` 就不再发它，跳到第 5 节（**恢复不受此限：任何时候恢复优先**——这是对
     12-17 任务书该条的有意偏离，原因：本窗口恢复可能只是一次核对，不能被硬线挡在停着的服务前面）。跳过的步骤在汇报里单列。
- **停在那一步等裁定**（不发新请求，不恢复；用 `escalation` 报协调员）：套件被热保护中止（`HALT:` 行）；在途门非零退出
  （2.3）；预检不符。协调员裁定后继续或恢复。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/concurrent-prefill-measure 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-81}"
HOLD_END="${HOLD_END:-remove}"
mkdir -p ~/rt1219
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee ~/rt1219/0-dispatch.txt
wait_rc() { for i in $(seq 1 "$2"); do out=$(ssh -n sparkeb1a "cat $3 2>/dev/null" </dev/null 2>/dev/null) || out=""
  [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }; sleep 10; done; echo "TIMEOUT: no rc line in $3 after $2 polls"; return 1; }
```

`wait_rc 名字 轮次数 头节点文件`：每 10 秒读一次头节点上的 rc 文件，读到就打印并返回 0；轮询用完打印 `TIMEOUT` 并返回 1
（算超线，走第 5.2 节）。`HOLD_END` 本窗口按派工为 `remove`；若协调员改口 `keep`，按第 6.2 节的 keep 分支执行。

## 1. 准备与只读预检（T+0 到 T+3，预计 3 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1219/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1219/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/1-precheck.txt
mkdir -p ~/rt1219
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n"
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"'
curl -sf --max-time 10 localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]" || echo "metrics unreadable"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py" || echo "$(hostname) no probe process"' </dev/null; done
df -h ~ | tail -1
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 在（沿用分支，由协调员确认）；不在：问协调员后再按 2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`（1.3b 判是否 79bcacbfc 的后代） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:copy31-image-1`，`running true` |
| 镜像 tag 与 ID | `spark-ds41f:copy31-image-1`，`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`（不符：停，问协调员——可能是别的窗口换了生产，本任务书的门全按这个 ID 写死） |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`；`hold.py` 只允许是从前窗口留下的那一个 |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（核对用；本窗口不切检出）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/1-nodes-head.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1219/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1219/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1219/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 "$SHA" </dev/null || { echo "ABORT: production HEAD $SHA does not descend from 79bcacbfc"; exit 5; }
echo "$SHA" > ~/rt1219/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

```sh
PROD_SHA=$(ssh -n sparkeb1a 'cat ~/rt1219/prod-sha.txt' </dev/null); echo "PROD_SHA=$PROD_SHA" | tee ~/rt1219/1-prod-sha.txt
[ "${#PROD_SHA}" = 40 ] || { echo "ABORT: PROD_SHA is not 40 characters"; }
```

期望：`prod_sha=<40 位>`，本机回显 `PROD_SHA=<40 位>`。退出 3/4/5 或长度不是 40：停，问协调员。

### 1.4 本机：套件与分析器的 sha256（scp 之前核对工作树）

```sh
E=experiments/2026-12-19-concurrent-prefill
H=$(shasum -a 256 $E/suites/concurrent-prefill.json | cut -c1-64)
A=$(shasum -a 256 $E/analyze.py | cut -c1-64)
echo "H_SUITE=$H"; echo "H_ANALYZE=$A" | tee ~/rt1219/1-kit-sha.txt
[ "$H" = dd38470166fd592a929d20c449e8a36ffe0cd650967e42ff2739fe600eaf496f ] || { echo "ABORT: suite in the working tree is not the one this brief checked (sha256 $H)"; }
[ "$A" = 2c0958cf8d0d53888b4907fd5f3380dc0177dbcd784d9d659049e8f247282afc ] || { echo "ABORT: analyze.py in the working tree is not the one this brief checked (sha256 $A)"; }
```

期望：两行都是上面写死的值。不是：停，问协调员（工作树不是窗口提交的内容）。

## 2. hold 与停产（T+3 到 T+4，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1219/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/2-hold.txt
set -e
mkdir -p ~/rt1219
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the concurrent-prefill measurement window (suite concurrent-prefill.json, one boot from config/cluster.json as cand, copy31-image-1, 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-19-concurrent-prefill/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the concurrent-prefill measurement window (suite concurrent-prefill.json, one boot from config/cluster.json as cand, copy31-image-1, 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-19-concurrent-prefill/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1219/hold.py <<'PY'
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
: > ~/rt1219/hb.log
nohup python3 ~/rt1219/hold.py >> ~/rt1219/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都按
`unknown` 处理，最多等 2 分钟（120 秒，12 次），仍不是 0 就以非零退出，**不停产**，立即回报（`escalation` 停下问）。
只有排空到 0 才执行 `cluster stop`。`cluster stop` 可重入。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/2-stop.txt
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

期望：`poll 1: in_flight=0`（或几轮后到 0），`stop rc=0`；`cluster stop` 的第一行是
`live: running: 4 nodes, TP4, context 716,800, KV … image spark-ds41f:copy31-image-1, started from config/cluster.json`；四节点
`containers=0 apps=0`。在途门以非零退出（`in_flight` 不是 0，或是 `unknown`）：**不停产**，用 `escalation` 问大都督；
等待的时间不计入下面各步的超时线。

## 3. 中继套件与分析器到头节点（T+4 到 T+5，预计 1 分钟）

本机对外只有 3.1 里那一条 `scp`（两个文件到头节点 `~/rt1219/`，检出之外；节点检出与 worker 节点什么都不需要——客户端
只在头节点跑）。

### 3.1 本机到头节点

```sh
relay_kit() {
  E=experiments/2026-12-19-concurrent-prefill
  H=$(shasum -a 256 $E/suites/concurrent-prefill.json | cut -c1-64)
  A=$(shasum -a 256 $E/analyze.py | cut -c1-64)
  [ "$H" = dd38470166fd592a929d20c449e8a36ffe0cd650967e42ff2739fe600eaf496f ] || { echo "suite is not the file this brief checked (sha256 $H)"; return 1; }
  [ "$A" = 2c0958cf8d0d53888b4907fd5f3380dc0177dbcd784d9d659049e8f247282afc ] || { echo "analyze.py is not the file this brief checked (sha256 $A)"; return 1; }
  echo "H_SUITE=$H"; echo "H_ANALYZE=$A" | tee ~/rt1219/3-relay-local.txt
  scp $E/suites/concurrent-prefill.json $E/analyze.py sparkeb1a:rt1219/ </dev/null || { echo "scp of the kit failed"; return 1; }
}
relay_kit
```

期望：scp 没有输出，`3-relay-local.txt` 两行。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点核对

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/3-relay.txt
sha256sum ~/rt1219/concurrent-prefill.json ~/rt1219/analyze.py
EOF
```

期望：两行 `dd38470166fd592a929d20c449e8a36ffe0cd650967e42ff2739fe600eaf496f  /Users placeholder`——即
`concurrent-prefill.json` 的 sha256 是 `dd3847…496f`、`analyze.py` 的是 `2c0958…2afc`。对不上：停，问协调员。

## 4. 测量启动与套件（T+5 到 T+49，预计 44 分钟）

### 4.1 生产配置启动 cand（T+5 到 T+7，预计 2 分钟，超时线 8 分钟）

**4.1a 写启动脚本**（写到头节点 `~/rt1219/cand-boot.sh`，检出之外；5.2 的恢复复用同一脚本）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-1-boot-write.txt
cat > ~/rt1219/cand-boot.sh <<'BOOT'
#!/bin/bash
# cand boot: production config with --replace, then per-node facts and the boot gate.
# Exit: 97 outside the checkout, the start's own rc when it is not 0, 3 when the gate fails.
cd ~/nvmodels/spark-ds41f || exit 97
F=~/rt1219/boot-cand.txt
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; src=$?
echo "start rc=$src"
date -u +%FT%TZ
[ "$src" = 0 ] || exit "$src"
echo "config/cluster.json" > ~/rt1219/active-arm.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'running {{.State.Running}} image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | sed 's/^/dev=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'" </dev/null
done > "$F"
cat "$F"
echo "reused_true=$(grep -c 'reused=True' "$F") written_zero=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ') written_positive=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 ') reused_false=$(grep -c 'reused=False' "$F")"
G=0
[ "$(grep -c 'running true' "$F")" = 4 ] && [ "$(grep -c 'image spark-ds41f:copy31-image-1' "$F")" = 4 ] \
  && [ "$(grep -c 'id sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1' "$F")" = 4 ] \
  && [ "$(grep -c 'profile config/cluster.json' "$F")" = 4 ] \
  && [ "$(grep -c '/hub/DeepSeek-V4.1-Flash-1214' "$F")" = 4 ] && [ "$(grep -c '^dev=0$' "$F")" = 4 ] \
  && [ "$(grep -c 'reused=True' "$F")" = 8 ] && [ "$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')" = 8 ] \
  && [ "$(grep -c 'reused=False' "$F")" = 0 ] && G=1
[ "$G" = 1 ] && echo "boot gate ok (cand)" || { echo "ABORT: boot gate failed"; exit 3; }
BOOT
sha256sum ~/rt1219/cand-boot.sh
EOF
```

期望：一行 sha256（值记进汇报； brief_check 不钉它，因为它在节点上生成）。

**4.1b 启动（detached）与等待**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-1-boot-launch.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1219; mkdir -p $R/logs $R/rc
[ -e $R/rc/cand-boot.txt ] && { echo "ABORT: $R/rc/cand-boot.txt already exists"; exit 2; }
[ -f ~/rt1219/cand-boot.sh ] || { echo "ABORT: ~/rt1219/cand-boot.sh missing (4.1a first)"; exit 2; }
date -u +%FT%TZ
nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R cand-boot bash ~/rt1219/cand-boot.sh >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc cand-boot 40 '~/rt1219/rc/cand-boot.txt' | tee ~/rt1219/4-1-boot-wait.txt
```

**4.1c 启动门**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-1-boot-gate.txt
R=~/rt1219
cat $R/rc/cand-boot.txt 2>/dev/null || { echo "ABORT: no rc line for cand-boot"; exit 3; }
tail -8 $R/logs/cand-boot.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/cand-boot.txt && grep -q 'boot gate ok (cand)' $R/logs/cand-boot.log && echo "boot gate ok" || { echo "ABORT: cand-boot did not end with rc=0 + boot gate ok"; exit 3; }
EOF
```

期望：rc 行 `rc=0 start=… end=…`；日志里有 `boot gate ok (cand)`、`reused_true=8 written_zero=8 written_positive=0
reused_false=0`、`dev=0`×4、四个节点同 image id。退出 3：即停并恢复（第 5.2 节），报协调员。

### 4.2 套件（T+7 到 T+48，预计 41 分钟，超时线 63 分钟）

**4.2a 启动（detached）**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-2-suite-launch.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1219
[ -e $R/rc/cand-suite.txt ] && { echo "ABORT: $R/rc/cand-suite.txt already exists"; exit 2; }
date -u +%FT%TZ
nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R cand-suite ./bin/spark --cluster-config config/cluster.json bench --suite ~/rt1219/concurrent-prefill.json --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand --output ~/rt1219/suites/cand >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc cand-suite 380 '~/rt1219/rc/cand-suite.txt' | tee ~/rt1219/4-2-suite-wait.txt
```

**4.2b 套件门**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-2-suite-gate.txt
R=~/rt1219
cat $R/rc/cand-suite.txt 2>/dev/null || { echo "ABORT: no rc line for cand-suite"; exit 3; }
tail -8 $R/logs/cand-suite.log | cut -c1-300
grep -m3 'HALT:' $R/logs/cand-suite.log 2>/dev/null || echo "no HALT line"
grep -q '^rc=0 ' $R/rc/cand-suite.txt && echo "suite gate ok" || { echo "ABORT: the suite did not end with rc=0"; exit 3; }
ls ~/rt1219/suites/cand
EOF
```

期望：rc 行 `rc=0 …`；`no HALT line`；`suite gate ok`；`ls` 列出 `c1-ctx-32768.json`、`c2-ctx-32768.json`、
`c4-ctx-32768.json`、`c8-ctx-32768.json`、`c2-ctx-131072.json`、`c4-ctx-131072.json`、`suite.json`、`conditions.json`。
`HALT:` 行：**停在那一步等裁定**（escalation），服务保持不动，不重跑。`rc≠0` 无 `HALT:`：先 4.4，再 5.2。

### 4.3 analyze（T+48 到 T+49，预计 1 分钟，超时线 3 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-3-analyze.txt
cd ~/nvmodels/spark-ds41f
python3 ~/rt1219/analyze.py ~/rt1219/suites/cand </dev/null; echo "analyze rc=$?"
EOF
```

期望：`analyze rc=0`（口径读全）或 `rc=2` + `缺` 清单（**不停车**，把缺清单原样抄进汇报——它说明回执缺什么字段，
是给协调员的记录）。`python3` 崩 traceback：记下，报协调员，不现场改 analyze.py。

### 4.4 失败时先抓证据（只在 4.1/4.2 失败后、任何恢复之前执行一次）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-4-failure-logs.txt
mkdir -p ~/rt1219/failure
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f > ~/rt1219/failure/\$(hostname)-docker.log 2>&1; echo \"\$(hostname) log_lines=\$(wc -l < ~/rt1219/failure/\$(hostname)-docker.log)\"" </dev/null
done
grep -m5 -i 'error\|fatal\|KernelNotPrepared' ~/rt1219/failure/*.log 2>/dev/null | head -20 || echo "no error lines matched"
EOF
```

期望：四行 `log_lines=`。这一步自身失败只记录，不追加操作（恢复优先）。

## 5. 核对与恢复（T+49 到 T+52，预计 3 分钟；任何即停条件成立时也是这一节）

成功路径：4.1 的启动**就是**生产配置启动，第 5.1 节核对它即可，**不重启**（service 已在生产状态）。失败路径：先 5.2
（stop → `--replace` 重启）→ 重跑 5.1。**不删任何 `.packed`**：权重没换，启动必须看到 8 行 `reused=True`。

### 5.1 核对当前运行是生产身份

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1219/5-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$')\"" </dev/null
done | tee ~/rt1219/verify-nodes.txt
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
done < ~/rt1219/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1219/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rt1219/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rt1219/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rt1219/restore-engram.txt)" 0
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

期望：每行 `PASS`，`problems=0`，`restore verify ok`，`doctor --live` 通过（`configuration OK` 与本站固定建议）。任何
`FAIL` 行或退出 6：**先 5.2**（stop → cand-restore 重启）→ 重跑本节；第二次核对这个检查仍不过、或 5.2 自己失败：
`escalation`，不重试超过一次，不自己反复重启。

### 5.2 失败路径的恢复（只在 5.1 核对不过或服务没起来时）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/5-2-stop.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rt1219/restore-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rt1219/restore-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
EOF
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/5-2-boot-launch.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1219
[ -e $R/rc/cand-restore.txt ] && { echo "ABORT: $R/rc/cand-restore.txt already exists"; exit 2; }
date -u +%FT%TZ
nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R cand-restore bash ~/rt1219/cand-boot.sh >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc cand-restore 40 '~/rt1219/rc/cand-restore.txt' | tee ~/rt1219/5-2-boot-wait.txt
```

期望：`stop rc=0`、四节点 `containers=0 apps=0`、cand-restore 的 rc 行 `rc=0` 且日志 `boot gate ok (cand)`。然后回到 5.1。
5.2 的 stop 退出 3 或 cand-restore rc≠0：`escalation`，什么都不再启动（服务已停，hold 保持）。

## 6. 收尾（T+52 到 T+55，预计 3 分钟）

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：

```sh
ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null | tee ~/rt1219/6-watchdog.txt
```

2. hold 按 `HOLD_END`（本窗口派工为 `remove`：**先停心跳进程、等它退出，再删文件**，顺序不能反；`keep` 改写 rule 与
   note、保留 `holder` 与 `since`，心跳继续）：

```sh
ssh sparkeb1a "HOLD_END=$HOLD_END bash -s" <<'EOF' | tee ~/rt1219/6-hold.txt
case "$HOLD_END" in
  keep)
    python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-19-concurrent-prefill/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the concurrent-prefill measurement window; hold kept on the owner's instruction"
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
    pgrep -af "[h]old.py" ;;
  remove)
    pkill -f '[h]old.py'
    LEFT=1
    for i in $(seq 1 7); do
      sleep 10
      LEFT=$(pgrep -fc '[h]old.py' 2>/dev/null || echo 0)
      [ "$LEFT" = 0 ] && break
    done
    echo "hold.py processes after the wait: $LEFT"
    [ "$LEFT" = 0 ] || { pkill -9 -f '[h]old.py'; sleep 2; LEFT=$(pgrep -fc '[h]old.py' 2>/dev/null || echo 0); echo "after pkill -9: $LEFT"; }
    [ "$LEFT" = 0 ] || { echo "ABORT: hold.py still runs; ~/spark-hold.json left in place"; exit 3; }
    rm -f ~/spark-hold.json
    [ ! -e ~/spark-hold.json ] || { echo "ABORT: ~/spark-hold.json still exists"; exit 4; }
    echo "hold removed after the heartbeat stopped"
    cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST" ;;
  *) echo "ABORT: HOLD_END is neither keep nor remove: $HOLD_END"; exit 2 ;;
esac
EOF
```

（对 12-17 任务书 remove 分支的偏离：它 `pkill; sleep 2` 就删文件——心跳循环 60 秒一拍，2 秒后可能还活着。这里按
12-17 派工的裁定改为最多 70 秒的等待，再 `-9` 兜底，最后才删。）

3. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
mkdir -p ~/rt1219/head
scp -r -q sparkeb1a:rt1219/suites sparkeb1a:rt1219/logs sparkeb1a:rt1219/rc sparkeb1a:rt1219/boot-cand.txt sparkeb1a:rt1219/active-arm.txt sparkeb1a:rt1219/cand-boot.sh sparkeb1a:rt1219/nodes-head.txt sparkeb1a:rt1219/prod-sha.txt ~/rt1219/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls ~/rt1219/head
[ -d ~/rt1219/head/failure ] || scp -r -q sparkeb1a:rt1219/failure ~/rt1219/head/ </dev/null 2>/dev/null || true
```

没全拷到：抄那一行，汇报里写明缺了什么，不重试超过一次，不往下追。

## 7. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败、一次 `scp` 失败）可以重跑同一步一次；连续两次失败即停。
- 生产在 2.3 之前已经停了：不排空、不停产（2.3 的 `RUNNING != true` 分支自己处理），报告后继续。
- 套件被热保护中止：记未测、不重跑、不加参数，按第 0 节停在那一步等裁定。
- 时间不够：只按第 0 节硬线规则（测量步骤 left<40 不发；恢复不受限），跳过的步骤在汇报里单列。
- 不允许：改任何仓库文件；`--change-shape`；`cluster sync`；rsync；在节点上 `git commit`；删 `.packed`；直接
  `docker build`；重跑失败的启动或套件超过一次；给套件加 4.2a 之外的任何参数；省掉第 5.1 节核对；先删 hold 文件再停
  `hold.py`；探测 `POST /collective_rpc`。

## 8. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`（权重不换），容器由用户 `colin` 起，`doctor` 在用户目录运行。任何一步若看起来绕不开
sudo：停下问协调员，不自己加。`grep -n 'sudo'` 在本任务书正文里命中的行都是说明（本节与硬规则），**命令行 0 条**；
离线检查器 `brief_check.py` 逐块断言这个数。

## 9. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、只读预检、记生产提交、套件 sha256） | T+0 到 T+3 | 3 min | 8 min | 12-17 实测约 4 分钟，本窗口少了取分支打 bundle |
| 2 hold 与停产 | T+3 到 T+4 | 1 min | 3 min | 12-17 实测：hold 3 秒，在途门排空后停产约 10 秒 |
| 3 中继两个文件 | T+4 到 T+5 | 1 min | 3 min | 两个小文件的 scp，秒级 |
| 4.1 生产配置启动 cand | T+5 到 T+7 | 2 min | 8 min | 12-13 实测启动约 80 秒（Engram 复用）+ 门读数 |
| 4.2 套件六步 | T+7 到 T+48 | 41 min | 63 min | 计量 1800 秒（6×180 + 2×540）+ 服务器计量开销与冷却 |
| 4.3 analyze | T+48 到 T+49 | 1 min | 3 min | 纯读六份 JSON |
| 5 核对（或 5.2 恢复+核对） | T+49 到 T+52 | 3 min | 8 min | 12-13 实测核对 16 秒；5.2 含一次 stop + 启动 80 秒，留余量 |
| 6 收尾 | T+52 到 T+55 | 3 min | 5 min | hold remove（心跳等待至多 70 秒）与取回证据 |

全程预计 **55 分钟**，套件计量部分 **1800 秒（30 分钟）**；硬线默认 **T+81（WINDOW_HARD_MIN＝40.5×2 取整）**：到线仍未
开始第 5 节就跳到第 5 节；测量步骤开始前 `left < 40` 不发新测量步骤（恢复不受限）。

## 10. 只有窗口能答的清单

- warmup-0 的并发冷预填实测：六个 N×context 点的 aggregate `output_tps.mean` 与 ci95、volley 分离出的 per-stream 与
  aggregate 并发预填 tok/s、稳态（volley 除外）ttft/tpot/per-user——以及它们与本站 c1 预填率（32K=9,322 t/s、
  131K=9,789 t/s）和 warmup-60 的 c8-context-131k（183.68 tok/s aggregate、per-user p50 23.71）的关系。
- warm 缓存跨步复用是否如 `analyze.py` 口径 4 预期：c2/c4/c8-ctx-32768 与 c4-ctx-131072 的 volley 行是否真的近似命中
  （`first - sent` 小），有无文档被逐出（16 文档 × 131K ≈ 2.1M token > KV 余量的可能）。
- 套件在四节点上的热与内存表现（`conditions.json`：冷却秒数、热降频、有无 `HALT:`）。
- hyperflare packed-prefill 的 8.3× 每层 FFN 主张在本站 stacked-vLLM 路径上是否方向成立（本窗口只测基线行为，不测
  packed 实现；结论供下一轮对照）。

## 11. 回执落盘与带回证据

- 本机 `~/rt1219/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-nodes-head`、`1-prod-sha`、`1-kit-sha`、
  `2-watchdog`（若做了）、`2-hold`、`2-stop`、`3-relay-local`、`3-relay`、`4-1-boot-write`、`4-1-boot-launch`、
  `4-1-boot-wait`、`4-1-boot-gate`、`4-2-suite-launch`、`4-2-suite-wait`、`4-2-suite-gate`、`4-3-analyze`、
  `4-4-failure-logs`（仅失败时）、`5-verify`、`5-2-stop`、`5-2-boot-launch`、`5-2-boot-wait`（仅失败时）、`6-watchdog`、
  `6-hold`；`head/`（取回的回执）。
- 头节点 `~/rt1219/`：`cand-boot.sh`、`boot-cand.txt`、`active-arm.txt`、`nodes-head.txt`、`prod-sha.txt`、`logs/`、
  `rc/`（`cand-boot.txt`、`cand-suite.txt`，失败另有 `cand-restore.txt`）、`suites/cand/`（六步 + `suite.json` +
  `conditions.json`）、`restore-engram.txt`、`restore-stopped.txt`、`verify-nodes.txt`、`failure/`（仅失败时）、
  `hb.log`（新建心跳时）。
- 汇报里照抄：四节点别名核对；预检表每项的实际值；1.3b 的 `prod_sha=`；停产前后四节点 `containers=` 与在途读数；
  3.2 的两行 sha256；4.1 的 `reused_true=…` 行与 `boot gate ok`；4.2 的 rc 行、HALT 有无与 `ls` 清单；4.3 的整段输出
  （含 `缺` 清单）；5.1 的全部 `PASS/FAIL` 行与 `restore verify ok`；hold 的最终文本；每一步的起止时间与 rc；偏离、
  跳过和没做的步骤。
