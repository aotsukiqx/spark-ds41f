# spark-eb1a 维护窗口汇报：CopyDrafter 31 + 边际 DeadRows tau + 饥饿逃逸（2026-12-13）

## 1. 结论与生产恢复状态
- **任务书核对**：`8976d58fb407dd9372d2bf4a4482d48de07118cf:experiments/2026-12-13-copy31-dead-rows-starvation/window-brief.md` sha256 `50389feca02f098efe1bc5da150ad3f6baae894aa78d62caf0e999ebd7d2a0d9`（29,553 字节），匹配。
- **生产停机 UTC 区间**：`2026-12-13T05:19:14Z` 开始停产（`05:19:21Z` 四节点 `containers=0 apps=0`）至 `2026-12-13T07:54:57Z` 生产 1201 启动就绪（`start rc=0`, `+79.9s`），总停机 2h35m36s（硬线 T+180 = `08:18:48Z`，提前 24 分钟恢复）。
- **恢复与 hold 状态**：四节点已退回 `3b6d4727775487669019d6c3d74c008cd61b75c0`（`dirty=0`），`spark-ds41f:1201`（`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`），绑定仅 `/hub:ro` 与 `/cache:rw`（无 `screen/` 覆盖）；`/health` 200、`/v1/models` 200、`doctor --live` rc=0（`configuration OK; live cluster matches with 6 warnings`）；四节点无 bench 进程。`dsv41-watchdog.service` 预检即为 `inactive`，未启停。`~/spark-hold.json` 保留且 `hold.py`（PID 1524869）心跳正常，`note` 已刷新为 `"production restored at 2026-12-13T07:54:57Z; awaiting coordinator confirmation"`，待大都督核实后撤除。
- **即停条件**：任务书第 0 节五条即停条件**均未触发**。窗口中遇到两处任务书未覆盖情况，均停手请示并严格按大都督裁定执行：
  1. `msg_655b90f1c560`：任务书 4.0/4.1/4.2 中 `scripts/sonar_determinism.py` 漏传 `--tokens 192 --long-lines 700 --wide`，导致 Control 上这 4 次以默认 400 行/无 wide 运行；裁定 Control 不重跑，自 Arm 0 起四处 `sonar_determinism.py` 补全该三参数。
  2. `msg_812d523afe09`：Arm 1 Boot 1 的 `release-eb1a` 在 `06:52:03Z` 以 `rc=1` 结束（8/9 步 exit=0，`prefill` 步被 `spark_ds41f/bench.py:206` 硬编码 5 °C headroom 热保护中止，`spark-141e` GPU 83 °C / headroom 5 °C，`thermal_slowdown_ms=0.0`，`--cool-below 0` 无法关闭）。裁定：继续 Boot 1 `single-stream`，按第 7 节预授权顺序跳过 `sampled`（因热保护中止占去时间），Boot 2 `release-eb1a` 于 `07:07:37Z`（早于 `07:18:00Z` 线）带 `--cool-below 60 --cool-timeout 60` 启动并完成全部 9/9 步（`rc=0`）。
- **未测项**：`Arm 2`（初始范围裁定跳过）；`sampled`（按裁定 `msg_812d523afe09` 及第 7 节预授权顺序跳过）；Arm 1 Boot 1 `prefill`（热保护中止，未测；仅作备注：`prefill 32768 repeat 1/3` 中断前打印 `9095 tok/s`，不计为一行）。Boot 2 `prefill` 完整测得 3/3 轮。
- **未 commit、未 push**，本地工作树干净。

## 2. 每步起止时间（UTC）与 rc（T+0 = 2026-12-13T05:18:48Z）

| 步骤 | 开始 UTC | 结束 UTC | rc | 备注 |
| --- | --- | --- | ---: | --- |
| 1 只读预检 | 05:18:48Z | 05:18:51Z | 0 | 各项与预期全符；`dsv41-watchdog.service` 为 `inactive` |
| 2.1 停 watchdog | - | - | 跳过 | 预检 `inactive` |
| 2.2 hold + 心跳 | 05:19:12Z | 05:19:14Z | 0 | `hold.py` PID 1524869 |
| 2.3 停产 | 05:19:14Z | 05:19:23Z | 0 | `in_flight=0`，`stop rc=0`，四节点 `containers=0 apps=0`（05:19:21Z） |
| 3 四节点中继 | 05:19:40Z | 05:19:45Z | 0 | 四节点 `8976d58fb407dd9372d2bf4a4482d48de07118cf` `dirty=0`，两文件 sha256 全符 |
| 4.0 Control | 05:20:01Z | 05:38:31Z | 0 | `ctrl start rc=0` (+80.3s)；det 6 次；`ctrl ss rc=0` |
| 4.1 Arm 0 | 05:41:08Z | 06:01:52Z | 0 | `arm0 start rc=0` (+88.4s)；容器内两文件 sha256 符；det 6 次；`quality rc=0`；`ss rc=0` |
| 4.2a-1 Arm 1 Boot 1 (start+env+det+quality) | 06:02:46Z | 06:20:41Z | 0 | `arm1-b1 start rc=0` (+296.1s)；7 环境变量齐；det 6 次；`quality rc=0` |
| 4.2a-2 Arm 1 Boot 1 (`release-eb1a`) | 06:20:54Z | 06:52:03Z | 1 | 8/9 步 exit=0；`prefill` 步触热保护中止（`spark-141e` GPU 83 °C / headroom 5 °C） |
| 4.2a-3 Arm 1 Boot 1 (`single-stream`) | 06:59:40Z | 07:05:51Z | 0 | `arm1 ss rc=0`；`sampled` 按裁定 `msg_812d523afe09` 跳过 |
| 4.2b Arm 1 Boot 2 (start+`release-eb1a --corpus`) | 07:05:58Z | 07:53:08Z | 0 | `arm1-b2 start rc=0` (+86.8s)；`07:07:37Z` 带 `--cool-below 60 --cool-timeout 60`；9/9 步 exit=0，`arm1-b2 rel rc=0` |
| 4.3 Arm 2 | - | - | 跳过 | 协调员范围裁定跳过 |
| 6.1 停臂 + 四节点退回 | 07:53:16Z | 07:53:26Z | 0 | 四节点 `3b6d4727775487669019d6c3d74c008cd61b75c0` `dirty=0` |
| 6.2 启动生产 1201 | 07:53:26Z | 07:54:57Z | 0 | `start rc=0` (+79.9s) |
| 6.3 恢复核对 | 07:55:34Z | 07:55:50Z | 0 | 四节点 OK、`health 200`、`models 200`、`doctor --live rc=0` |
| 6.4 刷新 hold note | 07:56:34Z | 07:56:34Z | 0 | `hold.py` 仍在跑，07:57:12Z 心跳确认保留新 note |
| 4.4 对照表 `5-tables.txt` | 07:56:34Z | 07:56:37Z | 0 | 生成于恢复之后 |

## 3. 确定性门与质量门

### 3.1 温度-0 确定性门（记录值：`18d619615e51` / `d65686498eb8` / `0a2dacdde6ff` / `12fd825767d2`）
- **Control**（6 次全部 `identical=True`，0 token/logprob diffs）：
  - `r6g_lp`（`--tokens 192 --long-lines 700 --wide`）：`reference_sha256=18d619615e51`、`long_sha256=d65686498eb8`、`reference_text_sha256=0a2dacdde6ff`、`long_text_sha256=12fd825767d2`、`identical=True`（与记录逐一相等）。
  - `r6g_txt`（`--tokens 192 --long-lines 700 --wide --no-logprobs`）：`reference_sha256=0a2dacdde6ff`、`long_sha256=12fd825767d2`、`reference_text_sha256=0a2dacdde6ff`、`long_text_sha256=12fd825767d2`、`identical=True`（与记录逐一相等）。
  - `lp1` / `lp2`（`sonar_determinism.py` 默认 400 行、无 wide）：`reference_sha256=18d619615e51`、`reference_text_sha256=0a2dacdde6ff`，长提示词哈希为 `long_sha256=547c1c1cbf91`、`long_text_sha256=9a833fcd4f46`（默认 400 行、无 wide，与记录不可比），两次一致且 `identical=True`。
  - `txt1` / `txt2`（`sonar_determinism.py --no-logprobs` 默认 400 行、无 wide）：`reference_sha256=0a2dacdde6ff`、`reference_text_sha256=0a2dacdde6ff`，长提示词哈希为 `long_sha256=9a833fcd4f46`、`long_text_sha256=9a833fcd4f46`（默认 400 行、无 wide，与记录不可比），两次一致且 `identical=True`。
