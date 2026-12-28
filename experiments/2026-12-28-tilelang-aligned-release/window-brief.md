# item 173 第二轮窗口：TileLang 21 补丁候选（`spark-ds41f:tilelang-pfp4-A-1`）release 套件对照

本任务书的唯一读者是窗口当日的一个 one-shot worker：不开新分支、不问下一个问题，按节顺序执行，rc 与判读全部
落在回执里。离线检查器 `scripts/brief_check.py` 在 Mac 上全绿（基线 0 FAIL、变异全咬）是派工前提；它没跑过的块
不存在。只读调查与裁定依据见 `../../reports`（协调员侧）与本窗口 `DEVIATIONS.md`。

---

## 0. 硬规则与业主裁定

### 0.0 业主裁定（协调员 2026-12-28 传达，原文钉入，一字不改）

> **裁定 1 对照口径 = 折中**：对照 = `manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched{,-single-stream,-sampled}`（plan Q1）。窗口只跑候选两启动，不跑生产。**±3% 规则**：release 套件 c16 与 c8 两行，候选（boot1 与 boot2 中较快者对 12-16 记录的 `change`）**任一行 |change| > 3%** → 窗口内**追加生产两启动**（`tp4-switched-prod-dev.json`，三套件各一遍，硬线 260 → 370，写成**预授权**——不需再请示），用同日生产重做表格下 verdict。两行都在 ±3% 内 → 直接下结论。回执必须记 12-16 记录的内核（`1019-64k`）与今日内核（`uname -r` 实读），诚实记录，不隐藏。
>
> **裁定 2 判据 = 严**：c8 **或** c16 release tok/s 必须 `verdict == better` **且 change 的 ±95% CI 下界 > 0**（CI 不重叠）→ 才可进。`same` → **不进**（平不算理由）。`worse` → 不进。单项 prefill/poisson/stalls 劣化 >2% 且 CI 不重叠 → 不进。两项硬门（每步 failed 0；`greedy responses identical: 256/256`）一票否决。

裁定 1 的 +1.8 h 是按 skill 的 38 min release 估的；本站 12-16 实测 release 49.5 min（`suite.json` steps 合计）。
第 7 节的追加分支按**实测**给硬线 420（见 §12 与 DEVIATIONS.md 第 4 条）；`HARD_ESCALATE` 是 §0.1 的派工变量，
协调员可以在派工时改回 370。**420 的算术（派工问业主时的原文）**：420 = 260（默认硬线）+ 149（§7P 追加分支
的实测 T+ 表：ctrl 两启动 6 + 三套件 b1 78 + release b2 55 + 取回/两表/重判 7 + 恢复 6 ≈ 149，出处逐行见 §12
的 §7P 行）+ 11（余量 ~7%）。**若业主裁定 370**：370 − 260 = 110 min 给 §7P，按 §12 梯子依次裁——
  1. ctrl 的 sampled（22 min）与 single-stream（6 min）的 b1 都跑（它们在同日判里只是伴随，`left >= 100` 梯子
     原本就允许裁）；裁掉后同日判只下 release，ss/sampled 维持 12-16 记录对照（如实单列）；
  2. 仍不够（release b1 50 + ctrl b2 55 + 取回判读 13 + 恢复 6 = 124 > 110）→ 再裁 ctrl 的 release b2
     （`--no-reference-repeat` 单 boot 对照，verdict 置信降级，如实单列）；
  3. 不裁的底线：ctrl release b1（对照存在性本身）与恢复。270 min 处仍可完整下 release 同日判。

### 0.1 硬规则

- 不改仓库里的任何文件、不 `git commit`（节点上没有 git 身份）、不向 `origin` push、不 `cluster sync`、不
  `--change-shape`、不用 rsync 推脏工作树、**不删任何 `.packed`**（权重不换）、不跑发布测试（不改 vLLM 树；TileLang 只进 JIT）。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出，九步 0.0 s 假象）；存活检查只用 `/health` 与 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停条件**（任一条成立：跳到第 9 节恢复当前生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 4.4 的镜像门不过（四节点 tag、image id、tilelang 树标签任一不对）；
  3. 任何一次启动后的启动门（`boot-gate.sh`）退出非 0，或启动日志出现 `KernelNotPreparedError`；
  4. 6.x 套件中**同臂第二次**热保护中止（`FAIL: … thermal slowdown …` 行）：第一次中止按 §6 的重跑配额原地重跑
     一次；第二次 → 恢复、报 inconclusive，**不得判为劣化**（R4）；
  5. 9.2 的四节点核对任何一行 `FAIL` 或退出 6：生产已在候选臂上但没核对过，同样走第 9 节恢复，把 FAIL 行抄进汇报；
  6. 任何一步超过第 12 节表里的超时线；
  7. 硬线：到 T+`WINDOW_HARD_MIN`（触发 §7 分支后为 `HARD_ESCALATE`）仍未开始第 9 节，就跳到第 9 节。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。
- **rc 行规则**（1228e）：凡是会跑几分钟以上的命令（本任务书里是三个套件与它们的 wait），rc 由
  `run-step.sh` 落进节点侧 `rc/*.txt`，本机用 `wait_rc` 读回执；**套件命令行不出现 `; echo rc=$?` 形态**（
  `set -e` 会吞掉它；判读按回执文件，不按 rc 行）。启动门的 `boot rc=` 例外：`boot-arm.sh` 无 `set -e` 且自己
  已打印 `start rc=`，包装行照 1228d 原样。
- **release rc=1 puzzle**（R2，skill §5）：`release` 套件在本站可能 exit 1 而每步 `failed: 0`、无 `FAIL:`/
  `report:` 行。这不是 verdict：rc=1 且九步 exit 全 0 且日志无 `FAIL` 行 → 记录、表格照做、判读照 §8 走；
  rc=1 且有 `FAIL` 行 → 即停条件。
- **Mac 侧零 `~/`**：本机写入只经 `$RCP`。节点侧 `~/rtpfp428rel/`、`~/nvmodels`、`~/rtpfp428/` 是节点家目录，
  不受此规则约束。

