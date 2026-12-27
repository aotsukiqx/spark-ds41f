# item 160 备件：M=2..15 1-bit 解码内核并排容器微基准（纯离线 kit）

分支 `aotsukiqx/600k-c19-prep`（本 kit 随 169 回写单落在同一分支），父项目：item 158 的
可摘性调研（`aotsukiqx/item158-pickability` @ `35b6d0c35`，notes/010）与 item 160 第 0 步
（`aotsukiqx/item160-m215-probe` @ `d8e8fe455`，worktree `lamprey`）。本 kit **不上节点、
不跑微基准、不改内核源码**；四样交付：源码定位与 import 判断、逐位门设计、交错 A/B 驱动、
并排容器配置 + 检查器。

## 1. 候选与基线源码定位

| 侧 | 来源 | 位置 | 关键行 |
| --- | --- | --- | --- |
| 候选 | 上游部署仓 `spark-ds41f-1221`（本地 ref `2c3ad0c7faec79245115a78cc210a426408e99d1`） | `packages/spark_ds41/spark_ds41/tilelang/moe.py`（10,222 行） | `kernels["decode_w13_1bit"]` L8537（`if self.has_decode_1bit:` L8532）；门 `has_decode_1bit` L7980；`mega_decode_moe_1bit` L7243、`_mega_decode_moe_1bit_impl` L5992 |
| 基线 | 本站生产树（重建树 a3fc638f0867，镜像内 sha256 `9316252a…` 逐字同） | `vllm/models/deepseek_v4_1/tilelang/moe.py`（2,469 行） | 单一 `grouped_fp8_fp4_gemm`（L863）；`T.float4_e2m1_unpacked` L1236；无任何 1-bit 家族（grep 0 命中） |

注意：notes/010 的行号 8618–8623 对的是 candidate-89，不是 1221（1221 上同一结构在
8532–8537）。两份源码的字节副本在第 0 步已入库（`lamprey` worktree
`experiments/2026-12-26-m2-15-decode-probe/src/`，PROVENANCE 带 sha256），本 kit 不再复制。

## 2. import 清单与同容器判断

**候选（`spark_ds41.tilelang.moe`）直接 import 16 个模块**（0.1-cand-direct-ast.json）：
stdlib 3（`ctypes`/`functools`/`math`）、tilelang 2（`tilelang`、`tilelang.language`）、
torch 1、vllm 1（`vllm.v1.worker.workspace`）、spark_ds41 内部 8（`model.moe`、`tilelang`
、`tilelang.{gemm,linear,quant_common,roce_direct,scale_codes,expert_offload}`）+ 包内相对
导入。传递闭包 30 个内部模块全部随包副本入容器（0.1-cand-transitive-closure.json）。

**基线（`vllm.models.deepseek_v4_1.tilelang.moe`）直接 import**：`math`、`tilelang`、
`tilelang.language`、`tilelang.language.builtin.cp_async_barrier_noinc`、`torch`、
`vllm.models.deepseek_v4_1.tilelang.{pdl,prepare}`（镜像内生产树自带）+ 包内相对
导入（`.gemm`、`.linear`、`.scale_codes`）。

**同容器判断：成立，且已被 0.3 实证**（`receipts/node/03-import.json`：两侧 import 全过，
同容器、同进程）。机制：镜像自带基线树（`/opt/spark-ds41f/candidate/vllm`，先 import）；
候选整包 `docker cp` 进 `/probe/cand` 后 `sys.path.insert(0, "/probe/cand")` 再 import——
两个顶层包名（`vllm.*` / `spark_ds41.*`）不冲突；两侧共享同一 `tilelang`（镜像 pin
640fdcae）与 torch 2.13.0+cu130。**已知的未验残余**（第 0 步中止项，如实保留）：候选
1221 的 tilelang 栈是 21 补丁、生产 13 补丁；静态 import 层零新原语命中，JIT/编译层未验。
若 JIT 层真缺原语：微基准无法在同一并排容器成立——替代方案是先把 1221 的 tilelang 21
补丁栈作为第二个 side container（同一镜像 + `docker cp` tilelang 源树 + `PYTHONPATH`
前置），候选容器只 import 候选、基线容器只 import 基线，时序对比改为分容器跑、按
interleave 配对语义对齐（弱于同进程配对，如实标注）。这条只在上游 JIT 报缺原语时启用。

## 3. 逐位门设计（不逐位相同，写容差与理由）

