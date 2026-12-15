# 切换窗口任务书：生产从 1017 切到 1214（spark-eb1a；拿到即执行，切完不恢复）
给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-15-ds1214-qualification/`。
结构、硬规则和复用的片段照 `suites-window-brief.md`（提交 `a495e833a200`；下称窗口 2）与 `window-brief.md`（提交
`e6e05d786d19`；下称窗口 1）；集群侧规则见仓库 `AGENTS.md`「Shared cluster windows」。

**这次与前两个窗口不同：最后不恢复 1017。** 生产在窗口结束时跑的是 1214，从 `config/cluster.json` 的
`tp4-switched-eb1a` 启动，节点停在新提交 `WINDOW_SHA`（分支 `aotsukiqx/ds1214-release-1214`，release
`spark-ds41f-1214`）。回滚在第 6 节，单独一段、命令完整，只在核对失败或协调员裁定时执行。

## 关于这个 release 的三件事（记录，不是结论）

1. 投机解码的 GLP 向量仍是 1017 的那一版（`config/cluster.json` 第 29 到 33 行那个文件，
   `glp.deepseek-v41-flash-1017-GLP-27-L11-37-a3.5.gguf`），没有 1214 的版本。两个窗口里 1214 就是在它之上跑的：
   确定性在三次启动上一致，质量两项（tool-eval-bench、LongBench v2 12 题）都跑通了。
2. tool-eval-bench，90 对 1017 的 92：这是 bench 的折算分（0 到 100）；原始分是 187 对 192，满分 208。同一 104 个
   场景，各一次、无重复。9 个场景双向变动（1214 低 6 个：TC-13、TC-28、TC-50、TC-63、TC-74、TC-99；高 3 个：
   TC-51、TC-72、TC-81）。TC-74 与 TC-13 是同一类失分：该等工具结果时没等（bench 自己的摘要是「Batched send_email
   with create_calendar_event in the same turn instead of waiting for the create_calendar_event result」与「Retried
   search before receiving the first result」）。出处：1214 在 `e6e05d786d19` 的
   `experiments/2026-12-15-ds1214-qualification/receipts/05-quality/quality/results/tool-eval/tool-eval-bench.json`
   第 13、143、144 行；1017 在 `site/on-main` 的 `experiments/2026-12-01-quality-eval-1201/results/tool-eval/tool-eval-bench.json`
   第 12、142、143 行。
3. 吞吐与 1017 持平，差异在两次启动自身的波动内。原始读数（output tok/s，1214 对 1201 的记录）：release 套件 c16
   275.517 / 274.823（两次启动）对 274.937，c8 208.107 / 207.723 对 208.120，两次启动之间差 0.25 % 与 0.18 %；
   single-stream c1 87.473 对 86.753；sampled c16 270.913 对 269.663、c8 202.827 对 204.860、c1 85.803 对 84.463。表在
   `manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched*/README.md` 与 `~/rt1215w2/REPORT.md`。

**镜像不变、栈不变、补丁不变，只换权重。** 生产镜像仍是 `spark-ds41f:1201`
（`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`），节点上的权重是
`~/nvmodels/DeepSeek-V4.1-Flash-1214`。不构建、不改补丁、不改生产配置：要部署的配置已经在 `WINDOW_SHA` 里。

**派工前提**（给协调员读；缺一条就不派工）：release 分支已提交并推到 fork 的 `aotsukiqx/ds1214-release-1214`，
`WINDOW_SHA` 是它的完整 40 位；两个 qualification 窗口已验收；**执行前由协调员确认 hold 在**（2.2 的沿用分支；没有 hold
就按 2.2 新建）；**窗口结束不撤 hold，改写它的 rule 与 note**（第 7 节）；删 `.packed` 的 sudo 共 8 次已授权（正常路径删
1017 的 4 次 + 回滚路径删 1214 的 4 次；见第 9 节的事实表）。业主今晚的目标：完成生产切换到 1214 并深度测评，生产流量
不恢复，明早验收后才开流量；停机时长不是约束。

**Engram 陷阱（整个窗口的关键）**：1017 与 1214 的 Engram 张量同形状、同字节数，本栈的读取器只看「文件存在且字节数等于
预期」（`open_disk_rows`），不看权重版本。所以换权重启动之前必须先删旧的 `.packed`：切到 1214 之前删 1017 的（本窗口
4.1），回滚到 1017 之前删 1214 的（第 6 节）。1214 的启动要在日志里看到 8 行 `reused=False`、`written_bytes>0`、
0 行 `reused=True`。删除脚本 `scripts/drop-engram-packed.py`（`experiments/2026-12-15-ds1214-qualification/scripts/`，
sha256 前 16 位 `46cb482a0897d8c4`，与两个窗口跑过的那一份逐字节相同）只在引擎停着的时候删。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`
（hostname `spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname `spark-141e`，
rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名
`spark-eb1a spark-141e spark-a89f spark-2fe7`。`spark-eb1a` 是主机名，不是本机别名。每个节点的检出在
`~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处。本机 `~/rt1215sw/`（新目录，不碰 `~/rt1215/` 与 `~/rt1215w2/`）：每个 `ssh … | tee ~/rt1215sw/N-名字.txt` 的输出，
`tee` 在本机执行。头节点的 `~/rt1215/`：心跳脚本和日志、Engram 删前记录、渲染输出，都在检出之外；复用的片段正文里写死了
这个目录，所以 1.3 的归档块先把前两个窗口留在那里的东西归档。每一步记下起止时间（片段自带 `date -u`）。T+0 是你开始
第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒，之后用 `echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc 送不过去），
远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条
`python3 …`、每条远端 `ssh -n` 都以 `</dev/null` 结尾，否则它或它拉起的 ssh 子进程会吃掉后面的脚本行（12-04 实测）。
`pgrep`/`pkill` 一律方括号写法（`"[s]onar|[b]in/spark"`）。

## 0. 硬规则

- 不构建镜像、不改补丁、不改仓库里的任何文件（`config/cluster.json`、`releases/`、锁文件都不动）、不向 `origin` push、
  不 `cluster sync`、不 `--change-shape`、不用 rsync 推脏工作树。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- **即停条件**（任一条成立：跳到第 6 节回滚，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 启动 1214 之后三样核对（4.2、4.3）任何一样看不到：容器不是本次新建的、命令行里不是 `DeepSeek-V4.1-Flash-1214`、
     8 行 `Engram packed rows` 不全是 `reused=False` 且 `written_bytes>0`；
  3. 第 5 节核对任何一项 FAIL（渲染、`/v1/models`、`doctor --live`）；
  4. 任何一步超过第 10 节表里的超时线；
  5. 连续两次启动失败，或启动日志出现 `KernelNotPreparedError`；
  6. 硬线：到 T+`WINDOW_HARD_MIN`（默认 45 分钟）仍未到「1214 核对通过」（第 5 节 `verify ok`），就强制回滚（第 6 节）。
     停机时长不是约束：时间表只是预计，不是停机上限；业主明早验收后才开流量。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。
- sudo 只用第 9 节事实表列出的 8 次（第 421 行与第 581 行，各在四节点循环里）；派工没列到的 sudo 一律降级为不带 sudo 并报告。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的 release 提交完整 SHA（40 位）}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-45}"
mkdir -p ~/rt1215sw
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; } | tee ~/rt1215sw/0-dispatch.txt
```

