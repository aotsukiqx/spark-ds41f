# 2026-12-28 tilelang-packed-fp4：上游 TileLang 摘取的镜像候选 kit（item 160）

r4（2026-12-27，停产窗口）证明候选内核 `decode_w13_1bit`（`w13_fused_swiglu_1bit` 的 packed fp4 路径）在本站镜像
的 TileLang v0.1.16（13 补丁栈）上编译期失败：`ValueError: … got b_dtype=float4_e2m1fn`
（`gemm_mma_sm120.py::_make_mma_emitter`，`_receipts/1228a-m215-r4/5-ab.txt`）。本实验目录备好**新镜像候选**的
全部离线件：分支 `aotsukiqx/tilelang-packed-fp4-prep`（基于 `fork/site/on-main` @ `05dc4e7f9`），两方案的 series、
lock、臂、窗口任务书、离线检查器。**未 build、未 ssh、未开窗**（ssh/scp/sftp/rsync 拒绝桩全程在场，检查器从
子进程证明桩日志 0 行）。

## 文件

| | |
| --- | --- |
| `tilelang-A/` | 方案 A（对齐上游 21）：本站 13 + 上游 1221 新增 9。含 0015（上游 snapshot VERSION）替换本站 0013 |
| `tilelang-B/` | 方案 B（最小摘取 15）：本站 13 + 上游 0014 + 0018。0014 插在 snapshot 之前，本站 0013 与 version 串保留 |
| `upstreams-A/B.lock.json` | 从 `releases/spark-ds41f-1214-copy31/upstreams.lock.json` 拷贝，只动 `sources.tilelang`（A 另动 `version`）+ `source_manifest`；`generated_from_baseline` 保持 `2026-12-16-spark-ds41f-1214-copy31` |
| `source-A/B.json` | 从 release 的 source.json 拷贝，只动 tilelang 记录（series/count/head/tree/patchset/verification） |
| `tp4-switched-{A,B}{,-dev}.json` | 候选臂 + dev 臂；`expected_labels` 五棵树只有 tilelang 变 |
| `tp4-switched-prod-dev.json` | 同日生产 dev 对照（screen 用） |
| `candidate-package/` | tag 1221 `packages/spark_ds41` 树的 371 个文件逐字节拷贝（= 164 `spark_ds41/**` 子树 + 206 `tests/**` + `pyproject.toml`，三者都与 `spark-ds41f-1221:packages/spark_ds41/<相对路径>` blob 逐个相等，371/371 核过）+ `MANIFEST.json`（恰 371 条 sha256，覆盖目录里除 `MANIFEST.json` 外的每个文件）——编译探针的候选包。探针只 `import spark_ds41.tilelang.moe`；`tests/` 与 `pyproject.toml` 不被 import，是随树一起拷的全量对账材料 |
| `scripts/compile_1bit.py` | 门②探针：容器内 import 候选包 → `MoeExpertsV41Plan(...).prepare_weights` → `declare_kernels()`（触发 decode_w13_1bit 编译）；非 Linux 直接 rc 3 |
| `scripts/boot-arm.sh` / `boot-gate.sh` | 启动 + 启动门（方向：镜像动权重不动，`8/8/0/0`）；gate 带 DEV 0/1 参数 |
| `scripts/det_record.py`、`run-step.sh` | 与 `experiments/2026-12-16-copy31-image/scripts/` 逐字节相同（`cmp` 验过） |
| `scripts/brief_check.py` | 离线检查器（见下） |
| `window-brief.md` | 停产窗口任务书（12-16 候选窗口同型；编译探针是主目的门） |

## 事实（全部复核过，命令可复跑）

- 两边 pin 相同：`640fdcae3cd93620e5fcf98d36ee0ef7e17ae1f1`（v0.1.16）。
- 12 个共有补丁 blob 逐个相同（0001–0011、0013-rendezvous；`git rev-parse <rev>:<path>` 两边相等）。
- 上游新增 9 个；0014 改 `gemm_mma_sm120.py`、`mma_sm120_macro_generator.py`、`ldsm.h` + 2 测试，0018 改
  `mma_sm120_macro_generator.py`；0014 与 VERSION 零命中（`grep -c VERSION` = 0）。
