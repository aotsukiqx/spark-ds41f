# r7 回写回执：A″ brief 七条阻断缺陷的修正落盘 + 每条加钉（item 167 第 1 步）

- 基点：`8cb855a732c907c08b6a9f86e360e1e8f1e5ae03`（`600k-c19-prep`，树干净）。**只提交，未推**。
- 可写范围内动了两件：`window-brief.md`（修正 + 4.2b 自证块 + §0/§9/§11/§13 配套）、`brief_check.py`（7 条各一颗**执行型**钉）。
- 臂 `tp4-switched-600k-c19.json` 未动：`git diff` 对该路径为空（回归证据 §E）。

## 通用方法

每条先 `repr()` 打出真实字节再改（本次 0 次靠肉眼）；修法由代码证据定（脚本键名从 `scripts/*.py` 源码 repr、
gate 模式对 render 的真实 JSON cmd 验证、恢复语义从 §7.0/§7.1 现文推）。钉都是**执行型**：钉必须跑那一行/那个
块/那个 grep 看结果，`in text` 的字面存在性只留作定位。

## 基线（修完后的 checker）

`python3 brief_check.py` → **59 PASS / 0 FAIL / 24 内建变异全部恰好咬自己的钉** / rc 0。
计数算术：旧基线 58 钉，删除 7 个旧字面钉（`brief-gate-literal-*` 六钉 + `brief-gate-line-grep`），
新增 D1–D7 合并钉 7 颗 + `brief-rc-reading-note` 1 颗 = 58−7+7+1 = 59。
内建变异表 24 条（7 arm + 8 旧 brief + 2 D1 + 7 r7 其余），全部 PASS；另有 **9 个外部 argv[1] 变异**（§D 各节），
24+9 = 33 个变异全咬、各恰 1 FAIL。
拒绝桩（ssh/scp/sftp/rsync → exit 97）下重跑：rc 0，**桩零调用**（桩先于 PATH 注入子进程；基线跑完桩日志文件
根本未创建——`bash -n`/`py_compile`/子进程 grep 都不外联，只有证明性调用会碰桩；子进程证明，非 `type` 自检）。

## D1 — `RH` 的机器侧（10 处转发行 + 0.1 赋值行）

- **before**：`L78: 'RH="$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head"'`（本机 shell 展开，
  `$HOME` = `/Users/colin`）+ 10 处 `'ssh sparkeb1a "RH=$RH bash -s" <<…'`（L106/147/216/394/424/452/486/534/564/640 的行号，
  修前 repr 已核）。
- **after**：0.1 块不再定义 `RH`（只留注释说明形态）；10 处 opener 全部改为自带节点侧赋值
  `'ssh sparkeb1a "RH=\"\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\" bash -s" <<…'`
  （`$HOME` 由**节点**展开 = `/home/colin`）；§0 新增「RH 的机器侧」一条说明机器侧约定。
- **钉**：`d1-rh-forwarding`——数 forwarder 恰 10、每个都以前缀形态起始、0 处 Mac 侧 `$RH` 插值、0 行本地 `RH=`。
- **内建变异**（2）：a) 5.1 的 opener 换回 `"RH=$RH bash -s"` → 唯一 FAIL `d1-rh-forwarding (…1 off-prefix…)`；
  b) 0.1 插回 `RH=…` 赋值行 → 唯一 FAIL `d1-rh-forwarding (…1 local RH= lines)`。
- **外部 argv[1] 变异**：7-restore 的 opener 换回 Mac 侧 → rc 1，首条 `FAIL d1-rh-forwarding (10 forwarders (1 off-prefix), …)`。

## D2 — `WINDOW_SHA` 无跨 SSH 传递（1.3b）

- **before**：L163 区块的 body 用 `git merge-base --is-ancestor "$WINDOW_SHA" …`，opener `"RH=$RH bash -s"` 不带
  `WINDOW_SHA` → 节点端展开为空（A′ 回执 `1-prod-sha.txt.first-attempt` 同坑）。
- **after**：opener 变 `"RH=…\" WINDOW_SHA=$WINDOW_SHA bash -s"`；body 首行加 `echo "window_sha=$WINDOW_SHA"`
  （回执里逐字可对派工值）；§1.3b 期望行加「首行 `window_sha=` 与派工值逐字相同」。