`WINDOW_SHA` 是分支 `aotsukiqx/ds1214-release-1214` 上那个提交的完整 SHA：从 `site/on-main` 的 `b0bb73b211` 起，含
release `spark-ds41f-1214`（`releases/spark-ds41f-1214/`、`manifests/baselines/2026-12-15-spark-ds41f-1214.json`、三个套件
目录）和指向它的 `config/cluster.json`。`WINDOW_HARD_MIN` 是生产必须回来的硬线（分钟）。

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

（照窗口 2 的 1.1，只改 tee 路径。）

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1215sw/1-start.txt
```

### 1.2 四个别名各打到哪个主机

（照窗口 2 的 1.2，正文相同，只改 tee 路径。）

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1215sw/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的归档与只读预检

三个块，按顺序。**归档块**（照窗口 2 的 1.3，正文逐字节相同，只改 tee 路径）：前两个窗口留在头节点 `~/rt1215/` 的回执
（`engram-before.*.txt`、`drop-1017.*.txt`、`boot1-engram.txt`、`suites/`、`failed-starts/`）会被本窗口的同名文件覆盖，所以先整体
挪进带时刻的子目录，什么都不删。`drop-engram-packed.py`、`hold.py`、`restore.sh`、`hb.log`、`prev-*` 留在原地（归档块的
`find` 行含 `! -name hb.log`）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/1-archive.txt
if [ -d ~/rt1215 ]; then
  P=~/rt1215/prev-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$P"
  find ~/rt1215 -mindepth 1 -maxdepth 1 ! -name hold.py ! -name drop-engram-packed.py ! -name restore.sh ! -name hb.log ! -name 'prev-*' -exec mv -t "$P" {} +
  echo "archived into $P:"; ls -1 "$P"
fi
echo "left in ~/rt1215:"; ls -1A ~/rt1215 2>/dev/null || echo "(no ~/rt1215)"
EOF
```

期望：`left in ~/rt1215:` 只列出 `drop-engram-packed.py`、`hold.py`、`restore.sh`、`prev-<时刻>` 和 `hb.log`（没有的就不列）。
还有别的名字：停下问协调员，不往下走。

**预检块**（照窗口 2 的 1.3，正文逐字节相同，只改 tee 路径；预检块里没有 sudo）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/1-precheck.txt
mkdir -p ~/rt1215
date -u +%FT%TZ
cat ~/spark-hold.json 2>/dev/null || echo "NO HOLD"
cat ~/spark-request.json 2>/dev/null || echo "NO REQUEST"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) up $(uptime -p)"; git -C ~/nvmodels/spark-ds41f rev-parse HEAD; echo "dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)"; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}} running {{.State.Running}} started {{.State.StartedAt}} profile {{index .Config.Labels \"spark.cluster-config\"}}"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "{{json .Config.Cmd}}" | grep -o "/hub/DeepSeek-V4.1-Flash-[0-9]*" | sort -u; test -d ~/nvmodels/DeepSeek-V4.1-Flash-1214 && echo "1214 weights present" || echo "1214 weights ABSENT"; ls -ld ~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1' </dev/null
done
curl -s localhost:8000/health -o /dev/null -w "health %{http_code}\n"
curl -s localhost:8000/v1/models -o /dev/null -w "models %{http_code}\n"
curl -s localhost:8000/v1/models | grep -o '"root":"[^"]*"'
curl -sf --max-time 10 localhost:8000/metrics | grep -E "^vllm:num_requests_(running|waiting)[{ ]" || echo "metrics unreadable"
systemctl --user is-active dsv41-watchdog.service 2>&1 || true
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n 'pgrep -af "[s]onar|[b]in/spark|[s]cripts/lab.py|[h]old.py|[t]oken_determinism_text" || echo "$(hostname) no probe process"' </dev/null; done
df -h ~ | tail -1
EOF
```

1017 的 `.packed`（每节点两个，root 属主；四个节点并行算哈希前缀，每节点读 52 GB，约 1 到 3 分钟）：

**Engram 哈希块**：照窗口 2 的 1.3 哈希块，正文只差一处：那行的 `sudo -n sh -c` 这里是不带 sudo 的 `sh -c`（文件是 root
属主但全局可读，窗口 2 的 4.1 list 模式不带 sudo 也读到了大小与哈希；本次授权的 8 次 sudo 里没有哈希这 4 次）。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/1-precheck-engram.txt
d=$HOME/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  (ssh -n $n "sh -c 'cd $d && ls -l --time-style=+%FT%TZ *.packed; sha256sum *.packed' | sed 's/^/$n: /'" </dev/null > ~/rt1215/engram-before.$n.txt 2>&1) &
done
wait
cat ~/rt1215/engram-before.spark-eb1a.txt ~/rt1215/engram-before.spark-a89f.txt ~/rt1215/engram-before.spark-2fe7.txt ~/rt1215/engram-before.spark-141e.txt
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 不存在，或由协调员确认沿用（见 2.2）。存在且 holder 不是你、协调员也没说沿用：停下问协调员 |
| `~/spark-request.json` | 不存在 |
| 四节点 HEAD（完整 40 位） | `3b6d4727775487669019d6c3d74c008cd61b75c0`，`dirty=0` |
| 四节点容器 | `docker ps` 各一行：`spark-ds41f spark-ds41f:1201` |
| 镜像 tag 与 ID | `spark-ds41f:1201`，`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`；`running true` |
| 容器的 profile 标签 | `config/cluster.json` |
| 绑定 | 只有 `/home/colin/nvmodels:/hub:ro` 和 `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` |
| 命令行里的模型路径 | `/hub/DeepSeek-V4.1-Flash-1017`（只有这一行） |
| 1214 权重 | 四节点都 `1214 weights present` |
| `/health`、`/v1/models` | `200`、`200`；`root` 是 `/hub/DeepSeek-V4.1-Flash-1017` |
| 在途 | `vllm:num_requests_running` 与 `waiting` 都是 `0`（或 `0.0`）。不为 0：不停产，见 2.3 |
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过（12-15 两个窗口都是 `inactive`） |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`；`hold.py` 只允许是从前窗口留下的那一个 |
| Engram 目录 | 存在；每节点恰好两个文件 `engram-layer1-tp4-rank<R>.packed`、`engram-layer14-tp4-rank<R>.packed`，R 是该节点的 rank（头 0、a89f 1、2fe7 2、141e 3），各约 26 GB；把 `ls -l` 的大小和 `sha256sum` 的前 16 位抄进汇报 |

