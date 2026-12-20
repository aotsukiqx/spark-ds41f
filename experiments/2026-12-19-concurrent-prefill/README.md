# 并发预填测量的离线备件（2026-12-19，item 129；第二轮起为并发冷预填驱动版）

不碰节点的备件包。**第一轮**（suite 版）证明了一个能被 `bin/spark bench --suite` 吃掉的套件，但那个套件
**测不到并发冷预填**——为什么见下节。**第二轮**（驱动版）换成独立驱动 `cold_driver.py`，窗口任务书与离线检查器
同步改写。测量本身只能在窗口里做；这里证明驱动行为正确（本机 mock 全链路）、任务书能离线检查、分析器只报量到的。

灵感来源：`NVIDIA/hyperflare-inference` `docs/packed-prefill-design.md`（本仓库 `docs/inspiration.md` **没有**该条目；
已报协调员，本轮不改 docs/）。引用行号（`--depth 50` 克隆，HEAD `e6ec8ebc0601c218cd01148a430903c5cbec4835`）：

- 第 20-22 行：测量的条件（单 GB10/SM121、DSv4.1-Flash layer 3 TP4 shard、未压缩 checkpoint、7 次交错计时取中位）。
- **第 24-28 行：那张表**——64 行 3,947.3 µs/层（61.7 µs/token）、128 行 5,000.0（39.1）、256 行 5,629.1（22.0）、
  512 行 6,619.4（12.9）、1,024 行 7,625.4（7.45）。
- 第 29-35 行：结论（16×64-token 串行 63.2 ms/层 vs 打包 7.63 ms/层＝8.3×；TTFT p95/p99 估计膨胀 3-6×）。

本站自己的锚：c1 预填 32K=9,322 t/s（TTFT≈3.5 s/次）、131K=9,789 t/s（TTFT≈13.4 s/次）；warmup-60 的 c8-context-131k
（12-01 实录，`experiments/2026-12-01-sched-yield-qual/receipts/suites/sched-yield-qual-context-step/cand-context/c8-context-131k.json`）
aggregate 183.68 tok/s、per-user p50 23.71 tok/s。两文档并发冷预填的实测答案只能来自本站窗口。

## 第一轮的套件为什么不进窗口（协调员核的事实，本轮实读确认）

Sonar `d430736e`（`config/sonar.json` 钉的外部依赖，本轮只读临时克隆逐行核对后即删）：

1. **volley 阶段串行**：closed+context 的 `run` 在发送前逐个预填每份文档（`sonar/load.py:131-141`：`for doc in docs:`
   一次一个，`extra_body | {"max_tokens": 1, "min_tokens": 1}`）——每份文档的预填在时间轴上**不重叠**，矩阵测的
   `duration` 窗口里只有已缓存文档的解码。
2. **salt 复用**：`documents()` 给每份文档生成**一个** salt（`sonar/load.py:109` `uuid.uuid4().hex`，存进 doc 字典），
   send 阶段每条请求复用它（`sonar/load.py:66` 的调用侧传 `salt=doc["salt"]`）→ 前缀缓存命中，预填被跳过。
3. **cold 子命令无并发**：`sonar prefill`（`sonar/__main__.py:412-419`）只有 `--sizes/--repeats`，没有并发参数。

所以「N 路同时发冷预填」这件事在任何现成 Sonar 入口里都不存在——协调员裁 (a)：写独立驱动。

## 文件

