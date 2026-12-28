# item 174 release 窗口：600k × 19 进生产（release `spark-ds41f-1214-600kc19` 的套件与容量证据）

本任务书的唯一读者是窗口当日的一个 one-shot worker：不开新分支、不问下一个问题，按节顺序执行，rc 与判读全部
落在回执里。离线检查器 `scripts/brief_check.py` 在 Mac 上全绿（基线 0 FAIL、变异全咬、桩零调用）是派工前提；
它没跑过的块不存在。裁定与调查依据：`~/.orca/bots/bot-2/plans/2026-12-29-174-600k-c19-plan.md`（r1 六节）与
`experiments/2026-12-27-600k-c19/`（A″ 姊妹 kit，六项回执在 `_receipts/1227b-600k-c19/`）。

---

## 0. 硬规则与业主裁定

### 0.0 业主裁定（协调员 2026-12-29 传达，钉入，不再问）

> **裁定 1 release 名** = `spark-ds41f-1214-600kc19`；baseline `manifests/baselines/<date>-spark-ds41f-1214-600kc19.json`；tag `spark-ds41f-<mmdd>`。生产维持在 copy31（item 173 已 NO-GO 关闭），174 的 release 套件与切换在此栈上进行。
>
> **裁定 2 判据 = 不劣化 + 容量过**（**不是** 173 的「必须更快」）：paired c16/c8 `same` 或 `better`（CI 重叠即过，两 boot 都过）；grid 19 共有行 no-worse；容量五项全过（19 路满载 `failures==0 / stable / min_mem ≥ 3.0 / kv_peak ≤ 1.0`、第 20 请求排队 200、c19 步长记录、600k TTFT 记录、32K 预填 INSIDE ±5%）；det 6/6。
>
> **裁定 3 一窗 ≈ 5 h，三 boot**：boot1/2 dev 臂跑三套件（release 最先、最冷），boot3 生产形臂（dev=0）跑 A″ 六钉 + det + memprobe 19×600k + queue20 + prefill32k。硬线 **360 min**。

### 0.1 硬规则

- 本窗口**无构建、无发布测试**：镜像与权重不变（copy31 图像 `spark-ds41f:1214-copy31`），臂只是 sizing overlay；
  release commit 由协调员在窗口**后**写（本窗只产证据，不产 promotion）。
- 不改仓库里的任何文件、不 `git commit`、不 push、不 `cluster sync`、不用 rsync 推脏工作树、不删任何 `.packed`。
- **绝不探测 `POST /collective_rpc`**（EngineCore 致命退出，九步 0.0 s 假象）；存活检查只用 `/health` 与 `/v1/models`。
- **套件名**：所有 bench 命令写 **`--suite release-eb1a`**（`--suite release` 解析到 stock v3 `2c1698722faf`——1229a
  attempt1 作废的教训）；每个套件门钉 suite 行 `4dd968266ceb`，日志出现 `2c1698722faf` 即 abort。
- **冷却旗**：`--cool-below 60 --cool-timeout 900 --allow-mismatch`（12-16 同站窗口实际旗），不是 `--cool-below 0`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停条件**（任一条成立：跳第 9 节恢复，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 启动门（`boot-gate.sh`）退出非 0；
  3. 套件门 rc 4/5/6/7（puzzle 形态除外，见 0.2）；
  4. **同 (arm, suite) 第二次热保护中止**：第一次中止按该套件**一次重跑配额**原地重跑；第二次 → 恢复、报
     INCONCLUSIVE，不得判为劣化；
  5. 容量步稳定性门触发（任一节点 MemAvailable < 3.0 GiB、kv 峰值 > 1.0、日志 preempt/OOM）；
  6. 任何一步超过 §12 的超时线；硬线 T+`WINDOW_HARD_MIN` 仍未开始第 9 节 → 跳第 9 节。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间。
- **Mac 侧零 `~/`**：本机写入只经 `$RCP`。节点侧 `~/rt600kc19/` 是节点家目录，不受此规则约束。
- **热停数据保全**：若套件九步 exit 0 但 Sonar 事后标 `FAIL <node> … ms in thermal slowdown`（1229a 形态：
  `"failed": []` + FAIL 行），**run 保留归档、随 §10 拉回 Mac**（`suites/…/cand.attemptN-thermal/`）——协调员补算，
  不丢弃跑完的数据。

### 0.2 release rc=1 puzzle

`release` 套件在本站可能 exit 1 而每步 `failed: 0`、无 `FAIL:` 行（skill §5 的已知 puzzle）。门块以**代码**判定：
rc≠0 时要求日志有 `sonar suite` 汇总 + `suite_sha256 4dd968266ceb` + `"failed": []` 且无 `FAIL:` 行 → 打印
`puzzle form: rc=N, every step exit 0, no FAIL line` 并继续；有 FAIL 行 → 即停。

### 0.3 派工时写死的值（§0.4 执行前先设，落 `0-dispatch.txt`）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229b-600kc19-rel}"  # Mac 侧回执根
WINDOW_SHA="${WINDOW_SHA:-e6f060faf565cf8640a88466da0ab2063c9f8935}"   # kit 提交本身（experiments/2026-12-30-600k-c19-release 入树的那个提交）；分支 tip 可以前移，§1.4 只断言祖先
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-360}"    # 硬线分钟（5 h + 1 h 余量）
HOLD_END="${HOLD_END:-keep}"                 # 恢复后 hold 保留（协调员四节点核后撤）
KERNEL="${KERNEL:-1027}"                     # 今日节点内核代（uname -r 实读核对，记入回执）
E=experiments/2026-12-30-600k-c19-release
IMAGE="spark-ds41f:1214-copy31"
IMAGE_ID="sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1"
VLLM_TREE="a3fc638f0867c49f88a97484b66815d8f4b75126"
PROD_SHA="5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
DEV_ARM="$E/tp4-switched-600k-c19-dev.json"
PROD_ARM="$E/tp4-switched-600k-c19-prod.json"
REF_REL=manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched
REF_SS=manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream
REF_SM=manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-sampled
NODE_RT='~/rt600kc19'
mkdir -p "$RCP"
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; echo "HOLD_END=$HOLD_END"; echo "KERNEL=$KERNEL"; echo "IMAGE=$IMAGE"; echo "IMAGE_ID=$IMAGE_ID"; echo "PROD_SHA=$PROD_SHA"; echo "RCP=$RCP"; uname -s; } | tee "$RCP/0-dispatch.txt"
```

`wait_rc`（本机函数，§1.4 后定义一次，第 6/7 节复用）：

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

期望：四行 `OK`。任何 `MISMATCH` 或打不通：停，问协调员。

### 1.3 头节点只读预检（此刻的生产：1214 权重、copy31 镜像、16/716k）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-precheck.txt
mkdir -p ~/rt600kc19
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d " ")"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -oE "\"--max-model-len\",\"[0-9]+\"|\"--max-num-seqs\",\"[0-9]+\"" ; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; uname -r' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n"
curl -sf --max-time 10 localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]" || echo "metrics unreadable"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py|[t]oken_determinism_text|[r]elease_test_runner" || echo "$(hostname) no probe process"' </dev/null; done
df -h ~ | tail -1
EOF
```

