# 窗口任务书：S1 编码层内多切点探针（spark-eb1a；overlay，无镜像构建，只探针不升）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-18-s1-layer-slice-mvp/`。模型行：
`--agent omp --model local1api/deepseek-chat --effort high`。结构沿用 `window-brief.md`（1–5 轮记录，不改）。

**跑什么**：生产是 `spark-ds41f:copy31-image-1`（vLLM 0001..0876，748 补丁；1214 权重；`config/cluster.json` 的
`tp4-switched-eb1a`，七个 copy31 开关全开，`SPARK_DS41F_PREFILL_CHUNK_TIER=8192`，阈值 16,288）。本窗口验证补丁 0884
（默认关，叠在 0883 后，系列共 750 补丁）在编码层内可配置切点（N=2 切点 `11`；N=4 切点 `6,11,15`）下：
- 每两片之间插一个正常 decode 子步（N 片 → N−1 个子步）；
- 片间 decode 覆写共享 `topk_indices_buffer` / Engram hash+stage rows 后，下一片恢复保存值；
- greedy 输出与 Boot A 对照**逐请求相同**（硬门，不是性能门）；
- 每个 N 的片级/逐层/解码子步毫秒与整块 wall，对照 Boot A 的同形状 8192 行 eager prefill wall。

本窗口**不建镜像、不 promotion、不 push、不碰权重**：用 dev 臂 + bind-mount 把 0884 文件挂进生产镜像
（`/opt/spark-ds41f/candidate/vllm` 在镜像 PYTHONPATH 最前）。臂：

| 臂 | 配置文件 | 镜像 | 只差什么 |
| --- | --- | --- | --- |
| 对照 `controlprobe` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-control-probe-dev.json` | `spark-ds41f:copy31-image-1` | 生产配方 + `VLLM_SERVER_DEV_MODE=1` + 13 个 overlay bind-mount（同 probe 臂，0884 代码加载但 weave **关**：无 `SPARK_DS41F_PREFILL_LAYER_SLICES`、无 `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS`）+ `SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe` + `SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1`（只读时间戳钩子，写 `e3_prefill_wall.jsonl`） |
| `cutsN2` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-cuts-n2-dev.json` | `spark-ds41f:copy31-image-1` | 继承 `tp4-switched-s1-weave-noe1-dev.json`（13 overlay 挂载、`SPARK_DS41F_PREFILL_LAYER_SLICES=20`、`SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`、`SPARK_DS41F_WEAVE_PROBE_E1=0`、`VLLM_SERVER_DEV_MODE=1`）+ `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=11`；切片 0-11 / 11-40 |
| `cutsN4` | `experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-cuts-n4-dev.json` | `spark-ds41f:copy31-image-1` | 同 N=2 臂 + `SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=6,11,15`；切片 0-6 / 6-11 / 11-15 / 15-40 |
| N=6 / N=8 | `tp4-switched-s1-weave-cuts-n6-dev.json`（`4,7,11,14,17`）/ `tp4-switched-s1-weave-cuts-n8-dev.json`（`3,6,8,11,13,15,18`） | `spark-ds41f:copy31-image-1` | 已建臂、离线 doctor rc=0；**本任务书不跑** |

`tp4-switched-s1-weave.json` 是候选镜像臂（`spark-ds41f:s1-weave-1`，750 补丁，patch head
`47280da827d7f51eb547c054f79830818dd37c1a`，tree `20bd0ac478d831fdeda51dddae2f733663e162a6`），本窗口**不构建、不使用**。
**不要用带 E1 的臂跑长提示词**：第 5 轮已证 E1 参考前向在 8192 行块崩，属探针自身问题；本窗口全部 weave 臂继承
`SPARK_DS41F_WEAVE_PROBE_E1=0`，不做 8192 行逐位 E1 对照。

**分支与启动**：Boot A = controlprobe（对照 greedy 基线 + 8192 行块 wall）→ Boot N=2 = cutsN2 → Boot N=4 = cutsN4 →
报告 → 恢复。
- **正常分支**：三次启动门全过、三份驱动 rc=0/ok、`weave_multicut_report.py` 打印 `weave multicut report: PASS`
  （greedy 逐请求相同；每个 N 有 8192 行块、N 片、N−1 个 decode 子步）→ 恢复生产（第 6 节）→ 收尾（第 7 节）→ 汇报。
- **失败分支**：任一启动门非 0、驱动 rc 非 0/`ok=false`/长提示词 token 不在 16000..40000、引擎死亡或报告 FAIL →
  先 §5.5 失败取证（如引擎失败/容器还在）→ 第 6 节恢复生产 → 汇报负结果；**不继续后续 boot**。
- **STOP（不恢复，escalation 等裁定）**：预检任何一项与预期不符或 hold 归属不明；`boot-arm-multicut.sh` 报的 ABORT
  是镜像/配置不一致时；收到配额码 1310/1308（立即停，记录重置时间与已完成步骤）。

**派工前提**（给协调员读；缺一条不派工）：分支 `aotsukiqx/s1-layer-slice-mvp` 已推到 fork，`WINDOW_SHA` 是它的
完整 40 位；执行前由协调员确认 hold 在；业主给定 `WINDOW_HARD_MIN` 与 `HOLD_END`。本窗口**没有 sudo**。

**节点与别名**：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`（`spark-a89f`，rank 1）、
`spark2fe7`（`spark-2fe7`，rank 2）、`spark141e`（`spark-141e`，rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`；
头节点循环主机名 `spark-eb1a spark-141e spark-a89f spark-2fe7`；每节点检出 `~/nvmodels/spark-ds41f`，容器名
`spark-ds41f`，API 在头节点 8000 端口。

