# 窗口任务书：候选镜像 `spark-ds41f:tilelang-pfp4-A-1`（TileLang packed-fp4，方案 A 主线 / B 备选；spark-eb1a；拿到即执行）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-28-tilelang-packed-fp4/`（下称
`$E`）。结构照 `experiments/2026-12-16-copy31-image/window-brief.md`（候选任务书，item 101；`site/on-main` @
`05dc4e7f9` 上）：hold、只读预检、取提交打 bundle 都在停产之前；boot/恢复块同型复用。集群侧规则见仓库
`AGENTS.md`「Shared cluster windows」。模型行（派工与命令行两处一致）：`--agent omp --model local1api/glm-5.3-flash --effort high`。

**背景**：r4（item 160，2026-12-27）证明候选内核 `decode_w13_1bit`（`w13_fused_swiglu_1bit` 的 packed fp4
路径）在本站镜像的 TileLang v0.1.16（13 补丁）上**编译期**失败：`ValueError: mxf8f6f4 expects a_dtype and
b_dtype in ('e4m3', 'e5m2', 'e2m1') … got b_dtype=float4_e2m1fn`（`gemm_mma_sm120.py::_make_mma_emitter`）。
本窗口把 TileLang 栈升级到能编译它：**方案 A**（默认）= 本站 13 补丁 + 上游 `spark-ds41f-1221` 新增 9 个
（21 个；上游 `0015-compiler-snapshot-version` 换掉本站的 0013，snapshot 串变 `1e7d4783`）；**方案 B**（协调员
明确指定 `PFP4_PLAN=B` 时才用）= 只摘 0014 + 0018（15 个；本站 snapshot 串 `571c406f` 不变）。两方案的锁、臂、
补丁都已备好并通过离线检查；**本窗口只跑协调员派工时指定的那一个**。vLLM / nccl / tile_kernels / sparknet 四棵
树与生产逐字节相同（render 已证）。

**跑什么**：生产现在是 1214 权重、`spark-ds41f:copy31-image-1` 镜像（release `spark-ds41f-1214-copy31`，节点
检出在 `5fce41e4bf66` 或其后代）。本窗口构建新镜像 `spark-ds41f:tilelang-pfp4-A-1`（或 `-B-1`），在候选臂上：
① 启动门（镜像动、权重不动：8 行 `reused=True` 全 `written_bytes=0`，0 行 `reused=False`）；② **候选内核能编译**
（`compile_1bit.py`：候选包 `MoeExpertsV41Plan(...).declare_kernels()` 触发 `decode_w13_1bit` 的 JIT——本窗口的
主目的）；③ 两次启动的确定性对 12-15 的 12 行记录（`det_record.py`）；④ screen 套件对同日生产 dev 对照；⑤ dev 臂
对照（render 只差 dev 两 token）。②不过：恢复后停、报协调员，**不重试**。

**两个方案一次只跑一个**。派工变量：`PFP4_PLAN=A`（默认）或 `B`；镜像 tag、臂、锁由它选择。若协调员要求两个
都跑（罕见，时间×2），A 先跑完整门，B 只跑第 4 节（构建）+ 6.1 一次启动 + 6.2 编译探针 + 恢复，其余全跳。

流程：只读预检 → 取分支打 bundle（停产之前）→ hold 与停产 → 中继四节点 → 构建（prepare → image → distribute
→ 镜像门）→ 编译探针门（主目的，候选臂第一次启动后立刻做）→ 候选臂两次启动各六次确定性（硬门）→ screen 对
同日生产 dev 对照 → 恢复生产。**终点**：候选臂两轮门过、生产已恢复，大都督核对四节点之后窗口结束。编译探针
不过或任何即停条件成立：第 9 节恢复生产，然后汇报。

**臂**（都从 `WINDOW_SHA` 的检出启动；`$E` 由 `PFP4_PLAN` 代入 A 或 B）：

| 用途 | 配置文件 | 与生产形状的渲染差 |
| --- | --- | --- |
| 编译探针、确定性两次启动、最终在服 | `experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-$P.json`（无 dev） | 镜像名一处（`spark-ds41f:tilelang-pfp4-$P-1`） |
| screen 套件（引擎网格要 dev 模式） | `experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-$P-dev.json` | 只多 `--env VLLM_SERVER_DEV_MODE=1` 这一对 token |
| 同日生产对照 | `experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-prod-dev.json` | 对 `config/cluster.json` 也只差 dev 两 token |

**两道硬门**（数值写死，窗口 worker 不现定）：

1. **编译探针门（主目的，先于一切性能记录）**：候选臂第一次启动后，`docker exec` 容器跑
   `compile_1bit.py`（staging 已把候选包 371 个文件按 `MANIFEST.json` 的 sha256 逐个核对后放进
   `~/rtpfp428/probe/cand`，并 `docker cp` 进容器 `/probe/cand`）。期望末行 `ok`，rc 0；`compile-1bit.json` 里
   `has_decode_1bit=true`、`declare_kernels_s` 是正数。打印 `compile probe FAILED:`（rc 4）：**恢复后停**，把
   异常原文原样抄进 `escalation`，不重试、不做任何"再试一次别的形状"。
2. **确定性硬门**：候选臂两次启动各六次确定性，`det_compare.py` 比两次启动 rc=0 才过；不过 → 第 9 节。
   **记录项**：是否等于 12-15 的 12 行记录（`det_record.py`，`2567aa0de3e2…` 十二行；原件
   `experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt`）。TileLang 栈变了，**哈希预期
   与记录不同**：不等于不停机、不恢复，照常跑完并把输出写进回执，由大都督请业主定（这是**记录项不是门**，
   与 12-16 的方向相反，因为那个窗口镜像里 vLLM 不变；本窗口 TileLang 变了，确定性哈希由业主裁定）。

探针 shape 自检在 Mac 侧检查器里执行（`scripts/probe_shape_selfcheck.py`：无 torch 的 shape 模型跑探针的 scale
构造行，形状必须 3 维 [384,4608,160] / [384,5120,72]，契约行从候选 `scale_codes.py` 读出），`brief_check.py`
要求它 rc 0。

**吞吐/套件只记录不设线**：screen 套件（`config/suites/screen.json`：model、grid、c16、prefill 四步，约 18 分钟）
在候选 dev 臂与同日生产 dev 对照臂各跑一次，`sonar_table.py` 或 step 级对照表打印出来由大都督看；**这条链上
没有门**。编译探针与确定性才是门。

**hold 的处置**：恢复并核对后改写 rule 与 note、保留 `holder` 与 `since`、心跳继续（`keep`，同 12-16 的形状），
大都督核对四节点后由协调员撤。收尾**先停心跳进程 `hold.py`，再动 `~/spark-hold.json`**——本窗口 `keep`，心跳
不停：顺序是改写 hold 文本（8 节），心跳留着。

**派工前提**（给协调员读；缺一条就不派工）：分支 `aotsukiqx/tilelang-packed-fp4-prep` 已推到 fork，`WINDOW_SHA`
是它的完整 40 位；`PFP4_PLAN`（A 或 B）已明确；**执行前由协调员确认 hold 在**（沿用分支，见 2.2）；业主给定
`WINDOW_HARD_MIN`（时间表见第 11 节：跑完全部最少 118 分钟，默认硬线 170）。本窗口**按设计没有 sudo**
（第 10 节）；哪一步看起来绕不开 sudo，停下问。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`
（hostname `spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname
`spark-141e`，rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名
`spark-eb1a spark-141e spark-a89f spark-2fe7`。`spark-eb1a` 是主机名，不是本机别名。每个节点的检出在
`~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处，同名不同机：本机 `$RCP/`（新目录）：每个 `ssh … | tee $RCP/N-名字.txt` 的输出，
`tee` 在本机执行。头节点的 `~/rtpfp428/`：启动回执、确定性输出、套件输出目录、编译探针回执、核对文件，都在检出
之外。每一步记下起止时间（片段自带 `date -u`）。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒，之后
用 `echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc
送不过去），远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条
`./bin/spark …`、每条 `python3 …`、每条远端 `ssh -n` 都以 `</dev/null` 结尾。`pgrep`/`pkill` 一律方括号写法。
**判断一步是否结束只看它的 `rc=` 行，不看 `pgrep`**。