- **同类变量逐个核**：全部 22 个 sh 块的 heredoc body 逐块扫 `$VAR`——`$WINDOW_SHA` 只在 1.4（本机，合法）、
  1.3b（现已转发）、3.2（opener 已带五变量转发，合法）出现；`$H_ARM/$H_DIFF/$H_BRIEF/$H_CHECK` 只在 3.2 的
  opener 转发（合法）；`$RH` 经 D1 全部节点侧化；`$T0/$WINDOW_HARD_MIN/$HOLD_END` 只在 Mac 侧消费。无第 8 处。
- **钉**：`d2-window-sha-passed`——1.3b opener 带 `WINDOW_SHA=$WINDOW_SHA`、恰一行 `window_sha=` echo、
  且**扫描全部远程块**：任何读 `$WINDOW_SHA` 的 heredoc body，其 opener 必须带转发（本机块豁免）。
- **内建变异**：1.3b opener 去掉转发 → 唯一 FAIL `d2-window-sha-passed (…unforwarded bodies ['ssh sparkeb1a "RH=…'])`。
- **外部 argv[1] 变异**：同向 → rc 1，首条 FAIL 同名（detail 列出失配 opener 的前 80 字节）。

## D3 — 4.2 启动门 grep 模式断裂

- **before**（L373 repr）：`grep -c -- "--max-model-len\\", 600000)`——反引号对内的 `", "` 把 `600000` 拆成 grep 的
  **文件名参数**；且 JSON cmd 的值带引号，`\\",600000` 这种形态**永不匹配** docker 的 `","` ——六钉对任何结果数 0。
- **after**：六钉全部改为 `grep -cF -- "--flag\",\"value\""`（定长串匹配 docker `Config.Cmd` 的 JSON 形态）。
  对照实验（本机，非节点）：以 render 输出按 docker 形拼 JSON——生产 cmd 六钉 `0 0 0 0 0 0`、A″ cmd 六钉 `1 1 1 1 1 1`、
  `dev=0` 两侧皆然；**两臂同值的 kv/kvrow 在这张表里证明模式可用，不是候选差异**（brief 4.2b 已写明）。
- **sanity 矩阵进 brief**：新增 **4.2b** 块（节点上跑）：`gate_counts()` 用与 4.2 逐字节相同的六个 grep 对三个输入
  打数——生产 render（已知不含 → 期望 `len600k=0 seqs19=0 kv=0 kvrow=0 cs114=0 thr16270=0 dev=0`）、A″ render
  （已知含 → 全 1）、synthetic 硬编码候选 cmd（render 格式若漂移仍须全 1，把「模式写错」与「render 变了」分开）。
  两表原文进 brief 的期望段；§11 表加 `4.2/4.2b` 行；§13 回执清单加 `4-2b-sanity`。
- **钉**：`d3-gate-greps-executed`（执行型，三重）：行内六段 raw 字节形态 `'"--flag\",\"value\")'` 各恰 1 次 +
  **真跑** `gate_counts()` 对 synthetic（全 1）与 negative（全 0）矩阵。
- **内建变异**：把 seqs 钉改回断裂形 `"--max-num-seqs\",\" 600000\")`（值带空格 → 变文件名参数）→ 唯一 FAIL
  `d3-gate-greps-executed (literals off ['"--max-num-seqs\\",\\"19\\")'] …)`。
- **外部 argv[1] 变异**：同向 → rc 1，首条 FAIL 同名。

## D4 — 4.2 期望行 vs 表头两套名字

- **before**（L381 repr）：`'每节点 `len600k=1 seqs19=1 kvrow=1 gmu=1 cs114=1 thr16270=1 dev=0`（六钉全 1、dev 0）'`
  —— 有 `gmu=1`、无 `kv=1`，「六钉」列七项，`kvrow` 名义错位。
- **after**：期望行 `len600k=1 seqs19=1 kv=1 kvrow=1 cs114=1 thr16270=1 dev=0`——与 echo 的七个变量**同名、同序、
  同数**；附注写明 **kvrow 数的是 `--gpu-memory-utilization 0.82`**（名字历史遗留）、六钉匹配 JSON 形、
  dev 单独数 DEV_MODE 且候选臂应为 0。
