# 窗口任务书：m215 A/B 微基准（item 160 r5；独立容器形态；spark-eb1a；拿到即执行）

给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-27-m215-microbench/`（下称
`$E`）。结构照 `experiments/2026-12-28-tilelang-packed-fp4/window-brief.md`（tilelang-pfp4 任务书，同站同检出的
前一个窗口；本窗口不构建镜像、不动集群配置，只跑独立容器探针）。集群侧规则见仓库 `AGENTS.md`「Shared cluster
windows」。模型行（派工与命令行两处一致）：`--agent omp --model local1api/glm-5.3-flash --effort high`。

**背景**：r4（2026-12-27）在 `spark-ds41f:copy31-image-1` 的并排容器里证明：候选包 `spark_ds41.tilelang.moe`
能 import、能 prepare_weights（真 1214 checkpoint scale，selftest 10.3s/4.2s），但 A/B 死于 TileLang v0.1.16
（13 补丁）的 dtype 契约（`mxf8f6f4 expects a_dtype and b_dtype in ('e4m3','e5m2','e2m1') … got
b_dtype=float4_e2m1fn`）。**r5 形态**：两侧都在 `spark-ds41f:tilelang-pfp4-A-1`（21 补丁，四节点在位）里——
candidate/baseline 由**同一个候选包**用 kw 开关 `narrow_codes=True/False` 构造（r5 重设计裁定，只读轮方案
`/Users/colin/.orca/bots/bot-2/reports/2026-12-28-m215-ab-redesign/plan.md` 的 Q1）；A/B 数据在 r2–r4 之后仍是
**零**，本窗口的主目的就是把它拿到。基线的 `mid_min_routes` 是 `16×384=6144`（narrow_codes=False →
use_ws_mid=False），M≤15 全落 16 行 tile——与候选同 tile 高度，公平基线（裁定修正了方案里 513 的旧数）。

**跑什么**（全部在头节点 sparkeb1a 的独立容器里，生产已停、GPU 全空）：
① 第 0 步 selftest（两 plan True/False 各一次 prepare_weights + Q1 硬门 + x_rows sha 基准）；
② **6.0 M=2 单档 PAIRS=2 冒烟 gate**（R1/R6：dtype 契约与 mega 变体首调的第一次真跑；非 PASS 即停）；
③ 6.1 全阶梯 A/B（M∈{1,2,3,4,8,15,16,32}，每档 ≥30 对 AB + ≥30 对 BA）。
门只有两个：selftest `ok`、冒烟 gate PASS。异常原文进回执即停，**不重试、不换形状**。

**派工前提**（给协调员读；缺一条就不派工）：镜像 `spark-ds41f:tilelang-pfp4-A-1` 已在四节点在位（任务书背景），
`WINDOW_HARD_MIN` 由派工给出（时间表见第 11 节：跑完全部最少 62 分钟，默认硬线 90）。本窗口**按设计没有 sudo**。
**执行前由协调员确认 hold 在**（沿用分支，2.2 只改写 holder/rule/note）。

**节点与别名**。本机 ssh 配置里的头节点别名 `sparkeb1a`（hostname `spark-eb1a`）。本机片段一律
`ssh sparkeb1a 'bash -s' <<'EOF'`；头节点上执行的片段里，循环用主机名 `spark-eb1a`。头节点登录 shell 是 zsh：外层
ssh 不加 `-n`，远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾；片段里每条 `python3`、每条远端 `ssh -n` 都以
`</dev/null` 结尾；`pgrep` 一律方括号写法。**判断一步是否结束只看它的 rc 行/回执行，不看 pgrep**。

**留痕**分两处，同名不同机：本机 `$RCP/`（`_receipts/1228e-m215-ab/`，项目树内，绝不放 `~/`）：每个
`ssh … | tee $RCP/N-名字.txt` 的输出，tee 在本机执行。头节点的 `~/rtm215e/`：节点侧全部落盘（out 回执、缓存、
时间戳），都在检出之外。每步记起止时间；T+0 是开始第 1 步的时刻。

## 0. 硬规则

- 不改仓库里的任何文件、不 `git commit`、不向 `origin` push、不 `cluster sync`、不 `--change-shape`、不用 rsync、
  不删任何 `.packed`。
- **绝不允许 `docker exec` 进 `spark-ds41f`**；绝不并排（生产在服时跑探针）；探针只在停产窗口、空 GPU、独立容器
  （`docker run --rm`）里跑。r2d/r3 的外来 kill 与 1228c 的 OOM 都是这条的教训。
- 向集群做任何事之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停条件**（任一条成立：跳到第 9 节恢复当前生产，然后汇报）：
  1. 第 1 节预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 第 5 节 selftest 打印 `selftest FAILED:` 或 rc 不是 0（异常原文原样抄进 `escalation`）；
  3. 6.0 的冒烟 gate 非 PASS（gate 回执 `verdict` 不是 `PASS`，或容器 rc 非 0，或 first-call 超过 300 秒）；
     **不重试、不做任何「再试一次别的形状」**——这是本窗口的主目的失败；
  4. 6.1 全阶梯任何 gate 非 PASS 且未带 `--skip-gate`（驱动自己 rc 4 退出）；
  5. 任何一步超过第 11 节的超时线；
  6. 硬线：到 T+`WINDOW_HARD_MIN` 仍未开始第 9 节，就跳到第 9 节。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1228e-m215-ab}"   # Mac 侧回执根（项目 _receipts/，绝不放 ~/；检查器模拟时覆盖）
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-90}"
E=experiments/2026-12-27-m215-microbench
IMAGE="spark-ds41f:tilelang-pfp4-A-1"
NODE_RT=~/rtm215e
mkdir -p $RCP
{ echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "E=$E"; echo "IMAGE=$IMAGE"; echo "NODE_RT=$NODE_RT"; } | tee $RCP/0-dispatch.txt
```