- `cold_driver.py` — **第二轮的主角**：N 路线程一个 Barrier 同时发冷预填请求（sha256
  `b1fe03c98d43a214f23e1d4e22ccd108cfc38d5de2d3ea383a5dbaaceea518e5`）。设计要点：
  - **每请求新 `cache_salt`**：调 Sonar 自己的 `payload()`（`load.py:66` 默认路径）但**从不传** `salt`——
    `salt=None` 让函数内部每次 `uuid.uuid4().hex`；`documents()` 存的 salt 被有意忽略。前缀缓存必然 miss，
    预填必然发生。`brief_check.py` 用 AST 钉死这一点：驱动里每个 `payload(` 调用的 `salt=` 必须是 `None`，
    改成 `docs[slot]["salt"]` 的变异会让钉子咬人（mock 实证：salt 复用时整轮 aggregate≈串行率的 N 倍假象、
    无任何报错——这是静默失败，钉子就是为它存在的）。
  - **同一时刻起跑**：`threading.Barrier(n)`，8 路实测 skew ≤6.2 ms（本机 mock）。
  - **max_tokens 1**：`ignore_eos/min_tokens` 同设（`payload` 的 fixed_length 路径），首 token 即止。
  - **点间与重复间 `POST /reset_prefix_cache`**（`sonar/engine.py:87` 同端点）；reset 失败记 `reset_ok=false`，
    该读数标暖污染，绝不静默当冷读数。
  - **c1 校准**：N=1 两档是锚（32K≈3.5 s、131K≈13.4 s，本站实录），锚 ±35% 带外打 `in_band=False`；
    mock 实证污染会让 c1 翻倍、标志会咬。带外是「停在那一步等裁定」，不自动重跑。
  - **每点落盘**：`cold-n<N>-ctx<C>-r<R>.json`（per-slot TTFT、salt 头、error、aggregate）+
    `driver-summary.json`（校准、reset、repeats）。`--dry-run` 发零请求，打印每点 barrier 计划、文档字符数、
    每槽 fresh salt 头与 body 摘要，存 `cold-driver-dryrun.json`。
- `analyze2.py` — 只报量到的：per-stream TTFT、max(TTFT)、aggregate（= Σprompt_tokens / max(TTFT)）、
  重复离散度、相对**本档 c1** 的膨胀比（唯一允许的比值）、failed_slots、reset 污染警告；不推演打包预填收益。
- `cold-driver-mock-run.txt` — 本机 mock OpenAI SSE 服务器上的全链路证据（见下）。
- `suites/concurrent-prefill.json` — **第一轮的套件，已废**（sha256 仍是 `dd384701…496f`，字节不变，留作被否记录；
  本窗口不执行）。
- `analyze.py` / `bench-suite-help.txt` — 第一轮的回执分析器与渲染实证（保留，未改）。
- `window-brief.md` — 一次性 worker 的窗口任务书（**第二轮驱动版**；照 2026-12-17 骨架，测量节换成驱动）。
- `brief_check.py` — 任务书离线检查器（驱动版钉子见下）。

## 驱动矩阵与墙钟算式

| N | 32K | 131K |
| --- | --- | --- |
| 1 | 校准锚（≈3.5 s/次） | 校准锚（≈13.4 s/次） |
| 2 | ✓ | ✓ |
| 4 | ✓ | ✓ |
| 8 | ✓ | — |

每点 **3 次重复**（驱动默认 `--repeats 3`），每次重复与每个点之间 `/reset_prefix_cache`。
**墙钟算式（写死）**：每次重复 ≈ N × c1TTFT（32K: 3.5/7/14/28 s；131K: 13.4/26.8/53.6 s）+ reset 往返 ~2 s；
全矩阵 3×(3.5+7+14+28) + 3×(13.4+26.8+53.6) ≈ 439 s ≈ 7.3 min；加文档构建 ~4 s、/v1/models、首次 reset、
ssh 开销 ~2 min ≈ **19 分钟**。任务书时间表 31 分钟（含启动/核对/收尾）；**WINDOW_HARD_MIN 默认 38＝19×2 取整**，
派工给定值覆盖它；测量步骤 left<40 不发新测量，恢复不受限。

## 驱动的实证（全部本机、零节点接触）

