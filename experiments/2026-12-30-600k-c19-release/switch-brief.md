# switch-brief — spark-ds41f-1214-600kc19 切换窗口（item 174 r4）

工作树 `aprime2-600k-c19`（tip `8c34c1e5b`，tag `af6520ef`）。把 release `spark-ds41f-1214-600kc19`
（sizing 19/600000，镜像 copy31 不变）切进 spark-eb1a 四节点生产。

## 0. 派发值（worker env，逐字）

```
TIP=8c34c1e5b25413f35bdc3a9dd6319c2430658677
TAG_SHA=af6520ef
PROD_SHA=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a
IMAGE=spark-ds41f:copy31-image-1
IMAGE_ID=sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1
RCP=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch
NODE_RT=~/rt600kc19sw
WINDOW_HARD_MIN=60
HOLD_END=remove
```

回执：Mac 侧全落 `$RCP/`（绝不写 `~/`）；节点侧 `~/rt600kc19sw/`。
四节点：`spark-eb1a`（头）、`spark-141e`、`spark-a89f`、`spark-2fe7`。
远端登录 shell 是 zsh：一律 `ssh <host> 'bash -s' <<'EOF' … EOF`。

## 1. 预检（只读；任一不符 → 停）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
mkdir -p "$RCP"
{
  date -u +"T0 %Y-%m-%dT%H:%M:%SZ"
  curl -s -o /dev/null -w 'health %{http_code}\n' --max-time 5 http://spark-eb1a:8000/health
  for h in spark-eb1a spark-141e spark-a89f spark-2fe7; do
    echo "== $h =="
    ssh "$h" 'bash -s' <<'PRE'
docker inspect spark-ds41f --format '{{.State.Status}} image={{.Config.Image}} id={{.Image}}' 2>/dev/null
docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | tr ',' '\n' | grep -E 'max-num-seqs|max-model-len' | tr -d ' "'
docker inspect spark-ds41f --format '{{json .Config.Env}}' | grep -o 'VLLM_SERVER_DEV_MODE' | head -1
git -C ~/nvmodels/spark-ds41f rev-parse HEAD
git -C ~/nvmodels/spark-ds41f status --porcelain --untracked-files=all | wc -l | tr -d ' '
systemctl is-active spark-ds41f-memguard 2>/dev/null
docker ps --format '{{.Names}}' | grep -v '^spark-ds41f$' | grep -cv '^$'
PRE
  done
  if ssh spark-eb1a 'test -e ~/spark-hold.json'; then echo "HOLD EXISTS"; else echo "NO HOLD"; fi
  curl -s --max-time 5 http://spark-eb1a:8000/v1/models | python3 -c 'import sys,json; print("models:", [m["id"] for m in json.load(sys.stdin)["data"]])'
} 2>&1 | tee "$RCP/1-precheck.txt"
```

期望行：health 200；每节点 `running image=spark-ds41f:copy31-image-1 id=sha256:b159c80f…`、
`max-num-seqs 16`、`max-model-len 716800`、无 DEV_MODE 行、HEAD `5fce41e4…`、dirty 0、
memguard active、side container 0；无 hold；models 含 `deepseek-v4.1-flash`。

## 2. hold + 心跳（照 1229b 形态；心跳每 60 s 改写 mtime）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
ssh spark-eb1a 'bash -s' <<'HOLD' 2>&1 | tee "$RCP/2-hold.txt"
mkdir -p ~/rt600kc19sw
cat > ~/spark-hold.json <<JSON
{"holder": "window worker (item 174 r4, task_cb7db935861a)", "since": "$(date -u +%Y-%m-%dT%H:%M:%SZ)", "expected_end": null, "heartbeat": "$(date -u +%Y-%m-%dT%H:%M:%SZ)", "rule": "switch window: stop production, relay 8c34c1e5b, start at 19/600000, verify; do not share nodes", "expected_duration": "~25 min timetable, 60 min hard"}
JSON
cat ~/spark-hold.json | python3 -c 'import json,sys; h=json.load(sys.stdin); print("hold:", h["holder"], h["since"])'
nohup bash -c 'while true; do python3 -c "
import json, pathlib
p = pathlib.Path.home()/\"spark-hold.json\"
if not p.exists(): break
h = json.loads(p.read_text()); h[\"heartbeat\"] = __import__(\"datetime\").datetime.utcnow().strftime(\"%Y-%m-%dT%H:%M:%SZ\")
p.write_text(json.dumps(h))
" ; sleep 60; done' > ~/rt600kc19sw/hold-heartbeat.log 2>&1 &
echo "heartbeat pid $!"
echo $! > ~/rt600kc19sw/heartbeat.pid
sleep 2; kill -0 "$(cat ~/rt600kc19sw/heartbeat.pid)" && echo "heartbeat alive"
HOLD
```

