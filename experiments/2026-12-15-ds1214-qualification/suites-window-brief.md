# 窗口任务书：1214 权重的 single-stream 与 sampled（spark-eb1a；第二个窗口，拿到即执行）
给一次性 worker 的自足任务书，不需要此前的对话。实验目录 `experiments/2026-12-15-ds1214-qualification/`。
结构、硬规则和复用的片段照第一个窗口的 `window-brief.md`（提交 `cf8984402`；下称窗口 1）；集群侧规则见仓库
`AGENTS.md`「Shared cluster windows」。

**派工前提**（给协调员读；缺一条就不派工）：窗口 1 已验收；它留下的 `~/spark-hold.json` 已撤；窗口 1 的回执已取回，或同意由
1.3 的归档块把它们挪到头节点的 `~/rt1215/prev-<时刻>/`（挪，不删）；删 `.packed` 的 sudo（共 8 次：4.1 每节点一次，恢复脚本
每节点一次）已授权。

**跑什么**：不换镜像、不改代码。第二个窗口补窗口 1 没跑的两份套件：`single-stream` 和 `sampled`。仍然是生产镜像
`spark-ds41f:1201`、节点上的 `DeepSeek-V4.1-Flash-1214`，在 dev 臂 `experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json`
上启动和跑套件：窗口 1 的 release 套件和这里两份都在 dev 臂上测（1201 的三份记录也是），dev 臂与生产形状臂只差
`VLLM_SERVER_DEV_MODE=1` 一个变量。这两份是 1214 在本站的参考，硬线与窗口 1 的 release 套件同一个口径：低于 1201 对应参考的
10% 就停。流程比窗口 1 小：
只读预检 → hold 与停产 → 中继窗口提交 → 删 1017 的 Engram → 启动 1214（重打 Engram）→ `single-stream` → `sampled` →
恢复生产 1017（恢复脚本删 1214 的 8 个 `.packed`，1017 启动时重打）→ 收尾。不跑 `release-eb1a`（窗口 1 跑过），不跑确定性，
不跑质量，不重建 harness。生产 1017 在窗口末尾恢复。

**Engram 陷阱（整个窗口的关键）**：1017 与 1214 的 Engram 张量同形状、同字节数，本栈的读取器只看「文件存在且字节数等于
预期」（`open_disk_rows`），不看权重版本。所以每次换权重启动之前都要先删旧的 `.packed`：启动 1214 之前删 1017 的，恢复
1017 之前删 1214 的；1214 的启动要在日志里看到 `reused=False`、`written_bytes>0`。1214 自己的 `.packed` 在窗口 1 恢复时已被
恢复脚本删掉，4.1 又删 1017 的，所以这次一定重打。删除脚本 `scripts/drop-engram-packed.py` 只在引擎停着的时候删。

**节点与别名**。本机 ssh 配置里的四个 Host：`sparkeb1a`（头节点，hostname `spark-eb1a`，rank 0）、`sparka89f`
（hostname `spark-a89f`，rank 1）、`spark2fe7`（hostname `spark-2fe7`，rank 2）、`spark141e`（hostname `spark-141e`，
rank 3）。本机片段一律 `ssh sparkeb1a 'bash -s' <<'EOF'`。在头节点上执行的片段里，循环用主机名
`spark-eb1a spark-141e spark-a89f spark-2fe7`（`bin/spark` 的节点表和 12-13 的回执用的就是它们）。`spark-eb1a` 是主机名，
不是本机别名。每个节点的检出在 `~/nvmodels/spark-ds41f`，容器名 `spark-ds41f`，API 在头节点的 8000 端口。

**留痕**分两处。本机 `~/rt1215w2/`（新目录，不碰窗口 1 的 `~/rt1215/`）：每个 `ssh … | tee ~/rt1215w2/N-名字.txt` 的输出，
`tee` 在本机执行。头节点的 `~/rt1215/`：心跳脚本和日志、两份套件的输出目录、Engram 日志摘录，都在检出之外；复用的片段正文里
写死了这个目录，所以 1.3 的第一个块先把窗口 1 留在那里的东西归档。每一步记下起止时间（片段自带
`date -u`）。T+0 是你开始第 1 步的时刻；`T0` 是第 1 步记下的 epoch 秒，之后用
`echo "T+$(( ($(date +%s) - T0) / 60 ))m"` 报进度。

头节点的登录 shell 是 zsh：多行远端命令用 `ssh sparkeb1a 'bash -s' <<'EOF'`（外层 ssh 不加 `-n`，否则 heredoc 送不过去），
远端循环里的 ssh 加 `-n` 并以 `</dev/null` 结尾。`bash -s` 片段的 stdin 就是脚本本身：片段里每条 `./bin/spark …`、每条
`python3 …`、每条远端 `ssh -n` 都以 `</dev/null` 结尾，否则它或它拉起的 ssh 子进程会吃掉后面的脚本行（12-04 实测）。
`pgrep`/`pkill` 一律方括号写法（`"[s]onar|[b]in/spark"`）。

## 0. 硬规则

- 不构建镜像、不改补丁、不改生产配置（`config/cluster.json`、`releases/`、锁文件）、不向 `origin` push、不 `cluster sync`、
  不 `--change-shape`、不用 rsync 推脏工作树。
