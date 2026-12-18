# S1 组合窗口「档位 2048 + 切点 20」回执摘要（item 119）

- WINDOW_SHA: `985105f61e437bee1a2e9992148fe684518c462c`
- dispatch id / hold holder: `ctx_8c766e1395b7`（协调员更正；派工书「协调员给定值」写的 `ctx_b1f2a4e6d7c0` 未用于 hold）
- T0: 2026-12-18T05:38:32Z；恢复完成: 2026-12-18T05:53:14Z；全程约 15 分钟
- 结果：四臂全部跑通；两档 greedy 硬门（weave20 vs 同档位 noweave，5 请求）全过；恢复生产并核对完成；HOLD_END=remove 已撤 hold。

## 1. 四臂启动门（boot-gate-tier.sh）

| boot | 臂 | 启动门输出（统计行节选） | boot 结果 |
| --- | --- | --- | --- |
| 5.1 | tier8192-noweave | `tier_env=8192 x4 threshold=16288 x4 batched=16384 x4 weave_env=none x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=0`（`reused_true=8 written_zero=8 ... image=spark-ds41f:copy31-image-1 x4 profile_ok=4`） | `boot gate ok (tier8192-noweave)` / `boot rc=0` |
| 5.2 | tier8192-weave20 | 同上，`tier_env=8192 x4 weave_env=20 x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1` | `boot gate ok (tier8192-weave20)` / `boot rc=0` |
| 5.3 | tier2048-noweave | `tier_env=2048 x4 ... weave_env=none x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=0` | `boot gate ok (tier2048-noweave)` / `boot rc=0` |
| 5.4 | tier2048-weave20 | `tier_env=2048 x4 weave_env=20 x4 weave_cuts=none x4 probe_env=/cache/weave-probe x4 wall_env=1 x4 overlay_binds=13 x4 probe_sources=5 x4 weave_log_nodes=1` | `boot gate ok (tier2048-weave20)` / `boot rc=0` |

回执：本机 `5-{1..4}-*-boot.txt`；头节点 `~/rt1218t/boot-*.txt`、`active-arm.txt`。

## 2. 驱动与 greedy 硬门

四臂均：`driver rc=0`，`responses_ok=True bad=[] long_prompt_tokens=25633 timing_ok=True`。

- 5.1 tier8192-noweave：驱动 ok；墙钩子 9 行，3 个长块（rows 8202/8203/8200, reqs=5）+ 尾块（rows 1067, reqs=5）。内联断言 `rows == 8192` 失败 → 按协调员裁定记为「断言口径偏离」。
- 5.2 tier8192-weave20：`e3_steps=146 e3_layers=143 e3_phases=25 e4_sequence=5 e2_decode_substep=5`；`e1_skipped present`；`greedy responses identical to tier8192-noweave (5 requests)`（**硬门 PASS**）；`tier8192-weave20 gate ok`。
- 5.3 tier2048-noweave：驱动 ok；墙钩子 18 行，12 个长块（rows 2056..2060, reqs=5）+ 尾块（rows 1069, reqs=5）。内联断言 `rows == 2048` 失败 → 同记为「断言口径偏离」。
- 5.4 tier2048-weave20：`e3_steps=171 e3_layers=332 e3_phases=70 e4_sequence=14 e2_decode_substep=14`；`e1_skipped present`；`greedy responses identical to tier2048-noweave (5 requests)`（**硬门 PASS**）；`tier2048-weave20 gate ok`。

greedy 逐请求比较（`content_sha256/content_len/reasoning_sha256/reasoning_len` 与 `prompt_tokens/completion_tokens`）：
- 8192：tier8192-weave20 vs tier8192-noweave，5/5 请求相同（PASS，`5-2-*-driver.txt` 与 `5-6-report.txt`）。
- 2048：tier2048-weave20 vs tier2048-noweave，5/5 请求相同（PASS，`5-4-*-driver.txt` 与 `5-6-report.txt`）。
- 附带核对：四臂之间 5 个请求输出也全部逐字段相同。

## 3. 端到端 decoder 计时（driver 计时，4 路）

| 档位 | weave | first_token_s（decoder-0..3） | max_token_gap_ms（decoder-0..3） |
| --- | --- | --- | --- |
| 8192 | off | 0.4940, 0.4602, 0.4931, 0.4932 | 922.06, 921.30, 921.98, 921.30 |
| 8192 | on | 0.4988, 0.5522, 0.5517, 0.5512 | 1008.73, 1008.24, 1008.40, 1008.39 |
| 2048 | off | 0.4523, 0.4514, 0.4508, 0.4123 | 770.10, 767.60, 768.99, 769.63 |
| 2048 | on | 0.5361, 0.4865, 0.5347, 0.5336 | 723.32, 724.47, 724.91, 723.00 |

