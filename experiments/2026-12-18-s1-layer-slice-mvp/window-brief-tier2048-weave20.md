# 窗口任务书：S1 档位 2048 + 切点 20 组合探针（spark-eb1a；overlay，无镜像构建，只探针不升）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-18-s1-layer-slice-mvp/`。模型行：
`--agent omp --model local1api/deepseek-chat --effort high`。结构沿用 `window-brief-multicut.md`
（多切点准备记录，不改）与 `window-brief.md`（1–5 轮记录，不改）。

**跑什么**：生产是 `spark-ds41f:copy31-image-1`（vLLM 0001..0876，748 补丁；1214 权重；`config/cluster.json` 的
`tp4-switched-eb1a`，七个 copy31 开关全开，`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`，阈值 16,288）。本窗口把 0883 的
切点 20 weave（默认关，env `SPARK_DS41F_PREFILL_LAYER_SLICES=20`，默认切点 20；代码 overlay 为当前锁定的 0883+0884 树，
不设 `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS` 即 0883 切点 20 行为）与调度器档位
`SPARK_DS41F_PREFILL_CHUNK_TIER`（8192 / 2048）组合，量两件事：
- **(A) weave 的收益**：同档位下，切点 20 的 weave 开/关，解码请求的最长等待差多少；
- **(B) 档位的代价**：2048 vs 8192，整块 wall 与最长提示词的 wall 差多少（12-17 量过最长提示词 +55%，但那是无 weave 的档位 A/B）。
协调员的估算（2048 行主片 ~200 ms、尾片 ~10 ms，最长等待 ~200 ms 与多切点 N=4 的 248 ms 相当）**没有实测**；
2048 行块在 weave 路径上未跑过。本窗口就是去量它。窗口顺序让同档位的开/关相邻，档位间从生产值 8192 开始：
`tier8192-noweave` → `tier8192-weave20` → `tier2048-noweave` → `tier2048-weave20`。

本窗口**不建镜像、不 promotion、不 push、不碰权重**：用 dev 臂 + bind-mount 把 overlay 文件挂进生产镜像
（`/opt/spark-ds41f/candidate/vllm` 在镜像 PYTHONPATH 最前）。臂（都继承现有 noe1 臂的 13 个 overlay 挂载与
`SPARK_DS41F_WEAVE_PROBE_E1=0`，并显式设置只读钩子 `SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1`）：

| 臂 | 配置文件 | 镜像 | tier | weave | 用途 |
| --- | --- | --- | --- | --- | --- |
| `tier8192-noweave` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier8192-noweave-dev.json` | `spark-ds41f:copy31-image-1` | 8192（生产值显式写出） | 关（unset `SPARK_DS41F_PREFILL_LAYER_SLICES`） | 对照：8192 的块 wall 与 greedy 基线 |
| `tier8192-weave20` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier8192-weave20-dev.json` | `spark-ds41f:copy31-image-1` | 8192 | 开（继承 `SPARK_DS41F_PREFILL_LAYER_SLICES=20`，无 CUTS） | (A) 8192 档的 weave 收益——第 5 轮已有 8192 片级数据，这里是同日对照 |
| `tier2048-noweave` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier2048-noweave-dev.json` | `spark-ds41f:copy31-image-1` | 2048 | 关（unset `SPARK_DS41F_PREFILL_LAYER_SLICES`） | 对照：2048 的块 wall（B 的分母）+ greedy 基线 |
| `tier2048-weave20` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier2048-weave20-dev.json` | `spark-ds41f:copy31-image-1` | 2048 | 开（同 8192 weave 臂） | **本窗口的主角** |

四个臂都继承 13 个 overlay bind-mount（`probe_screen/` 5 个 + `screen/` 8 个）、`SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`、
`SPARK_DS41F_WEAVE_PROBE_E1=0`、`VLLM_SERVER_DEV_MODE=1`，并加 `SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1` 与显式
`SPARK_DS41F_PREFILL_CHUNK_TIER`。`tp4-switched-s1-weave-noe1-dev.json` 是基臂（继承来源，不改）。
**不要用带 E1 的臂跑长提示词**：第 5 轮已证 E1 参考前向在 8192 行块崩，属探针自身问题；本窗口全部臂继承
`SPARK_DS41F_WEAVE_PROBE_E1=0`，不做 8192 行逐位 E1 对照。
2048 合法：`evidence-sched.md`（0873 `_resolve_decode_paced_chunk_tier`）的合法集合是 2,048 的正整数倍且不超过阈值 16,288，
即 {2048, 4096, 6144, 8192, 10240, 12288, 14336}；2048 是其中最小档。

**分支与启动**：Boot 1 `tier8192-noweave` → Boot 2 `tier8192-weave20` → Boot 3 `tier2048-noweave` →
Boot 4 `tier2048-weave20` → 报告（§5.6）→ 恢复（§6）→ 收尾（§7）。
- **正常分支**：四次启动门全过、四份驱动 rc=0/ok、`weave_tier_report.py` 打印 `weave tier report: PASS`
  （每个档位 weave 臂与同档位 noweave 臂 greedy 逐请求相同；四行表 + decoder 端到端计时）→ 恢复生产（第 6 节）→ 收尾（第 7 节）→ 汇报。
- **失败分支（任一 boot 崩）**：任一启动门非 0、驱动 rc 非 0/`ok=false`/长提示词 token 不在 16000..40000、引擎死亡、
  容器退出或探针 JSONL 缺失 → **先 §5.5 失败取证**（如引擎失败/容器还在）→ **STOP-AND-ASK 协调员**（escalation）：
  按顺序继续后续 boot 还是直接 §6 恢复，由协调员裁定；不得自行选择。收到裁定后照办。
- **报告负结果**：四臂都跑完但 §5.6 报告 rc≠0（含 greedy 不一致这一硬门或构件缺失）→ 必要时 §5.5 取证 → 第 6 节恢复生产
  → 汇报负结果（没有后续 boot）。
- **STOP（不恢复，escalation 等裁定）**：预检任何一项与预期不符或 hold 归属不明；`boot-arm-tier.sh` 报的 ABORT；
  收到配额码 1310/1308（立即停，记录重置时间与已完成步骤）。

**派工前提**（给协调员读；缺一条不派工）：分支 `aotsukiqx/s1-layer-slice-mvp` 已推到 fork，`WINDOW_SHA` 是它的
完整 40 位；执行前由协调员确认 hold 在；业主给定 `WINDOW_HARD_MIN` 与 `HOLD_END`。本窗口**没有 sudo**。

**节点与别名**：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（`spark-a89f`，rank 1）、
`spark2fe7`（`spark-2fe7`，rank 2）、`spark141e`（`spark-141e`，rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`；
头节点循环主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`；每节点检出 `~/nvmodels/spark-ds41f`，容器名
`spark-ds41f`，API 在头节点 8000 端口。

**留痕**两处，同名不同机：本机 `~/rt1218t/` 接收每个 `ssh … | tee ~/rt1218t/N-名字.txt`（`tee` 在本机执行）；头节点
`~/rt1218t/` 放启动回执、驱动输出、收集的探针 JSONL、报告。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒。
头节点登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（**外层 ssh 不加 `-n`**）；远端循环里的 ssh
加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段里每条 `./bin/spark …`、`python3 …`、`bash …`、远端 `ssh -n` 都以 `</dev/null`
结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否结束只看它的 rc 行，不看 pgrep**。

