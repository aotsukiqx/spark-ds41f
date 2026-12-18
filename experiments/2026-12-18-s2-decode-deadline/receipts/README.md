# S2 DecodeDeadline 窗口回执（2026-12-18，两次窗口）

本目录收存 `experiments/2026-12-18-s2-decode-deadline/` 两次窗口的回执。两次窗口都只做筛选、无 promotion：
第一次窗口在候选臂确定性阶段崩溃后按硬门恢复；第二次窗口在修复提交 `e7ebbbc8c4f70b285868a4ab245b64687f5c0c34`
上完成两臂两轮启动、确定性与突发门（突发门 FAIL），并恢复生产。

## 来源与布局

- **run1**（第一次窗口，worker `ctx_4f9c8b2f666f`，窗口提交 `719cd5c559ca946a54e983868696bb3c4de362b9`）：
  本机旧目录 `~/rt1218s2-run1/`（原名 `~/rt1218s2/`，崩溃后改名保留）的 33 个文件 → `receipts/run1/local/`
  （32 个普通文本文件 + 1 个 gzip 崩溃日志）。没有 `head/` 目录；窗口在恢复生产前中止，头节点的构建日志与
  boot/det 日志未取回（当时的 `~/rt1218s2/` 随后被第二次窗口复用）。
- **run2**（第二次窗口，worker `ctx_871d0f45c816`，窗口提交 `e7ebbbc8c4f70b285868a4ab245b64687f5c0c34`）：
  本机 `~/rt1218s2/` 的 94 个文件 → `receipts/run2/local/`（38 个本机文件）与 `receipts/run2/head/`（56 个头节点
  `~/rt1218s2/` 取回的文件：`build/`、`burst/`、`det/`、`replay/`、`active-arm.txt`、`image-labels.txt`、
  `nodes-head.txt`、`prod-sha.txt`、`vllm-tree.txt`）。头节点 `~/rt1218s2/` 未动。
- **`extract.txt`**：不是节点原始回执，是 `scripts/extract_receipts.py` 从上述回执抽取结果数字的输出，首行记了
  命令 `python3 experiments/2026-12-18-s2-decode-deadline/scripts/extract_receipts.py`。每个值都带
  `receipts/...:行号`；突发门原始指标也从 `head/burst/*/{prometheus-1s.jsonl,requests.jsonl}` 重算并与
  `run2/local/5-6-gates.txt:52-64` 逐项核对。

合计 127 个节点回执文件（run1 33 + run2 94）+ `extract.txt`，`du -sh receipts` 约 2.8 MB。

## 改名与 gzip 清单

仓库根 `.gitignore` 的 `*.log` 忽略所有 `.log` 文件；所有 `*.log` 改名为 `*.log.txt`（或压缩为 `*.log.gz`），
内容不变。大于 200 KB（204,800 B）的文本文件用 `gzip -6 -n`（无 mtime 与原始文件名头）压缩；每个 gz 都解压后与
原始文件 `cmp` 逐字节一致。其它文件原样复制，未做改写、过滤或换行规范化（例如 `5-4-crash-facts.txt` 保留了
原文件里的 `\r`）。

### gzip（原大小/原 sha256 与入仓 gz 大小/sha256）

