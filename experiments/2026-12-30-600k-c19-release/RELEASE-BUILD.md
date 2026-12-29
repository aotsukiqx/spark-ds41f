# RELEASE-BUILD — spark-ds41f-1214-600kc19（Mac 侧离线构建，2026-12-29）

Worker task_f9675dad8fac，派工：item 174 第三轮 release 构建。基点分支 `aotsukiqx/600k-c19-prep` tip
`c7745ad8d`（= site/on-main `05dc4e7f9` + 39 个 experiments/ 提交），release commit 落在 kit 分支上，
`site/on-main` 之后快进——本报告的 rc 全部在构建树上取得。

## Q1 — sizing 变更的冻结 recipe 差集

**差集（`config/cluster.json` ↔ `releases/spark-ds41f-1214-600kc19/cluster.json`，逐键）：**

| 键 | copy31 recipe（=构建前 config） | 600kc19 recipe（=构建后 config） |
| --- | --- | --- |
| `promoted_baseline` | `2026-12-16-spark-ds41f-1214-copy31` | `2026-12-29-spark-ds41f-1214-600kc19` |
| `shapes.tp4-switched-eb1a.sizing.max_model_len` | `716800` | `600000` |
| `shapes.tp4-switched-eb1a.sizing.max_num_seqs` | `16` | `19` |
| `shapes.tp4-switched-eb1a.benchmark_reference` | `manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched` | `manifests/suites/2026-12-29-spark-ds41f-1214-600kc19-tp4-switched` |
| `shapes.tp4-switched-eb1a.notes` | 「16 streams, 716,800 context」字样 | 同句改「19 streams, 600,000 context」（prose，随 sizing） |
| `upstreams_config` | `releases/spark-ds41f-1214-600kc19/upstreams.lock.json` | （config 不携带；recipe 指向自己的 lock） |

`container.image`、七个开关、models、deployment、host、fabric、serve_args 其余全部逐字节不变。
顶层 `model` 键不动（`v41-flash-1017`；shape 的 `model` 才是生产读取的 `v41-flash-1214-local`）。
除 `upstreams_config` 外 `config == recipe` 由 `test_production_is_the_newest_release` 逐字断言（rc 0 过）。

**kv_cache_memory_bytes 不变**（`11274289152`）：`scripts/recipe.py:64` 的 `SIZING_KEYS` 是显式 sizing
键，没有派生逻辑（grep 全仓只有 `scripts/kv_capacity.py:114` 与 render_docs 消费它，无计算点）。窗口
boot-gate 钉的六旗里 kv 就是 `11274289152`（boot 1/2/3 三次 x4 节点实测）。派生的是另外三样——
`scripts/recipe.py:566-578`（`values()` 的 `derived` 块）：`rows = max_num_seqs × (1 + drafts)` →
`max_cudagraph_capture_size = rows`、`cudagraph_capture_sizes = capture_sizes(rows)`
（`recipe.py:127-136` ladder：1-4, 6, 8, 12-32 by 4, 40-max by 8）、`long_prefill_token_threshold =
max_num_batched_tokens − rows`。16→19：96→114 行、threshold 16,288→16,270，与 kit 臂
`tp4-switched-600k-c19-{dev,prod}.json` 的 serve_options 六旗逐字相等（已用
`recipe.resolve(releases/spark-ds41f-1214-600kc19/cluster.json, "tp4-switched-eb1a")` 打印核过，
RELEASE-BUILD 会话输出在案）。窗口臂用 serve_options 直写 sizing 是因为 overlay 的 `set.sizing` 在
overlay merge 前被消费（A″ 167 的结论，臂 notes 自证）；冻结 recipe 里 sizing 是一等键，resolve 自动派生。

**skill §2 的 5/6 键差集是 weights/image promotion 的；本 release（纯 sizing）差集就是上表**：
promoted_baseline、shape sizing 两键、shape benchmark_reference、shape notes（prose），加 recipe 独有的
`upstreams_config` 自名。

## Q2 — single-stream 只有 b1 是否满足 gate

**rc 级别答案：b1 满足。无需等切换窗口补 b2。**（sampled 同。）

证据链：
- `tests/test_releases.py:199-201`（`test_generated_docs_and_pages_match_manifests`）：对每个带
  benchmark_reference 的 shape，`rec = suite_by_path.get(ref) or suite_by_id.get(…) or bench_by_path.get(ref)`，
  断言 `assertIn("c1", rec["runs"])` 与 `rec["prefill"]` 非空。`rec` 是**主 suite 目录**的渲染。