**留痕**两处，同名不同机：本机 `~/rt1218s1/` 接收每个 `ssh … | tee ~/rt1218s1/N-名字.txt`（`tee` 在本机执行）；头节点
`~/rt1218s1/` 放启动回执、驱动输出、收集的探针 JSONL、报告。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒。
头节点登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（**外层 ssh 不加 `-n`**）；远端循环里的 ssh
加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段里每条 `./bin/spark …`、`python3 …`、`bash …`、远端 `ssh -n` 都以 `</dev/null`
结尾。`pgrep`/`pkill` 一律方括号写法。**判断一步是否结束只看它的 rc 行，不看 pgrep**。

## 0. 硬规则

- 不改补丁、不改节点检出里的任何文件、不 `git commit`、不向 `origin` 或 `fork` push、不 `cluster sync`、不
  `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`、不直接 `docker build`。
- **绝不探测 `POST /collective_rpc`**；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停（STOP）。
- 只允许清空/重建节点缓存目录 `~/nvmodels/spark-ds41f/cache/weave-probe`（探针 JSONL 输出，git-ignored cache）。
- **取证优先**：启动门非 0、驱动 rc 非 0、`ok=false`、引擎死亡（`EngineDeadError`/HTTP 500/`CUDA error`/容器退出）时，
  **在 §6 `cluster stop` 之前**先跑 §5.5 失败取证（四节点容器日志与 `/tmp` 只在旧容器存在时可读）。
- **即停并恢复**（任一条成立：先 §5.5 取证（如需要），再跳到 §6 恢复生产并汇报）：
  1. 预检硬期望不符（先问协调员，不自行修复）——hold 归属这类歧义按 STOP；
  2. 任一次 `boot-arm-multicut.sh` 退出非 0（启动门失败），或启动日志出现 `KernelNotPreparedError`，或引擎死亡；
  3. `weave_probe_driver.py` rc 非 0，或响应里有 `ok=false`，或长提示词 `prompt_tokens` 不在 16000..40000；
  4. 探针 JSONL 缺失/空：Boot A 缺 `e3_prefill_wall`；Boot N=2/N=4 缺 `e3_steps`、`e3_layers`、`e4_sequence`、
     `e2_decode_substep` 中任一，或没有 `e3_phases` 的 `e1_skipped`；
  5. `weave_multicut_report.py` rc 非 0（含 greedy 响应与 Boot A 不一致——**硬门**）；
  6. 任何一步超过第 10 节表里的超时线；
  7. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 6 节，或任一步开始前 `left = WINDOW_HARD_MIN - 已用分钟 < 25` 就不再发新启动，跳到第 6 节。
- **配额码 1310 / 1308**：立即停，不重试，报告重置时间和已完成步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
export WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/s1-layer-slice-mvp 的 tip}"
export WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-90}"
export HOLD_END="${HOLD_END:?协调员派工时给出：keep（恢复后 hold 保留，改写 rule 与 note）或 remove（恢复后先停心跳再撤除 hold）}"
mkdir -p ~/rt1218s1
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; } | tee ~/rt1218s1/0-dispatch.txt
```

## 1. 准备与只读预检（T+0 到 T+6，预计 6 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1218s1/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1218s1/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：STOP，问协调员，不往下走。

### 1.3 只读预检（生产在跑，before any request）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/1-precheck.txt
set -e
date -u +%FT%TZ
[ -e ~/spark-hold.json ] && cat ~/spark-hold.json || echo "NO HOLD"
echo "health $(curl -s -o /dev/null -w '%{http_code}' localhost:8000/health)"
MODELS=$(curl -sf --max-time 10 localhost:8000/v1/models </dev/null)
echo "models_root=$(printf '%s' "$MODELS" | python3 -c 'import json,sys; print(json.loads(sys.argv[1])["data"][0]["root"])' "$MODELS" </dev/null)"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"; docker inspect spark-ds41f --format 'image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}} running {{.State.Running}}'; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -cE '^SPARK_DS41F_PREFILL_LAYER_SLICES=|^SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=|^SPARK_DS41F_WEAVE_PROBE_DIR=|^VLLM_SERVER_DEV_MODE=' | sed 's/^/weave_dev_env_lines=/'; docker logs spark-ds41f 2>&1 | grep -c 'reused=True' | sed 's/^/engram_reused_lines=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | grep -c 'written_bytes=0 ' | sed 's/^/engram_written_zero_lines=/'" </dev/null
done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'systemctl --user is-active dsv41-watchdog.service 2>/dev/null || echo inactive' </dev/null | sed "s/^/$n watchdog=/"
done
EOF
```

期望：`health 200`；`models_root=/hub/DeepSeek-V4.1-Flash-1214`；四节点 `dirty=0`；`image spark-ds41f:copy31-image-1`
四节点同一个 id；`profile config/cluster.json`；`running true`；`weave_dev_env_lines=0`；`engram_reused_lines` 每节点 2 行
（共 8）；`engram_written_zero_lines` 每节点 2 行（共 8）。`NO HOLD` 属预期（开工前 hold 不在），按 §2.2 新建。任何一项
不符：预检事实不符走第 6 节恢复并汇报；hold 归属/无法判定的歧义 STOP 问协调员。

### 1.3b 记下生产提交（恢复时回到它）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/1-prod-sha.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null
done | tee ~/rt1218s1/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt1218s1/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt1218s1/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: nodes disagree on HEAD"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a "$SHA" </dev/null || { echo "ABORT: production HEAD $SHA is not a descendant of 5fce41e4b"; exit 5; }
echo "$SHA" > ~/rt1218s1/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，最后一行 `prod_sha=<40 位>`。退出 3/4/5：停，问协调员。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

