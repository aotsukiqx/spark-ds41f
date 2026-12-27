# item 160 重跑 r2c（1227b-m215-r2c）——kit v6 真跑第 0 步 selftest 仍失败：selftest 在驱动 `import torch` 之前调 `read_scale_bytes`，容器内 `NameError: name 'torch' is not defined`

日期 2026-12-27 23:22 CST 节点 selftest 失败（窗口开工 23:22，Mac date `0-date.txt`
UTC 15:22:04Z）。kit v6 @ `bcf22a7f1ac9308f9c6a997d364fd6cd3bf223ba`（分支
`aotsukiqx/600k-c19-prep`，树净，HEAD = fork tip = F1，`5-script-hash-compare.txt`
git-head 行）。协调员任务书指向 `_receipts/1227b-m215-r2`；该目录仍持有 r2b 窗口的
原始 tee（`receipts/1227b-m215-r2b/ABORT-script-hash-compare.txt` 里 git-head
`0a340ae155`），覆盖会毁掉已入库那轮的证据，故本轮 live 回执落
`_receipts/1227b-m215-r2c` 并入库为 `receipts/1227b-m215-r2c/`。

## 结论

**selftest rc=4、`selftest FAILED: NameError("name 'torch' is not defined")` → 按硬
门停。A/B（第 6 步）未跑，零 A/B 数据——连续第三次中止，仍全部停在第 0 步。**

失败层又推进了一步：r2b 的 FileNotFoundError 已消失——v6 的 `-v
/home/colin/nvmodels:/hub:ro` 挂载生效，checkpoint 索引与 shard 在容器内**真实打开
并读出**（否则异常仍是 FileNotFoundError 类）。本轮死亡点是执行序：`selftest_scales.py`
L61–63 在**驱动 `import torch`（L155，`main()` 体内）之前**调用顶层
`read_scale_bytes`；该函数体 L87 `f.get_tensor(name).view(torch.uint8)` 引用的
`torch` 在容器进程的模块全局里不存在 → NameError。这是 v4 作用域提升（scale 三名
提顶层）带来的新缺陷类：名字到顶层了，但 torch import 没有——r2 窗口（v3）同位置
失败前，函数体从没被执行过。Mac 上不可见：`sys.platform` 守卫（selftest L44）让
该 try 块在 darwin 上从不执行。全 kit `import torch` 仅两处：驱动 L155（执行序
居后）、selftest L82（执行序在本失败之后）。

缺陷本体一句话：**selftest 的调用序超出驱动的模块初始化契约——selftest L61–63
依赖的名字（torch）既不在驱动顶层绑定、也不在调用点前导入**。与 r1（CAND_DIR 三处
矛盾）、r2（main() 局部作用域）、r2b（容器边界无 /hub）同族：每一轮硬门都拦住了
一个 Mac 静态检查（24 钉全绿）与协调员亲核事实表都没拦住的缺陷。

## 失败原文

`5-selftest.txt` 逐字（`SELFTEST_RC=0` 是外层 tee 管道的 rc，判定按 FAILED 行 +
docker wait `4`）：

```
prod id=329a7d53ed167b95dc70bae6f58857e5cae7acd8ccc283129c7a1b4e8b42d9e8 started=2026-12-27T09:25:39.476339588Z running=true
b9c88d5e03e45138daa564c8b70f564e1f9177950d92c492fb6ee2993f8ab6b7
m215-st
4
selftest FAILED: NameError("name 'torch' is not defined")
m215-st
prod id=329a7d53ed167b95dc70bae6f58857e5cae7acd8ccc283129c7a1b4e8b42d9e8 started=2026-12-27T09:25:39.476339588Z running=true
side container removed; node receipts in /tmp/m215-st
total 4
-rw-r--r-- 1 colin colin 132 Dec 27 23:22 selftest.json
SELFTEST_RC=0
```

`ABORT-selftest-receipt.json`（容器内 `/probe/out/selftest.json`，docker cp 读回）：

```json
{
 "checkpoint": "/hub/DeepSeek-V4.1-Flash-1214",
 "platform": "linux",
 "exception": "NameError(\"name 'torch' is not defined\")"
}
```

## 失败层的佐证（Mac 树静态核对，节点脚本 sha256 与其逐字同）