- **钉**：`d4-expected-row-echo-names`——从 echo 行 repr 出变量序列（`len600k seqs19 kv kvrow cs114 thr16270`+`dev`），
  期望行的 `=1` 名序列必须与之全等 + `dev=0` 在 + `gmu=1` 不在 + `kvrow 数的是` 注释在。
- **内建变异**：期望行换回旧两套名字（`kvrow=1 gmu=1`，无 `kv=1`）→ 唯一 FAIL
  `d4-expected-row-echo-names (echo […kv kvrow…] vs row […kvrow…] ...)`。
- **外部 argv[1] 变异**：同向 → rc 1，首条 FAIL 同名。

## D5 — 5.3 打印器把格式说明符写进字典键

- **before**（L464 repr）：`s['peak_cgroup_gib:.1f']` 作为下标 + `isinstance(s['peak_cgroup_gib'], float)` 双重——
  键 `'peak_cgroup_gib:.1f'` 不存在 → `KeyError`，打印块当场死（A′ `5-3-mem` 只剩一行 fallback 的根因）。
- **after**：纯键 `s['peak_cgroup_gib']`、去 `:.1f`；另加**形态容错**：先剥 A′ 式 stdout 捕获的 `summary: ` 前缀
  再 `json.loads`（A′ 留下的 6 份回执有两种形态：`.json` 是 stdout 捕获、`.full.json` 是干净 JSON）。
- **钉**：`d5-printer-runs-on-aprime-receipts`（执行型）：把 brief 里 5.3 的 PY 块原文喂给每份 A′ 回执
  （`_receipts/1227a-600k-c12/head/head/`：`mem-600k.json`、`mem-600k-r2.json`、`mem-600k-r2.full.json`、
  `mem-600k-r3.json`、`mem-600k-r3.full.json`、`mem-600k.full.json`，≥4 份的钉），要求逐份 rc 0、无 stderr、
  带 nodes 的回执打出 ≥4 行 `spark-*`。回执目录缺席时钉失败（不静默跳过）。
- **内建变异**：把格式说明符写回键（`: .1f` 两处）→ 唯一 FAIL
  `d5-printer-runs-on-aprime-receipts (mem-600k-r2.full.json: rc=1 node_lines=0 err=Traceback …)`——
  ** biting 的证据是真跑出来的 KeyError**，不是字符串比对。
- **外部 argv[1] 变异**：同向 → rc 1，首条 FAIL 同名（同样的 traceback）。
- **回执内逐份输出**见上文「D5 all clean: True」段落（6 份，rc 全 0，stderr 全空，full 形态各 4 行节点线）。

## D6 — 5.6 打印器读不存在的键

- **before**：打印器读 `d.get("queue_time_s")`；`scripts/queue20.py` 写的是 `queue_or_prefill_wall_s` → 恒印 `None`。
- **after**：改读 `queue_or_prefill_wall_s`；期望段注明该键的语义（wall 含排队 + 600k 预填整段；引言里的
  `queue_time` 是概念说法，字段名以脚本为准）。
- **钉**：`d6-queue-printer-keys`（执行型）：从 `queue20.py` 源码 `repr` 出它真实写入的键集合，构造合成
  `queue-20.json`，**真跑** brief 的 5.6 PY 块：rc 0、读的每个键都在写入集合内、输出无 `None`。
- **内建变异**：改回读 `queue_time_s` → 唯一 FAIL `d6-queue-printer-keys (rc=0 reads=[…queue_time_s…] …
  out=waiting_peak= 1 queue_time_s= None http_status= 200 finish= stop)`——恒 None 的旧病被钉当场复现。
- **外部 argv[1] 变异**：同向 → rc 1，首条 FAIL 同名。
- 合成数据健康路径：`waiting_peak= 1 queue_or_prefill_wall_s= 62.3 http_status= 200 finish= stop`（rc 0）。

## D7 — `--change-shape` 裁定缺失（§0 一刀切 vs §4.1 必需）

- **before**：L61「不 `--change-shape`」是全 brief 唯一出现处；§4.1 候选启动行不带旗（transcript：sizing overlay
  改 context 后启动守卫必然拦）。A′ 时协调员已裁「候选启动带一次、恢复绝不带」，未落 brief。