逐项对期望：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 在，holder 以 `大都督` 开头（协调员确认沿用；不在 → §2.2 前问协调员） |
| 四节点 HEAD | 四个相同、`dirty=0`、是 `5fce41e4bf66` 的后代（1.3b 判） |
| 容器 | 每节点一行 `spark-ds41f spark-ds41f:1214-copy31`（或 `copy31-image-1` tag 同 id——以 `{{.Image}}` id 判） |
| 镜像 id | `sha256:b159c80f8a3a…bcd1` 四节点同一 |
| 生产 sizing | `--max-model-len 716800`、`--max-num-seqs 16`（生产还是 16/716k，174 的 release commit 才改） |
| 1214 权重 | 四节点 present |
| **每节点 `uname -r`** | 原文落回执；期望 `7.0.0-1027-nvidia`（`KERNEL=1027`）。出现 `1019`：停下问协调员（与本窗回执口径不符） |
| health/models | 200/200；在途 0.0/0.0 |
| 探针进程 | 无（`hold.py` 只允许协调员遗留的那一个） |

任何一项不符：停下问协调员，不即兴处理。

### 1.3b 记下生产提交

检出路径写死 `~/nvmodels/spark-ds41f`（`~/projects/spark-ds41f` 是 1107 陈旧配方，不用）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-prod-sha.txt
cd ~/nvmodels/spark-ds41f
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d " ")"' </dev/null; done | tee ~/rt600kc19/nodes-head.txt
ZERO=$(grep -c ' dirty=0$' ~/rt600kc19/nodes-head.txt)
[ "$ZERO" = 4 ] || { echo "ABORT: nodes with dirty=0: ${ZERO} of 4"; exit 3; }
SHA=$(awk '{print $2}' ~/rt600kc19/nodes-head.txt | sort -u)
[ "$(printf '%s\n' "$SHA" | wc -l | tr -d ' ')" = 1 ] || { echo "ABORT: the four nodes are not on one commit"; exit 4; }
git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a "$SHA" || { echo "ABORT: $SHA does not descend from 5fce41e4bf66"; exit 5; }
grep -o '"promoted_baseline": "[^"]*"' ~/nvmodels/spark-ds41f/config/cluster.json
echo "$SHA" > ~/rt600kc19/prod-sha.txt
echo "prod_sha=$SHA"
EOF
```

期望：`"promoted_baseline": "2026-12-16-spark-ds41f-1214-copy31"`、`prod_sha=<40 位>`。设进 shell 并追加到
`$RCP/0-dispatch.txt`。

### 1.4 本机：取窗口提交、打 bundle（停产前做）

```sh
pack_window_commit() {
  git fetch fork +aotsukiqx/600k-c19-prep:refs/k174/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/k174/head)
  git merge-base --is-ancestor "$WINDOW_SHA" "$tip" || { git update-ref -d refs/k174/head; echo "WINDOW_SHA $WINDOW_SHA is not an ancestor of the branch tip $tip"; return 1; }
  git merge-base --is-ancestor 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a refs/k174/head || { git update-ref -d refs/k174/head; echo "the relay tip does not descend from 5fce41e4bf66"; return 1; }
  git bundle create /tmp/k174.bundle 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a..refs/k174/head || { git update-ref -d refs/k174/head; return 1; }
  git update-ref -d refs/k174/head
  bundle_head=$(git bundle list-heads /tmp/k174.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_DEV=$(git show "$WINDOW_SHA:$E/tp4-switched-600k-c19-dev.json" | shasum -a 256 | cut -c1-64)
  H_PROD=$(git show "$WINDOW_SHA:$E/tp4-switched-600k-c19-prod.json" | shasum -a 256 | cut -c1-64)
  H_STEP=$(git show "$WINDOW_SHA:$E/scripts/run-step.sh" | shasum -a 256 | cut -c1-64)
  H_BOOT=$(git show "$WINDOW_SHA:$E/scripts/boot-arm.sh" | shasum -a 256 | cut -c1-64)
  H_GATE=$(git show "$WINDOW_SHA:$E/scripts/boot-gate.sh" | shasum -a 256 | cut -c1-64)
  H_JUDGE=$(git show "$WINDOW_SHA:$E/judge.py" | shasum -a 256 | cut -c1-64)
  case "$H_DEV $H_PROD $H_STEP $H_BOOT $H_GATE $H_JUDGE" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a kit file is missing at WINDOW_SHA"; return 1 ;; esac
  echo "bundle_head=$bundle_head H_DEV=$H_DEV H_PROD=$H_PROD H_STEP=$H_STEP H_BOOT=$H_BOOT H_GATE=$H_GATE H_JUDGE=$H_JUDGE" | tee "$RCP/1-relay-local.txt"
}
pack_window_commit
```

期望：`bundle_head=$WINDOW_SHA`、六个 `H_*` 各 64 位。哈希期望值由检查器（`P-pack-hashes`）对照本仓 tip 现算钉死。
fetch 失败可隔几秒再试，最多 3 次。

### 1.5 节点侧依赖清单（每个「从节点检出读」的路径在 `PROD_SHA` 里的存在性已由检查器 `git ls-tree` 钉）

| 节点侧路径 | 在 `PROD_SHA` 检出？ | 运输 |
| --- | --- | --- |
| `bin/spark` / `config/cluster.json` / `config/sonar.json` | ✔ | 无需 |
| `config/suites/release-eb1a.json` / `single-stream.json` / `sampled.json` | ✔ | 无需 |
| `scripts/sonar_determinism.py`、`experiments/2026-10-12-r6g/token_determinism_text.py`（det 用） | ✔ | 无需 |
| `manifests/suites/2026-12-16-…` 三份记录 | 部分（single-stream 补录在 PROD_SHA 后） | 无需——**表格在 Mac 做**，节点检出不碰 |
| `$E/` 全部（两臂、run-step、boot-arm、boot-gate、judge、五个测量脚本、det 块） | **✘** | bundle 中继（§1.4 `H_*` 钉字节，§3 验收行核 sha） |
| 节点侧 `git archive <tag>` | — | **禁止**（节点无 1221 后的 tag；kit 文件只经 bundle） |

Sonar 客户端：`config/sonar.json` pin `d430736e`，节点侧 `.work/sonar/` 由 bench 首跑自举（1228d 同 pin 已物化过）。

### 1.6 JIT 缓存冷热

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/1-cache.txt
cd ~/nvmodels/spark-ds41f
./bin/spark --cluster-config config/cluster.json cache status </dev/null || echo "cache status unavailable: treat boot1 as COLD (A'' window measured reused=2 written_nonzero=0 warm ~211 s; 1228b cold ~1240 s)"
EOF
```

读不出按冷启动计时（§12 超时线已按冷给），不 abort。

---

## 2. hold 与停产（T+6 到 T+8）

