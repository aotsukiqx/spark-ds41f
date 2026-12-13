"""Tests for the configurable bench GPU thermal headroom halt threshold."""

from __future__ import annotations

import contextlib
import io
import json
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


def _new_watch(halt, *extra_args) -> spark.MemoryWatch:
    """Create a real MemoryWatch without spawning ssh."""
    nodes = {"ssh_user": "test", "nodes": [{"name": "dgx1", "management_ip": "127.0.0.1", "head": True}]}

    class SilentProcess:
        def __init__(self, *args, **kwargs):
            self.stdout = iter(())

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    with mock.patch.object(spark.subprocess, "Popen", SilentProcess):
        return spark.MemoryWatch(nodes, 4.0, halt, *extra_args)


def _run_suite_with_samples(
    extra_argv: list[str],
    samples: list[dict],
) -> tuple[int, str, dict]:
    """Run bench --suite with a real MemoryWatch fed synthetic thermal samples (no ssh/GPU)."""
    cluster = spark.read_cluster("config/cluster.json", "tp4-ring")
    cluster["environment"]["VLLM_SERVER_DEV_MODE"] = "1"
    nodes = spark.read_json("config/examples/nodes-ring4.json")
    identity = {"transport": "oneshot-ring4", "live_problems": [], "live_warnings": []}

    with tempfile.TemporaryDirectory() as tmp:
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
        real_watch = spark.MemoryWatch

        def make_watch(w_nodes, floor_gib, halt, *rest):
            class SilentProcess:
                def __init__(self, *a, **k):
                    self.stdout = iter(())

                def terminate(self):
                    pass

                def wait(self, timeout=None):
                    return 0

                def kill(self):
                    pass

            with mock.patch.object(spark.subprocess, "Popen", SilentProcess):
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

        class FakeSuiteChild:
            def __init__(self, argv, cwd, env):
                self.interrupted = False
                metadata = json.loads(Path(argv[argv.index("--metadata") + 1]).read_text())
                out.mkdir(parents=True, exist_ok=True)
                (out / "suite.json").write_text(json.dumps({"metadata": metadata}))

            def poll(self):
                return None if not self.interrupted else 130

            def send_signal(self, sig):
                self.interrupted = True

            def wait(self):
                watch = watches[-1]
                for sample in samples:
                    watch._temperature("dgx1", sample)
                return 130 if self.interrupted else 0

        spark.sonar.checkout()  # verified now: the Popen below is the suite's child only
        with mock.patch.object(spark, "configuration", return_value=(cluster, nodes, {})), \
                mock.patch.object(spark, "bench_identity", return_value=identity), \
                mock.patch.object(spark, "cool_nodes", return_value=[]), \
                mock.patch.object(spark, "start_fan_curve", return_value=[]), \
                mock.patch.object(spark, "stop_fan_curve", return_value=[]), \
                mock.patch.object(spark, "MemoryWatch", make_watch), \
                mock.patch.object(spark.subprocess, "Popen", FakeSuiteChild), \
                contextlib.redirect_stdout(io.StringIO()) as stdout:
            status = args.func(args)
        conditions = json.loads((out / "conditions.json").read_text())
        return status, stdout.getvalue(), conditions