- **绝不探测 `POST /collective_rpc`**（会让 EngineCore 致命退出）；存活检查只用 `/health` 和 `/v1/models`。
- 向生产发任何请求之前先读 `~/spark-hold.json`；不是你的 hold 就停。
- 被套件自带的热保护中止**不是**即停条件，按 4.3 的说明处理。
- **即停条件**（任一条成立：跳到第 5 步恢复生产，然后汇报）：
  1. 预检任何一项与预期不符（先问协调员，不自行修复）；
  2. 启动 1214 之后三样核对（4.2）任何一样看不到：容器不是本次新建的、命令行里不是 `DeepSeek-V4.1-Flash-1214`、
     8 行 `Engram packed rows` 不全是 `reused=False` 且 `written_bytes>0`；
  3. 吞吐硬线：`single-stream` 的 c1 低于 **78.1** tok/s，或 `sampled` 的 c16 低于 **242.7**、c8 低于 **184.4**、c1 低于
     **76.0** tok/s（各比 1201 的参考 86.75、269.66、204.86、84.46 低 10%；`lines rc=1`）；其余数字只是记录；
  4. 任何一步超过第 7 节表里的超时线；
  5. 连续两次启动失败，或启动日志出现 `KernelNotPreparedError`；
  6. 硬线：T+`WINDOW_HARD_MIN`（默认 120 分钟）之前生产必须回来（回滚也算回来）。
- 配额码 1310 / 1308：立即停，不重试，报告重置时间和已经做完的步骤。

## 0.1 派工时给的值（开工前先设，写进回执）

```sh
WINDOW_SHA="${WINDOW_SHA:?协调员派工时给出的窗口提交完整 SHA（40 位）}"
WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-120}"
mkdir -p ~/rt1215w2
{ echo "WINDOW_SHA=$WINDOW_SHA"; echo "WINDOW_HARD_MIN=$WINDOW_HARD_MIN"; } | tee ~/rt1215w2/0-dispatch.txt
```

`WINDOW_SHA` 是分支 `aotsukiqx/ds1214-suites-window` 上那个提交的完整 SHA：`3b6d47277` 之上，含窗口 1 的提交 `cf8984402` 和它
之后的提交（窗口 1 的三个提交、dev 臂的提交 `7a20e793d`、这一个窗口的备件）。没有 `QUALITY_HARNESS`。`WINDOW_HARD_MIN` 是生产必须回来的硬线（分钟）。

## 1. 准备与只读预检（T+0 到 T+4，预计 4 分钟）

### 1.1 本机：开始时刻

```sh
T0=$(date +%s); echo "T0=$(date -u +%FT%TZ)" | tee ~/rt1215w2/1-start.txt
```

### 1.2 四个别名各打到哪个主机

```sh
for pair in sparkeb1a:spark-eb1a spark141e:spark-141e sparka89f:spark-a89f spark2fe7:spark-2fe7; do
  a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" 'hostname' </dev/null 2>&1)
  echo "alias $a -> hostname $got (expected $want) $([ "$got" = "$want" ] && echo OK || echo MISMATCH)"
done | tee ~/rt1215w2/1-aliases.txt
```

期望：四行都是 `OK`。任何一行 `MISMATCH` 或打不通：停，问协调员，不往下走。

### 1.3 头节点上的归档与只读预检

三个块，按顺序。**归档块（新写）**：窗口 1 留在头节点 `~/rt1215/` 的回执（`engram-before.*.txt`、`drop-1017.*.txt`、
`boot1-engram.txt`、`boot2-engram.txt`、`det-b1/`、`det-b2/`、`suites/`、`hb.log`、`failed-starts/`）会被第二个窗口的同名文件
覆盖，所以先整体挪进带时刻的子目录，什么都不删：

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/1-archive.txt
if [ -d ~/rt1215 ]; then
  P=~/rt1215/prev-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$P"
  find ~/rt1215 -mindepth 1 -maxdepth 1 ! -name hold.py ! -name drop-engram-packed.py ! -name restore.sh ! -name hb.log ! -name 'prev-*' -exec mv -t "$P" {} +
  echo "archived into $P:"; ls -1 "$P"
fi
echo "left in ~/rt1215:"; ls -1A ~/rt1215 2>/dev/null || echo "(no ~/rt1215)"
EOF
```

期望：`left in ~/rt1215:` 只列出 `hold.py`、`drop-engram-packed.py`、`restore.sh`、`prev-<时刻>` 和 `hb.log`（没有的就不列；归档块不挪
`hb.log`：在跑的 `hold.py` 的 stdout 挂在它上面）。还有别的名字：停下问协调员，不往下走。

**预检块**：抄自窗口 1 的 1.3，正文只差一行：那行只读的 `sudo -n ls -ld …/engram-264-v1` 这里不带 `sudo -n`（普通 `ls -ld`，输出
相同），预检块里没有 sudo；下面哈希块那行只读 `sudo -n` 这次业主事先授权。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/1-precheck.txt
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

**Engram 哈希块**：抄自窗口 1 的 1.3，正文逐字节相同。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/1-precheck-engram.txt
d=$HOME/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  (ssh -n $n "sudo -n sh -c 'cd $d && ls -l --time-style=+%FT%TZ *.packed; sha256sum *.packed' | sed 's/^/$n: /'" </dev/null > ~/rt1215/engram-before.$n.txt 2>&1) &
done
wait
cat ~/rt1215/engram-before.spark-eb1a.txt ~/rt1215/engram-before.spark-a89f.txt ~/rt1215/engram-before.spark-2fe7.txt ~/rt1215/engram-before.spark-141e.txt
EOF
```

逐项对期望值：