把每节点两个文件的 sha256 前 16 位抄进汇报，并与窗口 2 恢复 1017 时的删前记录并列（eb1a `9871f52eddddfa79` /
`38dfc5689687aa5b`，a89f `11ec63f66587742a` / `e02502c87044568c`，2fe7 `b2ca69ca23d169cd` / `ad1158b5fcb0a13f`，141e
`ffcd97a354a9c6bb` / `d7dbfa427bcc7446`，窗口 1 的两次记录；逐个对应哪个文件见本机 `/Users/colin/rt1215/1-precheck-engram.txt`）。
相同说明 1017 重打包逐字节可复现；不同只记录（窗口 2 的 `~/rt1215w2/head/engram-before.*.txt` 是它自己那次的记录）。两种都不是即停条件。

任何一项不符：停下问协调员，不即兴处理。

### 1.4 本机：取 release 提交、打 bundle（停产之前做）

第 3 步要送到头节点的 bundle 在这里做好。放在停产之前：取分支要连 github.com，连不上时窗口不开，生产不动。
整段放在一个函数里：检查不过时它打印原因并返回，不关掉你的 shell（`T0`、`H_DROP` 后面还要用）。

本机，在任意含 `fork` 远端的检出里（当前目录就是它）：

```sh
S=experiments/2026-12-15-ds1214-qualification/scripts
pack_window_commit() {
  git fetch fork +aotsukiqx/ds1214-release-1214:refs/ds1214-release/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/ds1214-release/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/ds1214-release/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor b0bb73b21119ebb6b238ba7aa4b964c24150ba03 refs/ds1214-release/head || { git update-ref -d refs/ds1214-release/head; echo "the relay tip does not descend from site/on-main b0bb73b211"; return 1; }
  git merge-base --is-ancestor 3b6d4727775487669019d6c3d74c008cd61b75c0 refs/ds1214-release/head || { git update-ref -d refs/ds1214-release/head; echo "the relay tip does not descend from 3b6d47277"; return 1; }
  echo "commits over 3b6d47277: $(git rev-list --count 3b6d4727775487669019d6c3d74c008cd61b75c0..refs/ds1214-release/head)"
  git bundle create /tmp/ds1214.bundle 3b6d4727775487669019d6c3d74c008cd61b75c0..refs/ds1214-release/head || { git update-ref -d refs/ds1214-release/head; return 1; }
  git update-ref -d refs/ds1214-release/head
  bundle_head=$(git bundle list-heads /tmp/ds1214.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_DROP=$(git show "$WINDOW_SHA:$S/drop-engram-packed.py" | shasum -a 256 | cut -c1-64)
  H_ARM=$(git show "$WINDOW_SHA:experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json" | shasum -a 256 | cut -c1-64)
  case "$H_DROP $H_ARM" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_DROP" = 46cb482a0897d8c46b02d95134aaccc640efd96302351cdbcd74f6d52738b7e6 ] || { echo "drop-engram-packed.py at WINDOW_SHA is not the script that ran in the two windows (sha256 $H_DROP)"; return 1; }
  [ "$H_ARM" = 38874f9c930c69439b4fb2fb709856fe3d8a5922fb82232a922246d271971ca6 ] || { echo "tp4-switched-1214.json at WINDOW_SHA is not the arm the windows qualified (sha256 $H_ARM)"; return 1; }
  echo "bundle_head=$bundle_head commits_over_3b6d47277=$(git rev-list --count 3b6d4727775487669019d6c3d74c008cd61b75c0..$WINDOW_SHA) H_DROP=$H_DROP H_ARM=$H_ARM" | tee ~/rt1215sw/1-relay-local.txt
}
pack_window_commit
```

函数照窗口 2 的 1.4，只改这些：分支名（`aotsukiqx/ds1214-release-1214`）与本地 ref 名（`refs/ds1214-release/head`）；祖先检查换成
两条（`b0bb73b211`，`site/on-main` 的 tip；`3b6d47277`，节点所在的生产提交），都只保留 `3b6d47277` 那条的 bundle 基点；
两个哈希各与一个字面量核对（删除脚本 `46cb482a…`，与两个窗口跑过的那一份相同；臂 `tp4-switched-1214.json`
`38874f9c…`，与 `e6e05d786d19` 和 `a495e833a200` 上的相同），没有 `restore.sh` 与 dev 臂的哈希（本窗口不用它们）；回执少了
`H_RESTORE=`、`H_DEV=` 与两个 `commits_over_`。空输入 sha256 的守卫行照旧。

期望：`commits over 3b6d47277` 大于等于 1（只记录）；回执一行里 `bundle_head=` 等于 `WINDOW_SHA`。
取不到文件时哈希会是空输入的 sha256，函数会停下。`git fetch` 失败可以隔几秒再试，最多 3 次，都算在第 1 步的超时线之内。
检查不过（函数打印原因、返回 1）：预检不过，不开窗。生产此时还在跑，什么都不要动，问协调员。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