## 4. 片级表（过滤口径 tier <= rows <= tier+64，协调员裁定）

来源：`5-6-report-adjusted.txt`（weave_tier_report.py 的 /tmp 副本，仅改 noweave_stats 过滤口径）与 `5-6-report-detail.txt`（逐块 rows/reqs/ms）。

| 档位 | weave | 块 wall ms（均值/最大） | 主片 ms | 尾片 ms | 解码子步 ms × 次数 | 解码请求最长等待 ms（估） |
| --- | --- | --- | --- | --- | --- | --- |
| 8192 | off | 879.21 / 885.78 (n=3) | — | — | — | 885.78 |
| 8192 | on | 886.55 / 905.08 (n=3) | 833.52 | 7.82 | 37.79 × 1 | 888.97 |
| 2048 | off | 305.19 / 350.68 (n=12) | — | — | — | 350.68 |
| 2048 | on | 313.06 / 363.67 (n=12) | 267.83 | 2.25 | 38.50 × 1 | 354.49 |

逐块明细（详见 `5-6-report-detail.txt`）：
- tier8192-noweave：3 块 rows=8202/8203/8200（reqs=5），ms=885.783/877.886/873.946；尾块 rows=1067（reqs=5）273.307 ms。
- tier2048-noweave：12 块 rows=2060,2058,2060,2058,2059,2060,2058,2060,2060,2056,2056,2060（reqs=5），ms=350.679,296.227,300.275,296.647,304.648,299.571,300.208,300.725,302.566,300.258,303.835,306.685；尾块 rows=1069（reqs=5）271.054 ms。
- tier8192-weave20：3 块 slice rows=8192（reqs=1）+ decode rows=10/10/11（reqs=4）；块 wall=905.08/872.55/882.04 ms，最长等待=888.97/865.16/874.21 ms。
- tier2048-weave20：12 块 slice rows=2048（reqs=1）+ decode rows 8..12（reqs=4）；块 wall=363.67,302.76,302.81,308.61,308.29,302.43,307.11,309.17,313.79,310.92,312.07,315.11 ms；最长等待=354.49,300.42,300.55,306.44,306.06,300.33,304.90,306.88,311.78,308.83,309.76,312.83 ms。
- 2048 行块在真实 weave 路径跑通：e3_layers 每块 21 层记录、early 层=20、e3_phases 含 encoder_only/final，与 8192 行块结构一致（8192 3 块/2048 12 块）。

## 5. (A) weave 收益 与 (B) 档位代价

**(A) 同档位 weave20 vs noweave：**
- 片级推导「解码请求最长等待」：8192 为 888.97 vs 885.78（weave20 **+3.19 ms / +0.36%**）；2048 为 354.49 vs 350.68（weave20 **+3.81 ms / +1.09%**）。片级口径下 weave20 无收益、略高。
- 端到端 decoder 相邻 token 最大间隔（四路最大值）：8192 为 1008.73 vs 922.06（weave20 **+86.67 ms / +9.4%**，四路全变差）；2048 为 724.91 vs 770.10（weave20 **−45.19 ms / −5.9%**，四路各 −43.1..−46.8 ms）。
- first_token 延迟：weave20 在两档都更高（8192：0.4988–0.5522 vs 0.4602–0.4940 s；2048：0.4865–0.5361 vs 0.4123–0.4523 s）。

**(B) 2048 vs 8192 档位代价（noweave 块 wall 为分母）：**
- 块 wall：2048 均值 305.19 / 最大 350.68 ms vs 8192 均值 879.21 / 最大 885.78 ms → 均值 **−574.02 ms (−65.3%)**，最大 **−535.10 ms (−60.4%)**。weave 块 wall：313.06/363.67 vs 886.55/905.08。
- 最长提示词尾块 wall：2048 271.05 ms（rows=1069）vs 8192 273.31 ms（rows=1067）→ **−2.25 ms (−0.8%)**，基本持平。
- e3_prepare_global_kv：noweave 8192 块 0.690/0.747/0.709 ms、尾 0.164；noweave 2048 块 0.217–0.603 ms（中位 ~0.249）、尾 0.159；weave 8192 块 2.19–4.35 ms、尾 1.49；weave 2048 块 1.19–2.04 ms、尾 1.42。

