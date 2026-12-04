# 窗口任务书：低 G 的 down 探针（spark-eb1a；窗口已开，拿到即执行）

给一次性 worker 的自足任务书。照 `skill://spark-eb1a-site-ab-window`、`skill://spark-eb1a-window-ops`、
`skill://spark-eb1a-window-orchestration` 的站点规程写；命令以它们和
`experiments/2026-12-01-1201-switch/receipts/verify.sh` 为准。记录在
`experiments/2026-12-04-lowg-down-probe/`（README 有方法、读数、判据和缺口）。

**跑什么**：bundle `bundles/lowg-down`，臂 (a) down 单独冷权重、(b) gate/up + SwiGLU 接 stock 的 down。
**没有臂 (c)**（协调员裁定：(c) 冻结为不做；设计说明在 README 的 Gaps 一节）。每个点在「下一窗口的
L2 prefetch 填充」关和开两种状态下各测（填充由镜像自带的 prefetch kernel 发出，`VLLM_L2_PREFETCH_GRID=2`）。
跑两次（两个独立进程）给出离散度。只在 head（`spark-eb1a`）跑。预期停产约 29 到 34 分钟。

**对照轮**（业主经大都督裁定，第 4.6 节）：正式探针之后、恢复之前，再跑一轮 `cae77d473` 的 bundle，就是同一个探针
不带 breaker 的那一版（只有 `lowg_down.py` 不同，`candidate.json`、`judge.py` 相同）。它把「breaker 切掉多少重叠」
变成实测数：不带 breaker 的 (b) 也明显快于 (a)，重叠的贡献就小；两者差得多，breaker 的必要性就被定量证实。
只跑一次，只读 G = 6 和 G = 36 的 16 行两个点；它只是对照，失败不是即停。

执行顺序：预检 → hold → 停产 → relay 分支 tip → 正式探针（tip 的 bundle，全矩阵，两次重复，prefetch 开和关）→
对照轮（`cae77d473` 的 bundle）→ 判读 → 取回 → 恢复 → 核对。全程上限仍是 60 分钟，超即停即恢复。

**breaker**（第三轮加的）：图里每条 SwiGLU→down 边上有一个不带 PDL 启动属性的小 kernel，把程序化依赖边变成
完全依赖，消掉 (b) 里 down 藏在 SwiGLU 尾声后面的重叠混杂；两条臂的图都带（(a) 的 A 和 R 里 down 之前是同一个
breaker），相减时抵消。每个 call 的图因此多一个节点；`on` 状态的旁路填充流不受影响；减法定义不变。

**散热**：按业主规则，DGX Spark 的固件负责散热。本任务书没有温度阈值、没有降温等待、没有温度中止条件；
`kernel-local` 自己也不做冷却。

