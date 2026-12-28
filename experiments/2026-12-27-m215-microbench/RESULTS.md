# RESULTS — item 160 m215 kit v4（selftest 读驱动名字的作用域缺陷）…（v5 追加节见下；v6 追加节见下下；r2c 真跑中止见下节；r2b 真跑中止见 receipts/1227b-m215-r2b/RESULTS.md）

---
# RESULTS 追加 — item 160 重跑 r2c（kit v6 真跑：selftest 在驱动 import torch 之前调 read_scale_bytes，NameError）

（追加于 2026-12-27 23:25 CST；窗口真跑于 kit v6 @ `bcf22a7f1a`（分支
`aotsukiqx/600k-c19-prep`，树净），本节基线同一棵树。逐字回执与全文：
`receipts/1227b-m215-r2c/RESULTS.md`；live tee 落 `_receipts/1227b-m215-r2c`
——任务书写的 r2 目录仍是 r2b 窗口原始 tee（已入库 r2b），覆盖会毁已入库证据，
按 r2b 先例落独立目录，已记为偏离。）

## r2c.1 结论

第 0 步 selftest 仍非 `ok`，硬门停：`selftest FAILED: NameError("name 'torch' is
not defined")`（rc=4，docker wait=4，receipt `ABORT-selftest-receipt.json`，
A/B 未跑，零 A/B 数据，连续第三次中止全停第 0 步）。失败层再推进一步：r2b 的
FileNotFoundError 已消失——v6 的 `-v /home/colin/nvmodels:/hub:ro` 在侧容器内
生效，checkpoint 索引与 shard 真实打开并读出；死亡点移到**执行序**——
selftest L61–63 在驱动 `import torch`（驱动 L155，`main()` 体内）之前调用顶层
`read_scale_bytes`，函数体 L87 `f.get_tensor(name).view(torch.uint8)` 求值时
容器进程的模块全局里还没有 `torch` 名字 → NameError。v4 把 scale 三名提到了
顶层，torch import 没有跟着提；r2 窗口之前该函数体从未执行过，缺陷因此一直
潜伏。darwin 平台守卫使这条路径在 Mac 上永不执行——检查器（24 钉，本轮
24 PASS / 30 变异 0 problems）与协调员事实表都无法在离线侧看到「运行序 vs
import 位置」这一类；实跑反馈即本窗产出。

## r2c.2 失败原文与佐证

```
selftest FAILED: NameError("name 'torch' is not defined")
```

receipt（容器内 /probe/out/selftest.json 读回）：

```json
{
 "checkpoint": "/hub/DeepSeek-V4.1-Flash-1214",
 "platform": "linux",
 "exception": "NameError(\"name 'torch' is not defined\")"
}
```

佐证（Mac 树静态核对，节点脚本 sha256 与其逐字同，`5-script-hash-compare.txt`）：
全 kit `import torch` 仅两处——驱动 L155（执行序在 scale 读取之后）、selftest
L82（执行序在本失败之后）；`read_scale_bytes` L72 顶层 def、L87 用 `torch.uint8`。
异常行与该执行序严格一致。瓶颈级证据（traceback）节点上没有——receipt 仍只记
`repr(exc)`（r2b 已标注的 kit 缺陷：回执不带文件名与栈）；未用硬门之外的任何手段
在节点上验证（无手动 python 探针、无容器 exec）。

## r2c.3 执行与现场

kit_check 24 PASS / 0 FAIL / 30 变异各咬其钉（`1-kit_check.txt`）；hold 不存在；
precheck `health 200` + 双 gauge rc=0，MemAvailable 21,600,176 kB ≈ 20.6 GiB
（F6 参考值，如实记录）；候选包 staged-ok（strip-components 单层剥）；三脚本 +
precheck sha256 与 HEAD 逐字同；selftest 失败后未重试未修未绕；生产身份前后与
F5 逐字同（`329a7d53ed16…` / `2026-12-27T09:25:39.476339588Z` /
`sha256:b159c80f8a3a…` / true），`docker ps -a` 仅 `spark-ds41f`，health OK；
节点 `~/` 未写、检出未写、`/tmp/m215-*` 原样留存（清理留协调员收尾定夺）。

## r2c.4 仍未答（只能窗口答）

(a) 真 checkpoint scale 过不过两侧编码器（四轮 r1/r2/r2b/r2c，编码器
`prepare_weights` 从未被执行到）；(b) `docker cp` 后 `/probe/cand` 路径拼装；
(c) 逐位门与配对差。本轮新增已答项：F8 量法复核成立（span 统计在编码器之前跑
通）；v6 `/hub` 挂载在侧容器内真实可达。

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

---

# RESULTS 追加 — m215 kit v7: K6 传递闭包钉 + 按 K6 输出修（r2c 之后，2026-12-27）

## 1. §2.2 收敛表复现（本 Mac、595acb835a 树、纯 ast /usr/bin/python3.12，原文）

```
== coordinator convergence table (§2.2) ==
row1 current tree      : {'read_scale_bytes': ['safe_open', 'torch']}
   with load lines     : {'read_scale_bytes': {'safe_open': 84, 'torch': 87}}
row2 both hoisted      : {}
row3 only torch hoisted: {'read_scale_bytes': ['safe_open']}
== §2.3 false-positive handling (E extended with log/sha) ==
naive (no f-string skip, no vararg): {'log': {'a': 102}, 'read_scale_bytes': {'safe_open': 84, 'torch': 87}}
shipped (option b: E scoped + *a registered): {'read_scale_bytes': ['safe_open', 'torch']}
TABLE-MATCH: YES
```

三行全部逐字对上协调员的表（§2.1 判据过，未触发时间盒停止条件）。行号取证：
`safe_open` 载入于 L84（from safetensors import 在 L78 函数体内）、`torch` 载入于
L87（import 在 main() L155 体内）——与协调员的事实清单一致。

## 2. §2.3 假阳性：选 (b)，理由带归因

归因实验（2×2：E 收不收 log/sha × `*a` 注册不注册）：

```
skip_fstrings=True  vararg=True  -> {'read_scale_bytes': ['safe_open', 'torch']}
skip_fstrings=True  vararg=False -> {'log': ['a'], ...}     ← 红在 vararg
skip_fstrings=False vararg=True  -> {'read_scale_bytes': ['safe_open', 'torch']}
skip_fstrings=False vararg=False -> {'log': ['a'], ...}     ← 同上
```

协调员报的 `{log: ['a']}` **不是 f-string 隐式局部**：`a` 是 `log(*a)` 的 vararg
形参（L101-102；JoinedStr-skip（方案 a）开着它照样红——那个 f-string 里根本没有
未解析名，被 `ast.walk` 误当 load 的是形参本身）。方案 (a)（跳过 JoinedStr/
FormattedValue）另有一个主动盲区：f-string 插值里真出现的未解析名会被跳过漏报。
交付形态 = 方案 (b) **加** vararg/kwarg 形参注册为局部：E 只收 selftest 真调的
函数（`driver.<attr>` 顶层 def），闭包沿函数体模块级调用传递展开；
`*a`/`**kw` 形参按普通参数计入局部。两条都进 K6 规则（`k6_closure_unresolved`）。
未带 `log: ['a']` 红进基线（25 PASS 里没有任何 log/sha 条目）。

