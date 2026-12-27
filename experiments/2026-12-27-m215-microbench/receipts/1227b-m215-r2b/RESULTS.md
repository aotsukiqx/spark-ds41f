# item 160 重跑 r2b（1227b-m215-r2b）——v5 真跑第 0 步 selftest 仍失败：侧容器无 /hub，FileNotFoundError

日期 2026-12-27（窗口开工 22:38:53+0800，selftest 失败 22:39 节点 mtime；UTC 戳
`0-date.txt` = 14:42:19Z）。kit v5 @ `0a340ae155`（分支 `aotsukiqx/600k-c19-prep`，
树净，HEAD = KIT_SHA = F1，`ABORT-script-hash-compare.txt` git-head 行）。

## 结论

**selftest rc=4、`selftest FAILED: FileNotFoundError(2, 'No such file or directory')`
→ 按硬门停。** A/B（第 6 步）未跑，零 A/B 数据——连续第二次中止都停在第 0 步。
v3/v4 的模块作用域缺陷已不在失败链上：本轮 selftest 成功读到了驱动的顶层名字
（receipt 里 `checkpoint` 已按驱动默认解析），死亡点推进到第一次真实 checkpoint
I/O。编码器（两侧 `prepare_weights`）连续三轮（r1 v3、本窗 v5）从未被执行到。

## 失败原文

`5-selftest.txt` 逐字（`SELFTEST_RC=0` 是外层 tee 管道的 rc，判定按脚本 FAILED 行 +
docker wait `4`）：

```
prod id=329a7d53ed167b95dc70bae6f58857e5cae7acd8ccc283129c7a1b4e8b42d9e8 started=2026-12-27T09:25:39.476339588Z running=true
8ffec8f5122b013da685f550734fc3ae19fb39fafbb1ce8d629d2482bac185e4
m215-st
4
selftest FAILED: FileNotFoundError(2, 'No such file or directory')
m215-st
prod id=329a7d53ed167b95dc70bae6f58857e5cae7acd8ccc283129c7a1b4e8b42d9e8 started=2026-12-27T09:25:39.476339588Z running=true
side container removed; node receipts in /tmp/m215-st
total 4
-rw-r--r-- 1 colin colin 139 Dec 27 22:39 selftest.json
```

`ABORT-selftest-receipt.json`（容器内 `/probe/out/selftest.json`，docker cp 读回）：

```json
{
 "checkpoint": "/hub/DeepSeek-V4.1-Flash-1214",
 "platform": "linux",
 "exception": "FileNotFoundError(2, 'No such file or directory')"
}
```

异常无路径名、无 traceback（脚本失败分支 str() 异常对象，receipt 不记栈）。

## 根因证据（全部只读取证，`5b-readonly-forensics.txt` / `5b-hub-contents.txt`）

三行独立事实拼起来，失败层定位在**并排容器的挂载边界**：

1. `side_container.sh` create 行（本地树 L58–60）只给 `-e PROBE_OUT/-e PROBE_CAND
   -e M215_CHECKPOINT_DIR` 与资源旗标，**零 `-v` 挂载**——README §5「不 bind-mount」
   的形态，与 F3/F4 一致；
2. 生产容器 `docker inspect spark-ds41f` 的 `Binds`：
   `["/home/colin/nvmodels:/hub:ro","/home/colin/nvmodels/spark-ds41f/cache:/cache:rw"]`
   —— 生产里的 `/hub` 是 bind mount，不是镜像内容；
3. 宿主机 `/home/colin/nvmodels/`（即生产容器内的 `/hub`）**有**
   `DeepSeek-V4.1-Flash-1214/model.safetensors.index.json`。

合成：checkpoint 默认路径 `/hub/DeepSeek-V4.1-Flash-1214` 只在生产容器内存在；
并排容器没有 `/hub`，selftest 第一次按 `CHECKPOINT_DIR` 开文件即 FileNotFoundError。
`M215_CHECKPOINT_DIR` 的 `-e` 透传（v5 K4 所钉的一跳）本身没有被咬——值原样进了
容器，是值指向的路径在侧容器里不存在。缺确证的部分如实记：异常无路径名，不能逐字
指认驱动开的是 index 还是 shard 文件；但侧容器 `/hub` 不存在已由 create 行 + 挂载
语义 + 失败本身三面证实。修复形态（create 行挂载权重目录、或先 docker cp 索引 +
所需 shard、或调用方导出侧容器内真实路径）是协调员的决定，worker 不修。

归类：与 r1 的「三处 CAND_DIR 矛盾」「main() 局部作用域」同类——kit 的容器边界
缺陷（F9 族）。K4 钉住了 `-e` 能过 docker create 这一跳，钉不住值在容器内是否
可达；这是静态检查器的边界，实跑反馈即本窗产出。

## 非串线

节点 `/tmp/m215-ab/` 三脚本 sha256 与 HEAD 工作树逐字同
（`ABORT-script-hash-compare.txt`：`b06b4190…`、`ac4ce640…`、`761e0abf…`）。
side 容器独立名 `m215-st`，wait=4，容器已删，生产容器零 start/kill/rm/exec 写。

## 执行顺序（任务书 §3 逐字；每步 stdout tee 进本目录）

1. kit_check：`python3.12 scripts/kit_check.py` → **23 PASS / 0 FAIL + 26 条内建
   变异各咬其钉，0 problems**（`1-kit_check.txt`）。
2. hold 文件：节点 `~/spark-hold.json` **不存在**（`2-hold.txt`，NO-HOLD-FILE）。
   生产基线 before（`2-inspect-before.txt`）= F5 逐字。
3. precheck：`bash /tmp/m215-ab/precheck.sh` → `health 200` + 双 gauge + `precheck
   OK` rc=0（`3-precheck.txt`）。
4. 候选包：`git archive spark-ds41f-1221 packages/spark_ds41 | ssh … tar -x
   --strip-components=1` → `staged-ok`（`3-stage.txt`、`3-staged-ok.txt`）。
   CAND_DIR 单值成立，未试第二个值。
5. 脚本三件 scp（`4-scp.txt`）。
6. **第 0 步 selftest：失败如上**（`5-selftest.txt` + receipt）。未重试、未修、
   未绕；A/B 未开跑。
7. 只读取证 + 收尾核对（`5b-*`、`9-final.txt`）：生产身份 after 与 F5 逐字同；
   `docker ps -a` 仅 `spark-ds41f`；health OK。

## 偏离与未核

- 无任务书偏离（命令逐字、顺序逐字；`/tmp/m215-*` 按收尾核对原样保留在节点，
  `rm -rf /tmp/m215-*` 留给协调员窗口收尾定夺——节点侧仅剩证据，Mac 已有全量副本
  与 sha256）。
- 仍只有节点能答而本轮仍未答：真 scale 字节过不过两侧编码器（F8 的实测复核）、
  `docker cp` 后 `/probe/cand` 路径拼装（问题 (b)）、逐位门与配对差（问题 (c)）、
  JIT 层 13 vs 21 补丁栈——全部继续挂起。
- 节点 `~/` 未写；检出未写；`spark-ds41f` 检出与容器未动。
