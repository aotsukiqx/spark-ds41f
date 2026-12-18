# Round-5 receipts (`2026-12-18-s1-layer-slice-mvp`, item 119)

Window: S1 第 5 轮探针窗口，E1 崩·B′ 过分支，dispatch `ctx_d13c4e16f834`，
`WINDOW_SHA=497078b37f25c42dbed8e035588a4e095798cfe1`，`T0=2026-12-18T04:26:00Z`。

## 来源

- 本机 `~/rt1218s1/`（`/Users/colin/rt1218s1/`，只读）：第 5 轮顶层回执、`head-probe-round5/`、
  `failed-weaveB-*`。该目录混有多轮文件，按下面的规则筛选。
- 头节点 `~/rt1218s1/` 未在本次离线任务中访问（不 ssh）；本机副本来自窗口 worker 在 §7 取回的文件。

## 筛选规则

第 5 轮标识：`local/0-dispatch.txt` 的 `WINDOW_SHA=497078b37f25c42dbed8e035588a4e095798cfe1`；
`local/2-hold.txt` 的 holder 为 `… via worker ctx_d13c4e16f834`，`since=2026-12-18T04:26:50Z`；
运行时段 `2026-12-18T04:26:00Z`（`local/1-start.txt`）到 `2026-12-18T04:39:34Z`（`local/7-final-state.txt`），
本机文件 mtime 为 2026-12-18 12:25:59–12:39:38 CST。文件名模式：`0-dispatch`、`1-*`、`2-*`、`3-*`、
`4-*`、`5-1-*`、`5-2-*`、`5-2b-*`、`5-4b-*`、`5-5-report-noe1`、`5-6-*`、`6-restore`、`7-*`、`vars.sh`。

- `local/`（24 文件，原样）：`0-dispatch.txt`、`1-start.txt`、`1-aliases.txt`、`1-precheck.txt`、
  `1-prod-sha.txt`、`1-relay-local.txt`、`2-hold.txt`、`2-stop.txt`、`3-relay.txt`、`4-mount-check.txt`、
  `5-1-control-boot.txt`、`5-1-control-driver.txt`、`5-2-probe-boot-b.txt`、`5-2-probe-driver-b.txt`、
  `5-2b-noe1-boot-b.txt`、`5-2b-noe1-driver-b.txt`、`5-4b-noe1-boot-c.txt`、`5-4b-noe1-driver-c.txt`、
  `5-5-report-noe1.txt`、`5-6-failed-weaveB.txt`、`6-restore.txt`、`7-final-state.txt`、
  `7-hold-removal.txt`、`vars.sh`。
- `head-probe/`（32 文件，原样）：`head-probe-round5/` 整个目录（`control/`、`bootB/`、`bootB-partial/`、
  `bootB2/`、`bootC2/` 的 JSONL 与 `responses.json`）。
  - 注意：`head-probe/bootB-partial/head-engine-error-lines.txt` 内的时间戳为 `2026-12-18 01:28:20`、
    报错为 `RuntimeError: prefill layer weave requires no KV/EC connector and no DBO`，与第 5 轮
    （04:29–04:40Z、`CUDA error: unspecified launch failure`）不符，归属未核；因任务要求整个目录原样拷入，
    这里保留但不用于主 README 的任何数字。
- `failed/`（17 文件）：四个节点日志 `failed-weaveB-spark-{eb1a,141e,a89f,2fe7}.log`、
  `failed-weaveB-first-error.txt`、`failed-weaveB-tmp-spark-*` 下各 3 个文件
  （`ep-kernels-wheels.sha256`、`uv-05f7b0856e340464.lock` 0 字节、`vllm-wheel.sha256`；共 12 个）。
  `failed-weaveB-tmp-spark-*/` 内的空目录（`root/cutlass_python_cache`、`tmp*`、`torchinductor_root`）
  无文件，git 不跟踪。

共 73 个文件，总大小 610310 字节（`find … -type f | xargs stat -f %z` 求和）。

## 改名与压缩规则

