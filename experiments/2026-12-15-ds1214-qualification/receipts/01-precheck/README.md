# 01-precheck

开工前的只读预检：`1-start.txt`、`1-harness.txt`、`1-aliases.txt`、`1-precheck.txt`、`1-precheck-engram.txt`、`1-relay-local.txt`（1.4 节，只有一行：`bundle_head=<WINDOW_SHA>`、`commits_over_3b6d47277`、`H_DROP`、`H_RESTORE`，后两个是两个脚本的 sha256），以及头节点的 `engram-before.<node>.txt`（1017 的 .packed 的大小和 sha256）。

窗口 worker 把这一步的文件原样拷到这里（本机 `~/rt1215/` 或头节点 `~/rt1215/` 里对应的文件）；文件名保持任务书里的名字，不改内容，不补跑。

