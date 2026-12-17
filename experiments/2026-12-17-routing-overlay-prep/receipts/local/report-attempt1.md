# item 112 routing overlay window report (worker ctx_b79feabe4003)

WINDOW_SHA=b9b7f1adb0d36d9db68287551210e2ae63407e21; PROD_SHA=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a; WINDOW_HARD_MIN=150; HOLD_END=remove
T0=2026-12-17T22:07:19Z (1797545239). Stopped at §4 gate rc=3 → §6 → §7 → §8. §5 (sampling) and §8.1/§8.4 (parse) not run.

## 1 precheck
- 1.2 aliases: sparkeb1a->spark-eb1a OK; spark141e->spark-141e OK; sparka89f->spark-a89f OK; spark2fe7->spark-2fe7 OK.
- 1.3: NO HOLD, NO REQUEST; four nodes HEAD=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a dirty=0; ps spark-ds41f spark-ds41f:copy31-image-1 Up 3 minutes; image spark-ds41f:copy31-image-1 sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1 running true; profile config/cluster.json; binds /home/colin/nvmodels:/hub:ro and /home/colin/nvmodels/spark-ds41f/cache:/cache:rw; route_env_lines=0; /hub/DeepSeek-V4.1-Flash-1214 only; 1214 weights present on all 4; engram-264-v1 has exactly two .packed per node (layer1+layer14, rank0 head/rank1 a89f/rank2 2fe7/rank3 141e, ~26GB each; the brief's maxdepth-1 find didn't reach cache/, verified via ls); health 200, models 200, root 1214; num_requests_running 0.0 waiting 0.0; dsv41-watchdog inactive; no probe processes; head / 3.7T 44% used.
- 1.3b: all four nodes agree 5fce41e4bf66caf445c7f8df6b9cca1741c7f53a dirty=0; brief's merge-base --is-ancestor 79bcacbfc exited 5 per dispatch pre-ruling (5fce is ancestor of 79bcacbfc); prod-sha.txt written to head ~/rt1217rs/prod-sha.txt.
- 1.4: git fetch fork failed twice (DNS 'Could not resolve host: github.com'). Coordinator ruling: build from local HEAD (=WINDOW_SHA, clean, descends from 79bcacbfc). Created temp ref refs/routing-overlay/head at local HEAD so the bundle advertises it, bundled 79bcacbfc..refs/routing-overlay/head (2 commits, 119K), removed temp ref; bundle_head=b9b7f1adb0d36d9db68287551210e2ae63407e21; 7 sha256 match brief (arm dc5ade1f…, overlay 087bc178…, boot de66d9fa…, gate c37b5010…, restore 974a0ad0…, sample 042d02a7…, summary 9a252315…).
- 1.5: first 60s baseline 22:08:12–22:09:12Z read steps_delta=0 gen_delta=0 (production idle since 22:03:59). Coordinator ruling: wait up to 15 min for traffic. Traffic appeared 22:16:55Z (steps=19 gen=46 after 395s); reran 1.5 at 22:16:57–22:17:57Z: steps 99→1505 delta=1406, gen 236→4274 delta=4038, running 1→0, waiting 0→0.

## 2 hold + stop
- 2.1 skipped: watchdog inactive.
- 2.2 hold written 22:18:01Z on head, production_config config/cluster.json, holder via worker ctx_b79feabe4003; hold.py heartbeat started.
- 2.3 poll 1: in_flight=0; stop rc=0 (22:18:05–22:18:12Z); four nodes containers=0 apps=0.

## 3 relay
- 3.1 scp rc=0.
- 3.2 all four nodes: b9b7f1adb0d36d9db68287551210e2ae63407e21 dirty=0 with all 7 hashes matching; scripts copied to ~/rt1217rs/scripts.