### 2.1 自愈（若 1.3 里 watchdog `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee "$RCP/2-watchdog.txt"
```

### 2.2 写 hold 与心跳

执行前由协调员确认 hold 在。把 `<dispatch id>` 换成真实值；已有 `hold.py` 就沿用（保留 `since`，改写 holder/rule/note）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/2-hold.txt
set -e
mkdir -p ~/rt600kc19
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the item-174 600k-c19 release-suite window; the holder restores production before closing."
hold["note"] = "experiments/2026-12-30-600k-c19-release/window-brief.md; owner opened the window"
hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
path.write_text(json.dumps(hold, indent=2) + "\n")
PY
  cat ~/spark-hold.json
  exit 0
fi
cat > ~/spark-hold.json <<JSON
{
  "holder": "大都督 (Orca bot, on the owner's behalf) via worker <dispatch id>",
  "since": "$(date -u +%FT%TZ)",
  "expected_end": null,
  "heartbeat": "$(date -u +%FT%TZ)",
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the item-174 600k-c19 release-suite window; the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-30-600k-c19-release/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt600kc19/hold.py <<'PY'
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
: > ~/rt600kc19/hb.log
nohup python3 ~/rt600kc19/hold.py >> ~/rt600kc19/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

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
  METRICS=$(curl -sf --max-time 10 localhost:8000/metrics) || { echo "poll $i: metrics unreachable"; METRICS=""; }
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

期望：`in_flight=0`、`stop rc=0`、四节点 `containers=0 apps=0`。在途门非零退出：**不停产**，escalation 问协调员。

---

## 3. 中继窗口提交到四个节点（T+8 到 T+9）

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/k174.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/k174.bundle holds $bundle_head, not WINDOW_SHA"; return 1; }
  scp /tmp/k174.bundle sparkeb1a:/tmp/k174.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_DEV=$H_DEV H_PROD=$H_PROD H_STEP=$H_STEP H_BOOT=$H_BOOT H_GATE=$H_GATE H_JUDGE=$H_JUDGE bash -s" <<'EOF' | tee $RCP/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/k174.bundle $n:/tmp/k174.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/k174.bundle >/dev/null; git fetch -q /tmp/k174.bundle '+refs/k174/head:refs/heads/site/k174'; git checkout -q --detach $WINDOW_SHA; echo \"\$(hostname) \$(git rev-parse HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l | tr -d ' ') dev \$(sha256sum experiments/2026-12-30-600k-c19-release/tp4-switched-600k-c19-dev.json | cut -c1-64) prod \$(sha256sum experiments/2026-12-30-600k-c19-release/tp4-switched-600k-c19-prod.json | cut -c1-64) step \$(sha256sum experiments/2026-12-30-600k-c19-release/scripts/run-step.sh | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行 `<hostname> <WINDOW_SHA> dirty=0 dev <H_DEV> prod <H_PROD> step <H_STEP>`，与 1.4 对表。对不上：停。

---

## 4. 镜像门（T+9；无构建，只核）

```sh
ssh sparkeb1a "IMAGE=$IMAGE IMAGE_ID=$IMAGE_ID VLLM_TREE=$VLLM_TREE bash -s" <<'EOF' | tee $RCP/4-image-labels.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) id=$(docker image inspect '"$IMAGE"' --format "{{.Id}}") vl=$(docker image inspect '"$IMAGE"' --format "{{index .Config.Labels \"local.spark-ds41f.vllm.tree\"}}")"' </dev/null
done | tee ~/rt600kc19/image-labels.txt
IDS=$(awk '{print $2}' ~/rt600kc19/image-labels.txt | sed 's/^id=//' | sort -u)
VL=$(grep -c " vl=$VLLM_TREE " ~/rt600kc19/image-labels.txt)
echo "nodes_vl=$VL ids=$IDS"
[ "$VL" = 4 ] && [ "$IDS" = "$IMAGE_ID" ] && echo "image labels gate ok" || { echo "ABORT: image $IMAGE is not one build with id $IMAGE_ID on all four nodes"; exit 3; }
EOF
```

期望：`image labels gate ok`（同镜像 id 四节点、vLLM 树 = 生产 `a3fc638f…`）。

---

## 5.（保留：本窗口没有发布测试门）

镜像与补丁未变（copy31 即生产镜像，候选臂只是 sizing overlay；167 任务书已裁不跑发布测试门）。此节号保留。

---

## 6. 三 boot 与套件（T+10 起）

执行纪律：`run-step.sh` 把命令挂后台、日志进 `logs/`、rc 进 `rc/<name>.txt`（一行 `rc=N start=… end=…`）；本机
`wait_rc NAME ROUNDS '节点rc路径'` 每 10 秒读。**判读按 rc 文件与日志尾部**。热保护中止：同 (arm, suite) **一次重跑
配额**，第二次中止即停条件 4。boot 臂的启动门退出码：2 文件缺，3 Engram，4 命令行，5 镜像或 profile，6 环境，7 没在跑。

### 6.0 kit 内脚本（run-step / boot-arm / boot-gate）

`$E/scripts/run-step.sh`（与 173 b12cdf0b 版逐字节同形：`rc=N start=<UTC> end=<UTC>` 一行、logs/ 与 rc/ 目录、
`mkdir -p` 建全目标目录）：

```sh
#!/bin/bash
# run-step.sh LOGDIR NAME CMD... : run CMD here with its output in LOGDIR/logs/NAME.log and nothing on the
# console; LOGDIR/rc/NAME.txt gets one line, "rc=N start=<UTC> end=<UTC>", when CMD ends. Start it detached
# (nohup setsid bash run-step.sh ... &) and wait for that line; never judge a step by pgrep.
D=$1; N=$2; shift 2
mkdir -p "$D/logs" "$D/rc" || exit 97
start=$(date -u +%FT%TZ)
"$@" > "$D/logs/$N.log" 2>&1 < /dev/null
rc=$?
echo "rc=$rc start=$start end=$(date -u +%FT%TZ)" > "$D/rc/$N.txt"
exit $rc
```

`$E/scripts/boot-arm.sh`（第 4 参 DEV，boot 文件进 `~/rt600kc19/`）：

```sh
#!/bin/bash
# boot-arm.sh ARM NAME IMAGE [DEV] : start the cluster from ARM, collect each node's container facts and
# Engram lines into ~/rt600kc19/boot-NAME.txt, then run boot-gate.sh. Exit: 97 outside the checkout, the
# start's rc when not 0, else boot-gate.sh's.
ARM=$1; NAME=$2; IMAGE=$3; DEV=${4:-0}
S=experiments/2026-12-30-600k-c19-release/scripts
F=~/rt600kc19/boot-$NAME.txt
cd ~/nvmodels/spark-ds41f || exit 97
mkdir -p ~/rt600kc19
date -u +%FT%TZ
echo "arm $ARM name $NAME image $IMAGE dev=$DEV"
./bin/spark --cluster-config "$ARM" cluster start --replace --apply </dev/null; src=$?
echo "start rc=$src"
date -u +%FT%TZ
[ "$src" = 0 ] || exit "$src"
echo "$ARM" > ~/rt600kc19/active-arm.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -oE '\"--max-model-len\",\"[0-9]+\"|\"--max-num-seqs\",\"[0-9]+\"|\"--max-cudagraph-capture-size\",\"[0-9]+\"|\"--long-prefill-token-threshold\",\"[0-9]+\"|\"--kv-cache-memory-bytes\",\"[0-9]+\"' | sort -u; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | sed 's/^/dev_mode_lines=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done > "$F"
cat "$F"
echo "reused_true=$(grep -c 'reused=True' "$F") written_zero=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ') written_positive=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 ') reused_false=$(grep -c 'reused=False' "$F")"
bash "$S/boot-gate.sh" "$ARM" "$NAME" "$IMAGE" "$DEV" </dev/null
```

`$E/scripts/boot-gate.sh`（A″ 六钉 + dev 钉 + Engram 8/8/0/0 + 镜像单 id）：

```sh
#!/bin/bash
# boot-gate.sh ARM NAME IMAGE [DEV] : judge ~/rt600kc19/boot-NAME.txt.
# Six sizing pins: max-model-len 600000, max-num-seqs 19, kv 11274289152, gpu-mu 0.82, capture 114,
# threshold 16270 (the A'' 4-2 bootgate receipt's exact grep forms). DEV=1 additionally requires one
# VLLM_SERVER_DEV_MODE=1 env line per container; DEV=0 requires none.
# Exit 0 all holds; 2 missing file; 3 Engram; 4 command lines; 5 image or profile; 6 environment; 7 running.
ARM=$1; NAME=$2; IMAGE=$3; DEV=${4:-0}
F=~/rt600kc19/boot-$NAME.txt
[ -s "$F" ] || { echo "ABORT: $F is missing or empty"; exit 2; }
RT=$(grep -c 'reused=True' "$F"); WZ=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')
WP=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 '); RF=$(grep -c 'reused=False' "$F")
RUN=$(grep -c ' running true ' "$F"); IDS=$(grep -o ' id sha256:[0-9a-f]* ' "$F" | sort -u | wc -l | tr -d ' ')
IM=$(grep -c " image $IMAGE id sha256:[0-9a-f]* " "$F"); PR=$(grep -c " profile $ARM\$" "$F")
CM=$(grep -c '^/hub/DeepSeek-V4.1-Flash-1214$' "$F"); OTHER=$(grep -c '^/hub/' "$F")
LEN=$(grep -c '"--max-model-len","600000"' "$F"); SEQ=$(grep -c '"--max-num-seqs","19"' "$F")
KV=$(grep -c '"--kv-cache-memory-bytes","11274289152"' "$F"); CS=$(grep -c '"--max-cudagraph-capture-size","114"' "$F")
THR=$(grep -c '"--long-prefill-token-threshold","16270"' "$F")
DEVL=$(grep -c '^dev_mode_lines=1$' "$F"); DEVZ=$(grep -c '^dev_mode_lines=0$' "$F")
echo "reused_true=$RT written_zero=$WZ written_positive=$WP reused_false=$RF running=$RUN image_ids=$IDS image=$IMAGE x$IM profile=$ARM x$PR cmd_1214=$CM len600k=$LEN seqs19=$SEQ kv=$KV cs114=$CS thr16270=$THR dev1=$DEVL dev0=$DEVZ dev_expect=$DEV"
[ "$RT" = 8 ] && [ "$WZ" = 8 ] && [ "$WP" = 0 ] && [ "$RF" = 0 ] || { echo "ABORT: Engram not reused on every rank (8/8/0/0 expected)"; exit 3; }
[ "$CM" = 4 ] && [ "$OTHER" = 4 ] || { echo "ABORT: command lines naming 1214 on $CM of 4 nodes"; exit 4; }
[ "$LEN" = 4 ] && [ "$SEQ" = 4 ] && [ "$KV" = 4 ] && [ "$CS" = 4 ] && [ "$THR" = 4 ] || { echo "ABORT: sizing pins len/seqs/kv/cs/thr = $LEN/$SEQ/$KV/$CS/$THR of 4"; exit 4; }
[ "$IM" = 4 ] && [ "$IDS" = 1 ] && [ "$PR" = 4 ] || { echo "ABORT: image/profile mismatch"; exit 5; }
if [ "$DEV" = 1 ]; then
  [ "$DEVL" = 4 ] || { echo "ABORT: dev mode on $DEVL of 4 nodes (4 expected for the dev arm)"; exit 6; }