| 项 | 期望 |
| --- | --- |
| `~/spark-hold.json` | 不存在。存在且 holder 不是你：停下问协调员；若是从前窗口留下的 `production restored` hold 且 `hold.py` 还在跑，问过后改写 holder、不启第二个心跳 |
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
| `dsv41-watchdog.service` | 记下状态：`active` 则 2.1 停止；`inactive` / `not-found` 跳过（12-13 是 `inactive`） |
| 探针进程 | 没有 `sonar`、`bin/spark`、`scripts/lab.py`、`token_determinism_text`；`hold.py` 只允许是从前窗口留下的那一个 |
| Engram 目录 | 存在；每节点恰好两个文件 `engram-layer1-tp4-rank<R>.packed`、`engram-layer14-tp4-rank<R>.packed`，R 是该节点的 rank（头 0、a89f 1、2fe7 2、141e 3），各约 26 GB；把 `ls -l` 的大小和 `sha256sum` 的前 16 位抄进汇报 |


Engram 那一行多一项：把每节点两个文件的 sha256 前 16 位抄进汇报，并与窗口 1 的删前记录并列（eb1a `9871f52eddddfa79` /
`38dfc5689687aa5b`，a89f `11ec63f66587742a` / `e02502c87044568c`，2fe7 `b2ca69ca23d169cd` / `ad1158b5fcb0a13f`，141e
`ffcd97a354a9c6bb` / `d7dbfa427bcc7446`；逐个对应哪个文件见本机 `/Users/colin/rt1215/1-precheck-engram.txt`）。相同说明 1017
重打包逐字节可复现；不同只记录。两种都不是即停条件。

任何一项不符：停下问协调员，不即兴处理。

### 1.4 本机：取窗口提交、打 bundle（停产之前做）

第 3 步要送到头节点的 bundle 在这里做好。放在停产之前：取分支要连 github.com，连不上时窗口不开，生产不动。
整段放在一个函数里：检查不过时它打印原因并返回，不关掉你的 shell（`T0`、`H_DROP`、`H_RESTORE` 后面还要用）。

本机，在任意含 `fork` 远端的检出里（当前目录就是它）：

```sh
S=experiments/2026-12-15-ds1214-qualification/scripts
pack_window_commit() {
  git fetch fork +aotsukiqx/ds1214-suites-window:refs/ds1214-window/head </dev/null || { echo "fetch failed"; return 1; }
  tip=$(git rev-parse refs/ds1214-window/head)
  [ "$tip" = "$WINDOW_SHA" ] || { git update-ref -d refs/ds1214-window/head; echo "relay tip is $tip, not WINDOW_SHA"; return 1; }
  git merge-base --is-ancestor 3b6d4727775487669019d6c3d74c008cd61b75c0 refs/ds1214-window/head || { git update-ref -d refs/ds1214-window/head; echo "the relay tip does not descend from 3b6d47277"; return 1; }
  git merge-base --is-ancestor cf89844029a2e8cbc2085caa2baa821a570c5a14 refs/ds1214-window/head || { git update-ref -d refs/ds1214-window/head; echo "the relay tip does not descend from the first window's commit cf8984402"; return 1; }
  git merge-base --is-ancestor 7a20e793d2d1613d4e20e69f281430f23d18a3f8 refs/ds1214-window/head || { git update-ref -d refs/ds1214-window/head; echo "the relay tip does not descend from the dev arm commit 7a20e793d"; return 1; }
  echo "commits over 3b6d47277: $(git rev-list --count 3b6d4727775487669019d6c3d74c008cd61b75c0..refs/ds1214-window/head)"
echo "commits over cf8984402: $(git rev-list --count cf89844029a2e8cbc2085caa2baa821a570c5a14..refs/ds1214-window/head)"
echo "commits over 7a20e793d: $(git rev-list --count 7a20e793d2d1613d4e20e69f281430f23d18a3f8..refs/ds1214-window/head)"
  git bundle create /tmp/ds1214.bundle 3b6d4727775487669019d6c3d74c008cd61b75c0..refs/ds1214-window/head || { git update-ref -d refs/ds1214-window/head; return 1; }
  git update-ref -d refs/ds1214-window/head
  bundle_head=$(git bundle list-heads /tmp/ds1214.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "bundle head is $bundle_head, not WINDOW_SHA"; return 1; }
  H_DROP=$(git show "$WINDOW_SHA:$S/drop-engram-packed.py" | shasum -a 256 | cut -c1-64)
  H_RESTORE=$(git show "$WINDOW_SHA:$S/restore.sh" | shasum -a 256 | cut -c1-64)
  H_DEV=$(git show "$WINDOW_SHA:experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json" | shasum -a 256 | cut -c1-64)
  case "$H_DROP $H_RESTORE" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo "a script is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac
  [ "$H_DROP" = 46cb482a0897d8c46b02d95134aaccc640efd96302351cdbcd74f6d52738b7e6 ] || { echo "drop-engram-packed.py at WINDOW_SHA is not the script that ran in the first window (sha256 $H_DROP)"; return 1; }
  [ "$H_RESTORE" = ef3c2f63750e016642f37e8d2622cf79220e94f7c32d16b4204aba0f1c6a8726 ] || { echo "restore.sh at WINDOW_SHA is not the script that ran in the first window (sha256 $H_RESTORE)"; return 1; }
  [ "$H_DEV" = 795b1069dcbe49d47b2d9b09c9b7591ceeb02d79dcaa6c92aa657fe2c6364fa8 ] || { echo "tp4-switched-1214-dev.json at WINDOW_SHA is not the dev arm the first window ran on (sha256 $H_DEV)"; return 1; }
  echo "bundle_head=$bundle_head commits_over_3b6d47277=$(git rev-list --count 3b6d4727775487669019d6c3d74c008cd61b75c0..$WINDOW_SHA) commits_over_cf8984402=$(git rev-list --count cf89844029a2e8cbc2085caa2baa821a570c5a14..$WINDOW_SHA) commits_over_7a20e793d=$(git rev-list --count 7a20e793d2d1613d4e20e69f281430f23d18a3f8..$WINDOW_SHA) H_DROP=$H_DROP H_RESTORE=$H_RESTORE H_DEV=$H_DEV" | tee ~/rt1215w2/1-relay-local.txt
}
pack_window_commit
```