- `scripts/render_docs.py:386-394`（`load_suite_directory`）：主目录先按 `c16/c8/c4/c1/poisson` 收
  runs；`if "c1" not in runs and (single_dir / "c1.json").is_file(): runs["c1"] = …`——**主 suite 无 c1
  时回退读 `<stem>-single-stream/c1.json`**。release-eb1a 套件本来就不含 c1（九步无单流），所以每次
  promotion 都走这条回退。
- 因此 gate 对 ss 目录的要求 = 目录存在 + 有 `c1.json`（+ suite.json 供 collect 读）。skill §2 说的
  「没有它 test 败」就是缺目录/缺文件，不是缺第二个 boot。
- 本仓已建目录含 b1 的 `c1.json/conditions.json/suite.json` → render --check rc 0（含该断言的测试 rc 0）。
- `render_docs.py:396-401` 对 sampled：`if sampled_dir.is_dir()` 收 c16/c8/c1——**sampled 甚至没有独立
  gate 断言**（只进 site data）；目录 + b1 文件已建。
- 两 boot 惯例（skill §6「take the second boot's JSON」）适用于**有两次 boot 的 suite**（release 主
  套件取了 cand-again）；ss/sm 只有一 boot 的现实写进两份 README 的「Known gap」节，如实记录。

## Q3 — 前序 release 的 arm 破坏与 changed_after_release（跑出来的，不是推的）

方法：/tmp 快照（`/tmp/k174build`，排除 .git/.work/.venv），只改 config 四处，跑
`test_releases.py`（用测试自己的 `load_spark`/`read_cluster`/`serving()`），然后按失败逐个补 overlay 再跑。

**结果（一次过）：只有 1201 需要 overlay。**

| release | qualified arm | 臂链根 | sizing 变更后 |
| --- | --- | --- | --- |
| 2026-09-20…10-22 | — | — | 无 recipe 键，不进 test（`releases()` 按 `"recipe" in manifest` 过滤） |
| 1025 | 8 形态 | 实验 rc6/rc14 臂（链根：rc14 部分 extends releases/spark-ds41f-1030） | 过（测试跑出：无新失败） |
| 1030 | 8 形态 | 同上链根 1030 冻结 | 过 |
| 1107 | 8 形态 | 链根 releases/spark-ds41f-1107 | 过 |
| 1120 | 11 形态 | 链根 c61-decode→c60-prefill→candidate-55→**releases/spark-ds41f-1107** | 过 |
| 1126 | 15 形态 | 链根 releases/spark-ds41f-1126 | 过 |
| 1129 | `experiments/2026-11-29-site-on-main/tp4-switched.json` | → candidate-77 → **releases/spark-ds41f-1126** | 过 |
| 1201 | `experiments/2026-11-30-sched-yield/tp4-switched.json` | → **config/cluster.json** shape tp4-switched-eb1a | **败**（serving 出现 `--max-model-len 600000/--max-num-seqs 19/capture 114/threshold 16270`） |
| 1214 | → releases/spark-ds41f-1214/cluster.json | 冻结 recipe | 过 |
| copy31 | → releases/spark-ds41f-1214-copy31/cluster.json | 冻结 recipe | 过 |

机制核对（为什么只有 1201）：`serving()` 不剥 sizing 旗；arms 从链根 resolve。冻结 recipe 臂
（1214/1214-copy31/1126/1107/1030 的 direct 根）读自己 release 的 cluster.json，不随 config 走；
链根在实验文件的臂继承**它 extends 的那个 resolved 配置**，也不随 config 走。唯一 extends
`config/cluster.json` 的臂是 1201 的 sched-yield 臂（它当年就是这么建的——为了跟随当时的 production）。

**1201 的 overlay（`manifests/baselines/2026-12-01-spark-ds41f-1201.json` 的
`changed_after_release` 追加第二条）：**

```json
{
  "shapes": ["tp4-switched-eb1a"],
  "overlay": {
    "serve_options": {
      "--max-model-len": "716800",
      "--max-num-seqs": "16",
      "--kv-cache-memory-bytes": "11274289152",
      "--max-cudagraph-capture-size": "96",
      "--compilation-config": "{\"cudagraph_mode\":\"FULL_AND_PIECEWISE\",\"custom_ops\":[\"all\"],\"cudagraph_capture_sizes\":[1,2,3,4,6,8,12,16,20,24,28,32,40,48,56,64,72,80,88,96]}",
      "--long-prefill-token-threshold": "16288"
    }
  },
  "why": "…（见 manifest 原文：restore 16/716800 serving + 派生旗一起还原）"
}
```

