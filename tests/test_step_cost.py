"""scripts/step_cost.py: a step's cost per kernel family, from a trace or from its archived summary."""

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


step_cost = load("step_cost", ROOT / "scripts" / "step_cost.py")
ANALYSIS = ROOT / "experiments" / "2026-12-01-profile" / "receipts" / "analysis"
PREP = ROOT / "experiments" / "2026-12-01-profile-prep" / "scripts"
# The two traces this repository keeps (rank 0, the 2026-09 r5 stack on three nodes).
TRACES = tuple(sorted(next((ROOT / "experiments" / name / "runs" / run).glob("*.pt.trace.json.gz"))
                      for name, run in (("2026-09-24-kk-speed-tuning", "profile-c1"),
                                        ("2026-09-24-improvement-leads", "profile-engramtp-c1"))))

# Every table the 2026-12-01 profile read, with the flags that printed it and the summary it
# was printed from: the receipts regenerate without the traces (which stay on the node).
ARCHIVED_DIFFS = ("c16-k1-vs-k16-steady16", "c16-k16-vs-k1lockstepA-steady16", "c8-ctx0-vs-ctx32K-steady8",
                  "c16-k1-vs-k16", "c8-ctx0-vs-ctx32K")
ARCHIVED_SPANS = ("c16-k1-lockstep-A", "c16-k1-lockstep-B", "c16-k1")
ARCHIVED_KINDS = ("c16-k1-lockstep-A", "c16-k1", "c16-k16", "c8-ctx0", "c8-ctx32K")
ARCHIVED_SINGLES = ("c16-k1-steady", "c16-k16-steady", "c8-ctx0-steady", "c8-ctx32K-steady", "c16-k1-whole", "c16-k16-whole",
                    "c8-ctx0-whole", "c8-ctx32K-whole")


def run(*argv: str) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        if step_cost.main(list(argv)):
            raise AssertionError(f"rc != 0 for {argv}")
    return out.getvalue()


def receipt(name: str) -> str:
    return (ANALYSIS / name).read_text(encoding="utf-8")


class ArchivedTables(unittest.TestCase):
    def test_the_diff_tables_regenerate_from_their_summaries(self):
        for name in ARCHIVED_DIFFS:
            with self.subTest(name=name):
                text = run("--summary", str(ANALYSIS / f"diff-{name}.json"), "--top", "25")
                self.assertEqual(text, receipt(f"diff-{name}.txt"))

    def test_a_diff_regenerates_from_its_two_sides(self):
        text = run("--summary", str(ANALYSIS / "c16-k1-steady.json"), str(ANALYSIS / "c16-k16-steady.json"),
                   "--label", "c16-k1=c16-k16", "--top", "25")
        self.assertEqual(text, receipt("diff-c16-k1-vs-k16-steady16.txt"))

    def test_the_span_tables_regenerate(self):
        for name in ARCHIVED_SPANS:
            with self.subTest(name=name):
                self.assertEqual(run("--summary", str(ANALYSIS / f"{name}-by-span.json")), receipt(f"{name}-by-span.txt"))

    def test_the_kind_tables_regenerate(self):
        for name in ARCHIVED_KINDS:
            with self.subTest(name=name):
                self.assertEqual(run("--summary", str(ANALYSIS / f"kinds-{name}.json")), receipt(f"kinds-{name}.txt"))

    def test_the_single_tables_regenerate(self):
        for name in ARCHIVED_SINGLES:
            with self.subTest(name=name):
                self.assertEqual(run("--summary", str(ANALYSIS / f"{name}.json"), "--count", "8"), receipt(f"single-{name}.txt"))