| 原文件 | 原大小 (B) | 原 sha256 | 入仓文件 | gz 大小 (B) | gz sha256 |
| --- | ---: | --- | --- | ---: | --- |
| `~/rt1218s2-run1/s2deadline-b1-engine-crash.log` | 355,872 | `55b5957b16c5aba8dfc9e43492eee081e26d568614565804d694afef75986473` | `run1/local/s2deadline-b1-engine-crash.log.gz` | 15,867 | `69a2abd5143a444fd9033d29be734cf099f9c21247270bbcdac50c3d6c2105ce` |
| `~/rt1218s2/head/build/logs/image.log` | 779,707 | `9f60f23120d0ca135d8c4081a0a56b3107bbfc21cb6eaa588b28b8c4f7609060` | `run2/head/build/logs/image.log.gz` | 22,523 | `f1b83582558ea20f8849fe532631dbb71cd79db0ca60ce0a471c4c6c6921aa66` |
| `~/rt1218s2/head/replay/p1.txt` | 860,204 | `76282b34ff666275116c14032dd910d5c45a3f6147a39f1d989b1c584df77944` | `run2/head/replay/p1.txt.gz` | 205,060 | `79dcc2213e0a3e99fb0a560f2b6cb3349965e0990ed56316e616922005a91617` |
| `~/rt1218s2/head/replay/p2.txt` | 1,325,725 | `d8a4ecc85f04a82663e2a03352c22784de0eeec74693b3aa806eab6a9020c947` | `run2/head/replay/p2.txt.gz` | 315,277 | `5e60c1549ee977dad2fe2b1e0d343d738c40976c0608394a7224d80dddf3884b` |
| `~/rt1218s2/head/replay/p3.txt` | 1,629,318 | `fe8f7a36d86413b2990f52538a11d2a8513aba95a2cffb3ad8b2304a00868499` | `run2/head/replay/p3.txt.gz` | 387,392 | `2b43b6062c6352b82cf94f7424f02b8c0934b4b8a0b339582702770334fda08a` |
| `~/rt1218s2/head/replay/p4.txt` | 1,351,020 | `bfeef8ef4af6e451aca558ef57cc558bc6f02b81f95bdf67a0cb0b8d52465bc5` | `run2/head/replay/p4.txt.gz` | 321,297 | `2356fdaccd3edc9f6c4c8b98ade7a33a334b37e904b0a7ae9f2139dc688467d7` |

### `.log` → `.log.txt`（全部小于 200 KB，内容未变）

| 原文件 | 入仓文件 | 大小 (B) | sha256 |
| --- | --- | ---: | --- |
| `~/rt1218s2/head/build/logs/prepare.log` | `run2/head/build/logs/prepare.log.txt` | 2,488 | `f05fe27d4ec9fa784f0773797e5a90510ced8d75cf64a5f6cc1d0ef2a826bd4e` |
| `~/rt1218s2/head/build/logs/distribute.log` | `run2/head/build/logs/distribute.log.txt` | 192 | `363c15d3ff18b66fd27f5ec32e6bbbb9077c2d3017482148ea81fb632d21fc9c` |
| `~/rt1218s2/head/burst/control-b1/engine.log` | `run2/head/burst/control-b1/engine.log.txt` | 187,988 | `4bca9f3cef237067994ba2f262001e4dd3419300135b30b425f9911441155ef8` |
| `~/rt1218s2/head/burst/control-b2/engine.log` | `run2/head/burst/control-b2/engine.log.txt` | 188,065 | `70f0c5fb1519bd08076a6736809e18d1735443fd7ee94e3340cae0d67dd1026f` |
| `~/rt1218s2/head/burst/s2deadline-b1/engine.log` | `run2/head/burst/s2deadline-b1/engine.log.txt` | 189,531 | `49e2b1323d32117803da47a17275da341cef51889a8a297564f3a96c1bb56e49` |
| `~/rt1218s2/head/burst/s2deadline-b2/engine.log` | `run2/head/burst/s2deadline-b2/engine.log.txt` | 189,441 | `17e713fcbd4b839112c828628ae1c7d09358aa6a6f4e4d6f87e94a14c52ea4c2` |

## 目录内容

### `run1/local/`（本机 `~/rt1218s2-run1/`，33 个文件）

`0-dispatch.txt`（`WINDOW_SHA=719cd5c5…`）、`1-start.txt`（T0=00:00:11Z）、`1-aliases.txt`、`1-precheck.txt`、
`1-prod-sha.txt`、`1-relay-local.txt`、`2-hold.txt`、`2-stop.txt`、`3-relay.txt`、`4-1-prepare*`、`4-2-image*`、
`4-3-distribute*`、`4-4-image-labels.txt`、`5-1-control-b1-{boot,burst,det}.txt`、
`5-2-control-b2-{boot,burst,det}.txt`、`5-3-control-det-gate.txt`、`5-4-s2deadline-b1-{boot,det}.txt`、
`5-4-crash-facts.txt`、`s2deadline-b1-engine-crash.log.gz`、`6-restore.txt`、`7-wrap.txt`、`vars.sh`。
没有 `2-watchdog.txt`（预检与收尾记录 `watchdog=inactive`）。
`5-4-crash-facts.txt` 里的 `scheduler.py:4009` 等行号对应头节点完整 engine log，与 `s2deadline-b1-engine-crash.log.gz`
行号一致（`109` deadline 日志、`185/187/212/214` sink draft_zero rejection、`216` fatal、`230/231` 断言、`243`
EngineDeadError、`464` 起共 9 条 500）。