- **after**：§0 硬规则改为——**仅 §4.1 的候选启动这一行带 `--change-shape`；§5.x/§7.1 恢复行绝不带**，并写明
  全 brief 恰两处 `cluster start`。§4.1 行加旗：`…cluster start --replace --change-shape --apply…`；
  §7.1 恢复行保持不带；§9 预先授权同步（§4 节带旗括注「唯一带旗的一行」、第 7 节括注「不带旗」）。
- **钉**：`d7-change-shape-ruling`：恰 2 行 `./bin/spark … cluster start --replace`；恰 1 行带旗且是臂文件行；
  恰 1 行不带旗且从 `config/cluster.json` 起；§0 的裁定句在。
- **内建变异**（2）：a) 候选行去旗 → 唯一 FAIL `d7-change-shape-ruling (2 start lines; flagged 0; unflagged 1)`；
  b) 恢复行加旗 → 唯一 FAIL `(… flagged 2; unflagged-from-config 0)`。
- **外部 argv[1] 变异**：两个方向各一 → rc 1，首条 FAIL 同名，detail 分列。

## 非 §3 新看到（实证 + 不顺手修）

1. **恢复块读已删目录（§7.1，会真失败）**：7.0 步骤四在清单核对通过后 `rm -rf …/receipts/head`（节点侧 `$RH`
   整目录），而 §7.1 恢复块首行 `PROD_SHA=$(cat "$RH/prod-sha.txt")`、后文 `ssh … "RH=…"` 块仍引用 `$RH`——
   在唯一正常路径（7.0 成功）上 `cat` 必失败，`set -e` 下恢复块死在生产已停之时。修法要动 §7 的结构
   （`PROD_SHA` 改由 1.3b 的本机回执 `1-prod-sha.txt` 读，或 7.0 只清 `$RH` 的内容、留目录壳给恢复块读
   `prod-sha.txt` 后再删），超出本单「§3 清单内的修正」授权，**未改，报协调员裁定**。本轮新钉不含此条。
2. **`echo` 粘连（§4.2 修前行内既有）**：修前 L373 `…grep -c DEV_MODE)"cs114=…`——`gmu=` 段 echo 的收引号与
   `cs114=` 之间无空格，修前该段若能跑会把两数打成一段。D3 重写该行时已消除（现状行 `dev=$(…)"` 收尾后由
   `;` 分隔，不再粘连）。
3. **4.1 引言句陈旧**：「A″ 改了 graph 捕集（16 个尺寸 vs 现状 20 个）」——A″ 实际是 **23 个尺寸**（20 + 104/112/114），
   与 §0 硬门 1 和臂 render 一致；引言句是 A′ 的残留。未改（超出 §3 清单；渲染 diff 已含 96→114 处，误导风险低，
   但建议协调员下次顺手改一句）。
4. **A′ 系 mem 回执是 stdout 捕获形态**：`.json` 文件内容是 `summary: {…}` 一行而非纯 JSON（见 D5 形态容错）。
   本轮 D5 钉两种形态都喂过。若协调员想让 A″ 的 `mem-600k.json` 可被纯 `json.loads` 读，脚本已写干净 JSON 到
   `$RH`（`memprobe_600k_x19.py` L190-191），无需改。

## 交付核对

- A. 提交：单提交，父 = `8cb855a732`，不 amend；含 `window-brief.md`、`brief_check.py`、本回执。未推。
- B. 基线：59 PASS / 0 FAIL / 28 变异 / rc 0 / 无 Traceback；拒绝桩下 rc 0、桩日志 0 行（子进程证明）。
- C. sanity 矩阵：4.2b 两表原文进 brief；checker 的执行版（synthetic 全 1 / negative 全 0）进 D3 钉。
- D. 每条钉：内建变异 FAIL 行原文 + 外部 argv[1] rc 与首条 FAIL，见各节（9 个外部变异全咬、各恰 1 FAIL）。
- E. render 不变：臂路径 `git diff` 空；重渲生产与臂 285 → 285 token，差异恰 5 处
  （223: 716800→600000、225: 16→19、235: 96→114、253: ladder 追加 104,112,114、257: 16288→16270），
  与入库 `render-diff.txt` 的 hunk 位点逐位一致。
