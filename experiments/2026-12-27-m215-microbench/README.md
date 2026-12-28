# item 160 备件：M=2..15 1-bit 解码内核独立容器微基准（纯离线 kit，r5）

分支 `aotsukiqx/600k-c19-prep`（本 kit 随 169 回写单落在同一分支）。r5 形态（2026-12-28 只读轮方案
`/Users/colin/.orca/bots/bot-2/reports/2026-12-28-m215-ab-redesign/plan.md` + 协调员裁定）：**A/B 两侧都来自同一个
候选包**（`spark_ds41.tilelang.moe`，A-1 镜像已在四节点在位），用 kw 开关 `narrow_codes=True/False` 构造
candidate/baseline 两个 plan；r2–r4 的并排容器 + 同进程双 import 形态作废（探针不能与引擎共存一 GPU，
1228c OOM；r2d/r3 外来 kill；且镜像内生产树绑死 A-1 资产不可复跑）。本 kit **不上节点、不跑微基准、
不改内核源码**；交付：双 plan 驱动、第 0 步 selftest、独立容器配置、torch-free shape 自检、检查器、窗口任务书。

## 1. 候选与基线定义（r5）

| 侧 | 构造 | 依据 |
| --- | --- | --- |
| candidate | `MoeExpertsV41Plan(**GEO, **PLAN_KW_TRUE)`（`narrow_codes=True`）→ `has_decode_1bit=True` | 候选包 `moe.py` L7980–7990（门）、L8532–8615（绑定）、L9081–9343（分派） |
| baseline | 同 geo，`**PLAN_KW_FALSE`（`narrow_codes=False`）→ `has_decode_1bit=False` → `gate_up+swiglu+down`（`_grouped_fp8_fp4_gemm` + 分离 `moe_swiglu_cast`） | `moe.py` L8644–8659（`_kernels_for`） |
| 公平性 | M≤32 全带内两侧同 16 行 tile：narrow_codes=False → use_ws_mid=False → **`mid_min_routes = 16×384 = 6144`**（L7866–7873），M≤15 时 rows·6 ≤ 90 ≪ 6144；DECODE_1BIT_MAX_ROWS=768（L99） | r5 裁定修正：基线 mid_min_routes 是 6144，不是方案初稿的 513 |

- M 档 `{1,2,3,4,8,15,16,32}`（补 3：mega 只在 rows∈{2,3} 触发，moe.py L9156）。
- 两 plan 收**同一对 w13/w2 字节张量 + 同一对 scale**（驱动 L312–313 一行喂两侧）。
- 第 0 步 selftest 硬断言两 plan 的 arming 真值 True/False；`03-cand-facts.json` 落两 plan 的
  `has_decode_1bit`/`late_trigger_rows`/`mid_min_routes`/kernel 键清单。
- per-M 候选内核：rows=2,3 → `decode_mega_1bit`；rows=1 或 ≥16 → `decode_w13_1bit_m1`（2-stage）；4..15 →
  `decode_w13_1bit`（3-stage）+ `decode_w2_1bit`。回执按档记录走的是哪条。

## 2. import 清单与单源判断（r5）

驱动只 import **一个**包：`spark_ds41.tilelang.moe`（`sys.path.insert(0, PROBE_CAND)` 后单点 import，L204–206）；
`x_rows` 的 producer 同样单源候选包（`spark_ds41.tilelang.linear.empty_mxfp8` + `pdl.per_token_cast`，
R3：一行 producer，两侧共享，sha 进回执）。r2–r4 的「镜像 vllm 树 import 作基线」退役：两侧现在共享同一
TileLang 21 补丁栈（A-1 镜像），唯一因果差是 plan 的 kw。镜像自带 vllm 树与本 kit 无 import 关系。

候选包直接 import 闭包与 r4 记录一致（`receipts/r4/node-out/01-import.json`：import 过、torch 2.13.0+cu130）。

## 3. 逐位门设计（不逐位相同，写容差与理由）

**设计上不逐位相同，`torch.equal` 只用于自稳定性（硬门）——同侧同输入重跑必须逐位同；跨侧容差软门**：
`rel = |cand − base| / max(|base|, 1e-3)`，PASS 要求 `rel_p99 ≤ 0.01` 且 `rel_max ≤ 0.05`（TOL，驱动 L60）。
理由（r2–r4 未变）：累加顺序（候选 3-stage TMA 流水 vs 基线 grouped GEMM tile）、权重数值路径（1-bit
base+delta CSR 解包 vs UE8M0 直接乘）、中间精度（fused swiglu vs 分离核）——同一数学映射的两条实现，舍入差在
每步累加；1%/5% 是「实现差不是语义差」的经验界。越界如实记录并停，不放宽门槛救数。
判据进每档 `11-gate-m{M}.json`；非 PASS 且未 `--skip-gate` 时驱动 rc 4 退出（窗口先停再报）。