### 0.2 派工时给的值（开工前先设，写进回执）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229a-tilelang-rel}"   # Mac 侧回执根（项目 _receipts/，绝不放 ~/；检查器模拟时覆盖）
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位），分支 aotsukiqx/tilelang-packed-fp4-prep 的 tip}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-260}"
HARD_ESCALATE="${HARD_ESCALATE:-420}"
HOLD_END="${HOLD_END:-keep}"   # 恢复后 hold 改写继续（协调员核对四节点后撤）；only 'keep' supported
case "$HOLD_END" in keep) ;; *) echo "ABORT: HOLD_END must be keep (the coordinator lifts the hold after the four-node check): $HOLD_END"; exit 2 ;; esac
E=experiments/2026-12-28-tilelang-aligned-release
E2=experiments/2026-12-28-tilelang-packed-fp4
IMAGE="spark-ds41f:tilelang-pfp4-A-1"
IMAGE_ID="sha256:24bf64b3e1ec7b6af556578706ae68c8df40d6eff3dabf14915407cac8941323"
TREE=8a2a6bc6baa90703ce70297d3ee3de577a9cb37e
VLLM_TREE=a3fc638f0867c49f88a97484b66815d8f4b75126
PROD_SHA=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a
PROD_IMAGE_ID="sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1"
CAND_ARM="$E2/tp4-switched-A-dev.json"
CTRL_ARM="$E2/tp4-switched-prod-dev.json"
REF_REL=manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched
REF_SS=manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream
REF_SM=manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-sampled
NODE_RT='~/rtpfp428rel'
mkdir -p "$RCP"
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HARD_ESCALATE=$HARD_ESCALATE"; echo "HOLD_END=$HOLD_END"; echo "IMAGE=$IMAGE"; echo "IMAGE_ID=$IMAGE_ID"; echo "TREE=$TREE"; echo "PROD_SHA=$PROD_SHA"; echo "PROD_IMAGE_ID=$PROD_IMAGE_ID"; echo "RCP=$RCP"; uname -s; } | tee "$RCP/0-dispatch.txt"
```

`wait_rc` 在 §1.4 之后定义一次（本机函数，不碰节点），第 6/7 节复用：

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

（函数定义本身跑在本机；`ssh -n … cat` 的远端读以 `</dev/null` 结尾。）

---

## 1. 准备与只读预检（T+0 到 T+6）

### 1.1 本机：开始时刻

```sh
date -u +%FT%TZ | tee "$RCP/1-start.txt"
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee "$RCP/1-aliases.txt"
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的只读预检（此刻的生产：1214 权重、`spark-ds41f:copy31-image-1`）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-precheck.txt
mkdir -p ~/rtpfp428rel
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls -l --time-style=+%FT%TZ ~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/ 2>/dev/null | tail -3; uname -r' </dev/null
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
| `~/spark-hold.json` | 在，holder 以 `大都督` 开头；由协调员确认沿用（§2.2）。不在：问协调员后再按 §2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | 四个相同、`dirty=0`，且是 `5fce41e4bf66` 的后代（1.3b 判） |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:copy31-image-1` |
| 镜像 tag 与 ID | `spark-ds41f:copy31-image-1`，`sha256:b159c80f8a3a…bcd1`；`running` |
| 容器的 profile 标签 | `config/cluster.json` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1214`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| Engram 目录 | 每节点恰好两个 `.packed` 文件，各约 26 GB。少一个：停下问协调员 |
| **每节点 `uname -r`** | 原文落回执（裁定 1：诚实记录今日内核；12-16 记录是 `7.0.0-1019-nvidia-64k` 时代，两臂同日同内核互测吸收它，记录不隐藏） |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1214` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 §2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 §2.1 停止；`inactive` / `not-found` 跳过 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`、`release_test_runner`；`hold.py` 只允许是从前窗口留下的那一个 |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交（恢复时回到它）

**恢复的检出路径写死 `~/nvmodels/spark-ds41f`**：头节点上还有一个陈旧的 `~/projects/spark-ds41f`（1107 配方），
`cluster start` 的 fail-closed 检查会被它拒绝——本任务书所有节点侧检出命令都带 `-C ~/nvmodels/spark-ds41f` 或先
`cd ~/nvmodels/spark-ds41f`，第 9 节的恢复块也是。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-prod-sha.txt
cd ~/nvmodels/spark-ds41f
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rtpfp428rel/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rtpfp428rel/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rtpfp428rel/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: the four nodes are not on one commit"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a "$SHA" || { echo "ABORT: $SHA does not descend from 5fce41e4bf66"; exit 5; }
grep -o '"promoted_baseline": "[^"]*"' ~/nvmodels/spark-ds41f/config/cluster.json
echo "$SHA" > ~/rtpfp428rel/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：四行 `<hostname> <40 位> dirty=0`，`"promoted_baseline": "2026-12-16-spark-ds41f-1214-copy31"`，最后一行
`prod_sha=<40 位>`。把那一行里的 40 位设进你的 shell：`PROD_SHA=<40 位>`，并追加到 `$RCP/0-dispatch.txt`。
退出 3 / 4 / 5：停下问协调员。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

放在停产之前：取分支要连 github.com，连不上时窗口不开，生产不动。本机，在含 `fork` 远端的检出里（当前目录就是它）。
哈希清单是本窗口节点侧依赖的**中继清单**（§1.5）：臂文件、启动脚本、run-step、judge 都只在窗口提交里，节点检出
（`PROD_SHA`）没有——它们经 bundle 到四节点。

```sh
pack_window_commit() {
  git fetch fork +aotsukiqx/tilelang-packed-fp4-prep:refs/tlrel/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/tlrel/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/tlrel/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a refs/tlrel/head || { git update-ref -d refs/tlrel/head; echo "the relay tip does not descend from 5fce41e4bf66"; return 1; }
  echo "commits over 5fce41e4bf66: $(git rev-list --count 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/tlrel/head)"
  git bundle create /tmp/tlrel.bundle 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/tlrel/head || { git update-ref -d refs/tlrel/head; return 1; }
  git update-ref -d refs/tlrel/head
  bundle_head=$(git bundle list-heads /tmp/tlrel.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_BOOT=$(git show "$WINDOW_SHA:$E2/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E2/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_STEP=$(git show "$WINDOW_SHA:$E2/scripts/run-step.sh" | shasum -a 256 | cut -c1-64)
  H_LOCKA=$(git show "$WINDOW_SHA:$E2/upstreams-A.lock.json" | shasum -a 256 | cut -c1-64)
  H_ARMA=$(git show "$WINDOW_SHA:$E2/tp4-switched-A.json" | shasum -a 256 | cut -c1-64)
  H_ARMAD=$(git show "$WINDOW_SHA:$E2/tp4-switched-A-dev.json" | shasum -a 256 | cut -c1-64)
  H_CTRL=$(git show "$WINDOW_SHA:$E2/tp4-switched-prod-dev.json" | shasum -a 256 | cut -c1-64)
  H_JUDGE=$(git show "$WINDOW_SHA:$E/scripts/judge.py" | shasum -a 256 | cut -c1-64)
  case "$H_BOOT $H_GATE $H_STEP $H_LOCKA $H_ARMA $H_ARMAD $H_CTRL $H_JUDGE" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a kit file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  echo "bundle_head=$bundle_head commits_over_5fce41e4bf66=$(git rev-list --count 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..$WINDOW_SHA) H_BOOT=$H_BOOT H_GATE=$H_GATE H_STEP=$H_STEP H_LOCKA=$H_LOCKA H_ARMA=$H_ARMA H_ARMAD=$H_ARMAD H_CTRL=$H_CTRL H_JUDGE=$H_JUDGE" | tee "$RCP/1-relay-local.txt"
}
pack_window_commit
```

期望：`commits over 5fce41e4bf66` 大于等于 1（只记录）；回执一行里 `bundle_head=` 等于 `WINDOW_SHA`，八个
`H_*` 各为 64 位十六进制。`git fetch` 失败可以隔几秒再试，最多 3 次。检查不过：预检不过，不开窗；生产此时还在
跑，什么都不要动，问协调员。哈希的**期望值**由检查器（`P-pack-hashes`）对照本仓 tip 现算并钉死——任务书不抄字
面哈希，防止 tip 前移后任务书变陈旧。

### 1.5 节点侧依赖清单（逐个：在节点检出里吗？不在 → 哪条路）

节点检出示 `PROD_SHA`（`git ls-tree -r PROD_SHA` 已逐个核对；检查器 P-node-deps-exist 重钉）：

