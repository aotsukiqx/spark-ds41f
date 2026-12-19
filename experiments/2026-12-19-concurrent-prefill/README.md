# 并发预填测量的离线备件（2026-12-19，item 129 第一段）

不碰节点的备件包：一个可直接被 `bin/spark bench --suite` 吃掉的套件、它的窗口任务书、任务书离线检查器、
回执分析器。测量本身只能在一个窗口里做；这里证明套件能吃、任务书能离线检查、分析器按真实回执字段写。

灵感来源：`NVIDIA/hyperflare-inference` `docs/packed-prefill-design.md`（本仓库 `docs/inspiration.md` **没有**该条目；
已报协调员，本轮不改 docs/）。引用行号（`--depth 50` 克隆，HEAD `e6ec8ebc0601c218cd01148a430903c5cbec4835`）：

- 第 20-22 行：测量的条件（单 GB10/SM121、DSv4.1-Flash layer 3 TP4 shard、未压缩 checkpoint、7 次交错计时取中位）。
- **第 24-28 行：那张表**——64 行 3,947.3 µs/层（61.7 µs/token）、128 行 5,000.0（39.1）、256 行 5,629.1（22.0）、
  512 行 6,619.4（12.9）、1,024 行 7,625.4（7.45）。
- 第 29-35 行：结论（16×64-token 串行 63.2 ms/层 vs 打包 7.63 ms/层＝8.3×；TTFT p95/p99 估计膨胀 3-6×）。

本站自己的锚：c1 预填 32K=9,322 t/s（3.5 s/次）、131K=9,789 t/s（13.4 s/次）；warmup-60 的 c8-context-131k
（12-01 实录，`experiments/2026-12-01-sched-yield-qual/receipts/suites/sched-yield-qual-context-step/cand-context/c8-context-131k.json`）
aggregate 183.68 tok/s、per-user p50 23.71 tok/s。两文档并发冷预填的实测答案只能来自本站窗口。

## 文件

- `suites/concurrent-prefill.json` — 六步 run 套件（sha256 `dd38470166fd592a929d20c449e8a36ffe0cd650967e42ff2739fe600eaf496f`）。
- `window-brief.md` — 一次性 worker 的窗口任务书（照 2026-12-17-prefill-p1a-p2-prep 骨架）。
- `brief_check.py` — 任务书离线检查器。
- `analyze.py` — 回执分析器（口径与缺字段写死在文件头注释）。
- `bench-suite-help.txt` — 渲染实证的输出（`bench --suite <本套件> --help`，105 行）。

## 矩阵与算式

| id | N | context | warmup | duration | 计量 |
| --- | --- | --- | --- | --- | --- |
| c1-ctx-32768 | 1 | 32768 | 0 | 180 | 180 s |
| c2-ctx-32768 | 2 | 32768 | 0 | 180 | 180 s |
| c4-ctx-32768 | 4 | 32768 | 0 | 180 | 180 s |
| c8-ctx-32768 | 8 | 32768 | 0 | 180 | 180 s |
| c2-ctx-131072 | 2 | 131072 | 0 | 540 | 540 s |
| c4-ctx-131072 | 4 | 131072 | 0 | 540 | 540 s |

全部 closed + `extra_body {"chat_template_kwargs":{"thinking":false}}`，id 唯一且含 N 和 context。
计量合计 **1800 秒（30 分钟）**。

**每点 duration 算式（写死）**：`duration ≥ 3 × 该点冷预填最坏估时`，最坏估时按 volley 全串行、c1 实录率算：
32K 点 3 × (8 × 3.5 s) = 84 s ≤ 180 s；131K 点 3 × (4 × 13.4 s) = 160.8 s ≤ 540 s。180/540 各留 ≥9 个不沾 volley 的
完整 batch（sonar `run` 默认 10 batches，12-15 回执 `summary.output_tps.n=10`）。
**WINDOW_HARD_MIN 算式**：套件墙钟估 41 min（计量 30 + 启动 ~2 + 门/analyze ~1 + 冷却与开销 ~7.5）× 2 取整 = **81**；
硬线行为见任务书第 0 节（测量步骤 left<40 不发新测量；恢复不受限）。

