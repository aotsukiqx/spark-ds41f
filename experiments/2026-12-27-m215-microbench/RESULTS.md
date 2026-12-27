# RESULTS — item 160 m215 kit v4（selftest 读驱动名字的作用域缺陷）…（v5 追加节见下；v6 追加节见下下；r2b 真跑中止见 receipts/1227b-m215-r2b/RESULTS.md）

---
# RESULTS 追加 — item 160 m215 kit v6（K5：create 行挂生产 /hub 只读 bind）

（追加于 2026-12-27 23:14 CST；本节基线：`aotsukiqx/600k-c19-prep` @ `203339a71`
（r2b 回执提交）。纯离线：未碰节点、未碰生产、未推 fork；只改 `scripts/side_container.sh`
（create 行加一条 `-v`）+ `scripts/kit_check.py`（K5）+ README（§5 两句、§6 钉表
一行）+ 本文件。r2b 第 0 步 selftest `FileNotFoundError(2)` 的失败层（并排容器零
挂载、生产 Binds 挂 `/hub`、checkpoint 476 GB 不可 cp）→ 唯一修法：与生产容器同一
bind `-v /home/colin/nvmodels:/hub:ro`，只读，selftest/ab 共用同一 create 行。）

## v6.1 先红（K5 已落、修复未应用时，本机复现）

`env -i PATH=<ssh/scp/sftp/rsync 拒绝桩>:/usr/bin:/bin python3.12 scripts/kit_check.py`
（python3.12，同 v4/v5 形态；桩日志 0 行）。当前树（零 `-v`）两行原文：

```
FAIL kit-sidecar-hub-bind (selftest: creates=1 hubs=[]; ab: creates=1 hubs=[])
-- baseline: 23 PASS, 1 FAIL --
```

26 条旧变异无一松动；四条 K5 变异此时 `mutation target occurs 0 times`（修复行
还不存在，变异锚不上——属红基线的预期形态，可判性在修后树证，同 v4 的处理）。

## v6.2 修法（一处挂载，两模式覆盖）

`side_container.sh` create 行紧跟 `--memory=8g` 加一行：

```bash
  -v /home/colin/nvmodels:/hub:ro \
```

`selftest` 与 `ab` 走同一 create 行，一处改动两侧都覆盖；ab 分支 `-c` 串逐字节未动
（与 `203339a71` 的 L46 `EXEC=` 行 md5 同为 `340a3268…`，`kit-sidecar-ab-mode-unchanged`
修后 PASS）。`--cpuset-cpus`、`--memory=8g`、镜像名、三条 `-e`、`docker cp`、
`docker rm -f m215-ab`、身份前后读全部未动；脚本 diff 恰两处（注释行 + 这一条 `-v`）。

## v6.3 K5 `kit-sidecar-hub-bind`（执行型）

用 v5 修好的 `sidecar_run`（argv[1] 副本真跑副本），拒绝桩上分别真跑 `selftest` 与
`ab` 两模式；每模式断言：stub 记录的 create argv 恰 1 次，且 argv 里 `-v`/`--volume`
的值恰有 1 个、逐字等于 `/home/colin/nvmodels:/hub:ro`。任一模式不过 →
`FAIL kit-sidecar-hub-bind (<mode>: creates=<n> hubs=[…])`。

修后绿色基线（同一 env -i + 拒绝桩形态，桩日志 0 行，rc 0）：

```
PASS kit-sidecar-hub-bind
-- baseline: 24 PASS, 0 FAIL --
MUTATION PASS kit-sidecar-hub-bind-rw: FAIL kit-sidecar-hub-bind
MUTATION PASS kit-sidecar-hub-bind-duplicated: FAIL kit-sidecar-hub-bind
MUTATION PASS kit-sidecar-hub-bind-wrong-source: FAIL kit-sidecar-hub-bind
MUTATION PASS kit-sidecar-hub-bind-selftest-only: FAIL kit-sidecar-hub-bind
-- total: 0 problems --
```

30 条内建变异各恰咬其目标钉，26 条旧变异无一松动（上表完整原文见
`/tmp/m215-k5-green-baseline.txt`，四条 K5 变异行已摘录如上）。

## v6.4 本单八行收敛表（§2，argv[1] 外部副本判定，全部本机复跑）

