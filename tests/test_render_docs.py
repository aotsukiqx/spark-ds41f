"""render_docs reads the verdict rows a release table states and the head a shape's memory
record names.

The 1201 suite's tables are the fixtures. Its release table was recorded twice: on the
4,096-tier boots, with a candidate repeat, which prints a verdict block
(``tests/fixtures/release-table-two-boots.txt``, that file as committed in 3d68b3246, byte for
byte); and on the 8,192-tier boot alone, which prints none and states its one comparison row by
row. The single-stream record is the 4,096 boots' and still prints its block."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import render_docs  # noqa: E402

SUITE = "2026-12-01-spark-ds41f-1201-tp4-switched"
SUITE_DIR = ROOT / "manifests/suites" / SUITE
TWO_BOOT_TABLE = ROOT / "tests/fixtures/release-table-two-boots.txt"
ONE_BOOT_TABLE = SUITE_DIR / "release-table.txt"
TIER_TABLE = SUITE_DIR / "release-table-vs-4096.txt"
SINGLE_STREAM_TABLE = SUITE_DIR.with_name(f"{SUITE}-single-stream") / "release-table.txt"

# The twelve metrics the two-boot verdict block judged, in its order.
BLOCK_METRICS = [
    "grid: decode geometric mean (20)",
    "c16: decode tok/s, paired",
    "c16: output tok/s",
    "c8: decode tok/s, paired",
    "c8: output tok/s",
    "poisson: output tok/s",
    "stall-3: prefill 131,072 tok/s under decode",
    "stall-11: prefill 131,072 tok/s under decode",
    "stall-15: prefill 131,072 tok/s under decode",
    "prefill: prefill 32,768 tok/s",
    "prefill: prefill 131,072 tok/s",
    "prefill: prefill 262,144 tok/s",
]
# The same twelve in the one-boot table, the 8,192 boot against the 11-29 record: change, ±95%,
# verdict.
BLOCK_METRICS_ON_ONE_BOOT = [
    ("-0.07%", "0.10%", "same"),
    ("+3.98%", "0.33%", "better"),
    ("+4.08%", "0.87%", "better"),
    ("+0.20%", "0.56%", "same"),
    ("+0.40%", "1.33%", "same"),
    ("-0.04%", "19.20%", "same"),
    ("-11.91%", "1.74%", "worse"),
    ("-15.42%", "2.47%", "worse"),
    ("-18.10%", "4.98%", "worse"),
    ("-0.58%", "1.00%", "same"),
    ("-0.30%", "0.35%", "same"),
    ("-0.98%", "2.70%", "same"),
]

# The 8,192 boot's conditions.json, and the node map its suite.json recorded: the head's name
# sorts after a worker's.
SITE_MEMORY = {
    "spark-eb1a": {"min_available_gib": 18.91, "swap_growth_gib": 0.0},
    "spark-141e": {"min_available_gib": 20.58, "swap_growth_gib": 0.0},
    "spark-a89f": {"min_available_gib": 20.6, "swap_growth_gib": 0.0},
    "spark-2fe7": {"min_available_gib": 20.57, "swap_growth_gib": 0.0},
}
SITE_NODES = [
    {"name": "spark-eb1a", "rank": 0, "head": True},
    {"name": "spark-141e", "rank": 3, "head": False},
    {"name": "spark-a89f", "rank": 1, "head": False},
    {"name": "spark-2fe7", "rank": 2, "head": False},
]
UPSTREAM_MEMORY = {
    "dgx1": {"min_available_gib": 14.61, "swap_growth_gib": 0.0},
    "dgx2": {"min_available_gib": 16.58, "swap_growth_gib": 0.0},
    "dgx3": {"min_available_gib": 16.73, "swap_growth_gib": 0.0},
    "dgx4": {"min_available_gib": 16.66, "swap_growth_gib": 0.0},
}
UPSTREAM_NODES = [
    {"name": "dgx1", "rank": 0, "head": True},
    {"name": "dgx2", "rank": 1, "head": False},
    {"name": "dgx3", "rank": 2, "head": False},
    {"name": "dgx4", "rank": 3, "head": False},
]


def suite_at(path: Path, memory: dict, nodes: list[dict] | None) -> Path:
    """A suite directory holding what the memory record reads: conditions.json, and a suite.json
    whose identity carries the node map, or none."""
    path.mkdir()
    (path / "conditions.json").write_text(json.dumps({"memory": memory}))
    identity = {"topology": {"nodes": nodes}} if nodes is not None else {}
    (path / "suite.json").write_text(json.dumps({"metadata": {"identity": identity}}))
    return path


def figures(record: dict) -> tuple:
    """A memory record's head, least worker, greatest worker and cluster figures."""
    return (
        record["head_min_available_gib"],
        record["worker_min_available_gib"],
        record["worker_max_available_gib"],
        record["cluster_min_available_gib"],
    )