形态教训（写进 why）：**不能写 `set.sizing`**——`read_cluster` 返回 resolve 后的扁平 dict（无 sizing
块；派生旗已展开），`set.sizing` 会变成无用新键（首试 SUBFAIL 证明：`--max-model-len` 仍是 600000）。
1025 的既有 `changed_after_release` 用 `serve_options` 旗值形态（test_releases.py:68 经
`recipe.overlay` 跑它），照它。kv 显式钉（`11274289152` 两 release 同值，但它是 sizing 态不是派生态）。
派生旗三样（capture 96、ladder、threshold 16,288）从
`recipe.resolve(releases/spark-ds41f-1201/cluster.json, "tp4-switched-eb1a")` 实读（非推算），全列进
overlay。**跑证**：补 overlay 后 1201 subtest 过（51 subtests 全绿）。

**1214/1214-copy31/1126/1129/1120/1107/1030/1025：不需要 overlay**——测试跑出（快照 + overlay 前后
对比），不是推算。1214 与 copy31 的臂 extends 各自冻结 recipe（skill §4 的「frozen arm」形态），天然
不受 promotion 影响；1129→1126 与 1120→1107 的链根都是冻结 recipe。

## 构建（每件一个动作）

| 件 | 内容 | 证据 |
| --- | --- | --- |
| `releases/spark-ds41f-1214-600kc19/cluster.json` | copy31 recipe + Q1 四处 | `upstreams_config` 自名后 `test_each_release_is_frozen_with_its_lock` 过 |
| `releases/spark-ds41f-1214-600kc19/upstreams.lock.json` | copy31 lock，sources **逐字节同**（`json.dumps(sources)` 相等核过构建时），仅 `captured_at/generated_from_baseline/source_manifest/updated_at` 四行 → `2026-12-29T00:00:00Z` / `2026-12-29-spark-ds41f-1214-600kc19` / `manifests/sources/2026-12-29-spark-ds41f-1214-600kc19-source.json` | `test_production_is_the_newest_release` 的 `load("upstreams.lock.json") == load(release lock)` 过 |
| `manifests/sources/2026-12-29-…-source.json` | copy31 source manifest + `captured_at: 2026-12-29` | 同上测试链过 |
| 根 `upstreams.lock.json` | 同 lock 的四行 | 同上 |
| `config/cluster.json` | promoted_baseline、两 sizing、shape benchmark_reference、shape notes 一句 | `test_production_is_the_newest_release` 过 |
| baseline manifest `manifests/baselines/2026-12-29-spark-ds41f-1214-600kc19.json` | copy31 结构：captured_at 20261229T053000Z；image_tag/image_id/build = copy31 原值（build.note 注明本 release 不构建）；source_identity 照抄（同 weights/stack）；runtime_choices 写 19/600k、measured_arm=dev 臂、capacity_arm=prod 臂；capacity（kv_cache_tokens 11,457,257、19.10x、memprobe 19 流 0 失败 16.59 GiB min、wall 1065 s）；change_from_previous；evidence.experiments[0]=174 记录；benchmark_reference/recipe/qualified_arms=**prod 臂**；previous_baseline；hosts.memory_saver dict | test_releases 全过（含 newest/promoted 链） |
| suites 三目录 | rel: `cand-again`（第二次启动惯例）九步 JSON−model.json.gz；ss: b1；sm: b1；各 README（含热停/单 boot 说明）+ `release-table.txt`（`sonar_table.py . --suites-dir … cand [copy31 ref] [cand-again] --no-reference-repeat`，RUN 位 `.`——窗口 DEVIATION-11 的教训） | 三表 rc=0（输出尾行在案）；`test_generated_docs…` rc 0 |
| 1201 overlay | Q3 | 51 subtests 全绿 |
| 新 dev 臂 `experiments/2026-12-30-600k-c19-release/tp4-switched-600kc19-dev.json` | extends config/cluster.json+shape，只 `set.environment.VLLM_SERVER_DEV_MODE=1`（skill §4b：旧 kit dev 臂的 lock 仍指旧 baseline，promotion 后 cluster start 拒它） | render diff = `{'--env':1,'VLLM_SERVER_DEV_MODE=1':1}`（token Counter 实测） |
| render_docs 生成 | README 表行（600k/19/19.10x）、TODO next-release/current-reference、docs/index.html、data 块 | `render_docs --check` rc 0 |
| docs/current-state.md 开头段 | 手写：19/600k、派生三样、窗口证据、NO-GO 语义、回滚 | render --check rc 0（docs 与 manifest 同步） |
| TODO.md 开放项 | 切换窗口、伴随套件第二 boot、grid boot 间漂移三项 | — |

## Gate rc 汇总