函数抄自窗口 1 的 1.4，只改这些：分支名；多两条祖先检查（`cf8984402`，窗口 1 的提交；`7a20e793d`，dev 臂的提交）；三个提交数
都只打印，不钉死；两个脚本哈希和 dev 臂文件的哈希各与一个字面量核对（取不到文件，或文件不是真节点上跑过的那一份，都返回 1）；
回执行多 `commits_over_cf8984402=`、`commits_over_7a20e793d=` 和 `H_DEV=`。空输入 sha256 的守卫行照旧。

期望：`commits over cf8984402` 和 `commits over 7a20e793d` 都大于等于 1（`commits over 3b6d47277` 只记录）；回执一行里
`bundle_head=` 等于 `WINDOW_SHA`。三个哈希取自提交本身（`git show`），不依赖工作树。
取不到文件时哈希会是空输入的 sha256，脚本那两个会停下；脚本不是窗口 1 在真节点上跑过的那一份，函数也停下（打印
`not the script that ran in the first window`）；dev 臂文件不是窗口 1 跑过的那一份，函数停下（打印 `not the dev arm`）。
`git fetch` 失败可以隔几秒再试，最多 3 次，都算在第 1 步的超时线之内。
检查不过（函数打印原因、返回 1）：预检不过，不开窗。生产此时还在跑，什么都不要动，问协调员。

## 2. hold 与停产（T+4 到 T+5，预计 1 分钟）

### 2.1 自愈（若 1.3 里是 `active`）

```sh
ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' </dev/null | tee ~/rt1215w2/2-watchdog.txt
```

### 2.2 写 hold 与心跳

把 `<你的 dispatch id>` 换成真实的 dispatch id。已有 `hold.py` 在跑就不启第二个。

（2.2 的块抄自窗口 1，只差 `if pgrep` 那个分支：上一个窗口的 `hold.py` 还在跑时，分支改写 hold 的 `holder`、`rule`、`note`，保留
`since`，不启第二个心跳；`cat > ~/spark-hold.json <<JSON` 起到块尾与窗口 1 逐字节相同。hold 文本里仍写着 `window-brief.md` 和
item 100，那是照抄；hold 文件只有 `holder` 字段被机器读，心跳脚本按它判断，所以改写后的 `holder` 仍以 `大都督` 开头。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/2-hold.txt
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

（2.3 的块抄自窗口 1，正文逐字节相同。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/2-stop.txt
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

## 3. 中继窗口提交到四个节点（T+5 到 T+6，预计 1 分钟）

四个节点都要检出窗口提交：臂文件和两个脚本都在它里面。走 git bundle，不走 `git pull`、不走 `cluster sync`。
bundle 已在 1.4 节做好（`/tmp/ds1214.bundle`），这一节本机只做一件事：把它送给头节点。本机只有一条对外命令，就是 3.1 里那条 `scp`。

这次的 `/tmp/ds1214.bundle` 是新的包（含窗口提交），会覆盖头节点上窗口 1 留下的同名文件。恢复之后 5.3 还有两条只读的 scp
（取回证据），不算在这里。

### 3.1 本机到头节点（本机唯一一条对外命令）

```sh
relay_bundle() {
  bundle_head=$(git bundle list-heads /tmp/ds1214.bundle </dev/null | awk 'NR==1 {print $1}')
  [ "$bundle_head" = "$WINDOW_SHA" ] || { echo "/tmp/ds1214.bundle holds $bundle_head, not WINDOW_SHA; not sending it"; return 1; }
  scp /tmp/ds1214.bundle sparkeb1a:/tmp/ds1214.bundle </dev/null || { echo "scp of the bundle failed"; return 1; }
}
relay_bundle
```

期望：scp 没有输出。函数打印原因、返回 1：停，问协调员，不要往下走（生产已停，hold 保持）。

### 3.2 头节点分发、四节点检出、两个脚本拷到检出之外（恢复时检出已经退回，检出里的副本就没了）

```sh
ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_DROP=$H_DROP H_RESTORE=$H_RESTORE bash -s" <<'EOF' | tee ~/rt1215w2/3-relay.txt
set -e
for n in spark-141e spark-a89f spark-2fe7; do scp -q /tmp/ds1214.bundle $n:/tmp/ds1214.bundle </dev/null; done
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git bundle verify /tmp/ds1214.bundle >/dev/null; git fetch -q /tmp/ds1214.bundle '+refs/ds1214-window/head:refs/heads/site/ds1214-window'; git checkout -q --detach $WINDOW_SHA; mkdir -p ~/rt1215; cp experiments/2026-12-15-ds1214-qualification/scripts/drop-engram-packed.py experiments/2026-12-15-ds1214-qualification/scripts/restore.sh ~/rt1215/; cd ~/rt1215; echo \"\$(hostname) \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l) drop \$(sha256sum drop-engram-packed.py | cut -c1-64) restore \$(sha256sum restore.sh | cut -c1-64)\"" </dev/null
done
EOF
```