（照窗口 2 的 2.1，正文相同，只改 tee 路径。）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1215sw/2-watchdog.txt
```

### 2.2 写 hold 与心跳

**执行前由协调员确认 hold 在。** 把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个
（沿用的分支照窗口 2 的 2.2，已验）。

（2.2 的块照窗口 2 的 2.2，正文逐字节相同，只改 tee 路径。hold 文本里仍写着 `window-brief.md`、item 100 与「the holder
restores production before closing」，那是照抄：hold 文件只有 `holder` 字段被机器读，心跳脚本按它判断，所以改写后的 `holder`
仍以 `大都督` 开头。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/2-hold.txt
set -e
mkdir -p ~/rt1215
if pgrep -af "[h]old.py"; then
  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"
  python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
if not hold.get("holder", "").startswith("大都督"):
    raise SystemExit("existing hold is not the coordinator's: leaving it unchanged")
hold["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker <你的 dispatch id>"
hold["rule"] = "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the 1214-weights qualification on the 1201 image (item 100); the holder restores production before closing."
hold["note"] = "experiments/2026-12-15-ds1214-qualification/suites-window-brief.md; owner kept the window open"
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
  "rule": "Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the 1214-weights qualification on the 1201 image (item 100); the holder restores production before closing.",
  "production_config": "config/cluster.json",
  "note": "experiments/2026-12-15-ds1214-qualification/window-brief.md; owner opened the window"
}
JSON
cat > ~/rt1215/hold.py <<'PY'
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
: > ~/rt1215/hb.log
nohup python3 ~/rt1215/hold.py >> ~/rt1215/hb.log 2>&1 </dev/null &
sleep 2
pgrep -af "[h]old.py"
cat ~/spark-hold.json
EOF
```

### 2.3 在途门，然后停产

在途门每 10 秒读一次 `/metrics`：`running` 与 `waiting` 两行都在且之和为 0 才继续；读不到指标、或缺任何一行，都按
`unknown` 处理，最多等 2 分钟（12 次），仍不是 0 就以非零退出，**不停产**，立即回报。只有排空到 0 才执行 `cluster stop`。

生产在预检之后、这一步之前已经停了（容器的 `State.Running` 不是 `true`）：不跑在途门（没有东西可排空），也不跑
`cluster stop`，打印 `production already stopped before 2.3`，用 `task-update` 报告，继续第 3 步。`cluster stop` 本身可重入：
容器不在时它对每个节点打印 `is already absent` 并返回 0。

（2.3 的块照窗口 2 的 2.3，正文逐字节相同，只改 tee 路径。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/2-stop.txt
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

期望：`poll 1: in_flight=0`，`stop rc=0`；`cluster stop` 的第一行是
`live: running: 4 nodes, TP4, context 716,800, KV … image spark-ds41f:1201, started from config/cluster.json`；四节点
`containers=0 apps=0`。在途门以非零退出（`in_flight` 不是 0，或是 `unknown`）：**不停产**，用 `escalation` 问大都督；
等待的时间不计入下面各步的超时线。

## 3. 中继 release 提交到四个节点（T+5 到 T+6，预计 1 分钟）

四个节点都要检出 `WINDOW_SHA`：新的 `config/cluster.json`、release 文件和删除脚本都在它里面。走 git bundle，不走
`git pull`、不走 `cluster sync`。bundle 已在 1.4 节做好（`/tmp/ds1214.bundle`），这一节本机只做一件事：把它送给头节点。
本机只有一条对外命令，就是 3.1 里那条 `scp`。

### 3.1 本机到头节点（本机唯一一条对外命令）

（照窗口 2 的 3.1，整块逐字节相同。）

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/ds1214.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/ds1214.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/ds1214.bundle sparkeb1a:/tmp/ds1214.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出、删除脚本拷到检出之外（回滚时检出已经退回，检出里的副本就没了）

（照窗口 2 的 3.2，正文只改三处：本地 ref 与节点分支名 `ds1214-window` → `ds1214-release`；`cp` 那行不再拷 `restore.sh`
（本分支没有它，回滚是第 6 节的显式命令）；最后一行的回执去掉 `restore <H_RESTORE>`。）

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_DROP=$H_DROP bash -s" <<'EOF' | tee ~/rt1215sw/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/ds1214.bundle $n:/tmp/ds1214.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/ds1214.bundle >/dev/null; git fetch -q /tmp/ds1214.bundle '+refs/ds1214-release/head:refs/heads/site/ds1214-release'; git checkout -q --detach $WINDOW_SHA; mkdir -p ~/rt1215; cp experiments/2026-12-15-ds1214-qualification/scripts/drop-engram-packed.py ~/rt1215/; cd ~/rt1215; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l) drop \$(sha256sum drop-engram-packed.py | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 drop <H_DROP>`，四行相同。对不上：停，问协调员
（生产已停，hold 保持；除非协调员让你回滚，不要自己动）。

## 4. 1214：删 Engram、启动、核对（T+6 到 T+12，预计 6 分钟）

### 4.1 删 1017 的 Engram（T+6 到 T+9，预计 3 分钟；sudo 4 次）

引擎已停（2.3 之后四节点 `containers=0`）。每个节点删它自己的两个文件：脚本先证明引擎已停，再打印每个文件的大小和
sha256 前 16 位，然后删，最后确认目录里没有 `.packed`。四节点并行，每节点读 52 GB。list 模式、rc 门、哈希门的说明照
窗口 2 的 4.1。