- 两个 snapshot 补丁互斥实证：都从 `0.1.16` 改 VERSION 同一行，目标串不同（`571c406f…` vs `1e7d4783…`）；
  `git apply --check` 上游 0015 在「本站 13」树上 rc 1（`error: patch failed: VERSION:1`）。

### 手做 prepare（GitHub 不通，skill `spark-ds41f-candidate-kit-offline` §3 预案）

本地基座 `/Volumes/LLM2/Projects/spark-ds41f/.work/upstreams/tilelang`（含 pin 的完整闭包，`rev-list
--objects --missing=print` 0 missing），`PATCH_COMMITTER` 与 `build.py` 相同，`git am
--committer-date-is-author-date`：

- **A**：12 共有 → 0013-avoid-ws → 0014 → 0015 → 0016…0021 ⇒ patch_head `a68050d3c5ebde2ac4645f637e186323ae8bf781`、
  tree `8a2a6bc6baa90703ce70297d3ee3de577a9cb37e`——**与上游 1221 lock 的 patch_head/expected_tree 完全相等**
  （同一 series、同一基座、同一 committer 的复现证明）。`git diff --check` 干净。
- **B**：12 共有 → 0014 → 0018 → 本站 snapshot ⇒ patch_head `af2bb1cb4bbc37a34c1342855f452c16f94770d5`、
  tree `36db66c4928409b994cb0dd097d63e63f6e12bf5`。`git diff --check` 干净。
- **B 前提**（任务书 §2 的两问）：0014 + 0018 叠在「本站 13」树上 `git am` 逐个干净（无 hunk 冲突）；0018 的 hunk
  上下文不依赖 0016/0017（两者无共同文件：0014/0018 动 gemm/macro_generator/ldsm.h，0016/0017 动 barrier.h），
  语义依赖同样由 am 成功证明。
- `patchset_sha256`：A `8eb7353017e82c3b427ecbb709c955a66f6465f9c41e1d03113b40b833bdb233`、
  B `3687f95f714ac8201edf3b20c81b425c817f350b841913e29c198e796a0fe429`——由仓库自己的
  `build.patchset_sha256` 算（含 `series-include-v1` 的多文件 series 指纹）。
- `read_series` 展开：A 21 条、B 15 条，全部文件存在。

### 臂与 render

- `bin/spark --cluster-config <臂> render spark-eb1a`（站点 node map 从 `site-on-main` worktree 拷入，用后未删——
  它是 git-ignored，见偏离表）：候选臂对 `config/cluster.json` 的 token Counter 差**恰为镜像名 1 处**；
  dev 臂恰多 `--env` + `VLLM_SERVER_DEV_MODE=1` 两处；生产 dev 对照臂同理两处。
- `bin/spark doctor`：四个候选/dev 臂 `configuration OK`；`tp4-switched-prod-dev.json`
  `configuration OK with 15 warnings`（WARN 行是 qualified-config-drift 提示，12-16 的 dev 臂同类）。

### lock 字段

- `sync_lock_and_arms`（build.py:754）只对齐 patch_series/patchset_sha256/patch_head/expected_tree（manifest →
  lock），**不重写 `version`**——所以 A 的 version 直接写上游串、B 不动，`--lock` 在窗口里不会翻它。
- `--lock` 会重写 `source_manifest` 指向的 manifest——两方案的 lock 都指向自己的
  `source-A/B.json`（12-16 先例：候选 lock 对 release lock 的 diff 恰为 tilelang 块 + source_manifest）。

## 检查器

`python3 experiments/2026-12-28-tilelang-packed-fp4/scripts/brief_check.py`（ refusing 桩在 PATH 前，rc 0 = 全绿；
基线输出与变异表在 `runs/`）。覆盖：39 个 sh 块 bash -n、4 个 PY heredoc 编译、stdin 收尾、sudo 0、`--apply` 逐行、
停产门 5 场景真跑（drain 停 / 三种不停 / 已停跳过）、boot 门 9 用例真跑（含 dev 0/1 两向）、pack 函数对 placeholder
fork 真跑（tip 校验/祖先校验/缺文件咬合）、det_record 对 12-15 真回执（12/12 + 一位变异咬合）、lock diff 逐字段、
blob 身份、render Counter、任务书钉句，以及**两向绑定钉**（退回 1 追加）：任务书 `TREE=` 字面（A/B 各一）
== 对应 lock 的 `expected_tree`（读两个文件，不匹配字面）；任务书 `IMAGE=` 模板 == 两臂 `set.container.image`；
`boot-arm.sh` 收集行保住 `image {{.Config.Image}}` 与 `grep 'Engram packed rows'`。