```sh
E=experiments/2026-12-18-s1-layer-slice-mvp
pack_window_commit() {
  git fetch fork +aotsukiqx/s1-layer-slice-mvp:refs/s1-weave/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/s1-weave/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/s1-weave/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a refs/s1-weave/head || { git update-ref -d refs/s1-weave/head; echo "the relay tip does not descend from 5fce41e4b"; return 1; }
  echo "commits over 5fce41e4b: $(git rev-list --count 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/s1-weave/head)"
  git bundle create /tmp/s1-layer-slice-mvp.bundle 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/s1-weave/head || { git update-ref -d refs/s1-weave/head; return 1; }
  git update-ref -d refs/s1-weave/head
  bundle_head=$(git bundle list-heads /tmp/s1-layer-slice-mvp.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_LOCK=$(git show "$WINDOW_SHA:$E/upstreams.lock.json" | shasum -a 256 | cut -c1-64)
  H_SRC=$(git show "$WINDOW_SHA:$E/source.json" | shasum -a 256 | cut -c1-64)
  H_SERIES=$(git show "$WINDOW_SHA:$E/vllm/series" | shasum -a 256 | cut -c1-64)
  H_PATCH3=$(git show "$WINDOW_SHA:$E/vllm/0883-prefill-layer-weave-cut20.patch" | shasum -a 256 | cut -c1-64)
  H_PATCH4=$(git show "$WINDOW_SHA:$E/vllm/0884-prefill-layer-weave-cuts.patch" | shasum -a 256 | cut -c1-64)
  H_DRIVER=$(git show "$WINDOW_SHA:$E/scripts/weave_probe_driver.py" | shasum -a 256 | cut -c1-64)
  H_REPORT=$(git show "$WINDOW_SHA:$E/scripts/weave_multicut_report.py" | shasum -a 256 | cut -c1-64)
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm-multicut.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate-multicut.sh" | shasum -a 256 | cut -c1-64)
  H_CTRLP=$(git show "$WINDOW_SHA:$E/tp4-switched-control-probe-dev.json" | shasum -a 256 | cut -c1-64)
  H_N2=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave-cuts-n2-dev.json" | shasum -a 256 | cut -c1-64)
  H_N4=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave-cuts-n4-dev.json" | shasum -a 256 | cut -c1-64)
  H_N6=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave-cuts-n6-dev.json" | shasum -a 256 | cut -c1-64)
  H_N8=$(git show "$WINDOW_SHA:$E/tp4-switched-s1-weave-cuts-n8-dev.json" | shasum -a 256 | cut -c1-64)
  H_PROBE_MODEL=$(git show "$WINDOW_SHA:$E/probe_screen/model.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_RUNNER=$(git show "$WINDOW_SHA:$E/probe_screen/model_runner.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_PREFILL=$(git show "$WINDOW_SHA:$E/probe_screen/prefill_weave.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_CORE=$(git show "$WINDOW_SHA:$E/probe_screen/core.py" | shasum -a 256 | cut -c1-64)
  H_PROBE_WEAVE=$(git show "$WINDOW_SHA:$E/probe_screen/weave_probe.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_MODEL=$(git show "$WINDOW_SHA:$E/screen/model.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_RUNNER=$(git show "$WINDOW_SHA:$E/screen/model_runner.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_PREFILL=$(git show "$WINDOW_SHA:$E/screen/prefill_weave.py" | shasum -a 256 | cut -c1-64)
  H_SCREEN_SCHED=$(git show "$WINDOW_SHA:$E/screen/scheduler.py" | shasum -a 256 | cut -c1-64)
  case "$H_LOCK $H_SRC $H_SERIES $H_PATCH3 $H_PATCH4 $H_DRIVER $H_REPORT $H_BOOT $H_GATE $H_CTRLP $H_N2 $H_N4 $H_N6 $H_N8 $H_PROBE_MODEL $H_PROBE_RUNNER $H_PROBE_PREFILL $H_PROBE_CORE $H_PROBE_WEAVE $H_SCREEN_MODEL $H_SCREEN_RUNNER $H_SCREEN_PREFILL $H_SCREEN_SCHED" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_LOCK" = 0cf818f13dabb943d7ef6f66dc70477b81892398f82d13e062d7af8fe16c0c49 ] || { echo "lock drift ($H_LOCK)"; return 1; }
  [ "$H_SRC" = 33a9f9066a6532688d4e97a379ebefb842c16c3b6e81f7a806c1a06d75215e03 ] || { echo "source manifest drift ($H_SRC)"; return 1; }
  [ "$H_SERIES" = 906d5629468ba669d8e19523da84b4e3e3cdac12870cb62d9ca16c4abe20f2a3 ] || { echo "series drift ($H_SERIES)"; return 1; }
  [ "$H_PATCH3" = 825c49039a57fe8b07df83aa07a40a71c2e3c9bba483be1bdddeaaef85df9237 ] || { echo "0883 patch drift ($H_PATCH3)"; return 1; }
  [ "$H_PATCH4" = 15bfc5372e1394e001523afef0485511e8692e64258581c02fbf1855e5c87c7e ] || { echo "0884 patch drift ($H_PATCH4)"; return 1; }
  [ "$H_DRIVER" = 395f20e2e78d814433a13fff3e6134390dc3ae5a7de6fad0b9d53fcf43db630a ] || { echo "driver drift ($H_DRIVER)"; return 1; }
  [ "$H_REPORT" = 3690a3aeede54344d6ee8558830860ad1d66bfbc92a17148dcef39edb0195836 ] || { echo "multicut report drift ($H_REPORT)"; return 1; }
  [ "$H_BOOT" = 0a5e2bfacce48b8c44bace886a727d0a8074121d111dbcb41c91dd642473b6fe ] || { echo "boot-arm-multicut drift ($H_BOOT)"; return 1; }
  [ "$H_GATE" = f1d38d3bc7eda7a96797168fe92e22fa29bd7556646259a08ba91dcf0dcd75ff ] || { echo "boot-gate-multicut drift ($H_GATE)"; return 1; }
  [ "$H_CTRLP" = b2509d57ef48616de7dca1bef63055dfd1f6b4ed9d2953db2142585757d61c4c ] || { echo "control-probe arm drift ($H_CTRLP)"; return 1; }
  [ "$H_N2" = 387b613db53916e2e55a5e8963dc6aa7cdcf9bf31e5d0d337892cd1d169a5938 ] || { echo "N=2 arm drift ($H_N2)"; return 1; }
  [ "$H_N4" = 7023e0efcacb087ae9d22f13e718c628b02a7180f0700f4af34df365f0af7317 ] || { echo "N=4 arm drift ($H_N4)"; return 1; }
  [ "$H_N6" = 86bc029a9465595d1e576661cecd88d1fde38cacd79dff181b675c38de588dec ] || { echo "N=6 arm drift ($H_N6)"; return 1; }
  [ "$H_N8" = bb0f96efe655300d0e8aac5293b22239a56f656d9b98d91b91e560a72ac19954 ] || { echo "N=8 arm drift ($H_N8)"; return 1; }
  [ "$H_PROBE_MODEL" = abc9dd3f004359a00a6c3c11cb07ba10962348201ba64ddb9dc737412663425a ] || { echo "probe model drift ($H_PROBE_MODEL)"; return 1; }
  [ "$H_PROBE_RUNNER" = bfae2289581804752a1d76ba65347132c9ae9c313e1ccfcc75315c288843e73c ] || { echo "probe runner drift ($H_PROBE_RUNNER)"; return 1; }
  [ "$H_PROBE_PREFILL" = 5784ecc739189b9b7942c63f80124531b144d905af60019a0640e86959757cda ] || { echo "probe prefill drift ($H_PROBE_PREFILL)"; return 1; }
  [ "$H_PROBE_CORE" = 979783c9f5281155ca7700f2766a7dd91c83af608382ec2807e1336ebf0173ec ] || { echo "probe core drift ($H_PROBE_CORE)"; return 1; }
  [ "$H_PROBE_WEAVE" = 1208a135fe4e778cbad687c0d7d882dac2ae30dc8234b4c42d607456ebb5797b ] || { echo "probe weave drift ($H_PROBE_WEAVE)"; return 1; }
  [ "$H_SCREEN_MODEL" = a1b214184f8fe6da800a4975256835de26f6a28e54904041e6817fc9c9d8ac47 ] || { echo "screen model drift ($H_SCREEN_MODEL)"; return 1; }
  [ "$H_SCREEN_RUNNER" = f696d4e8772a8cd37a7e01c233420b6cea6a40eaa843f879bc3a504d6ff3fd4a ] || { echo "screen runner drift ($H_SCREEN_RUNNER)"; return 1; }
  [ "$H_SCREEN_PREFILL" = 4cfe1b116445b9eab4d5c9480d316e4b4f391a1ba12f13b519d325b073496bf4 ] || { echo "screen prefill drift ($H_SCREEN_PREFILL)"; return 1; }
  [ "$H_SCREEN_SCHED" = 187540fdf631131541b0754d40ff569069586f7157b0eb5285fffc7e0194f6a8 ] || { echo "screen scheduler drift ($H_SCREEN_SCHED)"; return 1; }
  { echo "bundle_head=$bundle_head"; for k in LOCK SRC SERIES PATCH3 PATCH4 DRIVER REPORT BOOT GATE CTRLP N2 N4 N6 N8 PROBE_MODEL PROBE_RUNNER PROBE_PREFILL PROBE_CORE PROBE_WEAVE SCREEN_MODEL SCREEN_RUNNER SCREEN_PREFILL SCREEN_SCHED; do eval "echo H_$k=\$H_$k"; done; } | tee ~/rt1218s1/1-relay-local.txt
}
pack_window_commit
```