**warmup: 0 的口径代价（写死，analyze.py 口径 1/3/4）**：计量窗内含并发冷预填 volley，`summary.output_tps.mean` 与
warmup-60 的同名数字不可直接比；可比的是 volley 分离后的稳态行（analyze.py 从 `request_table.rows` 逐请求重算）与
volley 本身的 per-stream/aggregate 预填率。文档身份按 `sonar/load.py documents()`（seed = seed*1000 + slot，
`(context_tokens, slot)` 定内容）：同一 context 档内六步共用同八份/同四份文档，只有每档第一步（c1-ctx-32768、
c2-ctx-131072）是真冷 volley——口径 4 把这一点写死，后几步的 volley 行若仍大，说明文档被逐出，读数照打印不隐藏。

## 套件能吃的实证（全部本机、零节点接触）

1. `python3 json.load` — OK（6 steps）。
2. Sonar `suite.load()`（`config/sonar.json` 钉的 revision `d430736e`，本机只读克隆到 /tmp 校对后即删）— OK，
   `check()` problems 为空；`needs_dev_rpc=False`（六步全 `run`，不需要 dev 臂）；`arguments()` 逐行展开见
   下（`warmup: 0` 保留为 `--warmup 0`，`extra_body` 展开为 `--extra-body '{"chat_template_kwargs": {"thinking": false}}'`）：

   ```
   run http://127.0.0.1:8000 --output /tmp/out --label lbl-c1-ctx-32768 --mode closed --concurrency 1 --context 32768 --warmup 0 --duration 180 --extra-body '{"chat_template_kwargs": {"thinking": false}}'
   ...（六步同形，见 suites 文件；全部六行的展开在会话回执里）
   ```

3. 渲染检查（不执行 bench）：`git worktree add --detach /tmp/cp-render HEAD` + 从 site-on-main 拷入
   `config/nodes-switched.local.json`（用完 `git worktree remove --force` + 删目录），然后

   ```
   env -i HOME=$HOME PATH=/tmp/spark-deny:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin \
     /opt/homebrew/bin/python3.12 bin/spark --cluster-config config/cluster.json \
     bench --suite experiments/2026-12-19-concurrent-prefill/suites/concurrent-prefill.json --help
   ```

   rc=0，usage 正常打印（`--suite` 一节认 JSON 文件路径），全文 105 行存 `bench-suite-help.txt`。
   `config/site.json` 同样拷入（渲染要读站点形状）。

## brief_check 结果

```
$ /opt/homebrew/bin/python3.12 experiments/2026-12-19-concurrent-prefill/brief_check.py
-- blocks: 28
-- bash -n blocks: 28, heredoc bodies: 16, PY compiled: 3
... 83 行 PASS ...
-- --apply lines: 3, tee targets: 31, distinct: 31
-- mutations: 4 attempted on a copy, survivors: 0
-- stub refusals logged:
(none)
ALL CHECKS PASS        # exit 0
```

