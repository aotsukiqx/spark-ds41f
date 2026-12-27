# item 160 重跑 r2（1227b-m215-r2）——第 0 步 selftest 失败，停

日期 2026-12-27（回执时间 `date -u` 取，见 `5-selftest-start.txt`/`5-selftest-end.txt`：
13:42:47Z 开工，13:42:48Z 失败）。kit v3 @ `6be58a9663`（分支
`aotsukiqx/600k-c19-prep`，树净，HEAD=KIT_SHA=F1）。

## 结论

**selftest rc=4，非 `ok` → 按硬门停。** A/B（第 6 步）未跑，零 A/B 数据。
缺陷是 kit v3 自身的结构性错误，不是上次 span-26 问题的残留：合成 scale 已换真
checkpoint scale，但 selftest 取符号的方式用错了作用域。

## 缺陷原文

```
selftest FAILED: AttributeError("module 'm215_ab_interleave' has no attribute 'read_scale_bytes'")
```

`ABORT-selftest-receipt.json`（容器内 `/probe/out/selftest.json`，docker cp 读回）：

```json
{
 "checkpoint": "/hub/DeepSeek-V4.1-Flash-1214",
 "platform": "linux",
 "exception": "AttributeError(\"module 'm215_ab_interleave' has no attribute 'read_scale_bytes'\")"
}
```

## 根因（静止面，Mac 可证；节点行为已由失败本身证实）

`selftest_scales.py` L66–68（`kit-selftest_scales.py.txt`）：

```python
driver = load_module("m215_ab_interleave", os.path.join(here, "ab_interleave.py"))
driver.CHECKPOINT_DIR = args.checkpoint
w13 = driver.read_scale_bytes(driver.SCALE_TENSORS["w13"][0])
```

`ab_interleave.py`：`CHECKPOINT_DIR`（L203）、`SCALE_TENSORS`（L204）、
`read_scale_bytes`（L209）都是 `main()` 函数体内缩进 4 的局部名字。`load_module`
拿到的模块对象上没有这三个属性——赋值 `driver.CHECKPOINT_DIR` 只是在模块对象上
新建了一个属性，函数体内的局部名不受影响；随后 `driver.read_scale_bytes` 即
AttributeError。selftest 在第一个真 checkpoint scale 读取处死亡，基线/候选
`prepare_weights` 都未执行。脚本行为与判定符合其自身契约（失败打异常原文、rc 4、
回执落 `$OUT/out/selftest.json`）；containerLogs `4` = docker wait 透传的 rc 4。

非串线：节点 `/tmp/m215-ab/{ab_interleave,selftest_scales}.py` sha256 与 HEAD
工作树副本逐字同（`ABORT-script-hash-compare.txt`：`0ceb1d1a…`、`53139cf6…`）。
`side_container.sh` selftest 分支行为与 F3/F4 一致：`-c` exec
`selftest_scales.py --out /probe/out/selftest.json`、独立名 `m215-st`、容器已删。

## 执行顺序（README §5 逐字；每步 stdout tee 进本目录）

1. kit_check：`python3.12 scripts/kit_check.py` → **19 PASS / 0 FAIL，全部内建变异
   各咬 1 钉，0 problems**（`1-kit_check.txt`）。
2. precheck：`bash /tmp/m215-ab/precheck.sh` → `health 200`、双 gauge 在场、
   `precheck OK`（`2-precheck.txt`）。
3. 候选包：`git archive spark-ds41f-1221 packages/spark_ds41 | ssh … tar -x
   --strip-components=1` → `test -f /tmp/m215-cand/spark_ds41/spark_ds41/tilelang/moe.py`
   → **`staged-ok`**（`3-staged-check.txt`）。CAND_DIR 单值成立，未试第二个值。
4. 传脚本（scp，含 precheck.sh）。
5. 第 0 步 selftest → **FAILED（上文）**。
6. A/B：未跑。
7. 收尾：生产身份逐字同 F5 且三次读取（开工/失败前/收尾）一致；`docker ps -a`
   无 `m215-*`；`curl -sf localhost:8000/health` OK（`9-final.txt`）。节点侧
   `/tmp/m215-{ab,cand,st}` 按任务书第 7 步原样保留（未清，供协调员复核）。

## 偏离

| # | 偏离 | 理由 |
| --- | --- | --- |
| D1 | 第 2 步 precheck 前补 `ssh sparkeb1a 'mkdir -p /tmp/m215-ab'` + scp `precheck.sh`（任务书第 4 步的 scp 清单缺 precheck.sh，且调用路径 `/tmp/m215-ab/` 要求先建目录） | 任务书第 2 步命令逐字需要 `/tmp/m215-ab/precheck.sh` 在场；不补则该步必败于文件缺失 |
| D2 | scp 清单含 precheck.sh（共 4 个脚本） | 同 D1 |

其余无偏离：未碰生产容器写动词（脚本只读 inspect 三次，输出见
`5-selftest.txt` 首尾行）、未 checkout、节点只写 `/tmp/m215-*`、未修任何脚本、
A/B 未重试。

## 未核（只有下一窗口能答）

- 真 checkpoint scale 过不过两侧 `prepare_weights`（selftest 死在读取处，编码器
  一行未跑；F8 的行统计只被脚本自身的 span 门间接读了一半）。
- 逐位门、配对差、M=2..15 结论：无数据。
- F9 容器内路径拼装（b 项）：容器起过、脚本与候选包 cp 进去过，但驱动未执行到
  import，等于未核。

## 修复形态（协调员裁定用；本 worker 未动任何脚本）

把 scale 读取三件套提为 `ab_interleave.py` 的模块级定义（`CHECKPOINT_DIR`、
`SCALE_TENSORS`、`read_scale_bytes`），selftest 的
`driver.CHECKPOINT_DIR = args.checkpoint` 需相应改为驱动读 env
（selftest 已设 `M215_CHECKPOINT_DIR`）或直接调用接受参数——形态由协调员定，
伴随钉（`kit-sidecar-has-selftest-mode` 不受影响，`kit-check-inputs-shape` 的
driver 侧文本钉可能需跟随移动）。