class VerdictRowsTest(unittest.TestCase):
    def test_two_boot_tables_read_their_verdict_blocks(self):
        release, note = render_docs._parse_verdicts_text(TWO_BOOT_TABLE)
        single, single_note = render_docs._parse_verdicts_text(SINGLE_STREAM_TABLE)
        self.assertEqual((note, single_note), (None, None))
        self.assertEqual([row["metric"] for row in release], BLOCK_METRICS)
        self.assertEqual(
            release[1],
            {
                "metric": "c16: decode tok/s, paired",
                "change": "+4.05%",
                "ci95": "0.41%",
                "repeat": "+0.28%",
                "verdict": "better (both boots of each, reference repeat -0.07%; window tok/s +3.95% ±0.93%)",
            },
        )
        self.assertEqual([row["metric"] for row in single], ["c1: decode tok/s, paired", "c1: output tok/s"])
        self.assertEqual([row["repeat"] for row in single], ["+0.14%", "+0.17%"])

        # The suite as it stood then: fourteen rows, none from the comparisons the same tables
        # print below their blocks.
        with tempfile.TemporaryDirectory() as tmp:
            suites = Path(tmp)
            suite = suites / SUITE
            suite.mkdir()
            (suite / "release-table.txt").write_bytes(TWO_BOOT_TABLE.read_bytes())
            (suite / "suite.json").write_text("{}")
            single_dir = suites / f"{SUITE}-single-stream"
            single_dir.mkdir()
            (single_dir / "release-table.txt").write_bytes(SINGLE_STREAM_TABLE.read_bytes())
            old = render_docs.load_suite_directory(suite)
        self.assertEqual(len(old["verdicts"]), 14)
        self.assertEqual(old["verdicts"], release + single)
        self.assertNotIn("verdicts_note", old)

    def test_one_boot_table_reads_its_one_comparison_row_by_row(self):
        rows, note = render_docs._parse_verdicts_text(ONE_BOOT_TABLE)
        self.assertEqual(
            note,
            "release-table.txt prints no verdicts block (no candidate repeat): each row is one pair of "
            "2026-11-29-spark-ds41f-1129-tp4-switched (recorded) -> 1201-8192, with no repeat and the "
            "±95% the table prints where it prints one",
        )
        # Every row the table prints under a step heading, each metric once: 83.
        self.assertEqual(len(rows), 83)
        by_metric = {row["metric"]: row for row in rows}
        self.assertEqual(len(by_metric), len(rows))
        self.assertEqual(
            Counter(row["metric"].split(":")[0] for row in rows),
            {"grid": 21, "c16": 11, "c8": 11, "poisson": 12, "stall-3": 9, "stall-11": 9, "stall-15": 7, "prefill": 3},
        )
        self.assertEqual(
            [(by_metric[m]["change"], by_metric[m]["ci95"], by_metric[m]["verdict"]) for m in BLOCK_METRICS],
            BLOCK_METRICS_ON_ONE_BOOT,
        )
        self.assertEqual(
            [row["metric"] for row in rows if row["verdict"] == "worse"],
            [
                "grid: decode 8x24 rows @64K",
                "grid: decode 8x24 rows @256K",
                "stall-3: prefill 131,072 tok/s under decode",
                "stall-11: prefill 131,072 tok/s under decode",
                "stall-15: prefill 131,072 tok/s under decode",
            ],
        )
        self.assertEqual(Counter(row["verdict"].split(" ")[0] for row in rows), {"better": 30, "same": 48, "worse": 5})
        # One boot: no repeat anywhere, and a verdict marked "no interval" exactly where the
        # table prints no ±95%.
        self.assertEqual(len([row for row in rows if row["ci95"] is None]), 16)
        for row in rows:
            self.assertEqual(set(row), {"metric", "change", "ci95", "repeat", "verdict"})
            self.assertIsNone(row["repeat"])
            self.assertEqual(row["verdict"].endswith(" (no interval)"), row["ci95"] is None)

    def test_the_suite_lists_the_one_boot_rows_then_the_single_stream_block(self):
        release, note = render_docs._parse_verdicts_text(ONE_BOOT_TABLE)
        single = render_docs._parse_verdicts_text(SINGLE_STREAM_TABLE)[0]
        suite = render_docs.load_suite_directory(SUITE_DIR)
        self.assertEqual(len(suite["verdicts"]), 85)
        self.assertEqual(suite["verdicts"], release + single)
        self.assertEqual(suite["verdicts_note"], note)

        # The tier table beside it compares the same boot with the 4,096 record instead, and is
        # no part of the suite's verdicts.
        tier, tier_note = render_docs._parse_verdicts_text(TIER_TABLE)
        self.assertIn("each row is one pair of 1201-4096-record (recorded) -> 1201-8192", tier_note)
        under_decode = "stall-3: prefill 131,072 tok/s under decode"
        self.assertEqual(
            [row["change"] for row in suite["verdicts"] if row["metric"] == under_decode], ["-11.91%"]
        )
        self.assertEqual(
            [row["change"] for row in tier if row["metric"] == under_decode], ["+26.86%"]
        )

    def test_comparisons_without_a_block_are_read_only_when_there_is_one(self):
        """The two-boot table's comparisons without the block above them: four pairs, so no one
        set of verdicts."""
        lines = TWO_BOOT_TABLE.read_text().splitlines()
        first = next(i for i, line in enumerate(lines) if line.startswith("########"))
        with tempfile.TemporaryDirectory() as tmp:
            several = Path(tmp) / "release-table.txt"
            several.write_text("\n".join(lines[first:]) + "\n")
            rows, note = render_docs._parse_verdicts_text(several)
            self.assertEqual(render_docs._parse_verdicts_text(Path(tmp) / "absent.txt"), ([], None))
        self.assertEqual(rows, [])
        self.assertEqual(
            note,
            "release-table.txt prints no verdicts block and holds 4 comparisons: none of its rows is read "
            "as a verdict",
        )


