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

12. **r2 退回修正：judge.py 对真表 0 行匹配**。r2 交付的六列正则只匹配「reference 有 repeat boot」时
    Sonar 打印的八列 verdict 块；本窗口对照是 12-16 记录、`--no-reference-repeat`，真表是五列
    （`decode tok/s, paired  17.135  17.239  +0.96%  0.31%  better`，无 repeat/floor/margin）。窗口跑完
    judge 必报 `missing the c16/c8 verdict rows`，3.9 h 停产换一个读不懂表的 judge。修正：解析改为
    section-scoped（`== step` 标题供步 id）+ token-anchored，五列与八列两种格式都吃；八列行自带
    `step:` 前缀，五列行从所属 `==` 标题取步 id，两者喂同一段判定逻辑。WORSEN-STEP 同改。
    对三份真表实测（各加一行合成 `greedy responses identical: 256/256`——记录的 model 步文本未保留，
    窗口里 cand/cand-again 对永远两文本都在）：release c16 `+0.96 ±0.31 better`、c8 `+1.54 ±0.59 better`
    与协调员核的数逐位一致；sampled c16 `+0.89 ±1.07`、c8 `+2.51 ±1.42`（GO 形态）；single-stream 表只有
    `== c1` 一节、无 c16/c8 行——judge 报 missing（如实报：ss 表不走 release 判据，窗口里 ss 只做伴随
    记录）。顺带发现并修了 WORSEN-STEP 的 CI 方向语义：`verdict=worse` 是 Sonar 自己的方向判定，我们
    只加幅度（>2%）与「区间不含 0」；真表上 stall-15 `+3.47 ±3.41`（区间 [0.06, 6.88]）是真劣化，
    12-16 记录按裁定 2 本来就该 NO-GO——规则在真表上按原文生效，非误报。
13. **新钉 P-judge-real-table**：对 `manifests/suites/2026-12-16-…-tp4-switched/release-table.txt` 原文
    （加合成 greedy 行）跑 judge，断言解析出 c16 `+0.96/0.31/better`、c8 `+1.54/0.59/better`；变异
    「judge 正则退回六列」必须咬这颗钉。ss/sampled 真表各跑一次，结果按 12 的形状如实记录（ss 报
    missing 属预期，不是钉的失败条件）。
14. **硬线算术落 brief §0.0/§0.1**（不改自定的 420，业主要问）：420 = 260 + 149（§7P 追加分支的 §12 实测
    行：ctrl 两启动 6 + 三套件 b1 78 + release b2 55 + 取回/两表/重判 7 + 恢复 6）+ 11 余量；并给 370 的
    裁剪梯：先裁 ctrl 伴随 b1（sampled 22 + ss 6），再裁 ctrl release b2（55，单 boot 对照、置信降级），
    底线保 ctrl release b1 与恢复（270 min 处仍能完整下 release 同日判）。

15. **r3 自测追加发现（不待窗口）**：`ROW8.finditer` 带 `^` 锚但无 `re.M` —— 在整表文本上只匹配
    字符串开头，八列 verdict 块整体解析为空，five-column 行经 `setdefault` 反而占位（协调员的
    「六列正则 0 行匹配」之外的第二层同型缺陷；单行 `ROW8.match` 测试永远发现不了它，因为 match
    不跨行）。修复：`re.M`。此缺陷由 P-3pct 的 fixture 在本机当场暴露（fix 前三 case 全 GO），
    P-judge-real-table 在真表上继续兜底。
16. **WORSEN-STEP 的 CI 判定语义改为「区间是否含 0」**：r2 的方向分支（change>0 用 change−ci）
    在 stall-15 真行 `+3.47 ±3.41`（区间 [0.06, 6.88]）上漏判；真表的 `verdict=worse` 已是 Sonar
    方向判定，我们只加幅度（>2%）与「区间不含 0」。按裁定 2 原文，12-16 记录（copy31 vs 1214）
    本身就有真劣化行、would NO-GO——这证明否决在真表上按原文生效；本窗口判的是候选对同一记录，
    规则不变。