期望：`bundle_head=$WINDOW_SHA`，23 行 `H_*=…` 与写死值相同。返回 1：停，问协调员，不往下走。

## 2. hold 与停产（T+6 到 T+11，预计 5 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1218s1/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**开工前 hold 不在（派工预裁定）；看到 `NO HOLD` 属预期，按本节新建 hold。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。
已有 `hold.py` 在跑就不启第二个。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/2-hold.txt
set -e
mkdir -p ~/rt1218s1
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the S1 multicut prefill-layer-weave GPU probe window (overlay on image spark-ds41f:copy31-image-1, arms experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-{control-probe,s1-weave-cuts-n2,s1-weave-cuts-n4}-dev.json, 1214 weights); the holder restores production before closing."
hold["note"] = "experiments/2026-12-18-s1-layer-slice-mvp/window-brief-multicut.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the S1 multicut prefill-layer-weave GPU probe window (overlay on image spark-ds41f:copy31-image-1, arms experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-{control-probe,s1-weave-cuts-n2,s1-weave-cuts-n4}-dev.json, 1214 weights); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-18-s1-layer-slice-mvp/window-brief-multicut.md; owner opened the window"
}
JSON
cat > ~/rt1218s1/hold.py <<'PY'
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
: > ~/rt1218s1/hb.log
nohup python3 ~/rt1218s1/hold.py >> ~/rt1218s1/hb.log 2>&1 </dev/null &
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
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/2-stop.txt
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

## 3. 中继窗口提交到四个节点（T+11 到 T+15，预计 4 分钟）