## 4 boot (FAILED GATE due to script bug)
- start rc=0, API ready at +102.0s; head health=200 models_code=200 models_root="root":"/hub/DeepSeek-V4.1-Flash-1214"; rank 0 log has exactly one `RouteStatsSampler enabled: layers=40/40 every=25 max_rows=96 top_k=6 experts=384 full=False rank=0`; route_stats lines 0 at 22:20:34Z (only ~1.5 min up).
- boot gate rc=3: ~/rt1217rs/boot-route-b1.txt contains ONLY `head health=200...`; the per-node collection loop in boot-arm.sh line 22 is `ssh -n "$n" "NODE=$n bash -s" <<'NODE'` — `-n` redirects stdin to /dev/null so the heredoc never arrives (skill §2 trap), producing no node= lines. Gate counts: reused_true=0 written_zero=0 written_positive=0 reused_false=0 running=0 image_ids=0 ... health=1; ABORT: Engram not reused on every rank; boot rc=3. Per §4 no retry.

## 5 sampling
- Not run: boot rc non-zero is §0 immediate-stop condition 1.

## 6 receipts (before restore)
- route_lines=0; sha256 route-window.txt e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 (empty), container.log 47a7a4db1d42581a54db70bebfab2321c142a5253fa6551d872efbf626ce3de1.
- scp to ~/rt1217rs/head/: route-window.txt, container.log, baseline.tsv, boot-route-b1.txt copied; sample-metrics.tsv and route-progress.txt missing (never created because §5 skipped).
- parse_route_stats.py rc=1: `no [route_stats] lines found`; no route-summary.json. 未采够 / 0 样本.

## 7 restore
- restore rc=0, problems=0, restore verify ok. Four nodes: HEAD=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a dirty=0 running=true image spark-ds41f:copy31-image-1 id sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1 profile config/cluster.json paths=1 is1214=1 dev=0 route=0 overlay=0 (44 PASS).
- Engram reused=True 8, written_bytes=0 8, reused=False 0. health 200, models 200, models root 1214. doctor --live rc=0 (configuration OK; live cluster matches with 6 warnings).

## 8 closeout
- 8.1 skipped: watchdog never stopped (still inactive).
- 8.2 HOLD_END=remove: hold.py processes after pkill: 0; hold removed after heartbeat stopped; NO REQUEST.
- 8.3 evidence fetched into ~/rt1217rs/head/ (restore-stopped/checkouts/engram, verify-nodes, nodes-head, prod-sha, active-arm).
- 8.4 parse rc=1, no JSON: 未采够 / 0 样本.
- Final production: health 200, root 1214, hold absent, watchdog inactive. No repo changes, no commit, no push, no cluster sync.

## deviations / skips
- 1.3 find maxdepth-1 missed cache/spark-ds41f/engram-264-v1/*.packed; verified by ls.
- 1.4 fetch fork DNS failed 2x; built bundle from local HEAD by coordinator ruling, temp ref to advertise refs/routing-overlay/head.
- 1.5 initial 60s baseline 0/0; waited 395s; second 60s baseline positive (1406 steps / 4038 gen).
- §4 gate failed because boot-arm.sh uses ssh -n with a heredoc; arm itself started and sampler enabled.
- §5, §5.2/5.3, §8.4 skipped due to immediate-stop+restore; no drift/adequacy computed.

## receipts
- local ~/rt1217rs/ (0-dispatch, 1-start, 1-aliases, 1-precheck, 1-prod-sha, 1-relay-local, 1-baseline, 1-wait-traffic, 2-hold, 2-stop, 3-relay, 4-boot, 6-receipt, 7-restore, 8-hold, head/, report.md)
- head ~/rt1217rs/ (scripts/, baseline.tsv, route_total.txt? (not created), route-window.txt, container.log, boot-route-b1.txt, nodes-head.txt, prod-sha.txt, active-arm.txt, restore-stopped.txt, restore-checkouts.txt, restore-engram.txt, verify-nodes.txt, hb.log, hold.py)