期望：四行，每行 `<hostname> <WINDOW_SHA> dirty=0 drop <H_DROP> restore <H_RESTORE>`，四行相同。对不上：停，问协调员
（生产已停，hold 保持；除非协调员让你恢复，不要自己动）。

## 4. 1214：删 Engram、启动、两份套件（T+6 到 T+40，预计 34 分钟）

时间不够时的跳过规则只在第 7 节写一次。

### 4.1 删 1017 的 Engram（T+6 到 T+9，预计 3 分钟）

引擎已停（2.3 之后四节点 `containers=0`）。每个节点删它自己的两个文件：脚本先证明引擎已停，再打印每个文件的大小和
sha256 前 16 位，然后删，最后确认目录里没有 `.packed`。四节点并行，每节点读 52 GB。

块抄自窗口 1 的 4.1：换一行（下一句），并在 `--apply` 循环之前加 list 模式那一步。窗口 1 的任务书第 331 行是
`if grep -L '^rc=0$' ~/rt1215/drop-1017.*.txt; then echo "ABORT …"; exit 3; fi`：GNU grep 3.11 的 `-L` 在所有文件都含该行时
列出 0 个文件却返回 0，四节点全部成功时反而中止（业主 2026-12-15 在头节点原样重跑证实）。换成的两行数 `rc=0` 行：只用
`grep -c` 打印的计数和一次字符串比较，不看 grep 的退出码。安全性不变：删除脚本只在目录里一个 `*.packed` 都不剩时才返回 0；
一个节点的文件里没有 `rc=0`（非 0、连不上、文件是空的）都中止。list 模式那一步在 `--apply` 之前：四个节点各跑一次删除脚本的
list 模式（窗口 1 的 worker 实际跑过的命令：不带 `--apply`、不用 sudo，只列不删），输出写 `list-1017.<节点>.txt`，四份都以
`rc=0` 结尾，再过一道哈希门才进 `--apply`。哈希门（`hash_gate`，四个节点各查一次）的规则：删前记录（1.3 写的
`engram-before.<节点>.txt`）里任意位置的 64 位哈希取前 16 位、排序；list 里每个 `sha256=` 的 16 位、排序；两个列表逐行相等，
并且每边恰好 2 条、list 里 `candidates=2 ` 那行恰好 1 条。顺序不限，不依赖打印顺序。rc 行归前一道 rc 门管，两道门各管各的：
要删的就是 1.3 记下哈希的那两个文件。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-drop-1017.txt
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
打印 `ABORT: list mode: <节点> packed files differ from engram-before`，退出 3，不进 `--apply`。`--apply` 之后每个节点 `mode=apply`、`spark-ds41f container: present and stopped`、两行
`packed engram-layer… bytes=… sha256=…`（哈希前缀与 1.3 记的一致）、两行 `removed`、`directory holds no *.packed file`、`rc=0`；
最后 `drop-1017 ok`。任何节点非 0：停，走第 5 步（恢复 1017 时脚本会再删一次，1017 自己重打包）。

### 4.2 启动 1214 与三样核对（T+9 到 T+12，预计 3 分钟）

`--replace` 对已停的旧容器是 stop、改名为备份、用本 profile 渲染的命令新建；成功后删备份，所以每个节点只剩一个本次新建的
`spark-ds41f`。

块抄自窗口 1 的 4.2，只差一行：`ARM=` 那行改成 dev 臂路径（4.2b 核对容器里确实带 `VLLM_SERVER_DEV_MODE=1`）。1214 自己的
`.packed` 在窗口 1 恢复时已被恢复脚本删掉，4.1 又删了 1017 的，所以这次一定重打，期望仍是
`reused_false=8 written_positive=8 reused_true=0`。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-boot1.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json
date -u +%FT%TZ
./bin/spark --cluster-config $ARM cluster start --replace --apply --unqualified-shape </dev/null; echo "b1 start rc=$?"
date -u +%FT%TZ
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'created {{.Created}} running {{.State.Running}} image {{.Config.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort | uniq -c; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows' | sed 's/^/$n: /' | cut -c1-420" </dev/null
done | tee ~/rt1215/boot1-engram.txt
echo "reused_false=$(grep -c 'reused=False' ~/rt1215/boot1-engram.txt) written_positive=$(grep 'reused=False' ~/rt1215/boot1-engram.txt | grep -vc 'written_bytes=0 ') reused_true=$(grep -c 'reused=True' ~/rt1215/boot1-engram.txt)"
printf 'pack_s: '; grep -o 'pack_s=[0-9.]*' ~/rt1215/boot1-engram.txt | tr '\n' ' '; echo
EOF
```

期望（三样核对；**任何一样看不到就停，走第 5 步**）：
1. `b1 start rc=0`；四节点 `created` 的时间晚于片段开头的 `date -u`（是本次新建的容器），`running true`，
   `image spark-ds41f:1201`，`profile` 是 dev 臂的路径（`experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json`）。
2. 四节点的命令行里只有一行：`1 /hub/DeepSeek-V4.1-Flash-1214`。
3. `reused_false=8 written_positive=8 reused_true=0`；`pack_s:` 后面 8 个数。

把这行和 8 个 `pack_s` 抄进汇报，用 `task-update` 报告：**这是这个窗口的第一件事实**（Engram 是重新打包的，以及每层
用了多少秒）。

**4.2b**（新写）：dev 臂的核对。四节点各一行，期望都是 `<hostname> dev_mode_lines=1`；任何节点不是 1：停下问协调员，不往下走。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-boot1-dev.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "$(hostname) dev_mode_lines=$(docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^VLLM_SERVER_DEV_MODE=1$")"' </dev/null
done
EOF
```