## 0. 硬规则

- 不改补丁、不改节点检出里的任何文件、不 `git commit`、不向 `origin` 或 `fork` push、不 `cluster sync`、不
  `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`、不直接 `docker build`。
- **绝不探测 `POST /collective_rpc`**；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停（STOP）。
- 只允许清空/重建节点缓存目录 `~/nvmodels/spark-ds41f/cache/weave-probe`（探针 JSONL 输出，git-ignored cache）；
  清理由运行中容器内 `docker exec spark-ds41f rm -rf /cache/weave-probe` 完成（宿主 rm 会遇 root 属主失败）。
- **取证优先**：启动门非 0、驱动 rc 非 0、`ok=false`、引擎死亡（`EngineDeadError`/HTTP 500/`CUDA error`/容器退出）时，
  **在 §6 `cluster stop` 之前**先跑 §5.5 失败取证（四节点容器日志与 `/tmp` 只在旧容器存在时可读）。
- **即停并恢复/询问**（任一条成立）：
  1. 预检硬期望不符（先问协调员，不自行修复）——hold 归属这类歧义按 STOP；
  2. 任一次 `boot-arm-tier.sh` 退出非 0（启动门失败），或启动日志出现 `KernelNotPreparedError`，或引擎死亡
     → §5.5 取证 → **STOP-AND-ASK** 协调员（继续或恢复）；
  3. `weave_tier_driver.py` rc 非 0，或响应里有 `ok=false`，或长提示词 `prompt_tokens` 不在 16000..40000
     → §5.5 取证 → **STOP-AND-ASK** 协调员；
  4. 探针 JSONL 缺失/空：noweave 臂缺 `e3_prefill_wall` 的档位行数块（rows == 8192 或 2048），weave 臂缺
     `e3_steps`、`e3_layers`、`e4_sequence`、`e2_decode_substep` 中任一或没有 `e3_phases` 的 `e1_skipped`
     → §5.5 取证 → **STOP-AND-ASK** 协调员；
  5. `weave_tier_report.py` rc 非 0（含 greedy 不一致这一硬门）→ 按报告负结果走第 6 节恢复并汇报；
  6. 任何一步超过第 10 节表里的超时线；
  7. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 6 节，或任一步开始前 `left = WINDOW_HARD_MIN - 已用分钟 < 25` 就不再发新启动，跳到第 6 节。
- **配额码 1310 / 1308**：立即停，不重试，报告重置时间和已完成步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
export WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/s1-layer-slice-mvp 的 tip}"
export WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-120}"
export HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后先停心跳再撤除 hold）}"
mkdir -p ~/rt1218t
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee ~/rt1218t/0-dispatch.txt
```

## 1. 准备与只读预检（T+0 到 T+6，预计 6 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1218t/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1218t/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：STOP，问协调员，不往下走。

### 1.3 只读预检（生产在跑，before any request）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/1-precheck.txt
set -e
date -u +%FT%TZ
[ -e ~/spark-hold.json ] && cat ~/spark-hold.json || echo "NO HOLD"
echo "health $(curl -s -o /dev/null -w '%{http_code}' localhost:8000/health)"
MODELS=$(curl -sf --max-time 10 localhost:8000/v1/models </dev/null)
echo "models_root=$(printf '%s' "$MODELS" | python3 -c 'import json,sys; print(json.loads(sys.argv[1])["data"][0]["root"])' "$MODELS" </dev/null)"
echo "weave_probe_cache=$(test -e ~/nvmodels/spark-ds41f/cache/weave-probe && echo present || echo absent)"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"; docker inspect spark-ds41f --format 'image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}} running {{.State.Running}}'; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -cE '^SPARK_DS41F_PREFILL_LAYER_SLICES=|^SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=|^SPARK_DS41F_WEAVE_PROBE_DIR=|^VLLM_SERVER_DEV_MODE=' | sed 's/^/weave_dev_env_lines=/'; docker logs spark-ds41f 2>&1 | grep -c 'reused=True' | sed 's/^/engram_reused_lines=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | grep -c 'written_bytes=0 ' | sed 's/^/engram_written_zero_lines=/'" </dev/null
done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'systemctl --user is-active dsv41-watchdog.service 2>/dev/null || echo inactive' </dev/null | sed "s/^/$n watchdog=/"
done
EOF
```

期望：`health 200`；`models_root=/hub/DeepSeek-V4.1-Flash-1214`；`weave_probe_cache=absent`（若有残留：停，问协调员）；
四节点 `dirty=0`、`image spark-ds41f:copy31-image-1` 四节点同一个 id、`profile config/cluster.json`、`running true`；
`weave_dev_env_lines=0`；`engram_reused_lines` 每节点 2 行（共 8）；`engram_written_zero_lines` 每节点 2 行（共 8）。
`NO HOLD` 属预期（开工前 hold 不在），按 §2.2 新建。任何一项不符：预检事实不符走第 6 节恢复并汇报；hold 归属/无法判定的歧义 STOP 问协调员。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null
done | tee ~/rt1218t/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1218t/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1218t/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a "$SHA" </dev/null || { echo "ABORT: production HEAD $SHA is not a descendant of 5fce41e4b"; exit 5; }
echo "$SHA" > ~/rt1218t/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，最后一行 `prod_sha=<40 位>`。退出 3/4/5：停，问协调员。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