## 4. 交错 A/B 驱动（`scripts/ab_interleave.py`）

- 同容器、同进程、**单包双 plan**（§1）。M 档真实路由（12-17 pooled 直方图 ×0.7 活跃专家，multinomial，
  token 内 6 家去重）。
- 时序：每档 ≥30 对正序（AB：cand 先）+ ≥30 对反序（BA：base 先），对内同输入，`cuda.synchronize` +
  `perf_counter`；每行 `us = cand − base`。JIT 首调单列（`09-firstcall-m{M}.json`，R6：mega 首调未知）。
- 报告：每档配对差中位与 95% 区间、order effect = median(BA 内 cand-base)（`20-summary.json` +
  `interleave.jsonl`）；`10-input-m{M}.json` 记 x/x_rows/ids/w sha 与 `max_routes_per_expert`。
- scale 输入来自真 checkpoint（`M215_CHECKPOINT_DIR` 单一 env 源，L83–88 读 `layers.3.ffn.experts.0.*.scale`，
  `.view(torch.uint8)`；行跨度 >15 或全零 exit 3）。
- R5：`TILELANG_CACHE_DIR` 模块顶层单点读（L67），selftest 与 ab 共享一个值（容器 `-e` 单段，side_container.sh
  L81）；R6：first-call 单列。

## 5. 独立容器配置（`scripts/side_container.sh`）+ 路径规则

- 形态（tilelang-pfp4 brief 6.0 已验证）：**停产窗口、空 GPU、`docker run --rm`**：
  `docker run --rm --name m215-<mode> --gpus all -v /home/colin/nvmodels:/hub:ro -v CAND_DIR:/probe/cand:ro
  -v HERE:/probe/kit:ro -v OUT/probe-out:/probe/out -v OUT/tlcache:/probe/tlcache --entrypoint bash -w /probe
  -e PROBE_CAND=/probe/cand -e TILELANG_CACHE_DIR=… -e M215_CHECKPOINT_DIR=… IMAGE -c …`。
  `--entrypoint bash` 在镜像 tag 之前（镜像带 vLLM ENTRYPOINT，1228d D1）；tag 之后 CMD 首词是 `-c`
  （1228e DEVIATION-4：`--entrypoint bash` 下 CMD 首词 `bash` 会被 entrypoint 当**脚本文件**执行 →
  `/usr/bin/bash: cannot execute binary file` rc 126）；`--rm` 自删容器；无 create/cp/start/
  wait/rm；**`docker exec` 进 `spark-ds41f` 出现 0 次**，生产在服时的并排形态已废。
- 两种模式共享一个 run 块：`selftest`（窗口第 0 步）与 `ab`（冒烟 PAIRS=2 / 全阶梯 PAIRS=30）。
- `precheck.sh`：空 GPU 断言块（无在跑 spark-ds41f、docker ps 无残留、compute-apps=0；否则 exit 3 不开跑）。
- `selftest_scales.py`：第 0 步——两 plan True/False 各一次 prepare_weights（真 checkpoint scale，R4）+ arming
  硬门（rc 3 停）+ x_rows sha 基准（R3）。**先于一切 A/B**。
- **staging**（窗口 brief 3）：`git archive spark-ds41f-1221 packages/spark_ds41 | tar -x --strip-components=2
  -C ~/rtm215e/cand` → `CAND_DIR=~/rtm215e/cand`（包根 `cand/spark_ds41/`，守卫查 `$CAND_DIR/spark_ds41/tilelang/moe.py`）。
  kit 脚本四件（driver/selftest/side_container/precheck）sha256 双边核对后进 `~/rtm215e/kit/`。
- **路径规则**：Mac 侧 tee 落项目 `_receipts/1228e-m215-ab/`（绝不放 `~/`）；节点侧只写 `~/rtm215e/`
  （节点 `~/` 成立；不进检出、不碰 clean-repo 门）。收尾 `~/rtm215e/` 由协调员裁定去留（窗口证据）。

## 6. 检查器（`scripts/kit_check.py`）

执行型钉真跑它管的行/块（docker 桩记录 argv、拒绝桩 ssh/scp/sftp/rsync 首位 exit 97、桩日志 0 行）。
r5 的钉（变更后全表）：

