#!/usr/bin/env python3
"""Judge an item-173 release-suite table (text in, verdict out), with the model-behaviour
hard gate carried by the window's determinism receipt.

usage: judge.py TABLE_TXT DET_GATES_TXT [--same-day]

argv[1] is the table scripts/sonar_table.py printed for the release-eb1a suite
(``cand manifests/suites/... cand-again --no-reference-repeat``); argv[2] is the
determinism gate receipt of the window that qualified this exact image
(``_receipts/1228d-tilelang-pfp4/6-4-det-gates.txt``: the A-1 image's two boots'
six determinism runs each, boot-to-boot det-compare and the det-record against
the 12-15 production record). Both are required.

Why a det file and not a 'greedy responses identical' line: scripts/sonar_table.py
never prints that line — it came from the removed servebench_suite_table.py (b7a003934,
2026-11-11) and the recorded 12-16 runs keep no model.json.gz, so a table of this
window's shape can never carry it. The 1228d det gate is the same evidence, stronger:
twelve determinism runs on the same image id, boot-to-boot identical, and
byte-identical to the production record — ruling 2's 'identical token streams' in substance.

Applies the owner's two rulings for item 173 verbatim, prints result lines, exits
0 GO / 0 CONTROL-NEEDED, 1 NO-GO, 2 usage, 3 hard-gate failure.

  HARDGATE FAILED <why>   -- the det receipt lacks 'every run equals its counterpart', an rc=0
                             for det-compare or det-record, the 'record: 12 of 12 lines equal'
                             line, or any of its 24 determinism lines is not identical=True;
                             or the table has a FAIL: line, a skipped-for-exit step, or an
                             embedded failed count (exit 3; the window stops, restores, reports)
  HARDGATE ok (det 24/24 identical, boot-to-boot + record rc=0; every step failed=0)
  c16 change=+x.xx% ci=±x.xx% verdict=better
  c8  change=+x.xx% ci=±x.xx% verdict=better
  ABOVE3 c16=+x.xx c8=+x.xx THRESH=3.0 [--same-day is informative only]
      without --same-day and |change| > 3.0 -> ACTION: RUN SECTION 7-PROD (ruling 1's branch)
  WORSEN-STEP <step>/<metric> <change>% (CI excludes zero)   -- any row: verdict worse, |change| > 2.0,
      interval excluding zero (ruling 2's single-item veto; any row => NO-GO)
  VERDICT: GO | NO-GO | CONTROL-NEEDED  -- ruling 2: GO only when c8 OR c16 'decode tok/s, paired' is
      better with change - ci > 0; same or worse => NO-GO. A WORSEN-STEP forces NO-GO; ABOVE3 without
      --same-day forces CONTROL-NEEDED (unless a WORSEN-STEP already forced NO-GO).

Parsing accepts both shapes sonar_table.py prints: the five-column pair sections
('== c16' heading supplies the step id; our --no-reference-repeat form) and the eight-column
verdict block (repeat/floor/margin present only with a reference repeat).
"""
import re
import sys

THRESH_PCT = 3.0
WORSEN_PCT = 2.0
HEAD_STEPS = ("c16", "c8")
HEAD_METRIC = "decode tok/s, paired"
WORSEN_STEPS = ("prefill", "poisson", "stall-3", "stall-11", "stall-15")

# eight-column verdict-block row: "c16: decode tok/s, paired  +1.23% 0.45% -0.02% 0.37% 1.07%  better ..."
# re.M: finditer runs over the whole table text, so the ^ anchor must mean line-start
ROW8 = re.compile(
    r"^\s*(?P<step>c16|c8|grid|poisson|prefill|stall-\d+): (?P<metric>.+?)\s{2,}"
    r"(?P<change>[+-]\d+\.\d+)%\s+(?P<ci>\d+\.\d+)%\s+(?P<repeat>[+-]?\d+\.\d+)%\s+"
    r"(?P<floor>[\d.]+%|-)\s+(?P<margin>\d+\.\d+)%\s+(?P<verdict>better|same|worse)", re.M)

# five-column pair-section row: "decode tok/s, paired  17.135  17.239  +0.96%  0.31%  better"
# (ref, cand, change, ±95%, verdict; the section's "== step" heading supplies the step id)
ROW5 = re.compile(
    r"^(?P<metric>[^|#\s].*?)\s{2,}(?P<ref>\d[\d.]*|-)\s+(?P<cand>\d[\d.]*|-)\s+"
    r"(?P<change>[+-]\d+\.\d+)%\s+(?:(?P<ci>\d+\.\d+)%\s+)?(?P<verdict>better|same|worse)"
    r"(?:\s+\((?P<note>[^)]*)\))?\s*$")

SECTION = re.compile(r"^== (\S+)\s*$")

# the 1228d det-gates receipt's facts (verbatim forms). The file carries both the det-compare
# block and the det-record block, each with the same 12 lines (24 in total).
DET_COUNTERPART = "every run equals its counterpart"
DET_RC = re.compile(r"^det-(?:compare|record) rc=(\d+)$", re.M)
DET_LINE = re.compile(r"^det-b[12] \S+\s+identical=(\w+) tokens=(\d+)", re.M)
DET_RECORD_OK = re.compile(r"^record: 12 of 12 lines equal", re.M)