| 节点侧路径 | 在 `PROD_SHA` 检出里？ | 运输 |
| --- | --- | --- |
| `bin/spark` | ✔ | 无需 |
| `config/cluster.json` | ✔ | 无需 |
| `config/sonar.json` | ✔ | 无需（bench 用它取 Sonar pin） |
| `config/suites/release-eb1a.json` | ✔ | 无需 |
| `config/suites/single-stream.json` | ✔ | 无需 |
| `config/suites/sampled.json` | ✔ | 无需 |
| `manifests/suites/2026-12-16-…-tp4-switched/`（release 记录 12 文件） | ✔ | 无需（今天节点不读它：表格在 Mac 做） |
| `manifests/suites/2026-12-16-…-tp4-switched-sampled/` | ✔ | 无需 |
| `manifests/suites/2026-12-16-…-tp4-switched-single-stream/` | **✘ 不在**（12-16 的 ss 记录是切换窗补录，PROD_SHA 之后才提交；只有 release/-sampled 在） | **无需**（表格在 Mac 做，Mac 工作树里有；节点检出不碰） |
| `scripts/sonar_table.py` | ✔ | 无需（同上，Mac 侧执行） |
| `$E2/tp4-switched-A-dev.json`（候选 dev 臂） | **✘** | bundle 中继（§1.4 `H_ARMAD` 钉字节，§3 验收行核 sha） |
| `$E2/tp4-switched-prod-dev.json`（对照 dev 臂，仅 §7 分支用） | **✘** | bundle 中继（`H_CTRL`） |
| `$E2/tp4-switched-A.json`（候选臂，boot-gate 的 profile 标签用 dev 臂——见 §6 说明） | **✘** | bundle 中继（`H_ARMA`，gate 只认启动所用的臂文件） |
| `$E2/upstreams-A.lock.json` | **✘** | bundle 中继（`H_LOCKA`；`cluster start` 的预检读它） |
| `$E2/scripts/boot-arm.sh` / `boot-gate.sh` / `run-step.sh` | **✘** | bundle 中继（`H_BOOT`/`H_GATE`/`H_STEP`） |
| `$E/scripts/judge.py` | **✘** | bundle 中继（`H_JUDGE`；Mac 侧执行，列表里占位以保证字节随窗口提交走） |
| Sonar 客户端（`config/sonar.json` pin `d430736e`） | 节点侧 `.work/sonar/` 由 bench 首跑自举 | 无需（1228d 同 pin 已在头节点物化过） |

中继清单的每一项在窗口提交（tip）里必须存在且字节等于 1.4 记下的哈希；§3 的四节点验收行把 `lockA/armA/armA-dev/ctrl`
四个 sha 打回，与 1.4 回执对表。**§7 分支的对照臂**也走同一次 bundle（窗口开始就全量中继，不在窗口中段再取）。

