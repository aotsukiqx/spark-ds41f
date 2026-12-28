ssh sparkeb1a 'bash -s' <<'EOF' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1229b-600kc19-rel/5-4-det.txt
R="$HOME/nvmodels/spark-ds41f/experiments/2026-12-30-600k-c19-release/receipts/head"; export RH="$R"
cd ~/nvmodels/spark-ds41f
URL=http://127.0.0.1:8000
mkdir -p "$RH/det"
date -u +%FT%TZ
python3 scripts/sonar_determinism.py $URL > "$RH/det/lp1.txt" </dev/null
python3 scripts/sonar_determinism.py $URL > "$RH/det/lp2.txt" </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > "$RH/det/txt1.txt" </dev/null
python3 scripts/sonar_determinism.py --no-logprobs $URL > "$RH/det/txt2.txt" </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL > "$RH/det/r6g_lp.txt" </dev/null
python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL > "$RH/det/r6g_txt.txt" </dev/null
date -u +%FT%TZ
python3 - <<'PY'
import json, os, pathlib
base = pathlib.Path(os.environ["RH"]) / "det"
rec = {"lp1": ("2567aa0de3e2a3c380c2bcd67c6f7828e3497ef91af02ed213d1a1280750f4af", "c79510cd817685b83ff5009f84e5b5cad11dca0f04df54eabc240d0e099ce043"),
       "lp2": ("2567aa0de3e2a3c380c2bcd67c6f7828e3497ef91af02ed213d1a1280750f4af", "c79510cd817685b83ff5009f84e5b5cad11dca0f04df54eabc240d0e099ce043"),
       "txt1": ("a36a043998d3172a2f1549db9dd765be12c16c78ccd5ae896a0e8f3dfb5c85a0", "12c78acb18586dabae05dac4f680bfd22b042bd034c490aa66c1d7563a532f15"),
       "txt2": ("a36a043998d3172a2f1549db9dd765be12c16c78ccd5ae896a0e8f3dfb5c85a0", "12c78acb18586dabae05dac4f680bfd22b042bd034c490aa66c1d7563a532f15"),
       "r6g_lp": ("2567aa0de3e2a3c380c2bcd67c6f7828e3497ef91af02ed213d1a1280750f4af", "cbd044b27e931c0e13cf91faba1a2b45e049d7fd6d09ea01d74ca95375313356"),
       "r6g_txt": ("a36a043998d3172a2f1549db9dd765be12c16c78ccd5ae896a0e8f3dfb5c85a0", "0f1b2a04fb7bb458fc366b2e7f897bc616eb9012ed1f7223f80f77e09d294b8c")}
bad = 0
for name, (ref, long) in rec.items():
    p = base / f"{name}.txt"
    if not p.exists():
        print(f"{name}: MISSING"); bad += 1; continue
    d = json.loads(p.read_text().strip().split("\n")[-1])
    ok = d.get("identical") is True and d.get("tokens") == 192
    h_ok = d.get("reference_sha256") == ref and d.get("long_sha256") == long
    print(f"{name}: identical={d.get('identical')} tokens={d.get('tokens')} hash_match={h_ok}")
    if not (ok and h_ok):
        bad += 1
print(f"det gate: {'PASS' if bad == 0 else f'{bad} of 6 lines differ from the 12-15 record'}")
PY
EOF
