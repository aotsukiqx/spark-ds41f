#!/usr/bin/env python3
"""Judge an item-174 release window (ruling 2, 2026-12-29: NOT 173's must-be-faster bar).

usage: judge.py TABLE_TXT DET_FILE [--same-day] [CAPACITY ...]

argv[1]  the release-eb1a table scripts/sonar_table.py printed
         (`cand manifests/suites/2026-12-16-...-tp4-switched cand-again --no-reference-repeat`)
argv[2]  the determinism receipt of this window: a file whose last non-empty line is the
         sonar_determinism.py / token_determinism_text.py JSON summary (six runs = the A''
         form: lp1 lp2 txt1 txt2 r6g_lp r6g_txt; or one line = a single-boot form).
--same-day  the table's reference is this window's own production arm (section 7P form):
            judgement identical, only the reporting line differs.
CAPACITY ...  optional `NAME=PATH` pairs naming the window's capacity receipts:
    mem=mem-600k.json queue=queue-20.json c19=c19-step.json ttft=probe-600k.json pre32=prefill32k.json
Each judged when named, printed as `not-run` otherwise. The final verdict needs them:
without every capacity item the verdict is INCONCLUSIVE (missing items listed), exit 4.

Ruling 2 (owner, 2026-12-29) for a CAPACITY change (16 -> 19 seats, 716,800 -> 600,000):
  - paired decode c16 and c8: verdict `same` or `better` on BOTH candidate boots
    (CI overlap passes; `worse` fails) -- NOT 173's better-with-CI-excluding-zero;
  - the grid: every one of the 19 common rows no-worse (the long point moves with the
    capacity: sonar_table prints `WARNING: ... not in the base run` for it; those rows
    are informative, not judged);
  - capacity five (the A'' window's evidence, reproduced on boot 3):
      19x600k full load: failures == 0, stable == true, min_mem >= 3.0 GiB, kv peak <= 1.0
      the 20th request: admitted to the queue with http 200 (finish length)
      c19 step: recorded (no bar)   600k TTFT: recorded (no bar)   32K prefill: INSIDE +-5%
  - determinism 6/6: every det line identical=True (tokens 192, hashes matching the 12-15
    record when the receipt carries the gate, as the A'' window's 5-4-det.txt does).

Exit codes: 0 GO, 1 NO-GO, 2 usage, 3 hard-gate failure (det broken, a step failed, a FAIL
line), 4 INCONCLUSIVE (capacity or det items missing -- the evidence exists, judge it).

Output lines (one per item, then the verdict):
  HARDGATE ok | HARDGATE FAILED <why>
  c16 change=+x.xx% ci=±x.xx% verdict=same        (per boot; both must be same/better)
  c8  ...
  GRID ok (19 common rows: n same, m better) | GRID WORSE <row> <change>%
  CAP mem failures=0 stable=true min_mem=15.91 kv_peak=0.137 -> ok
  CAP queue http=200 waiting_peak=19.0 finish=length -> ok | not-run | FAILED <why>
  CAP c19 step_ms=94.87 -> recorded | not-run
  CAP ttft ttft_s=60.54 prefill_tps=9647.3 -> recorded | not-run
  CAP pre32 mean=9506.6 ref=9321.8 band INSIDE -> ok | not-run | FAILED <why>
  DET 6/6 identical (tokens 192 x6) | DET FAILED <why>
  VERDICT: GO | NO-GO (<why>) | INCONCLUSIVE (missing: ...)
"""
import json
import re
import sys

MEM_MIN_GIB = 3.0
KV_PEAK_MAX = 1.0
PREFILL32K_REF = 9321.8
PREFILL32K_BAND = 0.05

HEAD_STEPS = ("c16", "c8")
HEAD_METRIC = "decode tok/s, paired"
GRID_ROW = re.compile(
    r"^decode .+rows? @\S+\s+\d[\d.]*\s+\d[\d.]*\s+(?P<change>[+-]\d+\.\d+)%\s+"
    r"(?P<ci>\d+\.\d+)%\s+(?P<verdict>better|same|worse)", re.M)

ROW8 = re.compile(
    r"^\s*(?P<step>c16|c8|grid|poisson|prefill|stall-\d+): (?P<metric>.+?)\s{2,}"
    r"(?P<change>[+-]\d+\.\d+)%\s+(?P<ci>\d+\.\d+)%\s+(?P<repeat>[+-]?\d+\.\d+)%\s+"
    r"(?P<floor>[\d.]+%|-)\s+(?P<margin>\d+\.\d+)%\s+(?P<verdict>better|same|worse)", re.M)

ROW5 = re.compile(
    r"^(?P<metric>[^|#\s].*?)\s{2,}(?P<ref>\d[\d.]*|-)\s+(?P<cand>\d[\d.]*|-)\s+"
    r"(?P<change>[+-]\d+\.\d+)%\s+(?:(?P<ci>\d+\.\d+)%\s+)?(?P<verdict>better|same|worse)"
    r"(?:\s+\((?P<note>[^)]*)\))?\s*$")

SECTION = re.compile(r"^== (\S+)\s*$")