**设计上不逐位相同，`torch.equal` 只用于自稳定性（同侧重跑必须逐位同）。** 理由：

1. 累加顺序不同：候选 1-bit 解包内核按其自身的 tile/stage 划分（3-stage TMA
   pipeline、2 CTA/SM 变体）累加；基线单一 `grouped_fp8_fp4_gemm` 按 `block_M` tile
   累加。浮点加法不满足结合律，任何实现差异都可能改变和的低位——即使两侧数学意图一致。
2. 权重数值路径不同：候选按 per-row span≤16 的 4-bit scale codes 解包 UE8M0（含
   2-bit delta 窄专家路径），基线直接乘 `[E,N,K/32]` UE8M0 scale——同一数学缩放的两条
   量化表示，乘法顺序与舍入点不同。
3. 中间精度不同：候选 fused swiglu 在 1-bit 内核里与 GEMM 融合；基线用独立的
   `moe_swiglu_cast`。clamp 与 route-weight 的舍入点不同。

**容差与判据**（`scripts/ab_interleave.py` 的 `TOL`，lamprey 33-gate 形式的延伸）：

- **自稳定性（硬门，逐位）**：同侧同输入重跑 `torch.equal` 必须为 True——任何一侧
  自身不稳定，测量无效，先修环境再谈 A/B。这是唯一逐位断言。
- **跨侧容差（软门，不逐位）**：`rel = |cand − base| / max(|base|, 1e-3)`；
  PASS 要求 `rel_p99 ≤ 0.01` 且 `rel_max ≤ 0.05`。分母用 `clamp_min(1e-3)` 是
  lamprey 0.3 门的原形态（decode 输出量级 ~O(1)，1e-3 只挡除零）。理由：两侧是
  同一数学映射的两条内核实现，E2M1/UE8M0 量化链的舍入差在每步 GEMM 累加里累积，
  1% 的 p99 / 5% 的 max 是「实现差，不是语义差」的经验界（lamprey 33-gate 的
  rel_p99/rel_max 观测落在 1e-3–1e-2 带）；若实测越界，如实记录越界值并停——
  不放宽门槛救数。
- 判据落进每档 M 的 `11-gate-m{M}.json`，`verdict ∈ {PASS, SELF-UNSTABLE,
  TOLERANCE-EXCEEDED}`；非 PASS 且未 `--skip-gate` 时驱动退出非零（窗口里先停再报）。

## 4. 交错 A/B 驱动（`scripts/ab_interleave.py`）

- 同进程、同容器：基线 import 自镜像树，候选 import 自 `/probe/cand`（§2）。
- M 档：`{1, 2, 4, 8, 15, 16, 32}`，每档 **真实路由**——12-17 route-summary
  pooled 直方图（h1 61.9% / h2 20.3% / h3_4 12.1% / h5_8 4.4% / h9_16 1.1% /
  h17_32 0.2%，×0.7 活跃专家）作 384 家的采样分布，`torch.multinomial` 抽
  m×topk 条路由、token 内 6 家去重、归一化随机 route weights。**不用均匀路由**。
- 输入按 `MemAvailable` 定规模：构建权重前读 `/proc/meminfo`，< 8 GiB 直接 abort
  （回执 `00-abort.json`）；观测值进 `00-mem.json`。M 阶梯本身 ≤32 行，权重张量
  是固定开销（w13+w2 ≈ 6.3 GiB GPU），门保护的是宿主机不是阶梯。
- 时序：每档 ≥30 对正序（AB：基线先）+ ≥30 对反序（BA：候选先），对内同输入，
  `cuda.synchronize` + `perf_counter`（lamprey 3.x 已验证形态）；每行
  `us = candidate − baseline`（脚本自身分支语义，列名不换含义——skill 的标签教训）。
- 报告：每档配对差中位与 95% 区间（p2.5/p97.5）、order effect = median(second−first)
  配对统计；全部进 `20-summary.json` + 逐行 `interleave.jsonl`。