1. **dry-run**（`--dry-run`，发零请求，`/tmp/spark-deny/log` 复位后无新行）：

   ```
   DRY-RUN dryproof: url=http://127.0.0.1:8000 model=dry-run-model repeats=3 max_tokens=1 resets_planned=21
   point N=1 ctx=32768: 1 threads on one Barrier, request timeout max(900, 32768/500)=900 s, docs chars=[124530]
     fresh salt per request (first 8 hex, 1 distinct: True): ['ccaf3714']  (documents()' stored salt is never passed: payload(salt=None) -> uuid4 inside sonar/load.py:66)
     body: max_tokens=1 ignore_eos=True min_tokens=1 temperature=0 messages=1 chars=124577
   point N=4 ctx=32768: 4 threads on one Barrier, ...
     fresh salt per request (first 8 hex, 4 distinct: True): ['d5d85198', 'bee831be', '9341349f', '1b4a37e0']  ...
   ...（七个点全打，rc=0；全文在会话回执）
   ```

   每点的 salt 头互不相同 → 每请求新 salt；`resets_planned=21` = 7 点 × 3 重复。
2. **mock 全链路**（loopback SSE 服务器，`RATE=10000 tps` 共享带宽模型：第 i 个到的请求在 i×tokens/RATE 后出
   首 token → N 路同时发时 max(TTFT) 背上整轮；原文 `cold-driver-mock-run.txt`）：

   ```
   n=1 ctx=32768  r1: max_ttft=3.12 s aggregate=9980 tps skew=0.0    s  （c1 锚 3.5 s, in_band=True）
   n=2 ctx=32768  r1: max_ttft=6.24 s aggregate=9988 tps skew=0.0008 s
   n=4 ctx=32768  r1: max_ttft=12.47 s aggregate=9993 tps skew=0.002 s
   n=8 ctx=32768  r1: max_ttft=24.92 s aggregate=9997 tps skew=0.0036 s
   n=1 ctx=131072 r1: max_ttft=12.46 s aggregate=9994 tps skew=0.0    s （c1 锚 13.4 s, in_band=True）
   n=2 ctx=131072 r1: max_ttft=24.92 s aggregate=9996 tps skew=0.003 s
   n=4 ctx=131072  ： max_ttft=49.82 s aggregate=9998 tps skew=0.0037 s（单独一次干净复测）
   ```

   **读法（mock 自己的算术，不是节点）**：全串行服务器上 aggregate 对 N 不变（~9990 tps）、max(TTFT) 按 N 堆叠——
   驱动的数学（Σtokens/max(TTFT)、barrier、reset）如实还原了它；两个 c1 锚 in_band；8 路时 mock 的 listen backlog
   丢过 2 条连接，驱动照实报 `failed=[…]` 并保留其余 6 路，不崩不编数。**污染对照**：一次两驱动共用一个 mock 的
   重叠调用读出翻倍的 131K c1，校准标志正确打 `in_band=False`——标志会咬。
3. **第一轮套件的实证**（历史记录，保留）：json.load、Sonar `suite.load()` 零问题、`needs_dev_rpc=False`、
   `warmup: 0` 保留为 `--warmup 0`、`bench --suite <路径> --help` 在临时检出（拷入 site node table，用完即删）
   渲染 rc=0（全文 `bench-suite-help.txt`，105 行）。

## brief_check 结果（驱动版）

```
$ /opt/homebrew/bin/python3.12 experiments/2026-12-19-concurrent-prefill/brief_check.py
-- blocks: 29
-- bash -n blocks: 29, heredoc bodies: 16, PY compiled: 3
... 94 行 PASS ...
-- --apply lines: 3, tee targets: 32, distinct: 32
-- mutations: 4 attempted on a copy, survivors: 0
-- stub refusals logged:
(none)
ALL CHECKS PASS        # exit 0
```

