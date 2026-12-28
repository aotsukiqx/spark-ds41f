#!/usr/bin/env python3
"""Judge an item-173 release-suite table from scripts/sonar_table.py output (text in, verdict out).

usage: judge.py TABLE_TXT [--same-day]

Reads the table sonar_table.py printed for the release-eb1a suite
(``cand manifests/suites/... cand-again --no-reference-repeat``), applies the owner's
two rulings for item 173 verbatim, prints its result lines, exits 0 GO /
0 CONTROL-NEEDED, 1 NO-GO, 2 usage, 3 hard-gate failure.

Parsing is section-scoped and token-anchored, and accepts BOTH table shapes Sonar prints:

- five columns (a reference with NO repeat boot, our --no-reference-repeat case):
  "== c16" / header / "decode tok/s, paired  17.135  17.239  +0.96%  0.31%  better"
- eight columns (verdict block with repeat/floor/margin, a reference that HAS a repeat):
  "c16: decode tok/s, paired   +0.96%  0.31%  -0.02%  0.37%  1.07%  better (notes)"

In a five-column section the section's "== step" heading supplies the step id for every row
below it, so "decode tok/s, paired" under "== c16" is the c16 row and under "== c8" the c8
row; in the eight-column form the row itself carries "step: metric". The step/metric key is
(heading, metric) either way, so both forms feed the same verdict logic unchanged.

Lines it prints (the window's report quotes them verbatim):
  HARDGATE FAILED <why>           -- no 256/256 greedy line, a FAIL: line, or an embedded failed count
                                     (exit 3; the window stops, restores and reports)
  HARDGATE ok (greedy 256/256, every step failed=0)
  c16 change=+x.xx% ci=±x.xx% verdict=better
  c8  change=+x.xx% ci=±x.xx% verdict=better
  ABOVE3 c16=+x.xx c8=+x.xx THRESH=3.0 [--same-day is informative only]
      without --same-day and |change| > 3.0 -> ACTION: RUN SECTION 7-PROD (ruling 1's branch)
  WORSEN-STEP <step>/<metric> <change>% (CI excludes zero)   -- any row: verdict worse, |change| > 2.0,
      CI excluding zero in the worsening direction (ruling 2's single-item veto; any row => NO-GO)
  VERDICT: GO | NO-GO | CONTROL-NEEDED  -- ruling 2: GO only when c8 OR c16 'decode tok/s, paired' is
      better with change - ci > 0; same or worse => NO-GO. A WORSEN-STEP forces NO-GO; ABOVE3 without
      --same-day forces CONTROL-NEEDED (unless a WORSEN-STEP already forced NO-GO).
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


def fail(msg: str) -> int:
    print(f"HARDGATE FAILED {msg}")
    return 3


def parse(text: str) -> dict:
    """(step, metric) -> (change, ci-or-None, verdict). Both table shapes.

    The eight-column verdict block comes first in the file and wins: the per-pair compare
    sections later repeat the same (step, metric) with un-floor'd numbers, and the judged
    verdict-block row is the headline the rulings speak of. A metric only in a compare
    section (e.g. a stall's per-metric rows) still registers from there."""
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


def judge(text: str, same_day: bool) -> int:
    # --- hard gates (ruling 2's two one-vote vetoes) ------------------------
    greedy = re.findall(r"greedy responses identical:\s*(\d+)/(\d+)", text)
    if not greedy:
        return fail("no 'greedy responses identical' line (was model.json.gz fetched for the "
                    "cand/cand-again pair section?)")
    bad = [f"{a}/{b}" for a, b in greedy if (a, b) != ("256", "256")]
    if bad:
        return fail(f"greedy responses identical is {bad[0]}, want 256/256")
    failed = re.findall(r'"failed": (\d+)', text) + re.findall(r"\bfailed[=:]\s*(\d+)", text)
    badf = [f for f in failed if f != "0"]
    if badf:
        return fail(f"a step reports failed={badf[0]} (want 0 on every step)")
    if re.search(r"\bFAIL:", text):
        return fail("the table carries a FAIL: line")
    skipped_exit = re.findall(r"skipped: exit \d+", text)
    if skipped_exit:
        return fail(f"a step was skipped for a non-zero exit ({skipped_exit[0]})")
    print("HARDGATE ok (greedy 256/256, every step failed=0)")

    rows = parse(text)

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
    # verdict 'worse' is Sonar's own direction-aware call (its interval excludes no change);
    # ours adds ruling 2's magnitude and separation: |change| > 2.0 AND the ±95% interval
    # not covering zero (the two-col form always carries a ci on judged rows; the verdict
    # block's ci is its own). A 'worse' row whose interval covers 0 cannot separate.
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

    # ruling 2: GO needs better AND a CI that excludes zero in the improving direction.
    # ci None = no interval = cannot exclude zero => not GO.
    if any(v[2] == "better" and v[1] is not None and v[0] - v[1] > 0.0 for v in (c16, c8)):
        print("VERDICT: GO")
        return 0
    print("VERDICT: NO-GO")
    return 1


def main() -> int:
    argv = sys.argv[1:]
    same_day = "--same-day" in argv
    args = [a for a in argv if a != "--same-day"]
    if len(args) != 1:
        print(__doc__)
        return 2
    return judge(open(args[0], encoding="utf-8").read(), same_day)


if __name__ == "__main__":
    sys.exit(main())