- 逐位门收据 + JIT 首调时长（区分 JIT 与热态）逐档记录（`11-gate-m{M}.json`）。
- **scale 输入来自真 checkpoint，不再合成**（2026-12-27 教训：`randint(100,124)+3`
  合成 scale 每行跨 26 个指数，基线 `prepare_weights` 当场死——生产 scale 每行
  跨度 ≤4）。`synth_scales` 读 `layers.3.ffn.experts.0.{w1,w3,w2}.scale`
  （`model.safetensors.index.json` 定 shard，`safe_open` 按 tensor 名取，不加载整层），
  **必须 `tensor.view(torch.uint8)` 取字节**（`.to(torch.int32)` 经浮点转换截整，
  e8m0 全变 0）；w13 = w1+w3 纵向拼成 `2×intermediate` 行、w2 = `hidden` 行，
  expert 0 的字节代表全层（{119..122}，协调员并排容器所量，本 Mac 未亲核），
  expand 到 384 家。行跨度 > 15 或读到全 0：**记原值、`exit 3`**——那是结果，
  不是要绕的障碍。

## 5. 并排容器配置（`scripts/side_container.sh`）+ 路径规则

- 形态（skill `spark-ds41f-side-container-kernel-screen`，docker-29 ENOEXEC 规避）：
  `docker create --name m215-ab --gpus all --cpuset-cpus=0-4,10-14 --memory=8g
  -v /home/colin/nvmodels:/hub:ro --entrypoint bash -w /probe -e PROBE_OUT=/probe/out -e PROBE_CAND=/probe/cand
  spark-ds41f:copy31-image-1 -c 'exec /usr/bin/python3.12 /probe/ab_interleave.py …'`
  → `docker cp`（脚本 + 候选包）→ `docker start` → `docker wait` → `docker cp` 读回
  → `docker rm -f m215-ab`。除 create 行的只读 `/hub` bind（与生产容器同一 bind）外
  不 bind-mount、不碰镜像、**生产容器 `spark-ds41f` 的
  start/kill/rm 出现 0 次**（脚本首尾各做一次只读 inspect 取身份，供前后对照）。
- `precheck.sh`：A/B 前对生产 API 的只读自检（/health 200 + running/waiting gauge
  在场；否则 exit 3 不开跑）。
- `selftest_scales.py`：窗口第 0 步先跑的最短自检——两侧各真跑一次
  `prepare_weights`（真 checkpoint scale 输入，§4），打印 `ok` 或异常原文后退出；
  编码器不过就不开 A/B（2026-12-27 基线 `prepare_weights` 死于合成 scale 的教训）。
- **checkpoint 路径单源（v4）**：驱动顶层 `CHECKPOINT_DIR` 只读 env
  `M215_CHECKPOINT_DIR`（默认 `/hub/DeepSeek-V4.1-Flash-1214`）；selftest 的
  `--checkpoint` 在 `load_module` 之前导出该 env（桥接，非第二真相）；
  `side_container.sh` create 行 `-e M215_CHECKPOINT_DIR=…` 透传两侧。
  驱动三 scale 名（`CHECKPOINT_DIR`/`SCALE_TENSORS`/`read_scale_bytes`）在模块
  顶层——selftest 直接读模块属性（v3 把它们闷在 `main()` 里，r2 窗口 rc4 的教训）。
- **运行顺序**（与脚本逐字一致）：
`side_container.sh` 须在头节点跑；create 行挂 `/home/colin/nvmodels:/hub:ro`，与生产容器同一 bind。
  1. `python3.12 scripts/kit_check.py`（离线钉 + 内建变异全绿才进窗口）；
  2. `bash scripts/precheck.sh`（生产 API 只读自检，health/gauge 不过不开跑；脚本是 bash）；
  3. 暂存候选包（节点侧 /tmp）：`rm -rf /tmp/m215-cand && cp -r packages/spark_ds41 /tmp/m215-cand/`（候选包经
     `git archive … packages/spark_ds41 | tar -x --strip-components=1 -C /tmp/m215-cand/spark_ds41`
     传节点时须剥掉 `packages/` 前缀——r2b 已这样做且 staged-ok）；
  4. `CAND_DIR=/tmp/m215-cand/spark_ds41 bash /tmp/m215-ab/side_container.sh selftest`
     （**第 0 步，先于一切 A/B**；两侧各打印 `ok` 才许继续）。`side_container.sh`
     的 `-e M215_CHECKPOINT_DIR` 取自调用方环境；调用方**必须**导出它（kit 的
     `kit-sidecar-env-crosses-docker`（K4）守这一跳）；
  5. `CAND_DIR=/tmp/m215-cand/spark_ds41 bash /tmp/m215-ab/side_container.sh ab`
     （默认模式即 `ab`；CAND_DIR = 暂存后的**包根**——脚本守卫查
     `$CAND_DIR/spark_ds41/tilelang/moe.py`，驱动 `sys.path` 插的也是它）。