```sh
E=experiments/2026-12-18-s1-layer-slice-mvp
pack_window_commit() {
  git fetch fork +aotsukiqx/s1-layer-slice-mvp:refs/s1-tier2048/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/s1-tier2048/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/s1-tier2048/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a refs/s1-tier2048/head || { git update-ref -d refs/s1-tier2048/head; echo "the relay tip does not descend from 5fce41e4b"; return 1; }
  echo "commits over 5fce41e4b: $(git rev-list --count 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/s1-tier2048/head)"
  git bundle create /tmp/s1-tier2048.bundle 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/s1-tier2048/head || { git update-ref -d refs/s1-tier2048/head; return 1; }
  git update-ref -d refs/s1-tier2048/head
  bundle_head=$(git bundle list-heads /tmp/s1-tier2048.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_LOCK=$(git show "$WINDOW_SHA:$E/upstreams.lock.json" | shasum -a 256 | cut -c1-64)
  H_SRC=$(git show "$WINDOW_SHA:$E/source.json" | shasum -a 256 | cut -c1-64)
  H_SERIES=$(git show "$WINDOW_SHA:$E/vllm/series" | shasum -a 256 | cut -c1-64)
  H_PATCH3=$(git show "$WINDOW_SHA:$E/vllm/0883-prefill-layer-weave-cut20.patch" | shasum -a 256 | cut -c1-64)
  H_PATCH4=$(git show "$WINDOW_SHA:$E/vllm/0884-prefill-layer-weave-cuts.patch" | shasum -a 256 | cut -c1-64)
  H_DRIVER=$(git show "$WINDOW_SHA:$E/scripts/weave_tier_driver.py" | shasum -a 256 | cut -c1-64)
  H_REPORT=$(git show "$WINDOW_SHA:$E/scripts/weave_tier_report.py" | shasum -a 256 | cut -c1-64)
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm-tier.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate-tier.sh" | shasum -a 256 | cut -c1-64)
  H_A8192NW=$(git show "$WINDOW_SHA:$E/tp4-switched-tier8192-noweave-dev.json" | shasum -a 256 | cut -c1-64)
  H_A8192W=$(git show "$WINDOW_SHA:$E/tp4-switched-tier8192-weave20-dev.json" | shasum -a 256 | cut -c1-64)
  H_A2048NW=$(git show "$WINDOW_SHA:$E/tp4-switched-tier2048-noweave-dev.json" | shasum -a 256 | cut -c1-64)
  H_A2048W=$(git show "$WINDOW_SHA:$E/tp4-switched-tier2048-weave20-dev.json" | shasum -a 256 | cut -c1-64)
  H_PROBE_MODEL=$(git show "$WINDOW_SHA:$E/probe_screen/model.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_PREFILL=$(git show "$WINDOW_SHA:$E/probe_screen/prefill_weave.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_WEAVE=$(git show "$WINDOW_SHA:$E/probe_screen/weave_probe.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_CORE=$(git show "$WINDOW_SHA:$E/probe_screen/core.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_RUNNER=$(git show "$WINDOW_SHA:$E/probe_screen/model_runner.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_MODELSTATE=$(git show "$WINDOW_SHA:$E/screen/model_state.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_OUTPUT=$(git show "$WINDOW_SHA:$E/screen/output.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_SCHED=$(git show "$WINDOW_SHA:$E/screen/scheduler.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_ABSTRACT=$(git show "$WINDOW_SHA:$E/screen/abstract.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_MULTIPROC=$(git show "$WINDOW_SHA:$E/screen/multiproc_executor.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_UNIPROC=$(git show "$WINDOW_SHA:$E/screen/uniproc_executor.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_GPUWORKER=$(git show "$WINDOW_SHA:$E/screen/gpu_worker.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_WORKERBASE=$(git show "$WINDOW_SHA:$E/screen/worker_base.py" | shasum -a 256 | cut -c1-64)
  case "$H_LOCK $H_SRC $H_SERIES $H_PATCH3 $H_PATCH4 $H_DRIVER $H_REPORT $H_BOOT $H_GATE $H_A8192NW $H_A8192W $H_A2048NW $H_A2048W $H_PROBE_MODEL $H_PROBE_PREFILL $H_PROBE_WEAVE $H_PROBE_CORE $H_PROBE_RUNNER $H_SCREEN_MODELSTATE $H_SCREEN_OUTPUT $H_SCREEN_SCHED $H_SCREEN_ABSTRACT $H_SCREEN_MULTIPROC $H_SCREEN_UNIPROC $H_SCREEN_GPUWORKER $H_SCREEN_WORKERBASE" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_LOCK" = 0cf818f13dabb943d7ef6f66dc70477b81892398f82d13e062d7af8fe16c0c49 ] || { echo "lock drift ($H_LOCK)"; return 1; }
  [ "$H_SRC" = 33a9f9066a6532688d4e97a379ebefb842c16c3b6e81f7a806c1a06d75215e03 ] || { echo "source manifest drift ($H_SRC)"; return 1; }
  [ "$H_SERIES" = 906d5629468ba669d8e19523da84b4e3e3cdac12870cb62d9ca16c4abe20f2a3 ] || { echo "series drift ($H_SERIES)"; return 1; }
  [ "$H_PATCH3" = 825c49039a57fe8b07df83aa07a40a71c2e3c9bba483be1bdddeaaef85df9237 ] || { echo "0883 patch drift ($H_PATCH3)"; return 1; }
  [ "$H_PATCH4" = 15bfc5372e1394e001523afef0485511e8692e64258581c02fbf1855e5c87c7e ] || { echo "0884 patch drift ($H_PATCH4)"; return 1; }
  [ "$H_DRIVER" = b1eee1f8a78b7e2d8a2e74d3f1ce1c531911b38406c5bbad4179210de36cb838 ] || { echo "tier driver drift ($H_DRIVER)"; return 1; }
  [ "$H_REPORT" = b31fac34ff17e1dd06902103df3b618ba625292dd99bf3471d7ecd1a9341a434 ] || { echo "tier report drift ($H_REPORT)"; return 1; }
  [ "$H_BOOT" = 8f5690d7a9fb67720c5dfb1f9a3c9b8f79fcf44c6963350704255a21bf9f6bd3 ] || { echo "boot-arm-tier drift ($H_BOOT)"; return 1; }
  [ "$H_GATE" = 862943312d042f7ebe2f0774505a7932bca24364b72c5eb3699cb27c17fd2e34 ] || { echo "boot-gate-tier drift ($H_GATE)"; return 1; }
  [ "$H_A8192NW" = 1840876862f885e2e8102cd0f457ce0e81e5be839faba2b5bf038a2d31cfc019 ] || { echo "tier8192-noweave arm drift ($H_A8192NW)"; return 1; }
  [ "$H_A8192W" = 2abd24e67d8f809607fdeb9dcee68f64aa9943eeea7063191765e14c9df89948 ] || { echo "tier8192-weave20 arm drift ($H_A8192W)"; return 1; }
  [ "$H_A2048NW" = 3909f5c5eaa7e7a01e53ca257887199536da626f6e1cbb56b1f12105d66b51ac ] || { echo "tier2048-noweave arm drift ($H_A2048NW)"; return 1; }
  [ "$H_A2048W" = 2f8c124378b9f72558129537c6a21cd8ac618feb481fa5f245a36e53ad459f8d ] || { echo "tier2048-weave20 arm drift ($H_A2048W)"; return 1; }
  [ "$H_PROBE_MODEL" = abc9dd3f004359a00a6c3c11cb07ba10962348201ba64ddb9dc737412663425a ] || { echo "probe model drift ($H_PROBE_MODEL)"; return 1; }
  [ "$H_PROBE_PREFILL" = 5784ecc739189b9b7942c63f80124531b144d905af60019a0640e86959757cda ] || { echo "probe prefill drift ($H_PROBE_PREFILL)"; return 1; }
  [ "$H_PROBE_WEAVE" = 1208a135fe4e778cbad687c0d7d882dac2ae30dc8234b4c42d607456ebb5797b ] || { echo "probe weave drift ($H_PROBE_WEAVE)"; return 1; }
  [ "$H_PROBE_CORE" = 979783c9f5281155ca7700f2766a7dd91c83af608382ec2807e1336ebf0173ec ] || { echo "probe core drift ($H_PROBE_CORE)"; return 1; }
  [ "$H_PROBE_RUNNER" = bfae2289581804752a1d76ba65347132c9ae9c313e1ccfcc75315c288843e73c ] || { echo "probe runner drift ($H_PROBE_RUNNER)"; return 1; }
  [ "$H_SCREEN_MODELSTATE" = 5425e18afe229cd2f28ec7ba82f9191707a9f1351e40069f1e3d2cdf20b0c232 ] || { echo "screen model_state drift ($H_SCREEN_MODELSTATE)"; return 1; }
  [ "$H_SCREEN_OUTPUT" = 51c00c5c0c042241225edcbf59812870d570615b4445f4278ffae1c362e9a35f ] || { echo "screen output drift ($H_SCREEN_OUTPUT)"; return 1; }
  [ "$H_SCREEN_SCHED" = 187540fdf631131541b0754d40ff569069586f7157b0eb5285fffc7e0194f6a8 ] || { echo "screen scheduler drift ($H_SCREEN_SCHED)"; return 1; }
  [ "$H_SCREEN_ABSTRACT" = 932c991f6fdc88c5eaff2ebcbd18811708d6545be3e29f2e92a395bd1274c980 ] || { echo "screen abstract drift ($H_SCREEN_ABSTRACT)"; return 1; }
  [ "$H_SCREEN_MULTIPROC" = 50a3f3c426c2db1941bac16cc616cf92ecf5f5e1310f29940883fd1c50e8ecec ] || { echo "screen multiproc drift ($H_SCREEN_MULTIPROC)"; return 1; }
  [ "$H_SCREEN_UNIPROC" = fe73729394c26e9311fe288c361b336b2e3fbd802f06baa5ec4f481f876bd7c9 ] || { echo "screen uniproc drift ($H_SCREEN_UNIPROC)"; return 1; }
  [ "$H_SCREEN_GPUWORKER" = e48a1e0efbd7389d5e8aa19a328c9d8300d60d60403a71050697eb9b946d4e5c ] || { echo "screen gpu_worker drift ($H_SCREEN_GPUWORKER)"; return 1; }
  [ "$H_SCREEN_WORKERBASE" = 2de2d7b0b354b6a84626d734d1221625d824677415fd35dc8673e022ce246c36 ] || { echo "screen worker_base drift ($H_SCREEN_WORKERBASE)"; return 1; }
  H_MANIFEST=$(printf '%s\n' "$H_LOCK" "$H_SRC" "$H_SERIES" "$H_PATCH3" "$H_PATCH4" "$H_DRIVER" "$H_REPORT" "$H_BOOT" "$H_GATE" "$H_A8192NW" "$H_A8192W" "$H_A2048NW" "$H_A2048W" "$H_PROBE_MODEL" "$H_PROBE_PREFILL" "$H_PROBE_WEAVE" "$H_PROBE_CORE" "$H_PROBE_RUNNER" "$H_SCREEN_MODELSTATE" "$H_SCREEN_OUTPUT" "$H_SCREEN_SCHED" "$H_SCREEN_ABSTRACT" "$H_SCREEN_MULTIPROC" "$H_SCREEN_UNIPROC" "$H_SCREEN_GPUWORKER" "$H_SCREEN_WORKERBASE" | paste -sd' ' -)
  { echo "bundle_head=$bundle_head"; for k in LOCK SRC SERIES PATCH3 PATCH4 DRIVER REPORT BOOT GATE A8192NW A8192W A2048NW A2048W PROBE_MODEL PROBE_PREFILL PROBE_WEAVE PROBE_CORE PROBE_RUNNER SCREEN_MODELSTATE SCREEN_OUTPUT SCREEN_SCHED SCREEN_ABSTRACT SCREEN_MULTIPROC SCREEN_UNIPROC SCREEN_GPUWORKER SCREEN_WORKERBASE; do eval "echo H_$k=\$H_$k"; done; echo "H_MANIFEST=$H_MANIFEST"; } | tee ~/rt1218t/1-relay-local.txt
}
pack_window_commit
```

