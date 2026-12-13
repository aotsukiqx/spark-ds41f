# 窗口任务书：CopyDrafter 31 + 边际 DeadRows tau + 饥饿逃逸筛选（spark-eb1a；窗口待开，拿到即执行）

给一次性 worker 的自足任务书。以 `90771bb02:experiments/2026-12-04-lowg-down-probe/window-brief.md` 为底，
按 `skill://spark-eb1a-site-ab-window`、`skill://spark-ds41f-release-suite-on-site`、`skill://spark-eb1a-window-ops`、
`skill://spark-ds41f-live-perf-observe` 及仓库实际脚本（`bin/spark bench`、`scripts/sonar_table.py`）编写。
实验目录：`experiments/2026-12-13-copy31-dead-rows-starvation/`。

**跑什么**：不构建新镜像，使用生产镜像 `spark-ds41f:1201` + 只读挂载 `screen/speculative.py`（sha256 `09bcb5c0f7cb`）和
`screen/adaptive_verification.py`（sha256 `8014b3062fc8`）到容器内 `/opt/spark-ds41f/candidate/vllm/`：
- **Arm 0（默认行为对照）**：`screen-1201-arm0-dev.json`（两补丁挂载 + 零新环境变量 + `VLLM_SERVER_DEV_MODE=1`）。验证默认行为与 1201 生产逐位相同。
- **Arm 1（主候选，2 次 boot）**：`screen-1201-arm1-dev.json`（两补丁挂载 + 7 个 `#1361` 环境变量 + `VLLM_SERVER_DEV_MODE=1`）。
- **Arm 2（可选，单独 boot）**：`screen-1201-arm2-dev.json`（仅改 `SPARKNET_ROCE_ALLREDUCE_DISPATCH_MAX_BYTES=163840`，与 Arm 1 分开 boot 以保持单变量归因；时间紧张时优先跳过 Arm 2，不影响 Arm 0/Arm 1 结论）。

**重要差异（与 12-04 探针窗口不同）**：
本次挂载的两个 `.py` 覆盖文件位于实验目录 `screen/` 下，**四个节点都跑容器，因此 bundle 必须中继并检出到全部四个节点**（参照 `2026-11-30-sched-yield-screen` 的做法），恢复时全部四个节点退回生产提交 `3b6d4727775487669019d6c3d74c008cd61b75c0`。

**散热与留痕**：
- 散热：按业主规则由固件负责，所有 `bin/spark bench` 命令带 `--cool-below 0 --allow-mismatch`，不设温度中止。
- 留痕：本机 `~/rt1213w/`（`mkdir -p ~/rt1213w`）存每步 `tee` 日志；head `~/rt1213w/` 存 `hold.py`、`hb.log` 及套件输出目录（在 checkout 之外，保持 checkout 干净）。
- head 登录 shell 为 zsh：多行远端命令用 `ssh spark-eb1a 'bash -s' <<'EOF'`；片段内每条 `bin/spark`、`ssh -n`、`python3` 均加 `</dev/null`（避免 stdin 被 ssh 子进程吞掉）；`pgrep`/`pkill` 一律使用方括号写法（如 `"[s]onar|[b]in/spark"`）避免匹配自身。

## 0. 硬规则

- 不改 kernel、不改补丁内容、不改生产配置（`config/cluster.json`、`releases/`）、不构建镜像、不向 `origin` push。
- **绝不探测 `POST /collective_rpc`**：会触发 EngineCore 致命退出；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求前先读 `~/spark-hold.json`；预检发现非预期 hold 残留时停下问协调员，不即兴覆盖。
- **即停条件**（任一条成立立即跳到第 6 步恢复生产，然后汇报）：
  1. Arm 0 或 Arm 1 的 `quality` 门失败或与 1201 文本确定性出现任何差异；
  2. 任何一步超过表里超时线（两倍预计时长）；
  3. 预检任何一项与预期不符（先问协调员，不自行修复）；
  4. 容器启动报 `KernelNotPreparedError` 或连续两次启动失败；
  5. 到达总硬线 **T+150 min**（3 小时窗口留 30 分钟恢复缓冲，确保 **T+180 min** 前生产必回）。

## 1. 开工前的只读预检（T+0 到 T+5，预计 5 分钟）