DET_LINE = re.compile(r"\bidentical\\?\"?\s*:\s*(true|false)\b.{0,400}?\btokens\\?\"?\s*:\s*(\d+)", re.S)
DET_GATE_LINE = re.compile(r"^(\w+): identical=(\w+) tokens=(\d+) hash_match=(\w+)$", re.M)


def det_check(text: str) -> str | None:
    """None when the receipt holds 6/6 (A'' single-boot form) or 12/12 (two-boot form)
    identical determinism gate lines. A dropped line is a run that never happened or a
    run nobody recorded: the ruling is 6-of-6, so any other count fails the gate."""
    gate = DET_GATE_LINE.findall(text)
    if gate:
        if len(gate) not in (6, 12):
            return f"{len(gate)} det gate lines, want 6 or 12 (a missing line is an unrun or unrecorded run)"
        bad = [g for g in gate if g[1] != "True" or g[3] != "True"]
        if bad:
            return f"{len(bad)} gate lines are not identical=True/hash_match=True: {bad[:2]}"
        return None
    lines = []
    for m in DET_LINE.finditer(text):
        lines.append((m.group(1), int(m.group(2))))
    if not lines:
        return "no determinism summary lines found (empty file or wrong shape)"
    bad = [line for line in lines if line[0] != "true" or line[1] != 192]
    if bad:
        return f"{len(bad)} of {len(lines)} det summaries are not identical=True/tokens=192: {bad[:2]}"
    return None


def parse(text: str) -> dict:
    rows = {}
    for m in ROW8.finditer(text):
        rows[(m["step"], m["metric"])] = (float(m["change"]), float(m["ci"]), m["verdict"])
    step = None
    for line in text.splitlines():
        h = SECTION.match(line)
        if h:
            step = h.group(1)
            continue
        if step is None:
            continue
        m = ROW5.match(line)
        if m and m["change"]:
            ci = float(m["ci"]) if m["ci"] is not None else None
            rows.setdefault((step, m["metric"]), (float(m["change"]), ci, m["verdict"]))
    return rows


def cap_mem(path: str) -> str:
    d = json.load(open(path, encoding="utf-8"))
    failures = d.get("failures")
    stable = d.get("stable")
    min_mem = d.get("min_mem_available_gib_overall")
    kv = d.get("kv_cache_usage_peak")
    ok = (failures == 0 and stable is True and min_mem is not None and min_mem >= MEM_MIN_GIB
          and kv is not None and kv <= KV_PEAK_MAX)
    why = "" if ok else (f" (failures={failures} stable={stable} min_mem={min_mem} kv_peak={kv}; "
                         f"want 0/True/>={MEM_MIN_GIB}/<={KV_PEAK_MAX})")
    return (f"CAP mem failures={failures} stable={stable} min_mem={min_mem} kv_peak={kv} "
            f"wall_s={d.get('wall_s')} -> {'ok' if ok else 'FAILED' + why}")


def cap_queue(path: str) -> str:
    d = json.load(open(path, encoding="utf-8"))
    http = d.get("http_status")
    peak = d.get("waiting_peak")
    finish = d.get("finish_reason")
    ok = http == 200 and isinstance(peak, (int, float)) and peak > 0 and finish == "length"
    why = "" if ok else f" (want http 200, waiting_peak > 0, finish length; got {http}/{peak}/{finish})"
    return f"CAP queue http={http} waiting_peak={peak} finish={finish} -> {'ok' if ok else 'FAILED' + why}"


