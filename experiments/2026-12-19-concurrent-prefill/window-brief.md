# 窗口任务书：并发冷预填测量（cold_driver；spark-eb1a；只测不升）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-19-concurrent-prefill/`。模型行：
`--agent omp --model local1api/glm-5.3-flash --effort high`。结构照 2026-12-17-prefill-p1a-p2-prep 骨架（hold、只读预检、
scp 套件都在停产之前）。**第二轮改写**：第一轮的 `bench --suite` 套件测不到并发冷预填——Sonar 的 closed+context run 在
volley 阶段（`sonar/load.py:131-141`）逐个串行预填文档，send 阶段复用每文档一个 salt（`sonar/load.py:66`），前缀缓存命中
跳过预填；Sonar 的 cold `prefill` 子命令（`sonar/__main__.py:412-419`）没有并发参数。本窗口跑本目录的独立驱动
`cold_driver.py`（协调员已裁 (a)：写独立驱动）：N 路线程一个 Barrier 同时发、每请求新 `cache_salt`（sonar
`load.py:66` 的默认路径，`payload(salt=None)` → 函数内 `uuid.uuid4().hex`，**绝不传** `documents()` 存的 salt）、
`max_tokens 1`、点间 `POST /reset_prefix_cache`（`sonar/engine.py:87` 同款端点）。收 per-stream TTFT 与
`usage.prompt_tokens`，aggregate = Σprompt_tokens / max(TTFT)。`analyze2.py` 只报量到的（per-stream TTFT、aggregate、
相对本档 c1 的膨胀比），不推演打包预填收益。

**跑什么**：矩阵 N∈{1,2,4,8}×32K + N∈{1,2,4}×131K，每点 3 次重复（驱动默认；`--points` 可缩，缩短是偏离要记录）。
N=1 两档是校准锚：32K≈3.5 s、131K≈13.4 s（本站实录），锚 ±35% 带外先查口径再继续（驱动自己打 in_band 标志）。
驱动本身的行为已在本机 mock SSE 服务器上全链路验证（`cold-driver-mock-run.txt`：序列化服务器上 aggregate 对 N 不变、
max_ttft 按 N 堆叠、skew≤6.2 ms、污染场景正确标 in_band=False、丢槽如实报 failed_slots）。第一轮的
`suites/concurrent-prefill.json` **不在本窗口执行**（它在，作废原因见上；不删文件——它是被否掉的备件记录）。

**窗口形态**：一次测量启动（dev 臂，拓扑身份与第一轮任务书同款：cand=`experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json`——
`extends config/cluster.json` shape `tp4-switched-eb1a`，唯一改动 `set.environment.VLLM_SERVER_DEV_MODE=1`；
`/reset_prefix_cache` 是 dev 路由，生产臂没有，12-19 实跑首个 reset 即 404，裁定 C 终止；`copy31-image-1`
`sha256:b159c80f…bcd1`、1214 权重、阈值 16,288）、驱动跑矩阵、核对、收尾。
**不构建、不改补丁、不碰权重；节点检出按协调员 12-20 预裁定：3.4 前进到 WINDOW_SHA、5.3 回到 PROD_SHA（P..WINDOW_SHA 生产定义文件 blob 全同，前进只多出 experiments/ 下的臂与脚本）**。4.1 的启动是测量臂（dev）：窗口结束前必须经 5.2 回生产
（5.2 起的是 `config/cluster.json`，dev=0），再 5.1 核对。**一次测量启动，不做第二次测量启动**：每点 3 重复自带
离散度；第二次启动不增加可判量，省下的时间给硬线余量。若协调员要第二次启动，另派一轮同命令换 `--label`。

**判法**（写死，窗口不现定）：
1. 启动门（4.1c）：四节点 `running true`、`image spark-ds41f:copy31-image-1`、同 image id（上串）、
   `profile experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json`、模型路径 `/hub/DeepSeek-V4.1-Flash-1214`、`dev=1`；Engram 八行 `reused=True` 且
   `written_bytes=0`，零行 `reused=False`。任何一条不过：即停并恢复（5.2），报协调员。
2. 驱动门（4.2c）：`driver rc=0` 且 `driver-summary.json` 落盘；`reset_ok` 全 `True`；校准两点 `in_band=True`。
   `in_band=False`：**停在那一步等裁定**（escalation），服务不动，不重跑（12 月 19 日 mock 实证：污染会让 c1 翻倍、
   标志会咬）。`reset_ok=False`：同一处理（读数暖污染，不可冷判）。个别槽 failed：**不停车**，`analyze2.py` 照实打
   （failed_slots 与 None 进表），汇报里单列。
3. 读数（4.3 `analyze2.py`）：per-stream TTFT、aggregate、每点相对本档 c1 的膨胀比；`rc=2` 的缺清单原样汇报。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/concurrent-prefill-measure` 已推 fork，`WINDOW_SHA` 是它的
完整 40 位；执行前由协调员确认 hold 在（沿用分支，见 2.2）；业主给定 `WINDOW_HARD_MIN`（本任务书默认 45＝驱动墙钟 19×2 取整，另留排空、两次 boot 与四节点核对余量）与 `HOLD_END=remove`（派工已定）。**本窗口没有 sudo**（第 8 节）。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`、
`spark2fe7`、`spark141e`。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`。头节点登录 shell 是 zsh：多行远端命令用
`ssh sparkeb1a 'bash -s' <<'EOF'`，外层 ssh **不加 `-n`**；远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。**heredoc
三坑**：`-n` 吃掉正文；`</dev/null` 放在结尾定界符 `EOF` 之后等于先关 stdin（正文送不过去）——只放在正文里读 stdin 的
命令后；嵌套 heredoc（`python3 - <<'PY'` 在外层 `<<'EOF'` 里）定界符必须不同名，Python 正文行首不得出现外层定界符。
`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条 `python3 …`、每条远端 `ssh -n` 都以 `</dev/null`
结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否结束只看它的 `rc=` 行**（4.1/4.2 都用 `run-step.sh` 包
`nohup setsid` 起，等 rc 文件，本机 `wait_rc`，不看 `pgrep`）。

