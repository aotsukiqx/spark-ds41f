# 06-restore

恢复 1017：`6-restore.txt`（restore.sh 的全部输出：每节点的状态行、drop 的输出、cluster start 的输出、8 行 Engram packed rows、每项 PASS/FAIL、restore rc）、`6-hold.txt`、`6-tables.txt`，以及头节点的 `failed-starts/`（若有）。

窗口 worker 把这一步的文件原样拷到这里（本机 `~/rt1215/` 或头节点 `~/rt1215/` 里对应的文件）；文件名保持任务书里的名字，不改内容，不补跑。

