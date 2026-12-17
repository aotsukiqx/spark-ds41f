# decode-d1-d2-prep: screen window receipts (2026-12-17/18)

窗口在提交 `9811ab79913329458cd4d68ae4f7eb83ce9317e7`（分支 `aotsukiqx/decode-d1-d2-prep`）上运行，
2026-12-17T19:35:30Z 开始（`local/1-start.txt`），2026-12-17T22:06:24Z 收尾（`local/7-close.txt`）。
没有改任何回执内容；没有压缩打包。

## 来源与数量

- `local/`：本机 `~/rt1218d1d2/` 的 36 个文件，原样拷贝。
- `head/`：头节点 `spark-eb1a:~/rt1218d1d2/` 的 61 个文件（`build/logs`、`build/rc`、`boot-*`、`det/`、
  `suites/`、`image-labels.txt`、`nodes-head.txt`、`prod-sha.txt`、`vllm-tree.txt`、`active-arm.txt`、
  `hold.py`、`hb.log`），恢复生产后由窗口 worker 取回，原样拷贝。
- 合计 97 个文件、1.9 MB（`du -sh receipts`）。
- 没有文件留在仓外。

## 入仓改动与忽略规则

仓库根 `.gitignore` 的 `*.log` 忽略全部 `.log` 文件；四个日志文件改名后入仓，内容不变：

| 原文件 | 入仓文件 | 说明 |
| --- | --- | --- |
| `head/hb.log` | `head/hb.log.txt` | 0 字节，hold 心跳日志 |
| `head/build/logs/prepare.log` | `head/build/logs/prepare.log.txt` | 609 字节 |
| `head/build/logs/image.log` | `head/build/logs/image.log.txt` | 781,133 字节，本目录最大文件 |
| `head/build/logs/distribute.log` | `head/build/logs/distribute.log.txt` | 196 字节 |

- `head/hold.py` 是头节点 `~/rt1218d1d2/hold.py` 的副本（hold 心跳脚本，无凭据），原样入仓。
- 未做凭据扫描以外的过滤；凭据模式（`hf_`、`ghp_`、`sk-`、`Authorization`、`password`、`token=`）无命中。
- 文件内的路径是头节点的 `/home/colin/rt1218d1d2/...`（或 `/cache/...` 容器内挂载路径）；`local/` 回执里的
  `head/...` 文件是恢复后从头节点取回的。

## 布局

| 路径 | 内容 |
| --- | --- |
| `local/0-dispatch.txt`, `1-*.txt`, `2-*.txt`, `3-relay.txt` | 派工变量、别名、只读预检、生产 SHA、bundle 中继、hold、停产 |
| `local/4-*.txt` | prepare / image / distribute 的启动、wait、gate 与镜像标签门 |
| `local/5-*.txt` | 四次启动、确定性、套件的本机日志；`5-3-control-det-gate.txt` 与 `5-6-gates.txt` 为两份门输出 |
| `local/6-restore.txt`, `local/7-close.txt` | 恢复生产与收尾 |
| `head/boot-*.txt` | 四次启动的 boot gate 逐节点输出（`boot-control-b1.txt`、`boot-control-b2.txt`、`boot-d1d2-b1.txt`、`boot-d1d2-b2.txt`） |
| `head/build/rc/*.txt` | prepare / image / distribute 三步的 rc 与起止时刻 |
| `head/build/logs/*.log.txt` | 三步构建日志（改名后入仓） |
| `head/det/control/det-b{1,2}/`, `head/det/d1d2/det-b{1,2}/` | 四次启动各 6 个确定性 JSON 摘要（24 文件） |
| `head/suites/{control-b1,control-b2,d1d2-b1,d1d2-b2}/` | 四次套件运行的 `grid.json`、`c16.json`、`prefill.json`、`conditions.json`、`suite.json` |
| `head/{active-arm,image-labels,nodes-head,prod-sha,vllm-tree}.txt` | 镜像/树标签、节点 HEAD 与恢复后的节点状态 |
| `head/hold.py`, `head/hb.log.txt` | hold 心跳脚本副本与空日志 |

## 与 `window-brief.md` §12 的差异

- brief §12 列了 `2-watchdog`，实际没有该文件：预检 `local/1-precheck.txt` 记 `dsv41-watchdog.service` 为
  `inactive`，全程未触碰（`local/7-close.txt` 也记 `inactive`）。
- 本机另有 `local/7-close.txt`：hold 撤除、watchdog 状态、恢复后的 Engram 行与最终 health。
- 门文件实际名是 `local/5-6-gates.txt`（不是 `5-6-d1d2-gates.txt`）。