**留痕**分两处，同名不同机：本机 `~/rt1219/`：每个 `ssh … | tee ~/rt1219/N-名字.txt` 的输出。头节点 `~/rt1219/`：
`cold_driver.py`、`analyze2.py`、`dryrun.txt`、`boot-cand.txt`、`logs/`、`rc/`、`cold/`（驱动逐点 JSON）、
`prod-sha.txt`、`nodes-head.txt`、`hb.log`，都在检出之外。每一步记起止时间。T+0 是开始第 1 步的时刻；`T0` 是第 1 步记
下的 epoch 秒，之后 `echo "T+$(( ($(date +%s) - T0) / 60 ))m"`。

## 0. 硬规则

- 不改仓库里的任何文件、节点上不 `git commit`、不向 `origin` 或 `fork` push、不 `cluster sync`、不 `--change-shape`、
  不用 rsync 推任何树、不删任何 `.packed`、不直接 `docker build`（本窗口不构建）。
- 节点检出操作**只允许** 3.4 的前进（3.3 bundle → fetch → detach 到 WINDOW_SHA）与 5.3 的回退（detach 回 PROD_SHA）；
  这两步之外不动节点检出，节点上不做任何提交。
- **绝不探测 `POST /collective_rpc`**；存活检查只用 `/health` 和 `/v1/models`。驱动只打 `/reset_prefix_cache`、
  `/v1/models`、`/v1/chat/completions` 三个端点（`sonar/engine.py:87` 与 `sonar/client.py:47` 的同款路径）。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。驱动的请求在 hold 建立并核对启动门之后才发。
- **即停并恢复**（任一条成立：跳到 5.2，然后汇报；恢复段顺序照第 5 节：5.2.1 → 5.2.0 → launch → 5.3 → 5.1）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 启动门（4.1c）任何一条不过，或启动日志出现 `KernelNotPreparedError`；
  3. 驱动 `rc` 不是 0 且不是校准/重置的已知非零情形（4.2c 的两种 escalation 情形之外）；
  4. 任何一步超过第 9 节表里的超时线；
  5. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 5 节，就跳到第 5 节；任何**测量**步骤（4.1/4.2）开始前
     `left = WINDOW_HARD_MIN - 已用分钟 < 25` 不再发它，跳到第 5 节（**恢复不受此限**）。跳过的步骤在汇报里单列。