- **路径规则（复用 item-167 回写单定下的规则）**：Mac 侧一切 tee 落
  `_receipts/m215-ab/local/`；节点侧**不写 `~/`、不写检出内未跟踪文件**（clean-repo
  门会被未跟踪回执挡住——A″ attempt 1 的教训）；若需节点侧落盘，写 `/tmp/m215-cand/`
  与 `/tmp/m215-ab/` 并说明：/tmp 不进检出、不在 clean-repo 门计数范围内、窗口收尾
  `rm -rf /tmp/m215-*` 即净。候选包暂存 `/tmp/m215-cand/`（从 1221 检出
  `cp -r packages/spark_ds41`，**CAND_DIR 取
  `/tmp/m215-cand/spark_ds41`**），回执读回 `/tmp/m215-ab/`。

## 6. 检查器（`scripts/kit_check.py`）

执行型钉（每颗真跑它管的行/块；ssh/scp/sftp/rsync 桩最前、exit 97，跑完从 Python
子进程证桩日志 0 行）：

| 钉 | 怎么执行 |
| --- | --- |
| `kit-docker-form-executed` | side_container.sh 在 docker 模拟桩上真跑：恰 1 create/1 start/1 `rm -f m215-ab`；create 带 `--gpus all`、`--cpuset-cpus=0-4,10-14`、`--memory=8g`、`python3.12`；cp 序列含脚本与候选包 |
| `kit-no-prod-container-verbs` | 脚本可执行行里 `docker start/kill/rm` + `spark-ds41f` 组合 0 命中 |
| `kit-receipt-paths` | 可执行行无 `~/`、无 nvmodels 路径 |
| `kit-ab-driver-shape` | M 阶梯、AB/BA 双序 ≥N 对、multinomial 真实路由、MemAvailable 门、torch.equal 只作自稳、TOL 常量在场 |
| `kit-selfcheck-form-executed` | precheck.sh 在 python3 桩上真跑：health 200 → rc 0；health 挂 → rc 3 |
| `kit-check-inputs-shape` | synth_scales 源码钉（纯文本 + 纯整数统计，不 import 编码器）：checkpoint 读取（`.view(torch.uint8)`）、SCALE_TENSORS 的 [w1; w3] 行拼映射、行跨度 ≤15 门过同口径 fixture 统计 |
| `kit-check-no-mac-gpu-claim` | 全 kit 文本扫「CPU/Mac 验证」类宣称（真跑/验证/复刻 + 过）：命中即 FAIL（节点侧 selftest 措辞与如实免责声明放行） |
| `kit-cand-dir-consistent` | CAND_DIR 三处同值钉：注释、`:?` 报错文案、README §5 都是 `/tmp/m215-cand/spark_ds41` 且守卫字面 `$CAND_DIR/spark_ds41/tilelang/moe.py` 在场（2026-12-27 第二个中止因：三处矛盾） |
| `kit-selftest-guard-before-tilelang` | ast 钉 selftest_scales.py：平台守卫（`sys.platform not in ("linux","linux2")` → rc 3）所在行号 < 每一个 tilelang import 的行号 |
| `kit-driver-guard-before-tilelang` | ast 钉 ab_interleave.py：同上——守卫必须在第一个 tilelang import 之前（v2 唯一代码改动） |
| `kit-check-no-encoder-import` | ast 钉 kit_check.py 自身：import 列表无 `scale_codes`、`prepare_weights`、无任何 `.tilelang` 结尾模块 |
| `kit-sidecar-has-selftest-mode` | 拒绝桩上真跑 `side_container.sh selftest`：create 的 `-c` 串 exec 的是 `selftest_scales.py`（不含 `ab_interleave.py`），`docker cp` 参数恰一次携带 `selftest_scales.py` |
| `kit-sidecar-ab-mode-unchanged` | 拒绝桩上真跑 `ab` 与无参：`-c` 串与 968b866b9 的 L46 逐字相同（PAIRS=2 展开后的字节） |
| `kit-sidecar-rejects-unknown-mode` | 拒绝桩上真跑 `foo`：rc=2 且桩零调用 |
| `kit-precheck-is-bash` | `precheck.sh` 首行 shebang = `#!/bin/bash`，README §5 调用行写 `bash scripts/precheck.sh` |
| `kit-selftest-reads-module-scope`（v4 K1） | ast 钉两文件：selftest 从动态加载驱动读/写的每个 `.attr` 须是驱动**顶层** def/class/assign/import 名，缺失名按「所在函数 + 行号」打印（2026-12-27 r2 的 rc4 AttributeError：三个 scale 名是 `main()` 局部） |
| `kit-selftest-no-driver-attr-write`（v4 K2） | ast 钉 selftest：出现 `driver.<name> = …` 即 FAIL 并打印行号（v3 L54 是对模块对象的死存储，驱动从不读回） |
| `kit-selftest-checkpoint-one-source`（v4 K3） | checkpoint 路径单一 env 源 `M215_CHECKPOINT_DIR`：驱动顶层绑定从它读；selftest 的 `--checkpoint` 只许在 `load_module` 之前桥接导出，否则即第二真相 |
| `kit-sidecar-env-crosses-docker`（v5 K4） | 拒绝桩上真跑 `selftest`（调用方导出 `M215_CHECKPOINT_DIR`）：create argv 恰 1 次且携带 `-e M215_CHECKPOINT_DIR=` 后接调用方的非空值——ast 钉守不到的容器边界一跳（`-e` 段在 `side_container.sh` 的 create 行，不在任何 .py 里）；内建变异 = 改名 `-e M215_DISABLED=`、整段删除，各恰咬本钉 |
| `kit-sidecar-hub-bind`（v6 K5） | 拒绝桩上真跑 `selftest` 与 `ab` 两模式（同一 create 行，一处改动两侧覆盖）：每模式 create 恰 1 次、argv 里 `-v`/`--volume` 的值恰有 1 个且逐字等于 `/home/colin/nvmodels:/hub:ro`（生产容器同一 bind，只读——476 GB checkpoint 不能 docker cp，唯一修法是挂载）。内建变异四条：`:rw`、同一 bind 两次、错源 `/home/colin/other`、挂载挪进 selftest-only 分支（ab 失挂），各恰咬本钉 |
| `kit-synth-scales-row-guard`（v8 K7） | synth_scales 行守卫的**语义**钉（ast 取守卫 test，独立 `n_rows` 求值，`_ShapeOnly` 替身片不 import torch）：六行求值表全过——真 w13 `[2304,2304]` 对调用方 4608 **放行**（cat 后才是 4608 行）；缺片 `[2304]`、尾截 `[2304,2303]`、多一行 `[2304,2305]`、调用方要错（`[2304,2304]` 对 2304）**各咬**。守卫若从片自身推导 `n_rows`（恒真式）钉直接红。内建变异三条：r3 原 `any(...)` 形、`max(...)` 塌缩形、守卫删除——各恰咬本钉 |
| `kit-driver-closure-toplevel`（v7 K6） | 纯 ast 传递闭包钉（不 import 任何东西）：E = selftest 真读的驱动顶层函数（`driver.<attr>`），沿函数体里的模块级调用传递闭包走到底；闭包里每个函数的每个 Name load 必须在其作用域解析——函数局部（参数含 `*a`/`**kw`、赋值/推导式目标、except-as、递归自名）或模块顶层名或内建。**函数体内的 `import` 不算局部**（r2c 的死因：提上去的名字不提它闭包的依赖）。修后树必须报 `{}`；内建变异两条 = 收敛表第 1 行（r2c 缺陷形：两 import 都回函数内 → 报 `{'read_scale_bytes': ['safe_open', 'torch']}`）与第 3 行（只提 torch → 报 `{'read_scale_bytes': ['safe_open']}`，这行钉存在的理由：修上次死的那条 ≠ 修整条链），各恰咬本钉 |
| `kit-readme-sections` | README 五节齐全 |
| `selftest_scales.py` | 窗口第 0 步（节点侧）：侧容器里两侧各真跑一次 `prepare_weights`（真 checkpoint scale），打印 `ok` 或异常原文——「过编码器」只有节点能证，Mac 不宣称 |

