# 窗口回执（2026-12-17，item 112 / 第 2 次窗口）

来源与布局：本目录收存第 2 次窗口（worker `ctx_e33b9eb58122`，WINDOW_SHA
`e4931a24d3bbb525fbeca075ec3341042fdbe0d3`，PROD_SHA `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`）的回执。

- `local/`：本机 `~/rt1217rs/` 的小文件，原样复制；两处改名与一处第 1 次残留见下。
- `head/`：头节点 `sparkeb1a:~/rt1217rs/` 取回的文件：11 个小文件原样；两个大日志用 `gzip -6 -n`
  （无 mtime/文件名头）压缩为 `route-window.txt.gz`、`container.log.gz`，解压后与原文件逐字节 `cmp` 一致。
- 头节点的 `scripts/`（`boot-arm.sh`、`boot-gate.sh`、`restore-arm.sh`、`sample-window.sh`、`window_summary.py`）
  是 WINDOW_SHA 检出里脚本的副本，没有另存（以仓库提交为准）；`route-progress.txt` 不提交（见下）。

## `local/`（本机 `~/rt1217rs/`）

第 2 次窗口（`0-dispatch.txt` 起，时间 2026-12-17T22:26–23:38Z；本机 mtime 06:26–07:38 本地时间）：

| 文件 | 说明 |
| --- | --- |
| `0-dispatch.txt` | WINDOW_SHA / WINDOW_HARD_MIN / HOLD_END=remove |
| `1-start.txt` | T0=2026-12-17T22:26:03Z |
| `1-aliases.txt` | 四个 ssh 别名 → hostname 全 OK |
| `1-precheck.txt` | 22:26:07Z 只读预检（无 hold、四节点 HEAD 5fce41e4b dirty=0、容器/镜像/profile/绑定/env/模型/health/metrics/watchdog=inactive） |
| `1-prod-sha.txt` | 四节点 HEAD + `ABORT ... does not descend from 79bcacbfc`（§1.3b 祖先门 exit 5；producer 按协调员预裁定改用 5fce41e4b） |
| `1-relay-local.txt` | bundle_head=e4931a24d3… 与七行 H_*（本次 boot-gate.sh 修复后 H_GATE 已重钉，见 `window-brief.md`） |
| `1-baseline.txt` | 预检 60 秒生产基线（22:26:37–22:27:37Z，steps_delta=257，gen_delta=7971，running 9→7） |
| `2-hold.txt` | hold 文件与 `hold.py` pid（holder via worker ctx_e33b9eb58122，since 22:27:41Z） |
| `2-stop.txt` | 12 次在途 poll（in_flight 5–8，末次 6）→ ABORT 不停产；协调员裁定后 `cluster stop rc=0`；四节点 containers=0 apps=0 |
| `3-relay.txt` | 四节点 e4931a24d3 dirty=0 与七文件 sha256；脚本复制到头节点 `~/rt1217rs/scripts/` |
| `4-boot.txt` | overlay 臂启动（start rc=0）与四节点事实；env 行 `route_every=1 route_full=1` 与 gate 旧字面值不符 → env_ok=0 → boot rc=6 |
| `5-sample-60.txt` | 60 分钟采样 60 行分钟记录（22:33:55–23:34:03Z），steps_delta=48728，gen_delta=661427，route_total=76880，sample rc=0 |
| `5-summary-60.txt` | 5.2 判定：route_lines=79640；drift: >2%（step_pct=210.12、gen_pct=36.69）；adequacy: PASS layer_samples_min=1991；summary rc=0 |
| `6-receipt.txt` | 23:34:57Z 抓取：route_lines=79800，route-window.txt/container.log sha256，首两行与末行 |
| `7-restore.txt` | 停 overlay 臂、四节点回 5fce41e4b dirty=0、从 config/cluster.json 启动、四节点核对 PASS、Engram 8/8/0/0、health/models/root、doctor --live rc=0、problems=0、restore verify ok、restore rc=0 |
| `8-hold.txt` | HOLD_END=remove：hold.py 进程 0、hold 文件已删、NO REQUEST |
| `report-attempt1.md` | **改名**自 `~/rt1217rs/report.md`。它是**第 1 次尝试**（worker `ctx_b79feabe4003`，WINDOW_SHA `b9b7f1adb`，停在 §4 门 rc=3）的报告，不是本次（第 2 次）的报告。 |
| `t0-attempt1.epoch` | **改名**自 `~/rt1217rs/t0.epoch`。值 1797545239 = 2026-12-17T22:07:19Z，是第 1 次尝试的 T0（与 `report-attempt1.md:3` 一致）；第 2 次 T0 在 `1-start.txt`（22:26:03Z）。 |
| `1-wait-traffic.txt` | **第 1 次尝试残留**：时间 22:10:20–22:16:55Z（在本次 T0 22:26:03Z 之前），是第 1 次等流量 395 秒的记录；第 2 次没有执行该步骤，所以未被覆盖。 |