节点：head `spark-eb1a`（192.168.2.23），worker `spark-141e`、`spark-a89f`、`spark-2fe7`。

```sh
mkdir -p ~/rt1213w
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/1-precheck.txt
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} started {{.State.StartedAt}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n"
curl -s localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py" || echo "no probe processes"
df -h ~ | tail -1
EOF
```

预期值逐项核对：

| 项 | 预期 |
| --- | --- |
| `~/spark-hold.json` | 不存在（若存在上一个窗口留下的 `"production restored"` hold，停下问协调员确认后再改写 holder、不启第二个心跳） |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | `3b6d4727775487669019d6c3d74c008cd61b75c0`，`dirty=0` |
| 四节点容器 | 仅一个 `spark-ds41f`（镜像 `spark-ds41f:1201`） |
| 镜像 ID | 四节点均为 `sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f` |
| 绑定 | 仅 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| `/health`、`/v1/models` | 均为 `200` |
| `vllm:num_requests_running` / `waiting` | 均为 `0`（或 `0.0`）。**不为 0 不停产**：每 30 s 重读，最多等 5 分钟并 `task-update`，超时则 escalation |
| `dsv41-watchdog.service` | 记录状态：`active` 则在 2.1 停止；`inactive`/`not-found` 跳过 |
| 探针/bench 进程 | 无 `sonar`、`bin/spark`、`scripts/lab.py`、`hold.py` |

## 2. hold 与停产（T+5 到 T+10，预计 5 分钟）

### 2.1 先停自愈（若 1 中为 `active`）

```sh
ssh -n spark-eb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1213w/2-watchdog.txt
```

### 2.2 写 hold 与启动心跳

将 `<你的 dispatch id>` 替换为本 worker 真实 dispatch id：

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/2-hold.txt
set -e
cat > ~/spark-hold.json <<JSON
{
  "holder": "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>",
  "since": "$(date -u +%FT%TZ)",
  "expected_end": null,
  "heartbeat": "$(date -u +%FT%TZ)",
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for copy31 + marginal dead-rows tau + starvation escape screening (Arm 0/1/2); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-13-copy31-dead-rows-starvation/window-brief.md; owner opened the window"
}
JSON
mkdir -p ~/rt1213w
if pgrep -af "[h]old.py"; then echo "a hold.py already runs: not starting another"; exit 3; fi
cat > ~/rt1213w/hold.py <<'PY'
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
: > ~/rt1213w/hb.log
nohup python3 ~/rt1213w/hold.py >> ~/rt1213w/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 确认在途为零并停产

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/2-stop.txt
set -e
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
for i in 1 2 3; do curl -s localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]"; sleep 5; done
./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done
EOF
```

预期：`stop rc=0`，四节点均为 `containers=0 apps=0`。

## 3. 中继提交到全部四个节点（T+10 到 T+14，预计 4 分钟）

因容器只读挂载 `experiments/2026-12-13-copy31-dead-rows-starvation/screen/{speculative,adaptive_verification}.py`，四个节点都必须检出本实验分支 tip。

本机打包并传到 head（若工作树已删，从任意含 `fork` 远端的 checkout 先 `git fetch fork aotsukiqx/copy31-dead-rows-starvation` 再打 bundle）：

```sh
git bundle create /tmp/copy31.bundle 3b6d4727775487669019d6c3d74c008cd61b75c0..aotsukiqx/copy31-dead-rows-starvation
scp /tmp/copy31.bundle spark-eb1a:/tmp/copy31.bundle
```

head 分发到四个节点并检出：

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do
  scp -q /tmp/copy31.bundle $n:/tmp/copy31.bundle </dev/null
done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/copy31.bundle >/dev/null; git fetch -q /tmp/copy31.bundle "+refs/heads/aotsukiqx/copy31-dead-rows-starvation:refs/heads/site/copy31-screen"; git checkout -q --detach refs/heads/site/copy31-screen; echo "$(hostname) $(git rev-parse HEAD) dirty=$(git status --porcelain | wc -l)"; sha256sum experiments/2026-12-13-copy31-dead-rows-starvation/screen/speculative.py experiments/2026-12-13-copy31-dead-rows-starvation/screen/adaptive_verification.py' </dev/null
done
EOF
```