### `run2/local/`（本机 `~/rt1218s2/`，38 个文件）

`0-dispatch.txt`（`WINDOW_SHA=e7ebbbc8…`）、`1-aliases.txt`、`1-precheck.txt`、`1-prod-sha.txt`、`1-relay-local.txt`、
`1-start.txt`（T0=01:33:04Z）、`2-hold.txt`、`2-stop.txt`、`2-watchdog.txt`、`3-relay.txt`、`4-1-prepare*`、
`4-2-image*`、`4-3-distribute*`、`4-4-image-labels.txt`、`5-1-control-b1-{boot,burst,det}.txt`、
`5-2-control-b2-{boot,burst,det}.txt`、`5-3-control-det-gate.txt`、`5-4-s2deadline-b1-{boot,burst,det}.txt`、
`5-5-s2deadline-b2-{boot,burst,det}.txt`、`5-6-gates.txt`、`6-restore.txt`、`7-closeout.txt`、`t0.epoch`（1797557584）、
`vars.sh`。

### `run2/head/`（头节点 `~/rt1218s2/` 取回，56 个文件）

- `build/logs/`：`prepare.log.txt`、`image.log.gz`、`distribute.log.txt`；`build/rc/`：`prepare.txt`、`image.txt`、
  `distribute.txt`（各 1 行 rc 与起止时刻）。
- `burst/{control-b1,control-b2,s2deadline-b1,s2deadline-b2}/`：每个 4 个文件 `engine.log.txt`、
  `prometheus-1s.jsonl`、`requests.jsonl`、`summary.txt`（16 文件）。
- `det/{control,s2deadline}/det-b{1,2}/{lp1,lp2,txt1,txt2,r6g_lp,r6g_txt}.txt`（24 文件；每个文件最后一行是
  temperature-0 determinism 摘要 JSON）。
- `replay/`：`manifest.json`、`p1.txt.gz`、`p2.txt.gz`、`p3.txt.gz`、`p4.txt.gz`。
- `active-arm.txt`、`image-labels.txt`、`nodes-head.txt`、`prod-sha.txt`、`vllm-tree.txt`。

### 与 `window-brief.md` §12 的差异

- §12 列了头节点 `hold.py`，本次取回的 `head/` 里没有 `hold.py`（头节点目录 `~/rt1218s2/` 未动，未取回该文件；
  `local/2-hold.txt` 记了 hold 文件内容与 PID，`local/7-closeout.txt` 记了撤除结果）。没有凭据文件被遗漏或带入。
- 第一次窗口没有取回头节点构建日志/`head/`，只有本机 `run1/local/`；崩溃日志在工作目录内（`s2deadline-b1-engine-crash.log.gz`）。
- `7-closeout.txt`（run2）与 `7-wrap.txt`（run1）是回执目录里实际的收尾文件名；`5-4-crash-facts.txt` 是 run1 追加的
  崩溃事实汇总，§12 没有列。
- `run2/head/replay/manifest.json` 里的路径是头节点路径 `/home/colin/rt1218s2/replay/...`；回执在 `run2/head/replay/`。

## 凭据扫描记录

入仓前对 `receipts/` 下全部 128 个文件（不含本 README；`.gz` 先解压再逐行扫描，不是只扫压缩字节流）按凭据形态扫描：

- 模式：`ghp_`、`github_pat_`、`hf_[A-Za-z0-9]{8,}`、`sk-[A-Za-z0-9]{8,}`、`AKIA[0-9A-Z]{16}`、
  `Bearer <token>`、`ssh-rsa AAAA`、`BEGIN (RSA|OPENSSH|EC|DSA) PRIVATE KEY`、`HF_TOKEN`、`api[_-]?key[=:]`、
  `Authorization:`、`token=`、`password`、`secret`（后三个为宽模式，仅作人工复核）。
- **凭据形态命中 0**（无 key/token/password 字面值）。
- 仅 1 处宽模式词命中（同一行命中 `Authorization` 与 `secret`）：
  `run2/head/build/logs/image.log.gz:231`（原 `image.log` 第 231 行），是 build 日志回显的 Dockerfile 行
  `RUN --mount=type=secret,id=github_token,required=false ... AUTHORIZATION: basic $github_auth`，只有变量名与
  mount 声明，没有值。按原样保留。
