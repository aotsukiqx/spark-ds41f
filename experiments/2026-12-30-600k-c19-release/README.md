# item 174 release 窗口 kit：600k × 19 进生产（`spark-ds41f-1214-600kc19` 的证据窗口）

只产证据不产 promotion：release commit 由协调员在窗口后按 r1 plan §2 写。本目录全部 Mac 侧可离线验证。

## 派工值（§0.3 写死，检查器钉）

| 值 | 值 |
| --- | --- |
| `WINDOW_SHA` | `e6f060faf565cf8640a88466da0ab2063c9f8935`（kit 提交本身；分支 tip 可前移，§1.4 断言祖先，节点检出 `$WINDOW_SHA`） |
| `RCP` | `_receipts/1229b-600kc19-rel`（Mac 侧，项目 `_receipts/` 下） |
| `IMAGE` / `IMAGE_ID` | `spark-ds41f:1214-copy31` / `sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1` |
| `NODE_RT` | `~/rt600kc19`（节点侧） |
| `WINDOW_HARD_MIN` | 360 min（计划 240 + 120 余量） |
| `HOLD_END` | `keep`（恢复后协调员四节点核后撤） |
| `KERNEL` | 1027（预检 `uname -r` 实读核对；出现 1019 即停问） |
| `PROD_SHA` | `5fce41e4bf66caf445c7f8df6b9cca1741c7f53a` |

## 文件

| 文件 | 是什么 |
| --- | --- |
| `window-brief.md` | 窗口任务书（预检 / 中继 / hold / 停产 / 镜像门 / 三 boot / 容量步 / 恢复 / hold 处置；结构沿 173 `b12cdf0b` 版） |
| `tp4-switched-600k-c19-dev.json` | 套件臂：extends `config/cluster.json` shape `tp4-switched-eb1a` + `VLLM_SERVER_DEV_MODE=1` + `serve_options` 6 flag 直写（A′ 已证 `set.sizing` 不生效） |
| `tp4-switched-600k-c19-prod.json` | 容量臂：同 extends、无 dev、同 6 flag（boot3；A″ 六钉启动门在 dev=0 上判读） |
| `judge.py` | 裁定 2（不劣化 + 容量过）的机器判定；三真表自比 → INCONCLUSIVE，A″ 回执 → 容量五项全解析；八列/五列块、`re.M` |
| `brief_check.py` | 离线检查器：66 钉基线 + 14 内建变异 + 2 judge 外部变异 + 三个执行钉（gate 三输入 / judge 两组真数据 / ssh 拒绝桩零调用） |
| `scripts/run-step.sh` 等 | 见下 |

## scripts/（全部入树；节点检出没有 kit 路径——1228e 教训，经 bundle 中继）

| 文件 | 来源 |
| --- | --- |
| `run-step.sh` / `boot-arm.sh` / `boot-gate.sh` | 173 `b12cdf0b` 形态改值：boot 文件进 `~/rt600kc19/`；boot-gate 加 A″ 六钉（len600k/seqs19/kv/cs114/thr16270）与 dev=0 分支 |
| `c19_step.py` `memprobe_600k_x19.py` `queue20.py` `probe_600k.py` `prefill32k.py` | A″ kit（`experiments/2026-12-27-600k-c19/scripts/`）原样复制 |
| `raw-5-4-det.sh` | A″ 5.4 det 块（六次 det + 12-15 记录钉值判读），回执路径改 `1229b-600kc19-rel` |

## 时间表（分钟；硬线 360）

预检 6 / 中继 1 / hold+停产 2 / 镜像门 1 / boot1 3 / release-b1 57 / ss-b1 6 / sampled-b1 22 / boot2 3 /
release-b2 57 / ss+sm-b2 28 / boot3 3 / det 12 / memprobe+queue 20 / c19+ttft+pre32 8 / 取回+三表+judge 15 /
恢复 6 / 收尾 4 → **合计 240**，余量 120。

## 已知坑（全钉进检查器；出处引 `_receipts/1229a-tilelang-rel/DEVIATIONS-window.md`）

1. **`--suite release` 解析到 stock v3**（`2c1698722faf`）不是 12-16 记录的 `release-eb1a` v4（`4dd968266ceb`）——
   1229a attempt1 因此作废。本 kit 所有 bench 行写 `--suite release-eb1a`，门钉 suite sha。
2. **冷却**：`--cool-below 60 --cool-timeout 900 --allow-mismatch`（12-16 同站实际旗）；skill 的 `--cool-below 0`
   是旧段。
3. **热停**：同 (arm, suite) 重跑配额 1；第二次 → 停窗恢复报 INCONCLUSIVE。九步 exit 0 但 FAIL 行（1229a 形态）
   → run 保留归档拉回 Mac，协调员补算。
4. **release rc=1 puzzle**：rc≠0 但每步 exit 0 且无 FAIL 行 → 门块以代码判 puzzle 形态，记录后继续。
5. **rc 行**：`set -e` 下不靠 `echo rc=$?`；`run-step.sh` 落 `rc=N start=… end=…` 一行，`wait_rc` 读。
6. **恢复不带 `--change-shape`**；生产仍是 16/716k（release commit 才改），恢复门断言 dev=0、seqs=16、len=716800、
   Engram `reused=8 written=0`、health 200。
7. **节点侧零 `git archive <tag>`**（节点无 1221 后的 tag）；kit 文件只经 bundle。
8. **容器内层**：无 `docker run/exec … bash -c "bash …"` 形态（`--entrypoint bash` + `-c` 陷阱，1228e）；`mkdir -p`
   预建全部目标目录。