## 3. K6 报了什么、修了哪几个名字（§3.1）

K6 在当前树报 `{read_scale_bytes: ['safe_open', 'torch']}`——恰两个名字，与协调员
的表同，**没有第三个**。按 K6 输出修：
1. `import torch`：main() 体内 L155 → 模块顶层（L41），`# noqa: E402` 去掉（顶层
   不再 E402；main() 体内无第二处 `import torch`，无重复可删）；evidence 里
   `01-import.json` 仍读 `torch.__version__`（同名模块全局）。
2. `from safetensors import safe_open`：read_scale_bytes 体内 L78 → 模块顶层（L40）。

修后 K6 复跑 = `{}`（kit_check.py `kit-driver-closure-toplevel` 钉在修后树断言
`{}`，见 §4）。read_scale_bytes/synth_scales 调用点、SCALE_TENSORS、side_container.sh、
ab 分支 `-c` 串（逐字节钉）全未动。

## 4. 钉「执行」证据（§2.4）

- K6 读 `ast.parse` 树；`hoist_imports` 变异按 `lineno`/`end_lineno` 搬语句
  （协调员 §2.4 的教训：文本切会切漏）。收敛表第 1、3 行做成内建变异
  `kit-k6-row1-broken` / `kit-k6-row3-only-torch`（从修后树按行重建坏形），
  各恰咬 `kit-driver-closure-toplevel`；变异副本的 verdict 原文：
  `{'read_scale_bytes': ['safe_open', 'torch']}`（row1）、
  `{'read_scale_bytes': ['safe_open']}`（row3）——逐字 = 协调员表的行。
- K6 走 argv[1] 副本：与 K4/K5 同一 `sidecar_run` 路径不适用（K6 是 ast 钉），
  但 argv[1] 的 overrides 链（`ov.get("ab_interleave.py", …)`）是同一规则——
  变异驱动副本喂进 `check(overrides=...)`，原始文件未动（`git status` 干净为证）。
- 内建变异共 32 条全咬各自目标钉（BITES 映射 26 条具名，其余按变异名自身钉）（v4 的 `kit-scope-read-scale-bytes-into-main`
  已随 docstring 更新，咬合形态不变：`FAIL kit-selftest-reads-module-scope`）。

```
-- baseline: 25 PASS, 0 FAIL --
MUTATION PASS kit-k6-row1-broken: FAIL kit-driver-closure-toplevel
MUTATION PASS kit-k6-row3-only-torch: FAIL kit-driver-closure-toplevel
-- total: 0 problems --   （env -i HOME=/tmp PATH=/usr/bin:/bin python3.12 scripts/kit_check.py，桩日志 0 行）
```

`bash -n` side_container.sh / precheck.sh 过；`py_compile` 三 .py 过；`git status`
干净（修后一次性提交，见 §5）。

## 5. 提交

分支 `aotsukiqx/600k-c19-prep`，父 `595acb835a`，只提交不推。改动：
`scripts/ab_interleave.py`（修）、`scripts/kit_check.py`（K6 钉+2 变异）、
`README.md`（§6 钉表行）。提交 sha 见交付行。

## 6. Mac/节点分工一句

K6 在 Mac 上验到：整条闭包链的名字解析（修前两行收敛表、修后 `{}`、变异咬合）；
**只有节点能答**：修后 selftest 第 0 步真跑（`import torch`/`safe_open` 真加载 +
两侧 `prepare_weights` 过编码器）与一切 GPU 时序——r2d 窗口（协调员起）是唯一路径。

## 7. r2d 真跑（2026-12-27 23:54–23:58 CST，v7 @ d4f001ee8）：第 0 步首次 `ok`，随即生产容器被外来 `docker kill` 中止

回执：Mac 侧 `_receipts/1227b-m215-r2d/`，仓内副本 `receipts/1227b-m215-r2d/`。
任务书写的 `_receipts/1227b-m215-r2` 是 r2b 窗口的 raw tee（文件 mtime 21:40–22:43），
按 r2c 先例写兄弟目录（偏离 1，0-date.txt 原文）。

### 7.1 过程与第 0 步（§3.1–5 全绿）

- kit_check（Mac 离线）：`-- baseline: 25 PASS, 0 FAIL --`、内建变异 32 条全咬、
  `-- total: 0 problems --`。任务书 §3.1 的「19 PASS」是 v2 旧基线，v4–v7 各轮
  新钉（K1–K6 及资源/双序钉）累计所致；「须全绿」按语义满足（偏离 2）。
- precheck（节点只读）：`health 200` + running/waiting 两 gauge，`precheck OK`
  rc 0；`MemAvailable 20.6 GiB`（= F6）。
- 候选暂存：`git archive spark-ds41f-1221 packages/spark_ds41 | ssh … tar -x
  --strip-components=1 -C /tmp/m215-cand` → `staged-ok`（F7 路径原样命中）。
- 脚本送达 sha256 Mac↔节点逐字同：side_container.sh `95ef8268…`、
  ab_interleave.py `e7fa54e5…`（v7 树）、selftest_scales.py `ac4ce640…`、
  precheck.sh `e2ca9765…`（5-script-hash-compare.txt）。
- **第 0 步 selftest（`NAME=m215-st`）rc 0，打 `ok`**（5-selftest.txt 原文）——
  r1/r2/r2b/r2c 四窗以来编码器首次执行，真 checkpoint scale（F7 路径 +
  `view(torch.uint8)`）过了两侧 `prepare_weights`。receipt（`5-selftest-receipt.json`）：

```json
{
 "checkpoint": "/hub/DeepSeek-V4.1-Flash-1214",
 "platform": "linux",
 "scale_rows": 9728,
 "scale_span_max": 3,
 "scale_bytes": {
  "w13_sha256": "f0eec67c779ca49d60a4f62fba2da744692604b1765498a2aa0a226573e8337d",
  "w3_sha256": "8b962b183216c88aec22d1d309fa08b13371ed8884857805f4f7a7256d73bd09",
  "w2_sha256": "a15d223b410858da406ebb05db8a6679adc18ac727278ae1841465becdbcea95"
 },
 "scales_gpu": { "w13": [384, 4608, 160], "w2": [384, 5120, 72] },
 "baseline_prepare_s": 10.3,
 "candidate_prepare_s": 4.7
}
```

  - span max 3 ≤ 15（F8 的 max 3–4 口径吻合）；9728 行 = 2304(w1)+2304(w3)+5120(w2)；
    GPU 形状 [384,4608,160]=2I×H/32、[384,5120,72]=H×I/32 ✓；baseline 10.3 s、
    candidate 4.7 s；墙钟 37 s（events `execDuration=36` 互证）。
  - 任务书「只在节点才能答」三问，答其二：(a) 真 scale 过两侧编码器 = **是**；
    (b) `docker cp "$CAND_DIR" → /probe/cand` 的容器内拼装 = **成立**（candidate
    侧 import + prepare_weights 在 `PROBE_CAND` 路径真跑过；K4 的 run-layer
    env 语义同问同答：`-e M215_CHECKPOINT_DIR` 的值到达了容器进程）；
    (c) 逐位门与配对差 = **未答**（A/B 未跑）。

