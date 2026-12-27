# item 167 · 候选臂 A″（600k × 19，KV 池不动）离线备件

A′（item 165，`experiments/2026-12-27-600k-c12/`）的姊妹件：生产形状 `tp4-switched-eb1a` 只改两个 sizing
（`max_model_len` 716,800→600,000、`max_num_seqs` 16→19），KV 池 `11,274,289,152`、`gpu_memory_utilization` 0.82、
`max_num_batched_tokens` 16384 一字不动。复用 A′ 的全部结构（臂 / render-diff / 任务书 / 检查器），只换数值。

**分支**：`aotsukiqx/600k-c19-prep`（基于 `fork/site/on-main` @ `05dc4e7f9`）。**只提交不推、不碰节点、不建镜像、不开窗口。**

## 文件

| 文件 | 是什么 |
| --- | --- |
| `tp4-switched-600k-c19.json` | 臂：`serve_options` 直写五 flag（`set.sizing` 在 overlay 合并前已被消费，不生效——A′ 已证） |
| `render-diff.txt` | 渲染 diff，恰 5 处、token 总数 285→285 |
| `window-brief.md` | 窗口任务书（六项测量、六钉启动门、恢复规则），A′ 任务书改数值而来 |
| `brief_check.py` | 检查器：56 基线 + 20 内建变异 + argv[1] 外部咬合 |
| `scripts/c19_step.py` | c19 步长（per-request + counter 双口径） |
| `scripts/memprobe_600k_x19.py` | 19×600k 满载：四节点 MemAvailable + cgroup + **KV 池占用每 10 s** |
| `scripts/queue20.py` | 满载时第 20 个 600k 请求：waiting 峰值 / 是否被拒 |
| `scripts/prefill32k.py` | 32K 预填 ×3（A′ 原件，阈值变化无伤检查） |
| `scripts/probe_600k.py` | 600k 单请求 TTFT（A′ 原件） |
| `doctor-notes.txt` | 静态 doctor：rc 0，15 条 eb1a-arm 通用 drift 警告 = no-op overlay 的同集合 |

## 事实表（本 worktree 亲核，2026-12-27）

| # | 事实 | 核法与结果 |
| --- | --- | --- |
| F1 | 生产 sizing：`max_model_len=716800`、`max_num_seqs=16`、`kv_cache_memory_bytes=11274289152` | `python3 -c "import json;…"` 对 `config/cluster.json` → 完全一致 |
| F2 | 600k 池容量：19 路各持满 600,000（19.11×）；20 路掉到 572,672 | `scripts/kv_capacity.py --cluster-config <临时 cluster，只改两数>` → `holds 19 full contexts at once (19.11); all 20 sequences up to 572,672 tokens each`（两行都亲跑） |
| F3 | 19 路稳态 2,390 块/路；在填 3,810 块；池 49,483 块 → 剩 4,073 | 同上输出 `a request at the limit: 2,390 blocks; the prompt being filled: 3,810 more`，49,483 − 19×2,390 − 3,810 = 4,073 |
| F4 | render 285 token；A″ 恰 5 处：L223 `716800→600000`、L225 `16→19`、L235 `96→114`、L253 阶梯追加 `104,112,114`（前 20 不变）、L257 `16288→16270` | site/on-main @ 05dc4e7f9 throwaway worktree + 节点映射拷入 + 拒绝桩先行，`diff <(tr ' ' '\n' …)` → 恰 5 hunks、两侧 285 |
| F5 | A′ 教训继承：`--change-shape` 只给候选启动；Mac 回执进 `_receipts/`；重复测量逐流分叉；`/tokenize` 实测（13 tok/句）；测量脚本显式写盘 | 任务书 §2.3 恢复不带 `--change-shape`（A′ D5）；tee 全走 `_receipts/1227b-600k-c19/local/`；memprobe 逐流分叉文本；probe 先 tokenize；三个新脚本全写 `~/rt1227b/`（节点侧）显式路径（A′ D7/D10） |
| F6 | A′ 窗口实测（回执在 Mac `_receipts/1227a-600k-c12/head/`，本分支已拷入 `../2026-12-27-600k-c12/receipts/`）：boot 211 s、12 路满载 689 s 零失败、净空最低 16.06 GiB、600k TTFT 60.2 s / 9,700 tok/s、c12 per-request 71.5–75.9 ms | `9-deviations.txt` + `4-1-boot.txt` / `5-3-mem.txt`（r3）/ `probe-600k.full.json` / `c12-step.json` |