class ShapeMemoryTest(unittest.TestCase):
    def test_the_head_is_the_node_the_reference_marks(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = render_docs._load_shape_memory(suite_at(Path(tmp) / "suite", SITE_MEMORY, SITE_NODES))
        self.assertEqual(figures(record), (18.91, 20.57, 20.6, 18.91))
        self.assertEqual(record["max_swap_growth_gib"], 0.0)
        self.assertEqual(list(record["per_node"]), ["spark-141e", "spark-2fe7", "spark-a89f", "spark-eb1a"])

    def test_upstream_records_keep_dgx1_as_their_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            marked = suite_at(Path(tmp) / "marked", UPSTREAM_MEMORY, UPSTREAM_NODES)
            # The same memory in a record that kept no node map.
            unmarked = suite_at(Path(tmp) / "unmarked", UPSTREAM_MEMORY, None)
            for path in (marked, unmarked):
                with self.subTest(record=path.name):
                    self.assertEqual(figures(render_docs._load_shape_memory(path)), (14.61, 16.58, 16.73, 14.61))

    def test_a_benchmark_file_names_its_head_the_same_way(self):
        bench = {
            "memory": {
                "sp5": {"min_available_gib": 6.34},
                "sp6": {"min_available_gib": 7.99},
                "sp7": {"min_available_gib": 7.92},
            },
            "identity": {
                "topology": {
                    "nodes": [
                        {"name": "sp5", "rank": 0, "head": True},
                        {"name": "sp6", "rank": 1, "head": False},
                        {"name": "sp7", "rank": 2, "head": False},
                    ]
                }
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bench.json"
            path.write_text(json.dumps(bench))
            self.assertEqual(figures(render_docs._load_shape_memory(path)), (6.34, 7.92, 7.99, 6.34))
            self.assertIsNone(render_docs._load_shape_memory(Path(tmp) / "absent.json"))

    def test_without_a_marked_head_among_the_nodes_the_first_name_stands_in(self):
        """No node map, a map whose head has no memory record, or a manifest's own record in
        place of its reference's (no node map comes with it): dgx1 when it is among the nodes,
        else the first in name order."""
        elsewhere = [
            {"name": "spark-141e", "rank": 3, "head": False},
            {"name": "spark-0000", "rank": 0, "head": True},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            no_map = suite_at(Path(tmp) / "no-map", SITE_MEMORY, None)
            head_unrecorded = suite_at(Path(tmp) / "head-unrecorded", SITE_MEMORY, elsewhere)
            records = [render_docs._load_shape_memory(path) for path in (no_map, head_unrecorded)]
            records.append(render_docs._load_shape_memory(Path(tmp) / "unused", SITE_MEMORY))
            own = {"dgx1": {"min_available_gib": 9.82}, "dgx2": {"min_available_gib": 11.65}}
            two = render_docs._load_shape_memory(Path(tmp) / "unused", own)
            self.assertIsNone(render_docs._load_shape_memory(None))
        for record in records:
            self.assertEqual(figures(record), (20.58, 18.91, 20.6, 18.91))
        self.assertEqual(figures(two), (9.82, 11.65, 11.65, 9.82))


if __name__ == "__main__":
    unittest.main()