### 7.2 生产被杀与硬门触发（§1 规则执行）

- selftest 收尾的第二次 `prod_identity` 打 `running=false`（开场为 true）→
  §1 硬门（生产容器身份变了）触发：**停**。未跑 A/B（第 6 步）、未做 F9 逐字
  收尾（生产不可能逐字 = F5）、**未恢复生产**、只删过并排容器自己的名字
  （m215-st 由脚本正常销毁）、节点现场保留（`/tmp/m215-{ab,cand,st}`）。
- 只读取证（5b/5c forensics 原文）：
  - `docker inspect spark-ds41f`：Id/StartedAt/Image 仍逐字 = F5，
    `Running=false`、`FinishedAt=2026-12-27T15:56:51.238533602Z`（= 23:56:51 CST）、
    `ExitCode=137`、`OOMKilled=false`、`Error=`、`Restarting=false`、`Restarts=0`、
    `Policy=no`（无自动重启，health 现 000）。
  - `docker events` 时间线：23:56:15 我方 m215-st create/extract/start；
    **23:56:49 一次 `container kill` 直接作用于 329a7d53ed16（生产）**；
    23:56:51 生产 die(exitCode 137) → 我方 die(exitCode 0) → readback(archive-path)
    → destroy。kill 动词在我窗 tee 的任何一步都不存在（kit 的
    `kit-no-prod-container-verbs` 每窗绿，本窗 tee 逐行可查）。
  - journalctl 23:56:15–51：仅 overlayfs 警告与 veth 事件，无 OOM kill 记录；
    事件后 host MemAvailable 117 GiB。
  - `who`：节点有 colin@192.168.2.18 的 pts/0 登录（12-20 起）。kill 事件的
    事件流不带调用方字段——**谁发的 kill 无法从只读证据定位**，未核。

### 7.3 偏离清单

1. 回执目录 `1227b-m215-r2d`（任务书 r2 目录已被 r2b 窗占用）。
2. 任务书「19 PASS」按 25 PASS 基线执行（判据不变：全绿）。
3. §3 第 6/7 步未执行：第 5 步后 §1 硬门优先于 §3 顺序。

### 7.4 未核（下一窗）

- A/B 全部：(c) 逐位门（两侧自稳 `torch.equal` + rel_p99/rel_max 对 TOL）、
  配对差中位/95% 区间/order effect、M 阶梯时序、JIT 首调秒数——第 6 步未跑。
- 生产恢复与 F9 逐字收尾（协调员职责）。
- kill 来源（需宿主审计日志，超出本窗授权）。


# RESULTS 追加 — item 160 重跑 r3（selftest 首次真 `ok` 后 A/B 轮再遭外来 docker kill；另记录一条新 kit 缺陷）

（追加于 2026-12-28 05:5x CST；kit v7 @ `65b222eb8e`（分支
`aotsukiqx/600k-c19-prep`，树净），Mac 回执目录
`_receipts/1227e-m215-r3/`，镜像副本 `receipts/1227e-m215-r3/`。
本节全部时间是节点/Mac `date` 取的，不估。）

## r3.1 第 0 步 selftest：首次真 `ok` 后 A/B 轮再遭外来 kill——硬门停

05:38:19（节点 CST）发起 selftest：rc=0，打印 `ok`（37s 墙钟），
receipt `5-selftest-receipt.json`：scale_rows=9728、scale_span_max=3≤15、
w13 [384,4608,160] / w2 [384,5120,72]、三 scale sha256 记录在案、
baseline_prepare_s=10.3 / candidate_prepare_s=4.6。production 身份前后与 F5
逐字同（`255b70fabab0…` / `2026-12-27T16:04:44.628213241Z` /
`sha256:b159c80f8a3a…`）。r2d 的三件「只能节点答」中 (a)(b) 本轮再证成立。

05:39:02 发起 A/B（PAIRS=30）。脚本第一行 prod_identity 立即打
`running=false`——生产容器已死。驱动跑完 import 层（baseline 11.9s /
candidate 4.5s，同容器同进程，`01-import.json`）后在 scale 构建处崩溃：
`RuntimeError: checkpoint scale rows [(2304, 160), (2304, 160)] != expected 4608`。
生产死因（只读取证，`6b-PROD-DOWN-forensics.txt`）：`docker events` 记
`spark-ds41f kill` 于 epoch 1798407535 = **2026-12-27T21:38:55Z（节点本地
05:38:55）——kill 落在我的 m215-st selftest 仍在跑的窗口内**（start
21:38:19Z，正常退出约 21:38:56Z），早于 m215-ab 的 create（21:39:02Z）。
exit 137、OOMKilled=false、RestartPolicy=no、StartedAt 不变（身份逐字同），
与 r2d 特征一致。本地侧：`tee` 全程只含 kit 五脚本调用，kit 零生产容器动词
（kit_check 25 PASS / 32 变异咬钉 / 0 problems，`1-kit_check.txt`）；events
无调用者归属。按任务书硬门与业主 e2001 上限：停、不恢复、不重试、
不再开下一次窗口。恢复（`cluster start` 类）是协调员的事；hold 文件已改写
为「window ABORTED … awaiting coordinator restore」。

## r3.2 新 kit 缺陷（如实抄录，不修）：驱动 synth_scales 假定 w13 两半同形

```
RuntimeError: checkpoint scale rows [(2304, 160), (2304, 160)] != expected 4608
```

位置：`scripts/ab_interleave.py` `synth_scales`（ab_interleave.py L266 raise、
L290 `w13_scale = synth_scales(2 * GEO["intermediate"])`）。驱动假定 w13 两半
每半 4608 行（2×intermediate 全量）；真 checkpoint 实际是 **w1 与 w3 各一个
[2304, 160] shard**（即两半分开存放，各半 2304 行）——selftest 直接从
checkpoint 读真 scale（不过 synth_scales），所以第 0 步永不暴露这条；
A/B 轮第一次真跑即撞上。r2d 已标注的「回执不带文件名与栈」这条旧缺陷依旧
成立（本轮 traceback 来自 docker logs，非 kit receipt）。按裁定：抄原文、停、
不修、不绕。

## r3.3 执行清单与偏离