候选包与 kit 脚本的 staging 全在 **§3**（r5.2/r5.3 现行流程）：**3.0 在 Mac 上** `git archive spark-ds41f-1221
packages/spark_ds41` 打 `cand-1221.tar` 并算 `H_CAND` 与四脚本 `H_*`；**3.1 scp 上去**（tar → `~/rtm215e/`、
四脚本 → `~/rtm215e/kit/`），节点先比对两端 sha（不符 ABORT rc 3）再 `tar -x --strip-components=2 -f` 解包——
**不依赖节点检出的任何 tag，也不读节点检出里的 kit**（头节点检出是生产 PROD_SHA `5fce41e4`，无
`spark-ds41f-1221` tag、无本 kit 的 scripts/）。解包后 `cand/` 直接是**外层目录的内容**（`pyproject.toml`、
`tests/`、与**包根 `cand/spark_ds41/`**，内含 `tilelang/moe.py`），与 tilelang-pfp4 的 `candidate-package/`
布局一致——驱动 `sys.path.insert` 的是**包根的父目录** `CAND_DIR=~/rtm215e/cand`，守卫查
`$CAND_DIR/spark_ds41/tilelang/moe.py`。镜像 tag 唯一：`spark-ds41f:tilelang-pfp4-A-1`。

## 1. 只读预检（T+0 到 T+2，预计 2 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee $RCP/1-start.txt
```

### 1.2 头节点上的只读预检（镜像门 + 停产前提）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-precheck.txt
mkdir -p ~/rtm215e
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
echo "== head node"; hostname
echo "== image gate (four nodes, the serving container's own facts)"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}')\"" </dev/null
done
echo "== probe-image gate: id + both tilelang labels, four nodes (r5.2 hard gate)"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) probe_id=\$(docker inspect spark-ds41f:tilelang-pfp4-A-1 --format '{{.Id}}') probe_tree=\$(docker inspect spark-ds41f:tilelang-pfp4-A-1 --format '{{index .Config.Labels \"local.spark-ds41f.tilelang.tree\"}}') probe_patchhead=\$(docker inspect spark-ds41f:tilelang-pfp4-A-1 --format '{{index .Config.Labels \"local.spark-ds41f.tilelang.patch-head\"}}')\"" </dev/null
done
echo "== checkpoint present"
test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"
echo "== free disk"
df -h ~ | tail -1
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 在，holder 以 `大都督` 开头；由协调员确认沿用（2.2）。不在：问协调员后再按 2.2 新建 |
| `~/spark-request.json` | 不存在 |
| 四节点生产容器 | `image=spark-ds41f:copy31-image-1 running=true`（生产还没停，这是镜像门之外的事实记录） |
| 探针镜像（r5.2 硬门，四节点逐一比对） | 每行 `probe_id=sha256:24bf64b3e1ec7b6af556578706ae68c8df40d6eff3dabf14915407cac8941323`、`probe_tree=8a2a6bc6baa90703ce70297d3ee3de577a9cb37e`、`probe_patchhead=a68050d3c5ebde2ac4645f637e186323ae8bf781`。任何一行缺值（`PROBE IMAGE ABSENT`/`<no value>`）或三个值任一不符：**即停条件 1**（预检与预期不符），问协调员 |
| 1214 权重 | `1214 weights present` |
| 磁盘 | 余量 > 60 GB（探针回执 + JIT 缓存；不够：停，问协调员） |

任何一项不符：停下问协调员，不即兴处理。

## 2. hold 与停产（T+2 到 T+3，预计 1 分钟）

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个
（沿用分支照 tilelang-pfp4 任务书的 2.2；它保留 `since`，只改写 holder、rule、note）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/2-hold.txt
set -e
mkdir -p ~/rtm215e
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the item-160 m215 standalone-container A/B microbench (r5); the holder restores production before closing."
hold["note"] = "experiments/2026-12-27-m215-microbench/window-brief.md; coordinator opened the window"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the item-160 m215 standalone-container A/B microbench (r5); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-27-m215-microbench/window-brief.md; coordinator opened the window"
}
JSON
cat > ~/rtm215e/hold.py <<'PY'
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
: > ~/rtm215e/hb.log
nohup python3 ~/rtm215e/hold.py >> ~/rtm215e/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 停产

生产在预检时是 running=true 才走到这里。在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0
才继续；读不到或缺行按 `unknown`，最多 12 次，仍不是 0 就非零退出，**不停产**。生产已经停了：打印
`production already stopped before 2.3`，继续第 3 步。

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

期望：`poll 1: in_flight=0`，`stop rc=0`，四节点 `containers=0 apps=0`。非 0 退出：**不停产**，`escalation` 问大都督。
检出路径**写死 `~/nvmodels/spark-ds41f`**（头节点的 `~/projects/spark-ds41f` 是 1107 陈旧配方，cluster stop/start 的
fail-closed 检查会拒绝它——不要用）。

## 3. staging（T+3 到 T+4，预计 1 分钟）

### 3.0 本机：打候选包 tar 并记 sha（r5.2：**不依赖节点检出的 tag**——协调员亲核 `~/nvmodels/spark-ds41f`
（PROD_SHA 5fce41e4）里 `git tag -l spark-ds41f-1221` 是 **0 个**，节点侧 `git archive spark-ds41f-1221 …` 会
`fatal: not a valid object name`。Mac 检出有该 tag（`archive | tar -t` 出 414 条目已验），在 Mac 上打 tar、
记 sha，与四脚本同一条 scp 路径上去。H_CAND 在本机算好写进回执，节点侧只做比对。）

```sh
E=experiments/2026-12-27-m215-microbench
git -C /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/aprime2-600k-c19 archive spark-ds41f-1221 packages/spark_ds41 > $RCP/cand-1221.tar </dev/null || { echo "ABORT: git archive failed (the Mac checkout lacks tag spark-ds41f-1221?)"; exit 1; }
H_CAND=$(shasum -a 256 $RCP/cand-1221.tar | cut -c1-64)
N_ENTRIES=$(tar -t < $RCP/cand-1221.tar | wc -l | tr -d ' ')
H_AB=$(shasum -a 256 $E/scripts/ab_interleave.py | cut -c1-64)
H_ST=$(shasum -a 256 $E/scripts/selftest_scales.py | cut -c1-64)
H_SC=$(shasum -a 256 $E/scripts/side_container.sh | cut -c1-64)
H_PC=$(shasum -a 256 $E/scripts/precheck.sh | cut -c1-64)
echo "H_CAND=$H_CAND entries=$N_ENTRIES H_AB=$H_AB H_ST=$H_ST H_SC=$H_SC H_PC=$H_PC" | tee $RCP/3-relay-local.txt
[ "$N_ENTRIES" -ge 400 ] || { echo "ABORT: the cand tar carries only $N_ENTRIES entries, want >= 400"; exit 1; }
```

期望：`H_CAND=<64 位> entries=414`（条目数以本机实测为准，≥400 即可）+ 四个 kit 脚本的 H_* 行（与本机
RESULTS 表一致）。失败：停，问协调员——不开窗。

### 3.1 头节点：传 tar 与四脚本（都从 Mac scp）、解包、两端 sha 比对

（r5.3：四脚本也走 Mac 侧 scp——**kit 自己的文件不在节点检出里**：节点检出是生产 PROD_SHA `5fce41e4`，
`git ls-tree 5fce41e4 experiments/2026-12-27-m215-microbench/scripts/` 是空的，kit 只在 fork 分支
`aotsukiqx/600k-c19-prep`（从 `2ac1de08` 起）。r5/r5.1 的 `cp ~/nvmodels/spark-ds41f/$E/scripts/$f` 四次全是
`cannot stat`，`set -e` 下 staging 即死；双端 sha 也在比两个不存在的路径。修法与 tar 同一条路：Mac 的
`$E/scripts/` 为源，先 `ssh mkdir -p ~/rtm215e/kit` 再 scp 直达 `kit/`，sha 比对用 Mac 侧算好的 H_AB/H_ST/
H_SC/H_PC（经 opener 转发，形式同 `H_CAND=$H_CAND`），节点不再读 `~/nvmodels/spark-ds41f/$E/`——brief 的
任何 sh 块都不再出现该子串。）

```sh
ssh sparkeb1a 'mkdir -p ~/rtm215e/kit ~/rtm215e/out ~/rtm215e/tlcache ~/rtm215e/cand' </dev/null || { echo "ABORT: mkdir on the head failed"; exit 1; }
scp -q $RCP/cand-1221.tar sparkeb1a:rtm215e/cand-1221.tar </dev/null || { echo "ABORT: scp of the cand tar failed"; exit 1; }
scp -q $E/scripts/ab_interleave.py $E/scripts/selftest_scales.py $E/scripts/side_container.sh $E/scripts/precheck.sh sparkeb1a:rtm215e/kit/ </dev/null || { echo "ABORT: scp of the kit scripts failed"; exit 1; }
ssh sparkeb1a "E=$E H_CAND=$H_CAND H_AB=$H_AB H_ST=$H_ST H_SC=$H_SC H_PC=$H_PC bash -s" <<'EOF' | tee $RCP/3-stage.txt
set -e
date -u +%FT%TZ
GOT=$(sha256sum ~/rtm215e/cand-1221.tar | cut -c1-64)
echo "cand tar sha256=$GOT (want $H_CAND)"
[ "$GOT" = "$H_CAND" ] || { echo "ABORT: the cand tar differs from the Mac value ($GOT vs $H_CAND)"; exit 3; }
rm -rf ~/rtm215e/cand
mkdir -p ~/rtm215e/cand
tar -x --strip-components=2 -C ~/rtm215e/cand -f ~/rtm215e/cand-1221.tar
test -f ~/rtm215e/cand/spark_ds41/tilelang/moe.py || { echo "ABORT: staged tree has no spark_ds41/tilelang/moe.py"; exit 3; }
echo "staged $(find ~/rtm215e/cand -type f | wc -l | tr -d ' ') files; moe.py sha256=$(sha256sum ~/rtm215e/cand/spark_ds41/tilelang/moe.py | cut -c1-64)"
kit_sha() { sha256sum ~/rtm215e/kit/$1 | cut -c1-64; }
[ "$(kit_sha ab_interleave.py)" = "$H_AB" ] || { echo "ABORT: kit ab_interleave.py differs from the Mac value ($(kit_sha ab_interleave.py) vs $H_AB)"; exit 3; }
[ "$(kit_sha selftest_scales.py)" = "$H_ST" ] || { echo "ABORT: kit selftest_scales.py differs from the Mac value ($(kit_sha selftest_scales.py) vs $H_ST)"; exit 3; }
[ "$(kit_sha side_container.sh)" = "$H_SC" ] || { echo "ABORT: kit side_container.sh differs from the Mac value ($(kit_sha side_container.sh) vs $H_SC)"; exit 3; }
[ "$(kit_sha precheck.sh)" = "$H_PC" ] || { echo "ABORT: kit precheck.sh differs from the Mac value ($(kit_sha precheck.sh) vs $H_PC)"; exit 3; }
echo "kit ab_interleave.py sha256=$(kit_sha ab_interleave.py)"
echo "kit selftest_scales.py sha256=$(kit_sha selftest_scales.py)"
echo "kit side_container.sh sha256=$(kit_sha side_container.sh)"
echo "kit precheck.sh sha256=$(kit_sha precheck.sh)"
echo "staged ~/rtm215e/cand + ~/rtm215e/kit"
EOF
```

期望：`cand tar sha256=…` 与 3.0 的 `H_CAND` 一致（**verify 在 extract 之前**）、`staged N files`、moe.py 一行
sha、四个 kit 文件各一 `ABORT` 门过 + sha 行（与 3.0 回执里的 H_AB/H_ST/H_SC/H_PC 一致）、
`staged ~/rtm215e/cand + ~/rtm215e/kit`。rc 3：staging 不完整或任一 sha 比对不符——停，问协调员（生产已停则
保持停产）。**brief 的任何 sh 块不再依赖节点检出的 tag，也不再读 `~/nvmodels/spark-ds41f/$E/`。**

## 4.（保留：本窗口没有构建步）

镜像已在四节点（1.2 镜像门核过）。此节号保留给对齐 tilelang-pfp4 结构的读者：没有 4。

## 5. 第 0 步 selftest（独立容器；生产已停、GPU 全空；T+4 到 T+14，预计 10 分钟，超时线 25 分钟）

### 5.1 空 GPU 断言，然后 selftest

```sh
ssh sparkeb1a "E=$E IMAGE=$IMAGE NODE_RT=$NODE_RT bash -s" <<'EOF' | tee $RCP/5-selftest.txt
set -e
date -u +%FT%TZ
bash ~/rtm215e/kit/precheck.sh || { echo "ABORT: precheck failed; not firing the probe"; exit 3; }
export TILELANG_CACHE_DIR=$NODE_RT/tlcache
export CAND_DIR=$NODE_RT/cand
export OUT=$NODE_RT/out
export IMAGE
export M215_CHECKPOINT_DIR=/hub/DeepSeek-V4.1-Flash-1214
bash ~/rtm215e/kit/side_container.sh selftest; RC=$?
echo "selftest rc=$RC"
echo "--selftest.json--"
cat $OUT/probe-out/selftest.json 2>/dev/null || echo "NO selftest.json"
grep -q '"has_decode_1bit": {' $OUT/probe-out/selftest.json || { echo "ABORT: selftest.json lacks the arming block"; exit 5; }
grep -q '"cand": true' $OUT/probe-out/selftest.json || { echo "ABORT: candidate plan not armed"; exit 5; }
grep -q '"base": false' $OUT/probe-out/selftest.json || { echo "ABORT: baseline plan armed"; exit 5; }
grep -q '"x_rows"' $OUT/probe-out/selftest.json || { echo "ABORT: selftest.json lacks the x_rows sha baseline"; exit 5; }
grep -q '"candidate_prepare_s"' $OUT/probe-out/selftest.json || { echo "ABORT: candidate prepare_weights did not finish"; exit 5; }
echo "selftest gate ok"
exit $RC
EOF
```

期望：`precheck OK`、容器内打印 `ok`、`selftest rc=0`、selftest.json 里 `has_decode_1bit` 的
`{"cand": true, "base": false}`、`x_rows` 两行 sha、`baseline_prepare_s` 与 `candidate_prepare_s` 都在、
末行 `selftest gate ok`。rc 4 / 打印 `selftest FAILED:`：异常原文**原样**抄进 `escalation`，第 9 节恢复，停。
把 x_rows 两行 sha 抄进你的 shell（第 6.2 步要对）：
`XV=$(python3 -c "import json;print(json.load(open('$NODE_RT/out/probe-out/selftest.json'))['x_rows']['values_sha256'])")`
等（Mac 侧也可以在读完回执后设）。

## 6. A/B（T+14 到 T+52）

### 6.0 M=2 单档冒烟 gate（主目的第一次真跑；T+14 到 T+24，预计 10 分钟，超时线 25 分钟）

冒烟不是全阶梯的缩减重跑：它是 dtype 契约（R1）与 mega 变体运行期首调（R6）的第一次真跑。PAIRS=2 只够出
gate 回执，不出统计。

```sh
ssh sparkeb1a "E=$E IMAGE=$IMAGE NODE_RT=$NODE_RT bash -s" <<'EOF' | tee $RCP/6-0-smoke.txt
set -e
date -u +%FT%TZ
bash ~/rtm215e/kit/precheck.sh || { echo "ABORT: precheck failed; not firing the probe"; exit 3; }
export TILELANG_CACHE_DIR=$NODE_RT/tlcache
export CAND_DIR=$NODE_RT/cand
export OUT=$NODE_RT/out
export IMAGE
export M215_CHECKPOINT_DIR=/hub/DeepSeek-V4.1-Flash-1214
export PAIRS=2
bash ~/rtm215e/kit/side_container.sh ab; RC=$?
echo "smoke container rc=$RC"
GATE=$OUT/probe-out/11-gate-m2.json
cat "$GATE" 2>/dev/null || { echo "ABORT: no gate receipt for m2 (the container died before the gate)"; exit 4; }
grep -q '"verdict": "PASS"' "$GATE" || { echo "ABORT: smoke gate not PASS:"; cat "$GATE"; exit 4; }
echo "smoke gate PASS"
grep -q '"compile_ok"' "$OUT/probe-out"/* 2>/dev/null || true
exit $RC
EOF
```

期望：`precheck OK`、容器跑完（rc 0）、`11-gate-m2.json` 的 `verdict` 是 `PASS`、末行 `smoke gate PASS`。
rc 4 或 gate 非 PASS：**恢复后停**，gate 回执与容器 stderr 原文抄进 `escalation`。first-call 时间看
`09-firstcall-m2.json`（在 `$OUT/probe-out/`，读回后核对）：任何一侧超过 300 秒——按硬规则第 3 条同停
（mega/m1 变体首调超窗时，属 R6 的 fail-closed）。

### 6.1 全阶梯 A/B（T+24 到 T+52，预计 28 分钟，超时线 60 分钟）

```sh
ssh sparkeb1a "E=$E IMAGE=$IMAGE NODE_RT=$NODE_RT bash -s" <<'EOF' | tee $RCP/6-1-full.txt
set -e
date -u +%FT%TZ
bash ~/rtm215e/kit/precheck.sh || { echo "ABORT: precheck failed; not firing the probe"; exit 3; }
export TILELANG_CACHE_DIR=$NODE_RT/tlcache
export CAND_DIR=$NODE_RT/cand
export OUT=$NODE_RT/out
export IMAGE
export M215_CHECKPOINT_DIR=/hub/DeepSeek-V4.1-Flash-1214
export PAIRS=30
bash ~/rtm215e/kit/side_container.sh ab; RC=$?
echo "full container rc=$RC"
test -f $OUT/probe-out/20-summary.json || { echo "ABORT: no summary receipt"; exit 4; }
python3 - <<'PY'
import json, pathlib
summary = json.loads(pathlib.Path.home() / "rtm215e/out/probe-out/20-summary.json")
gates = [json.loads((pathlib.Path.home() / f"rtm215e/out/probe-out/11-gate-m{m}.json").read_text())
         for m in summary["ms"]]
bad = [g["m"] for g in gates if g["verdict"] != "PASS"]
print("per-M verdicts:", {g["m"]: g["verdict"] for g in gates})
if bad:
    print(f"ABORT: gates not PASS: {bad}")
    raise SystemExit(4)
print("all gates PASS")
PY
echo "full run gates ok"
exit $RC
EOF
```

期望：容器 rc 0、`all gates PASS`、`full run gates ok`。rc 4（某档 gate 非 PASS）或 20-summary 缺失：
gate 回执原文抄进 `escalation`，第 9 节恢复，停。**统计只是记录项**：`20-summary.json` 的每档
`AB_cand_first`/`BA_base_first` 中位与区间、order effect、`09-firstcall-m*.json`、`03-cand-facts.json`
（两 plan 的 `has_decode_1bit`/`late_trigger_rows`/`mid_min_routes`/kernel 清单）全部读回 `$RCP`，
由协调员/业主判读——本窗口不设性能线。

## 9. 恢复生产（预计 6 分钟；硬线见第 11 节）

回到切换前的生产：四节点核对容器已停 → 从生产配置启动 → 核对。**不删任何 `.packed`**：权重没换，启动必须看到
8 行 `reused=True`。即停条件成立时也是这一节。检出路径写死 `~/nvmodels/spark-ds41f`。

```sh
ssh sparkeb1a "NODE_RT=$NODE_RT bash -s" <<'EOF' | tee $RCP/9-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
echo "stopping anything left (probe containers are --rm; this is a no-op guard)"
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"
date -u +%FT%TZ
EOF
```

```sh
ssh sparkeb1a "NODE_RT=$NODE_RT bash -s" <<'EOF' | tee $RCP/9-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') paths=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u | wc -l | tr -d ' ') is1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$')\"" </dev/null
done | tee ~/rtm215e/verify-nodes.txt
while read -r line; do
  n=$(printf '%s\n' "$line" | awk '{print $1}')
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image tag" "$(f image)" spark-ds41f:copy31-image-1
  need "$n image id" "$(f id)" sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n model paths" "$(f paths)" 1
  need "$n names 1214" "$(f is1214)" 1
  need "$n dev mode lines" "$(f dev)" 0
done < ~/rtm215e/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rtm215e/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rtm215e/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rtm215e/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rtm215e/restore-engram.txt)" 0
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
把 FAIL 行原样抄进 `escalation`，不要自己重启。9 里若 `start` 前仍有残留容器（探针容器都是 `--rm`，正常应为
0）：先 `escalation`，不要自行 docker rm 别名容器。

## 10. 收尾

1. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
mkdir -p $RCP/head
scp -r -q sparkeb1a:rtm215e/out $RCP/head/out </dev/null || echo "fetch receipts: not everything was copied"
scp -q sparkeb1a:rtm215e/verify-nodes.txt sparkeb1a:rtm215e/restore-engram.txt $RCP/head/ </dev/null || echo "fetch node receipts: partial"
ls $RCP/head $RCP/head/out | head -40
```

没全拷到：抄那一行，汇报里写明缺了什么，不重试超过一次，不往下追。

2. hold 处置 `HOLD_END=keep`（协调员核完撤）：改写 rule 与 note、保留 `holder` 与 `since`、**心跳继续**：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/10-hold.txt
python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json on the copy31 image but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-27-m215-microbench/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the item-160 m215 A/B window (r5); hold kept for the coordinator's four-node check"
hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
pgrep -af "[h]old.py"
EOF
```

3. R5 证据（缓存共享）：`ls ~/rtm215e/tlcache | wc -l` 的计数写进汇报——selftest 与两次 A/B 共用一个
   `$NODE_RT/tlcache`，第二次 A/B 的 first-call 应显著低于第一次（JIT 缓存命中）；`09-firstcall-m*.json`
   两轮对照就是这条的数字。

## 11. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、镜像门、记生产状态） | T+0 到 T+2 | 2 min | 5 min | 四条 ssh + 一次 docker inspect，秒级 |
| 2 hold 与停产 | T+2 到 T+3 | 1 min | 3 min | pfp4 任务书实测：hold 3 秒，停产约 10 秒 |
| 3 staging（git archive + sha） | T+3 到 T+4 | 1 min | 3 min | 371 个文件哈希分钟内 |
| 5 selftest（独立容器，冷缓存首编） | T+4 到 T+14 | 10 min | 25 min | r4 实测 10.3+4.2 s prepare + JIT 首调余量 |
| 6.0 M=2 冒烟（PAIRS=2，热缓存） | T+14 到 T+24 | 10 min | 25 min | mega 首调未知（R6）；300 s first-call 硬线另设 |
| 6.1 全阶梯（8 档 × 60 对） | T+24 到 T+52 | 28 min | 60 min | 每档 60 次测量秒级 + 每档 JIT 首调（M=1/2/3/16 新形状） |
| 9 恢复与核对 | T+52 到 T+58 | 6 min | 15 min | pfp4 实测：启动 80 s（复用 Engram）+ 核对 16 s；留余量 |
| 10 收尾 | T+58 到 T+62 | 4 min | 6 min | 取回证据 + 改写 hold 约 2 分钟 |
| 硬线（默认） | T+90 | | | 派工可以用 `WINDOW_HARD_MIN` 改 |

全程预计 **62 分钟**。硬线默认 **T+90**：到线仍未开始第 9 节就跳到第 9 节。

**跳过规则（只在这里写一次）**。每一步开始之前算 `left = WINDOW_HARD_MIN - 已用分钟`。按预计时长，全程需要
62 分钟，留 28 分钟余量。时间不够时按这个顺序跳，条件不满足的那一份跳过，其余不跳；被跳过的步骤不补跑，在
汇报里单列：

| 要开始的步 | 条件 | 依据（它之后必须做的最坏时长） |
| --- | --- | --- |
| 6.1 全阶梯 | `left >= 22` | 6.1 超时线 60 → 按 28 预计 + 恢复 15 + 收尾 6；不足就让 6.0 的冒烟成为本轮唯一数据（它也有 gate 回执） |
| 10 的证据取回 | `left >= 7` | scp 两条 + hold 改写 1 分钟；超了只改 hold，证据下次取 |

按默认硬线 90 分钟和预计时长，各步开始时的 `left` 是：6.1 的 38、10 的 32，都在条件之上。

## 12. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`（权重不换），探针由用户 `colin` 的容器起，Engram 目录只 `ls`。任何一步若
看起来绕不开 sudo：停下问协调员，不自己加。

## 13. 只能节点验（照 r5 方案的「只能节点验」栏，原样）

- 真 checkpoint scale 字节统计与两 plan prepare_weights（第 0 步 selftest）。
- `has_decode_1bit` / `_has_swiglu_fusion` 运行期真值（selftest 硬门断言）。
- per-M 候选内核档的运行期清单（`03-cand-facts.json`）。
- 真 docker 29 的 argv 行为（`--entrypoint bash` 在 tag 前、`--rm`、`-v`、`-e` 穿越）。
- dtype 契约 run 期编译（6.0 冒烟档，R1）。
- timing 本体：每档配对差、JIT 首调、L2/SM 真实读数。
- R4：narrow_codes=False 的 prepare 期真跑（编码器路径，selftest 的 baseline 档）。
- 停产窗口顺序、空 GPU 断言、hold/watchdog、恢复与四节点验证。
- **节点检出的 tag/依赖存在性**（r5.2 的教训：开窗前现场亲核，离线检查器看不见节点状态）——**kit 自己的
  文件也不在节点检出里**（r5.3 的教训：节点检出是生产 PROD_SHA，kit 只在 fork 分支；四脚本走 Mac 侧 scp）。

## 14. 回执落盘与带回证据

- 本机 `$RCP/*.txt`：`0-dispatch`、`1-start`、`1-precheck`、`2-hold`、`2-stop`、`3-relay-local`（含四脚本 H_*）、`3-stage`、`5-selftest`、
  `6-0-smoke`、`6-1-full`、`9-restore`、`9-verify`、`10-hold`；`head/`（取回的回执）。
- 头节点 `~/rtm215e/`：`cand/`（staged 候选包）、`kit/`（驱动 + selftest + side_container + precheck）、
  `out/probe-out/`（`00-mem.json`、`01-import.json`、`02-plans.json`、`03-cand-facts.json`、
  `04-weights-sha.json`、逐档 `09-firstcall-m*.json`、`10-input-m*.json`、`11-gate-m*.json`、
  `interleave.jsonl`、`20-summary.json`；selftest 的 `selftest.json`）、`tlcache/`（共享 JIT 缓存）、
  `hold.py`、`hb.log`、`verify-nodes.txt`、`restore-engram.txt`。
- 汇报里照抄：镜像门四行；停产 rc 行；staging 的 sha 行；selftest 的 `ok`/rc 行与 selftest.json 全文；
  冒烟 gate 回执全文与 `09-firstcall-m2.json`；全阶梯每档 verdict 行与 `20-summary.json` 全文；
  R5 的 `ls tlcache | wc -l` 计数与两轮 first-call 对照；恢复核对表。