### 4.3 single-stream（T+12 到 T+18，预计 6 分钟）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-single-stream.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json
mkdir -p ~/rt1215/suites
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite single-stream --compare manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-single-stream --allow-mismatch --cool-below 60 --cool-timeout 900 --label 1214-b3 --output ~/rt1215/suites/1214-single-stream/1214-b3 </dev/null; echo "ss rc=$?"
date -u +%FT%TZ
python3 experiments/2026-12-15-ds1214-qualification/scripts/suite_lines.py ~/rt1215/suites/1214-single-stream/1214-b3 </dev/null; echo "lines rc=$?"
EOF
```

套件那两行（4.3、4.4）的说明（arm 都是 dev 臂，与 4.2 的启动同一个）：

- **出处**：`experiments/2026-12-01-sched-yield-qual/receipts/scripts/suites.sh` 第 39、40 行（1201 在 1017 上的记录就是它们跑出来
  的），参数逐个相同：`--allow-mismatch --cool-below 60 --cool-timeout 900`；只换了 arm 路径、label、output，和 `--compare` 的参照
  目录（那次是上一个 release 1129 的记录，这次是上一个 release 1201 的）。`--cool-timeout 900` 是记录自带的，不是新加的。
- **硬线**与窗口 1 的 release 套件同一个口径：低于 1201 对应参考（1201 在 1017 上的记录）的 90% 就停。single-stream `c1`
  86.75 → **78.1**；sampled `c16` 269.66 → **242.7**、`c8` 204.86 → **184.4**、`c1` 84.46 → **76.0**（单位 tok/s）。其余数字只是记录；
  换权重后数字会变。
- **判读**（`suite_lines.py` 的退出码）：`lines rc=0` = 摘要与参照相同，每一步都有文件、有数字、`exit` 为 0，且都在线上，这份
  记录完整。`lines rc=1` = 有一项低于线（那一行打印 `hard line <线> -> BELOW`）：4.3 的 `lines rc=1` 就**不跑 4.4**，直接去第 5 步
  恢复并回报；4.4 的 `lines rc=1` 去第 5 步恢复并回报。`lines rc=3` = 有一步没测或没成功（含被热保护中止），它点名是哪一步。
  `lines rc=2` = 摘要不符或记录读不出。
- **热保护**：bench 自带的守卫在任一节点 GPU 离降频线 5 °C 以内时中止整个套件（12-13 在 141e 上 83 °C 中止过一次，那次
  `thermal_slowdown_ms` 是 0.0），它不受 `--cool-below` 控制；`--cool-below 60` 只是每步之前把每个节点最热区降到 60 °C 以下的
  等待。窗口的检出里没有 `--thermal-halt-headroom` 这个开关，5 °C 的中止仍在。套件被中止时：被中止的行记为**未测**，不重跑，
  不自行加 4.3、4.4 之外的任何参数（12-13 带 `--cool-timeout 60` 是中止之后的有意偏离，不是参考的参数），把 `HALT:` 那一行
  抄下来，用 `escalation` 回报，最多等 10 分钟裁定；没有裁定就按本任务书继续下一步。
- 套件本身以 2 退出、输出里有 `a changed suite is a new suite`：这是参照摘要不符、什么都没测的拒绝。抄那一行，`escalation`
  回报，最多等 10 分钟，不自行改参数重跑。
### 4.4 sampled（T+18 到 T+40，预计 22 分钟）

与 4.3 同一组参数，只改套件、参照目录、输出目录和回报名。判读同 4.3。

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-sampled.txt
cd ~/nvmodels/spark-ds41f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json
mkdir -p ~/rt1215/suites
date -u +%FT%TZ
./bin/spark --cluster-config $ARM bench --suite sampled --compare manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled --allow-mismatch --cool-below 60 --cool-timeout 900 --label 1214-b3 --output ~/rt1215/suites/1214-sampled/1214-b3 </dev/null; echo "sampled rc=$?"
date -u +%FT%TZ
python3 experiments/2026-12-15-ds1214-qualification/scripts/suite_lines.py ~/rt1215/suites/1214-sampled/1214-b3 </dev/null; echo "lines rc=$?"
EOF
```

## 5. 恢复生产 1017（T+40 到 T+48，预计 8 分钟；硬线见第 7 节）

### 5.1 跑恢复脚本（T+40 到 T+46，预计 6 分钟）

`~/rt1215/restore.sh` 是 3 步拷到每个节点检出之外的副本，可单独执行、被打断后能重入：生产已经在跑就只核对；1214 还在跑
就停；节点不在 `3b6d47277` 就退回去并比较完整 SHA；有 `.packed` 就调删除脚本（1017 必须重打包）；检出里有失败启动留下
的日志目录就先挪到 `~/rt1215/failed-starts/`；然后 `config/cluster.json cluster start --apply --replace`，核对 8 行
`reused=False`，再做 5.2 的全部核对。恢复脚本删 1214 的 8 个
`.packed`（每节点两个，sudo 四次）后启动 1017，并数 `reused=False` 正好 8 行（`reused=True` 0 行），不是就返回 7。退出码：0 恢复并核对通过；2 不能在这里跑；3 节点回不到生产提交（什么都没启动）；
4 `.packed` 删不掉（什么都没启动）；5 启动失败；6 生产已起但核对有 FAIL；7 生产已起但 Engram 被复用。

```sh
ssh sparkeb1a 'bash ~/rt1215/restore.sh </dev/null 2>&1; echo "restore rc=$?"' </dev/null | tee ~/rt1215w2/5-restore.txt
```