| 步 | 结果 | 回执 |
| --- | --- | --- |
| kit_check（Mac 3.12, env -i） | 25 PASS / 0 FAIL / 32 变异各咬其钉 / 0 problems | `1-kit_check.txt` |
| hold | 无既有 hold；05:38:04+0800 取，中止后改写为 ABORTED | `2-hold.txt`、`9-final.txt` |
| precheck | health 200 + running/waiting 双 gauge，rc=0 | `2-precheck.txt` |
| 生产身份（开工前） | 与 F5 逐字同 | `2-inspect-before.txt` |
| MemAvailable | 20.6 GiB（F6 参考值；kit 无内存门） | `2b-meminfo.txt` |
| 候选包 staged | `staged-ok`；staged moe.py sha256=b446d0c7… 与 1221 树逐字同 | `3-stage.txt`、`3-staged-ok.txt` |
| 脚本 sha256 | 三脚本节点↔Mac 逐字同（precheck 未重新 scp，与 HEAD 逐字同，r2c 校验） | `5-script-hash-compare.txt` |
| 第 0 步 selftest | **rc=0 `ok`**（37s）；receipt 全绿 | `5-selftest.txt`、`5-selftest-rc.txt`、`5-selftest-receipt.json` |
| A/B | 第 0 行即见生产 `running=false`；驱动 import 层过、scale 构建崩溃 | `6-ab.txt`、`6-out-*.json` |
| 生产异常取证 | 只读：events/state/ps -a/health | `6b-PROD-DOWN-forensics.txt` |
| 收尾 | 身份逐字同（Running=false）、`docker ps -a` 仅 spark-ds41f（Exited 137）、节点现场 `/tmp/m215-{ab,cand,st,restore}` 原样保留、health 000 | `9-final.txt` |

偏离（如实记，未改 kit、未改裁定）：
1. **回执目录**：任务书写的 `_receipts/1227b-m215-r2` 仍装着 r2 窗口已入库
   的原始 tee（`git log` 可证），覆盖会毁已入库证据——按 r2b/r2c/r2d 先例
   落独立目录 `1227e-m215-r3`，镜像副本同名单独目录。
2. **「19 PASS」过时**：v7 基线是 25 PASS + 32 变异 + 0 problems；按 kit
   自身 footer 判「全绿」，旧数字如实记为过时（与 r2d 同判）。
3. **A/B 前未重刷 heartbeat**：05:38:19 selftest 与 05:39:02 A/B 相隔 43s，
   未逐脚本刷新 hold 的 heartbeat（规则是工作时刷新；中断事件落在其中，
   已在中止改写里补记）。已如实记录为偏离。
4. **precheck 未重新 scp**：节点 `/tmp/m215-ab/precheck.sh` 与 HEAD 逐字同
   （r2c 起 sha256 校验链未断），只 scp 三脚本。

## r3.4 未核（只能下窗答）

- (c) 逐位/容差门与配对差：A/B 从未跑过 timing——**零 A/B 数据仍是现状**
  （import 层与 cand-facts 本轮已拿到：has_decode_1bit=true、
  decode_block_M=16、DECODE_1BIT_MAX_ROWS_routes=768）。
- 生产为何两次在同一 selftest 窗口被外来 kill（r2d 23:56:49、r3 05:38:55）：
  events 无调用者归属；需要协调员/业主在集群侧查（我侧零生产容器动词）。
- synth_scales 缺陷修复属 kit 变更：等协调员裁定（不在我本轮范围）。

# RESULTS 追加 — item 160 m215 kit r5（第二轮：独立容器重设计，纯 Mac，2026-12-28）

只读轮方案（`/Users/colin/.orca/bots/bot-2/reports/2026-12-28-m215-ab-redesign/plan.md`）协调员裁定后改 kit。
**形态**：并排容器 + 同进程双 import 作废；两侧 = 同一候选包（`spark_ds41.tilelang.moe`）kw 开关
`narrow_codes=True/False` 造两 plan（Q1 命题成立；裁定修正：基线 `mid_min_routes = 16×384 = 6144`，
narrow_codes=False → use_ws_mid=False，M≤15 全落 16 行 tile——方案初稿的 513 是 narrow=True 的 `_CHUNK+1`）；
窗口形态 = 停产 + `docker run --rm --entrypoint bash --gpus all` 独立容器（tilelang-pfp4 brief 6.0 已验证形态）。
新文件：`scripts/shape_selfcheck.py`（torch-free 14 处构造 + git 对象契约锚）、`scripts/brief_check.py`（窗口任务书
离线检查：bash -n 全块、PY heredoc 编译、sudo=0、--change-shape=0、smoke/restore 块在 ssh+docker 桩上真跑、
`--entrypoint bash` 在镜像 tag 前（stub argv 断言）、R5 空缓存拒绝/有效值穿越、./bin/spark 收到逐字恢复行、
时间表 8 行 62 分钟）、`window-brief.md`（hold→停产→staging→selftest 第 0 步→M=2 PAIRS=2 冒烟 gate→全阶梯
M{1,2,3,4,8,15,16,32}→恢复→HOLD_END=keep；硬线默认 90）。

## r5.1 验收（本机原文，2026-12-28）

- `bash -n` 全部 sh + brief 每块：过（brief_check 静态节）；`py_compile` 全部 py：过。
- `kit_check.py` 基线：28 PASS / 0 FAIL，33 颗内建变异各恰咬本钉（`-- total: 0 problems --`）；
  env -i + 拒绝桩形态复跑 rc 0、桩日志 0 行、真 `_receipts/` 未碰（repo stub.log 0 行）。
- `shape_selfcheck.py` 直跑 rc 0：14 处构造全部可 exec、形状对契约表逐条过；契约锚从 git 对象现场解析——
  `packages/spark_ds41/spark_ds41/tilelang/moe.py:4879`（w13_fused_swiglu_1bit）、`:5932`（w2_fused_combine_1bit）、
  `:8907`（run 契约）、`scale_codes.py:336`（encode_scale_codes_1bit，ndim==3 + block_N=128 守卫）。
- 变异必含五条的咬合：删 `--entrypoint bash` → kit-docker-form-executed；`docker run`→`docker exec spark-ds41f`
  → kit-no-docker-exec-prod；kw 开关失效（narrow_codes=True 双侧）→ kit-dual-plan-geo；shape 契约表去 w2_u8
  → kit-shape-selfcheck-executed；Mac 侧 tee 改回 `~/` → kit-receipt-paths。
- launch 块字节展开（refusing-ssh 桩 + HOME 重定向 + docker 桩记 argv）：docker 收到恰 1 次 run，
  argv 前 18 段 `run --rm --name m215-ab --gpus all -v /home/colin/nvmodels:/hub:ro -v …cand/spark_ds41:/probe/cand:ro
  … --entrypoint bash …`（entrypoint@16 < image@26）；宿主侧挂载源全部绝对路径、无 `~`；三种输入：空缓存
  rc 1 + 单源文案拒（launcher 直测原文 `TILELANG_CACHE_DIR: export TILELANG_CACHE_DIR (one shared JIT cache…)`）、
  差一位缓存值 rc 0 且 `-e TILELANG_CACHE_DIR=/…cacheX` 原值穿越（docker 桩 argv 原文）、有效值 rc 0。