| 输入 | selftest | ab |
| --- | --- | --- |
| 当前树（零 `-v`，= `203339a71` 原文） | RED（creates=1 hubs=[]） | RED（creates=1 hubs=[]） |
| `+ -v /home/colin/nvmodels:/hub:ro` | **GREEN** | **GREEN** |
| `:rw` | RED（hubs=['…:/hub:rw']） | RED（同左） |
| 同一条 `-v` 两次 | RED（hubs=[ro, ro]） | RED（同左） |
| 错源 `/home/colin/other` | RED（hubs=['…other:/hub:ro']） | RED（同左） |
| 只 selftest 挂（ab 失挂） | GREEN | RED（ab: creates=1 hubs=[]） |

argv[1] 判定行原文（六个外部副本，`/tmp/m215-conv/`）：

```
== row1-prefix rc=1 ==
FAIL kit-sidecar-hub-bind (selftest: creates=1 hubs=[]; ab: creates=1 hubs=[])
== row2-fixed rc=0 ==
PASS kit-sidecar-hub-bind
== row3-rw rc=1 ==
FAIL kit-sidecar-hub-bind (selftest: creates=1 hubs=['/home/colin/nvmodels:/hub:rw']; ab: creates=1 hubs=['/home/colin/nvmodels:/hub:rw'])
== row4-twice rc=1 ==
FAIL kit-sidecar-hub-bind (selftest: creates=1 hubs=['/home/colin/nvmodels:/hub:ro', '/home/colin/nvmodels:/hub:ro']; ab: creates=1 hubs=['/home/colin/nvmodels:/hub:ro', '/home/colin/nvmodels:/hub:ro'])
== row5-wrongsrc rc=1 ==
FAIL kit-sidecar-hub-bind (selftest: creates=1 hubs=['/home/colin/other:/hub:ro']; ab: creates=1 hubs=['/home/colin/other:/hub:ro'])
== row6-selftestonly rc=1 ==
FAIL kit-sidecar-hub-bind (ab: creates=1 hubs=[])
```

行 6 上 selftest GREEN（K5 每模式独立判定，恰好钉死「只给一边加」的修法）。

## v6.5 其余证据

- `git log --oneline 203339a71..HEAD`：恰 1 个提交（本提交）；`git diff --stat
  203339a71..HEAD`：只 `side_container.sh`、`kit_check.py`、README.md、RESULTS.md
  四文件。
- `bash -n scripts/side_container.sh` 过。
- `kit-receipt-paths` 仍 PASS：nvmodels 仍被禁——K5 的豁免只覆盖 create 行
  `-v`/`--volume` 后的 bind 值本身（可执行行上先剥离该 bind 再扫 nvmodels），
  写路径禁令不变。
- `kit-sidecar-ab-mode-unchanged` PASS（对 `ab` 与无参真跑，`-c` == 968b866b9 串）。
- 全程未碰 `ab_interleave.py`、`selftest_scales.py`、`precheck.sh` 一字。

## v6.6 未做 / 未核（不变，只能节点答）

- 真 scale 字节统计、F9 容器身份、真 scale 过两侧 `prepare_weights`——窗口第 0 步
  `side_container.sh selftest` 证；本修法是否让 `/hub/DeepSeek-V4.1-Flash-1214`
  在侧容器内可达，只有 r2c 窗口的 selftest 能答。
- 挂载后 `/hub` 只读、与生产容器并排读同一份字节——容器内实际挂载结果（docker
  run 层语义）只有窗口能证；K5 断言的是 create argv 这一跳。

（以下为 v5 节，未动）

---
# RESULTS — item 160 m215 kit v4（selftest 读驱动名字的作用域缺陷）

---

# RESULTS 追加 — item 160 m215 kit v5（K4：容器边界上的 `-e`）

（追加于 2026-12-27 22:33 CST；本节基线：`aotsukiqx/600k-c19-prep` @ `b37410066`
kit v4。纯离线：未碰节点、未碰生产、未跑任何 tilelang/torch/编码器；只改
`scripts/kit_check.py` + README 两处——§5 运行顺序一句、§6 钉表一行。）

## v5.1 协调员的逃逸先红（v4 检查器，本机复现）

对照面：v4 树的 `kit_check.py` + 当前（与 v4 逐字节相同）的 `side_container.sh`
在 /tmp 重组 v4 镜像布局，对两个变异副本跑 argv[1] 判定：