## 两方案的取舍

- **A 的好处**：与上游 1221 完全对齐（以后 TileLang 侧 diff = 0），6 个独立修复（barrier 正确性 ×2、JIT race、
  eager lookup、WS pass ×2）顺带拿到；**代价**：改动面 9 补丁约 10 文件，snapshot 串与缓存命名空间都变，
  归因面大。
- **B 的好处**：改动面最小（2 补丁 4 文件），snapshot 串不变（JIT 缓存命名空间是否变化取决于 TileLang 自己的
  cache key——11-26 先例的 namespace 是 VERSION 串 + 树；**B 也变树，所以冷启动同样预期**）；**代价**：本站栈
  与上游分叉继续存在，0015/0016/0017/0019–0021 的修复不在。
- B 的前提已验：`git am` 干净、与 0016/0017 无共同文件、am 成功即无上下文依赖。
- **业主选**；任务书按 `PFP4_PLAN` 跑其中一个。

## 未核（只有窗口能答）

1. 门②：`decode_w13_1bit` 在新栈上**真的编译过**（Mac 无 SM121，编码器行为只能节点上验——业主 12-27 纠正）。
2. TileLang wheel 重编时长（估 15–20 分钟/节点，超时线 55 分钟）与 apt 静默段。
3. 冷启动时长（11-26 先例 699 s；6.1 超时线 12 分钟启动线）。
4. screen 套件在新栈上的数字（只记录不设线）。
5. `det_record` 对 12-15 记录的 DIFF 行数（预期 12 行全 DIFF；只记录）。
6. 确定性哈希是否与生产栈相同（预期不同；`det_compare` 两次启动互比才是硬门）。

## 变异表（内建 10 条 + 退回 1 追加 7 条 + 探针修复 1 条 + 探针形态 2 条 + 入库修复 2 条，共 22 条已跑；runs/mutations/index.json 有每条 rc 与 FAIL 行原文）

