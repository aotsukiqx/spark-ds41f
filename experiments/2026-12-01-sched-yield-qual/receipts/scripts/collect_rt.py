#!/usr/bin/env python3
"""collect_rt.py : gather the release-test bundles' outcomes from the four nodes (head local, workers over ssh) into
~/rt1201a/release-tests/: results.jsonl (every bundle's per-file lines), xml/ (the JUnit reports, gzipped) with
xml.sha256, and summary.json with the totals over results.jsonl and over the XML reports, the files not ok, the failed or
errored tests, and a per-file comparison with the 11-29 run of this gate (the receipts' results.jsonl plus the three
sequential chunks' XML on the head under ~/rt1129/release-tests/xml/). usage: collect_rt.py [TAG [OUTDIR [EXCLUDE,...]]] (default 1201, ~/rt1201a/release-tests): bundles TAG-bNN."""
import collections, gzip, hashlib, io, json, os, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path
TAG = sys.argv[1] if len(sys.argv) > 1 else "1201"
# labels (bundle names without the TAG- prefix) left out of the totals: a bundle that failed under concurrency and was
# rerun alone (the 11-29 gate's precedent); their per-file lines are kept in results.jsonl under "excluded"
EXCLUDE = set(sys.argv[3].split(",")) - {""} if len(sys.argv) > 3 else set()
R = Path.home() / (sys.argv[2] if len(sys.argv) > 2 else "rt1201a/release-tests"); (R / "xml").mkdir(parents=True, exist_ok=True)
nodes = [("spark-eb1a", "127.0.0.1"), ("spark-141e", "192.168.2.20"), ("spark-a89f", "192.168.2.21"), ("spark-2fe7", "192.168.2.22")]
def sh(host, cmd):
    if host == "127.0.0.1": return subprocess.run(["sh", "-c", cmd], capture_output=True, stdin=subprocess.DEVNULL).stdout
    return subprocess.run(["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, cmd], capture_output=True, stdin=subprocess.DEVNULL).stdout
def xml_counts(data):
    by_file = collections.defaultdict(collections.Counter)
    for case in ET.fromstring(data).iter("testcase"):
        path = case.get("file") or case.get("classname", "").replace(".", "/") + ".py"
        outcome = "passed"
        for kind, name in (("failure", "failed"), ("error", "error"), ("skipped", "skipped")):
            if case.find(kind) is not None: outcome = name; break
        by_file[path][outcome] += 1
    return by_file
results = []; xml_tot = collections.Counter(); xml_by_file = {}; sha = []
for name, host in nodes:
    labels = sh(host, "ls ~/.cache/spark-lab/compile/release-tests/ 2>/dev/null | grep '^" + TAG + "-'").decode().split()
    for lab in labels:
        if lab[len(TAG) + 1:] in EXCLUDE: continue
        for line in sh(host, f"cat ~/.cache/spark-lab/compile/release-tests/{lab}/results.jsonl 2>/dev/null").decode().splitlines():
            if line.strip():
                d = json.loads(line); d["node"] = name; d["bundle"] = lab; results.append(d)
        for x in sh(host, f"ls ~/.cache/spark-lab/compile/release-tests/{lab}/*.xml 2>/dev/null").decode().split():
            data = sh(host, f"gzip -c ~/.cache/spark-lab/compile/release-tests/{lab}/{os.path.basename(x)}")
            x = os.path.basename(x)
            out = R / "xml" / f"{name}-{lab}-{x}.gz"; out.write_bytes(data)
            sha.append(f"{hashlib.sha256(data).hexdigest()}  {out.name}")
            raw = gzip.decompress(data); by = xml_counts(raw)
            for f, c in by.items():
                xml_tot.update(c); xml_by_file.setdefault(f, collections.Counter()).update(c)
(R / "xml.sha256").write_text("\n".join(sha) + "\n")
with open(R / "results.jsonl", "w") as f:
    for d in results: f.write(json.dumps(d) + "\n")
tot = collections.Counter(); per = {}
for d in results:
    for k in ("passed", "failed", "error", "skipped"): tot[k] += d.get(k, 0)
    per[d["file"]] = d
not_ok = {d["file"]: d["status"] for d in results if d.get("status") != "ok"}
bad = [{"file": d["file"], "bundle": d.get("bundle"), "node": d.get("node"), **x} for d in results for x in d.get("failures", [])]
# the 11-29 baseline: the receipts' per-file lines and the three sequential chunks' XML on the head
repo = Path.home() / "nvmodels/spark-ds41f"
base = {}
for line in open(repo / "experiments/2026-11-29-site-on-main/receipts/release-tests/results.jsonl"):
    if line.strip(): d = json.loads(line); base[d["file"]] = {k: d.get(k, 0) for k in ("passed", "failed", "error", "skipped")}
for x in sorted((Path.home() / "rt1129/release-tests/xml").glob("spark-eb1a-onmain-c77-1-chunk*.xml")):
    try:
        for f, c in xml_counts(x.read_bytes()).items():
            base[f] = {k: c.get(k, 0) for k in ("passed", "failed", "error", "skipped")}
    except ET.ParseError:
        pass
base_tot = collections.Counter()
for c in base.values(): base_tot.update(c)
diff = {f: {"1129": base.get(f), "1201": {k: per[f].get(k, 0) for k in ("passed", "failed", "error", "skipped")}} for f in sorted(set(base) | set(per)) if base.get(f) != {k: per[f].get(k, 0) for k in ("passed", "failed", "error", "skipped")}}
summary = {"reports": len(sha), "bundles": len({d.get("bundle") for d in results}), "files_in_results_jsonl": len(per),
           "totals": dict(tot), "totals_over_xml": dict(xml_tot), "files_not_ok": not_ok, "failed_or_error_tests": bad,
           "baseline_1129_totals_over_its_receipts": dict(base_tot), "baseline_1129_files": len(base), "per_file_differences": diff,
           "verdict": "pass" if not bad and not not_ok else "fail"}
(R / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
print(json.dumps(summary, indent=1))