（4.1 的块照窗口 2 的 4.1，正文逐字节相同，只改 tee 路径。`sudo -n python3 ~/rt1215/drop-engram-packed.py --apply` 在
四节点循环里各一次，是本次授权的第 1 到第 4 次 sudo；list 模式那行不带 sudo、不带 `--apply`。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/4-drop-1017.txt
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  (ssh -n $n 'python3 ~/rt1215/drop-engram-packed.py --home /home/colin' </dev/null > ~/rt1215/list-1017.$n.txt 2>&1; echo "rc=$?" >> ~/rt1215/list-1017.$n.txt) &
done
wait
cat ~/rt1215/list-1017.spark-eb1a.txt ~/rt1215/list-1017.spark-a89f.txt ~/rt1215/list-1017.spark-2fe7.txt ~/rt1215/list-1017.spark-141e.txt
ZERO=$(cat ~/rt1215/list-1017.spark-eb1a.txt ~/rt1215/list-1017.spark-a89f.txt ~/rt1215/list-1017.spark-2fe7.txt ~/rt1215/list-1017.spark-141e.txt 2>/dev/null | grep -c '^rc=0$')
[ "$ZERO" = 4 ] || { echo "ABORT: list mode: nodes that ended with rc=0: ${ZERO} of 4"; exit 3; }
hash_gate() { A=$(grep -oE '[0-9a-f]{64}' "$1" | cut -c1-16 | sort); B=$(grep -oE 'sha256=[0-9a-f]{16}' "$2" | cut -d= -f2 | sort)
  NA=$(printf '%s\n' "$A" | grep -c .); C=$(grep -c '^drop-engram-packed: packed engram-' "$2"); K=$(grep -c '^drop-engram-packed: candidates=2 ' "$2")
  [ "$NA" = 2 ] && [ "$C" = 2 ] && [ "$K" = 1 ] && [ "$(printf '%s\n' "$A")" = "$(printf '%s\n' "$B")" ]; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  hash_gate ~/rt1215/engram-before.$n.txt ~/rt1215/list-1017.$n.txt || { echo "ABORT: list mode: $n packed files differ from engram-before"; exit 3; }
done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  (ssh -n $n 'sudo -n python3 ~/rt1215/drop-engram-packed.py --apply' </dev/null > ~/rt1215/drop-1017.$n.txt 2>&1; echo "rc=$?" >> ~/rt1215/drop-1017.$n.txt) &
done
wait
cat ~/rt1215/drop-1017.spark-eb1a.txt ~/rt1215/drop-1017.spark-a89f.txt ~/rt1215/drop-1017.spark-2fe7.txt ~/rt1215/drop-1017.spark-141e.txt
ZERO=$(cat ~/rt1215/drop-1017.spark-eb1a.txt ~/rt1215/drop-1017.spark-a89f.txt ~/rt1215/drop-1017.spark-2fe7.txt ~/rt1215/drop-1017.spark-141e.txt 2>/dev/null | grep -c '^rc=0$')
[ "$ZERO" = 4 ] || { echo "ABORT: nodes whose removal ended with rc=0: ${ZERO} of 4"; exit 3; }
echo "drop-1017 ok"
EOF
```

期望：每节点 list 回执两行 `packed`、一行 `candidates=2`，两个 16 位哈希的排序表等于该节点删前记录（`engram-before`）的；不等就
打印 `ABORT: list mode: <节点> packed files differ from engram-before`，退出 3，不进 `--apply`。`--apply` 之后每个节点 `mode=apply`、
`spark-ds41f container: present and stopped`、两行 `packed engram-layer… bytes=… sha256=…`（哈希前缀与 1.3 记的一致）、两行
`removed`、`directory holds no *.packed file`、`rc=0`；最后 `drop-1017 ok`。任何节点非 0：停，走第 6 节（回滚时再删一次，
1017 自己重打包）。

### 4.2 从 config/cluster.json 启动 1214 与三样核对（T+9 到 T+12，预计 3 分钟）

`--replace` 对已停的旧容器是 stop、改名为备份、用本 profile 渲染的命令新建；成功后删备份，所以每个节点只剩一个本次新建的
`spark-ds41f`。与窗口 2 的 4.2 只差三处：启动那行是 `config/cluster.json --shape tp4-switched-eb1a`，不带
`--unqualified-shape`（这个形状现在有资格：`benchmark_reference` 指向 1214 的套件记录）；没有 `ARM=` 行；头节点回执文件名是
`boot-switch-engram.txt`。**启动那行后面必须跟着一行 `plan:    4 nodes, TP4, context 716,800, KV 10.5 GiB, image spark-ds41f:1201`**
（`--shape` 的依据；没有它、或写着 1,048,576 / 16.5 GiB，就是解析到了别的形状：停，走第 6 节）。1017 的 `.packed` 在 4.1
删了，所以这次一定重打，期望仍是 `reused_false=8 written_positive=8 reused_true=0`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/4-boot-1214.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a cluster start --replace --apply </dev/null; echo "switch start rc=$?"
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort | uniq -c; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1215/boot-switch-engram.txt
echo "reused_false=$(grep -c 'reused=False' ~/rt1215/boot-switch-engram.txt) written_positive=$(grep 'reused=False' ~/rt1215/boot-switch-engram.txt | grep -vc 'written_bytes=0 ') reused_true=$(grep -c 'reused=True' ~/rt1215/boot-switch-engram.txt)"
printf 'pack_s: '; grep -o 'pack_s=[0-9.]*' ~/rt1215/boot-switch-engram.txt | tr '\n' ' '; echo
EOF
```

期望（三样核对；**任何一样看不到就停，走第 6 节**）：
1. `switch start rc=0`；四节点 `created` 的时间晚于片段开头的 `date -u`（是本次新建的容器），`running true`，
   `image spark-ds41f:1201`，`profile` 是 `config/cluster.json`。
2. 四节点的命令行里只有一行：`1 /hub/DeepSeek-V4.1-Flash-1214`。
3. `reused_false=8 written_positive=8 reused_true=0`；`pack_s:` 后面 8 个数。

把这行和 8 个 `pack_s` 抄进汇报，用 `task-update` 报告：**这是这个窗口的第一件事实**（Engram 是重新打包的，以及每层
用了多少秒）。

### 4.3 启动门（新写；把 4.2 的三样核对里的两样写成退出码）

数 4.2 留在头节点的 `boot-switch-engram.txt`，并逐节点读命令行。两样都对才往下走；任何一样不对：退出 3 或 4，停，走第 6 节。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/4-boot-gate.txt
F=~/rt1215/boot-switch-engram.txt
RF=$(grep -c 'reused=False' $F); WP=$(grep 'reused=False' $F | grep -vc 'written_bytes=0 '); RT=$(grep -c 'reused=True' $F)
CM=$(for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do ssh -n $n "docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u" </dev/null; done | sort | uniq -c | awk '{print $1, $2}' | tr '\n' ';')
echo "reused_false=$RF written_positive=$WP reused_true=$RT cmd=$CM"
[ "$RF" = 8 ] && [ "$WP" = 8 ] && [ "$RT" = 0 ] || { echo "ABORT: Engram not repacked on every rank: reused_false=$RF written_positive=$WP reused_true=$RT (8/8/0 expected)"; exit 3; }
[ "$CM" = "4 /hub/DeepSeek-V4.1-Flash-1214;" ] || { echo "ABORT: command lines name $CM (4 nodes on /hub/DeepSeek-V4.1-Flash-1214 expected)"; exit 4; }
echo "boot gate ok"
EOF
```

期望：`reused_false=8 written_positive=8 reused_true=0 cmd=4 /hub/DeepSeek-V4.1-Flash-1214;`，然后 `boot gate ok`。

## 5. 核对（T+12 到 T+14，预计 2 分钟；新写）

五项，前两项在 4.2/4.3 已经看过，这里再由脚本数一遍；任何一项 FAIL：停，走第 6 节。

### 5.1 渲染逐词相同（核对项 4）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/5-render.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a render spark-eb1a </dev/null > ~/rt1215/render-config.txt; echo "render config rc=$?"
./bin/spark --cluster-config experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json render spark-eb1a </dev/null > ~/rt1215/render-arm.txt; echo "render arm rc=$?"
if cmp -s ~/rt1215/render-config.txt ~/rt1215/render-arm.txt; then echo "PASS render: config/cluster.json --shape tp4-switched-eb1a equals tp4-switched-1214.json byte for byte ($(wc -c < ~/rt1215/render-config.txt | tr -d ' ') bytes)"; else echo "FAIL render: the two renders differ"; diff ~/rt1215/render-config.txt ~/rt1215/render-arm.txt; exit 3; fi
grep -c '/hub/DeepSeek-V4.1-Flash-1214' ~/rt1215/render-config.txt | sed 's/^/render names 1214 (1 expected): /'
EOF
```

期望：两个 rc 都是 0，一行 `PASS render: … byte for byte`，`render names 1214 (1 expected): 1`。

### 5.2 API、四节点、doctor（核对项 1、2、3、5）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/5-verify.txt
cd ~/nvmodels/spark-ds41f
URL=http://localhost:8000
PROBLEMS=0
need() { if [ "$2" = "$3" ]; then echo "PASS $1 = $2"; else echo "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi; }
date -u +%FT%TZ
need "switch start rc (4.2)" "$(grep -o 'switch start rc=[0-9]*' ~/rt1215sw-local-placeholder 2>/dev/null)" "switch start rc=0"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "echo \"\$(hostname) sha=\$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d ' ') cmd1214=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o 'DeepSeek-V4.1-Flash-1214' | wc -l | tr -d ' ') cmd1017=\$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o 'DeepSeek-V4.1-Flash-1017' | wc -l | tr -d ' ') dev=\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=') running=\$(docker inspect spark-ds41f --format '{{.State.Running}}') image=\$(docker inspect spark-ds41f --format '{{.Config.Image}}') id=\$(docker inspect spark-ds41f --format '{{.Image}}') profile=\$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') binds=\$(docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{.}} {{end}}' | tr -s ' ' | sed 's/^ //; s/ $//')\"" </dev/null
done > ~/rt1215/verify-nodes.txt
cat ~/rt1215/verify-nodes.txt
while read -r line; do
  n=$(printf '%s\n' "$line" | tr ' ' '\n' | sed -n 's/^\(spark-[0-9a-z]*\):sha=//p' | head -1)
  f() { printf '%s\n' "$line" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
  need "$n HEAD" "$(f sha)" "$WINDOW_SHA_LOCAL"
  need "$n dirty" "$(f dirty)" 0
  need "$n running" "$(f running)" true
  need "$n image tag" "$(f image)" spark-ds41f:1201
  need "$n image id" "$(f id)" sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f
  need "$n profile" "$(f profile)" config/cluster.json
  need "$n command names 1214" "$(f cmd1214)" 1
  need "$n command names 1017" "$(f cmd1017)" 0
  need "$n dev mode lines" "$(f dev)" 0
  need "$n binds" "$(f binds)" "/home/colin/nvmodels:/hub:ro /home/colin/nvmodels/spark-ds41f/cache:/cache:rw"
done < ~/rt1215/verify-nodes.txt
F=~/rt1215/boot-switch-engram.txt
need "reused=False lines" "$(grep -c 'reused=False' $F)" 8
need "reused=False with written_bytes>0" "$(grep 'reused=False' $F | grep -vc 'written_bytes=0 ')" 8
need "reused=True lines" "$(grep -c 'reused=True' $F)" 0
need "health" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 $URL/health </dev/null)" 200
need "models" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 $URL/v1/models </dev/null)" 200
need "models root" "$(curl -s --max-time 10 $URL/v1/models </dev/null | grep -o '\"root\":\"[^\"]*\"' | head -1)" '"root":"/hub/DeepSeek-V4.1-Flash-1214"'
need "promoted_baseline" "$(grep -o '"promoted_baseline": "[^"]*"' config/cluster.json)" '"promoted_baseline": "2026-12-15-spark-ds41f-1214"'
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; need "doctor --live rc" "$?" 0
date -u +%FT%TZ
echo "problems=$PROBLEMS"
[ "$PROBLEMS" = 0 ] || exit 6
echo "verify ok"
EOF
```

`WINDOW_SHA_LOCAL`：把 5.2 里那一处换成 `WINDOW_SHA` 的字面值再发（头节点的 shell 里没有本机变量；整段用
`ssh sparkeb1a "WINDOW_SHA_LOCAL=$WINDOW_SHA bash -s" <<'EOF'` 送也行）。期望：每行 `PASS`，`problems=0`，`verify ok`，
`doctor --live` 打印 `configuration OK; live cluster matches with 6 warnings`（那 6 条是本站的固定建议，两个窗口的
`doctor --live` 都是这样）并 `doctor --live rc = 0`。任何 `FAIL` 行或退出 6：把 FAIL 行原样抄下，走第 6 节。

### 5.3 协调员自己核对的那五条（每条一行回执，照抄原始输出）

| 条 | 回执（照抄哪一行） |
| --- | --- |
| 四节点 HEAD 是 release 提交且 `dirty=0` | 5.2 的四行 `PASS <节点> HEAD = <WINDOW_SHA>` 与四行 `PASS <节点> dirty = 0`（原始行在头节点 `~/rt1215/verify-nodes.txt`，本机 `head/verify-nodes.txt`） |
| 容器是 `spark-ds41f:1201`、从 `config/cluster.json` 启动 | 4.2 里四节点的 `created … running true image spark-ds41f:1201 profile config/cluster.json`，与 5.2 的 `PASS <节点> image tag = spark-ds41f:1201`、`PASS <节点> profile = config/cluster.json` |
| `/health` 与 `/v1/models` 200，服务的模型是 1214 | 5.2 的 `PASS health = 200`、`PASS models = 200`、`PASS models root = "root":"/hub/DeepSeek-V4.1-Flash-1214"` |
| 这个容器启动时 Engram `reused=False` 正好 8 行、写入量全非零、`reused=True` 0 行 | 4.2 的 `reused_false=8 written_positive=8 reused_true=0` 与 4.3 的同一行加 `boot gate ok` |
| `promoted_baseline` 是新名字 | 5.2 的 `PASS promoted_baseline = "promoted_baseline": "2026-12-15-spark-ds41f-1214"` |

## 6. 回滚（独立一段，命令完整；只在核对失败或协调员裁定时执行；sudo 4 次）

回到 1017：停 1214 → 删 1214 的 `.packed`（每节点一次 `sudo -n python3 ~/rt1215/drop-engram-packed.py --apply`，是本次授权的
第 5 到第 8 次 sudo）→ 四节点退回 `3b6d47277`（那里的 `config/cluster.json` 是 1201 的）→ 从它启动 → 核对。退出码：3 停不下来
（什么都不做， escalation）；4 1214 的 `.packed` 删不掉（1017 不启动）；5 启动失败；6 生产已起但核对有 FAIL；7 Engram 被复用。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/6-rollback.txt
cd ~/nvmodels/spark-ds41f
date -u +%FT%TZ
./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a cluster stop --apply --parallel </dev/null; echo "rollback stop rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) containers=$(docker ps -q | wc -l) apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | wc -l)"' </dev/null
done | tee ~/rt1215/rollback-stopped.txt
[ "$(grep -c 'containers=0 apps=0' ~/rt1215/rollback-stopped.txt)" = 4 ] || { echo "ABORT: a node still runs a container; 1214 files are not removed"; exit 3; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  (ssh -n $n 'sudo -n python3 ~/rt1215/drop-engram-packed.py --apply' </dev/null > ~/rt1215/drop-1214.$n.txt 2>&1; echo "rc=$?" >> ~/rt1215/drop-1214.$n.txt) &
done
wait
cat ~/rt1215/drop-1214.spark-eb1a.txt ~/rt1215/drop-1214.spark-a89f.txt ~/rt1215/drop-1214.spark-2fe7.txt ~/rt1215/drop-1214.spark-141e.txt
ZERO=$(cat ~/rt1215/drop-1214.spark-eb1a.txt ~/rt1215/drop-1214.spark-a89f.txt ~/rt1215/drop-1214.spark-2fe7.txt ~/rt1215/drop-1214.spark-141e.txt 2>/dev/null | grep -c '^rc=0$')
[ "$ZERO" = 4 ] || { echo "ABORT: nodes whose removal of 1214's files ended with rc=0: ${ZERO} of 4; 1017 is not started over files it may reuse"; exit 4; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach 3b6d4727775487669019d6c3d74c008cd61b75c0; git -C ~/nvmodels/spark-ds41f branch -D site/ds1214-release >/dev/null 2>&1; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l | tr -d ' ')\"" </dev/null
done | tee ~/rt1215/rollback-checkouts.txt
[ "$(grep -c ' 3b6d4727775487669019d6c3d74c008cd61b75c0 dirty=0$' ~/rt1215/rollback-checkouts.txt)" = 4 ] || { echo "ABORT: a node is not back at 3b6d47277 clean; nothing started"; exit 5; }
./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a cluster start --apply --replace </dev/null; echo "rollback start rc=$?"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1215/boot-rollback-engram.txt
echo "reused_false=$(grep -c 'reused=False' ~/rt1215/boot-rollback-engram.txt) written_positive=$(grep 'reused=False' ~/rt1215/boot-rollback-engram.txt | grep -vc 'written_bytes=0 ') reused_true=$(grep -c 'reused=True' ~/rt1215/boot-rollback-engram.txt)"
echo "models root $(curl -s --max-time 10 localhost:8000/v1/models </dev/null | grep -o '"root":"[^"]*"' | head -1)"
./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; echo "doctor rc=$?"
date -u +%FT%TZ
EOF
```

期望：`rollback stop rc=0`，四节点 `containers=0 apps=0`；每节点 `mode=apply`、两行 `removed`、`directory holds no *.packed file`、
`rc=0`；四行 `3b6d4727775487669019d6c3d74c008cd61b75c0 dirty=0`；`rollback start rc=0`；
`reused_false=8 written_positive=8 reused_true=0`；`models root "root":"/hub/DeepSeek-V4.1-Flash-1017"`；`doctor rc=0`。
`rollback start rc` 不是 0：立即退到 1129 线（四节点 `git -C ~/nvmodels/spark-ds41f checkout -q --detach dcebc4d5bcc8004636b488cc7339afe180eaf484`，
镜像 `spark-ds41f:1129`，四节点都在；先删 `.packed`，同上四行 `sudo`——这 4 次不在授权里，要先问），汇报里写明回滚已做、原因和证据。

## 7. 收尾（T+14 到 T+16，预计 2 分钟）

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：`ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. **hold 不撤**：它表示「生产在线但处于维护状态，勿发流量」。改写它的 `rule` 与 `note`（1214 在服、深度测评进行中、等业主明早验收后再开流量），保留 `holder` 与 `since`，心跳继续跑，留给测评窗口用；不新建第二个心跳。写法与 2.2 沿用分支同一种（json 读写）：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215sw/7-hold.txt
python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["rule"] = "Maintenance: production serves the 1214 weights from config/cluster.json but takes no traffic until the owner's acceptance; no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder."
hold["note"] = "experiments/2026-12-15-ds1214-qualification/switch-brief.md; 1214 verified at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + "; deep evaluation in progress; traffic stays off until the owner's morning acceptance; the evaluation window follows"
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
pgrep -af "[h]old.py"
EOF
```

3. 取回证据（本机到头节点只读取；失败只记录，不是即停条件）：

```sh
mkdir -p ~/rt1215sw/head
scp -r -q sparkeb1a:rt1215/render-config.txt sparkeb1a:rt1215/render-arm.txt sparkeb1a:rt1215/boot-switch-engram.txt sparkeb1a:rt1215/verify-nodes.txt 'sparkeb1a:rt1215/engram-before.*.txt' 'sparkeb1a:rt1215/drop-1017.*.txt' 'sparkeb1a:rt1215/list-1017.*.txt' ~/rt1215sw/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls -la ~/rt1215sw/head
```

没全拷到：抄那一行，回报里写明缺了什么，不重试超过一次，不往下追。

4. **hold 留到窗口结束之后，不撤**：收尾之后 `~/spark-hold.json` 与 `hold.py` 都在，心跳继续；只有业主明早验收后由协调员指示撤除。

## 8. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败）可以重跑同一步一次；连续两次失败即停。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续。
- 1.3 的哈希块不带 sudo（见 1.3 的说明）；其余派工没列到的 sudo 一律降级为不带 sudo 并报告。
- 不允许：改镜像、补丁、仓库文件；`--change-shape`；`cluster sync`；rsync 脏工作树；对生产容器发任何请求（核对之后也不发）；
  未确认删 hold；给启动加 `--unqualified-shape` 或别的参数；重跑失败的启动超过一次。

## 9. sudo 事实表（按行号；只列命令，不列提到 sudo 的行）

授权 8 次：正常路径 4.1 的 4 次 + 回滚第 6 节的 4 次。下表由 `grep -n 'sudo'` 逐行看是不是命令得出（生成任务书后由脚本填）。

`grep -n 'sudo'` 在本任务书正文里（本节之前与本节说明里，不含下面的表格）命中 1 行；逐行看，**只有 2 行是命令**，其余 15 行是说明。两行命令各在四节点循环里，每节点一次，
共 8 次，与授权的 8 次一一对应。

| 行号 | 那一行 | 是不是命令 | 次数 | 授权 |
| --- | --- | --- | --- | --- |
| 34 | 派工前提里「删 `.packed` 的 sudo 共 8 次已授权」 | 说明 | — | — |
| 76 | 硬规则「sudo 只用第 9 节事实表列出的 8 次」 | 说明 | — | — |
| 135 | 「预检块里没有 sudo」 | 说明 | — | — |
| 158 | 哈希块的说明（那行不带 sudo） | 说明 | — | — |
| 159 | 哈希块的说明（授权里没有哈希这 4 次） | 说明 | — | — |
| 395 | 4.1 的标题「sudo 4 次」 | 说明 | — | — |
| 401 | 4.1 的说明 | 说明 | — | — |
| 402 | 4.1 的说明 | 说明 | — | — |
| 421 | `(ssh -n $n 'sudo -n python3 ~/rt1215/drop-engram-packed.py --apply' </dev/null > ~/rt1215/drop-1017.$n.txt 2>&1; echo "rc=$?" >> ~/rt1215/drop-1017.$n.txt) &`（4.1 的 `--apply` 循环） | **命令** | 4（eb1a、141e、a89f、2fe7 各一次） | 第 1 到 4 次（删 1017 的） |
| 565 | 第 6 节的标题「sudo 4 次」 | 说明 | — | — |
| 567 | 第 6 节的说明 | 说明 | — | — |
| 568 | 第 6 节的说明 | 说明 | — | — |
| 581 | 同一行的命令（第 6 节回滚的 `--apply` 循环，输出写 `drop-1214.$n.txt`） | **命令** | 4 | 第 5 到 8 次（删 1214 的，回滚路径） |
| 606 | 退到 1129 线的那 4 次不在授权里，要先问 | 说明 | — | 未授权 |
| 644 | 预先授权的偏离 | 说明 | — | — |
| 648 | 本节的标题 | 说明 | — | — |
| 650 | 本节的说明 | 说明 | — | — |
| 682 | 时间表里「带 sudo」是对窗口 2 的描述 | 说明 | — | — |

不在表里的任何 sudo（包括 1.3 哈希块与 1129 线的删除）：一律降级为不带 sudo 并报告。

## 10. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（含归档、52 GB × 4 的哈希、取分支与打 bundle） | T+0 到 T+4 | 4 min | 8 min | 窗口 2 实测：归档 11:08:47Z，哈希块到 11:10:07Z，约 1.5 分钟（带 sudo）；加取分支 |
| 2 hold 与停产 | T+4 到 T+5 | 1 min | 3 min | 窗口 2 实测：hold 3 秒（11:11:17Z 到 11:11:20Z），停产约 10 秒 |
| 3 中继四节点 | T+5 到 T+6 | 1 min | 3 min | 窗口 2 实测：重跑的 3.2 在 11:15:06Z 开始，4.1 在 11:15:09Z 开始 |
| 4.1 删 1017 的 Engram | T+6 到 T+9 | 3 min | 5 min | 窗口 2 实测：list 模式与 `--apply` 各读 52 GB × 4，约 3 分钟（11:15:09Z 到 11:18:16Z） |
| 4.2 启动 1214 与核对 | T+9 到 T+12 | 3 min | 6 min | 窗口 2 实测：4.2 在 11:18:16Z 开始，4.3 在 11:20:41Z 开始；窗口 1 的生产形状臂 +117.6 秒含重打 |
| 4.3 启动门 | T+12 | <1 min | 1 min | 四条 ssh，秒级 |
| 5 核对 | T+12 到 T+14 | 2 min | 4 min | 窗口 2 恢复后的核对 19 秒（restore.sh 的 `verify`），加 `doctor --live` |
| 6 回滚（若需要） | — | 6 min | 15 min | 窗口 2 实测恢复 4 分 23 秒（含删 1214 的 8 个 `.packed`、重打包、核对） |
| 7 收尾 | T+14 到 T+16 | 2 min | 4 min | 刷新 hold 与取回证据约 1 分钟 |
| 硬线（默认） | T+45 | | | 派工可以用 `WINDOW_HARD_MIN` 改 |

全程预计 **16 分钟**。硬线默认 **T+45**：到线仍未到「1214 核对通过」就强制回滚。停机时长不是约束：时间表只是预计，不是停机上限，业主明早验收后才开流量。

## 11. 回执落盘与带回证据

- 本机 `~/rt1215sw/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-archive`、`1-precheck`、`1-precheck-engram`、`1-relay-local`、
  `2-watchdog`（若做了）、`2-hold`、`2-stop`、`3-relay`、`4-drop-1017`、`4-boot-1214`、`4-boot-gate`、`5-render`、`5-verify`、
  `7-hold`；回滚时加 `6-rollback`；`head/`（取回的回执）。
- 头节点 `~/rt1215/`：`prev-<时刻>/`（前两个窗口的回执，归档）、`hb.log`、`engram-before.*.txt`、`list-1017.*.txt`、
  `drop-1017.*.txt`、`boot-switch-engram.txt`、`render-config.txt`、`render-arm.txt`、`verify-nodes.txt`；回滚时加 `drop-1214.*.txt`、
  `rollback-stopped.txt`、`rollback-checkouts.txt`、`boot-rollback-engram.txt`、`failed-starts/`（若有）。
- 汇报里照抄：四节点别名核对；归档块的 `left in ~/rt1215:` 一段；预检表每项的实际值与 8 个哈希前缀；停产前后四节点
  `containers=` 与在途读数；中继的四行；4.1 每节点的两行 `packed`；4.2 的三样核对与 8 个 `pack_s`；4.3 的一行；5.1 的 `PASS` 行与
  字节数；5.2 的每行 `PASS`/`FAIL`、`problems=`、`doctor --live` 的两行；每一步的起止时间与 rc；偏离、回滚（若做了）与没做的步骤。

## 12. 之后由测评窗口接手

1214 在服、核对通过、hold 改写之后，由协调员另派的深度测评窗口接手（1214 上的 tool-eval 重复、LongBench 全量、并行工具调用专项）；本任务书不包含它。