else
  [ "$DEVZ" = 4 ] || { echo "ABORT: dev mode on $((4 - DEVZ)) of 4 nodes (0 expected for the capacity arm)"; exit 6; }
fi
[ "$RUN" = 4 ] || { echo "ABORT: running on $RUN of 4 nodes"; exit 7; }
echo "boot gate ok ($NAME)"
```

### 6.1 boot1：dev 臂（T+10 到 T+13，冷线 22 min）

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM IMAGE=$IMAGE bash -s" <<'EOF' | tee $RCP/6-1-dev-b1-boot.txt
bash ~/nvmodels/spark-ds41f/$E/scripts/boot-arm.sh "$DEV_ARM" dev-b1 "$IMAGE" 1 </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot rc=0`，`boot gate ok (dev-b1)`，`len600k=4 seqs19=4 kv=4 cs114=4 thr16270=4 dev1=4 dev_expect=1`。

### 6.2 release-eb1a，boot1（T+13 到 T+70，超时线 90 min）

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM bash -s" <<'EOF' | tee $RCP/6-2-rel-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt600kc19/rel
date -u +%FT%TZ
nohup setsid bash "$E/scripts/run-step.sh" ~/rt600kc19/rel rel-b1 ./bin/spark --cluster-config "$DEV_ARM" bench --suite release-eb1a --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand --output ~/rt600kc19/suites/rel/cand >/dev/null 2>&1 </dev/null &
sleep 3
echo "rel-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc rel-b1 540 '~/rt600kc19/rel/rc/rel-b1.txt' | tee "$RCP/6-2-rel-b1-wait.txt"
```

门块（每个套件同形；`GATE-NAME`、`RC路径`、`LOG路径` 三处替换）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/6-2-rel-b1-gate.txt
R=~/rt600kc19/rel
LOG="$R/logs/rel-b1.log"
cat "$R/rc/rel-b1.txt" 2>/dev/null || { echo "ABORT: no rc line for rel-b1"; exit 3; }
tail -5 "$LOG" 2>/dev/null | head -3
# run-step.sh writes one line: "rc=N start=<UTC> end=<UTC>" — read the NUMBER, never a whole-line grep
grep -q '^rc=[0-9]* start=[0-9T:Z+-]* end=[0-9T:Z+-]*$' "$R/rc/rel-b1.txt" || { echo "ABORT: rc file is not run-step.sh's line"; exit 4; }
RC=$(cut -d' ' -f1 "$R/rc/rel-b1.txt" | cut -d= -f2)
if [ "$RC" != "0" ]; then
  if [ "$RC" = "1" ] && grep -q '"summary": "sonar suite"' "$LOG" \
     && grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" \
     && grep -q '"failed": \[\]' "$LOG" \
     && ! grep -q 'FAIL:' "$LOG"; then
    echo "puzzle form: rc=1, every step exit 0, no FAIL line (section 0.2): record and continue"
  else
    echo "ABORT: rel-b1 rc=$RC (puzzle covers rc=1 only) with a failed step or FAIL line (archive the run, restore, report)"
    exit 4
  fi
fi
grep -q '"summary": "sonar suite"' "$LOG" || { echo "ABORT: rel-b1 log has no suite summary line"; exit 5; }
grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" || { echo "ABORT: rel-b1 ran a suite other than the 12-16 record (stock release v3 is 2c1698722faf — wrong name)"; exit 6; }
grep -q '"failed": \[\]' "$LOG" || { echo "ABORT: rel-b1 reports failed steps"; exit 7; }
echo "rel-b1 gate ok"
EOF
```

热停 FAIL 行（`FAIL: <node> … ms in thermal slowdown`）出现而九步 exit 0：run **保留归档**（`mv` 到
`cand.attemptN-thermal/`），按一次重跑配额原地重跑；第二次 → 即停条件 4。

