# 窗口任务书：item 167 候选臂 A''（600k x 19，KV 池不动；spark-eb1a；只筛不升）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-27-600k-c19/`。模型行：
`--agent omp --model local1api/glm-5.3-flash --effort high`。结构照 `experiments/2026-12-18-decode-d1-d2-prep/window-brief.md`。
集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**读回执的规则**（先于一切）：本任务书的测量块都在 `set -e` 之下、块内以 `; echo "… rc=$?"` 收尾——失败路径
上 `echo` 自己也不会执行，所以回执里**没有 rc 行 ≠ 没跑**，最常见的是「跑了且失败」。读到缺 rc 的回执先看它
上面最后一行是什么、按第 0 节分流，不要当成「这一步没执行」。
集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**跑什么**：生产是 `spark-ds41f:copy31-image-1`（vLLM 0875 + 0876，748 补丁；1214 权重；`config/cluster.json` 的
`tp4-switched-eb1a`：max_model_len 716,800、16 流、KV 池 11,274,289,152 字节、`--gpu-memory-utilization 0.82`、
`--max-num-batched-tokens 16384`、阈值 16,288）。候选臂 A'' 只动两个 sizing：**max_model_len 716800 -> 600000、
max_num_seqs 16 -> 19**；KV 池显式写回原值 11,274,289,152；`--gpu-memory-utilization` 在臂里不出现（没覆盖就是没动，渲染仍 0.82）。
派生值自动跟随 recipe 的规则（`scripts/recipe.py` `values()`）：捕获行数 19 x (1 + 5 drafts) = 114，CUDA-graph 阶梯到 114 为止
（23 个尺寸），`--long-prefill-token-threshold` 16288 -> **16270**（16384 − 114）。渲染后与现状 diff 恰为 5 处、token 总数
285 不变：`render-diff.txt`（已随本任务书入库）。

| 臂 | 配置文件 | 镜像 | 与现状只差什么 |
| --- | --- | --- | --- |
| A'' | `experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json` | `spark-ds41f:copy31-image-1`（生产镜像，不构建新镜像） | max_model_len 600000、max_num_seqs 19（其余四处 diff 是这两个 sizing 的派生值） |

本窗口只筛这一个候选，**不做 promotion 提交，不 push，不碰权重，不构建镜像**。测量六项（第 5 节）量的是 A'' 在
600k/19 流下的行为：c19 步长、600k 单请求 TTFT、19 路满载内存与 KV 占用、排队行为、确定性、阈值变化后的 32K 预填。

**三道硬门**（写死；窗口 worker 不现定）：

1. **启动是冷启动量级**：A'' 的 graph 捕集从 20 个尺寸变成 23 个（保留现状 20 个 1..96，追加 104、112、114），四节点要重新捕获全部 CUDA graph，
   启动等待上限 **>= 900 秒**（字面；不是 warm 启动的 100 秒）。**boot 超时不是故障信号**：以容器日志 mtime 和进程
   是否在前进为准（`docker logs --tail 5` 的时间戳在动、`pgrep` 里有 engine 进程 = 在启动），**不杀、不重启**；
   900 秒后仍未就绪才按超时处理。
2. **启动门**（每次启动，四节点全过才继续）：镜像 id 四节点同一个、命令行 `--max-model-len 600000`、
   `--max-num-seqs 19`、`--kv-cache-memory-bytes 11274289152`、`--gpu-memory-utilization 0.82`、`--max-cudagraph-capture-size 114`、
   阈值 `16270`、容器无
   `VLLM_SERVER_DEV_MODE`、Engram `reused=True` 恰 8 行（`written_bytes` 全 0）。任何一项不过：停，escalation 报协调员。
3. **稳定性门**（测量 3）：19 x 600k 满载期间任一节点 `MemAvailable < 3.0 GiB`、或 KV 池占用 `gpu_cache_usage_perc` 峰值 > 1.0、或日志出现 preempt / OOM，即判**不稳定**，记下数字，停测量、
   恢复生产、如实报（不重跑、不调参救）。