- 时间表：8 行合计 62 分钟，硬线默认 T+90（brief_check 时间表钉过）。

## r5.2 文件 sha256（本轮 tip）

```
ab_interleave.py    61b946d6946d64ac0ec4cde0c380c412c3d5511ce5f75e79edc0c62f5e826ba9
selftest_scales.py  97506ad6a47ea3981a729376caad266c2f254060f57333246148f7fec84e5f6c
side_container.sh   52148dd23923962e76bf7fb707a0afa5e64bddfad655cb98ad02046f975b72a4
shape_selfcheck.py  bc2b567d6978901367b2db20873bc6ce72d578da8bd5e925344fe1ef9b9d304b
brief_check.py      aac74f25dd5faf74da99522b1c1b77f0607186d670dd613d8cbf990cd69f7716
precheck.sh         ac03791350d6550440d133a9bb16d3fcd4c2551ea5b405dcc31f97ed32f01472
kit_check.py        45569fc43b628d5c65cb373a917446ee3dfc22ba145d681fd282a6cf3ee29116
window-brief.md     a81796e5e5b685273238eedd5465a64c79a92e073879c9a5d24d39fb49b7b21d
README.md           ba3e24ff39d3bcf4f79734b440be7fe9f4368c232d3cb56edf00f317b13e3201
```

## r5.3 未核（只能窗口答，照 r5 方案「只能节点验」栏）

真 checkpoint scale 字节与两 plan prepare_weights（第 0 步）；`has_decode_1bit`/`_has_swiglu_fusion` 运行期真值；
per-M 候选内核档清单；真 docker 29 的 argv 行为；dtype 契约 run 期编译（冒烟档，R1）；timing 本体（配对差、
JIT 首调、L2/SM）；R4 narrow_codes=False 的 prepare 真跑；停产顺序、空 GPU 断言、hold/watchdog、恢复与四节点验证。

# RESULTS 追加 — item 160 m215 kit r5.1（协调员退回两缺陷的修复，2026-12-28）

协调员 Mac 原样复跑抓到两处「窗口必死」：(1) INNER 串 `mkdir -p /probe/out` 没建 `/probe/cand-kit`，cp 当场死
（1228d D3/D7 同款：容器内那一层字串从未被执行——宿主侧 docker argv 钉全绿是漏法的一类）；(2) brief 三处
`export CAND_DIR=$NODE_RT/cand/spark_ds41` 跟了过时说明段（strip 1）没跟自己的命令（strip 2）——守卫 ABORT rc 3
即使过了 import 也 ModuleNotFoundError。修复：INNER 改 `mkdir -p /probe/out /probe/cand-kit`（两模式）；brief
说明段改 strip 2 与真实布局（cand/ = 外层目录内容，包根 cand/spark_ds41/），三处 export 改 `CAND_DIR=$NODE_RT/cand`；
side_container.sh `:?` 文案与 README 同步。

## r5.1.1 新钉（执行型）与变异（本机原文）

- `kit-inner-executed`（P1）：两模式 INNER 串 verbatim /probe→临时树替换真跑，`exec /usr/bin/python3.12` 换记
  argv 桩；断言 rc 0 且桩收到的脚本路径在 /cand-kit/ 下。变异 `kit-inner-cand-kit-mkdir-dropped`（两行 mkdir
  各删 `/probe/cand-kit`）→ 恰咬本钉。launcher 直测复现缺陷 1 的回滚（mkdir 缺失时 `cp: …/cand-kit/…: No such
  file or directory` rc 1；修复后两模式 rc 0，cand-kit/ 下两脚本落地）。
- `kit-staged-guard-executed`（P2）：临时树按 strip-2 布局摆假 cand/（`spark_ds41/tilelang/moe.py` +
  `spark_ds41/__init__.py`），CAND_DIR 从 brief 原文 grep 出的 export 行 exec 注入，docker 桩上跑守卫循环；
  断言不 ABORT 且 `__init__.py` 在场。变异 `kit-brief-cand-dir-back-to-pkg-root`（3 处 export 同改，run_mutation
  机制扩了第三元 occurrence-count）→ 恰咬本钉（守卫 ABORT rc 3）。
- `kit-strip-components-consistent`（P3）：brief 全文 `--strip-components=` 数字恰一个值。变异
  `kit-strip-components-drift`（说明段 2→1）→ 恰咬本钉。
- 顺带修：`kit-cand-dir-comment-only` 变异方向反转（`:?` 文案漂回包根即咬）；run_mutation 支持三元变异
  （old, new, count）——brief 三处相同 export 行同改。

## r5.1.2 验收（本机原文）

- `kit_check.py` 基线：`-- baseline: 31 PASS, 0 FAIL --`、`-- total: 0 problems --`（36 颗内建变异全
  MUTATION PASS）。
- `brief_check.py`：`brief check: every check passed`（smoke 模拟的 CAND_DIR 布局同步改为 cand/）。
- launcher 直测：INNER 两模式 rc 0、`cand-kit/` 下两脚本；守卫循环在 strip-2 布局 + brief 的 export 行下不 ABORT。

## r5.1.3 文件 sha256（r5.1 tip，覆盖 r5.2 表中变动的五项；其余与 r5.2 相同）

```
side_container.sh   83d09c8c4ad59eb25269866b61330943f2262df0c8a2a558e4aa69be520ecc97
brief_check.py      d81ab5f97b06fd473da58c44491a6984190ae92cd4f60f4a9ab9764fdb0ae36d
kit_check.py        7aa333b73a20a117ab1222fcfe2e1bf27bb22f34cbe4ee6516859ce9c8d765e0
window-brief.md     49ee0925590fa1142aa367c99c61c46fd526dbb6dfc640a05a4c2e9b079a36ed
README.md           e410be89588b03bf4e99161d5f498d4dce07fce42208c94e471216775fa76e2e
ab_interleave.py    61b946d6946d64ac0ec4cde0c380c412c3d5511ce5f75e79edc0c62f5e826ba9（不变）
selftest_scales.py  97506ad6a47ea3981a729376caad266c2f254060f57333246148f7fec84e5f6c（不变）
shape_selfcheck.py  bc2b567d6978901367b2db20873bc6ce72d578da8bd5e925344fe1ef9b9d304b（不变）
precheck.sh         ac03791350d6550440d133a9bb16d3fcd4c2551ea5b405dcc31f97ed32f01472（不变）
```

# RESULTS 追加 — item 160 m215 kit r5.2（第三个必死点：节点检出无候选 tag；Mac 侧打 tar，2026-12-28）