### 6.3 single-stream，boot1（T+70 到 T+77，超时线 12 min）

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM bash -s" <<'EOF' | tee $RCP/6-3-ss-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt600kc19/ss
date -u +%FT%TZ
nohup setsid bash "$E/scripts/run-step.sh" ~/rt600kc19/ss ss-b1 ./bin/spark --cluster-config "$DEV_ARM" bench --suite single-stream --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand --output ~/rt600kc19/suites/rel-single-stream/cand >/dev/null 2>&1 </dev/null &
sleep 3
echo "ss-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc ss-b1 60 '~/rt600kc19/ss/rc/ss-b1.txt' | tee "$RCP/6-3-ss-b1-wait.txt"
```

### 6.4 sampled，boot1（T+77 到 T+100，超时线 30 min）

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM bash -s" <<'EOF' | tee $RCP/6-4-sm-b1-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt600kc19/sm
date -u +%FT%TZ
nohup setsid bash "$E/scripts/run-step.sh" ~/rt600kc19/sm sm-b1 ./bin/spark --cluster-config "$DEV_ARM" bench --suite sampled --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand --output ~/rt600kc19/suites/rel-sampled/cand >/dev/null 2>&1 </dev/null &
sleep 3
echo "sm-b1 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc sm-b1 180 '~/rt600kc19/sm/rc/sm-b1.txt' | tee "$RCP/6-4-sm-b1-wait.txt"
```

### 6.5 boot2：dev 臂（T+100 到 T+103）

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM IMAGE=$IMAGE bash -s" <<'EOF' | tee $RCP/6-5-dev-b2-boot.txt
bash ~/nvmodels/spark-ds41f/$E/scripts/boot-arm.sh "$DEV_ARM" dev-b2 "$IMAGE" 1 </dev/null; echo "boot rc=$?"
EOF
```

### 6.6 release-eb1a，boot2（`--corpus` 用 boot1 的文本；T+103 到 T+160，超时线 90 min）

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM bash -s" <<'EOF' | tee $RCP/6-6-rel-b2-launch.txt
cd ~/nvmodels/spark-ds41f
mkdir -p ~/rt600kc19/rel
date -u +%FT%TZ
nohup setsid bash "$E/scripts/run-step.sh" ~/rt600kc19/rel rel-b2 ./bin/spark --cluster-config "$DEV_ARM" bench --suite release-eb1a --corpus ~/rt600kc19/suites/rel/cand/model.json.gz --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand-again --output ~/rt600kc19/suites/rel/cand-again >/dev/null 2>&1 </dev/null &
sleep 3
echo "rel-b2 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc rel-b2 540 '~/rt600kc19/rel/rc/rel-b2.txt' | tee "$RCP/6-6-rel-b2-wait.txt"
```

门块与 6.2 同形（`rel-b2`、`suites/rel/cand-again`；同一 `^rc=…` 行形判读、同一 `4dd968266ceb` suite 钉与
puzzle 判定，`GATE-NAME` 与 `LOG` 路径三处替换，其余逐字节同 6.2）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/6-6-rel-b2-gate.txt
R=~/rt600kc19/rel
LOG="$R/logs/rel-b2.log"
cat "$R/rc/rel-b2.txt" 2>/dev/null || { echo "ABORT: no rc line for rel-b2"; exit 3; }
tail -5 "$LOG" 2>/dev/null | head -3
# run-step.sh writes one line: "rc=N start=<UTC> end=<UTC>" — read the NUMBER, never a whole-line grep
grep -q '^rc=[0-9]* start=[0-9T:Z+-]* end=[0-9T:Z+-]*$' "$R/rc/rel-b2.txt" || { echo "ABORT: rc file is not run-step.sh's line"; exit 4; }
RC=$(cut -d' ' -f1 "$R/rc/rel-b2.txt" | cut -d= -f2)
if [ "$RC" != "0" ]; then
  if [ "$RC" = "1" ] && grep -q '"summary": "sonar suite"' "$LOG" \
     && grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" \
     && grep -q '"failed": \[\]' "$LOG" \
     && ! grep -q 'FAIL:' "$LOG"; then
    echo "puzzle form: rc=1, every step exit 0, no FAIL line (section 0.2): record and continue"
  else
    echo "ABORT: rel-b2 rc=$RC (puzzle covers rc=1 only) with a failed step or FAIL line (archive the run, restore, report)"
    exit 4
  fi
