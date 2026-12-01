#!/usr/bin/env python3
"""prepare_bundles.py MANIFEST IMAGE LABEL CHUNK : split the gate manifest's files (sorted) into CHUNK-file manifests
under ~/rt1201a/release-tests/manifests/<LABEL>-bNN.json and, through scripts/release_tests.py bundle, kernel-lab
bundles under ~/spark-lab/bundles/<LABEL>/bNN (the docker command mounts them there), each with the label <LABEL>-bNN;
each bundle's docker command (scripts/lab.py kernel-local --dry-run) goes to ~/rt1201a/release-tests/cmds/bNN.cmd.
Run from the head's checkout. Prints the bundles: their files and the docker command's tail."""
import json, subprocess, sys
from pathlib import Path
manifest, image, label, chunk = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
m = json.loads(Path(manifest).read_text())
files = sorted(m["files"])
home = Path.home(); r = home / "rt1201a/release-tests"; (r / "manifests").mkdir(parents=True, exist_ok=True)
(r / "cmds").mkdir(exist_ok=True); (home / "spark-lab/bundles" / label).mkdir(parents=True, exist_ok=True)
for i in range(0, len(files), chunk):
    n = i // chunk; name = f"b{n:02d}"
    part = dict(m, files={f: m["files"][f] for f in files[i:i + chunk]})
    mp = r / "manifests" / f"{label}-{name}.json"; mp.write_text(json.dumps(part, indent=1, sort_keys=True) + "\n")
    bd = home / "spark-lab/bundles" / label / name
    out = subprocess.run([sys.executable, "scripts/release_tests.py", "bundle", str(mp), image, str(bd), f"{label}-{name}"],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if out.returncode: sys.exit(f"bundle {name}: {out.stderr}")
    # The site's model, as the 11-29 gate's bundle hand-edited it (experiments/2026-11-29-site-on-main/bundles/release-tests/
    # candidate.json): release_tests.py bundle mounts the recipe's default model (the upstream hub cache); this site serves the
    # node-local 1017 checkpoint from ~/nvmodels, so the stand-in hub models of deepseek_models.py resolve to it.
    cand = bd / "candidate.json"; c = json.loads(cand.read_text())
    c["env"]["DS41F_SNAPSHOT"] = "/hub/DeepSeek-V4.1-Flash-1017"
    c["mounts"] = [["~/nvmodels", "/hub"] if m[1] == "/hub" else m for m in c["mounts"]]
    c["description"] += (" Model mounts and DS41F_SNAPSHOT point at the site's node-local 1017 checkpoint, as serving mounts it "
                         "(the 11-29 gate bundle's edit).")
    cand.write_text(json.dumps(c, indent=2) + "\n")
    cmd = subprocess.run([sys.executable, "scripts/lab.py", "kernel-local", str(bd), "--dry-run"],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if cmd.returncode: sys.exit(f"dry-run {name}: {cmd.stderr}")
    (r / "cmds" / f"{name}.cmd").write_text(cmd.stdout.strip() + "\n")
    print(f"{name}: {len(part['files'])} files {files[i]} .. {files[min(i + chunk, len(files)) - 1]} | {out.stdout.strip()} | cmd ends: {' '.join(cmd.stdout.split()[-5:])}")