bundle 已在 1.4 做好（`/tmp/s1-layer-slice-mvp.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/s1-layer-slice-mvp.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/s1-layer-slice-mvp.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/s1-layer-slice-mvp.bundle sparkeb1a:/tmp/s1-layer-slice-mvp.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

### 3.2 头节点分发、四节点检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_LOCK=$H_LOCK H_SRC=$H_SRC H_SERIES=$H_SERIES H_PATCH3=$H_PATCH3 H_PATCH4=$H_PATCH4 H_DRIVER=$H_DRIVER H_REPORT=$H_REPORT H_BOOT=$H_BOOT H_GATE=$H_GATE H_CTRLP=$H_CTRLP H_N2=$H_N2 H_N4=$H_N4 H_N6=$H_N6 H_N8=$H_N8 H_PROBE_MODEL=$H_PROBE_MODEL H_PROBE_RUNNER=$H_PROBE_RUNNER H_PROBE_PREFILL=$H_PROBE_PREFILL H_PROBE_CORE=$H_PROBE_CORE H_PROBE_WEAVE=$H_PROBE_WEAVE H_SCREEN_MODEL=$H_SCREEN_MODEL H_SCREEN_RUNNER=$H_SCREEN_RUNNER H_SCREEN_PREFILL=$H_SCREEN_PREFILL H_SCREEN_SCHED=$H_SCREEN_SCHED bash -s" <<'EOF' | tee ~/rt1218s1/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/s1-layer-slice-mvp.bundle $n:/tmp/s1-layer-slice-mvp.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/s1-layer-slice-mvp.bundle >/dev/null; git fetch -q /tmp/s1-layer-slice-mvp.bundle '+refs/s1-weave/head:refs/heads/site/s1-weave'; git checkout -q --detach $WINDOW_SHA; E=experiments/2026-12-18-s1-layer-slice-mvp; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') lock \$(sha256sum \$E/upstreams.lock.json | cut -c1-64) src \$(sha256sum \$E/source.json | cut -c1-64) series \$(sha256sum \$E/vllm/series | cut -c1-64) patch3 \$(sha256sum \$E/vllm/0883-prefill-layer-weave-cut20.patch | cut -c1-64) patch4 \$(sha256sum \$E/vllm/0884-prefill-layer-weave-cuts.patch | cut -c1-64) driver \$(sha256sum \$E/scripts/weave_probe_driver.py | cut -c1-64) report \$(sha256sum \$E/scripts/weave_multicut_report.py | cut -c1-64) boot \$(sha256sum \$E/scripts/boot-arm-multicut.sh | cut -c1-64) gate \$(sha256sum \$E/scripts/boot-gate-multicut.sh | cut -c1-64) ctrlp \$(sha256sum \$E/tp4-switched-control-probe-dev.json | cut -c1-64) n2 \$(sha256sum \$E/tp4-switched-s1-weave-cuts-n2-dev.json | cut -c1-64) n4 \$(sha256sum \$E/tp4-switched-s1-weave-cuts-n4-dev.json | cut -c1-64) n6 \$(sha256sum \$E/tp4-switched-s1-weave-cuts-n6-dev.json | cut -c1-64) n8 \$(sha256sum \$E/tp4-switched-s1-weave-cuts-n8-dev.json | cut -c1-64) p_model \$(sha256sum \$E/probe_screen/model.py | cut -c1-64) p_runner \$(sha256sum \$E/probe_screen/model_runner.py | cut -c1-64) p_prefill \$(sha256sum \$E/probe_screen/prefill_weave.py | cut -c1-64) p_core \$(sha256sum \$E/probe_screen/core.py | cut -c1-64) p_weave \$(sha256sum \$E/probe_screen/weave_probe.py | cut -c1-64) s_model \$(sha256sum \$E/screen/model.py | cut -c1-64) s_runner \$(sha256sum \$E/screen/model_runner.py | cut -c1-64) s_prefill \$(sha256sum \$E/screen/prefill_weave.py | cut -c1-64) s_sched \$(sha256sum \$E/screen/scheduler.py | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> $WINDOW_SHA dirty=0 lock $H_LOCK src $H_SRC series $H_SERIES patch3 $H_PATCH3 patch4 $H_PATCH4 driver $H_DRIVER report $H_REPORT boot $H_BOOT gate $H_GATE ctrlp $H_CTRLP n2 $H_N2 n4 $H_N4 n6 $H_N6 n8 $H_N8 p_model $H_PROBE_MODEL p_runner $H_PROBE_RUNNER p_prefill $H_PROBE_PREFILL p_core $H_PROBE_CORE p_weave $H_PROBE_WEAVE s_model $H_SCREEN_MODEL s_runner $H_SCREEN_RUNNER s_prefill $H_SCREEN_PREFILL s_sched $H_SCREEN_SCHED`，四行相同。对不上：停，问协调员。

## 4. dev 挂载（无镜像构建；T+15 到 T+18，预计 3 分钟）

本窗口不建镜像：探针/对照臂用 `container.mounts` 把 13 个文件 bind-mount 到 `/opt/spark-ds41f/candidate/vllm/`
（镜像 PYTHONPATH 第一项），生产镜像 `spark-ds41f:copy31-image-1` 不变。

### 4.1 头节点：离线 doctor 与 render 核对（不改节点）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/4-mount-check.txt
set -e
cd ~/nvmodels/spark-ds41f
E=experiments/2026-12-18-s1-layer-slice-mvp
for arm in tp4-switched-control-probe-dev.json tp4-switched-s1-weave-cuts-n2-dev.json tp4-switched-s1-weave-cuts-n4-dev.json tp4-switched-s1-weave-cuts-n6-dev.json tp4-switched-s1-weave-cuts-n8-dev.json; do
  python3 bin/spark --cluster-config $E/$arm doctor </dev/null; echo "doctor $arm rc=$?"