- `local/`：`*.log` 改名 `*.log.txt`（仓库 `.gitignore` 忽略 `*.log`）；本轮 `local/` 没有 `.log` 文件。
- `failed/`：四个 `failed-weaveB-spark-*.log` 改名 `failed-weaveB-spark-*.log.txt`（同样因 `*.log` 被忽略）。
- 日志 > 200 KB（204800 字节）用 `gzip -9` 压成 `*.log.txt.gz` 并记原/压后大小：本轮**无**日志超过阈值，
  均未压缩。四个日志原大小（字节）：
  - `failed-weaveB-spark-eb1a.log` 171938
  - `failed-weaveB-spark-2fe7.log` 37639
  - `failed-weaveB-spark-141e.log` 35313
  - `failed-weaveB-spark-a89f.log` 35312
  - 另 `failed-weaveB-first-error.txt` 63418 字节。
- 其余文件按字节原样拷贝（`cmp` 与源目录一致）。

## SHA256SUMS

- 每文件一行 `shasum -a 256`，路径相对 `receipts/round5/`；覆盖除 `SHA256SUMS` 自身外的全部文件
  （含本 `README.md`，共 74 行；73 个回执 + 本说明）。
- 校验：`cd experiments/2026-12-18-s1-layer-slice-mvp/receipts/round5 && shasum -a 256 -c SHA256SUMS`。

## 未收清单

- 本机 `~/rt1218s1/` 顶层旧轮或归属非第 5 轮、未收的文件：
  `REPORT.md`（dispatch `ctx_217fc164040e`）、`worker_done_body.txt`、`worker_done_body-round4.txt`、
  `1-precheck-engram-evidence.txt`、`1-precheck-env-evidence.txt`、`1-precheck-env.txt`、
  `1-precheck-extra.txt`、`2-watchdog.txt`、`4-mount-check-evidence.txt`、`5-1-boot-log-evidence.txt`、
  `5-1-control-15391-evidence.txt`、`5-1-control-driver-evidence.txt`、`5-2-engine-error-extra.txt`、
  `5-2-engine-error-tail.txt`、`5-2-engine-error.txt`、`5-2-engine-full.log`、
  `5-2-failure-evidence-2.txt`、`5-2-failure-evidence.txt`、`5-2-failure-rootcause.txt`（第 2 轮
  AttributeError）、`5-2-failure-traceback.txt`、`5-2-partial-collect.txt`、
  `5-2-probe-jsonl-manifest-round4.txt`、`5-2-probe-jsonl-manifest.txt`、`5-2-traceback-round4.txt`、
  `5-2-traceback.txt`、`5-2-worker2-error.txt`、`6-cleanup-evidence.txt`、`6-restore-verify.txt`、
  `6-weave-probe-scan.txt`、`7-cleanup-and-verify.txt`、`7-engram-final.txt`、`7-hold-remove.txt`、
  `active-arm.txt`、`boot-controlA.txt`、`boot-weaveB.txt`、`vars-local.sh`。
- 本机旧轮目录未收：`head/`、`head-evidence/`、`head-evidence-round4/`、`probe/`、`probe-round4/`。
- §12 清单里本分支未产生（未跑）的步骤：`5-3-diag-boot`、`5-3-diag-driver`（5.2b 通过，跳过 5.3）、
  `5-4-probe-boot-c`、`5-4-probe-driver-c`（走 5.4b C′，未跑正常分支 Boot C）、`5-5-report`
  （走 B′ 分支 `5-5-report-noe1`）；`boot-weaveC`、`boot-weaveDiag` 不存在。
- 头节点 `~/rt1218s1/` 的回执本机未取回（离线任务未 ssh）：`hold.py`、`active-arm.txt`、`prod-sha.txt`、
  `nodes-head.txt`、`boot-controlA.txt`、`boot-weaveB.txt`、`boot-weaveNoE1.txt`、`boot-weaveNoE1C.txt`、
  `boot-weaveC.txt`、`boot-weaveDiag.txt`、`probe/control/responses.json`、`probe/bootB/*`、
  `probe/bootB2/*`、`probe/bootC/*`、`probe/bootC2/*`、`probe/diag/*`、`failed-weaveB-spark-*.log`。
  本机已有窗口 worker 取回的 `head-probe/` 与 `failed/` 副本。

## 凭据扫描

对这 73 个回执文件跑宽匹配（模式与命令见主 `README.md` L.7.13）：0 命中。
探针回执里的 `chatcmpl-…` 是请求 id，不是凭据。