```
== v4 checker on /tmp/m215-sc-renamed.sh: rc=0, FAIL count: 0 ==
== v4 checker on /tmp/m215-sc-deleted.sh: rc=0, FAIL count: 0 ==
```

即协调员在 v4 树上复现的「落地 2 行、bash -n 过、kit_check rc 0、零 FAIL」在本机
同形成立——K4 要守的容器边界跳变，v4 结构上守不到。

## v5.2 K4 `kit-sidecar-env-crosses-docker`（执行型，不是字面匹配）

selftest 模式、docker 模拟桩、调用方导出
`M215_CHECKPOINT_DIR=/hub/DeepSeek-V4.1-Flash-1214`（= `CKPT_DEFAULT`），
真跑 `side_container.sh selftest`；断言 stub 记录的 create argv 恰 1 次、含
`-e M215_CHECKPOINT_DIR=` 且值等于调用方导出的非空值。收敛表三输入逐行原文：

```
== input 1: current tree (v5, K4 present): script rc=0, 1 create ==
   create argv: create --name m215-ab --gpus all --cpuset-cpus=0-4,10-14 --memory=8g --entrypoint bash -w /probe -e PROBE_OUT=/probe/out -e PROBE_CAND=/probe/cand -e M215_CHECKPOINT_DIR=/hub/DeepSeek-V4.1-Flash-1214 spark-ds41f:copy31-image-1 -c exec /usr/bin/python3.12 /probe/selftest_scales.py --out /probe/out/selftest.json
== input 2: -e M215_CHECKPOINT_DIR= renamed to -e M215_DISABLED=: script rc=0, 1 create ==
   create argv: create --name m215-ab --gpus all --cpuset-cpus=0-4,10-14 --memory=8g --entrypoint bash -w /probe -e PROBE_OUT=/probe/out -e PROBE_CAND=/probe/cand -e M215_DISABLED=/hub/DeepSeek-V4.1-Flash-1214 spark-ds41f:copy31-image-1 -c exec /usr/bin/python3.12 /probe/selftest_scales.py --out /probe/out/selftest.json
== input 3: whole -e M215_CHECKPOINT_DIR= segment deleted: script rc=0, 1 create ==
   create argv: create --name m215-ab --gpus all --cpuset-cpus=0-4,10-14 --memory=8g --entrypoint bash -w /probe -e PROBE_OUT=/probe/out -e PROBE_CAND=/probe/cand spark-ds41f:copy31-image-1 -c exec /usr/bin/python3.12 /probe/selftest_scales.py --out /probe/out/selftest.json
```

两个变异副本走 argv[1] 外部副本路径判定（rc 1，恰一颗 FAIL）：

```
== /tmp/m215-sc-renamed.sh rc=1 ==
FAIL kit-sidecar-env-crosses-docker (create argv carries no -e M215_CHECKPOINT_DIR= -- the caller's export dies at the docker boundary)
== /tmp/m215-sc-deleted.sh rc=1 ==
FAIL kit-sidecar-env-crosses-docker (create argv carries no -e M215_CHECKPOINT_DIR= -- the caller's export dies at the docker boundary)
```

## v5.3 顺带修（本钉使然）：sidecar 真跑此前无视 argv[1] 副本

v4 的 `sidecar_run`（`kit-sidecar-has-selftest-mode` / `ab-mode-unchanged` /
`rejects-unknown-mode` / K4 四个真跑共用的执行路径）无视 `ov`——挂上去的
`side_container.sh` 副本真跑的仍是树上的原件（v4 的两条 sidecar 内建变异咬对，
只因 `check_with_override` 把副本临时写到真实路径）。已改为与 `docker_form`
同规：`ov` 有副本时真跑副本（副本的 `$HERE` 由 kit 原驱动陪跑）。外部副本判定
从此测量副本本身——v5.2 两行红由此咬得准。

## v5.4 全绿（env -i + 拒绝桩形态，桩日志 0 行）

```
-- baseline: 23 PASS, 0 FAIL --
MUTATION PASS kit-sidecar-env-renamed-to-disabled: FAIL kit-sidecar-env-crosses-docker
MUTATION PASS kit-sidecar-env-deleted: FAIL kit-sidecar-env-crosses-docker
-- total: 0 problems --
```

22 条旧变异无一松动，26/26 各恰咬其目标钉；`py_compile scripts/kit_check.py` 过，
`bash -n` side_container.sh / precheck.sh 过，树净（仅两文件入库提交）。
ab `-c` 串钉（`kit-sidecar-ab-mode-unchanged`）PASS——未动。