### 1.6 JIT 缓存冷热（R6，读 `cache status` 落回执）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-cache.txt
cd ~/nvmodels/spark-ds41f
./bin/spark --cluster-config config/cluster.json cache status </dev/null || echo "cache status unavailable: treat first candidate boot as COLD (1228b measured 1240.6 s)"
ls ~/nvmodels/spark-ds41f/cache/spark-ds41f/jit/ 2>/dev/null | head -5 || true
EOF
```

期望：能读出 TileLang JIT 缓存状态（1228d 同镜像已热启动过 3 次，预期命中）；读不出就按冷启动计时（1228b 实测
1240.6 s），不 abort。结果写进汇报。

---

## 2. hold 与停产（T+6 到 T+8）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee "$RCP/2-watchdog.txt"
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个
（沿用 1228 系列的 2.2：它保留 `since`，只改写 holder、rule、note）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/2-hold.txt
set -e
mkdir -p ~/rtpfp428rel
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the item-173 tilelang-aligned release-suite window; the holder restores production before closing."
hold["note"] = "experiments/2026-12-28-tilelang-aligned-release/window-brief.md; owner opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the item-173 tilelang-aligned release-suite window; the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-28-tilelang-aligned-release/window-brief.md; owner opened the window"
}
JSON
cat > ~/rtpfp428rel/hold.py <<'PY'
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
: > ~/rtpfp428rel/hb.log
nohup python3 ~/rtpfp428rel/hold.py >> ~/rtpfp428rel/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都
按 `unknown` 处理，最多等 2 分钟（12 次），仍不是 0 就以非零退出，**不停产**，立即回报。只有排空到 0 才执行
`cluster stop`。生产已停（容器 `State.Running` 不是 `true`）：不跑在途门也不停产，打印后继续（`cluster stop` 可重入）。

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

期望：`poll 1: in_flight=0`，`stop rc=0`；四节点 `containers=0 apps=0`。在途门以非零退出：**不停产**，用
`escalation` 问大都督；等待的时间不计入下面各步的超时线。

---

## 3. 中继窗口提交到四个节点（T+8 到 T+9）

四个节点都要检出 `WINDOW_SHA`：臂文件、锁、启动脚本、judge 都在它里面（§1.5 清单）。走 git bundle，不走
`git pull`、不走 `cluster sync`。bundle 已在 1.4 做好（`/tmp/tlrel.bundle`）。本机对外只有 3.1 里那一条 `scp`。

### 3.1 本机到头节点

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/tlrel.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/tlrel.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/tlrel.bundle sparkeb1a:/tmp/tlrel.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_LOCKA=$H_LOCKA H_ARMA=$H_ARMA H_ARMAD=$H_ARMAD H_CTRL=$H_CTRL bash -s" <<'EOF' | tee $RCP/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/tlrel.bundle $n:/tmp/tlrel.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/tlrel.bundle >/dev/null; git fetch -q /tmp/tlrel.bundle '+refs/tlrel/head:refs/heads/site/tlrel'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') lockA \$(sha256sum experiments/2026-12-28-tilelang-packed-fp4/upstreams-A.lock.json | cut -c1-64) armA \$(sha256sum experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json | cut -c1-64) armAdev \$(sha256sum experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A-dev.json | cut -c1-64) ctrl \$(sha256sum experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-prod-dev.json | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行相同，每行 `<hostname> <WINDOW_SHA> dirty=0 lockA <H_LOCKA> armA <H_ARMA> armAdev <H_ARMAD> ctrl
<H_CTRL>`，与 1.4 回执逐值相同。对不上：停，问协调员（生产已停，hold 保持）。

---

## 4. 镜像门（T+9；本窗口无构建）

镜像已在位（1228d 窗口构建并分发：四节点 `spark-ds41f:tilelang-pfp4-A-1`，同一 ID，TileLang 树 `8a2a6bc6…`，
vLLM 树仍是生产的 `a3fc638f…`）。此块只核对，不构建、不分发。

```sh
ssh sparkeb1a "IMAGE=$IMAGE IMAGE_ID=$IMAGE_ID TREE=$TREE VLLM_TREE=$VLLM_TREE bash -s" <<'EOF' | tee $RCP/4-4-image-labels.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) tl=$(docker image inspect '"$IMAGE"' --format "{{index .Config.Labels \"local.spark-ds41f.tilelang.tree\"}}") vl=$(docker image inspect '"$IMAGE"' --format "{{index .Config.Labels \"local.spark-ds41f.vllm.tree\"}}") id=$(docker image inspect '"$IMAGE"' --format "{{.Id}}")"' </dev/null
done | tee ~/rtpfp428rel/image-labels.txt
TL=$(grep -c " tl=$TREE " ~/rtpfp428rel/image-labels.txt)
VL=$(grep -c " vl=$VLLM_TREE " ~/rtpfp428rel/image-labels.txt)
ID=$(awk '{print $NF}' ~/rtpfp428rel/image-labels.txt | sed 's/^id=//' | sort -u)
echo "nodes_tl=$TL nodes_vl=$VL tree=$TREE image_id=$ID"
[ "$TL" = 4 ] && [ "$VL" = 4 ] && [ "$ID" = "$IMAGE_ID" ] && echo "image labels gate ok" || { echo "ABORT: image $IMAGE is not one build with tilelang tree $TREE and id $IMAGE_ID on all four nodes"; exit 3; }
EOF
```

期望：四行 `tl=$TREE vl=a3fc638f… id=sha256:24bf64b3…`，ID 四行相同且等于 `IMAGE_ID`，`nodes_tl=4 nodes_vl=4`，
`image labels gate ok`。（1228d 形态只核「四行同一 ID」；本窗口加核 ID 等于派工值——候选必须就是已过编译探针、
确定性、screen 的那一枚。）

---

## 5.（保留：本窗口没有发布测试门与编译探针）

镜像与补丁未变（1228d 已过编译探针 `compile_ok=true`、确定性 12/12 逐字节同生产记录、screen c16 278.69 vs
278.30 CI 重叠）。此节号保留给对齐 12-16 结构的读者：没有 5。

---

## 6. 候选 dev 臂与三个套件（T+10 到 T+115）

每个套件都在**候选 dev 臂**上跑（`tp4-switched-A-dev.json`：A 臂 + `VLLM_SERVER_DEV_MODE=1`；release 的引擎
网格步需要 dev collective RPC；12-16 对照记录本身也是 dev 臂量的，口径一致）。启动都是同一段：
`$E2/scripts/boot-arm.sh ARM NAME IMAGE 1`（第 4 参 DEV=1 → `boot-gate.sh` 断言每容器一条 dev 行 + Engram
`reused_true=8 written_zero=8 written_positive=0 reused_false=0`；镜像动权重不动）。退出码：2 文件缺，3 Engram，
4 命令行，5 镜像或 profile，6 环境，7 没在跑。**`boot rc=0` 才往下。**

套件执行纪律（rc 行规则）：`run-step.sh` 把命令挂后台、日志进 `logs/`、rc 进 `rc/<name>.txt`（一行
`rc=N start=… end=…`）；本机 `wait_rc NAME ROUNDS '节点rc路径'` 每 10 秒读一次。**判读按 rc 文件与日志尾部，
不按屏幕。** 等温穿插是墙钟不是风险：`--cool-below 0` 跳过 pre-run 冷却（fbdev ERROR 是四节点既有状态、无
fan-floor，600 s 冷却到不了 55 C；12-01 业主规则：141e 温度不作中止理由）；mid-run 热保护保留，第一次中止按
下面各套件的**一次重跑配额**原地重跑，第二次即停条件 4。

JIT 缓存：1228d 同镜像已热启动 3 次（80–100 s）；§1.6 的 `cache status` 回执若显示缓存被清，第一次启动按冷
1240 s 计（§12 的超时线已按冷启动给）。

### 6.1 候选 dev 臂，第一次启动（T+10）

```sh
ssh sparkeb1a "E2=$E2 CAND_ARM=$CAND_ARM IMAGE=$IMAGE bash -s" <<'EOF' | tee $RCP/6-1-cand-b1-boot.txt
bash ~/nvmodels/spark-ds41f/$E2/scripts/boot-arm.sh "$CAND_ARM" rel-b1 "$IMAGE" 1 </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`，前一行 `boot gate ok (rel-b1)`，之前一行 `reused_true=8 written_zero=8 written_positive=0
reused_false=0 … dev_mode_lines=1 x4 dev_expect=1`。

### 6.2 release 套件，boot 1（T+13 到 T+70，预计 ~50 min，超时线 90 min）

```sh
ssh sparkeb1a "E2=$E2 CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/6-2-rel-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428rel/rel
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/rel rel-b1 ./bin/spark --cluster-config "$CAND_ARM" bench --suite release --compare none --allow-mismatch --cool-below 0 --label cand --output ~/rtpfp428rel/suites/rel/cand >/dev/null 2>&1 </dev/null &
sleep 3
echo "rel-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc rel-b1 540 '~/rtpfp428rel/rel/rc/rel-b1.txt' | tee "$RCP/6-2-rel-b1-wait.txt"
```

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/6-2-rel-b1-gate.txt
R=~/rtpfp428rel/rel
LOG="$R/logs/rel-b1.log"
cat "$R/rc/rel-b1.txt" 2>/dev/null || { echo "ABORT: no rc line for rel-b1"; exit 3; }
tail -5 "$LOG" 2>/dev/null | head -3
# run-step.sh writes one line: "rc=N start=<UTC> end=<UTC>" — read the NUMBER, never a whole-line grep
grep -q '^rc=[0-9]* start=[0-9T:Z+-]* end=[0-9T:Z+-]*$' "$R/rc/rel-b1.txt" || { echo "ABORT: rc file is not run-step.sh's 'rc=N start=<UTC> end=<UTC>' line"; exit 4; }
RC=$(cut -d' ' -f1 "$R/rc/rel-b1.txt" | cut -d= -f2)
if [ "$RC" != "0" ]; then
  # the puzzle form (section 0.1): rc!=0 but every step exited 0 and no FAIL line — judged, not worded
  if grep -q '"summary": "sonar suite"' "$LOG" \
     && grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" \
     && grep -q '"failed": \[\]' "$LOG" \
     && ! grep -q 'FAIL:' "$LOG"; then
    echo "puzzle form: rc=$RC, every step exit 0, no FAIL line (section 0.1): record and continue"
  else
    echo "ABORT: rel-b1 rc=$RC with a failed step or FAIL line in the log"
    exit 4
  fi
fi
grep -q '"summary": "sonar suite"' "$LOG" || { echo "ABORT: rel-b1 log has no suite summary line"; exit 5; }
grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" || { echo "ABORT: rel-b1 ran a different suite than the 12-16 record (want 4dd968266ceb…)"; exit 6; }
grep -q '"failed": \[\]' "$LOG" || { echo "ABORT: rel-b1 reports failed steps"; exit 7; }
echo "rel-b1 gate ok"
EOF
```

期望：`rc=0`（或 0.1 节 puzzle 形态：rc≠0 但九步 exit 0 且无 `FAIL` 行 → 记录，继续）、`sonar suite` 汇总行、
`suite_sha256 = 4dd968266ceb…`（与对照记录同套件）、`"failed": []`、`rel-b1 gate ok`。rc 4/5/6/7 → 即停（除
puzzle 形态）。日志路径 `suites/rel/cand/` 里有九步 JSON；`model.json.gz`（corpus）在 boot 2 要用。

### 6.3 single-stream 套件，boot 1（同一次启动；T+70 到 T+77）