**出口判据**：五项测量全部完成（无论结果好坏都要数字）、启动门全过、恢复生产核对（第 7 节）→ 收尾（第 8 节）→ 汇报。
**即停并恢复**（任一条成立：跳第 7 节，然后汇报）：预检任何一项与预期不符（先问协调员，不自行修复）；启动门任何一项
不过；900 秒等待后仍未就绪；稳定性门触发；配额码 1310 / 1308（立即停，不重试，报告重置时间）。
**停在那一步等裁定**（不发新请求，不恢复；escalation 报协调员）：发现生产/节点异常（服务、镜像、磁盘、GPU 状态异常）——
**只读记录，不 start / 不 kill / 不 rm 任何非本窗口起的容器**，等大都督裁定。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/600k-c19-prep` 已推到 fork，`WINDOW_SHA` 是它的完整 40 位；
执行前由协调员确认 hold 在；业主给定 `WINDOW_HARD_MIN` 与 `HOLD_END`。本窗口**按设计没有 sudo**（第 10 节）。本窗口**不跑
发布测试门**：没有代码变化、没有新增测试文件，`config/release-tests.json` 不变；臂只是 sizing overlay，静态 doctor 已过
（configuration OK，15 条 eb1a-arm 通用的 drift 警告与一次 no-op eb1a overlay 的警告集合逐行相同，见
`experiments/2026-12-27-600k-c19/render-diff.txt` 同目录的 `doctor-notes.txt`）。

**节点与别名**。四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（`spark-a89f`，rank 1）、
`spark2fe7`（`spark-2fe7`，rank 2）、`spark141e`（`spark-141e`，rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`。
头节点上循环用主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`；每个节点检出 `~/nvmodels/spark-ds41f`，容器名
`spark-ds41f`，API 在头节点 8000 端口。

**留痕**分两处，两侧都不落 `~/`：本机 `/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/`：每个 `ssh … | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/N-名字.txt` 的输出，`tee` 在本机执行。
头节点的 `$RH`（`$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head`，检出内）：启动回执、测量输出、内存采样——恢复时先整树拉回本机、清单核对通过后才在 7.0 步骤四清掉，不留在节点 `~/` 下。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒。

头节点登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`）；远端循环里的 ssh 加
`-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、`python3 …`、`bash …`、
远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否结束只看它的 `rc=` 行，不看 `pgrep`**。

## 0. 硬规则

- 不改补丁、不改仓库里的任何文件、不 `git commit`、不 push、不 `cluster sync`、不用 rsync 推脏
  工作树、不删任何 `.packed`、不构建镜像。
- **`--change-shape` 的裁定**（协调员，item 165 时已裁、此处沿用）：本臂是 sizing overlay，改了 context
  （716,800 -> 600,000），启动守卫必然拦——**仅 §4.1 的候选启动这一行带 `--change-shape`**；§5.x 里任何恢复
  行（§7.1 从 `config/cluster.json` 起产）**绝不带**。全 brief 恰两处 `cluster start`：候选一处（带旗）、
  恢复一处（不带旗）。
- **`RH` 的机器侧**：`RH` 是**节点侧**回执目录（节点 `$HOME` 下的
  `nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head`，检出内）。它**只在节点 shell 里赋值**：
  每个需要 `$RH` 的块，opener 都自带同一形态的前缀赋值
  `"RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s"`——`$HOME` 由
  **节点**展开（`/home/colin`），本机 shell 从不展开、也不持有 `RH` 变量。本机若发现回执里出现 `/Users/…`
  的 RH 路径，就是转发出错，停。
- **绝不探测 `POST /collective_rpc`**；存活检查只用 `/health`、`/v1/models`、`/tokenize`、`/metrics`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停并恢复**（第 7 节）：预检不符（先问协调员）；启动门不过；900 秒未就绪；稳定性门触发；配额 1310/1308。
- **停等裁定**：生产/节点异常（只读记录，不碰非本窗口的容器）；等大都督。
- 超时线见第 11 节表；`WINDOW_HARD_MIN` 硬线到点未进第 7 节就跳第 7 节；任何一步开始前
  `left = WINDOW_HARD_MIN - 已用分钟 < 40` 就不再发新启动，跳第 7 节（跳过的测量在汇报里单列）。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/600k-c19-prep 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-180}"
HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后先停心跳再撤除 hold）}"
mkdir -p /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local
# 节点侧回执目录：检出内（WINDOW_SHA 才有 experiments/2026-12-27-600k-c19/，回执随检出走）；两侧都不落 ~/。
# RH 在节点侧赋值，本块（本机）不定义它：每个需要 $RH 的块 opener 自带同一前缀赋值（$HOME 由节点展开）：
#   RH="$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head"
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/0-dispatch.txt
wait_rc() { for i in $(seq 1 "$2"); do out=$(ssh -n sparkeb1a "cat $3 2>/dev/null" </dev/null 2>/dev/null) || out=""
  [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }; sleep 10; done; echo "TIMEOUT: no rc line in $3 after $2 polls"; return 1; }
```

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-precheck.txt
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls ~/nvmodels/spark-ds41f/cache/engram/*.packed 2>/dev/null | wc -l; free -g | sed -n 2p; df -h ~ | tail -1' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n"
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"'
curl -sf --max-time 10 localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]" || echo "metrics unreadable"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py|[t]oken_determinism_text|[r]elease_test_runner" || echo "$(hostname) no probe process"' </dev/null; done
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 在（由协调员确认）；不在：问协调员后再按 2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`，且等于 `PROD_SHA`（1.3b 判定并落盘，恢复时回到它） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:copy31-image-1` |
| 镜像 tag 与 ID | `spark-ds41f:copy31-image-1`，`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`；`running true` |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| Engram 目录 | 每节点恰好两个 `.packed` 文件 |
| `free -g` `MemAvailable` | 每节点记下数字（作为测量 3 的基线，写在回执里） |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" WINDOW_SHA=$WINDOW_SHA bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-prod-sha.txt
mkdir -p "$RH"
# 先读后写：dirty 快照完成、三道门全过之后才 mkdir $RH 并落盘（否则本块自己写出的
# 未跟踪回执会进头节点的 dirty 计数，exit 3 误停）
NODES_HEAD=$(for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done)
echo "window_sha=$WINDOW_SHA"
ZERO=$(printf '%s\n' "$NODES_HEAD" | grep -c ' dirty=0$')
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(printf '%s\n' "$NODES_HEAD" | awk '{print $2}' | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
mkdir -p "$RH"
printf '%s\n' "$NODES_HEAD" > "$RH/nodes-head.txt"
echo "$SHA" > "$RH/prod-sha.txt"
echo "prod_sha=$SHA"
EOF
```

期望：首行 `window_sha=<WINDOW_SHA 派工值逐字>`（核对它与派工值逐字相同——这是四节点门实际判定的对象）；
四行 `<hostname> <40 位> dirty=0`，最后一行 `prod_sha=<40 位>`。退出 3/4：停，问协调员。（1.3b 的 merge-base 行已按账本第 1 条移除：WINDOW 是 PROD 后代且未中继时节点无该对象，`--is-ancestor` 恒假，只会假 ABORT。）

**1.3c（本机）**：`prod_sha` 是恢复块（7.1）唯一的生产提交来源——节点侧的 `$RH/prod-sha.txt` 会在 7.0 步骤四
（核对通过）被整目录删除，恢复**不得**读它；这里在本机回执上断言它已写对，失效前就响：

```sh
N=$(grep -c '^prod_sha=[0-9a-f]\{40\}$' /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-prod-sha.txt)
[ "$N" = 1 ] || { echo "ABORT: 1-prod-sha.txt has $N prod_sha lines, expected 1; restore has no source"; exit 3; }
echo "prod_sha mac-side receipt ok"
```

期望：`prod_sha mac-side receipt ok`。`exit 3`：停，问协调员（1.3b 没跑成或没写对，先修 1.3b 再往下）。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

`pack_window_commit` 从 fork 取分支、核对 tip 与 WINDOW_SHA、确认生产 HEAD 从 `WINDOW_SHA` 可达，打包成
`/tmp/600k-c19.bundle`，并对 WINDOW_SHA 上的两个关键文件逐个核对 sha256（空输入 sha256 的守卫先拦）。

```sh
E=experiments/2026-12-27-600k-c19
empty_sha=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
pack_window_commit() {
  git fetch fork +aotsukiqx/600k-c19-prep:refs/600k-c19/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/600k-c19/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/600k-c19/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  echo "tip ok: $WINDOW_SHA"
  git bundle create /tmp/600k-c19.bundle refs/600k-c19/head || { git update-ref -d refs/600k-c19/head; return 1; }
  git update-ref -d refs/600k-c19/head
  bundle_head=$(git bundle list-heads /tmp/600k-c19.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_ARM=$(git show "$WINDOW_SHA:$E/tp4-switched-600k-c19.json" | shasum -a 256 | cut -c1-64)
  H_DIFF=$(git show "$WINDOW_SHA:$E/render-diff.txt" | shasum -a 256 | cut -c1-64)
  H_BRIEF=$(git show "$WINDOW_SHA:$E/window-brief.md" | shasum -a 256 | cut -c1-64)
  H_CHECK=$(git show "$WINDOW_SHA:$E/brief_check.py" | shasum -a 256 | cut -c1-64)
  [ "$H_ARM" = "$empty_sha" ] || [ "$H_DIFF" = "$empty_sha" ] || [ "$H_BRIEF" = "$empty_sha" ] || [ "$H_CHECK" = "$empty_sha" ] && { echo "ABORT: an expected file hashed as empty input"; return 1; }
  echo "H_ARM=$H_ARM"; echo "H_DIFF=$H_DIFF"; echo "H_BRIEF=$H_BRIEF"; echo "H_CHECK=$H_CHECK"
  cat > /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/hash-env.sh <<ENVEOF
H_ARM=$H_ARM
H_DIFF=$H_DIFF
H_BRIEF=$H_BRIEF
H_CHECK=$H_CHECK
ENVEOF
  echo "bundle: $(ls -l /tmp/600k-c19.bundle | awk '{print $5}') bytes"
}
pack_window_commit
echo "pack rc=$?"
```

期望：`tip ok`、四个 `H_*=…` 行、`bundle: <字节数> bytes`、`pack rc=0`。失败：停，问协调员。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 下面的 dispatch id 占位符由派工书给（不是自由填空），写入两处 holder 字段。已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/2-hold.txt
set -e
mkdir -p "$RH"
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <派工书给的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the item-167 candidate window (arm experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json, 600k context x 19 streams, production image, 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-27-600k-c19/window-brief.md; owner opened the window"
hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
path.write_text(json.dumps(hold, indent=2) + "\n")
PY
  cat ~/spark-hold.json
  exit 0
fi
cat > ~/spark-hold.json <<JSON
{
  "holder": "大都督 (Orca bot, on the owner's behalf) via worker <派工书给的 dispatch id>",
  "since": "$(date -u +%FT%TZ)",
  "expected_end": null,
  "heartbeat": "$(date -u +%FT%TZ)",
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the item-167 candidate window (arm experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json, 600k context x 19 streams, production image, 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-27-600k-c19/window-brief.md; owner opened the window"
}
JSON
cat > "$RH/hold.py" <<'PY'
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
: > "$RH/hb.log"
nohup python3 "$RH/hold.py" >> "$RH/hb.log" 2>&1 </dev/null &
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
ssh sparkeb1a 'bash -s' <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/2-stop.txt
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

bundle 已在 1.4 做好（`/tmp/600k-c19.bundle`）。本机对外只有 3.1 里那一条 `scp`。块抽到文件里跑时用显式转发形态
`WINDOW_SHA=$WINDOW_SHA bash <file>.sh`（A″ 首跑回执 `3-relay-local.txt.first-attempt`：从文件跑 WINDOW_SHA 没进
shell、比较对象为空串；显式转发重跑 rc=0）。块首行自带 `:?` 守卫，空值直接报错、不再静默空串比较。

### 3.1 本机到头节点

```sh
WINDOW_SHA="${WINDOW_SHA:?派工书给的 40 位完整 SHA（见 §0.1）}"
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/600k-c19.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/600k-c19.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/600k-c19.bundle sparkeb1a:/tmp/600k-c19.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
echo "relay rc=$?"
```

### 3.2 头节点分发、四节点检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_ARM=$H_ARM H_DIFF=$H_DIFF H_BRIEF=$H_BRIEF H_CHECK=$H_CHECK bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/600k-c19.bundle $n:/tmp/600k-c19.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/600k-c19.bundle >/dev/null; git fetch -q /tmp/600k-c19.bundle '+refs/600k-c19/head:refs/heads/site/600k-c19'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain -- experiments/2026-12-27-600k-c19/receipts/head </dev/null | grep -cv '^?? ' </dev/null || true) arm \$(sha256sum experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json | cut -c1-64) diff \$(sha256sum experiments/2026-12-27-600k-c19/render-diff.txt | cut -c1-64) brief \$(sha256sum experiments/2026-12-27-600k-c19/window-brief.md | cut -c1-64) check \$(sha256sum experiments/2026-12-27-600k-c19/brief_check.py | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 arm <H_ARM> diff <H_DIFF> brief <H_BRIEF> check <H_CHECK>`，四行相同（dirty 统计只数
`$RH` 内的已跟踪改动——回执本身是未跟踪文件，不计入）。
对不上：停，问协调员。（bash 5.4+ 的 `shasum -a 256` 在节点上可用；`sha256sum` 是节点侧命令，本机不再用 `shasum` 校验。）

## 4. 从候选臂启动（T+6 到 T+21，预计 15 分钟）

### 4.0 clean-repo 门（账本第 4 条；A″ 执行形态回写）

`bin/spark` 的 clean-repo 门用 `--untracked-files=all` 数脏（`spark_ds41f/config.py:780` `repository_dirty`），而本任务书在
§1.3b/§2.2 往头节点 `$RH` 写恰好三个未跟踪文件：`hold.py`、`nodes-head.txt`、`prod-sha.txt`（`hb.log` 被 `*.log` 忽略）——
候选启动时它们挡启动（A″ attempt 1 歏在同处）。门在 `bin/spark` 的门之前响，消息说明「任务书自己的回执挡住了启动」：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/4-0-park.txt
set -e
cd ~/nvmodels/spark-ds41f </dev/null
date -u +%FT%TZ
UNTRACKED=$(git status --porcelain --untracked-files=all </dev/null | wc -l | tr -d ' ')
echo "untracked_all=$UNTRACKED"
[ "$UNTRACKED" = 0 ] || { echo "ABORT: clean-repo 门未过：untracked_all=$UNTRACKED —— 任务书自己的回执挡住了启动（账本第 4 条）"; exit 3; }
echo "clean-repo gate rc=0 (untracked_all=0)"
EOF
```

**park 规程**（门未过且未跟踪残留恰为任务书三回执文件时；账本第 4 条四约束）：先 `mkdir -p ~/spark-167-parked`，再一条
`mv experiments/2026-12-27-600k-c19/receipts/head/hold.py experiments/2026-12-27-600k-c19/receipts/head/nodes-head.txt experiments/2026-12-27-600k-c19/receipts/head/prod-sha.txt ~/spark-167-parked/`
（约束 2：park 位置；三文件一条 mv，心跳进程不受 mv 影响——脚本已加载）。有**任何其它**未跟踪文件：停，问协调员，不许盲 park。
park 后重跑上面的门块，`untracked_all=0` 显式核验（约束 1；A″ 回执 `4-1-park.txt` `park clean check rc=0`）。心跳 PID 全程不动（约束 3）。
**unpark**：7.0 步骤一先证 parked 目录、按 PID 核对后一条 mv 回 `$RH`（约束 4；unpark 在拉取之前，否则步骤四的 rm 连原件一起带走）。
A″ 回执对照：`4-1-park.txt`、`7-unpark.txt`、`7-parked-clean.txt`。

### 4.1 启动（冷启动量级）

A'' 改了 graph 捕集（**23 个尺寸** = 现状 20 个 1..96 + 追加 104/112/114），**这是冷启动量级**：`cluster start` 会重建 JIT/graph 缓存条目，
等待上限 **900 秒**（`ready_timeout_seconds` 上限内；100 秒是 warm 启动的经验值，这里不适用）。**boot 慢不是故障
信号**：等待期间每 60 秒看一次进度（日志 mtime 在动、engine 进程在），**不杀、不重启**；900 秒后仍未就绪才判超时
（即停并恢复）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/4-1-boot.txt
set -e
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
START=$(date +%s)
./bin/spark --cluster-config experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json cluster start --replace --change-shape --apply </dev/null; echo "start rc=$?"
date -u +%FT%TZ
echo "boot wall seconds: $(( $(date +%s) - START ))"
EOF
```

期望：`start rc=0`。记下 `boot wall seconds`（第一次冷启动的实测值，报告用）。若 900 秒未返回：看进度
（`docker logs --tail 5 spark-ds41f` 的时间戳、`pgrep -af "[v]llm"`），只要在前进就继续等下一个 60 秒窗口，**不杀**；
到 1800 秒（30 分钟）仍未就绪：即停并恢复，报 `boot did not become ready`。

### 4.2 启动门（四节点全过才继续）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/4-2-bootgate.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
IMIDS=$(for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'docker inspect spark-ds41f --format "{{.Image}}"' </dev/null; done | sort -u)
echo "image ids: $IMIDS"
[ "$(printf '%s\n' "$IMIDS" | wc -l | tr -d ' ')" = 1 ] || echo "GATE-FAIL: image ids differ across nodes"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'C=$(docker inspect spark-ds41f --format "{{json .Config.Cmd}}");
    echo "$(hostname) len600k=$(printf "%s" "$C" | grep -cF -- "--max-model-len\",\"600000\"") seqs19=$(printf "%s" "$C" | grep -cF -- "--max-num-seqs\",\"19\"") kv=$(printf "%s" "$C" | grep -cF -- "--kv-cache-memory-bytes\",\"11274289152\"") kvrow=$(printf "%s" "$C" | grep -cF -- "--gpu-memory-utilization\",\"0.82\"") cs114=$(printf "%s" "$C" | grep -cF -- "--max-cudagraph-capture-size\",\"114\"") thr16270=$(printf "%s" "$C" | grep -cF -- "--long-prefill-token-threshold\",\"16270\"") dev=$(printf "%s" "$C" | grep -c DEV_MODE)";
    docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c VLLM_SERVER_DEV_MODE || true;
    echo "reused=$(docker logs spark-ds41f 2>&1 | grep -c "reused=True") written_nonzero=$(docker logs spark-ds41f 2>&1 | grep -c "written_bytes=[1-9]")" ' </dev/null
done
EOF
```

期望（四节点全过才继续，任何一项不过即停并报）：
`image ids` 恰 1 行；每节点 `len600k=1 seqs19=1 kv=1 kvrow=1 cs114=1 thr16270=1 dev=0`（七钉与上面 echo 的变量名同名同序；
其中 **kvrow 数的是 `--gpu-memory-utilization 0.82`**——名字里的 row 是历史遗留，别按行数读它；六钉匹配的是
`Config.Cmd` 的 JSON 形 `"flag","value"`，dev 单独数命令行里的 DEV_MODE、候选臂应为 0）；每节点 dev 环境计数 0；每节点
`reused=8 written_nonzero=0`。Engram 每节点恰 2 个 `.packed` x 2 层 = 8 条 reused 行。

### 4.2b 门自证（sanity 矩阵，先于 4.2 判读跑）

对**已知不含**候选值的当前生产 cmd 七钉应数出全 0；对**已知含**的合成候选 cmd 应数出六钉全 1、dev 0。两个矩阵都原样进回执；
任何一格不符即停（门本身不可信）。跑在头节点检出里（那里有本 site 的 `config/nodes-switched.local.json`）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/4-2b-sanity.txt
cd ~/nvmodels/spark-ds41f
gate_counts() { C=$1
  printf "len600k=%s seqs19=%s kv=%s kvrow=%s cs114=%s thr16270=%s dev=%s\n" \
    "$(printf "%s" "$C" | grep -cF -- "--max-model-len\",\"600000\"")" \
    "$(printf "%s" "$C" | grep -cF -- "--max-num-seqs\",\"19\"")" \
    "$(printf "%s" "$C" | grep -cF -- "--kv-cache-memory-bytes\",\"11274289152\"")" \
    "$(printf "%s" "$C" | grep -cF -- "--gpu-memory-utilization\",\"0.82\"")" \
    "$(printf "%s" "$C" | grep -cF -- "--max-cudagraph-capture-size\",\"114\"")" \
    "$(printf "%s" "$C" | grep -cF -- "--long-prefill-token-threshold\",\"16270\"")" \
    "$(printf "%s" "$C" | grep -c DEV_MODE)"
}
# render 的输出是空格分隔的 token 流；4.2 门数的是 docker Cmd 的 JSON 形态（"," 连写）。
# 先转成同形态再喂 gate_counts：separators=(",",":") 是 Go 模板 {{json .Config.Cmd}} 的紧凑形态，
# json.dumps 默认带空格会让七钉全 0。
to_cmd() { python3 -c 'import json,sys; print(json.dumps(sys.argv[1:], separators=(",", ":")))' "$@"; }
PROD=$(to_cmd $(./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a render spark-eb1a </dev/null))
ARM=$(to_cmd $(./bin/spark --cluster-config experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json --shape tp4-switched-eb1a render spark-eb1a </dev/null))
echo "prod render: $(gate_counts "$PROD")"
echo "arm  render: $(gate_counts "$ARM")"
SYN=$(printf '%s' '["--max-model-len","600000","--max-num-seqs","19","--kv-cache-memory-bytes","11274289152","--gpu-memory-utilization","0.82","--max-cudagraph-capture-size","114","--long-prefill-token-threshold","16270"]')
echo "synthetic  : $(gate_counts "$SYN")"
EOF
```

期望：`prod render: len600k=0 seqs19=0 kv=0 kvrow=0 cs114=0 thr16270=0 dev=0`（生产是 716800/16/96/16288）；
`arm  render: len600k=1 seqs19=1 kv=1 kvrow=1 cs114=1 thr16270=1 dev=0`；`synthetic` 行与 arm 行相同
（render 输出若因格式漂移失配，synthetic 行仍须全 1，从而把「模式写错」和「render 格式变了」分开）。
注意 kv/kvrow 两钉在两臂同为 1（0.82 与池字节两臂同值）——它们在这张表里证明的是模式可用，不是候选差异。

## 5. 测量六项（T+21 到 T+79，预计 58 分钟）

每项都是独立回执；数值好坏都记录，**不因为难看而改口径或重跑**。

**测量脚本字节源（账本第 5 条回写）**：`scripts/` 五件 {c19_step.py, memprobe_600k_x19.py, prefill32k.py, probe_600k.py, queue20.py} 与 `_receipts/1227b-600k-c19/local/parked-scripts/` 逐字节 cmp 相等才跑（N11-scripts）；per-run/per-stream 头标记钉在 probe_600k.py、prefill32k.py、memprobe_600k_x19.py 的 19 路载荷（N11-markers，防前缀缓存吸收）。

### 5.1 c19 步长：19 路并发解码，>= 3 次（per-request 与 counter 两种口径）

对照 12-01 的 8 流 88.5 ms / 16 流 130.5 ms（`experiments/2026-12-01-profile/README.md`）。跑在 32K/流上下文上
（与 88.5 的口径一致）：先发 19 个 32K 文本请求填 KV，再发 19 路并发解码三次各 120 秒。落在区间外要报，不许改口径。

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/5-1-c19.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 experiments/2026-12-27-600k-c19/scripts/c19_step.py http://127.0.0.1:8000 --runs 3 --seconds 120 >/dev/null </dev/null; echo "c19 rc=$?"
python3 - <<'PY'
import json, os, pathlib
p = pathlib.Path(os.environ["RH"]) / "c19-step.json"
if p.exists():
    d = json.loads(p.read_text())
    for run in d.get("runs", []):
        print(f"run {run.get('i')}: per_request median={run.get('step_ms_median')} p90={run.get('step_ms_p90')} counter median={run.get('counter_step_ms_median')} counter_steps={run.get('counter_steps')} requests_ok={run.get('requests_ok')}")
    print(f"overall: per_request median={d.get('step_ms_median_overall')} counter median={d.get('counter_step_ms_median_overall')} runs={d.get('runs_n')}")
else:
    print("c19-step.json missing: the measurement failed, report it")
PY
EOF
```

期望：`c19 rc=0`，三行 run 数字加 overall 行，per-request 与 counter 两种口径都在回执里（A' 窗口的 5.1 曾只有
per-request 口径可读）。对照：88.5（c8，12-01）与 130.5（c16，12-01）；19 流的步长应在这两个数的量级或更高（并发
更大），对照 A' 实测 per-request 71.5-75.9 ms @ c12；落在区间外要报，不许改口径。（A'' 的捕获行数是 114：19 流 x 6 行，
graph 覆盖完好。）

### 5.2 600k 单请求：TTFT 与预填吞吐

先 `/tokenize` 量实际 token 数（**不按字符估**），再发单请求量 TTFT、预填吞吐（prompt tokens / TTFT）、是否成功
（finish 正常、无截断）。600K 超过现状 716800 的 83%，在 KV 池不变、满载并发从 12 升到 19 的前提下应当放得下
（A' 实测 600k 单请求 TTFT 60.2 s / 预填 9,700 tok/s，可对照）。

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/5-2-600k.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 experiments/2026-12-27-600k-c19/scripts/probe_600k.py http://127.0.0.1:8000 --tokens 596000 >/dev/null </dev/null; echo "probe rc=$?"
python3 - <<'PY'
import json, os, pathlib
p = pathlib.Path(os.environ["RH"]) / "probe-600k.json"
if p.exists():
    d = json.loads(p.read_text())
    print("prompt_tokens(tokenizer)=", d.get("prompt_tokens"), "ttft_s=", d.get("ttft_s"),
          "prefill_tps=", d.get("prefill_tps"), "finish=", d.get("finish_reason"), "truncated=", d.get("truncated"))
else:
    print("probe-600k.json missing: the probe failed, report it")
PY
EOF
```

期望：`probe rc=0`；`prompt_tokens` 是 tokenizer 数出的值（应 ≈ 596,000、`prompt_tokens` ≥ 580,000，上限 600,000）；
`max_tokens=1` 必然 `finish=length` 故 `truncated=true`（账本第 6a 条：`finish==length` 是 `max_tokens=1` 下的脚本语义，
旧期望 truncated=false 不可满足，已删）。成功判据：无 400/5xx、600k 提示完整 prefill、无记录可比照实列入"没核过"。

### 5.3 19 x 600k 满载内存与 KV 池占用

19 个 600k 请求并发送入（`max_tokens` 1，纯预填占 KV），四节点同时采样 `free -g` 与容器 cgroup 内存，头节点同时采
`/metrics` 的 `gpu_cache_usage_perc`（KV 池占用），每 10 秒一次直到全部请求返回，再采 60 秒。**A' 没采 KV 占用、
答不出「几路同时持满」——这是本次的核心采样**。**任一节点任一次采样 `MemAvailable < 3.0 GiB`、或 `gpu_cache_usage_perc`
峰值 > 1.0、或日志出现 preempt / OOM，即判不稳定**：记下数字，停测量，恢复生产。

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/5-3-mem.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 experiments/2026-12-27-600k-c19/scripts/memprobe_600k_x19.py http://127.0.0.1:8000 >/dev/null </dev/null; echo "memprobe rc=$?"
# 测量块 stdout 一律 >/dev/null（stdout 与脚本写盘同路径互踩，账本第 5f 条/item 165 家族）：脚本把 JSON 写进 $RH，
# 下面这行只是给回执命名 KV gauge（memprobe_600k_x19.py 内部每 10 s 也采）：
curl -sf --max-time 10 http://127.0.0.1:8000/metrics | grep -E "^vllm:kv_cache_usage_perc[{ ]" || echo "no cache-usage gauge line"
python3 - <<'PY'
import json, os, pathlib
p = pathlib.Path(os.environ["RH"]) / "mem-600k.json"
if p.exists():
    # 容忍两种回执形态：脚本的干净 JSON，或 A' 式的 stdout 捕获（一行 `summary: {…}`）
    raw = p.read_text().strip()
    if raw.startswith("summary:"):
        raw = raw[len("summary:"):].strip()
    d = json.loads(raw)
    for n, s in sorted(d.get("nodes", {}).items()):
        print(f"{n}: min_mem_avail_gib={s['min_mem_available_gib']} peak_cgroup_gib={s['peak_cgroup_gib']} samples={s['samples']}")
    print("kv peak gpu_cache_usage:", d.get("kv_cache_usage_peak"), "kv samples:", d.get("kv_samples"), "kv errors:", d.get("kv_errors"), "gauges:", d.get("kv_gauge_names"))
    print("stable:", d.get("stable"), "min overall:", d.get("min_mem_available_gib_overall"))
else:
    print("mem-600k.json missing: the probe failed, report it")
PY
EOF
```

期望：`memprobe rc=0`，`stable: true`，四节点 `min_mem_available_gib >= 3.0`；`kv peak gpu_cache_usage_perc <= 1.0` 且
KV 采样数 > 0（占用轨迹是本次新增的核心证据）。`stable: false`：稳定性门触发——记数字，停，恢复生产，如实报。

### 5.4 确定性：6 次运行 identical=True

同 d1-d2 窗口的六行（两条 `sonar_determinism.py` 带与不带 logprobs、两条 r6g 文本、r6g 两条），跑一次（一次启动）。
六次都要 `identical: true`；输出 hash 与 12-15 记录逐字段比（`experiments/2026-12-15-ds1214-qualification/receipts/04-3-det-b1/det-b1/`：
lp `reference_sha256 2567aa0de3e2…`、`long_sha256 c79510cd8176…`；txt `a36a043998d3…` / `12c78acb1858…`；r6g_lp
`2567aa0de3e2…` / `cbd044b27e93…`；r6g_txt `a36a043998d3…` / `0f1b2a04fb7b…`）。逐字段比 = 六个文件各自的
`identical`、`tokens`、`reference_sha256`、`long_sha256` 与 12-15 对应文件全等（r6g 与非 r6g 各自对齐）。sizing 变化
不改任何内核路径，理论逐位不变；任何不同：如实记录、停，报协调员（不回滚、不改参数）。

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/5-4-det.txt
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p "$RH/det"
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > "$RH/det/lp1.txt" </dev/null
python3 scripts/sonar_determinism.py $URL > "$RH/det/lp2.txt" </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > "$RH/det/txt1.txt" </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > "$RH/det/txt2.txt" </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > "$RH/det/r6g_lp.txt" </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > "$RH/det/r6g_txt.txt" </dev/null
date -u +%FT%TZ
python3 - <<'PY'
import json, os, pathlib
base = pathlib.Path(os.environ["RH"]) / "det"
rec = {"lp1": ("2567aa0de3e2a3c380c2bcd67c6f7828e3497ef91af02ed213d1a1280750f4af", "c79510cd817685b83ff5009f84e5b5cad11dca0f04df54eabc240d0e099ce043"),
       "lp2": ("2567aa0de3e2a3c380c2bcd67c6f7828e3497ef91af02ed213d1a1280750f4af", "c79510cd817685b83ff5009f84e5b5cad11dca0f04df54eabc240d0e099ce043"),
       "txt1": ("a36a043998d3172a2f1549db9dd765be12c16c78ccd5ae896a0e8f3dfb5c85a0", "12c78acb18586dabae05dac4f680bfd22b042bd034c490aa66c1d7563a532f15"),
       "txt2": ("a36a043998d3172a2f1549db9dd765be12c16c78ccd5ae896a0e8f3dfb5c85a0", "12c78acb18586dabae05dac4f680bfd22b042bd034c490aa66c1d7563a532f15"),
       "r6g_lp": ("2567aa0de3e2a3c380c2bcd67c6f7828e3497ef91af02ed213d1a1280750f4af", "cbd044b27e931c0e13cf91faba1a2b45e049d7fd6d09ea01d74ca95375313356"),
       "r6g_txt": ("a36a043998d3172a2f1549db9dd765be12c16c78ccd5ae896a0e8f3dfb5c85a0", "0f1b2a04fb7bb458fc366b2e7f897bc616eb9012ed1f7223f80f77e09d294b8c")}
bad = 0
for name, (ref, long) in rec.items():
    p = base / f"{name}.txt"
    if not p.exists():
        print(f"{name}: MISSING"); bad += 1; continue
    d = json.loads(p.read_text().strip().split("\n")[-1])
    ok = d.get("identical") is True and d.get("tokens") == 192
    h_ok = d.get("reference_sha256") == ref and d.get("long_sha256") == long
    print(f"{name}: identical={d.get('identical')} tokens={d.get('tokens')} hash_match={h_ok}")
    if not (ok and h_ok):
        bad += 1
print(f"det gate: {'PASS' if bad == 0 else f'{bad} of 6 lines differ from the 12-15 record'}")
PY
EOF
```

期望：六行 `identical=True tokens=192 hash_match=True`，末行 `det gate: PASS`。任何一行不同：如实抄下那一行，
停（不改参数、不回滚），escalation 报协调员。注意 12-16 候选窗口的经验：r6g 的 long hash 与 `sonar_determinism.py`
的 long hash 不同是**记录本身如此**（两个工具场景不同），上表已按工具分开对齐，不要拿 r6g 的 long hash 对 lp 的。

### 5.5 long_prefill_token_threshold 16270：32K 预填 x 3

阈值变了（16288 -> 16270，18 token 的下移）：预填 32K 跑 3 次，对 12-16 的 9,322 ± 5%（记录
`manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched/prefill.json`：32,761 tokens，mean 9321.8，±5% =
[8855.7, 9787.9]）。

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/5-5-prefill.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 experiments/2026-12-27-600k-c19/scripts/prefill32k.py http://127.0.0.1:8000 --repeats 3 >/dev/null </dev/null; echo "prefill rc=$?"
python3 - <<'PY'
import json, os, pathlib
p = pathlib.Path(os.environ["RH"]) / "prefill32k.json"
if p.exists():
    d = json.loads(p.read_text())
    print("prompt_tokens=", d.get("prompt_tokens"), "samples=", d.get("samples"), "mean=", d.get("mean_tps"))
    mean = d.get("mean_tps") or 0
    inside = 8855.7 <= mean <= 9787.9
    print("vs 12-15 record 9321.8 +-5%:", "INSIDE" if inside else "OUTSIDE")
else:
    print("prefill32k.json missing: the measurement failed, report it")
PY
EOF
```

期望：`prefill rc=0`，三次样本都成功，INSIDE / OUTSIDE 如实打印；OUTSIDE 也照报（阈值变化的影响本来就是要量的东西）。

### 5.6 排队行为：满载时发第 20 个请求（queue_time 与是否被拒）

19 路满载（5.3 的 19 个请求全部在途）时发第 20 个 600k 请求：容量账（`scripts/kv_capacity.py`，600000/19）说
19 路稳态各持 45,410 块、池共 49,483 块，只剩 4,073 块空闲，而一个**在填**的 600k 请求要 3,810 块（稳态后 2,390）——
预期「能进但要等」：第 20 个请求应被接受（`max_num_seqs 19` 只限同时在跑的序列，waiting 队列不受限），在队列里等
某一路完成后才被调度。量三件事：`/metrics` 的 `vllm:num_requests_waiting` 峰值（应见 1）、wall 含排队 + 600k 预填整段
（`queue_or_prefill_wall_s`，字段名以脚本为准），以及最终 finish（不被拒绝、无 5xx）。**饱和判据 = `running+waiting=19`**
（账本第 5g/6 条：引擎按 KV 余量把 19 路串行化准入，A″ 实测 Running=1+Waiting=18、KV 峰值 0.1367，`running=19` 判据
不可满足；awk 锚定 `$1 ~ /^vllm:…\{/`——不锚行首会抓到 HELP 词）。5.3 的 19 路已返回时先 refill（机制同 5.3）再测。

```sh
ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/5-6-queue.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
# 5.6 要 19 路在途；5.3 的 19 路已返回时先 refill（机制同 5.3）。旧 queue-20.json 先 cp 成 attempt1（A″ 回执同名）。
[ -f "$RH/queue-20.json" ] && cp "$RH/queue-20.json" "$RH/queue-20.attempt1.json"
mkdir -p "$RH/refill"
env RH="$RH/refill" nohup python3 experiments/2026-12-27-600k-c19/scripts/memprobe_600k_x19.py http://127.0.0.1:8000 >/dev/null 2>&1 </dev/null &
echo "refill pid=$!"
SAT=0
for i in $(seq 1 60); do
  RUN=$(curl -sf --max-time 10 localhost:8000/metrics | awk '$1 ~ /^vllm:num_requests_running\{/ {print $NF}' | head -1)
  WAIT=$(curl -sf --max-time 10 localhost:8000/metrics | awk '$1 ~ /^vllm:num_requests_waiting\{/ {print $NF}' | head -1)
  TOTAL=$(python3 -c "print(int(float('${RUN:-0}'))+int(float('${WAIT:-0}')))")
  echo "sat-poll $i: running=$RUN waiting=$WAIT in_flight=$TOTAL"
  if [ "$TOTAL" -ge 19 ] 2>/dev/null; then SAT=1; break; fi
  sleep 10
done
if [ "$SAT" != 1 ]; then echo "ABORT: in_flight never reached 19 (last=$TOTAL)"; exit 2; fi
echo "--- saturated; firing the 20th request ---"
python3 experiments/2026-12-27-600k-c19/scripts/queue20.py http://127.0.0.1:8000 >/dev/null </dev/null; echo "queue rc=$?"
DRAINED=0
for i in $(seq 1 90); do
  T2=$(curl -sf --max-time 10 localhost:8000/metrics | awk '$1 ~ /^vllm:num_requests_(running|waiting)\{/ {s+=$NF} END {print int(s)}')
  echo "drain-poll $i: in_flight=$T2"
  if [ "$T2" = "0" ]; then DRAINED=1; break; fi
  sleep 10
done
[ "$DRAINED" = 1 ] || echo "note: drain not observed to 0 within 15 min (last=$T2)"
echo "refill receipt: $RH/refill/mem-600k.json"
python3 - <<'PY'
import json, os, pathlib
p = pathlib.Path(os.environ["RH"]) / "queue-20.json"
if p.exists():
    d = json.loads(p.read_text())
    print("waiting_peak=", d.get("waiting_peak"), "queue_or_prefill_wall_s=", d.get("queue_or_prefill_wall_s"),
          "http_status=", d.get("http_status"), "finish=", d.get("finish_reason"))
else:
    print("queue-20.json missing: the probe failed, report it")
PY
EOF
```

期望：饱和行 `in_flight=19`（A″ 实测形态 running=1.0 waiting=18.0）；`queue rc=0`；`waiting_peak >= 1`（第 20 个进过
waiting）；`http_status=200`；finish 如实记录（被拒 / 5xx 也如实记——无论结果都要数字）。打印器读的键是脚本写入
`queue-20.json` 的 `queue_or_prefill_wall_s`（wall 含排队 + 600k 预填整段，字段名以脚本为准）。refill 一跑的内存/KV
回执落在 `$RH/refill/mem-600k.json`，随 5.6 一并回报；`queue-20.json` 若已有旧值，先 cp 成 `queue-20.attempt1.json`
（A″ 回执同名）再测。

## 6.（预留）测量中途发现异常

## 6.（预留）测量中途发现异常

任何测量脚本失败、API 错误、OOM、截断：把整段输出抄进回执，**停**；按第 0 节的即停/停等裁定分流，不自行改参数重跑。
若 GPU 温度接近热保护线（任一节点 >= 83 °C）：停测量，等 5 分钟冷却后一次性继续；第二次触线即停，走第 7 节。

## 7. 恢复生产（任何出口都走这里）

### 7.0 本机：核对回执拉回，成功才许清节点侧（先取证、后比对、核对过才 rm）

先证 parked 目录、再 unpark、再取节点侧清单（账本第 4 条约束 4 的执行顺序：unpark 必须在核对过 parked 之后、
拉取之前——否则 rm 连原件一起带走；A″ 回执顺序 7-unpark → head-manifest → 7-pull），拉回后在本机逐项比对；
**不相等就 exit 3 停**——不进恢复块、不清 `$RH`、生产不动，报协调员。「pull skipped」只允许 `$RH` 确实不存在
（窗口在 1.3b 之前就中止）那一个分支；`$RH` 存在但拉不回来是**失败**，不是 skip。parked 的三个文件
（hold.py / nodes-head.txt / prod-sha.txt）先证后 unpark，随步骤四的 rm 一并清（约束 4）。

```sh
# 步骤一（头节点）：证 parked → unpark → 取节点侧清单（同一回执，unpark 行在清单行之上）
ssh sparkeb1a 'bash -s' <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/head-manifest-node.txt
set -e
cd ~/nvmodels/spark-ds41f </dev/null
R=experiments/2026-12-27-600k-c19/receipts/head
if [ -d ~/spark-167-parked ]; then
  ls ~/spark-167-parked
  for f in hold.py nodes-head.txt prod-sha.txt; do
    [ -f ~/spark-167-parked/$f ] || { echo "ABORT: parked 目录缺 $f，拒绝盲 unpark（账本第 4 条约束 4）"; exit 3; }
  done
  for f in hold.py nodes-head.txt prod-sha.txt; do shasum -a 256 ~/spark-167-parked/$f </dev/null; done
  mv ~/spark-167-parked/hold.py ~/spark-167-parked/nodes-head.txt ~/spark-167-parked/prod-sha.txt "$R"/
  echo "unparked: hold.py nodes-head.txt prod-sha.txt 回 \$RH（parked 原目录由步骤四 rm 一并清）"
else
  echo "no parked dir: nothing to unpark"
fi
if [ -d "$R" ]; then
  echo "node manifest:"
  cd "$R" && find . -type f | sort | xargs sha256sum | sha256sum
else
  echo "no node-side receipts dir（拉取将走 skip 分支）"
fi
EOF
```

```sh
# 步骤二（本机）：拉回（清单行两侧同形：sha256sum 与 shasum -a 256 的输出都是
# `hash␣␣./path`，最后一步都对整清单再取一次 SHA-256，不做任何 sed 改写）
PULL="/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/head-pull"
rm -rf "$PULL"; mkdir -p "$PULL"
NODE_SHA=$(awk 'END {print $1}' /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/head-manifest-node.txt)
if ssh sparkeb1a 'test -d ~/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head' </dev/null; then
  scp -r -q sparkeb1a:nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head "$PULL/" || { echo "ABORT: scp of node receipts failed; node copy NOT removed; do not restore yet"; exit 3; }
else
  echo "pull skipped: no node-side receipts yet (aborted before 1.3b)"
fi

# 步骤三（本机）：比对清单——不一致即停，节点侧原件还在
if [ -d "$PULL/head" ]; then
  MAC_MANIFEST=$(cd "$PULL/head" && find . -type f | sort | xargs shasum -a 256 | shasum -a 256 | awk '{print $1}')
  if [ "$MAC_MANIFEST" != "$NODE_SHA" ]; then
    echo "ABORT: manifest mismatch mac=$MAC_MANIFEST node=$NODE_SHA; node copy intact at \$RH; stop, report the coordinator"
    exit 3
  fi
  echo "manifest verified: node receipts safely pulled"
  # 步骤四：只在核对通过后，清节点侧（$RH 与 ~/spark-167-parked 一并，账本第 4 条约束 4）
  ssh sparkeb1a 'rm -rf ~/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head ~/spark-167-parked' </dev/null; echo "node receipts rm rc=$?"
else
  echo "pull skipped branch: nothing node-side to clean"
fi
```

期望：步骤一回执末行是清单哈希 `<64 位>  -`（unpark 行与 parked 三文件的 shasum 行在其上）；`manifest verified:
node receipts safely pulled` + `node receipts rm rc=0`，或 skip 分支两行。`exit 3`：停，报协调员——节点侧 `$RH` 原件未动，
不要重试拉回以外的任何动作。

7.1 起恢复块**不含** `rm -rf "$RH"`：`$RH` 已在 7.0 步骤四（核对通过分支）清掉；恢复块的四节点 `dirty=0`
门因此干净。7.0 失败（exit 3）时 `$RH` 原件仍在节点上，恢复被拦在拉回核对这一步。

```sh
ssh sparkeb1a "PROD_SHA=$(sed -n 's/^prod_sha=//p' /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-prod-sha.txt) bash -s" <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/7-restore.txt
set -e
[ "${#PROD_SHA}" = 40 ] || { echo "ABORT: PROD_SHA not forwarded" >&2; exit 3; }
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
docker inspect spark-ds41f --format '{{.State.Running}}' 2>/dev/null | grep -q true && { ./bin/spark --cluster-config experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"; } || echo "candidate already stopped"
# $RH 已在 7.0 步骤四（清单核对通过的分支）清掉；恢复块不再 rm——未跟踪回执若仍在，
# 说明 7.0 没跑或没核对过，下面 dirty=0 门会拦住它
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git checkout -q --detach $PROD_SHA; git update-ref -d refs/heads/site/600k-c19 2>/dev/null || true; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'docker rm -f spark-ds41f >/dev/null 2>&1 || true' </dev/null
done
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "start rc=$?"
sleep 45
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) image=$(docker inspect spark-ds41f --format "{{.Config.Image}} {{.Image}}" 2>/dev/null) profile=$(docker inspect spark-ds41f --format "{{index .Config.Labels \"spark.cluster-config\"}}" 2>/dev/null) running=$(docker inspect spark-ds41f --format "{{.State.Running}}" 2>/dev/null)"; echo "reused=$(docker logs spark-ds41f 2>&1 | grep -c "reused=True")"' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"'
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; echo "doctor-live rc=$?"
EOF
```

期望：首行断言已过（`PROD_SHA` 经 opener 从 1.3c 验过的本机回执 `1-prod-sha.txt` 逐字取出、Mac 侧展开后转发；
没送到就 `ABORT: PROD_SHA not forwarded`、exit 3——不许空参 `checkout --detach`）。四节点 HEAD=`PROD_SHA`、`dirty=0`；容器镜像 `spark-ds41f:copy31-image-1` 且四节点同一个 image id；profile
`config/cluster.json`；`running=true`；Engram `reused=8`；health 200、root 1214；`doctor-live rc=0`。
**四节点身份核验全过之后才动 hold**（第 8 节）。任何一项不符：escalation 报协调员，不自行改。

## 8. 收尾（恢复之后）

- hold：`HOLD_END=keep` 时改写 `~/spark-hold.json` 的 rule/note 说明生产已恢复、窗口关闭（保留心跳进程）；`HOLD_END=remove`
  时先停 `hold.py`（先 `pgrep -f "[h]old.py"` 取 PID、按 PID `kill`；kill 循环的 echo 文本不得含 "hold.py" 字样——
  pgrep 会匹配循环自身的 zsh，块死在 rm 前，账本第 7 条、回执 `8-hold-remove.txt`），再删除 `~/spark-hold.json`。
- 取回证据：7.0 已把 `$RH` 整树拉到 `/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/head-pull/`；由协调员决定哪些进仓库
  （放 `experiments/2026-12-27-600k-c19/receipts/`，`.log` 改名 `.log.txt`）。`$RH` 本身已在第 7 节随恢复清掉，节点 `~/` 与检出都不留痕。
- 记下 `dsv41-watchdog.service` 状态，汇报里带四节点的最终状态。

## 9. 预先授权（哪些不需要中途停下）

- 第 1 节全部只读预检、1.4 打 bundle、2.2 写 hold、3.x 经 git bundle 中继并检出 `WINDOW_SHA`。
- 第 4.0 节 clean-repo 门与 park（任务书自带块，执行账本第 4 条四约束）；第 4.1 节从候选臂 `cluster start --replace --change-shape --apply`（§0 的裁定：唯一带旗的一行）；第 5 节五项测量（5.6 含 refill 与饱和门）；第 6 节的冷却等待；第 7 节恢复生产（不带旗，含 7.0 的证 parked/unpark/清单取证）；第 8 节收尾（按 `HOLD_END`）。
- 未列出的写操作（改文件、commit、push、sync、删 `.packed`、改配置、start/kill/rm 非本窗口容器）都不授权；遇到一律停下问协调员。

## 10. sudo 表

本窗口**没有 sudo 命令**。若某个需 sudo 的动作被派工提到，降级为不带 sudo 并报告；若工具因权限失败，停下问协调员，
不自行加 sudo。

## 11. 时间表（分钟；硬线默认 `WINDOW_HARD_MIN=180`，可调）

| 节 | 步骤 | 预计分钟 | 超时线 | 累计 |
| --- | --- | ---: | --- | ---: |
| 1 | 预检与打包 | 4 | — | 4 |
| 2 | hold 与停产 | 1 | 12 轮在途门 | 5 |
| 3 | 中继与检出 | 1 | — | 6 |
| 4.1 | 冷启动（等待上限 900 秒字面） | 15 | 900 s 等待上限，1800 s 绝对线 | 21 |
| 4.2/4.2b | 启动门 + 自证 | 2 | — | 23 |
| 5.1 | c19 步长（3 x 120 s + 填充） | 12 | — | 35 |
| 5.2 | 600k 单请求 | 6 | — | 41 |
| 5.3 | 19 x 600k 内存 + KV 占用 | 12 | — | 53 |
| 5.4 | 确定性六次 | 11 | — | 62 |
| 5.5 | 32K 预填 x3 | 5 | — | 67 |
| 5.6 | 第 20 个请求排队探测 | 4 | — | 71 |
| 7-8 | 恢复生产与收尾 | 12 | — | 79 |

预计全程 83 分钟（1h23m）；硬线 180 分钟。到硬线或任一 "开始前 left<40" 规则触发，跳到第 7 节。

## 12. 只有窗口能答

- 19 流步长（per-request 与 counter 两口径）相对 88.5-130.5（12-01 口径）与 A' 实测 71.5-75.9 @ c12 的位置；
  捕集 23 行（追加 104/112/114）vs 20 行的图形开销差多少。
- 600k 提示词的真实 token 数、TTFT、预填吞吐；是否成功返回（无记录可比，第一次实测）。
- 19 x 600k 满载下四节点的 `MemAvailable` 最小值与 cgroup 峰值（A' 实测 12 路净空最低 16.06 GiB；19 路的余量此测量给出
实测边界），以及 KV 池占用峰值轨迹：**19 路是否同时持满 600k（`gpu_cache_usage_perc` 是否贴到 1.0）**。
- sizing overlay 的确定性是否逐位不变（六个 hash vs 12-15 记录）；阈值 16270 下 32K 预填对 9,322 ±5% 的偏差方向。
- 满载时第 20 个 600k 请求的排队行为：waiting 是否到 1、queue_time 多长、是否被拒（容量账的 4,073 块余量
  vs 在填 3,810 块的预期是「能进但要等」——这是只有窗口能答的）。

## 13. 回执落盘

- 本机 `/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、`2-watchdog`、
  `2-hold`、`2-stop`、`3-relay`、`4-0-park`、`4-1-boot`、`4-2-bootgate`、`4-2b-sanity`、`5-1-c19`、`5-2-600k`、`5-3-mem`、`5-4-det`、`5-5-prefill`、`5-6-queue`（含 sat/drain 行）、
  `head-manifest-node`（含 unpark 行）、`7-pull`、`7-restore`。
- 头节点 `$RH`（检出内，恢复时已拉回 `/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/head-pull/` 并清掉）：`hash-env.sh`、`hold.py`、`nodes-head.txt`、`prod-sha.txt`、`hb.log`、`c19-step.json`、`queue-20.json`、`probe-600k.json`、`mem-600k.json`、
  `prefill32k.json`、`det/{lp1,lp2,txt1,txt2,r6g_lp,r6g_txt}.txt`、`queue-20.attempt1.json`、`refill/mem-600k.json`（5.6 refill 一跑）、`new-receipts/`（取回后进仓库的那份）。