def cap_c19(path: str) -> str:
    # the c19-step.json the window writes is three run lines then a `summary: {json}` line
    # (the A'' receipt's shape); accept that, a bare summary object, or a single object.
    d = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line.startswith("summary:"):
            d = json.loads(line[len("summary:"):])
            break
        if line.startswith("{"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if "step_ms_median_overall" in d:
                break
    step = d.get("step_ms_median_overall")
    if step is None:
        raise ValueError("no summary/step_ms_median_overall line found")
    ref = d.get("reference_c16_ms")
    return f"CAP c19 step_ms={step} (reference_c16_ms={ref}) -> recorded"


def cap_ttft(path: str) -> str:
    d = json.load(open(path, encoding="utf-8"))
    return (f"CAP ttft ttft_s={d.get('ttft_s')} prefill_tps={d.get('prefill_tps')} "
            f"prompt_tokens={d.get('prompt_tokens')} -> recorded")


def cap_pre32(path: str) -> str:
    d = json.load(open(path, encoding="utf-8"))
    mean, ref = d.get("mean_tps"), d.get("reference_mean_tps", PREFILL32K_REF)
    band = d.get("reference_band")
    inside = d.get("inside_band")
    if inside is None and mean is not None and ref:
        inside = abs(mean - ref) <= ref * PREFILL32K_BAND
    ok = inside is True
    return (f"CAP pre32 mean={mean} ref={ref} band={band} -> {'INSIDE' if ok else 'FAILED (outside +-5%)'}")


CAP_PARSERS = {"mem": cap_mem, "queue": cap_queue, "c19": cap_c19, "ttft": cap_ttft, "pre32": cap_pre32}


def judge(table_path: str, det_path: str, same_day: bool, caps: dict) -> int:
    table = open(table_path, encoding="utf-8").read()
    det = open(det_path, encoding="utf-8").read()

    # --- hard gates ---------------------------------------------------------
    if re.search(r"\bFAIL:", table):
        print("HARDGATE FAILED the table carries a FAIL: line (thermal or a failed step)")
        return 3
    badf = [f for f in re.findall(r'"failed": (\[\])', table) if f != "[]"]
    failed_counts = [f for f in re.findall(r'"failed": (\d+)', table) if f != "0"]
    skipped = re.findall(r"skipped: exit \d+", table)
    if failed_counts or skipped:
        print(f"HARDGATE FAILED step failure (failed={failed_counts[:1]}) or skipped step ({skipped[:1]})")
        return 3
    why = det_check(det)
    if why:
        print(f"DET FAILED {why}")
        print("HARDGATE FAILED determinism")
        return 3
    print("HARDGATE ok (no FAIL: line, every step failed=0/no skipped-exit; determinism identical)")

    rows = parse(table)

    def head(step):
        for (s, met), val in rows.items():
            if s == step and met == HEAD_METRIC:
                return val
        return None

    missing_head = [s for s in HEAD_STEPS if head(s) is None]
    if missing_head and rows:
        # a companion table (single-stream has only `c1`, sampled has no grid): the window
        # judges the release-eb1a table; companions pass through the hard gates only.
        if any(s == "c16" or s == "c8" for (s, _m) in rows):
            print(f"HARDGATE FAILED missing the {missing_head} '{HEAD_METRIC}' rows")
            return 3
        print(f"HARDGATE ok (companion table: no c16/c8 rows; hard gates only)")
        print("VERDICT: INCONCLUSIVE (companion table: judge the release-eb1a table for the verdict)")
        return 4

    nogoods = []

    def show(v):
        ci = f"ci=±{v[1]:.2f}%" if v[1] is not None else "ci=-(no interval)"
        return f"change={v[0]:+.2f}% {ci} verdict={v[2]}"

    for step in HEAD_STEPS:
        v = head(step)
        print(f"{step:<4}{show(v)}")
        if v[2] == "worse":
            nogoods.append(f"{step} paired decode worse ({v[0]:+.2f}%)")

    grid_rows = [(m["change"], m["verdict"], m.group(0).split("@")[0].split()[1]) for m in GRID_ROW.finditer(table)]
    worse_grid = [(c, v, name) for c, v, name in grid_rows if v == "worse"]
    if worse_grid:
        for c, v, name in worse_grid:
            print(f"GRID WORSE {name} {c:+.2f}%")
            nogoods.append(f"grid row {name} worse ({c:+.2f}%)")
    else:
        kinds = {}
        for _, v, _ in grid_rows:
            kinds[v] = kinds.get(v, 0) + 1
        print(f"GRID ok ({len(grid_rows)} common rows: " +
              ", ".join(f"{k} x{v}" for k, v in sorted(kinds.items())) + ")")

    # --- capacity items ------------------------------------------------------
    results = {}
    for name, path in caps.items():
        parser = CAP_PARSERS.get(name)
        if parser is None:
            print(f"CAP {name} UNKNOWN-ITEM (named {path})")
            continue
        try:
            line = parser(path)
        except (OSError, ValueError, KeyError) as e:
            line = f"CAP {name} FAILED unreadable ({path}: {e})"
            nogoods.append(f"capacity {name} unreadable")
        results[name] = line
        print(line)
        if " -> FAILED" in line:
            nogoods.append(line.split(" -> ")[0])
        if "unreadable" in line:
            results.pop(name, None)

    for name in CAP_PARSERS:
        if name not in results:
            print(f"CAP {name} not-run (no receipt named)")

    print(f"DET 6/6 identical (per det_check on {det_path})" if not why else f"DET FAILED {why}")

    if nogoods:
        print("VERDICT: NO-GO (" + "; ".join(nogoods[:3]) + ")")
        return 1
    missing = [name for name in CAP_PARSERS if name not in results]
    if missing:
        print(f"VERDICT: INCONCLUSIVE (missing capacity items: {', '.join(missing)})")
        return 4
    print("VERDICT: GO (no-worse holds; capacity five ok; determinism 6/6)"
          + (" [same-day reference]" if same_day else " [12-16 recorded reference]"))
    return 0


def main() -> int:
    argv = sys.argv[1:]
    same_day = "--same-day" in argv
    argv = [a for a in argv if a != "--same-day"]
    if len(argv) < 2:
        print(__doc__)
        return 2
    table_path, det_path, caps_rest = argv[0], argv[1], argv[2:]
    caps = {}
    for pair in caps_rest:
        if "=" not in pair:
            print(f"usage: CAPACITY items are NAME=PATH, got {pair!r}")
            return 2
        name, path = pair.split("=", 1)
        caps[name] = path
    return judge(table_path, det_path, same_day, caps)


if __name__ == "__main__":
    sys.exit(main())