即停条件成立时也是这一段：直接来这里，不删 Engram（脚本自己删）。
`restore rc=3` 或 `4`：生产没起来，`escalation`，照脚本打印的修复办法等协调员裁定。
`restore rc=5`（启动失败）：立即回滚：四节点 `git -C ~/nvmodels/spark-ds41f checkout -q --detach dcebc4d5bcc8004636b488cc7339afe180eaf484`（1129，镜像在四个节点上都在），再跑
`./bin/spark --cluster-config config/cluster.json cluster start --apply --replace </dev/null`，汇报里写明回滚已做、原因和证据。
`restore rc=6` 或 `7`：生产已起，把 FAIL 行原样回报，不要自己重启。

### 5.2 收尾（T+46 到 T+48，预计 2 分钟）

1. 2.1 停过 `dsv41-watchdog.service` 的话，现在恢复：`ssh -n sparkeb1a 'systemctl --user start dsv41-watchdog.service' </dev/null`。
2. **hold 保留心跳**：刷新 `note`，不删 `~/spark-hold.json`，不停 `hold.py`，等协调员核实恢复后再指示撤除：

（hold 块抄自窗口 1 的 6.2，正文逐字节相同。）

```sh
ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/5-hold.txt
python3 - <<'PY'
import datetime, json, pathlib
path = pathlib.Path.home() / "spark-hold.json"
hold = json.loads(path.read_text())
hold["note"] = "production restored at " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + "; awaiting coordinator confirmation"
path.write_text(json.dumps(hold, indent=2) + "\n")
print(hold["note"])
PY
pgrep -af "[h]old.py"
EOF
```

3. 对照表（纯 Python，不占 GPU，恢复之后在头节点跑；每个套件一行，各自的 rc 照抄，只是记录；没跑的套件把它那一段去掉）：

```sh
ssh sparkeb1a 'cd ~/nvmodels/spark-ds41f && python3 scripts/sonar_table.py --suites-dir ~/rt1215/suites 1214-single-stream 1214-b3 manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-single-stream </dev/null; echo "ss table rc=$?"; python3 scripts/sonar_table.py --suites-dir ~/rt1215/suites 1214-sampled 1214-b3 manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled </dev/null; echo "sampled table rc=$?"' </dev/null | tee ~/rt1215w2/5-tables.txt
```

`worker_done` 里照抄：5.1 的核对输出与 8 个 `pack_s`、两次 `suite_lines` 的输出、对照表、每步起止时间与 rc、偏离、跳过和没做的
步骤。

### 5.3 取回证据（本机到头节点只读取；失败只记录，不是即停条件）

```sh
mkdir -p ~/rt1215w2/head
scp -r -q sparkeb1a:rt1215/suites/1214-single-stream sparkeb1a:rt1215/suites/1214-sampled ~/rt1215w2/head/ </dev/null || echo "fetch suites: not everything was copied"
scp -q 'sparkeb1a:rt1215/engram-before.*.txt' 'sparkeb1a:rt1215/drop-1017.*.txt' sparkeb1a:rt1215/boot1-engram.txt ~/rt1215w2/head/ </dev/null || echo "fetch receipts: not everything was copied"
ls -la ~/rt1215w2/head ~/rt1215w2/head/1214-single-stream/1214-b3 ~/rt1215w2/head/1214-sampled/1214-b3
```

两条 scp 任一条没全拷到（打印 `fetch …: not everything was copied`）：抄那一行，回报里写明缺了什么，不重试超过一次，不往下
追。窗口 1 的回执在头节点 `~/rt1215/prev-<时刻>/` 里，不在这里取。

## 6. 预先授权的偏离（之外一律停下问）

- 一次瞬时错误（ssh 断、一次 docker 启动失败）可以重跑同一步一次；连续两次失败即停。
- 套件被热保护中止：记未测、不重跑、不加参数，回报后继续下一步（4.3 之后是 4.4，4.4 之后是第 5 步）。
- 套件以 2 退出且输出里有 `a changed suite is a new suite`（参照摘要不符、什么都没测）：抄那一行，`escalation` 回报，最多等
  10 分钟，不自行改参数重跑。
- 5.3 取回证据失败：只记录（哪一条、抄错误行），不重试超过一次。
- 时间不够：只按第 7 节的规则跳过，跳过的步骤在汇报里单列。
- 生产在 2.3 之前已经停了：不排空、不停产，报告后继续。
- 不允许：改镜像、补丁、生产配置；`--change-shape`；`cluster sync`；rsync 脏工作树；对生产容器发任何请求（恢复之后也不发）；
  未确认删 hold；窗口里重建 harness；给套件加 4.3、4.4 之外的任何参数；重跑被中止的套件。

## 7. 时间表（T+0 是开始第 1 步的时刻）