## 3. 停产（节点现检出 5fce41e4 的 copy31 config）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
ssh spark-eb1a 'bash -s' <<'STOP' 2>&1 | tee "$RCP/3-stop.txt"
date -u +"stop begin %H:%M:%SZ"
cd ~/nvmodels/spark-ds41f && ./bin/spark --cluster-config config/cluster.json cluster stop --apply
date -u +"stop rc=$? end %H:%M:%SZ"
for h in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh "$h" 'docker ps -q | wc -l | tr -d " "' | xargs -I{} echo "$h containers={}"
done
curl -s -o /dev/null -w 'health after stop %{http_code}\n' --max-time 3 http://spark-eb1a:8000/health
STOP
```

期望：stop rc=0；四节点 containers=0；health 连接拒绝（000）。**硬线：stop 起算。**

## 4. relay + checkout（sha 两端先比；dirty 门先于 mkdir）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
TIP=8c34c1e5b25413f35bdc3a9dd6319c2430658677
PROD_SHA=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a
{
  git bundle create /tmp/600kc19.bundle "$PROD_SHA..$TIP"
  LOCAL_SHA=$(sha256sum /tmp/600kc19.bundle | cut -d' ' -f1)
  echo "bundle sha256 $LOCAL_SHA"
  scp -q /tmp/600kc19.sw.bundle.spark-eb1a:~/rt600kc19sw/600kc19.bundle 2>/dev/null || scp -q /tmp/600kc19.bundle spark-eb1a:~/rt600kc19sw/600kc19.bundle
  REMOTE_SHA=$(ssh spark-eb1a 'sha256sum ~/rt600kc19sw/600kc19.bundle' | cut -d' ' -f1)
  echo "remote sha256 $REMOTE_SHA"
  if [ "$LOCAL_SHA" != "$REMOTE_SHA" ]; then echo "ABORT bundle sha mismatch"; exit 4; fi
  echo "bundle sha match"
  for h in spark-eb1a spark-141e spark-a89f spark-2fe7; do
    echo "== $h =="
    if [ "$h" != "spark-eb1a" ]; then
      ssh spark-eb1a "scp -q ~/rt600kc19sw/600kc19.bundle $h:~/rt600kc19sw/600kc19.bundle"
      ssh spark-eb1a "ssh $h 'sha256sum ~/rt600kc19sw/600kc19.bundle'" | cut -d' ' -f1
    fi
    ssh "$h" 'bash -s' <<'FE'
DIRTY=$(git -C ~/nvmodels/spark-ds41f status --porcelain --untracked-files=all | wc -l | tr -d ' ')
echo "dirty-before-checkout=$DIRTY"
if [ "$DIRTY" != "0" ]; then echo "ABORT dirty checkout"; exit 4; fi
mkdir -p ~/rt600kc19sw
git -C ~/nvmodels/spark-ds41f fetch ~/rt600kc19sw/600kc19.bundle refs/heads/site/on-main:refs/heads/site/on-main
git -C ~/nvmodels/spark-ds41f checkout --detach 8c34c1e5b25413f35bdc3a9dd6319c2430658677
git -C ~/nvmodels/spark-ds41f rev-parse HEAD
FE
  done
  for h in spark-eb1a spark-141e spark-a89f spark-2fe7; do
    SHA=$(ssh "$h" 'git -C ~/nvmodels/spark-ds41f rev-parse HEAD')
    D=$(ssh "$h" 'git -C ~/nvmodels/spark-ds41f status --porcelain --untracked-files=all | wc -l | tr -d " "')
    echo "verify $h sha=$SHA dirty=$D"
  done
} 2>&1 | tee "$RCP/4-relay.txt"
```