覆盖（在前一轮基础上加）：`--apply` 三行仍全在白名单（stop×2 同形 + start `--replace`）；sudo 命令行 0；
32 个 `tee` 目标的 stem 全在第 11 节清单；4 个咬人变异（`--change-shape`、sudo、rsync、tee 改名出清单）在变异副本上
各自非零退出；**新增钉子**：AST 解析驱动源码，每个 `payload(` 调用的 `salt=` 必须是 `None`，把 `salt=None` 改成
`docs[slot]["salt"]` 的变异被同一钉子咬住（防前缀缓存命中让整轮归零且不报错的静默失败）；驱动 sha256
`b1fe03c9…818e5` 与 `analyze2.py` `189f5f9e…7f39` 在任务书 1.4 与 3.1 两处出现并与工作树逐字节一致；
barrier/reset/校准锚 3.5/13.4/默认矩阵 7 点/19 分钟与 T+38 各自成钉；废 suite 仍 `dd3847…496f` 字节不变且
任务书写明「第一轮的…不在本窗口执行」并引 `load.py:131-141`、`load.py:66`。

## 回执字段清单（驱动版，全部实读）

`cold-n<N>-ctx<C>-r<R>.json`（驱动逐点）：`label, point{n,context}, repeat, started_utc, model, max_tokens_cap,
barrier_skew_s, max_ttft_s, sum_prompt_tokens, aggregate_tps, per_stream_ttft_s[], per_stream_salt_head[],
failed_slots[], calibration_anchor_s, records[{slot, salt, ttft_s, prompt_tokens, completion_tokens, error,
sent, first}]`。TTFT＝`first − sent`（sonar `client.stream_chat` 的单调钟读数）；prompt_tokens 取自流末尾的
`usage`（`stream_options.include_usage`）。

`driver-summary.json`：`label, url, dry_run, started_utc, repeats, matrix, points[{n, context, doc_tokens[],
reset_ok[], repeats[…], aggregate_tps[], calibration{anchor_s, measured_s, in_band}}], finished_utc`。

**口径（analyze2.py 只报这些，不推演）**：per-stream TTFT、max(TTFT)、aggregate＝Σprompt_tokens/max(TTFT)、
重复离散度、相对**本档 c1**（N=1 同 context 实测均值）的膨胀比 xN、failed_slots、reset 污染警告、校准 in_band。
膨胀比是本文件唯一允许的比值；「packing 会带来多少收益」这类推演不写。

**第一轮回执字段清单**（analyze.py 用的 sonar-run/1 与 suite/conditions/prefill 字段）保留在 git 历史
（分支第一轮提交 5637f080d 的 README），此处不重复；驱动版窗口不产那些回执。

## 没做、没核清单

- 没碰任何节点：ssh/scp/sftp/rsync 四个拒绝桩从会话开始就排在 PATH 最前，全程只执行了解析、克隆、JSON、
  dry-run 与本机 mock 往返；桩日志自取证复位后到收工保持为空（原文见下）。`rsync`/`env` 是本 harness 的内建、
  会话壳里 PATH 打不过它，桩从子进程取证（四命令各 rc=97）。
- **驱动没有对任何真实 vLLM 端点发过请求**：全部证据来自本机 loopback mock（`127.0.0.1`）。真实端点的
  `/reset_prefix_cache`、连续 `usage`、TTFT 形状只有窗口能验；mock 的 listen backlog 丢连接行为（8 路时丢 2 条）
  与真实服务器的拒绝行为不同，窗口读 `failed_slots` 时要先分辨是服务器满载还是网络层丢弃。
- mock 的共享带宽模型（第 i 个到的请求等 i×tokens/RATE）是**串行服务器**的理想化：真机上并发冷预填的衰减
  可能远好于/差于 N×堆叠，这正是测量要回答的问题；mock 数字不是预期值，只证明驱动数学正确。