预期：四节点同一完整 SHA、`dirty=0`，两个 `sha256sum` 分别为：
- `09bcb5c0f7cbb293d973946aa64c008d33a87492339d969d3469d2485909e65a` (`screen/speculative.py`)
- `8014b3062fc89fc2d253c677db63e0f5979ea560881800f71c9d16e0e23692fd` (`screen/adaptive_verification.py`)

## 4. 各臂启动与套件测试（T+14 到 T+145）

参考基线：`REF=manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched`。
每个臂启动后先验证容器内挂载文件 sha256 与环境变量，再跑套件。

### 4.1 Arm 0：默认行为对照（T+14 到 T+32，预计 18 分钟）

- 配置：`experiments/2026-12-13-copy31-dead-rows-starvation/screen-1201-arm0-dev.json`
- 新增环境变量：无（仅 `VLLM_SERVER_DEV_MODE=1`）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/4-arm0.txt
set -e
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-13-copy31-dead-rows-starvation/screen-1201-arm0-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM cluster start --replace --apply --unqualified-shape </dev/null; echo "arm0 start rc=$?"
docker exec spark-ds41f sha256sum /opt/spark-ds41f/candidate/vllm/vllm/config/speculative.py /opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/spec_decode/adaptive_verification.py </dev/null
./bin/spark --cluster-config $ARM bench --suites quality --allow-mismatch --cool-below 0 --output ~/rt1213w/arm0-quality </dev/null; echo "arm0 quality rc=$?"
./bin/spark --cluster-config $ARM bench --suite single-stream --compare none --allow-mismatch --cool-below 0 --label arm0 --output ~/rt1213w/suites/arm0-ss/arm0 </dev/null; echo "arm0 ss rc=$?"
date -u +%FT%TZ
EOF
```

判据：`arm0 quality rc=0`（0 errors，与 1201 文本逐位一致）；`single-stream` `c1` 在 1201（`86.8 tok/s`）的 `±1.5%` 内（`< -2.0%` 即失败）。

### 4.2 Arm 1：主候选（Boot 1 + Boot 2，T+32 到 T+118，预计 86 分钟）

- 配置：`experiments/2026-12-13-copy31-dead-rows-starvation/screen-1201-arm1-dev.json`
- 环境变量：`SPARK_DS41F_COPY_MIN_MATCH=16`、`SPARK_DS41F_COPY_MAX_DRAFTS=31`、`SPARK_DS41F_COPY_INITIAL_DRAFTS=8`、`SPARK_DS41F_C1_CONCAVE_COPY=1`、`SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU=1`、`SPARK_DS41F_MARGINAL_TAU=1`、`SPARK_DS41F_MARGINAL_TAU_CAP=0.25`（加 `VLLM_SERVER_DEV_MODE=1`）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/4-arm1-b1.txt
set -e
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-13-copy31-dead-rows-starvation/screen-1201-arm1-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM cluster start --replace --apply --unqualified-shape </dev/null; echo "arm1-b1 start rc=$?"
docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -E "^SPARK_DS41F_(COPY_|C1_CONCAVE|UNCLAMP_DEAD|MARGINAL_TAU)" | sort
./bin/spark --cluster-config $ARM bench --suites quality --allow-mismatch --cool-below 0 --output ~/rt1213w/arm1-quality </dev/null; echo "arm1 quality rc=$?"
./bin/spark --cluster-config $ARM bench --suite release-eb1a --compare none --allow-mismatch --cool-below 0 --label arm1 --output ~/rt1213w/suites/copy31-rel/arm1 </dev/null; echo "arm1 rel rc=$?"
./bin/spark --cluster-config $ARM bench --suite single-stream --compare none --allow-mismatch --cool-below 0 --label arm1 --output ~/rt1213w/suites/copy31-ss/arm1 </dev/null; echo "arm1 ss rc=$?"
./bin/spark --cluster-config $ARM bench --suite sampled --compare none --allow-mismatch --cool-below 0 --label arm1 --output ~/rt1213w/suites/copy31-samp/arm1 </dev/null; echo "arm1 samp rc=$?"
date -u +%FT%TZ
EOF
```