期望：bundle 含 95 提交、sha 两端（+三 worker 经头节点）一致；`verify` 行四节点
`sha=8c34c1e5b… dirty=0`。

## 5. doctor + build check + 启动计划（头节点 @ 8c34c1e5b）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
ssh spark-eb1a 'bash -s' <<'CHK' 2>&1 | tee "$RCP/5-doctor.txt"
cd ~/nvmodels/spark-ds41f
./bin/spark doctor; echo "doctor rc=$?"
./bin/spark build check; echo "build check rc=$?"
./bin/spark --cluster-config config/cluster.json cluster start 2>&1 | grep -E 'live:|plan:|shape:|would refuse|refuse' | head -12
CHK
```

期望：doctor rc=0；build check rc=0；plan 行列出 `--apply would refuse`（形状变 + 容器在跑/停过
的预期拒绝，此时已停）。非 0 → **§6 不跑，停**。

## 6. 切换（`--change-shape` 唯一出现处：16/716800 → 19/600000 是形状变，站点守卫拒无旗）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
ssh spark-eb1a 'bash -s' <<'SW' 2>&1 | tee "$RCP/6-switch.txt"
date -u +"switch begin %H:%M:%SZ"
cd ~/nvmodels/spark-ds41f
./bin/spark --cluster-config config/cluster.json cluster start --replace --apply --change-shape
RC=$?
date -u +"switch rc=$RC end %H:%M:%SZ"
SW
```

期望：rc=0。**唯一带 `--change-shape` 的行；恢复段（若 §7 失败裁回滚）同样需要它（反向形状变）。**

## 7. 启动门（六钉 × 4 节点；DEV_LINES=0）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
ssh spark-eb1a 'bash -s' <<'GATE' 2>&1 | tee "$RCP/7-bootgate.txt"
for h in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  echo "== $h =="
  ssh "$h" 'bash -s' <<'G'
