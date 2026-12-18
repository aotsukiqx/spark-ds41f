# Tier-2048 x weave-20 window receipts (`2026-12-18-s1-layer-slice-mvp`, item 119)

Window: S1 组合窗口「档位 2048 + 切点 20」，四臂 `tier8192-noweave` → `tier8192-weave20` →
`tier2048-noweave` → `tier2048-weave20`，`WINDOW_SHA=985105f61e437bee1a2e9992148fe684518c462c`，
hold holder `ctx_8c766e1395b7`，`T0=2026-12-18T05:38:32Z`，恢复完成 `2026-12-18T05:53:14Z`。

## 来源与目录

- 本机 `~/rt1218t/`（`/Users/colin/rt1218t/`，只读）原样拷入：
  - `local/`（29 个文件）：顶层回执 `0-dispatch.txt`、`1-*`、`2-*`、`3-relay.txt`、`4-mount-check.txt`、
    `5-{1..4}-<arm>-{boot,driver}.txt`、`5-5-failed.txt`、`5-6-report.txt`、`5-6-report-adjusted.txt`、
    `5-6-report-detail.txt`、`6-restore.txt`、`7-final-state.txt`、`7-hold-removal.txt`、`SUMMARY.md`、
    `nodes-head.txt`、`vars.sh`。
  - `probe/`（28 个文件）：四臂 `tier8192-noweave`、`tier8192-weave20`、`tier2048-noweave`、
    `tier2048-weave20` 的探针 JSONL 与 `responses.json`。
  - `failed/`（13 个文件）：§5.5 取证的四节点日志与 `first-error.txt`，以及两个
    `failed-*-tmp-spark-eb1a/` 下的非空文件（`ep-kernels-wheels.sha256`、`vllm-wheel.sha256`、
    0 字节 `uv-05f7b0856e340464.lock`）。
- 共 70 个回执文件、521735 字节；`find local probe failed -type f | xargs stat -f %z | awk` 求和与源目录一致，
  逐文件 `cmp` 与源一致。
- `failed-*` 的归属：`failed-tier8192-noweave-*` 是 §5.1 驱动内联断言 `rows == 8192` 失败
  （实际 rows 8202/8203/8200）后按 §5.5 取证；`failed-tier2048-weave20-*` 是 §5.5 首次执行时远端
  `FAIL_ARM` 默认值（`tier2048-weave20`）生效且 worker 无 `~/rt1218t`、只抓到 head 日志的标签噪声。
  两者都**不是引擎崩溃**，也不是 Boot 4 失败（四臂 boot gate 全 ok、driver rc=0）。
- `failed-*-tmp-spark-eb1a/` 内的空目录（`root/cutlass_python_cache`、`tmp*`、`torchinductor_root`）
  无文件，git 不跟踪。

## 改名与压缩规则

- `*.log` 改名 `*.log.txt`（仓库 `.gitignore` 忽略 `*.log`）：
  `failed/failed-tier8192-noweave-spark-{eb1a,141e,a89f,2fe7}.log.txt`、
  `failed/failed-tier2048-weave20-spark-eb1a.log.txt`（共 5 个）。
- 最大文件 51416 字节（`failed/failed-tier8192-noweave-first-error.txt`），无文件超过 200 KB 阈值，
  均未压缩；其余文件按字节原样拷贝。

## SHA256SUMS

- 每文件一行 `shasum -a 256`，路径相对 `receipts-tier2048/`；覆盖除 `SHA256SUMS` 自身外的全部文件
  （含本 `README.md`，共 71 行 = 70 个回执 + 本说明）。
- 校验：`cd experiments/2026-12-18-s1-layer-slice-mvp/receipts-tier2048 && shasum -a 256 -c SHA256SUMS`。

## 数字抽取

- `scripts/extract_receipts_tier.py` 只读本目录，输出主 README N.5 节的全部数字：
  `python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/extract_receipts_tier.py --format markdown`。

## 凭据扫描

对这 70 个回执文件做宽匹配
（`hf_[A-Za-z0-9]{20}`、`ghp_`、`github_pat_`、`sk-[A-Za-z0-9]{16}`、`BEGIN .*PRIVATE KEY`、
`ANTHROPIC_API_KEY`、`OPENAI_API_KEY`）：0 命中。探针回执里的 `chatcmpl-…` 是请求 id，不是凭据。