## 0. 硬规则

- 不改仓库里的任何文件、不 `git commit`（节点上没有 git 身份）、不向 `origin` push、不 `cluster sync`、不
  `--change-shape`、不用 rsync 推脏工作树、不删任何 `.packed`、不跑发布测试（本窗口不改 vLLM 树，发布测试门
  不适用；TileLang 只影响 JIT）。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停条件**（任一条成立：跳到第 9 节恢复当前生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 4.4 的镜像门不过（四节点 tag、image id、tilelang 树标签任一不对）；
  3. **6.2 的编译探针 rc=4**（`compile probe FAILED`）：这是主目的失败，恢复后停，异常原文进 `escalation`；
  4. 任何一次启动后的启动门（`boot-gate.sh`）退出非 0，或启动日志出现 `KernelNotPreparedError`；
  5. 6.4 的确定性硬门打印 `HARD GATE FAILED`（`det-compare rc` 不是 0）；`det-record rc` 不是 0 **不算**
     （TileLang 变了哈希预期不同，那是记录项，照常继续）；
  6. 7.2 的四节点核对任何一行 `FAIL` 或退出 6：生产已在候选臂上但没核对过，**同样走第 9 节恢复**，把 FAIL 行
     抄进汇报；
  7. 任何一步超过第 11 节表里的超时线；
  8. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 9 节，就跳到第 9 节。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1228b-tilelang-pfp4}"   # Mac 侧回执根（项目 _receipts/，绝不放 ~/；检查器模拟时覆盖）
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/tilelang-packed-fp4-prep 的 tip}"
PFP4_PLAN="${PFP4_PLAN:-A}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-170}"
case "$PFP4_PLAN" in A|B) ;; *) echo "ABORT: PFP4_PLAN is neither A nor B: $PFP4_PLAN"; exit 2 ;; esac
P=tilelang-A; [ "$PFP4_PLAN" = B ] && P=tilelang-B
E=experiments/2026-12-28-tilelang-packed-fp4
IMAGE="spark-ds41f:tilelang-pfp4-${PFP4_PLAN}-1"
CAND_ARM="$E/tp4-switched-${PFP4_PLAN}.json"
DEV_ARM="$E/tp4-switched-${PFP4_PLAN}-dev.json"
CTRL_ARM="$E/tp4-switched-prod-dev.json"
LOCK="$E/upstreams-${PFP4_PLAN}.lock.json"
case "$PFP4_PLAN" in
  A) TREE=8a2a6bc6baa90703ce70297d3ee3de577a9cb37e ;;
  B) TREE=36db66c4928409b994cb0dd097d63e63f6e12bf5 ;;