期望：`bundle_head=$WINDOW_SHA`，26 行 `H_*=…` 与写死值相同，另有一行 `H_MANIFEST=<空格分隔的 26 个 sha256>`。
返回 1：停，问协调员，不往下走。

## 2. hold 与停产（T+6 到 T+11，预计 5 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1218t/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**开工前 hold 不在（派工预裁定）；看到 `NO HOLD` 属预期，按本节新建 hold。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。
已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/2-hold.txt
set -e
mkdir -p ~/rt1218t
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the S1 tier-2048 x cut-20 weave GPU probe window (overlay on image spark-ds41f:copy31-image-1, arms experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier{8192,2048}-{noweave,weave20}-dev.json, 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-18-s1-layer-slice-mvp/window-brief-tier2048-weave20.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the S1 tier-2048 x cut-20 weave GPU probe window (overlay on image spark-ds41f:copy31-image-1, arms experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier{8192,2048}-{noweave,weave20}-dev.json, 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-18-s1-layer-slice-mvp/window-brief-tier2048-weave20.md; owner opened the window"
}
JSON
cat > ~/rt1218t/hold.py <<'PY'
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
: > ~/rt1218t/hb.log
nohup python3 ~/rt1218t/hold.py >> ~/rt1218t/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都按
`unknown` 处理，最多等 2 分钟（12 次）。**按 §8 预先授权：120 秒排不空（或仍 unknown）就继续停产并记录 `in_flight`
值与轮次**（不中止）；生产若在预检之后、这一步之前已经停了：不跑在途门，也不跑 `cluster stop`，打印
`production already stopped before 2.3`，用 `task-update` 报告，继续第 3 步。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/2-stop.txt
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
  METRICS=$(curl -sf --max-time 10 localhost:8000/metrics </dev/null) || { echo "poll $i: metrics unreachable (curl rc=$?)"; METRICS=""; }
  INFLIGHT=$(printf '%s\n' "$METRICS" | awk '/^vllm:num_requests_(running|waiting)[{ ]/ {n++; s+=$NF} END {print (n >= 2) ? int(s+0) : "unknown"}')
  echo "poll $i: in_flight=$INFLIGHT"
  if [ "$INFLIGHT" = "0" ]; then break; fi
  sleep 10
done
if [ "$INFLIGHT" != "0" ]; then
  echo "in_flight=$INFLIGHT after 120s; continuing stop per pre-authorization (recorded)"
fi
./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done
EOF
```

期望：`poll 1: in_flight=0`（或 12 轮后打印 `in_flight=... after 120s; continuing stop per pre-authorization (recorded)`），
`stop rc=0`；四节点 `containers=0 apps=0`。若 `cluster stop` 自身 rc 非 0：escalation 问协调员。

## 3. 中继窗口提交到四个节点（T+11 到 T+15，预计 4 分钟）

bundle 已在 1.4 做好（`/tmp/s1-tier2048.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/s1-tier2048.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/s1-tier2048.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/s1-tier2048.bundle sparkeb1a:/tmp/s1-tier2048.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

### 3.2 头节点分发、四节点检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_MANIFEST='$H_MANIFEST' bash -s" <<'EOF' | tee ~/rt1218t/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/s1-tier2048.bundle $n:/tmp/s1-tier2048.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  line=$(ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/s1-tier2048.bundle >/dev/null; git fetch -q /tmp/s1-tier2048.bundle '+refs/s1-tier2048/head:refs/heads/site/s1-tier2048'; git checkout -q --detach $WINDOW_SHA; E=experiments/2026-12-18-s1-layer-slice-mvp; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') hashes=\$(sha256sum \$E/upstreams.lock.json \$E/source.json \$E/vllm/series \$E/vllm/0883-prefill-layer-weave-cut20.patch \$E/vllm/0884-prefill-layer-weave-cuts.patch \$E/scripts/weave_tier_driver.py \$E/scripts/weave_tier_report.py \$E/scripts/boot-arm-tier.sh \$E/scripts/boot-gate-tier.sh \$E/tp4-switched-tier8192-noweave-dev.json \$E/tp4-switched-tier8192-weave20-dev.json \$E/tp4-switched-tier2048-noweave-dev.json \$E/tp4-switched-tier2048-weave20-dev.json \$E/probe_screen/model.py \$E/probe_screen/prefill_weave.py \$E/probe_screen/weave_probe.py \$E/probe_screen/core.py \$E/probe_screen/model_runner.py \$E/screen/model_state.py \$E/screen/output.py \$E/screen/scheduler.py \$E/screen/abstract.py \$E/screen/multiproc_executor.py \$E/screen/uniproc_executor.py \$E/screen/gpu_worker.py \$E/screen/worker_base.py | awk '{printf \"%s%s\", (NR>1?\" \":\"\"), \$1}')\"" </dev/null)
  echo "$line"
  case "$line" in
    *" $WINDOW_SHA dirty=0 hashes=$H_MANIFEST") ;;
    *) echo "ABORT: node line does not match WINDOW_SHA/dirty=0/H_MANIFEST: $line"; exit 1 ;;
  esac