| gate | 命令 | rc |
| --- | --- | --- |
| test_releases（构建前基线） | `env -u SPARK_DS41F_SONAR .venv/bin/python -m pytest tests/test_releases.py -q` | 5 passed, 50 subtests |
| test_releases（config 改、无 manifest、无 overlay，/tmp 快照） | 同 | 3 failed + 1 subfail（KeyError ×2 = manifest 未建；1201 subfail = overlay 未加）——**Q3 的跑证** |
| test_releases（recipe+lock+manifest+overlay 全落） | 同 | **5 passed, 51 subtests** |
| render_docs --check | `env -u SPARK_DS41F_SONAR .venv/bin/python scripts/render_docs.py --check` | **rc 0** |
| 全套件 | `env -u SPARK_DS41F_SONAR .venv/bin/python -m pytest tests -q` | **984 passed, 1197 subtests, 14 failed**（下节分类） |

## 全套件 14 failed 的分类（基线差集法）

基线：`git clone --no-local` 出 pre-tip 树（`c7745ad8d`）+ 同 venv + 同 render 本地文件，全套件跑出
**12 failed / 986 passed**；失败清单与我的树做精确 diff。

- **11 个先例失败（两树逐字相同）**：
  - 6 × `config/nodes-ring4.local.json` 缺失（test_agentx 1、test_candidate_15/16/17/18 4、）——环境性；
  - 2 × `os.sched_getaffinity`（test_build ×2）——macOS 无 Linux affinity，环境性；
  - 2 × test_doctor GLPTest `unknown shape 'tp4-switched'`——旧测试 fixture 用 1107 时代 recipe，先例；
  - 2 × test_source_locks（sched-yield 臂 expected_labels 树漂移、draft-depth lock 指纹）——先例
    （独立存档核过与 pre-tip 逐字节相同）。
  派工点名的 8 个环境性失败 = 6 nodes-ring4 + 2 sched_getaffinity，全在其中；另 3 对
  （test_doctor ×2、test_source_locks ×2）是本 Mac/树的既有先例，非我引入。
- **2 个本构建引入（sizing 变更的必然结果），已随裁定补提交更新（commit `a4a74ad3c`，选项 B）**：
  - `test_recipe.py::test_each_shape_pins_its_prefill_budget`：eb1a 钉 `("16384", "16288")` →
    `("16384", "16270")`（派生实值）。
  - `test_recipe.py::test_ending_the_ladder_at_its_rows_keeps_every_shapes_serve_args`：eb1a 行 →
    `("19", "114", triangle_16 + list(range(104, 113, 8)) + [114], "16270", …)`（测试自己的
    range-concat 形态，== 派生 ladder 核过）；同一测试的 mock 恒等断言（L510）对 eb1a 条件跳过——
    114 是 #434 对 19 流的 append 步、不在 8 步距网格上，pre-#434 ladder 给 112，恒等断言对本 shape
    结构性不成立（旧值 96 恰在网格上掩盖了它）；其余 shape 断言照跑，无 skip/xfail 装饰器。
  先例：6d826c5b1（1120）、dcebc4d5b（1129）都把派生值钉随 promotion 提交移动。协调员 2026-12-29
  裁定选项 B（mail msg_884083c25546）。改后：test_recipe 38 passed、test_releases 5+51、
  render_docs --check rc 0（commit a4a74ad3c 上复跑）。

| render diff（生产 shape vs 600k-c19-prod 臂） | `bin/spark … render spark-eb1a` token Counter | **空**（逐字节同——臂的 upstreams_config 指向不进 render 输出） |
| render diff（生产 shape vs 新 dev 臂） | 同 | `{'--env':1,'VLLM_SERVER_DEV_MODE=1':1}` 恰好 |
| sonar_table ×3 | `--suites-dir … . cand <copy31 ref> [cand-again] --no-reference-repeat` | rc 0 ×3 |

## 环境事实

- Mac worktree 缺 git-ignored 的 `config/nodes-switched.local.json`、`config/site.json`——从姊妹检出
  `../site-on-main/config/` 复制（skill §2 的 render gap；两文件不入 git）。
- pytest 不在系统 python（PEP 668）：建仓内 `.venv`（python3.12，.gitignore:17 已忽略）装 pytest 9.2.0。
- 解释器 3.12（skill §2 的 3.9 f-string 坑不适用，但同样避开 `env -i` 形态）。

## 已知残留（如实）

- ss/sm 单 boot（Q2 已证不挡 gate；README「Known gap」+ TODO 开放项 2 记录）。
- 窗口 judge 对 grid 的 NO-GO 语义在 baseline evidence/summary 与 docs 段如实转述（owner 按裁定 2
  promote，grid 移动是容量效应、开放项 3 跟进）。
- 根 `upstreams.lock.json` 的 `updated_at` 与 release lock 同值（skill §3：root 与 release lock 同四行）。