## 容量账（F2/F3，为什么是 19）

- `kv_capacity.py`（600000 / 19）：**19.11×**——19 路各持满 600,000 时第 20 个放不下；20 路的「every sequence」上限
  是 572,672（不再是 600k 满）。19 是池在 600k 下保住「每路满窗」的最大流数。
- 满载时刻：19 路稳态 19 × 2,390 = 45,410 块，在填的请求要 3,810 块，池共 49,483 → 剩 **4,073** 块。第 20 个请求
  预期「能进但要等」（waiting 不受限，等某一路完成才被调度）——这是测量 ④（5.6）唯一开口的问题。

## A′（item 165）教训的继承清单

| A′ 教训（9-deviations.txt） | A″ 的落法 |
| --- | --- |
| D5 `--change-shape` 候选启动需要、恢复不许带 | 任务书 §4.1 候选 start 带（A′ 后已经协调员裁定过）；§7 恢复 start **不带** |
| 12-27 业主规则：Mac 回执不进 `~/` | 全部 Mac tee/拉回路径 = `/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/`；检查器钉 `brief-no-home-rt-local`（heredoc 体内节点侧 `~/rt1227b/` 豁免） |
| D8 逐流分叉（prefix cache 吸收相同字节，KV 0.0%） | `memprobe_600k_x19.py` 每流携带流号独句；queue20 同规则 |
| 8 tok/句是估的，实测 13 | 注释与任务书都写「tokenize 实测，~4 chars/token 只是填充估计」 |
| D7/D10 测量脚本写检出 CWD → dirty=4 → 恢复门炸 | 三个新脚本全部显式写 `~/rt1227b/`（`out_dir()`），不写 CWD |
| D6 counter 口径结构性空读（fill 后读）、printer 键不齐 | `c19_step.py`：before-counter 读在 fill 返回后；行键 `i` 与任务书 printer 的 `run.get('i')` 对齐；两个口径都落回执 |
| D3 printer KeyError | 5.1/5.3 printer 全 `.get()`，None 容忍 |
| D2 启动门 grep 形态 | 四节点门六钉用 quoted C-form `,VALUE)`（value 用 `)` 收界），检查器六 pin 各对臂值 |
| A′ 漏采 KV 占用 | 5.3 每 10 s 采 `/metrics` cache-usage gauge（`gpu_cache_usage_perc` 等拼写族，取最大、记录 gauge 名）+ 回执里有显式 grep 证据行 |

## 检查器

- 基线 **56 PASS / 0 FAIL**（A′ 43 的重钉版 + capture-ladder 前缀钉 + kv 采样钉 + queue 探测钉 + Mac 回执路径钉 +
  no-`~/rt`-tee 钉（heredoc 节点侧豁免）+ `/tmp` 副本位置钉）。
- **20 个内建变异全部正咬**（恰自己的 pin FAIL、其余全 PASS）。每钉的 FAIL 行原文：