```sh
ssh sparkeb1a "E2=$E2 CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/6-3-ss-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428rel/ss
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/ss ss-b1 ./bin/spark --cluster-config "$CAND_ARM" bench --suite single-stream --compare none --allow-mismatch --cool-below 0 --label cand --output ~/rtpfp428rel/suites/rel-single-stream/cand >/dev/null 2>&1 </dev/null &
sleep 3
echo "ss-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc ss-b1 60 '~/rtpfp428rel/ss/rc/ss-b1.txt' | tee "$RCP/6-3-ss-b1-wait.txt"
```

期望：`rc=0`（超时线 12 min）。热保护中止：一次重跑配额（原样重跑本块），第二次即停。

### 6.4 sampled 套件，boot 1（同一次启动；T+77 到 T+100）

```sh
ssh sparkeb1a "E2=$E2 CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/6-4-sm-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428rel/sm
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/sm sm-b1 ./bin/spark --cluster-config "$CAND_ARM" bench --suite sampled --compare none --allow-mismatch --cool-below 0 --label cand --output ~/rtpfp428rel/suites/rel-sampled/cand >/dev/null 2>&1 </dev/null &
sleep 3
echo "sm-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc sm-b1 180 '~/rtpfp428rel/sm/rc/sm-b1.txt' | tee "$RCP/6-4-sm-b1-wait.txt"
```

期望：`rc=0`（超时线 30 min）。热保护中止：一次重跑配额，第二次即停。

### 6.5 候选 dev 臂，第二次启动（T+100）

```sh
ssh sparkeb1a "E2=$E2 CAND_ARM=$CAND_ARM IMAGE=$IMAGE bash -s" <<'EOF' | tee $RCP/6-5-cand-b2-boot.txt
bash ~/nvmodels/spark-ds41f/$E2/scripts/boot-arm.sh "$CAND_ARM" rel-b2 "$IMAGE" 1 </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`（热启动 80–100 s）。

### 6.6 release 套件，boot 2（`--corpus` 用 boot 1 的文本；T+103 到 T+160）

```sh
ssh sparkeb1a "E2=$E2 CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/6-6-rel-b2-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428rel/rel
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/rel rel-b2 ./bin/spark --cluster-config "$CAND_ARM" bench --suite release --corpus ~/rtpfp428rel/suites/rel/cand/model.json.gz --compare none --allow-mismatch --cool-below 0 --label cand-again --output ~/rtpfp428rel/suites/rel/cand-again >/dev/null 2>&1 </dev/null &
sleep 3
echo "rel-b2 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc rel-b2 540 '~/rtpfp428rel/rel/rc/rel-b2.txt' | tee "$RCP/6-6-rel-b2-wait.txt"
```

门块与 6.2 的门同形（`rel-b2`、`suites/rel/cand-again`）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/6-6-rel-b2-gate.txt
R=~/rtpfp428rel/rel
LOG="$R/logs/rel-b2.log"
cat "$R/rc/rel-b2.txt" 2>/dev/null || { echo "ABORT: no rc line for rel-b2"; exit 3; }
tail -5 "$LOG" 2>/dev/null | head -3
# run-step.sh writes one line: "rc=N start=<UTC> end=<UTC>" — read the NUMBER, never a whole-line grep
grep -q '^rc=[0-9]* start=[0-9T:Z+-]* end=[0-9T:Z+-]*$' "$R/rc/rel-b2.txt" || { echo "ABORT: rc file is not run-step.sh's 'rc=N start=<UTC> end=<UTC>' line"; exit 4; }
RC=$(cut -d' ' -f1 "$R/rc/rel-b2.txt" | cut -d= -f2)
if [ "$RC" != "0" ]; then
  # the puzzle form (section 0.1): rc!=0 but every step exited 0 and no FAIL line — judged, not worded
  if grep -q '"summary": "sonar suite"' "$LOG" \
     && grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" \
     && grep -q '"failed": \[\]' "$LOG" \
     && ! grep -q 'FAIL:' "$LOG"; then
    echo "puzzle form: rc=$RC, every step exit 0, no FAIL line (section 0.1): record and continue"
  else
    echo "ABORT: rel-b2 rc=$RC with a failed step or FAIL line in the log"
    exit 4
  fi