class TheProfileReadmeNumbers(unittest.TestCase):
    """experiments/2026-12-01-profile/README.md, tables 1 to 4, from the summaries it names."""

    @classmethod
    def setUpClass(cls):
        cls.k1 = json.loads((ANALYSIS / "c16-k1-steady.json").read_text(encoding="utf-8"))
        cls.k16 = json.loads((ANALYSIS / "c16-k16-steady.json").read_text(encoding="utf-8"))
        cls.span = json.loads((ANALYSIS / "c16-k1-lockstep-A-by-span.json").read_text(encoding="utf-8"))

    def test_table_1_the_grouped_gemm_is_the_whole_difference(self):
        diff = step_cost.diff_reports(self.k1, self.k16, 25, "c16-k1", "c16-k16")
        gemm = next(row for row in diff["families"] if row["family"] == "MoE grouped GEMM")
        self.assertEqual((round(gemm["a_owned"], 3), round(gemm["b_owned"], 3), round(gemm["b_owned"] - gemm["a_owned"], 3)),
                         (54.689, 101.096, 46.407))
        self.assertEqual(round(diff["check"]["window_ms"], 3), 45.590)
        # The books close: the kernel deltas and the idle delta are the window delta.
        self.assertAlmostEqual(diff["check"]["kernels_ms"] + diff["check"]["idle_ms"], diff["check"]["window_ms"], places=6)
        # One kernel: no other moves by more than 0.35 ms a step.
        kernel = next(row for row in diff["kernels"] if row["name"] == "moe_grouped_fp8_fp4_gemm_kernel")
        self.assertEqual((round(kernel["a_owned"], 3), round(kernel["b_owned"], 3)), (54.689, 101.096))
        others = [abs(row["b_owned"] - row["a_owned"]) for row in diff["kernels"] + diff["rest"]
                  if row["name"] != "moe_grouped_fp8_fp4_gemm_kernel"]
        self.assertLessEqual(max(others), 0.35)
        # Every other family is within 0.6 ms; the GPU is idle for no step time.
        families = [abs(row["b_owned"] - row["a_owned"]) for row in diff["families"] if row["family"] != "MoE grouped GEMM"]
        self.assertLess(max(families), 0.6)
        self.assertLess(abs(self.k1["per_step"]["idle_ms"]), 0.1)
        self.assertLess(abs(self.k16["per_step"]["idle_ms"]), 0.1)
        # At the same launch count.
        self.assertAlmostEqual(gemm["a_launches"], gemm["b_launches"], delta=0.2)

    def test_table_2_lockstep_to_drift(self):
        lockstep, middle, drift = self.span["buckets"]
        self.assertEqual([row["steps"] for row in self.span["buckets"]], [201, 188, 296])
        for row, length, gemm in ((lockstep, 47.3, 18.43), (middle, 63.1, 30.99), (drift, 81.4, 45.38)):
            self.assertEqual(round(row["mean_span_ms"], 1), length)
            self.assertEqual(round(row["owned_ms"]["MoE grouped GEMM"], 2), gemm)
        delta = self.span["delta_last_minus_first"]
        self.assertEqual(round(delta["families"]["MoE grouped GEMM"], 2), 26.95)
        self.assertAlmostEqual(delta["kernels_ms"], delta["span_ms"], places=2)

    def test_markdown_diff_is_the_readme_table(self):
        text = run("--summary", str(ANALYSIS / "diff-c16-k1-vs-k16-steady16.json"), "--markdown", "--top", "10")
        self.assertIn("| +46.407 | 54.689 | 101.096 | +0.1 | 55.362 | 101.467 | MoE grouped GEMM |", text)
        self.assertIn("| window +45.590 | 84.932 | 130.522 | +4.2 launches | | | idle -0.074 / +0.018 |", text)
        self.assertIn("Σ kernel Δ +45.50 + idle Δ +0.09 = +45.59 against the window Δ +45.59 ms per step.", text)

    def test_markdown_span_is_the_readme_table(self):
        text = run("--summary", str(ANALYSIS / "c16-k1-lockstep-A-by-span.json"), "--markdown")
        self.assertIn("| 201 (< 55 ms) | 47.27 |", text)
        self.assertIn("18.43 |", text)
        self.assertIn("| 296 (>= 70 ms) | 81.41 |", text)
        self.assertIn("45.38 |", text)


