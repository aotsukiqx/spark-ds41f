# DEVIATIONS — item 173 round 2（任务书 + 检查器）相对 plan 与派工单的偏离

1. **§0.0 裁定 1 的升级硬线：370 → 420（`HARD_ESCALATE` 默认 420）**。派工单的 +1.8 h 按 skill 的
   release ~38 min 估；本站 12-16 同套件实测 release 49.5 min、sampled 22.0 min（plan Q1 已核）。§7P
   实际追加 = ctrl 两启动（2×~3 min）+ 三套件 b1（50+6+22 min）+ release b2（50 min）+ 取回/判读/恢复
   （~15 min）≈ 149 min，260 + 149 = 409 → 420 留 11 min 余量。协调员可在派工时把 `HARD_ESCALATE`
   改回 370，届时 §12 梯子按表裁剪 ctrl 伴随套件（派工单准许）。

2. **套件 rc 通道全部改走 `run-step.sh` + `wait_rc`**（1228 系列做法），而不是派工单 §1.7 说的
   「release rc=1 puzzle 不作 verdict」所需的裸命令行。1228e 教训：`set -e` 下 `cmd; echo rc=$?` 吞
   rc。裸命令行只保留 `boot-arm.sh` 包装行（1228d 原样：无 `set -e`、脚本自己打印 `start rc=`）。
   judge/表格/恢复块不受影响。

3. **plan Q1 的「single-stream 记录不在节点检出」判断有一处需要修正**：`manifests/suites/2026-12-16-
   …-single-stream` 确实不在 `PROD_SHA`（它是切换窗补录 `ab589ca2c`，晚于 release 提交、不在 PROD_SHA
   祖先链里）；但它**在 site/on-main（05dc4e7f9）里**，因此 Mac 工作树有、节点检出不需要——表格在
   Mac 做（plan §Q5/Q7 的设计未变）。§1.5 清单按「PROD_SHA 检出 vs 中继」逐文件重列，检查器
   P-node-deps-exist 以 `git ls-tree PROD_SHA` 逐路径执行核实（这正是 1228e 死过的点）。

4. **§7P 的占位表命令换成具体命令块**。plan/派工单草案里 §7P 是「触发后按 judge.py docstring 抄写」——
   违反本任务书硬要求 1（每条命令 Mac 上原样跑过一层）。现 §7P.1/7P.2 的 ctrl 启动与套件块、取回块、
   同日表命令、`judge.py --same-day` 全部是具体块，检查器对每个块在桩上执行（P-exec-each）。

5. **§4 镜像门比 1228d 形态多核一条**：ID 四行同一之外还必须等于派工值 `IMAGE_ID`（1228d 只核「同一」，
   本窗口候选必须就是过了编译探针/确定性/screen 的那一枚）。该块在检查器的镜像门场景里被执行（好
   值过、错 ID/错树/空树值各咬一次）。**这个 pin 抓到了任务书 v1 的一个真缺陷**：v1 用 `awk '{print
   $NF}'` 取 ID 时带着 `id=` 前缀，与 `IMAGE_ID` 永不相等——exec 层跑出来后已改为 `sed 's/^id=//'`。

6. **judge.py 是新文件**（plan 只有判据表，没有执行器）。表解析锚定 pinned Sonar 打印器的实际输出
   （`suite.format_floor` / `behaviour.format_comparison`，Sonar `d430736e`）；判据按裁定 2 一字不差。
   P-3pct 的五个场景 fixture 由 pinned 打印器合成（不是手写表格），改判据必咬。

7. **检查器新增两个派工单未列的 pin**：`P-boot-dev`（四条 boot 行第 4 参 DEV=1——1228d D1 的死点）
   与 `P-fetch-path`（pack fetch 的分支引用逐字——bundle head=WINDOW_SHA 依赖它）。两条都有原地变异。

8. **§1.6 `cache status` 用 `config/cluster.json`**（生产配置）跑——`cache status` 需要一个合法
   cluster-config；它是只读的（plan Q4/R6），失败只降级为「按冷启动计时」，不 abort。

9. **§2.2/§10 hold 块与 1228d 逐字同形**（只改 note 文本与 rule 句）；`<你的 dispatch id>` 占位保留，
   派工单执行时替换——检查器对块执行层验证时它只是文本。

10. **plan §Q5 的表命令形态修正**：plan 里 `sonar_table.py tlrel cand manifests/… --no-reference-repeat`
    把记录路径放在了 reference 位（正确），但 run 名与 `--suites-dir` 的关系在 plan 里没写清；任务书 §7
    定为 `--suites-dir "$RCP/head/suites/rel"`（取回运行目录的父目录），run 名 `tlrel`，四个标签
    `cand / <记录路径> / cand-again`，并核对 `sonar_table.parse` 的实参序（candidate, reference, repeat）。
    Mac 上以真实记录 + pinned Sonar 实跑过该形态（P-3pct 的 fixture 走同一条代码路径）。

11. **未做（诚实清单）**：未在真节点上跑任何块（本轮 Mac-only，按派工）；节点侧 `~/rtpfp428rel/`
    目录名是新的（1228 系列用 `~/rtpfp428`），避免与旧窗口回执互写；`screen` 套件不在本窗口（plan
    §Q1 已说 screen 不算 release 证据，1228d 的 screen 已是记录项）。