Boot 2（重复 `release-eb1a`，沿用 Boot 1 的 `--corpus`）：

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/4-arm1-b2.txt
set -e
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-13-copy31-dead-rows-starvation/screen-1201-arm1-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM cluster start --replace --apply --unqualified-shape </dev/null; echo "arm1-b2 start rc=$?"
./bin/spark --cluster-config $ARM bench --suite release-eb1a --corpus ~/rt1213w/suites/copy31-rel/arm1/model.json.gz --compare none --allow-mismatch --cool-below 0 --label arm1-again --output ~/rt1213w/suites/copy31-rel/arm1-again </dev/null; echo "arm1-b2 rel rc=$?"
date -u +%FT%TZ
EOF
```

### 4.3 Arm 2：可选 all-reduce 阈值（单独 boot，T+118 到 T+145；超时则跳过）

仅当当前时刻早于 T+110 时执行；否则跳过直奔第 6 步恢复。
- 配置：`experiments/2026-12-13-copy31-dead-rows-starvation/screen-1201-arm2-dev.json`
- 环境变量：`SPARKNET_ROCE_ALLREDUCE_DISPATCH_MAX_BYTES=163840`（加 `VLLM_SERVER_DEV_MODE=1`）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/4-arm2.txt
set -e
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-13-copy31-dead-rows-starvation/screen-1201-arm2-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM cluster start --replace --apply --unqualified-shape </dev/null; echo "arm2 start rc=$?"
docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep "SPARKNET_ROCE_ALLREDUCE_DISPATCH_MAX_BYTES"
./bin/spark --cluster-config $ARM bench --suite release-eb1a --compare none --allow-mismatch --cool-below 0 --label arm2 --output ~/rt1213w/suites/copy31-arm2/arm2 </dev/null; echo "arm2 rel rc=$?"
date -u +%FT%TZ
EOF
```

### 4.4 生成对照表（纯 Python，不占 GPU，可在恢复后跑）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/5-tables.txt
cd ~/nvmodels/spark-ds41f
python3 scripts/sonar_table.py --suites-dir ~/rt1213w/suites copy31-rel arm1 manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched arm1-again </dev/null || true
python3 scripts/sonar_table.py --suites-dir ~/rt1213w/suites copy31-ss arm1 manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-single-stream </dev/null || true
python3 scripts/sonar_table.py --suites-dir ~/rt1213w/suites copy31-samp arm1 manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled </dev/null || true
EOF
```

## 5. 怎么读（质量、确定性与数值界）

1. **质量与文本确定性门**：`arm0-quality` 与 `arm1-quality` 必须 0 errors 且 greedy 输出与 1201 逐位相同（任一不符即判失败）。
2. **数值界（对 `manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched*`）**：
   - **Arm 0**：`c1`、`c8`、`c16`、`poisson` paired decode 均在 `±1.5%` 内（`< -2.0%` 失败）。
   - **Arm 1**：`c1` `>= -1.0%`（`< -2.0%` 失败）；`poisson` paired decode `>= +1.0%`（`< -1.5%` 失败）；`c8` paired decode `>= -1.0%`（`< -2.0%` 失败）；`c16` paired decode `>= -0.5%`（`< -1.5%` 失败）；`prefill` 在 `±2.0%` 内（`< -3.0%` 失败）；`sampled` 全部 `>= -1.5%`（`< -2.5%` 失败）。
   - **Arm 2**：`c16` paired decode `>= +0.5%`（`< -1.0%` 失败），`c8` `>= 0%`（`< -1.5%` 失败）。

## 6. 恢复生产（T+145 到 T+160；硬线：T+180 前生产必须回来）

### 6.1 停筛选臂并将四节点退回生产完整 SHA

**避开 12-01 restore.sh 的短 SHA 坑**：下面使用完整 40 位 SHA `3b6d4727775487669019d6c3d74c008cd61b75c0` 比较；**且即使某个节点校验打印异常，也绝不阻断 6.2 启动生产——先启动生产，再报告差异**。

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/6-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config experiments/2026-12-13-copy31-dead-rows-starvation/screen-1201-arm1-dev.json cluster stop --apply --parallel </dev/null || true
TARGET=3b6d4727775487669019d6c3d74c008cd61b75c0
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "cd ~/nvmodels/spark-ds41f && git checkout -q --detach $TARGET && echo \"\$(hostname) \$(git rev-parse HEAD) dirty=\$(git status --porcelain | wc -l)\"" </dev/null || echo "$n checkout_failed"
done
EOF
```