被覆盖说明：两次尝试使用同一个本机 `~/rt1217rs/` 目录，第 2 次运行（本机 mtime 06:26–07:38）覆盖了第 1 次的同名
回执（第 1 次 mtime 约 06:07–06:24）。因此第 1 次只剩：仓库提交 `b9b7f1adb` 与修复提交 `e4931a24d3`、上面的
`report-attempt1.md`，以及未被第 2 次覆盖的 `t0-attempt1.epoch`、`1-wait-traffic.txt`。第 2 次 worker 的完整报告在
Orca item 112（`ctx_e33b9eb58122`），不在回执目录里。

缺失（未创建）的文件：`2-watchdog.txt`、`8-watchdog.txt`（预检 `dsv41-watchdog.service` 为 `inactive`，2.1/8.1 跳过）；
`5-sample-90.txt`（5.2 adequacy PASS、`summary rc=0`，5.3 条件延长跳过）；`route_total.txt`（未产生）。

## `head/`（头节点 `~/rt1217rs/`）

| 文件 | 大小 (B) | 说明 / sha256 |
| --- | --- | --- |
| `route-window.txt.gz` | 1,095,807 | 由 `route-window.txt`（18,778,824 B；79,800 行；sha256 `58d9d15f55e2af048c751d866956900ffe5ff1e159ae8c3709b5c9b4be5447bc`）`gzip -6 -n` 压缩；gz sha256 `c6eb83f96b62a323ac1bf20a28dfc7c846e9329b8af3036dcd3fa0318375bd72` |
| `container.log.gz` | 1,282,298 | 由 `container.log`（19,283,036 B；81,658 行；sha256 `4848590bd043bb56e83f2e25ff7b70f06f41cded3c391f0316d002e6a00f03ad`）`gzip -6 -n` 压缩；gz sha256 `351b365d45a7203bb46364914eabfa893b139133da502fc68a830da54bf53502` |
| `route-summary.json` | 76,248 | `route-window.txt` 经 `parse_route_stats.py` 生成的解析产物（3,791 行；sha256 `300593d97ee89035b0207c2a107d7ac438b6a112819b5a586f53dc6aae44ffdc`） |
| `sample-metrics.tsv` | 2,959 | 每分钟 metrics + route 增量（表头 + 60 行） |
| `baseline.tsv` | 208 | 预检 60 秒基线两行 |
| `boot-route-b1.txt` | 5,019 | 第 2 次 boot-arm 收集的节点事实（门 rc=6 的输入） |
| `active-arm.txt` | 74 | `experiments/2026-12-17-routing-overlay-prep/tp4-switched-route-stats.json` |
| `nodes-head.txt` | 240 | 1.3b 四节点 HEAD dirty=0 |
| `prod-sha.txt` | 41 | `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` |
| `restore-stopped.txt` | 124 | 恢复前四节点 containers=0 apps=0 |
| `restore-checkouts.txt` | 240 | 四节点回 PROD_SHA dirty=0 |
| `restore-engram.txt` | 2,020 | 恢复后四节点各 2 行 Engram（8 行 reused=True, written_bytes=0） |
| `verify-nodes.txt` | 1,016 | 恢复后四节点状态行 |

**不提交 `route-progress.txt`**：18,741,604 B、79,640 行（第 2 次 5.2 判定时的快照，sha256
`85346ecdb89487c7555d3294405b0ed83d149815bb2e59afed21418526f768f6`）。本地 `cmp` 证实它是 `route-window.txt`
的逐字节前缀（18,741,604 B 前缀相同），比最终 `route-window.txt` 少 160 行（= 4 个采样步：23:34:54Z 5.2 快照到
23:34:57Z 6 收尾之间又写出 4 步 × 40 层）。保留 `route-window.txt.gz` 即可复现 5.2 的 adequacy 快照。

**1-precheck 与 Engram 路径的冲突说明**：`local/1-precheck.txt` 里**没有** Engram 目录列表——brief 当时的
`find ~/nvmodels/spark-ds41f -maxdepth 1 -name "engram-layer*-tp4-rank*.packed"` 到不了 `cache/` 下的实际目录，输出为空。
实际路径/文件与 rank 对应的回执证据在 `local/4-boot.txt:43-44,52-53,61-62,70-71` 和 `head/restore-engram.txt:1-8`：
每节点 2 行（layer1 + layer14），路径 `/cache/spark-ds41f/engram-264-v1/engram-layer{1,14}-tp4-rank{R}.packed`，
R = spark-eb1a 0 / spark-141e 3 / spark-a89f 1 / spark-2fe7 2。第 1 次尝试的 `report-attempt1.md` 说用 `ls` 核查过
每节点恰好 2 个 `.packed`，但回执里没有该 `ls` 输出（第 1 次 precheck 已被第 2 次覆盖，第 2 次 precheck 的旧
`find` 输出为空）。本次提交已把 brief 1.3 的路径改为 `~/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1/`。

## 扫描记录

提交前对全部文本回执（含 `route-window.txt`、`container.log` 解压源文件）按凭据形态扫描
（`ghp_`、`github_pat_`、`hf_`、`sk-`、`AKIA`、`Bearer `、`ssh-rsa`、`BEGIN ... PRIVATE KEY`、`token=`、
`api[_-]?key`、`HF_TOKEN`、`PASSWORD=`、`SECRET=`）：**0 命中**。日志中的 `192.168.2.*` / `127.0.0.1` 是该站点
已提交回执中既有的内网地址，按原样保留。未对回执内容做改写（仅上述改名与 gzip）。