留痕分两处。**本机** `~/rt1204/`（先 `mkdir -p ~/rt1204`）：每条 `ssh … | tee ~/rt1204/N-名字.txt` 的输出，
`tee` 在本机执行。**head 的** `~/rt1204/`（第 2.2 节里建）：心跳脚本和日志、探针结果 `run1/`、`run2/`。
每一步记下起止时间（各片段自带 `date -u`）。T+0 是你开始第 1 步的时刻。
head 的登录 shell 是 zsh：多行远端命令用 `ssh spark-eb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则
heredoc 送不过去），远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。

`bash -s` 片段的 stdin 就是脚本本身。片段里任何会读 stdin 的命令行（每个 `./bin/spark …`、每个
`python3 scripts/lab.py …`）都以 `</dev/null` 结尾：否则它或它拉起的 ssh 子进程会吃掉后面的脚本行（第一轮的
`cluster stop` 就这样吞掉了收尾的 `date` 和四节点循环）。节点上的 `pgrep -af` 一律写成
`"[s]onar|[b]in/spark|[s]cripts/lab.py"` 这种方括号形式：远端 `zsh -c` 的命令行里是不带方括号的原文，匹配不到自己。

## 0. 硬规则

- 不改 kernel、不改补丁内容、不改生产配置（`config/cluster.json`、`releases/`）。范围外的任何事：停下来，
  用 `orca orchestration send --type escalation` 问大都督。
- 不对生产容器发任何请求（窗口里没有对生产的 bench，恢复后也不发）。
- 即停条件（任一条成立就跳到第 6 步恢复，然后汇报）：
  1. bundle 的逐位一致不过（`output.txt` 里有 `"case": "bits"` 且 `differs_at` 非空，或 `verdict.json` 的
     `exit` 是 1）；
  2. 某一步超过表里预计时长的两倍；
  3. 预检的任何一项和预期值不符（先问，不要自己修）；
  4. 恢复失败：直接走第 6.3 节的回滚（1129）。
- 探针的退出码 3（镜像的 prefetch kernel 在 lab 容器里编不出来）不是即停：它说明今晚只有「关」状态，
  照常跑第二次、照常恢复，并在汇报里写明。
- 对照轮（4.6，`cae77d473` 的 bundle）不是即停条件：它失败（`ctl rc` 不为 0、它的 `bits` 行 `differs_at` 非空、
  `Traceback`、异常）只把输出记进汇报，不触发即停，正式探针的结论不受影响；照常判读、取回、恢复。它只跑一次，
  不重跑。上面的第 1 条只看正式探针的 run1、run2。它拖过自己的超时线就不再等，按第 2 条直接去第 6 步。

## 1. 开工前的只读检查（T+0 到 T+5，预计 5 分钟）

节点：head `spark-eb1a`（192.168.2.23），worker `spark-141e`、`spark-a89f`、`spark-2fe7`。
每个节点的 checkout 在 `~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`。

```sh
mkdir -p ~/rt1204
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/1-precheck.txt
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse --short HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} started {{.State.StartedAt}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n"
curl -s localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]"
systemctl --user is-active dsv41-watchdog.service 2>&1
pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py" || echo "no probe processes"
df -h ~ | tail -1
EOF
```

片段在本机执行：远端部分在 head 上跑，head 再 `-n` 地读三个 worker；`tee` 把输出留在本机。

预期值，逐项对：

| 项 | 预期 |
| --- | --- |
| `~/spark-hold.json` | 不存在。存在且 holder 不是你（本 worker）：停下问大都督，不要动集群 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD | `3b6d47277`，`dirty=0` |
| 四节点容器 | `spark-ds41f spark-ds41f:1201`，一个容器 |
| 镜像 ID | 四节点都是 `sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `<checkout>/cache:/cache:rw` |
| `/health`、`/v1/models` | 都是 200 |
| `vllm:num_requests_running`、`vllm:num_requests_waiting` | 都是 0（可以是 `0.0`；1201 的行带 `{engine="0",model_name="…"}` 标签）。**不为 0：不停产**，见下 |
| `dsv41-watchdog.service` | 记下结果：`active` 就按 2.1 处理；`inactive`/`unknown`/`not-found` 不用管 |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`hold.py` |

**在途请求不为 0 就等待并回报**：每 30 秒重读一次 `/metrics` 的两个数，最多等 5 分钟，期间用
`orca orchestration task-update --note "waiting: N requests in flight"` 回报；5 分钟后仍不为 0，用
`orca orchestration send --type escalation --subject "Blocked: requests in flight"` 问大都督。等待的时间不计入
下面各步的超时线。运行时长只记录，不设阈值。

## 2. hold 和停产（T+5 到 T+9，预计 4 分钟）

### 2.1 自愈

若 1 里 `dsv41-watchdog.service` 是 `active`：`ssh -n spark-eb1a 'systemctl --user stop dsv41-watchdog.service'`，
并在第 6 步恢复后 `systemctl --user start dsv41-watchdog.service`。不是 active 就跳过，并写进汇报。

### 2.2 写 hold（按站点规程，由窗口 worker 写入并心跳）