- F. 未做：上述「非 §3 新看到」#1（§7.1 恢复块读已删 `$RH`）等协调员裁定；#3（4.1 引言 16 尺寸句）未改。


## 退回 1（第 8 条 + 3 条小项，父 15fd61b75a27）

### 第 8 条：7.1 恢复块从已被 7.0 删除的目录读 PROD_SHA

修法照裁定（Mac 侧来源，节点侧一行不动）：

- **1.3b 远端块不改**：`L176 'echo "$SHA" > "$RH/prod-sha.txt"'` 保留（节点侧证据）；
  `L177 'echo "prod_sha=$SHA"'` 不变。
- **1.3c（新增，本机）**：1.3b 期望段之后、§2 之前，新增本机断言块——
  `N=$(grep -c '^prod_sha=[0-9a-f]\{40\}$' …/local/1-prod-sha.txt)`，`[ "$N" = 1 ] || exit 3`，
  期望行 `prod_sha mac-side receipt ok`。「写了但没写对」在这里就响，不等恢复时。
- **7.1 opener**：`ssh sparkeb1a "PROD_SHA=$(sed -n 's/^prod_sha=//p' …/local/1-prod-sha.txt) bash -s" <<'EOF' | tee …`
  （与 L163 `WINDOW_SHA=$WINDOW_SHA` 同形态：Mac 侧展开、双引号串内、送入远端 env）；opener 里的
  `RH=\"\$HOME/…\"` 删除（7.1 不再读 `$RH`）。
- **7.1 首行**：`PROD_SHA=$(cat "$RH/prod-sha.txt")` 删除；`set -e` 后加
  `[ "${#PROD_SHA}" = 40 ] || { echo "ABORT: PROD_SHA not forwarded" >&2; exit 3; }`
  （`>&2` 保证消息走 stderr——`| tee` 只接 stdout；裁定文本没有 >&2，这是对裁定语义「stderr 含消息」的实现细节，
  行为与裁定一致）。
- **`$PROD_SHA` 的两处使用不变**（`checkout -q --detach $PROD_SHA`、四节点 `rev-parse` 比对行）。
- **why not「rm 挪后」**：7.0「核对通过才 rm」是退回 2 防丢回执的裁定，顺序不能倒；`prod_sha` 1.3b 即已知，
  恢复不该依赖生命周期只到 7.0 的临时文件。

**钉（D8，两颗：合并执行钉 + 本机门钉）**：

- `d8-restore-prodsha-mac-source`（合并执行钉，五臂）：
  (a) 全 brief `"\$RH/prod-sha.txt"` 引用恰 1 处且就是 1.3b 的写入行（7.1 块内 0 处，D8a）；
  (b) opener 形态 `PROD_SHA=$(sed -n 's/^prod_sha=//p' …1-prod-sha.txt)` 恰 1、块首 3 行内含
  `[ "${#PROD_SHA}" = 40 ]` 断言（D8b）；
  (c) 顺序：写入行号 < 7.1 opener 行号 且 < 7.0 rm 行号（D8c）；
  (d) **真跑**（ssh 桩先于 PATH）：`PROD_SHA=""` → rc 3 且 stderr 含 `PROD_SHA not forwarded` 且桩零调用；
  40 位值 → 不 abort（D8d）。
- `d8b-mac-receipt-gate`：1.3c 的 `N=$(grep -c '^prod_sha=…` 门行恰 1。

**变异原文（内建 3 + 外部 5）**：

| 变异 | 改动 | 结果 |
| --- | --- | --- |
| 内建 `d8a-restore-no-rh-read` | 断言行换回 `PROD_SHA=$(cat "$RH/prod-sha.txt")` | FAIL d8-restore-prodsha-mac-source ($RH reads 1, assert False, …) |
| 内建 `d8b-assert-dropped` | 删长度断言 | FAIL d8-restore-prodsha-mac-source (assert False, exec: empty did not abort…) |
| 内建 `d8c-write-order` | `echo "$SHA" > /dev/null` | FAIL d8-restore-prodsha-mac-source (order write<707 False) |
| 外部 a（裁定 a） | 7.1 改回 `$RH` 读 | rc 1：`FAIL d8-restore-prodsha-mac-source (openers 1, $RH reads 1, assert False, order write<707 rm-before True, exec…)` |
| 外部 b（裁定 b） | 写入行挪到 rm 之后（置空） | rc 1：同钉，order 臂咬 |
| 外部 c（裁定 c） | 断言删掉 | rc 1：同钉 assert+exec 臂咬（桩上真跑不 abort 时也咬） |
| 外部 d | `23 个尺寸` 换回 `16 个尺寸` | rc 1：`FAIL brief-bootintro-23-sizes (23 个尺寸 count=1, 16 个尺寸 count=1)` |
| 外部 e | 1.3c 门行的 grep 目标破坏 | rc 1：`FAIL d8b-mac-receipt-gate (0 Mac-side prod_sha gate lines (1.3c))` |