fi
grep -q '"summary": "sonar suite"' "$LOG" || { echo "ABORT: rel-b2 log has no suite summary line"; exit 5; }
grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" || { echo "ABORT: rel-b2 ran a different suite than the 12-16 record"; exit 6; }
grep -q '"failed": \[\]' "$LOG" || { echo "ABORT: rel-b2 reports failed steps"; exit 7; }
echo "rel-b2 gate ok"
EOF
```

### 6.7 single-stream / sampled，boot 2（T+160 到 T+190；§12 跳过梯子的第一级）

```sh
ssh sparkeb1a "E2=$E2 CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/6-7-b2-companions-launch.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/ss ss-b2 ./bin/spark --cluster-config "$CAND_ARM" bench --suite single-stream --compare none --allow-mismatch --cool-below 0 --label cand-again --output ~/rtpfp428rel/suites/rel-single-stream/cand-again >/dev/null 2>&1 </dev/null &
sleep 3
echo "ss-b2 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc ss-b2 60 '~/rtpfp428rel/ss/rc/ss-b2.txt' | tee "$RCP/6-7-ss-b2-wait.txt"
```

```sh
ssh sparkeb1a "E2=$E2 CAND_ARM=$CAND_ARM bash -s" <<'EOF' | tee $RCP/6-7-b2-sampled-launch.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/sm sm-b2 ./bin/spark --cluster-config "$CAND_ARM" bench --suite sampled --compare none --allow-mismatch --cool-below 0 --label cand-again --output ~/rtpfp428rel/suites/rel-sampled/cand-again >/dev/null 2>&1 </dev/null &
sleep 3
echo "sm-b2 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc sm-b2 180 '~/rtpfp428rel/sm/rc/sm-b2.txt' | tee "$RCP/6-7-sm-b2-wait.txt"
```

（两个 launch 块可合并成一次 ssh；分成两块是为了 §12 的梯子能单独跳 sampled b2。）

---

## 7. 取回候选运行与表格（Mac 侧；T+190 到 T+200）

表格在 **Mac** 上做：候选运行目录从节点取回 `$RCP/head/suites/`，对照记录直接读本仓（Mac 工作树三份记录齐全；
节点检出示 `PROD_SHA`，single-stream 记录不在其中，且节点检出必须保持 dirty=0——不能把记录拷进检出）。
`sonar_table.py` 的标签序是**候选在前、对照在后**（`pairs()`：labels[1] 是 reference）：

```sh
mkdir -p "$RCP/head/suites/rel" "$RCP/head/suites/rel-single-stream" "$RCP/head/suites/rel-sampled"
scp -r -q sparkeb1a:'rtpfp428rel/suites/rel/cand' sparkeb1a:'rtpfp428rel/suites/rel/cand-again' "$RCP/head/suites/rel/" </dev/null
scp -r -q sparkeb1a:'rtpfp428rel/suites/rel-single-stream/cand' sparkeb1a:'rtpfp428rel/suites/rel-single-stream/cand-again' "$RCP/head/suites/rel-single-stream/" </dev/null
scp -r -q sparkeb1a:'rtpfp428rel/suites/rel-sampled/cand' sparkeb1a:'rtpfp428rel/suites/rel-sampled/cand-again' "$RCP/head/suites/rel-sampled/" </dev/null
ls -R "$RCP/head/suites" | head -30
```

（每个 run 目录含 `suite.json`、九步 JSON 与 `model.json.gz`；`rel-b1` 的 `model.json.gz` 同时是 boot 2 的 corpus，
boot 2 的表不用它。）

三张表（`--no-reference-repeat`：12-16 记录只有一次 boot；`RECORD-ONLY` 后缀行照抄进汇报）：

```sh
cd "$(git rev-parse --show-toplevel)"
python3 scripts/sonar_table.py tlrel --suites-dir "$RCP/head/suites/rel" cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched cand-again --no-reference-repeat 2>&1 | tee "$RCP/8-table-release.txt"
python3 scripts/sonar_table.py tlrel-ss --suites-dir "$RCP/head/suites/rel-single-stream" cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream cand-again --no-reference-repeat 2>&1 | tee "$RCP/8-table-ss.txt"
python3 scripts/sonar_table.py tlrel-sm --suites-dir "$RCP/head/suites/rel-sampled" cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-sampled cand-again --no-reference-repeat 2>&1 | tee "$RCP/8-table-sm.txt"
```

期望：三张表都有 verdict 块；release 表的 `model behaviour` 块读 `greedy responses identical: 256/256`（裁定 2
的硬门之二）。`sonar_table.py` 拒绝 `suite_sha256` 不一致的输入——拒绝即停（套件漂移）。

内核注记行（裁定 1）：确认 `$RCP/1-precheck.txt` 里四节点 `uname -r` 已落，并在汇报里写一句「12-16 记录为
`7.0.0-1019-nvidia-64k` 时代；本窗两臂同日同内核；对照记录的绝对值受内核代差影响，±3% 判定按 change 与 CI
判，不按绝对 tok/s」。

---

## 8. 判读（Mac 侧，纯读文件；`judge.py` 的 sha 随窗口提交走，1.4 `H_JUDGE` 钉）

模型行为硬门由 **1228d 第 3 次窗口的确定性回执**承载：`_receipts/1228d-tilelang-pfp4/6-4-det-gates.txt`
（A-1 同一镜像 id `24bf64b3…` 两次启动各 6 次确定性、boot 互比 `every run equals its counterpart` +
`det-compare rc=0`、对 12-15 生产记录 `record: 12 of 12 lines equal` + `det-record rc=0`）。
`sonar_table.py` 从不打 greedy 行（那是已删除的 servebench_suite_table.py 的输出），12-16 记录也没留
`model.json.gz`——本窗口的表永远不含该行。det 文件是 Mac 侧**只读**回执（不是本窗口重跑确定性：
镜像未变、JIT 缓存同 tree，1228d 的 det 结论对同一 image id 有效，见 DEVIATIONS）。执行前把该文件
拷进 `$RCP`（0-dispatch 之后）：

```sh
cp /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1228d-tilelang-pfp4/6-4-det-gates.txt "$RCP/6-4-det-gates.txt"
sha256sum "$RCP/6-4-det-gates.txt" | tee -a "$RCP/0-dispatch.txt"
```

```sh
python3 "$E/scripts/judge.py" "$RCP/8-table-release.txt" "$RCP/6-4-det-gates.txt" | tee "$RCP/8-judge.txt"
```

`judge.py`（检查器用同一对文件测）读 argv[1] 表文本 + argv[2] det 回执，输出四类行，语义：

- `HARDGATE FAILED <why>`：det 回执 24 行 det-b1/det-b2 不是全 `identical=True`、缺 `every run equals its
  counterpart`（两块各一）、`det-compare rc` 或 `det-record rc` 非 0、缺 `record: 12 of 12 lines equal`，
  或表内任一 step failed 计数非 0 / 有 `FAIL:` 行 / `skipped: exit` —— 一票否决，输出后 `exit 3`；
- `ABOVE3 c16=<pct> c8=<pct> THRESH=3.0`：c16 或 c8 的 |change| > 3.0 → **打印 `ACTION: RUN SECTION 7-PROD`**（§7P
  的预授权分支）；
- `WORSEN-STEP <step> <pct>`：任一 prefill/poisson/stall 行 `worse` 且 |change| > 2.0 且 CI 不含 0 → 逐行打印；
  存在任一行 → **`VERDICT: NO-GO (worsening step)`**（judge 的实际输出行，exit 1）；
- `VERDICT: GO|NO-GO|CONTROL-NEEDED`：c8 或 c16 `better` 且 change−CI > 0 → `GO`；两者皆非 better 或 CI 含 0 →
  `NO-GO`（`same` 不进）；`worse` → `NO-GO`。`WORSEN-STEP` 或 `ABOVE3` 存在时 verdict 行改 `CONTROL-NEEDED` / 
  `NO-GO`（worsen 优先）。

## 7P. 预授权分支：±3% 触发后的同日生产对照（裁定 1；T+ 起 +160 min，硬线自动升 `HARD_ESCALATE`）

仅当 §8 打印 `ACTION: RUN SECTION 7-PROD` 时执行；预授权，不再请示。生产 dev 臂（`tp4-switched-prod-dev.json`）
两启动，三套件各一遍（boot 1 全三套件；boot 2 release + 按余量的伴随套件，§12 梯子）。release 的 `--corpus` 用
**ctrl boot 1 自己的** `model.json.gz`（生产臂的文本自洽，不与候选共 corpus——两臂文本不同源是预期，paired 比较
按 prompt 配对）。

### 7P.1 ctrl boot 1 与三套件

```sh
ssh sparkeb1a "E2=$E2 CTRL_ARM=$CTRL_ARM IMAGE=spark-ds41f:copy31-image-1 bash -s" <<'EOF' | tee $RCP/7p-ctrl-b1-boot.txt
bash ~/nvmodels/spark-ds41f/$E2/scripts/boot-arm.sh "$CTRL_ARM" ctrl-b1 "spark-ds41f:copy31-image-1" 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a "E2=$E2 CTRL_ARM=$CTRL_ARM bash -s" <<'EOF' | tee $RCP/7p-crel-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428rel/crel
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/crel crel-b1 ./bin/spark --cluster-config "$CTRL_ARM" bench --suite release --compare none --allow-mismatch --cool-below 0 --label ctrl --output ~/rtpfp428rel/suites/ctrl-rel/ctrl >/dev/null 2>&1 </dev/null &
sleep 3
echo "crel-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc crel-b1 540 '~/rtpfp428rel/crel/rc/crel-b1.txt' | tee "$RCP/7p-crel-b1-wait.txt"
```

```sh
ssh sparkeb1a "E2=$E2 CTRL_ARM=$CTRL_ARM bash -s" <<'EOF' | tee $RCP/7p-css-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428rel/css
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/css css-b1 ./bin/spark --cluster-config "$CTRL_ARM" bench --suite single-stream --compare none --allow-mismatch --cool-below 0 --label ctrl --output ~/rtpfp428rel/suites/ctrl-single-stream/ctrl >/dev/null 2>&1 </dev/null &
sleep 3
echo "css-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc css-b1 60 '~/rtpfp428rel/css/rc/css-b1.txt' | tee "$RCP/7p-css-b1-wait.txt"
```

```sh
ssh sparkeb1a "E2=$E2 CTRL_ARM=$CTRL_ARM bash -s" <<'EOF' | tee $RCP/7p-csm-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428rel/csm
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/csm csm-b1 ./bin/spark --cluster-config "$CTRL_ARM" bench --suite sampled --compare none --allow-mismatch --cool-below 0 --label ctrl --output ~/rtpfp428rel/suites/ctrl-sampled/ctrl >/dev/null 2>&1 </dev/null &
sleep 3
echo "csm-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc csm-b1 180 '~/rtpfp428rel/csm/rc/csm-b1.txt' | tee "$RCP/7p-csm-b1-wait.txt"
```

### 7P.2 ctrl boot 2 与 release again

```sh
ssh sparkeb1a "E2=$E2 CTRL_ARM=$CTRL_ARM IMAGE=spark-ds41f:copy31-image-1 bash -s" <<'EOF' | tee $RCP/7p-ctrl-b2-boot.txt
bash ~/nvmodels/spark-ds41f/$E2/scripts/boot-arm.sh "$CTRL_ARM" ctrl-b2 "spark-ds41f:copy31-image-1" 1 </dev/null; echo "boot rc=$?"
EOF
```

```sh
ssh sparkeb1a "E2=$E2 CTRL_ARM=$CTRL_ARM bash -s" <<'EOF' | tee $RCP/7p-crel-b2-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rtpfp428rel/crel
date -u +%FT%TZ
nohup setsid bash "$E2/scripts/run-step.sh" ~/rtpfp428rel/crel crel-b2 ./bin/spark --cluster-config "$CTRL_ARM" bench --suite release --corpus ~/rtpfp428rel/suites/ctrl-rel/ctrl/model.json.gz --compare none --allow-mismatch --cool-below 0 --label ctrl-again --output ~/rtpfp428rel/suites/ctrl-rel/ctrl-again >/dev/null 2>&1 </dev/null &
sleep 3
echo "crel-b2 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc crel-b2 540 '~/rtpfp428rel/crel/rc/crel-b2.txt' | tee "$RCP/7p-crel-b2-wait.txt"
```

（§7P 的伴随 b2 按 §12 梯子跳；形态与 6.7 同、臂与目录按本节替换。）

追加表格（同日对照替换 12-16 记录作 reference；四个标签 = 两臂两启动，reference-repeat 自动发现 `ctrl-again`）：

```sh
mkdir -p "$RCP/head/suites/rel-prod"
scp -r -q sparkeb1a:'rtpfp428rel/suites/ctrl-rel/cand' sparkeb1a:'rtpfp428rel/suites/ctrl-rel/cand-again' "$RCP/head/suites/rel-prod/" </dev/null
python3 scripts/sonar_table.py tlrel-prod --suites-dir "$RCP/head/suites/rel-prod" cand "$RCP/head/suites/rel-prod/ctrl" cand-again 2>&1 | tee "$RCP/8-table-release-prod.txt"
```

（reference 标签是取回的 ctrl boot 1 目录**路径**——`sonar_table.py` 对含 `/` 的标签按路径读；reference-repeat 由
`ctrl-again` 自动发现并平均两启动，故不带 `--no-reference-repeat`。）

然后重跑 §8 的第二形态（judge 读 `8-table-release-prod.txt`，verdict 规则同裁定 2；±3% 分支不再级联——同日对照
没有内核代差；`ABOVE3` 行在同日表上按 informative 记录，不触发任何分支）：

```sh
python3 "$E/scripts/judge.py" --same-day "$RCP/8-table-release-prod.txt" "$RCP/6-4-det-gates.txt" | tee -a "$RCP/8-judge.txt"
```

---

## 9. 恢复生产（预计 6 分钟）

回到切换前的生产：停掉最后启动的那个臂 → 四节点退回 `PROD_SHA`（1.3b 记下的）→ 从它启动 → 核对。**不删任何
`.packed`**：权重没换，启动必须看到 8 行 `reused=True`。即停条件成立时也是这一节。检出路径写死
`~/nvmodels/spark-ds41f`（见 1.3b：`~/projects/spark-ds41f` 是 1107 陈旧配方，不要用它）。

### 9.1 停臂、退回、启动

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee $RCP/9-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
ACTIVE=$(cat ~/rtpfp428rel/active-arm.txt 2>/dev/null || echo config/cluster.json)
echo "stopping what was started from $ACTIVE"
./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rtpfp428rel/restore-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rtpfp428rel/restore-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach $PROD_SHA </dev/null; git -C ~/nvmodels/spark-ds41f branch -D site/tlrel >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rtpfp428rel/restore-checkouts.txt
[ "$(grep -c " $PROD_SHA dirty=0\$" ~/rtpfp428rel/restore-checkouts.txt)" = 4 ] || { echo "ABORT: a node is not back at $PROD_SHA clean; nothing started"; exit 4; }
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"
date -u +%FT%TZ
EOF
```