```sh
ssh spark-eb1a 'bash -s' <<'EOF'
set -e
cat > ~/spark-hold.json <<JSON
{
  "holder": "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>",
  "since": "$(date -u +%FT%TZ)",
  "expected_end": null,
  "heartbeat": "$(date -u +%FT%TZ)",
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the low-G down probe (kernel-local, head only); the holder restores it before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-04-lowg-down-probe/; window brief .work/lowg-window-brief.md; owner opened the window"
}
JSON
mkdir -p ~/rt1204
if pgrep -af "[h]old.py"; then echo "a hold.py already runs: not starting another"; exit 3; fi
cat > ~/rt1204/hold.py <<'PY'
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
: > ~/rt1204/hb.log
nohup python3 ~/rt1204/hold.py >> ~/rt1204/hb.log 2>&1 < /dev/null &
sleep 2; pgrep -af "[h]old.py"; cat ~/spark-hold.json
EOF
```

把 `<你的 dispatch id>` 换成真实的 dispatch id。片段自己会拒绝启动第二个心跳进程（12-01 的坑：重复的启动器）。
预期：`pgrep` 列出一个 `hold.py`，`cat` 出刚写的 JSON（`heartbeat` 是当前 UTC）。

### 2.3 再确认在途请求为零，然后停

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/2-idle.txt
date -u +%FT%TZ
for i in 1 2 3; do curl -s localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]"; sleep 5; done
pgrep -af "[s]onar|[b]in/spark" || echo "no bench process"
EOF
```

三次读数都是 `vllm:num_requests_running 0` 和 `vllm:num_requests_waiting 0`，且没有 bench 进程，才继续；
否则按第 1 步的办法等待并回报。然后停：

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/2-stop.txt
set -e
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done
EOF
```

预期：`stop rc=0`（站点惯有的 `nvidia-drm fbdev` 和缺内核包的 WARN 行照常出现，不算错）；四节点
`containers=0 apps=0`。`cluster stop` 打印的第一行应是 `live: running: 4 nodes, TP4, ... image spark-ds41f:1201`；
不是 1201 就停。

## 3. 中继提交（T+9 到 T+12，预计 3 分钟；只中继到 head）

分支 `aotsukiqx/lowg-down-probe` 的 tip（sha 见 kit 清单；远端只用分支名，不依赖 sha）。bundle 的基是
`3b6d47277`（四节点都有，是 fork `site/on-main` 的祖先，所以 bundle 会带上 fork 上多出的 4 个提交，都是记录和
文档）。走 git bundle，不走 `git pull`，不走 `cluster sync`（它会拒绝只在 fork 上的提交）。

本机：

```sh
cd /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/lowg-down-probe
git bundle create /tmp/lowg.bundle 3b6d47277..aotsukiqx/lowg-down-probe
scp /tmp/lowg.bundle spark-eb1a:/tmp/lowg.bundle
```

若本机这个工作树已被删掉，改用任意一个有 `fork` 远端的 checkout：先 `git fetch fork aotsukiqx/lowg-down-probe`，
再 `git bundle create /tmp/lowg.bundle 3b6d47277..FETCH_HEAD`。