| 钉 | 怎么执行/断言 |
| --- | --- |
| `kit-no-prod-container-verbs` | 三脚本可执行行里容器动词 + spark-ds41f 组合 0 命中 |
| `kit-docker-form-executed` | docker 桩真跑 `ab`：恰 1 次 run；`--rm` 在场；`--entrypoint bash` 在镜像 tag **之前**；probe 镜像 tag；`/hub:ro` bind；`-e M215_CHECKPOINT_DIR` 非空 |
| `kit-docker-resource-bounds` | 脚本无 `--memory=`/`--cpuset-cpus=`（探针独占整机，cgroup 限额会复活 1228c） |
| `kit-receipt-paths` | 可执行行无 `~/`、无 nvmodels 写路径 |
| `kit-ab-driver-shape` | M 阶梯 (1,2,3,4,8,15,16,32)、AB/BA 双序 ≥N 对、multinomial 真实路由、MemAvailable 门、torch.equal 只作自稳、TOL 常量、两 plan arming 断言 |
| `kit-ab-both-orders` | order 元组恰 ("AB","BA") 且循环体按 order 分支 |
| `kit-selfcheck-form-executed` | precheck.sh 在 docker/nvidia-smi 桩上真跑：clean→rc0；prod-running/leftover/gpu-busy→rc3 |
| `kit-readme-sections` | README 五节齐全 |
| `kit-check-inputs-shape` | synth_scales 源码钉：checkpoint 读取（`.view(torch.uint8)`）、[w1;w3] 拼接、行跨度 ≤15 门过同口径 fixture |
| `kit-check-no-mac-gpu-claim` | 全 kit 文本扫「CPU/Mac 验证」类宣称（围栏回执豁免） |
| `kit-cand-dir-consistent` | `:?` 文案、守卫字面、README 三处同为 `rtm215e/cand`（包根其父）语义 |
| `kit-selftest-guard-before-tilelang` / `kit-driver-guard-before-tilelang` | ast 钉：平台守卫先于一切 tilelang import |
| `kit-selftest-reads-module-scope` / `-no-driver-attr-write` / `-checkpoint-one-source` | v4 K1/K2/K3（不变） |
| `kit-check-no-encoder-import` | kit_check.py 自身不 import 编码器 |
| `kit-sidecar-has-selftest-mode` | 桩真跑 selftest：bash -c 串 exec 的是 selftest_scales.py，不含 ab_interleave.py |
| `kit-sidecar-rejects-unknown-mode` | 桩真跑 `foo`：rc 2、docker 桩零调用 |
| `kit-sidecar-env-crosses-docker` | 桩真跑 selftest（调用方导出两 env）：run argv 恰一次携带 `-e M215_CHECKPOINT_DIR=` 与 `-e TILELANG_CACHE_DIR=`，值与调用方一致；驱动模块顶层绑定同名（R5） |
| `kit-sidecar-hub-bind` | 两模式各恰 1 次 run，argv 里恰有 1 个 bind 逐字等于 `/home/colin/nvmodels:/hub:ro` |
| `kit-synth-scales-row-guard`（v8 K7） | 行守卫语义六行表（不变） |
| `kit-driver-closure-toplevel`（v7 K6） | 传递闭包钉（不变） |
| `kit-precheck-is-bash` | precheck.sh 首行 shebang |
| `kit-dual-plan-geo`（r5） | ast 钉驱动：恰 2 个 MoeExpertsV41Plan 构造，同 `**GEO`，kw 分别 `**kw_t`/`**kw_f`；`PLAN_KW_FALSE = dict(PLAN_KW_TRUE, narrow_codes=False)`；两 plan arming 断言在场 |
| `kit-shape-selfcheck-executed`（r5） | 真跑 shape_selfcheck.py，rc 0 且 stderr 空 |
| `kit-no-docker-exec-prod`（r5） | 三脚本可执行行 `docker exec` + spark-ds41f 0 命中 |
| `kit-image-tag-single-source`（r5） | 脚本 IMAGE 默认 = `spark-ds41f:tilelang-pfp4-A-1` = README 所写 |
| `kit-inner-executed`（r5.1 P1） | **执行型**：Mac 上把两模式的 INNER 串按 verbatim /probe→临时树替换真跑（`exec /usr/bin/python3.12` 换记 argv 的桩），断言 rc 0 且桩收到脚本路径在 /probe/cand-kit/ 下。内建变异 = `mkdir` 里删 `/probe/cand-kit`（两行）→ 恰咬本钉（缺陷 1 回滚） |
| `kit-staged-guard-executed`（r5.1 P2） | **执行型**：临时树按 brief L222 tar 形态摆假 cand/（含 `spark_ds41/tilelang/moe.py` + `spark_ds41/__init__.py`），用 brief 原文 grep 出的 export CAND_DIR 行 exec 后跑 side_container.sh 守卫循环（docker 桩），断言不 ABORT 且 `$CAND_DIR/spark_ds41/__init__.py` 在场。内建变异 = export 改回 `cand/spark_ds41`（3 处同改）→ 恰咬本钉（缺陷 2 回滚） |
| `kit-strip-components-consistent`（r5.1 P3） | 文本钉两处同读：brief 里 `--strip-components=` 的数字在说明段与命令一致（恰一个值）。内建变异 = 说明段 2→1 → 恰咬本钉 |
| `kit-cand-tar-mac-side`（r5.2 P4） | **执行内容钉**（sh 块可执行行）：brief 不含节点侧 `git archive spark-ds41f-1221`（头节点检出 PROD_SHA 5fce41e4 无此 tag，协调员 `git tag -l` = 0）；Mac 侧 H_CAND sha 行、节点侧 compare→extract→moe.py 门次序在场。内建变异 = archive 行搬回节点侧 ssh 块 → 恰咬本钉 |
| `kit-scripts-scp-from-mac`（r5.3 P6） | **执行内容钉**（sh 块可执行行）：brief 不读节点检出里的 kit 路径（`nvmodels/spark-ds41f/$E` 0 命中——kit 只在 fork 分支，节点检出是生产 PROD_SHA）；opener 携带 H_AB/H_ST/H_SC/H_PC 转发；kit scp 落 `rtm215e/kit/`。内建变异 = r5 的 `cp ~/nvmodels/spark-ds41f/$E/...` 循环加回去 → 恰咬本钉 |
| `kit-probe-image-gate-values`（r5.2 P5） | brief 携带协调员现场读定的镜像 id `sha256:24bf64b3…323` 全 64 位、两个 tilelang 标签键名（`local.spark-ds41f.tilelang.tree` / `.patch-head`）与值；退役键名 `spark.tilelang-tree` 0 命中。内建变异暂无（值来自现场 inspect，非可回滚缺陷） |