协调员开窗前亲核现场：头节点检出 `~/nvmodels/spark-ds41f`（PROD_SHA `5fce41e4`）里 `git tag -l spark-ds41f-1221`
是 **0 个**——r5 brief §3 的节点侧 `git archive spark-ds41f-1221 …` 会在节点上 `fatal: not a valid object name`
（1228d D1 同款：节点侧依赖没在 Mac 上核过存在；已加进「只能节点验」栏的补强位——本项在开窗前的现场亲核里抓出，
离线检查器不可能看见节点的 tag 表）。修法（裁定：Mac 侧 archive，不加 bundle 中继）：

## r5.2.1 改动

- brief §3 拆成 3.0（本机）+ 3.1（头节点）：本机 `git -C <aprime2 检出> archive spark-ds41f-1221 packages/spark_ds41
  > $RCP/cand-1221.tar`（Mac 检出有该 tag，`archive | tar -t` 实测 **414 条目**），`H_CAND=$(shasum -a 256 …)` 进
  `$RCP/3-relay-local.txt`，条目数门 ≥400；与四脚本同一条 scp 路径传 `~/rtm215e/cand-1221.tar`；节点侧
  `sha256sum` 与 `H_CAND` 比对（**verify 在 extract 之前**），不符 ABORT rc 3；`tar -x --strip-components=2 -f …`
  解包（**`-f` 必带**：BSD tar 把位置文件参数当打包清单，本机复跑 `tar -x … <file>` 报 `Not found in archive`，
  GNU tar 1.35 与 BSD 同形态都吃 `-f`）；L223 的 moe.py 门保留。brief 任何 sh 块不再依赖节点检出的 tag。
- brief §1.2 镜像门补强：四节点逐一断言 `docker inspect spark-ds41f:tilelang-pfp4-A-1` 的 `.Id` 与两个 tilelang
  标签（键名现场核过：`local.spark-ds41f.tilelang.tree` / `local.spark-ds41f.tilelang.patch-head`，不是
  `spark.tilelang-tree`），期望值写死协调员现场读定的全 64 位：id `sha256:24bf64b3e1ec7b6af556578706ae68c8df40d6e
  ff3dabf14915407cac8941323`、tree `8a2a6bc6baa90703ce70297d3ee3de577a9cb37e`、patch-head
  `a68050d3c5ebde2ac4645f637e186323ae8bf781`。任一不符 = 即停条件 1。
- kit_check 新钉：`kit-cand-tar-mac-side`（sh 块可执行行无节点侧 archive 行；H_CAND 行、节点 compare→extract→
  moe.py 门次序在场）；`kit-probe-image-gate-values`（id 全值、两标签键名与值在场，退役键名 `spark.tilelang-tree`
  0 命中）。内建变异 `kit-cand-tar-back-to-node-side`（archive 行搬回节点侧 ssh 块、compare 之前）→ 恰咬
  `kit-cand-tar-mac-side`。

## r5.2.2 本机真跑（§3 新流程逐行）

```
H_CAND=c6ad5cf09f3957877f44ea877a00aaf882848922486e6bf0c9f1a9d4d1c9d12f entries=414
compare ok
extract+gate ok; files=371
```

（第三行是 `-f` 修复后的 371 个文件落地、moe.py 门过。）

## r5.2.3 验收（本机原文）

- `kit_check.py` 基线：`-- baseline: 33 PASS, 0 FAIL --`、`-- total: 0 problems --`（37 颗内建变异全
  MUTATION PASS，含 `kit-cand-tar-back-to-node-side` → `kit-cand-tar-mac-side`）。
- `brief_check.py`：`brief check: every check passed`；`shape_selfcheck.py` rc 0；`bash -n` 全部 sh、
  `py_compile` 全部 py。
- 真 `_receipts/` 未碰（本轮无任何 tee 指向项目回执树；scenario 桩日志 0 行不变）。

## r5.2.4 文件 sha256（r5.2 tip；其余文件与 r5.1.3 表同）

```
kit_check.py    a8b81cdae50356355bbf9255338fd79f6e82bd5bd36d0d9a02664c83db38617c
window-brief.md e30331ced82616253300a8a2b5434541eba77e99e1b46b9cf2ae0085cb4d0661
README.md       7bb05226e31ed936c49bf845ca377d24be0c1444c031930122af169398d04f64
brief_check.py  d81ab5f97b06fd473da58c44491a6984190ae92cd4f60f4a9ab9764fdb0ae36d（不变）
side_container.sh 83d09c8c…（不变）  ab_interleave/selftest/shape_selfcheck/precheck 同 r5.1.3 不变
```

## r5.2.5 只能节点验（补强后全栏）

真 checkpoint scale 字节与两 plan prepare_weights（第 0 步）；`has_decode_1bit`/`_has_swiglu_fusion` 运行期真值；
per-M 候选内核档清单；真 docker 29 的 argv 行为；dtype 契约 run 期编译（R1 冒烟档）；timing 本体；R4
narrow_codes=False prepare 真跑；停产顺序、空 GPU 断言、hold/watchdog、恢复与四节点验证；**节点检出的 tag/依赖
存在性（本项的教训：开窗前现场亲核，离线检查器看不见节点状态）**。

# RESULTS 追加 — item 160 m215 kit r5.3（第四个必死点：kit 文件不在节点检出里；四脚本走 Mac scp，2026-12-28）

协调员核出：r5.1/r5.2 brief §3.1 的四脚本从**节点检出**复制
（`cp ~/nvmodels/spark-ds41f/$E/scripts/$f …`），但节点检出是生产 PROD_SHA `5fce41e4`，
`git ls-tree 5fce41e4 experiments/2026-12-27-m215-microbench/scripts/` 为**空**——kit 只在 fork 分支
`aotsukiqx/600k-c19-prep`（从 `2ac1de08` 起）。四次 cp 全 `cannot stat`，`set -e` 下 staging 即死；且双端 sha
比对的是两个不存在的路径。3.1 标题写了「scp 传 tar 与四脚本」，scp 行只传了 tar——与「节点无 tag」同款
（节点侧依赖没在 Mac 上核过存在；这次连 kit 自己的文件也算）。

## r5.3.1 改动

- §3.1 重写：`ssh mkdir -p ~/rtm215e/…` → `scp` tar → **`scp $E/scripts/{ab_interleave,selftest_scales,
  side_container,precheck}.* sparkeb1a:rtm215e/kit/`（Mac 的 `$E/scripts/` 为源）** → 节点侧块删掉 `cd
  ~/nvmodels/spark-ds41f` 与两个 cp/比对循环，改为 `kit_sha()` 四门：节点副本 vs opener 转发的
  `H_AB/H_ST/H_SC/H_PC`（3.0 本机算好、经 `H_AB=$H_AB …` 转发，形式同 `H_CAND=$H_CAND`）；四门各带 ABORT rc 3
  与 sha 行。brief 任何 sh 块 `~/nvmodels/spark-ds41f/$E` 0 命中（shasum 本机复核）。