| # | 变异 | 结果 |
| --- | --- | --- |
| M1 | `upstreams-A.lock.json` 的 `generated_from_baseline` 改回 1214 | rc 1，`FAIL lock A: differs from the release lock only inside sources.tilelang…` |
| M2 | `tilelang-B/series` 删 0018 行 | rc 1，`FAIL source manifest B: fingerprint…`（指纹随 entry 名变） |
| M3 | `tilelang-A/0014…patch` 追加空行 | rc 1，`FAIL source manifest A: fingerprint…` + blob 钉 |
| M4 | 任务书 `reused_true=8 written_zero=8` → `reused_false=8…`（两处） | rc 1，`FAIL brief: the flipped boot-gate numbers appear twice…: 0` |
| M5 | `echo "compile gate ok"` → `"compile gate done"` | rc 1，`FAIL brief: the compile gate pass line appears exactly twice…: 1` |
| M6 | do-not-use 句 `~/nvmodels/spark-ds41f` → `…/spark-ds41` | rc 1，`FAIL brief: the do-not-use ruling with the correct path appears` |
| M7 | 基点 SHA 末位 a→b | rc 1，relay pack 对 placeholder fork 失败 |
| M8 | 时间表 6.1 行 14 min → 15 min | rc 1，`FAIL timetable: 15 rows summing to 130 (rows 15, sum 131)` |
| M9 | `tp4-switched-prod-dev.json` dev 值 1→0 | rc 1，`FAIL control arm: production plus VLLM_SERVER_DEV_MODE=1 only` |
| M10 | `boot-gate.sh` 方向改回权重切换（`= 0`） | rc 1，`FAIL boot gate: all-good passes (rc=3)` |
| M11 | 任务书 A 行 `TREE=…cb37e` 改末位 `f`（argv[1] 副本） | rc 1，`FAIL tree binding A: the brief's TREE literal equals the lock's expected_tree (brief …cb37f vs lock …cb37e)` |
| M12 | 任务书 B 行 `TREE=…2bf5` 改末位 `4`（argv[1] 副本） | rc 1，`FAIL tree binding B: …(brief …2bf4 vs lock …2bf5)` |
| M13 | `upstreams-B.lock.json` 的 `expected_tree` 改末位，任务书不动 | rc 1，`FAIL tree binding B: …(brief …2bf5 vs lock …2bf4)`（反向咬合，钉守两侧；`lock B: expected_tree` 那颗钉在本变异里不响，因为它测的是 lock 与常量的关系） |
| M14 | `tp4-switched-A.json` 镜像 `-1`→`-2`（臂侧单独改） | rc 1，`FAIL image binding A: the arm's image equals the brief's IMAGE template applied (arm spark-ds41f:tilelang-pfp4-A-2)`（另有 `arm A: image is the new tag`、`arm A-dev` 两行伴咬） |
| M15 | 任务书 `IMAGE=` 模板 `-1`→`-9`（任务书侧单独改，argv[1] 副本；未变异副本对照 rc 0） | rc 1，`FAIL brief: the IMAGE line is the one plan-templated candidate tag`（另有 `image binding A/B` 两行伴咬） |
| M16 | `boot-arm.sh` 收集行删 ` image {{.Config.Image}}` | rc 1，`FAIL boot-arm.sh: the one node collect line keeps the image field and the Engram grep (1 Engram line(s))` |
| M17 | `boot-arm.sh` 收集行删 ` | grep 'Engram packed rows'` | rc 1，`FAIL boot-arm.sh: …(0 Engram line(s))` |
| M18 | 探针 L69 unsqueeze 回滚（临时副本） | rc 1，`FAIL probe shape selfcheck: executes compile_1bit.py's scale construction torch-free (shapes and the candidate's ndim==3 contract read from scale_codes.py) rc=1 ['FAIL construct: RuntimeError: expand((1, 384, 4608, 160), size=[384, -1, -1]): the number of sizes provided (3) must be greater or equal to the number of dimensions in the tensor (4)']`（selfcheck 咬，1228 窗口原报错一字不差） |
| M19 | 任务书 6.0 的 `docker run --rm --name pfp4-probe` 改回 `docker exec spark-ds41f`（临时副本） | rc 1，`FAIL brief: 6.0 launches the probe with docker run --rm (its own container)` 与 `FAIL brief: no block execs into the candidate container spark-ds41f anymore`（两钉都咬，探针容器形态钉） |
| M20 | 探针里 `prepare_weights(` 挪到 `declare_kernels()` 之前（临时副本） | rc 1，`FAIL probe shape selfcheck: … rc=1 ['FAIL order: plan.declare_kernels() at char 6758 must precede plan.prepare_weights( at char 6292']`（selfcheck 的 order 断言咬，编译先行钉） |
| M21 | 任务书 6.0 launch 块删掉 `--entrypoint bash`（临时副本） | rc 1，`FAIL brief: 6.0 launch passes --entrypoint bash before the image tag (vLLM ENTRYPOINT guard, 1228d D1)`（位置钉咬；镜像 tag 前无 entrypoint 即拦） |
| M22 | `boot-arm.sh` 的 boot-gate 调用回滚 `"${4:-0}"`（argv[1] 变异副本跑行为钉） | rc 1，`FAIL boot-arm.sh forwards the 4th arg: gate argv tail is 1 when DEV=1 passed`（argv 探针钉咬：DEV=1 传入时末参仍 0 即拦） |

**留给协调员的变异（我未打，跑法同上：改文件 → 跑 `brief_check.py` → 应 FAIL → 还原）**：

1. **boot-arm.sh 的 `reused` 收集行**：把 `scripts/boot-arm.sh` 的 `grep -c 'reused=True'` 改成
   `grep -c 'reused=False'` → boot 门用例必须 FAIL（这是 M10 之外的另一侧：收集脚本的钉）。
2. **window-brief 的编译探针超时**：把 6.2 的 `wait_rc probe 180` 改成 `wait_rc probe 18` → 目前**没有钉**——
   这是刻意的：等待轮数是派工可调的运行参数，不是门；协调员若认为该钉，说一声，加钉是 5 分钟的事。

（原第 2 条「lock 的 expected_tree 换成 A 的树」已在退回 1 打过：M13 的近亲，反向咬合成立，删除。）

## 偏离任务书处