done
for arm in control-probe cuts-n2 cuts-n4; do
  case "$arm" in
    control-probe) conf=$E/tp4-switched-control-probe-dev.json ;;
    cuts-n2) conf=$E/tp4-switched-s1-weave-cuts-n2-dev.json ;;
    cuts-n4) conf=$E/tp4-switched-s1-weave-cuts-n4-dev.json ;;
  esac
  python3 bin/spark --cluster-config "$conf" render spark-eb1a </dev/null > /tmp/s1-mc-$arm-render.txt
  echo "$arm render_overlay_binds=$(tr ' ' '\n' < /tmp/s1-mc-$arm-render.txt | grep -c ':/opt/spark-ds41f/candidate/vllm/') probe_sources=$(tr ' ' '\n' < /tmp/s1-mc-$arm-render.txt | grep -c 'probe_screen/')"
  tr ' ' '\n' < /tmp/s1-mc-$arm-render.txt | grep -E '^SPARK_DS41F_PREFILL_LAYER_|^SPARK_DS41F_WEAVE_PROBE_|^VLLM_SERVER_DEV_MODE=' | sort
done
echo "no_image_built=1"
EOF
```

期望：五个 doctor rc=0；`control-probe` 与 `cuts-n2`/`cuts-n4` 都 `render_overlay_binds=13`、`probe_sources=5`；
`control-probe` 环境行恰为 `SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe`、`SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1`、
`VLLM_SERVER_DEV_MODE=1`（无 `SPARK_DS41F_PREFILL_LAYER_SLICES`、无 `..._WEAVE_CUTS`）；`cuts-n2` 另含
`SPARK_DS41F_PREFILL_LAYER_SLICES=20`、`SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=11`、`SPARK_DS41F_WEAVE_PROBE_E1=0`；`cuts-n4` 的
`..._WEAVE_CUTS=6,11,15`。不符：走第 6 节。

## 5. 探针（T+18 到 T+44，预计 26 分钟）

每次启动固定：`boot-arm-multicut.sh`（启动门，约 3–4 分钟）→ 一次 `weave_probe_driver.py`（4 路 greedy 解码 240 token +
1.5 s 后一条 ~25,633 token 长提示词；约 10–40 s）。驱动在头节点运行，每次把 `~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl`
复制到 `~/rt1218s1/probe/<label>/`（响应 JSON 由驱动直接写到同名目录）。

### 5.1 Boot A：对照（greedy 基线 + 8192 行块 wall）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-1-control-boot.txt
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm-multicut.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-control-probe-dev.json controlA spark-ds41f:copy31-image-1 7 16288 1 controlprobe none </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；末行 `boot gate ok (controlA)`；统计行含 `weave_env=none x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=0`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-1-control-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/controlA
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/controlA/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/controlA/ 2>/dev/null || true
fp=~/rt1218s1/probe/controlA/e3_prefill_wall.jsonl
if [ -s "$fp" ]; then echo "e3_prefill_wall lines=$(wc -l < $fp | tr -d ' ') last=$(tail -n 1 $fp)"; else echo "e3_prefill_wall missing"; fi
python3 - <<'PY'
import json, pathlib
doc = json.load(open(pathlib.Path.home() / "rt1218s1/probe/controlA/responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
PY
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
test -s "$fp"
echo "control gate ok"
EOF
```

期望：`driver rc=0`，`e3_prefill_wall` 存在且 `rows=8192` 行非空，`responses_ok=True bad=[]`，`long_prompt_tokens` 在
16000..40000，`control gate ok`。不符：先 §5.5 取证（`FAIL_ARM=controlA`），再走第 6 节。

### 5.2 Boot N=2（cuts=11；slices 0-11 / 11-40）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-2-cuts-n2-boot.txt
docker exec spark-ds41f rm -rf /cache/weave-probe 2>/dev/null || true
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm-multicut.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-cuts-n2-dev.json cutsN2 spark-ds41f:copy31-image-1 7 16288 1 probe 11 </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；`boot gate ok (cutsN2)`；统计行 `weave_env=20 x4 weave_cuts=11 x4 probe_env=/cache/weave-probe x4 wall_env=none x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-2-cuts-n2-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/cutsN2
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/cutsN2/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/cutsN2/ 2>/dev/null || true
for f in e3_steps e3_layers e3_phases e4_sequence e2_decode_substep; do
  p=~/rt1218s1/probe/cutsN2/$f.jsonl
  if [ -s "$p" ]; then echo "$f lines=$(wc -l < $p | tr -d ' ') last=$(tail -n 1 $p)"; else echo "$f missing"; fi
done
grep -q '"phase": "e1_skipped"' ~/rt1218s1/probe/cutsN2/e3_phases.jsonl && echo "e1_skipped present"
python3 - <<'PY'
import json, pathlib
doc = json.load(open(pathlib.Path.home() / "rt1218s1/probe/cutsN2/responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
PY
for f in e3_steps e3_layers e3_phases e4_sequence e2_decode_substep; do test -s ~/rt1218s1/probe/cutsN2/$f.jsonl; done
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
echo "cutsN2 gate ok"
EOF
```

期望：`boot rc=0`、`boot gate ok (cutsN2)`；`driver rc=0`；五个 JSONL 均非空、`e1_skipped present`；
`responses_ok=True bad=[]`，`long_prompt_tokens` 在 16000..40000；`cutsN2 gate ok`。不符：先 §5.5 取证
（`FAIL_ARM=cutsN2`），再走第 6 节。