每颗钉一条内建变异；`python3.12 scripts/kit_check.py` 无参 = 基线 + 全部内建变异；
argv[1] = 外部变异副本（放被改文件旁）。

## 7. 只有窗口能答（交接给协调员）

- 并排容器同进程双 import 的 JIT 层残余（tilelang 13 vs 21 补丁栈）：0.3 已过静态门，
  JIT 首调（`11-gate-m{M}.json` 的 first-call 秒数）才回答。
- `selftest_scales.py` 的 `ok` / 异常原文（真 checkpoint scale 过不过两侧
  `prepare_weights`）：窗口第 0 步交付，先于一切 A/B。
- `has_decode_1bit` 在真实几何（E=384, topk=6, H=5120, I=2304, max_rows=90）下的
  布尔值与 `tile_height(32)` 的档位。
- 逐位门实测值（rel_p99/rel_max）对 §3 容差的位置；两侧自稳定性。
- 每档 M 的配对差中位与 95% 区间、order effect；M=2..15 是否真有 1-bit 优势带、
  M≥16 是否回到 2-stage 更优（notes/010 的候选注释语义）。
- L2/SM 硬数：persisting-L2 cap 18,874,368 B（attr 108）、48 SM、shared/SM 102,400 B
  （attr 81）——**L2 总量 12 MiB 是 12-26 实测**（attr 38 `cudaDevAttrL2CacheSize`
  读数），不是 25 MB；沿用 skill 的 0.4 读数，不重测。