fi
grep -q '"summary": "sonar suite"' "$LOG" || { echo "ABORT: rel-b2 log has no suite summary line"; exit 5; }
grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" || { echo "ABORT: rel-b2 ran a suite other than the 12-16 record (stock release v3 is 2c1698722faf — wrong name)"; exit 6; }
grep -q '"failed": \[\]' "$LOG" || { echo "ABORT: rel-b2 reports failed steps"; exit 7; }
echo "rel-b2 gate ok"
EOF
```

### 6.2b 门自证（对 run-step 真写的 rc 文件跑三种输入；窗口 worker 开跑前先跑这一块）

对**已知**的三种输入各跑一次 6.2 的门块本体（rc 文件与日志由本块临时写在 `~/rt600kc19/gatecheck/`，跑完删除）：
exit 0 应过、exit 1 + FAIL 行应拒（rc 4）、exit 1 无 FAIL 行的 puzzle 形态应过。三行判读都落回执，任何一格不符
即停（门本身不可信）：

```sh
ssh sparkeb1a "E=$E bash -s" <<'EOF' | tee $RCP/6-2b-gate-selfcheck.txt
set -e
G=~/rt600kc19/gatecheck
rm -rf "$G"; mkdir -p "$G/logs" "$G/rc"
LOG="$G/logs/rel-b1.log"
write_case() {
  printf 'rc=%s start=2026-12-30T10:00:00Z end=2026-12-30T10:50:00Z\n' "$1" > "$G/rc/rel-b1.txt"
  printf '%s\n' "$2" > "$LOG"
}
judge_case() {
  # 6.2's gate body verbatim (the same greps and exits), reading $G's rc file and log
  cat "$G/rc/rel-b1.txt" 2>/dev/null || { echo "ABORT: no rc line"; return 3; }
  grep -q '^rc=[0-9]* start=[0-9T:Z+-]* end=[0-9T:Z+-]*$' "$G/rc/rel-b1.txt" || { echo "ABORT: rc file is not run-step.sh's line"; return 4; }
  RC=$(cut -d' ' -f1 "$G/rc/rel-b1.txt" | cut -d= -f2)
  if [ "$RC" != "0" ]; then
    if [ "$RC" = "1" ] && grep -q '"summary": "sonar suite"' "$LOG" \
       && grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" \
       && grep -q '"failed": \[\]' "$LOG" \
       && ! grep -q 'FAIL:' "$LOG"; then
      echo "puzzle form: rc=1, every step exit 0, no FAIL line"
    else
      echo "ABORT: rc=$RC (puzzle covers rc=1 only) with a failed step or FAIL line"
      return 4
    fi
  fi
  grep -q '"summary": "sonar suite"' "$LOG" || { echo "ABORT: no suite summary line"; return 5; }
  grep -q '"suite_sha256": "4dd968266ceb"' "$LOG" || { echo "ABORT: wrong suite"; return 6; }
  grep -q '"failed": \[\]' "$LOG" || { echo "ABORT: failed steps"; return 7; }
  return 0
}
SUF='"summary": "sonar suite"
"suite_sha256": "4dd968266ceb"
"failed": []'
write_case 0 "$SUF";  judge_case >/dev/null; echo "case exit0 -> rc=$? (want 0)"
write_case 1 "$SUF
FAIL: spark-141e spent 3039.3 ms in thermal slowdown"; judge_case >/dev/null; echo "case exit1-FAIL -> rc=$? (want 4)"
write_case 1 "$SUF";  judge_case >/dev/null; echo "case puzzle -> rc=$? (want 0)"
write_case 7 "$SUF";  judge_case >/dev/null; echo "case rc7-clean -> rc=$? (want 4: puzzle covers rc=1 only)"
rm -rf "$G"
echo "gate selfcheck done"
EOF
```

期望：四行 `case … -> rc=…` 的括号期望逐格命中（0 / 4 / 0 / 4）。

### 6.7 ss/sampled，boot2（T+160 到 T+190；时间不够按 §12 梯子跳）

```sh
ssh sparkeb1a "E=$E DEV_ARM=$DEV_ARM bash -s" <<'EOF' | tee $RCP/6-7-b2-companions-launch.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
nohup setsid bash "$E/scripts/run-step.sh" ~/rt600kc19/ss ss-b2 ./bin/spark --cluster-config "$DEV_ARM" bench --suite single-stream --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand-again --output ~/rt600kc19/suites/rel-single-stream/cand-again >/dev/null 2>&1 </dev/null &
sleep 3
nohup setsid bash "$E/scripts/run-step.sh" ~/rt600kc19/sm sm-b2 ./bin/spark --cluster-config "$DEV_ARM" bench --suite sampled --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand-again --output ~/rt600kc19/suites/rel-sampled/cand-again >/dev/null 2>&1 </dev/null &
sleep 3
echo "ss-b2 + sm-b2 launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc ss-b2 60 '~/rt600kc19/ss/rc/ss-b2.txt' | tee "$RCP/6-7-ss-b2-wait.txt"
wait_rc sm-b2 180 '~/rt600kc19/sm/rc/sm-b2.txt' | tee "$RCP/6-7-sm-b2-wait.txt"
```

### 6.8 boot3：生产形臂（dev=0；T+190 到 T+193）

```sh
ssh sparkeb1a "E=$E PROD_ARM=$PROD_ARM IMAGE=$IMAGE bash -s" <<'EOF' | tee $RCP/6-8-prod-b3-boot.txt
bash ~/nvmodels/spark-ds41f/$E/scripts/boot-arm.sh "$PROD_ARM" prod-b3 "$IMAGE" 0 </dev/null; echo "boot rc=$?"
EOF
```

期望：`boot gate ok (prod-b3)`，`len600k=4 seqs19=4 … dev0=4 dev_expect=0`（六钉 + 无 dev）。

---

## 7. 容量步（boot3 生产形臂；T+193 到 T+215）

**稳定性门**（A″ 三道硬门之三）：任一节点 `MemAvailable < 3.0 GiB`、KV 池占用峰值 > 1.0、或日志 preempt/OOM →
停测量、恢复生产、如实报。

### 7.1 det 6 次（T+193 到 T+205）

kit 自带 det 块（`$E/scripts/raw-5-4-det.sh`，A″ 5.4 原样：`sonar_determinism.py` lp/txt ×2 + r6g ×2，钉值判读）：

```sh
ssh sparkeb1a 'bash -s' < "$HOME/nvmodels/spark-ds41f/experiments/2026-12-30-600k-c19-release/scripts/raw-5-4-det.sh"
```

（脚本自身 `tee` 到 `$RCP/5-4-det.txt`；Mac 侧直接跑：它 ssh 到 sparkeb1a 执行六次 det 并按 12-15 记录钉值判读，
最后一行 `det gate: PASS`。）期望：6 行 `identical=True tokens=192 hash_match=True` + `det gate: PASS`。

### 7.2 memprobe 19×600k + queue20（T+205 到 T+212；满载 ~1071 s）

```sh
ssh sparkeb1a "E=$E bash -s" <<'EOF' | tee $RCP/7-2-mem.txt
cd ~/nvmodels/spark-ds41f
R=experiments/2026-12-30-600k-c19-release/receipts/head
mkdir -p "$R"
date -u +%FT%TZ
nohup setsid bash "$E/scripts/run-step.sh" ~/rt600kc19/cap memfill python3 "$E/scripts/memprobe_600k_x19.py" http://127.0.0.1:8000 > "$R/mem-600k.json" </dev/null &
sleep 3
echo "memfill launched $(date -u +%FT%TZ)"
EOF
```

```sh
wait_rc memfill 240 '~/rt600kc19/cap/rc/memfill.txt' | tee "$RCP/7-2-mem-wait.txt"
```

memfill 在跑（约 18 分钟）时，从第二个 ssh 会话发 queue20：

```sh
ssh sparkeb1a "E=$E bash -s" <<'EOF' | tee $RCP/7-3-queue.txt
cd ~/nvmodels/spark-ds41f
R=experiments/2026-12-30-600k-c19-release/receipts/head
date -u +%FT%TZ
python3 "$E/scripts/queue20.py" http://127.0.0.1:8000 > "$R/queue-20.json" </dev/null; echo "queue rc=$?"
python3 - <<'PY'
import json, pathlib, os
d = json.loads((pathlib.Path(os.environ.get("HOME", "")) / "nvmodels/spark-ds41f/experiments/2026-12-30-600k-c19-release/receipts/head/queue-20.json").read_text())
print("waiting_peak=", d.get("waiting_peak"), "http=", d.get("http_status"), "finish=", d.get("finish_reason"))
PY
EOF
```

memfill 完成后取回 JSON 并打印判读行（judge 在 Mac 上做终判）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/7-4-cap-read.txt
cd ~/nvmodels/spark-ds41f
R=experiments/2026-12-30-600k-c19-release/receipts/head
python3 - <<'PY'
import json, pathlib
base = pathlib.Path("experiments/2026-12-30-600k-c19-release/receipts/head")
m = json.loads((base / "mem-600k.json").read_text())
print("mem:", "failures=", m.get("failures"), "stable=", m.get("stable"), "min_mem=", m.get("min_mem_available_gib_overall"), "kv_peak=", m.get("kv_cache_usage_peak"), "wall_s=", m.get("wall_s"))
PY
EOF
```

期望：`failures=0 stable=True min_mem>=15 GiB kv_peak<=1.0`（A″ 实测 15.91 / 0.137 / 1071.2 s）。稳定性门触发
→ 即停条件 5。

### 7.3 c19 步长 + 600k TTFT + 32K 预填（T+212 到 T+215）

```sh
ssh sparkeb1a "E=$E bash -s" <<'EOF' | tee $RCP/7-5-probes.txt
cd ~/nvmodels/spark-ds41f
R=experiments/2026-12-30-600k-c19-release/receipts/head
date -u +%FT%TZ
python3 "$E/scripts/c19_step.py" http://127.0.0.1:8000 --runs 3 --seconds 120 > "$R/c19-step.json" </dev/null; echo "c19 rc=$?"
python3 "$E/scripts/probe_600k.py" http://127.0.0.1:8000 --tokens 596000 > "$R/probe-600k.json" </dev/null; echo "probe rc=$?"
python3 "$E/scripts/prefill32k.py" http://127.0.0.1:8000 > "$R/prefill32k.json" </dev/null; echo "pre32 rc=$?"
EOF
```

期望：c19 per-request median ~95 ms 量级（A″ 94.87）；TTFT ~60 s（A″ 60.54）；pre32 mean INSIDE 9321.8 ±5%
（A″ 9506.6）。

---

## 8. 取回 + 三表 + 判读（Mac 侧；T+215 到 T+230）