- **停在那一步等裁定**（不发新请求，不恢复；escalation 报协调员）：校准 `in_band=False`；`reset_ok=False`；预检不符。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/concurrent-prefill-measure 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-45}"
HOLD_END="${HOLD_END:-remove}"
mkdir -p ~/rt1219
# D1 陈旧回执隔离（必须在第一次 tee 与第一次中继传输之前）：上轮窗口留在 ~/rt1219/ 的一切（head.prev 自身除外）移进
# head.prev/LOCAL-stale-<UTC>-* 保存——上轮一个陈旧的 rc/cand-restore.txt 曾挡掉合规的恢复启动。
mkdir -p ~/rt1219/head.prev
for p in ~/rt1219/*; do
  b=$(basename "$p")
  [ "$b" = head.prev ] && continue
  mv "$p" "$HOME/rt1219/head.prev/LOCAL-stale-$(date -u +%Y%m%dT%H%M%SZ)-$b" || { echo "ABORT: stale isolation failed on $p"; exit 3; }
done
echo "stale isolation: pre-window artifacts moved to head.prev/LOCAL-stale-* before the first tee"
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; echo "stale_isolation=done before first tee"; } | tee ~/rt1219/0-dispatch.txt
wait_rc() { for i in $(seq 1 "$2"); do out=$(ssh -n sparkeb1a "cat $3 2>/dev/null" </dev/null 2>/dev/null) || out=""; [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }; sleep 10; done; echo "TIMEOUT: no rc line in $3 after $2 polls"; return 1; }
```

`HOLD_END` 本窗口按派工为 `remove`；若协调员改口 `keep`，按 6.2 的 keep 分支执行。

执行纪律（heredoc 抽取；上轮 `sed` 范围错过四次：丢过 `E=` 行、`cd` 行、`F=` 赋值，或带上围栏散文）：抽任何 sh 块的
heredoc body 之前，先 `grep -n "<<'\|^\(EOF\|BOOT\|PY\)$"` 建边界映射，按映射定 body 范围；抽完立即核 `head -1` 与
`tail -1` 对映射、`wc -l` 对跨度、`bash -n` 过语法。只重跑块的一部分时，把 `E=`/`F=`/`R=` 等变量定义行显式带上
（`grep '^E='`），不要信锚行。`brief_check.py` 用行扫描器钉**每个 sh 块** heredoc 配平：`<<'EOF'`/`<<'BOOT'`/`<<'PY'`
开头行入栈，恰等的 lone `EOF`/`BOOT`/`PY` 行出栈，块末栈必须空、开关行数相等（嵌套 `PY` 是合法形态）。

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

期望：四行 `OK`。任何 `MISMATCH`：停，问协调员。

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
ssh -n spark-eb1a 'test -f ~/nvmodels/spark-ds41f/experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh && echo "run-step present" || echo "run-step ABSENT"' </dev/null
df -h ~ | tail -1
EOF
```

期望：四节点 `run-step ABSENT`——节点检出停在 PROD_SHA（早于 12-17 目录的提交），这是**预期**；3.1 把
run-step.sh 中继到头节点 `~/rt1219/`，4.1b/4.2a/5.2 的 `nohup setsid` 一律用 `bash ~/rt1219/run-step.sh`
（任务书禁止出现 `bash experiments/…/run-step.sh`：相对路径从 `$HOME` 启动会静默死亡，无日志无 rc，
12-19 因此丢过两次启动；钉：该相对路径出现次数 = 0）。

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 在（沿用分支，由协调员确认）；不在：问协调员后再按 2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`（1.3b 判相同且干净——这是前进的起点，也是 5.3 的恢复目标） |
| 四节点容器 | `spark-ds41f spark-ds41f:copy31-image-1`，`running true` |
| 镜像 tag 与 ID | `spark-ds41f:copy31-image-1`，`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`（不符：停，问协调员） |
| profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 与 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点 `1214 weights present` |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `running` 与 `waiting` 都是 0。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | `active` 则 2.1 停止；否则跳过 |
| 探针进程 | 无 `sonar`/`bin/spark`/`scripts/lab.py`；`hold.py` 只允许旧窗口那一个 |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交 = 前进起点（3.3 bundle 基线；5.3 恢复目标）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/1-nodes-head.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt1219/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1219/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1219/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 "$SHA" </dev/null || git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor "$SHA" 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 </dev/null || { echo "ABORT: production HEAD $SHA and 79bcacbfc are not on one history"; exit 5; }
echo "$SHA" > ~/rt1219/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

```sh
PROD_SHA=$(ssh -n sparkeb1a 'cat ~/rt1219/prod-sha.txt' </dev/null); echo "PROD_SHA=$PROD_SHA" | tee ~/rt1219/1-prod-sha.txt
[ "${#PROD_SHA}" = 40 ] || { echo "ABORT: PROD_SHA is not 40 characters"; }
```

PROD_SHA 同时是 3.3 bundle 的基线（`$PROD_SHA..$WINDOW_SHA` 薄包，四节点正停在它）与 5.3 恢复检出的目标；
协调员 12-20 已核两提交间生产定义文件 blob 全同。

### 1.4 本机：驱动、分析器与 run-step 的 sha256（scp 之前核对工作树）

```sh
E=experiments/2026-12-19-concurrent-prefill
D=$(shasum -a 256 $E/cold_driver.py | cut -c1-64)
A=$(shasum -a 256 $E/analyze2.py | cut -c1-64)
echo "H_DRIVER=$D"; echo "H_ANALYZE2=$A" | tee ~/rt1219/1-kit-sha.txt
[ "$D" = b1fe03c98d43a214f23e1d4e22ccd108cfc38d5de2d3ea383a5dbaaceea518e5 ] || { echo "ABORT: cold_driver.py in the working tree is not the one this brief checked (sha256 $D)"; }
[ "$A" = 189f5f9ec67302f385d3c205417f37ded4ad4de5842ee1c9e003f3f5b2027f39 ] || { echo "ABORT: analyze2.py in the working tree is not the one this brief checked (sha256 $A)"; }
RS=$(shasum -a 256 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh | cut -c1-64)
echo "H_RUNSTEP=$RS" | tee -a ~/rt1219/1-kit-sha.txt
[ "$RS" = 8f300f45c10063e630fa041189e328821bccced3a36a8cee13bdb4c27f7e0329 ] || { echo "ABORT: run-step.sh in the working tree is not the relayed copy this brief checked (sha256 $RS)"; }
```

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
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the concurrent cold-prefill measurement window (cold_driver.py matrix, one boot from config/cluster.json as cand, copy31-image-1, 1214 weights); the holder restores production before closing."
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the concurrent cold-prefill measurement window (cold_driver.py matrix, one boot from config/cluster.json as cand, copy31-image-1, 1214 weights); the holder restores production before closing.",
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

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到或缺行按 `unknown`，最多 120 秒
（12 次），仍不是 0 就非零退出、**不停产**、立即回报。只有排空到 0 才 `cluster stop`。可重入。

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

期望：`in_flight=0` 后 `stop rc=0`、四节点 `containers=0 apps=0`。在途门非零退出：不停产，escalation。

## 3. 中继驱动、分析器与 dry-run 证据到头节点（T+4 到 T+5，预计 1 分钟）

本机对外只有 3.1 的三条 `scp`（四个文件 + bundle；头节点不需要 Sonar 检出——驱动自带 `--sonar-path`，指向
节点检出里现成的 `.work/sonar/<revision>/`，只 import，不执行、不 checkout）。

### 3.1 本机到头节点（套件 + run-step 中继 + bundle）

本机对外只有 3.1 的三条 `scp`（四个文件 + bundle 到头节点 `~/rt1219/`/`/tmp/`）。节点检出在 PROD_SHA，不含
12-17 目录的 `run-step.sh`——1.3 已核 `run-step ABSENT`（预期）——所以启动包裹一律用中继副本
`~/rt1219/run-step.sh`（sha256 `8f300f45…` 与检出里 12-17 的脚本逐字节相同，1.4 核过）。

```sh
relay_kit() {
  E=experiments/2026-12-19-concurrent-prefill
  D=$(shasum -a 256 $E/cold_driver.py | cut -c1-64)
  A=$(shasum -a 256 $E/analyze2.py | cut -c1-64)
  RS=$(shasum -a 256 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh | cut -c1-64)
  [ "$D" = b1fe03c98d43a214f23e1d4e22ccd108cfc38d5de2d3ea383a5dbaaceea518e5 ] || { echo "cold_driver.py is not the file this brief checked (sha256 $D)"; return 1; }
  [ "$A" = 189f5f9ec67302f385d3c205417f37ded4ad4de5842ee1c9e003f3f5b2027f39 ] || { echo "analyze2.py is not the file this brief checked (sha256 $A)"; return 1; }
  [ "$RS" = 8f300f45c10063e630fa041189e328821bccced3a36a8cee13bdb4c27f7e0329 ] || { echo "run-step.sh is not the relayed copy this brief checked (sha256 $RS)"; return 1; }
  echo "H_DRIVER=$D"; echo "H_ANALYZE2=$A"; echo "H_RUNSTEP=$RS" | tee ~/rt1219/3-relay-local.txt
  scp $E/cold_driver.py $E/analyze2.py $E/cold-driver-mock-run.txt sparkeb1a:rt1219/ </dev/null || { echo "scp of the kit failed"; return 1; }
  scp experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh sparkeb1a:rt1219/run-step.sh </dev/null || { echo "scp of run-step.sh failed"; return 1; }
  ssh -n sparkeb1a 'test -f ~/rt1219/run-step.sh && echo "run-step relayed" || echo "run-step MISSING on head"' </dev/null
}
relay_kit
```

期望：scp 无输出，`3-relay-local.txt` 三行，`run-step relayed`。返回 1：停，问协调员（生产已停，hold 保持）。

### 3.2 头节点核对与本机 dry-run 对照

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/3-relay.txt
sha256sum ~/rt1219/cold_driver.py ~/rt1219/analyze2.py ~/rt1219/run-step.sh
ls ~/nvmodels/spark-ds41f/.work/sonar/
EOF
```

期望：`cold_driver.py` 的 sha256 是 `b1fe03c9…818e5`、`analyze2.py` 是 `189f5f9e…7f39`；`.work/sonar/` 下有
`d430736ed3af6821bf131b711add441b155a8d68`（`config/sonar.json` 钉的 revision；若没有：停，问协调员——不自行 checkout）。
`run-step.sh` 的 sha256 是 `8f300f45…0329`（中继副本与检出一致）。接着本机 dry-run 存证：

```sh
E=experiments/2026-12-19-concurrent-prefill
/opt/homebrew/bin/python3.12 $E/cold_driver.py http://127.0.0.1:8000 --sonar-path /tmp/sonar-d430 \
  --output /tmp/cold-dryrun --label cand --dry-run | tee ~/rt1219/3-dryrun.txt
```

期望：`rc=0`，`no request was sent`；每点打印 fresh salt（每点内各不相同）与 body 摘要；`/tmp/spark-deny/log` 里没有
新行（驱动没碰网络出口——本机 dry-run 也不许有）。把 `/tmp/cold-dryrun/cold-driver-dryrun.json` 的 sha256 抄进汇报。

## 3.3 节点检出前进到 WINDOW_SHA（T+5 到 T+8，预计 2 分钟，超时线 5 分钟）

**结构**：bundle 在本机 3.3.1 打（薄包 `$PROD_SHA..refs/conc-prefill/head`，四节点正停在基线上）、scp 上四节点、每节点
fetch 后 `git checkout --detach WINDOW_SHA`、再核四节点 HEAD 与臂文件。**A2 钉**：本步完成（四节点 HEAD =
WINDOW_SHA 全 40 位 + 臂文件在）之前，4.1a 不得读臂文件——4.1a 的臂读取行号必须在 3.4 的核对行之后。
**第八段演练结论（2026-12-20，真头节点回执在 `receipts/rehearsal/`）**：(a) 3.3.1 不 fetch 任何远端——头节点只有
`origin`（上游作者仓，不许动），WINDOW_SHA 的对象本检出已有，`git update-ref refs/conc-prefill/head` 后按 refname
打薄包；(b) 双端裸 SHA 的 `git bundle create A..B` 在 git 2.43/2.56 都报 `Refusing to create empty bundle`（无
ref 名可记），range 正端必须带 ref 名；(c) 节点侧 `git fetch <bundle> <SHA>` 对该形态 rc=0、`rev-parse FETCH_HEAD`
= WINDOW_SHA（R4 回执），list-heads 头行是「SHA 空格 ref」单词行，解析按 `$2 == "refs/conc-prefill/head"` 取 `$1`。

### 3.3.1 本机：取窗口提交、打 bundle（停产之后、前进之前）

```sh
window_bundle() {
  [ "${#WINDOW_SHA}" = 40 ] || { echo "WINDOW_SHA is not 40 characters; not bundling"; return 1; }
  [ "${#PROD_SHA}" = 40 ] || { echo "PROD_SHA is not 40 characters; not bundling"; return 1; }
  git cat-file -e "$WINDOW_SHA^{commit}" </dev/null || { echo "WINDOW_SHA not in this checkout; not bundling"; return 1; }
  git update-ref refs/conc-prefill/head "$WINDOW_SHA" </dev/null || { echo "update-ref failed"; return 1; }
  git bundle create /tmp/conc-prefill.bundle "$PROD_SHA..refs/conc-prefill/head" </dev/null || { echo "bundle create failed"; git update-ref -d refs/conc-prefill/head; return 1; }
  BLH=$(git bundle list-heads /tmp/conc-prefill.bundle </dev/null | awk '$2 == "refs/conc-prefill/head" {print $1}')
  [ "$BLH" = "$WINDOW_SHA" ] || { echo "bundle head is $BLH, not WINDOW_SHA"; git update-ref -d refs/conc-prefill/head; return 1; }
  scp -q /tmp/conc-prefill.bundle sparkeb1a:/tmp/conc-prefill.bundle </dev/null || { echo "scp of bundle to head failed"; git update-ref -d refs/conc-prefill/head; return 1; }
  ls -lh /tmp/conc-prefill.bundle
  git update-ref -d refs/conc-prefill/head
  echo "bundle ok: $PROD_SHA..refs/conc-prefill/head (= $WINDOW_SHA)"
}
window_bundle | tee ~/rt1219/3-3-bundle-local.txt
```

期望：`bundle ok`、bundle 头（`$2 == "refs/conc-prefill/head"` 行的 `$1`）= WINDOW_SHA、`ls -lh` 一行。失败：停，
问协调员（生产已停，hold 保持）。本步不 fetch 任何远端（D5：头节点只有 `origin`）；临时 ref 在函数内自删，异常路径
也删。

### 3.3.2 bundle 上四节点并逐节点前进检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA bash -s" <<'RELAY' | tee ~/rt1219/3-3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/conc-prefill.bundle $n:/tmp/conc-prefill.bundle </dev/null; done
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/conc-prefill.bundle >/dev/null; git fetch -q /tmp/conc-prefill.bundle $WINDOW_SHA; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"; git cat-file -e HEAD:experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json && echo \"\$(hostname) arm-file present\"" </dev/null
done
RELAY
```

期望：四行 `<host>` 40 位 SHA、`dirty=0` + 四行 `<host> arm-file present`（C3 的节点侧 `cat-file`）。中继定界符
`<<'RELAY'` 必须带引号（D3：外层定界符不带引号时，中继正文里的 `\$X` 会在拼装侧先展开一轮）；节点侧 fetch 用 SHA
形态（第八段 R4 回执：该 bundle 形态下 rc=0）。

### 3.4 四节点核对（A2/A4 钉：过了这里才许 4.1a；C2）

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA bash -s" <<'EOF' | tee ~/rt1219/3-4-checkouts.txt
fail=0
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  line=$(ssh -n $n "echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"; test -f ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json && echo \"\$(hostname) arm present\" || echo \"\$(hostname) arm ABSENT\"" </dev/null)
  echo "$line"
done | tee ~/rt1219/checkouts.txt
HITS=$(grep -c "$WINDOW_SHA" ~/rt1219/checkouts.txt)
ARM=$(grep -c 'arm present' ~/rt1219/checkouts.txt)
DIRT=$(grep -c 'dirty=0' ~/rt1219/checkouts.txt)
echo "heads_at_window=$HITS arm_present=$ARM dirty0=$DIRT"
[ "$HITS" = 4 ] && [ "$ARM" = 4 ] && [ "$DIRT" = 4 ] || { echo "ABORT: a node did not reach WINDOW_SHA (or dirty / arm missing); C2 停下问"; exit 3; }
echo "all four nodes at WINDOW_SHA with the arm file"
EOF
```

期望：`heads_at_window=4 arm_present=4 dirty0=4`、`all four nodes at WINDOW_SHA with the arm file`。
退出 3：**停下问协调员**（C2），不自行修复、不进 4.1。

## 4. 测量启动与驱动矩阵（T+8 到 T+25，预计 17 分钟，超时线 25 分钟）

### 4.1 dev 臂启动 cand（T+8 到 T+10，预计 2 分钟，超时线 8 分钟）

**4.1a 写启动脚本**（写进头节点 `~/rt1219/cand-boot.sh`；恢复不用它——5.2.0 另产生产脚本。dev 臂已随本提交入库：`experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json`，**3.3/3.4 已把检出前进到 WINDOW_SHA 并核过四节点臂文件在**，所以 4.1a 在这里读它必然成立；前提步的行号见 3.3/3.4）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-1-boot-write.txt
mkdir -p ~/nvmodels/spark-ds41f/config
sha256sum ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json
cat > ~/rt1219/cand-boot.sh <<'BOOT'
#!/bin/bash
# cand boot: the dev arm (experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json) with --replace, then per-node facts and the boot gate.
# Exit: 97 outside the checkout, the start's own rc when it is not 0, 3 when the gate fails.
cd ~/nvmodels/spark-ds41f || exit 97
F=~/rt1219/boot-cand.txt
date -u +%FT%TZ
./bin/spark --cluster-config experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json cluster start --replace --apply </dev/null; src=$?
echo "start rc=$src"
date -u +%FT%TZ
[ "$src" = 0 ] || exit "$src"
echo "experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json" > ~/rt1219/active-arm.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'running {{.State.Running}} image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | sed 's/^/dev=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'" </dev/null
done > "$F"
cat "$F"
echo "reused_true=$(grep -c 'reused=True' "$F") written_zero=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ') written_positive=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 ') reused_false=$(grep -c 'reused=False' "$F")"
G=0
[ "$(grep -c 'running true' "$F")" = 4 ] && [ "$(grep -c 'image spark-ds41f:copy31-image-1' "$F")" = 4 ] \
  && [ "$(grep -c 'id sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1' "$F")" = 4 ] \
  && [ "$(grep -c 'profile experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json' "$F")" = 4 ] \
  && [ "$(grep -c '/hub/DeepSeek-V4.1-Flash-1214' "$F")" = 4 ] && [ "$(grep -c '^dev=1$' "$F")" = 4 ] \
  && [ "$(grep -c 'reused=True' "$F")" = 8 ] && [ "$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')" = 8 ] \
  && [ "$(grep -c 'reused=False' "$F")" = 0 ] && G=1
[ "$G" = 1 ] && echo "boot gate ok (cand)" || { echo "ABORT: boot gate failed"; exit 3; }
BOOT
sha256sum ~/rt1219/cand-boot.sh
EOF
```

**4.1b 启动（detached）与等待**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-1-boot-launch.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1219; mkdir -p $R/logs $R/rc
[ -e $R/rc/cand-boot.txt ] && { echo "ABORT: $R/rc/cand-boot.txt already exists"; exit 2; }
[ -f ~/rt1219/cand-boot.sh ] || { echo "ABORT: ~/rt1219/cand-boot.sh missing (4.1a first)"; exit 2; }
date -u +%FT%TZ
nohup setsid bash ~/rt1219/run-step.sh $R cand-boot bash ~/rt1219/cand-boot.sh >/dev/null 2>&1 </dev/null &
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

退出 3：即停并恢复（5.2），报协调员。

**4.1d reset 路由探测**（本窗口用 dev 臂的全部理由：生产臂没有该路由，12-19 实跑即 404；探测必须 200 才进 4.2）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-1-devprobe.txt
date -u +%FT%TZ
CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:8000/reset_prefix_cache </dev/null); echo "reset_probe=$CODE"
[ "$CODE" = "200" ] || { echo "ABORT: /reset_prefix_cache returned $CODE (期望 200)；停下问协调员，不自行 best-effort，不自行跳过"; exit 3; }
echo "reset probe ok"
EOF
```

期望：`reset_probe=200`、`reset probe ok`。退出 3：停下问（escalation），服务不动，不重跑。

### 4.2 驱动矩阵（T+10 到 T+24，预计 14 分钟，超时线 25 分钟）

**4.2a 启动（detached）**（`SONARPATH` 是 3.2 核对过的节点内 Sonar 检出；驱动只 import 它。4.2a 的启动包着 4.2 全部
写日志动作——4.1 的 `nohup setsid` 已经把 run-step 挂上，这一步只是复用）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-2-driver-launch.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1219
[ -e $R/rc/cand-driver.txt ] && { echo "ABORT: $R/rc/cand-driver.txt already exists"; exit 2; }
SONARPATH=$(ls -d ~/nvmodels/spark-ds41f/.work/sonar/d430736ed3af6821bf131b711add441b155a8d68 2>/dev/null | head -1)
[ -d "$SONARPATH" ] || { echo "ABORT: no Sonar checkout at the pinned revision"; exit 2; }
echo "SONARPATH=$SONARPATH"
date -u +%FT%TZ
nohup setsid bash ~/rt1219/run-step.sh $R cand-driver \
  /opt/homebrew/bin/python3.12 ~/rt1219/cold_driver.py http://127.0.0.1:8000 --sonar-path "$SONARPATH" \
  --output ~/rt1219/cold --label cand --repeats 3 >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc cand-driver 150 '~/rt1219/rc/cand-driver.txt' | tee ~/rt1219/4-2-driver-wait.txt
```

**4.2b 驱动门**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-2-driver-gate.txt
R=~/rt1219
cat $R/rc/cand-driver.txt 2>/dev/null || { echo "ABORT: no rc line for cand-driver"; exit 3; }
tail -12 $R/logs/cand-driver.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/cand-driver.txt && echo "driver gate ok" || { echo "ABORT: the driver did not end with rc=0"; exit 3; }
ls ~/rt1219/cold
EOF
```

期望：rc 行 `rc=0`；`driver gate ok`；`ls ~/rt1219/cold` 列出 21 个 `cold-n*-ctx*-r*.json` + `driver-summary.json`。
日志里校准两点 `in_band=False` 或任何点 `reset_ok=False`：**停在那一步等裁定**（escalation），服务不动，不重跑。
个别 `failed=[...]`：不停车，4.3 照跑，汇报单列。

**SONARPATH 与 python 的说明**：驱动 import 的只有 `sonar.client`、`sonar.load`、`sonar.prompts`（纯客户端，无网络
外发）。头节点 python3 需 ≥3.10（sonar 目标）；`/opt/homebrew/bin/python3.12` 是 Mac 路径，头节点上用
`python3`（预检 1.3 记下版本；低于 3.10：停，问协调员）。4.2a 里的解释器行照头节点实际改写成 `python3` 或
`python3.11`——这一处**允许且只允许**这一处编辑，改完重发前重跑 4.2a 的 `[ -f … ]` 行。

### 4.3 analyze（T+24 到 T+25，预计 1 分钟，超时线 3 分钟）

（T+8 起步的 3.3/3.4 已被算进 4.1 前的超时预算；时间表第 9 节同步更新。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/4-3-analyze.txt
cd ~/nvmodels/spark-ds41f
python3 ~/rt1219/analyze2.py ~/rt1219/cold --calibration </dev/null; echo "analyze rc=$?"
EOF
```

期望：`rc=0` 每点一行 + 两条校准行；`rc=2` 缺清单原样汇报（不停车）。traceback：记下，报协调员，不现场改 analyze2。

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

## 5. 核对与恢复（T+25 到 T+28，预计 3 分钟；任何即停条件成立时也是这一节。5.3 是恢复段的一部分：boot-gate 过了才跑）

成功路径：4.1 起的是 dev 臂（测量臂），窗口结束前必须经 5.2 回生产（5.2 起生产 `config/cluster.json`），再 5.1 核对；
失败路径同样 5.2（先停，再起生产）。**不删任何 `.packed`**。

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

任何 FAIL 或退出 6：先 5.2 → 5.3 → 重跑本节；第二次仍不过：escalation，不重试超过一次。

### 5.2 恢复生产（成功与失败路径都走：先停，再以生产脚本起回）

**顺序**：成功路径（4.x 刚跑完测量）与失败路径（4.1/4.2 即停）都从 5.2.1 停产开始；之后 5.2.0 写脚本 →
5.2 launch → wait rc=0 + `boot gate ok (prod)` → 5.3 检出回 PROD_SHA → 5.1 核对。

### 5.2.1 停产（恢复路径从这里开始：先停，再以生产脚本起回）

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

### 5.2.0 写生产启动脚本（起 config/cluster.json，不携带 dev；门期望 dev=0 与 4.1 的 dev=1 相对）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/5-2-prod-boot-write.txt
cat > ~/rt1219/prod-boot.sh <<'BOOT'
#!/bin/bash
# prod boot: production config with --replace, then per-node facts (docker inspect + the Engram grep)
# and the boot gate.
# Exit: 97 outside the checkout, the start's own rc when it is not 0, 3 when the gate fails.
cd ~/nvmodels/spark-ds41f || exit 97
F=~/rt1219/boot-prod.txt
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
[ "$G" = 1 ] && echo "boot gate ok (prod)" || { echo "ABORT: boot gate failed"; exit 3; }
BOOT
sha256sum ~/rt1219/prod-boot.sh
EOF
```

B1（结构性缺陷修复）：5.2.0 的逐节点事实读取带 `docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'`（与 4.1a 的 dev 脚本一致）——门在该文件上数 `reused=True`，不带这一行 `reused_true=0` 对任何 prod boot 恒成立、门永不过（12-19 两次实跑皆如此）。

**B3/B4 desk-run 卡**（5.2.0 上节点之前先在本机核过）：抽出的 prod-boot.sh 是 `sed -n '648,672p'`（`head -1`
`#!/bin/bash`、`tail -1` `[ "$G" = 1 ] …`、`wc -l` 25（**不含收尾的 `BOOT` 行**——收编入范围正是上轮的四次失手之一）、
`bash -n` rc 0）。desk-run 副本与节点脚本的差异全部在卡片里：
(a) `cd ~/nvmodels/spark-ds41f || exit 97` 换成 `cd ~/rt1219 || exit 97`；(b) `F=` 换成 `F="${1:-…}"`（回执作参数）；
(c) Mac 上不能起集群——**删掉「启动与采集」段**（首个 `date -u` 到 `cat "$F"` 的 10 行：spark start、src 门、active-arm、
for 采集、`done > "$F"`、`cat`）；其余逐字节不动——`reused_true=…` 计数行读 `$F`（现在指向真实回执）与 G 链八条条件
全部原样。B3 喂上一轮窗口的真实 `boot-prod.txt`（sha256 `d33a4d5849aa…422e0`）：八条门条件一条不跳、rc 0；
B4 喂**删掉 Engram 行**的同一真实回执（`grep -v 'Engram packed rows'`）：rc ≠ 0。两个回执都留盘。判据不满足：
停下问协调员，不带病上节点。

### 5.3 检出回到 PROD_SHA（恢复段；A4）

boot-gate 过了（rc=0 + `boot gate ok (prod)`）之后、5.1 之前，四节点检出回到生产提交：

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee ~/rt1219/5-3-checkouts.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "cd ~/nvmodels/spark-ds41f && git checkout -q --detach $PROD_SHA && echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rt1219/restore-checkouts.txt
ATPROD=$(grep -c "$PROD_SHA" ~/rt1219/restore-checkouts.txt)
CLEAN=$(grep -c 'dirty=0' ~/rt1219/restore-checkouts.txt)
echo "heads_at_prod=$ATPROD dirty0=$CLEAN"
[ "$ATPROD" = 4 ] && [ "$CLEAN" = 4 ] || { echo "ABORT: a node did not return to PROD_SHA (or is dirty); 停下问协调员"; exit 3; }
echo "all four nodes back at PROD_SHA"
EOF
```

期望：`heads_at_prod=4 dirty0=4`、`all four nodes back at PROD_SHA`。退出 3：停下问协调员（生产服务已在跑，
检出回退失败不影响服务，但窗口不得在脏/错检出上收尾）。执行位置：wait rc=0 + `boot gate ok (prod)` 之后、5.1 之前。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1219/5-2-boot-launch.txt
cd ~/nvmodels/spark-ds41f
R=~/rt1219
[ -e $R/rc/cand-restore.txt ] && { echo "ABORT: $R/rc/cand-restore.txt already exists"; exit 2; }
date -u +%FT%TZ
nohup setsid bash ~/rt1219/run-step.sh $R cand-restore bash ~/rt1219/prod-boot.sh >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc cand-restore 40 '~/rt1219/rc/cand-restore.txt' | tee ~/rt1219/5-2-boot-wait.txt
```

期望：`rc=0` 且日志 `boot gate ok (prod)`，然后 5.3 把检出送回 PROD_SHA，再回 5.1。5.2 stop 退出 3 或
cand-restore rc≠0：escalation。

**恢复段 boot-gate rc=3 的已知读竞处理（不许「rc=3 就当过」）**：prod-boot rc=3 时，先留竞态快照
`tee ~/rt1219/boot-prod.race.txt < ~/rt1219/boot-prod.txt`，然后**重读事实**——用 5.2.0 脚本里逐节点的原命令
（含 `docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'`）重新采集，八条门条件不变、一条不跳地重判：
全过 → 视为读竞（引擎 bring-up 与事实读取竞速，12-19 两次实证），写一条 DEVIATION 回执继续；仍不过 → 按启动门
失败即停，报协调员。快照与 DEVIATION 都要留。

## 6. 收尾（T+28 到 T+31，预计 3 分钟）

1. 2.1 停过 watchdog 的话恢复：

```sh
ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null | tee ~/rt1219/6-watchdog.txt
```

2. hold 按 `HOLD_END`（remove：**先停心跳、等它退出，再删文件**；keep 改写 rule/note、心跳继续）：

```sh
ssh sparkeb1a "HOLD_END=$HOLD_END bash -s" <<'EOF' | tee ~/rt1219/6-hold.txt
case "$HOLD_END" in
  keep)
    python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-19-concurrent-prefill/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the concurrent cold-prefill measurement window; hold kept on the owner's instruction"
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
    pgrep -af "[h]old.py" ;;
  remove)
    pkill -f '[h]old.py'
    LEFT=1
    for i in $(seq 1 7); do
      sleep 10
      LEFT=$(pgrep -fc '[h]old.py' 2>/dev/null); LEFT=${LEFT:-0}
      [ "$LEFT" = 0 ] && break
    done
    echo "hold.py processes after the wait: $LEFT"
    [ "$LEFT" = 0 ] || { pkill -9 -f '[h]old.py'; sleep 2; LEFT=$(pgrep -fc '[h]old.py' 2>/dev/null); LEFT=${LEFT:-0}; echo "after pkill -9: $LEFT"; }
    [ "$LEFT" = 0 ] || { echo "ABORT: hold.py still runs; ~/spark-hold.json left in place"; exit 3; }
    rm -f ~/spark-hold.json
    [ ! -e ~/spark-hold.json ] || { echo "ABORT: ~/spark-hold.json still exists"; exit 4; }
    echo "hold removed after the heartbeat stopped"
    cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST" ;;
  *) echo "ABORT: HOLD_END is neither keep nor remove: $HOLD_END"; exit 2 ;;
esac
EOF
```

3. 取回证据（失败只记录，不是即停条件）：

```sh
mkdir -p ~/rt1219/head
scp -r -q sparkeb1a:rt1219/cold sparkeb1a:rt1219/logs sparkeb1a:rt1219/rc sparkeb1a:rt1219/boot-cand.txt sparkeb1a:rt1219/dryrun.txt sparkeb1a:rt1219/active-arm.txt sparkeb1a:rt1219/cand-boot.sh sparkeb1a:rt1219/nodes-head.txt sparkeb1a:rt1219/prod-sha.txt ~/rt1219/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls ~/rt1219/head
[ -d ~/rt1219/head/failure ] || scp -r -q sparkeb1a:rt1219/failure ~/rt1219/head/ </dev/null 2>/dev/null || true
```

## 7. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败、一次 `scp` 失败）可重跑同一步一次；连续两次失败即停。
- 生产在 2.3 之前已停：不排空、不停产（2.3 的 `RUNNING != true` 分支自己处理），报告后继续。
- 4.2a 的解释器行按头节点实际 python 改写（4.2b 的说明；仅此一处编辑）。
- 驱动个别槽 failed、个别重复 TTFT 缺：不停车，`analyze2.py` 照实打，汇报单列。
- dev 臂 `experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json` 是已提交文件（第六轮裁定，不再是
  本地 `*.local.json`），随 3.3 的检出前进自然到达四节点；4.1a 只读它的 sha256，不在节点上写它。
  dev 模式只为挂 dev 路由，引擎参数、权重、镜像与生产完全一致。
- 4.1d 探测非 200：停下问，不自行 best-effort，不自行跳过，不重跑驱动。
- 恢复段 boot-gate rc=3：按 5.2 的已知读竞程序处理（快照 + 重读 + 八条门一条不跳重判 + DEVIATION），不视作已恢复。
- 时间不够：只按第 0 节硬线规则（测量步骤 left<25 不发；恢复不受限），跳过的点在汇报里单列。
- 不允许：改任何仓库文件；`--change-shape`；`cluster sync`；rsync；节点上 `git commit`；删 `.packed`；改驱动或
  analyze2 的任何一行（sha256 门会咬）；重跑失败的启动或驱动超过一次；给驱动加 4.2a 之外的任何参数；省掉 5.1；
  先删 hold 文件再停 `hold.py`；探测 `POST /collective_rpc`。

## 8. sudo 事实表

**本窗口没有 sudo。** 任何一步看起来绕不开 sudo：停下问协调员。`grep -n 'sudo'` 命中的都是说明行，命令行 0 条；
`brief_check.py` 逐块断言。

## 9. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检 | T+0 到 T+3 | 3 min | 8 min | 与第一轮同（无 bundle 打包） |
| 2 hold 与停产 | T+3 到 T+4 | 1 min | 3 min | 12-17 实测 hold 3 秒、排空后停产约 10 秒 |
| 3 中继四个文件 + dry-run 存证 | T+4 到 T+5 | 1 min | 3 min | 四个小文件 scp；dry-run 是纯本地计算 |
| 3.3 检出前进（bundle、scp、fetch、detach） | T+5 到 T+8 | 2 min | 5 min | 薄包几十 KB；四节点各一次 fetch+checkout |
| 3.4 四节点核对 | T+8 | ≤1 min | —（3.4 退出 3 即停） | grep 四行 |
| 4.1 dev 臂启动 cand | T+8 到 T+10 | 2 min | 8 min | 12-13 实测启动约 80 秒（Engram 复用） |
| 4.2 驱动矩阵 7 点×3 重复 | T+10 到 T+24 | 14 min | 25 min | 算式见下（原 17 减去前进占用的 3 分钟墙钟） |
| 4.3 analyze2 | T+24 到 T+25 | 1 min | 3 min | 纯读 JSON |
| 5 核对（或 5.2 恢复+5.3 检出回退+核对） | T+25 到 T+28 | 3 min | 8 min | 核对 16 秒实测；5.2 含 stop+启动 80 秒；5.3 四节点 checkout 数秒 |
| 6 收尾 | T+28 到 T+31 | 3 min | 5 min | hold remove（心跳等待至多 70 秒）与取回证据 |

**驱动墙钟算式**：文档构建 7 点约 4 s（节点本地 source_text，50 万字符×8 槽最大点）+ 每次重复 = 该点 N×c1TTFT
（32K: 3.5/7/14/28 s；131K: 13.4/26.8/53.6 s）+ reset 往返约 2 s。全矩阵 ≈ 3×(3.5+7+14+28) + 3×(13.4+26.8+53.6)
≈ 158 + 281 ≈ 439 s ≈ 7.3 分钟 + 文档 4 s + 前后开销（/v1/models、reset 首次、ssh 内开销）约 2 分钟 ≈ **19 分钟**；
校准锚带外即停的情形另算（不停在跑点上）。硬线默认 **T+45（19×2 取整加排空/boot/核对余量）**；派工给定的 WINDOW_HARD_MIN 覆盖它。
测量步骤 left<25 不发新测量；恢复不受限。

## 10. 只有窗口能答的清单

- 并发冷预填实测：七个点的 per-stream TTFT、max(TTFT)、aggregate、相对本档 c1 的膨胀比（3 重复 + 驱动逐点 JSON）。
- 两档校准是否落在锚带内（32K 3.5 s / 131K 13.4 s）；带外时口径差在哪（驱动把 measured/anchor/in_band 写进
  driver-summary.json）。
- 32K 与 131K 的并发衰减形状差（aggregate 对 N 的曲线），与本站 c1 记录 9,322 / 9,789 t/s 的关系。
- 驱动请求对 Engram/前缀缓存的影响：点间 reset 之后各点读数是否稳定（3 重复的离散度）。
- hyperflare packed-prefill 主张的基线读数（本窗口只测串行服务器的并发冷预填基线，不测 packed 实现）。

## 11. 回执落盘与带回证据

- 本机 `~/rt1219/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-nodes-head`、`1-prod-sha`、`1-kit-sha`、
  `2-watchdog`（若做了）、`2-hold`、`2-stop`、`3-relay-local`、`3-relay`、`3-dryrun`、`3-3-bundle-local`、
  `3-3-relay`、`3-4-checkouts`、`checkouts.txt`（3.4 的原始四行）、`4-1-boot-write`、
  `4-1-boot-launch`、`4-1-boot-wait`、`4-1-boot-gate`、`4-1-devprobe`、`4-2-driver-launch`、`4-2-driver-wait`、`4-2-driver-gate`、
  `4-3-analyze`、`4-4-failure-logs`（仅失败时）、  `5-verify`、`5-2-prod-boot-write`、`5-2-stop`、`5-2-boot-launch`、`5-2-boot-wait`（仅失败时）、`5-3-checkouts`、
  `restore-checkouts.txt`、`boot-prod.race.txt`（仅读竞时）、`DEVIATION-*`（仅发生时）、
  `6-watchdog`、`6-hold`；`head/`（取回的回执）。
- 头节点 `~/rt1219/`：`cold_driver.py`、`analyze2.py`、`cold-driver-mock-run.txt`、`run-step.sh`、`dryrun.txt`、`boot-cand.txt`、`boot-prod.txt`、
  `active-arm.txt`、`nodes-head.txt`、`prod-sha.txt`、`logs/`、`rc/`（`cand-boot.txt`、`cand-driver.txt`，失败另有
  `cand-restore.txt`）、`cold/`（21 个逐点 JSON + `driver-summary.json`）、`restore-engram.txt`、
  `restore-stopped.txt`、`verify-nodes.txt`、`failure/`（仅失败时）、`hb.log`（新建心跳时）。
- 汇报里照抄：四节点别名核对；预检表每项实际值；1.3b 的 `prod_sha=`；停产前后四节点 `containers=` 与在途读数；
  3.2 的两行 sha256 与 dry-run 的 salt 头清单；4.1 的 `reused_true=…` 与 `boot gate ok`；4.1d 的 `reset_probe=` 行；
  4.2 的 rc 行、两条校准行、
  每个 `failed=` 出现；4.3 的整段输出；5.1 的全部 PASS/FAIL 行与 `restore verify ok`；hold 最终文本；每步起止与 rc；
  偏离、跳过和没做的步骤。
