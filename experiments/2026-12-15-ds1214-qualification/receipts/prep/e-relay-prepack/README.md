# e-relay-prepack：把打包挪到第 1 步预检（item 100 追加轮）的离线检查

2026-12-15，本机，没有连任何节点。跑检查的每个 shell，PATH 最前面都是拒绝的 `ssh`、`scp`、`sftp`、`rsync` 四个桩
（各自把 `"$*"` 记进日志、exit 97）；四个桩的日志在这一轮里都是 0 行。

- `brief-check.txt`：`scripts/brief_check.py` 对改后任务书的完整输出，79 项全过（改前 65 项）。新增 14 项：
  静态 `step1_pack_block_present`、`step1_pack_no_outward_command`、`step1_pack_guards_empty_hash`、
  `step3_local_single_outward_command`、`step3_distribution_unchanged`；模拟 `sim_pack_ok`、`sim_pack_wrong_sha`、
  `sim_pack_fetch_fails`、`sim_pack_not_descendant`、`sim_pack_missing_script`、`sim_pack_touches_no_stub`、
  `sim_relay_bundle_sends_once`、`sim_relay_bundle_wrong_head`。另有 1 项是任务书多了一个 sh 代码块带来的 `bash -n`。
- `mutations.txt`：三个变异各让哪条检查失败（M1 → `step1_pack_no_outward_command`，M2 → `step3_local_single_outward_command`，
  M3 → `step3_distribution_unchanged`）。

模拟里的 `fork` 是一个本地裸仓库，靠 alternates 看到本检出的对象，不连 GitHub。`sim_pack_missing_script` 的做法：在窗口
提交之上用 `read-tree`、`update-index --force-remove`、`write-tree`、`commit-tree` 造一个没有 `drop-engram-packed.py` 的
提交，推成占位远端的分支 tip。模拟里 `/tmp/ds1214.bundle` 只在 git 读写它的那几行换成临时目录下的路径，scp 那行照原文。

任务书时间表里的「12-15 本机一次真实 fetch 1.1 秒」：13:5x 在一个只带 `b0bb73b21` 的临时检出里对 fork 做
`timeout 30 git fetch fork +aotsukiqx/ds1214-qualification-window:refs/ds1214-window/head`，取到 `10784d3086`（两个提交），
1.06 秒，rc 0。这是这一轮唯一一次连 GitHub。