```sh
mkdir -p "$RCP/head/suites/rel" "$RCP/head/suites/rel-single-stream" "$RCP/head/suites/rel-sampled"
scp -r -q sparkeb1a:'rt600kc19/suites/rel/cand' sparkeb1a:'rt600kc19/suites/rel/cand-again' "$RCP/head/suites/rel/" </dev/null
scp -r -q sparkeb1a:'rt600kc19/suites/rel-single-stream/cand' sparkeb1a:'rt600kc19/suites/rel-single-stream/cand-again' "$RCP/head/suites/rel-single-stream/" </dev/null
scp -r -q sparkeb1a:'rt600kc19/suites/rel-sampled/cand' sparkeb1a:'rt600kc19/suites/rel-sampled/cand-again' "$RCP/head/suites/rel-sampled/" </dev/null
scp -r -q sparkeb1a:'nvmodels/spark-ds41f/experiments/2026-12-30-600k-c19-release/receipts/head' "$RCP/head/cap/" </dev/null
ls -R "$RCP/head" | head -30
```

三张表（对照记录在 Mac 工作树；`--no-reference-repeat`：记录只有一次 boot）：

```sh
cd "$(git rev-parse --show-toplevel)"
python3 scripts/sonar_table.py k174 --suites-dir "$RCP/head/suites/rel" cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched cand-again --no-reference-repeat 2>&1 | tee "$RCP/8-table-release.txt"
python3 scripts/sonar_table.py k174-ss --suites-dir "$RCP/head/suites/rel-single-stream" cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream cand-again --no-reference-repeat 2>&1 | tee "$RCP/8-table-ss.txt"
python3 scripts/sonar_table.py k174-sm --suites-dir "$RCP/head/suites/rel-sampled" cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-sampled cand-again --no-reference-repeat 2>&1 | tee "$RCP/8-table-sm.txt"
```

判读（裁定 2 的机器判定；容量与 det 项用本窗回执）：

```sh
E=experiments/2026-12-30-600k-c19-release
python3 "$E/judge.py" "$RCP/8-table-release.txt" "$RCP/5-4-det.txt" \
  mem="$RCP/head/cap/mem-600k.json" queue="$RCP/head/cap/queue-20.json" \
  c19="$RCP/head/cap/c19-step.json" ttft="$RCP/head/cap/probe-600k.json" \
  pre32="$RCP/head/cap/prefill32k.json" | tee "$RCP/8-judge.txt"
```

`judge.py` 语义（脚本 docstring 全文）：HARDGATE（det 6/6、无 FAIL 行、步 failed=0）；c16/c8 paired `same|better`
两 boot 都过（`worse` → NO-GO）；GRID 19 共有行 no-worse（600k boot 上长点换位：`WARNING … not in the base run`
的行 informative，不判）；CAP 五项（mem/queue/c19/ttft/pre32）；缺任何一项 → `VERDICT: INCONCLUSIVE` exit 4。
伴随表（ss/sampled）不含 c16/c8 paired 行的（ss 只有 c1）→ HARDGATE 只走硬门 + INCONCLUSIVE 提示（release 表
才是 verdict 载体）。**grid 的 geomean 行**：boot1/boot2 之间互比 + 与记录之差如实抄进汇报，不作劣化判据（长点
换位是容量效应，plan §3）。

内核注记（写进汇报）：12-16 记录为 `7.0.0-1019-nvidia` 时代（suite.json 的 boot 警告行可证）；本窗 `KERNEL=1027`
（§1.3 回执）；两臂同日同内核互测吸收它；|change| > ±3% 时按 r1 plan Q3 的折中：协调员窗内加当日生产形 control
boot 再比（本窗不自动展开——硬线 360 不含它）。

---

## 9. 恢复生产（T+230 到 T+236；回到 16/716k 的 copy31 生产）

**恢复不带 `--change-shape`**；生产还是 `max_num_seqs=16 / max_model_len=716800`（174 的 release commit 才改）。
检出路径写死 `~/nvmodels/spark-ds41f`。

### 9.1 停臂、退回、启动

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s" <<'EOF' | tee $RCP/9-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
ACTIVE=$(cat ~/rt600kc19/active-arm.txt 2>/dev/null || echo config/cluster.json)
echo "stopping what was started from $ACTIVE"
./bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rt600kc19/restore-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rt600kc19/restore-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; nothing started"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach $PROD_SHA </dev/null; git -C ~/nvmodels/spark-ds41f branch -D site/k174 >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rt600kc19/restore-checkouts.txt
[ "$(grep -c " $PROD_SHA dirty=0\$" ~/rt600kc19/restore-checkouts.txt)" = 4 ] || { echo "ABORT: a node is not back at $PROD_SHA clean; nothing started"; exit 4; }
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply --cluster-config config/cluster.json </dev/null; echo "restore start rc=$?"
date -u +%FT%TZ
EOF
```

退出码 3/4：什么都不启动，escalation。restore start rc 非 0：escalation，重试不超过一次。

### 9.2 四节点核对（dev=0、16/716k、Engram 8/0、health）

```sh
ssh sparkeb1a "PROD_SHA=$PROD_SHA PROD_IMAGE_ID=$IMAGE_ID bash -s" <<'EOF' | tee $RCP/9-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "C=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}'); echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l | tr -d ' ') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') is1214=\$(printf '%s' \"\$C\" | grep -o '/hub/DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1\$') len=\$(printf '%s' \"\$C\" | grep -oE '\"--max-model-len\",\"[0-9]+\"' | grep -oE '[0-9]+' | head -1) seqs=\$(printf '%s' \"\$C\" | grep -oE '\"--max-num-seqs\",\"[0-9]+\"' | grep -oE '[0-9]+' | head -1)\"" </dev/null
done | tee ~/rt600kc19/verify-nodes.txt
while read -r line; do
  n=$(printf '%s\n' "$line" | awk '{print $1}')
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n HEAD" "$(f sha)" "$PROD_SHA"
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image id" "$(f id)" "$PROD_IMAGE_ID"
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n names 1214" "$(f is1214)" 1
  need "$n dev mode lines" "$(f dev)" 0
  need "$n max_model_len" "$(f len)" 716800
  need "$n max_num_seqs" "$(f seqs)" 16