done
EOF
```

期望：四行，每行 `<hostname> $WINDOW_SHA dirty=0 hashes=$H_MANIFEST`，四行相同。对不上：停，问协调员。

## 4. dev 挂载（无镜像构建；T+15 到 T+18，预计 3 分钟）

本窗口不建镜像：四个臂都用 `container.mounts` 把 13 个 overlay 文件 bind-mount 到
`/opt/spark-ds41f/candidate/vllm/`（镜像 PYTHONPATH 第一项），生产镜像 `spark-ds41f:copy31-image-1` 不变。

### 4.1 头节点：离线 doctor 与 render 核对（不改节点）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/4-mount-check.txt
set -e
cd ~/nvmodels/spark-ds41f
E=experiments/2026-12-18-s1-layer-slice-mvp
for arm in tp4-switched-tier8192-noweave-dev.json tp4-switched-tier8192-weave20-dev.json tp4-switched-tier2048-noweave-dev.json tp4-switched-tier2048-weave20-dev.json; do
  python3 bin/spark --cluster-config $E/$arm doctor </dev/null; echo "doctor $arm rc=$?"
done
for label in tier8192-noweave tier8192-weave20 tier2048-noweave tier2048-weave20; do
  conf=$E/tp4-switched-$label-dev.json
  python3 bin/spark --cluster-config "$conf" render spark-eb1a </dev/null > /tmp/s1-tier-$label-render.txt
  echo "$label render_overlay_binds=$(tr ' ' '\n' < /tmp/s1-tier-$label-render.txt | grep -c ':/opt/spark-ds41f/candidate/vllm/') probe_sources=$(tr ' ' '\n' < /tmp/s1-tier-$label-render.txt | grep -c 'probe_screen/')"
  tr ' ' '\n' < /tmp/s1-tier-$label-render.txt | grep -E '^SPARK_DS41F_PREFILL_LAYER_|^SPARK_DS41F_WEAVE_PROBE_|^SPARK_DS41F_PREFILL_CHUNK_TIER=|^VLLM_SERVER_DEV_MODE=' | sort
done
echo "no_image_built=1"
EOF
```

期望：四个 doctor rc=0；四臂都 `render_overlay_binds=13`、`probe_sources=5`；四臂环境行都有
`SPARK_DS41F_PREFILL_CHUNK_TIER=`（8192 或 2048，与臂名一致）、`SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`、
`SPARK_DS41F_WEAVE_PROBE_E1=0`、`SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1`、`VLLM_SERVER_DEV_MODE=1`，且都无
`SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS`；两个 weave 臂另含 `SPARK_DS41F_PREFILL_LAYER_SLICES=20`，两个 noweave 臂**无**
`SPARK_DS41F_PREFILL_LAYER_SLICES`。不符：走第 6 节。

## 5. 探针（T+18 到 T+54，预计 36 分钟）

每次启动固定：`boot-arm-tier.sh`（启动门，约 3–4 分钟）→ 一次 `weave_tier_driver.py`（4 路 greedy 解码 240 token +
1.5 s 后一条 ~25,633 token 长提示词，与第 5 轮同一提示词集；约 10–40 s）。驱动在头节点运行，每次把
`~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl` 复制到 `~/rt1218t/probe/<label>/`（响应 JSON 由驱动直接写到同名目录）。
每个 boot 驱动块的 `python3 - <<'PY'` 校验响应 `ok`、`long_prompt_tokens` 在 16000..40000、decoder 的
`first_token_s` 与 `max_token_gap_ms` 存在；两个 weave 臂的 boot 还做**同档位 greedy 逐请求比较硬门**
（weave 输出必须与同档位 noweave 输出相同）。第 2–4 个 boot 前先用上一 boot 运行中的容器内 `rm` 清空探针缓存。