**D8d 桩上实证（本回执原始输出）**：

```
--- empty PROD_SHA ---
ABORT: PROD_SHA not forwarded      (stderr)
rc=3
--- 40-hex PROD_SHA ---
rc=0                                (cd 在 Mac 上自然失败——Mac 无 /Users/colin/nvmodels；节点上是检出目录)
stub log: never created
```

### 3 条小项

1. **4.1 引言「16 个尺寸」→「23 个尺寸 = 现状 20 个 1..96 + 追加 104/112/114」**（说明文字级）；
   字面钉 `brief-bootintro-23-sizes`（`23 个尺寸` ≥1 且 `16 个尺寸` =0）。
2. **echo 粘连**（修前 L373 `…grep -c DEV_MODE)"cs114=…`）：D3 重写该行时已消除——现状行 `dev=$(…)` 后由
   引号收尾、无粘连；本轮复核确认无需再改。
3. **A′ 系 mem 回执是 stdout 捕获形态**：D5 的形态容错已处理（`.json` 剥 `summary: ` 前缀、`.full.json` 直读），
   6 份回执逐份 rc 0 复跑通过；脚本本身写干净 JSON 到 `$RH`，brief 无需再改。

### 基线（本轮修完）

`python3 brief_check.py` → **62 PASS / 0 FAIL / rc 0**；变异表 27 条内建（24 + D8×3）全咬，
外部 9（退回 0 轮）+ 5（本轮）= 14 个外部变异全咬、各恰 1 FAIL。计数算术：59 + D8 两颗 + bootintro 一颗 = 62。
拒绝桩下 rc 0、桩零调用（日志文件未创建）。5.3 打印器对 A′ 6 份回执仍逐份 rc 0；
render 回归 285→285、差异恰 5 处（223/225/235/253/257）、臂 `git diff` 空。


## 退回 2（d8b 改执行型，父 e98d7bf477）