| 偏离 | 原因 | 复现 |
| --- | --- | --- |
| `config/nodes-switched.local.json`、`config/site.json` 已拷入工作树用于 render（git-ignored，未提交，会留在检出里） | render/doctor 需要 | `git status --ignored config/ | grep local`；协调员 render 自己的检出需自行拷入（任务书 render 步骤前提） |
| `prepare --lock` 没有跑官方命令，而是手做 `prepare_project` 的步骤（fetch 本地基座 + am + diff --check） | GitHub 从本机 SERVFAIL/TLS reset（skill §3 记录的 SNI 阻断） | 上面"手做 prepare"节；`git show spark-ds41f-1221:<lock>` 的值与 A 产物相等即证明 |
| `det_record.py`、`run-step.sh` 直接从 `2026-12-16-copy31-image/scripts/` 拷贝（`cmp` 相等），没有重写 | 同一工具同一形态，任务书引用它 | `cmp <(git show HEAD:experiments/2026-12-16-copy31-image/scripts/det_record.py) experiments/2026-12-28-tilelang-packed-fp4/scripts/det_record.py` |
| 检查器的 pack 动态用例把 `sleep 10` 换成 `sleep 0.2`（模拟专用，任务书字节不动） | 12 轮排空等待在 Mac 上 6 分钟超时 | brief_check.py simulate_stop 内 `check(body_text.count("sleep 10") == 1, …)` 先钉任务书里的 `sleep 10`，再替换后跑 |
| 节点侧回执用 `~/rtpfp428/`（不在检出里），本 kit 的 Mac 侧回执在项目 `_receipts/1228b-tilelang-pfp4/`（绝对路径，不在 `~/`）；基线/变异表在 kit 的 `runs/` | 任务书 60+ 个 ssh 块逐块 `| tee ~/rtpfp428/…`，回执是窗口运行记录、随窗口产生；改动它意味着任务书 932 行逐行改写且让窗口过程把回执写进将要 `--detach` 的检出（`git checkout --detach` 不清 untracked，脏树门会咬住自己的回执，需要额外的收尾删除步）。169 定过「节点侧进检出」，本窗口撞 clean-repo 门后协调员裁定 `~/` 成立 | window-brief.md 全文 `~/rtpfp428`；README 偏离表（本行） |
| 窗口任务书的门②在**第一次启动后**立刻跑（6.1→6.2），而 12-16 同型把套件放最后 | 编译探针是本窗口主目的，失败要尽早恢复 | window-brief.md §6 |
| `runs/` 目录（检查器基线输出 + 变异表）在提交里 | 任务书 §3.7 要求交付 | `ls experiments/2026-12-28-tilelang-packed-fp4/runs/` |

## 用法（协调员）

```sh
bin/spark --cluster-config experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json render spark-eb1a   # 需 site node map
python3 experiments/2026-12-28-tilelang-packed-fp4/scripts/brief_check.py
# 派工：分支 tip 的完整 SHA + PFP4_PLAN=A|B + WINDOW_HARD_MIN（默认 170）
```

## 更正（2026-12-28，1228e 窗口）

1228d 窗口报告把 6.0 探针「cannot execute binary file」失败归因为「omp heredoc→ssh 传输绞坏引号」（D2）——该归因是**错的**。真因是 docker 的 argv 形态：`--entrypoint bash` 之下，CMD 首词 `bash` 会被 entrypoint PATH 解析成 `/usr/bin/bash` 并**当作脚本文件执行**（ELF 不是脚本 → `/usr/bin/bash: /usr/bin/bash: cannot execute binary file` rc 126）。证据：1228e m215 窗口（`_receipts/1228e-m215-ab/0-deviation-4-entrypoint-bash.txt`）在同一镜像上逐层 bisect——`-c`-only CMD rc 0；CMD 首词 `bash` rc 126；逐 flag 矩阵（-w/-e/-v 各自单独）全 rc 126，`bash` 一词是唯一触发变量；镜像内 `/usr/bin/bash -c` 本身执行正常。现行 6.0 launch 已改为镜像 tag 后直接 `-c "…"`（CMD 首词 `-c`，引号串一字未动），brief_check 新增执行型钉：launch 行按原字节展开到 docker 桩，断言记录 argv 里 tag 之后首元素恰 `-c` 且无任何等于 `bash` 的元素；变异（`-c` 改回 `bash -c`）恰咬该钉。