- **Arm 0**（6 次全部带 `--tokens 192 --long-lines 700 --wide`，6/6 `identical=True`，0 diffs，四个哈希与记录逐一相等）：
  - `lp1`、`lp2`、`r6g_lp`：`reference_sha256=18d619615e51`、`long_sha256=d65686498eb8`、`reference_text_sha256=0a2dacdde6ff`、`long_text_sha256=12fd825767d2`、`identical=True`。
  - `txt1`、`txt2`、`r6g_txt`：`reference_sha256=0a2dacdde6ff`、`long_sha256=12fd825767d2`、`reference_text_sha256=0a2dacdde6ff`、`long_text_sha256=12fd825767d2`、`identical=True`。
- **Arm 1 Boot 1**（6 次全部带 `--tokens 192 --long-lines 700 --wide`，6/6 `identical=True`，0 diffs，四个哈希与记录逐一相等）：
  - `lp1`、`lp2`、`r6g_lp`：`reference_sha256=18d619615e51`、`long_sha256=d65686498eb8`、`reference_text_sha256=0a2dacdde6ff`、`long_text_sha256=12fd825767d2`、`identical=True`。
  - `txt1`、`txt2`、`r6g_txt`：`reference_sha256=0a2dacdde6ff`、`long_sha256=12fd825767d2`、`reference_text_sha256=0a2dacdde6ff`、`long_text_sha256=12fd825767d2`、`identical=True`。

### 3.2 质量门（`quality`）
- **Arm 0**：`ok=True`，`passed=5/5`，`errors=None`，`sha256=9fa4c641f714ddb1`（`arm0 quality rc=0`）。
- **Arm 1**：`ok=True`，`passed=5/5`，`errors=None`，`sha256=9fa4c641f714ddb1`（`arm1 quality rc=0`）。Arm 0 与 Arm 1 的 quality 输出内容摘要完全一致。
- **Arm 1 Boot 1 -> Boot 2 `model` 行为对照**：256/256 greedy 完全一致（`outputs_sha256=e2066820ee29dc88f408eebff5eef61d2f902decefb188eeac9b6f84bfb717de`），65536 teacher-forced 位置分布 100.00% 相同，KL=0.000，perplexity `1.31265 -> 1.31265 (+0.000%)`。

## 4. 核心性能指标汇总

### 4.1 对照 `manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched*` 变化百分比
- **Control `c1`（single-stream）**：paired decode `+0.08% ±0.33%`（`same`，87.547 -> 86.395）；window output tok/s `-1.14% ±3.26%`（`same`，86.753 -> 85.767）。
- **Arm 0 `c1`（single-stream）**：
  - 对 1201 记录：paired decode `+0.20% ±0.17%`（`better`，87.356 -> 87.065）；window output tok/s `+0.20% ±2.74%`（`same`，86.753 -> 86.930）。通过（在 ±1.5% 内）。
  - **Arm 0 对同日 Control `c1` 差**：paired decode `+0.20% ±0.24%`（`same`，86.395 -> 87.369）；window output tok/s `+1.36% ±3.26%`（`same`，85.767 -> 86.930）。
- **Arm 1 对 1201 记录**：
  - **`c1`（single-stream，Boot 1）**：paired decode `+0.54% ±0.47%`（`better`，87.356 -> 87.503），window output tok/s `+0.66% ±2.98%`（`same`，86.753 -> 87.323）；通过（>= -1.0%）。（注：对同日 Control paired decode `+1.42% ±0.74%` `better`，output tok/s `+1.82% ±3.45%` `same`。）
  - **`c8`（release-eb1a，双 boot）**：双 boot 合并 paired decode `+1.22% ±0.62%`（margin 1.11%，`better`；Boot 1 `+0.50% ±0.62%`，Boot 2 `+1.94% ±0.60%`，repeat `+1.07%`）；output tok/s Boot 1 `+0.55% ±1.58%`，Boot 2 `+1.71% ±1.12%`；通过（>= -1.0%）。
  - **`c16`（release-eb1a，双 boot）**：双 boot 合并 paired decode `+0.76% ±0.36%`（margin 0.52%，`better`；Boot 1 `+0.64% ±0.34%`，Boot 2 `+0.88% ±0.36%`，repeat `+0.11%`）；output tok/s Boot 1 `+0.77% ±1.00%`，Boot 2 `+0.85% ±1.02%`；通过（>= -0.5%）。
  - **`poisson`（release-eb1a，双 boot）**：paired decode Boot 1 `+3.92% ±0.60%`（`better`），Boot 2 `+3.56% ±0.56%`（`better`），repeat `-0.47% ±0.42%`；output tok/s Boot 1 `+0.02% ±19.87%`（`same`），Boot 2 `+0.02% ±19.88%`（`same`）；通过（paired decode >= +1.0%）。
  - **`prefill`（release-eb1a）**：Boot 1 **未测**（热保护中止，见备注）；Boot 2（带 `--cool-below 60 --cool-timeout 60`，3/3 轮全过）：
    - `32,768`：`+0.34% ±1.00%`（`same`，9201.750 -> 9233.144 tok/s）
    - `131,072`：`+0.43% ±0.50%`（`same`，9667.852 -> 9708.949 tok/s）
    - `262,144`：`+1.08% ±2.72%`（`same`，9574.215 -> 9677.611 tok/s）
    均在 ±2.0% 内通过（单 boot，Boot 1 未测）。
  - **`sampled`**：**未测**（按裁定 `msg_812d523afe09` 与第 7 节预授权跳过顺序跳过）。
  - **`grid`（20 shapes）**：双 boot 合并 geomean `+0.22% ±0.09%`（margin 0.38%，`same`；Boot 1 `+0.33%`，Boot 2 `+0.12%`，repeat `-0.21%`）。
  - **`stall-3 / stall-11 / stall-15`（131K prefill under decode）**：Boot 1 `-0.99% / +0.29% / +1.04%`，Boot 2 `-1.96% / +0.75% / +1.49%`，均 `same`。

### 4.2 Arm 1 两次 boot 每步 rc 与原始窗口均值

| 步 | Boot 1 (`arm1`) rc / 耗时 | Boot 1 原始均值 | Boot 2 (`arm1-again`) rc / 耗时 | Boot 2 原始均值 |
| --- | --- | --- | --- | --- |
| `model` | exit=0 / 275.4s | acceptance_length=2.367, ppl=1.31265 | exit=0 / 275.0s | acceptance_length=2.361 (`--corpus`) |
| `grid` | exit=0 / 84.3s | 20 shapes, widest CI95=0.66% | exit=0 / 84.1s | 20 shapes, widest CI95=0.70% |
| `c16` | exit=0 / 368.7s | tps_mean=277.06 (±0.76%), 7.957 step/s, 34.837 tok/step | exit=0 / 369.7s | tps_mean=277.27 (±0.78%), 7.953 step/s, 34.879 tok/step |
| `c8` | exit=0 / 366.8s | tps_mean=209.26 (±1.37%), 12.047 step/s, 17.390 tok/step | exit=0 / 365.6s | tps_mean=211.68 (±0.67%), 12.197 step/s, 17.372 tok/step |
| `poisson` | exit=0 / 365.0s | tps_mean=180.32 (±15.23%), 17.847 step/s, 11.708 tok/step | exit=0 / 365.2s | tps_mean=180.31 (±15.25%), 17.860 step/s, 11.712 tok/step |
| `stall-3` | exit=0 / 126.9s | stall=1.049s, prefill=6546.7 tok/s | exit=0 / 127.6s | stall=1.070s, prefill=6482.6 tok/s |
| `stall-11` | exit=0 / 133.5s | stall=1.172s, prefill=5859.1 tok/s | exit=0 / 133.2s | stall=1.171s, prefill=5886.0 tok/s |
| `stall-15` | exit=0 / 130.0s | stall=1.196s, prefill=6186.0 tok/s | exit=0 / 129.8s | stall=1.192s, prefill=6214.0 tok/s |
| `prefill` | 中止（总套件 rc=1） | 未测（备注：32K r1 打断前打印 9095 tok/s） | exit=0 / 445.7s | 32K: 9233.14 (±0.85%); 131K: 9708.95 (±0.56%); 262K: 9677.61 (±0.23%) |
| `single-stream c1` | exit=0 / 361.4s | tps_mean=87.32 (±2.39%), 37.450 step/s, 2.334 tok/step | 未跑（按计划仅 Boot 1 跑） | - |
| `sampled` | 未测（按裁定跳过） | - | - | - |