覆盖：每个 ```sh 块与每段 heredoc 正文 `bash -n`（PY 段另过 `py_compile`）；抽出的正文不带 `ssh … 'bash -s'` 头行；
每条读 stdin 的命令带 `</dev/null`（`<<'EOF'` 型 feeder 靠自身标记排除）；`--apply` 三行全在白名单（stop 两处同形、
start 一处 `--replace`）；sudo 命令行 0；31 个 `tee` 目标的 stem 全部在任务书第 11 节的回执清单里；四个咬人变异
（stop 行加 `--change-shape`、doctor 行加 sudo、scp 换 rsync、一个 tee 目标改名出清单）各自在变异副本上让检查器
非零退出，干净树不受影响（变异跑在 `BRIEF_CHECK_NESTED=1` 子进程里，不递归）；套件六事实（id 形状、warmup 0、
thinking:false、矩阵形状、计量和 1800、两个 sha256 与工作树文件逐字节一致）；时间表 55/81 与算式句在文。
变异目标计数按任务书实际钉（stop 行全文出现 2 次：2.3 与 5.2，变异只动第一处并在计数表里写明）。

## 回执字段清单（全部实读，出处见括号）

`<step>.json`（sonar-run/1，12-15 `1214-b1/c8.json` 与 12-01 `cand-context/c8-context-131k.json`）：
`schema, tool{name,version}, started_utc, label, server{url,model,adapter}, workload{mode, concurrency, rate,
warmup_s, duration_s, batches, max_tokens, fixed_length, seed, max_inflight, context_tokens, prompts, prompt_count,
prompts_sha256, extra_body}, summary{requests{sent,failed,rejected,approximate_token_times,foreign,started_in_window},
output_tps{n,mean,sd,min,max,ci95,ci95_pct,batches[10]}, server{accepted_per_draft,…}, server_batches, inflight_mean,
requests_per_s, latency{ttft_s, tpot_ms, per_user_tps, e2e_s（各 n/mean/p50/p90/p99）}}, request_table{columns[12],
window, rows[每请求 12 列：index, prompt, slot, sent, first, last, end, prompt_tokens, completion_tokens, first_tokens,
chunks, error]}`；context 步另有 `documents`（每 slot 的 tokens/prime_s/prime_error）。

`suite.json`（sonar-suite/1）：`schema, suite{name,version,description,steps}, suite_sha256, label, corpus, started_utc,
steps[{id,command,output,exit,seconds}], metadata{identity…}, finished_utc`。
`conditions.json`：`cooling[{node,start_c,cooled,seconds,final_c,fan_floor,restored}], fan_curve, fan_stop_failures,
thermal, memory, halted`。`prefill.json`（sonar-prefill/1，参考用）：`workload{sizes,repeats,skipped,extra_body,question},
`prefill[{size,prompt_tokens,tps{n,mean,sd,min,max,ci95,ci95_pct},samples,failed}], samples`。

**analyze.py 的口径**（编号 1-5，全文在文件头）：1 窗口聚合含 volley、不可比 warmup-60；2 volley＝每槽首条在窗请求，
per-stream 率＝prompt_tokens/(first−sent)，aggregate＝Σtokens/(max(first)−min(sent))；3 稳态＝rows−volley，
ttft/tpot/per-user 逐请求重算；4 文档身份与冷档判定；5 参考数从 `--reference`（默认上面那份 12-01 回执）读，不硬编码。

**缺（回执不携带、分析器只报不编）**：1 无服务器侧预填观测（无 /metrics 快照、无引擎批构成）——packed 行为读不到，
要引擎日志或 dev-mode engine grid 步（两者都不是 suite args 可表达的）；2 无逐请求缓存命中数（命中只能从
first−sent 推断）；3 无显式 volley 边界字段（口径 2 推导；某槽首条失败即从 volley 剔除并打印）。

## 没做、没核清单

- 没碰任何节点：ssh/scp/sftp/rsync 四个拒绝桩从会话开始就排在 PATH 最前，全程只执行了解析、克隆、JSON 与 `--help`
  渲染；桩日志自取证复位后到收工保持为空（原文见下）。`rsync`/`env` 是本 harness 的内建、会话壳里 PATH 打不过它，
  桩从子进程取证（四命令各 rc=97）。
- 套件没有对活服务器执行过；`--suite` 认路径与 `run` 参数映射是 CLI/源码级证明，不是端到端执行。
- `docs/inspiration.md` 没加 hyperflare 条目（硬门禁改 docs/；已口头报协调员，条目内容建议见上）。
- duration 算式与 WINDOW_HARD_MIN 的 41 min 墙钟估含未实测的冷却/开销余量（~7.5 min）；
  `WINDOW_HARD_MIN` 默认 81 是本任务书的默认值，派工时以协调员给定为准。
- 参考数（183.68/23.71、c1 两档）出自 12-01 与站点记录，不是当前生产的重测；对比时要记日期差。
- analyze.py 的 volley 假设（窗口从 0 起、每槽一条 volley、固定长度请求）没有真实 warmup-0 回执可验——
  这正是窗口要产出的第一份数据；`analyze rc=2` 的缺清单按任务书 4.3 原样上报。
- 热保护可在套件中途 HALT（本站无风扇控制的节点的既有行为）；任务书把它定为「停在那一步等裁定」，
  没有预先授权的重跑。

## ssh 桩日志（收工原文，空）

```
$ cat /tmp/spark-deny/log
（0 字节）
```