退出码：3 停不下来（什么都不启动，`escalation`）；4 有节点回不到 `PROD_SHA` 或不干净（什么都不启动）；
`restore start rc` 不是 0：`escalation`，不重试超过一次。

### 9.2 四节点核对（dev=0、Engram 8/8/0/0、镜像与 ID、health）

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA PROD_IMAGE_ID=$PROD_IMAGE_ID bash -s" <<'EOF' | tee $RCP/9-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$')\"" </dev/null
done | tee ~/rtpfp428rel/verify-nodes.txt
while read -r line; do
  n=$(printf '%s\n' "$line" | awk '{print $1}')
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n HEAD" "$(f sha)" "$PROD_SHA"
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image tag" "$(f image)" spark-ds41f:copy31-image-1
  need "$n image id" "$(f id)" "$PROD_IMAGE_ID"
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n names 1214" "$(f is1214)" 1
  need "$n dev mode lines" "$(f dev)" 0
done < ~/rtpfp428rel/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rtpfp428rel/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rtpfp428rel/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rtpfp428rel/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rtpfp428rel/restore-engram.txt)" 0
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

期望：每行 `PASS`，`problems=0`，`restore verify ok`。任何 `FAIL` 行或退出 6：生产已经起来，把 FAIL 行原样抄进
`escalation`，不要自己重启。

---

## 10. 收尾

1. §2.1 停过 watchdog 的话恢复：`ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. hold `keep`（`HOLD_END=keep` 是派工常量）：改写 rule 与 note、保留 `holder` 与 `since`、心跳继续，协调员核对
   四节点后撤：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/10-hold.txt
python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json on the copy31 image but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-28-tilelang-aligned-release/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the item-173 tilelang-aligned release-suite window; hold kept for the coordinator's four-node check"
hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
pgrep -af "[h]old.py"
EOF
```

3. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
mkdir -p "$RCP/head"
scp -r -q sparkeb1a:'rtpfp428rel/rel' sparkeb1a:'rtpfp428rel/ss' sparkeb1a:'rtpfp428rel/sm' 'sparkeb1a:rtpfp428rel/boot-*.txt' sparkeb1a:'rtpfp428rel/*.txt' "$RCP/head/" </dev/null || echo "fetch receipts: not everything was copied"
ls "$RCP/head"
```

---

## 11. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`；Engram 目录只 `ls -l`。任何一步若看起来绕不开 sudo：停下问协调员。
`grep -n 'sudo'` 在正文里命中的行都是说明，命令行 0 条；检查器逐块断言。

---