esac
mkdir -p $RCP
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "PFP4_PLAN=$PFP4_PLAN"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "IMAGE=$IMAGE"; echo "TREE=$TREE"; } | tee $RCP/0-dispatch.txt
```

`PROD_SHA` 在 1.3b 之后设：`PROD_SHA=$(…)`，值是 1.3b 那行 `prod_sha=` 后面的 40 位。`H_*` 哈希在 1.4 由函数设好。
`wait_rc` 在 1.4 的函数定义之后、第 2 节之前定义一次（本机函数，不碰节点），后面各步直接复用。

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee $RCP/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee $RCP/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检

（照候选任务书的 1.3，只改 tee 路径。此刻的生产：1214 权重、`spark-ds41f:copy31-image-1`。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-precheck.txt
mkdir -p ~/rtpfp428
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls -l --time-style=+%FT%TZ ~/nvmodels/DeepSeek-V4.1-Flash-1214/cache/engram/ 2>/dev/null | tail -3' </dev/null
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
| `~/spark-hold.json` | 在，holder 以 `大都督` 开头；由协调员确认沿用（2.2）。不在：问协调员后再按 2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`，且是 `5fce41e4bf66` 的后代（1.3b 判） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:copy31-image-1` |
| 镜像 tag 与 ID | `spark-ds41f:copy31-image-1`，`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`；`running true` |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |
| Engram 目录 | 每节点恰好两个 `.packed` 文件，rank 头 0、a89f 1、2fe7 2、141e 3，各约 26 GB。少一个：停下问协调员（少了的那个 rank 启动时会 `reused=False`） |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

**恢复的检出路径写死 `~/nvmodels/spark-ds41f`**：头节点上还有一个陈旧的 `~/projects/spark-ds41f`（1107 配方），
`cluster start` 的 fail-closed 检查会被它拒绝——本任务书所有节点侧检出命令都带 `-C ~/nvmodels/spark-ds41f` 或先
`cd ~/nvmodels/spark-ds41f`，第 9 节的恢复块也是。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-prod-sha.txt
cd ~/nvmodels/spark-ds41f
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee $RCP/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rtpfp428/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rtpfp428/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: the four nodes are not on one commit"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a "$SHA" || { echo "ABORT: $SHA does not descend from 5fce41e4bf66"; exit 5; }
grep -o '"promoted_baseline": "[^"]*"' ~/nvmodels/spark-ds41f/config/cluster.json
echo "$SHA" > ~/rtpfp428/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，`"promoted_baseline": "2026-12-16-spark-ds41f-1214-copy31"`，最后一行
`prod_sha=<40 位>`。把那一行里的 40 位设进你的 shell：`PROD_SHA=<40 位>`，并追加到 `$RCP/0-dispatch.txt`。
退出 3 / 4 / 5：停下问协调员。`5fce41e4bf66` 是 r4 记下的节点检出（copy31 release 提交）；它的后代也可以。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

放在停产之前：取分支要连 github.com，连不上时窗口不开，生产不动。整段放在一个函数里：检查不过时它打印原因并
返回，不关掉你的 shell（`T0`、`PROD_SHA` 后面还要用）。本机，在任意含 `fork` 远端的检出里（当前目录就是它）：

```sh
E=experiments/2026-12-28-tilelang-packed-fp4
pack_window_commit() {
  git fetch fork +aotsukiqx/tilelang-packed-fp4-prep:refs/pfp428/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/pfp428/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/pfp428/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a refs/pfp428/head || { git update-ref -d refs/pfp428/head; echo "the relay tip does not descend from 5fce41e4bf66"; return 1; }
  echo "commits over 5fce41e4bf66: $(git rev-list --count 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/pfp428/head)"
  git bundle create /tmp/pfp428.bundle 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/pfp428/head || { git update-ref -d refs/pfp428/head; return 1; }
  git update-ref -d refs/pfp428/head
  bundle_head=$(git bundle list-heads /tmp/pfp428.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_PROBE=$(git show "$WINDOW_SHA:$E/scripts/compile_1bit.py" | shasum -a 256 | cut -c1-64)
  H_DET=$(git show "$WINDOW_SHA:$E/scripts/det_record.py" | shasum -a 256 | cut -c1-64)
  H_STEP=$(git show "$WINDOW_SHA:$E/scripts/run-step.sh" | shasum -a 256 | cut -c1-64)
  H_LOCKA=$(git show "$WINDOW_SHA:$E/upstreams-A.lock.json" | shasum -a 256 | cut -c1-64)
  H_LOCKB=$(git show "$WINDOW_SHA:$E/upstreams-B.lock.json" | shasum -a 256 | cut -c1-64)
  H_ARMA=$(git show "$WINDOW_SHA:$E/tp4-switched-A.json" | shasum -a 256 | cut -c1-64)
  H_ARMB=$(git show "$WINDOW_SHA:$E/tp4-switched-B.json" | shasum -a 256 | cut -c1-64)
  H_CTRL=$(git show "$WINDOW_SHA:$E/tp4-switched-prod-dev.json" | shasum -a 256 | cut -c1-64)
  case "$H_BOOT $H_GATE $H_PROBE $H_DET $H_STEP $H_LOCKA $H_LOCKB $H_ARMA $H_ARMB $H_CTRL" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a kit file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_BOOT" = "05b2e3f0a7769aca6b5d96f76e4855bf5a1a375ed69fd844d982eecdcceaec6e" ] || { echo "boot-arm.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_BOOT)"; return 1; }
  [ "$H_GATE" = "ebb64aa517d2af58261d9bb8e34d3d06ef6cb8576418f31a2308a610e195992a" ] || { echo "boot-gate.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_GATE)"; return 1; }
  [ "$H_PROBE" = "de6233ac44a4b0ad981d25a68c33a6b342707703bb09472a9e03ef7584730d6e" ] || { echo "compile_1bit.py at WINDOW_SHA is not the script this brief checked (sha256 $H_PROBE)"; return 1; }
  [ "$H_DET" = "cb3d5e6aa074fa07a5326615ae3a0b3e2b5651555dea52b47cbb51c7db3cf8b5" ] || { echo "det_record.py at WINDOW_SHA is not the script this brief checked (sha256 $H_DET)"; return 1; }
  [ "$H_STEP" = "8f300f45c10063e630fa041189e328821bccced3a36a8cee13bdb4c27f7e0329" ] || { echo "run-step.sh at WINDOW_SHA is not the script this brief checked (sha256 $H_STEP)"; return 1; }
  [ "$H_LOCKA" = "89373c332a380e915b6c4ca15cdc8db3e4da2fe393a3eabfa4acdac47b1be8d8" ] || { echo "upstreams-A.lock.json at WINDOW_SHA is not the lock this brief checked (sha256 $H_LOCKA)"; return 1; }
  [ "$H_LOCKB" = "6e309ed16f4a5a0ac9dfa0850ac9b8e460ad95637c53aea7e83c5e918e6361e0" ] || { echo "upstreams-B.lock.json at WINDOW_SHA is not the lock this brief checked (sha256 $H_LOCKB)"; return 1; }
  [ "$H_ARMA" = "d69287a1536f5547e53cb99872d5b657d39ea219d0935511c19b9dd015bfbf44" ] || { echo "tp4-switched-A.json at WINDOW_SHA is not the arm this brief checked (sha256 $H_ARMA)"; return 1; }
  [ "$H_ARMB" = "355a295b199015811f81f62f1d186e96c991b2eb14c2be3fe2fd3cd61e05a703" ] || { echo "tp4-switched-B.json at WINDOW_SHA is not the arm this brief checked (sha256 $H_ARMB)"; return 1; }
  [ "$H_CTRL" = "847def62f8fa418f4bc2d386765282e9bf95d1c40dc8e459bff44c81bde5b482" ] || { echo "tp4-switched-prod-dev.json at WINDOW_SHA is not the arm this brief checked (sha256 $H_CTRL)"; return 1; }
  echo "bundle_head=$bundle_head commits_over_5fce41e4bf66=$(git rev-list --count 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..$WINDOW_SHA) H_BOOT=$H_BOOT H_GATE=$H_GATE H_PROBE=$H_PROBE H_DET=$H_DET H_STEP=$H_STEP H_LOCKA=$H_LOCKA H_LOCKB=$H_LOCKB H_ARMA=$H_ARMA H_ARMB=$H_ARMB H_CTRL=$H_CTRL" | tee $RCP/1-relay-local.txt
}
pack_window_commit
```

函数照候选任务书的 1.4，改这些：分支名与本地 ref（`aotsukiqx/tilelang-packed-fp4-prep`、`refs/pfp428/head`）；
祖先检查一条（`5fce41e4bf66`，r4 记下的节点检出，两方案 bundle 都以它为基点）；十个哈希各与一个字面量核对
（本窗口的五个脚本、两把锁、两个候选臂、生产 dev 对照臂在 `WINDOW_SHA` 上的 sha256），空输入 sha256 的守卫行
照旧。期望：`commits over 5fce41e4bf66` 大于等于 1（只记录）；回执一行里 `bundle_head=` 等于 `WINDOW_SHA`。
`git fetch` 失败可以隔几秒再试，最多 3 次，都算在第 1 步的超时线之内。检查不过：预检不过，不开窗。生产此时
还在跑，什么都不要动，问协调员。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee $RCP/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个
（沿用分支照候选任务书的 2.2，多个窗口跑过；它保留 `since`，只改写 holder、rule、note）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/2-hold.txt
set -e
mkdir -p ~/rtpfp428
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the tilelang-packed-fp4 candidate image window (item 160: TileLang pick, compile probe, determinism, screen); the holder restores production before closing."
hold["note"] = "experiments/2026-12-28-tilelang-packed-fp4/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the tilelang-packed-fp4 candidate image window (item 160: TileLang pick, compile probe, determinism, screen); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-28-tilelang-packed-fp4/window-brief.md; owner opened the window"
}
JSON
cat > ~/rtpfp428/hold.py <<'PY'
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
: > ~/rtpfp428/hb.log
nohup python3 ~/rtpfp428/hold.py >> ~/rtpfp428/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都
按 `unknown` 处理，最多等 2 分钟（12 次），仍不是 0 就以非零退出，**不停产**，立即回报。只有排空到 0 才执行
`cluster stop`。`cluster stop` 停服务也停 memguard。

生产在预检之后、这一步之前已经停了（容器的 `State.Running` 不是 `true`）：不跑在途门，也不跑 `cluster stop`，
打印 `production already stopped before 2.3`，用 `task-update` 报告，继续第 3 步。`cluster stop` 可重入。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/2-stop.txt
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

期望：`poll 1: in_flight=0`，`stop rc=0`；四节点 `containers=0 apps=0`。在途门以非零退出（`in_flight` 不是 0，或
是 `unknown`）：**不停产**，用 `escalation` 问大都督；等待的时间不计入下面各步的超时线。

## 3. 中继窗口提交到四个节点（T+5 到 T+6，预计 1 分钟）

四个节点都要检出 `WINDOW_SHA`：臂文件、锁、候选包（`candidate-package/`）、本窗口的脚本都在它里面。走 git
bundle，不走 `git pull`、不走 `cluster sync`。bundle 已在 1.4 做好（`/tmp/pfp428.bundle`）。本机对外只有 3.1 里
那一条 `scp`。

### 3.1 本机到头节点

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/pfp428.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/pfp428.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/pfp428.bundle sparkeb1a:/tmp/pfp428.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_LOCKA=$H_LOCKA H_LOCKB=$H_LOCKB H_ARMA=$H_ARMA H_ARMB=$H_ARMB bash -s" <<'EOF' | tee $RCP/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/pfp428.bundle $n:/tmp/pfp428.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/pfp428.bundle >/dev/null; git fetch -q /tmp/pfp428.bundle '+refs/pfp428/head:refs/heads/site/pfp428'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') lockA \$(sha256sum experiments/2026-12-28-tilelang-packed-fp4/upstreams-A.lock.json | cut -c1-64) lockB \$(sha256sum experiments/2026-12-28-tilelang-packed-fp4/upstreams-B.lock.json | cut -c1-64) armA \$(sha256sum experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json | cut -c1-64) armB \$(sha256sum experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-B.json | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行相同，每行 `<hostname> <WINDOW_SHA> dirty=0 lockA <H_LOCKA> lockB <H_LOCKB> armA <H_ARMA> armB
<H_ARMB>`，是 1.4 回执里的值。对不上：停，问协调员（生产已停，hold 保持）。

## 3b. 候选包 staging（T+6 到 T+7，预计 1 分钟）

编译探针的候选包不进镜像：staging 在头节点做，`docker cp` 进容器。先逐文件核对 sha256（`MANIFEST.json` 是
`spark-ds41f-1221:packages/spark_ds41` 的 371 个文件清单），全对才拷。

```sh
ssh sparkeb1a "E=$E bash -s" <<'EOF' | tee $RCP/3b-stage.txt
set -e
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
rm -rf ~/rtpfp428/probe.c3 && mkdir -p ~/rtpfp428/probe.c3/out/scripts
cp -R "$E/candidate-package" ~/rtpfp428/probe.c3/cand
mkdir -p ~/rtpfp428/probe.c3/cand/scripts
cp ~/nvmodels/spark-ds41f/$E/scripts/compile_1bit.py ~/rtpfp428/probe.c3/cand/scripts/
python3 - <<'PY'
import hashlib, json, pathlib, sys
root = pathlib.Path.home() / "rtpfp428/probe.c3/cand"
manifest = json.loads((root / "MANIFEST.json").read_text())
probe = pathlib.Path.home() / f"nvmodels/spark-ds41f/{E}/scripts/compile_1bit.py"
staged = root / "scripts/compile_1bit.py"
probe_sha = hashlib.sha256(probe.read_bytes()).hexdigest()
staged_sha = hashlib.sha256(staged.read_bytes()).hexdigest()
bad = []
for rel, want in sorted(manifest.items()):
    got = hashlib.sha256((root / rel).read_bytes()).hexdigest()
    if got != want:
        bad.append((rel, want, got))