| 步 | 起止 | 预计 | 超时线 | 时长的出处 |
| --- | --- | --- | --- | --- |
| 1 预检（含归档、52 GB × 4 的哈希、取分支与打 bundle） | T+0 到 T+4 | 4 min | 8 min | 窗口 1 实测：06:33:03 开始，哈希块 06:36:16 写完，3 分 13 秒（那次两行只读 sudo 是事后补跑的）；加归档一步 |
| 2 hold 与停产 | T+4 到 T+5 | 1 min | 3 min | 窗口 1 实测：hold 3 秒（06:36:59 到 06:37:02），停产 11 秒（06:37:45 到 06:37:56）；两次之间等业主话音的 43 秒不算 |
| 3 中继四节点 | T+5 到 T+6 | 1 min | 3 min | 窗口 1 实测：停产结束 06:37:56 到 `3-relay.txt` 写完 06:38:30，34 秒 |
| 4.1 删 1017 的 Engram | T+6 到 T+9 | 3 min | 5 min | 窗口 1 实测：`--apply` 25 秒（06:40:44 到 06:41:09，含每节点读 52 GB）；预计 3 分钟 = 原来的 2 分钟 + 1 分钟；多出的 1 分钟给删除脚本的 list 模式（窗口 1 实测约 25 秒，头节点 06:39:52Z）和哈希门（毫秒级）。 |
| 4.2 启动 1214 与核对 | T+9 到 T+12 | 3 min | 6 min | 窗口 1 实测：06:43:38 到 06:45:48，API ready +117.6 秒（带重打，8 个 `pack_s` 13.48 到 24.91） |
| 4.3 single-stream | T+12 到 T+18 | 6 min | 15 min | 12-01 的 1201 记录：03:10:21 到 03:16:22，6 分 01 秒（`c1` 一步 360.6 秒）；1214 在本站还没有实测 |
| 4.4 sampled | T+18 到 T+40 | 22 min | 46 min | 12-01 的 1201 记录：03:17:33 到 03:39:18，21 分 45 秒（三步 361 到 370 秒）；1214 在本站还没有实测 |
| 5.1 恢复（含删 1214 的 Engram、重打包、核对） | T+40 到 T+46 | 6 min | 15 min | 窗口 1 实测 4 分 37 秒（09:46:52Z 到 09:51:29Z：停 1214、退回 `3b6d47277`、逐节点删 1214 的 8 个 `.packed` 到 `cluster start` 共 2 分 13 秒，其中停 8 秒、删除四节点逐个各约 30 秒；启动 1017 到 API ready 113.1 秒含重打，之后到 `restore rc=0` 再 31 秒，核对 19 秒）；预计 6 分钟，留 1 分半余量 |
| 5.2 收尾与取回证据 | T+46 到 T+48 | 2 min | 4 min | 12-13：刷新 hold 与对照表约 1 分钟；取回证据是新的一步，未实测 |
| 硬线（默认） | T+120 | | | 派工可以用 `WINDOW_HARD_MIN` 改 |

全程预计 **48 分钟**；硬线默认 **T+120（2 小时）生产必须回来**。出处的两类：窗口 1 的实测（1 到 4.2、5.1）、12-01 的记录（4.3、
4.4）。

**跳过规则（只在这里写一次）**。每一步开始之前算 `left = WINDOW_HARD_MIN - 已用分钟`。按预计时长，全程需要 48 分钟，留
72 分钟余量。条件不满足的那一份跳过（表在下面），其余步骤不跳。**4.4 先跳**：`left < 61` 时 4.4 不跑；4.3 在 `left >= 30` 时都跑
（`30 <= left < 61` 时只跑 4.3）；`left < 30` 时 4.3 也跳。每一步的最坏时长（超时线）之后还要留出它后面必须做的事，所以：

| 要开始的步 | 条件 | 依据（它之后的最坏时长） |
| --- | --- | --- |
| 4.3 single-stream | `left >= 76，或 30 到 61` | 4.3 套件 15 + 4.4 套件 46 + 5.1 恢复 15 |
| 4.4 sampled | `left >= 61` | 4.4 套件 46 + 5.1 恢复 15 |
| 5.1 恢复 | 总是在 `left >= 15` 时开始 | 5.1 恢复 15 |

按默认硬线 120 分钟，各步开始时的 `left` 是：4.3 为 108、4.4 为 102，都在条件之上。硬线取 60 分钟时：4.3 的 `left` 是 48，
在 30 到 61 之间，**跑**；4.4 的 `left` 是 42，跳过；约 T+27 恢复。跳过的套件在汇报里单列，不补跑。

**吞吐硬线的两处**（与时间无关）：4.3 的 `lines rc=1` 就不跑 4.4，直接去 5.1 恢复并回报；4.4 的 `lines rc=1` 去 5.1 恢复并回报。

## 8. 回执落盘与带回证据

- 本机 `~/rt1215w2/*.txt`：`0-dispatch`、`1-start`、`1-aliases`、`1-archive`、`1-precheck`、`1-precheck-engram`、`1-relay-local`、
  `2-watchdog`（若做了）、`2-hold`、`2-stop`、`3-relay`、`4-drop-1017`、`4-boot1`、`4-boot1-dev`、`4-single-stream`、`4-sampled`、`5-restore`、
  `5-hold`、`5-tables`；`head/`（5.3 取回的套件记录与回执）。
- 头节点 `~/rt1215/`：`prev-<时刻>/`（窗口 1 的回执，归档）、`hb.log`、`engram-before.*.txt`、`drop-1017.*.txt`、
  `boot1-engram.txt`、`suites/1214-single-stream/1214-b3/`、`suites/1214-sampled/1214-b3/`、`failed-starts/`（若有）。
- 汇报里照抄：四节点别名核对；归档块的 `left in ~/rt1215:` 一段；预检表每项的实际值与 8 个哈希前缀（与窗口 1 的并列）；
  停产前后四节点 `containers=` 与在途读数；中继的四行；4.1 每节点的两行 `packed`；4.2 的三样核对与 8 个 `pack_s`；两次
  `suite_lines` 的输出和对照表；5.1 的核对输出（含 8 个 `pack_s`）与恢复的起止时刻；每一步的起止时间与 rc；偏离、跳过和
  没做的步骤。