- §3.0 增补四脚本 H_* 的计算与回执行（与 RESULTS 表逐字对得上）。
- §13 只能节点验补句：**kit 自己的文件也不在节点检出里**（节点检出是生产 PROD_SHA，kit 只在 fork 分支）。
- §14 回执单注明 3-relay-local 含四脚本 H_*。
- kit_check 新钉 `kit-scripts-scp-from-mac`（P6，sh 块可执行行：`nvmodels/spark-ds41f/$E` 0 命中 + opener
  H_* 转发在场 + kit scp 落 `rtm215e/kit/`）；内建变异 `kit-kit-scripts-back-from-node-checkout`（r5 的 cp
  循环原样加回 `kit_sha()` 前）→ 恰咬本钉。BRIEF_MUTATIONS 注册第四个成员。

## r5.3.2 §3 全块 Mac 原字节真跑（3.0 逐字 + 3.1 scp 走 argv 记账桩、节点侧 `bash -s` 块真跑）

```
3.0 rc 0: H_CAND=c6ad5cf09f3957877f44ea877a00aaf882848922486e6bf0c9f1a9d4d1c9d12f entries=414
          H_AB=61b946d6946d64ac0ec4cde0c380c412c3d5511ce5f75e79edc0c62f5e826ba9
          H_ST=97506ad6a47ea3981a729376caad266c2f254060f57333246148f7fec84e5f6c
          H_SC=83d09c8c4ad59eb25269866b61330943f2262df0c8a2a558e4aa69be520ecc97
          H_PC=ac03791350d6550440d133a9bb16d3fcd4c2551ea5b405dcc31f97ed32f01472
3.1 rc 0: cand tar sha256=…(want 同值) → staged 371 files; moe.py sha256=b446d0c7…
          kit 四门全过，四行 sha 与 H_* 逐字同 → staged ~/rtm215e/cand + ~/rtm215e/kit
对外命令：恰 1 次 ssh mkdir + 2 次 scp（tar、四脚本），脚本源是 Mac 的 $E/scripts/（scp argv 记账原文）
落盘：临时 HOME 的 rtm215e/kit/ 四文件 sha 与 Mac 值逐一相等；cand/spark_ds41/tilelang/moe.py 在场
```

## r5.3.3 验收（本机原文）

- `kit_check.py` 基线：`-- baseline: 34 PASS, 0 FAIL --`、`-- total: 0 problems --`（38 颗内建变异全
  MUTATION PASS，含 `kit-kit-scripts-back-from-node-checkout` → `kit-scripts-scp-from-mac`）；桩 0 行；
  真 `_receipts/` 未碰。
- `brief_check.py`：`brief check: every check passed`；`shape_selfcheck.py` rc 0；`bash -n` 全部 sh、
  `py_compile` 全部 py。

## r5.3.4 文件 sha256（r5.3 tip；其余文件与 r5.2.4 表同）

```
kit_check.py    c9d3b168d230ff65fdfd4f4ce31d4f0d02659b8da0dd635786ff641fd3849ddb
window-brief.md 8e6061eab3b8ba09ad09df2a68bc777a25d8b9ae04ad8a6bcb23740771dfee4d
README.md       db24c3eeb200f6f79aaddd169e02dc070f26f2e73fadac3d3e3423489349f2c2
```

（本节值在追加后一次算定；不变的文件仍以 r5.1.3/r5.2.4 表为准。）

# RESULTS 追加 — item 160 m215 kit r5.4（两颗变异不咬 → 执行型钉 P7/P8/P9；脏文件根因，2026-12-28）

协调员在真检出原地打两条变异：M-a（scp 源改 `/nonexistent/...`）与 M-b（整条 kit scp 行注释掉）在 r5.3 的
`kit-scripts-scp-from-mac` 下都 **rc 0**——那颗钉认写法（`nvmodels/…/$E` 字面、转发行、落点目录三段文本）不认
行为。今天的第四次同类（tees 前缀 / docker exec 字面 / strip 说明与命令 / 这次）。修法：钉升格为执行型。

## r5.4.1 脏文件根因（复现）

仓库根 4 个 `sparkeb1a:rtm215e/kit/{ab_interleave.py,selftest_scales.py,side_container.sh,precheck.sh}` 出自
**r5.3 轮 3.1 全块真跑的第一次尝试**：该验证脚本的 scp 桩写了
`dst="${@: -1}"; case "$dst" in *rtm215e/kit/|*rtm215e) mkdir -p "$dst"; cp "$a" "$dst"/`，
而 `dst` 是 `sparkeb1a:rtm215e/kit/`——桩把 `host:path` 当相对路径在**当时 subprocess 的 cwd（aprime2 仓库根）**
下 `mkdir -p` 出字面目录 `sparkeb1a:rtm215e/kit/` 并 cp 四脚本进去。修法：本轮 P7 的 scp 桩只写
`$SCP_NODE`（临时节点的绝对路径）；kit_check 的 main() 增加跑前快照/跑后 `git status --porcelain` diff 自检，
新增条目 → problems+1（本轮实测 `-- git status after the run: 0 new entries --`）。

## r5.4.2 新钉（执行型）与变异

- `kit-scp-exec`（P7）：从 brief **原文 §3.1 块**取 scp 行（恰 2 条：tar 与四脚本；M-b 注释掉一条即取不到
  2 条 → FAIL），**原样执行**（scp 桩记 argv 并把每个源 cp 进临时节点树 `$SCP_NODE`，`host:path` 不落 cwd）；
  断言 (1) rc 0；(2) 每个源路径在 Mac 检出上 `os.path.exists`（相对路径锚 repo root；M-a 咬的就是它）；
  (3) 落盘文件 sha256 == brief 3.0 自己算出的 H_CAND/H_AB/H_ST/H_SC/H_PC（tar 在场+sha 同、四脚本逐一）；
  (4) 落盘数 = 源数（5）。E 值失效时 P7 对 E 依赖段让位给 P8（M-e 恰咬一颗）。
- `kit-e-value-exists`（P8）：brief 唯一赋值行 `E=…` 的值在本机检出上是目录（`KIT.parent.parent / E / scripts`）
  且含四脚本。变异 `kit-e-value-stale`（两处 `E=` 赋值同改，occurrence-count=2）→ 恰咬本钉。
- `kit-staging-overview-current`（P9，文本钉）：总述段（「候选包与 kit 脚本的 staging」起 600 字符）不再含
  退役的「经 ssh 解包」措辞——r5.2 改了命令没改总述，本轮已同步改写为 3.0/3.1 现行流程。
- 变异注册：`kit-scp-source-nonexistent`（M-a，`scp -q $E/scripts/ab_interleave.py` → `/nonexistent/...`）与
  `kit-scp-kit-line-commented`（M-b，整行加 `#`）→ 恰咬 `kit-scp-exec`；`kit-e-value-stale`（M-e）→ 恰咬
  `kit-e-value-exists`。BRIEF_MUTATIONS 注册到七个成员。