if probe_sha != staged_sha:
    print(f"ABORT: staged compile_1bit.py differs from the checkout copy ({staged_sha} vs {probe_sha})")
    sys.exit(3)
if bad or len(manifest) != 371:
    print(f"ABORT: manifest mismatch: {len(bad)} bad of {len(manifest)} files")
    sys.exit(3)
print(f"probe script staged: sha256 {staged_sha} == checkout")
print(f"manifest ok: {len(manifest)} files verified")
PY
echo "staged ~/rtpfp428/probe.c3/cand"
EOF
```

期望：`manifest ok: 371 files verified`、`staged ~/rtpfp428/probe.c3/cand`。rc 3：候选包与 `MANIFEST.json` 不一致——
停，问协调员，不开窗（生产已停则保持停产）。

## 4. 构建（T+7 到 T+50，预计 43 分钟；本窗口的真重编是 TileLang）

三步都在头节点的检出里、从候选臂 `experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-$PFP4_PLAN.json`
出发，都用 `scripts/run-step.sh` 包起来 `nohup setsid` 起：输出进 `~/rtpfp428/build/logs/<步>.log`，结束时
`~/rtpfp428/build/rc/<步>.txt` 写一行 `rc=N start=<UTC> end=<UTC>`。等那一步只等这一行。每步的超时线就是它的
轮次数 × 10 秒。

### 4.1 `build prepare --lock`（T+7 到 T+15，预计 8 分钟，超时线 30 分钟）

```sh
ssh sparkeb1a "E=$E CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/4-1-prepare.txt
cd ~/nvmodels/spark-ds41f
R=~/rtpfp428/build; mkdir -p $R/logs $R/rc
[ -e $R/rc/prepare.txt ] && { echo "ABORT: $R/rc/prepare.txt already exists (an earlier attempt); rename it to prepare.attempt-K.txt only for a network retry under 4.1's rule"; exit 2; }
echo "HEAD $(git rev-parse HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l | tr -d ' ')"
nohup setsid bash "$E/scripts/run-step.sh" $R prepare ./bin/spark --cluster-config "$CAND_ARM" build prepare --lock --only tilelang >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc prepare 180 '$RCP/build/rc/prepare.txt' | tee $RCP/4-1-prepare-wait.txt
```

`wait_rc NAME ROUNDS PATH` 是本机小循环（第 1 步之后定义一次，后面各步复用）：每 10 秒 `ssh -n sparkeb1a` 读一次
那个 rc 文件，读到 `rc=` 开头的行就打印并返回 0，ROUNDS 轮到了没有就打印 `TIMEOUT` 返回 1：

```sh
wait_rc() {
  N=$1; ROUNDS=$2; P=$3
  for i in $(seq 1 "$ROUNDS"); do
    line=$(ssh -n sparkeb1a "cat $P 2>/dev/null" </dev/null) || line=""
    case "$line" in rc=*) echo "$line"; return 0 ;; esac
    sleep 10
  done
  echo "TIMEOUT waiting for $P"
  return 1
}
```

（函数定义本身跑在本机，不碰节点；`ssh -n … cat` 的远端读以 `</dev/null` 结尾。）

`prepare --lock --only tilelang` 取 TileLang 基座、打补丁（A 21 个 / B 15 个）、把算出的 patch head 与 tree 写回
锁、`source-<plan>.json` 和臂。本分支的锁离线已经这样算过，所以**期望它什么都不改写**。GitHub 不通时它会因
fetch 失败退出：重试规则只对网络错误（rc 不是 0 且 log 里有 `Could not resolve host` / `unable to access` /
`GnuTLS`），最多共 3 次。别的错误：停下问协调员。

```sh
ssh sparkeb1a "E=$E P=$P TREE=$TREE bash -s" <<'EOF' | tee $RCP/4-1-prepare-gate.txt
cd ~/nvmodels/spark-ds41f
R=~/rtpfp428/build
cat $R/rc/prepare.txt 2>/dev/null || { echo "ABORT: no rc line for prepare"; exit 3; }
tail -6 $R/logs/prepare.log
grep -q '^rc=0 ' $R/rc/prepare.txt || { echo "ABORT: build prepare --lock did not end with rc=0"; exit 3; }
D=$(git status --porcelain </dev/null | wc -l | tr -d ' ')
[ "$D" = 0 ] || { echo "ABORT: prepare rewrote committed files (dirty=$D); a lock commit is not planned"; git status --porcelain </dev/null; exit 4; }
TREE=""
for t in .work/build/tilelang-640fdcae3cd9-*/src/tilelang; do [ "$(git -C $t rev-parse 'HEAD^{tree}' </dev/null 2>/dev/null)" = "$TREE" ] && TREEPATH=$t; done
[ -n "$TREEPATH" ] || { echo "ABORT: no prepared TileLang tree has the expected tree $TREE"; exit 5; }
echo "prepared tree $TREEPATH head $(git -C $TREEPATH rev-parse HEAD </dev/null) tree $(git -C $TREEPATH rev-parse 'HEAD^{tree}' </dev/null)"
echo "$TREEPATH" > ~/rtpfp428/tilelang-tree.txt
echo "prepare gate ok"
EOF
```

期望：rc 行 `rc=0 …`；日志末尾有 `tilelang: prepared … (tree <TREE 前 12 位>)` 与 `build inputs ready`；`dirty=0`；
`prepared tree … tree $TREE`；`prepare gate ok`。退出 3（rc 不是 0）、4（锁被改写：不提交，停下问协调员）、5（没有
一棵树的 tree 匹配）：都走第 9 节。`build inputs ready` 只在全部源就绪时打印；本窗口 vLLM 已就绪、只
`--only tilelang` 新准备，若日志里出现了对 vLLM 的 fetch/apply 行：停下问协调员（`--only` 失效的征兆）。

### 4.2 `build image --apply`（T+15 到 T+40，预计 25 分钟，超时线 55 分钟）

改了 TileLang 的树，这是真构建：TileLang 的 wheel 从源码重编（C++/CUDA 模板），**15–20 分钟每节点是正常值**；
apt 阶段可能静默 10 分钟以上（缓冲的 RUN 输出），mtime 不新鲜不是卡死。它拒绝在服务运行时和不干净的检出上
构建：生产已停（2.3），检出干净（4.1 门）。

```sh
ssh sparkeb1a "E=$E CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/4-2-image.txt
cd ~/nvmodels/spark-ds41f
R=~/rtpfp428/build
[ -e $R/rc/image.txt ] && { echo "ABORT: $R/rc/image.txt already exists"; exit 2; }
nohup setsid bash "$E/scripts/run-step.sh" $R image ./bin/spark --cluster-config "$CAND_ARM" build image --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc image 330 '$RCP/build/rc/image.txt' | tee $RCP/4-2-image-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/4-2-image-gate.txt
R=~/rtpfp428/build
cat $R/rc/image.txt 2>/dev/null || { echo "ABORT: no rc line for image"; exit 3; }
tail -4 $R/logs/image.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/image.txt && echo "image gate ok" || { echo "ABORT: build image --apply did not end with rc=0"; exit 3; }
EOF
```

期望：`rc=0 …`，`image gate ok`。不是 0：走第 9 节。**不重试失败的构建**（除 4.1 的网络重试规则）。

### 4.3 `build distribute --apply`（T+40 到 T+47，预计 7 分钟，超时线 20 分钟）

```sh
ssh sparkeb1a "E=$E CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/4-3-distribute.txt
cd ~/nvmodels/spark-ds41f
R=~/rtpfp428/build
[ -e $R/rc/distribute.txt ] && { echo "ABORT: $R/rc/distribute.txt already exists"; exit 2; }
nohup setsid bash "$E/scripts/run-step.sh" $R distribute ./bin/spark --cluster-config "$CAND_ARM" build distribute --apply >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc distribute 120 '$RCP/build/rc/distribute.txt' | tee $RCP/4-3-distribute-wait.txt
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/4-3-distribute-gate.txt
R=~/rtpfp428/build
cat $R/rc/distribute.txt 2>/dev/null || { echo "ABORT: no rc line for distribute"; exit 3; }
tail -4 $R/logs/distribute.log | cut -c1-300
grep -q '^rc=0 ' $R/rc/distribute.txt && echo "distribute gate ok" || { echo "ABORT: build distribute --apply did not end with rc=0"; exit 3; }
EOF
```

### 4.4 镜像门（T+47 到 T+48，预计 1 分钟）

四节点都要有 `$IMAGE`，同一个镜像 ID，**TileLang** 树标签是 `$TREE`（方案 A `8a2a6bc6…`、B `36db66c4…`），
vLLM 树标签仍是生产的 `a3fc638f…`（本窗口不动 vLLM）。

```sh
ssh sparkeb1a "IMAGE=$IMAGE TREE=$TREE bash -s" <<'EOF' | tee $RCP/4-4-image-labels.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) tl=$(docker image inspect '"$IMAGE"' --format "{{index .Config.Labels \"local.spark-ds41f.tilelang.tree\"}}") vl=$(docker image inspect '"$IMAGE"' --format "{{index .Config.Labels \"local.spark-ds41f.vllm.tree\"}}") id=$(docker image inspect '"$IMAGE"' --format "{{.Id}}")"' </dev/null
done | tee ~/rtpfp428/image-labels.txt
TL=$(grep -c " tl=$TREE " ~/rtpfp428/image-labels.txt)
VL=$(grep -c " vl=a3fc638f0867c49f88a97484b66815d8f4b75126 " ~/rtpfp428/image-labels.txt)
ID=$(awk '{print $NF}' ~/rtpfp428/image-labels.txt | sort -u)
echo "nodes_tl=$TL nodes_vl=$VL tree=$TREE image_id=$ID"
[ "$TL" = 4 ] && [ "$VL" = 4 ] && [ "$(printf '%s\n' "$ID" | wc -l | tr -d ' ')" = 1 ] && echo "image labels gate ok" || { echo "ABORT: image $IMAGE is not the same build with tilelang tree $TREE and vllm tree a3fc638f0867 on all four nodes"; exit 3; }
EOF
```

期望：四行 `tl=$TREE vl=a3fc638f… id=sha256:…`，ID 四行相同，`nodes_tl=4 nodes_vl=4`，`image labels gate ok`。

## 5.（保留：本窗口没有发布测试门）

本窗口不改 vLLM 树，`release_tests` 门不适用；TileLang 只进 JIT。此节号保留给对齐 12-16 结构的读者：没有 5。

## 6. 候选臂（T+48 到 T+128，预计 80 分钟）

每个臂的启动都是同一段：`scripts/boot-arm.sh ARM 回执名 镜像`：`cluster start --replace --apply`，四节点容器
事实与 Engram 行写 `~/rtpfp428/boot-<回执名>.txt`，打印 `reused_true=… written_zero=… written_positive=…
reused_false=…`，再跑 `scripts/boot-gate.sh`（**镜像动权重不动：`reused_true=8 written_zero=8
written_positive=0 reused_false=0`**；核命令行里是 1214、镜像 tag 与 ID、profile 标签、dev 行 0 或 1）。退出码：
2 文件缺，3 Engram，4 命令行，5 镜像或 profile，6 环境，7 没在跑。`boot rc=0` 才往下。

**JIT 缓存命名空间变了**（TileLang 栈升级，同 11-26 `tilelang-0116` 先例：cold boot 699 s）：**启动等待按冷启动
写**——`cluster start` 内部的等待上限由 recipe 决定；`boot-arm.sh` 自己不设额外上限，第 11 节给 6.1 的超时线按
**冷启动 12 分钟**写。第一次候选启动几乎必然冷（新缓存命名空间），不要因 3–5 分钟没起来就判失败。

### 6.0 编译探针门（主目的；独立容器，生产已停、GPU 全空时跑；T+7 到 T+37，预计 8 分钟，超时线 30 分钟）

探针不在候选臂容器里跑：GB10 统一内存下编译探针与引擎不能同 GPU 共存（1228c 窗口 OOMKilled）。探针是
`docker run --rm` 的独立容器，在**生产已停、候选臂尚未启动、GPU 全空**的窗口里跑；这就是它放在 6.1 之前、
紧跟 3b staging 的原因。候选包在 3b 已 staged 到 `~/rtpfp428/probe.c3/cand`（371 文件 sha256 核过；探针脚本
不随候选包走：staging 另从检出 `cp` 进 `cand/scripts/compile_1bit.py` 并两侧 sha256 对比，见 3b 块）。
镜像带 vLLM ENTRYPOINT；不加 `--entrypoint bash`，镜像后的所有参数都成 vLLM 参数（1228d 窗口 D1）。
若 launch 块经工具传输后容器报 `cannot execute binary file`，把 launch 命令落成节点上的 `launch.sh` 再
`nohup` 执行（1228d D2）。

探针 v3 语义（`scripts/compile_1bit.py`，哈希 `H_PROBE`）：**编译先行**——`declare_kernels()` 在一切大分配之前
跑（它只读 `kernels()/_dispatches()/bind()`，不碰 `prepare_weights` 产物），编译的是 calls() 在此 geo 下声明的
**四个** *_1bit 内核（decode_w13_1bit、decode_w13_1bit_m1、decode_w2_1bit、decode_mega_1bit）。编译一过就把
`compile_ok=true` 落盘（后面 Stage 2 即使 OOM 也不丢主结果）；`declare_mem` 记编译前后的 GPU reserved/allocated
（读数，不是门）。Stage 2 是可选的合成权重 `prepare_weights`：OOM 或失败记 `stage2` 进 json，**不影响 rc**。
Stage 1 的异常仍是 rc 4（任务书的门靠它）。

```sh
ssh sparkeb1a "E=$E H_PROBE=$H_PROBE bash -s" <<'EOF' | tee $RCP/6-0-probe-stage.txt
set -e
date -u +%FT%TZ
GOT=$(sha256sum ~/nvmodels/spark-ds41f/$E/scripts/compile_1bit.py | cut -c1-64)
echo "checkout compile_1bit.py sha256=$GOT"
[ "$GOT" = "$H_PROBE" ] || { echo "ABORT: the checkout script is not the brief-checked compile_1bit.py"; exit 5; }
nohup setsid bash -c 'docker run --rm --name pfp4-probe --entrypoint bash --gpus all \
  -v ~/rtpfp428/probe.c3:/probe \
  -e TILELANG_CACHE_DIR=/probe/tlcache \
  spark-ds41f:tilelang-pfp4-A-1 \
  bash -c "cd /probe && /usr/bin/python3.12 /probe/cand/scripts/compile_1bit.py --package /probe/cand --out /probe/out/compile-1bit.json; echo \"probe rc=\$?\" > /probe/out/compile-1bit-rc.txt" \
  > ~/rtpfp428/probe.c3/out/compile-1bit-run.log 2>&1 < /dev/null' >/dev/null 2>&1 </dev/null &