- 日志中的 `192.168.2.*` 与 `127.0.0.1` 是既存内网地址，按原样保留。未对任何回执做改写（只做了上表的改名与 gzip）。

## 逐文件 sha256（入仓文件，不含本 README）

格式：`sha256  size(B)  path`。`extract.txt` 是本目录生成的抽取输出；其余 127 个为节点回执的入仓副本。

```text
dbf379c93ff4f57b27a79f7d9686a0961e5653c604c7066274cdbb96eeb574d6     32136  extract.txt
ccc242602080db5b013fea6d612e940228bd1922b322a97acdb4df49a9b235bb        88  run1/local/0-dispatch.txt
6b548a9a06a5f28b52cd787a472dd20c76dede37fa3f4837355e7870890b3252       256  run1/local/1-aliases.txt
46b8d369914be0d682cd78736a42c43bfaa677b3c0245ff8c9cf7a051afa832d      3313  run1/local/1-precheck.txt
30ae67d87be02eb64183bc0756a0004f6143589f20d6c998cbc10096c4fe3319       290  run1/local/1-prod-sha.txt
0fd36184068d3555b9c4319fa22430506f7a89f9427507e4241458d4135fe6d0      1082  run1/local/1-relay-local.txt
3e74d19b56933596a18cd3a58b39de593160cfbbc723fb3367c8f44b08cf70ba        44  run1/local/1-start.txt
9cd4a3a47d5cc5bd5aebfa3f5db9fbf6f5ca1d93df7fb5f50a3aa02f1f79b664       755  run1/local/2-hold.txt
0d3739fc8d132f0c4c15fb8aef8460a5ade5274ce7f10a32bc84b469ab5b9b4e       974  run1/local/2-stop.txt
c50f6b1761108f85b93888fcb0aa608cb65ffc1d5ecf1d4323b20b236395fc8f      2204  run1/local/3-relay.txt
1bc757492a381f4efc49981d479936191b1a79e254a9adc7518701b3dbee4a29       697  run1/local/4-1-prepare-gate.txt
e980930cbe6d0aced417a6891a01c4a16f59e65044798a6ea588433085ae2c6c        57  run1/local/4-1-prepare-wait.txt
a170cd8a0a27d4ed48d5b4f8937236905c3e7055d6a092702236a3fc58dd3af9        84  run1/local/4-1-prepare.txt
7189758381b9031a530e347ca00bbf8b2bb5ed6b1e3f4d3ebfcab77b6e8e7491       213  run1/local/4-2-image-gate.txt
1a771821bfea68ba648fa6716c71c395534fe6d9adcda038260d6fdefd1544f7        57  run1/local/4-2-image-wait.txt
5ce4cf04d53956beb67e8838804e408cd517da8b7a4588bf2f4e84390a0c55f5        30  run1/local/4-2-image.txt
93155a1dcd48f3870ad5842352bfb525bd4e40da31b7a20614ba823af815fef8       268  run1/local/4-3-distribute-gate.txt
c294c38910e68de57fd0c1db9bea428204a1b80e697b711a69674c24d05e67fd        57  run1/local/4-3-distribute-wait.txt
dd36eb0e9f7539424dffe3b2084c46e1b485d80c656cefee14a7e0d823f4e51a        30  run1/local/4-3-distribute.txt
b5ea18b781b484f9fb8b58c4656cfd2ae4e87de3421d22d3ff729410fef9e4ed       662  run1/local/4-4-image-labels.txt
5d168b71cdfee2a48b2f082b16bbfe5a1d9321a49a26395f71ab62d5c70fe8e6      6991  run1/local/5-1-control-b1-boot.txt
a628eebc6a127aa5d38a0b9e17bdefbb037dce7336c9dd50180a11374565b93b       690  run1/local/5-1-control-b1-burst.txt
65153fa57ecd6024de7ab2c36684b54b9fcd6bf62d534482c8d57d185e62a5f4        42  run1/local/5-1-control-b1-det.txt
b5a8ffab7909e89a820df4ac5f478f83bfee467be57c8288ff1ce54caec2da5d      6810  run1/local/5-2-control-b2-boot.txt
499f12958182ee01f5686796cda78d36f96b56d17f28697ae099118bfe0a489c       690  run1/local/5-2-control-b2-burst.txt
0edbd88a518c3c9a634d5f6a5be98740293587361cc1e04e11f683050e926609        42  run1/local/5-2-control-b2-det.txt
593defa6f297df03ca480df0e98fd3695cdab4832aab152b08e8a934175c1d13      1837  run1/local/5-3-control-det-gate.txt
80926f51403806c210bccd92b4a9c36da483dc7a5bb7a15ed7cf17fa06a10719      5076  run1/local/5-4-crash-facts.txt
26557e55ffccf61b3bee9f116d708afbbf679cf9795dc6fd6f053724e78ae4c8      6809  run1/local/5-4-s2deadline-b1-boot.txt
6e013fb59cf50537cf93ff643877042aec8eef350a9a300a3ef5ad63412f525e        42  run1/local/5-4-s2deadline-b1-det.txt
e94ffc732bc32ec8883bf6b2c779b67e44c5b29ed7dd069a92dee8fd41842b92      4377  run1/local/6-restore.txt
dda3f06b3a3179dcc8fa7e2ff978e210d80a8a4cf9efa6024de4fef4226efa37      1556  run1/local/7-wrap.txt
69a2abd5143a444fd9033d29be734cf099f9c21247270bbcdac50c3d6c2105ce     15867  run1/local/s2deadline-b1-engine-crash.log.gz
06227b8360fb17cb1741022ca08cfb629ec34ac9fffc45acc389abf7d2421b02       153  run1/local/vars.sh
f22089a85e0a2cde8533bc426e13788c04b5e95e6f134dff1a6d7d3d99892eaa        76  run2/head/active-arm.txt
363c15d3ff18b66fd27f5ec32e6bbbb9077c2d3017482148ea81fb632d21fc9c       192  run2/head/build/logs/distribute.log.txt
f1b83582558ea20f8849fe532631dbb71cd79db0ca60ce0a471c4c6c6921aa66     22523  run2/head/build/logs/image.log.gz
f05fe27d4ec9fa784f0773797e5a90510ced8d75cf64a5f6cc1d0ef2a826bd4e      2488  run2/head/build/logs/prepare.log.txt
dda31d6ba0ec75ccbe2350db488c6b38ec01b3159038a646909b5117d8b648ac        57  run2/head/build/rc/distribute.txt
0ebedf2163d530dea7ce8ae43f4dbc286e782728696e8587c9a3cc47ea52e99f        57  run2/head/build/rc/image.txt
b49204bb3ab2dc58acb435e2a3eb485ea4c6e4bdc3e6aa3d895c7bbe4139e58f        57  run2/head/build/rc/prepare.txt
4bca9f3cef237067994ba2f262001e4dd3419300135b30b425f9911441155ef8    187988  run2/head/burst/control-b1/engine.log.txt
9f550976ffda7657905dbc5543052fca15051c77517bd98533f60452e17a9063     42216  run2/head/burst/control-b1/prometheus-1s.jsonl
71a52061863f29e0365802657d384245be715d200f9daa51699e75283bac7785      1365  run2/head/burst/control-b1/requests.jsonl
ac370cc0ebf821317834931af81f5610f5545d444ed7b92b996927d17f1747d0       393  run2/head/burst/control-b1/summary.txt
70f0c5fb1519bd08076a6736809e18d1735443fd7ee94e3340cae0d67dd1026f    188065  run2/head/burst/control-b2/engine.log.txt
e00855a6b2a698d8687206210758e739f7ca6a1af93034087dab354114dda4f7     42413  run2/head/burst/control-b2/prometheus-1s.jsonl
de03cf970253f193129ecca26a7e05ad7ff04d5df2349c3ef69c49144d62f602      1366  run2/head/burst/control-b2/requests.jsonl
4ed6f4e671a370aa8fdc91e22e2e495ebf966f49205c273f6a53bfb7382e290c       393  run2/head/burst/control-b2/summary.txt
49e2b1323d32117803da47a17275da341cef51889a8a297564f3a96c1bb56e49    189531  run2/head/burst/s2deadline-b1/engine.log.txt
2d4b2e30f2c0e5f4825afe1ceb66a6928dcbeb016d9f4f48eb35d1c8a5d4a84d     43033  run2/head/burst/s2deadline-b1/prometheus-1s.jsonl
d029ab021c0eda4a32045350251b193d4a07fd41326773c3465846b5303ef323      1369  run2/head/burst/s2deadline-b1/requests.jsonl
e2afd775cce4accf6b6f37c61b024c7087cd5fbaeb2066f664e2fe53ae83d794       386  run2/head/burst/s2deadline-b1/summary.txt
17e713fcbd4b839112c828628ae1c7d09358aa6a6f4e4d6f87e94a14c52ea4c2    189441  run2/head/burst/s2deadline-b2/engine.log.txt
217cba5b932052f95631f787dfd8c60249262f52cc2b8ec57f38802856162cda     43035  run2/head/burst/s2deadline-b2/prometheus-1s.jsonl
312ea7a7bf90d97ef3d18b21b12807f2da4c736eec9e4c96f6fd35d90697f184      1368  run2/head/burst/s2deadline-b2/requests.jsonl
c9c1aaf526e18f7af50667260026ff22d608bc66dd5e6882fec410409d92a7ab       386  run2/head/burst/s2deadline-b2/summary.txt
8ddfa00008bf0282b33acd46bd5906015eef04b55681a0d4c1c714f7a6995d48      4897  run2/head/det/control/det-b1/lp1.txt
8ddfa00008bf0282b33acd46bd5906015eef04b55681a0d4c1c714f7a6995d48      4897  run2/head/det/control/det-b1/lp2.txt
f219f0cb3a9b806d6c95231cc476ea2e930ec1e0446858b9ccf8a60ced2fbefa      6522  run2/head/det/control/det-b1/r6g_lp.txt
8cd42b0c9c00dcf014deda30764a248179b163f8d6cd7ed1b9600081af705046      6352  run2/head/det/control/det-b1/r6g_txt.txt
9c3fc7a46dc6cf9a1ae5c8cc070e68f2ceac2504f340d4f25b2e861b6924380f      4775  run2/head/det/control/det-b1/txt1.txt
9c3fc7a46dc6cf9a1ae5c8cc070e68f2ceac2504f340d4f25b2e861b6924380f      4775  run2/head/det/control/det-b1/txt2.txt
8ddfa00008bf0282b33acd46bd5906015eef04b55681a0d4c1c714f7a6995d48      4897  run2/head/det/control/det-b2/lp1.txt
8ddfa00008bf0282b33acd46bd5906015eef04b55681a0d4c1c714f7a6995d48      4897  run2/head/det/control/det-b2/lp2.txt
f219f0cb3a9b806d6c95231cc476ea2e930ec1e0446858b9ccf8a60ced2fbefa      6522  run2/head/det/control/det-b2/r6g_lp.txt
8cd42b0c9c00dcf014deda30764a248179b163f8d6cd7ed1b9600081af705046      6352  run2/head/det/control/det-b2/r6g_txt.txt
9c3fc7a46dc6cf9a1ae5c8cc070e68f2ceac2504f340d4f25b2e861b6924380f      4775  run2/head/det/control/det-b2/txt1.txt
9c3fc7a46dc6cf9a1ae5c8cc070e68f2ceac2504f340d4f25b2e861b6924380f      4775  run2/head/det/control/det-b2/txt2.txt
8ddfa00008bf0282b33acd46bd5906015eef04b55681a0d4c1c714f7a6995d48      4897  run2/head/det/s2deadline/det-b1/lp1.txt
8ddfa00008bf0282b33acd46bd5906015eef04b55681a0d4c1c714f7a6995d48      4897  run2/head/det/s2deadline/det-b1/lp2.txt
f219f0cb3a9b806d6c95231cc476ea2e930ec1e0446858b9ccf8a60ced2fbefa      6522  run2/head/det/s2deadline/det-b1/r6g_lp.txt
8cd42b0c9c00dcf014deda30764a248179b163f8d6cd7ed1b9600081af705046      6352  run2/head/det/s2deadline/det-b1/r6g_txt.txt
9c3fc7a46dc6cf9a1ae5c8cc070e68f2ceac2504f340d4f25b2e861b6924380f      4775  run2/head/det/s2deadline/det-b1/txt1.txt
9c3fc7a46dc6cf9a1ae5c8cc070e68f2ceac2504f340d4f25b2e861b6924380f      4775  run2/head/det/s2deadline/det-b1/txt2.txt
8ddfa00008bf0282b33acd46bd5906015eef04b55681a0d4c1c714f7a6995d48      4897  run2/head/det/s2deadline/det-b2/lp1.txt
8ddfa00008bf0282b33acd46bd5906015eef04b55681a0d4c1c714f7a6995d48      4897  run2/head/det/s2deadline/det-b2/lp2.txt
f219f0cb3a9b806d6c95231cc476ea2e930ec1e0446858b9ccf8a60ced2fbefa      6522  run2/head/det/s2deadline/det-b2/r6g_lp.txt
8cd42b0c9c00dcf014deda30764a248179b163f8d6cd7ed1b9600081af705046      6352  run2/head/det/s2deadline/det-b2/r6g_txt.txt
9c3fc7a46dc6cf9a1ae5c8cc070e68f2ceac2504f340d4f25b2e861b6924380f      4775  run2/head/det/s2deadline/det-b2/txt1.txt
9c3fc7a46dc6cf9a1ae5c8cc070e68f2ceac2504f340d4f25b2e861b6924380f      4775  run2/head/det/s2deadline/det-b2/txt2.txt
79d94db1c239b4e2a7a794be8d6e3fd8da76b060c33e60d2468fd7220846d964       496  run2/head/image-labels.txt
0197002b9d567d61a3e4635e322d007e04bcec1358946df5264616d0dc738c99       240  run2/head/nodes-head.txt
b2b1dcf1c3366f3a5ddda2f96b83537b20ebb4bb55eb19bcd883af3f358e3e6d        41  run2/head/prod-sha.txt
27ea30110fff4942ea0fc35c947ff5a5b352d4e006d716f86f75409bb7c44569       580  run2/head/replay/manifest.json
79dcc2213e0a3e99fb0a560f2b6cb3349965e0990ed56316e616922005a91617    205060  run2/head/replay/p1.txt.gz
5e60c1549ee977dad2fe2b1e0d343d738c40976c0608394a7224d80dddf3884b    315277  run2/head/replay/p2.txt.gz
2b43b6062c6352b82cf94f7424f02b8c0934b4b8a0b339582702770334fda08a    387392  run2/head/replay/p3.txt.gz
2356fdaccd3edc9f6c4c8b98ade7a33a334b37e904b0a7ae9f2139dc688467d7    321297  run2/head/replay/p4.txt.gz
480da90427673a3cbf7834a5da9f399ef92bb27e342eae28d384208d13750336        48  run2/head/vllm-tree.txt
fe0ac44a99952109130b7c7aea767707bc760e7660194bd1272bee54d5d9541e        88  run2/local/0-dispatch.txt
6b548a9a06a5f28b52cd787a472dd20c76dede37fa3f4837355e7870890b3252       256  run2/local/1-aliases.txt
ba43ef47e5e1cf0b5ec3a07e958ff940d18ec45a843ac9f2ea026bbb1d8e455a      4121  run2/local/1-precheck.txt
30ae67d87be02eb64183bc0756a0004f6143589f20d6c998cbc10096c4fe3319       290  run2/local/1-prod-sha.txt
56c97538f995b9f96ef59de6ccee1a43d32dfdfc06dc4505b8f95429b21b1a30      1082  run2/local/1-relay-local.txt
d3952a4d027c83273384de8e3c94b59da5a90d1ee3a12c9dfa03187442b81137        41  run2/local/1-start.txt
02873b68867ce4e7f6cc1adf6031307c01c6c9f8a582d92a6f4461bf5f645aaf       754  run2/local/2-hold.txt
276fdb76bb347f7bc70e1d4d6bb543de54655ee6fe3fbf92e70b83e401c6dae8       590  run2/local/2-stop.txt
dc5a90fa6323287f5056de6860138deedb4752010521518b8f88cae28271cdf1        53  run2/local/2-watchdog.txt
c142255a5d6fc90fb5e17fe6bfe9e955f2c24af2eaef6fa9e85f0d5c3c5593ad      2204  run2/local/3-relay.txt
877ac5303c4fecc1f233ecede35bde5f014cfc3a6ca1fa75ee6fa7e961b0bb01       697  run2/local/4-1-prepare-gate.txt
b49204bb3ab2dc58acb435e2a3eb485ea4c6e4bdc3e6aa3d895c7bbe4139e58f        57  run2/local/4-1-prepare-wait.txt
2f034287e78b351e5115ae37981414062f402f6b603663daa5bab699f7ba2ee4        84  run2/local/4-1-prepare.txt
ce2fe2c0167bc01b9f4de360b7a715d1f6f45e4a4cd0b7e10d541c86b2d315cc       213  run2/local/4-2-image-gate.txt
0ebedf2163d530dea7ce8ae43f4dbc286e782728696e8587c9a3cc47ea52e99f        57  run2/local/4-2-image-wait.txt
4fc4c82117e5d4416db1d26e490da80e28cc7684173ab26467bf180bef6795bc        30  run2/local/4-2-image.txt
2ffa716351cde9e48a07d887602fb439e9027edc36650f4aa9c14b252a353f8b       268  run2/local/4-3-distribute-gate.txt
dda31d6ba0ec75ccbe2350db488c6b38ec01b3159038a646909b5117d8b648ac        57  run2/local/4-3-distribute-wait.txt
5b73bac903613b7e52c6328d7572dd8c98a6c0a8e3cbffc0562e4a616891cde4        30  run2/local/4-3-distribute.txt
883bc2da29abc6baea2f0580a7e458906a839c130db366f62d9e271dc415890b       662  run2/local/4-4-image-labels.txt
9a51bb40f0474b4d2af4782d16452b9ac815d7f62dcfa4ccc2e07907aa210024      6991  run2/local/5-1-control-b1-boot.txt
85578f277e39b481358d8a2bc86d31b66bbc306a7a7c13d841aa08b4eb4d3006       690  run2/local/5-1-control-b1-burst.txt
c4f067eeb26aeb961ace9aad9fde551b1a2e18e1e17211aaeaebe32e81b27458        42  run2/local/5-1-control-b1-det.txt
b9dee468f4f782eeefbcc9f383035ae0a884407af011f56c469e6dfc1cd49ce1      6809  run2/local/5-2-control-b2-boot.txt
6b6c61ec638ac414db770da7ca979aa3ce32ea6cb9b24e7b8e55ee4be4010765       690  run2/local/5-2-control-b2-burst.txt
b108b5c299299144e27dde989d4f14e1e8d71cb7e371decd25ed07194520479a        42  run2/local/5-2-control-b2-det.txt
593defa6f297df03ca480df0e98fd3695cdab4832aab152b08e8a934175c1d13      1837  run2/local/5-3-control-det-gate.txt
450d5efb8900641d41d42b5c7c6eb12e94142648028d5494e7ee720035059823      6807  run2/local/5-4-s2deadline-b1-boot.txt
0ca8463050ab525b8d65c425b52ee7c53cba81150b1dc376274550a92c6e9bb9       683  run2/local/5-4-s2deadline-b1-burst.txt
dfc5448b6cfc530d7776935abf10842c8e6dc7d4451470baff616da35d40e570        42  run2/local/5-4-s2deadline-b1-det.txt
c164869a1ee98b509c99e4f990feda47bf76e4ff879b4e0cd16bfcd6ae5d8fb1      6810  run2/local/5-5-s2deadline-b2-boot.txt
724e1129f570f7db108d86ed528069b2cba33d72b3e0bffec1833b7f83e31230       683  run2/local/5-5-s2deadline-b2-burst.txt
fd349138ecabca3f35fbb144845775928324c6a584e16d5691d86af712b44c62        42  run2/local/5-5-s2deadline-b2-det.txt
ccab1ad2bcc9bcd6f57b4a1ef204f37843a5833fb710db7bbc1bf162b135297a      5348  run2/local/5-6-gates.txt
ba441d60cf031388cd62b3b65dcf0e74fe436996c6f257dea2f8d84a77f38e4e      4377  run2/local/6-restore.txt
dfbffeceb6150845125838e241a1aa42b491911b0ff211e4a315dad104eebebc      1007  run2/local/7-closeout.txt
aa3f623cdadc5fd4d61b050ae8639f4d0d4b3afc81e265001e47ede4830a4ec6        11  run2/local/t0.epoch
e0e13aa57935302bd637af59121098447592a85a64108263a1c410609f69e027       117  run2/local/vars.sh
```