### 5.1 Boot 1：tier8192-noweave（8192 块 wall 与 greedy 基线）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-1-tier8192-noweave-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm-tier.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier8192-noweave-dev.json tier8192-noweave spark-ds41f:copy31-image-1 7 16288 1 8192 off </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；末行 `boot gate ok (tier8192-noweave)`；统计行含
`tier_env=8192 x4 threshold=16288 x4 batched=16384 x4 weave_env=none x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=0`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-1-tier8192-noweave-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218t/probe/tier8192-noweave
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_tier_driver.py ~/rt1218t/probe/tier8192-noweave/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218t/probe/tier8192-noweave/ 2>/dev/null || true
python3 - <<'PY'
import json, pathlib
base = pathlib.Path.home() / "rt1218t/probe/tier8192-noweave"
doc = json.load(open(base / "responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
decoders = [r for r in doc["results"] if r["id"].startswith("decoder-")]
timing_ok = all(isinstance(r.get("first_token_s"), (int, float)) and isinstance(r.get("max_token_gap_ms"), (int, float)) for r in decoders)
wall_path = base / "e3_prefill_wall.jsonl"
wall = [json.loads(line) for line in wall_path.read_text().splitlines() if line.strip()] if wall_path.is_file() else []
blocks = [row for row in wall if int(row.get("rows") or 0) == 8192]
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens} timing_ok={timing_ok} e3_prefill_wall_lines={len(wall)} tier8192_blocks={len(blocks)}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
assert timing_ok, "decoder timing fields missing"
assert blocks, "no 8192-row e3_prefill_wall blocks"
PY
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
echo "tier8192-noweave gate ok"
EOF
```

期望：`driver rc=0`；`responses_ok=True bad=[] long_prompt_tokens=25633 timing_ok=True`；`e3_prefill_wall` 含
8192 行 eager prefill 块（`tier8192_blocks=3` 期望）；`tier8192-noweave gate ok`。不符：先 §5.5 取证
（`FAIL_ARM=tier8192-noweave`），再 STOP-AND-ASK。

### 5.2 Boot 2：tier8192-weave20（切点 20 weave，8192 档）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-2-tier8192-weave20-boot.txt
docker exec spark-ds41f rm -rf /cache/weave-probe 2>/dev/null || true
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm-tier.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier8192-weave20-dev.json tier8192-weave20 spark-ds41f:copy31-image-1 7 16288 1 8192 on </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；`boot gate ok (tier8192-weave20)`；统计行
`tier_env=8192 x4 weave_env=20 x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-2-tier8192-weave20-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218t/probe/tier8192-weave20
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_tier_driver.py ~/rt1218t/probe/tier8192-weave20/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218t/probe/tier8192-weave20/ 2>/dev/null || true
python3 - <<'PY'
import json, pathlib
base = pathlib.Path.home() / "rt1218t/probe/tier8192-weave20"
control = pathlib.Path.home() / "rt1218t/probe/tier8192-noweave/responses.json"
doc = json.load(open(base / "responses.json"))
ref = json.load(open(control))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
decoders = [r for r in doc["results"] if r["id"].startswith("decoder-")]
timing_ok = all(isinstance(r.get("first_token_s"), (int, float)) and isinstance(r.get("max_token_gap_ms"), (int, float)) for r in decoders)
for name in ("e3_steps", "e3_layers", "e3_phases", "e4_sequence", "e2_decode_substep"):
    p = base / f"{name}.jsonl"
    lines = [line for line in p.read_text().splitlines() if line.strip()] if p.is_file() else []
    print(f"{name} lines={len(lines)}")
    assert lines, f"{name} missing"
phases = [json.loads(line) for line in (base / "e3_phases.jsonl").read_text().splitlines() if line.strip()]
assert any(row.get("phase") == "e1_skipped" for row in phases), "e1_skipped missing"
a = {r["id"]: r for r in ref["results"]}
b = {r["id"]: r for r in doc["results"]}
assert sorted(a) == sorted(b)
for key in sorted(a):
    x, y = a[key], b[key]
    for field in ("content_sha256", "content_len", "reasoning_sha256", "reasoning_len"):
        assert x.get(field) == y.get(field), f"{key} {field}: {x.get(field)} != {y.get(field)}"
    for field in ("prompt_tokens", "completion_tokens"):
        assert (x.get("usage") or {}).get(field) == (y.get("usage") or {}).get(field), f"{key} {field} differs"
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens} timing_ok={timing_ok}")
print("greedy responses identical to tier8192-noweave (5 requests)")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
assert timing_ok, "decoder timing fields missing"
PY
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
echo "tier8192-weave20 gate ok"
EOF
```

期望：`boot rc=0`、`boot gate ok (tier8192-weave20)`；`driver rc=0`；五个 JSONL 均非空、`e1_skipped present`；
`responses_ok=True bad=[] long_prompt_tokens=25633 timing_ok=True`；`greedy responses identical to tier8192-noweave (5 requests)`
（**硬门**）；`tier8192-weave20 gate ok`。不符：先 §5.5 取证（`FAIL_ARM=tier8192-weave20`），再 STOP-AND-ASK。

### 5.3 Boot 3：tier2048-noweave（2048 块 wall 与 greedy 基线）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-3-tier2048-noweave-boot.txt
docker exec spark-ds41f rm -rf /cache/weave-probe 2>/dev/null || true
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm-tier.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier2048-noweave-dev.json tier2048-noweave spark-ds41f:copy31-image-1 7 16288 1 2048 off </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；`boot gate ok (tier2048-noweave)`；统计行
`tier_env=2048 x4 weave_env=none x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=0`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-3-tier2048-noweave-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218t/probe/tier2048-noweave
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_tier_driver.py ~/rt1218t/probe/tier2048-noweave/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218t/probe/tier2048-noweave/ 2>/dev/null || true
python3 - <<'PY'
import json, pathlib
base = pathlib.Path.home() / "rt1218t/probe/tier2048-noweave"
doc = json.load(open(base / "responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
decoders = [r for r in doc["results"] if r["id"].startswith("decoder-")]
timing_ok = all(isinstance(r.get("first_token_s"), (int, float)) and isinstance(r.get("max_token_gap_ms"), (int, float)) for r in decoders)
wall_path = base / "e3_prefill_wall.jsonl"
wall = [json.loads(line) for line in wall_path.read_text().splitlines() if line.strip()] if wall_path.is_file() else []
blocks = [row for row in wall if int(row.get("rows") or 0) == 2048]
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens} timing_ok={timing_ok} e3_prefill_wall_lines={len(wall)} tier2048_blocks={len(blocks)}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
assert timing_ok, "decoder timing fields missing"
assert blocks, "no 2048-row e3_prefill_wall blocks"
PY
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
echo "tier2048-noweave gate ok"
EOF
```

期望：`driver rc=0`；`responses_ok=True bad=[] long_prompt_tokens=25633 timing_ok=True`；`e3_prefill_wall` 含
2048 行 eager prefill 块（`tier2048_blocks=12` 期望）；`tier2048-noweave gate ok`。不符：先 §5.5 取证
（`FAIL_ARM=tier2048-noweave`），再 STOP-AND-ASK。

### 5.4 Boot 4：tier2048-weave20（主角：2048 档 + 切点 20 weave）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-4-tier2048-weave20-boot.txt
docker exec spark-ds41f rm -rf /cache/weave-probe 2>/dev/null || true
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm-tier.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-tier2048-weave20-dev.json tier2048-weave20 spark-ds41f:copy31-image-1 7 16288 1 2048 on </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；`boot gate ok (tier2048-weave20)`；统计行
`tier_env=2048 x4 weave_env=20 x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-4-tier2048-weave20-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218t/probe/tier2048-weave20
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_tier_driver.py ~/rt1218t/probe/tier2048-weave20/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218t/probe/tier2048-weave20/ 2>/dev/null || true
python3 - <<'PY'
import json, pathlib
base = pathlib.Path.home() / "rt1218t/probe/tier2048-weave20"
control = pathlib.Path.home() / "rt1218t/probe/tier2048-noweave/responses.json"
doc = json.load(open(base / "responses.json"))
ref = json.load(open(control))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
decoders = [r for r in doc["results"] if r["id"].startswith("decoder-")]
timing_ok = all(isinstance(r.get("first_token_s"), (int, float)) and isinstance(r.get("max_token_gap_ms"), (int, float)) for r in decoders)
for name in ("e3_steps", "e3_layers", "e3_phases", "e4_sequence", "e2_decode_substep"):
    p = base / f"{name}.jsonl"
    lines = [line for line in p.read_text().splitlines() if line.strip()] if p.is_file() else []
    print(f"{name} lines={len(lines)}")
    assert lines, f"{name} missing"
phases = [json.loads(line) for line in (base / "e3_phases.jsonl").read_text().splitlines() if line.strip()]
assert any(row.get("phase") == "e1_skipped" for row in phases), "e1_skipped missing"
a = {r["id"]: r for r in ref["results"]}
b = {r["id"]: r for r in doc["results"]}
assert sorted(a) == sorted(b)
for key in sorted(a):
    x, y = a[key], b[key]
    for field in ("content_sha256", "content_len", "reasoning_sha256", "reasoning_len"):
        assert x.get(field) == y.get(field), f"{key} {field}: {x.get(field)} != {y.get(field)}"
    for field in ("prompt_tokens", "completion_tokens"):
        assert (x.get("usage") or {}).get(field) == (y.get("usage") or {}).get(field), f"{key} {field} differs"
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens} timing_ok={timing_ok}")
print("greedy responses identical to tier2048-noweave (5 requests)")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
assert timing_ok, "decoder timing fields missing"
PY
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
echo "tier2048-weave20 gate ok"
EOF
```