## v5.5 未做 / 未核（不变，只能节点答）

- 真 scale 字节统计、F9 容器身份、真 scale 过两侧 `prepare_weights`——窗口第 0 步
  `side_container.sh selftest` 证。
- K4 断言 create argv 恰一次携带且值 == 调用方导出；容器内进程最终读到的值
  （docker run 层语义）只有窗口能证。

（以下为 v4 节，未动）

---
# RESULTS — item 160 m215 kit v4（selftest 读驱动名字的作用域缺陷）

日期：2026-12-27 22:19 CST（`date` 取）。基线：`aotsukiqx/600k-c19-prep` @
`35ab85c2d864f00c3b82e66a47fe00c10cccea8d`（r2 回执提交，未修树）。纯离线：本单
全程未碰节点、未碰生产、未跑任何 tilelang/torch/编码器。

## 1. 先红（在未修的 35ab85c2d8 生产文件上跑新检查器）

新钉先落（`kit_check.py` v4），**修复未应用时**就地取红证（`env -i PATH=<ssh/scp/sftp/rsync
拒绝桩>:/usr/bin:/bin python3.12 scripts/kit_check.py`；桩日志 0 行）。原文：

```
FAIL kit-selftest-reads-module-scope (CHECKPOINT_DIR -> inside main() L203; read_scale_bytes -> inside main() L209; SCALE_TENSORS -> inside main() L204)
FAIL kit-selftest-no-driver-attr-write (selftest_scales.py L54: writes driver.CHECKPOINT_DIR)
FAIL kit-selftest-checkpoint-one-source (driver CHECKPOINT_DIR binds no os.environ source -- nothing the selftest exports reaches it; --checkpoint never reaches the driver before load_module (L52) -- a second truth)
```

K1/K2 与协调员在 Mac 上的收敛判据逐字一致（L203/204/209 → main；K2 咬 L54）。
K3 在坏树上红属预期（旧树两套 checkpoint 真相：selftest `--checkpoint` 只落进对
模块对象的赋值，从不进驱动）。同跑的内建变异表在红基线上不可判（每条变异 RUN
都额外带着 K1/K2/K3 的基线红）——先红证据以基线 FAIL 行为准，变异表的可判性在
修后树证（下节）。

## 2. 修法

- `ab_interleave.py`：`CHECKPOINT_DIR`（env `M215_CHECKPOINT_DIR` 或
  `/hub/DeepSeek-V4.1-Flash-1214`）、`SCALE_TENSORS`、`read_scale_bytes` 从
  `main()` 体内提到模块顶层（紧随 `TOL` 之后；`read_scale_bytes` 自包含——读
  模块级 `CHECKPOINT_DIR`，不依赖任何 `main()` 局部变量）。`main()` 内原三段
  定义删除，调用点（`synth_scales`）不变——顶层名可见，逐字节行为不变。
- `selftest_scales.py`：删 `driver.CHECKPOINT_DIR = args.checkpoint`（v3 死存储）；
  `os.environ["M215_CHECKPOINT_DIR"] = args.checkpoint` 在 `load_module` **之前**
  执行——`--checkpoint` 成为通往驱动唯一 env 源的桥，不再是第二真相。
- `side_container.sh`：create 行加
  `-e M215_CHECKPOINT_DIR="${M215_CHECKPOINT_DIR:-/hub/DeepSeek-V4.1-Flash-1214}"`
  （默认 = 容器内同路径）。**ab 分支 `-c` 串逐字节未动**——
  `kit-sidecar-ab-mode-unchanged` 钉（对 `ab`/无参两种 argv 真跑桩容器，
  断言 `-c` == 968b866b9 的 L46 串）在修后树 PASS，拒绝桩上证实。

## 3. 新钉（ast，`kit_check.py` v4；20 钉 → 22 钉）

| 钉 | 咬什么 |
| --- | --- |
| `kit-selftest-reads-module-scope`（K1） | selftest 从动态加载驱动模块读/写的每一个 `.attr`，必须是驱动**顶层** def/class/assign/import 名；缺失名按「定义所在函数 + 行号」打印（守卫体内、`if __name__` 下的顶层赋值仍算顶层；函数体内的绑定按内层函数归属） |
| `kit-selftest-no-driver-attr-write`（K2） | selftest 出现 `driver.<name> = …` 即 FAIL，打印行号 |
| `kit-selftest-checkpoint-one-source`（K3） | checkpoint 路径只许一个 env 源（驱动顶层 `CHECKPOINT_DIR` 绑定读的 `M215_CHECKPOINT_DIR`）；selftest 的 `--checkpoint` 只许在 `load_module` 之前桥接导出，不导出/后导出 = 第二真相即红 |