每颗钉至少一条内建变异（MUTATIONS，各恰咬本钉）；`python3 scripts/kit_check.py` 无参 = 基线 + 全部内建变异；
argv[1] = 外部变异副本（放被改文件旁）。

### `scripts/shape_selfcheck.py`（r5 新建）

torch-free：ast 抽驱动 20 条构造语句（geo/kw、fp4 字节、synth_scales 四行含守卫体、routes 六行、per-M 三行），
在 shape 模型上 exec，形状对契约表逐条断言；契约锚从 git 对象 `spark-ds41f-1221:packages/spark_ds41/spark_ds41/
tilelang/{moe,scale_codes}.py` 现场解析 file:line（moe.py:4879 / 5932 / 8907，scale_codes.py:336 的 ndim==3 与
block_N=128 倍数守卫）。r2–r4 四轮窗口死于这一类构造缺陷且 py_compile 全绿——本轮全部前移到 Mac。

## 7. 只有窗口能答（交接给协调员）

- selftest 的 `ok` / 异常原文（两 plan True/False 的 prepare_weights，R4 的 False 分支首跑）。
- arming 真值运行期复核（`has_decode_1bit` {cand: true, base: false}）与 `03-cand-facts.json` 全文。
- dtype 契约 run 期编译（6.0 冒烟档，R1）；mega 变体首调时长（R6，300 s 硬线）。
- 每档 gate verdict、配对差、order effect、两轮 first-call 对照（R5 缓存命中的数字）。
- L2/SM 真实读数（沿用 skill 的 0.4 读数：L2 12 MiB、48 SM、102,400 B shared/SM，不重测）。

## 8. 不做清单（本 kit 边界）

不上节点、不跑微基准、不改任何内核源码、不 push 到 fork 以外、不动 fork/`site/on-main`/
`config/cluster.json`/`releases/`/根 lock。**不并排**（生产在服时跑探针）、**不 `docker exec` 进
`spark-ds41f`**。known limit：shape_selfcheck 证不了真 checkpoint 字节与编码器路径（只能第 0 步）；
roce 变体（`decode_w2_1bit_roce`/mega_roce）不在 A/B 内——独立容器里 `tp_direct_handle()` 返回 None，
天然走非 roce 核，收益上限的 roce 增益本基准测不到。

## 9. v2 验收基线（历史形态的验收段，r5 全表以本轮 RESULTS 追加节为准）

英文的『CPU 验过』类声明不由文字钉守，由事实钉保证其不可成立（selftest/驱动在非 Linux 平台 rc 3 且先于
一切 tilelang import；检查器自身不 import 编码器）。`selftest_scales.py` 与 `ab_interleave.py` 在 darwin 上
rc 3 退出（守卫在 receipt 创建之前，什么都没跑就没有收据）。中文宣称方向扫描照旧：两条中文宣称样本插入
README 即咬。窗口第 0 步的「真 scale 过编码器」只有节点能证。