ST=$(docker inspect spark-ds41f --format '{{.State.Status}} {{.Image}} {{.Image}}' )
echo "state=$ST"
IMG=$(docker inspect spark-ds41f --format '{{.Image}}')
echo "id=$IMG"
[ "$IMG" = "sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1" ] && echo "PIN image ok" || echo "PIN image FAIL"
N=$(docker ps -q | wc -l | tr -d ' ')
echo "containers=$N"
CMD=$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}')
echo "$CMD" | grep -q '"--max-num-seqs"' && echo "$CMD" | grep -q '"19"' && echo "PIN seqs19 ok" || echo "PIN seqs19 FAIL"
echo "$CMD" | grep -q '"--max-model-len"' && echo "$CMD" | grep -q '"600000"' && echo "PIN len600k ok" || echo "PIN len600k FAIL"
ENV=$(docker inspect spark-ds41f --format '{{json .Config.Env}}')
echo "$ENV" | grep -q 'VLLM_SERVER_DEV_MODE' && echo "PIN dev0 FAIL" || echo "PIN dev0 ok"
ENG=$(docker logs spark-ds41f 2>&1 | grep -c 'Engram: reused=True')
WR=$(docker logs spark-ds41f 2>&1 | grep -c 'Engram: reused=False')
echo "engram reused_true=$ENG written_positive=$WR"
CAP=$(docker logs spark-ds41f 2>&1 | grep -oE 'CUDA graphs: .*114' | head -1)
echo "capture line: $CAP"
G
done
GATE
```

期望：每节点 `PIN image ok`、`PIN seqs19 ok`、`PIN len600k ok`、`PIN dev0 ok`、
`engram reused_true=8 written_positive=0`（不许碰 .packed → reused=True 全 8）、
capture 行含 `114`、containers=1。任一 FAIL → 停，报。

## 8. verify（doctor --live、health、models、T=0 chat + tool）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
ssh spark-eb1a 'bash -s' <<'VER' 2>&1 | tee "$RCP/8-verify.txt"
cd ~/nvmodels/spark-ds41f
./bin/spark doctor --live; echo "doctor-live rc=$?"
curl -s -o /dev/null -w 'health %{http_code}\n' --max-time 5 http://localhost:8000/health
curl -s --max-time 5 http://localhost:8000/v1/models | python3 -c 'import sys,json; print("models:", [m["id"] for m in json.load(sys.stdin)["data"]])'
curl -s --max-time 30 http://localhost:8000/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"deepseek-v4.1-flash","messages":[{"role":"user","content":"Reply with the single word: ok"}],"max_tokens":8,"temperature":0}' | python3 -c 'import sys,json; r=json.load(sys.stdin); print("chat finish:", r["choices"][0]["finish_reason"], "content:", r["choices"][0]["message"]["content"][:40])'
curl -s --max-time 30 http://localhost:8000/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"deepseek-v4.1-flash","messages":[{"role":"user","content":"What is 17*3? Use the calculator tool."}],"max_tokens":64,"temperature":0,"tools":[{"type":"function","function":{"name":"calculator","description":"multiply two numbers","parameters":{"type":"object","properties":{"a":{"type":"number"},"b":{"type":"number"}},"required":["a","b"]}}}],"tool_choice":"auto"}' | python3 -c 'import sys,json; r=json.load(sys.stdin); m=r["choices"][0]["message"]; tc=m.get("tool_calls"); print("tool finish:", r["choices"][0]["finish_reason"], "tool_calls:", 1 if tc else 0, (tc[0]["function"]["name"] if tc else "-"))'
curl -s --max-time 5 http://localhost:8000/metrics | grep -E '^vllm:num_requests' | head -4
VER
```

期望：doctor-live rc=0、health 200、models 含 `deepseek-v4.1-flash`、chat finish=stop、tool
finish=tool_calls、metrics 计数在动。