sleep 3; echo "launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc probe 1800 '~/rtpfp428/probe.c3/out/compile-1bit-rc.txt' | tee $RCP/6-0-probe-wait.txt
```

（`wait_rc` 读头节点的 `~/rtpfp428/probe.c3/out/compile-1bit-rc.txt`，同 4.1 的小循环；容器名 `pfp4-probe`
跑完自删（`--rm`）。首编译器预热留 30 分钟。）

```sh
ssh sparkeb1a "H_PROBE=$H_PROBE bash -s" <<'EOF' | tee $RCP/6-0-probe-gate.txt
R=~/rtpfp428/probe.c3/out
cat $R/compile-1bit-rc.txt 2>/dev/null || { echo "ABORT: no rc line for the compile probe"; exit 3; }
tail -3 $R/compile-1bit-run.log
grep -q '^probe rc=0$' $R/compile-1bit-rc.txt || { echo "ABORT: the compile probe failed (rc not 0)"; exit 4; }
grep -q '"has_decode_1bit": true' $R/compile-1bit.json || { echo "ABORT: probe receipt lacks has_decode_1bit=true"; exit 5; }
grep -q '"compile_ok": true' $R/compile-1bit.json || { echo "ABORT: probe receipt lacks compile_ok=true"; exit 6; }
grep -q '"declare_mem"' $R/compile-1bit.json || { echo "ABORT: probe receipt lacks declare_mem"; exit 7; }
echo "compile gate ok"
EOF
```

期望：`probe rc=0`；`compile-1bit-run.log` 末行 `ok (ok)` 或 `ok (OOM (skipped))`（Stage 2 的结果不影响门）；
json 含 `has_decode_1bit=true`、`compile_ok=true`、`declare_mem`、`declare_kernels_s`；`compile gate ok`。
rc 4（Stage 1 编译失败，异常原文在 `compile-1bit.json` 的 `exception` 字段）：**第 9 节恢复，然后停**——异常
原文原样抄进 `escalation`，不重试、不换形状再试（编译器行为只能在 SM121 上验；这条是本窗口的主目的，业主
裁定后续）。rc 137（独立容器被杀，碰不到生产容器）：记 `~/rtpfp428/probe.c3/out/` 全文，**同 rc 4 路径**。
rc 3（在非 Linux 上跑的防护，不该发生）：同停。超时 30 分钟（TileLang JIT 编译单内核分钟级，四个内核 +
首编译器预热）：停，抄回执，走第 9 节。

### 6.1 候选臂，第一次启动：启动门（T+48 到 T+62，预计 14 分钟，超时线 12 分钟启动 + 门）

```sh
ssh sparkeb1a "E=$E CAND_ARM=$CAND_ARM IMAGE=$IMAGE bash -s" <<'EOF' | tee $RCP/6-1-cand-b1-boot.txt
bash ~/nvmodels/spark-ds41f/$E/scripts/boot-arm.sh "$CAND_ARM" cand-b1 "$IMAGE" </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`（末行 `boot gate ok (cand-b1)`，之前一行 `reused_true=8 written_zero=8 written_positive=0
reused_false=0`）。冷启动可能到 10–12 分钟（`tilelang-0116` 先例 699 s）；超过 12 分钟没到 `start rc=` 行：按超时
线走第 9 节。

（编译探针已移到 6.0：生产已停、GPU 全空时在独立容器里跑，先于候选臂启动。）

### 6.3 候选臂，第一次启动的六次确定性（T+75 到 T+88，预计 13 分钟）

```sh
ssh sparkeb1a "URL=http://127.0.0.1:8000 bash -s" <<'EOF' | tee $RCP/6-3-cand-b1-det.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428/cand/det-b1
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rtpfp428/cand/det-b1/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rtpfp428/cand/det-b1/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rtpfp428/cand/det-b1/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rtpfp428/cand/det-b1/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rtpfp428/cand/det-b1/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rtpfp428/cand/det-b1/r6g_txt.txt </dev/null
date -u +%FT%TZ
EOF
```

期望：六个文件都生成。 TileLang 栈变了，**这轮的哈希就是本栈自己的基线**（det-b1 与 det-b2 互比是门，与 12-15
记录比是记录项）。

### 6.4 候选臂，第二次启动：启动门、六次确定性、硬门（T+88 到 T+103，预计 15 分钟）

```sh
ssh sparkeb1a "E=$E CAND_ARM=$CAND_ARM IMAGE=$IMAGE bash -s" <<'EOF' | tee $RCP/6-4-cand-b2-boot.txt
bash ~/nvmodels/spark-ds41f/$E/scripts/boot-arm.sh "$CAND_ARM" cand-b2 "$IMAGE" </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`（这次应该是热启动：缓存命名空间已在 6.1 建立）。

```sh
ssh sparkeb1a "URL=http://127.0.0.1:8000 bash -s" <<'EOF' | tee $RCP/6-4-cand-b2-det.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428/cand/det-b2
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > ~/rtpfp428/cand/det-b2/lp1.txt </dev/null
python3 scripts/sonar_determinism.py $URL > ~/rtpfp428/cand/det-b2/lp2.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rtpfp428/cand/det-b2/txt1.txt </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > ~/rtpfp428/cand/det-b2/txt2.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > ~/rtpfp428/cand/det-b2/r6g_lp.txt </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > ~/rtpfp428/cand/det-b2/r6g_txt.txt </dev/null
date -u +%FT%TZ
cd ~/nvmodels/spark-ds41f
echo "== det-compare (HARD GATE: two boots of this build must agree)"
python3 experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rtpfp428/cand/det-b1 ~/rtpfp428/cand/det-b2 </dev/null; echo "det-compare rc=$?"
echo "== det-record (RECORD ONLY: TileLang changed, hashes are expected to differ from the 12-15 record)"
python3 experiments/2026-12-28-tilelang-packed-fp4/scripts/det_record.py experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rtpfp428/cand/det-b1 ~/rtpfp428/cand/det-b2 </dev/null; echo "det-record rc=$?"
EOF
```

期望：`det_compare.py` 十二行 `identical=True tokens=192`、`across det-b2 and det-b1: every run equals its
counterpart`、`det-compare rc=0`——**rc 不是 0 即硬门失败**（即停条件 5），抄输出走第 9 节。`det_record.py` 的
输出照抄进回执：12 行里 `DIFF` 行数 = 12 是**预期**（栈变了），`det-record rc` 不是 0 **不算失败**；但若 12 行里
出现 `DIFF` 之外的问题行（`FAIL`、`ERROR`、缺文件），停下问协调员。

### 6.5 screen 套件：候选 dev 臂 + 同日生产 dev 对照（T+103 到 T+122，预计 19 分钟）

screen 的引擎网格要 dev 模式：候选 dev 臂一次，生产 dev 对照臂一次（各 ~8 分钟，含启动）。两次启动各带启动门。

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM IMAGE=$IMAGE bash -s" <<'EOF' | tee $RCP/6-5-cand-dev-boot.txt
bash ~/nvmodels/spark-ds41f/$E/scripts/boot-arm.sh "$DEV_ARM" cand-dev "$IMAGE" 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM bash -s" <<'EOF' | tee $RCP/6-5-cand-screen.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config "$DEV_ARM" bench --suite screen --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand --output ~/rtpfp428/suites/screen/cand </dev/null; echo "cand screen rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a "E=$E CTRL_ARM=$CTRL_ARM bash -s" <<'EOF' | tee $RCP/6-5-ctrl-boot.txt
bash ~/nvmodels/spark-ds41f/$E/scripts/boot-arm.sh "$CTRL_ARM" ctrl-dev spark-ds41f:copy31-image-1 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a "E=$E CTRL_ARM=$CTRL_ARM bash -s" <<'EOF' | tee $RCP/6-5-ctrl-screen.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config "$CTRL_ARM" bench --suite screen --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ctrl --output ~/rtpfp428/suites/screen/ctrl </dev/null; echo "ctrl screen rc=$?"
date -u +%FT%TZ
EOF
```