- 校准锚 3.5/13.4 s 是站点记录（日期早），±35% 带是写死的判定；锚过时要协调员给新锚，不改驱动常量。
- `WINDOW_HARD_MIN` 默认 38 是本任务书的默认值（19 分钟估含未实测的 ssh/reset 开销），派工以协调员给定为准。
- `docs/inspiration.md` 没加 hyperflare 条目（硬门禁改 docs/；已报协调员，条目内容建议见上）。
- 驱动的请求不带 `thinking:false` extra_body（max_tokens 1 的冷预填不需要；如协调员要统一口径，加在 4.2a 的
  参数里是一行偏离，不改驱动）。
- 热保护层（bench 的 `--cool-below` 等）不在驱动路径上；驱动直打 API，冷却靠点间 reset 的自然间隙与
  32K/131K 交替。套件被热 HALT 的情形本窗口不存在（没有 bench 进程）。

## 第八段：中继段真节点演练（2026-12-20，不停产；大都督 handoff msg_c819a4deb1c3 承接）

七段备件全是静态核对；本段把中继段放到**真头节点**上只读跑了一遍（`sparkeb1a` 的
`~/nvmodels/spark-ds41f`，检出停在 5fce41e4，origin=上游作者仓全程未 fetch）。回执在
`receipts/rehearsal/`（每条命令 `set -o pipefail` + tee 同名 .txt + rc/rc/<name>.txt），五缺陷 D1–D5
（源：大都督移交 §2）逐条落实，`brief_check.py` 加 N1–N4 钉（基线 166 PASS；既有 151 条钉一字未动）。

### 演练先回答了任务书没写的问题：D2 的 refspec、D4 的字段、D1 的方向

- **R3 第一次尝试（任务书字面 argv，双端裸 SHA）**：`git bundle create … 5fce41e4..724e8b8a` 在头节点
  git 2.43 直接 `fatal: Refusing to create empty bundle`——range 正端没有 ref 名可写进 bundle 头。Mac 侧
  git 2.56 同 argv 同 refusal，是 git 行为不是版本差异。修法：`update-ref refs/conc-prefill/head` 后按
  refname 打包（`$PROD_SHA..refs/conc-prefill/head`），收工 `update-ref -d` 删除。**D2 的 refspec 由此顺带
  确定为 `+refs/heads/<名>:refs/conc-prefill/head`，而 `aotsukiqx/` 前缀形态是网页显示前缀，不是 ref**。
- **R4**：`git fetch <bundle> <SHA>` 对该形态 rc=0、`rev-parse FETCH_HEAD`=WINDOW_SHA（不 checkout）。**D4
  的解析形态由此钉**：list-heads 头行是「SHA 空格 ref」单词行，原 awk `NR==1 {print $1}` 碰巧对，但按真实
  输出应写成 `awk '$2 == "refs/conc-prefill/head" {print $1}'`，检查器把回执行喂给任务书里的 awk 重解析，
  字段对不上就 FAIL。
- **R2（D1 的真节点证明）**：`--is-ancestor 79bcacbfc→HEAD` rc=**1**、反向 rc=**0**——单方向门在真节点必
  ABORT。改法照移交：两方向都跑，任一 rc=0 即同一条历史（1.3b 行 177），1.3+1.3b 内 `--is-ancestor` 恰 2 次。
- **R0**：三 SHA（5fce41e4 / 724e8b8a / 79bcacbfc）`cat-file -e` 全 yes，头节点对象库无需任何 fetch——**D5
  成立**：3.3.1 改为 `update-ref` + refname 打包，0 个远端 fetch（检查器钉 3.3 段 `fetch fork`=0、无
  `+aotsukiqx/`）。