def fail(msg: str) -> int:
    print(f"HARDGATE FAILED {msg}")
    return 3


def det_gate(text: str) -> str | None:
    """None when the receipt holds the gate; the reason it fails otherwise."""
    lines = DET_LINE.findall(text)
    if len(lines) != 24:
        return (f"the det receipt holds {len(lines)} determinism lines, want 24 (1228d "
                "6-4-det-gates.txt: 12 det-compare + the same 12 echoed in the det-record block)")
    bad = [ident for ident, _tok in lines if ident != "True"]
    if bad:
        return f"{len(bad)} of the 24 determinism lines are not identical=True"
    if text.count(DET_COUNTERPART) != 2:
        return f"the det receipt carries '{DET_COUNTERPART}' {text.count(DET_COUNTERPART)} times, want 2 " \
               "(one per block: det-compare and det-record)"
    rcs = dict((m.group(0).split()[0], m.group(1)) for m in DET_RC.finditer(text))
    if rcs.get("det-compare") != "0":
        return f"det-compare rc={rcs.get('det-compare', 'missing')}, want 0"
    if rcs.get("det-record") != "0":
        return f"det-record rc={rcs.get('det-record', 'missing')}, want 0"
    if not DET_RECORD_OK.search(text):
        return "the det receipt lacks 'record: 12 of 12 lines equal' (the det-record pass line)"
    return None


def parse(text: str) -> dict:
    """(step, metric) -> (change, ci-or-None, verdict). Both table shapes.

    The eight-column verdict block wins where both forms carry a metric (its rows are the
    judged headline); a metric only in a compare section still registers."""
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


def judge(table: str, det: str, same_day: bool) -> int:
    # --- hard gates ---------------------------------------------------------
    why = det_gate(det)
    if why:
        return fail(why)
    failed = re.findall(r'"failed": (\d+)', table) + re.findall(r"\bfailed[=:]\s*(\d+)", table)
    badf = [f for f in failed if f != "0"]
    if badf:
        return fail(f"a step reports failed={badf[0]} (want 0 on every step)")
    if re.search(r"\bFAIL:", table):
        return fail("the table carries a FAIL: line")
    skipped_exit = re.findall(r"skipped: exit \d+", table)
    if skipped_exit:
        return fail(f"a step was skipped for a non-zero exit ({skipped_exit[0]})")
    print("HARDGATE ok (det 24/24 identical, det-compare rc=0, det-record rc=0; every step failed=0)")

    rows = parse(table)

    def head(step: str):
        for (s, met), val in rows.items():
            if s == step and met == HEAD_METRIC:
                return val
        return None

    c16, c8 = head("c16"), head("c8")
    if c16 is None or c8 is None:
        return fail(f"missing the c16/c8 '{HEAD_METRIC}' rows in both the five-column pair sections "
                    f"and the eight-column verdict block")

    def show(v):
        ci = f"ci=±{v[1]:.2f}%" if v[1] is not None else "ci=-(no interval)"
        return f"change={v[0]:+.2f}% {ci} verdict={v[2]}"
    print(f"c16 {show(c16)}")
    print(f"c8  {show(c8)}")

    above3 = any(abs(v[0]) > THRESH_PCT for v in (c16, c8))
    print(f"ABOVE3 c16={c16[0]:+.2f} c8={c8[0]:+.2f} THRESH={THRESH_PCT:.1f}"
          + (" SAME-DAY(informative)" if same_day else ""))

    # --- worsening steps (ruling 2's single-item veto) ----------------------
    # verdict 'worse' is Sonar's own direction-aware call; ours adds magnitude and separation:
    # |change| > 2.0 AND the interval not covering zero. A 'worse' row whose interval covers 0
    # cannot separate; ci None cannot either.
    worsens = []
    for (step, met), (change, ci, verdict) in sorted(rows.items()):
        if step not in WORSEN_STEPS or verdict.split(" ")[0] != "worse" or abs(change) <= WORSEN_PCT:
            continue
        covers_zero = ci is None or (change - ci <= 0.0 <= change + ci)
        if not covers_zero:
            worsens.append((step, met, change, ci))
            print(f"WORSEN-STEP {step}/{met} {change:+.2f}% (CI ±{ci:.2f}% excludes zero)")
    if worsens:
        print("VERDICT: NO-GO (worsening step)")
        return 1

    if above3 and not same_day:
        print("ACTION: RUN SECTION 7-PROD")
        print("VERDICT: CONTROL-NEEDED")
        return 0

    # ruling 2: GO needs better AND a CI excluding zero in the improving direction.
    if any(v[2] == "better" and v[1] is not None and v[0] - v[1] > 0.0 for v in (c16, c8)):
        print("VERDICT: GO")
        return 0
    print("VERDICT: NO-GO")
    return 1


def main() -> int:
    argv = sys.argv[1:]
    same_day = "--same-day" in argv
    args = [a for a in argv if a != "--same-day"]
    if len(args) != 2:
        print(__doc__)
        return 2
    table = open(args[0], encoding="utf-8").read()
    det = open(args[1], encoding="utf-8").read()
    return judge(table, det, same_day)


if __name__ == "__main__":
    sys.exit(main())