期望：两个 `boot rc=0`、两个 `screen rc=0`。套件被热保护中止（`HALT:` 行）：记未测、不重跑、不加参数，抄行回报，
继续第 9 节。对照表（纯读文件，恢复后也能跑，`|| true`）：

```sh
ssh sparkeb1a "E=$E bash -s" <<'EOF' | tee $RCP/6-5-table.txt || true
cd ~/nvmodels/spark-ds41f
python3 scripts/sonar_table.py ~/rtpfp428/suites/screen/ctrl ~/rtpfp428/suites/screen/cand 2>&1 | tail -20 || echo "sonar_table needs same-suite runs; see per-step receipts"
EOF
```

（screen 与 release 套件不同名时 `sonar_table.py` 拒比：两条路都留了——表能出就出，不能出就把 `c16.json`、
`prefill.json` 的 step 值并排列进回执，由大都督看。这条**不是门**。）

## 7.（保留：对齐 12-16 结构；本窗口的恢复在第 9 节）

## 8.（保留：对齐 12-16 结构；本窗口没有收尾表）

## 9. 恢复生产（预计 6 分钟；硬线见第 11 节）

回到切换前的生产：停掉最后启动的那个臂 → 四节点退回 `PROD_SHA`（1.3b 记下的）→ 从它启动 → 核对。**不删任何
`.packed`**：权重没换，启动必须看到 8 行 `reused=True`。即停条件成立时也是这一节。检出路径写死
`~/nvmodels/spark-ds41f`（见 1.3b：头节点的 `~/projects/spark-ds41f` 是 1107 陈旧配方，`cluster start` 的
fail-closed 检查会被它拒绝——**不要用它**，本块全部命令显式 `~/nvmodels/spark-ds41f`）。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA E=$E bash -s" <<'EOF' | tee $RCP/9-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
ACTIVE=$(cat ~/rtpfp428/active-arm.txt 2>/dev/null || echo config/cluster.json)
echo "stopping what was started from $ACTIVE"
./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rtpfp428/restore-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rtpfp428/restore-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach $PROD_SHA </dev/null; git -C ~/nvmodels/spark-ds41f branch -D site/pfp428 >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rtpfp428/restore-checkouts.txt
[ "$(grep -c " $PROD_SHA dirty=0\$" ~/rtpfp428/restore-checkouts.txt)" = 4 ] || { echo "ABORT: a node is not back at $PROD_SHA clean; nothing started"; exit 4; }
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"
date -u +%FT%TZ
EOF
```

退出码：3 停不下来（什么都不启动，`escalation`）；4 有节点回不到 `PROD_SHA` 或不干净（什么都不启动；把
`restore-checkouts.txt` 抄进 `escalation`）；`restore start rc` 不是 0：`escalation`，不重试超过一次。

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee $RCP/9-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$')\"" </dev/null
done | tee ~/rtpfp428/verify-nodes.txt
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
done < ~/rtpfp428/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rtpfp428/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rtpfp428/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rtpfp428/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rtpfp428/restore-engram.txt)" 0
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

期望：每行 `PASS`，`problems=0`，`restore verify ok`，`doctor --live` 通过。任何 `FAIL` 行或退出 6：生产已经起来，
把 FAIL 行原样抄进 `escalation`，不要自己重启。

## 10. 收尾

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：
   `ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. hold `keep`：改写 rule 与 note、保留 `holder` 与 `since`、**心跳继续**（大都督核对四节点后由协调员撤）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/10-hold.txt