```
arm-max-model-len-600000	FAIL arm-max-model-len-600000 ('640000')
arm-max-num-seqs-19	FAIL arm-max-num-seqs-19 ('16')
arm-kv-literal	FAIL arm-kv-literal ('17716740096')
arm-no-gpu-mu	FAIL arm-no-gpu-mu (the flag appears in the arm)
arm-threshold-16270	FAIL arm-threshold-16270 ('16288')
arm-capture-size-114	FAIL arm-capture-size-114 ('96')
arm-capture-23-sizes	FAIL arm-capture-23-sizes (cudagraph_capture_sizes=['1', '2', '3', '4', '6', '8', '12', '16', '20', '24', '28', '32', '40', '48', '56', '64', '72', '80', '88', '96', '104', '112'])
brief-cold-900	FAIL brief-cold-900 (>= 900 秒 count=0)
brief-memavail-3.0	FAIL brief-memavail-3.0 (count=1 (gate 0 + measurement 5.3))
brief-tokenize-first	FAIL brief-tokenize-first (the 600k probe must tokenize first)
brief-285-total	FAIL brief-285-total (the token-total sentence in the brief)
brief-kv-usage-sampled	FAIL brief-kv-usage-sampled (0 lines grep a KV-usage gauge out of /metrics (expect exactly the 5.3 evidence line))
brief-queue-probe-present	FAIL brief-queue-probe-present (the 5.6 section and its script must exist)
brief-docker-start-kill-rm-0	FAIL brief-docker-start-kill-rm-0 (ssh -n $n "set -e; cd ~/nvmodels/spark-ds41f; git checkout -q --detach $PROD_SHA; docker s[tart spark-ds41f; …")
brief-gate-literal-max-model-len	FAIL brief-gate-literal-max-model-len (arm --max-model-len value='600000': the line's form '"--max-model-len\\", 600000)' occurs 0 times)
brief-gate-literal-max-num-seqs	FAIL brief-gate-literal-max-num-seqs (arm --max-num-seqs value='19': the line's form '"--max-num-seqs\\",19)' occurs 0 times)
brief-gate-literal-kv-cache-memory-bytes	FAIL brief-gate-literal-kv-cache-memory-bytes (arm --kv-cache-memory-bytes value='11274289152': the line's form '"--kv-cache-memory-bytes\\",11274289152)' occurs 0 times)
brief-gate-literal-gpu-memory-utilization	FAIL brief-gate-literal-gpu-memory-utilization (arm production value='0.82': the line's form '"--gpu-memory-utilization\\",0.82) gmu=' occurs 0 times)
brief-gate-literal-capture-size	FAIL brief-gate-literal-capture-size (arm --max-cudagraph-capture-size value='114': the line's form '"--max-cudagraph-capture-size\\",114)' occurs 0 times)
brief-gate-literal-threshold	FAIL brief-gate-literal-threshold (arm --long-prefill-token-threshold value='16270': the line's form '"--long-prefill-token-threshold\\",16270)' occurs 0 times)
```

- **外部变异契约**：argv[1]，副本放任务书旁；`.json` 后缀换臂、其余换任务书；pins-only。六个启动门字面值逐个换成
  生产值（716800 / 16 / 17716740096 / 0.90 / 96 / 16288）→ 恰各自 pin FAIL（6/6）；四值同时换 → 恰 4 FAIL；
  `/tmp` 副本 → `brief-copy-location` FAIL（响亮，不 crash）。

## 渲染与 doctor 离线环境

site/on-main @ `05dc4e7f9` throwaway detached worktree，`config/nodes-switched.local.json` + `config/site.json`
从 site-on-main worktree 拷入（`cmp` 证明 `cluster.json` 两侧字节一致；`config/` 不留痕）；拒绝桩（ssh/scp/sftp/rsync）
PATH 最前，收工桩日志 0 行。doctor：生产 rc 0；A″ rc 0 + 15 warnings；no-op overlay 15 warnings 与 A″ 逐行相同
（`doctor-notes.txt`）。

## 未核清单（诚实边界）

- **未跑**：任何节点接触、镜像、窗口、`cluster start/stop`、发布测试门（无代码变化；`config/release-tests.json` 不变）。
- **记不出的**：19 路满载的实测内存/KV 占用/步长/第 20 个请求行为——只有窗口能答（任务书 §12）；600k×19 的 boot
  时长（A′ 是 211 s，23 个 graph 尺寸只会更长，无记录）。
- **算的，不是量的**：容量账（F2/F3）是 `kv_capacity.py` 的静态几何模型；`gpu_cache_usage_perc` 的确切 gauge 名
  以节点 `/metrics` 实际拼写为准（脚本接受五个拼写族并记录所见名）。
