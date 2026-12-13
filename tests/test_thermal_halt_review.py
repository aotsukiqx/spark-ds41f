"""Independent review tests for --thermal-halt-headroom (PR #15 / item 90).

Covers gaps not exercised by tests/test_thermal_halt.py:
- exact boundary (<= vs <) and non-default floor message details across tiers;
- real matrix.Sampler guard-lambda wiring and teardown in command_bench;
- bench_suite halt teardown (exact SIGINT, child reap, fan-curve stop, process close,
  fan_stop_failures recording/warning, and board 98 C halt through bench_suite with 'off');
- CLI parsing boundaries (whitespace, case, negative zero, non-finite, malformed tokens);
- backward compatibility for 3-arg MemoryWatch, __new__-constructed instances, and bare
  argparse.Namespace callers;
- offline downstream parser compatibility (sonar compare, sonar_table, render_docs,
  collect_runtime.expected_image, bench_rows) with thermal_headroom_floor_c values.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import spark_ds41f as spark


def _thermal_sample(
    *,
    gpu_c: float = 83.0,
    headroom_c: float = 5.0,
    board_c: float = 85.0,
    slowdown_us: float = 0.0,
) -> dict:
    line = f"{gpu_c:g},{headroom_c:g},2405,48.0,{slowdown_us:g},0,0,0,{int(board_c * 1000)}"
    return spark.parse_thermal(line)


class _SilentWatchProcess:
    def __init__(self, *args, **kwargs):
        self.stdout = iter(())
        self.terminated = False
        self.waited_timeout: list[float | None] = []
        self.killed = False

    def terminate(self) -> None:
        self.terminated = True

    def wait(self, timeout: float | None = None) -> int:
        self.waited_timeout.append(timeout)
        return 0

    def kill(self) -> None:
        self.killed = True


def _new_watch(halt, *extra_args) -> tuple[spark.MemoryWatch, list[_SilentWatchProcess]]:
    nodes = {
        "ssh_user": "test",
        "nodes": [{"name": "dgx1", "management_ip": "127.0.0.1", "head": True}],
    }
    procs: list[_SilentWatchProcess] = []

    def spawn(*args, **kwargs):
        proc = _SilentWatchProcess(*args, **kwargs)
        procs.append(proc)
        return proc

    with mock.patch.object(spark.subprocess, "Popen", side_effect=spawn):
        watch = spark.MemoryWatch(nodes, 4.0, halt, *extra_args)
    return watch, procs


def _load_script_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ThermalHaltReviewTest(unittest.TestCase):
    def test_boundary_exact_equality_and_floor_detail_across_tiers(self) -> None:
        """Exact <= boundary and halt-message format across default, stricter, looser, and 0 C."""
        cases = [
            (
                (),
                5.1,
                5.0,
                83.0,
                "dgx1: GPU at 83 C is within 5 C of its thermal slowdown limit",
            ),
            (
                (10.0,),
                10.1,
                10.0,
                78.0,
                "dgx1: GPU at 78 C is within 10 C of its thermal slowdown limit (floor 10 C)",
            ),
            (
                (2.5,),
                2.6,
                2.5,
                85.5,
                "dgx1: GPU at 85.5 C is within 2.5 C of its thermal slowdown limit (floor 2.5 C)",
            ),
            (
                (0.0,),
                0.1,
                0.0,
                88.0,
                "dgx1: GPU at 88 C is within 0 C of its thermal slowdown limit (floor 0 C)",
            ),
        ]
        for extra_args, safe_headroom, halt_headroom, gpu_c, expected_msg in cases:
            with self.subTest(extra_args=extra_args, halt_headroom=halt_headroom):
                reasons: list[str] = []
                watch, _ = _new_watch(reasons.append, *extra_args)
                watch._temperature(
                    "dgx1", _thermal_sample(gpu_c=gpu_c - 1.0, headroom_c=safe_headroom)
                )
                self.assertEqual(reasons, [])
                watch._temperature(
                    "dgx1", _thermal_sample(gpu_c=gpu_c, headroom_c=halt_headroom)
                )
                self.assertEqual(reasons, [expected_msg])

        # Negative headroom also halts at floor 0 C (GPU past slowdown limit).
        neg_reasons: list[str] = []
        watch_zero, _ = _new_watch(neg_reasons.append, 0.0)
        watch_zero._temperature("dgx1", _thermal_sample(gpu_c=90.0, headroom_c=-2.0))
        self.assertEqual(
            neg_reasons,
            ["dgx1: GPU at 90 C is within -2 C of its thermal slowdown limit (floor 0 C)"],
        )

    def test_startup_log_lines_and_record_serialization_all_tiers(self) -> None:
        """Exact startup log wording and serialized record value across default/stricter/lowered/off."""
        self.assertEqual(spark.thermal_headroom_floor_record(5.0), 5.0)
        self.assertEqual(spark.thermal_headroom_floor_record(10), 10.0)
        self.assertIsInstance(spark.thermal_headroom_floor_record(10), float)
        self.assertEqual(spark.thermal_headroom_floor_record(0), 0.0)
        self.assertEqual(spark.thermal_headroom_floor_record(None), "off")

        self.assertEqual(
            spark.thermal_headroom_floor_line(5.0),
            "thermal headroom halt: <= 5 C",
        )
        self.assertEqual(
            spark.thermal_headroom_floor_line(10.0),
            "thermal headroom halt: <= 10 C (stricter than default 5 C)",
        )
        self.assertEqual(
            spark.thermal_headroom_floor_line(2.5),
            "WARN: thermal headroom halt: <= 2.5 C (lowered from default 5 C)",
        )
        self.assertEqual(
            spark.thermal_headroom_floor_line(0.0),
            "WARN: thermal headroom halt: <= 0 C (lowered from default 5 C)",
        )
        self.assertEqual(
            spark.thermal_headroom_floor_line(None),
            "WARN: thermal headroom halt: off (default 5 C); "
            "board 98 C ceiling and thermal slowdown recording stay active",
        )

    def test_bench_suite_halt_teardown_sigint_fan_restore_and_process_close(self) -> None:
        """Every halt mode (default, stricter, looser, off+board98) shares the exact teardown path."""
        cluster = spark.read_cluster("config/cluster.json", "tp4-ring")
        cluster["environment"]["VLLM_SERVER_DEV_MODE"] = "1"
        nodes = spark.read_json("config/examples/nodes-ring4.json")
        identity = {"transport": "oneshot-ring4", "live_problems": [], "live_warnings": []}
        started_curve = [{"node": "dgx1", "service": "inactive", "started": True}]

        scenarios = [
            (
                "default_5c",
                [],
                [_thermal_sample(gpu_c=83.0, headroom_c=5.0, board_c=85.0)],
                5.0,
                "dgx1: GPU at 83 C is within 5 C of its thermal slowdown limit",
                "thermal headroom halt: <= 5 C",
                [],
            ),
            (
                "stricter_10c",
                ["--thermal-halt-headroom", "10"],
                [_thermal_sample(gpu_c=78.0, headroom_c=10.0, board_c=85.0)],
                10.0,
                "dgx1: GPU at 78 C is within 10 C of its thermal slowdown limit (floor 10 C)",
                "thermal headroom halt: <= 10 C (stricter than default 5 C)",
                [],
            ),
            (
                "lowered_2c_with_fan_stop_failure",
                ["--thermal-halt-headroom", "2"],
                [_thermal_sample(gpu_c=86.0, headroom_c=2.0, board_c=85.0)],
                2.0,
                "dgx1: GPU at 86 C is within 2 C of its thermal slowdown limit (floor 2 C)",
                "WARN: thermal headroom halt: <= 2 C (lowered from default 5 C)",
                ["dgx1: cannot stop dgx-fan-control.service"],
            ),
            (
                "off_board_98c",
                ["--thermal-halt-headroom", "off"],
                [
                    _thermal_sample(gpu_c=83.0, headroom_c=5.0, board_c=85.0),
                    _thermal_sample(gpu_c=88.0, headroom_c=0.0, board_c=98.0),
                ],
                "off",
                "dgx1: board thermal zone at 98 C reached the 98 C bench ceiling (critical trip 104 C)",
                "WARN: thermal headroom halt: off (default 5 C);",
                [],
            ),
            (
                "both_board98_and_headroom_latches_board_once",
                ["--thermal-halt-headroom", "10"],
                [_thermal_sample(gpu_c=88.0, headroom_c=0.0, board_c=98.0)],
                10.0,
                "dgx1: board thermal zone at 98 C reached the 98 C bench ceiling (critical trip 104 C)",
                "thermal headroom halt: <= 10 C (stricter than default 5 C)",
                [],
            ),
        ]

        spark.sonar.checkout()
        for name, extra_argv, samples, expected_record, expected_halted, expected_log, fan_stop_errs in scenarios:
            with self.subTest(scenario=name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "run"
                args = spark.parser().parse_args([
                    "--cluster-config", "config/cluster.json",
                    "bench",
                    "--suite", "release",
                    "--compare", "none",
                    "--output", str(out),
                    *extra_argv,
                ])
                watches: list[spark.MemoryWatch] = []
                watch_procs: list[_SilentWatchProcess] = []
                children: list[object] = []
                stop_fan_calls: list[tuple] = []
                real_watch = spark.MemoryWatch

                def make_watch(w_nodes, floor_gib, halt, *rest):
                    def spawn_watch(*a, **k):
                        proc = _SilentWatchProcess(*a, **k)
                        watch_procs.append(proc)
                        return proc

                    with mock.patch.object(spark.subprocess, "Popen", side_effect=spawn_watch):
                        watch = real_watch(w_nodes, floor_gib, halt, *rest)
                    with watch.lock:
                        for node in w_nodes["nodes"]:
                            watch.state[node["name"]] = {
                                "last": spark.time.monotonic(),
                                "min_available_kib": 20 * 1048576,
                                "swap_start_kib": 0,
                                "swap_max_kib": 0,
                            }
                    watches.append(watch)
                    return watch

                class SpySuiteChild:
                    def __init__(self, argv, cwd, env):
                        self.signals: list[int] = []
                        self.waited = False
                        metadata = json.loads(Path(argv[argv.index("--metadata") + 1]).read_text())
                        out.mkdir(parents=True, exist_ok=True)
                        (out / "suite.json").write_text(json.dumps({"metadata": metadata}))
                        children.append(self)

                    def poll(self):
                        return None if not self.signals else 130

                    def send_signal(self, sig):
                        self.signals.append(sig)

                    def wait(self):
                        self.waited = True
                        watch = watches[-1]
                        for sample in samples:
                            watch._temperature("dgx1", sample)
                        return 130 if self.signals else 0

                def spy_stop_fan(w_nodes, targets, records):
                    stop_fan_calls.append((len(targets), list(records)))
                    return list(fan_stop_errs)

                with mock.patch.object(spark, "configuration", return_value=(cluster, nodes, {})), \
                        mock.patch.object(spark, "bench_identity", return_value=identity), \
                        mock.patch.object(spark, "cool_nodes", return_value=[]), \
                        mock.patch.object(spark, "start_fan_curve", return_value=started_curve), \
                        mock.patch.object(spark, "stop_fan_curve", side_effect=spy_stop_fan), \
                        mock.patch.object(spark, "MemoryWatch", make_watch), \
                        mock.patch.object(spark.subprocess, "Popen", SpySuiteChild), \
                        contextlib.redirect_stdout(io.StringIO()) as stdout:
                    status = args.func(args)

                output = stdout.getvalue()
                conditions = json.loads((out / "conditions.json").read_text())
                self.assertEqual(status, spark.SUITE_FAILED)
                self.assertEqual(len(children), 1)
                self.assertEqual(children[0].signals, [signal.SIGINT])
                self.assertTrue(children[0].waited)
                self.assertEqual(len(stop_fan_calls), 1)
                self.assertEqual(stop_fan_calls[0][1], started_curve)
                self.assertTrue(watch_procs)
                self.assertTrue(all(p.terminated and p.waited_timeout == [5] for p in watch_procs))
                self.assertEqual(conditions["thermal_headroom_floor_c"], expected_record)
                self.assertEqual(conditions["halted"], expected_halted)
                self.assertEqual(conditions["fan_stop_failures"], fan_stop_errs)
                self.assertIn(expected_log, output)
                self.assertIn(f"HALT: {expected_halted}", output)
                for err in fan_stop_errs:
                    self.assertIn(f"WARN: {err}", output)

    def test_command_bench_matrix_wires_real_sampler_guard_and_teardown(self) -> None:
        """command_bench passes floor_c through matrix.Sampler's guard lambda and cleans up on halt."""
        cluster = spark.read_cluster("config/cluster.json", "tp4-ring")
        nodes = spark.read_json("config/examples/nodes-ring4.json")
        identity = {"live_warnings": [], "live_problems": []}
        matrix = spark.sonar.module("matrix")
        started_curve = [{"node": "dgx1", "service": "inactive", "started": True}]

        cases = [
            (
                "default_5c_halts",
                [],
                5.0,
                5.0,
                [_thermal_sample(gpu_c=83.0, headroom_c=5.0, board_c=85.0)],
                1,
                "dgx1: GPU at 83 C is within 5 C of its thermal slowdown limit",
                "thermal headroom halt: <= 5 C",
            ),
            (
                "stricter_10c_halts_at_8c",
                ["--thermal-halt-headroom", "10"],
                10.0,
                10.0,
                [_thermal_sample(gpu_c=80.0, headroom_c=8.0, board_c=85.0)],
                1,
                "dgx1: GPU at 80 C is within 8 C of its thermal slowdown limit (floor 10 C)",
                "thermal headroom halt: <= 10 C (stricter than default 5 C)",
            ),
            (
                "off_continues_at_5c",
                ["--thermal-halt-headroom", "off"],
                None,
                "off",
                [_thermal_sample(gpu_c=83.0, headroom_c=5.0, board_c=85.0)],
                0,
                None,
                "WARN: thermal headroom halt: off (default 5 C);",
            ),
            (
                "off_still_halts_at_board_98c",
                ["--thermal-halt-headroom", "off"],
                None,
                "off",
                [_thermal_sample(gpu_c=88.0, headroom_c=0.0, board_c=98.0)],
                1,
                "dgx1: board thermal zone at 98 C reached the 98 C bench ceiling (critical trip 104 C)",
                "WARN: thermal headroom halt: off (default 5 C);",
            ),
        ]

        for name, extra_argv, expected_attr, expected_record, samples, expected_rc, expected_abort, expected_log in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp:
                options = spark.parser().parse_args([
                    "--cluster-config", "config/cluster.json",
                    "bench",
                    "--compare", "none",
                    "--suites", "quality",
                    "--output", tmp,
                    *extra_argv,
                ])
                watch_procs: list[_SilentWatchProcess] = []
                stop_fan_calls: list[list[dict]] = []
                observed_floor: list[float | None] = []
                real_watch = spark.MemoryWatch

                def make_watch(w_nodes, floor_gib, halt, *rest):
                    def spawn_watch(*a, **k):
                        proc = _SilentWatchProcess(*a, **k)
                        watch_procs.append(proc)
                        return proc

                    with mock.patch.object(spark.subprocess, "Popen", side_effect=spawn_watch):
                        watch = real_watch(w_nodes, floor_gib, halt, *rest)
                    observed_floor.append(watch.thermal_headroom_floor_c)
                    with watch.lock:
                        for node in w_nodes["nodes"]:
                            watch.state[node["name"]] = {
                                "last": spark.time.monotonic(),
                                "min_available_kib": 20 * 1048576,
                                "swap_start_kib": 0,
                                "swap_max_kib": 0,
                            }
                    return watch

                def fake_run_suites(sampler, opts, suites, report, save):
                    for sample in samples:
                        sampler.guard._temperature("dgx1", sample)
                    if sampler.stop.is_set():
                        raise matrix.Abort(sampler.reason)
                    report["suites"]["quality"] = {"ok": True, "passed": 1, "runs": []}
                    save()

                with mock.patch.object(spark, "configuration", return_value=(cluster, nodes, {})), \
                        mock.patch.object(spark, "bench_identity", return_value=identity), \
                        mock.patch.object(spark, "cool_nodes", return_value=[]), \
                        mock.patch.object(spark, "start_fan_curve", return_value=started_curve), \
                        mock.patch.object(
                            spark,
                            "stop_fan_curve",
                            side_effect=lambda n, t, r: stop_fan_calls.append(list(r)) or [],
                        ), \
                        mock.patch.object(spark, "MemoryWatch", make_watch), \
                        mock.patch.object(matrix, "run_suites", side_effect=fake_run_suites), \
                        contextlib.redirect_stdout(io.StringIO()) as stdout:
                    rc = options.func(options)

                report = json.loads((Path(tmp) / "bench.json").read_text())
                output = stdout.getvalue()
                self.assertEqual(rc, expected_rc)
                self.assertEqual(observed_floor, [expected_attr])
                self.assertEqual(report["workload"]["thermal_headroom_floor_c"], expected_record)
                self.assertEqual(report.get("aborted"), expected_abort)
                self.assertEqual(stop_fan_calls, [started_curve])
                self.assertTrue(watch_procs)
                self.assertTrue(all(p.terminated and p.waited_timeout == [5] for p in watch_procs))
                self.assertIn(expected_log, output)
                if expected_abort is None:
                    self.assertNotIn("FAIL: aborted:", output)
                else:
                    self.assertIn(f"FAIL: aborted: {expected_abort}", output)

    def test_cli_parsing_boundaries_whitespace_case_and_rejections(self) -> None:
        """Accepts trimmed/case-insensitive 'off' and non-negative floats; rejects invalid inputs."""
        for raw, expected in (
            ("off", None),
            ("OFF", None),
            ("Off", None),
            (" Off ", None),
            ("\toff\n", None),
            ("0", 0.0),
            ("0.0", 0.0),
            (" 0.0 ", 0.0),
            ("2.5", 2.5),
            (" 5.0 ", 5.0),
            ("10", 10.0),
        ):
            with self.subTest(valid=raw):
                parsed = spark.parser().parse_args(["bench", f"--thermal-halt-headroom={raw}"])
                self.assertEqual(parsed.thermal_halt_headroom, expected)
                if expected is not None:
                    self.assertIsInstance(parsed.thermal_halt_headroom, float)

        invalid = (
            "-0",
            "-0.0",
            "-0.001",
            "-1",
            "-10",
            "nan",
            "NaN",
            "inf",
            "+inf",
            "-inf",
            "Infinity",
            "1e309",
            "",
            "   ",
            "none",
            "null",
            "false",
            "disabled",
            "5C",
            "5 C",
            "5,0",
        )
        for bad in invalid:
            with self.subTest(invalid=bad):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as ctx:
                    spark.parser().parse_args(["bench", f"--thermal-halt-headroom={bad}"])
                self.assertEqual(ctx.exception.code, 2)
                self.assertIn("expected a non-negative number in C or 'off'", stderr.getvalue())

    def test_backward_compat_three_arg_watch_new_instance_and_bare_namespace(self) -> None:
        """3-arg MemoryWatch, __new__ instances, and bare Namespace callers keep 5.0 C default."""
        # 1. 3-arg MemoryWatch (matches 12 experiment callers).
        reasons: list[str] = []
        watch, procs = _new_watch(reasons.append)
        self.assertEqual(watch.thermal_headroom_floor_c, 5.0)
        watch._temperature("dgx1", _thermal_sample(gpu_c=83.0, headroom_c=5.0))
        self.assertEqual(reasons, ["dgx1: GPU at 83 C is within 5 C of its thermal slowdown limit"])
        watch.close()
        self.assertTrue(all(p.terminated for p in procs))

        # 2. __new__ construction without __init__ (matches tests/test_strict_telemetry.py).
        raw_watch = spark.MemoryWatch.__new__(spark.MemoryWatch)
        raw_watch.lock = spark.threading.Lock()
        raw_watch.state = {"dgx1": {"last": 100.0}}
        raw_watch.thermal = {"dgx1": {}}
        raw_watch.thermal_last = {"dgx1": None}
        raw_watch.thermal_errors = {}
        raw_watch.strict_thermal = False
        raw_reasons: list[str] = []
        raw_watch.halt = raw_reasons.append
        self.assertEqual(raw_watch.thermal_headroom_floor_c, 5.0)
        raw_watch._temperature("dgx1", _thermal_sample(gpu_c=83.0, headroom_c=5.0))
        self.assertEqual(raw_reasons, ["dgx1: GPU at 83 C is within 5 C of its thermal slowdown limit"])

        # 3. Bare Namespace missing thermal_halt_headroom falls back to 5.0 in bench_suite.
        cluster = spark.read_cluster("config/cluster.json", "tp4-ring")
        cluster["environment"]["VLLM_SERVER_DEV_MODE"] = "1"
        nodes = spark.read_json("config/examples/nodes-ring4.json")
        identity = {"transport": "oneshot-ring4", "live_problems": [], "live_warnings": []}
        spark.sonar.checkout()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bare"
            bare_args = argparse.Namespace(
                suite="release",
                compare="none",
                url=None,
                allow_mismatch=False,
                output=str(out),
                cool_below=0.0,
                cool_timeout=600.0,
                label=None,
                corpus=None,
            )
            with mock.patch.object(spark, "bench_identity", return_value=identity), \
                    mock.patch.object(spark, "cool_nodes", side_effect=RuntimeError("stop")), \
                    mock.patch.object(spark, "stop_fan_curve", return_value=[]), \
                    mock.patch.object(spark.subprocess, "Popen", _SilentWatchProcess), \
                    contextlib.redirect_stdout(io.StringIO()) as stdout:
                rc = spark.bench_suite(bare_args, cluster, nodes, "config/cluster.json", ROOT / "config/cluster.json")
            self.assertEqual(rc, spark.SUITE_REFUSED)
            conditions = json.loads((out / "conditions.json").read_text())
            self.assertEqual(conditions["thermal_headroom_floor_c"], 5.0)
            self.assertIn("thermal headroom halt: <= 5 C", stdout.getvalue())

    def test_downstream_parsers_accept_new_thermal_headroom_floor_c_field(self) -> None:
        """sonar compare, sonar_table, render_docs, collect_runtime, and bench_rows accept the new field."""
        ref_src = ROOT / "manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched"
        cand_src = ROOT / "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched"
        render_docs = _load_script_module("render_docs_review", "scripts/render_docs.py")
        sonar_table = _load_script_module("sonar_table_review", "scripts/sonar_table.py")
        collect_runtime = _load_script_module("collect_runtime_review", "scripts/collect_runtime.py")
        baseline_mem = render_docs._load_shape_memory(cand_src)
        self.assertIsNotNone(baseline_mem)

        spark.sonar.checkout()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ref_dir = tmp_path / "suites/revrun/ref"
            shutil.copytree(ref_src, ref_dir)

            for tag, floor_value in (("5.0", 5.0), ("2.0", 2.0), ("0.0", 0.0), ("off", "off"), ("null", None)):
                with self.subTest(floor_value=floor_value):
                    cand1 = tmp_path / f"suites/revrun/cand1-{tag}"
                    cand2 = tmp_path / f"suites/revrun/cand2-{tag}"
                    shutil.copytree(cand_src, cand1)
                    shutil.copytree(cand_src, cand2)
                    for target in (cand1, cand2):
                        cond_path = target / "conditions.json"
                        cond = json.loads(cond_path.read_text(encoding="utf-8"))
                        cond["thermal_headroom_floor_c"] = floor_value
                        cond_path.write_text(json.dumps(cond, indent=1) + "\n", encoding="utf-8")

                    # 1. render_docs memory loader ignores extra key and yields identical metrics.
                    self.assertEqual(render_docs._load_shape_memory(cand1), baseline_mem)

                    # 2. sonar compare (real subprocess via pinned Sonar checkout, no ssh).
                    compared = subprocess.run(
                        spark.sonar.argv("compare", str(ref_dir), str(cand1)),
                        cwd=ROOT,
                        env=spark.sonar.environment(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(compared.returncode, 0, compared.stderr)
                    self.assertIn("suite release-eb1a", compared.stdout)

                    # 3. scripts/sonar_table.py verdict block.
                    table_text = sonar_table.verdicts(
                        "revrun",
                        [f"cand1-{tag}", "ref", f"cand2-{tag}"],
                        suites_dir=tmp_path / "suites",
                        average_reference=False,
                    )
                    self.assertIn("verdicts:", table_text)

                    # 4. scripts/collect_runtime.py receipt validation (isolated ROOT in tmp).
                    fake_root = tmp_path / f"cr-{tag}"
                    receipt_path = fake_root / "results/private/receipt.json"
                    receipt_path.parent.mkdir(parents=True, exist_ok=True)
                    expected_labels = {"local.spark-ds41f.tree": "deadbeef"}
                    fake_sha = "sha256:" + "1" * 64
                    receipt = {
                        "ended": "2026-12-13T00:00:00Z",
                        "passed": True,
                        "error": None,
                        "image": fake_sha,
                        "gate": {"passed": True, "failed": [], "errors": []},
                        "conditions": {
                            "halted": None,
                            "fan_stop_failures": [],
                            "thermal_headroom_floor_c": floor_value,
                        },
                        "steps": [
                            {"log": "build-image-apply.log", "exit": 0},
                            {"log": "release-tests.log", "exit": 0},
                        ],
                        "source": {"expected_labels": expected_labels},
                    }
                    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
                    with mock.patch.object(collect_runtime, "ROOT", fake_root):
                        got = collect_runtime.expected_image(
                            argparse.Namespace(expected_image_id=None, image_receipt="results/private/receipt.json"),
                            {"container": {"expected_labels": expected_labels}},
                        )
                    self.assertEqual(got, fake_sha)
                    halted_receipt = dict(
                        receipt,
                        conditions={
                            "halted": "dgx1: board thermal zone at 98 C",
                            "fan_stop_failures": [],
                            "thermal_headroom_floor_c": floor_value,
                        },
                    )
                    halted_path = fake_root / "results/private/receipt-halted.json"
                    halted_path.write_text(json.dumps(halted_receipt, indent=2) + "\n", encoding="utf-8")
                    with mock.patch.object(collect_runtime, "ROOT", fake_root):
                        with self.assertRaisesRegex(ValueError, "clean completed gate"):
                            collect_runtime.expected_image(
                                argparse.Namespace(
                                    expected_image_id=None,
                                    image_receipt="results/private/receipt-halted.json",
                                ),
                                {"container": {"expected_labels": expected_labels}},
                            )

                    # 5. bench_rows on bench.json with workload.thermal_headroom_floor_c + slowdown.
                    report = {
                        "workload": {"thermal_headroom_floor_c": floor_value},
                        "suites": {},
                        "memory": {"dgx1": {"min_available_gib": 20.0, "swap_growth_gib": 0.0}},
                        "thermal": {
                            "dgx1": {
                                "max_gpu_c": 88.0,
                                "min_headroom_c": 0.0,
                                "max_system_c": 87.0,
                                "max_power_w": 49.0,
                                "thermal_slowdown_ms": 2.0,
                            }
                        },
                    }
                    lines, regressions = spark.bench_rows(report, None, 3.0)
                    self.assertTrue(any("thermal slowdown 2.0 ms" in line for line in lines))
                    self.assertTrue(any("spent 2.0 ms in thermal slowdown" in reg for reg in regressions))


if __name__ == "__main__":
    unittest.main()
