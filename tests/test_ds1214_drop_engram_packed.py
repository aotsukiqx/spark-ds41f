"""``drop-engram-packed.py`` (experiments/2026-12-15-ds1214-qualification): it removes the two
packed Engram files of one node and nothing else, and refuses whenever the engine may be
running, a path is not what it must be, or a path lies under the weights.

``DROP_ENGRAM_SCRIPT`` names the script under test (default: the repository's), so a mutated
copy can be shown to fail these tests (``scripts/mutation_check.py`` in the experiment)."""
import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import pwd
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(os.environ.get("DROP_ENGRAM_SCRIPT")
              or ROOT / "experiments" / "2026-12-15-ds1214-qualification" / "scripts" / "drop-engram-packed.py")
spec = importlib.util.spec_from_file_location("drop_engram_packed_under_test", SCRIPT)
drop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(drop)

PACKED_DIR = Path("nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1")
LAYER1 = "engram-layer1-tp4-rank0.packed"
LAYER14 = "engram-layer14-tp4-rank0.packed"
CONTENT = {LAYER1: b"layer-one rows\n" * 4096, LAYER14: b"layer-fourteen rows\n" * 4096}
WEIGHTS = {
    "nvmodels/DeepSeek-V4.1-Flash-1017/model-00001-of-00048.safetensors": b"1017 weights",
    "nvmodels/DeepSeek-V4.1-Flash-1214/model-00001-of-00048.safetensors": b"1214 weights",
    "dsv41-engram/rows.bin": b"engram rows kept apart",
}
OTHER_PACKED = "engram-layer7-tp4-rank0.packed"
TEMPORARY = f"{LAYER1}.tmp.1234"
UNRELATED = "layout.json"

FAKE_DOCKER = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if args[0] == "inspect":
    mode = os.environ.get("FAKE_DOCKER_INSPECT", "absent")
    if mode == "absent":
        print("Error response from daemon: No such container: " + args[1], file=sys.stderr)
        sys.exit(1)
    if mode == "error":
        print("Cannot connect to the Docker daemon at unix:///var/run/docker.sock.", file=sys.stderr)
        sys.exit(1)
    print(json.dumps([{"Name": "/" + args[1], "State": {"Running": mode == "running", "ExitCode": 0}}]))
    sys.exit(0)
if args[0] == "ps":
    sys.stdout.write(os.environ.get("FAKE_DOCKER_PS", ""))
    sys.exit(0)