head：

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/3-relay.txt
set -e
cd ~/nvmodels/spark-ds41f
git bundle verify /tmp/lowg.bundle
git fetch -q /tmp/lowg.bundle "+refs/heads/aotsukiqx/lowg-down-probe:refs/heads/site/lowg-probe"
git checkout -q --detach refs/heads/site/lowg-probe
echo "head $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l)"
git log --oneline -1
ls experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/
for n in spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse --short HEAD) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)"' </dev/null; done
git cat-file -t cae77d473a4160985707085a9bb281c784d77c8e || echo "control commit missing: skip 4.6"
EOF
```

预期：`git bundle verify` 通过；head 的 `git log -1` 是这条分支的 tip、`dirty=0`；目录里有 `candidate.json`、
`lowg_down.py`、`judge.py`；三个 worker 仍在 `3b6d47277`。`+` 前缀必须带（`refs/heads/site/*` 可能留着旧
提交，不带会被拒而 `-q` 把错误吞掉）。
最后一行应是 `commit`：对照轮（4.6）要的 `cae77d473` 是分支 tip 的祖先，随这个 bundle 一起到了 head 的对象库，
不用再中继。打印的是 `control commit missing` 就跳过 4.6，在汇报里写明。

## 4. 探针（T+12 到 T+30，预计 18 分钟；都在 head 上）

本节的执行顺序：4.1 → 4.2 → 4.3 → 4.6 → 4.4 → 4.5，然后第 6 步。4.6 的编号排在 4.5 之后、位置放在 4.3 之后：
对照轮一跑完就判读，取回放最后（恢复更急就先恢复）。

结果目录在 checkout 之外：`~/rt1204/run1`、`~/rt1204/run2`、对照的 `~/rt1204/ctl1`（checkout 必须保持干净）。

### 4.1 预演（1 分钟）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/4-dry-run.txt
cd ~/nvmodels/spark-ds41f
python3 scripts/lab.py kernel-local experiments/2026-12-04-lowg-down-probe/bundles/lowg-down --dry-run </dev/null; echo "dry-run rc=$?"
EOF
```

预期：打印一条 `docker run --rm --gpus all ... -e VLLM_L2_PREFETCH_GRID=2 -e VLLM_L2_PREFETCH_KERNELS=tilelang
... spark-ds41f:1201 /b/lowg_down.py`，`rc=0`。

### 4.2 第一次（约 5–7 分钟；第一次要编译 TileLang kernel，缓存在 `~/.cache/spark-lab/compile`）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/4-run1.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
python3 scripts/lab.py kernel-local experiments/2026-12-04-lowg-down-probe/bundles/lowg-down --out ~/rt1204/run1 </dev/null; echo "run1 rc=$?"
date -u +%FT%TZ
python3 -c "import json; v=json.load(open(\"$HOME/rt1204/run1/verdict.json\")); print({k: v[k] for k in (\"node\",\"image\",\"exit\",\"seconds\")})"
grep -c '"case": "point"' ~/rt1204/run1/output.txt
grep '"case": "bits"' ~/rt1204/run1/output.txt | grep -v '"differs_at": \[\]' || echo "bits: all equal"
grep '"case": "error"\|Traceback' ~/rt1204/run1/output.txt || echo "no error lines"
grep -o '"timing": "[a-z]*"' ~/rt1204/run1/output.txt | sort | uniq -c
tail -1 ~/rt1204/run1/output.txt
EOF
```

预期：12 条 `"case": "point"`；每条 `"bits"` 都是 `"differs_at": []`；最后一行是
{"case": "done", "status": 0, "points": 12, "bit_mismatches": 0}`；`run1 rc=0`。
`setup` 和每条 `point` 的 `"timing"` 应是 `replay`（第一轮的事实）：`replay` 时前面有一条
`"what": "events"` 的 `note` 行写明原因，它不是错误。每条 `bits` 行的 `max_abs_diff` 里每个 `down`、`filled` 都是 `0.0`，
`non_route_differs_at` 是 `[]`；`differs_at` 非空时同行的 `differs` 写明哪次调用、哪条链、首个不同元素的位置和两边的值，
照抄进汇报。
`status` 3 且有 `"what": "prefetch"` 的 error 行 = 镜像的 prefetch kernel 不可用：照常跑第二次并恢复，汇报里写明。
`status` 1 或 rc 1 = 逐位一致不过：即停，去第 6 步。

**第一个点先看，按顺序**：

1. 第一个点的 `bits` 行：`differs_at: []`、每个 `down`、`filled` 都是 `0.0`。不过 = 即停。
2. `setup` 行的 `"timing"`：应为 `replay`。是 `events` 就停下回报（事件在图里到底能不能记，要先想清楚）。
3. 第一个点的 `down_b_us` 和 `read_b_us` 为正，且和 (a) 侧同量级（`down_a_us`、`read_cold_us`）。为负或荒唐 = 停下回报，
   不要往下跑 11 个点。
4. 第一个点的 `down_b_us` 和加 breaker 之前的同一个数比，是否变大：变大的方向说明重叠被切掉了。只记录，不设阈值。
   第一轮没有留下任何点的读数（第一个点就崩了），所以现在没有「之前」的数可比；汇报里照抄这个数并写明「无基线」。
5. `on` 状态的四张图加 `B1` 能否采集和回放（第一轮只到 `off`）。

### 4.3 第二次（重复，约 2–4 分钟）

同 4.2，把 `run1` 换成 `run2`，输出到 `~/rt1204/4-run2.txt`。

### 4.6 对照轮（T+23 到 T+27，预计 3 到 4 分钟；编号排在 4.5 之后，执行排在 4.3 之后）

跑 `cae77d473` 的 bundle（`cae77d473a4160985707085a9bb281c784d77c8e`），就是同一个探针不带 breaker 的那一版。它的
文件一个都不改，也不缩点：它的 `lowg_down.py` 只从命令行读 `--groups`、`--series`、`--states`，没有环境变量；
`candidate.json` 的 `argv` 只有脚本名，`kernel-local` 也不转发额外的参数或环境，缩点就得改它的 `candidate.json`。
所以跑全矩阵（编译缓存已热），只读 G = 6 和 G = 36 的 16 行两个点。只跑一次，不重复；失败不是即停（第 0 节）。
第 3 步打印过 `control commit missing` 的，跳过本节。

bundle 从 head 的对象库用 `git archive` 取到 checkout 之外（`~/rt1204/ctl/`）。`kernel-local` 接受 checkout 之外的
bundle 目录：挂载源先找 bundle 目录自己的文件，dry-run 打印的挂载路径就是传入的路径；输出到 `~/rt1204/ctl1`，
checkout 保持干净。对照的 `candidate.json`、`judge.py` 和 tip 的相同，只有 `lowg_down.py` 不同。

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/4-ctl.txt
cd ~/nvmodels/spark-ds41f
B=~/rt1204/ctl/experiments/2026-12-04-lowg-down-probe/bundles/lowg-down
date -u +%FT%TZ
mkdir -p ~/rt1204/ctl
git archive cae77d473a4160985707085a9bb281c784d77c8e experiments/2026-12-04-lowg-down-probe/bundles/lowg-down | tar -x -C ~/rt1204/ctl
ls $B
sha256sum $B/lowg_down.py experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/lowg_down.py
echo "checkout dirty=$(git status --porcelain | wc -l)"
python3 scripts/lab.py kernel-local $B --dry-run </dev/null; echo "dry-run rc=$?"
pgrep -af "[s]cripts/lab.py|[d]ocker run" || echo "no probe process"
python3 scripts/lab.py kernel-local $B --out ~/rt1204/ctl1 </dev/null; echo "ctl rc=$?"
date -u +%FT%TZ
python3 -c "import json; v=json.load(open(\"$HOME/rt1204/ctl1/verdict.json\")); print({k: v[k] for k in (\"node\",\"image\",\"exit\",\"seconds\")})"
grep -c '"case": "point"' ~/rt1204/ctl1/output.txt
grep '"case": "bits"' ~/rt1204/ctl1/output.txt | grep -v '"differs_at": \[\]' || echo "bits: all equal"
grep '"case": "error"\|Traceback' ~/rt1204/ctl1/output.txt || echo "no error lines"
grep -o '"timing": "[a-z]*"' ~/rt1204/ctl1/output.txt | sort | uniq -c
tail -1 ~/rt1204/ctl1/output.txt
python3 -c "
import json, os, sys
for path in sys.argv[1:]:
    if not os.path.exists(path):
        print(path, 'missing'); continue
    for line in open(path):
        r = json.loads(line) if line.startswith('{') else {}
        if r.get('case') == 'point' and r['series'] == 16 and r['experts'] in (6, 36):
            d = {s: {k: r[s]['derived'][k] for k in ('down_a_us', 'down_b_us')} for s in ('off', 'on') if s in r}
            print(path.split('/')[-2], 'G', r['experts'], d)
" ~/rt1204/run1/output.txt ~/rt1204/run2/output.txt ~/rt1204/ctl1/output.txt </dev/null
pgrep -af "[s]cripts/lab.py|[d]ocker run" || echo "no probe process"
EOF
```

预期（对不上都只记录，然后照常做 4.4 和第 6 步；`status` 3 和正式探针一样只记录）：

- `ls` 是 `candidate.json  judge.py  lowg_down.py`。两个 `sha256sum`：第一行是对照的
  `e8c010e524b0aa96fc24523dc7c54dc404a8a5285440bad590aa196d825ccf69`，第二行是 tip 的
  `c4f32551cd8639e7ec39ee20e319f50ee738b7648c77ba61894aeee269bc6468`；`checkout dirty=0`。
- dry-run 的 `docker run` 和 4.1 的只差挂载源，应是
  `/home/colin/rt1204/ctl/experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/lowg_down.py:/b/lowg_down.py:ro`；`dry-run rc=0`。
- 第一个 `pgrep` 是 `no probe process`（正式探针没有残留）。列着别的进程就不跑对照：直接做 4.4，去第 6 步。
- `ctl rc=0`；12 条 `"case": "point"`；`bits: all equal`；`no error lines`；`timing` 全是 `replay`（13 行：`setup` 一行，
  每个点一行）；最后一行是 {"case": "done", "status": 0, "points": 12, "bit_mismatches": 0}。
- 最后一段打印 6 行：`run1`、`run2`、`ctl1` 各两行（G 6 和 G 36），每行是 `off`、`on` 的 `down_a_us`、`down_b_us`。
  `ctl rc` 不为 0 或 `output.txt` 没写出来时，`ctl1` 的行会不全、没有，或只有一行 `missing`。照抄进汇报，怎么读见第 5 节。
- 最后一个 `pgrep` 是 `no probe process`。

### 4.4 判读（10 秒；纯 Python，不需要 GPU）

```sh
ssh -n spark-eb1a 'cd ~/nvmodels/spark-ds41f/experiments/2026-12-04-lowg-down-probe/bundles/lowg-down && python3 judge.py ~/rt1204/run1/output.txt ~/rt1204/run2/output.txt' | tee ~/rt1204/5-judge.txt
```

预期：一张表（每行一个点的一种状态）和一段 JSON，`verdict` 是下面三条之一。

### 4.5 取回（本机；在 4.6 之后）

```sh
R=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/lowg-down-probe/experiments/2026-12-04-lowg-down-probe/runs
mkdir -p $R && cp ~/rt1204/*.txt $R/ && scp -r spark-eb1a:~/rt1204/run1 spark-eb1a:~/rt1204/run2 spark-eb1a:~/rt1204/ctl1 spark-eb1a:~/rt1204/hb.log $R/
```

恢复更急就先恢复，恢复后再取回。对照轮没跑（跳过，或没到）就没有 `ctl1`：把它从 `scp` 里去掉。

## 5. 怎么读（细节在记录的 README）

每条 `"case": "point"` 一行是一个点，`off`/`on` 各一组，`derived` 里是每次启动的微秒：`down_a_us`、
`down_b_gbs`、`gu_b_us`、`read_cold_gbs`、`read_b_us`；两种计时键相同（`setup` 和每条 `point` 的 `timing`：`events` 或 `replay`）。
`replay` 时 `derived.method` 是 `subtraction`：每个读数是两张只差一个 kernel 的图的 replay 时间之差。图里每条 SwiGLU→down 边上有一个
breaker（不带 PDL 属性的小 kernel，把程序化依赖边变成完全依赖，消掉 (b) 的重叠混杂；两条臂都带，相减时抵消），(b) 的 down 不再是
藏在 SwiGLU 尾声后面的暴露时间；只有冷读 `read_cold_us`（R 图的整个 replay 时间）多含一个 call 一次 breaker 的启动时间。差值在噪声下
仍可以为负（GB/s 一栏会是荒唐的大数）；两次运行同一 `timing` 才可比。
`judge.py` 给出表和结论。
判据（数值界：两次重复之差和 2% 取大者；只在 G ≤ 16 的点上判，关和开各算各的）：

- (b) ≈ (a)（每个比较都在界内）：L2 的状态不改变 down 的耗时，空间在管线的填充和排空，归方向 A，(c) 不立项。
- (b) 明显快于 (a)（至少一半的比较超出界）：权重留在 L2 有真实收益，(c) 的预取值得立项。
- 介于两者之间：mixed，读表。

**对照轮**（`cae77d473` 的 bundle，没有 breaker；4.6）：行格式相同。读 G = 6 和 G = 36 的 16 行两个点
（`"series": 16`，`"experts"` 是 6 和 36），`off`、`on` 各一个。正式探针同一行的 `down_b_us` 减去对照的，就是 breaker
切掉的重叠，只记录，不设阈值：对照里 (b) 也明显快于 (a)，重叠的贡献小；两者的 `down_b_us` 差得多，breaker 的必要性
就被定量证实。它只跑一次，没有离散度，不进 `judge.py` 的裁定。

## 6. 恢复（T+30 到 T+39，预计 9 分钟）

### 6.1 head 回到生产提交（1 分钟）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/6-restore.txt
set -e
cd ~/nvmodels/spark-ds41f
git checkout -q --detach 3b6d47277
echo "head $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l)"
for n in spark-141e spark-a89f spark-2fe7; do ssh -n $n 'echo "$(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse --short HEAD) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)"' </dev/null; done
pgrep -af "[s]cripts/lab.py|[d]ocker run" || echo "no probe process"
EOF
```

预期：四节点 `3b6d47277 dirty=0`，没有探针进程。对不上就先问（`cluster start` 会想同步别的提交）。

### 6.2 启动 1201（约 2–4 分钟，就绪约 80 秒）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee -a ~/rt1204/6-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "start rc=$?"
date -u +%FT%TZ
EOF
```

预期：`cluster ready; memory guards are active on all nodes (+8xs)`，`start rc=0`。

### 6.3 启动失败的回滚（只在 6.2 失败时）

四节点 `git -C ~/nvmodels/spark-ds41f checkout -q --detach dcebc4d5b`（那一份的 `config/cluster.json` 是
`spark-ds41f:1129`，镜像在四个节点上都在），再在 head 上跑同一条 `cluster start --replace --apply`，
然后照 6.4 核对（镜像应为 `spark-ds41f:1129`）。汇报里写明回滚已做、原因和证据。

### 6.4 核对（3 分钟；照 1201 切换那次的 `verify.sh`）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1204/7-verify.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
for n in spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse --short HEAD) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}}"; docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -E "PREFILL_CHUNK_TIER|DEV_MODE"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"' </dev/null
done
echo "== spark-eb1a $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l)"
docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}}"
docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -E "PREFILL_CHUNK_TIER|DEV_MODE"
docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"
docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"
docker logs spark-ds41f 2>&1 | grep -m1 "8192-token tier" | cut -c1-220
echo "== health"; curl -s -o /dev/null -w "health %{http_code}\n" localhost:8000/health; curl -s -o /dev/null -w "models %{http_code}\n" localhost:8000/v1/models
echo "== doctor --live"; ./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; echo "doctor rc=$?"
for n in spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py" || echo "$(hostname) no probe process"' </dev/null; done
pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py" || echo "spark-eb1a no probe process"
EOF
```

预期（四节点）：`3b6d47277 dirty=0`；镜像 `spark-ds41f:1201` =
`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`；环境里 `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`、
没有 `VLLM_SERVER_DEV_MODE`；绑定只有 `/hub:ro` 和 `/cache:rw`；`docker ps` 是 `spark-ds41f spark-ds41f:1201`；
head 的日志有 `8192-token tier` 那一行（worker 的日志没有这一行，靠环境证明）；`health 200`、`models 200`；
`doctor --live` 输出 `configuration OK; live cluster matches with 6 warnings`，rc 0；没有探针进程。

### 6.5 收尾

- 2.1 停过 `dsv41-watchdog.service` 的话，现在 `systemctl --user start dsv41-watchdog.service`。
- hold 留着：把 `heartbeat` 和 `note` 刷新成「production restored at <UTC>; receipts then close」。窗口由业主
  关闭，`~/spark-hold.json` 由大都督核实恢复后移走，你不要删。
- 心跳进程 `hold.py` 在大都督核实后停：`pkill -f "rt1204/[h]old.py"`（大都督说停再停）。

## 7. 预先授权的偏离（之外一律停下问）

- 改 bundle 脚本或 `candidate.json` 里的路径、参数笔误（记下改了什么、为什么）。
- 对一次瞬时错误（ssh 断、docker 启动失败一次）重跑同一步一次。
- 缩短点：`candidate.json` 的 `argv` 加 `"--groups", "6,12,24,36"`（先保 16 行的 G ∈ {6, 12, 24, 36}），或
  `"--series", "16"` 只跑 16 行的系列；仍要跑两次。不适用于对照轮：对照的 bundle 一个文件都不改（4.6）。
- 超时就跳过第二次、跳过对照轮、跳过取回，直接恢复。
- 不允许：改 kernel、补丁内容、生产配置、镜像 tag；`--change-shape`；rsync 脏工作树；对生产容器发任何请求。

## 8. 时间表（T+0 是开始第 1 步的时刻；停产约 29 到 34 分钟，全程上限 60 分钟）

| 步 | 起止 | 预计 | 超时线（两倍） |
| --- | --- | --- | --- |
| 1 只读检查（含等待在途请求） | T+0 到 T+5 | 5 min | 10 min |
| 2 hold + 停产 | T+5 到 T+9 | 4 min | 8 min |
| 3 中继到 head | T+9 到 T+12 | 3 min | 6 min |
| 4.1–4.2 预演 + 第一次 | T+12 到 T+19 | 7 min | 14 min |
| 4.3 第二次 | T+19 到 T+23 | 4 min | 8 min |
| 4.6 对照轮 | T+23 到 T+27 | 3 到 4 min | 8 min |
| 4.4–4.5 判读 + 取回 | T+27 到 T+30 | 3 min | 可跳过取回 |
| 6.1–6.2 回到 3b6d47277 + 启动 | T+30 到 T+35 | 5 min | 10 min |
| 6.4 核对 | T+35 到 T+39 | 4 min | 8 min |

停产从 2.3 的 `cluster stop` 起，到 6.2 的 `cluster ready` 止，预计 26 到 31 分钟。T+45 还没开始的步骤一律跳过，
直接恢复；T+60 之前生产必须回来（回滚也算回来）。

## 9. 要带回来的证据

- 本机 `~/rt1204/*.txt`：`1-precheck`、`2-idle`、`2-stop`、`3-relay`、`4-dry-run`、`4-run1`、`4-run2`、`4-ctl`、
  `5-judge`、`6-restore`、`7-verify`；head 的 `~/rt1204/`：`hb.log`，以及 `run1/`、`run2/`、`ctl1/` 的 `output.txt`
  和 `verdict.json`。
- 对照轮（没跑也要写明为什么）：`4-ctl.txt` 里的两个 `sha256sum`、dry-run 的挂载路径、`ctl rc`，和 4.6 最后一段
  打印的 run1、run2、ctl1 两个点的 `down_a_us`、`down_b_us`，原样照抄。
- 停机前后和恢复后的：四节点镜像 tag 与摘要、health、`vllm:num_requests_*`、`doctor --live` 的整段输出。
- 每一步的实际起止时间（各文件的 `date -u` 行），每步的 rc，偏离和原因，没做的步骤，`judge.py` 的整段输出。