17. **r4 退回修正：模型行为硬门换源**。协调员复现：三份 12-16 真表全部 `rc=3 no greedy line`——
    `scripts/sonar_table.py` 源码 grep `greedy/identical` 0 命中（该行来自 11-11 `b7a003934` 删除的
    `servebench_suite_table.py`），12-16 记录目录也没有 `model.json.gz`；本窗口（对照 = 12-16 recorded、
    `--no-reference-repeat`）生成的表永远不含 greedy 行。r3 的 P-judge-real-table 能出数只因为 fixture
    合成了 greedy 行——协调员退回语「去掉/绕过 greedy 硬门」是我 r2 措辞误导，非 worker 执行问题。
    替换：硬门 = **1228d 第 3 次窗口的确定性回执** `_receipts/1228d-tilelang-pfp4/6-4-det-gates.txt`
    （原文钉入 judge：24 行 det-b1/det-b2 全 `identical=True`、两块各有 `every run equals its
    counterpart`、`det-compare rc=0`、`record: 12 of 12 lines equal`、`det-record rc=0`）+ 表内每步
    `failed=0`。judge 用法变为 `judge.py TABLE DET_GATES [--same-day]`；窗口 §8 把 6-4-det-gates.txt
    拷进 `$RCP` 并 sha 记录后传给 judge（Mac 侧只读回执，不是重跑 det：A-1 镜像 id 未变、JIT 缓存同
    tree，1228d 的 det 结论对同一镜像有效）。这是裁定 2「逐 token 相同」的更强实质（同一镜像 12 次
    确定性、boot 互比、且与生产记录逐字节同），比 greedy 256/256（sonar_table 从不打）站得住。
    执行钉 P-judge-real-table 对三份真表 + 真 det 回执跑 judge（release 出 +0.96/0.31 与
    +1.54/0.59 且 HARDGATE ok；sampled 同；ss 报 missing c16/c8）；变异 judge-det-gate（judge 的
    argv[2] 必选性删除）与空 det 文件路径都咬硬门。

18. **r5 退回修正：release 门读 rc 数字 + puzzle 代码化**。协调员实测 `run-step.sh` 的 rc 文件内容是
    `rc=0 start=… end=…` 一行；r4 门里的 `grep -q '^rc=0$'` 对它永不匹配 → 套件成功也 exit 4，真失败
    也 exit 4，两种情况分不开；§0.1 的 puzzle 规则只是文字，无代码读 rc 数字与步 exit —— 不是
    fail-closed。修正（两处 release 门同形）：门先核 rc 文件是 `run-step.sh` 的行形状
    (`^rc=N start=<UTC> end=<UTC>$`，裸 `rc=0` 拒绝)，再 `cut` 出数字；rc==0 → 过；rc!=0 → **代码**
    判 puzzle：日志含 `sonar suite` 汇总 + `suite_sha256=4dd968266ceb` + `"failed": []` 且无 `FAIL:`
    → 打 `puzzle form: rc=N, every step exit 0, no FAIL line` 并继续；否则 exit 4。tail 路径改为
    `$R/logs/rel-b1.log`（run-step.sh 的 `$D/logs/`，D=`~/rtpfp428rel/rel`；旧路径
    `suites/rel/cand/../../rel/logs/` 不存在）。ss/sampled 的 §6.3/6.4/6.7 只有 wait_rc 无独立门块
    （逐块核对过），无需同改；§7P 的 ctrl 门在 §7P.1/7P.2 形态里与 §6 同构，但本窗口 §7P 仅在
    ±3% 触发后由 worker 按 §6 门形临摹执行（触发时协调员在场），未在 r5 改写。
    新钉 **P-gate-reads-real-rc-file**：检查器真跑 `run-step.sh`（检出内 = WINDOW_SHA 的副本）生成
    真 rc 文件，四场景：exit 0 → gate ok；exit 1 + 日志含 FAIL: → exit 4；exit 1 + 九步全 0 无
    FAIL → 打 puzzle form 并过；裸 `rc=0` 文件 → exit 4（形状核对拒绝）。三条新变异：门改回
    `^rc=0$`、门跳过形状核对、tail 路径改回旧值——全咬该钉。§8 说明的 `ACTION: NO-GO` 改为 judge
    实际输出 `VERDICT: NO-GO (worsening step)`。