期望：`boot rc=0`、`boot gate ok (tier2048-weave20)`；`driver rc=0`；五个 JSONL 均非空、`e1_skipped present`；
`responses_ok=True bad=[] long_prompt_tokens=25633 timing_ok=True`；`greedy responses identical to tier2048-noweave (5 requests)`
（**硬门**）；`tier2048-weave20 gate ok`。不符：先 §5.5 取证（`FAIL_ARM=tier2048-weave20`），再 STOP-AND-ASK。

### 5.5 失败取证（任何启动/驱动/引擎失败，在 §6 之前执行）

把 `FAIL_ARM` 设为失败那次启动的 label（`tier8192-noweave` / `tier8192-weave20` / `tier2048-noweave` / `tier2048-weave20`；
默认 `tier2048-weave20`）。四节点容器日志与 `/tmp` 只在旧容器还存在时可读，必须在 `cluster stop` / `docker rm -f` 之前抓。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-5-failed.txt
FAIL_ARM=${FAIL_ARM:-tier2048-weave20}
mkdir -p ~/rt1218t
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f > ~/rt1218t/failed-${FAIL_ARM}-\$(hostname).log 2>&1 || true; docker cp spark-ds41f:/tmp ~/rt1218t/failed-${FAIL_ARM}-tmp-\$(hostname) 2>/dev/null || true" </dev/null
done
for n in spark-141e spark-a89f spark-2fe7; do
  scp -q $n:rt1218t/failed-${FAIL_ARM}-\* ~/rt1218t/ 2>/dev/null </dev/null || true
done
OUT=~/rt1218t/failed-${FAIL_ARM}-first-error.txt
: > "$OUT"
for f in ~/rt1218t/failed-${FAIL_ARM}-*.log; do
  [ -e "$f" ] || continue
  echo "=== $(basename "$f") lines=$(wc -l < "$f")" >> "$OUT"
  first=$(grep -n -m1 -E 'Traceback|CUDA error|Xid|AcceleratorError|RuntimeError: Worker' "$f" | cut -d: -f1)
  if [ -n "$first" ]; then
    sed -n "$((first - 40)),$((first + 40))p" "$f" >> "$OUT"
  else
    tail -n 80 "$f" >> "$OUT"
  fi
done
head -n 200 "$OUT"
EOF
```

期望：`failed-<arm>-first-error.txt` 含四节点日志段与第一处报错前后各 40 行（无匹配则末 80 行）。

### 5.6 四档报告（greedy 硬门 + 四行表 + decoder 端到端计时）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/5-6-report.txt
set -e
cd ~/nvmodels/spark-ds41f
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_tier_report.py ~/rt1218t/probe/tier8192-noweave ~/rt1218t/probe/tier8192-weave20 ~/rt1218t/probe/tier2048-noweave ~/rt1218t/probe/tier2048-weave20 </dev/null; rc=$?
set -e
echo "report rc=$rc"
exit $rc
EOF
```

期望：`weave tier report: PASS`，`report rc=0`；输出包含四行块表（`档位 | weave | 块 wall ms（均值/最大） | 主片 ms | 尾片 ms | 解码子步 ms × 次数 | 解码请求最长等待 ms（估）`）与
decoder 端到端表（首个 token 延迟与相邻 token 最大间隔），以及以下 PASS 行：
- `tier8192-weave20 vs tier8192-noweave: greedy responses identical to same-tier noweave (5 requests)`（**硬门**）；
- `tier2048-weave20 vs tier2048-noweave: greedy responses identical to same-tier noweave (5 requests)`（**硬门**）；
- 两个 noweave 臂 `weave off: e3_steps has no weave_slice/weave_decode rows (0)` 与 `e3_prefill_wall has 8192/2048-row eager prefill blocks`；
- 两个 weave 臂 `complete 8192/2048-row woven blocks in e3_steps`、`e3_phases records e1_skipped (E1 off)`、
  `woven blocks include a decode substep`。
报告里的「解码请求最长等待」是从片级时间推的，不是端到端量的；端到端用户可见量是 decoder 首个 token 延迟与相邻 token 最大间隔。
任一 FAIL 或 `report rc` 非 0：按报告负结果（必要时 §5.5 取证）先走第 6 节恢复并汇报，不再发新启动。

## 6. 恢复生产（硬门失败/超线/窗口结束都走这里）

若由启动门/驱动/引擎死亡触发：**确认已先跑 §5.5 失败取证**；未跑先补。把四节点检出回到 `PROD_SHA`
（`~/rt1218t/prod-sha.txt`），从 `config/cluster.json` 启动并核对一致。清理缓存：旧容器已停/删时宿主 `rm -rf` 可能失败，
回退到恢复后的新容器内 `docker exec spark-ds41f rm -rf /cache/weave-probe`，最后校验宿主路径消失。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218t/6-restore.txt
set -e
PROD_SHA=$(cat ~/rt1218t/prod-sha.txt)
mkdir -p ~/rt1218t
cd ~/nvmodels/spark-ds41f
ACTIVE=$(cat ~/rt1218t/active-arm.txt 2>/dev/null || echo "")
[ -n "$ACTIVE" ] && ./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git checkout -q --detach $PROD_SHA; git branch -D site/s1-tier2048 >/dev/null 2>&1 || true; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'docker rm -f spark-ds41f >/dev/null 2>&1 || true' </dev/null
done
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "start rc=$?"
sleep 45
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) image=$(docker inspect spark-ds41f --format "{{.Config.Image}} {{.Image}}" 2>/dev/null) profile=$(docker inspect spark-ds41f --format "{{index .Config.Labels \"spark.cluster-config\"}}" 2>/dev/null) running=$(docker inspect spark-ds41f --format "{{.State.Running}}" 2>/dev/null)"; docker logs spark-ds41f 2>&1 | grep -c "reused=True"' </dev/null
done
curl -s -o /dev/null -w "health %{http_code}\n" localhost:8000/health
MODELS=$(curl -sf --max-time 10 localhost:8000/v1/models </dev/null)
echo "models_root=$(printf '%s' "$MODELS" | python3 -c 'import json,sys; print(json.loads(sys.argv[1])["data"][0]["root"])' "$MODELS" </dev/null)"
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; echo "doctor-live rc=$?"
if ! rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe; then
  docker exec spark-ds41f rm -rf /cache/weave-probe
