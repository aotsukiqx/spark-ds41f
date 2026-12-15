# 03-relay

中继：`3-relay.txt`（3.2 节：四节点同一完整 SHA、dirty=0、两个脚本的哈希）。本机那半的回执 `1-relay-local.txt` 由 1.4 节写，收在 `01-precheck`，只有一行：`bundle_head=<WINDOW_SHA>`、`commits_over_3b6d47277`、`H_DROP`、`H_RESTORE`（后两个是两个脚本的 sha256）。

窗口 worker 把这一步的文件原样拷到这里（本机 `~/rt1215/` 或头节点 `~/rt1215/` 里对应的文件）；文件名保持任务书里的名字，不改内容，不补跑。