sys.exit(99)
"""


class DropEngramPackedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ds1214-drop-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        (self.bin / "docker").write_text(FAKE_DOCKER)
        (self.bin / "docker").chmod(0o755)
        self.home = self.tmp / "home"
        self.make_home()
        self.environ = mock.patch.dict(os.environ, {
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "FAKE_DOCKER_INSPECT": "absent",
            "FAKE_DOCKER_PS": "",
        })
        self.environ.start()
        self.addCleanup(self.environ.stop)
        os.environ.pop("SUDO_USER", None)

    def make_home(self) -> None:
        packed = self.home / PACKED_DIR
        packed.mkdir(parents=True)
        for name, content in CONTENT.items():
            (packed / name).write_bytes(content)
        (packed / UNRELATED).write_text("{}\n")
        for relative, content in WEIGHTS.items():
            path = self.home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    def packed(self, name: str) -> Path:
        return self.home / PACKED_DIR / name

    def run_script(self, *arguments: str, inspect: str = "absent", listed: str = "") -> tuple[int, str, str]:
        os.environ["FAKE_DOCKER_INSPECT"] = inspect
        os.environ["FAKE_DOCKER_PS"] = listed
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = drop.main([*arguments, "--home", str(self.home)] if "--home" not in arguments else list(arguments))
        return code, out.getvalue(), err.getvalue()

    def assert_refused(self, result: tuple[int, str, str], *words: str) -> None:
        code, _, err = result
        self.assertEqual(code, 2, err)
        for word in words:
            self.assertIn(word, err)

    def assert_packed_intact(self, *names: str) -> None:
        for name in names:
            self.assertEqual(self.packed(name).read_bytes(), CONTENT[name], name)

    def assert_weights_intact(self) -> None:
        for relative, content in WEIGHTS.items():
            self.assertEqual((self.home / relative).read_bytes(), content, relative)

    # The three protections, each judged on its own.

    def test_protected_1017_weights_refuse(self):
        self.packed(LAYER1).unlink()
        self.packed(LAYER1).symlink_to(self.home / "nvmodels/DeepSeek-V4.1-Flash-1017/model-00001-of-00048.safetensors")
        result = self.run_script("--apply", inspect="stopped")
        self.assert_refused(result, "protected", "DeepSeek-V4.1-Flash-1017")
        self.assert_packed_intact(LAYER14)
        self.assert_weights_intact()

    def test_protected_1214_weights_refuse(self):
        self.packed(LAYER1).unlink()
        self.packed(LAYER1).symlink_to(self.home / "nvmodels/DeepSeek-V4.1-Flash-1214/model-00001-of-00048.safetensors")
        result = self.run_script("--apply", inspect="stopped")
        self.assert_refused(result, "protected", "DeepSeek-V4.1-Flash-1214")
        self.assert_packed_intact(LAYER14)
        self.assert_weights_intact()

    def test_protected_dsv41_engram_refuse(self):
        self.packed(LAYER14).unlink()
        self.packed(LAYER14).symlink_to(self.home / "dsv41-engram/rows.bin")
        result = self.run_script("--apply", inspect="stopped")
        self.assert_refused(result, "protected", "dsv41-engram")
        self.assert_packed_intact(LAYER1)
        self.assert_weights_intact()

    def test_protected_target_directory_refuses(self):
        """The whole checkout is a link into ~/dsv41-engram: every file to remove lies under it."""
        checkout = self.home / "nvmodels/spark-ds41f"
        kept = self.home / "dsv41-engram/spark-ds41f"
        shutil.move(str(checkout), str(kept))
        checkout.symlink_to(kept, target_is_directory=True)
        result = self.run_script("--apply", inspect="absent")
        self.assert_refused(result, "resolves elsewhere", "protected", "dsv41-engram")
        self.assert_packed_intact(LAYER1, LAYER14)
        self.assert_weights_intact()

    # The engine must be proven stopped.

    def test_running_container_refuses(self):
        result = self.run_script("--apply", inspect="running")
        self.assert_refused(result, "is running")
        self.assert_packed_intact(LAYER1, LAYER14)

    def test_other_running_labelled_container_refuses(self):
        result = self.run_script("--apply", inspect="absent", listed="spark-ds41f-pre-1734\n")
        self.assert_refused(result, "still running", "spark-ds41f-pre-1734")
        self.assert_packed_intact(LAYER1, LAYER14)

    def test_unreachable_docker_refuses(self):
        result = self.run_script("--apply", inspect="error")
        self.assert_refused(result, "cannot prove the engine is stopped")
        self.assert_packed_intact(LAYER1, LAYER14)

    def test_without_docker_refuses(self):
        os.environ["PATH"] = f"{self.bin}{os.pathsep}/usr/bin:/bin"
        (self.bin / "docker").unlink()
        result = self.run_script("--apply")
        self.assert_refused(result, "no docker on PATH")
        self.assert_packed_intact(LAYER1, LAYER14)

    def test_stopped_container_allows(self):
        result = self.run_script("--apply", inspect="stopped")
        code, out, _ = result
        self.assertEqual(code, 0, out)
        self.assertFalse(self.packed(LAYER1).exists())
        self.assertFalse(self.packed(LAYER14).exists())
        self.assertTrue(self.packed(UNRELATED).exists())

    # What is removed, and what is printed.

    def test_removes_only_the_two_files_and_prints_size_and_hash(self):
        result = self.run_script("--apply")
        code, out, _ = result
        self.assertEqual(code, 0, out)
        for name, content in CONTENT.items():
            expected = f"packed {name} bytes={len(content)} sha256={hashlib.sha256(content).hexdigest()[:16]}"
            self.assertIn(expected, out)
            self.assertFalse(self.packed(name).exists())
        self.assertIn("directory holds no *.packed file", out)
        self.assertTrue(self.packed(UNRELATED).exists())
        self.assert_weights_intact()

    def test_other_packed_name_remains_and_fails(self):
        (self.packed_dir() / OTHER_PACKED).write_bytes(b"another layer")
        (self.packed_dir() / TEMPORARY).write_bytes(b"partial")
        result = self.run_script("--apply")
        code, out, err = result
        self.assertEqual(code, 3, out + err)
        self.assertIn(OTHER_PACKED, err)
        self.assertFalse(self.packed(LAYER1).exists())
        self.assertFalse(self.packed(LAYER14).exists())
        self.assertTrue((self.packed_dir() / OTHER_PACKED).exists())
        self.assertTrue((self.packed_dir() / TEMPORARY).exists())
        self.assertIn("temporary leftover", out)

    def test_symlink_refuses(self):
        elsewhere = self.tmp / "elsewhere.packed"
        elsewhere.write_bytes(CONTENT[LAYER1])
        self.packed(LAYER1).unlink()
        self.packed(LAYER1).symlink_to(elsewhere)
        result = self.run_script("--apply")
        self.assert_refused(result, "symbolic link")
        self.assertEqual(elsewhere.read_bytes(), CONTENT[LAYER1])
        self.assert_packed_intact(LAYER14)

    def test_list_mode_removes_nothing_and_consults_no_docker(self):
        os.environ["PATH"] = f"{self.bin}{os.pathsep}/usr/bin:/bin"
        (self.bin / "docker").unlink()
        result = self.run_script(inspect="running")
        code, out, _ = result
        self.assertEqual(code, 0, out)
        self.assertIn("list only: nothing removed", out)
        self.assertEqual(out.count("packed engram-layer"), 2)
        self.assert_packed_intact(LAYER1, LAYER14)

    # The home directory.

    def test_without_a_home_refuses(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = drop.main(["--apply"])
        self.assertEqual(code, 2, err.getvalue())
        self.assertIn("SUDO_USER is not set", err.getvalue())
        self.assert_packed_intact(LAYER1, LAYER14)

    def test_sudo_user_home_is_used(self):
        passwd = types.SimpleNamespace(pw_dir=str(self.home))
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"SUDO_USER": "colin"}), \
                mock.patch.object(drop.pwd, "getpwnam", return_value=passwd) as lookup, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = drop.main(["--apply"])
        self.assertEqual(code, 0, err.getvalue())
        lookup.assert_called_once_with("colin")
        self.assertIn(f"home={self.home.resolve()}", out.getvalue())
        self.assertFalse(self.packed(LAYER1).exists())

    def test_root_home_refuses(self):
        result = self.run_script("--apply", "--home", pwd.getpwuid(0).pw_dir)
        self.assert_refused(result, "root's own home directory")
        self.assert_packed_intact(LAYER1, LAYER14)

    def test_absent_target_is_nothing_to_do(self):
        shutil.rmtree(self.home / PACKED_DIR)
        result = self.run_script("--apply")
        code, out, _ = result
        self.assertEqual(code, 0, out)
        self.assertIn("target absent", out)

    def test_target_that_is_a_file_refuses(self):
        shutil.rmtree(self.home / PACKED_DIR)
        (self.home / PACKED_DIR).parent.mkdir(parents=True, exist_ok=True)
        (self.home / PACKED_DIR).write_text("not a directory")
        result = self.run_script("--apply")
        self.assert_refused(result, "not a directory")

    @unittest.skipIf(os.geteuid() == 0, "root writes anywhere")
    def test_unwritable_target_refuses(self):
        self.packed_dir().chmod(0o555)
        result = self.run_script("--apply")
        self.assert_refused(result, "no write access")
        self.assert_packed_intact(LAYER1, LAYER14)

    def packed_dir(self) -> Path:
        return self.home / PACKED_DIR


if __name__ == "__main__":
    sys.exit(unittest.main())