class ThermalHaltHeadroomTest(unittest.TestCase):
    def test_default_halts_at_5c_headroom(self) -> None:
        """Default behavior: headroom 5 C halts with the exact existing message; 6 C continues."""
        reasons: list[str] = []
        watch = _new_watch(reasons.append)
        watch._temperature("dgx1", _thermal_sample(gpu_c=82.0, headroom_c=6.0))
        self.assertEqual(reasons, [])
        watch._temperature("dgx1", _thermal_sample(gpu_c=83.0, headroom_c=5.0))
        self.assertEqual(
            reasons,
            ["dgx1: GPU at 83 C is within 5 C of its thermal slowdown limit"],
        )
        status, _, conditions = _run_suite_with_samples(
            [],
            [_thermal_sample(gpu_c=83.0, headroom_c=5.0)],
        )
        self.assertEqual(status, spark.SUITE_FAILED)
        self.assertEqual(
            conditions["halted"],
            "dgx1: GPU at 83 C is within 5 C of its thermal slowdown limit",
        )

    def test_stricter_floor_10c_halts_at_8c_headroom(self) -> None:
        """Raising the floor to 10 C halts when headroom drops to 8 C (and continues at 11 C)."""
        args = spark.parser().parse_args(["bench", "--thermal-halt-headroom", "10"])
        self.assertEqual(args.thermal_halt_headroom, 10.0)

        reasons: list[str] = []
        watch = _new_watch(reasons.append, args.thermal_halt_headroom)
        watch._temperature("dgx1", _thermal_sample(gpu_c=77.0, headroom_c=11.0))
        self.assertEqual(reasons, [])
        watch._temperature("dgx1", _thermal_sample(gpu_c=80.0, headroom_c=8.0))
        self.assertEqual(len(reasons), 1)
        self.assertIn("within 8 C of its thermal slowdown limit", reasons[0])

        status, output, conditions = _run_suite_with_samples(
            ["--thermal-halt-headroom", "10"],
            [_thermal_sample(gpu_c=80.0, headroom_c=8.0)],
        )
        self.assertEqual(status, spark.SUITE_FAILED)
        self.assertIsNotNone(conditions["halted"])
        self.assertIn("within 8 C of its thermal slowdown limit", conditions["halted"])
        self.assertEqual(conditions["thermal_headroom_floor_c"], 10.0)
        self.assertIn("thermal headroom halt: <= 10 C", output)

    def test_off_continues_at_5c_and_records_audit_trail(self) -> None:
        """Explicit 'off' continues at 5 C headroom, leaves an audit trail, and keeps board/slowdown checks."""
        args = spark.parser().parse_args(["bench", "--thermal-halt-headroom", "off"])
        self.assertIsNone(args.thermal_halt_headroom)

        status, output, conditions = _run_suite_with_samples(
            ["--thermal-halt-headroom", "off"],
            [_thermal_sample(gpu_c=83.0, headroom_c=5.0, board_c=85.0, slowdown_us=0.0)],
        )
        self.assertEqual(status, 0)
        self.assertIsNone(conditions["halted"])
        self.assertEqual(conditions["thermal_headroom_floor_c"], "off")
        self.assertEqual(conditions["thermal"]["dgx1"]["min_headroom_c"], 5.0)
        self.assertEqual(conditions["thermal"]["dgx1"]["thermal_slowdown_ms"], 0.0)
        self.assertIn("WARN: thermal headroom halt: off", output)

        # Board ceiling (98 C) still halts even when headroom halt is off.
        reasons: list[str] = []
        watch = _new_watch(reasons.append, None)
        watch._temperature("dgx1", _thermal_sample(gpu_c=88.0, headroom_c=0.0, board_c=98.0))
        self.assertEqual(len(reasons), 1)
        self.assertIn("board thermal zone at 98 C", reasons[0])

        # Real thermal slowdown is still recorded and still fails comparability, without halting.
        status_slow, output_slow, cond_slow = _run_suite_with_samples(
            ["--thermal-halt-headroom", "off"],
            [
                _thermal_sample(gpu_c=83.0, headroom_c=5.0, slowdown_us=1000.0),
                _thermal_sample(gpu_c=88.0, headroom_c=0.0, slowdown_us=2500.0),
            ],
        )
        self.assertEqual(status_slow, spark.SUITE_FAILED)
        self.assertIsNone(cond_slow["halted"])
        self.assertEqual(cond_slow["thermal_headroom_floor_c"], "off")
        self.assertEqual(cond_slow["thermal"]["dgx1"]["thermal_slowdown_ms"], 1.5)
        self.assertIn("spent 1.5 ms in thermal slowdown", output_slow)

    def test_zero_is_numeric_slowdown_line_not_off(self) -> None:
        """0 means halt at headroom <= 0 C (slowdown line), not off, and logs a lowered-floor warning."""
        args = spark.parser().parse_args(["bench", "--thermal-halt-headroom", "0"])
        self.assertEqual(args.thermal_halt_headroom, 0.0)

        status_ok, output_ok, cond_ok = _run_suite_with_samples(
            ["--thermal-halt-headroom", "0"],
            [_thermal_sample(gpu_c=83.0, headroom_c=5.0)],
        )
        self.assertEqual(status_ok, 0)
        self.assertIsNone(cond_ok["halted"])
        self.assertEqual(cond_ok["thermal_headroom_floor_c"], 0.0)
        self.assertIn("WARN: thermal headroom halt: <= 0 C", output_ok)

        status_halt, _, cond_halt = _run_suite_with_samples(
            ["--thermal-halt-headroom", "0"],
            [_thermal_sample(gpu_c=88.0, headroom_c=0.0)],
        )
        self.assertEqual(status_halt, spark.SUITE_FAILED)
        self.assertIsNotNone(cond_halt["halted"])
        self.assertIn("within 0 C of its thermal slowdown limit", cond_halt["halted"])

    def test_invalid_values_exit_with_error(self) -> None:
        """Negative, non-numeric, and non-finite values fail with exit code 2 instead of defaulting."""
        for bad in ("-1", "-5", "-0.5", "-0", "abc", "none", "false", "", "nan", "inf", "-inf"):
            with self.subTest(bad=bad):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as ctx:
                    spark.parser().parse_args(["bench", f"--thermal-halt-headroom={bad}"])
                self.assertEqual(ctx.exception.code, 2)
                self.assertNotIn("unrecognized arguments", stderr.getvalue())
                self.assertIn("expected a non-negative number in C or 'off'", stderr.getvalue())

        # Also verify the two-token form for a negative number and a word.
        for bad in ("-5", "abc"):
            with self.subTest(two_token=bad):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as ctx:
                    spark.parser().parse_args(["bench", "--thermal-halt-headroom", bad])
                self.assertEqual(ctx.exception.code, 2)
                self.assertNotIn("unrecognized arguments", stderr.getvalue())
                self.assertIn("expected a non-negative number in C or 'off'", stderr.getvalue())

    def test_default_recording_matrix_bench_and_env_ignored(self) -> None:
        """Default suite/matrix runs record thermal_headroom_floor_c and ignore env variables."""
        with mock.patch.dict("os.environ", {"SPARK_DS41F_THERMAL_HALT_HEADROOM": "off", "THERMAL_HALT_HEADROOM": "off"}):
            default_args = spark.parser().parse_args(["bench"])
        self.assertEqual(default_args.thermal_halt_headroom, 5.0)

        status, output, conditions = _run_suite_with_samples(
            [],
            [_thermal_sample(gpu_c=80.0, headroom_c=8.0)],
        )
        self.assertEqual(status, 0)
        self.assertIsNone(conditions["halted"])
        self.assertEqual(conditions["thermal_headroom_floor_c"], 5.0)
        self.assertIn("thermal headroom halt: <= 5 C", output)
        self.assertNotIn("WARN: thermal headroom halt", output)

        cluster = spark.read_cluster("config/cluster.json", "tp4-ring")
        nodes = spark.read_json("config/examples/nodes-ring4.json")
        identity = {"live_warnings": [], "live_problems": []}
        matrix = spark.sonar.module("matrix")
        with tempfile.TemporaryDirectory() as tmp:
            options = spark.parser().parse_args([
                "--cluster-config", "config/cluster.json",
                "bench",
                "--compare", "none",
                "--thermal-halt-headroom", "off",
                "--output", tmp,
            ])
            bench = mock.Mock(discarded=[])
            bench.guard.thermal_summary.return_value = {}
            bench.guard.close.return_value = {}
            with mock.patch.object(spark, "configuration", return_value=(cluster, nodes, {})), \
                    mock.patch.object(spark, "bench_identity", return_value=identity), \
                    mock.patch.object(matrix, "Sampler", return_value=bench), \
                    mock.patch.object(spark, "cool_nodes", side_effect=RuntimeError("stop early")), \
                    contextlib.redirect_stdout(io.StringIO()) as stdout:
                status = options.func(options)
            self.assertEqual(status, 1)
            report = json.loads((Path(tmp) / "bench.json").read_text())
            self.assertEqual(report["workload"]["thermal_headroom_floor_c"], "off")
            self.assertIn("WARN: thermal headroom halt: off", stdout.getvalue())

    def test_help_distinguishes_cool_below_and_thermal_halt_headroom(self) -> None:
        """bench --help documents pre-run cooling vs mid-run thermal halt, 0, and off."""
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as ctx:
            spark.parser().parse_args(["bench", "--help"])
        self.assertEqual(ctx.exception.code, 0)
        help_text = stdout.getvalue()
        self.assertIn("--cool-below", help_text)
        self.assertIn("--thermal-halt-headroom", help_text)
        self.assertIn("pre-run cooling", help_text)
        self.assertIn("'off'", help_text)


if __name__ == "__main__":
    unittest.main()