python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json on the copy31 image but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-28-tilelang-packed-fp4/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the tilelang-packed-fp4 candidate window (item 160); hold kept for the coordinator's four-node check"
hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
pgrep -af "[h]old.py"
EOF
```

3. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
mkdir -p $RCP/head
scp -r -q sparkeb1a:rtpfp428/build sparkeb1a:rtpfp428/probe 'sparkeb1a:rtpfp428/boot-*.txt' sparkeb1a:rtpfp428/cand sparkeb1a:rtpfp428/suites sparkeb1a:rtpfp428/image-labels.txt sparkeb1a:rtpfp428/tilelang-tree.txt sparkeb1a:rtpfp428/restore-*.txt sparkeb1a:rtpfp428/verify-nodes.txt sparkeb1a:rtpfp428/nodes-head.txt sparkeb1a:rtpfp428/prod-sha.txt sparkeb1a:rtpfp428/3b-stage.txt $RCP/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls $RCP/head
```

没全拷到：抄那一行，汇报里写明缺了什么，不重试超过一次，不往下追。

## 11. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败、一次 `scp` 失败）可以重跑同一步一次；连续两次失败即停。
- 4.1 的 `build prepare --lock` 因网络错误重试，最多共 3 次（4.1 的规则）。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续。
- 套件被热保护中止：记未测、不重跑、不加参数，回报后继续。
- 时间不够：只按第 12 节的规则跳过，跳过的步骤在汇报里单列。
- 不允许：改补丁、仓库文件；`--change-shape`；`cluster sync`；rsync 脏工作树；在节点上 `git commit`；删 `.packed`；
  重跑失败的构建步（除 4.1 的网络重试）或失败的启动超过一次；给套件加 6.5 参数之外的任何参数。