### 6.2 从 `config/cluster.json` 启动生产 1201

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee -a ~/rt1213w/6-restore.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "start rc=$?"
date -u +%FT%TZ
EOF
```

预期：`start rc=0`，`cluster ready; memory guards are active on all nodes`。若 6.2 失败，立即执行回滚：四节点 `git checkout -q --detach dcebc4d5b`（1129）后重跑 `cluster start --replace --apply`。

### 6.3 恢复核对（`doctor --live`、health、models、四节点绑定）

```sh
ssh spark-eb1a 'bash -s' <<'EOF' | tee ~/rt1213w/7-verify.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
TARGET=3b6d4727775487669019d6c3d74c008cd61b75c0
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"== \$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD) match=\$([ \"\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD)\" = \"$TARGET\" ] && echo OK || echo MISMATCH) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)\"; docker inspect spark-ds41f --format 'image {{.Config.Image}} {{.Image}}'; docker inspect spark-ds41f --format 'bind {{range .HostConfig.Binds}}{{.}} {{end}}'; docker ps --format 'ps {{.Names}} {{.Image}} {{.Status}}'" </dev/null
done
curl -s -o /dev/null -w "health %{http_code}\n" localhost:8000/health
curl -s -o /dev/null -w "models %{http_code}\n" localhost:8000/v1/models
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; echo "doctor rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py" || echo "$(hostname) no bench process"' </dev/null
done
EOF
```

预期：四节点 `match=OK dirty=0`，镜像 `spark-ds41f:1201`，绑定仅 `/hub:ro` 和 `/cache:rw`（无 `screen/` 覆盖），`health 200`、`models 200`，`doctor --live` rc=0，无 bench 进程。

### 6.4 收尾（自愈与 hold）

1. 若 2.1 停过 `dsv41-watchdog.service`，最后恢复它：`ssh -n spark-eb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. **hold 保留心跳**：刷新 `~/spark-hold.json` 的 `note` 为 `"production restored at <UTC>; awaiting coordinator confirmation"`，**不要删除 `~/spark-hold.json`，不要停 `hold.py`**，等协调员（大都督/集群研发）核实恢复后再指示撤除。

## 7. 预先授权的偏离

- 超时时按优先级跳过：先跳 Arm 2 → 再跳 `sampled` → 再跳 Arm 1 Boot 2 → 直接恢复生产。
- 瞬时 SSH/docker 错误可重试同一步一次。
- 不允许：改补丁/kernel/生产配置、`--change-shape`、向生产容器发请求、未确认删 hold。

## 8. 时间表（T+0 = 开始第 1 步；预计 2–2.5 小时，硬线 T+180 生产必回）

| 步 | 起止 | 预计 | 超时线 |
| --- | --- | --- | --- |
| 1 只读预检 | T+0–T+5 | 5 min | 10 min |
| 2 hold + 停产 | T+5–T+10 | 5 min | 10 min |
| 3 四节点中继 | T+10–T+14 | 4 min | 8 min |
| 4.1 Arm 0（quality + single-stream） | T+14–T+32 | 18 min | 36 min |
| 4.2 Arm 1 Boot 1 + Boot 2 | T+32–T+118 | 86 min | 130 min |
| 4.3 Arm 2（可选） | T+118–T+145 | 27 min | T+110 后跳过 |
| 6 恢复 + 核对 | T+145–T+160 | 15 min | T+150 强制开始，T+180 必回 |

## 9. 回执落盘与带回证据

- 本机 `~/rt1213w/*.txt`：`1-precheck`、`2-watchdog`、`2-hold`、`2-stop`、`3-relay`、`4-arm0`、`4-arm1-b1`、`4-arm1-b2`、（可选 `4-arm2`）、`5-tables`、`6-restore`、`7-verify`。
- head `~/rt1213w/`：`hb.log`、`arm0-quality/`、`arm1-quality/`、`suites/`。
- 汇报中照抄：四节点恢复核对输出、`doctor --live` 输出、`5-tables.txt` 完整对照表、每步起止时间与 rc。