### 5.3 Boot N=4（cuts=6,11,15；slices 0-6 / 6-11 / 11-15 / 15-40）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-3-cuts-n4-boot.txt
docker exec spark-ds41f rm -rf /cache/weave-probe 2>/dev/null || true
bash ~/nvmodels/spark-ds41f/experiments/2026-12-18-s1-layer-slice-mvp/scripts/boot-arm-multicut.sh experiments/2026-12-18-s1-layer-slice-mvp/tp4-switched-s1-weave-cuts-n4-dev.json cutsN4 spark-ds41f:copy31-image-1 7 16288 1 probe 6,11,15 </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`；`boot gate ok (cutsN4)`；统计行 `weave_env=20 x4 weave_cuts=6,11,15 x4 probe_env=/cache/weave-probe x4 wall_env=none x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-3-cuts-n4-driver.txt
set -e
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt1218s1/probe/cutsN4
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py ~/rt1218s1/probe/cutsN4/responses.json </dev/null; DRIVER_RC=$?
set -e
echo "driver rc=$DRIVER_RC"
cp ~/nvmodels/spark-ds41f/cache/weave-probe/*.jsonl ~/rt1218s1/probe/cutsN4/ 2>/dev/null || true
for f in e3_steps e3_layers e3_phases e4_sequence e2_decode_substep; do
  p=~/rt1218s1/probe/cutsN4/$f.jsonl
  if [ -s "$p" ]; then echo "$f lines=$(wc -l < $p | tr -d ' ') last=$(tail -n 1 $p)"; else echo "$f missing"; fi
done
grep -q '"phase": "e1_skipped"' ~/rt1218s1/probe/cutsN4/e3_phases.jsonl && echo "e1_skipped present"
python3 - <<'PY'
import json, pathlib
doc = json.load(open(pathlib.Path.home() / "rt1218s1/probe/cutsN4/responses.json"))
bad = [r["id"] for r in doc["results"] if not r.get("ok")]
long = next(r for r in doc["results"] if r["id"] == "long")
tokens = (long.get("usage") or {}).get("prompt_tokens")
print(f"responses_ok={not bad} bad={bad} long_prompt_tokens={tokens}")
assert not bad, bad
assert 16000 <= tokens <= 40000, tokens
PY
for f in e3_steps e3_layers e3_phases e4_sequence e2_decode_substep; do test -s ~/rt1218s1/probe/cutsN4/$f.jsonl; done
[ "$DRIVER_RC" = 0 ] || { echo "ABORT: driver rc=$DRIVER_RC"; exit 1; }
echo "cutsN4 gate ok"
EOF
```

期望：`boot rc=0`、`boot gate ok (cutsN4)`；`driver rc=0`；五个 JSONL 均非空、`e1_skipped present`；
`responses_ok=True bad=[]`，`long_prompt_tokens` 在 16000..40000；`cutsN4 gate ok`。不符：先 §5.5 取证
（`FAIL_ARM=cutsN4`），再走第 6 节。

### 5.4 多切点报告（硬门 + E3 信息）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-4-report.txt
set -e
cd ~/nvmodels/spark-ds41f
set +e
python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_multicut_report.py ~/rt1218s1/probe/controlA/responses.json ~/rt1218s1/probe/controlA ~/rt1218s1/probe/cutsN2 ~/rt1218s1/probe/cutsN4 </dev/null; rc=$?
set -e
echo "report rc=$rc"
exit $rc
EOF
```

期望：`weave multicut report: PASS`，`report rc=0`；输出包含：
- `PASS control 8192-row eager prefill wall records present` 与 `INFO control 8192-row prefill wall ms: ...`；
- 每个 N（cutsN2/cutsN4）`greedy responses identical to control (5 requests)`（**硬门**）、
  `N contiguous slices cover 0-40: ...`、`every woven step records N-1 slice->decode transitions`、
  `8192-row woven blocks recorded`、`each 8192-row block has N slices and N-1 decode substeps`；
- `INFO cutsN2 N=2 slices=0-11/11-40 slice_ms=... longest_slice_ms=... decode_substeps_per_block=[1] decode_total_ms=...
  block_wall_ms=... control_block_wall_ms=... wall_delta_pct=...`；
- `INFO cutsN4 N=4 slices=0-6/6-11/11-15/15-40 ... decode_substeps_per_block=[3] ...`。

任一 FAIL 或 `report rc` 非 0：这是负结果（包括 greedy 不一致这一硬门），先必要时 §5.5 取证，再走第 6 节恢复并汇报。

### 5.5 失败取证（任何启动/驱动/引擎失败，在 §6 之前执行）

把 `FAIL_ARM` 设为失败那次启动的 label（`controlA` / `cutsN2` / `cutsN4`；默认 `cutsN2`）。四节点容器日志与 `/tmp`
只在旧容器还存在时可读，必须在 `cluster stop` / `docker rm -f` 之前抓。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/5-5-failed.txt
FAIL_ARM=${FAIL_ARM:-cutsN2}
mkdir -p ~/rt1218s1
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f > ~/rt1218s1/failed-${FAIL_ARM}-\$(hostname).log 2>&1 || true; docker cp spark-ds41f:/tmp ~/rt1218s1/failed-${FAIL_ARM}-tmp-\$(hostname) 2>/dev/null || true" </dev/null
done
for n in spark-141e spark-a89f spark-2fe7; do
  scp -q $n:rt1218s1/failed-${FAIL_ARM}-\* ~/rt1218s1/ 2>/dev/null </dev/null || true
done
OUT=~/rt1218s1/failed-${FAIL_ARM}-first-error.txt
: > "$OUT"
for f in ~/rt1218s1/failed-${FAIL_ARM}-*.log; do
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

## 6. 恢复生产（硬门失败/超线/窗口结束都走这里）

若由启动门/驱动/引擎死亡触发：**确认已先跑 §5.5 失败取证**；未跑先补。把四节点检出回到 `PROD_SHA`
（`~/rt1218s1/prod-sha.txt`），从 `config/cluster.json` 启动并核对一致。清理缓存按第 5 轮待修 (a)：旧容器已停/删，
`docker exec` 只能打在恢复后的新容器；宿主 `rm -rf` 失败则容器内 rm，最后校验宿主路径消失。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1218s1/6-restore.txt
set -e
PROD_SHA=$(cat ~/rt1218s1/prod-sha.txt)
mkdir -p ~/rt1218s1
cd ~/nvmodels/spark-ds41f
ACTIVE=$(cat ~/rt1218s1/active-arm.txt 2>/dev/null || echo "")
[ -n "$ACTIVE" ] && ./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git checkout -q --detach $PROD_SHA; git branch -D site/s1-weave >/dev/null 2>&1 || true; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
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
- 取回证据到本机（只在恢复后）：本机 `~/rt1218s1/` 已有各 `ssh … | tee` 回执；再从 head 取回
  `~/rt1218s1/probe/`（`controlA`/`cutsN2`/`cutsN4` 的 responses 与 JSONL）与 `5-4-report.txt`。
  若跑过失败取证，再执行 `scp -r sparkeb1a:rt1218s1/failed-\* ~/rt1218s1/ </dev/null`（§6 之后）。
- 记下 `dsv41-watchdog.service` 状态，汇报里带四节点的最终状态。

## 8. 预先授权（哪些不需要中途停下）

- 第 1 节全部只读预检、1.4 打 bundle、2.2 写 hold、3.x 经 git bundle 中继并检出 `WINDOW_SHA`。
- 4.1 节点上离线 doctor/render（只读）；5.1–5.4 最多三次 `cluster start --replace --apply`、驱动 HTTP 请求、收集探针
  JSONL；§5.5 失败取证（四节点 `docker logs spark-ds41f` 重定向、`docker cp spark-ds41f:/tmp`、`scp` 回收到头节点）；
  清空/重建 `~/nvmodels/spark-ds41f/cache/weave-probe`；第 6 节恢复生产与清理该探针缓存目录（含在恢复后的运行容器里
  `docker exec spark-ds41f rm -rf /cache/weave-probe` 删 root 属主文件，无需逐轮再授权）；第 7 节收尾（按 `HOLD_END`）
  与 `failed-*` scp 回本机。
- 未列出的写操作（改文件、commit、push、sync、删 `.packed`、改配置）都不授权；遇到一律停下问协调员。

## 9. sudo 表

本窗口**没有 sudo 命令**。若某个需 sudo 的动作被派工提到，降级为不带 sudo 并报告；若工具因权限失败，停下问协调员，
不自行加 sudo。

## 10. 时间表（分钟；硬线默认 `WINDOW_HARD_MIN=90`，可调）

| 节 | 步骤 | 预计分钟 | 超时线 | 累计（正常） |
| --- | --- | ---: | --- | ---: |
| 1 | 预检与打包 | 6 | — | 6 |
| 2 | hold 与停产 | 5 | 12 轮在途门 | 11 |
| 3 | 中继与检出 | 4 | — | 15 |
| 4 | dev 挂载医生/render 核对 | 3 | — | 18 |
| 5.1 | Boot A 启动 + 驱动 + 收集 | 8 | — | 26 |
| 5.2 | Boot N=2 启动 + 驱动 + 收集 | 8 | — | 34 |
| 5.3 | Boot N=4 启动 + 驱动 + 收集 | 8 | — | 42 |
| 5.4 | 多切点报告 | 2 | — | 44 |
| 5.5 | 失败取证（仅失败分支） | 8 | — | 52（失败分支） |
| 6 | 恢复生产 | 6 | — | 50（正常）/ 58（失败分支） |
| 7 | 收尾 | 3 | — | 53（正常）/ 61（失败分支） |

预计全程：正常分支（Boot A + N=2 + N=4 + 报告）**53 分钟**；失败分支（任一 boot/驱动失败，走 §5.5 取证，跳过 5.3/5.4）
**51 分钟**（6+5+4+3+8+8+8+0+0+6+3）；表列分钟合计 61（各分支按行取用）。硬线 90 分钟。到硬线或任一 "开始前 left<25"
规则触发，跳到第 6 节。

## 11. 只有窗口能答

- 多切点语义：切点 `11` / `6,11,15` 下每片层范围与每两片间一个 decode 子步（N 片 → N−1 子步）是否在真实 4 路
  FULL graph + DSpark decode 子步下按序执行（`e4_sequence`、`e3_steps`、`e3_layers`）。
- 共享状态恢复：解码子步改写 `topk_indices_buffer` 前缀与 Engram hash/stage rows 后，下一片是否读到保存值：
  greedy 输出与 Boot A 逐请求相同（硬门），以及 `e2_buffers` 记录共享被覆盖而私有 clone 不变。
- 性能：每个 N 的各片 ms、最长片 ms、解码子步数与总 ms、整块 wall ms vs Boot A 同形状 8192 行 eager prefill wall。
- 成本：切点 11/6/11/15 下 Engram 层 14 落在后片时，重建 stage rows 的开销（`e3_layers` 层 14 与片 ms 可见）。
- 恢复后四节点状态、Engram `reused=True` 8 行、health/models、`doctor --live`。

## 12. 回执落盘

本机 `~/rt1218s1/` 应有：`0-dispatch.txt`、`1-start.txt`、`1-aliases.txt`、`1-precheck.txt`、`1-prod-sha.txt`、
`nodes-head.txt`、`1-relay-local.txt`、`2-watchdog.txt`、`2-hold.txt`、`2-stop.txt`、`3-relay.txt`、`4-mount-check.txt`、
`5-1-control-boot.txt`、`5-1-control-driver.txt`、`5-2-cuts-n2-boot.txt`、`5-2-cuts-n2-driver.txt`、
`5-3-cuts-n4-boot.txt`、`5-3-cuts-n4-driver.txt`、`5-4-report.txt`、`6-restore.txt`；失败时另有
`5-5-failed.txt` 与 `failed-*`。头节点 `~/rt1218s1/` 另有 `probe/{controlA,cutsN2,cutsN4}/` 与 `active-arm.txt`、
`prod-sha.txt`。