## 12. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`（权重不换），编译探针由用户 `colin` 的容器起，Engram 目录只 `ls -l`。任何
一步若看起来绕不开 sudo：停下问协调员，不自己加。`grep -n 'sudo'` 在本任务书正文里命中的行都是说明（本节与
硬规则），**命令行 0 条**；离线检查器 `scripts/brief_check.py` 逐块列出并断言这个数。

## 13. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、只读预检、记生产提交、取分支与打 bundle） | T+0 到 T+4 | 4 min | 10 min | 候选任务书实测约 4 分钟；Engram 只 `ls -l` |
| 2 hold 与停产 | T+4 到 T+5 | 1 min | 3 min | 候选任务书实测：hold 3 秒，停产约 10 秒 |
| 3 中继四节点（bundle ~11 MB + 候选包在检出里） | T+5 到 T+6 | 1 min | 3 min | 候选任务书实测约 34 秒 |
| 3b 候选包 staging + sha256 核对 | T+6 到 T+7 | 1 min | 3 min | 371 个文件的哈希在 M2 级机器分钟内 |
| 6.0 编译探针（独立容器，GPU 全空） | T+7 到 T+15 | 8 min | 30 min | 首编译器预热余量下的典型 5–10 分钟；r4 单内核编译秒级 |
| 4.1 `build prepare --lock --only tilelang` | T+15 到 T+23 | 8 min | 30 min | TileLang fetch+am 比小；候选任务书 4.1 是 12 分钟（748 补丁） |
| 4.2 `build image --apply` | T+23 到 T+48 | 25 min | 55 min | **TileLang wheel 真重编 15–20 分钟**（技能记录）+ apt 静默余量；12-01 的 vLLM 全量是 9.5–12 分钟 |
| 4.3 `build distribute --apply` | T+48 到 T+55 | 7 min | 20 min | 12-01 实测 6 分 16 秒（镜像 ~10 GB） |
| 4.4 镜像门 | T+55 到 T+56 | 1 min | 2 min | 四条 ssh，秒级 |
| 6.1 候选启动 1（冷，新 JIT 命名空间） | T+56 到 T+70 | 14 min | 12 min 启动线 | **11-26 tilelang-0116 先例：cold boot 699 s**；启动门+收集 2 分钟 |
| 6.3 确定性 6 次 | T+70 到 T+83 | 13 min | 25 min | 12-15 实测约 11 分钟 |
| 6.4 启动 2（热）+ 确定性 6 次 + 硬门 | T+83 到 T+98 | 15 min | 40 min | 热启动 73–95 s + 确定性 11 分钟 |
| 6.5 screen ×2（两臂各含启动） | T+98 到 T+117 | 19 min | 50 min | screen 一步 ~8 分钟（模型步 5 分钟为主）+ 两次启动 2–3 分钟 |
| 9 恢复与核对 | T+117 到 T+123 | 6 min | 15 min | 12-13 实测：停与退回 10 秒、启动 80 秒（复用 Engram）、核对 16 秒；留余量 |
| 10 收尾 | T+123 到 T+125 | 2 min | 4 min | 改写 hold 与取回证据约 1 分钟 |
| 硬线（默认） | T+165 | | | 派工可以用 `WINDOW_HARD_MIN` 改 |

全程预计 **125 分钟**。硬线默认 **T+165**：到线仍未开始第 9 节就跳到第 9 节。

**跳过规则（只在这里写一次）**。每一步开始之前算 `left = WINDOW_HARD_MIN - 已用分钟`。按预计时长，全程需要
125 分钟，留 40 分钟余量。时间不够时按这个顺序跳，条件不满足的那一份跳过，其余不跳；被跳过的套件不补跑，在
汇报里单列：

| 要开始的步 | 条件 | 依据（它之后必须做的最坏时长） |
| --- | --- | --- |
| 6.5 的 ctrl screen（候选 screen 已跑完） | `left >= 33` | ctrl boot 6 + ctrl screen 8 + 6.5 表 1 + 恢复 15 + 收尾 3 |
| 6.5 的 cand screen（boot 已做） | `left >= 25` | cand screen 8 + ctrl boot 6 + ctrl screen 8 + 表 1 + 恢复 15 + 收尾 3，超了就整节跳 |
| 6.5 整节（screen 两个都跳） | `left >= 30` | 恢复 15 + 收尾 3 + 已用浮余 12 |
| 9 恢复 | 总是在 `left >= 19` 时开始 | 恢复 15 + 收尾 3 |

按默认硬线 165 分钟和预计时长，各步开始时的 `left` 是：6.5 cand screen 的 67、6.5 ctrl screen 的 48，都在条件
之上。硬线取 125 分钟时：6.5 整节开始时 `left` 是 27，小于 30，**整节跳过**（screen 是记录项；编译探针与确定性
才是门），约 T+98 恢复。

## 14. 回执落盘与带回证据

- 本机 `$RCP/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-relay-local`、
  `2-watchdog`（若做了）、`2-hold`、`2-stop`、`3-relay`、`3b-stage`、`4-1-prepare`、`4-1-prepare-wait`、
  `4-1-prepare-gate`、`4-2-image`、`4-2-image-wait`、`4-2-image-gate`、`4-3-distribute`、`4-3-distribute-wait`、
  `4-3-distribute-gate`、`4-4-image-labels`、`6-0-probe-stage`、`6-0-probe-wait`、`6-0-probe-gate`、
  `6-1-cand-b1-boot`、`6-3-cand-b1-det`、`6-4-cand-b2-boot`、`6-4-cand-b2-det`、`6-5-cand-dev-boot`、
  `6-5-cand-screen`、`6-5-ctrl-boot`、`6-5-ctrl-screen`、`6-5-table`（若跑了）、`9-restore`、`9-verify`、`10-hold`；
  `head/`（取回的回执）。
- 头节点 `~/rtpfp428/`：`build/`（`logs/`、`rc/`）、`probe.c3/`（`cand/`、`out/compile-1bit-run.log`、
  `out/compile-1bit.json`、`out/compile-1bit-rc.txt`、`tlcache/`）、`tilelang-tree.txt`、`nodes-head.txt`、`prod-sha.txt`、
  `active-arm.txt`、`boot-*.txt`、`cand/det-b1/`、`cand/det-b2/`、`suites/screen/{cand,ctrl}/`、
  `restore-stopped.txt`、`restore-checkouts.txt`、`restore-engram.txt`、`verify-nodes.txt`、`hb.log`（新建心跳时）。
- 汇报里照抄：四节点别名核对；预检表每项的实际值；1.3b 的 `prod_sha=`；停产前后四节点 `containers=` 与在途
  读数；中继的四行；staging 的 `manifest ok` 行；构建三步的 rc 行与 prepare 门的输出；镜像门的四行；6.0 探针的
  rc 行与 `compile-1bit.json` 全文（含 `compile_ok`、`declare_mem`、`declare_kernels_s`、`stage2`）；每次启动的
  `reused_true=…` 行与 `boot gate ok`；6.4 两个脚本的完整输出与
  `det-… rc=`；6.5 的两个 screen rc 与表/并排值；9 节的 `restore verify ok` 与 Engram 三行；hold 的最终文本；
  每一步的起止时间与 rc；偏离、跳过和没做的步骤。