## r5.4.3 验收（本机原文）

- `kit_check.py` 基线：`-- baseline: 37 PASS, 0 FAIL --`、`-- total: 0 problems --`；40 颗内建变异全
  MUTATION PASS，含 `kit-scp-source-nonexistent`、`kit-scp-kit-line-commented`（M-a/M-b）→ `kit-scp-exec`、
  `kit-e-value-stale`（M-e）→ `kit-e-value-exists`；末尾自检 `-- git status after the run: 0 new entries --`。
- `brief_check.py`：`brief check: every check passed`；`shape_selfcheck.py` rc 0；`bash -n` 全部 sh、
  `py_compile` 全部 py；真 `_receipts/` 未碰（无 tee 指回执树；场景桩只写临时树）。

## r5.4.4 文件 sha256（r5.4 tip；其余文件与 r5.3.4 表同）

```
kit_check.py    2a5f279a6e0138cd51b04d76be0b6dd4ecf6a2ed4ab7cda7f12d707b61a5c7cb
window-brief.md 68abfbb6940a6c606274c9883b01c31fb299118bcf339bbc7fc6ff91bedb4779
README.md       db24c3eeb200f6f79aaddd169e02dc070f26f2e73fadac3d3e3423489349f2c2（不变）
```

# RESULTS 追加 — item 160 m215 kit r5.5（1228e 真跑的四层节点缺陷回写 fork，2026-12-28）

来源：1228e 真跑窗口（回执 `_receipts/1228e-m215-ab/`，DEVIATION-4/5/6/7/8 的 OLD/NEW repr 与真容器证据在案）。
r5 形态在该窗口第一次接触**真实 docker 执行**与**真实 fp8/bf16 张量**，暴露四层 Mac 检查器钉守不到的缺陷；本单把
节点上临时修过的形态原样回写 fork（与节点跑通副本逐字同），并各补一颗钉 + 回滚变异。

## r5.5.1 改动（四个文件）

- **DEVIATION-4 回写**（`side_container.sh` L93）：`"$IMAGE" bash -c "$INNER"` → `"$IMAGE" -c "$INNER"`。真 docker
  29.6.2 实测：`--entrypoint bash` 下 CMD 首词 `bash` 被 entrypoint PATH 解析成 `/usr/bin/bash`、当作**脚本文件**
  执行 → `/usr/bin/bash: /usr/bin/bash: cannot execute binary file` rc 126（bisect：`-c`-only CMD rc 0；逐 flag
  矩阵 d8–d14 全 rc 126——`bash` 一词是唯一触发；镜像内 `/usr/bin/bash -c` 本身正常）。r5 的 ab INNER 串是逐字节
  钉在退役 v5 create 行形态上的，docker run 重写时把 CMD 的 `bash` 一词带了下来；kit_check 的 docker 桩只记 argv
  不执行，r5.4 钉的又全是宿主侧——「真 docker 29 的 argv 行为」在 r5 方案 §13 本来就只能节点验。头部注释两处同步
  （CMD 形态规则）。
- **DEVIATION-6/7 回写**（`ab_interleave.py`）：`sha()` 的字节序列化改 `_bytes_for_sha`——fp8 `view(torch.uint8)`
  （与 e8m0 scale 读法同族）、bf16 `view(torch.uint16)`（标准字节精确序列化），其余 dtype 直读；`.numpy()` 无
  fp8/bf16 缓冲是 1228e 冒烟两次崩溃的直接原因（`TypeError: Got unsupported ScalarType Float8_e4m3fn /
  BFloat16`）。
- **单源回写**（`selftest_scales.py`）：五处 `hashlib.sha256(…numpy()…)` 全改 `driver.sha(…)`（键名不变）——selftest
  的 x_rows sha 与驱动的 10-input sha 由同一实现产出，契约由构造成立。
- **README §5 形态行**：`IMAGE bash -c …` → `IMAGE -c …` + DEVIATION-4 一句。

## r5.5.2 新钉与变异（本机原文）

- `kit-cmd-first-word`（执行型）：`docker_form` 的桩 argv 真解析——tag 之后首元素恰 `-c`、tag 之后无任何等于
  `bash` 的元素（entrypoint 会把它当脚本文件执行）。挂在 EXEC_PINS 跳过规则下（与 form 钉同规），判定只判 CMD
  族——M-x 恰咬本钉、M-y（entrypoint dropped / tag drift）继续恰咬 form 钉。
  `MUTATION PASS kit-cmd-bash-word-restored: FAIL kit-cmd-first-word`（DEVIATION-4 的回滚）。
- `kit-sha-view`（ast/文本）：驱动序列化函数体无 `.numpy()`、含两 view；selftest 无任何 `.numpy()` 且调用
  `driver.sha(`。**离线只能钉到这层；真 fp8/bf16 字节路径 1228e 已在节点跑过**（x_rows sha `0275cb2d…`/`2238d5a4…`，
  m2 gate `torch_equal=true` 且两侧 sha 相等）。
  `MUTATION PASS kit-sha-view-numpy-rollback: FAIL kit-sha-view`（DEVIATION-6 的回滚）。
- 顺带修正：`kit-sidecar-has-selftest-mode` 改判 **exec 目标**（新 INNER 合法地 cp 了 `ab_interleave.py` 伴身，
  1228e DEVIATION-5；只有 exec 它才是缺陷）。

## r5.5.3 验收（本机原文）

```
-- baseline: 39 PASS, 0 FAIL --
MUTATION PASS kit-cmd-bash-word-restored: FAIL kit-cmd-first-word
MUTATION PASS kit-sha-view-numpy-rollback: FAIL kit-sha-view
-- git status after the run: 0 new entries --
-- total: 0 problems --
```
（40 颗内建变异全 MUTATION PASS，旧 38 颗无一松动；env -i + 拒绝桩形态，rc 0。）

## r5.5.4 文件 sha256（r5.5 tip；其余与 r5.4 表同）

```
side_container.sh   fc8682a514db1bf688bb328f8f8feb95820ad6aac861be3139cbd21a8e158a6d
ab_interleave.py    21236da5ffb53bd80989d4724d2724e367c5b23770e99eaf86a00ffc1b05661b
selftest_scales.py  d918c7e48d491cfcad02b83076eb5ecee5aa066399d087ee62c0cb892678e4af
kit_check.py        d46138788bb6436cfa70c3c7eb50a0d044a06eff44a6a2e787b80e88d97de05f
README.md           664969ff351cfca1f42ec233af44ec8bd24872c8321546d992a878b3d1901a9a
precheck.sh / shape_selfcheck.py / brief_check.py / window-brief.md：不变（ac037913… / bc2b567d… / d81ab5f9… / 68abfbb6…）
```