- **R5（D3 展开证据，Mac 侧）**：把**改前**的 3.3.1 块经未加引号定界符展开，得到
  `git bundle create /tmp/conc-prefill.bundle ".."` 与 `bundle ok: ..`——变量在拼装侧就空了，且这一形态还把
  `$(git rev-parse …)`、`$(git bundle list-heads …)` 在 Mac 侧**提前执行**。改后（带引号定界符）正文原样
  到达。两份并排：`receipts/rehearsal/R5-expanded.txt` / `R5-quoted.txt`（驱动器把「本机→头节点」的一跳用
  `headnode() { cat; }` 显形，正文逐字节落盘）。修后的 3.3.2 用 `<<'RELAY'`（N3 钉：3.3 段每个 `<<` 定界符
  必须带引号）。
- **R6（收工）**：头节点 `status --porcelain` 0 行、HEAD=5fce41e4、remote 仅 origin、`docker ps` 只有
  `spark-ds41f Up`、health 200、`~/spark-hold.json` **absent**（开工即无，如实记）、本段建的
  `refs/conc-prefill/head` 已删。全程不停产：生产容器 `spark-ds41f` 从开工到收工持续 Up（R6 显示 Up 51 分钟）。
- **检查器**：基线 **166 PASS / 0 FAIL**（`receipts/rehearsal/baseline-ALL-PASS.txt`，`ALL CHECKS PASS`，
  rc=0）；每条新钉的内置变异与外部变异（变异副本放任务书旁、跑完即删）全部咬人：

| 钉 | 外部变异回执（FAIL 行原文） |
|---|---|
| N1 | `FAIL N1: --is-ancestor appears exactly twice in 1.3 (both directions) — count=1` |
| N2 | `FAIL N2: 'fetch fork' occurrences = 0 in the 3.3 segment — count=2` |
| N3 | `FAIL N3: every << opener in 3.3 is quoted — ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA bash -s" <<RELAY \| tee ~/rt1219/3-3-relay.txt` |
| N4 | `FAIL N4: the brief's awk program re-derives WINDOW_SHA from the receipt line — program='$1 == "refs/conc-prefill/head" {print $2}' reparsed=''` |

### R5 并排（改前形态的展开 vs 改后形态的到达文本，关键行）

```diff
--- R5-expanded.txt（未引定界符：拼装侧展开）
+++ R5-quoted.txt（带引号定界符：正文原样到达）
@@ -3,6 +3,6 @@
-  BH=724e8b8a6aee82ad9b06b51bc4754d28af32b869        ← $(git rev-parse …) 在 Mac 侧提前执行
-  [ "" = "" ] || { echo "fork tip is , not WINDOW_SHA; …
-  [ "0" = 40 ] || { echo "PROD_SHA is not 40 characters; …
-  git bundle create /tmp/conc-prefill.bundle ".." </dev/null || …
+  BH=$(git rev-parse refs/conc-prefill/head)
+  [ "$BH" = "$WINDOW_SHA" ] || { …
+  [ "${#PROD_SHA}" = 40 ] || { …
+  git bundle create /tmp/conc-prefill.bundle "$PROD_SHA..$WINDOW_SHA" </dev/null || …
```

### R6 两份并排（「与开工前逐字 diff 空」的证据链）

```diff
--- 开工前（本 worker 开工时捕获，sparkeb1a ~/nvmodels/spark-ds41f）
+++ R6-final.txt（收工，2026-12-20 10:37 CST）
@@ -1,3 +0,0 @@
-git rev-parse HEAD = 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a
-git status --porcelain = (0 行)
-git remote = origin …（唯一 remote）
@@ -0,0 +1,7 @@
+porcelain_lines=0
+HEAD = 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a
+remote: origin only, URL 未变
+docker ps: spark-ds41f Up 51 minutes
+health: 200
+hold file: absent（开工即无）
+refs/conc-prefill: 0（本段建的已删）
```

（R6 的正文回执是 `R6-final.txt` 全文；上面的并排是「开工前」与「收工」两份状态的并排，开工前快照落在
`R6-prestate.txt`——本段开工时的只读捕获。）

## ssh 桩日志（收工原文，空）

```
$ cat /tmp/spark-deny/log
（0 字节）
```