**改动**：仅 `brief_check.py`（brief 未动——1.3c 文本本来是对的）。`d8b-mac-receipt-gate` 从存在性钉改为执行钉：
按 fence（```sh 且下一行以 `N=$(grep -c '^prod_sha=` 开头）定位 1.3c 块体，把块内回执路径逐字替换为临时文件，
三输入真跑：

| 输入 | 须 | 实测 |
| --- | --- | --- |
| 0 行 `prod_sha=`（文件空） | rc 3，ABORT 行含 `expected 1` | rc 3，stdout `ABORT: 1-prod-sha.txt has 0 prod_sha lines, expected 1; …` |
| 2 行合法 `prod_sha=<40hex>` | rc 3 | rc 3，stdout `… has 2 prod_sha lines, expected 1; …` |
| 恰 1 行合法 | rc 0，stdout 含 `prod_sha mac-side receipt ok` | rc 0，stdout `prod_sha mac-side receipt ok` |

（实现细节：brief 的判定行 echo 到 **stdout**——窗口 worker 从 tee 回执里读它；钉的断言按 rc 3 + stdout 含
`expected 1` 判，不硬性要求 stderr。）临时回执目录用后即删（`ls /tmp | grep -c d8b-gate` = 0）。

**FAIL 行形态**（基线过时为 `… exec rcs=[3, 3, 0] (expect [3, 3, 0]) (executed ok)`；失配时三个 rc 全进 FAIL 行）。

**内建变异（新增两条，均恰 1 FAIL 且是 d8b 那行）**：

- `d8d-gate-true`（协调员那条：`exit 3` → `true`）：
  `MUTATION PASS d8d-gate-true: FAIL d8b-mac-receipt-gate (1 Mac-side prod_sha gate lines (1.3c); exec rcs=[0, 0, 0] (expect [3, 3, 0]); an abort case exited 0 (stdout=ABORT: 1-prod-sha.txt has 0 prod_sha lines, expected 1; rest); an abort case exited 0 (stdout=… has 2 prod_sha lines …); abort cases must exit 3, got [0, 0])`
- `d8e-gate-accepts-two`（`[ "$N" = 1 ]` → `[ "$N" -ge 1 ]`）：
  `MUTATION PASS d8e-gate-accepts-two: FAIL d8b-mac-receipt-gate (1 Mac-side prod_sha gate lines (1.3c); exec rcs=[3, 0, 0] (expect [3, 3, 0]); an abort case exited 0 (stdout=prod_sha mac-side receipt ok); abort cases must exit 3, got [3, 0])`

**协调员变异（argv[1] 副本、任务书旁）**：`exit 3 → true` → **rc 1**，
`FAIL d8b-mac-receipt-gate (1 Mac-side prod_sha gate lines (1.3c); exec rcs=[0, 0, 0] (expect [3, 3, 0]); an abort case exited 0 …)`——退回 1 时这一变异 62 全绿的洞已闭合。

**基线（本轮修完）**：`brief_check.py` rc 0、**62 PASS / 0 FAIL**、变异表 30 条内建（28 + d8d + d8e）全咬；
拒绝桩下 rc 0、桩零调用（日志文件未创建）；brief `bash -n` 全绿（本轮未触碰）；render 本钉不涉渲染输入，未重跑（臂未动，
前轮 285→285 恰 5 处的回归证据不受影响）。临时目录清理后 `git status` 仅 `brief_check.py` 与回执两文件。


## 退回 3（4.2b 输入形态与模式不匹配 = 第 9 条，父 e977040d7e）

**改动**：`window-brief.md` 仅 4.2b 块内两行 render 输入 + 一段注释（to_cmd 包装）；`brief_check.py` 新增执行型钉
`d9-sanity-input-shape` + 两条内建变异；4.2 门本体、期望行、1.3c/7.1/7.0、臂全部未动。

**修法**（照协调员定法）：4.2b 的 `PROD` / `ARM` 先经
`to_cmd() { python3 -c 'import json,sys; print(json.dumps(sys.argv[1:], separators=(",", ":")))' "$@"; }`
转成 docker `{{json .Config.Cmd}}` 的紧凑 JSON 形态再喂 `gate_counts`。`separators=(",", ":")` 必须显式：
默认分隔符逗号后带空格，七钉全 0（实测）。

**Mac 上三行 gate_counts 输出原文**（站点 node map 从 `../site-on-main/config/` 拷入、用完删；render argv 恰 285）：

```
prod render: len600k=0 seqs19=0 kv=1 kvrow=1 cs114=0 thr16270=0 dev=0      ← 与期望 L442 逐项同
arm  render: len600k=1 seqs19=1 kv=1 kvrow=1 cs114=1 thr16270=1 dev=0      ← 与期望 L443 逐项同
（synthetic 行不变：全部 1、dev 0）
```

对照（同一 render，未包装 / 默认分隔符）：两行全 0——退回原因的形态失配被钉当场复现。

**钉 `d9-sanity-input-shape`（执行型）**：在 Mac 上真跑两个 render（node map 自行拷贝/清理，不碰节点），
并**执行 brief 自己的 to_cmd 行**（不是重实现——变异改了 separators 或去掉包装，钉跑的就是坏的），
要求 arm 行六钉全 1 且 dev 0、prod 行恰 kv/kvrow 为 1 其余 0；任一失配把两行打进 FAIL。

**变异原文**：

- 内建 `d9a-no-to-cmd`（去掉 to_cmd 包装）：
  `MUTATION PASS d9a-no-to-cmd: FAIL d9-sanity-input-shape (4.2b must wrap both renders with to_cmd (one PROD= and one ARM= line))`
- 内建 `d9b-default-separators`（`json.dumps(sys.argv[1:], separators=(",", ":"))` → `json.dumps(sys.argv[1:])`）：
  `MUTATION PASS d9b-default-separators: FAIL d9-sanity-input-shape (arm=len600k=0 seqs19=0 kv=0 kvrow=0 cs114=0 thr16270=0 dev=0; prod=len600k=0 seqs19=0 kv=0 kvrow=0 cs114=0 thr16270=0 dev=0; arm row must be all-1/dev-0 and prod row kv+kvrow only; got arm all-1=False dev0=True prod-shape=False)`
- 外部 a（协调员 (a)，argv[1]）：去 to_cmd 包装 → rc 1、恰 1 FAIL d9。
- 外部 b（协调员 (b)，argv[1]）：默认分隔符 → rc 1、恰 1 FAIL d9（同上内建行的形态，三行俱在）。

**基线（本轮修完）**：rc 0、**63 PASS / 0 FAIL**、变异表 32 条内建（30 + d9a + d9b）全咬；四拒绝桩零调用；
render 回归 285→285 恰 5 处（223/225/235/253/257），臂 `git diff` 空。


## 退回 4（d9 只守 PROD= 一行、ARM= 可拆而不报 = 第 10 条，父 9adf571c98）

**改动**：仅 `brief_check.py`（brief 未动）。d9 重构为两段：

- **守卫**：`PROD=` 与 `ARM=` 两行都须以 `$(to_cmd $(` 开头、各恰 1（出现裸 `$(./bin/spark … render` 行即 FAIL），
  note 指名哪一行（`PROD=0 wrapped, 1 bare` / `ARM=0 wrapped, 1 bare`）；`to_cmd() {` 定义恰 1。
- **执行**：按 `gate_counts() {` 唯一定位 4.2b 块，把块内 **`gate_counts` 定义 + `to_cmd` 定义 + `PROD=` + `ARM=` 四段
  逐字节原文**拼进一个 `bash -c`，末尾 `printf '%s\n' "prod: $(gate_counts "$PROD")"` / `arm:`——检查器不再自行构造
  任何 `to_cmd` 调用，节点上喂 `gate_counts` 的形态就是这两行跑出来的形态。判定不变（arm 六钉全 1 dev 0、
  prod 恰 kv/kvrow），FAIL 行带两行原文。站点 node map 拷入/用完删，树干净。

**基线两行 gate_counts 输出**（Mac，render argv 恰 285）：

```
prod render argv=285: len600k=0 seqs19=0 kv=1 kvrow=1 cs114=0 thr16270=0 dev=0
arm render argv=285: len600k=1 seqs19=1 kv=1 kvrow=1 cs114=1 thr16270=1 dev=0
```

**四个 d9 变异的 FAIL 行原文**（全部恰 1 FAIL 且是 d9）：

```
MUTATION PASS d9a-no-to-cmd: FAIL d9-sanity-input-shape (PROD=0 wrapped, 1 bare) [62 PASS, 1 FAIL]
MUTATION PASS d9c-arm-unwrapped: FAIL d9-sanity-input-shape (ARM=0 wrapped, 1 bare) [62 PASS, 1 FAIL]
MUTATION PASS d9d-prod-unwrapped: FAIL d9-sanity-input-shape (PROD=0 wrapped, 1 bare) [62 PASS, 1 FAIL]
MUTATION PASS d9b-default-separators: FAIL d9-sanity-input-shape (arm=len600k=0 seqs19=0 kv=0 kvrow=0 cs114=0 thr16270=0 dev=0; prod=len600k=0 seqs19=0 kv=0 kvrow=0 cs114=0 thr16270=0 dev=0; arm row must be all-1/dev-0 and prod row kv+kvrow only; got arm all-1=False dev0=True prod-shape=False) [62 PASS, 1 FAIL]
```

**协调员变异（argv[1] 副本、任务书旁）**：拆 `ARM=` 包装 → **rc 1**，
`FAIL d9-sanity-input-shape (ARM=0 wrapped, 1 bare)`——退回 3 时这条 63 全绿的洞闭合。

**基线（本轮修完）**：rc 0、**63 PASS / 0 FAIL**、变异表 34 条内建（32 + d9c + d9d）全咬；四拒绝桩零调用；
render 回归 285→285 恰 5 处（223/225/235/253/257），臂 `git diff` 空。