## 8. 不做清单（本 kit 边界）

不上节点、不跑微基准、不改任何内核源码、不 push、不动 fork/`site/on-main`/
`config/cluster.json`/`releases/`/根 lock。

**known limits：第 0 步不证 A/B 驱动的输入构造（v8 K7 补记）**：`selftest_scales.py`
只走两侧的 `prepare_weights`（编码器），**不经过** 驱动的 `synth_scales`——第 0 步
`ok` 只证「真 checkpoint scale 过编码器」，不证 A/B 驱动自己的输入构造正确。r2–r3
四轮「第 0 步 ok、A/B 轮死」的结构性原因之一即此（r3 死于 `synth_scales` 的 4608 行
守卫矛盾，该守卫语义现由 `kit-synth-scales-row-guard` 钉住，但覆盖缺口本身仍在：
驱动输入构造的下一处错依旧只有真跑 A/B 才暴露）。修法（selftest 增设穿过
`synth_scales` 的档）留给下一个候选窗口的设计，不在 K7 范围。

## 9. v2 验收（协调员可亲跑；以下原文为 2026-12-27 本机产出）

**英文的『CPU 验过』类声明不由文字钉守，由 (F-a)(F-b)(F-c) 保证其不可成立**：
selftest 与驱动在非 Linux 平台 rc 3 退出且先于一切 tilelang import，检查器自身
不 import 编码器——声明在代码上不可兑现，文字无需识别。中文宣称方向扫描保持
v1 现状一字未改：两条中文宣称样本（见下方回归代码块原文）插入 README 即咬。
扫描只新增一处范围界定：三反引号围栏代码块（回执原文）不算宣称。

三个事实钉（15 PASS 基线的对应行）：

```
PASS kit-selftest-guard-before-tilelang
PASS kit-driver-guard-before-tilelang
PASS kit-check-no-encoder-import
```

darwin 真跑（不带 --help；结论方向与节点相反，Mac 是对的地方）：

```
$ python3.12 selftest_scales.py
selftest skipped: not a Linux side container (platform=darwin); TileLang prepare_weights runs on the node only
rc=3

$ python3.12 ab_interleave.py --out /tmp/m215-ab
[2026-12-27T13:17:54+00:00] ABORT: not a Linux side container (platform=darwin); the TileLang kernels run on the node only
rc=3
```

驱动落盘的 `00-abort.json` 原文（selftest 在 darwin 上**无回执**——守卫在
`receipt` 创建之前，什么都没跑就没有收据；其 stdout 即上一代码块首行）：

```json
{
 "reason": "not a Linux side container",
 "platform": "darwin"
}
```

`--help` 各一次（证明参数解析未被守卫破坏）：`ab_interleave.py --help` rc=0、
`selftest_scales.py --help` rc=0。

中文模式回归（两行临时插入 README → 全变咬 → 还原回绿）：

```
FAIL kit-check-no-mac-gpu-claim (README.md: 'Mac 真跑过'; README.md: 'Mac 上复刻过')
rc=1；还原后 rc=0
```

内建变异表 v2 新增三条（各 MUTATION PASS）：

```
MUTATION PASS kit-driver-guard-after-tilelang: FAIL kit-driver-guard-before-tilelang
MUTATION PASS kit-selftest-guard-deleted: FAIL kit-selftest-guard-before-tilelang
MUTATION PASS kit-check-encoder-import-added: FAIL kit-check-no-encoder-import
```

仍然未核（不变）：F5 真 scale 字节统计、F9 容器身份、「真 scale 过编码器」——
只能在节点上答，窗口第 0 步 `selftest_scales.py` 在侧容器里证。