done < ~/rt600kc19/verify-nodes.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt600kc19/restore-engram.txt
need "reused=True lines" "$(grep -c 'reused=True' ~/rt600kc19/restore-engram.txt)" 8
need "reused=True with written_bytes=0" "$(grep 'reused=True' ~/rt600kc19/restore-engram.txt | grep -c 'written_bytes=0 ')" 8
need "reused=False lines" "$(grep -c 'reused=False' ~/rt600kc19/restore-engram.txt)" 0
need "health" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 $URL/health </dev/null)" 200
need "models" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 $URL/v1/models </dev/null)" 200
need "models root" "$(curl -s --max-time 10 $URL/v1/models </dev/null | grep -o '"root":"[^"]*"' | head -1)" '"root":"/hub/DeepSeek-V4.1-Flash-1214"'
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; need "doctor --live rc" "$?" 0
date -u +%FT%TZ
echo "problems=$PROBLEMS"
[ "$PROBLEMS" = 0 ] || exit 6
echo "restore verify ok"
echo "reused=8 written=0 (asserted above); dev_mode_lines=0; max_num_seqs=16; max_model_len=716800; HEAD=5fce41e4 descendants; health 200"
EOF
```

期望：每行 `PASS`、`problems=0`、`restore verify ok`。任何 FAIL 行或退出 6：生产已起，把 FAIL 行抄进 escalation。

---

## 10. 收尾（T+236 到 T+240）

1. §2.1 停过 watchdog 的话恢复：`ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. hold `keep`（派工常量）：改写 rule/note、保留 holder/since、心跳继续，协调员四节点核后撤：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee $RCP/10-hold.txt
python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json on the copy31 image (16/716k) but takes no traffic until the owner says otherwise; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-30-600k-c19-release/window-brief.md; production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " after the item-174 600k-c19 release-suite window; hold kept for the coordinator's four-node check"
hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
pgrep -af "[h]old.py"
EOF
```

3. 取回证据（只读；失败只记录）：热停归档目录一并拉（0.1 的保全规则）：

```sh
mkdir -p "$RCP/head"
scp -r -q sparkeb1a:'rt600kc19/rel' sparkeb1a:'rt600kc19/ss' sparkeb1a:'rt600kc19/sm' sparkeb1a:'rt600kc19/cap' 'sparkeb1a:rt600kc19/*.txt' "$RCP/head/" </dev/null || echo "fetch receipts: not everything was copied"
ssh -n sparkeb1a 'tar -C ~/nvmodels/spark-ds41f -czf /tmp/k174-head.tgz experiments/2026-12-30-600k-c19-release/receipts' </dev/null
scp -q sparkeb1a:/tmp/k174-head.tgz "$RCP/head/k174-head.tgz" </dev/null
ls "$RCP/head"
```

---

## 11. sudo 事实表

**本窗口没有 sudo。** 不删 `.packed`；Engram 目录只读。`grep -n 'sudo'` 命中的行都是说明；检查器逐块断言。

---

## 12. 时间表与跳过梯子（T+0 是开始第 1 步的时刻；硬线 360）

| 步 | 起止 | 预计 | 超时线 | 时长出处 |
| --- | --- | --- | --- | --- |
| 1 预检（别名、预检、prod-sha、bundle、cache status） | T+0 到 T+6 | 6 | 12 | 1227b 实测预检 ~5 min |
| 2 hold 与停产 | T+6 到 T+8 | 2 | 3 | 1227b：hold 3 s，停产 ~7 min 排空实际 0 在途 |
| 3 中继四节点 | T+8 到 T+9 | 1 | 3 | 1228d 实测 ~34 s |
| 4 镜像门 | T+9 到 T+10 | 1 | 2 | 四条 ssh，秒级 |
| 6.1 boot1 dev（首次可能冷：新 capture 104/112/114） | T+10 到 T+13 | 3 | 22 | A″ 4-1 实测 boot ~5 min；冷线 900 s+ |
| 6.2 release-eb1a b1 | T+13 到 T+70 | 57 | 90 | 九步 48 min + 等温 cool-below 60 |
| 6.3 single-stream b1 | T+70 到 T+77 | 6 | 12 | 12-16 记录 6.0 min |
| 6.4 sampled b1 | T+77 到 T+100 | 22 | 30 | 12-16 记录 22.0 min |
| 6.5 boot2 dev | T+100 到 T+103 | 3 | 8 | 热 ~100 s |
| 6.6 release-eb1a b2 | T+103 到 T+160 | 57 | 90 | 同 6.2 |
| 6.7 ss/sampled b2 | T+160 到 T+190 | 28 | 45 | 6+22 |
| 6.8 boot3 prod（新 graph 集，仍 ~5 min 量级） | T+190 到 T+193 | 3 | 10 | 同 6.1 |
| 7.1 det 6 次 | T+193 到 T+205 | 12 | 20 | 1227b 5-4 实测 10.8 min |
| 7.2 memprobe 19×600k（满载 1071 s）+ queue20 并行 | T+205 到 T+212 | 20 | 30 | A″ mem-600k.json wall_s=1071.2 + tail 60 s |
| 7.3 c19/probe/pre32 | T+212 到 T+215 | 8 | 15 | A″ 5.1/5.2/5.5 |
| 8 取回 + 三表 + judge | T+215 到 T+230 | 15 | 25 | scp ~GB + 表格分钟级 + judge 秒级 |
| 9 恢复与核对 | T+230 到 T+236 | 6 | 15 | 1228d：停秒级、启动 144 s、核对 16 s |
| 10 收尾 | T+236 到 T+240 | 4 | 6 | hold 改写 + 取回 |
| **合计** | **T+240** | **240 min** | | 硬线 360 = 240 + 120 余量（热停重跑 1 次 57 + 换手 63） |

**跳过梯子**（每步开始前 `left = 360 − 已用分钟`；被跳过的单列汇报）：

| 要开始的步 | 条件 | 跳过的影响 |
| --- | --- | --- |
| 6.7 的 sampled b2 | `left >= 90` | sampled verdict 降级为单 boot 对照，如实单列；不阻塞 release 主判 |
| 6.7 的 ss b2 | `left >= 84` | 同上 |
| 6.7 整节 | `left >= 60` | 两个伴随都降级；release 判据不受影响 |
| 6.6 release b2 | **不允许跳** | 无噪声底 → 无 verdict，窗口记 failed（restore 照走） |
| 7.1 det | `left >= 32` | det 缺 → judge INCONCLUSIVE；**不允许跳**除非已触发即停 |
| 7.3 的 pre32 | `left >= 20` | 容量缺 pre32 → INCONCLUSIVE（如实报缺项） |
| 9 恢复 | 总是 | 不跳 |

---

## 13. 回执落盘与带回证据

- 本机 `$RCP/`：`0-dispatch`、`1-start`、`1-aliases`、`1-precheck`、`1-prod-sha`、`1-cache`、`1-relay-local`、
  `2-watchdog`（若做）、`2-hold`、`2-stop`、`3-relay`、`4-image-labels`、`6-1-dev-b1-boot`、`6-2-rel-b1-{launch,wait,gate}`、
  `6-3-ss-b1-{launch,wait}`、`6-4-sm-b1-{launch,wait}`、`6-5-dev-b2-boot`、`6-6-rel-b2-{launch,wait,gate}`、
  `6-7-{launch,ss-b2-wait,sm-b2-wait}`、`6-8-prod-b3-boot`、`5-4-det`、`7-2-mem{,-wait}`、`7-3-queue`、`7-4-cap-read`、
  `7-5-probes`、`8-table-{release,ss,sm}`、`8-judge`、`9-restore`、`9-verify`、`10-hold`；`head/`（取回，含热停归档）。
- 头节点 `~/rt600kc19/`：`rel|ss|sm|cap/`（logs/、rc/）、`suites/…/{cand,cand-again}/`、`boot-*.txt`、
  `nodes-head.txt`、`prod-sha.txt`、`active-arm.txt`、`image-labels.txt`、`restore-*.txt`、`verify-nodes.txt`、`hb.log`。
- 汇报照抄：预检表每项（含每节点 `uname -r`）、`prod_sha=`、中继四行 sha 对表、镜像门、每次 boot 的
  `reused_true=… boot gate ok`、每个套件的 rc 行 + 日志尾 + 门输出、三张表 verdict 块原文、judge 完整输出、
  恢复 `restore verify ok` + Engram 三行、hold 最终文本、每步起止、偏离/跳过/热停原文。

## 14. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 scp 失败）重跑同一步一次；连续两次失败即停。
- 生产在 §2.3 前已停：不排空、不停产，报告后继续。
- 套件热保护中止：同 (arm, suite) 原样重跑一次；第二次即停（0.1 条件 4）。热停但九步 exit 0 的 run：保留归档拉回
  Mac（0.1 末条），协调员补算。
- `release` rc=1 puzzle 形态（0.2）：不算失败，记录后继续。
- 时间不够：只按 §12 梯子跳，单列汇报。
- 不允许：改仓库文件；`--change-shape`（恢复段）；`cluster sync`；rsync 脏树；节点 `git commit`；删 `.packed`；
  跳过 §1.4/§3/§4 门；给套件加未列出的参数。