## 12. 时间表与跳过梯子（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、预检、prod-sha、bundle、cache status） | T+0 到 T+6 | 6 min | 12 min | 1228d 实测预检 ~4 min + cache status |
| 2 hold 与停产 | T+6 到 T+8 | 2 min | 3 min | 1228d：hold 3 s，停产 10 s + 守护 |
| 3 中继四节点 | T+8 到 T+9 | 1 min | 3 min | 1228d 实测 ~34 s |
| 4 镜像门 | T+9 到 T+10 | 1 min | 2 min | 四条 ssh，秒级 |
| 6.1 候选启动 1（热，1228d 已建缓存命名空间） | T+10 到 T+13 | 3 min | 22 min（冷线） | 热 80–100 s；冷 1240.6 s（1228b） |
| 6.2 release b1 | T+13 到 T+70 | 50 min | 90 min | 12-16 记录九步 49.5 min + 等温 |
| 6.3 single-stream b1 | T+70 到 T+77 | 6 min | 12 min | 12-16 记录 6.0 min |
| 6.4 sampled b1 | T+77 到 T+100 | 22 min | 30 min | 12-16 记录 22.0 min |
| 6.5 候选启动 2 | T+100 到 T+103 | 3 min | 6 min | 热 |
| 6.6 release b2 | T+103 到 T+160 | 50 min | 90 min | 同 6.2 |
| 6.7 ss/sampled b2 | T+160 到 T+190 | 28 min | 45 min | 6+22 |
| 7 取回 + 三表 | T+190 到 T+197 | 7 min | 15 min | scp ~GB 级 + 表格分钟级 |
| 8 判读 | T+197 到 T+199 | 2 min | 5 min | 纯读文件 |
| 9 恢复与核对 | T+199 到 T+205 | 6 min | 15 min | 1228d：停 10 s、退回秒级、启动 84 s、核对 16 s |
| 10 收尾 | T+205 到 T+207 | 2 min | 4 min | hold 改写 + 取回 |
| 硬线（默认） | T+260 | | | 全程预计 207 min + 53 min 余量 |
| （§7P 触发后）ctrl b1 boot + 三套件 | +3 到 +81 | 78 min | 110 min | 50+6+22 |
| （§7P）ctrl b2 boot + release（伴随按余量） | +81 到 +136 | 55 min | 90 min | 50 + boot |
| （§7P）取回 + 两表 + 重判读 | +136 到 +143 | 7 min | 15 min | |
| （§7P）恢复与核对 | +143 到 +149 | 6 min | 15 min | |
| 硬线（升级） | T+420 | | | 260 + 149 + 11 余量；**裁定 1 的 370 按实测不足，DEVIATIONS 第 4 条** |

**跳过梯子（只在这里写一次）**。每步开始前算 `left = 硬线 − 已用分钟`，硬线 = `WINDOW_HARD_MIN`（触发 §7P 后
`HARD_ESCALATE`）；条件不满足的那一份跳过，其余不跳；被跳过的在汇报里单列，**verdict 影响见行末**：

| 要开始的步 | 条件 | 跳过的 verdict 影响 |
| --- | --- | --- |
| 6.7 的 sampled b2 | `left >= 210`（默认线）/ §7P 内 `left >= 60` | sampled verdict 无候选自身 repeat → 降级为「单 boot 对照，无 spread」，不阻塞 release 主判 |
| 6.7 的 ss b2 | `left >= 204`（默认线） | 同上（single-stream 同口径降级） |
| 6.7 整节 | `left >= 176` | 两个伴随套件都降级；release 判据不受影响 |
| 6.6 release b2 | **不允许跳** | 无噪声底 → 无 verdict，窗口记 failed（restore 照走） |
| §7P 的 ctrl 伴随套件 | §7P 内 `left >= 100` | 同日判只下 release；ss/sampled 维持 12-16 记录对照（如实单列） |
| §7P 的 ctrl release b2 | §7P 内 `left >= 66` | 同日 release verdict 失去 reference-repeat 平均（表自动退化并打印 why），置信降级，如实单列 |
| 9 恢复 | 总是 `left >= 19` 才开始 | 不跳 |

## 13. 回执落盘与带回证据

- 本机 `$RCP/*.txt`：`0-dispatch`、`6-4-det-gates`（1228d 回执拷贝，judge argv[2]）、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-cache`、`1-relay-local`、
  `2-watchdog`（若做了）、`2-hold`、`2-stop`、`3-relay`、`4-4-image-labels`、`6-1-cand-b1-boot`、
  `6-2-rel-b1-launch`、`6-2-rel-b1-wait`、`6-2-rel-b1-gate`、`6-3-ss-b1-launch`、`6-3-ss-b1-wait`、
  `6-4-sm-b1-launch`、`6-4-sm-b1-wait`、`6-5-cand-b2-boot`、`6-6-rel-b2-launch`、`6-6-rel-b2-wait`、
  `6-6-rel-b2-gate`、`6-7-b2-companions-launch`、`6-7-ss-b2-wait`、`6-7-b2-sampled-launch`、`6-7-sm-b2-wait`、
  `8-table-release`、`8-table-ss`、`8-table-sm`、`8-judge`、`9-restore`、`9-verify`、`10-hold`；`head/`（取回）。
- 头节点 `~/rtpfp428rel/`：`rel/`（`logs/`、`rc/`）、`ss/`、`sm/`、`suites/rel/{cand,cand-again}/`、
  `suites/rel-single-stream/{cand,cand-again}/`、`suites/rel-sampled/{cand,cand-again}/`、
  `boot-rel-b1.txt`、`boot-rel-b2.txt`（§7P 另有 `boot-ctrl-*.txt`、`suites/ctrl*/`）、`nodes-head.txt`、
  `prod-sha.txt`、`active-arm.txt`、`image-labels.txt`、`restore-stopped.txt`、`restore-checkouts.txt`、
  `restore-engram.txt`、`verify-nodes.txt`、`hb.log`。
- 汇报里照抄：四节点别名核对；预检表每项实际值（含每节点 `uname -r`）；1.3b `prod_sha=`；`cache status` 读数；
  停产前后 `containers=`；中继四行（sha 对表）；镜像门四行；每次 boot 的 `reused_true=…` 与 `boot gate ok`；每个
  套件的 rc 文件行 + 日志尾部 + 门输出；三张表的 verdict 块原文；judge 的完整输出；内核注记句；恢复的
  `restore verify ok` 与 Engram 三行；hold 最终文本；每步起止与 rc；偏离、跳过、§7P 是否触发及触发理由行
  （`ABOVE3 …` 原文）。

## 14. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 scp 失败）重跑同一步一次；连续两次失败即停。
- 生产在 §2.3 之前已经停了：不排空、不停产，报告后继续。
- 套件被热保护中止：同臂原样重跑一次；第二次中止即停（0.1 即停条件 4）。
- `release` rc=1 puzzle 形态（0.1 节定义）：不算失败，记录后继续。
- 时间不够：只按 §12 梯子跳，单列汇报。
- 不允许：改补丁、仓库文件；`--change-shape`；`cluster sync`；rsync 脏工作树；节点上 `git commit`；删 `.packed`；
  重跑失败的启动超过一次；给套件加本任务书列出的参数之外的任何参数；跳过 §1.4/§3/§4 的任何一道门。