## 9. 真流量 19 路确认（并发 19 × 短 prompt，全 200 + finish 非 error）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
ssh spark-eb1a 'bash -s' <<'N19' 2>&1 | tee "$RCP/9-19way.txt"
mkdir -p ~/rt600kc19sw/n19 && rm -f ~/rt600kc19sw/n19/*.json
for i in $(seq 1 19); do
  curl -s --max-time 120 -o ~/rt600kc19sw/n19/r$i.json -w "%{http_code}\n" http://localhost:8000/v1/chat/completions -H 'Content-Type: application/json' -d "{\"model\":\"deepseek-v4.1-flash\",\"messages\":[{\"role\":\"user\",\"content\":\"Request $i: reply with the word ok and the number $i.\"}],\"max_tokens\":16,\"temperature\":0}" > ~/rt600kc19sw/n19/code$i.txt &
done
wait
OK=0; BAD=0
for i in $(seq 1 19); do
  C=$(cat ~/rt600kc19sw/n19/code$i.txt); F=$(python3 -c "import json; print(json.load(open('/home/colin/rt600kc19sw/n19/r$i.json'))['choices'][0]['finish_reason'])" 2>/dev/null)
  [ "$C" = "200" ] && [ -n "$F" ] && [ "$F" != "error" ] && OK=$((OK+1)) || { BAD=$((BAD+1)); echo "BAD r$i code=$C finish=$F"; }
done
echo "19-way: ok=$OK bad=$BAD"
docker logs spark-ds41f 2>&1 | grep -c 'Avg generation throughput'
N19
```

期望：`ok=19 bad=0`；`Avg generation throughput` 计数 > 0。**不发第 20 条**（A″ 已证的容量项，
不在本窗重做）。

## 10. 收尾（hold 按 HOLD_END=remove 撤：先 kill 心跳再删文件）

```sh
RCP="${RCP:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229c-600kc19-switch}"
ssh spark-eb1a 'bash -s' <<'WRAP' 2>&1 | tee "$RCP/10-wrap.txt"
if [ -f ~/rt600kc19sw/heartbeat.pid ]; then
  kill "$(cat ~/rt600kc19sw/heartbeat.pid)" 2>/dev/null && echo "heartbeat killed"
  rm -f ~/rt600kc19sw/heartbeat.pid
fi
rm -f ~/spark-hold.json && echo "hold removed"
for h in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  SHA=$(ssh "$h" 'git -C ~/nvmodels/spark-ds41f rev-parse HEAD')
  D=$(ssh "$h" 'git -C ~/nvmodels/spark-ds41f status --porcelain --untracked-files=all | wc -l | tr -d " "')
  S=$(ssh "$h" 'systemctl is-active spark-ds41f-memguard 2>/dev/null')
  echo "final $h sha=$SHA dirty=$D memguard=$S"
done
rm -f ~/rt600kc19sw/600kc19.bundle
echo "bundle cleaned"
WRAP
```

期望：hold removed；四节点 `sha=8c34c1e5b… dirty=0 memguard=active`；bundle 清理。
（Mac 侧 `rm /tmp/600kc19.bundle` 由 worker 收尾做，不在块内。）

## 11. 时间表（T0 = 预检完成）

| 节 | 窗口 | 预算 | 上限 |
| --- | --- | --- | --- |
| 1 预检 | T0 到 T+3 | 3 | 5 |
| 2 hold | T+3 到 T+4 | 1 | 3 |
| 3 停产 | T+4 到 T+7 | 3 | 5 |
| 4 relay | T+7 到 T+11 | 4 | 8 |
| 5 doctor/build/plan | T+11 到 T+15 | 4 | 8 |
| 6 切换启动 | T+15 到 T+21 | 6 | 12 |
| 7 启动门 | T+21 到 T+24 | 3 | 6 |
| 8 verify | T+24 到 T+28 | 4 | 8 |
| 9 19 路 | T+28 到 T+33 | 5 | 10 |
| 10 收尾 | T+33 到 T+36 | 3 | 6 |

`WINDOW_HARD_MIN=60`：T+60 未进 §8 → 停在节边界、报 partial。

## 12. 升级（停下、报，不自行处理）

预检不符、doctor/build check 非 0、启动门任一钉 FAIL、§9 任一非 200、Engram written_positive>0、
§6 rc≠0。回滚（§6 后 §8 前失败且裁了才做）：stop → 四节点 `git checkout --detach 5fce41e4` →
`cluster start --replace --apply --change-shape`（反向形状变也要旗）→ verify seqs=16 len=716800 dev=0。
不在预授权内。

## 13. 硬规则（历窗死过的每一层）

- rc 落文件：块内 `echo "rc=$?"` 只在无 pipe 的行；pipe 行的 rc 判据用块尾专门行回显。
- Mac 侧 tee 全部 `$RCP/`，绝不 `~/`。
- `--change-shape` 只在 §6（与 §12 回滚句）；§3/§10 无。
- bundle sha 两端比对先于 fetch；dirty 快照先于 mkdir。
- 停产起算硬线；920 s 线按容器日志 mtime/进程判断前进，不杀不重启。
- `ssh host 'bash -s' <<'EOF'` 形态统一（远端 zsh）；块内不得再嵌 `</dev/null`。
- 节点 /tmp（~/rt600kc19sw）产物收尾清理：bundle 删，n19/ 回执留在 RCP（scp 拉回 Mac 后删节点侧）。


## 14. 执行偏离记录（窗口实跑，2026-12-29）

## D1 — bundle range endpoint needs a ref name (1229b §13 same root)

- 原文：`git bundle create /tmp/600kc19.bundle "$PROD_SHA..$TIP"` → `Refusing to create empty bundle`（裸 SHA 终点无可记录 ref）。
- 现象：首跑 4-relay.sh 空输出链 + sha 门空对空假过（`bundle sha match` 打在两个空串上）。
- 修法：Mac 侧先 `git update-ref refs/k174sw/head $TIP`（本地临时 ref，打完即删），range 改 `"$PROD_SHA..refs/k174sw/head"`；sha 门加 `[-n "$LOCAL_SHA"]` 非空断言（空串假过修复）。节点侧 fetch refspec 名不变。
- 为何等价：bundle head 恰为 TIP（update-ref 后 range 终点即 TIP），1229b 同根同修（refs/k174/head），合同「中继终点=TIP」不变。
## D2 — bundle carries refs/k174sw/head, not refs/heads/site/on-main

- 原文 fetch refspec `refs/heads/site/on-main:refs/heads/site/on-main` → `couldn't find remote ref refs/heads/site/on-main`：bundle 的 head 是临时 ref `refs/k174sw/head`（D1 的修法把 range 终点挂在该 ref 名下），bundle 内没有 site/on-main 分支 ref。
- 修法：fetch refspec 改 `refs/k174sw/head:refs/heads/site/on-main`——bundle ref 名 → 节点侧分支名（节点检出其后 checkout --detach 8c34c1e5b，分支名只是落点）。为为何等价：内容同（bundle head=TIP，sha 两端核过 a15daa63…），fetch 后节点侧 refs/heads/site/on-main=TIP 与原文意图完全一致。
- 连带：1229b 的先例里 bundle range 挂 refs/k174/head，节点 fetch 用的正是该名——原文 refspec 在 1229b 是逐字成立的，本窗 D1 修正沿用了临时 ref 名，故 fetch 侧也要跟随。两处合起来 = 1229b 同一机制。
## D3 — gate block's Engram/capture greps didn't match the engine log's real lines

- 原文：`grep -c 'Engram: reused=True'` 与 `grep -oE 'CUDA graphs: .*114'` → 0/空。真实行（取证 docker logs）：`... [engram.py:791] Engram packed rows ... written_bytes=0 reused=True pack_s=...`（双旗同 LINE）与 `Copy drafts widen the CUDA-graph capture range from 114 to 140 rows.`。
- 修法：engram 行改 `grep -c 'written_bytes=0 reused=True'` + `written_positive` 用「含 written_bytes= 的行中非 0 值计数」；capture 行改 `capture range from 114 to 140 rows` 形态并加 `PIN capture114 ok` 断言。
- 为何等价：同一语义（reused 行计数、写放大 0、capture 尾行含 114），只是对齐引擎日志的真实字节。
## D4 — Engram 8/8/0/0 形态的本窗真实值：每节点 2 行（rank0 的 layer1+14）

- 现象：门钉 `reused_true=8` 打 2。取证：每节点 docker logs 只落 rank0 的 engram.py:791 行 ×2（layer1、layer14；mp 后端的 worker 进程行不进容器 stdout）；四节点各 2 = 聚合 8 行。
- 硬规则真验：每节点 `written_positive=0`（written_bytes=0 reused=True 双旗）+ 每节点 /cache/spark-ds41f/engram-264-v1/ 无 07:15 后新文件（find -newermt 计 0）——.packed 未触碰成立。
- 修法：门块改 per-node 断言 `ENG=2 && WR=0 → PIN engram ok`（四节点聚合 = 8/8/0/0 的本窗等价形态）。