配套内建变异（各对坏代码咬，修后树 RUN PASS）：

```
MUTATION PASS kit-scope-read-scale-bytes-into-main: FAIL kit-selftest-reads-module-scope
MUTATION PASS kit-selftest-driver-attr-write-added: FAIL kit-selftest-no-driver-attr-write
```

- M-K1 把缺陷**原样造回**：顶层 def 摘除 + 同一文本缩进后插回 `main()` 体内
  （两条有序替换，变异引擎为此扩展为多段顺序替换，每段仍要求唯一命中）。
  咬合形态（探针运行原文）：`kit-selftest-reads-module-scope (read_scale_bytes -> inside main() L88)`——
  FAIL 行同时含 `read_scale_bytes` 与 `main`。
- M-K2 往 selftest 插 `driver.CHECKPOINT_DIR = "/x"`：咬合形态
  `kit-selftest-no-driver-attr-write (selftest_scales.py L61: writes driver.CHECKPOINT_DIR)`。

## 4. 修后全绿

同一 env -i + 桩形态（桩日志 0 行），`python3.12 -m py_compile` 三文件过，
`bash -n` side_container.sh / precheck.sh 过：

```
-- baseline: 22 PASS, 0 FAIL --
MUTATION PASS kit-scope-read-scale-bytes-into-main: FAIL kit-selftest-reads-module-scope
MUTATION PASS kit-selftest-driver-attr-write-added: FAIL kit-selftest-no-driver-attr-write
-- total: 0 problems --
```

24/24 内建变异各咬其目标钉（v4 前的 22 条无一松动）。ab `-c` 串钉与
`kit-docker-form-executed`（含新增 `-e` 后整脚本在桩容器上真跑）全过。

## 5. 协调员自打变异预演（非本表变异，探针脚本 /tmp 下运行）

- (a) `SCALE_TENSORS` 挪回 `main()` → 唯一 FAIL：
  `kit-selftest-reads-module-scope (SCALE_TENSORS -> inside main() L227)`
- (b) 删掉 selftest 里 `M215_CHECKPOINT_DIR` 的设置行 → 唯一 FAIL：
  `kit-selftest-checkpoint-one-source (--checkpoint never reaches ['M215_CHECKPOINT_DIR'] before load_module (L58) -- a second truth)`

## 6. 未做 / 未核

- 不变（只能节点答）：真 scale 字节统计、F9 容器身份、真 scale 过两侧
  `prepare_weights`——窗口第 0 步 `side_container.sh selftest` 证。
- `read_scale_bytes` 顶层化后**读取行为未变**是从代码语义论证的（同函数体、
  同默认路径、同一 env 名；`synth_scales` 调用点与 `SCALE_TENSORS` 内容未动），
  编码器侧的真实执行只有窗口能证——Mac 不宣称（`kit-check-no-mac-gpu-claim` 守着）。
- 逐位门、`PAIRS`、交错逻辑、`side_container.sh` ab 分支未碰。

---

# RESULTS 追加 — item 160 重跑 r2b（kit v5 真跑，2026-12-27 22:39）

第 0 步 selftest 仍非 `ok`，硬门停：`selftest FAILED: FileNotFoundError(2, 'No such
file or directory')`（rc=4，receipt `ABORT-selftest-receipt.json`，A/B 未跑）。v3 的
作用域缺陷已移出失败链（selftest 成功读到驱动顶层名、按默认解析 checkpoint 后死于
第一次真实 I/O）；三行只读取证（create 行零挂载 / 生产 `Binds` 挂 `/hub` / 宿主
nvmodels 有 1214 checkpoint）把失败层钉在**并排容器无 `/hub` 挂载**。执行序、
非串线 sha256、偏离与未核清单全文见 `receipts/1227b-m215-r2b/RESULTS.md`；
kit_check 23 PASS + 26 变异 0 problems（`1-kit_check.txt`），生产身份前后与 F5
逐字同，节点零 `~/` 写入、零生产容器写动词。