- **继承的假设**：12-15 确定性六 hash 与 12-15 prefill 记录 [8855.7, 9787.9] 未变（A′ 引用同一记录；窗口里复核）。
- A′ receipts 入仓（本分支 `experiments/2026-12-27-600k-c12/receipts/`）的 17 个数据文件是 12-27 窗口的唯一仓库副本；
  Mac 侧原树仍在 `_receipts/1227a-600k-c12/`（两侧 sha256 已比一致）。

## 回写 r1（item 169，2026-12-27）

A″ 第 2 次窗口（`ctx_f61ea44c9505`）在节点上做的 7 条编号临时修正（账本
`_receipts/1227b-600k-c19/local/DEVIATION-attempt2.md` §1）全部落回本目录；脚本字节源是
`parked-scripts/` 的修后副本（整文件替换，仓库内 5 件与 parked 逐字节 cmp 相等）。
每处修正的 repr 前后字节在提交 `6dc1ee7f70` 的说明里（整块替换另见
`_receipts/.../writeback-r1/brief-edits.json`）。落点与钉名：

| # | 账本条目 | 落点（文件:行，写回后） | 钉 |
| --- | --- | --- | --- |
| 1 | 1.3b merge-base 行移除 | window-brief.md @6dc1ee7f70：1.3b 块 :162-178（merge-base 行已删）、期望句 :181（退出 3/4）、表行 :144（PROD_SHA 锚定） | d2/d8（既有）+ n11-*（新） |
| 2 | dispatch id 占位符来源 | :241 说明句；两处 holder 字段 :255/:266 | d2（既有执行钉覆盖 opener 转发） |
| 3 | relay 显式转发形态 | :335-337 prose（显式 `WINDOW_SHA=$WINDOW_SHA bash <file>.sh`）；§3.1 块首 `WINDOW_SHA=:?` 守卫 :342 | d2-window-sha-passed（unforwarded-body 扫描） |
| 4 | clean-repo 门 + park 四约束 | §4.0 新增（门块 :373-385，park 规程 :388-392）；7.0 重写（证 parked → unpark → 清单 → 拉取 → 核对 → rm 含 parked，:726-781） | n11-clean-gate-executed、n11-park-unpark-order |
| 5 | 测量脚本缺陷（a–e） | scripts/{c19_step,memprobe_600k_x19,prefill32k,probe_600k,queue20}.py 整文件替换（import os ×2、Path、result=dict(out) ×2、per-run/per-stream 头标记 ×3、vllm: 前缀、cgroup 宿主 v2 scope 路径）；字节源句 :482 | n11-scripts-byte-identical、n11-markers-head-marks |
| 5f | 测量块 stdout 重定向 + 5.3 grep | :493/:523/:552/:639 `>/dev/null`；:555 grep `^vllm:kv_cache_usage_perc[{ ]` | brief-kv-usage-sampled（变异靶更新到新行） |
| 5g+6 | 5.6 饱和判据 running+waiting=19 + awk 锚定 | §5.6 整块重写 :657-708（sat :676 / drain / refill :674）、期望 :710-714 | n11-sat-running-plus-waiting（三夹具含 HELP 行执行） |
| 6a | 5.2 truncated 期望 | :537-539（`truncated=true`、`prompt_tokens` ≥ 580,000） | n11-truncated-true |
| 7 | §8 kill 循环 echo 去 hold.py 字样 | :826-828（pgrep 取 PID、echo 不含该字样） | brief-docker-start-kill-rm-0（既有）+ prose 钉内嵌于 n11 组 |

检查器（brief_check.py，r8）：SH_BLOCKS_REQUIRED 25；基线 **69 PASS / 0 FAIL**；内建变异
46 颗全部恰咬 1 钉；外部变异三例（gate 消息、≥20 阈值、markers 枚举多一家）恰咬。
ssh/scp/sftp/rsync 拒绝桩（exit 97）最前跑完整检查器：桩日志 **0 行**。

行号是提交 `6dc1ee7f70` 上 `git show` 实读的快照，随后续提交漂移时以钉名检索为准。