fi
test ! -e ~/nvmodels/spark-ds41f/cache/weave-probe && echo "weave-probe removed" || { echo "ABORT: weave-probe remains"; exit 6; }
EOF
```

期望：四节点 HEAD=`PROD_SHA`、`dirty=0`；容器镜像 `spark-ds41f:copy31-image-1` 且四节点同一个 image id；profile
`config/cluster.json`；`running=true`；Engram `reused=True` 每节点 2 行（共 8）、`written_bytes=0`；health 200、root 1214；
`doctor-live rc=0`；`weave-probe removed`。任何一项不符：escalation 报协调员，不自行改。

## 7. 收尾（恢复之后）

- hold：`HOLD_END=keep` 时改写 `~/spark-hold.json` 的 rule/note 说明生产已恢复、窗口关闭（保留心跳进程）；`HOLD_END=remove`
  时先停 `hold.py`（按 PID `kill`，不用 `pkill -f` 匹配 ssh 自身），再删除 `~/spark-hold.json`。
- 取回证据到本机（只在恢复后）：本机 `~/rt1218t/` 已有各 `ssh … | tee` 回执；再从 head 取回
  `~/rt1218t/probe/`（`tier8192-noweave`/`tier8192-weave20`/`tier2048-noweave`/`tier2048-weave20` 的 responses 与 JSONL）
  与 `5-6-report.txt`。若跑过失败取证，再执行 `scp -r sparkeb1a:rt1218t/failed-\* ~/rt1218t/ </dev/null`（§6 之后）。
- 记下 `dsv41-watchdog.service` 状态，汇报里带四节点的最终状态。

## 8. 预先授权（哪些不需要中途停下）

- 第 1 节全部只读预检、1.4 打 bundle、2.2 写 hold、3.x 经 git bundle 中继并检出 `WINDOW_SHA`。
- **§2.3 在途门 120 秒排不空 → 继续停产（记录 in_flight 值与轮次）**。
- 4.1 节点上离线 doctor/render（只读）；5.1–5.4 最多四次 `cluster start --replace --apply`、驱动 HTTP 请求、收集探针
  JSONL；§5.5 失败取证（四节点 `docker logs spark-ds41f` 重定向、`docker cp spark-ds41f:/tmp`、`scp` 回收到头节点）；
  第 2–4 个 boot 前用运行中容器内 `docker exec spark-ds41f rm -rf /cache/weave-probe` 清空/重建探针缓存；第 6 节恢复生产
  与清理该探针缓存目录（含恢复后的运行容器内 `docker exec spark-ds41f rm -rf /cache/weave-probe`）；第 7 节收尾
  （按 `HOLD_END`）与 `failed-*` scp 回本机。
- **任一 boot 崩（启动门非 0、驱动 rc 非 0/ok=false、引擎死亡、容器退出、探针 JSONL 缺失）→ 先 §5.5 取证，然后
  STOP-AND-ASK 协调员：按顺序继续后续 boot 还是直接 §6 恢复，由协调员裁定。** 报告硬门 FAIL（greedy 不一致）是负结果，
  直接第 6 节恢复并汇报，不再发新启动。
- 未列出的写操作（改文件、commit、push、sync、删 `.packed`、改配置）都不授权；遇到一律停下问协调员。

## 9. sudo 表

本窗口**没有 sudo 命令**。若某个需 sudo 的动作被派工提到，降级为不带 sudo 并报告；若工具因权限失败，停下问协调员，
不自行加 sudo。

## 10. 时间表（分钟；硬线默认 `WINDOW_HARD_MIN=120`，可调）

| 节 | 步骤 | 预计分钟 | 超时线 | 累计（正常） |
| --- | --- | ---: | --- | ---: |
| 1 | 预检与打包 | 6 | — | 6 |
| 2 | hold 与停产 | 5 | 12 轮在途门（排不空继续停产并记数） | 11 |
| 3 | 中继与检出 | 4 | — | 15 |
| 4 | dev 挂载医生/render 核对 | 3 | — | 18 |
| 5.1 | Boot tier8192-noweave 启动 + 驱动 + 收集 | 8 | — | 26 |
| 5.2 | Boot tier8192-weave20 启动 + 驱动 + 收集 | 8 | — | 34 |
| 5.3 | Boot tier2048-noweave 启动 + 驱动 + 收集 | 8 | — | 42 |
| 5.4 | Boot tier2048-weave20 启动 + 驱动 + 收集 | 8 | — | 50 |
| 5.5 | 失败取证（仅失败分支） | 8 | — | —（仅失败分支） |
| 5.6 | 四档报告（四表 + greedy 硬门） | 2 | — | 52 |
| 6 | 恢复生产 | 6 | — | 58 |
| 7 | 收尾 | 3 | — | 61 |

预计全程：正常分支（四个 boot + 报告）**61 分钟**；失败分支（第 k 个 boot 崩：完成 k 个 boot 各 8 分钟 + 预检 18 +
§5.5 取证 8 + §6 恢复 6 + §7 收尾 3）从首个 boot 崩的 **43 分钟** 起，每多完成一个 boot 加 8 分钟（最坏第 4 个崩 67 分钟）。
表列分钟合计 69（正常 61 + 仅失败分支的 5.5 8）；硬线 120 分钟。到硬线或任一 "开始前 left<25" 规则触发，跳到第 6 节。

## 11. 只有窗口能答

- 2048 行块在真实 0883/0884 weave 路径（4 路 FULL graph + DSpark decode 子步）下是否跑通、与 8192 行的
  `encoder_only`/`final` 判定是否一致（离线只读了代码，未跑 GPU；E1 已关不触发 E1 类问题，但 2048 行块本身
  在 weave 路径上未跑过）。
- 同档位以切点 20 weave 开/关：greedy 输出逐请求相同（硬门）与解码请求最长等待差（A）。
- 2048 vs 8192：块 wall（均值/最大）、最长提示词 wall、`prepare_global_kv` 在 2048 行的耗时（B）。
- 端到端用户可见量：四个臂各自的 decoder 首个 token 延迟与相邻 token 最大间隔（驱动计时，同一口径）。
- 主片/尾片/解码子步 ms 与「解码请求最长等待（估）」：由片级时间推的，不是端到端量的。
- 恢复后四节点状态、Engram `reused=True` 8 行、health/models、`doctor --live`。

## 12. 回执落盘

本机 `~/rt1218t/` 应有：`0-dispatch.txt`、`1-start.txt`、`1-aliases.txt`、`1-precheck.txt`、`1-prod-sha.txt`、
`nodes-head.txt`、`1-relay-local.txt`、`2-watchdog.txt`、`2-hold.txt`、`2-stop.txt`、`3-relay.txt`、`4-mount-check.txt`、
`5-1-tier8192-noweave-boot.txt`、`5-1-tier8192-noweave-driver.txt`、`5-2-tier8192-weave20-boot.txt`、
`5-2-tier8192-weave20-driver.txt`、`5-3-tier2048-noweave-boot.txt`、`5-3-tier2048-noweave-driver.txt`、
`5-4-tier2048-weave20-boot.txt`、`5-4-tier2048-weave20-driver.txt`、`5-6-report.txt`、`6-restore.txt`；失败时另有
`5-5-failed.txt` 与 `failed-*`。头节点 `~/rt1218t/` 另有
`probe/{tier8192-noweave,tier8192-weave20,tier2048-noweave,tier2048-weave20}/` 与 `active-arm.txt`、`prod-sha.txt`。