## 6. §5.6 报告两张表

- 原样 `weave_tier_report.py`（`5-6-report.txt`）：`weave tier report: FAIL (3 checks)`，`report rc=1`。仅两条 noweave 的 `e3_prefill_wall has {8192,2048}-row eager prefill blocks` FAIL 及其导致的 missing stats；其余全 PASS（含两条 greedy 硬门）。
- /tmp 副本（仅改过滤为 `tier <= rows <= tier + 64`，`5-6-report-adjusted.txt`）：`weave tier report: PASS`，`adjusted report rc=0`。

## 7. 恢复生产核对（§6、§7）

- 四节点 HEAD = `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a`，`dirty=0`（`6-restore.txt`、`7-final-state.txt`）。
- 容器：image `spark-ds41f:copy31-image-1` id `sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`（四节点同一 id），profile `config/cluster.json`，running `true`。
- Engram：每节点 `reused_true=2`、`written_zero=2`（合计 reused 8 / written_zero 8、reused_false 0）。
- `health 200`；`models_root=/hub/DeepSeek-V4.1-Flash-1214`；`doctor-live rc=0`。
- 探针缓存：`weave-probe removed`（宿主 rm 遇权限失败后容器内 `docker exec spark-ds41f rm -rf /cache/weave-probe` 清除成功）；四节点 `weave_probe_cache=absent`。
- hold：`hold.py` pid 529584 已停（心跳进程已退出），`~/spark-hold.json` 已删除，`7-final-state.txt` 显示 `hold=absent`。
- `dsv41-watchdog.service`：四节点均 `inactive`（且 unit 未加载）。

## 8. 偏离清单

1. 派工书「协调员给定值」的 dispatch id `ctx_b1f2a4e6d7c0` 被协调员开工前更正为 `ctx_8c766e1395b7`；hold holder 用 `ctx_8c766e1395b7`。
2. 头节点 `~/rt1218t` 在 §1.3b 前预建（1.3b 的 `tee ~/rt1218t/nodes-head.txt` 需要它；任务书到 §2.2 才 mkdir）。
3. §5.5 首次执行时远端 `FAIL_ARM` 默认值生效（`tier2048-weave20`）且 worker 无 `~/rt1218t`，只抓到 head 日志；随即在四节点 mkdir 后以 `FAIL_ARM=tier8192-noweave` 重跑取证。因此头/本机留有 `failed-tier2048-weave20-*` 噪声文件（非 Boot 4 失败）。
4. §5.1、§5.3 驱动块内联断言 `rows == tier` 失败（rows = 档位 + 4 路 decoder 并发行：8192 臂 8202/8203/8200，2048 臂 2056..2060）；协调员裁定 A 继续，记为「断言口径偏离」；口径改为 `tier <= rows <= tier+64`，逐块列出 rows/reqs。
5. 原样 `weave_tier_report.py` 因此仅在 noweave rows==tier 行 FAIL（rc=1）；用 /tmp 副本改过滤口径后 PASS（未改仓库脚本）。
6. §5.1 驱动块因断言中止未打印末行 `tier8192-noweave gate ok`；driver rc=0、响应与计时均 ok，按裁定算 Boot 1 通过。§5.3 同理未打印 `tier2048-noweave gate ok`。
7. 本机 tee 的 `5-6-report*.txt` 只在 Mac 本机存在（§7 从 head scp 这三个文件时报 No such file；probe 目录与 failed-* 已取回）。
8. §2.1 watchdog 停止命令报 `Unit dsv41-watchdog.service not loaded`（预检已为 inactive）。

## 9. 本机回执文件（~/rt1218t/）

`0-dispatch.txt`, `1-start.txt`, `1-aliases.txt`, `1-precheck.txt`, `1-prod-sha.txt`, `nodes-head.txt`, `1-relay-local.txt`, `2-watchdog.txt`, `2-hold.txt`, `2-stop.txt`, `3-relay.txt`, `4-mount-check.txt`, `5-1..5-4` boot/driver 8 个, `5-5-failed.txt`, `failed-tier8192-noweave-*`（含 tmp）, `5-6-report.txt`, `5-6-report-adjusted.txt`, `5-6-report-detail.txt`, `6-restore.txt`, `7-hold-removal.txt`, `7-final-state.txt`, `probe/{tier8192-noweave,tier8192-weave20,tier2048-noweave,tier2048-weave20}/`, `vars.sh`, 本文件。