class TraceModeIsTheWindowAnalyser(unittest.TestCase):
    """The same summaries from a trace as the window's own scripts gave, on the traces this
    repository keeps; the archived text of a trace equals the text of its summary."""

    def old(self, name: str):
        return load(name, PREP / f"{name}.py")

    def test_single_decode_only_and_diff_summaries_are_identical(self):
        first, second = TRACES
        cases = (
            [first],
            [first, "--decode-only", "--min-requests", "1"],
            [first, second, "--label", "kk=engramtp", "--decode-only", "--top", "25"],
        )
        for argv in cases:
            with self.subTest(argv=[str(a)[:40] for a in argv]):
                with tempfile.TemporaryDirectory() as directory:
                    old_out, new_out = Path(directory) / "old.json", Path(directory) / "new.json"
                    old_argv = [str(a) for a in argv]
                    new_argv = ["--trace", *[str(a) for a in argv]]
                    if len(argv) > 1 and isinstance(argv[1], Path):
                        old_argv = ["--diff", *old_argv]
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.old("analyze_trace").main(old_argv + ["--json", str(old_out)])
                        step_cost.main(new_argv + ["--json", str(new_out)])
                    self.assertEqual(old_out.read_text(encoding="utf-8"), new_out.read_text(encoding="utf-8"))

    def test_span_and_kind_summaries_are_identical(self):
        first = TRACES[0]
        with tempfile.TemporaryDirectory() as directory:
            old_span, new_span = Path(directory) / "old-span.json", Path(directory) / "new-span.json"
            old_kinds, new_kinds = Path(directory) / "old-kinds.json", Path(directory) / "new-kinds.json"
            with contextlib.redirect_stdout(io.StringIO()):
                with mock.patch.object(sys, "argv", ["steps_by_span.py", str(first), "--buckets", "60,100,160", "--json", str(old_span)]):
                    self.old("steps_by_span").main()
                step_cost.main(["--trace", str(first), "--buckets", "60,100,160", "--json", str(new_span)])
                with mock.patch.object(sys, "argv", ["step_kinds.py", str(first), "--streams", "6", "--json", str(old_kinds)]):
                    self.old("step_kinds").main()
                step_cost.main(["--trace", str(first), "--streams", "6", "--json", str(new_kinds)])
            self.assertEqual(old_span.read_text(encoding="utf-8"), new_span.read_text(encoding="utf-8"))
            self.assertEqual(old_kinds.read_text(encoding="utf-8"), new_kinds.read_text(encoding="utf-8"))

    def test_the_text_of_a_trace_is_the_text_of_its_summary(self):
        first, second = TRACES
        text = run("--trace", str(first), str(second), "--label", "kk=engramtp", "--decode-only", "--top", "25")
        with tempfile.TemporaryDirectory() as directory:
            summary = Path(directory) / "diff.json"
            with contextlib.redirect_stdout(io.StringIO()):
                step_cost.main(["--trace", str(first), str(second), "--label", "kk=engramtp", "--decode-only", "--top", "25",
                                "--json", str(summary)])
            self.assertEqual(run("--summary", str(summary), "--top", "25"), text)

    def test_grids_split_a_kernel_by_its_launch_grid(self):
        first = TRACES[0]
        with tempfile.TemporaryDirectory() as directory:
            plain, split = Path(directory) / "plain.json", Path(directory) / "split.json"
            with contextlib.redirect_stdout(io.StringIO()):
                step_cost.main(["--trace", str(first), "--json", str(plain)])
                step_cost.main(["--trace", str(first), "--grids", "--json", str(split)])
            plain, split = json.loads(plain.read_text(encoding="utf-8")), json.loads(split.read_text(encoding="utf-8"))
        self.assertTrue(any("[" in row["name"] and "x" in row["name"] for row in split["kernels"]))
        self.assertEqual(sum(row["launches"] for row in plain["kernels"]), sum(row["launches"] for row in split["kernels"]))
        self.assertAlmostEqual(plain["per_step"]["busy_ms"], split["per_step"]["busy_ms"], places=9)
        for family, row in plain["families"].items():
            self.assertAlmostEqual(row["owned_ms"], split["families"][family]["owned_ms"], places=9)
            self.assertEqual(row["launches"], split["families"][family]["launches"])


if __name__ == "__main__":
    unittest.main()