### 4.3 每次套件运行的四节点温度与降频记录（来自各自 `conditions.json`）

| 套件 | spark-eb1a (max_gpu / min_hdrm / slow_ms) | spark-141e | spark-a89f | spark-2fe7 | halted |
| --- | --- | --- | --- | --- | --- |
| `ctrl-ss/ctrl` | 65.0 C / 29.0 C / 0.0 | 70.0 C / 23.0 C / 0.0 | 67.0 C / 27.0 C / 0.0 | 66.0 C / 28.0 C / 0.0 | None |
| `arm0-ss/arm0` | 65.0 C / 29.0 C / 0.0 | 69.0 C / 23.0 C / 0.0 | 67.0 C / 27.0 C / 0.0 | 66.0 C / 28.0 C / 0.0 | None |
| `copy31-rel/arm1` (Boot 1) | 74.0 C / 17.0 C / 0.0 | 83.0 C / 5.0 C / 0.0 | 77.0 C / 12.0 C / 0.0 | 77.0 C / 9.0 C / 0.0 | `spark-141e: GPU at 83 C is within 5 C of its thermal slowdown limit` |
| `copy31-ss/arm1` (Boot 1) | 63.0 C / 31.0 C / 0.0 | 68.0 C / 25.0 C / 0.0 | 66.0 C / 28.0 C / 0.0 | 64.0 C / 30.0 C / 0.0 | None |
| `copy31-rel/arm1-again` (Boot 2) | 71.0 C / 19.0 C / 0.0 | 78.0 C / 10.0 C / 0.0 | 74.0 C / 15.0 C / 0.0 | 73.0 C / 13.0 C / 0.0 | None |

（`arm0-quality` / `arm1-quality` GPU max 均 59–63 °C，min headroom 31–36 °C，thermal_slowdown_ms 均 0.0。）

### 4.4 Arm 1 Boot 2 冷却等待记录（`--cool-below 60 --cool-timeout 60`）
（注：`bench --suite` 路径下 `conditions.json` 仅存套件前 `cooling` 字段，步间/prefill 轮间冷却由 `sonar.py` 实时打印于 `4-arm1-b2.txt`，共 17 次等待，累计 716.8 s）：
1. pre-suite（`model` 前）：5.0 s（141e 60.8 -> 59.8 °C，达标）
2. `step:grid` 前：60.1 s（超时继续；141e 70.6 -> 60.8 °C）
3. `step:c16` 前：50.1 s（141e 84.2 -> 59.8 °C，达标）
4. `step:c8` 前：60.1 s（超时继续；141e 82.0 -> 61.8 °C）
5. `step:poisson` 前：60.1 s（超时继续；141e 81.0 -> 60.8 °C）
6. `step:stall-3` 前：60.2 s（超时继续；141e 80.5 -> 60.8 °C，a89f 60.1 °C）
7. `step:stall-11` 前：60.2 s（超时继续；141e 84.1 -> 60.8 °C）
8. `step:stall-15` 前：60.2 s（超时继续；141e 84.0 -> 60.8 °C）
9. `prefill:32768:r1` 前：60.2 s（超时继续；141e 84.5 -> 60.9 °C）
10. `prefill:131072:r1` 前：40.1 s（141e 78.0 -> 59.8 °C，达标）
11. `prefill:262144:r1` 前：35.1 s（141e 82.6 -> 59.8 °C，达标）
12. `prefill:32768:r2` 前：45.1 s（141e 84.4 -> 59.8 °C，达标）
13. `prefill:131072:r2` 前：10.0 s（141e 78.4 -> 59.8 °C，达标）
14. `prefill:262144:r2` 前：30.1 s（141e 82.3 -> 59.8 °C，达标）
15. `prefill:32768:r3` 前：40.1 s（141e 83.5 -> 59.8 °C，达标）
16. `prefill:131072:r3` 前：10.0 s（141e 78.2 -> 59.8 °C，达标）
17. `prefill:262144:r3` 前：30.1 s（141e 82.4 -> 59.8 °C，达标）

## 5. 回执路径
- 本机 `/Users/colin/rt1213w/`：`1-precheck.txt`、`2-watchdog.txt`、`2-hold.txt`、`2-stop.txt`、`3-relay.txt`、`4-control.txt`、`4-arm0.txt`、`4-arm1-b1.txt`、`4-arm1-b2.txt`、`5-tables.txt`、`6-restore.txt`、`7-verify.txt`、`window-report.md`（均保留）。
- head `spark-eb1a:~/rt1213w/`：`hold.py`、`hb.log`、`det-ctrl/`、`det-arm0/`、`det-arm1/`、`arm0-quality/`、`arm1-quality/`、`suites/{ctrl-ss,arm0-ss,copy31-rel,copy31-ss}/`（均保留未删）。

## 6. 恢复核对与 `doctor --live` 完整输出（`7-verify.txt`）

```text
2026-12-13T07:55:34Z
== spark-eb1a 3b6d4727775487669019d6c3d74c008cd61b75c0 match=OK dirty=0
image spark-ds41f:1201 sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f
bind /home/colin/nvmodels:/hub:ro /home/colin/nvmodels/spark-ds41f/cache:/cache:rw 
ps spark-ds41f spark-ds41f:1201 Up About a minute
== spark-141e 3b6d4727775487669019d6c3d74c008cd61b75c0 match=OK dirty=0
image spark-ds41f:1201 sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f
bind /home/colin/nvmodels:/hub:ro /home/colin/nvmodels/spark-ds41f/cache:/cache:rw 
ps spark-ds41f spark-ds41f:1201 Up About a minute
== spark-a89f 3b6d4727775487669019d6c3d74c008cd61b75c0 match=OK dirty=0
image spark-ds41f:1201 sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f
bind /home/colin/nvmodels:/hub:ro /home/colin/nvmodels/spark-ds41f/cache:/cache:rw 
ps spark-ds41f spark-ds41f:1201 Up About a minute
== spark-2fe7 3b6d4727775487669019d6c3d74c008cd61b75c0 match=OK dirty=0
image spark-ds41f:1201 sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f
bind /home/colin/nvmodels:/hub:ro /home/colin/nvmodels/spark-ds41f/cache:/cache:rw 
ps spark-ds41f spark-ds41f:1201 Up About a minute
health 200
models 200
WARN: recommend: install 64kb page kernel (spark-eb1a, spark-141e, spark-a89f, spark-2fe7) -> run: sudo scripts/install-64k-kernel
WARN: recommend: install memory-saver (spark-eb1a, spark-141e, spark-a89f, spark-2fe7) -> run: scripts/install-memory-saver
WARN: recommend: management port off wireless (spark-eb1a, spark-141e, spark-a89f, spark-2fe7) -> run: sudo nmcli radio wifi off
WARN: recommend: install fan-control (spark-eb1a, spark-141e, spark-a89f, spark-2fe7) -> run: scripts/install-fan-control
WARN: recommend: disable idle desktop services and boot splash (spark-eb1a, spark-141e, spark-a89f, spark-2fe7) -> run: scripts/host-recovery apply
WARN: recommend: defragment model weight shards (spark-eb1a) -> run: bin/spark doctor --fragmentation-commands
configuration OK; live cluster matches with 6 warnings
doctor rc=0
spark-eb1a no bench process
spark-141e no bench process
spark-a89f no bench process
spark-2fe7 no bench process
```

## 7. `5-tables.txt` 完整对照表