`5b-static-torch-scope.txt`：全文件 `import torch` 仅 2 处——驱动 L155（`main()`
内，执行序在 scale 读取之后）、selftest L82（本失败点之后）；`read_scale_bytes`
L72 def 于顶层、L87 用 `torch.uint8`。执行序推演：selftest try 块 L59
`load_module`（import 驱动模块只执行其顶层——无 torch import）→ L61 首个
`driver.read_scale_bytes(...)` → L87 `torch.uint8` 求值 → NameError → selftest
失败分支打出 rc4。佐证性：receipt 的异常行与该执行序严格一致，且 r2b 同一调用点
已证明 shard 真实打开；瓶颈级证据（traceback）节点上没有——receipt 仍只记
`repr(exc)`（r2b 已标注的 kit 缺陷：回执不带文件名与栈）。**未按硬门之外的任何
手段在节点上验证**（未手动 python 探针、未 exec 容器）。

## 非串线

`5-script-hash-compare.txt`：节点 `/tmp/m215-ab/` 三脚本 sha256 与 HEAD 工作树逐字
同（`95ef8268…` / `b06b4190…` / `ac4ce640…`）。side 容器独立名 `m215-st`，wait=4，
已删；生产容器零 start/kill/rm/exec 写。precheck 所跑副本 sha256 与本地树同
（`3b-precheck-hash.txt`，e2ca9765…）。

## 执行顺序（任务书 §3 逐字；每步 stdout tee 进本目录）

1. **kit_check**：`python3.12 scripts/kit_check.py` → **24 PASS / 0 FAIL，30 条内建
   变异各咬其钉，`-- total: 0 problems --`** rc=0（`1-kit_check.txt`）。
2. hold/身份：节点 `~/spark-hold.json` 不存在（`2-hold.txt`，NO-HOLD-FILE）；生产
   before = F5 逐字（`2-inspect-before.txt`：`329a7d53ed16…` /
   `2026-12-27T09:25:39.476339588Z` / `sha256:b159c80f8a3a…` / true）。
3. **precheck**：`bash /tmp/m215-ab/precheck.sh` → `health 200` + running/waiting 双
   gauge + `precheck OK` rc=0（`3-precheck.txt`）。MemAvailable 21,600,176 kB ≈
   20.6 GiB（F6 参考值，kit 无内存门——如实记录，`5c-meminfo.txt`）。
4. 候选包：`git archive spark-ds41f-1221 packages/spark_ds41 | ssh … tar -x
   --strip-components=1 -C /tmp/m215-cand` → `staged-ok`（`3-stage.txt`、
   `3-staged-ok.txt`）。CAND_DIR 单值 `/tmp/m215-cand/spark_ds41`，未试第二个值。
5. 脚本三件 scp（`4-scp.txt`），sha256 与 HEAD 逐字同（`5-script-hash-compare.txt`）。
6. **第 0 步 selftest：失败如上**（`5-selftest.txt` + receipt）。未重试、未修、
   未绕；A/B 未开跑。
7. 只读佐证 + 收尾核对（`5b-static-torch-scope.txt`、`9-final.txt`）：生产 after 与
   F5 逐字同；`docker ps -a` 仅 `spark-ds41f`（无 m215-* 残留）；health OK。

## 生产身份前后（F5 逐字同）

```
329a7d53ed167b95dc70bae6f58857e5cae7acd8ccc283129c7a1b4e8b42d9e8 2026-12-27T09:25:39.476339588Z sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1 true
```

（`2-inspect-before.txt` 与 `9-final.txt` 首行逐字同；侧容器首尾两行同此串。）

## 偏离与未核

- **一处偏离（诚实记录）**：live 回执目录用了 `_receipts/1227b-m215-r2c`（任务书
  §3 写 `1227b-m215-r2`）。原因：`1227b-m215-r2/` 仍是 r2b 窗口的完整原始 tee（其
  内容已入库 `receipts/1227b-m215-r2b/`），本轮 tee 覆盖同目录会摧毁上一轮证据；
  按 r2b 的先例（同一情形下落了独立目录）选择 r2c。步骤编号沿用任务书 §3 的 1–7。
- 任务书要求的 (a)（真 scale 过两侧编码器）、(b)（`/probe/cand` 路径拼装）、(c)
  （逐位门与配对差）**全部仍未答**——第 0 步未过，A/B 未开跑。
- 新答案（本轮能答的）：F8 的量法在 r2b 复核成立（span 统计跑到了编码器之前）；
  v6 `/hub` 挂载在侧容器内真实可达（index+shard 打开）；编码器（两侧
  `prepare_weights`）连续四轮（r1/r2/r2b/r2c）从未执行到。
- 节点 `~/` 未写；检出未写；`spark-ds41f` 检出与容器未动；节点 `/tmp/m215-*` 原样
  留存（清理留给协调员窗口收尾定夺）。