```text
arm0: ok=True passed=5/5 errors=None sha256=9fa4c641f714ddb1
arm1: ok=True passed=5/5 errors=None sha256=9fa4c641f714ddb1

rows a step (window means; survival = accepted at k a draft, coverage = verified at k a draft)
step     arm                                                                tokens requests   rows  yield  wasted  by position (survival/coverage)
c1       ctrl                                                                2.405     0.98   3.53  0.681    1.13  0:0.679/1.000 1:0.389/0.749 2:0.207/0.452 3:0.112/0.255 4:0.066/0.147 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 [cond/yield 0:0.679/0.679 1:0.573/0.519 2:0.532/0.458 3:0.543/0.441 4:0.589/0.450]
c1       2026-12-01-spark-ds41f-1201-tp4-switched-single-stream (recorded)   2.404     0.98   3.53  0.681    1.13  0:0.679/1.000 1:0.389/0.750 2:0.207/0.453 3:0.112/0.254 4:0.066/0.146 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 [cond/yield 0:0.679/0.679 1:0.573/0.519 2:0.532/0.457 3:0.540/0.440 4:0.589/0.451]

######## 2026-12-01-spark-ds41f-1201-tp4-switched-single-stream (recorded) -> ctrl
suite single-stream (7c59b27e8503): cand -> ctrl

== c1
metric                         cand         ctrl   change    ±95%  verdict
output tok/s                 86.753       85.767   -1.14%   3.26%  same
decode tok/s, paired         87.547       86.395   +0.08%   0.33%  same
engine steps/s               36.103       35.677   -1.18%   1.94%  same
output tokens/step            2.404        2.405   +0.04%   3.98%  same
accepted/draft                1.453        1.454   +0.07%   6.51%  same
TTFT p50 s                    0.112        0.113   +0.63%          same (no interval)
TTFT p99 s                    0.133        0.134   +1.11%          same (no interval)
TTFT, paired                  0.112        0.113   +0.43%   0.48%  same
TPOT p50 ms                  11.398       11.419   +0.18%          same (no interval)
TPOT p99 ms                  13.878       13.998   +0.87%          same (no interval)
per-user tok/s p50           87.735       87.411   -0.37%          same (no interval)
paired: 100 requests in both windows, each the same prompt on both builds; 92 streamed in as many chunks on both
speculative log-tps: total -1.14% (1+tau +0.04%, steps/s -1.18%, reqs/step -0.00%; rows/step -0.01%, row yield +0.05%)

rows a step (window means; survival = accepted at k a draft, coverage = verified at k a draft)
step     arm                                                                tokens requests   rows  yield  wasted  by position (survival/coverage)
c1       arm0                                                                2.405     0.98   3.53  0.681    1.13  0:0.679/1.000 1:0.390/0.751 2:0.207/0.451 3:0.112/0.257 4:0.067/0.147 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 [cond/yield 0:0.679/0.679 1:0.574/0.519 2:0.531/0.460 3:0.543/0.437 4:0.592/0.452]
c1       2026-12-01-spark-ds41f-1201-tp4-switched-single-stream (recorded)   2.404     0.98   3.53  0.681    1.13  0:0.679/1.000 1:0.389/0.750 2:0.207/0.453 3:0.112/0.254 4:0.066/0.146 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 [cond/yield 0:0.679/0.679 1:0.573/0.519 2:0.532/0.457 3:0.540/0.440 4:0.589/0.451]

######## 2026-12-01-spark-ds41f-1201-tp4-switched-single-stream (recorded) -> arm0
suite single-stream (7c59b27e8503): cand -> arm0

== c1
metric                         cand         arm0   change    ±95%  verdict
output tok/s                 86.753       86.930   +0.20%   2.74%  same
decode tok/s, paired         87.356       87.065   +0.20%   0.17%  better
engine steps/s               36.103       36.163   +0.17%   1.33%  same
output tokens/step            2.404        2.405   +0.04%   3.88%  same
accepted/draft                1.453        1.455   +0.15%   6.37%  same
TTFT p50 s                    0.112        0.112   -0.41%          same (no interval)
TTFT p99 s                    0.133        0.133   +0.02%          same (no interval)
TTFT, paired                  0.112        0.112   +0.00%   0.33%  same
TPOT p50 ms                  11.398       11.379   -0.17%          same (no interval)
TPOT p99 ms                  13.878       13.795   -0.60%          same (no interval)
per-user tok/s p50           87.735       87.673   -0.07%          same (no interval)
paired: 101 requests in both windows, each the same prompt on both builds; 82 streamed in as many chunks on both
speculative log-tps: total +0.21% (1+tau +0.09%, steps/s +0.17%, reqs/step -0.04%; rows/step +0.03%, row yield +0.02%)
verdicts: 2026-12-01-spark-ds41f-1201-tp4-switched (recorded) -> arm1, against the run's own repeat (arm1 -> arm1-again)
metric                                 change    ±95%   repeat   floor  margin  verdict
grid: decode geometric mean (20)       +0.22%   0.09%   -0.21%   0.37%   0.38%  same (both candidate boots; recorded A/A floor)
c16: decode tok/s, paired              +0.76%   0.36%   +0.11%   0.37%   0.52%  better (both candidate boots; window tok/s +0.77% ±1.00%)
c16: output tok/s                      +0.77%   1.00%   +0.08%       -   1.08%  same
c8: decode tok/s, paired               +1.22%   0.62%   +1.07%   0.93%   1.11%  better (both candidate boots; window tok/s +0.55% ±1.58%)
c8: output tok/s                       +0.55%   1.58%   +1.15%       -   2.73%  same
poisson: output tok/s                  +0.02%  19.87%   -0.01%       -  19.88%  same
stall-3: prefill 131,072 tok/s under decode   -0.99%   4.84%   -0.98%       -   5.81%  same
stall-11: prefill 131,072 tok/s under decode   +0.29%   2.91%   +0.46%       -   3.37%  same
stall-15: prefill 131,072 tok/s under decode   +1.04%   5.76%   +0.45%       -   6.22%  same
floors (tp4-switched, release-eb1a): grid default 0.43%; c16 default 0.43%; c8 default 0.39%; the recorded defaults
paired rows: margin = ±95% (over requests) and floor in quadrature, where floor is the boot term of the boots averaged, each boot bounded by the recorded A/A bound or its repeat when larger (the grid's geometric mean likewise when it has a recorded floor); other rows: ±95% + |repeat|

rows a step (window means; survival = accepted at k a draft, coverage = verified at k a draft)
step     arm                                                  tokens requests   rows  yield  wasted  by position (survival/coverage)
c16      arm1                                                 34.837    14.14  45.01  0.774   10.17  0:0.736/1.000 1:0.386/0.610 2:0.190/0.320 3:0.097/0.161 4:0.055/0.092 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 16:0.000/0.000 17:0.000/0.000 18:0.000/0.000 19:0.000/0.000 20:0.000/0.000 21:0.000/0.000 22:0.000/0.000 23:0.000/0.000 24:0.000/0.000 25:0.000/0.000 26:0.000/0.000 27:0.000/0.000 28:0.000/0.000 29:0.000/0.000 30:0.000/0.000 [cond/yield 0:0.736/0.736 1:0.525/0.633 2:0.493/0.594 3:0.507/0.598 4:0.572/0.599]
c16      2026-12-01-spark-ds41f-1201-tp4-switched (recorded)  35.502    14.56  47.35  0.750   11.85  0:0.715/1.000 1:0.382/0.642 2:0.190/0.342 3:0.096/0.172 4:0.055/0.096 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 [cond/yield 0:0.715/0.715 1:0.534/0.595 2:0.498/0.556 3:0.507/0.559 4:0.573/0.575]
c16      arm1-again                                           34.879    14.16  45.04  0.774   10.16  0:0.737/1.000 1:0.388/0.611 2:0.190/0.319 3:0.095/0.160 4:0.055/0.092 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 16:0.000/0.000 17:0.000/0.000 18:0.000/0.000 19:0.000/0.000 20:0.000/0.000 21:0.000/0.000 22:0.000/0.000 23:0.000/0.000 24:0.000/0.000 25:0.000/0.000 26:0.000/0.000 27:0.000/0.000 28:0.000/0.000 29:0.000/0.000 30:0.000/0.000 [cond/yield 0:0.737/0.737 1:0.526/0.635 2:0.490/0.595 3:0.499/0.591 4:0.584/0.602]
c8       arm1                                                 17.390     7.12  22.54  0.771    5.15  0:0.730/1.000 1:0.381/0.605 2:0.183/0.310 3:0.095/0.160 4:0.053/0.089 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 16:0.000/0.000 17:0.000/0.000 18:0.000/0.000 19:0.000/0.000 20:0.000/0.000 21:0.000/0.000 22:0.000/0.000 23:0.000/0.000 24:0.000/0.000 25:0.000/0.000 26:0.000/0.000 27:0.000/0.000 28:0.000/0.000 29:0.000/0.000 30:0.000/0.000 [cond/yield 0:0.730/0.730 1:0.522/0.629 2:0.480/0.591 3:0.517/0.592 4:0.559/0.594]
c8       2026-12-01-spark-ds41f-1201-tp4-switched (recorded)  17.900     7.44  24.74  0.724    6.84  0:0.695/1.000 1:0.379/0.676 2:0.188/0.365 3:0.094/0.187 4:0.051/0.098 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 [cond/yield 0:0.695/0.695 1:0.545/0.560 2:0.497/0.515 3:0.501/0.505 4:0.542/0.521]
c8       arm1-again                                           17.372     7.10  22.47  0.773    5.10  0:0.733/1.000 1:0.383/0.606 2:0.186/0.312 3:0.094/0.160 4:0.052/0.087 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 16:0.000/0.000 17:0.000/0.000 18:0.000/0.000 19:0.000/0.000 20:0.000/0.000 21:0.000/0.000 22:0.000/0.000 23:0.000/0.000 24:0.000/0.000 25:0.000/0.000 26:0.000/0.000 27:0.000/0.000 28:0.000/0.000 29:0.000/0.000 30:0.000/0.000 [cond/yield 0:0.733/0.733 1:0.522/0.632 2:0.485/0.596 3:0.506/0.588 4:0.549/0.591]
poisson  arm1                                                 11.708     4.78  15.13  0.774    3.42  0:0.732/1.000 1:0.387/0.612 2:0.186/0.311 3:0.095/0.159 4:0.051/0.085 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 16:0.000/0.000 17:0.000/0.000 18:0.000/0.000 19:0.000/0.000 20:0.000/0.000 21:0.000/0.000 22:0.000/0.000 23:0.000/0.000 24:0.000/0.000 25:0.000/0.000 26:0.000/0.000 27:0.000/0.000 28:0.000/0.000 29:0.000/0.000 30:0.000/0.000 [cond/yield 0:0.732/0.732 1:0.529/0.632 2:0.481/0.598 3:0.509/0.597 4:0.543/0.604]
poisson  2026-12-01-spark-ds41f-1201-tp4-switched (recorded)  12.620     5.22  17.58  0.718    4.96  0:0.695/1.000 1:0.383/0.695 2:0.191/0.379 3:0.096/0.193 4:0.053/0.102 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 [cond/yield 0:0.695/0.695 1:0.551/0.551 2:0.498/0.503 3:0.506/0.501 4:0.554/0.524]
poisson  arm1-again                                           11.712     4.81  15.14  0.773    3.43  0:0.731/1.000 1:0.379/0.603 2:0.183/0.307 3:0.094/0.158 4:0.050/0.082 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 16:0.000/0.000 17:0.000/0.000 18:0.000/0.000 19:0.000/0.000 20:0.000/0.000 21:0.000/0.000 22:0.000/0.000 23:0.000/0.000 24:0.000/0.000 25:0.000/0.000 26:0.000/0.000 27:0.000/0.000 28:0.000/0.000 29:0.000/0.000 30:0.000/0.000 [cond/yield 0:0.731/0.731 1:0.519/0.628 2:0.483/0.597 3:0.511/0.593 4:0.535/0.611]

######## 2026-12-01-spark-ds41f-1201-tp4-switched (recorded) -> arm1
suite release-eb1a (4dd968266ceb): 1201-8192 -> arm1

== model
skipped: not kept: /home/colin/nvmodels/spark-ds41f/manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched/model.json.gz

== grid
metric                        1201-8192         arm1   change    ±95%  verdict
decode 1x2 rows @4K              13.582       13.606   +0.18%   0.28%  same
decode 4x8 rows @4K              15.470       15.513   +0.27%   0.19%  worse
decode 8x16 rows @4K             17.478       17.626   +0.85%   0.44%  worse
decode 16x32 rows @4K            23.760       23.718   -0.18%   0.64%  same
decode 1x3 rows @4K              13.867       13.829   -0.27%   0.56%  same
decode 4x12 rows @4K             16.255       16.177   -0.48%   0.52%  same
decode 8x24 rows @4K             20.093       20.355   +1.31%   0.40%  worse
decode 16x48 rows @4K            28.145       28.266   +0.43%   0.69%  same
decode 1x6 rows @4K              14.882       14.779   -0.69%   1.08%  same
decode 2x12 rows @4K             16.333       16.473   +0.86%   1.32%  same
decode 4x24 rows @4K             19.564       19.632   +0.35%   0.13%  worse
decode 8x48 rows @4K             26.786       26.899   +0.42%   0.36%  worse
decode 12x72 rows @4K            36.138       36.377   +0.66%   0.39%  worse
decode 16x96 rows @4K            40.929       41.149   +0.54%   0.45%  worse
decode 1x3 rows @64K             13.816       13.907   +0.66%   0.54%  worse
decode 8x24 rows @64K            20.078       20.174   +0.48%   0.13%  worse
decode 16x48 rows @64K           28.038       28.051   +0.04%   0.63%  same
decode 1x3 rows @256K            13.809       14.001   +1.39%   0.68%  worse
decode 8x24 rows @256K           20.075       20.156   +0.41%   0.11%  worse
decode 1x3 rows @692K            14.000       13.907   -0.66%   0.83%  same
decode geometric mean (20)                             +0.33%   0.09%  worse
intervals hold for all 20 shapes at once (95%, Bonferroni); slow outliers (median + 5 MAD) dropped first: 486

== c16
metric                    1201-8192         arm1   change    ±95%  verdict
output tok/s                274.937      277.060   +0.77%   1.00%  same
decode tok/s, paired         17.146       17.074   +0.64%   0.34%  better
engine steps/s                7.747        7.957   +2.71%   1.75%  better
output tokens/step           35.502       34.837   -1.87%   2.37%  same
accepted/draft                1.438        1.464   +1.78%   4.68%  same
TTFT p50 s                    0.413        0.400   -3.31%          better (no interval)
TTFT p99 s                    0.465        0.447   -3.87%          better (no interval)
TTFT, paired                  0.414        0.400   -3.19%   0.55%  better
TPOT p50 ms                  57.949       57.797   -0.26%          same (no interval)
TPOT p99 ms                  75.867       75.011   -1.13%          same (no interval)
per-user tok/s p50           17.199       17.270   +0.41%          same (no interval)
paired: 321 requests in both windows, each the same prompt on both builds; 41 streamed in as many chunks on both
speculative log-tps: total +0.79% (1+tau +1.05%, steps/s +2.71%, reqs/step -2.89%; rows/step -4.94%, row yield +3.23%)

== c8
metric                    1201-8192         arm1   change    ±95%  verdict
output tok/s                208.120      209.263   +0.55%   1.58%  same
decode tok/s, paired         26.013       26.415   +0.50%   0.62%  same
engine steps/s               11.633       12.047   +3.55%   2.67%  better
output tokens/step           17.900       17.390   -2.85%   3.41%  same
accepted/draft                1.407        1.441   +2.41%   6.53%  same
TTFT p50 s                    0.282        0.269   -4.62%          better (no interval)
TTFT p99 s                    0.341        0.327   -4.27%          better (no interval)
TTFT, paired                  0.282        0.269   -4.16%   1.34%  better
TPOT p50 ms                  38.051       37.334   -1.89%          same (no interval)
TPOT p99 ms                  50.993       50.901   -0.18%          same (no interval)
per-user tok/s p50           26.271       26.678   +1.55%          same (no interval)
paired: 241 requests in both windows, each the same prompt on both builds; 23 streamed in as many chunks on both
speculative log-tps: total +0.60% (1+tau +1.41%, steps/s +3.55%, reqs/step -4.20%; rows/step -8.88%, row yield +6.62%)

== poisson
metric                    1201-8192         arm1   change    ±95%  verdict
output tok/s                180.280      180.323   +0.02%  19.87%  same
decode tok/s, paired         31.853       33.267   +3.92%   0.60%  better
engine steps/s               16.430       17.847   +8.62%  24.87%  same
output tokens/step           12.620       11.708   -7.23%  56.79%  same
accepted/draft                1.418        1.450   +2.25%   7.53%  same
TTFT p50 s                    0.250        0.232   -7.19%          better (no interval)
TTFT p99 s                    4.842        4.694   -3.06%          better (no interval)
TTFT, paired                  0.250        0.232   -7.45%   2.46%  better
TPOT p50 ms                  31.052       29.848   -3.88%          better (no interval)
TPOT p99 ms                  69.549       68.113   -2.07%          same (no interval)
per-user tok/s p50           31.989       33.346   +4.25%          better (no interval)
goodput req/s                 0.677        0.683   +0.99%          same (no interval)
paired: 212 requests in both windows, each the same prompt on both builds; 19 streamed in as many chunks on both
speculative log-tps: total +0.77% (1+tau +1.32%, steps/s +8.62%, reqs/step -8.43%; rows/step -13.90%, row yield +7.76%)

== stall-3
metric                                                       1201-8192         arm1   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.052        1.049   -0.26%   7.61%  same
decode step p99 during 131,072 prefill (s)                       1.048        1.046   -0.16%   7.28%  same
decode step mean during 131,072 prefill (s)                      0.382        0.371   -2.94%   9.43%  same
decode before 131,072 prefill's first chunk (s)                  0.122        0.000 -100.00%  71.18%  better
decode step p90 during 131,072 prefill (s)                       0.994        0.998   +0.33%   1.11%  same
share of decode steps a chunk held during 131,072 prefill        0.416        0.447   +7.46%   9.17%  same
prefill 131,072 tok/s under decode                            6611.893     6546.682   -0.99%   4.84%  same
short request TTFT p50 during 131,072 prefill (s)                0.906        0.898   -0.91%  27.76%  same
short request TTFT max during 131,072 prefill (s)                1.350        1.313   -2.79%  17.80%  same

== stall-11
metric                                                       1201-8192         arm1   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.172        1.172   -0.06%   0.87%  same
decode step p99 during 131,072 prefill (s)                       1.064        1.068   +0.37%   4.95%  same
decode step mean during 131,072 prefill (s)                      0.429        0.428   -0.15%   5.16%  same
decode before 131,072 prefill's first chunk (s)                  0.150        0.127  -15.70%  65.46%  same
decode step p90 during 131,072 prefill (s)                       1.037        1.038   +0.14%   0.43%  same
share of decode steps a chunk held during 131,072 prefill        0.413        0.411   -0.35%   2.94%  same
prefill 131,072 tok/s under decode                            5842.004     5859.132   +0.29%   2.91%  same
short request TTFT p50 during 131,072 prefill (s)                0.823        0.788   -4.18%  31.75%  same
short request TTFT max during 131,072 prefill (s)                1.021        0.993   -2.67%  12.57%  same

== stall-15
metric                                                       1201-8192         arm1   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.205        1.196   -0.77%   4.20%  same
decode step p99 during 131,072 prefill (s)                       1.067        1.067   -0.00%   4.31%  same
decode step mean during 131,072 prefill (s)                      0.446        0.450   +1.02%   5.93%  same
decode before 131,072 prefill's first chunk (s)                  0.070        0.130  +87.18% 178.23%  same
decode step p90 during 131,072 prefill (s)                       1.035        1.038   +0.23%   0.75%  same
share of decode steps a chunk held during 131,072 prefill        0.350        0.354   +1.20%   2.43%  same
prefill 131,072 tok/s under decode                            6122.441     6186.001   +1.04%   5.76%  same

######## 2026-12-01-spark-ds41f-1201-tp4-switched (recorded) -> arm1-again
suite release-eb1a (4dd968266ceb): 1201-8192 -> arm1-again

== model
skipped: not kept: /home/colin/nvmodels/spark-ds41f/manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched/model.json.gz

== grid
metric                        1201-8192   arm1-again   change    ±95%  verdict
decode 1x2 rows @4K              13.582       13.609   +0.20%   0.34%  same
decode 4x8 rows @4K              15.470       15.563   +0.60%   0.37%  worse
decode 8x16 rows @4K             17.478       17.482   +0.02%   0.21%  same
decode 16x32 rows @4K            23.760       23.709   -0.21%   0.77%  same
decode 1x3 rows @4K              13.867       13.848   -0.14%   0.63%  same
decode 4x12 rows @4K             16.255       16.392   +0.84%   0.85%  same
decode 8x24 rows @4K             20.093       20.079   -0.07%   0.24%  same
decode 16x48 rows @4K            28.145       28.155   +0.04%   0.79%  same
decode 1x6 rows @4K              14.882       14.862   -0.13%   1.15%  same
decode 2x12 rows @4K             16.333       16.390   +0.34%   1.27%  same
decode 4x24 rows @4K             19.564       19.546   -0.09%   0.16%  same
decode 8x48 rows @4K             26.786       26.796   +0.04%   0.36%  same
decode 12x72 rows @4K            36.138       36.227   +0.25%   0.44%  same
decode 16x96 rows @4K            40.929       40.986   +0.14%   0.48%  same
decode 1x3 rows @64K             13.816       13.971   +1.12%   0.68%  worse
decode 8x24 rows @64K            20.078       20.072   -0.03%   0.13%  same
decode 16x48 rows @64K           28.038       27.968   -0.25%   0.63%  same
decode 1x3 rows @256K            13.809       13.818   +0.06%   0.34%  same
decode 8x24 rows @256K           20.075       20.064   -0.06%   0.17%  same
decode 1x3 rows @692K            14.000       13.960   -0.29%   0.98%  same
decode geometric mean (20)                             +0.12%   0.09%  worse
intervals hold for all 20 shapes at once (95%, Bonferroni); slow outliers (median + 5 MAD) dropped first: 507

== c16
metric                    1201-8192   arm1-again   change    ±95%  verdict
output tok/s                274.937      277.270   +0.85%   1.02%  same
decode tok/s, paired         17.146       17.114   +0.88%   0.36%  better
engine steps/s                7.747        7.953   +2.67%   1.76%  better
output tokens/step           35.502       34.879   -1.76%   2.40%  same
accepted/draft                1.438        1.464   +1.77%   4.60%  same
TTFT p50 s                    0.413        0.402   -2.84%          same (no interval)
TTFT p99 s                    0.465        0.455   -2.22%          same (no interval)
TTFT, paired                  0.414        0.402   -2.85%   0.88%  better
TPOT p50 ms                  57.949       58.002   +0.09%          same (no interval)
TPOT p99 ms                  75.867       75.260   -0.80%          same (no interval)
per-user tok/s p50           17.199       17.241   +0.24%          same (no interval)
paired: 321 requests in both windows, each the same prompt on both builds; 51 streamed in as many chunks on both
speculative log-tps: total +0.86% (1+tau +1.04%, steps/s +2.67%, reqs/step -2.77%; rows/step -4.87%, row yield +3.28%)

== c8
metric                    1201-8192   arm1-again   change    ±95%  verdict
output tok/s                208.120      211.677   +1.71%   1.12%  better
decode tok/s, paired         25.998       26.529   +1.94%   0.60%  better
engine steps/s               11.633       12.197   +4.84%   2.60%  better
output tokens/step           17.900       17.372   -2.95%   3.13%  same
accepted/draft                1.407        1.446   +2.82%   6.07%  same
TTFT p50 s                    0.282        0.266   -5.59%          better (no interval)
TTFT p99 s                    0.341        0.322   -5.60%          better (no interval)
TTFT, paired                  0.282        0.266   -6.04%   1.57%  better
TPOT p50 ms                  38.051       37.288   -2.01%          same (no interval)
TPOT p99 ms                  50.993       49.832   -2.28%          same (no interval)
per-user tok/s p50           26.271       26.818   +2.08%          same (no interval)
paired: 242 requests in both windows, each the same prompt on both builds; 21 streamed in as many chunks on both
speculative log-tps: total +1.75% (1+tau +1.65%, steps/s +4.84%, reqs/step -4.52%; rows/step -9.17%, row yield +6.85%)

== poisson
metric                    1201-8192   arm1-again   change    ±95%  verdict
output tok/s                180.280      180.310   +0.02%  19.88%  same
decode tok/s, paired         31.853       33.005   +3.56%   0.56%  better
engine steps/s               16.430       17.860   +8.70%  25.03%  same
output tokens/step           12.620       11.712   -7.19%  56.78%  same
accepted/draft                1.418        1.436   +1.26%   7.59%  same
TTFT p50 s                    0.250        0.225   -9.86%          better (no interval)
TTFT p99 s                    4.842        4.924   +1.71%          same (no interval)
TTFT, paired                  0.250        0.226   -7.04%   3.34%  better
TPOT p50 ms                  31.052       29.983   -3.45%          better (no interval)
TPOT p99 ms                  69.549       68.804   -1.07%          same (no interval)
per-user tok/s p50           31.989       33.307   +4.12%          better (no interval)
goodput req/s                 0.677        0.677   +0.00%          same (no interval)
paired: 212 requests in both windows, each the same prompt on both builds; 12 streamed in as many chunks on both
speculative log-tps: total +0.88% (1+tau +0.74%, steps/s +8.70%, reqs/step -7.87%; rows/step -13.84%, row yield +7.72%)

== stall-3
metric                                                       1201-8192   arm1-again   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.052        1.070   +1.77%  10.70%  same
decode step p99 during 131,072 prefill (s)                       1.048        1.070   +2.09%  10.72%  same
decode step mean during 131,072 prefill (s)                      0.382        0.374   -2.09%   9.53%  same
decode before 131,072 prefill's first chunk (s)                  0.122        0.000 -100.00%  71.18%  better
decode step p90 during 131,072 prefill (s)                       0.994        1.001   +0.72%   5.15%  same
share of decode steps a chunk held during 131,072 prefill        0.416        0.452   +8.73%   9.95%  same
prefill 131,072 tok/s under decode                            6611.893     6482.553   -1.96%   9.70%  same
short request TTFT p50 during 131,072 prefill (s)                0.906        0.882   -2.67%  24.06%  same
short request TTFT max during 131,072 prefill (s)                1.350        1.344   -0.50%  15.42%  same

== stall-11
metric                                                       1201-8192   arm1-again   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.172        1.171   -0.12%   1.13%  same
decode step p99 during 131,072 prefill (s)                       1.064        1.063   -0.13%   5.51%  same
decode step mean during 131,072 prefill (s)                      0.429        0.423   -1.21%   5.27%  same
decode before 131,072 prefill's first chunk (s)                  0.150        0.124  -17.76%  79.53%  same
decode step p90 during 131,072 prefill (s)                       1.037        1.030   -0.68%   0.22%  better
share of decode steps a chunk held during 131,072 prefill        0.413        0.409   -0.88%   2.98%  same
prefill 131,072 tok/s under decode                            5842.004     5885.964   +0.75%   2.80%  same
short request TTFT p50 during 131,072 prefill (s)                0.823        0.730  -11.27%  30.93%  same
short request TTFT max during 131,072 prefill (s)                1.021        0.969   -5.10%  14.36%  same

== stall-15
metric                                                       1201-8192   arm1-again   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.205        1.192   -1.05%   2.67%  same
decode step p99 during 131,072 prefill (s)                       1.067        1.059   -0.83%   4.45%  same
decode step mean during 131,072 prefill (s)                      0.446        0.447   +0.16%   7.06%  same
decode before 131,072 prefill's first chunk (s)                  0.070        0.127  +82.67% 183.86%  same
decode step p90 during 131,072 prefill (s)                       1.035        1.033   -0.18%   0.74%  same
share of decode steps a chunk held during 131,072 prefill        0.350        0.349   -0.17%   2.49%  same
prefill 131,072 tok/s under decode                            6122.441     6213.952   +1.49%   5.60%  same

== prefill
metric                    1201-8192   arm1-again   change    ±95%  verdict
prefill 32,768 tok/s       9201.750     9233.144   +0.34%   1.00%  same
prefill 131,072 tok/s      9667.852     9708.949   +0.43%   0.50%  same
prefill 262,144 tok/s      9574.215     9677.611   +1.08%   2.72%  same

######## arm1 -> arm1-again
suite release-eb1a (4dd968266ceb): arm1 -> arm1-again

== model
model behaviour: arm1 -> arm1-again
  greedy responses identical: 256/256
  acceptance_length           2.367 ->    2.361  -0.27%
  verified_per_draft          2.105 ->    2.079  -1.25%
  accepted_per_verified       0.649 ->    0.655  +0.79%
  acceptance by draft position: 0: 0.715->0.717, 1: 0.608->0.608, 2: 0.577->0.585, 3: 0.565->0.587, 4: 0.553->0.571
  teacher-forced over 65536 positions in 256 sequences
    identical distributions 100.00%, top-1 agreement 100.000%
    KL mean 0.000e+00 (±0.0e+00 over sequences), p99 0.000e+00, max 0.000e+00 nats
    given-token log-probability change mean +0.00e+00, mean |change| 0.00e+00, max 0.00e+00
    perplexity 1.31265 -> 1.31265 (+0.000%)

== grid
metric                             arm1   arm1-again   change    ±95%  verdict
decode 1x2 rows @4K              13.606       13.609   +0.02%   0.28%  same
decode 4x8 rows @4K              15.513       15.563   +0.32%   0.36%  same
decode 8x16 rows @4K             17.626       17.482   -0.82%   0.46%  better
decode 16x32 rows @4K            23.718       23.709   -0.04%   0.71%  same
decode 1x3 rows @4K              13.829       13.848   +0.14%   0.47%  same
decode 4x12 rows @4K             16.177       16.392   +1.33%   0.76%  worse
decode 8x24 rows @4K             20.355       20.079   -1.35%   0.42%  better
decode 16x48 rows @4K            28.266       28.155   -0.39%   0.78%  same
decode 1x6 rows @4K              14.779       14.862   +0.56%   1.06%  same
decode 2x12 rows @4K             16.473       16.390   -0.51%   1.25%  same
decode 4x24 rows @4K             19.632       19.546   -0.44%   0.16%  better
decode 8x48 rows @4K             26.899       26.796   -0.38%   0.40%  same
decode 12x72 rows @4K            36.377       36.227   -0.41%   0.41%  same
decode 16x96 rows @4K            41.149       40.986   -0.40%   0.45%  same
decode 1x3 rows @64K             13.907       13.971   +0.46%   0.76%  same
decode 8x24 rows @64K            20.174       20.072   -0.51%   0.14%  better
decode 16x48 rows @64K           28.051       27.968   -0.29%   0.55%  same
decode 1x3 rows @256K            14.001       13.818   -1.31%   0.68%  better
decode 8x24 rows @256K           20.156       20.064   -0.46%   0.18%  better
decode 1x3 rows @692K            13.907       13.960   +0.38%   0.76%  same
decode geometric mean (20)                             -0.21%   0.09%  better
intervals hold for all 20 shapes at once (95%, Bonferroni); slow outliers (median + 5 MAD) dropped first: 445

== c16
metric                         arm1   arm1-again   change    ±95%  verdict
output tok/s                277.060      277.270   +0.08%   1.01%  same
decode tok/s, paired         17.179       17.176   +0.11%   0.22%  same
engine steps/s                7.957        7.953   -0.04%   1.88%  same
output tokens/step           34.837       34.879   +0.12%   2.59%  same
accepted/draft                1.464        1.464   -0.01%   4.43%  same
TTFT p50 s                    0.400        0.402   +0.48%          same (no interval)
TTFT p99 s                    0.447        0.455   +1.72%          same (no interval)
TTFT, paired                  0.400        0.402   +0.83%   0.64%  worse
TPOT p50 ms                  57.797       58.002   +0.36%          same (no interval)
TPOT p99 ms                  75.011       75.260   +0.33%          same (no interval)
per-user tok/s p50           17.270       17.241   -0.17%          same (no interval)
paired: 324 requests in both windows, each the same prompt on both builds; 80 streamed in as many chunks on both
speculative log-tps: total +0.08% (1+tau -0.01%, steps/s -0.04%, reqs/step +0.12%; rows/step +0.07%, row yield +0.04%)

== c8
metric                         arm1   arm1-again   change    ±95%  verdict
output tok/s                209.263      211.677   +1.15%   1.45%  same
decode tok/s, paired         26.494       26.596   +1.07%   0.47%  better
engine steps/s               12.047       12.197   +1.25%   2.99%  same
output tokens/step           17.390       17.372   -0.10%   3.65%  same
accepted/draft                1.441        1.446   +0.40%   6.52%  same
TTFT p50 s                    0.269        0.266   -1.02%          same (no interval)
TTFT p99 s                    0.327        0.322   -1.39%          same (no interval)
TTFT, paired                  0.269        0.266   -1.26%   1.46%  same
TPOT p50 ms                  37.334       37.288   -0.12%          same (no interval)
TPOT p99 ms                  50.901       49.832   -2.10%          same (no interval)
per-user tok/s p50           26.678       26.818   +0.53%          same (no interval)
paired: 244 requests in both windows, each the same prompt on both builds; 43 streamed in as many chunks on both
speculative log-tps: total +1.14% (1+tau +0.23%, steps/s +1.25%, reqs/step -0.33%; rows/step -0.32%, row yield +0.22%)

== poisson
metric                         arm1   arm1-again   change    ±95%  verdict
output tok/s                180.323      180.310   -0.01%  20.02%  same
decode tok/s, paired         33.267       33.005   -0.47%   0.42%  worse
engine steps/s               17.847       17.860   +0.07%  23.98%  same
output tokens/step           11.708       11.712   +0.04%  60.18%  same
accepted/draft                1.450        1.436   -0.97%   7.31%  same
TTFT p50 s                    0.232        0.225   -2.87%          same (no interval)
TTFT p99 s                    4.694        4.924   +4.92%          worse (no interval)
TTFT, paired                  0.232        0.226   -0.33%   2.66%  same
TPOT p50 ms                  29.848       29.983   +0.45%          same (no interval)
TPOT p99 ms                  68.113       68.804   +1.01%          same (no interval)
per-user tok/s p50           33.346       33.307   -0.12%          same (no interval)
goodput req/s                 0.683        0.677   -0.98%          same (no interval)
paired: 212 requests in both windows, each the same prompt on both builds; 35 streamed in as many chunks on both
speculative log-tps: total +0.11% (1+tau -0.57%, steps/s +0.07%, reqs/step +0.61%; rows/step +0.07%, row yield -0.03%)

== stall-3
metric                                                            arm1   arm1-again   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.049        1.070   +2.04%  10.73%  same
decode step p99 during 131,072 prefill (s)                       1.046        1.070   +2.25%  10.79%  same
decode step mean during 131,072 prefill (s)                      0.371        0.374   +0.87%   9.33%  same
decode step p90 during 131,072 prefill (s)                       0.998        1.001   +0.39%   4.90%  same
share of decode steps a chunk held during 131,072 prefill        0.447        0.452   +1.18%   8.80%  same
prefill 131,072 tok/s under decode                            6546.682     6482.553   -0.98%   8.57%  same
short request TTFT p50 during 131,072 prefill (s)                0.898        0.882   -1.78%  24.39%  same
short request TTFT max during 131,072 prefill (s)                1.313        1.344   +2.36%  16.87%  same

== stall-11
metric                                                            arm1   arm1-again   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.172        1.171   -0.05%   1.13%  same
decode step p99 during 131,072 prefill (s)                       1.068        1.063   -0.49%   5.03%  same
decode step mean during 131,072 prefill (s)                      0.428        0.423   -1.06%   5.31%  same
decode before 131,072 prefill's first chunk (s)                  0.127        0.124   -2.43%  92.68%  same
decode step p90 during 131,072 prefill (s)                       1.038        1.030   -0.82%   0.46%  better
share of decode steps a chunk held during 131,072 prefill        0.411        0.409   -0.53%   2.11%  same
prefill 131,072 tok/s under decode                            5859.132     5885.964   +0.46%   2.54%  same
short request TTFT p50 during 131,072 prefill (s)                0.788        0.730   -7.40%  34.95%  same
short request TTFT max during 131,072 prefill (s)                0.993        0.969   -2.50%  15.04%  same

== stall-15
metric                                                            arm1   arm1-again   change    ±95%  verdict
worst decode wait during 131,072 prefill (s)                     1.196        1.192   -0.29%   4.11%  same
decode step p99 during 131,072 prefill (s)                       1.067        1.059   -0.83%   4.41%  same
decode step mean during 131,072 prefill (s)                      0.450        0.447   -0.85%   7.22%  same
decode before 131,072 prefill's first chunk (s)                  0.130        0.127   -2.41%  79.79%  same
decode step p90 during 131,072 prefill (s)                       1.038        1.033   -0.42%   0.82%  same
share of decode steps a chunk held during 131,072 prefill        0.354        0.349   -1.36%   2.03%  same
prefill 131,072 tok/s under decode                            6186.001     6213.952   +0.45%   2.45%  same

rows a step (window means; survival = accepted at k a draft, coverage = verified at k a draft)
step     arm                                                                tokens requests   rows  yield  wasted  by position (survival/coverage)
c1       arm1                                                                2.334     0.95   3.20  0.730    0.86  0:0.705/1.000 1:0.391/0.673 2:0.200/0.377 3:0.107/0.206 4:0.062/0.120 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 16:0.000/0.000 17:0.000/0.000 18:0.000/0.000 19:0.000/0.000 20:0.000/0.000 21:0.000/0.000 22:0.000/0.000 23:0.000/0.000 24:0.000/0.000 25:0.000/0.000 26:0.000/0.000 27:0.000/0.000 28:0.000/0.000 29:0.000/0.000 30:0.000/0.000 [cond/yield 0:0.705/0.705 1:0.554/0.580 2:0.513/0.532 3:0.535/0.520 4:0.580/0.520]
c1       2026-12-01-spark-ds41f-1201-tp4-switched-single-stream (recorded)   2.404     0.98   3.53  0.681    1.13  0:0.679/1.000 1:0.389/0.750 2:0.207/0.453 3:0.112/0.254 4:0.066/0.146 5:0.000/0.000 6:0.000/0.000 7:0.000/0.000 8:0.000/0.000 9:0.000/0.000 10:0.000/0.000 11:0.000/0.000 12:0.000/0.000 13:0.000/0.000 14:0.000/0.000 15:0.000/0.000 [cond/yield 0:0.679/0.679 1:0.573/0.519 2:0.532/0.457 3:0.540/0.440 4:0.589/0.451]

######## 2026-12-01-spark-ds41f-1201-tp4-switched-single-stream (recorded) -> arm1
suite single-stream (7c59b27e8503): cand -> arm1

== c1
metric                         cand         arm1   change    ±95%  verdict
output tok/s                 86.753       87.323   +0.66%   2.98%  same
decode tok/s, paired         87.356       87.503   +0.54%   0.47%  better
engine steps/s               36.103       37.450   +3.73%   1.61%  better
output tokens/step            2.404        2.334   -2.93%   4.29%  same
accepted/draft                1.453        1.465   +0.86%   6.46%  same
TTFT p50 s                    0.112        0.108   -4.19%          better (no interval)
TTFT p99 s                    0.133        0.126   -5.16%          better (no interval)
TTFT, paired                  0.112        0.108   -3.99%   0.77%  better
TPOT p50 ms                  11.398       11.364   -0.30%          same (no interval)
TPOT p99 ms                  13.878       13.864   -0.10%          same (no interval)
per-user tok/s p50           87.735       87.548   -0.21%          same (no interval)
paired: 101 requests in both windows, each the same prompt on both builds; 7 streamed in as many chunks on both
speculative log-tps: total +0.69% (1+tau +0.51%, steps/s +3.73%, reqs/step -3.42%; rows/step -9.52%, row yield +7.28%)
=== sampled: skipped per ruling msg_812d523afe09 (section 7 order) ===
```
